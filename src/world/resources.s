; -----------------------------------------------------------------------------
; resources.s -- places the compiled world resources into their PRG banks.
;
; The generated includes carry their own .segment directives: world_tileset.inc
; targets RESTILE and world_sprites.inc targets RESSPR, both in bank 0 linked
; at $8000; world_maps.inc targets RESMAP (bank 1, linked at $A000). This file
; exists so the build has one translation unit that pulls them in, and so the
; dependency is visible in the Makefile.
;
; The sprite resource shares bank 0 with the tileset because both are read
; through window A and neither is large: the tileset tables are 119 bytes and
; the sprite palette and frame table together are 16.
;
; Nothing here is executed. Resources are read through a mapped window only,
; which is what invariant 11 of CLAUDE.md requires of a switchable bank.
; -----------------------------------------------------------------------------

.include "world_tileset.inc"
.include "world_sprites.inc"
.include "world_maps.inc"
