; -----------------------------------------------------------------------------
; party_probe.s -- the M2-C party-state qualification subsystem.
;
; TEST-ONLY. Linked by `make party-fixture` and by NOTHING ELSE: assignment
; 019 §6 requires qualification content be kept out of the production
; gameplay experience, and `HostPartyProbeIsolation` asserts this file is
; absent from WORLD_OWN and that world.inc names none of its symbols.
;
; -----------------------------------------------------------------------------
; WHAT IT IS FOR, AND WHAT IT DELIBERATELY IS NOT
;
; This probe exercises the party interface AUTHENTICALLY -- real ROM code
; making real calls, driven by nothing but the frame counter -- and publishes
; counters a Mesen script and an emulated test can read.
;
; IT DOES NOT COVER THE INVALID AND OUT-OF-RANGE CASES EXHAUSTIVELY, and that
; is the right split rather than an omission. The interesting half of §6 is
; "invalid member access" and "numeric boundary values", and an authentic
; build cannot ask the ROM to do something no code in it does. Those live in
; `tests/test_emulated_party.py`, which forces the PC and is labelled
; INSTRUMENTED. What the probe carries is a SMALL authentic sample of the
; refusal paths -- enough that a build where the bounds check vanished would
; fail here too, not only under instrumentation.
;
; -----------------------------------------------------------------------------
; THE EXPECTED STATE, AND WHY IT IS COMPUTED RATHER THAN MIRRORED
;
; After setup, slot s holds character s with:
;
;   PF_HP      = PTP_HP_BASE + s          PF_LEVEL  = PTP_LEVEL_BASE + s
;   PF_MP      = PTP_MP_BASE + s          PF_STATUS = s + 1
;   PF_XP      = PTP_XP_BASE + s          (16-bit, crosses a page boundary)
;   PF_HP_MAX  = chardef_hpmax[s]         PF_MP_MAX = chardef_mpmax[s]
;   PF_ATK     = chardef_atk[s]
;
; The expected values are RECOMPUTED on every verification pass from the slot
; index and from the ROM definition tables. A probe that stashed a private
; copy of the expected state at setup time and compared against that would
; agree with itself if `party_add` and the copy were wrong in the same way --
; and they would be, because the same code would have written both. The ROM
; tables are the independent half: they come from the asset compiler.
;
; §6 also asks for independent expected values on the TEST side, and
; `tests/support.py` derives them a third time from the authored JSON.
;
; -----------------------------------------------------------------------------
; THE CANARY
;
; `ptp_canary` is written once with a fixed pattern and checked on every pass.
; It is the probe's own byte region, and because the linker places this
; module's BSS AFTER ram_world.s's, it usually lands immediately above the
; party arrays -- which makes it a direct witness to an index that ran off
; the top of `pty_mpmax_hi`.
;
; "USUALLY" IS NOT GOOD ENOUGH FOR THE REAL CLAIM, so it is not the real
; check: `tests/test_emulated_party.py` snapshots ALL of internal RAM outside
; the party block and asserts not one byte changed across a party operation.
; That oracle does not depend on where the linker put anything. The canary is
; the cheap authentic version of it, and the emulated test asserts the canary
; is in fact adjacent so that a future link order cannot quietly make this
; comment false.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_party.inc"

; EXPORTED, not .global: these are the probe's own symbols and only demo.s's
; conditional hooks and the Lua symbol prelude name them. world.inc
; deliberately does not -- HostPartyProbeIsolation asserts that, so a probe
; symbol can never become part of the engine's interface by accident.
.export ptp_init, ptp_tick
.export ptp_ok, ptp_fail, ptp_passes, ptp_setup_done, ptp_canary

; ---- the known pattern. Chosen so that no two fields of one slot and no two
; ---- slots of one field can be confused, which is what makes a swapped
; ---- index show up as a failure rather than as a coincidence.
PTP_HP_BASE     = 100
PTP_MP_BASE     = 200
PTP_XP_BASE     = 1000      ; 16-bit, and 1000..1003 straddles no page but
                            ; needs both halves -- a high byte of 3
