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
; **One queued text update per frame is the contract while the world is
; streaming.** In a scene that does not stream -- a battle -- the whole 84 is
; available and four updates fit (80). The bound is 16 because that is what
; the budget affords beside streaming, not because 16 characters is a
; satisfying number.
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
; DOES NOT VALIDATE. The emitters validate, because only they know the length.
; Clobbers A, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc wtext_cursor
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
        bcs refuse                  ; row 30+ would be the attribute table
        ; column + length must not pass 32. The column is the low five bits
        ; of the cursor's low byte, because the cursor is row * 32 + column.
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
; A FILL, not a byte run, so it costs 6 queue bytes regardless of the count --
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
        ; is the byte-run gate. A fill is Q_CMD_HEADER + 2 bytes whatever the
        ; count, so the test is against the fixed cost rather than tmp3.
        lda ppubuf_len
        clc
        adc #(Q_CMD_HEADER + 2)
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
        jmp wtext_emit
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
