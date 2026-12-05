.include "diag.inc"
.segment "DIAG"
.proc audio_enter
        jsr diag_screen_begin
        jsr diag_footer
        jmp diag_screen_end
.endproc
.proc audio_update
        jmp diag_back_check
.endproc
