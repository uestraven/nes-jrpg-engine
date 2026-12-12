; -----------------------------------------------------------------------------
; wtext.s -- the production text renderer.
;
; M2-B, assignment 018 §4. Minimal and reusable: positioned strings, decimal
; numbers, region clearing, forced-blank and queued rendering. **No dialogue
; interpreter, proportional font, animated text, window framework or menu
; system** -- §4 forbids all five and none is here.
;
; -----------------------------------------------------------------------------
; WHY THIS IS NOT src/runtime/text.s
;
; §4 asks for `text.s` to be reused where practical and for its buffer,
; formatting, scratch and queue interfaces to be investigated BEFORE new code
; is written. That investigation is in docs/architecture/TEXT_RENDERING.md §2.
; Three incompatibilities make literal reuse impractical, and only the third
; is cosmetic:
;
;   1. IT BYPASSES THE PRODUCTION QUEUE BUDGET. `text.s` calls
;      `queue_write_bytes` directly, which enforces only the 256-byte queue
;      size. The production contract is `Q_BUDGET_WORLD` = 84 bytes per frame,
;      enforced by `stream_queue_bytes`, which refuses a command WHOLE and
;      counts the refusal. Linking `text.s` into the production ROM would put
;      an unbudgeted VRAM writer next to a budgeted one.
;   2. IT CANNOT REPORT A REFUSAL TO ITS CALLER. `text_emit` tail-calls into
;      the queue and discards the carry, so a full queue silently drops the
;      text. §4: "Do not silently truncate or discard required text updates."
;   3. ITS TILE BASE IS 0. The production font is at tile 128, in R1's window.
;
; WHAT IS REUSED, and it is the valuable part: **the font artwork itself**,
; unchanged, from `assets/diagnostics/font5x7.py` -- so both ROMs draw the
; same glyphs -- and the shape of the decimal conversion, a repeated-subtract
; over a power-of-ten table, which is the right algorithm on a 6502 and did
; not need reinventing.
;
; **`src/runtime/text.s` IS NOT MODIFIED.** §7 requires the diagnostic
; text-rendering behaviour preserved, and the diagnostic ROM's contract is a
; frozen accepted artifact.
;
; -----------------------------------------------------------------------------
; THE INTERFACE
;
;   wtext_cursor   A = column 0..31, X = row 0..29. Sets the cursor.
;   wtext_write    ptr = NUL-terminated ASCII. Draws at the cursor.
;   wtext_dec8     A = value. Three digits at the cursor.
;   wtext_dec16    tmp4/tmp5 = value. Five digits at the cursor.
;   wtext_clear    Y = count. Blank glyphs at the cursor.
;
;   Every emitter returns CARRY CLEAR on success and CARRY SET on refusal,
;   and a refusal is COUNTED. There are two causes and they are counted
;   separately so a caller's bug is distinguishable from queue pressure:
;
;     wtext_refused   the queue would have exceeded Q_BUDGET_WORLD
;     wtext_bad       the request was out of range -- a programming error
;
;   Both saturate at 255, for the reason `str_overflow` saturates: a count
;   that wraps to zero reads as "no failures".
;
; -----------------------------------------------------------------------------
; THE LENGTH BOUND IS WTEXT_MAX = 16, AND THE QUEUE BUDGET IS WHY
;
; A queued byte run costs its payload PLUS 4 -- the four header bytes.
; **NOT plus 5.** The terminator byte is written past `ppubuf_len` and is
; overwritten by the next command, so it is never charged; `stream_queue_bytes`
; agrees, testing `ppubuf_len + payload + Q_CMD_HEADER`. Measured: a
; 16-character write advances `ppubuf_len` by exactly 20.
;
;   16 + 4 = 20 bytes of the 84-byte budget
;   the streamer's worst frame is a 48-byte row crossing
;   48 + 20 = 68 of 84  -- ONE text update coexists with the worst frame
;   48 + 40 = 88 of 84  -- TWO do not
;
; THAT ARITHMETIC IS ABOUT VRAM BYTES AND NOTHING ELSE. It does NOT say text
; and streaming are safe together, and 018-A §4 is explicit that queue
; capacity alone does not establish combined timing safety:
;
;   * the binding constraint is the MAIN THREAD's frame, not the vertical
;     blank, and the worst row-streaming frame already uses about 87% of the
;     measured idle slack. A 16-character write costs 1,220 cycles of it.
;     Nothing has measured the two in one frame.
;   * the 4,500-cycle future-system reservation sits inside the 4,644-cycle
;     measured idle, leaving 144 cycles unreserved -- far less than a text
;     update costs.
;
; **SO: THIS RENDERER IS QUALIFIED FOR NON-STREAMING INTERFACE SCENES, and
; simultaneous production text rendering and world streaming is NOT
; AUTHORIZED** until that combined workload is measured with complete-frame
; accounting. TEXT_RENDERING.md §5a is the contract. In a scene that does not
; stream -- a battle -- the whole 84 is available and four updates fit (80).
;
; The bound is 16 because that is what the budget affords, not because 16
; characters is a satisfying number.
;
; -----------------------------------------------------------------------------
; WHAT IT WRITES TO, AND WHAT IT REFUSES
;
; Nametable 0, `$2000-$23BF` -- tiles only, never the attribute table. §4
; requires writes beyond valid nametable regions be prevented, so a request is
; REFUSED, not clamped, when:
;
;   * the row is > 29, which would land in the attribute table at `$23C0`;
;   * the column is > 31;
;   * column + length > 32, which would wrap into the next row. A wrap is not
;     outside the nametable but it is outside the region the caller asked
;     for, and silently writing there is how a one-line message corrupts the
;     line below it.
;
; **NAMETABLE 0 IS PART OF THE EXPLORATION RING.** `stream_column` and
; `stream_row` own `$2000-$23BF` while the world is scrolling and will
; overwrite anything written there. That is not a defect in this renderer: a
; battle scene does not stream, and text drawn over a scrolling world is not
; a thing M2-B is authorised to provide. Recorded in TEXT_RENDERING.md §6.
;
; Scratch: tmp0/tmp1 the cursor, tmp2 queue flags, tmp3 length, tmp4/tmp5 the
; numeric value, cnt0/cnt1, ptr. Main thread only, and callers own them --
; the same contract `text.s` has.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_text.inc"

