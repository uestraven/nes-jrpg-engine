; -----------------------------------------------------------------------------
; battle.s -- the M2-D battle scene body.
;
; **IN A SWITCHABLE BANK.** Assignment 020 §4 asks for substantial
; battle-specific execution and resources to live in appropriate switchable
; banks, and this whole module plus its compiled resources occupies
; BATTLE_BANK. It is reached only through the qualified far-call convention;
; `BANKED_EXECUTION.md` is the ABI and `src/world/battle_entry.s` is the one
; caller.
;
; **NO MECHANIC IS IMPLEMENTED.** §14 excludes turns, initiative, damage,
; enemy AI, magic, skills, Resonance execution, status processing, rewards,
; encounter scheduling and saving. What is here is a scene: a composition, a
; navigable interface and demonstration animation playback.
;
; -----------------------------------------------------------------------------
; WHAT THIS MODULE MAY AND MAY NOT DO
;
; It runs with BATTLE_BANK in window A, so:
;
;   * its own tables are addressable with ordinary absolute addressing --
;     `world_battle.inc` pushes them into this bank, so `lda bt_party_x, x`
;     just works;
;   * the EXPLORATION TILESET IS NOT ADDRESSABLE. `column_metatile`,
;     `row_metatile`, `world_palette_at` and `player_terrain_at` all read it
;     through window A, so none of them may be called from here -- and none
;     is, because exploration is suspended;
;   * fixed-bank services -- the queue, OAM composition, the text renderer,
;     party state, the mapper -- are ordinary `jsr`. Banks 62 and 63 are
;     always mapped, which is the whole reason the convention is affordable;
;   * **IT MUST NOT CALL far_call.** §4 forbids nested far calls and
;     `BANKED_EXECUTION.md` records that nesting is designed safe and NOT
;     QUALIFIED. A host test asserts this file names no far-call symbol.
;
; -----------------------------------------------------------------------------
; THE INTERFACE, which is two far-call entry points
;
;   bt_load     compose the whole scene. Called in FORCED BLANK, once.
;   bt_update   one frame: input, the state machine, OAM composition.
;
; Both clobber A, X, Y, tmp0-tmp7, ptr, cnt0, cnt1 -- the ordinary main-thread
; scratch contract, and `battle_entry` owns them across the call.
;
; -----------------------------------------------------------------------------
; THE PER-FRAME VRAM COST IS ZERO ON ALMOST EVERY FRAME, AND THAT IS DESIGNED
;
; §10 requires the 84-byte production queue ceiling be preserved and the
; actual transfer patterns qualified. So:
;
;   * the battlefield, the interface frame, the party names and the HP/MP
;     figures are written ONCE, in forced blank, by `bt_load`;
;   * the active-character indicator, the targeting cursor and the Resonance
;     mark are SPRITES, so moving a cursor costs no VRAM at all;
;   * the only queued writes are the MESSAGE LINE and the menu cursor column,
;     and only on the frame they change.
;
; A battle frame therefore queues 0 bytes unless the Executive pressed
; something, and at most one 16-character write plus one fill when they did.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_party.inc"      ; CONSTANTS ONLY -- the tables belong to party.s
; THE FONT'S TILE BASE AND REPERTOIRE. `bt_menu_emit` forms tile indices
; directly rather than converting a string, because it assembles its field in
; `wtext_buf` -- §9 authorises no buffer of its own. Constants only; the font
; artwork belongs to wtext.s.
.include "world_text.inc"
.include "world_battle.inc"
; THE DATA HALF, AND ONLY THIS MODULE MAY INCLUDE IT.
.include "world_battle_data.inc"

; **`bt_sub_string` COMPUTES `id * 7` AS `(id << 3) - id`**, so the stride is
; baked into three instructions rather than read from the constant. Pin it:
; change the generated stride and the link fails here, which is the signal to
; change the arithmetic rather than to discover it as wrong labels.
.assert BT_ABIL_NAME_STRIDE = 7, error, "bt_sub_string open-codes a stride of 7"
; Two statements of one fact: the presentation's row count and the asset
; compiler's authoring bound.
.assert BT_SUB_COUNT = AB_PER_CHARACTER, error, "BT_SUB_COUNT must equal the compiler's AB_PER_CHARACTER"


.export bt_load, bt_update, bt_fade_apply

; ---- nametable addresses, derived from the composition contract ----
NT0                 = $2000
NT0_ATTR            = $23C0
BT_FIELD_BYTES      = BT_COLS * BT_FIELD_ROWS

; ---- 024-E-R2 §B: the enemy animation's two cadences ----
;: `anm_shake` when every enemy's artwork is intact. The same `$FF` sentinel
;: `bt_mark` uses, and for the same reason: zero is enemy 0. **`mark_draw`
;: LEFT THIS GROUP AT 026-C** -- it is a SET of drawn marks now, not a
;: name, so its empty value is zero. See `cb_initialize`.
BT_ENEMY_NONE       = $FF
; **HOLD IS NOT NONE, AND CONFLATING THEM MADE THE ENEMY FLICKER AT 30 Hz.**
; F5-PRES-001: once every struck enemy is hidden the want has nothing to
; blank, and the painter must do NOTHING -- but a want of NONE means "restore
; what is hidden", which is what ends the reaction. With one value for both,
; the blank completed, the want went NONE, the painter restored on the very
; next frame, the want went back to the enemy, and it blanked again: measured
; `q_which` alternating 01, 00, 01, 00 every frame for the whole window,
; against the approved single 12-frame absence.
BT_ENEMY_HOLD       = $FE
;: THE STRUCK ENEMY IS ABSENT WHILE `anm_timer` IS ABOVE THIS, so a damage
;: reaction is ONE long absence of 12 of the 20 hurt frames followed by 8
;: frames back in place.
BT_HURT_HIDE        = 8
;: F7-PRES-002. THE DEATH DISSOLVE'S DURATION, AND 32 RATHER THAN A ROUND 24
;: BECAUSE THE STAGE IS A SHIFT. Four stages of eight frames, so the stage is
;: `(BT_DEATH_FRAMES - anm_timer) >> 3` with no division; the delegation asks
;: for approximately 20-30 frames and 32 is the nearest figure that keeps the
;: arithmetic to three shifts. It is a multiple of 8 BY CONTRACT -- the stage
;: derivation and the stage-boundary test in `death:` both assume it -- and
;: `HostEnemyDeathAnimation` asserts that rather than leaving it to a reader.
BT_DEATH_FRAMES     = 32
;: F7-PRES-003, revised by 027-R3.1. THE READING INTERVAL BETWEEN THE DAMAGE REACTION AND THE
;: DISSOLVE -- the creature stays on screen and the damage figure stays
;: readable. **A PROVISIONAL PRESENTATION PARAMETER, NOT A LOCKED CONSTANT**:
;: 027-R3 §2 says so explicitly, so it is one number in one place and no
;: arithmetic derives anything from it. It is ONE interval per ACTION rather
;: than per casualty, because a single latch carries it -- which is what §2
;: means by not multiplying the pause by the number of defeated enemies.
;: **24 AT 027-R3.1, A HEADQUARTERS-SELECTED REFINEMENT.** 15 frames read as
;: slightly too brisk in the Executive preview; 24 is about 0.40 seconds
;: against 0.25. Nothing derives from this number -- unlike `BT_DEATH_FRAMES`,
;: which the stage arithmetic requires to be a multiple of eight -- so it is
;: one literal in one place and changing it changes only the interval.
BT_DEATH_HOLD       = 24
;: THE ACTING ENEMY PULSES ON BIT 2 OF `bt_timer` -- four frames absent, four
;: present -- and only while the countdown is in its upper half, so an attack
;: is THREE short pulses in the approach (timer 47-44, 39-36, 31-28) and a
;: steady creature through the recovery. Three fast pulses against the
;: reaction's ONE twelve-frame absence is what makes §4's
;: "distinguishable from its attacking animation" hold without a second
;: mechanism, a second timer or a byte of state: both cadences are read off
;: countdowns that already exist.
BT_ATTACK_PULSE     = $04
BT_ATTACK_FROM      = BT_ANIM_FRAMES / 2

.segment "BANK04"

; -----------------------------------------------------------------------------
; bt_load -- compose the entire battle scene. FORCED BLANK ONLY.
;
; Rendering is off and the NMI is disabled when this runs, which is what
; permits direct PPU writes at all (invariant 4) and why there is no
; `wait_frame` anywhere inside it (invariant 6).
; -----------------------------------------------------------------------------
.proc bt_load
        ; ---- NO HIGHLIGHT BEFORE VALID TURN OWNERSHIP -- M2F2-PRES-001 ----
        ; **THE DEFECT, MEASURED:** `battle_init_state` leaves `bt_actor` at 0
        ; and `bt_phase` at MENU, and the composition below draws the four
        ; names through `bt_name_emit`, which highlights the slot matching
        ; `bt_actor`. So slot 0 was highlighted in the first visible frames
        ; while `act_actor` was still `$FF` -- six visible frames per entry,
        ; recorded frame by frame -- and the highlight then jumped to whoever
        ; the scheduler actually published.
        ;
        ; **`act_actor` IS THE ONLY VALID OWNERSHIP, AND IT ALREADY SAYS SO.**
        ; `cb_recompose` sets it to `CB_EMPTY` at battle entry and on a
        ; FORMATION replacement, and writes nothing on an environment-only
        ; change. Reading it here therefore distinguishes all three cases
        ; without a flag, a timer or a byte of new state: no ownership yet ->
        ; no displayed actor; ownership intact -> leave the display alone, so
        ; an environment change does not blink the highlight off.
        ;
        ; **AND IT IS WHAT MAKES SLOT ZERO WORK.** `cb_sync_actor` requests
        ; the name redraw only when the published actor DIFFERS from
        ; `bt_actor`; with the old default of 0, a legitimate slot-0 first
        ; turn compared equal, asked for no redraw, and would have left the
        ; names drawn unhighlighted once the premature highlight was removed.
        ; The sentinel differs from every slot, so the redraw is requested for
        ; slot 0 exactly as it is for the others.
        ;
        ; `bt_actor` reaches a party array only in `bt_demo_dispatch` and the
        ; DEFEND arm, both of which run only once `cb_sync_actor` has returned
        ; carry set -- which requires a published party actor -- so the
        ; sentinel can never be used as an index.
        lda act_actor
        cmp #CB_EMPTY
        bne :+                      ; ownership stands: environment-only
        sta bt_actor                ; A = CB_EMPTY: nobody is acting yet
:
        ; ---- CHR: the battle background pair and the battle sprite unit ----
        ; R1 IS DELIBERATELY NOT TOUCHED. It holds the production font in CHR
        ; units 2-3, and §4 requires that contract preserved -- which is what
        ; lets the interface draw text inside a battle without the font being
        ; duplicated into a battle bank.
        ; **THE BACKGROUND BANK IS CHOSEN BY THE SCENE, not fixed.**
        ; 020-C §4 adopts a size hierarchy up to 80x80, and the four enemy
        ; designs do not fit one 2 KiB window between them: the three shipped
        ; sizes are 114 of 128 tiles with the shared terrain, and the 80x80
        ; major boss needs 76 on its own. §7 asks for SIMULTANEOUSLY MAPPED
        ; capacity to be the figure that binds, and a single-enemy encounter
        ; never needs the other enemies' tiles mapped -- so the compiler packs
        ; formations into windows and emits the unit each one wants.
        ;
        ; The SHARED terrain and interface tiles occupy the same indices in
        ; every bank, which is what lets one environment tile map serve every
        ; formation.
        jsr bt_scene_index
        tay
        lda bt_scene_chr, y
        ldx #0                      ; R0: background $0000-$07FF
        jsr mmc3_set_chr_reg
        ; **FOUR SPRITE UNITS, THROUGH R2-R5.** One unit held a single shared
        ; pose set; four DISTINCT character designs need 240 tiles, which is
        ; the whole 4 KiB sprite pattern table -- and MMC3's four 1 KiB
        ; sprite registers are exactly how it is reached. Consecutive units
        ; from BT_CHR_SPR_UNIT, so a tile index 0..242 addresses straight
        ; through.
        ldx #MMC3_CHR_SPR_R2
spr_bank_loop:
        txa
        sec
        sbc #MMC3_CHR_SPR_R2
        clc
        adc #BT_CHR_SPR_UNIT
        jsr mmc3_set_chr_reg        ; A = unit, X = register
        inx
        cpx #(MMC3_CHR_SPR_R2 + BT_CHR_SPR_UNITS)
        bne spr_bank_loop

        jsr bt_palettes
        jsr bt_field
        jsr bt_formation
        jsr bt_panels
        jsr bt_attrs
        jsr bt_static_text

        ; Scroll is reset explicitly. The writes above left PPUADDR pointing
        ; wherever the last one finished, and PPUADDR shares its internal
        ; register with the scroll latches -- so leaving it alone would start
        ; the frame at an arbitrary offset. The same reason load_scene does it.
        lda #0
        sta scroll_x
        sta scroll_y
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_palettes -- the environment's four background palettes and the party's
;                four sprite palettes, written directly.
;
; NOT `world_load_palettes`: that one reads the loaded MAP's palettes, which
; is exploration state. The fade level is applied the same way, so a battle
; entered through the approved fade arrives already dark and fades up.
; -----------------------------------------------------------------------------
.proc bt_palettes
        jsr bt_env_ptr              ; ptr -> bt_env_pal_<env>
        lda PPUSTATUS               ; clear the address latch
        lda #$3F
        sta PPUADDR
        lda #$00
        sta PPUADDR
        ldy #0
bg_loop:
        lda (ptr), y
        jsr fade_colour             ; the approved ramp, so entry can fade in
        sta PPUDATA
        iny
        cpy #16
        bne bg_loop

        ; Sprite palettes at $3F10. Entry 0 of each is never drawn -- sprite
        ; colour 0 is transparency -- but the PPU reads the byte and $3F10
        ; mirrors the backdrop at $3F00, so the generator writes the backdrop
        ; value there and the two cannot disagree.
        ldy #0
spr_loop:
        lda bt_sprite_pal, y
        jsr fade_colour
        sta PPUDATA
        iny
        cpy #16
        bne spr_loop
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_field -- the battlefield, 18 rows of 32 tiles, to $2000.
;
; EIGHTEEN SEPARATE WRITES OF THIRTY-TWO BYTES. `ppu_write_vram` takes an
; 8-bit count, and 576 bytes does not fit in one -- so the row is the natural
; unit, and a row is also what the composition is authored in.
; -----------------------------------------------------------------------------
.proc bt_field
        jsr bt_env_tiles_ptr        ; ptr -> bt_env_tiles_<env>
        lda #0
        sta cnt0                    ; the row
        lda #>NT0
        sta tmp0
        lda #<NT0
        sta tmp1
row_loop:
        lda #BT_COLS
        sta tmp3
        jsr ppu_write_vram          ; ptr, tmp0/tmp1, tmp3 bytes

        ; advance ptr and the VRAM address by one row
        lda ptr
        clc
        adc #BT_COLS
        sta ptr
        bcc :+
        inc ptr + 1
:       lda tmp1
        clc
        adc #BT_COLS
        sta tmp1
        bcc :+
        inc tmp0
:       inc cnt0
        lda cnt0
        cmp #BT_FIELD_ROWS
        bne row_loop
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_formation -- composite the selected enemy formation over the battlefield.
;
; ONE TILE AT A TIME, from a (col, row, tile) triple list. A formation is a
; few dozen tiles written once in forced blank, so the simplest form is the
; right one -- and writing per tile is what lets formations of different
; shapes share one code path.
;
; NO ATTRIBUTE PATCH IS NEEDED, and that is enforced at COMPILE time rather
; than assumed here: `validate_battle` refuses a formation unless every tile
; row the enemy covers is inside a band whose palette is the enemy's, and
; refuses an odd position or an odd-sized enemy. So a composited enemy can
; never share an attribute quadrant with the battlefield.
; -----------------------------------------------------------------------------
.proc bt_formation
        jsr bt_scene_ptr            ; ptr -> bt_scene_tiles_<env>_<form>
        ldy #0
        lda (ptr), y                ; the tile count
        sta cnt0
        beq done
        jsr bt_adv_ptr              ; past the count byte
tile_loop:
        ; ---- VRAM address = NT0 + row * 32 + col ----
        ; **THE CURSOR IS A 16-BIT POINTER, NOT Y, AND THAT WAS A DEFECT.**
        ; The first version walked the triples with `(ptr), y` and `iny`,
        ; which reaches 256 bytes. 020-C §4's 80x80 enemy is 10x10 tiles =
        ; 100 triples = 301 bytes, so Y wrapped at triple 85 and the loop
        ; re-read the structure FROM ITS START -- interpreting the count byte
        ; and the following triples as coordinates. Measured: 83 of 100 cells
        ; correct and 12 stray tiles on a +33-stride diagonal across the
        ; battlefield. The same 8-bit-offset class as the 128-row map limit.
        ;
        ; Advancing `ptr` instead costs a handful of cycles per tile in
        ; FORCED BLANK, once per scene load, and makes the formation size
        ; bounded by the bank rather than by an index register.
        ldy #0
        lda (ptr), y                ; col
        sta tmp6
        jsr bt_adv_ptr
        lda (ptr), y                ; row
        sta tmp7
        jsr bt_adv_ptr
        lda (ptr), y                ; tile
        sta tmp4
        jsr bt_adv_ptr

        jsr bt_cell_addr            ; tmp0/tmp1 = NT0 + row * 32 + col
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda tmp4
        sta PPUDATA

        dec cnt0
        bne tile_loop
done:   rts
.endproc

; -----------------------------------------------------------------------------
; bt_adv_ptr -- ptr += 1, sixteen bits. Clobbers A only.
;
; Exists because `(ptr), y` reaches 256 bytes and a formation's triple list
; can be longer: 020-C §4's 80x80 enemy is 301 bytes of it.
; -----------------------------------------------------------------------------
.proc bt_adv_ptr
        inc ptr
        bne :+
        inc ptr + 1
:       rts
.endproc

; -----------------------------------------------------------------------------
; bt_cell_addr   -- tmp0/tmp1 = NT0 + row * 32 + col, from tmp7 and tmp6.
; bt_cell_offset -- the same figure WITHOUT the nametable base.
;
; **BOTH DEFER TO `bt_row_addr`, WHICH ALREADY HAD THE ARITHMETIC.** The first
; draft of this pair wrote the shift chain out again and a host test caught
; the second copy within a second -- `bt_row_addr` takes the row in A and this
; pair takes it in tmp7, which is a calling convention and not a second
; algorithm. The figure is BOTH a VRAM address and an index into
; `bt_env_tiles_<env>` -- the battlefield's own nametable is laid out in the
; same row-major order -- and 024-E-R2's enemy animation needs it in both
; forms, so the offset form subtracts the base back off rather than
; recomputing it. `bt_formation` had its own inline copy and now shares this,
; which is where §6's "find the bytes rather than request them" was found.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc bt_cell_addr
        lda tmp7
        jmp bt_row_addr             ; A = row, tmp6 = column
.endproc

.proc bt_cell_offset
        jsr bt_cell_addr
        lda tmp0
        sec
        sbc #>NT0
        sta tmp0
        rts
.endproc

; -----------------------------------------------------------------------------
; 024-E-R2 §B and §C2 -- THE ENEMY ANIMATION, AND WHY IT IS TILE WORK.
;
; §4 requires that ONLY the acting enemy animate and that neighbouring enemies
; sharing a palette are not disturbed. Three mechanisms were considered and two
; were REJECTED ON MEASUREMENT rather than on taste:
;
;   * AN ATTRIBUTE TINT of the enemy's own quadrants is cheap -- 5 queue bytes
;     a byte, and `validate_battle` already guarantees every quadrant an enemy
;     covers is its own palette. It is still wrong: a composited enemy's
;     TRANSPARENT pixels are the battlefield's own, and they index the SAME
;     four entries, so recolouring the quadrant recolours the terrain inside
;     the creature's bounding box. That is 020-D's visible rectangle, which
;     the Executive rejected once already.
;   * A CHR BANK SWAP cannot be per-instance. Composited patterns are deduped
;     by resulting pattern, so the four GRUBs of formation 0 share theirs and
;     a flashed bank would flash all four.
;
; What is left is writing the enemy's own cells, and the measured cost against
; the 84-byte production budget is why `anm_epos` exists:
;
;     enemy      blank   repaint
;     GRUB        23-26      30
;     CRAWLER        48      55
;     WARDEN         68      92
;     COLOSSUS      111     134
;
; GRUB and CRAWLER fit one frame. WARDEN and COLOSSUS do not, so the paint
; RESUMES -- and both of those are SINGLE-ENEMY formations, so a partially
; painted frame cannot disturb a neighbour by construction.
;
; **THE BLANK DIRECTION NEEDS NO STAGING AND THE REPAINT DOES.** A run's
; battlefield tiles are contiguous in `bt_env_tiles_<env>`, so the queue reads
; them in place; the composited tiles are every THIRD byte of the triple list,
; so they are staged through `fade_buf`. Borrowing it is safe for the reason
; `bt_fade_apply` borrows it: exploration's fade cannot run during a battle,
; and the battle's own fades run at entry and exit, never during playback.
; -----------------------------------------------------------------------------

; -----------------------------------------------------------------------------
; bt_enemy_cells -- begin a paint pass over one enemy's composited cells.
;
;   A   the enemy's index within the formation
;
; Sets `anm_epos` to its first triple and `anm_eleft` to its cell count.
; Returns C SET and writes nothing if the index is not a member of the
; formation.
;
; **THE BOUND IS NOT DEFENSIVE DECORATION.** The range record is read with
; `(ptr), y` at `1 + count * 2 + enemy * 3`; an index past the formation would
; read the formation's NAME as a 16-bit offset and the painter would write
; whatever that addressed into the nametable. Same class as `ent_def`'s
; authored-record hazard, and bounded here because this is the one place the
; count is already in hand.
;
; Clobbers A, X, Y, ptr, tmp4-tmp7.
; -----------------------------------------------------------------------------
.proc bt_enemy_cells
        sta tmp6                    ; the enemy index
        jsr bt_form_cursor_ptr      ; ptr -> count, cursors, ranges
        ldy #0
        lda (ptr), y                ; the formation's enemy count
        cmp tmp6
        bcc reject                  ; count < index
        beq reject                  ; count = index: one past the last member
        asl a                       ; the cursor bytes, two per enemy
        sta tmp7
        lda tmp6
        asl a
        adc tmp6                    ; enemy * 3, carry clear: count * 2 < 128
        sec                         ; and the +1 for the count byte itself
        adc tmp7
        tay
        ; **THE OFFSET IS HELD IN tmp4/tmp5, NOT tmp6/tmp7, AND THAT WAS A
        ; DEFECT.** `bt_scene_index` uses tmp6 for its env * BT_FORM_COUNT
        ; product, so holding the offset there and then asking for the scene
        ; pointer destroyed its low byte. Measured: the walker started two
        ; bytes into the triple, read the TILE index as a column, and the
        ; blank wrote terrain tiles down a +33-stride diagonal across the
        ; battlefield -- the same signature `bt_formation`'s own comment
        ; records for an 8-bit cursor, from a different cause.
        lda (ptr), y                ; the triple-list offset, low
        sta tmp4
        iny
        lda (ptr), y                ; and high
        sta tmp5
        iny
        lda (ptr), y                ; the enemy's composited cell count
        sta anm_eleft
        jsr bt_scene_ptr            ; ptr -> bt_scene_tiles_<env>_<form>
        lda ptr
        clc
        adc tmp4
        sta anm_epos
        lda ptr + 1
        adc tmp5
        sta anm_epos + 1
        clc
        rts
reject:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_enemy_run -- queue ONE contiguous row-run of the enemy being painted.
;
; The direction is NOT a parameter: `anm_shake` CARRIES it in bit 7 -- set
; while a blank pass is in flight, clear once that enemy is hidden and
; whenever a repaint is in flight. One byte holds both which creature the pass
; concerns and which way it is going, so nothing extra has to survive a frame
; boundary and there is no second fact to disagree with the first.
;
; **025-B §15: THIS REPLACED A RE-READ OF `bt_enemy_want` AT COMPLETION.** The
; old form derived the direction from "intact or not", which is correct only
; while the desired state has not changed since the pass began -- a one-frame
; margin on THE WARDEN, measured. Capturing it at the start removes the
; dependency on mutable state entirely.
;
; Returns C SET when the queue refused the run -- NOTHING was painted and
; `anm_epos`/`anm_eleft` are unchanged, so the caller simply tries again on a
; later frame.
;
; Clobbers A, X, Y, ptr, tmp0-tmp7, cnt1.
; -----------------------------------------------------------------------------
.proc bt_enemy_run
        lda anm_epos
        sta tmp4
        lda anm_epos + 1
        sta tmp5                    ; (tmp4), y walks the triples
        ldy #0
        lda (tmp4), y
        sta tmp6                    ; the run's first column
        iny
        lda (tmp4), y
        sta tmp7                    ; and its row

        ; ---- how far does the run continue? ----
        ; A cell continues it when the NEXT triple is the same row and the
        ; next column. The triple list is emitted row-major within an enemy,
        ; so a run is exactly a maximal horizontal span of non-clear cells --
        ; and a CLEAR cell, being absent from the list entirely, ends one.
        ldx #1
        ldy #3
scan:   cpx anm_eleft
        beq scanned                 ; no cells of this enemy left
        txa
        clc
        adc tmp6
        cmp (tmp4), y               ; the expected next column
        bne scanned
        iny
        lda tmp7
        cmp (tmp4), y               ; still the same row
        bne scanned
        dey
        inx
        iny
        iny
        iny
        bne scan                    ; always: Y <= 3 * BT_COLS
scanned:
        stx cnt1                    ; the run length, 1..enemy width

        ; ---- F7-PRES-002: THE DISSOLVE SELECTS ROWS, AND THE RUN
        ; COALESCER IS WHY. A per-CELL dissolve would break the run
        ; machinery this painter is built on -- a run is a horizontal span
        ; of one row and becomes ONE queued command, which is what keeps a
        ; COLOSSUS affordable at all. Selecting whole rows costs one
        ; compare, leaves the coalescer untouched, and generalises to any
        ; creature height, so this is a reusable mechanism rather than a
        ; Thorn-Hare-shaped one.
        ;
        ; The rows are taken in the INTERLEAVED order `bt_death_perm` gives
        ; -- 0, 2, 1, 3 by residue mod 4 -- so a creature breaks up from
        ; alternating bands rather than being wiped from one edge. Each
        ; stage paints its own quarter and nothing restores it, so the
        ; blanked rows accumulate.
        lda anm_kind
        cmp #2
        bne paint_run
        lda #BT_DEATH_FRAMES
        sec
        sbc anm_timer
        lsr a
        lsr a
        lsr a                       ; -> the stage, 0..3
        tay                         ; the stage indexes the order
        lda tmp7                    ; this run's row
        and #3
        cmp bt_death_perm, y
        beq paint_run
        jmp advance                 ; a row this stage does not take