PTP_LEVEL_BASE  = 5
PTP_CANARY      = $A5
PTP_CANARY_LEN  = 8
;: How often a full verification pass runs. Every frame would be per-frame
;: party processing, which §7 forbids introducing without a demonstrated
;: requirement -- and while this is a test-only build, a probe that dominated
;: the frame would make its own timing measurements useless. 64 frames is
;: about once a second and still gives hundreds of passes in a Mesen run.
PTP_PERIOD      = 64

.segment "BSS"

ptp_ok:         .res 2      ; checks passed, 16-bit
ptp_fail:       .res 2      ; checks failed, 16-bit
ptp_passes:     .res 1      ; completed verification passes, saturating
ptp_setup_done: .res 1
ptp_canary:     .res PTP_CANARY_LEN

.segment "WORLD2"

; -----------------------------------------------------------------------------
; ptp_pass / ptp_failed -- the two counters. 16-bit, little endian.
; -----------------------------------------------------------------------------
.proc ptp_pass
        inc ptp_ok
        bne out
        inc ptp_ok + 1
out:    rts
.endproc

.proc ptp_failed
        inc ptp_fail
        bne out
        inc ptp_fail + 1
out:    rts
.endproc

; -----------------------------------------------------------------------------
; ptp_cmp16 -- tmp0/tmp1 = expected, tmp4/tmp5 = actual (party_get's output).
; -----------------------------------------------------------------------------
.proc ptp_cmp16
        lda tmp4
        cmp tmp0
        bne bad
        lda tmp5
        cmp tmp1
        bne bad
        jmp ptp_pass
bad:    jmp ptp_failed
.endproc

; -----------------------------------------------------------------------------
; ptp_field_is -- A = field, X = slot, tmp0/tmp1 = expected.
;
; A REFUSAL IS A FAILURE here: every call this routine makes is in range, so
; carry set means the accessor refused something legal.
; -----------------------------------------------------------------------------
.proc ptp_field_is
        jsr party_get
        bcs bad
        jmp ptp_cmp16
bad:    jmp ptp_failed
.endproc

; -----------------------------------------------------------------------------
; ptp_set -- A = field, X = slot, tmp4/tmp5 = value. A refusal is a failure.
; -----------------------------------------------------------------------------
.proc ptp_set
        jsr party_put
        bcs bad
        jmp ptp_pass
bad:    jmp ptp_failed
.endproc

; -----------------------------------------------------------------------------
; ptp_refuse_get / ptp_refuse_put -- the call MUST come back with C set.
; -----------------------------------------------------------------------------
.proc ptp_refuse_get
        jsr party_get
        bcc bad
        jmp ptp_pass
bad:    jmp ptp_failed
.endproc

.proc ptp_refuse_put
        jsr party_put
        bcc bad
        jmp ptp_pass
bad:    jmp ptp_failed
.endproc

; -----------------------------------------------------------------------------
; ptp_init -- called once from world_main, AFTER party_init.
;
; Brings the party to four members and writes the known pattern. The two
; slots party_init left empty are filled here, which is what makes
; FOUR-MEMBER CAPACITY an authentically exercised property rather than an
; asserted one.
;
; Clobbers everything. Runs before the first scene load.
; -----------------------------------------------------------------------------
.proc ptp_init
        lda #0
        sta ptp_ok
        sta ptp_ok + 1
        sta ptp_fail
        sta ptp_fail + 1
        sta ptp_passes

        ; ---- the canary ----
        lda #PTP_CANARY
        ldx #PTP_CANARY_LEN - 1
:       sta ptp_canary, x
        dex
        bpl :-

        ; ---- the party_init result, before anything else touches it ----
        ; The authored roster is PTY_START_COUNT members, so the remaining
        ; slots must read PTY_EMPTY. A build whose party_clear did not run
        ; would show power-on RAM here.
        jsr party_count
        cmp #PTY_START_COUNT
        beq :+
        jsr ptp_failed
        jmp counted
:       jsr ptp_pass
counted:

        ; ---- fill the table to PTY_MAX. Slot s gets character s. ----
        lda #0
        sta cnt0                    ; the slot, in cnt0 and NOT in X: this
                                    ; loop calls party_add (CLAUDE.md §3)
add_loop:
        lda cnt0
        cmp #PTY_MAX
        bcs added
        tax
        txa                         ; character id == slot, for slots 0..3
        jsr party_add
        bcc :+
        jsr ptp_failed
        jmp next_add
:       jsr ptp_pass
next_add:
        inc cnt0
        jmp add_loop
added:
        ; FOUR MEMBERS NOW. party_add overwrote the two party_init had
        ; already placed, which is legal and is why it does not refuse an
        ; occupied slot.
        jsr party_count
        cmp #PTY_MAX
        beq :+
        jsr ptp_failed
        jmp capacity
:       jsr ptp_pass
capacity:

        ; ---- write the known pattern ----
        lda #0
        sta cnt0
set_loop:
        lda cnt0
        cmp #PTY_MAX
        bcs set_done
        tax

        lda #PTP_HP_BASE
        clc
        adc cnt0
        sta tmp4
        lda #0
        sta tmp5
        lda #PF_HP
        jsr ptp_set

        ldx cnt0
        lda #PTP_MP_BASE
        clc
        adc cnt0
        sta tmp4
        lda #0
        sta tmp5
        lda #PF_MP
        jsr ptp_set

        ldx cnt0
        lda #<PTP_XP_BASE
        clc
        adc cnt0
        sta tmp4
        lda #>PTP_XP_BASE
        adc #0                      ; the carry, for a base near a page edge
        sta tmp5
        lda #PF_XP
        jsr ptp_set

        ldx cnt0
        lda cnt0
        clc
        adc #1
        sta tmp4
        lda #0
        sta tmp5
        lda #PF_STATUS
        jsr ptp_set

        ldx cnt0
        lda #PTP_LEVEL_BASE
        clc
        adc cnt0
        sta tmp4
        lda #0
        sta tmp5
        lda #PF_LEVEL
        jsr ptp_set

        inc cnt0
        jmp set_loop
set_done:

        ; ---- a SMALL authentic sample of the refusal paths ----
        ; The exhaustive version is in tests/test_emulated_party.py, which
        ; can force the PC. These four exist so that a build whose bounds
        ; check vanished fails the AUTHENTIC qualification too.
        ldx #PTY_MAX                ; one past the last slot
        lda #PF_HP
        jsr ptp_refuse_get

        ldx #PTY_MAX
        lda #0
        sta tmp4
        sta tmp5
        lda #PF_HP
        jsr ptp_refuse_put

        ldx #0                      ; a valid slot, an invalid FIELD
        lda #PF_COUNT
        jsr ptp_refuse_get

        ldx #0                      ; a one-byte field, a value that overflows
        lda #0
        sta tmp4
        lda #1
        sta tmp5
        lda #PF_LEVEL
        jsr ptp_refuse_put

        lda #1
        sta ptp_setup_done
        rts
.endproc

; -----------------------------------------------------------------------------
; ptp_verify -- one full pass over the party, comparing against values
;               recomputed from the slot index and the ROM tables.
;
; Clobbers everything. ~40 checks.
; -----------------------------------------------------------------------------
.proc ptp_verify
        jsr party_count
        cmp #PTY_MAX
        beq :+
        jsr ptp_failed
        jmp counted
:       jsr ptp_pass
counted:

        lda #0
        sta cnt0
slot_loop:
        lda cnt0
        cmp #PTY_MAX
        ; A `bcs done` DOES NOT REACH: the loop body is nine field checks and
        ; well over 127 bytes. ca65 reports "Range error (168 not in
        ; [-128..127])", which names the distance and not the branch, so the
        ; inverted branch plus a jmp is the fix rather than reordering.
        bcc slot_body
        jmp done