; WTEXT_MAX is in world.inc: it is part of the INTERFACE, because a caller
; needs to know what it may ask for.

.segment "WORLD2"

; -----------------------------------------------------------------------------
; wtext_cursor -- A = column (0..31), X = row (0..29).
;
; Computes the nametable-0 address into tmp0/tmp1. The arithmetic is
; `text.s`'s, which is the one piece of it worth copying verbatim: row * 32
; by five shifts, with the carry folded into the high byte.
;
; THE COLUMN IS VALIDATED HERE, AND IT HAS TO BE HERE. 018-A §1: the column is
; FOLDED INTO the address, and `wtext_check` recovers it with `and #31`. That
; recovery is only correct for a column already in range -- column 32 makes the
; address `row * 32 + 32`, which IS column 0 of row + 1, and the mask reads it
; back as a perfectly legal 0 on a row the validator never re-derives. The
; emitters cannot catch it afterwards because by then the evidence is gone.
;
; Measured on b8e8ece: column 32 at row 29 computed `$23C0` -- the ATTRIBUTE
; TABLE -- and was ACCEPTED, changing 8 attribute bytes for one `wtext_clear`
; and 15 for a 16-character `wtext_write`. Column 255 at row 29 computed
; `$249F`, past `$23BF` entirely. `tools/reproduce_wtext_column.py` is that
; reproduction and it is now the permanent check.
;
; The row needs no equivalent: `cnt0` holds it verbatim and `wtext_check`
; compares the whole byte, so rows 30..255 are already refused.
;
; DOES NOT VALIDATE THE LENGTH. The emitters do, because only they know it.
; Clobbers A, tmp0, tmp1, cnt0.
; -----------------------------------------------------------------------------
.proc wtext_cursor
        cmp #NT_TILES_W
        bcs invalid                 ; column 32..255 -- see above
        sta tmp1                    ; column
        stx cnt0                    ; row, kept for the emitters' range check
        txa
        lsr a                       ; row / 8 -> the high bits of row * 32
        lsr a
        lsr a
        clc
        adc #>NT_BASE
        sta tmp0
        txa
        asl a                       ; (row * 32) low byte
        asl a
        asl a
        asl a
        asl a
        clc
        adc tmp1
        sta tmp1
        bcc :+
        inc tmp0
