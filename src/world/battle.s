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
.include "world_battle.inc"
; THE DATA HALF, AND ONLY THIS MODULE MAY INCLUDE IT.
.include "world_battle_data.inc"

.export bt_load, bt_update, bt_fade_apply

; ---- nametable addresses, derived from the composition contract ----
NT0                 = $2000
NT0_ATTR            = $23C0
BT_FIELD_BYTES      = BT_COLS * BT_FIELD_ROWS

.segment "BANK04"

; -----------------------------------------------------------------------------
; bt_load -- compose the entire battle scene. FORCED BLANK ONLY.
;
; Rendering is off and the NMI is disabled when this runs, which is what
; permits direct PPU writes at all (invariant 4) and why there is no
; `wait_frame` anywhere inside it (invariant 6).
; -----------------------------------------------------------------------------
.proc bt_load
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
        sta tmp4
        jsr bt_adv_ptr
        lda (ptr), y                ; row
        sta tmp5
        jsr bt_adv_ptr
        lda (ptr), y                ; tile
        sta tmp6
        jsr bt_adv_ptr

        ; row * 32, 16-bit, then + col
        lda tmp5
        lsr a                       ; row / 8 -> the high bits of row * 32
        lsr a
        lsr a
        clc
        adc #>NT0
        sta tmp0
        lda tmp5
        asl a
        asl a
        asl a
        asl a
        asl a                       ; (row * 32) low byte
        clc
        adc tmp4
        sta tmp1
        bcc :+
        inc tmp0
:
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda tmp6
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

        ; ---- the command panel, rows 22..29, columns 0..13 ----
        lda #BT_UI_ROW
        sta tmp5
        lda #0
        sta tmp6
        lda #14
        sta tmp7
        lda #8
        jsr bt_box

        ; ---- the party status panel, rows 22..29, columns 14..31 ----
        lda #BT_UI_ROW
        sta tmp5
        lda #14
        sta tmp6
        lda #18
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

        ; ---- the command cursor ----
        ; Drawn here as well as on every move, so a freshly composed scene
        ; already shows the selection. In forced blank this takes `wtext`'s
        ; direct path and costs no queue bytes at all.
        jsr bt_cursor_draw

        ; ---- the party status block ----
        jsr bt_status_all

        ; ---- the environment and formation names, in the message line ----
        jmp bt_show_env_name
.endproc

; -----------------------------------------------------------------------------
; bt_cursor_draw -- the current command selection, as a '>' in column 1.
;
; **THE EXECUTIVE PLAYTEST FOUND THERE WAS NO CURSOR AT ALL**: "there is no
; cursor telling me my current selection." `BT_F_CURSOR` was defined and set
; on every move and nothing ever consumed it, so the menu navigated invisibly.
;
; WHY A BACKGROUND GLYPH AND NOT A SPRITE. The other three indicators -- the
; acting-character arrow, the targeting diamond and the Resonance mark -- are
; all SPRITES, so a background glyph is unmistakably a different thing from
; every one of them, which §2's acceptance criteria require. It also costs no
; sprite, so the 64-sprite budget and the eight-per-scanline limit are
; untouched, and no new RAM: the selection is already in `bt_cmd`.
;
; WHY THE WHOLE COLUMN, EVERY TIME. Erasing the old row would need the old
; row remembered, and a remembered row can disagree with `bt_cmd` -- which is
; exactly the "stale marker" failure the acceptance criteria name. Writing all
; six rows from `bt_cmd` alone makes a stale cursor UNREPRESENTABLE.
;
; THE COST: six one-character writes. A queued byte run costs its payload plus
; four, so 6 * 5 = 30 of `Q_BUDGET_WORLD`'s 84, and only on a frame where the
; selection moved. The message line's 30 is the only other queued write a
; battle frame makes and `bt_input` takes at most one branch per frame, so the
; two never share a frame.
;
; COLUMN 1 IS FREE BY CONSTRUCTION: the panel border is column 0 and
; `bt_static_text` writes the labels at `BT_CMD_COL + 1` = 2.
;
; The loop counter is in tmp7 -- `wtext_cursor` owns cnt0 and tmp0/tmp1 are
; the live cursor. TEXT_RENDERING.md §1.
; -----------------------------------------------------------------------------
.proc bt_cursor_draw
        lda #0
        sta tmp7