paint_run:

        ; ---- row * 32 + col, which is BOTH the VRAM offset and the index
        ; into `bt_env_tiles_<env>`, so it is computed once ----
        jsr bt_cell_offset
        bit anm_shake
        bpl restore                 ; bit 7 clear: an enemy is blanked and
                                    ; this pass is the repaint

        ; ---- blanking: the battlefield's own tiles, read in place ----
        jsr bt_env_tiles_ptr
        lda ptr
        clc
        adc tmp1
        sta ptr
        lda ptr + 1
        adc tmp0
        sta ptr + 1
        jmp queue

restore:
        ; ---- repainting: the composited tiles, every third byte ----
        ldx #0
        ldy #2
stage:  lda (tmp4), y
        sta fade_buf, x
        inx
        iny
        iny
        iny
        cpx cnt1
        bne stage
        lda #<fade_buf
        sta ptr
        lda #>fade_buf
        sta ptr + 1

queue:
        lda tmp0
        clc
        adc #>NT0
        sta tmp0
        lda #0
        sta tmp2                    ; a byte run, not a fill
        lda cnt1
        sta tmp3
        jsr stream_queue_bytes
        bcs refused

        ; ---- advance past the cells just painted ----
advance:
        lda cnt1
        asl a
        clc
        adc cnt1                    ; three bytes a cell, at most 3 * BT_COLS
        clc
        adc anm_epos
        sta anm_epos
        bcc :+
        inc anm_epos + 1
:       lda anm_eleft
        sec
        sbc cnt1
        sta anm_eleft
        clc
refused:
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_enemy_want -- which enemy the presentation wants absent this frame.
;
; Returns its index, or BT_ENEMY_NONE when every enemy should be intact. Both
; cadences are derived from countdowns that already exist, so there is no
; schedule to keep in step with anything.
;
; THE REACTION WINS WHEN BOTH APPLY. A struck enemy and an acting enemy cannot
; be the same combatant in one action, and showing the blow matters more than
; showing the swing.
;
; Clobbers A.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; bt_enemy_bit -- A = 1 << Y, for Y in 0..3. Y is consumed; X is preserved.
;
; **ONE DEFINITION, BECAUSE THREE SITES NEEDED IT.** The painter sets a bit
; when a blank finishes, clears one when a repaint finishes, and tests one
; before starting a blank. Three inline shift loops would be the second-copy
; shape this project has paid for five times. `combat_resolve.s` keeps its own
; because it is in BANK 5 and invariant 11 forbids the call.
; -----------------------------------------------------------------------------
.proc bt_enemy_bit
        ; **THE FOURTH AND LAST COPY OF `1 << n`.** It was a `dey`/`asl`/`bne`
        ; walk here, in `reso_bit` and in `hp_path` -- three correct copies of
        ; one trivial function across two banks that have no spare bytes, which
        ; is the second-copy shape in the one form where no copy was wrong.
        ; `bt_bit` is eight bytes of bank 6, which this milestone has over two
        ; hundred spare in, and collapsing the copies is what funded the
        ; reaction announcement.
        lda bt_bit, y
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_lowest_bit -- A = the index of A's lowest set bit. A must be non-zero.
; -----------------------------------------------------------------------------
.proc bt_lowest_bit
        ldy #0
loop:   lsr a
        bcs done
        iny
        bne loop                    ; always: a non-zero byte has a set bit
done:   tya
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_enemy_dead -- 027-C. -> A = the mask of enemy slots that are PRESENT and
;                  NOT ALIVE, which is exactly the set whose artwork must be
;                  gone. Clobbers X and Y.
;
; **DERIVED, NEVER STORED.** A defeated-enemy mask kept in a byte would go
; stale the moment a revival or a KO wrote `cb_flags` without updating it --
; the `ent_count` lesson, and the reason `party_count` is a routine. Deriving
; it also costs no RAM, which 027-A has none to spend.
;
; Both bits are tested because an ABSENT slot has LIVE *and* ALIVE clear, so
; ALIVE alone would call an empty formation slot defeated and blank tiles no
; enemy ever occupied.
; -----------------------------------------------------------------------------
.proc bt_enemy_dead
        ldy #0                      ; the mask
        ldx #0
slot:   lda cb_flags + CB_ENEMY_BASE, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        cmp #CB_F_LIVE              ; present, and not alive
        bne next
        tya
        ora bt_bit, x
        tay
next:   inx
        cpx #CB_ENEMY_MAX
        bne slot
        tya
        rts
.endproc

.proc bt_enemy_want
        ; ---- §C2: the struck enemy's damage reaction ----
        ; `bt_ehit` has been written and never read since M2-D -- "no damage
        ; reaction renders at all" is the limitation this closes. It names the
        ; struck enemy and `bt_anim_tick` already returns it to BT_NO_MARK at
        ; the end of the action.
        ;
        ; ---- 027-C: A DEFEATED ENEMY IS HIDDEN PERMANENTLY ----
        ; **THE FINAL DAMAGE REACTION *IS* THE DISAPPEARANCE.** A struck enemy
        ; is already blanked for the reaction's duration; a DEFEATED one is in
        ; both sets, so it blanks on the same frame and is simply never
        ; restored. That needs no second lifecycle, no removal queue and no new
        ; state -- the set is DERIVED from `cb_flags` every frame, so a stale
        ; mask is unrepresentable and a revival puts the artwork back for free.
        ;
        ; **THE WANT IS A SET WITH THREE CONTRIBUTORS, AND THE FIRST DRAFT OF
        ; 027-C MADE THEM ALTERNATIVES.** It tested the struck and defeated
        ; sets and branched to the attack cadence only when BOTH were empty --
        ; so one defeated creature suppressed the acting enemy's pulse for the
        ; rest of the battle, and a struck survivor in its visible tail was
        ; never restored. Measured: the acting enemy showed 0 absences during
        ; its attack and a struck enemy's cells read 'B' where 'C' was
        ; required. The three contributors are independent and are ORed:
        ;
        ;   * the DEFEATED set, every frame, for ever;
        ;   * the STRUCK set, while the reaction's hide window is open;
        ;   * the ACTING enemy, on the absent half of its attack pulse.
        ;
        ; What the painter is then told is the difference between that set and
        ; `q_which`, which is what the screen actually shows.
        ; ---- F7-PRES-001: DEATH IS NOT THE SAME EVENT AS REMOVAL ----
        ; **THE DEFEATED SET WAS WANTED FROM THE FRAME `cb_flags` LOST ALIVE,
        ; AND THAT IS DURING `do_apply` -- BEFORE PLAYBACK STARTS.** So a
        ; lethally struck creature vanished at the instant its damage was
        ; computed, and the player then watched an attack animation against an
        ; empty patch of ground with the damage feedback and the outcome line
        ; arriving after it had already gone. The Executive reported it as
        ; premature disappearance and that is exactly what it was.
        ;
        ; The required visible sequence is attack animation -> damage feedback
        ; -> disappearance -> next action or victory, and NO DELAY IS ADDED to
        ; produce it: every boundary below is an event the presentation
        ; already publishes.
        ;
        ;   * **permanence** -- a casualty that is ALREADY hidden stays
        ;     hidden, for ever, which is `D & q_which`. This is what makes the
        ;     removal permanent, and it contributes NOTHING while the creature
        ;     is still on screen;
        ;   * **the damage reaction** -- `bt_ehit` during the hide window,
        ;     which is what actually blanks a casualty, so the disappearance
        ;     and the damage feedback are THE SAME EVENT and cannot be
        ;     reordered;
        ;   * **the catch-up** -- the defeated set when no action presentation
        ;     is in progress AND no reaction is pending, which covers a death
        ;     no reaction carries. A poisoned enemy expiring at a round
        ;     boundary is the reachable case: nothing strikes it, so `bt_ehit`
        ;     never names it and the reaction never arms;
        ;   * **the attack cadence**, unchanged.
        ;
        ; **`bt_ehit` NON-ZERO IS WHAT DISTINGUISHES "THE REACTION HAS NOT
        ; ARMED YET" FROM "THERE IS NO REACTION COMING".** It is set by
        ; `do_apply` before playback and released by the reaction's own
        ; expiry, so the catch-up cannot fire in the window between the
        ; animation ending and the countdown arming.
        jsr bt_enemy_dead
        sta tmp3                    ; D, the defeated set
        and q_which
        sta tmp4                    ; permanence: a casualty already removed
        ; ---- F7-PRES-002: A CASUALTY TAKES THE NORMAL REACTION FIRST ----
        ; **THE REMOVAL AND THE DAMAGE REACTION WERE ONE EVENT AND THE
        ; EXECUTIVE SAW THE CONSEQUENCE**: a lethally struck creature blanked
        ; for the reaction and never came back, so what played was "attack,
        ; then it is gone" with no flinch -- the same feedback every surviving
        ; creature gets was missing precisely when it mattered most.
        ;
        ; So permanence is SUSPENDED while a reaction is running. During the
        ; hide window the casualty is in `bt_ehit` like any other victim and
        ; blanks with them; in the visible tail nothing wants it, so it is
        ; RESTORED exactly as a survivor is. Only once the reaction has
        ; expired does the death phase take it away for good.
        ;
        ; And while the DEATH phase runs, the dying set is wanted outright:
        ; `death:` clears its `q_which` bits at every stage boundary so the
        ; painter is asked again for the next quarter of the rows, which is
        ; what makes the dissolve progressive rather than one blank.
        lda anm_kind
        cmp #1
        beq reacting                ; the casualty reacts like a survivor
        cmp #2
        bne keep                    ; neither: permanence stands
        lda tmp3                    ; dying: the whole casualty is wanted
        sta tmp4
        bne keep                    ; always: a death phase has a casualty
reacting:
        ; **ONLY THE STRUCK CASUALTY IS SUSPENDED, NOT EVERY CASUALTY.** A
        ; first draft cleared permanence outright for the duration of any
        ; reaction, which RESTORED a creature that had already finished
        ; dissolving the moment the next attack armed one -- measured, the
        ; battlefield went `BCCC` back to `CCCC` at the enemy's counter.
        ; A creature already taken away cannot be struck again, so removing
        ; the struck set is exactly the right narrowing: `bt_ehit` names the
        ; victims of THIS action and nothing else.
        lda bt_ehit
        eor #$FF
        and tmp4
        sta tmp4
keep:
        lda bt_ehit
        bne no_catch                ; a reaction is pending or running
        lda anm_kind
        bne no_catch                ; a reaction is running
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq no_catch                ; an action is being played back
        ; **`D | (D & q_which)` IS `D`**, so the catch-up STORES rather than
        ; accumulating: three bytes, in a bank that had one spare.
        lda tmp3                    ; nothing is presenting: catch up
        sta tmp4
no_catch:
        ; **THE LATCH IS THE SIGNAL, NOT THE TIMER, AND THIS COST A WHOLE
        ; ROUND OF DIAGNOSIS.** `bt_hurt_tick` decrements `anm_timer` only
        ; while `anm_kind` is 1, so RELEASING a reaction leaves the countdown
        ; FROZEN at whatever it held -- the same property F5-PRES-002 records
        ; of a reaction armed too early. A frozen value of 9 or more then
        ; satisfied the window test on a later action, and the struck set was
        ; blanked DURING playback: measured on the rendered battlefield,
        ; enemy 0's fourteen cells replaced at playback frame 3 with
        ; `anm_kind` 0, `bt_timer` 45 and a party member acting, which looks
        ; exactly like the F7-PRES-001 defect and is a second route to it.
        ; `bt_hurt_tick` gates its own expiry on `anm_kind == 1` for the
        ; identical reason; this is the consumer side of that rule.
        lda anm_kind
        cmp #1
        bne react_done              ; no reaction is running
        ; **`anm_timer` AT OR BELOW `BT_HURT_HIDE` IS THE REACTION'S VISIBLE
        ; TAIL**, where the struck set stops counting and the creature is back
        ; in place -- the 8 frames of the 20 that follow its 12-frame absence.
        ; A CASUALTY DOES NOT COME BACK THERE: the permanence term above holds
        ; it, which is the whole distinction between a survivor and a
        ; casualty and is why the tail needs no test of its own.
        lda anm_timer
        cmp #BT_HURT_HIDE + 1
        bcc react_done
        lda bt_ehit
        ora tmp4
        sta tmp4
react_done:
        jsr bt_attack_absent        ; -> the acting enemy, or NONE
        cmp #BT_ENEMY_NONE
        beq have_set
        tay
        jsr bt_enemy_bit
        ora tmp4
        sta tmp4
have_set:
        ; ---- F5-PRES-001: THE LOWEST ENEMY WANTED AND NOT YET HIDDEN ----
        ; `q_which` is the hidden set. It is NOT a new allocation: M2-F.1
        ; declared five bytes for a queued figure write and nothing ever used
        ; this one, so it is inside the authorised overlay bytes.
        ;
        ; **ONE SUBJECT PER PASS, AND THE CADENCE IS UNTOUCHED.** The pass
        ; machinery paints a single enemy with resumption, and the approved
        ; three-pulse attack and one-absence reaction rhythms are properties
        ; of `bt_timer` and `anm_timer`, which this does not move. A struck
        ; enemy is blanked on its own frame -- 18 bytes of the 84-byte budget
        ; for a GRUB -- and once all of them are hidden they stay hidden
        ; together for the rest of the window, which is what "simultaneous"
        ; looks like on screen.
        lda q_which
        eor #$FF
        and tmp4                    ; wanted hidden AND is not yet
        beq restoring
        jmp bt_lowest_bit
restoring:
        ; **HIDDEN AND NO LONGER WANTED IS THE ONLY THING THAT RESTORES.**
        ; Returning NONE whenever there was nothing to blank is what made the
        ; enemy flicker at 30 Hz before F5-PRES-001, and with 027-C it would
        ; also put a defeated creature back: the complement is taken against
        ; the WANTED set rather than against emptiness, so the three
        ; contributors each keep their own members hidden independently.
        lda tmp4
        eor #$FF
        and q_which
        beq hold                    ; the screen matches the want: HOLD
        lda #BT_ENEMY_NONE
        rts
hold:   lda #BT_ENEMY_HOLD
        rts
.endproc

; bt_attack_absent -- the acting enemy's index while its attack pulse is in
; its ABSENT half, else BT_ENEMY_NONE. Clobbers A and Y; preserves tmp4.
.proc bt_attack_absent
        ; ---- §B: the acting enemy's attack ----
        ; **DEFEND IS NOT AN OFFENSIVE ACTION AND MUST NOT LOOK LIKE ONE.**
        ; §4 asks that an enemy's DEFEND be distinguishable, and the honest
        ; distinction is that nothing strikes: a defending creature holds
        ; still and the message line names the command. Giving it a cadence of
        ; its own would be a third rhythm for the player to learn and would
        ; read as an attack that did nothing.
        lda act_kind
        cmp #BT_CMD_DEFEND
        beq none
        lda bt_phase
        cmp #BT_PHASE_ANIM
        bne none
        lda bt_timer
        cmp #BT_ATTACK_FROM
        bcc none                    ; the recovery half: steady
        and #BT_ATTACK_PULSE
        beq none                    ; the present half of the pulse
        ; **`act_actor` IS `CB_EMPTY` BETWEEN TURNS AND $FB - 4 IS NOT AN
        ; ENEMY.** Subtracting the base leaves carry SET for $FF, so the
        ; low-side test alone would have returned $FB as an enemy index and
        ; `bt_enemy_cells` would have been handed it. Both ends.
        lda act_actor
        sec
        sbc #CB_ENEMY_BASE
        bcc none                    ; a party member is acting
        cmp #CB_ENEMY_MAX
        bcc done                    ; an enemy is acting; A is its index
none:   lda #BT_ENEMY_NONE
done:   rts
.endproc

; -----------------------------------------------------------------------------
; bt_enemy_tick -- blank and repaint ONE enemy, once per frame.
;
; **IT RUNS ONLY ON A FRAME NOTHING ELSE HAS QUEUED, AND THAT IS NOT
; POLITENESS.** `stream_queue_bytes` refuses a command WHOLE, so a paint that
; went first would push a 66-byte menu column or an 84-byte status panel over
; the budget and the REFUSAL would land on the text -- counted in
; `wtext_refused`, which the qualification asserts stays zero. Taking only
; empty frames gives the paint the whole budget and the text writers absolute
; priority, and a deferred paint costs nothing but a frame.
;
; Clobbers A, X, Y, ptr, tmp0-tmp7, cnt1.
; -----------------------------------------------------------------------------
.proc bt_enemy_tick
        lda ppubuf_len
        bne done                    ; a text update owns this frame's budget
        lda anm_eleft
        bne paint                   ; a pass is in progress; finish it
        ; ---- F5-PRES-001: BLANK WHAT IS WANTED, ELSE RESTORE WHAT IS HIDDEN
        ; **THE DECISION IS BETWEEN THE TWO MASKS NOW, NOT BETWEEN THE WANT
        ; AND ONE SUBJECT.** It compared the want against `anm_shake` -- the
        ; single hidden enemy -- and repainted the moment they differed, which
        ; is why a SET could never be held: the first enemy was blanked, the
        ; want moved to the second, and the first was restored on the next
        ; frame. Measured frame by frame, `anm_shake` went 00 then FF with
        ; `q_which` = 01 throughout, so enemy 0 was blanked and repainted
        ; inside two frames and its artwork never visibly left the screen.
        ;
        ; Two rules now: a non-NONE want starts a BLANK on that enemy unless
        ; it is already hidden; a NONE want with a non-empty hidden set starts
        ; a REPAINT of its lowest member. `anm_shake` is the subject of the
        ; pass in flight and nothing else.
        ;
        ; **THE ATTACK PULSE FALLS OUT OF THE SAME TWO RULES**, which is what
        ; leaves the protected cadence alone: its want alternates between the
        ; acting enemy and NONE, so it blanks, restores, blanks, restores --
        ; the approved three pulses, driven by `anm_timer`, which this does
        ; not move. **THE DIRECTION IS STILL CAPTURED AT PASS START** in bit 7
        ; of `anm_shake`, which is 025-B's safeguard and is unchanged.
        jsr bt_enemy_want
        cmp #BT_ENEMY_HOLD
        beq done                    ; every struck enemy is already hidden
        cmp #BT_ENEMY_NONE
        bne want_blank
        ; **RESTORE THE EXCESS, NOT THE LOWEST HIDDEN MEMBER.** 027-C: the
        ; hidden set can legitimately hold a DEFEATED enemy for the rest of
        ; the battle, so repainting `q_which`'s lowest member would put the
        ; first casualty back on screen the moment an attack pulse ended.
        ; `tmp4` is the wanted set `bt_enemy_want` just computed and nothing
        ; between the call and here touches it.
        lda tmp4
        eor #$FF
        and q_which                 ; hidden, and no longer wanted
        beq done                    ; nothing to restore
        jsr bt_lowest_bit           ; -> A = its index
        sta anm_shake               ; a REPAINT pass; bit 7 clear
        bpl begin                   ; always: 0..3
want_blank:
        sta anm_shake               ; hold the want while its bit is tested
        tay
        jsr bt_enemy_bit
        and q_which
        bne done                    ; already hidden: HOLD
        lda anm_shake
        ora #$80                    ; a BLANK pass on the wanted enemy
        sta anm_shake
        and #<~$80                  ; the plain index for bt_enemy_cells
begin:  jsr bt_enemy_cells
        bcs done                    ; not a member of this formation
paint:
        jsr bt_enemy_run
        bcs done                    ; the budget ran out; resume next frame
        lda anm_eleft
        bne paint
        ; ---- the pass completed: record what the screen now shows ----
        ; **READ FROM THE PASS, NOT FROM THE WANT.** 025-B's safeguard: bit 7
        ; was set when this pass began, so completion needs no re-read and the
        ; one-frame margin on THE WARDEN is gone rather than bounded.
        ; ONE STORE, TWO OUTCOMES. Both arms end in `sta anm_shake`, so they
        ; share it -- two bytes, which is the difference between this
        ; safeguard fitting its authorization and not.
        lda anm_shake
        bmi hidden                  ; bit 7: the BLANK finished
        ; ---- F5-PRES-001: A FINISHED REPAINT LEAVES THE HIDDEN SET ----
        tay                         ; 0..3, the repaint's own subject
        jsr bt_enemy_bit
        eor #$FF
        and q_which
        sta q_which
        lda #BT_ENEMY_NONE          ; nothing is painting any more
        bne store                   ; always: BT_ENEMY_NONE is $FF
hidden: and #<~$80                  ; that enemy is hidden; the pass is over
        ; F5-PRES-001: remember WHICH, so `bt_enemy_want` moves to the next.
        pha
        tay
        jsr bt_enemy_bit
        ora q_which
        sta q_which
        pla
store:  sta anm_shake
done:   rts
.endproc

; -----------------------------------------------------------------------------
; bt_panels -- the separator and the three interface panels, as box tiles.
;
; The message area, the command menu and the party status panel share one
; border tile set, so the three cannot drift apart visually. Rows 18..29.
; -----------------------------------------------------------------------------
.proc bt_panels
        ; The whole interface region starts as the backdrop tile, so a panel
        ; only has to draw its own border.
        lda #>(NT0 + BT_SEP_ROW * BT_COLS)
        sta tmp0
        lda #<(NT0 + BT_SEP_ROW * BT_COLS)
        sta tmp1
        lda #BT_TILE_BACKDROP
        sta tmp2
        lda #<((30 - BT_SEP_ROW) * BT_COLS)
        sta tmp3
        lda #>((30 - BT_SEP_ROW) * BT_COLS)
        sta tmp4
        jsr ppu_fill_vram

        ; ---- the message panel, rows 19..21, full width ----
        lda #BT_MSG_ROW
        sta tmp5
        lda #0
        sta tmp6                    ; left column
        lda #BT_COLS
        sta tmp7                    ; width
        lda #BT_MSG_ROWS
        jsr bt_box

        ; ---- the command panel, rows 22..29, columns 0..12 ----
        ; ONE COLUMN NARROWER SINCE BPI-001-D. Its interior is 1..11 and the
        ; menu needs 1..7, so four interior columns remain spare; the column
        ; it gave up is what makes a nine-character name fit beside unchanged
        ; four-digit HP and MP fields.
        lda #BT_UI_ROW
        sta tmp5
        lda #0
        sta tmp6
        lda #13
        sta tmp7
        lda #8
        jsr bt_box

        ; ---- the party status panel, rows 22..29, columns 13..31 ----
        lda #BT_UI_ROW
        sta tmp5
        lda #13
        sta tmp6
        lda #19
        sta tmp7
        lda #8
        jmp bt_box
.endproc

; -----------------------------------------------------------------------------
; bt_box -- draw a border box.
;   A = height in tiles, tmp5 = top row, tmp6 = left column, tmp7 = width
;
; STRAIGHT TO PPUDATA, WITH NO STAGING BUFFER, and the reason is the RAM
; ledger: §10 approved sixteen bytes of scene state and a 32-byte edge buffer
; is not among them. PPUDATA auto-increments, so a horizontal edge streams
; from one address write -- which is also fewer cycles than building a buffer
; and shipping it. This runs in forced blank, where neither matters.
;
; Clobbers A, X, tmp0, tmp1, cnt0, cnt1.
; -----------------------------------------------------------------------------
.proc bt_box
        sta cnt0                    ; the height

        ; ---- the top edge ----
        lda tmp5
        jsr bt_row_addr
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda #BT_TILE_BOX_TL
        sta PPUDATA
        ldx tmp7
        dex
        dex                         ; the interior width
:       lda #BT_TILE_BOX_T
        sta PPUDATA
        dex
        bne :-
        lda #BT_TILE_BOX_TR
        sta PPUDATA

        ; ---- the two sides, one interior row at a time ----
        lda #1
        sta cnt1
side_loop:
        lda cnt1
        clc
        adc #1
        cmp cnt0
        bcs sides_done

        lda cnt1
        clc
        adc tmp5
        jsr bt_row_addr             ; tmp0/tmp1 = the row's left cell
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda #BT_TILE_BOX_L
        sta PPUDATA

        ; the right edge is left + width - 1
        lda tmp1
        clc
        adc tmp7
        sta tmp1
        bcc :+
        inc tmp0
:       dec tmp1                    ; width >= 2, so this cannot borrow
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda #BT_TILE_BOX_R
        sta PPUDATA

        inc cnt1
        jmp side_loop
sides_done:

        ; ---- the bottom edge ----
        lda cnt0
        sec
        sbc #1
        clc
        adc tmp5
        jsr bt_row_addr
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda #BT_TILE_BOX_BL
        sta PPUDATA
        ldx tmp7
        dex
        dex
:       lda #BT_TILE_BOX_B
        sta PPUDATA
        dex
        bne :-
        lda #BT_TILE_BOX_BR
        sta PPUDATA
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_row_addr -- A = tile row, tmp6 = left column -> tmp0/tmp1 = VRAM address.
; -----------------------------------------------------------------------------
.proc bt_row_addr
        pha
        lsr a
        lsr a
        lsr a
        clc
        adc #>NT0
        sta tmp0
        pla
        asl a
        asl a
        asl a
        asl a
        asl a
        clc
        adc tmp6
        sta tmp1
        bcc :+
        inc tmp0
:       rts
.endproc

; -----------------------------------------------------------------------------
; bt_attrs -- the 64-byte attribute table.
;
; Written WHOLE rather than patched. The generator derives it from the same
; band rule `validate_battle` enforced on every tile, so the table and the
; artwork cannot disagree -- and 64 bytes in forced blank is nothing.
; -----------------------------------------------------------------------------
.proc bt_attrs
        jsr bt_env_attr_ptr
        lda #>NT0_ATTR
        sta tmp0
        lda #<NT0_ATTR
        sta tmp1
        lda #64
        sta tmp3
        jmp ppu_write_vram
.endproc