:       rts
invalid:
        ; AN INVALID-CURSOR SENTINEL, which is what §1 asks for in preference
        ; to new state: `cnt0` is the row every emitter range-checks, so a row
        ; no emitter can accept makes all five of them refuse through the
        ; EXISTING path -- carry set, counted in `wtext_bad`, queue untouched.
        ; No new persistent RAM, no second validation path to keep in step,
        ; and no emitter changed.
        ;
        ; tmp0/tmp1 are deliberately left alone rather than poisoned.
        ; `wtext_check` tests `cnt0` BEFORE it reads `tmp1`, so a stale cursor
        ; is never consulted; and leaving the last valid address in place means
        ; an invalid `wtext_cursor` cannot make a LATER, correct cursor wrong.
        lda #$FF
        sta cnt0
        rts
.endproc

; -----------------------------------------------------------------------------
; wtext_bad_request -- count an out-of-range request and return C set.
;
; SATURATING. Clobbers A.
; -----------------------------------------------------------------------------
.proc wtext_bad_request
        lda wtext_bad
        cmp #$FF
        beq out
        inc wtext_bad
out:    sec
        rts
.endproc

; -----------------------------------------------------------------------------
; wtext_count_refused -- count a queue refusal and return C set.
; -----------------------------------------------------------------------------
.proc wtext_count_refused
        lda wtext_refused
        cmp #$FF
        beq out
        inc wtext_refused
out:    sec
        rts
.endproc

; -----------------------------------------------------------------------------
; wtext_check -- is a tmp3-byte write at the cursor inside nametable 0's
;                tile region, on one row?
;
; -> C clear if the request is legal, C set if it was refused and counted.
; Clobbers A.
; -----------------------------------------------------------------------------
.proc wtext_check
        lda tmp3
        beq refuse                  ; a zero-length write is a caller bug
        cmp #WTEXT_MAX + 1
        bcs refuse                  ; past the bound
        lda cnt0
        cmp #NT_ROWS
        bcs refuse                  ; row 30+, or wtext_cursor's $FF sentinel
        ; column + length must not pass 32. The column is the low five bits of
        ; the cursor's low byte, because the cursor is row * 32 + column.
        ;
        ; THE MASK IS SOUND ONLY BECAUSE wtext_cursor NOW REJECTS A COLUMN
        ; THAT WOULD ALIAS (018-A §1). Before that it was the defect: an
        ; out-of-range column folded into the address and the mask read it
        ; back as a legal one. Do not move the column check down here -- by
        ; this point the column and the row are a single number and the two
        ; cannot be separated again.
        lda tmp1
        and #(NT_TILES_W - 1)
        clc
        adc tmp3
        cmp #NT_TILES_W + 1
        bcs refuse                  ; would wrap into the next row
        clc
        rts
refuse:
        jmp wtext_bad_request
.endproc

; -----------------------------------------------------------------------------
; wtext_emit -- the common tail: tmp3 bytes from wtext_buf to the cursor.
;
; THE ONE PLACE THE QUEUE CONTRACT IS HONOURED. With rendering enabled the
; command goes through `stream_queue_bytes`, which refuses it WHOLE if it
; would carry the frame past Q_BUDGET_WORLD -- and the refusal is RETURNED to
; the caller and counted, which is the difference from `text.s`.
;
; -> C clear on success, C set on refusal. Clobbers A, X, Y, tmp2, ptr.
; -----------------------------------------------------------------------------
.proc wtext_emit
        jsr wtext_check
        bcs out                     ; already counted
        lda #<wtext_buf
        sta ptr
        lda #>wtext_buf
        sta ptr + 1
        lda #0
        sta tmp2                    ; no extra flags: a byte run, not a fill
        lda ppu_mask
        beq direct
        jsr stream_queue_bytes
        bcs refused
        clc
        rts
refused:
        jmp wtext_count_refused
direct:
        ; FORCED BLANK: write it now. There is no budget to respect because
        ; there is no vertical blank to fit into -- the main thread owns the
        ; PPU while rendering is off, which is invariant 4's other half.
        jsr ppu_write_vram
        clc
out:    rts
.endproc

; -----------------------------------------------------------------------------
; wtext_write -- ptr = NUL-terminated ASCII, drawn at the cursor.
;
; CONVERTS INTO wtext_buf, bounded at WTEXT_MAX. A string longer than the
; bound is REFUSED rather than truncated: §4 forbids silently truncating a
; required update, and a caller that asked for 20 characters and got 16 has
; been given something it did not ask for.
;
; AN UNSUPPORTED CHARACTER BECOMES A SPACE and the string keeps its length.
; Dropping it would shift everything after it, which is worse than a visible
; gap -- and the repertoire is ASCII 32..94, so lower case and '_' are the
; cases that matter.
;
; -> C clear on success, C set on refusal. Clobbers A, X, Y, ptr, tmp2, tmp3.
; -----------------------------------------------------------------------------
.proc wtext_write
        lda #0
        sta tmp6                    ; the normal glyph set
        jmp wtext_body
