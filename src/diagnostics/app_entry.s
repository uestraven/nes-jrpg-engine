; -----------------------------------------------------------------------------
; app_entry.s -- binds the shared boot sequence to the diagnostic application.
;
; src/boot/reset.s ends with `jmp app_main`; this supplies that symbol for the
; diagnostic ROM. See src/world/app_entry.s for the production binding.
;
; An alias, not a trampoline: `jmp app_main` assembles to the same three bytes
; `jmp diag_main` did, so introducing the seam left the accepted diagnostic
; ROM's machine code byte-for-byte unchanged.
; -----------------------------------------------------------------------------

.include "engine.inc"
.include "diag.inc"

.export app_main
app_main = diag_main