; -----------------------------------------------------------------------------
; bt_static_text -- everything written once: the command labels, the party
;                   names and their HP/MP, the environment and formation
;                   names.
;
; ALL OF IT IN FORCED BLANK, which is what keeps the per-frame VRAM cost at
; zero. `wtext_emit` takes its direct `ppu_write_vram` path while `ppu_mask`
; is zero, so none of this touches the 84-byte queue.
; -----------------------------------------------------------------------------
.proc bt_static_text
        ; ---- the six command labels ----
        ; **THE LOOP COUNTER IS IN tmp7, NOT cnt0, AND THIS HUNG THE ROM.**
        ; `wtext_cursor` stores its ROW argument in cnt0 -- TEXT_RENDERING.md
        ; §1 says so plainly -- so a loop that kept its index there had the
        ; index overwritten with a row number on the first call and never
        ; reached its terminating compare. The symptom was not a wrong label:
        ; it was `bt_load` never returning, so `ppu_render_on` never ran and
        ; the screen stayed black at fade level 4 with no sprites composed.
        ; Reading the code did not catch it; running it did.
        ;
        ; tmp7 IS THE ONE SCRATCH BYTE wtext DOES NOT TOUCH. It owns
        ; tmp0-tmp6, cnt0, cnt1 and ptr; tmp7 is free, and §10 authorises no
        ; new RAM for a loop counter.
        lda #0
        sta tmp7
cmd_loop:
        lda tmp7
        clc
        adc #BT_UI_ROW
        clc
        adc #1                      ; one row inside the panel border
        tax
        lda #BT_CMD_COL + 1
        jsr wtext_cursor
        lda tmp7
        jsr bt_cmd_string           ; ptr -> the label
        jsr wtext_write
        inc tmp7
        lda tmp7
        cmp #BT_CMD_COUNT
        bne cmd_loop

        ; ---- the command list and its cursor ----
        ; Drawn here as well as on every move and every phase change, so a
        ; freshly composed scene already shows the selection. In forced blank
        ; this takes `wtext`'s direct path and costs no queue bytes at all.
        jsr bt_menu_draw

        ; ---- the party status block ----
        jsr bt_status_all

        ; ---- the environment and formation names, in the message line ----
        jmp bt_show_env_name
.endproc

; -----------------------------------------------------------------------------
; bt_menu_draw -- the command/ability column: a cursor and six labels.
;
; **ONE LOGICAL CURSOR, 020-E §4.** The menu column is whichever list the
; current phase is choosing from, and the cursor marks the selection in it:
;
;   BT_PHASE_MENU      the six commands, cursor on bt_cmd
;   BT_PHASE_SUBMENU   the four abilities, cursor on bt_sub, rows 5-6 blank
;   anything else      the commands with NO cursor -- §4.3 and §4.6 require
;                      the menu cursor to disappear during targeting and
;                      during an action animation
;
; So there is never a menu cursor and a battlefield cursor at once, and the
; previous list's cursor cannot survive a phase change: every row is rewritten
; from `bt_phase`, `bt_cmd` and `bt_sub` alone, which makes a stale marker
; UNREPRESENTABLE at zero RAM.
;
; **THE FIELD IS SEVEN CHARACTERS AND THE QUEUE DECIDED THAT.** One cursor
; character plus a six-character label, six rows: 6 * (7 + Q_CMD_HEADER) = 66
; of the 84-byte budget. Writing the labels too -- rather than only the cursor
; column -- is what lets the ability list replace the command list in place
; without a scene reload, and it is why `bt_message` had to become deferred.
;
; Clobbers A, X, Y, tmp0-tmp7, ptr, cnt0, cnt1.
; -----------------------------------------------------------------------------
.proc bt_menu_draw
        lda #0
        sta tmp7                    ; the row, 0..BT_CMD_COUNT-1
row_loop:
        ; ---- assemble "cursor + label" into wtext_buf via a staged string --
        ; The label pointer first, because `bt_cmd_string` and friends use ptr
        ; and `wtext_cursor` must be the LAST thing before the write.
        jsr bt_menu_label           ; ptr -> the label, or the blank string
        ; ---- F5-UI-001: STAGE THE COST SUFFIX BEFORE THE CURSOR ----
        ; **`tmp0` AND `tmp1` ARE THE LIVE CURSOR BETWEEN `wtext_cursor` AND
        ; `wtext_write`, AND `bt_sub_ability` CLOBBERS `tmp5`.** Staging the
        ; suffix here, before the cursor exists, keeps the cost resolution
        ; away from the cursor bytes entirely rather than relying on which
        ; scratch each routine happens to touch.
        jsr bt_menu_cost
        lda tmp7
        clc
        adc #BT_UI_ROW
        clc
        adc #1                      ; one row inside the panel border
        tax
        lda #BT_MENU_COL
        jsr wtext_cursor
        jsr bt_menu_emit
        inc tmp7
        lda tmp7
        cmp #BT_CMD_COUNT
        bne row_loop
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_menu_label -- tmp7 = row -> ptr = the label for it in the current phase.
; -----------------------------------------------------------------------------
.proc bt_menu_label
        lda bt_phase
        cmp #BT_PHASE_SUBMENU
        beq ability
        ; 026-G-R1: the row's command, which a compacted menu makes different
        ; from the row. `bt_cmd_string` blanks BT_CMD_NONE, so a character
        ; with fewer commands leaves its tail rows clear rather than repeating
        ; the last label.
        lda tmp7
        jsr bt_row_cmd
        jmp bt_cmd_string
ability:
        ; **NO ROW BOUND HERE ANY MORE.** `bt_sub_string` blanks whenever
        ; `bt_sub_ability` returns AB_EMPTY, and a filtered walk returns that
        ; for any row past the category's own count -- including rows 4 and 5,
        ; which are past the array. The compare and the duplicate blank block
        ; were fourteen bytes saying what the resolver already says.
        lda tmp7
        jmp bt_sub_string
.endproc

; -----------------------------------------------------------------------------
; bt_menu_emit -- write "<cursor><label>" as one BT_MENU_FIELD-wide field.
;
; ONE WRITE PER ROW, not two: two writes per row would be
; 6 * 2 * (payload + Q_CMD_HEADER) and far over the 84-byte budget.
;
; **THE FIELD IS ASSEMBLED IN `wtext_buf` AND NOT IN A BUFFER OF ITS OWN**,
; because §9 authorises no additional internal RAM. `wtext_emit` writes
; `wtext_buf` through the budgeted path already -- it is what `wtext_write`
; and `wtext_dec` both end with -- so the only difference here is that the
; TILE INDICES are formed directly instead of by converting a string. The
; buffer is 16 bytes and the field is 7.
;
; A label is ASCII 32-94 by construction: the asset compiler refuses a
; command or ability name outside the font's repertoire, and a host test
; asserts the literals here are inside it. So the conversion is unconditional
; rather than range-checked, and that is a documented assumption rather than
; an oversight.
; -----------------------------------------------------------------------------
.proc bt_menu_emit
        ; ---- the cursor character ----
        jsr bt_menu_selected
        bcc not_here
        lda #(WTEXT_TILE_BASE + ('>' - WTEXT_FIRST_CHAR))
        jmp store_cursor
not_here:
        lda #WTEXT_TILE_BASE        ; ' ' is the font's first glyph
store_cursor:
        sta wtext_buf

        ; ---- the label, padded with spaces ----
        ldy #0
copy:
        lda (ptr), y
        beq pad
        sec
        sbc #WTEXT_FIRST_CHAR
        clc
        adc #WTEXT_TILE_BASE
        sta wtext_buf + 1, y
        iny
        cpy #(BT_MENU_LABEL - 1)
        bne copy
        jmp emit
pad:
        lda #WTEXT_TILE_BASE
pad_loop:
        sta wtext_buf + 1, y
        iny
        cpy #(BT_MENU_LABEL - 1)
        bne pad_loop
emit:
        ; **THE COST SUFFIX IS ALREADY IN `wtext_buf + BT_MENU_LABEL`**,
        ; staged by `bt_menu_cost` BEFORE `wtext_cursor` ran -- see
        ; `bt_menu_draw`. The label occupies buf+1..buf+6 and the suffix
        ; buf+7..buf+9, so the two never overlap and the row is one write.
        lda #BT_MENU_FIELD
        sta tmp3
        jmp wtext_emit
.endproc

; -----------------------------------------------------------------------------
; bt_menu_cost -- stage tmp7's three-character resource-cost suffix.
;
; F5-UI-001, rewritten by 025-G. Writes `wtext_buf + BT_MENU_LABEL` ..
; `+ BT_MENU_FIELD - 1` and nothing else, so `bt_menu_emit` can write the
; whole row as one command.
;
; **IT COPIES; IT DOES NOT CONVERT, AND THAT IS WHAT LIFTED THE ONE-DIGIT
; RESTRICTION.** F5-UI-001 added the authored amount to the `'0'` glyph, so
; 10 rendered as the glyph after `'9'` and the asset compiler had to refuse
; any amount over 9. `bt_abil_cost` now holds the three TILE INDICES the row
; shows, rendered by `cost_suffix` at build time, where the layout rule can
; also refuse an amount that does not fit: two digits collapse `MP` to `M`
; inside the same three characters, so no field widened and no queue byte
; moved. The bound is 99.
;
; **THE LIVE CHARGE COUNT IS THE ONE THING BUILD TIME CANNOT KNOW**, because
; it is what is LEFT rather than what was authored -- a figure that did not
; count down would tell the player a spent ability is still available. The
; authored bytes are `x??`, and the two digits come from
; `bt_charge_digits`, two per nibble value, so this stays a copy. `x??` on
; screen means the lookup did not run, which is visibly wrong rather than
; plausibly blank.
;
; The nibble selection repeats `abil_limit_nibble`'s arithmetic rather than
; calling it: that routine is in BANK05 and invariant 11 forbids the call.
; Both sites read the same `bt_abil_cslot`.
;
; Clobbers A, X, Y, tmp5 and tmp6. Must run BEFORE `wtext_cursor`.
; -----------------------------------------------------------------------------
.proc bt_menu_cost
        ; ---- blank by default, which is also a command row ----
        lda #WTEXT_TILE_BASE
        sta wtext_buf + BT_MENU_LABEL
        sta wtext_buf + BT_MENU_LABEL + 1
        sta wtext_buf + BT_MENU_LABEL + 2
        lda bt_phase
        cmp #BT_PHASE_SUBMENU
        bne done                    ; a command row has no resource cost
        lda tmp7                    ; the resolver blanks a row past the
        jsr bt_sub_ability          ; category's count, including rows 4-5
        cmp #AB_EMPTY
        beq done

        ; ---- the authored three, at id * 3 = (id << 1) + id ----
        sta tmp6                    ; the ability id, kept for the tables
        asl a
        clc
        adc tmp6
        tay
        lda bt_abil_cost, y
        sta wtext_buf + BT_MENU_LABEL
        lda bt_abil_cost + 1, y
        sta wtext_buf + BT_MENU_LABEL + 1
        lda bt_abil_cost + 2, y
        sta wtext_buf + BT_MENU_LABEL + 2

        ; ---- a limited-use row shows what is LEFT ----
        ldy tmp6
        lda bt_abil_ckind, y
        cmp #CK_LIMITED
        bne done
        ldx act_actor
        cpx #PTY_MAX
        bcs done                    ; no acting member: the `x??` stands
        lda bt_abil_cslot, y
        bne high
        lda cb_limit, x
        and #$0F
        jmp charges
high:
        lda cb_limit, x
        lsr a
        lsr a
        lsr a
        lsr a
charges:
        asl a                       ; two digit bytes per nibble value
        tay
        lda bt_charge_digits, y
        sta wtext_buf + BT_MENU_LABEL + 1
        lda bt_charge_digits + 1, y
        sta wtext_buf + BT_MENU_LABEL + 2
done:   rts
.endproc


; -----------------------------------------------------------------------------
; bt_menu_selected -- carry set if tmp7 is the selected row of this phase.
;
; **NO CURSOR OUTSIDE A MENU PHASE.** §4.3 and §4.6: while a battlefield
; cursor is up, or an animation is playing, the menu has none.
; -----------------------------------------------------------------------------
.proc bt_menu_selected
        lda bt_phase
        cmp #BT_PHASE_MENU
        beq on_cmd
        cmp #BT_PHASE_SUBMENU
        beq on_sub
        clc
        rts
on_cmd:
        ; 026-G-R1: the cursor sits on the row whose COMMAND is selected, not
        ; on row `bt_cmd` -- a compacted menu moves DEFEND up to row 1 for a
        ; character with no magic, and comparing the row against the identity
        ; would mark the wrong row or none at all.
        lda tmp7
        jsr bt_row_cmd
        cmp bt_cmd
        beq yes
        clc
        rts
on_sub:
        lda bt_sub
compare:
        cmp tmp7
        beq yes
        clc
        rts
yes:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_status_all -- four lines of NAME / HP / MP, read from PARTY STATE.
;
; §9 requires the displayed names and statistics come from the existing
; party-state system, and they do: `party_get` is the only source, and this
; module never calls `party_put`.
;
; TWO WRITES PER LINE, NOT ONE. A line is NAME (up to 8) + space + five HP
; digits + '/' + five more, which is 20 characters against WTEXT_MAX of 16 --
; so the name and the figures are separate writes. BATTLE_SCENE.md §4 carries
; that arithmetic.
; -----------------------------------------------------------------------------
.proc bt_status_all
        ; **NAME, HP AND MP -- 020-C §6 RESTORES THE APPROVED SCOPE.** M2-D
        ; drew the name and HP only, and `BATTLE_SCENE.md` described that as
        ; the design; §6 requires the approved interface restored rather than
        ; the document reduced to match it, so the reconciliation is here and
        ; the limitation that remains is reported rather than hidden.
        ;
        ; THE ARITHMETIC, and it is exact. **BPI-001-D WIDENED THIS AND THE
        ; FIGURES BELOW WERE 020-C's.** The command panel had five unused
        ; interior columns, so its border moved from 14 to 13 and this
        ; panel's interior became SEVENTEEN columns, 14-30, which is what
        ; lets CELESTINA be written in full:
        ;
        ;   name   14..22   nine characters
        ;   HP     23..26   four digits
        ;   MP     27..30   four digits
        ;
        ; The three spans TILE the interior exactly, which
        ; `HostBattlePanelMirror` asserts from the constants rather than from
        ; a literal total.
        ;
        ; Three writes, not one: WTEXT_MAX is 16 and the fields are not
        ; adjacent. **FOUR DIGITS, NOT FIVE** -- `wtext_dec16`'s five would
        ; not fit twice beside a name -- so `wtext_dec` is called with
        ; BT_PANEL_DIGITS in cnt1, and the asset compiler refuses a character
        ; whose maximum HP or MP exceeds 9999 because a value too wide for the
        ; field renders WRONG rather than clipping.
        ;
        ; **ONE ROW PER MEMBER, AND ROW 30 IS WHY.** Two rows per member needs
        ; rows 23..30 and row 30 is the ATTRIBUTE TABLE -- `wtext_check`
        ; refused slot 3's second line as a caller bug, exactly as it should,
        ; and the symptom was wtext_bad = 2 with the last member's figures
        ; missing. The header takes row 23 and the four members rows 24..27,
        ; which is six of the panel's six interior rows with two to spare.
        ;
        ; §9 requires the displayed names and statistics come from the
        ; existing party-state system, and the NAME and MP still do -- this
        ; module never calls `party_put`. **HP NO LONGER DOES, AND 024-E-R1
        ; IS WHY**: `party_get(PF_HP)` is the persistent copy no battle
        ; writes, so the panel showed pre-battle HP while the resolver
        ; damaged the combatant. See the HP block below.

        ; ---- the column header, so two bare figures are not ambiguous ----
        ldx #BT_UI_ROW + 1
        lda #BT_PANEL_HP_COL + BT_PANEL_DIGITS - 2
        jsr wtext_cursor
        lda #<bt_str_hp
        sta ptr
        lda #>bt_str_hp
        sta ptr + 1
        jsr wtext_write
        ldx #BT_UI_ROW + 1
        lda #BT_PANEL_MP_COL + BT_PANEL_DIGITS - 2
        jsr wtext_cursor
        lda #<bt_str_mp
        sta ptr
        lda #>bt_str_mp
        sta ptr + 1
        jsr wtext_write

        lda #0
        sta tmp7                    ; the party slot
slot_loop:
        ldx tmp7
        lda pty_id, x
        cmp #PTY_EMPTY
        beq next_slot               ; an empty slot draws nothing

        ; ---- the name and HP, through the ONE shared sequence ----
        ; ---- HP COMES FROM THE AUTHORITATIVE COMBATANT STATE ----
        ; **THIS READ `party_get(PF_HP)` AND THAT IS WHY THE EXECUTIVE SAW
        ; PARTY HP NEVER DECREASE.** `PF_HP` is `pty_hp_*`, the PERSISTENT
        ; party HP, and no battle writes it -- the resolver damages
        ; `cb_hp_*`, the battle-scoped copy `cb_initialize` seeds from it.
        ; The comment that stood here said "from PARTY STATE and nowhere
        ; else", and that was correct for as long as NOTHING CHANGED HP
        ; DURING A BATTLE. M2-F.4 made combatant HP fall, and the panel went
        ; on displaying the pre-battle figure.
        ;
        ; Measured on the rejected candidate `9637197f...`: six damaging
        ; attacks, `cb_hp` decreased six times -- member 1 from 34 to 22 --
        ; and the rendered digits changed ZERO times. The qualification that
        ; passed read `cb_hp_*` and never the screen.
        ;
        ; **THIS IS NOT A WRITE-BACK.** 024-E-R1 §3 forbids permanent
        ; battle-to-party write-back as a workaround and nothing here writes
        ; `pty_hp_*`: the panel simply displays the authoritative value while
        ; a battle owns it. `pty_hpmax_*` is still the maximum, because a
        ; battle does not change it.
        jsr bt_name_and_hp

        ; ---- MP, FROM THE BATTLE-LOCAL POOL, FOR THE HP REASON ----
        ; **THIS READ `party_get(PF_MP)` AND THE COMMENT SAID "which a battle
        ; does not change".** That was true until 025-C gave abilities real MP
        ; costs: `abil_pay` deducts from `cb_mp_*`, the battle-local copy
        ; `init_party_mp` seeds from the persistent pool, and nothing writes
        ; `pty_mp_*` during a battle. Reading the persistent field would have
        ; shown the pre-battle figure for the whole fight -- the EXACT defect
        ; 024-E-R1 found in the HP field, which the panel displayed unchanged
        ; through six damaging attacks.
        ;
        ; The lesson generalises: **when a battle-local copy of a persistent
        ; field appears, every display of that field is a candidate defect.**
        ; This one was found by looking for it rather than by playing.
        jsr bt_status_row
        lda #BT_PANEL_MP_COL
        jsr wtext_cursor
        ldx tmp7
        jsr bt_mp_emit

next_slot:
        inc tmp7
        lda tmp7
        cmp #PTY_MAX
        bne slot_loop
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_status_row -- X = the text row of party slot tmp7.
;
; One row per member, starting one row inside the panel border.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; bt_name_emit -- write the name at ptr, in the highlight set if tmp7 is the
;                 acting member.
;
; **020-E.1 §2's ACTIVE-CHARACTER IDENTIFICATION.** A different colour INDEX
; in the same palette, not a different palette: the four member rows are tile
; rows 24-27 and an attribute quadrant is TWO tile rows, so quadrant 24-25
; covers ROWAN *and* SABLE. Changing a quadrant's palette to highlight one
; name would recolour the one below it, which §2 forbids. An alternate glyph
; set changes only the TILE INDEX, so no attribute byte moves at all.
;
; THE HP AND MP FIGURES ARE NOT HIGHLIGHTED -- §2 requires they stay in their
; standard colours -- and they are written by their own calls, which use the
; normal set.
;
; THE HIGHLIGHT IS CLEARED WHEN NO MEMBER IS ACTING: `bt_highlight_on` is
; false outside a running battle phase, so every name goes out in the normal
; set and nothing is left yellow.
; -----------------------------------------------------------------------------
.proc bt_name_emit
        jsr bt_highlight_on
        beq plain
        ; ---- 024-E-R2 §3 A2: THE R1 TARGET HIGHLIGHT IS WITHDRAWN ----
        ; R1 pointed the highlight at `act_target` during an enemy action,
        ; because `bt_actor` is stale then and was marking a member doing
        ; nothing. **HEADQUARTERS HAS RULED THAT A WORSE ANSWER**: A2 forbids
        ; highlighting a party member during an enemy attack as a substitute
        ; for an impact animation, and C1 supplies the impact reaction the
        ; highlight was standing in for.
        ;
        ; The stale-actor problem it was solving is now solved at the source:
        ; `bt_highlight_on` returns false unless a party actor OWNS an
        ; interactive turn, so there is no enemy-turn frame in which any name
        ; is highlighted at all.
        ldx bt_actor
        cpx tmp7
        bne plain
        jmp wtext_write_alt
plain:
        jmp wtext_write
.endproc

; -----------------------------------------------------------------------------
; bt_highlight_on -- Z CLEAR while a party member is acting.
;
; §2: maintain the highlight through command, ability and target selection,
; and clear it when no member is active. The animation is kept too -- a member
; IS acting then, and it is the same member.
; -----------------------------------------------------------------------------
.proc bt_highlight_on
        ; ---- 024-E-R2 §3 A2: OWNERSHIP, NOT THE PHASE ----
        ; **THE PHASE TEST HIGHLIGHTED A MEMBER WHO OWNED NOTHING.** It
        ; answered yes for MENU through ANIM, which includes the frames before
        ; any actor is published, every frame of an ENEMY turn, the playback
        ; of any action and the whole outcome reading hold. §3's table permits
        ; the highlight in exactly two states -- an owned party command turn,
        ; and that member's ability or target selection -- and A2 forbids it
        ; during unfinished playback or the hold.
        ;
        ; So this is the SCHEDULER's verdict, which A1 requires be
        ; authoritative: stage ACTIVE, the published actor a party member, no
        ; action in flight, and an interactive phase. It is deliberately the
        ; same set of tests `cb_sync_actor` uses to authorise input -- the
        ; highlight marks the member whose command is being requested, so it
        ; must agree with whether a command can be given at all.
        lda act_stage
        bne no                      ; playback or the reading hold
        lda cb_turn
        and #CB_STAGE_MASK
        cmp #CB_STAGE_ACTIVE
        bne no                      ; initiative, selection, or a hold
        lda act_actor
        cmp #PTY_MAX
        bcs no                      ; CB_EMPTY, or an ENEMY owns the turn
        lda bt_phase
        cmp #BT_PHASE_MENU
        bcc no
        cmp #BT_PHASE_ANIM
        bcs no                      ; MENU, SUBMENU, TARGET only
        lda #1
        rts
no:
        lda #0
        rts
.endproc

.proc bt_status_row
        lda tmp7
        clc
        adc #BT_UI_ROW
        clc
        adc #2                      ; row 23 is the HP/MP header
        tax
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_update -- one frame of the battle scene.
;
; Input, then the state machine, then OAM composition. The composition is
; LAST for the reason the exploration loop composes last: everything above it
; decides where things are.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; `bt_ready_offset` WAS HERE, AND 022-E.7 §5 DELETED IT RATHER THAN LEAVING IT
; DORMANT.
;
; It answered "should the acting member stand forward?" -- Z clear in the
; command, ability and target phases, Z set during the animation and the
; entry/exit. Its only caller was `bt_compose`, which no longer applies an
; automatic displacement at all, so retaining the predicate would have left a
; routine nothing calls and a behaviour nothing performs. §4 prefers
; eliminating redundant instructions over dormant behaviour or a configuration
; switch, and this is that preference applied.
;
; **THE PHASE TABLE IT ENCODED IS NOT LOST, BECAUSE THE ANIMATION NEVER USED
; IT.** `bt_adv` is zero outside a playback -- `battle_entry.s` clears it and
; `bt_anim_tick` returns it to zero -- so the acting member sits at its
; authored position in every selection phase without any predicate deciding
; so.
; -----------------------------------------------------------------------------

.proc bt_update

        ; ---- THE SCHEDULED ACTOR DRIVES THE INHERITED INTERFACE ----
        ; `cb_sync_actor` publishes the scheduled actor into `bt_actor` --
        ; which is what the inherited name highlight and ready displacement
        ; already read, so the visible acting member is the scheduled one at
        ; ZERO additional presentation state -- and returns C SET only when an
        ; ELIGIBLE SCHEDULED PARTY ACTOR OWNS AN INTERACTIVE PHASE.
        ;
        ; **THAT CARRY IS THE INPUT-OWNERSHIP BOUNDARY (P02).** Without it
        ; `bt_input` stays reachable during ROUND_INIT, ROUND_ROLL, ROUND_SORT,
        ; TURN_SELECT, an enemy placeholder turn, the no-eligible-combatant
        ; hold and every entry, exit and maintenance transition -- so a
        ; confirmation in any of those could move `bt_cmd`, open a submenu, or
        ; reach `bt_command_chosen` and start an animation with no authorized
        ; actor. Measured on the ungated build: `bt_input` REACHED while
        ; unowned, with the gate observing stage $10 and `act_actor` $FF.
        ;
        ; **IT IS NOT A SECOND INPUT CONTROLLER** -- 022-E.1 §5 rejected one.
        ; `bt_input` keeps every responsibility it has: the command menu, the
        ; ability submenus, target selection, cancellation and playback
        ; isolation. What the unowned branch honours is the diagnostic exit
        ; ALONE, which the lifecycle contract requires work from any phase.
        ; One comparison and one store, not a parallel input machine.
        ; ---- 023-C.2: PLAYBACK BEGINS WHEN RESOLUTION IS READY ----
        ; **THE FIRST VERSION HAD NO CALLER FOR THIS.** `bt_begin_anim` was
        ; gated on ACT_STAGE_READY but its only call site was the request
        ; path, which runs BEFORE validation -- so the gate refused, and by
        ; the time bank 5 published READY nothing asked again. Measured: 40
        ; frames at phase TARGET with stage READY and act_committed 1, an
        ; action resolved and never played back.
        lda act_stage
        cmp #ACT_STAGE_READY
        bne not_ready
        jsr bt_begin_anim
not_ready:
        jsr cb_sync_actor
        bcs ordinary_input
        ; ---- DIAGNOSTIC TRANSITION AUTHORITY, NOT COMMAND AUTHORITY ----
        ; 022-E.2-R §4.1 separates the two. An unowned scheduler phase may
        ; still accept the three approved DIAGNOSTIC transitions -- START,
        ; SELECT and B + SELECT -- and may not accept a command, open a
        ; submenu, move a cursor or publish a combatant.
        ;
        ; `cb_diag_request` enforces the activation matrix itself, including
        ; the rows where nothing new is activated: it acts only while
        ; `bt_phase` is MENU, which is the phase every scheduler stage runs
        ; in, so playback, entry, exit and forced-blank maintenance are
        ; untouched and SELECT is never intercepted during target selection.
        jsr cb_diag_request
        jmp after_input
ordinary_input:
        jsr bt_input
