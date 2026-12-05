; -----------------------------------------------------------------------------
; diag.s -- diagnostic application shell: screen dispatch and shared helpers.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "build_id.inc"

.segment "DIAG"

; -----------------------------------------------------------------------------
; diag_main -- entered from reset with rendering disabled.
; -----------------------------------------------------------------------------
.proc diag_main
        lda #ST_MENU
        sta app_state
        lda #$FF
        sta app_prev_state          ; force the first enter
        lda #0
        sta menu_index
        sta sub_page
        lda #1
        sta rng                     ; non-zero LFSR seed
        lda #0
        sta rng+1

loop:
        lda app_state
        cmp app_prev_state
        beq skip_enter
        sta app_prev_state
        jsr dispatch_enter
skip_enter:
        jsr dispatch_update
        jsr wait_frame
        jmp loop
.endproc

; -----------------------------------------------------------------------------
; dispatch_enter / dispatch_update -- call the handler for app_state.
; -----------------------------------------------------------------------------
.proc dispatch_enter
        ldx app_state
        lda enter_lo, x
        sta ptr
        lda enter_hi, x
        sta ptr+1
        jmp (ptr)
.endproc

.proc dispatch_update
        ldx app_state
        lda update_lo, x
        sta ptr
        lda update_hi, x
        sta ptr+1
        jmp (ptr)
.endproc

; -----------------------------------------------------------------------------
; diag_screen_begin -- enter forced blank and clear nametable 0.
;
; Screen drawing happens entirely in forced blank, which is the documented safe
; graphics transition path: no NMI is active, so no partially drawn frame is
; ever displayed and there is no vblank time limit on the redraw.
; -----------------------------------------------------------------------------
.proc diag_screen_begin
        jsr ppu_render_off
        jsr apu_silence
        jsr ppu_clear_oam
        ; Clearing all of $2000-$2FFF (rather than just nametable 0) means a
        ; screen that wrote into the second nametable, or that changed
        ; mirroring, cannot leave anything behind for the next screen.
        jmp ppu_clear_nametables
.endproc

; -----------------------------------------------------------------------------
; diag_screen_end -- leave forced blank with the standard rendering mask.
; -----------------------------------------------------------------------------
.proc diag_screen_end
        lda #0
        sta scroll_x
        sta scroll_y
        lda #DIAG_MASK
        jmp ppu_render_on
.endproc

; -----------------------------------------------------------------------------
; diag_header -- draw the two title rows. ptr = subtitle string.
; -----------------------------------------------------------------------------
.proc diag_header
        lda ptr
        sta tmp6
        lda ptr+1
        sta tmp7
        lda #<str_title
        sta ptr
        lda #>str_title
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_TITLE1
        jsr text_at
        lda tmp6
        sta ptr
        lda tmp7
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_TITLE2
        jmp text_at
.endproc

; -----------------------------------------------------------------------------
; diag_footer -- draw the shared "B: BACK TO MENU" footer.
; -----------------------------------------------------------------------------
.proc diag_footer
        lda #<str_footer_back
        sta ptr
        lda #>str_footer_back
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_FOOTER
        jmp text_at
.endproc

; -----------------------------------------------------------------------------
; diag_back_check -- if B was newly pressed, return to the menu.
;                    Returns carry set when the state changed.
; -----------------------------------------------------------------------------
.proc diag_back_check
        lda pad1_new
        and #PAD_B
        beq stay
        jsr apu_silence
        jsr mmc3_default_banks      ; every test restores default banking
        lda #ST_MENU
        sta app_state
        sec
        rts
stay:
        clc
        rts
.endproc

; -----------------------------------------------------------------------------
; diag_print_pass_fail -- A = 0 for PASS, non-zero for FAIL; drawn at cursor.
; -----------------------------------------------------------------------------
.proc diag_print_pass_fail
        cmp #0
        bne fail
        lda #<str_pass
        sta ptr
        lda #>str_pass
        sta ptr+1
        jmp text_write
fail:
        lda #<str_fail
        sta ptr
        lda #>str_fail
        sta ptr+1
        jmp text_write
.endproc

; -----------------------------------------------------------------------------
; diag_rand -- 16-bit Galois LFSR. Returns the new low byte in A.
;              Deterministic from the fixed seed, so stress-test workloads are
;              repeatable run to run.
; -----------------------------------------------------------------------------
.proc diag_rand
        lsr rng+1
        ror rng
        bcc :+
        lda rng+1
        eor #$B4                    ; x^16 + x^14 + x^13 + x^11 + 1
        sta rng+1
:       lda rng
        rts
.endproc

; =============================================================== dispatch ===
.segment "DIAGRO"

enter_lo:
        .byte <menu_enter, <status_enter, <graphics_enter, <controller_enter
        .byte <audio_enter, <prgbank_enter, <chrbank_enter, <mirror_enter
        .byte <savemem_enter, <timing_enter, <stress_enter
enter_hi:
        .byte >menu_enter, >status_enter, >graphics_enter, >controller_enter
        .byte >audio_enter, >prgbank_enter, >chrbank_enter, >mirror_enter
        .byte >savemem_enter, >timing_enter, >stress_enter
update_lo:
        .byte <menu_update, <status_update, <graphics_update, <controller_update
        .byte <audio_update, <prgbank_update, <chrbank_update, <mirror_update
        .byte <savemem_update, <timing_update, <stress_update
update_hi:
        .byte >menu_update, >status_update, >graphics_update, >controller_update
        .byte >audio_update, >prgbank_update, >chrbank_update, >mirror_update
        .byte >savemem_update, >timing_update, >stress_update

str_title:        .asciiz "NES JRPG ENGINE"
str_build_id:     BUILD_ID_BYTES
str_pass:         .asciiz "PASS"
str_fail:         .asciiz "FAIL"
str_footer_back:  .asciiz "B: BACK TO MENU"