slot_body:

        ; PF_ID == the slot, because slot s was given character s
        lda cnt0
        sta tmp0
        lda #0
        sta tmp1
        ldx cnt0
        lda #PF_ID
        jsr ptp_field_is

        ; PF_HP == PTP_HP_BASE + s
        lda #PTP_HP_BASE
        clc
        adc cnt0
        sta tmp0
        lda #0
        sta tmp1
        ldx cnt0
        lda #PF_HP
        jsr ptp_field_is

        ; PF_MP == PTP_MP_BASE + s
        lda #PTP_MP_BASE
        clc
        adc cnt0
        sta tmp0
        lda #0
        sta tmp1
        ldx cnt0
        lda #PF_MP
        jsr ptp_field_is

        ; PF_XP == PTP_XP_BASE + s, both halves
        lda #<PTP_XP_BASE
        clc
        adc cnt0
        sta tmp0
        lda #>PTP_XP_BASE
        adc #0
        sta tmp1
        ldx cnt0
        lda #PF_XP
        jsr ptp_field_is

        ; PF_STATUS == s + 1
        lda cnt0
        clc
        adc #1
        sta tmp0
        lda #0
        sta tmp1
        ldx cnt0
        lda #PF_STATUS
        jsr ptp_field_is

        ; PF_LEVEL == PTP_LEVEL_BASE + s
        lda #PTP_LEVEL_BASE
        clc
        adc cnt0
        sta tmp0
        lda #0
        sta tmp1
        ldx cnt0
        lda #PF_LEVEL
        jsr ptp_field_is

        ; ---- against the ROM DEFINITION, which party_add copied ----
        ; THE INDEPENDENT HALF of this verification: these come from the
        ; asset compiler, not from anything the runtime wrote.
        ldy cnt0
        lda chardef_hpmax_lo, y
        sta tmp0
        lda chardef_hpmax_hi, y
        sta tmp1
        ldx cnt0
        lda #PF_HP_MAX
        jsr ptp_field_is

        ldy cnt0
        lda chardef_mpmax_lo, y
        sta tmp0
        lda chardef_mpmax_hi, y
        sta tmp1
        ldx cnt0
        lda #PF_MP_MAX
        jsr ptp_field_is

        ldy cnt0
        lda chardef_atk, y
        sta tmp0
        lda #0
        sta tmp1
        ldx cnt0
        lda #PF_ATK
        jsr ptp_field_is

        inc cnt0
        jmp slot_loop
