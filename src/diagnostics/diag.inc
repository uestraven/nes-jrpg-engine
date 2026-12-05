; -----------------------------------------------------------------------------
; diag.inc -- shared declarations for the M0 diagnostic application.
;
; All diagnostic code lives in PRG bank 62 (segment DIAG, $C000-$DFFF) and its
; read-only data in segment DIAGRO in the same bank. Bank 62 is hardwired by the
; MMC3 in PRG mode 0, so the diagnostic remains executable no matter what the
; switchable windows are pointing at.
; -----------------------------------------------------------------------------

.ifndef DIAG_INC
DIAG_INC = 1

.include "engine.inc"

.global diag_main
.global diag_screen_begin, diag_screen_end, diag_header, diag_back_check
.global diag_print_pass_fail, diag_footer, diag_rand

.global menu_enter, menu_update
.global status_enter, status_update
.global graphics_enter, graphics_update
.global controller_enter, controller_update
.global audio_enter, audio_update
.global prgbank_enter, prgbank_update
.global chrbank_enter, chrbank_update
.global mirror_enter, mirror_update
.global savemem_enter, savemem_update
.global timing_enter, timing_update
.global stress_enter, stress_update

.global str_build_id, str_pass, str_fail, str_footer_back

; Standard rendering mask for diagnostic screens: background and sprites on,
; including the leftmost 8 pixels.
DIAG_MASK = PPUMASK_BG_ON | PPUMASK_SPR_ON | PPUMASK_BG_LEFT | PPUMASK_SPR_LEFT

; Conservative CRT-safe layout used by every screen.
ROW_TITLE1 = 2
ROW_TITLE2 = 3
COL_LEFT   = 2
ROW_BODY   = 5
ROW_FOOTER = 25

.endif
