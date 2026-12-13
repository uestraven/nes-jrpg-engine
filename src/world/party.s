; -----------------------------------------------------------------------------
; party.s -- persistent party state.
;
; M2-C, assignment 019. The minimal architecture a traditional four-member
; JRPG party needs, and NOTHING ELSE: §2 forbids combat mechanics, §4 forbids
; finalizing combat formulas, equipment effects, status mechanics and
; progression curves, and §10 forbids inventory, progression and save/load.
; So this module STORES and GUARDS state; it does not interpret any of it.
;
; docs/architecture/PARTY_STATE.md is the living description.
;
; -----------------------------------------------------------------------------
; WHAT IS PERSISTENT, AND WHAT IT IS INDEPENDENT OF
;
; §2: party state must survive scene changes independently of exploration
; entities and future battle working memory. Three separate things, and the
; distinction is the point:
;
;   * THE ENTITY TABLE (ent_*) is exploration state. It is rebuilt from the
;     map's authored NPC records on every scene load and a party member is
;     NOT one of its entries -- §4: "Party members must not be represented as
;     overworld movement entities." There is exactly one player entity and it
;     is not a party member either.
;   * BATTLE WORKING MEMORY does not exist yet and, when it does, is
;     scene-specific and overlayable (M2_MEMORY_LEDGER.md §5.2). Party state
;     is NOT in that region, which is what lets a battle read it.
;   * THE PARTY ARRAYS here are written once at new-session initialization
;     and then only by whatever changes them. `load_scene` NEVER touches
;     them, which is §5's "scene initialization must not reset persistent
;     party state" -- a host test asserts it, because the natural place for a
;     future author to add an initializer is exactly the wrong one.
;
; -----------------------------------------------------------------------------
; THE INTERFACE
;
;   party_init      new session: clear, then instantiate the authored roster.
;                   CALLED ONCE, from world_main, before the first scene.
;   party_clear     every slot empty.
;   party_count  -> A = occupied slots.
;   party_slot_ok   X = slot      -> C clear if the INDEX is in range.
;   party_occupied  X = slot      -> C clear if in range AND occupied.
;   party_add       A = char id, X = slot -> instantiate from ROM.
;   party_remove    X = slot      -> wipe the record, slot becomes empty.
;   party_get       A = field, X = slot -> tmp4/tmp5 = value.
;   party_put       A = field, X = slot, tmp4/tmp5 = value.
;
; Every routine that can refuse returns CARRY CLEAR on success and CARRY SET
; on refusal, and every refusal is counted in `pty_bad`, saturating. There is
; one counter because there is one cause: an out-of-range member index, field
; id or field value is a PROGRAMMING ERROR. Nothing about party state is
; queued, so there is no equivalent of `wtext_refused`.
;
; `party_occupied` returning C set for an EMPTY but valid slot is not a
; refusal and is not counted. Asking whether a slot is occupied and being
; told "no" is an answer, not a bug.
;
; -----------------------------------------------------------------------------
; ONE BOUNDS CHECK, IN ONE PLACE
;
; §5: "Prevent invalid indices from modifying adjacent memory." Every field
; read and write in the system goes through `party_get`/`party_put`, which go
; through `pty_resolve`, which is the ONLY place a member index or a field id
; is validated. That is deliberate: a bound that exists in nine routines is a
; bound that is wrong in one of them.
;
; THE HAZARD IS REAL AND THE SHAPE IS FAMILIAR. The arrays are PTY_MAX bytes
; each and consecutive, so `sta pty_hp_lo, x` with X = 4 writes the first byte
; of `pty_hp_hi` -- a different field of the same member, with no fault and a
; plausible-looking result. With X = 20 it leaves the party block entirely.
; This is the same class as 018-A's folded column: an index that is wrong but
; in range of SOMETHING.
;
; -----------------------------------------------------------------------------
; SCRATCH AND CLOBBERS
;
; Main thread only, and callers own the scratch -- the same contract wtext.s
; and text.s have. Nothing here may be called from the NMI.
;
;   party_get / party_put   clobber A, X, Y, ptr; tmp4/tmp5 ARE the value
;   party_add               clobbers A, Y; PRESERVES X (the slot)
;   party_remove            clobbers A; preserves X
;   party_clear             clobbers A, X
;   party_count             clobbers A, X, Y; returns the count in A
;   party_init              clobbers A, X, Y, cnt0, ptr
;
; `party_init` keeps its loop counter in `cnt0` RATHER THAN X, because it
; calls `party_add` and CLAUDE.md §3's first rule is not to keep a loop
; counter in X or Y across a `jsr`. `party_add` does in fact preserve X, but
; a caller that depends on that is one edit away from the PRG-bank-test
; defect.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_party.inc"
; THE DATA HALF, AND ONLY THIS MODULE MAY INCLUDE IT. Including a
; data-bearing generated file from two modules emits two copies of every
; table and the link fails on duplicate labels.
.include "world_party_data.inc"