row_loop:
        lda tmp7
        clc
        adc #BT_UI_ROW
        clc
        adc #1                      ; one row inside the panel border
        tax
        lda #BT_CMD_COL             ; column 1, left of the labels
        jsr wtext_cursor
        lda tmp7
        cmp bt_cmd
        beq selected
        lda #<bt_str_space
        sta ptr
        lda #>bt_str_space
        sta ptr + 1
        jmp emit
selected:
        lda #<bt_str_cursor
        sta ptr
        lda #>bt_str_cursor
        sta ptr + 1
emit:
        jsr wtext_write
        inc tmp7
        lda tmp7
        cmp #BT_CMD_COUNT
        bne row_loop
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
        ; THE ARITHMETIC, and it is exact. The panel's border is column 14 and
        ; column 31, so its interior is SIXTEEN columns, 15-30:
        ;
        ;   name   15..20   six characters
        ;   HP     22..25   four digits
        ;   MP     27..30   four digits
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
        ; existing party-state system: `party_get` is the only source and this
        ; module never calls `party_put`.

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

        ; ---- the name ----
        jsr bt_status_row
        lda #BT_PANEL_NAME_COL
        jsr wtext_cursor
        lda tmp7
        jsr bt_member_name
        jsr wtext_write

        ; ---- HP, from PARTY STATE and nowhere else ----
        jsr bt_status_row
        lda #BT_PANEL_HP_COL
        jsr wtext_cursor
        lda #PF_HP
        ldx tmp7
        jsr party_get               ; -> tmp4/tmp5
        bcs next_slot               ; a refusal draws nothing rather than junk
        lda #BT_PANEL_DIGITS
        sta cnt1
        jsr wtext_decr              ; RIGHT ALIGNED, spaces not zeros -- §2

        ; ---- MP, the same way ----
        jsr bt_status_row
        lda #BT_PANEL_MP_COL
        jsr wtext_cursor
        lda #PF_MP
        ldx tmp7
        jsr party_get
        bcs next_slot
        lda #BT_PANEL_DIGITS
        sta cnt1
        jsr wtext_decr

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
.proc bt_update
        jsr bt_input
        ; **CONSUME BT_F_CURSOR.** It is set by every cursor move and, until
        ; the Executive playtest, was read by nothing -- the menu moved and
        ; the screen did not. Cleared before the draw so a refused queue write
        ; is not retried forever against a budget that is never going to free
        ; up within the frame; 30 bytes of 84 cannot be refused in practice.
        lda bt_flags
        and #BT_F_CURSOR
        beq no_cursor
        lda bt_flags
        and #<~BT_F_CURSOR
        sta bt_flags
        jsr bt_cursor_draw
no_cursor:
        jsr bt_anim_tick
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
        lda bt_cmd
        bne dec_cmd
        lda #BT_CMD_COUNT
dec_cmd:
        sec
        sbc #1
        sta bt_cmd
        jmp redraw_cursor
:       lda pad1_new
        and #PAD_DOWN
        beq :+
        lda bt_cmd
        clc
        adc #1
        cmp #BT_CMD_COUNT
        bcc store_cmd
        lda #0
store_cmd:
        sta bt_cmd
        jmp redraw_cursor
:       lda pad1_new
        and #PAD_A
        beq :+
        jmp bt_command_chosen
:       lda pad1_new
        and #PAD_SELECT
        beq :+
        ; SELECT cycles the environment, B held + SELECT the formation. Both
        ; need a full recomposition, so they ask the fixed-bank caller for one
        ; rather than doing it here: bt_load runs in FORCED BLANK and this
        ; routine does not.
        lda pad1
        and #PAD_B
        bne next_form
        jsr bt_next_env
        jmp ask_reload
next_form:
        jsr bt_next_form
ask_reload:
        lda bt_flags
        ora #BT_F_REDRAW
        sta bt_flags
        rts
:       lda pad1_new
        and #PAD_START
        beq :+
        ; START leaves the battle. §9 requires an explicit demonstration exit.
        lda #BT_PHASE_EXIT
        sta bt_phase
:       rts

; ---- a MAGIC or SKILL list ----
submenu:
        lda pad1_new
        and #PAD_UP
        beq :+
        lda bt_sub
        bne dec_sub
        lda #BT_SUB_COUNT
dec_sub:
        sec
        sbc #1
        sta bt_sub
        jmp redraw_cursor
:       lda pad1_new
        and #PAD_DOWN
        beq :+
        lda bt_sub
        clc
        adc #1
        cmp #BT_SUB_COUNT
        bcc store_sub
        lda #0
store_sub:
        sta bt_sub
        jmp redraw_cursor
