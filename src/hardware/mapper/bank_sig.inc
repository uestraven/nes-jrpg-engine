; -----------------------------------------------------------------------------
; bank_sig.inc -- PRG bank signature block.
;
; Every one of the 64 PRG banks starts with an identical-shape, per-bank-unique
; signature block so that the PRG bank diagnostic can prove a bank is really
; distinct (not aliased, not missing) rather than merely that the MMC3 accepted
; a register write.
;
; Layout at bank offset $0000:
;   +$00  $A5 $5A            magic
;   +$02  bank number
;   +$03  bank number EOR $FF
;   +$04  32-byte signature table, sig[i] = ((bank*29 + i*7) & $FF) ^ ((i*2) & $FF)
;   +$24  $FF padding
;   +$40  lda #bank / rts    position-independent bank identity routine
;
; The formulas are mirrored in tools/romsig.py (host-side tests) and in
; src/diagnostics/prgbank.s (on-target verification).
; -----------------------------------------------------------------------------

.ifndef BANK_SIG_INC
BANK_SIG_INC = 1

BANK_SIG_MAGIC0     = $A5
BANK_SIG_MAGIC1     = $5A
BANK_SIG_TABLE_OFF  = $04
BANK_SIG_TABLE_LEN  = 32
BANK_SIG_IDENT_OFF  = $40

.macro BANK_SIGNATURE bankno
        .byte BANK_SIG_MAGIC0, BANK_SIG_MAGIC1
        .byte (bankno) & $FF
        .byte (~(bankno)) & $FF
        .repeat BANK_SIG_TABLE_LEN, i
                .byte ((((bankno) * 29 + i * 7) & $FF) ^ ((i * 2) & $FF))
        .endrepeat
        .res BANK_SIG_IDENT_OFF - (4 + BANK_SIG_TABLE_LEN), $FF
        lda #((bankno) & $FF)
        rts
.endmacro

.endif