.segment "WORLD2"

; -----------------------------------------------------------------------------
; party_bad_request -- count an out-of-range request and return C set.
;
; SATURATING, for the reason wtext_bad and str_overflow saturate: a count that
; wraps to zero reads as "no failures". Clobbers A.
; -----------------------------------------------------------------------------
.proc party_bad_request
        lda pty_bad
        cmp #$FF
        beq out
        inc pty_bad
out:    sec
        rts
.endproc

; -----------------------------------------------------------------------------
; party_slot_ok -- X = slot. -> C clear if 0 <= X < PTY_MAX.
;
; THE INDEX ONLY. Whether the slot is OCCUPIED is a different question and
; `party_occupied` is where it is asked. Clobbers A on the refusal path.
; -----------------------------------------------------------------------------
.proc party_slot_ok
        cpx #PTY_MAX
        bcs bad
        clc
        rts
bad:    jmp party_bad_request
.endproc

; -----------------------------------------------------------------------------
; party_occupied -- X = slot. -> C clear if the slot is in range AND holds a
;                   member.
;
; An EMPTY but valid slot returns C set WITHOUT counting: that is an answer,
; not a caller bug. An out-of-range index is counted, by party_slot_ok.
; Clobbers A.
; -----------------------------------------------------------------------------
.proc party_occupied
        jsr party_slot_ok
        bcs out                     ; already counted
        lda pty_id, x
        cmp #PTY_EMPTY
        beq empty
        clc
        rts
empty:  sec
out:    rts
.endproc

; -----------------------------------------------------------------------------
; party_count -- -> A = the number of occupied slots, 0..PTY_MAX.
;
; A ROUTINE AND NOT A VARIABLE, AND THAT IS THE WHOLE POINT. `ent_count` is a
; stored population count and CLAUDE.md records what it cost: a prefix bound
; skips every occupied slot above a hole, so the NPC freezes and then
; vanishes. Deriving the count from occupancy makes that defect
; unrepresentable -- there is no second copy of the truth to go stale.
;
; NOTHING MAY ITERATE ON THE RETURN VALUE EITHER. It is a count, not a bound:
; a party of 2 can occupy slots 0 and 3. Iterate the whole table and skip
; empty slots, exactly as ent_update_all does.
;
; Clobbers A, X, Y.
; -----------------------------------------------------------------------------
.proc party_count
        ldx #0
        ldy #0
loop:   lda pty_id, x
        cmp #PTY_EMPTY
        beq skip
        iny
skip:   inx
        cpx #PTY_MAX
        bne loop
        tya
        rts
.endproc

; -----------------------------------------------------------------------------
; pty_wipe_slot -- X = slot, assumed already validated. Zero the record and
;                  mark the slot empty.
;
; THE ONE DEFINITION OF AN EMPTY SLOT, used by both party_clear and
; party_remove, so the two cannot drift. Every field is zeroed rather than
; just the id: a removed member's HP left lying in the array is a value a
; future reader could find and believe.
;
; `pty_id` is written LAST, so a slot is never observably empty while still
; holding stale values. Nothing interrupts the main thread here -- the NMI
; does not touch party state -- so this is about a reader after the fact
; rather than a race.
;
; Preserves X. Clobbers A.
; -----------------------------------------------------------------------------
.proc pty_wipe_slot
        lda #0
        sta pty_level, x
        sta pty_atk, x
        sta pty_def, x
        sta pty_agi, x
        sta pty_mag, x
        sta pty_eq_wep, x
        sta pty_eq_arm, x
        sta pty_eq_acc, x
        sta pty_status, x
        sta pty_res, x              ; M2-F.1: §8.4 -- a REUSED slot must not
        sta pty_lck, x              ; inherit the previous occupant's values
        sta pty_xp_lo, x
        sta pty_xp_hi, x
        sta pty_hp_lo, x
        sta pty_hp_hi, x
        sta pty_hpmax_lo, x
        sta pty_hpmax_hi, x
        sta pty_mp_lo, x
        sta pty_mp_hi, x
        sta pty_mpmax_lo, x
        sta pty_mpmax_hi, x
        lda #PTY_EMPTY
        sta pty_id, x
        rts