after_input:
        ; ---- ONE LOGICAL ITERATION CONSUMES AT MOST ONE EDGE (P03) ----
        ; `pad1_new` is recomputed once per NMI and therefore stays set for a
        ; whole video frame, while the battle loop may complete more than one
        ; logical iteration within one frame. Measured on the gated build
        ; before this clear existed: at TURN_SELECT with no actor one
        ; iteration refused the press, the conditional dispatch then published
        ; actor 3, and A LATER ITERATION IN THE SAME FRAME accepted the
        ; still-live edge -- `bt_phase` went MENU -> TARGET on a turn the
        ; player pressed A before anyone owned.
        ;
        ; It is placed on the COMMON path, so an ACCEPTED edge is consumed
        ; exactly as a refused one is: an accepted press advancing two phases
        ; in one frame is the same defect wearing the other outcome.
        ;
        ; **IT ADDS NO STORAGE AND CANNOT LEAK INTO EXPLORATION.**
        ; `input_poll` rewrites `pad1_new` from `pad1` and `pad1_prev` on the
        ; next NMI, so the clear reaches only consumers later in the same
        ; frame; and `bt_update` runs only while `battle_enter` owns the
        ; machine, where `handle_input` is not called at all.
        lda #0
        sta pad1_new
        ; **CONSUME BT_F_CURSOR.** It is set by every cursor move and, until
        ; the Executive playtest, was read by nothing -- the menu moved and
        ; the screen did not. Cleared before the draw so a refused queue write
        ; is not retried forever against a budget that is never going to free
        ; up within the frame; 30 bytes of 84 cannot be refused in practice.
        ; **AT MOST ONE QUEUED TEXT WRITE PER FRAME, AND THE BUDGET DECIDED
        ; IT.** The menu column costs 66 of the 84 bytes and a message line
        ; costs 30; together they are 96 and `stream_queue_bytes` would refuse
        ; one WHOLE, leaving the display wrong and `wtext_refused` non-zero.
        ; So the menu goes first -- it is what the player is looking at -- and
        ; a pending message waits one frame.
        ;
        ; **024-E-R2 PUT THE NAMES AHEAD OF THE MENU, AND A GATE TEST MEASURED
        ; WHY.** `bt_begin_anim` dirties the menu column on the same frame
        ; `cb_sync_actor` clears the highlight, so with the menu first the
        ; names waited a frame and the STALE HIGHLIGHT survived TWO frames --
        ; `test_the_highlight_in_the_nametable_follows_the_scheduled_actor`
        ; allows the one-frame queue lag and no more, and it was right to.
        ; Both orders cost exactly one frame of one indicator; a name
        ; highlighted on a member who is not acting is a WRONG statement,
        ; while the menu cursor lingering one extra frame at the start of
        ; playback is a late one. Wrong is worse than late.
        ;
        ; **"AT MOST ONE PER FRAME" IS TRUE OF THIS CHAIN AND NOT OF THE
        ; FRAME.** `battle_frame` may complete more than one logical iteration
        ; inside one video frame -- EX11 measured 37 of 240 at two -- so the
        ; chain can run twice before the NMI drains anything, and the second
        ; run would add its command to the first's `ppubuf_len`. A zero
        ; `ppubuf_len` is the precise condition: this chain owns the whole
        ; budget or it waits, and the dirty bit is still set so the write
        ; happens on the next iteration.
        ;
        ; It is NOT the enemy animation's gate by coincidence -- both are the
        ; same statement, that one producer at a time may spend an 84-byte
        ; frame budget `stream_queue_bytes` refuses to split. This guard is
        ; structural: 024-E-R2 measured **19 refusals in 900 frames** and the
        ; cause turned out to be `cb_sync_actor`'s ordering rather than two
        ; iterations, so the guard alone did not change the count. It is
        ; retained because the iteration fact is real and the next producer
        ; should not have to rediscover it.
        lda ppubuf_len
        bne drawn
        lda bt_flags
        and #BT_F_NAMES
        beq try_cursor
        lda bt_flags
        and #<~BT_F_NAMES
        sta bt_flags
        jsr bt_names_draw
        jmp drawn
try_cursor:
        lda bt_flags
        and #BT_F_CURSOR
        beq try_message
        lda bt_flags
        and #<~BT_F_CURSOR
        sta bt_flags
        jsr bt_menu_draw
        jmp drawn
try_message:
        lda bt_flags
        and #BT_F_MSG
        beq try_mp
        lda bt_flags
        and #<~BT_F_MSG
        sta bt_flags
        ; ---- 025-C: AN OUTCOME MEANS A COST MAY HAVE BEEN PAID ----
        ; **THE MP FIELD HAD NO PRODUCER AND WENT STALE THE MOMENT ABILITIES
        ; ACQUIRED COSTS.** Measured by the `world-abilities` Mesen item, which
        ; decodes the field out of the nametable: MP fell from 999 to 995 and
        ; the panel rendered 999. That is 024-E-R1's defect reached from the
        ; other side -- there it was HP, displayed from the persistent copy
        ; through six damaging attacks.
        ;
        ; The outcome publication is the one event that follows every resolved
        ; action, so it is where the refresh is requested.
        lda #PTY_MAX
        sta q_pending
        jsr bt_message_write
        jmp drawn
try_mp:
        ; ---- ONE MP FIELD PER FRAME, COUNTED DOWN IN `q_pending` ----
        ; **FOUR FIELDS IN ONE FRAME WOULD NOT FIT.** `bt_names_draw` already
        ; spends the whole 84-byte budget on four names and four HP figures
        ; (4 x (9 + 4) + 4 x (4 + 4) = 84, exactly), so four more 8-byte MP
        ; fields would be refused WHOLE and the panel would silently keep the
        ; old digits -- `stream_queue_bytes` refuses a command entire rather
        ; than truncating it.
        ;
        ; **`q_pending` IS NOT A NEW ALLOCATION.** M2-F.1 declared five bytes
        ; for a queued figure write and nothing ever used them --
        ; `cb_initialize` zeroes them and that was the whole of their traffic.
        ; It is inside the 246 bytes 025-B authorised, so this is a declared
        ; byte finally doing its declared job rather than a draw against the
        ; 42 protected spare. The countdown doubles as the slot index, so
        ; `q_which` stays unused and no second byte is needed.
        lda q_pending
        beq drawn
        sec
        sbc #1
        sta q_pending
        ; **THE COUNTDOWN IS BOUNDED BEFORE IT BECOMES A ROW, AND THE OVERLAY
        ; FIXTURE IS WHY.** `overlay_probe` writes $00, $FF, $AA, $55 and an
        ; address-dependent pattern over all 288 overlay bytes every battle
        ; frame, `q_pending` among them -- so the decremented value arrives as
        ; 169 or 254 rather than 0..3. `bt_status_row` turned that into a text
        ; row far outside the nametable and `wtext_cursor` refused it, exactly
        ; as it should: measured **153 counted caller bugs** in `wtext_bad` on
        ; the fixture, against a required zero.
        ;
        ; The production engine only ever stores `PTY_MAX` here, so the value
        ; cannot be out of range in the shipped build -- which is precisely
        ; the kind of "cannot happen" a corrupted-overlay fixture exists to
        ; disbelieve. It is REFUSED rather than masked: `and #3` would map any
        ; byte into the slot space and accept a corrupt countdown silently,
        ; and CLAUDE.md records that a mask is not a bounds check.
        cmp #PTY_MAX
        bcs drawn
        sta tmp7                ; the slot this frame rewrites; `bt_status_row`
        tax                     ;   reads it there, and `wtext` never touches
        lda pty_id, x           ;   tmp7 -- it owns tmp0/tmp1 and cnt0/cnt1
        cmp #PTY_EMPTY
        beq drawn               ; an empty slot has no field to rewrite
        jsr bt_status_row
        lda #BT_PANEL_MP_COL
        jsr wtext_cursor
        ldx tmp7
        jsr bt_mp_emit
drawn:
        jsr bt_anim_tick
        ; ---- 024-E-R2 §B and §C2: the enemy's own artwork animates ----
        ; AFTER every text writer and after `bt_anim_tick`, which can clear
        ; the message line itself. `bt_enemy_tick` takes only a frame on which
        ; `ppubuf_len` is still zero, so the text never loses a refusal to it.
        jsr bt_enemy_tick
        jsr bt_compose
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_input -- the navigable demonstration interface. §9.
;
; NO COMMAND ALTERS PARTY STATE. §9 forbids it and a host test asserts this
; file never names `party_put`: everything here moves a cursor, changes a
; phase or starts an animation.
; -----------------------------------------------------------------------------
.proc bt_input
        ; INVERTED BRANCHES AND A jmp, BECAUSE THE BLOCKS ARE TOO FAR.
        ; `beq submenu` does not reach: the menu block between here and it is
        ; well over 127 bytes, and ca65 reports "Range error (201 not in
        ; [-128..127])" -- which names the distance and not the branch.
        lda bt_phase
        cmp #BT_PHASE_MENU
        bne :+
        jmp menu
:       cmp #BT_PHASE_SUBMENU
        bne :+
        jmp submenu
:       cmp #BT_PHASE_TARGET
        bne :+
        jmp target
:       rts                         ; ENTER, ANIM and EXIT take no input

; ---- the six-command menu ----
menu:
        lda pad1_new
        and #PAD_UP
        beq :+
        ; ---- 026-G-R1: THE NEIGHBOUR IS TABULATED, NOT COMPUTED ----
        ; A compacted menu's cursor must skip the commands this character
        ; cannot use, and the obvious shape -- step the id, ask whether it is
        ; selectable, repeat -- costs a probe loop in each arm plus a
        ; predicate, in a bank at its ratified ceiling. The ASSET COMPILER
        ; knows the whole list, so it emits "the selectable command above this
        ; one" per character and each arm is one indexed read. Same trade as
        ; F6-UI-001's split, same reason.
        jsr bt_cmd_index
        bcc store_cmd               ; unreachable in production: see below
        lda bt_char_cmd_prev, y
        jmp store_cmd
:       lda pad1_new
        and #PAD_DOWN
        beq :+
        jsr bt_cmd_index
        bcc store_cmd
        lda bt_char_cmd_next, y
store_cmd:
        sta bt_cmd
        jmp bt_menu_dirty
:       ; **THE DEMONSTRATION CONTROLLER -- 020-E §7.** LEFT and RIGHT cycle
        ; the acting member through the OCCUPIED party slots, so every
        ; member's ready position, and front and back row behaviour, can be
        ; evaluated by hand. M2-D has no turn order to derive an actor from;
        ; §7 asks for a method and §12 forbids implementing turns.
        lda pad1_new
        and #(PAD_LEFT | PAD_RIGHT)
        beq :+
        ; **RETIRED UNDER THE SCHEDULER (P06).** M2-D cycled the acting member
        ; by hand because it had no turn order to derive one from; the
        ; scheduler derives it from initiative, so a manual cycle would
        ; contradict the sole active-combatant authority rather than merely
        ; duplicate it. The redraw request is kept so the press is not
        ; silently dead, and `bt_next_actor` is retained unreferenced rather
        ; than deleted -- it is inherited M2-D code and removing it is a
        ; presentation change 022-E.2 does not authorise.
        jmp bt_names_dirty
        jsr bt_next_actor
        ; **THE HIGHLIGHT TRANSFERS IMMEDIATELY -- §2 -- AND ONLY THE NAMES
        ; ARE REDRAWN.** The menu column's content does not depend on the
        ; actor: the labels and `bt_cmd` are unchanged. Asking for both
        ; redraws cost the names a frame, because 48 + 66 is over the 84-byte
        ; budget and the per-frame chain writes one of them at a time -- so
        ; the highlight arrived a frame late for no reason. 48 bytes alone
        ; lands in the same frame as the press.
        jmp bt_names_dirty
:       lda pad1_new
        and #PAD_A
        beq :+
        jmp bt_command_chosen
:       ; ---- THE DIAGNOSTIC TRANSITIONS, ONE DEFINITION (022-E.2-R §4) ----
        ; SELECT cycles the environment, B held + SELECT the formation and
        ; START leaves the battle. All three were handled INLINE here until
        ; 022-E.2-R authorised them in the scheduler's own phases as well; a
        ; second copy in `cb_diag_request` would have been a second definition
        ; of the formation signal and the exit, so the inline blocks were
        ; replaced by a call to the one that both paths now share.
        ;
        ; `cb_diag_request` returns C set when it accepted a request. Nothing
        ; follows it in this chain, so the carry is not examined here -- it is
        ; the UNOWNED caller in `bt_update` that needs the verdict.
        jmp cb_diag_request

; ---- a MAGIC or SKILL list ----
submenu:
        lda pad1_new
        and #PAD_UP
        beq :+
        lda bt_sub
        bne dec_sub
        ; **WRAP TO THE LAST ROW THAT EXISTS, NOT TO `BT_SUB_COUNT`.** The
        ; list is compact, so the array's width is not the cursor's range --
        ; wrapping on it would park the cursor on rows that display nothing
        ; and select nothing. The count comes from `bt_sub_ability`'s sentinel
        ; row, so there is one definition of which rows exist, and the
        ; `sbc #1` below is the same one that turns a count into its last
        ; index.
        lda #AB_EMPTY               ; the sentinel row: how many exist
        jsr bt_sub_ability
        bne dec_sub
        sta bt_sub                  ; an empty category: A is 0, stay put
        jmp bt_menu_dirty
dec_sub:
        sec
        sbc #1
        sta bt_sub
        jmp bt_menu_dirty
:       lda pad1_new
        and #PAD_DOWN
        beq :+
        lda bt_sub
        clc
        adc #1
        cmp #BT_SUB_COUNT
        bcs store_zero              ; past the array entirely
        sta tmp6
        jsr bt_sub_ability          ; does the NEXT row exist in this category?
        cmp #AB_EMPTY
        beq store_zero
        lda tmp6
        sta bt_sub
        jmp bt_menu_dirty
store_zero:
        lda #0
        sta bt_sub
        jmp bt_menu_dirty
        ; **THE SINGLE/ALL TOGGLE MOVED OUT OF HERE** -- 020-E.1 §3. It now
        ; lives in target selection, where the player can see what they are
        ; switching between; backing out to this list to change targeting mode
        ; was the interaction the Executive rejected.
:       lda pad1_new
        and #PAD_A
        beq :+
        ; **WHICH SIDE AN ABILITY TARGETS COMES FROM THE ABILITY, AND SINCE
        ; 025-C THAT MEANS ITS AUTHORED `target` FIELD.** `bt_sub_publish`
        ; commits `act_ability` and derives the side and the group mode from
        ; it, which replaces the positional `BT_SUB_FIRST_ALLY` rule M2-D used
        ; while no ability existed to ask. The BT_F_ALL inheritance 020-E.1
        ; measured is cleared there, unconditionally, for the same reason.
        ;
        ; **AN EMPTY ROW SELECTS NOTHING.** A character with fewer than four
        ; abilities has blank rows, and pressing A on one must not enter
        ; targeting with a stale `act_ability`.
        jsr bt_sub_publish
        bcs chosen
        rts                         ; the press is consumed; the list stays up
chosen:
        lda #BT_PHASE_TARGET
        sta bt_phase
        lda #0
        sta bt_target
        ; ALLY TARGETING MUST START ON AN OCCUPIED SLOT, or the cursor points
        ; at nothing. `bt_target_advance` walks to the first eligible one.
        jsr bt_target_settle
        lda #BT_MSG_PICK_TARGET
        jsr bt_message
        jmp bt_menu_dirty           ; the menu cursor must disappear -- §4.3
:       lda pad1_new
        and #PAD_B
        beq :+
        ; CANCELLATION, which §9 requires alongside navigation and selection,
        ; and §4.2 requires it restore the PRECEDING menu AND its selection --
        ; `bt_cmd` is untouched, so the command cursor comes back where it was.
        lda #BT_PHASE_MENU
        sta bt_phase
        lda #BT_MSG_CHOOSE
        jsr bt_message
        jmp bt_menu_dirty
:       rts

; ---- target selection ----
target:
        ; **NAMED LABELS AND NO SHARED SCRATCH.** The first version of this
        ; block threaded the new cursor through tmp0 and then stored tmp0 to
        ; bt_target unconditionally -- so a frame with NO directional press
        ; wrote whatever tmp0 happened to hold. Measured: bt_target reached
        ; 248 in a four-enemy formation. Anonymous labels made the control
        ; flow impossible to follow, which is what CLAUDE.md §3 warns about:
        ; use named labels for anything a reader has to follow.
        ;
        ; 020-E moved the stepping into `bt_target_step`, which SKIPS HOLES:
        ; the party side can be sparse -- slots 0 and 3 -- and a cursor on an
        ; empty slot would point at nothing.
        ; **NAVIGATION IS IGNORED WHILE ALL TARGETS ARE SELECTED, AND THAT
        ; IS WHAT RESTORES THE PREVIOUS SINGLE TARGET AT ZERO RAM.** §3 asks
        ; that toggling back restore the previous valid single selection.
        ; `bt_target` is not used while BT_F_ALL is set -- the cursor loop
        ; walks the whole eligible population -- so simply not writing it
        ; leaves it holding exactly the target the player had chosen. A
        ; remembered copy would have cost a byte §6 does not authorise, and
        ; could disagree with `bt_target`.
        lda bt_flags
        and #BT_F_ALL
        bne t_select
        lda pad1_new
        and #(PAD_LEFT | PAD_UP)
        beq t_right
        lda #$FF
        jsr bt_target_step
        jmp t_select
t_right:
        lda pad1_new
        and #(PAD_RIGHT | PAD_DOWN)
        beq t_select
        lda #1
        jsr bt_target_step
t_select:
        ; **SELECT TOGGLES SINGLE AND ALL, IN PLACE** -- 020-E.1 §3.
        lda pad1_new
        and #PAD_SELECT
        beq t_action
        jsr bt_group_ok
        bcc t_action                ; this ability is single-target only
        lda bt_flags
        eor #BT_F_ALL
        sta bt_flags
        and #BT_F_ALL
        beq to_single
        lda #BT_MSG_CAST_ALL
        jmp bt_message
to_single:
        lda #BT_MSG_PICK_TARGET
        jmp bt_message

t_action:
        lda pad1_new
        and #PAD_A
        beq :+
        ; THE DEMONSTRATION DISPATCH. It plays an animation and publishes a
        ; message; it changes no HP, no MP and no party state of any kind.
        jmp bt_demo_dispatch
:       lda pad1_new
        and #PAD_B
        beq t_done
        ; **CANCEL RETURNS WHERE THE TARGETING CAME FROM.** 020-C §6: an
        ; ordinary ATTACK goes straight to targeting and must cancel straight
        ; back to the command list. Only MAGIC and SKILL opened a submenu, so
        ; only they return to one -- the previous version set
        ; BT_PHASE_SUBMENU unconditionally, so an ATTACK cancel landed in a
        ; list it had never opened and needed a second B press to escape.
        ; Found while qualifying the command cursor, reported rather than
        ; silently changed, and this is the authorised correction.
        lda bt_cmd
        cmp #BT_CMD_MAGIC
        beq t_to_sub
        cmp #BT_CMD_SKILL
        beq t_to_sub
        lda #BT_PHASE_MENU
        sta bt_phase
        lda #BT_MSG_CHOOSE
        jsr bt_message
        jmp bt_menu_dirty
t_to_sub:
        lda #BT_PHASE_SUBMENU
        sta bt_phase
        lda #BT_MSG_PICK_ABILITY
        jsr bt_message
        jmp bt_menu_dirty
t_done: rts

.endproc

; -----------------------------------------------------------------------------
; bt_menu_dirty -- ask for the menu column to be redrawn next frame.
;
; A ROUTINE RATHER THAN A LOCAL LABEL, because 020-E has phase changes in
; `bt_command_chosen` and `bt_demo_dispatch` that must hide or restore the
; menu cursor too, and a `.proc`-local label is not reachable from them.
; -----------------------------------------------------------------------------
.export bt_menu_dirty
.proc bt_menu_dirty
        lda bt_flags
        ora #BT_F_CURSOR
        sta bt_flags
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_names_dirty -- ask for the four party names to be rewritten next frame.
;
; The active-character highlight moves by REWRITING ALL FOUR NAMES, which
; makes a stale highlight unrepresentable -- the same reasoning as the menu
; column -- and costs 4 * (8 + Q_CMD_HEADER) = 48 of the 84-byte budget.
; -----------------------------------------------------------------------------
.export bt_names_dirty
.proc bt_names_dirty
        lda bt_flags
        ora #BT_F_NAMES
        sta bt_flags
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_names_draw -- the four party names, with the acting one highlighted.
;
; NAMES AND HP. §2 requires HP and MP stay in their standard colours and that
; is unchanged -- only the NAME is drawn in the alternate glyph set.
;
; **HP JOINED THIS REDRAW BECAUSE NOTHING ELSE REFRESHED IT, 024-E-R1.** The
; note that stood here said rewriting HP and MP "would cost 48 more queue
; bytes than the budget has", and that is true of HP *and MP together*. MP is
; left out: no battle changes it, so it cannot go stale. HP alone is four
; figures of four digits -- 16 payload bytes plus four 4-byte headers, 32 of
; the 84-byte budget -- and the measured four names cost 39, because
; `wtext_write` runs to the terminator and only CELESTINA is nine characters.
; 71 of 84, and `bt_update` writes at most one text update per frame.
;
; **NO NEW FLAG, BECAUSE THERE IS NO SPARE BIT.** All eight of `bt_flags` are
; allocated -- TSIDE, ALL, EXIT, REDRAW, CURSOR, MSG, NAMES, NEWFORM -- and
; §6 authorises zero additional RAM. Folding the refresh into the existing
; `BT_F_NAMES` signal reuses infrastructure instead of allocating, which is
; what §6 directs. An actor change refreshes HP too; that is harmless and
; wanted.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; bt_name_and_hp -- party slot `tmp7`'s name and HP figure, in that order.
;
; **ONE SEQUENCE, TWO CALLERS, AND IT WAS WRITTEN TWICE FIRST.** The full
; panel draw and the names-and-HP refresh both emit exactly this pair, and
; duplicating it cost sixteen bytes of bank 4 -- which 024-E-R1 §6 protects at
; its approved occupancy. Factoring it is the "optimize and reuse existing
; infrastructure" that section asks for, and it also makes the two paths
; unable to disagree about what a status row contains.
;
; The HP source is `bt_hp_emit`'s, which is the authoritative combatant state.
; -----------------------------------------------------------------------------
.proc bt_name_and_hp
        jsr bt_status_row
        lda #BT_PANEL_NAME_COL
        jsr wtext_cursor
        lda tmp7
        jsr bt_member_name
        jsr bt_name_emit
        jsr bt_status_row
        lda #BT_PANEL_HP_COL
        jsr wtext_cursor
        ldx tmp7                    ; AFTER the cursor: wtext_cursor owns X
        jmp bt_hp_emit
.endproc

; -----------------------------------------------------------------------------
; bt_hp_emit -- write party slot X's HP figure from AUTHORITATIVE combatant HP.
;
; ONE DEFINITION, used by the full panel draw and by the names-and-HP refresh,
; so the two cannot come to disagree about where a displayed figure comes
; from -- which is the defect this routine exists to correct.
;
; The caller sets the cursor first; X is the party slot. Clobbers A, tmp4,
; tmp5 and cnt1, which are `wtext_decr`'s value pair and digit count.
; -----------------------------------------------------------------------------
.proc bt_hp_emit
        lda cb_hp_lo, x
        sta tmp4
        lda cb_hp_hi, x
        sta tmp5
        ; **AN EXPLICIT JUMP, AND IT COST A 19-MINUTE SUITE RUN TO LEARN WHY.**
        ; This used to fall through to `bt_figure_emit`, which was correct
        ; while nothing stood between them. 025-C put `bt_mp_emit` there, so
        ; the HP path fell INTO the MP path, which overwrote tmp4/tmp5 with the
        ; MP value and then emitted it -- the status panel rendered ROWAN's HP
        ; as 12 (its MP maximum), SABLE's 34 as 30 and BRIAR's 60 as 4. Every
        ; figure was a real figure belonging to a real field, which is why it
        ; reads as a plausible panel rather than as corruption.
        ;
        ; **A FALL-THROUGH IS A DEPENDENCY ON TEXTUAL ADJACENCY AND NOTHING
        ; ENFORCES IT.** Three bytes buy the guarantee.
        jmp bt_figure_emit
.endproc

; -----------------------------------------------------------------------------
; bt_mp_emit -- the same, for MP. X = party slot.
;
; **A SEPARATE PROC RATHER THAN A PARAMETER**, because the two arrays are
; different symbols and a shared routine would need a pointer or a flag to pick
; between them -- more bytes than the four instructions it would save, and one
; more place for the panel to display the wrong pool.
; -----------------------------------------------------------------------------
.proc bt_mp_emit
        lda cb_mp_lo, x
        sta tmp4
        lda cb_mp_hi, x
        sta tmp5
        jmp bt_figure_emit
.endproc

; -----------------------------------------------------------------------------
; bt_figure_emit -- tmp4/tmp5 as a right-aligned four-digit panel figure.
;
; The HP and MP paths wrote this tail twice. One copy, and `wtext_decr` blanks
; leading zeros with the font's space glyph while stopping one short of the
; units place, so zero still shows a single 0 -- §2.
; -----------------------------------------------------------------------------
.proc bt_figure_emit
        lda #BT_PANEL_DIGITS
        sta cnt1
        jmp wtext_decr
.endproc

.proc bt_names_draw
        lda #0
        sta tmp7
slot_loop:
        ldx tmp7
        lda pty_id, x
        cmp #PTY_EMPTY
        beq next_slot
        jsr bt_name_and_hp
next_slot:
        inc tmp7
        lda tmp7
        cmp #PTY_MAX
        bne slot_loop
        rts
.endproc

; -----------------------------------------------------------------------------
; The resource pointer helpers.
;
; `bt_sel` packs both selections into one byte -- the environment in bits 0-3
; and the formation in bits 4-7 -- because §10 asks for new allocations to be
; minimal and two selectors that each count to three do not need two bytes.
; -----------------------------------------------------------------------------
.proc bt_env_index
        lda bt_sel
        and #$0F
        rts
.endproc

.proc bt_form_index
        lda bt_sel
        lsr a
        lsr a
        lsr a
        lsr a
        rts
.endproc

;: ptr = table_lo[A] / table_hi[A]. X selects the table pair via the caller.
.proc bt_env_ptr
        jsr bt_env_index
        tay
        lda bt_env_pal_lo, y
        sta ptr
        lda bt_env_pal_hi, y
        sta ptr + 1
        rts
.endproc

