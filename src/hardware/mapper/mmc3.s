; -----------------------------------------------------------------------------
; mmc3.s -- MMC3 (mapper 4) banking API.
;
; References: https://www.nesdev.org/wiki/MMC3 and
;            https://www.nesdev.org/wiki/Programming_MMC3 (verified 2026-12-05).
;
; Register ownership rules (docs/architecture/BANKING_CONTRACT.md):
;
;   * Every MMC3 register is write-only. mmc3_select, mmc3_mirror,
;     mmc3_ram_prot and mmc3_banks[0..7] are the authoritative shadow and are
;     the only legitimate way to know the current mapper state.
;   * ONLY the main thread may write an MMC3 register, and only through the
;     routines in this file. The NMI handler never touches the mapper, so a
;     bank-select / bank-data write pair can never be split by an interrupt.
;     The IRQ handler writes $E000 only, and only in the defensive path that
;     should never execute while mapper IRQs are disabled.
;   * Code may only be executed from a switchable bank while that bank is
;     mapped into window A ($8000-$9FFF), because every switchable bank is
;     linked at $8000.
;   * Mapper IRQs stay disabled for the whole of M0.
; -----------------------------------------------------------------------------

.include "engine.inc"
.include "bank_sig.inc"

.segment "CODE"

; -----------------------------------------------------------------------------
; mmc3_init -- explicit, complete MMC3 configuration.
;
; Nothing about the power-on state of any mapper register is assumed.
; -----------------------------------------------------------------------------
.proc mmc3_init
        lda #0
        sta mmc3_select             ; PRG mode 0, CHR mode 0 (both inversion
                                    ; bits clear) -- the M0 baseline
        jsr mmc3_irq_off

        lda #MMC3_MIRROR_VERT       ; two horizontally adjacent nametables
        jsr mmc3_set_mirroring

        ; PRG NVRAM is enabled but WRITE-PROTECTED from the moment of boot.
        ; Only save_store and the save diagnostic lift the protection, and each
        ; restores it immediately. Leaving the chip writable for a whole session
        ; would expose a player's save to any stray write for no benefit.
        lda #(MMC3_RAM_ENABLE | MMC3_RAM_DENY_WR)
        sta mmc3_ram_prot
        sta MMC3_PRG_RAM_PROT

        jmp mmc3_default_banks
.endproc

; -----------------------------------------------------------------------------
; mmc3_default_banks -- the banking configuration the diagnostic menu expects.
;                       Every test that changes banking must call this before
;                       returning to the menu.
; -----------------------------------------------------------------------------
.proc mmc3_default_banks
        lda mmc3_select
        and #<(~(MMC3_CHR_INVERT | MMC3_PRG_INVERT))
        sta mmc3_select             ; CHR mode 0, PRG mode 0
        lda #MMC3_MIRROR_VERT
        jsr mmc3_set_mirroring

        lda #DEF_CHR_R0
        ldx #0
        jsr mmc3_set_bank
        lda #DEF_CHR_R1
        ldx #1
        jsr mmc3_set_bank
        lda #DEF_CHR_R2
        ldx #2
        jsr mmc3_set_bank
        lda #DEF_CHR_R3
        ldx #3
        jsr mmc3_set_bank
        lda #DEF_CHR_R4
        ldx #4
        jsr mmc3_set_bank
        lda #DEF_CHR_R5
        ldx #5
        jsr mmc3_set_bank
        lda #DEF_PRG_R6
        jsr mmc3_set_prg_a
        lda #DEF_PRG_R7
        jmp mmc3_set_prg_b
.endproc

; -----------------------------------------------------------------------------
; mmc3_set_bank -- A = bank value, X = register index 0..7.
;
; Writes $8000 (bank select, preserving the two mode bits) then $8001 (bank
; data) and updates the shadow. Uses no scratch variable, so it is safe to call
; from anywhere in the main thread.
; -----------------------------------------------------------------------------
.proc mmc3_set_bank
        pha                         ; hold the bank value
        lda mmc3_select
        and #(MMC3_CHR_INVERT | MMC3_PRG_INVERT)
        sta mmc3_select             ; mode bits only, index cleared
        txa
        ora mmc3_select
        sta MMC3_BANK_SELECT
        sta mmc3_select
        pla
        sta MMC3_BANK_DATA
        sta mmc3_banks, x
        rts