:       lda pad1_new
        and #PAD_SELECT
        beq :+
        ; The single/all-target toggle. §9 asks for it to be DEMONSTRATED for
        ; an illustrative spell without executing the spell, so it flips a
        ; flag and relabels the message line.
        lda bt_flags
        eor #BT_F_ALL
        sta bt_flags
        lda #BT_MSG_TOGGLE
        jmp bt_message
:       lda pad1_new
        and #PAD_A
        beq :+
        lda #BT_PHASE_TARGET
        sta bt_phase
        lda #0
        sta bt_target
        lda #BT_MSG_PICK_TARGET
        jmp bt_message
:       lda pad1_new
        and #PAD_B
        beq :+
        ; CANCELLATION, which §9 requires alongside navigation and selection.
        lda #BT_PHASE_MENU
        sta bt_phase
        lda #BT_MSG_CHOOSE
        jmp bt_message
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
        lda pad1_new
        and #(PAD_LEFT | PAD_UP)
        beq t_right
        lda bt_target
        bne t_dec
        jsr bt_target_count         ; wrap to the last target
t_dec:
        sec
        sbc #1
        sta bt_target
        jmp t_action
t_right:
        lda pad1_new
        and #(PAD_RIGHT | PAD_DOWN)
        beq t_action
        lda bt_target
        clc
        adc #1
        sta tmp6                    ; the candidate
        jsr bt_target_count
        cmp tmp6
        bne t_store                 ; still inside the formation
        lda #0
        sta tmp6                    ; past the end: wrap to the first
t_store:
        lda tmp6
        sta bt_target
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
        jmp bt_message
t_to_sub:
        lda #BT_PHASE_SUBMENU
        sta bt_phase
        lda #BT_MSG_PICK_ABILITY
        jmp bt_message
t_done: rts

redraw_cursor:
        lda bt_flags
        ora #BT_F_CURSOR
        sta bt_flags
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
        tay
        lda bt_cmd_lo, y
        sta ptr
        lda bt_cmd_hi, y
        sta ptr + 1
        rts
.endproc

.proc bt_sub_string
        tay
        lda bt_sub_lo, y
        sta ptr
        lda bt_sub_hi, y
        sta ptr + 1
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
.proc bt_message
        sta bt_msg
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
        sta bt_flags
        lda #BT_PHASE_TARGET
        sta bt_phase
        lda #BT_MSG_PICK_TARGET
        jmp bt_message
not_attack:
        cmp #BT_CMD_DEFEND
        bne not_defend
        ldx bt_actor
        lda #BT_POSE_DEFEND
        sta bt_pose, x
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
        ; FLEE
        lda #BT_MSG_FLEE
        jsr bt_message
        jmp bt_begin_anim

open_sub:
        lda #0
        sta bt_sub
        lda #BT_PHASE_SUBMENU
        sta bt_phase
        lda #BT_MSG_PICK_ABILITY
        jmp bt_message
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
        ldx bt_actor
        lda bt_cmd
        cmp #BT_CMD_ATTACK
        bne magic_or_skill
        lda #BT_POSE_ATTACK
        sta bt_pose, x
        lda #BT_MSG_ATTACK
        jsr bt_message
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
        ; The enemy reacts, and a Resonance mark becomes visible on it --
        ; §8's illustrative mark and basic visual damage reaction. Both are
        ; PRESENTATION: no mark is set, refreshed, replaced or consumed, and
        ; no reaction is triggered. BATTLE_SYSTEM_DESIGN.md §3.
        lda bt_target
        sta bt_ehit
        sta bt_mark
        jmp bt_begin_anim
.endproc

; -----------------------------------------------------------------------------
; bt_begin_anim -- start the demonstration animation.
; -----------------------------------------------------------------------------
.proc bt_begin_anim
        lda #BT_PHASE_ANIM
        sta bt_phase
        lda #BT_ANIM_FRAMES
        sta bt_timer
        lda #0
        sta bt_adv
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
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq running
        ; outside an animation the idle pose breathes, so a line of four
        ; figures does not read as a screenshot
        lda frame_count
        and #$10
        beq idle_a
        lda #BT_POSE_IDLE_B
        jmp set_idle
idle_a: lda #BT_POSE_IDLE_A
set_idle:
        ldx #0
:       ldy bt_pose, x
        cpy #BT_POSE_IDLE_A
        beq store
        cpy #BT_POSE_IDLE_B
        bne skip
store:  sta bt_pose, x
skip:   inx
        cpx #PTY_MAX
        bne :-
        rts

running:
        dec bt_timer
        bne moving
        ; ---- done: everyone back to idle, back to the menu ----
        ldx #0