.endproc

; -----------------------------------------------------------------------------
; party_clear -- every slot empty.
;
; A LOOP OVER pty_wipe_slot RATHER THAN A BLOCK FILL. A contiguous memset
; across the arrays would be smaller and faster, but it would depend on the
; declaration order in ram_world.s staying as it is -- and a reorder would
; silently clear the wrong extent. Sharing the per-slot wipe costs about 400
; cycles in a routine that runs once per new session.
;
; Does NOT clear `pty_bad`. A refusal count is diagnostic and survives a
; party being rebuilt; it is cleared only by reset.
;
; Clobbers A, X.
; -----------------------------------------------------------------------------
.proc party_clear
        ldx #PTY_MAX - 1
loop:   jsr pty_wipe_slot           ; preserves X, by construction and by test
        dex
        bpl loop
        rts
.endproc

; -----------------------------------------------------------------------------
; party_add -- A = character id, X = slot. Instantiate from the ROM
;              definition.
;
; -> C clear on success; C set and counted if the slot or the character id is
; out of range.
;
; A NEW MEMBER STARTS AT FULL HP AND MP, which is the only interpretation of
; the definition this module makes, and it is an initialization rule rather
; than a combat one. XP and status start at zero.
;
; THE SPRITE REFERENCE IS NOT COPIED TO RAM. It is a property of the
; character, not of the member's state, so it is read from `chardef_sprite`
; through `pty_id` whenever it is needed -- §4: "Avoid storing duplicate
; values unnecessarily." The same is true of the name.
;
; OVERWRITES whatever was in the slot. It does not refuse an occupied slot:
; replacing a member is a legitimate operation and refusing it would need a
; second routine to express.
;
; Clobbers A, Y. PRESERVES X.
; -----------------------------------------------------------------------------
.proc party_add
        cpx #PTY_MAX
        bcs bad
        cmp #PTY_CHAR_COUNT
        bcs bad
        tay                         ; Y = character id; A still holds it
        sta pty_id, x

        lda chardef_level, y
        sta pty_level, x

        ; Current = maximum at instantiation, so the maximum is read once and
        ; stored twice. That is not a duplicate value: hp and hp_max diverge
        ; the moment anything changes either.
        lda chardef_hpmax_lo, y
        sta pty_hpmax_lo, x
        sta pty_hp_lo, x
        lda chardef_hpmax_hi, y
        sta pty_hpmax_hi, x
        sta pty_hp_hi, x
        lda chardef_mpmax_lo, y
        sta pty_mpmax_lo, x
        sta pty_mp_lo, x
        lda chardef_mpmax_hi, y
        sta pty_mpmax_hi, x
        sta pty_mp_hi, x

        lda chardef_atk, y
        sta pty_atk, x
        lda chardef_def, y
        sta pty_def, x
        lda chardef_agi, y
        sta pty_agi, x
        lda chardef_mag, y
        sta pty_mag, x
        ; ---- M2-F.1: the two attributes M2-C left unallocated ----
        ; AUTHORED DATA, not character-specific engine behaviour: the values
        ; come from the compiled roster exactly as atk..mag do, so a new
        ; character needs no code change. 022-C §8.3.
        lda chardef_res, y
        sta pty_res, x
        lda chardef_lck, y
        sta pty_lck, x

        lda chardef_eq_wep, y
        sta pty_eq_wep, x
        lda chardef_eq_arm, y
        sta pty_eq_arm, x
        lda chardef_eq_acc, y
        sta pty_eq_acc, x

        lda #0
        sta pty_xp_lo, x
        sta pty_xp_hi, x
        sta pty_status, x
        clc
        rts
bad:    jmp party_bad_request
.endproc

; -----------------------------------------------------------------------------
; party_remove -- X = slot. Wipe the record; the slot becomes empty.
;
; -> C clear on success, C set and counted if the index is out of range.
; Clobbers A. Preserves X.
; -----------------------------------------------------------------------------
.proc party_remove
        jsr party_slot_ok
        bcs out                     ; already counted
        jsr pty_wipe_slot
        clc
out:    rts
.endproc

