.include "diag.inc"
.segment "DIAG"
.proc graphics_enter
        jsr diag_screen_begin
        jsr diag_footer
        jmp diag_screen_end
.endproc
.proc graphics_update
        jmp diag_back_check
.endproc
