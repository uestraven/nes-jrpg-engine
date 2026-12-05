; -----------------------------------------------------------------------------
; vectors.s -- 6502 interrupt vectors.
;
; Placed in the VECTORS memory area, $FFFA-$FFFF, inside PRG bank 63. Bank 63 is
; hardwired to $E000-$FFFF by the MMC3 in PRG mode 0, so the vectors and the
; handlers they point at are reachable regardless of which banks are selected
; in the two switchable windows.
; -----------------------------------------------------------------------------

.include "engine.inc"

.segment "VECTORS"

        .addr nmi_handler           ; $FFFA  NMI   (PPU vertical blank)
        .addr reset_handler         ; $FFFC  RESET
        .addr irq_handler           ; $FFFE  IRQ / BRK
