; -----------------------------------------------------------------------------
; chr_data.s -- the 256 KiB CHR ROM image for the production engine.
;
; build/generated/world_chr.bin is produced deterministically by
; tools/gen_world_assets.py from the authored resource set. CHR units 0-3 hold
; the background tileset; the rest is zero filled and reserved.
;
; All artwork is ORIGINAL to this project. Nothing is copied or derived from any
; commercial NES game.
; -----------------------------------------------------------------------------

.segment "CHR"
        .incbin "world_chr.bin"