:       lda #BT_POSE_IDLE_A
        sta bt_pose, x
        inx
        cpx #PTY_MAX
        bne :-
        lda #0
        sta bt_adv
        sta bt_ehit
        lda #BT_PHASE_MENU
        sta bt_phase
        lda #BT_MSG_CHOOSE
        jmp bt_message

moving:
        ; ADVANCE then RETURN -- §7's "basic advance and return movement".
        ; The first half of the timer moves the actor toward the enemies and
        ; the second half brings it back, so the offset is a triangle.
        lda bt_timer
        cmp #(BT_ANIM_FRAMES / 2)
        bcc returning
        lda #BT_ANIM_FRAMES
        sec
        sbc bt_timer
        asl a
        sta bt_adv
        rts
returning:
        lda bt_timer
        asl a
        sta bt_adv
        rts
.endproc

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

        ldx cnt0
        lda bt_party_x, x
        sta tmp0
        ; THE ACTING MEMBER ADVANCES TOWARD THE ENEMIES, which are on the
        ; LEFT -- so the offset is subtracted.
        cpx bt_actor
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
        ; ---- the active character, to the right of its sprite ----
        ldx bt_actor
        lda bt_party_x, x
        clc
        adc #16
        sta tmp0
        lda bt_party_y, x
        clc
        adc #8
        sta tmp1
        lda #BT_TILE_IND_ACTIVE
        sta tmp2
        lda #BT_ICON_PALETTE
        sta tmp3
        jsr ms_draw_8x8

        ; ---- the targeting cursor, only while choosing one ----
        lda bt_phase
        cmp #BT_PHASE_TARGET
        bne no_cursor
        jsr bt_cursor_pos           ; tmp0/tmp1
        lda #BT_TILE_IND_TARGET
        sta tmp2
        lda #BT_ICON_PALETTE
        sta tmp3
        jsr ms_draw_8x8
no_cursor:

        ; ---- the Resonance mark, over the marked enemy ----
        ; §6 and §8 require it VISIBLE. Nothing sets, refreshes, replaces or
        ; consumes it -- rule 11 of the approved design is M2-D's only
        ; Resonance obligation.
        lda bt_mark
        cmp #BT_NO_MARK
        beq no_mark
        jsr bt_mark_pos
        lda #BT_TILE_IND_MARK
        sta tmp2
        lda #BT_ICON_PALETTE
        sta tmp3
        jsr ms_draw_8x8
no_mark:
        rts
.endproc

; -----------------------------------------------------------------------------
; bt_cursor_pos / bt_mark_pos -- tmp0/tmp1 = the indicator's screen position
;                                for the current target, from the formation's
;                                compiled cursor table.
; -----------------------------------------------------------------------------
.proc bt_cursor_pos
        lda bt_flags
        and #BT_F_TSIDE
        bne on_party
        lda bt_target
        jmp bt_enemy_cursor
on_party:
        ldx bt_target
        lda bt_party_x, x
        sec
        sbc #8
        sta tmp0
        lda bt_party_y, x
        clc
        adc #8
        sta tmp1
        rts
.endproc

.proc bt_mark_pos
        lda bt_mark
        jmp bt_enemy_cursor
.endproc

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
; -----------------------------------------------------------------------------
bt_str_blank:   .byte "        ", 0

; THE COMMAND CURSOR, and its erasure. One character each, so a redraw of the
; whole column is six one-character writes -- 30 of the 84-byte queue budget.
; '>' is ASCII 62, inside the font's 32-94 repertoire.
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

bt_sub_1:       .byte "FLAME", 0
bt_sub_2:       .byte "FROST", 0
bt_sub_3:       .byte "MEND", 0
bt_sub_4:       .byte "WARD", 0
bt_sub_lo:
        .byte <bt_sub_1, <bt_sub_2, <bt_sub_3, <bt_sub_4
bt_sub_hi:
        .byte >bt_sub_1, >bt_sub_2, >bt_sub_3, >bt_sub_4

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
bt_m_choose:    .byte "CHOOSE A COMMAND", 0
bt_m_ability:   .byte "CHOOSE ABILITY", 0
bt_m_target:    .byte "CHOOSE A TARGET", 0
bt_m_attack:    .byte "ATTACK: NO DMG", 0
bt_m_cast_one:  .byte "CAST: 1 TARGET", 0
bt_m_cast_all:  .byte "CAST: ALL", 0
bt_m_defend:    .byte "DEFEND: NO FX", 0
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