.endproc

; -----------------------------------------------------------------------------
; wtext_write_alt -- `wtext_write` in the HIGHLIGHT glyph set.
;
; **020-E.1 §2.** The same shapes drawn in background colour 2 instead of
; colour 1, so a string can be a different COLOUR without any attribute byte
; changing. That is what lets the active party member's name be highlighted
; when its attribute quadrant is shared with the member below it -- a quadrant
; is two tile rows and the member rows are 24-27, so a palette change could
; never affect one name alone.
;
; The ONLY difference is the tile base, carried in `tmp6`, so the two cannot
; disagree about length bounds, refusals or the substitute glyph: they are one
; routine. `wtext` already owns tmp6.
; -----------------------------------------------------------------------------
.proc wtext_write_alt
        lda #(WTEXT_TILE_ALT_BASE - WTEXT_TILE_BASE)
        sta tmp6
        jmp wtext_body
.endproc

.proc wtext_body
        ldy #0
copy:
        lda (ptr), y
        beq done
        cmp #WTEXT_FIRST_CHAR
        bcc substitute
        cmp #WTEXT_LAST_CHAR + 1
        bcc in_range
substitute:
        lda #WTEXT_SUBSTITUTE
in_range:
        sec
        sbc #WTEXT_FIRST_CHAR
        clc
        adc #WTEXT_TILE_BASE        ; THE PRODUCTION BASE, not 0
        clc
        adc tmp6                    ; and the highlight set's offset, or 0
        sta wtext_buf, y
        iny
        cpy #WTEXT_MAX
        bne copy
        ; The bound is reached. If the next byte is not the terminator the
        ; string is too long, and that is a refusal rather than a truncation.
        lda (ptr), y
        beq done
        sty tmp3
        jmp wtext_bad_request
done:
        sty tmp3
        jmp wtext_emit
.endproc

; -----------------------------------------------------------------------------
; wtext_clear -- Y = count, blank glyphs at the cursor.
;
; A FILL, not a byte run, so it costs 5 queue bytes regardless of the count --
; which is why clearing a 16-tile region is cheaper than writing one.
;
; -> C clear on success, C set on refusal. Clobbers A, X, Y, tmp2, tmp3, tmp4.
; -----------------------------------------------------------------------------
.proc wtext_clear
        sty tmp3
        jsr wtext_check
        bcs out
        lda #0
        sta tmp2
        lda #WTEXT_TILE_SPACE
        sta tmp4
        lda ppu_mask
        beq direct
        ; THE FILL PATH HAS ITS OWN BUDGET CHECK, because stream_queue_bytes
        ; is the byte-run gate. A fill is Q_FILL_BYTES whatever the count, so
        ; the test is against the fixed cost rather than tmp3.
        ;
        ; FIVE, NOT SIX -- 018-A §3. `queue_write_fill` writes count, flags,
        ; address high, address low and value, then advances `ppubuf_len` by
        ; exactly 5; its sixth byte is the terminator, written PAST
        ; `ppubuf_len` and overwritten by the next command, so it is never
        ; charged. Exactly the reason a byte run costs payload + 4. The check
        ; said 6 while the measurement and TEXT_RENDERING.md §4 both said 5,
        ; and the cost of the inconsistency was a clear refused at
        ; `ppubuf_len` = 79 that the budget could in fact take.
        ;
        ; `queue_write_fill`'s OWN `adc #6` is a different test with a
        ; different job -- a 256-byte queue-overflow guard, which trips at
        ; `ppubuf_len` >= 250 and is unreachable under an 84-byte budget. It is
        ; shared with the diagnostic ROM and is deliberately not touched.
        ;
        ; So the acceptance boundary is `ppubuf_len <= 79`: 79 + 5 = 84 fits
        ; and 80 + 5 = 85 does not.
        lda ppubuf_len
        clc
        adc #Q_FILL_BYTES
        bcs refused
        cmp #Q_BUDGET_WORLD + 1
        bcs refused
        jsr queue_write_fill
        bcs refused
        clc
        rts
refused:
        jmp wtext_count_refused
direct:
        lda tmp4
        sta tmp2                    ; ppu_fill_vram takes the value in tmp2
        lda #0
        sta tmp4                    ; and the count high byte in tmp4
        jsr ppu_fill_vram
        clc
out:    rts
.endproc