; -----------------------------------------------------------------------------
; pty_resolve -- A = field id, X = slot. THE ONLY VALIDATION SITE.
;
; -> C clear, ptr = the field's base address, Y = the slot, X = the field id.
;    C set and counted if either index is out of range.
;
; The register shuffle through the stack rather than through scratch is
; deliberate: `party_get` and `party_put` promise tmp4/tmp5 and `ptr` and
; nothing else, so borrowing a tmp here would widen their contract.
;
; Clobbers A, X, Y, ptr.
; -----------------------------------------------------------------------------
.proc pty_resolve
        cpx #PTY_MAX
        bcs bad                     ; the member index
        cmp #PF_COUNT
        bcs bad                     ; the field id
        pha                         ; the field
        txa
        tay                         ; Y = slot, for (ptr), y
        pla
        tax                         ; X = field, for the tables
        lda pf_base_lo, x
        sta ptr
        lda pf_base_hi, x
        sta ptr + 1
        clc
        rts
bad:    jmp party_bad_request
.endproc

; -----------------------------------------------------------------------------
; party_get -- A = field id, X = slot. -> tmp4/tmp5 = the value.
;
; AN 8-BIT FIELD RETURNS tmp5 = 0, so a caller may always read both bytes and
; treat every field as 16-bit. That is what makes a generic reader -- a status
; display, a battle screen -- possible without a per-field case.
;
; -> C clear on success, C set and counted on refusal; tmp4/tmp5 are then
; UNCHANGED, so a refused read cannot be mistaken for a value of zero by a
; caller that pre-set them.
;
; Clobbers A, X, Y, ptr.
; -----------------------------------------------------------------------------
.proc party_get
        jsr pty_resolve
        bcs out                     ; already counted
        lda (ptr), y
        sta tmp4
        lda #0
        sta tmp5
        lda pf_width, x
        cmp #2
        bne done
        ; THE HIGH HALF IS AT base + PTY_MAX. ram_world.s declares the two
        ; halves adjacent, low first, and ASSERTS it -- so this addition is
        ; an invariant of the layout rather than a guess about it.
        tya
        clc
        adc #PTY_MAX
        tay
        lda (ptr), y
        sta tmp5
done:   clc
out:    rts
.endproc

; -----------------------------------------------------------------------------
; party_put -- A = field id, X = slot, tmp4/tmp5 = the value.
;
; -> C clear on success, C set and counted on refusal, and on refusal NOTHING
; IS WRITTEN. §5: an invalid request must not modify adjacent memory, and the
; honest form of that is that it must not modify anything.
;
; A VALUE THAT DOES NOT FIT THE FIELD IS REFUSED, NOT TRUNCATED. Writing
; tmp4/tmp5 = 300 to a one-byte field would silently store 44; the caller
; asked for something the field cannot hold and that is a programming error,
; counted like any other.
;
; PF_ID's VALUE IS VALIDATED, AND IT IS THE ONLY ONE THAT IS. The engine
; DEREFERENCES the id -- `chardef_name`, `chardef_sprite` -- so an id past
; PTY_CHAR_COUNT would read past the ROM tables. That is the hazard CLAUDE.md
; records for `ent_def`: a resolver must bound the index it was handed. Every
; other field is an uninterpreted number whose meaning belongs to a system
; that does not exist yet, so this module has no business having an opinion
; about its range.
;
; **party_add IS THE SANCTIONED WAY TO POPULATE A SLOT.** Writing PF_ID
; directly is legal and bounded, but it leaves the rest of the record as it
; was -- a half-built member. PARTY_STATE.md §5 says so.
;
; Clobbers A, X, Y, ptr.
; -----------------------------------------------------------------------------
.proc party_put
        jsr pty_resolve
        bcs out                     ; already counted
        cpx #PF_ID
        bne width
        ; PF_ID: PTY_EMPTY, or a character the ROM actually defines.
        lda tmp5
        bne bad                     ; an id is one byte
        lda tmp4
        cmp #PTY_EMPTY
        beq width
        cmp #PTY_CHAR_COUNT
        bcs bad
width:
        lda pf_width, x
        cmp #2
        beq wide
        lda tmp5
        bne bad                     ; will not fit a one-byte field
        lda tmp4
        sta (ptr), y
        clc
        rts
wide:
        lda tmp4
        sta (ptr), y
        tya
        clc
        adc #PTY_MAX
        tay
        lda tmp5
        sta (ptr), y
        clc
        rts
