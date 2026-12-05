.include "diag.inc"
.segment "DIAG"
.proc stress_enter
        jsr diag_screen_begin
        jsr diag_footer
        jmp diag_screen_end
.endproc
.proc stress_update
        jmp diag_back_check
.endproc