.proc bt_env_tiles_ptr
        jsr bt_env_index
        tay
        lda bt_env_tiles_lo, y
        sta ptr
        lda bt_env_tiles_hi, y
        sta ptr + 1
        rts
.endproc

.proc bt_env_attr_ptr
        jsr bt_env_index
        tay
        lda bt_env_attr_lo, y
        sta ptr
        lda bt_env_attr_hi, y
        sta ptr + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_scene_index -- A = env * BT_FORM_COUNT + form.
;
; **COMPOSITED ARTWORK MADE THE SCENE TWO-DIMENSIONAL.** 020-D §3: an enemy's
; tiles used to be independent of the battlefield, so a formation needed one
; tile list. A composite is not -- the same creature over grass and over a
; stone floor are different patterns -- so the list, and the CHR bank that
; holds it, are per (environment, formation) PAIR.
; -----------------------------------------------------------------------------
.proc bt_scene_index
        jsr bt_env_index
        ; env * BT_FORM_COUNT, by repeated addition: BT_FORM_COUNT is small
        ; and generated, so a shift would assume it is a power of two.
        sta tmp6
        lda #0
        ldx tmp6
        beq add_form
mul_loop:
        clc
        adc #BT_FORM_COUNT
        dex
        bne mul_loop
add_form:
        sta tmp6
        jsr bt_form_index
        clc
        adc tmp6
        rts
.endproc

.proc bt_scene_ptr
        jsr bt_scene_index
        tay
        lda bt_scene_tiles_lo, y
        sta ptr
        lda bt_scene_tiles_hi, y
        sta ptr + 1
        rts
.endproc

.proc bt_form_cursor_ptr
        jsr bt_form_index
        tay
        lda bt_form_cursor_lo, y
        sta ptr
        lda bt_form_cursor_hi, y
        sta ptr + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_next_env / bt_next_form -- cycle a selection, wrapping.
;
; §12 requires the Executive be able to select the environment and the
; formation, and these are what the gestures drive. Both ask the fixed-bank
; caller for a recomposition rather than doing one: `bt_load` needs FORCED
; BLANK and these run with rendering enabled.
; -----------------------------------------------------------------------------
.export bt_next_env
.proc bt_next_env
        jsr bt_env_index
        clc
        adc #1
        cmp #BT_ENV_COUNT
        bcc :+
        lda #0
:       sta tmp0
        lda bt_sel
        and #$F0
        ora tmp0
        sta bt_sel
        rts
.endproc

.export bt_next_form
.proc bt_next_form
        jsr bt_form_index
        clc
        adc #1
        cmp #BT_FORM_COUNT
        bcc :+
        lda #0
:       asl a
        asl a
        asl a
        asl a
        sta tmp0
        lda bt_sel
        and #$0F
        ora tmp0
        sta bt_sel
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_target_count -- how many targets the current side offers. -> A
;
; Enemies come from the formation's own count; the party is PTY_MAX. Both are
; bounds for a cursor and NEITHER is an iteration bound over occupancy -- the
; same distinction `party_count`'s header draws.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; bt_next_actor -- advance `bt_actor` to the next OCCUPIED party slot.
;
; **IT MUST SKIP HOLES.** A party of two can occupy slots 0 and 3 --
; `party_count` is a routine for exactly this reason -- so stepping by one
; would put the ready position on an empty slot and nothing would move. The
; search is bounded by PTY_MAX and leaves `bt_actor` alone if no other slot is
; occupied, which is the honest answer for a party of one.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; bt_target_settle -- move `bt_target` to the first ELIGIBLE target.
;
; **"ENEMIES ARE ALWAYS CONTIGUOUS" WAS TRUE UNTIL 023-D, AND THIS ROUTINE
; STILL SAID IT.** A party of two may occupy slots 0 and 3, so the ally cursor
; has always had to skip holes; the enemy side was given nothing because
; nothing could kill an enemy. Adopting the resolver into production made a
; defeated enemy a hole in exactly the same sense -- LIVE and ENEMY stay set,
; ALIVE clears, HP reaches zero -- and neither this routine nor
; `bt_target_step` noticed.
;
; MEASURED CONSEQUENCE, on the accepted engine ROM: one ATTACK kills enemy 0,
; the next turn enters target selection still pointing at it, and FOUR A
; PRESSES DO NOTHING -- the phase stays TARGET, `act_stage` stays IDLE, no
; message, no sound. The pointer cycles 0-1-2-3-0 and rests on the corpse
; again. A player has to discover that a direction is needed. That is also
; the root cause of the `world-battle` and `world-combat` regression
; failures: the harness stalls there.
;
; `bt_target_ok` is now the ONE eligibility predicate and both this routine
; and `bt_target_step` go through it, so the two sides cannot disagree about
; what a hole is. The bound and the wrap come from `bt_target_count`, which
; is the side's own population -- wrapping at PTY_MAX would have been wrong
; for a formation of three.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; bt_group_ok -- carry SET if the current command may target all.
;
; 020-E.1 §3: "only allow toggling for abilities that support it. Ordinary
; ATTACK remains single-target." So ATTACK, DEFEND, ITEM and FLEE never reach
; targeting as a group, and of the illustrative abilities one is deliberately
; single-target-only -- §7 requires an ability that PROHIBITS group targeting
; to be tested, and a list where every entry permits it could not provide one.
; -----------------------------------------------------------------------------
; **IT ASKS THE ABILITY, NOT THE ROW.** M2-D named one submenu row
; `BT_SUB_SINGLE_ONLY`, which was a positional stand-in for authored data that
; did not exist. The authored `target` field exists now, and only the two group
; modes permit the toggle -- so a single-target ability cannot be switched to
; all, and a group one can be switched back.
.proc bt_group_ok
        lda bt_cmd
        cmp #BT_CMD_MAGIC
        beq ability
        cmp #BT_CMD_SKILL
        beq ability
        clc                         ; ATTACK and the direct commands
        rts
ability:
        ldy act_ability
        cpy #BT_ABIL_COUNT
        bcs no                      ; nothing committed: no group mode
        lda bt_abil_tmode, y
        cmp #TM_ALL_FOES
        beq yes
        cmp #TM_ALL_ALLIES
        beq yes
no:
        clc
        rts
yes:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_target_ok -- carry SET if `bt_target` names an eligible target.
;
; THE ONE DEFINITION OF A TARGETING HOLE, for both sides:
;   party side  an occupied roster slot          (pty_id != PTY_EMPTY)
;   enemy side  a combatant that is LIVE and ALIVE
;
; A defeated enemy keeps LIVE and ENEMY and clears ALIVE -- the empty-combatant
; contract reserves all-zero flags for a slot that holds nobody -- so ALIVE is
; what distinguishes a corpse from an opponent, and testing LIVE as well is
; what keeps a formation of three from offering a fourth target.
;
; Reads `bt_target` and the current side from `bt_flags`. Clobbers A and X;
; LEAVES Y ALONE, because both callers keep their loop bound there.
; -----------------------------------------------------------------------------
.proc bt_target_ok
        ldx bt_target
with_x:
        ; ---- F7-UI-002: AN ENTRY FOR A CALLER THAT ALREADY HAS AN INDEX ----
        ; The all-target pointer loop walks indices and must NOT write
        ; `bt_target` to ask about one: that byte is the player's remembered
        ; single target, which all-target mode deliberately preserves at zero
        ; RAM by not touching it. Entering after the `ldx` costs nothing and
        ; keeps ONE predicate, which is the whole point of this routine.
        lda bt_flags
        and #BT_F_TSIDE
        bne party
        ; `cb_flags + CB_ENEMY_BASE, x` rather than an add: bt_target is a
        ; FORMATION index and the enemy combatants start at CB_ENEMY_BASE, so
        ; the constant folds into the absolute address at assembly time.
        lda cb_flags + CB_ENEMY_BASE, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        eor #(CB_F_LIVE | CB_F_ALIVE)
        beq yes                     ; both bits were set
        clc
        rts
party:
        cpx #PTY_MAX
        bcs no
        lda pty_id, x
        cmp #PTY_EMPTY
        beq no
yes:
        sec
        rts
no:
        clc
        rts
.endproc

.proc bt_target_settle
        ; **THE WRAP IS OVER THE SIDE'S SLOTS, NOT ITS AUTHORED COUNT.** The
        ; first version of this called `bt_target_count`, which reads the
        ; formation's enemy count through `bt_form_cursor_ptr`; measured, it
        ; returned 0 on the path `do_confirm` reaches after a formation sweep,
        ; so the settle bailed at its own guard and left the pointer on a
        ; corpse with three live enemies beside it. PTY_MAX and CB_ENEMY_MAX
        ; are both 4 and both constant, and an enemy slot the formation does
        ; not use carries flags 0 -- no LIVE -- which `bt_target_ok` already
        ; rejects. So the predicate alone decides eligibility and the wrap
        ; needs no table at all.
        ldx #PTY_MAX
        lda bt_flags
        and #BT_F_TSIDE
        bne have_bound
        ldx #CB_ENEMY_MAX
have_bound:
        stx cnt1
        ldy cnt1                    ; at most one hop per slot
scan:
        jsr bt_target_ok
        bcs done
        lda bt_target
        clc
        adc #1
        cmp cnt1
        bcc store
        lda #0
store:
        sta bt_target
        dey
        bne scan
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_target_step -- move `bt_target` by the signed step in A, skipping holes.
;
; A = 1 forward, A = $FF back. Wraps within the chosen side's population.
; -----------------------------------------------------------------------------
.proc bt_target_step
        sta tmp6                    ; the step
        jsr bt_target_count
        sta cnt1
        beq out                     ; no targets at all
        ldy #PTY_MAX                ; the bound
step:
        lda bt_target
        clc
        adc tmp6
        bpl positive
        ; stepped below zero: wrap to the last
        lda cnt1
        sec
        sbc #1
positive:
        cmp cnt1
        bcc have
        lda #0
have:
        sta bt_target
        ; THE SAME PREDICATE THE SETTLE USES. This arm said "enemies are
        ; contiguous" and returned, which since 023-D let the pointer rest on
        ; a defeated enemy -- see bt_target_settle's header for the
        ; measurement.
        jsr bt_target_ok
        bcs out
        dey
        bne step
out:
        rts
.endproc

.proc bt_next_actor
        lda bt_actor
        sta tmp6                    ; where we started
        ldy #PTY_MAX                ; the bound: at most this many steps
next:
        lda bt_actor
        clc
        adc #1
        cmp #PTY_MAX
        bcc store
        lda #0
store:
        sta bt_actor
        tax
        lda pty_id, x
        cmp #PTY_EMPTY
        bne done                    ; occupied: this is the new actor
        dey
        bne next
        ; Nothing else is occupied. Restore and leave it alone.
        lda tmp6
        sta bt_actor
done:
        rts
.endproc

.proc bt_target_count
        lda bt_flags
        and #BT_F_TSIDE
        bne party_side
        jsr bt_form_cursor_ptr
        ldy #0
        lda (ptr), y                ; the enemy count
        rts
party_side:
        lda #PTY_MAX
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_cmd_string -- A = command index -> ptr = its label.
; -----------------------------------------------------------------------------
.proc bt_cmd_string
        ; 026-G-R1: a compacted menu has rows below its last command, and
        ; `bt_row_cmd` answers BT_CMD_NONE for them. Blanking HERE rather than
        ; in the caller is the `bt_sub_string` precedent: one guard where the
        ; table is indexed, not a compare at every site that asks.
        cmp #BT_CMD_COUNT
        bcs blank
        tay
        lda bt_cmd_lo, y
        sta ptr
        lda bt_cmd_hi, y
        sta ptr + 1
        rts
blank:
        lda #<bt_str_blank
        sta ptr
        lda #>bt_str_blank
        sta ptr + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_sub_string -- A = submenu row -> ptr = the ability's authored label.
;
; **THE LABELS ARE THE AUTHORED NAMES NOW, NOT FOUR FIXED STRINGS.** M2-D's
; `bt_sub_1` .. `bt_sub_4` spelled FLAME / FROST / MEND / WARD in bank 4, which
; was correct while nothing executed an ability and is a second definition the
; moment one does: the menu would have said FROST while the resolver cast
; whatever ability 1 happened to be. The row is resolved through
; `bt_char_abil` and labelled from `bt_abil_name`, so a renamed or reordered
; ability moves both at once.
;
; **AN EMPTY ROW DRAWS BLANK RATHER THAN BEING ABSENT**, because the submenu IS
; the command column and a short list must leave its rows clear rather than
; showing the command labels underneath.
; -----------------------------------------------------------------------------
.proc bt_sub_string
        jsr bt_sub_ability
        cmp #AB_EMPTY
        beq blank
        ; ptr = bt_abil_name + id * BT_ABIL_NAME_STRIDE. The stride is 7 -- six
        ; label characters and a terminator -- so the product is (id << 3) - id
        ; and needs no multiply. An id is at most BT_ABIL_COUNT - 1, so the
        ; shift cannot carry out of eight bits.
        sta tmp6
        asl a
        asl a
        asl a
        sec
        sbc tmp6
        clc
        adc #<bt_abil_name
        sta ptr
        lda #0
        adc #>bt_abil_name
        sta ptr + 1
        rts
blank:
        lda #<bt_str_blank
        sta ptr
        lda #>bt_str_blank
        sta ptr + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_sub_ability -- A = submenu row -> A = the ability id, or AB_EMPTY.
;
; **RESOLVED THROUGH `pty_id`, SO IT IS THE CHARACTER'S LIST AND NOT THE
; SLOT'S.** `bt_char_abil` is in ROSTER order; a party of two can occupy slots
; 0 and 3, and indexing it by slot would give a member someone else's spells.
; The same resolution `bt_member_name` already does, for the same reason.
;
; **THE CHARACTER ID IS BOUNDED BEFORE IT IS DEREFERENCED** -- the `ent_def`
; hazard, which this project has paid for twice.
;
; `act_actor` is who is ACTING, not `bt_actor`, which 024-E-R2 made mean "which
; name is highlighted" and clears to CB_EMPTY during playback.
; -----------------------------------------------------------------------------
.proc bt_sub_ability
        ; **A ROW OF `AB_EMPTY` ASKS FOR THE COUNT INSTEAD**, because the
        ; cursor needs to know how many rows exist and both answers come from
        ; the same (character, category) index. `AB_EMPTY` cannot collide with
        ; a row: a row is an index into four slots. **`BT_SUB_COUNT` WAS THE
        ; SENTINEL FIRST AND IT DID COLLIDE** -- `bt_menu_draw` iterates SIX
        ; rows, so row 4 asked for the count and got it back as an ability id;
        ; measured on the rendered menu as MAGIC's fifth and sixth rows
        ; reading `RALLY 8MP` and `MEND 3MP`.
        sta tmp5                    ; the row, or the count sentinel
        ldx act_actor
        cpx #PTY_MAX
        bcs none                    ; an enemy or CB_EMPTY has no menu
        lda pty_id, x
        cmp #BT_CHAR_COUNT
        bcs none
        ; ---- F6-UI-001: (character, category), and the SPLIT IS COMPILED ----
        ; MAGIC and SKILL displayed the same four slots because this routine
        ; indexed `bt_char_abil` with no reference to `bt_cmd` at all. A
        ; filtered WALK over the unsplit list was written first and measured
        ; 68 bytes against this 25 in a bank at its ratified ceiling, so the
        ; asset compiler splits and compacts the lists instead -- which is
        ; also what makes the classification the RESOURCE's rather than a rule
        ; the runtime carries. `bt_cmd` is MAGIC 1 and SKILL 2, so the
        ; category costs no RAM to remember.
        asl a                       ; character * AB_CAT_COUNT
        sta tmp3
        lda bt_cmd
        sec
        sbc #BT_CMD_MAGIC           ; + the category
        clc
        adc tmp3
        tay
        lda tmp5
        cmp #AB_EMPTY
        beq count                   ; the sentinel is tested FIRST, because
                                    ; $FF is also past the row bound below
        ; **THE ROW IS BOUNDED HERE AND NOWHERE ELSE.** `bt_menu_draw`
        ; iterates `BT_CMD_COUNT` rows and the category's block is only
        ; `AB_PER_CHARACTER` long, so an unbounded row 4 reads into the NEXT
        ; (character, category) block -- measured on the rendered menu as
        ; SKILL's fifth and sixth rows showing `BLAZE 9MP` and `MEND 3MP` for
        ; a character with no skills at all. One bound in the resolver serves
        ; every caller, which is why `bt_menu_label`'s and `bt_menu_cost`'s
        ; own compares could go.
        cmp #BT_SUB_COUNT
        bcs none
        tya
        asl a                       ; x AB_PER_CHARACTER, which is 4
        asl a
        clc
        adc tmp5
        tay
        lda bt_char_abil_cat, y
        rts
count:  lda bt_char_cat_count, y
        rts
none:   lda #AB_EMPTY
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_cmd_block -- 026-G-R1. -> Y = the acting character's eight-byte command
;                 block offset, C SET when it is valid. C CLEAR for an enemy,
;                 for CB_EMPTY and for a character id out of range, in which
;                 case Y is NOT meaningful and the caller falls back to the
;                 plain command order.
;
; Clobbers A, X.
;
; **THE SAME `pty_id` RESOLUTION `bt_sub_ability` DOES, FOR THE SAME REASON.**
; `bt_char_cmds` is in ROSTER order and a party of two can occupy slots 0 and
; 3, so indexing it by slot would offer one member another's commands. The
; character id is bounded before it is dereferenced -- the `ent_def` hazard.
;
; The stride is EIGHT so the offset is three shifts rather than a multiply, and
; the two bytes that stride wastes carry the count, which is why no fifth table
; exists.
; -----------------------------------------------------------------------------
; **THE FAILURE ARM CLEARS THE CARRY EXPLICITLY, AND SHARING THE `rts` DID
; NOT.** Both guards reach the exit through a `bcs`, which is taken with C
; SET -- so a shared `sec / out: rts` returned "valid" for exactly the cases it
; was written to reject, with Y holding whatever the caller left there.
; Measured: the command column is redrawn from the DIRTY CHAIN, a frame or
; more after `cb_sync_actor` asked for it, so `act_actor` can be CB_EMPTY or an
; enemy when the draw runs -- and it was. Character 1's menu rendered ATTACK,
; ITEM, FLEE, blank, FLEE, ATTACK with the cursor on two rows at once.
.proc bt_cmd_block
        ldx act_actor
        cpx #PTY_MAX
        bcs bad                     ; an enemy or CB_EMPTY has no command list
        lda pty_id, x
        cmp #BT_CHAR_COUNT
        bcs bad
        asl a
        asl a
        asl a                       ; character * 8
        tay
        sec
        rts
bad:    clc
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_cmd_index -- 026-G-R1. -> Y = the acting character's block PLUS `bt_cmd`,
;                 which is the index into every command-keyed table, and C SET.
;                 On failure C is CLEAR and A holds `bt_cmd` unchanged, so a
;                 caller can store it and move nothing.
;
; **THE FAILURE ARM IS UNREACHABLE IN PRODUCTION AND IS KEPT ANYWAY.**
; `bt_input` runs only when `cb_sync_actor` returned C set, which requires an
; ELIGIBLE SCHEDULED PARTY ACTOR -- so `act_actor` is a party slot with a
; character whenever a cursor key is read. The guard costs three bytes and
; makes "the cursor does not move" the worst case instead of an index into
; whatever follows the table, which is the `ent_def` discipline.
; -----------------------------------------------------------------------------
.proc bt_cmd_index
        jsr bt_cmd_block
        bcc keep
        tya
        clc
        adc bt_cmd
        tay
        sec
        rts
keep:   lda bt_cmd                  ; C is clear from `bt_cmd_block`
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_row_cmd -- 026-G-R1. A = a MENU row -> A = the command it shows, or
;               BT_CMD_NONE for a row past the end of a compacted list.
;
; Clobbers X, Y, tmp6.
;
; **THE MENU IS COMPACTED, SO A ROW IS NO LONGER A COMMAND.** A character with
; no magic is not offered MAGIC, and the commands below it move up a row -- so
; row 1 of SABLE's menu is DEFEND where row 1 of ROWAN's is MAGIC. Everything
; that draws or marks a row resolves through here; `bt_cmd` itself remains the
; COMMAND IDENTITY and is never a row, which is what keeps the nine routines
; that read it as an identity correct without touching one of them.
; -----------------------------------------------------------------------------
.proc bt_row_cmd
        sta tmp6
        jsr bt_cmd_block
        bcc plain
        tya
        clc
        adc tmp6
        tay
        lda bt_char_cmds, y
        rts
plain:  lda tmp6                    ; no character: row IS command
        rts
.endproc


; -----------------------------------------------------------------------------
; bt_sub_publish -- commit the chosen ability and derive its targeting mode.
;
; C CLEAR when the row holds no ability, in which case nothing is published and
; the phase does not advance.
;
; **WHICH SIDE AND WHETHER GROUP TARGETING IS OFFERED NOW COME FROM THE
; AUTHORED `target` FIELD.** M2-D decided both POSITIONALLY --
; `BT_SUB_FIRST_ALLY` said rows 2 and 3 target allies and
; `BT_SUB_SINGLE_ONLY` named one row -- which was a presentation convention
; standing in for data that did not exist yet. It does now, and a positional
; rule would silently mis-target the moment a character's list was reordered.
;
; **BT_F_ALL IS CLEARED UNCONDITIONALLY FIRST**: it is scene state that
; survives between abilities, and 020-E.1 measured four pointers up after a
; single-target ability inherited it from an all-target one.
; -----------------------------------------------------------------------------
.proc bt_sub_publish
        lda bt_sub
        jsr bt_sub_ability
        cmp #AB_EMPTY
        beq none
        sta act_ability
        tay
        lda bt_flags
        and #<~(BT_F_TSIDE | BT_F_ALL)
        sta bt_flags
        ; **ONLY THE SIDE IS DERIVED. `BT_F_ALL` STARTS CLEAR, ALWAYS.**
        ; An earlier version raised it for a group ability, so the ability
        ; ENTERED in all-target mode and SELECT narrowed it -- and
        ; `tseq_build`, reading the authored mode alone, still struck every
        ; foe: one pointer on screen and four combatants hit. The flag is the
        ; PLAYER's choice and it begins at the narrow end, which is also what
        ; 020-E.1's approved interaction expects: enter single, SELECT widens,
        ; SELECT narrows again. `tseq_build` reads the flag, so the cursor and
        ; the sequence cannot disagree.
        lda bt_abil_tmode, y
        cmp #TM_ONE_FOE
        beq done                    ; the enemy side
        cmp #TM_ALL_FOES
        beq done                    ; the enemy side, group-capable
        ; TM_ONE_ALLY, TM_SELF, TM_ALL_ALLIES and TM_KO_ALLY are all ally-side.
        ; **TM_RANDOM FALLS HERE AND IS ALLY-SIDE, WHICH IS WRONG, AND IT IS
        ; UNREACHABLE BY DESIGN**: a random-target ability gives the player no
        ; choice at all, so none appears in any character's authored list --
        ; DRAIN is the enemy's, and the asset compiler refuses one in a
        ; character list. A guard here would be dead code pretending to be a
        ; safeguard.
        lda bt_flags
        ora #BT_F_TSIDE
        sta bt_flags
done:   sec
        rts
none:   clc
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_member_name -- A = party slot -> ptr = the member's NUL-terminated name.
;
; RESOLVED THROUGH pty_id, from the ROM character definition -- §9 requires
; the displayed names come from the existing party-state system, and this is
; the only path to them. `chardef_name_z` is in WORLDRO2, a FIXED bank, so it
; is readable from here with ordinary absolute addressing.
;
; THE ID IS BOUNDED BEFORE IT IS DEREFERENCED. An id past PTY_CHAR_COUNT
; would index past the table, which is exactly the `ent_def` hazard
; CLAUDE.md records and the reason `party_put` validates PF_ID at all. An
; empty or impossible slot yields the blank string rather than garbage.
; -----------------------------------------------------------------------------
.proc bt_member_name
        tax
        lda pty_id, x
        cmp #PTY_CHAR_COUNT
        bcc ok
        lda #<bt_str_blank
        sta ptr
        lda #>bt_str_blank
        sta ptr + 1
        rts
ok:
        ; ptr = chardef_name_z + id * PTY_NAME_STRIDE_Z
        ;
        ; **tmp2/tmp3, NOT tmp0/tmp1, AND THAT WAS A DEFECT.** tmp0/tmp1 hold
        ; the LIVE CURSOR that `wtext_cursor` just computed, and this routine
        ; is called between the cursor and the write -- so using them as
        ; multiply scratch destroyed the cursor and the name was written
        ; nowhere. The status panel simply stayed blank, which looks like the
        ; name lookup failing rather than the cursor being overwritten.
        ; tmp2/tmp3 are safe here: `wtext_write` sets both itself.
        ;
        ; AND THE LOOP IS SKIPPED FOR id 0. The do-while form added the
        ; stride once before testing, so id 0 looped 256 times and arrived at
        ; the right answer only because the 8-bit sum wrapped -- correct by
        ; accident, and 256 iterations of it.
        sta tmp2                    ; the character id
        lda #0
        sta tmp3                    ; the byte offset
        ldx tmp2
        beq have_offset
mul:
        lda tmp3
        clc
        adc #PTY_NAME_STRIDE_Z
        sta tmp3
        dex
        bne mul
have_offset:
        lda #<chardef_name_z
        clc
        adc tmp3
        sta ptr
        lda #>chardef_name_z
        adc #0
        sta ptr + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_message -- A = message id. Publish one line in the message area.
