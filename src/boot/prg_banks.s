; -----------------------------------------------------------------------------
; prg_banks.s -- signature blocks for all 64 PRG banks.
;
; Banks 0..61 are otherwise empty switchable banks whose only content is the
; signature block; banks 62 and 63 carry the diagnostic application and the
; runtime respectively, with the same signature block at their bank offset 0
; ($C000 and $E000) so that the PRG test can map and verify them through the
; switchable windows exactly like any other bank.
;
; The remainder of each bank 0..61 is linker fill ($FF).
; -----------------------------------------------------------------------------

.include "bank_sig.inc"

; Banks 0..61: switchable, linked for the $8000-$9FFF window.
.repeat 62, bank
        .segment .sprintf("BANK%02d", bank)
        BANK_SIGNATURE bank
.endrepeat

; Bank 62: first object in the $C000-$DFFF fixed bank.
.segment "BANK62"
        BANK_SIGNATURE 62

; Bank 63: first object in the $E000-$FFFF fixed bank.
.segment "BANK63"
        BANK_SIGNATURE 63
