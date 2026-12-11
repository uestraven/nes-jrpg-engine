; -----------------------------------------------------------------------------
; text_probe.s -- the M2-B text-rendering demonstration. TEST-ONLY.
;
; Assignment 018 §6. It demonstrates the production renderer and nothing else:
; no window framework, no menu, no dialogue, no gameplay.
;
; IT IS NOT IN THE PRODUCTION ROM. §6 asks for qualification-specific content
; to be kept out of the production exploration experience, and the mechanism
; is M2-A's: `make text-fixture` adds this module through `WORLD_EXTRA` and
; defines `WTEXT_PROBE`, which turns on two conditional lines in `demo.s`.
; Every other build assembles those to nothing.
;
; -----------------------------------------------------------------------------
; WHY THE DEMONSTRATION IS STABLE, AND IT IS A PROPERTY OF THE MAP
;
; `wtext` writes to nametable 0, which `stream_column` and `stream_row` own
; while the world scrolls. On the VILLAGE -- map 0, 16 x 15 metatiles -- the
; camera maxima are both zero, so no column or row crossing can ever occur:
; `stream_prepare_scene` fills the nametable once in forced blank and nothing
; touches it again. Text drawn on top therefore stays put, which is what lets
; a rendered frame be compared against an expectation at all.
;
; **That is also the honest limit of M2-B.** Text over a SCROLLING world would
; be overwritten by the streamer, and M2-B is not authorised to provide it.
; docs/architecture/TEXT_RENDERING.md §6.
;
; -----------------------------------------------------------------------------
; WHAT IT DEMONSTRATES, item by item from §6
;
;   alphabetic text              row 0, A-P
;   digits and decimal values    row 1 digits; row 2 dec8 and dec16
;   supported punctuation        row 1, the punctuation the font carries
;   text placement               five different rows and two columns
;   clearing                     row 3, written then cleared on alternate
;                                frames
;   queued updates               every frame after the first: `ppu_mask` is
;                                non-zero, so each goes through
;                                `stream_queue_bytes`
;   forced-blank initialization  row 5, drawn by `wtp_init` during the scene
;                                load with rendering off
;   stable font across the water banks   nothing here does it -- it is true
;                                BY CONSTRUCTION because the font is in R1's
;                                window and `build_chr` copies only units 0-1
;                                into an animation bank. The test observes it.
;
; ONE QUEUED UPDATE PER FRAME, which is the contract `wtext.s`'s header
; derives from the 84-byte budget: 16 payload + 4 header = 20, and the
; streamer's worst frame is 48. The village never streams, so this is
; conservative there -- and it is the cadence a scrolling scene would have to
; keep.
;
; RAM: its own, test-only, for the reason `bank_probe.s` gives -- invariant 1
; names `ram_world.s` as the PRODUCTION target's RAM module, and these four
; bytes are absent from the production build.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_text.inc"

.export wtp_init, wtp_tick
.export wtp_writes, wtp_refused, wtp_phase
; EXPORTED FOR THE QUEUE-PRESSURE TEST, which drives the
; renderer directly and needs a 16-character string to point at.
.export str_alpha

.segment "BSS"

wtp_writes:     .res 2      ; emitters that returned success
wtp_refused:    .res 1      ; emitters that returned C set
wtp_phase:      .res 1      ; the script step last executed

.segment "WORLD2"

; -----------------------------------------------------------------------------
; wtp_init -- the forced-blank demonstration, during the scene load.
;
; Called from `load_scene` AFTER `stream_prepare_scene` and BEFORE
; `ppu_render_on`, so `ppu_mask` is zero and `wtext_emit` takes its direct
; path: `ppu_write_vram`, immediately, with no queue involved.
;
; THIS IS THE ONLY TEXT THE PRODUCTION QUEUE NEVER SEES, which is what makes
; it the forced-blank case §6 asks for.
; -----------------------------------------------------------------------------
.proc wtp_init
        lda #0
        sta wtp_phase
        lda #0
        sta wtp_writes
        sta wtp_writes + 1
        sta wtp_refused

        lda #0                      ; column 0
        ldx #5                      ; row 5
        jsr wtext_cursor
        lda #<str_blank
        sta ptr
        lda #>str_blank
        sta ptr + 1
        jsr wtext_write
        bcs failed
        inc wtp_writes
        rts
failed:
        inc wtp_refused
        rts
.endproc

; -----------------------------------------------------------------------------
; wtp_tick -- one scripted update per frame, queued.
;
; The phase comes from `frame_count`, so the script is a pure function of time
; and a test can predict which step produced what. Eight steps, so each
; repeats every eight frames and a 60-frame observation sees every one at
; least seven times.
;
; Clobbers A, X, Y and the main-thread scratch the renderer clobbers.
; -----------------------------------------------------------------------------
.proc wtp_tick
        lda frame_count
        and #7
        sta wtp_phase
        ; NO `asl a` HERE. The table is two SEPARATE byte arrays, each
        ; indexed by the phase itself -- a split-table layout, not an array of
        ; two-byte entries. Doubling the index read past `jump_lo` into
        ; `jump_hi` and the ROM jumped into the tileset: "undocumented opcode
        ; $53 at $8001", which is what uncontrolled execution looks like.
        tax
        lda jump_lo, x
        sta ptr
        lda jump_hi, x
        sta ptr + 1
        jmp (ptr)
