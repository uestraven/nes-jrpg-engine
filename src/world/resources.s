; -----------------------------------------------------------------------------
; resources.s -- places the compiled world resources into their PRG banks.
;
; The generated includes carry their own .segment directives: world_tileset.inc
; targets RESTILE (bank 0, linked at $8000) and world_maps.inc targets RESMAP
; (bank 1, linked at $A000). This file exists so the build has one translation
; unit that pulls them in, and so the dependency is visible in the Makefile.
;
; Nothing here is executed. Resources are read through a mapped window only,
; which is what invariant 11 of CLAUDE.md requires of a switchable bank.
; -----------------------------------------------------------------------------

.include "world_tileset.inc"
.include "world_maps.inc"
