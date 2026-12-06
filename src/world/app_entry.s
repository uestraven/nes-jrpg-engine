; -----------------------------------------------------------------------------
; app_entry.s -- binds the shared boot sequence to the production application.
;
; src/boot/reset.s ends with `jmp app_main`. Each ROM target supplies that
; symbol, which is what lets the boot sequence be SHARED between the accepted
; diagnostic ROM and the production engine instead of forked.
;
; The indirection costs nothing: `jmp app_main` where app_main is an alias for
; the real entry point assembles to the same three bytes as `jmp world_main`
; would. The diagnostic ROM's machine code is therefore unchanged by the
; introduction of this seam, which the determinism test confirms.
; -----------------------------------------------------------------------------

.include "world.inc"

.export app_main
app_main = world_main