; -----------------------------------------------------------------------------
; wtext_dec -- shared decimal conversion. tmp4/tmp5 = value, cnt1 = digits.
;
; REPEATED SUBTRACTION over a power-of-ten table, which is `text.s`'s
; algorithm and the right one on a 6502: no division, no multiply, and the
; digit count chooses where in the table to start.
;
; LEADING ZEROS ARE KEPT. A battle interface wants "007" in a fixed field
; rather than a number that moves as it shrinks, and a caller that wants them
; suppressed can clear the field first.
;
; THE DIGIT COUNT IS IN cnt1, NOT cnt0. cnt0 holds the cursor's row for
; `wtext_check`, and a first version used cnt0 for both -- so every numeric
; write was range-checked against a row number of 3 or 5.
; -----------------------------------------------------------------------------
.proc wtext_dec
        jsr wtext_digits
        jmp wtext_emit
.endproc

; -----------------------------------------------------------------------------
; wtext_decr -- tmp4/tmp5 = value, cnt1 = field width, RIGHT ALIGNED.
;
; **020-D §2.** Leading unused positions are SPACES, not zeros, so a battle
; panel reads `  48` rather than `0048`. The field is still fixed width and
; still written whole, which is what clears a stale digit when a value
; shrinks: `1000` becoming `999` writes `' 999'` over it.
;
; **ZERO SHOWS AS A SINGLE `0`.** The blanking stops one short of the last
; digit, so the units place is never blanked and an all-zero value is not an
; empty field.
;
; `wtext_dec`, `wtext_dec8` and `wtext_dec16` are UNCHANGED and still pad with
; zeros -- §2 requires existing behaviour preserved for other callers, and the
; diagnostic ROM's `text.s` is a separate module entirely.
; -----------------------------------------------------------------------------
.proc wtext_decr
        jsr wtext_digits            ; -> wtext_buf, tmp3 = the digit count
        ldx #0
blank_loop:
        cpx tmp3
        bcs done                    ; defensive: never past the field
        txa
        clc
        adc #1
        cmp tmp3
        bcs done                    ; STOP ON THE LAST DIGIT -- a zero value
                                    ; must still show one `0`
        lda wtext_buf, x
        cmp #WTEXT_TILE_BASE + ('0' - WTEXT_FIRST_CHAR)
        bne done                    ; the first significant digit ends it
        lda #WTEXT_TILE_BASE        ; ' ' is the first glyph of the font
        sta wtext_buf, x
        inx
        bne blank_loop
done:
        jmp wtext_emit
.endproc

; -----------------------------------------------------------------------------
; wtext_digits -- the decimal conversion alone: tmp4/tmp5 and cnt1 in,
;                 wtext_buf and tmp3 out. Does NOT emit.
;
; Factored out so `wtext_decr` can blank leading zeros between the conversion
; and the write. `wtext_dec`'s own behaviour is bit-for-bit what it was.
; -----------------------------------------------------------------------------
.proc wtext_digits
        lda #5
        sec
        sbc cnt1
        tay                         ; Y = the starting power-of-ten index
        ldx #0                      ; X = the digit position in wtext_buf
digit_loop:
        lda #WTEXT_TILE_BASE + ('0' - WTEXT_FIRST_CHAR)
        sta wtext_buf, x
sub_loop:
        lda tmp4
        sec
        sbc wtext_pow10_lo, y
        sta tmp6
        lda tmp5
        sbc wtext_pow10_hi, y
        bcc next_digit
        sta tmp5
        lda tmp6
        sta tmp4
        inc wtext_buf, x
        jmp sub_loop
next_digit:
        inx
        iny
        cpy #5
        bne digit_loop
        stx tmp3
        rts
.endproc

; -----------------------------------------------------------------------------
; wtext_dec8 -- A = value, three digits at the cursor.
; -----------------------------------------------------------------------------
.proc wtext_dec8
        sta tmp4
        lda #0
        sta tmp5
        lda #3
        sta cnt1
        jmp wtext_dec
.endproc

; -----------------------------------------------------------------------------
; wtext_dec16 -- tmp4/tmp5 = value, five digits at the cursor.
; -----------------------------------------------------------------------------
.proc wtext_dec16
        lda #5
        sta cnt1
        jmp wtext_dec
.endproc

.segment "WORLDRO2"

; -----------------------------------------------------------------------------
; The powers of ten, little endian, most significant first.
; -----------------------------------------------------------------------------
wtext_pow10_lo:
        .byte <10000, <1000, <100, <10, <1
wtext_pow10_hi:
        .byte >10000, >1000, >100, >10, >1
