.include "diag.inc"
.segment "DIAG"
.proc mirror_enter
        jsr diag_screen_begin
        jsr diag_footer
        jmp diag_screen_end
.endproc
.proc mirror_update
        jmp diag_back_check
.endproc