done:
        ; ---- the canary ----
        ldx #PTP_CANARY_LEN - 1
canary_loop:
        lda ptp_canary, x
        cmp #PTP_CANARY
        bne canary_bad
        dex
        bpl canary_loop
        jsr ptp_pass
        jmp counted2
canary_bad:
        jsr ptp_failed
counted2:
        lda ptp_passes
        cmp #$FF
        beq out
        inc ptp_passes
out:    rts
.endproc

; -----------------------------------------------------------------------------
; ptp_tick -- called once per frame from the main loop.
;
; A full pass every PTP_PERIOD frames and NOTHING on the other frames, so the
; probe cannot dominate the frame it measures. The schedule comes from
; `frame_count`, so the probe drives itself and the Mesen harness can stay in
; AUTHENTIC mode -- it needs no input at all.
;
; THIS IS WHAT MAKES PERSISTENCE ACROSS MAP TRANSITIONS OBSERVABLE: the demo
; walks the player between maps, every transition runs load_scene, and the
; next pass re-verifies the whole party. A load_scene that reset party state
; would show up as `ptp_fail` climbing immediately after a transition.
; -----------------------------------------------------------------------------
.proc ptp_tick
        lda ptp_setup_done
        beq out
        lda frame_count
        and #PTP_PERIOD - 1
        bne out
        jmp ptp_verify
out:    rts
.endproc