.endproc

; -----------------------------------------------------------------------------
; mmc3_set_prg_a -- A = PRG bank for $8000-$9FFF (register R6).
; -----------------------------------------------------------------------------
.proc mmc3_set_prg_a
        ldx #6
        jmp mmc3_set_bank
.endproc

; -----------------------------------------------------------------------------
; mmc3_set_prg_b -- A = PRG bank for $A000-$BFFF (register R7).
; -----------------------------------------------------------------------------
.proc mmc3_set_prg_b
        ldx #7
        jmp mmc3_set_bank
.endproc

; -----------------------------------------------------------------------------
; mmc3_set_chr_reg -- X = CHR register 0..5, A = 1 KiB unit number.
;
; R0 and R1 drive 2 KiB windows; the hardware ignores bit 0 of their value, so
; they must be given an even unit number. R2..R5 drive 1 KiB windows.
; -----------------------------------------------------------------------------
.proc mmc3_set_chr_reg
        jmp mmc3_set_bank
.endproc

; -----------------------------------------------------------------------------
; mmc3_set_chr_mode -- A = 0 for mode 0, $80 for mode 1 (CHR A12 inversion).
;
; Mode 0: 2 KiB windows at PPU $0000/$0800, 1 KiB windows at $1000-$1FFF.
; Mode 1: 1 KiB windows at PPU $0000-$0FFF, 2 KiB windows at $1000/$1800.
;
; The mode bit lives in the bank-select register, so it takes effect on the next
; $8000 write; this routine performs that write immediately.
; -----------------------------------------------------------------------------
.proc mmc3_set_chr_mode
        and #MMC3_CHR_INVERT
        pha
        lda mmc3_select
        and #MMC3_PRG_INVERT
        sta mmc3_select
        pla
        ora mmc3_select
        sta mmc3_select
        sta MMC3_BANK_SELECT
        rts
.endproc

; -----------------------------------------------------------------------------
; mmc3_set_mirroring -- A = MMC3_MIRROR_VERT or MMC3_MIRROR_HORZ.
; -----------------------------------------------------------------------------
.proc mmc3_set_mirroring
        and #$01
        sta mmc3_mirror
        sta MMC3_MIRROR
        rts
.endproc

; -----------------------------------------------------------------------------
; PRG NVRAM access control ($A001).
; -----------------------------------------------------------------------------
.proc mmc3_prg_ram_on
        lda #MMC3_RAM_ENABLE
        sta mmc3_ram_prot
        sta MMC3_PRG_RAM_PROT
        rts
.endproc

.proc mmc3_prg_ram_readonly
        lda #(MMC3_RAM_ENABLE | MMC3_RAM_DENY_WR)
        sta mmc3_ram_prot
        sta MMC3_PRG_RAM_PROT
        rts
.endproc

.proc mmc3_prg_ram_off
        lda #0
        sta mmc3_ram_prot
        sta MMC3_PRG_RAM_PROT
        rts
.endproc

; -----------------------------------------------------------------------------
; mmc3_irq_off -- disable and acknowledge the MMC3 scanline IRQ.
; -----------------------------------------------------------------------------
.proc mmc3_irq_off
        lda #0
        sta MMC3_IRQ_DISABLE
        rts
.endproc

; -----------------------------------------------------------------------------
; mmc3_call_bank_identity -- A = bank number.
;
; Maps the bank into window A and calls its position-independent identity
; routine at bank offset $40. Returns the value that routine reports in A, which
; for a correctly wired cartridge equals the requested bank number.
;
; The caller is responsible for restoring window A afterwards.
; -----------------------------------------------------------------------------
.proc mmc3_call_bank_identity
        jsr mmc3_set_prg_a
        jsr PRG_WINDOW_A + BANK_SIG_IDENT_OFF
        rts
.endproc
