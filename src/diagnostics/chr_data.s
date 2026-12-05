; -----------------------------------------------------------------------------
; chr_data.s -- the 256 KiB CHR ROM image.
;
; build/generated/chr.bin is produced deterministically by tools/gen_chr.py from
; config/rom.json and assets/diagnostics/font5x7.py. All tile data is original to
; this project; no third-party graphics or font data is incorporated.
; -----------------------------------------------------------------------------

.segment "CHR"
        .incbin "chr.bin"