;
; THE ONLY QUEUED WRITE A BATTLE FRAME MAKES, and only on the frame the
; message changes. A clear is a FILL -- five queue bytes whatever the width,
; against a 16-character write's twenty -- so clearing first and writing
; second costs 25 of the 84-byte budget and happens on no other frame.
;
; §9 requires clearly documented demonstration feedback for actions that are
; not implemented, and this is it: every message says what WOULD happen.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; bt_message -- A = message id. PUBLISH a line; `bt_update` writes it.
;
; **DEFERRED, 020-E.** Writing immediately would let a message share a frame
; with the 66-byte menu redraw, and 96 bytes is over the 84-byte budget --
; `stream_queue_bytes` refuses a command whole, so one of the two would simply
; not appear. The id goes in `bt_msg` and BT_F_MSG says it is unwritten; no
; new RAM, a spare bit of `bt_flags`.
;
; A second publication before the first is written REPLACES it, which is
; correct: the line shows one message and the newest is the true one.
; -----------------------------------------------------------------------------
.export bt_message
.proc bt_message
        sta bt_msg
        lda bt_flags
        ora #BT_F_MSG
        sta bt_flags
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_message_write -- actually put `bt_msg` on the message line.
;
; THE ONLY QUEUED WRITE A BATTLE FRAME MAKES besides the menu column, and only
; on a frame a message is pending. A clear is a FILL -- five queue bytes
; whatever the width -- so clearing first and writing second costs 30 of 84.
;
; §9 of assignment 020 requires clearly documented demonstration feedback for
; actions that are not implemented, and this is it: every message says what
; WOULD happen.
; -----------------------------------------------------------------------------
.proc bt_message_write
        ; ---- clear the line first, IN TWO SPANS ----
        ; A stale longer message would otherwise show through. **THE CLEAR IS
        ; BOUNDED BY WTEXT_MAX TOO**, which the first version missed: a fill
        ; goes through the same `wtext_check`, so a single 30-tile clear was
        ; refused as a caller bug and the line never cleared. Two spans of 15
        ; cost ten queue bytes between them -- a fill is five whatever the
        ; count -- against one 16-character write's twenty.
        lda #BT_MSG_ROW + 1
        tax
        lda #1
        jsr wtext_cursor
        ldy #15
        jsr wtext_clear
        lda #BT_MSG_ROW + 1
        tax
        lda #16
        jsr wtext_cursor
        ldy #15
        jsr wtext_clear

        lda bt_msg
        tay
        lda bt_msg_lo, y
        sta ptr
        lda bt_msg_hi, y
        sta ptr + 1
        lda #BT_MSG_ROW + 1
        tax
        lda #1
        jsr wtext_cursor
        jmp wtext_write
.endproc

; -----------------------------------------------------------------------------
; bt_show_env_name -- name the environment and the formation in the message
;                     line, so the Executive always knows which is on screen.
; -----------------------------------------------------------------------------
.proc bt_show_env_name
        lda #BT_MSG_ROW + 1
        tax
        lda #1
        jsr wtext_cursor
        jsr bt_env_index
        tay
        lda bt_env_name_lo, y
        sta ptr
        lda bt_env_name_hi, y
        sta ptr + 1
        jsr wtext_write

        lda #BT_MSG_ROW + 1
        tax
        lda #13
        jsr wtext_cursor
        jsr bt_form_index
        tay
        lda bt_form_name_lo, y
        sta ptr
        lda bt_form_name_hi, y
        sta ptr + 1
        jmp wtext_write
.endproc

; -----------------------------------------------------------------------------
; bt_command_chosen -- A press on the six-command menu.
;
; MAGIC and SKILL open a submenu; everything else is a direct demonstration.
; NOTHING HERE EXECUTES ANYTHING: §14 excludes functional magic, skills,
; defending, items and fleeing, so each is an animation and a message that
; says what it would do.
; -----------------------------------------------------------------------------
.proc bt_command_chosen
        lda bt_cmd
        cmp #BT_CMD_MAGIC
        beq open_sub
        cmp #BT_CMD_SKILL
        beq open_sub

        cmp #BT_CMD_ATTACK
        bne not_attack
        lda #0
        sta bt_target
        lda bt_flags
        and #<~BT_F_TSIDE           ; ATTACK targets the enemy side
        and #<~BT_F_ALL             ; and one enemy, not all of them
        sta bt_flags
        ; ---- BPI-001-A: ATTACK MUST SETTLE TOO ----
        ; The ability path has always settled before entering target
        ; selection; ATTACK set `bt_target` to 0 and entered TARGET with no
        ; settle at all, because the enemy side was believed to have no
        ; holes. AFTER the flags are written, so the predicate reads the
        ; right side.
        jsr bt_target_settle
        lda #BT_PHASE_TARGET
        sta bt_phase
        lda #BT_MSG_PICK_TARGET
        jsr bt_message
        jmp bt_menu_dirty           ; the menu cursor must disappear -- §4.3
not_attack:
        cmp #BT_CMD_DEFEND
        bne not_defend
        ldx bt_actor
        lda #BT_POSE_DEFEND
        sta bt_pose, x
        ; ---- 023-C.2: DEFEND publishes a request; bank 5 sets the flag ----
        lda act_stage
        bne def_pub
        lda #BT_CMD_DEFEND
        sta act_kind
        lda bt_actor
        sta act_target
        lda #ACT_STAGE_REQ
        sta act_stage
def_pub:
        lda #BT_MSG_DEFEND
        jsr bt_message
        jmp bt_begin_anim
not_defend:
        cmp #BT_CMD_ITEM
        bne not_item
        lda #BT_MSG_ITEM
        jsr bt_message
        jmp bt_begin_anim
not_item:
        ; ---- 027-B: FLEE PUBLISHES A REQUEST; BANK 5 ROLLS AND RESOLVES ----
        ; The same shape DEFEND has used since 023-C.2, and for the same
        ; reason: the addendum forbids this bank writing a `cb_*` field, so
        ; the escape chance, the draw and `cb_outcome` are all bank 5's. What
        ; this arm owns is the REQUEST, which is what gives a failed escape
        ; the existing turn-consumption path instead of a second one.
        lda act_stage
        bne flee_pub                ; an action is already in flight
        lda #BT_CMD_FLEE
        sta act_kind
        lda bt_actor
        sta act_target              ; the actor is its own subject
        lda #ACT_STAGE_REQ
        sta act_stage
flee_pub:
        lda #BT_MSG_FLEE
        jsr bt_message
        jmp bt_begin_anim

open_sub:
        lda #0
        sta bt_sub
        lda #BT_PHASE_SUBMENU
        sta bt_phase
        lda #BT_MSG_PICK_ABILITY
        jsr bt_message
        ; **THE COLUMN BECOMES THE ABILITY LIST** -- §4.2. Without this the
        ; command labels and the COMMAND cursor stayed on screen while the
        ; phase said SUBMENU: measured, the column still read `>MAGIC` with
        ; `bt_sub` at 0. Every phase change that alters what the column shows
        ; has to ask for the redraw.
        jmp bt_menu_dirty
.endproc

; -----------------------------------------------------------------------------
; bt_demo_dispatch -- A press in target selection.
;
; Plays the pose the chosen command implies, moves the actor forward, marks
; the target and publishes a message. **It changes no party state at all** --
; no HP, no MP, no experience, no inventory, no progression. §9 requires that
; and `HostBattleNoPartyWrites` asserts this file never names `party_put`.
; -----------------------------------------------------------------------------
.proc bt_demo_dispatch
        ; ---- 023-C.2: PUBLISH A REQUEST, RESOLVE NOTHING ----
        ; Bank 4 writes act_kind, act_target and act_stage and NOTHING else.
        ; It does not write act_actor -- that is the scheduler's -- and it
        ; does NOT begin playback: playback waits for ACT_STAGE_READY, which
        ; only bank 5 can publish. Properties 2, 3 and 11.
        lda act_stage
        bne pub_done            ; an action is already in flight: ignore
        lda act_committed
        bne pub_done
        lda bt_cmd
        sta act_kind
        ; **`bt_target` IS A FORMATION INDEX, NOT A COMBATANT SLOT.** The
        ; inherited cursor counts 0..3 within the side `BT_F_TSIDE` selects,
        ; so an enemy target is CB_ENEMY_BASE + bt_target. Publishing the raw
        ; index named PARTY SLOT 0 for every enemy attack, and the resolver's
        ; same-side check correctly refused it -- which is how the mapping
        ; error was found rather than silently resolving against an ally.
        lda bt_target
        ldy bt_flags
        tya
        and #BT_F_TSIDE
        bne same_side           ; set: the PARTY side, index == slot
        lda bt_target
        clc
        adc #CB_ENEMY_BASE
        jmp store_target
same_side:
        lda bt_target
store_target:
        sta act_target
        lda #ACT_STAGE_REQ
        sta act_stage
pub_done:
        ldx bt_actor
        lda bt_cmd
        cmp #BT_CMD_ATTACK
        bne magic_or_skill
        lda #BT_POSE_ATTACK
        sta bt_pose, x
        ; **NO INTERMEDIATE STATUS TEXT, 023-D.1 P01.** `BT_MSG_ATTACK` used to
        ; be published here, so the line read ATTACKING for the first frames of
        ; the animation and the outcome replaced it part-way through. The
        ; sequence the assignment asks for is: confirm, animate in silence,
        ; finish, THEN show the outcome. The string itself stays in bank 6 --
        ; removing it would shrink BTRES and change the message table's
        ; indices, which no part of this refinement needs.
        jmp common
magic_or_skill:
        lda #BT_POSE_CAST
        sta bt_pose, x
        lda bt_flags
        and #BT_F_ALL
        beq single
        lda #BT_MSG_CAST_ALL
        jsr bt_message
        jmp common
single:
        lda #BT_MSG_CAST_ONE
        jsr bt_message
common:
        ; ---- NO RESONANCE MARK ON AN ORDINARY ACTION ----
        ; **020-E.2 §2 REMOVED IT.** An ordinary attack, spell or skill must
        ; produce no orange diamond, sparkle or other unexplained indicator:
        ; a mark that nothing earns is a mark that cannot be read, and the
        ; Executive saw one on every confirmation.
        ;
        ; THE CAPABILITY IS DELIBERATELY KEPT, which §3 requires. `ind_mark`
        ; is still in the icon sheet, `bt_mark` and `bt_ehit` are still
        ; allocated, `bt_mark_pos` still resolves a position and
        ; `bt_draw_indicators` still draws a mark whenever `bt_mark` is not
        ; BT_NO_MARK. **Nothing in M2-D sets it**, so that path is
        ; unreachable today and is not dead code to be removed: it is the
        ; rendering half of an approved mechanic whose RULES are reserved.
        ; BATTLE_SYSTEM_DESIGN.md §3 keeps the design; assignment 020 §14
        ; excludes the execution.
        ;
        ; What it looked like before is worth keeping written down, because
        ; two of the three faults were in how it was SET rather than drawn:
        ; it never expired, and an ally action marked an unrelated enemy
        ; because `bt_mark` took `bt_target` whatever side was chosen while
        ; `bt_mark_pos` resolves through the ENEMY table. 020-E.1 §4.
        jmp bt_begin_anim
.endproc

; -----------------------------------------------------------------------------
; **BPI-001-R2: `bt_enemies_alive` IS GONE, AND ITS ABSENCE IS THE POINT.**
;
; It derived "no enemy is LIVE and ALIVE" from `cb_flags`, and `bt_pose_rest`
; turned that into the victory pose. Headquarters has ruled that the absence
; of living enemies **must not independently trigger victory presentation**:
; an empty formation is not an authoritative battle outcome, and treating it
; as one presents a conclusion the engine has not reached. R2 removes the
; trigger rather than gating it, because a gate on a condition no producer
; writes is a trigger waiting to be re-enabled by accident.
;
; The routine had exactly one caller, so retaining it would have left dead
; code in a switchable bank -- the shape decision record D3 retains three
; allocations under an explicit decision and this has none.
;
; **WHAT IS RETAINED IS THE ARTWORK AND THE RENDERER PATH.**
; `BT_POSE_VICTORY` is still a pose the compositor draws, still has its six
; compiled tiles, and is still reachable by an explicit write -- it is simply
; no longer DERIVED. It has left `bt_anim_tick`'s refresh set for that reason:
; a pose nothing re-derives is one an authoritative outcome producer can set
; and have held, which is exactly what deferring activation requires.
;
; `cb_outcome` is untouched and its contract is unchanged: no mechanic writes
; it, `world-combat` still asserts it stays zero, and R2 does not make it a
; victory flag by another name.
; -----------------------------------------------------------------------------

; -----------------------------------------------------------------------------
; bt_pose_rest -- the pose party slot X is DISPLAYED in at rest. -> A
;
; **DERIVED, NEVER STORED.** A stored "current presentation state" byte would
; need an invalidation point for every event that changes HP or liveness, and
; this project already paid for that shape once: `ent_count`, a stored
; population that let a prefix bound skip occupied slots. Deriving it makes a
; stale persistent pose unrepresentable, and costs no RAM.
;
; THE PRIORITY, which §4 fixes and which this is the ONE definition of:
;
;     KO  >  WEAK  >  idle (breathing)
;
; KO over everything, because §4 requires it override idle, movement and
; weakened alike -- a knocked-out member is knocked out whatever its HP reads.
;
; **VICTORY WAS BETWEEN KO AND WEAK AND BPI-001-R2 REMOVED IT FROM THIS
; LADDER ENTIRELY.** It was derived from "no enemy is LIVE and ALIVE", and
; Headquarters has ruled that condition must not independently trigger a
; victory presentation. The two orderings the old comment justified --
; victory over weak because a survivor at 10% HP has still won, KO over
; victory because the fallen do not salute -- are no longer decisions this
; routine makes, because it no longer produces victory at all. An
; authoritative outcome producer will write the pose explicitly and
; `bt_anim_tick` will leave it alone.
;
; THE WEAK THRESHOLD IS 25% OF MAXIMUM AND IS DISPLAY-ONLY. §4 proposes it in
; the absence of an approved one and forbids a gameplay modifier, so it is
; read HERE and nowhere else: nothing in resolution, accuracy, damage or
; scheduling consults it. The maximum comes from `pty_hpmax_*`, which M2-C
; already stores, so no new state is introduced -- and the compare is 16-bit
; because a character's maximum may exceed 255.
;
; X = party slot. Returns the pose in A. Clobbers A, Y, tmp4 and tmp5;
; PRESERVES X.
; -----------------------------------------------------------------------------
.proc bt_pose_rest
        lda cb_flags, x             ; party members are combatants 0..PTY_MAX-1
        and #CB_F_LIVE
        beq idle                    ; an empty slot draws nothing anyway
        lda cb_flags, x
        and #CB_F_ALIVE
        beq ko
        ; ---- WEAK: current HP <= maximum / 4 ----
        lda pty_hpmax_hi, x
        lsr a
        sta tmp4
        lda pty_hpmax_lo, x
        ror a
        sta tmp5                    ; maximum >> 1
        lsr tmp4
        ror tmp5                    ; maximum >> 2
        lda cb_hp_hi, x
        cmp tmp4
        bcc weak                    ; high byte already below the threshold
        bne idle                    ; high byte above it
        lda cb_hp_lo, x
        cmp tmp5
        beq weak                    ; exactly at the threshold counts as weak
        bcc weak
idle:
        lda frame_count
        and #$10
        beq idle_a
        lda #BT_POSE_IDLE_B
        rts
idle_a:
        lda #BT_POSE_IDLE_A
        rts
ko:
        lda #BT_POSE_KO
        rts
weak:
        lda #BT_POSE_WEAK
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_hurt_tick -- produce and expire the transient damage reaction.
;
; §4: "Hurt must be transient and restore the correct persistent state
; afterward" and "Missed attacks must not trigger damage reactions."
;
; THE PRODUCER IS A CONFIRMED DAMAGING HIT ON A PARTY MEMBER, read from the
; resolver's own published outcome: AF_APPLIED set -- the resolver applied
; magnitude -- and AF_MISSED clear. A miss sets AF_MISSED and never
; AF_APPLIED, so a missed attack cannot reach the reaction at all; that is
; not a separate test but a property of the flags.
;
; IT IS AN EDGE, NOT A LEVEL. AF_APPLIED stays set for the rest of the action,
; so reacting to the level would re-arm the reaction every frame and it would
; never expire. `anm_kind` latches "this action's reaction has been shown"
; and is released when `act_stage` returns to IDLE, so one action produces
; exactly one reaction.
;
; NO NEW RAM: `anm_stage`, `anm_timer` and `anm_kind` are three bytes of the
; M2-F.1 overlay that `combat_sched.s` records as reserved and unused.
;   anm_kind   0 = no reaction shown for the action in flight, 1 = shown
;   anm_stage  the party slot the reaction is being shown on
;   anm_timer  frames remaining
;
; Clobbers A, X and Y.
; -----------------------------------------------------------------------------
; ---------------------------------------------------------------------------
; bt_death_tick -- F7-PRES-002. The enemy death dissolve's countdown.
;
; Four stages of eight frames. At each boundary the casualties' `q_which`
; bits are CLEARED so `bt_enemy_want` asks for them again and the painter
; takes the next quarter of their rows; the rows it has already taken stay
; blank, because nothing restores an enemy the want still asks for.
;
; **THE PHASE CLEARS ITSELF AT ZERO AND PERMANENCE TAKES OVER** -- `anm_kind`
; back to 0 makes the want's `D & q_which` term hold the now fully-blank
; casualty for the rest of the battle, which is the same byte 027-R1's
; correction reads.
;
; Clobbers A and the scratch `bt_enemy_dead` uses.
; ---------------------------------------------------------------------------
.proc bt_death_tick
        lda anm_kind
        cmp #2
        beq tick
        cmp #3
        beq holding             ; F7-PRES-003: the reading interval
        rts
holding:
        ; **THE CREATURE IS VISIBLE AND THE FIGURE IS READABLE THROUGHOUT.**
        ; Nothing wants it hidden: the reaction restored it and `q_which` lost
        ; its bit, so permanence contributes nothing, and the catch-up is
        ; blocked by this very latch being non-zero. The scheduler's enemy
        ; turn and `cb_terminal` are held by it too, so no later action and no
        ; victory can cut the interval short.
        dec anm_timer
        bne hold
        lda #2                  ; the interval is over: dissolve
        sta anm_kind
        lda #BT_DEATH_FRAMES
        sta anm_timer
        rts
tick:   lda anm_timer
        beq over
        dec anm_timer
        beq over
        lda anm_timer
        and #7
        bne hold                    ; mid-stage: let the pass finish
        jsr bt_enemy_dead
        eor #$FF
        and q_which
        sta q_which                 ; ask again for the next stage's rows
hold:   rts
over:   lda #0
        sta anm_kind
        rts
.endproc

.proc bt_hurt_tick
        ; ---- expire first, so a reaction lasts its full span ----
        ; **THE LATCH IS THE SIGNAL, NOT THE TIMER, AND THE OVERLAY PROBE
        ; FOUND THAT.** `anm_timer` is three bytes into the M2-E overlay, and
        ; `overlay_probe.s` writes an arbitrary pattern over all 288 of them
        ; every frame of the fixture build. A non-zero timer alone was read as
        ; a live countdown, so the probe's own value was decremented and byte
        ; 222 no longer held the pattern it reported -- measured in the gate.
        ;
        ; Requiring the latch to hold exactly the value `bt_hurt_tick` writes
        ; is the precise reading of a two-valued latch and makes the pair
        ; self-consistent: only this routine can start a countdown, and a
        ; value it did not write cannot drive a pose. The pose write was
        ; already bounded by `cpx #PTY_MAX`, so nothing could be written out
        ; of range; what could happen is a reaction nobody asked for.
        lda anm_kind
        cmp #1
        beq reaction
        ; **THE RELEASE ARM MUST NOT CLEAR A DEATH LATCH, AND IT WAS.**
        ; `arm:` clears `anm_kind` whenever `act_stage` is not PLAY, which is
        ; right for a stale REACTION and wrong for the death presentation:
        ; measured, the dissolve was cut off at `anm_timer` 19 with the
        ; creature still partially dissolved, and the catch-up then blanked
        ; the rest in one frame -- a progressive effect that ended in a jump.
        ; 027-R2 hid it because the four stages had already finished by the
        ; time the clear landed; the reading interval moved the clear 15
        ; frames earlier and exposed it. Kinds 2 and 3 own the latch until
        ; their own countdowns end it.
        cmp #2
        bcs presenting_death
        jmp arm
presenting_death:
        rts
reaction:        lda anm_timer
        beq arm
        dec anm_timer
        bne arm
        ; ---- 024-E-R2 §C2: THE STRUCK ENEMY IS RELEASED HERE ----
        ; **`bt_anim_tick`'s COMPLETION IS TOO LATE, AND MEASUREMENT SAID SO.**
        ; `bt_hurt_tick` runs from the NON-ANIM arm, so a reaction armed while
        ; damage applies is expired during the READING HOLD -- after the
        ; completion has already cleared `bt_ehit` once. The byte then kept
        ; naming the struck enemy until the END of the NEXT animation, which
        ; is the enemy's own turn: `bt_enemy_want` tests the reaction first,
        ; found a stale subject with an expired timer, and suppressed the
        ; attack cadence entirely. Measured: an enemy attack with `bt_ehit`
        ; reading 0 for all 48 frames of its playback and ZERO absences.
        ;
        ; The reaction's own expiry is the right owner. The completion's clear
        ; is retained: it covers a reaction the action's end interrupts.
        ; **THE HIDDEN SET IS NARROWED TO THE CASUALTIES, NOT CLEARED.**
        ; F5-PRES-001 cleared it outright, which was right while nothing
        ; stayed hidden past a reaction; 027-C made a defeated creature's
        ; removal permanent, so clearing it said "nothing is hidden" of a
        ; screen with a creature missing from it -- and F7-PRES-001's
        ; permanence term reads exactly this byte. The survivors' bits go and
        ; the casualties' remain, which is what the screen shows.
        lda #0                      ; F5-PRES-001: the whole struck SET
        sta bt_ehit
        jsr bt_enemy_dead
        sta tmp3                    ; D, kept for the hand-over below
        and q_which
        sta q_which
        ; ---- F7-PRES-002: THE REACTION HANDS OVER TO THE DEATH PHASE ----
        ; **THIS IS THE BOUNDARY §2 MAKES BINDING.** The reaction has just
        ; finished and every casualty is back on screen beside the survivors,
        ; because permanence is suspended for its duration -- so the normal
        ; damage feedback has played for a lethal hit exactly as it does for
        ; a nonlethal one. Only now does the creature begin to go.
        ;
        ; The dying set is DERIVED: a defeated enemy whose artwork is still on
        ; screen is `D & ~q_which`, and `q_which` was narrowed to the
        ; casualties two instructions ago -- so a non-zero result means at
        ; least one casualty is visible and needs taking away. No byte names
        ; the set, so a stale one is unrepresentable and a revival simply
        ; leaves it.
        ; D is already in `tmp3` from the narrowing above -- the second
        ; `bt_enemy_dead` call this used to make was five bytes for an
        ; answer two instructions old.
        lda q_which
        eor #$FF
        and tmp3
        beq no_death                ; nothing defeated is still on screen
        ; F7-PRES-003: the READING INTERVAL first. `anm_kind` 3 holds the
        ; creature on screen with its damage figure still up; the dissolve
        ; follows when it expires.
        lda #3
        sta anm_kind
        lda #BT_DEATH_HOLD
        sta anm_timer
        rts                         ; the pose restore belongs to a PARTY
                                    ; reaction; an enemy death has none
no_death:
        ldx anm_stage
        cpx #PTY_MAX
        bcs arm                     ; an enemy reacted: no party pose to
                                    ; restore, which is what PTY_MAX encodes
        jsr bt_pose_rest            ; RESTORE THE PERSISTENT STATE, not idle
        sta bt_pose, x
arm:
        ; ---- F5-PRES-002: A REACTION MAY ONLY ARM ONCE PLAYBACK HAS BEGUN --
        ; **`AF_APPLIED` ALONE IS NOT "THE BLOW HAS LANDED ON SCREEN", AND FOR
        ; A GROUP ACTION IT PRECEDES THE ATTACK ANIMATION BY ELEVEN FRAMES.**
        ; `bt_begin_anim` runs when bank 5 publishes `ACT_STAGE_READY`, which
        ; is AFTER the whole entry walk -- and a multi-entry action walks one
        ; entry per frame, raising AF_APPLIED on the first of them. This test
        ; was `bne live_action`, true of every non-zero stage, so the reaction
        ; armed in the middle of resolution while the phase was still TARGET.
        ; Traced on the Celestina ROM, all-foes ability, four enemies:
        ;
        ;    f  phase  stage flags ehit kind timer  enemies
        ;    4  TARGET     2    10    1    1    20  CCCC   <- armed
        ;    5  TARGET     3     0    1    1    20  BCCC   <- already blanked
        ;   16  ANIM       7    90    F    1     9  BBBC   <- animation STARTS
        ;
        ; `ACT_STAGE_PLAY` is the stage bank 4 itself sets when it arms
        ; playback, so requiring it makes the producer "the animation for this
        ; action has started" instead of "some damage has been computed". It
        ; introduces NO DELAY: `bt_hurt_tick` runs from the non-ANIM arm, so
        ; the first frame it can arm on is still the frame after the animation
        ; ends -- which is exactly where the single-target case already armed,
        ; and why that case never showed the defect.
        ;
        ; Stages 2-5 now take the release path, which is correct and not
        ; merely harmless: no reaction has been armed during resolution, so
        ; clearing a latch that is already zero costs nothing, and the latch
        ; must still be released when the action ends at stage 0.
        lda act_stage
        cmp #ACT_STAGE_PLAY
        beq live_action
        lda #0
        sta anm_kind
        rts
live_action:
        lda anm_kind
        bne done                    ; already shown for this action
        ; **ONE READ OF `act_flags`, NOT TWO, AND THAT IS WHAT PAID FOR THE
        ; COMPARE ABOVE.** APPLIED set and MISSED clear is exactly
        ; `flags & (AF_APPLIED | AF_MISSED) == AF_APPLIED`; the two-read form
        ; cost five bytes more and no additional allocation is authorized.
        lda act_flags
        and #(AF_APPLIED | AF_MISSED)
        cmp #AF_APPLIED
        bne done                    ; nothing applied, or it missed
        ldx act_target
        cpx #PTY_MAX
        bcc party_hit
        ; ---- 024-E-R2 §C2: THE VICTIM IS AN ENEMY, AND NOW IT REACTS ----
        ; "`bt_ehit` is written in three places and never read: no damage
        ; reaction renders at all" was M2-D's deferral and this closes it. The
        ; byte already meant "which enemy shows a damage reaction"; what was
        ; missing was a producer that named one and a consumer that drew it.
        ;
        ; **`anm_stage` IS SET OUT OF PARTY RANGE ON PURPOSE.** It names the
        ; slot whose pose the expiry restores and whose sprites `bt_compose`
        ; withholds for the impact flicker, and an enemy has neither -- so
        ; PTY_MAX makes both skip, through bounds tests they already perform,
        ; rather than through a second condition that could disagree.
        txa
        sec
        sbc #CB_ENEMY_BASE
        cmp #CB_ENEMY_MAX
        bcs done                    ; not an enemy slot either: nothing reacts
        ; ---- F5-PRES-001: THE SET IS ALREADY BUILT, BY RESOLUTION ----
        ; `do_apply` ORs a bit for every entry that LANDS, which is the only
        ; place that knows. This arm no longer names a subject: it arms the
        ; countdown, and `bt_enemy_want` walks the set.
        ldx #PTY_MAX
        bne arm_react               ; always: PTY_MAX is not zero