.endproc

; -----------------------------------------------------------------------------
; wtp_done -- every step's tail. C set means the emitter refused.
;
; ONE TAIL REACHED BY `jmp`, NOT TWO REACHED BY `bcc`. The first version had
; each step end `bcc wtp_ok` / `jmp wtp_fail`, and the later steps are more
; than 128 bytes from the tails: ca65 reported "Range error (-189 not in
; [-128..127])". A `jmp` has no range limit and does not disturb the carry,
; so the decision moves here.
; -----------------------------------------------------------------------------
.proc wtp_done
        bcs failed
        inc wtp_writes
        bne :+
        inc wtp_writes + 1
:       rts
failed:
        lda wtp_refused
        cmp #$FF
        beq :+
        inc wtp_refused
:       rts
.endproc

; -----------------------------------------------------------------------------
; The eight script steps.
; -----------------------------------------------------------------------------
.proc wtp_s0                        ; alphabetic, row 0
        lda #0
        ldx #0
        jsr wtext_cursor
        lda #<str_alpha
        sta ptr
        lda #>str_alpha
        sta ptr + 1
        jsr wtext_write
        jmp wtp_done
.endproc

.proc wtp_s1                        ; digits and punctuation, row 1
        lda #0
        ldx #1
        jsr wtext_cursor
        lda #<str_mixed
        sta ptr
        lda #>str_mixed
        sta ptr + 1
        jsr wtext_write
        jmp wtp_done
.endproc

.proc wtp_s2                        ; dec8 at (0,2)
        lda #0
        ldx #2
        jsr wtext_cursor
        lda frame_count
        jsr wtext_dec8
        jmp wtp_done
.endproc

.proc wtp_s3                        ; dec16 at (8,2)
        lda #8
        ldx #2
        jsr wtext_cursor
        lda frame_count
        sta tmp4
        lda frame_count + 1
        sta tmp5
        jsr wtext_dec16
        jmp wtp_done
.endproc

.proc wtp_s4                        ; write the clearable field, row 3
        lda #0
        ldx #3
        jsr wtext_cursor
        lda #<str_clearme
        sta ptr
        lda #>str_clearme
        sta ptr + 1
        jsr wtext_write
        jmp wtp_done
.endproc

.proc wtp_s5                        ; and clear it
        lda #0
        ldx #3
        jsr wtext_cursor
        ldy #8
        jsr wtext_clear
        jmp wtp_done
.endproc

.proc wtp_s6                        ; placement: left half of row 4
        lda #0
        ldx #4
        jsr wtext_cursor
        lda #<str_queued
        sta ptr
        lda #>str_queued
        sta ptr + 1
        jsr wtext_write
        jmp wtp_done
.endproc

.proc wtp_s7                        ; placement: right half of row 4
        lda #16
        ldx #4
        jsr wtext_cursor
        lda #<str_update
        sta ptr
        lda #>str_update
        sta ptr + 1
        jsr wtext_write
        jmp wtp_done
.endproc

.segment "WORLDRO2"

jump_lo:
        .byte <wtp_s0, <wtp_s1, <wtp_s2, <wtp_s3
        .byte <wtp_s4, <wtp_s5, <wtp_s6, <wtp_s7
jump_hi:
        .byte >wtp_s0, >wtp_s1, >wtp_s2, >wtp_s3
        .byte >wtp_s4, >wtp_s5, >wtp_s6, >wtp_s7

; EXACTLY WTEXT_MAX CHARACTERS OR FEWER, and that is asserted rather than
; counted by eye: a string one byte too long is refused at run time, which a
; test would see as a refusal rather than as the authoring mistake it is.
str_alpha:      .byte "ABCDEFGHIJKLMNOP", 0
str_mixed:      .byte "0123456789 ,.:-", 0
str_clearme:    .byte "CLEAR ME", 0
str_queued:     .byte "QUEUED", 0
str_update:     .byte "UPDATE", 0
str_blank:      .byte "FORCED BLANK", 0

.assert (str_mixed - str_alpha) <= WTEXT_MAX + 1, error, "str_alpha is longer than WTEXT_MAX"
.assert (str_clearme - str_mixed) <= WTEXT_MAX + 1, error, "str_mixed is longer than WTEXT_MAX"
.assert (str_queued - str_clearme) <= WTEXT_MAX + 1, error, "str_clearme is longer than WTEXT_MAX"
.assert (str_update - str_queued) <= WTEXT_MAX + 1, error, "str_queued is longer than WTEXT_MAX"
.assert (str_blank - str_update) <= WTEXT_MAX + 1, error, "str_update is longer than WTEXT_MAX"