bad:    jmp party_bad_request
out:    rts
.endproc

; -----------------------------------------------------------------------------
; party_init -- NEW SESSION. Clear the table, then instantiate the authored
;               starting roster.
;
; CALLED EXACTLY ONCE, from `world_main`, before the first `load_scene`.
; **NOT from load_scene** -- §5: scene initialization must not reset
; persistent party state, and a host test asserts load_scene names no party
; routine at all.
;
; THIS IS NOT A LOAD. There is no save system; §5 forbids implementing one.
; A new session always begins from the authored roster, which is exactly what
; a save system would later replace.
;
; Slot i gets `chardef_start_id[i]`, and a starting roster shorter than
; PTY_MAX leaves the remaining slots PTY_EMPTY -- the authored demo roster is
; two members for precisely that reason.
;
; Clobbers A, X, Y, cnt0, ptr.
; -----------------------------------------------------------------------------
.proc party_init
        jsr party_clear
        lda #0
        sta cnt0                    ; the slot, in cnt0 and NOT in X: this
                                    ; loop calls party_add
loop:
        lda cnt0
        cmp #PTY_START_COUNT
        bcs done
        tax                         ; X = slot
        lda chardef_start_id, x     ; the character for that slot
        jsr party_add
        inc cnt0
        jmp loop
done:   rts
.endproc

.segment "WORLDRO2"

; -----------------------------------------------------------------------------
; THE FIELD TABLES. Indexed by PF_*, which world.inc declares dense from 0.
;
; One entry per field, in PF_ order, and `.assert` guards the count -- a field
; added to world.inc without a row here would otherwise index past the table
; and resolve to whatever followed it.
;
; A 16-BIT FIELD APPEARS ONCE, as the base of its LOW array; party_get reaches
; the high half at base + PTY_MAX. That is why ram_world.s asserts the two
; halves are adjacent.
; -----------------------------------------------------------------------------
pf_base_lo:
        .byte <pty_id, <pty_level, <pty_xp_lo, <pty_hp_lo, <pty_hpmax_lo
        .byte <pty_mp_lo, <pty_mpmax_lo, <pty_atk, <pty_def, <pty_agi
        .byte <pty_mag, <pty_eq_wep, <pty_eq_arm, <pty_eq_acc, <pty_status
        .byte <pty_res, <pty_lck                  ; PF_RES, PF_LCK (M2-F.1)
pf_base_lo_end:

pf_base_hi:
        .byte >pty_id, >pty_level, >pty_xp_lo, >pty_hp_lo, >pty_hpmax_lo
        .byte >pty_mp_lo, >pty_mpmax_lo, >pty_atk, >pty_def, >pty_agi
        .byte >pty_mag, >pty_eq_wep, >pty_eq_arm, >pty_eq_acc, >pty_status
        .byte >pty_res, >pty_lck                  ; PF_RES, PF_LCK (M2-F.1)
pf_base_hi_end:

; WIDTH IN BYTES, stated rather than computed. The 16-bit fields are the ones
; a JRPG needs to exceed 255: experience, and HP and MP whose conventional
; ceiling is 999. Everything else is a level, a small statistic, an
; identifier or a flag byte.
;
; PF_RES and PF_LCK are the last two entries, and the whole table is ONE
; `.byte` LINE DELIBERATELY: `test_the_wide_fields_are_the_documented_ones`
; reads it with a regex anchored on the line immediately after the label, so
; both a continuation line AND a comment between the label and the data make
; it see the wrong number of widths and compare the wrong set. It saw 15 of 17
; twice while this was being written.
pf_width:
        .byte 1, 1, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1
pf_width_end:

.assert pf_base_lo_end - pf_base_lo = PF_COUNT, error, "pf_base_lo must have exactly PF_COUNT entries, in PF_ order"
.assert pf_base_hi_end - pf_base_hi = PF_COUNT, error, "pf_base_hi must have exactly PF_COUNT entries, in PF_ order"
.assert pf_width_end - pf_width = PF_COUNT, error, "pf_width must have exactly PF_COUNT entries, in PF_ order"

; The starting roster cannot be longer than the table it populates. The
; generator rejects this too; asserting it here means the two cannot drift.
.assert PTY_START_COUNT <= PTY_MAX, error, "the authored starting party is larger than the party table"
.assert PTY_CHAR_COUNT < PTY_EMPTY, error, "a character id would collide with PTY_EMPTY"