party_hit:
        lda #BT_POSE_HURT
        sta bt_pose, x
        ; ---- 024-E-R1: ASK FOR THE HP FIGURES, HERE AND NOWHERE ELSE ----
        ; Correcting the panel's SOURCE was only half of it. Nothing
        ; requested a refresh when damage applied, so the figures updated
        ; only at the next actor change and TRAILED BY A WHOLE ACTION --
        ; measured, the panel read 34, 31, 28 while the combatant was at 31,
        ; 28, 25. A player watching a blow land saw the previous blow's
        ; number.
        ;
        ; This is the one place in the runtime that knows damage was APPLIED
        ; to a party member and was not a miss, which is exactly the
        ; condition the figures must follow, so the request belongs here
        ; rather than in a second predicate that could disagree with this
        ; one. `bt_names_dirty` is the existing signal and the redraw now
        ; carries HP, so the cost is three bytes and no new state.
        jsr bt_names_dirty          ; it touches only A and bt_flags, so the
                                    ; victim's slot survives in X
arm_react:
        stx anm_stage
        lda #BT_HURT_FRAMES
        sta anm_timer
        lda #1
        sta anm_kind
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_begin_anim -- start the demonstration animation.
; -----------------------------------------------------------------------------
.proc bt_begin_anim
        ; ---- 023-C.2: PLAYBACK BEGINS ONLY AFTER RESOLUTION READINESS ----
        ; and it marks ACT_STAGE_PLAY, so a second entry cannot start a
        ; second playback for one action. Properties 11 and 12.
        lda act_stage
        cmp #ACT_STAGE_READY
        bne anim_refuse
        lda #ACT_STAGE_PLAY
        sta act_stage
        lda #BT_PHASE_ANIM
        sta bt_phase
        ; **EVERY SELECTION CURSOR DISAPPEARS DURING THE ANIMATION** -- §4.6.
        ; The battlefield cursor goes because `bt_draw_indicators` only draws
        ; it in BT_PHASE_TARGET; the menu cursor needs the column redrawn,
        ; because it is background tiles and nothing else would erase it.
        jsr bt_menu_dirty
        lda #BT_ANIM_FRAMES
        sta bt_timer
        lda #0
        sta bt_adv
        rts
anim_refuse:
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_anim_tick -- advance the demonstration animation.
;
; §7 asks for demonstration animation PLAYBACK rather than functional combat
; execution, so this is a timer: the actor advances, holds its pose, returns,
; and the scene goes back to the menu. There is no action resolution anywhere
; in it.
; -----------------------------------------------------------------------------
.proc bt_anim_tick
        ; ---- F7-PRES-002: THE DISSOLVE TICKS IN EVERY PHASE ----
        ; **IT CANNOT LIVE ON THE NON-ANIM ARM AND THE SCHEDULER STALL PROVED
        ; IT.** `bt_hurt_tick` runs from the non-ANIM arm alone, which is
        ; right for a damage reaction -- that one belongs to the reading hold
        ; -- and fatal for a death dissolve: the enemy turn is held while
        ; `anm_kind` is non-zero, the player can still act, a player action
        ; puts the phase into ANIM, the countdown stops advancing and nothing
        ; ever clears the latch. Measured: `cb_turn` 0x00 with no actor after
        ; 240 frames, a round that never resumed.
        ;
        ; The dissolve is PRESENTATION and runs on its own clock, so it ticks
        ; here, before the phase is consulted at all.
        jsr bt_death_tick
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq running
        ; outside an animation the idle pose breathes, so a line of four
        ; figures does not read as a screenshot
        ; ---- 023-D.1 P01: the reading hold expires here ----
        ; Outside an animation a non-zero `bt_timer` is the outcome's reading
        ; period. When it runs out the command prompt returns -- which is the
        ; one place it is restored after an action, so a cancellation path
        ; cannot reach it.
        lda bt_timer
        beq breathe
        dec bt_timer
        bne breathe
        ; ---- 024-E-R2 §3 A1: THE PROMPT FOLLOWS OWNERSHIP ----
        ; **THIS PUBLISHED `CHOOSE A COMMAND` UNCONDITIONALLY.** The reading
        ; hold expires after EVERY action, including an enemy's, so the prompt
        ; returned whether or not a party actor would own the next turn -- and
        ; then sat there through initiative generation, actor selection and
        ; the next enemy's whole turn, because nothing clears the line. That
        ; is the misleading prompt §3 calls unacceptable.
        ;
        ; A1 requires the scheduler be authoritative and forbids inferring an
        ; interactive turn from MENU alone, so the publication is now gated on
        ; `bt_highlight_on` -- which IS that verdict: stage ACTIVE, a party
        ; actor published, no action in flight, an interactive phase. When it
        ; is false the line is CLEARED instead, so the hold's outcome does not
        ; linger either.
        ; ---- F7-PRES-004: A CONCLUDED BATTLE KEEPS ITS RESULTS UP ----
        ; **AUTOMATIC RETURN IS GONE, SO THIS LINE OUTLIVES THE HOLD.** While
        ; the scene left by itself the prompt-or-clear below was harmless:
        ; the reading hold expired a frame or two before the exit. Now the
        ; results must stay up until the player presses A, and measured on
        ; the first build of this correction the line went BLANK a second
        ; after `VICTORY 16` appeared -- the outcome was right, the scene was
        ; waiting correctly, and there was nothing on screen to acknowledge.
        ;
        ; Neither arm may run once an outcome is published: the prompt would
        ; replace the results and the clear would erase them.
        lda cb_outcome
        bne breathe
        jsr bt_highlight_on
        beq hold_clear
        lda #BT_MSG_CHOOSE
        jsr bt_message
        jsr bt_menu_dirty
        jmp breathe
hold_clear:
        ldx #BT_MSG_ROW + 1
        lda #1
        jsr wtext_cursor
        ldy #15
        jsr wtext_clear
breathe:
        ; ---- BPI-001-B: THE RESTING POSE IS DERIVED, PER SLOT ----
        ; This used to compute ONE idle pose for the whole party and store it
        ; into any slot already showing an idle pose. That is now
        ; `bt_pose_rest` evaluated per slot, so KO, VICTORY and WEAK reach the
        ; screen through the same path the breathing always used -- and
        ; because it is DERIVED, a member whose HP or liveness changed while
        ; another member was acting is displayed correctly on the next frame
        ; with nothing to invalidate.
        ;
        ; THE REFRESH SET IS THE DERIVED POSES, NOT JUST THE IDLES. A slot
        ; showing WALK, ATTACK, CAST, DEFEND or HURT is mid-action and must be
        ; left alone; a slot showing an idle, WEAK or KO is at rest and is
        ; re-derived. Leaving WEAK and KO out of the refresh set would freeze a
        ; member in the pose it had when its HP last changed.
        ;
        ; **BPI-001-R2 TOOK VICTORY OUT OF THIS SET, AND THAT IS WHAT RETAINS
        ; THE RENDERER SUPPORT RATHER THAN REMOVING IT.** The set is exactly
        ; the poses `bt_pose_rest` can PRODUCE, and R2 removed victory from
        ; that ladder; leaving it here would mean an explicitly written victory
        ; was overwritten by an idle on the very next frame, which would make
        ; the approved artwork unreachable even by an authoritative outcome
        ; producer -- the opposite of deferring its activation. Out of the set,
        ; a written victory is HELD, like every other pose nothing derives.
        ; **TWO RANGE TESTS, NOT FOUR COMPARES.** The refresh set is
        ; {IDLE_A 0, IDLE_B 1, WEAK 7, KO 8} and its complement is
        ; {WALK 2 .. HURT 6} and {VICTORY 9} -- so "below WALK" catches the
        ; idles, "below WEAK" rejects everything mid-action, and "at or above
        ; VICTORY" rejects the pose BPI-001-R2 took out of this set. Seven
        ; bytes of bank 4 recovered, which §6 requires be found rather than
        ; requested, and the SET IS UNCHANGED -- a reader can check that
        ; against the four constants.
        ldx #0
rest_loop:
        ldy bt_pose, x
        cpy #BT_POSE_WALK
        bcc refresh                 ; 0, 1: the two idles
        cpy #BT_POSE_WEAK
        bcc rest_next               ; 2..6: mid-action, left alone
        cpy #BT_POSE_VICTORY
        bcs rest_next               ; 9: not derived since BPI-001-R2
refresh:
        jsr bt_pose_rest
        sta bt_pose, x
rest_next:
        inx
        cpx #PTY_MAX
        bne rest_loop
        jmp bt_hurt_tick

running:
        dec bt_timer
        bne moving
        ; ---- done: everyone back to their RESTING pose, back to the menu ----
        ; **NOT AN UNCONDITIONAL IDLE_A ANY MORE, AND THAT IS WHAT MAKES HURT
        ; TRANSIENT AND KO PERSISTENT.** §4 requires hurt restore "the correct
        ; persistent state afterward" and KO to override idle; writing IDLE_A
        ; to all four here would have stood a knocked-out member back up at
        ; the end of every action.
        ldx #0
:       jsr bt_pose_rest
        sta bt_pose, x
        inx
        cpx #PTY_MAX
        bne :-
        lda #0
        sta bt_adv
        ; **THE MARK AND THE DAMAGE REACTION EXPIRE HERE.** 020-E.1 §4 -- no
        ; unexplained graphic may remain after action execution, and this is
        ; where the action ends.
        ;
        ; **THE COMPLETION NO LONGER CLEARS `bt_ehit`, AND REMOVING THAT IS
        ; WHAT MADE OPTION A WORK AT ALL.** It used to, and `bt_hurt_tick`
        ; wrote the subject again afterwards from `act_target` -- so the clear
        ; was harmless. With resolution owning the set, the order is fatal:
        ; measured frame by frame, `do_apply` set `ehit=01`, this site cleared
        ; it to 00 on the next frame, and `bt_hurt_tick` then armed the
        ; countdown over an EMPTY set -- `bt_enemy_want` fell through to the
        ; attack arm and nothing was ever blanked.
        ;
        ; The reaction's own expiry in `bt_hurt_tick` is the sole owner now,
        ; and a stale set cannot reach the next action because `commit` clears
        ; both masks once per action.
        ;
        ; `bt_mark` still NAMES an enemy and keeps `BT_NO_MARK`: zero is
        ; enemy 0 and left the mark permanently applied to it.
        lda #BT_NO_MARK
        sta bt_mark
        lda #BT_PHASE_MENU
        sta bt_phase
        ; ---- THE COMPLETION PUBLICATION, AT THE REAL BOUNDARY (P07) ----
        ; This is where the inherited animation ENDS: `bt_timer` reached zero,
        ; the poses are back to idle and the phase returns to the menu. The
        ; publication belongs here and nowhere else -- a parallel timer
        ; reaching zero elsewhere is a different event that merely happens to
        ; take a similar number of frames.
        ;
        ; **ANCHORED ON THE MARK EXPIRY ABOVE IT, NOT ON THE PHASE RESTORE.**
        ; The four lines `lda #BT_PHASE_MENU / sta bt_phase /
        ; lda #BT_MSG_CHOOSE / jsr bt_message` occur THREE times in this file
        ; -- here and in two cancel paths -- so a change anchored on them
        ; would put a completion publication on a CANCELLATION.
        ;
        ; Bank 4's entire authority here is the claim and the stage nibble: it
        ; reports WHOSE turn finished and returns the round to TURN_SELECT. It
        ; does not set an ACTED bit, move the cursor or choose the next actor
        ; -- all three are bank 5's, so there is exactly one place each is
        ; decided.
        lda act_actor
        sta anm_subject
        lda cb_turn
        and #CB_CURSOR_MASK
        ora #CB_STAGE_SELECT
        sta cb_turn
        ; **NO LATCH IS CLEARED HERE.** Addendum §1.9: the presentation may
        ; never clear act_committed, act_cost_paid, act_entry_done,
        ; act_res_done or act_sec_done, nor advance act_hit_idx. Retirement
        ; is bank 5's, and it tests this SELECT release as condition 7.
        ; ---- 023-D.1 P01: THE READING HOLD ----
        ; The prompt is NOT restored here any more. Bank 5 publishes the
        ; outcome as soon as it sees the animation has ended -- it watches for
        ; `bt_phase` leaving ANIM, which the line above has just done -- and
        ; the prompt comes back only after `BT_READ_FRAMES`. `bt_timer` is
        ; re-armed for that, the same byte the animation just released, so the
        ; hold costs no new RAM.
        ;
        ; **RETIREMENT WAITS THIS OUT, AND THAT IS CORRECT.** `do_retire`
        ; requires `bt_timer` == 0, so the turn completes after the player has
        ; read the result rather than during it. The completion publication
        ; above is unchanged and still happens at the animation's real
        ; boundary.
        lda #BT_READ_FRAMES
        sta bt_timer
        rts

moving:
        ; ---- BPI-001-C: THE ACTING POSE IS SEQUENCED, NOT HELD ----
        ; §5 replaces the static pose displacement with a state-driven
        ; sequence and names six stages. They are derived from `bt_timer`, the
        ; same countdown the displacement triangle already uses, so the
        ; sequence and the movement cannot drift apart and no new state is
        ; introduced.
        ;
        ; **THE BOUNDARIES ARE FRACTIONS OF THE DURATION, NOT FRAME COUNTS,
        ; WHICH IS WHY BPI-001-R1 RE-TIMED NOTHING HERE.** Raising
        ; BT_ANIM_FRAMES from 32 to 48 rescaled every stage in proportion and
        ; this arm is unchanged. On BT_ANIM_FRAMES = 48, counting DOWN:
        ;
        ;   t = 48        READY        the frame the action is confirmed on
        ;   t = 47..36    ADVANCE      walking out, displacement rising
        ;   t = 35..24    STRIKE       the blow, reaching peak reach at t = 24
        ;   t = 23..12    RECOVERY     the follow-through, still committed
        ;   t = 11..1     RETURN       walking back, displacement falling
        ;   t =  0        RESTORATION  `running:` writes bt_pose_rest
        ;
        ; STRIKE AND RECOVERY SHARE THE ATTACK ARTWORK, which is all the
        ; approved ten-pose contract provides -- §5 says use the existing
        ; allocation and forbids additional frames, and the CH002-B notes
        ; record that separate windup and recovery artwork would expand the
        ; pose table and needs authorisation. What changes is that the travel
        ; is now WALK rather than the strike pose held across it.
        ;
        ; **IT CHANGES NOTHING BUT THE DISPLAYED POSE.** The timer, the
        ; triangle, the resolution, the damage, the turn consumption and the
        ; reading hold are untouched; this arm writes `bt_pose` and nothing
        ; else, so an action cannot resolve twice or resolve differently.
        ; ---- M2-F.4 024-C1: WHOSE ACTION IS BEING PLAYED BACK? ----
        ; **`bt_actor` IS STALE DURING AN ENEMY TURN AND THAT MADE A PARTY
        ; MEMBER WALK FORWARD WHILE AN ENEMY ATTACKED IT.** `cb_sync_actor`
        ; deliberately leaves `bt_actor` untouched for an enemy actor -- an
        ; enemy index would read past every PTY_MAX-long array -- so it still
        ; names whichever party member acted last, and the guard below, which
        ; only bounds the INDEX, passed. Measured on the first working enemy
        ; turn: `walk idle_a idle_a idle_a` across the enemy's playback.
        ;
        ; `act_actor` is the combatant the resolver is actually resolving for,
        ; so it is the one this must test. An enemy's playback animates no
        ; party artwork at all -- correct, because the enemies are BACKGROUND
        ; tiles and have no poses -- and the message line carries the event
        ; instead, which is 024 §6 C4.
        ; **`no_advance`, NOT `pose_done`** -- the displacement triangle sits
        ; past `pose_done` and is applied to `bt_actor` by the compositor, so
        ; stopping at the pose alone would have left the stale member SLIDING
        ; forward through the enemy's attack without changing posture. The
        ; enemy arm needs both suppressed, and `no_advance` is the existing
        ; path that writes `bt_adv` = 0 -- the same one DEFEND uses.
        lda act_actor
        cmp #PTY_MAX
        bcs no_advance              ; an ENEMY is acting: no party artwork moves
        lda bt_cmd
        cmp #BT_CMD_DEFEND
        beq pose_done               ; the guard is held; it is not a move
        ; ---- 024-E-R2 §A2: THE ARTWORK FOLLOWS `act_actor`, NOT `bt_actor` --
        ; **A2 GAVE `bt_actor` A SECOND MEANING AND THIS READ THE OLD ONE.**
        ; It is now "which NAME is highlighted", and the highlight is absent
        ; during playback by §4.6 -- so `cb_sync_actor` writes CB_EMPTY on the
        ; first ANIM frame and this test refused every slot. Measured: the
        ; acting member held ONE pose for the whole animation and did not
        ; advance, which reads as the sequencer being broken.
        ;
        ; `act_actor` is the combatant the resolver is resolving for and the
        ; guard four lines above has already proved it is a party slot, so the
        ; range test here is redundant and goes with it -- four bytes back
        ; toward §6's "find them rather than request them".
        ldx act_actor
        lda bt_timer
        cmp #(BT_ANIM_FRAMES - BT_ANIM_FRAMES / 4)
        bcs travelling              ; READY and ADVANCE
        cmp #(BT_ANIM_FRAMES / 4)
        bcc travelling              ; RETURN
        ; ---- STRIKE and RECOVERY: the action's own pose ----
        ; ATTACK strikes; MAGIC, SKILL and ITEM present a cast. §5 asks that
        ; casting and item presentation be evaluated separately from a
        ; physical attack, and this is where they differ -- the travel is the
        ; same walk for both.
        lda bt_cmd
        cmp #BT_CMD_ATTACK
        bne casting
        lda #BT_POSE_ATTACK
        jmp store_pose
casting:
        lda #BT_POSE_CAST
        jmp store_pose
travelling:
        lda #BT_POSE_WALK
store_pose:
        sta bt_pose, x
pose_done:
        ; ADVANCE then RETURN -- §7's "basic advance and return movement".
        ; The first half of the timer moves the actor toward the enemies and
        ; the second half brings it back, so the offset is a triangle.
        ; ---- 023-D.1 P02: DEFEND STAYS IN FORMATION ----
        ; The advance-and-return triangle is for an attack reaching its
        ; target. Defending is not a move toward anything, and the Executive
        ; asked for the character to hold its authored position; the defensive
        ; POSE is untouched and still set at selection, and DEFEND's mechanics
        ; and turn consumption are unaffected. A dedicated defensive animation
        ; is explicitly not part of this assignment.
        ; ---- BPI-001-R1: THE REACH IS A RAMP, NOT A SHIFT ----
        ; This was `asl a` on both sides -- displacement = phase * 2 -- which
        ; made the reach a FUNCTION OF THE DURATION. At 48 frames that same
        ; expression reaches 48 pixels, half again as far as the approved
        ; composition allows, so §2's "decouple animation duration from travel
        ; distance" is this change and not the constant. The per-frame step is
        ; now 32/24, which is neither an integer nor a shift, so the ramp is a
        ; table -- computed from the two constants at assembly time.
        lda bt_cmd
        cmp #BT_CMD_DEFEND
        beq no_advance
        lda bt_timer
        cmp #BT_ADV_HALF
        bcc returning
        lda #BT_ANIM_FRAMES
        sec
        sbc bt_timer                ; 0 on the first frame, BT_ADV_HALF at peak
        ; A PHASE THAT BECAME A TABLE OFFSET GETS BOUNDED. A `bt_timer` above
        ; BT_ANIM_FRAMES underflows the subtraction into $D8-$FF and would read
        ; whatever follows the ramp as a displacement -- the `ent_def` and
        ; `pty_resolve` hazard again, and the reason `bt_hurt_tick` gates on an
        ; exact value. The return side needs no clamp: `bcc` above already
        ; bounds it below BT_ADV_HALF.
        cmp #(BT_ADV_HALF + 1)
        bcc advancing
        lda #BT_ADV_HALF            ; clamped to full reach, never past it
advancing:
        tay
        lda bt_adv_ramp, y
        sta bt_adv
        rts
no_advance:
        lda #0
        sta bt_adv
        rts
returning:
        ldy bt_timer                ; falls BT_ADV_HALF-1 .. 0
        lda bt_adv_ramp, y
        sta bt_adv
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_adv_ramp -- how far forward the acting member stands, by triangle phase.
;
; BPI-001-R1 §1 and §2: 48 frames of duration, 32 pixels of reach, and the two
; are now independent. Entry p is the displacement at phase p of either side of
; the triangle, p running 0 at the formation position to BT_ADV_HALF at full
; reach. The advance indexes it with `BT_ANIM_FRAMES - bt_timer` and the return
; with `bt_timer` directly, which is what makes the movement SYMMETRICAL by
; construction: both sides read the same table, so no separate return
; expression exists to disagree with the advance.
;
; **COMPUTED, NOT TABULATED.** `(p * BT_ADV_PIXELS + BT_ADV_HALF / 2) /
; BT_ADV_HALF` is rounding division evaluated by ca65, so changing either
; constant regenerates the ramp and cannot leave a stale table behind -- the
; defect class this project has recorded four times as a second copy. At 48 and
; 32 it yields 0, 1, 3, 4, 5, 7, 8, ... 31, 32: steps of 1, 1, 2 repeating,
; monotonic, which is as smooth as an integer pixel grid permits at 4/3 of a
; pixel per frame.
;
; BT_ADV_HALF + 1 entries, because phase BT_ADV_HALF itself is reachable: 25
; bytes of bank 4, which is SWITCHABLE and holds 8,192, so this is growth
; against the window and not against a fixed-bank ceiling.
bt_adv_ramp:
.repeat ::BT_ADV_HALF + 1, p
        .byte (p * ::BT_ADV_PIXELS + ::BT_ADV_HALF / 2) / ::BT_ADV_HALF
.endrepeat

; -----------------------------------------------------------------------------
; bt_compose -- one frame of OAM: the party, then the three indicators.
;
; THE PARTY FIRST, so it holds the low slots and is the last thing the
; hardware drops on a crowded line -- the same reason `player_draw` runs
; before `ent_draw_all` in the exploration loop.
;
; THE SPRITE BUDGET: four 16x24 members is 24 of 64, and the indicators are
; one each. BATTLE_SCENE.md §5 carries the arithmetic, and because the party
; positions are staggered by more than the sprite height NO TWO MEMBERS SHARE
; A SCANLINE -- the party contributes at most 2 sprites to any scanline of
; the hardware's 8. `validate_battle` enforces the stagger at compile time.
; -----------------------------------------------------------------------------
.proc bt_compose
        jsr ms_begin

        lda #0
        sta cnt0
party_loop:
        ldx cnt0
        lda pty_id, x
        cmp #PTY_EMPTY
        beq next_member             ; an empty slot draws nothing

        ; ---- 024-E-R2 §5 C1: THE IMPACT FLICKER ----
        ; **THE 20-FRAME HURT POSE WAS NOT NOTICEABLE AND THIS IS WHY.** The
        ; hurt artwork differs from an idle by a changed posture inside one
        ; 16x24 frame, and it is shown for a third of a second while the
        ; player is watching the enemy side of the battlefield. A posture
        ; change at that size, that briefly, off the centre of attention, is
        ; simply not a signal.
        ;
        ; Withholding the member for alternate pairs of frames makes the
        ; impact read as a FLICKER -- the classic NES-era reaction -- and it
        ; is visible wherever the player happens to be looking, because
        ; something appears and disappears rather than merely changing shape.
        ; The approved hurt artwork still draws on the frames it is present,
        ; so §6's artwork protections are untouched.
        ;
        ; **NO NEW STATE AND NO NEW TIMING.** `anm_stage` already names the
        ; member reacting and `anm_timer` already counts the approved 20
        ; frames down, both set by `bt_hurt_tick`; bit 1 of the countdown
        ; gives two frames on, two off, five times. The reaction's length is
        ; unchanged, which §8 requires.
        lda anm_kind
        beq draw_member             ; no reaction in flight
        lda anm_stage
        cmp cnt0
        bne draw_member             ; a different member is reacting
        lda anm_timer
        and #$02
        bne next_member             ; the withheld half of the flicker
draw_member:

        ldx cnt0
        lda bt_party_x, x
        sta tmp0
        ; **ONE OFFSET NOW: `bt_adv`, WHICH THE ACTION ANIMATION DRIVES.**
        ; 022-E.7 §5 removes the automatic ready displacement -- the acting
        ; member no longer steps toward the enemies while it is merely
        ; CHOOSING. Every party member stands at its authored position in the
        ; command, ability and target phases, and the acting member is
        ; identified by its highlighted NAME alone.
        ;
        ; **THE PLAYBACK ADVANCE IS UNTOUCHED AND IS WHY THIS IS A DELETION
        ; RATHER THAN A REWRITE.** `bt_adv` is the animation's own offset,
        ; written by `bt_anim_tick` and cleared on entry; it still applies to
        ; the acting member only, still subtracts (the enemies are on the
        ; LEFT), and still returns to zero when the playback ends. What is
        ; gone is the SECOND offset that used to stack onto it during the
        ; selection phases, and the `bt_ready_offset` predicate that gated it.
        ;
        ; **IT WAS A PRESENTATION OFFSET, NOT FORMATION STATE**, which is what
        ; makes its removal safe: `bt_party_x` was never written, so the
        ; front/back row assignment this reads was never affected by it and is
        ; not affected by its absence.
        ; **AND SO DOES THE DISPLACEMENT** -- 024-E-R2 §A2. Same reason as
        ; the sequencer's: `bt_actor` is CB_EMPTY throughout a playback now,
        ; so comparing against it left every member at its authored position
        ; for the whole action. `act_actor` is CB_EMPTY outside a turn and an
        ; enemy index during an enemy's, neither of which can equal a party
        ; slot, so the single comparison still carries all three cases.
        cpx act_actor
        bne no_adv
        sec
        sbc bt_adv
        sta tmp0
no_adv:
        lda #0
        sta ms_px_hi
        lda tmp0
        sta ms_px
        ldx cnt0
        lda bt_party_y, x
        sta ms_py
        lda #0
        sta ms_py_hi

        ; ---- the tile base for THIS character's current pose ----
        ; Four designs mean four pose sets laid out consecutively, so the
        ; lookup is bt_pose_tile[char_offset + pose]. `bt_char_offset` turns
        ; the slot into that first term without a multiply.
        ;
        ; THE CHARACTER IS THE PARTY SLOT, NOT pty_id. The four sheets are
        ; authored one per SLOT -- battle.json's character_sheets is in slot
        ; order -- so a party of two occupying slots 0 and 3 shows designs 0
        ; and 3 rather than the designs of whichever characters are in them.
        ; PARTY_STATE.md's sprite reference is the overworld's and is
        ; deliberately not reused here.
        ldx cnt0
        lda bt_char_offset, x
        clc
        adc bt_pose, x
        tay
        lda bt_pose_tile, y
        sta tmp2
        lda cnt0
        and #$03                    ; one sprite palette per member
        sta tmp3
        jsr ms_draw_16x24_at

