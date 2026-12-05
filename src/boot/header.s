; -----------------------------------------------------------------------------
; header.s -- 16-byte NES 2.0 header.
;
; Field layout per https://www.nesdev.org/wiki/NES_2.0 (verified 2026-12-05).
; config/rom.json is the authoritative configuration; tests/test_header.py
; cross-checks every byte below against it.
;
; Resulting image: 16 + 524288 + 262144 = 786448 bytes.
; -----------------------------------------------------------------------------

.segment "HEADER"

        .byte $4E, $45, $53, $1A    ; 0-3  "NES", MS-DOS EOF
        .byte $20                   ; 4    PRG-ROM size LSB: 32 x 16 KiB = 512 KiB
        .byte $20                   ; 5    CHR-ROM size LSB: 32 x  8 KiB = 256 KiB
        .byte $42                   ; 6    mapper low nibble = 4 (MMC3), battery = 1,
                                    ;      no trainer, no four-screen, hardwired
                                    ;      mirroring bit = 0 (mapper-controlled)
        .byte $08                   ; 7    NES 2.0 identifier (bits 2-3 = %10),
                                    ;      console type 0 (NES/Famicom),
                                    ;      mapper bits 4-7 = 0
        .byte $00                   ; 8    mapper bits 8-11 = 0, submapper = 0
        .byte $00                   ; 9    PRG-ROM / CHR-ROM size MSB nibbles = 0
        .byte $70                   ; 10   PRG-NVRAM = 64 << 7 = 8192 bytes,
                                    ;      volatile PRG-RAM = none
        .byte $00                   ; 11   CHR-RAM = none, CHR-NVRAM = none
        .byte $00                   ; 12   CPU/PPU timing: RP2C02 (NTSC NES)
        .byte $00                   ; 13   unused for console type 0
        .byte $00                   ; 14   miscellaneous ROM count = 0
        .byte $01                   ; 15   default expansion device:
                                    ;      standard NES controller