next_member:
        inc cnt0
        lda cnt0
        cmp #PTY_MAX
        bne party_loop

        jsr bt_draw_indicators
        jmp ms_end
.endproc

; -----------------------------------------------------------------------------
; bt_draw_indicators -- the active-character arrow, the targeting cursor and
;                       the Resonance mark. One sprite each.
; -----------------------------------------------------------------------------
.proc bt_draw_indicators
        ; **ONE CURSOR SYSTEM, 020-E §4.** There is no active-character arrow
        ; any more -- §4.1 forbids a second persistent cursor and the acting
        ; member is identified by its READY POSITION instead, in `bt_compose`.
        ; So the only selection sprite is the battlefield cursor, and it exists
        ; only while something on the battlefield is being chosen.
        lda bt_phase
        cmp #BT_PHASE_TARGET
        beq selecting
        ; ---- 024-E-R1 §4: WHO IS ATTACKING ----
        ; **THE EXECUTIVE COULD NOT TELL WHICH ENEMY WAS ACTING, BECAUSE
        ; NOTHING ON THE BATTLEFIELD SAID SO.** Enemies are BACKGROUND tiles
        ; with no poses, so an attacking one is visually identical to an idle
        ; one; the only cues were a message with no attacker in it and the
        ; target's flinch.
        ;
        ; §4 authorises reusing an existing targeting indicator, and this is
        ; exactly that: the SAME cursor sprite, the same artwork, the same
        ; palette, the same `bt_point_at` geometry -- pointed at the attacker
        ; during its playback instead of at a chosen target during selection.
        ; No new artwork, no new palette, no new CHR, no new RAM.
        ;
        ; It is drawn only while an ENEMY owns the action. A party member's
        ; own playback already identifies its actor by the ready position and
        ; the highlighted name, and §7 forbids a second persistent cursor.
        cmp #BT_PHASE_ANIM
        bne no_cursor
        lda act_actor
        sec
        sbc #CB_ENEMY_BASE
        cmp #CB_ENEMY_MAX
        bcs no_cursor               ; CB_EMPTY or a party actor: nothing
        ; **`jsr`, NOT `jmp`.** Jumping here would skip the Resonance mark
        ; below, which 020-E §8 requires survive every phase that hides a
        ; cursor.
        jsr bt_point_at_enemy
        jmp no_cursor
selecting:

        ; ALL-TARGET DRAWS ONE CURSOR PER ELIGIBLE TARGET -- §4.5 -- and
        ; single-target exactly one.
        ;
        ; **F7-UI-002: AND IT DREW ONE OVER EVERY CORPSE, BECAUSE THE COMMENT
        ; HERE WAS WRONG ABOUT ITS OWN LOOP.** `bt_target_count` is the
        ; FORMATION'S OCCUPANCY, not the eligible population -- it reads the
        ; enemy count straight out of the cursor block -- so this walked
        ; 0..count-1 and pointed at defeated enemies alongside living ones.
        ; That is exactly what the delegation forbids: the renderer must
        ; follow the authoritative eligibility contract rather than deciding
        ; for itself from occupancy. Every index now goes through
        ; `bt_target_ok`, the same predicate single-target selection and
        ; `bt_target_step` use, so the three cannot disagree about what a
        ; hole is.
        lda bt_flags
        and #BT_F_ALL
        beq single

        jsr bt_target_count
        sta cnt1
        lda #0
        sta cnt0
all_loop:
        ldx cnt0
        jsr bt_target_ok::with_x
        bcc not_eligible
        lda cnt0
        jsr bt_point_at
not_eligible:
        inc cnt0
        lda cnt0
        cmp cnt1
        bne all_loop
        jmp no_cursor
single:
        lda bt_target
        jsr bt_point_at
no_cursor:

        ; ---- the Resonance mark, over the marked enemy ----
        ; §6 and §8 of assignment 020 require it VISIBLE. Nothing sets,
        ; refreshes, replaces or consumes it -- rule 11 of the approved design
        ; is M2-D's only Resonance obligation. It is NOT a selection cursor,
        ; which is why it survives phases that hide every cursor.
        ; ---- 026-C: EVERY MARKED COMBATANT, ON BOTH SIDES ----
        ; **`bt_mark` CANNOT EXPRESS WHAT THE RULES REQUIRE.** It is one byte
        ; naming one ENEMY; R01 gives every combatant its own mark and R16 puts
        ; the party and the enemies in one system, so up to eight marks can
        ; stand at once. `cb_mark` is the per-combatant state M2-F.1 reserved
        ; for exactly this, and the walk below is what reads it.
        ; ---- BPI-002: THE ACTION EFFECT, BEFORE THE MARKS ----
        ; The order matters and is cheap to get wrong: an effect drawn AFTER
        ; the sigils would be given lower OAM priority than them and a four-cell
        ; burst would sit under a mark it is meant to consume. Earlier in the
        ; buffer is in front.
        jsr bt_fx_tick
        jmp bt_draw_marks       ; tail call, so this costs no `rts`
.endproc


; -----------------------------------------------------------------------------
; bt_draw_marks -- 026-B. One sigil per marked combatant, party and enemies.
;
; **`mark_draw` GETS ITS FIRST READER HERE.** The byte has been allocated and
; write-only since M2-F.1; it now carries the SET of combatants whose sigil was
; drawn this frame, one bit per slot. That is what lets a rendered-frame oracle
; cross-check "the state says marked" against "a sprite was emitted" -- the
; "invisible or stale marks" negative control's subject -- and it is a SET
; rather than a count for the same reason `bt_ehit` is: several marks can stand
; at once and a count cannot say which.
;
; The loop index lives in `cnt0` because `bt_enemy_cursor` clobbers tmp0-tmp4
; and `ptr`, and X is needed for the party position arm. `ms_draw_8x8` and the
; cursor helper both preserve cnt0/cnt1, which is the documented contract the
; all-target cursor loop above already relies on.
;
; **AN ELEMENT WITH NO AUTHORED SIGIL DRAWS NOTHING, AND THE COMPILER MAKES
; THAT UNREACHABLE.** `_resonance_icons` refuses an applied element with no
; artwork, so a zero in `bt_mark_tile` can only be element 0 -- which is `none`
; and can never be a mark type. The test is defence in depth, three bytes.
; -----------------------------------------------------------------------------
.proc bt_draw_marks
        lda #0
        sta mark_draw
        sta cnt0
        ; ---- F7-PRES-005: A MARK IS A CONSEQUENCE, NOT A PREVIEW ----
        ; **THE RESOLVER RUNS AHEAD OF THE PRESENTATION, SO THE SIGIL WAS ON
        ; SCREEN BEFORE THE ATTACK THAT CAUSED IT.** `reso_mark` writes
        ; `cb_mark` during `do_apply`, which is stages before `bt_begin_anim`
        ; publishes playback -- so the player saw the outcome of the attack
        ; while still watching the attack begin, which is the cause-and-effect
        ; inversion 027-R3's supplement describes.
        ;
        ; **NO MECHANIC MOVES.** The application, its probability, the RNG
        ; draw, the creator identity, the duration and the reaction
        ; eligibility are all exactly where they were; what changes is when
        ; the result becomes VISIBLE, which is what the supplement asks for.
        ;
        ; The rule is one compare: while an action is still being presented,
        ; a combatant this action STRUCK does not show a mark. `bt_ehit` is
        ; already "who this action hit", accumulated by `do_apply` and
        ; released at retirement, so it names exactly the combatants whose
        ; mark state this action has just changed -- and it covers a group
        ; attack for the same reason, with no per-target bookkeeping.
        ;
        ; An untouched combatant's standing mark keeps drawing throughout,
        ; which is what stops this becoming a blanket suppression.
        lda act_stage
        bne presenting
        lda anm_kind
        cmp #1
        beq presenting
        lda #0                  ; nothing is presenting: show every mark
        beq have_mask           ; always
presenting:
        ; **`bt_ehit` IS ENEMY-INDEXED AND THIS LOOP WALKS ALL EIGHT SLOTS.**
        ; Bit 0 of the struck set is enemy 0, which is combatant slot 4, so
        ; the set is shifted into slot space -- four `asl` -- and the party
        ; slots are then never in it, which is correct because the struck set
        ; only ever names enemies. A first draft compared the two directly
        ; and would have suppressed party marks 0-3 for enemies 0-3.
        lda bt_ehit
        asl a
        asl a
        asl a
        asl a
        sta tmp4
        ; **AND THE ACTION'S TARGET IS ADDED ON BOTH SIDES, BECAUSE
        ; `bt_ehit` IS RELEASED AT RETIREMENT AND THE REACTION OUTLASTS IT.**
        ; Measured on a formation whose creature survives: the struck set
        ; cleared while `anm_kind` was still 1, the suppression lifted, and
        ; the sigil appeared during the tail of the very reaction it was
        ; supposed to follow. `act_target` is a combatant SLOT, so one indexed
        ; read covers the party and enemy sides alike -- which is also what
        ; VP16 asks for, and it is cheaper than the party-only test it
        ; replaces.
        ldx act_target
        cpx #CB_MAX
        bcs have_mask
        lda bt_bit, x
        ora tmp4
have_mask:
        sta tmp4
slot:
        ldx cnt0
        lda bt_bit, x
        and tmp4
        beq own_mark            ; untouched: its own standing mark
        ; ---- VP14: A CONSUMED MARK STAYS UNTIL THE OUTCOME ----
        ; A struck combatant shows no CURRENT mark while the action plays --
        ; that is VP13 -- but if this action CONSUMED one, the sigil must
        ; remain until the attack reaches its outcome. `reso_claim` recorded
        ; the element before clearing it, and `act_target` is the combatant it
        ; was taken from, so the pair identifies it with no search.
        cpx act_target
        bne next
        lda act_mark_roll
        bne have_element        ; non-zero: keep the consumed sigil up
        beq next                ; always: nothing was consumed
own_mark:
        lda cb_mark, x
        cmp #CB_NO_MARK
        beq next
have_element:
        tay
        ; ---- BPI12: THE ELEMENT IS THE COLOUR, AS WELL AS THE SHAPE ----
        ; The three sigils used to be drawn in colour 2, which is $27 in all
        ; four sprite palettes, so they read as the same orange whichever
        ; palette they were given and only their silhouettes distinguished
        ; them. Their mass is colour 1 now -- the one entry that differs
        ; between the palettes -- so selecting the element's palette makes
        ; fire red, ice blue and dark olive at ZERO new artwork, no new CHR
        ; and no palette allocation: all four already exist and none moves.
        ;
        ; `bt_fx_elem_pal` is the SAME eight-byte table the effect player
        ; reads. A second copy is the shape this project has paid for six
        ; times, and this is the one place a wrong answer would be a mark of
        ; the wrong element rather than a crash.
        ;
        ; It is stashed in tmp5 because `bt_mark_pos_any` clobbers tmp0-tmp4
        ; and Y with it.
        lda bt_fx_elem_pal, y
        sta tmp5
        lda bt_mark_tile, y
        beq next
        sta cnt1                ; the sigil tile, across the position helper
        lda cnt0
        jsr bt_mark_pos_any     ; -> tmp0/tmp1
        lda cnt1
        sta tmp2
        lda tmp5
        sta tmp3
        jsr ms_draw_8x8
        ldy cnt0
        jsr bt_enemy_bit        ; A = 1 << Y; the slot's bit, not an enemy's
        ora mark_draw
        sta mark_draw
next:
        inc cnt0
        lda cnt0
        cmp #CB_MAX
        bcc slot
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_mark_pos_any -- A = a COMBATANT slot -> tmp0/tmp1, the sigil's position.
;
; BPI-002 exports it: the effect player needs exactly this anchor, and a
; second copy of the position arithmetic is the shape this project has paid
; for five times.
;
; **`bt_mark_pos` HAS NO PARTY ARM AND NEVER HAS.** It is `lda bt_mark` /
; `jmp bt_enemy_cursor`, so a party-side mark had no position source at all --
; 026-A records it as one of the seven differences between the historical
; assessment and the accepted architecture. `bt_cursor_pos` already carries the
; party arithmetic, so this is the two arms side by side.
;
; **THE SIGIL SITS ONE TILE ABOVE THE SELECTION CURSOR'S BOX**, so a marked
; combatant that is also the current target shows two distinguishable
; indicators rather than one overwriting the other. For a party member that is
; above and to the left of the artwork; for an enemy it is above the cursor's
; own position off the creature's right edge.
;
; `bt_enemy_cursor`'s out-of-range path parks the sprite at $F8/$F8, which this
; moves to $F0 -- still below scanline 239 and therefore still not displayed,
; so a formation change that leaves an index past the new enemy count for one
; frame draws nothing rather than drawing in the wrong place.
;
; Clobbers A, X, Y, tmp0-tmp4, ptr. Preserves cnt0/cnt1.
; -----------------------------------------------------------------------------
        .export bt_mark_pos_any
.proc bt_mark_pos_any
        cmp #CB_ENEMY_BASE
        bcs enemy
        tax
        lda bt_party_x, x
        sec
        sbc #8
        sta tmp0
        lda bt_party_y, x
        sec
        sbc #8
        sta tmp1
        rts
enemy:
        sec
        sbc #CB_ENEMY_BASE
        jsr bt_enemy_cursor
        lda tmp1
        sec
        sbc #8
        sta tmp1
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_point_at -- A = target index. Draw the directional cursor beside it.
;
; **THE CURSOR POINTS AT THE TARGET AND NEVER SITS ON IT** -- §4.3 and §4.4.
;
;   an ENEMY is on the LEFT, so the cursor sits off its RIGHT edge, between
;   the enemy and the party, and points LEFT. That is the artwork's own
;   direction, so no flip.
;
;   an ALLY is on the RIGHT, so the cursor sits off its LEFT edge and points
;   RIGHT -- OAM attribute bit 6, a horizontal flip of the same tile. §5
;   permits exactly this reuse.
;
; Clobbers A, X, Y, tmp0-tmp4, ptr. Preserves cnt0/cnt1, which the all-target
; loop above keeps its counters in.
; -----------------------------------------------------------------------------
.proc bt_point_at
        sta tmp5                    ; the target index
        lda bt_flags
        and #BT_F_TSIDE
        bne on_party

        ; ---- an enemy: off its right edge, pointing left ----
enemy_arm:
        lda tmp5
        jsr bt_enemy_cursor         ; tmp0/tmp1
        lda #BT_ICON_PALETTE
        sta tmp3
        jmp draw

on_party:
        ; ---- an ally: off its left edge, pointing right ----
        ldx tmp5
        cpx #PTY_MAX
        bcs off_screen
        lda pty_id, x
        cmp #PTY_EMPTY
        beq off_screen              ; an empty slot is not a target
        lda bt_party_x, x
        sec
        sbc #(8 + BT_READY_OFFSET)
        sta tmp0
        lda bt_party_y, x
        clc
        adc #8                      ; vertically centred on a 24-tall sprite
        sta tmp1
        lda #(BT_ICON_PALETTE | OAM_ATTR_FLIP_H)
        sta tmp3
        jmp draw
off_screen:
        rts
draw:
        lda #BT_TILE_IND_CURSOR
        sta tmp2
        jmp ms_draw_8x8
.endproc

; A = enemy index. Enters `bt_point_at`'s ENEMY arm directly, so the cursor
; geometry has ONE definition rather than a copy for the attacker marker --
; the second-copy shape this project has paid for four times.
.proc bt_point_at_enemy
        sta tmp5
        jmp bt_point_at::enemy_arm
.endproc


; -----------------------------------------------------------------------------
; **`bt_cursor_pos` AND `bt_mark_pos` ARE GONE -- 026-F-R2, AND THEY WERE DEAD
; CODE RATHER THAN A SIMPLIFICATION.**
;
; `bt_cursor_pos` lost its last caller at 020-E, when the unified directional
; cursor replaced the two indicators and `bt_point_at` took over the geometry
; with its own party and enemy arms. `bt_mark_pos` lost its last caller at
; 026-C, when the per-combatant mark walk replaced the single-enemy draw and
; `bt_mark_pos_any` gave the party side the arm `bt_mark_pos` never had.
;
; Measured before removal: 33 bytes and 6 bytes, with ZERO `jsr` or `jmp` to
; either anywhere in the tree. **ld65 does not eliminate dead code**, so both
; were occupying a bank sitting at its ratified ceiling. They were found by
; counting call sites against `ld65`'s own per-proc sizes while looking for the
; bytes F6-UI-001's menu separation needs -- the order 024-E-R1 §6 set:
; recover first, escalate only for what is left.
; -----------------------------------------------------------------------------

;: A = enemy index -> tmp0/tmp1. The table is (x, y) pairs after a count byte.
.proc bt_enemy_cursor
        sta tmp4
        jsr bt_form_cursor_ptr
        ldy #0
        lda (ptr), y
        cmp tmp4
        bcs in_range
        ; OUT OF RANGE IS NOT A CRASH. A formation change can leave the
        ; cursor past the new enemy count for one frame; drawing the
        ; indicator off screen is the honest answer to that.
        lda #$F8
        sta tmp0
        sta tmp1
        rts
in_range:
        lda tmp4
        asl a
        clc
        adc #1                      ; past the count byte
        tay
        lda (ptr), y
        sta tmp0
        iny
        lda (ptr), y
        sta tmp1
        rts
.endproc

; -----------------------------------------------------------------------------
; The demonstration strings. §9 asks for representative spell and skill
; submenu layouts; a REAL ability list is resource-defined and
; BATTLE_SYSTEM_DESIGN.md §2 marks it RESERVED, so these four are
; illustrative and deliberately not authored content.
;
; Every string is within the production font's ASCII 32-94 repertoire and
; within WTEXT_MAX; a host test asserts both.
;
; **THEY LIVE IN THE BATTLE RESOURCE BANK, NOT HERE** -- 022-B.2. These 263
; bytes were the second of the two data blocks occupying bank 4; both now sit
; in BTRES, which the linker places at $A000 and `battle_enter` maps into
; window B. The reads are unchanged: `bt_cmd_string` and `bt_message_write`
; build a pointer from the lo/hi tables exactly as before, and the pointer
; now holds an $A0xx address.
; -----------------------------------------------------------------------------
.pushseg
.segment "BTRES"

bt_str_blank:   .byte "        ", 0

; THE CURSOR CHARACTERS. `>` is the menu cursor; the battlefield cursor is a
; SPRITE, and §5 asks the two share a recognisable identity -- both are
; arrowheads, and the sprite's direction is what differs because it points at
; something rather than along a list.
bt_str_cursor:  .byte ">", 0
bt_str_space:   .byte " ", 0

bt_cmd_attack:  .byte "ATTACK", 0
bt_cmd_magic:   .byte "MAGIC", 0
bt_cmd_skill:   .byte "SKILL", 0
bt_cmd_defend:  .byte "DEFEND", 0
bt_cmd_item:    .byte "ITEM", 0
bt_cmd_flee:    .byte "FLEE", 0

bt_cmd_lo:
        .byte <bt_cmd_attack, <bt_cmd_magic, <bt_cmd_skill
        .byte <bt_cmd_defend, <bt_cmd_item, <bt_cmd_flee
bt_cmd_hi:
        .byte >bt_cmd_attack, >bt_cmd_magic, >bt_cmd_skill
        .byte >bt_cmd_defend, >bt_cmd_item, >bt_cmd_flee

; **THE FOUR SUBMENU LABELS ARE GONE, AND SO IS THEIR POINTER TABLE.** They
; spelled FLAME / FROST / MEND / WARD in bank 4 while no ability existed to
; name; 025-C made the list authored, so `bt_sub_string` labels a row from
; `bt_abil_name` -- the same table the resolver reads the ability out of. A
; second copy of a label is how a menu comes to say FROST while the resolver
; casts something else. WARD is not in the authored set at all, which is
; exactly the kind of drift this removal makes impossible. -37 bytes of BTRES.

bt_str_hp:      .byte "HP", 0
bt_str_mp:      .byte "MP", 0

; EVERY MESSAGE SAYS WHAT *WOULD* HAPPEN, which is §9's "clearly documented
; demonstration feedback for actions that are not yet implemented". None of
; them claims anything was resolved.
; **EVERY ONE IS AT MOST WTEXT_MAX = 16 CHARACTERS**, and nine of the first
; ten were not. `wtext_check` refuses a longer string as a CALLER BUG rather
; than truncating it -- §4 of assignment 018 forbids silent truncation -- so
; the symptom was `wtext_bad` climbing to 9 and the message line staying
; blank, not a clipped message. An emulated test now asserts wtext_bad is
; zero, and a host test asserts every string here is within the bound.
; **THE PLACEHOLDER MESSAGES WERE TRUE WHEN NOTHING RESOLVED AND ARE NOT
; NOW.** 023-D section 6 asks for the misleading ones corrected without
; resource expansion. `ATTACK: NO DMG` and `DEFEND: NO FX` both made a
; claim the resolver falsifies: an attack deals damage and DEFEND sets
; its flag. Bank 4 publishes one of these at dispatch and bank 5
; overwrites the line with the real outcome a few frames later, so the
; inherited text is briefly visible -- which is why it had to stop
; asserting a result. Every replacement is SHORTER than what it replaces,
; so BTRES shrinks and the 0-byte bank-6 growth limit holds. ITEM and
; FLEE still read "NOT YET", which remains TRUE: neither publishes a
; request and neither resolves.
bt_m_choose:    .byte "CHOOSE A COMMAND", 0
bt_m_ability:   .byte "CHOOSE ABILITY", 0
bt_m_target:    .byte "CHOOSE A TARGET", 0
bt_m_attack:    .byte "ATTACKING", 0
bt_m_cast_one:  .byte "CAST: 1 TARGET", 0
bt_m_cast_all:  .byte "CAST: ALL", 0
bt_m_defend:    .byte "DEFENDING", 0
bt_m_item:      .byte "ITEM: NOT YET", 0
bt_m_flee:      .byte "FLEE: NOT YET", 0
bt_m_toggle:    .byte "TARGETS TOGGLED", 0

bt_msg_lo:
        .byte <bt_m_choose, <bt_m_ability, <bt_m_target, <bt_m_attack
        .byte <bt_m_cast_one, <bt_m_cast_all, <bt_m_defend, <bt_m_item
        .byte <bt_m_flee, <bt_m_toggle
bt_msg_hi:
        .byte >bt_m_choose, >bt_m_ability, >bt_m_target, >bt_m_attack
        .byte >bt_m_cast_one, >bt_m_cast_all, >bt_m_defend, >bt_m_item
        .byte >bt_m_flee, >bt_m_toggle

.popseg

; -----------------------------------------------------------------------------
; bt_fade_apply -- re-apply the BATTLE palettes at the current fade level.
;
; **WHY THIS EXISTS, AND IT IS NOT A SECOND FADE.** `fade_apply` in fade.s
; reads `world_palettes` and `player_sprite_palette` -- the loaded MAP's
; palettes and the overworld character's. A battle has neither, so calling
; `fade_in` after composing a battle scene REPLACED every battle palette with
; the overworld's: measured, the battle's background palette came back
; byte-identical to exploration's and the interface text rendered orange
; instead of white. The composition was right and the colours were the
; previous scene's.
;
; So the RAMP is shared and the SOURCE is not. `fade_seq` is the
; owner-approved twelve-frame B2 ramp and this walks that very table -- a
; second copy of an approved presentation constant is what
; `HostApprovedFadeRamp` exists to prevent. `fade_colour` is shared too.
;
; `fade_buf` IS BORROWED, AND THAT IS SAFE RATHER THAN CONVENIENT. It is
; fade.s's four-byte staging buffer; exploration's fade cannot be running
; while a battle is, because the battle loop is the only thing running. §10
; authorises no new RAM and a staging buffer is not among the sixteen bytes.
;
; QUEUED, NOT WRITTEN DIRECTLY, because this runs with rendering ENABLED --
; invariant 4. Four background commands of four bytes and four sprite
; commands of three: 4 x (4 + 4) + 4 x (3 + 4) = 60 of the 84-byte budget,
; and a fade frame queues nothing else.
;
; Clobbers A, X, Y, tmp0-tmp3, cnt1, ptr, fade_buf.
; -----------------------------------------------------------------------------
.proc bt_fade_apply
        lda #0
        sta cnt1                    ; the palette index, 0..3
bg_loop:
        jsr bt_env_ptr              ; ptr -> this environment's 16 palette bytes
        lda cnt1
        asl a
        asl a
        tay                         ; Y = palette * 4, the offset into the table
        ldx #0
bg_stage:
        lda (ptr), y
        jsr fade_colour
        sta fade_buf, x
        iny
        inx
        cpx #PALETTE_ENTRIES
        bne bg_stage

        lda #$3F
        sta tmp0
        lda cnt1
        asl a
        asl a
        sta tmp1                    ; $3F00 + palette * 4
        lda #0
        sta tmp2
        lda #PALETTE_ENTRIES
        sta tmp3
        lda #<fade_buf
        sta ptr
        lda #>fade_buf
        sta ptr + 1
        jsr stream_queue_bytes      ; THE BUDGETED GATE, not queue_write_bytes
        inc cnt1
        lda cnt1
        cmp #4
        bcc bg_loop

        ; ---- the four sprite palettes, entries 1..3 of each ----
        ; Entry 0 is skipped for the reason fade_apply skips it: $3F10 mirrors
        ; $3F00 and the background write above already set the backdrop.
        ; Writing it here would set the same physical byte from a second base.
        lda #0
        sta cnt1
spr_loop:
        lda cnt1
        asl a
        asl a
        tay
        iny                         ; entry 1 of this palette
        ldx #0
spr_stage:
        lda bt_sprite_pal, y
        jsr fade_colour
        sta fade_buf, x
        iny
        inx
        cpx #(PALETTE_ENTRIES - 1)
        bne spr_stage

        lda #$3F
        sta tmp0
        lda cnt1
        asl a
        asl a
        clc
        adc #$11                    ; $3F11 + palette * 4
        sta tmp1
        lda #0
        sta tmp2
        lda #(PALETTE_ENTRIES - 1)
        sta tmp3
        lda #<fade_buf
        sta ptr
        lda #>fade_buf
        sta ptr + 1
        jsr stream_queue_bytes
        inc cnt1
        lda cnt1
        cmp #4
        bcc spr_loop
        rts
.endproc
