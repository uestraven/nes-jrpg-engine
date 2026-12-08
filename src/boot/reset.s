; -----------------------------------------------------------------------------
; reset.s -- power-on and reset initialisation.
;
; Procedure follows https://www.nesdev.org/wiki/Init_code and
; https://www.nesdev.org/wiki/PPU_power_up_state (verified 2026-12-05).
;
; Ordering rationale:
;   1. CPU: interrupts off, binary mode, stack pointer established.
;   2. Silence anything that can generate an interrupt before RAM is valid:
;      APU frame counter IRQ ($4017), DMC IRQ ($4010), MMC3 IRQ ($E000).
;   3. PPU rendering and NMI off, then the documented two-vblank warm-up wait.
;   4. Explicit MMC3 configuration -- no mapper register may be assumed to hold
;      any particular value at power-on.
;   5. Deterministic clear of all 2048 bytes of internal RAM. Cartridge PRG
;      NVRAM ($6000-$7FFF) is NEVER touched here, so a valid save survives both
;      power-on and reset.
;   6. Palette, nametable and OAM initialisation with rendering still disabled.
;   7. Rendering and NMI enabled last, on a known-good frame boundary.
; -----------------------------------------------------------------------------

.include "engine.inc"

.segment "CODE"

.proc reset_handler
        sei                         ; no interrupts until vectors are meaningful
        cld                         ; 2A03 has no decimal mode, but the D flag
                                    ; still exists; force the documented state
        ldx #$40
        stx APU_FRAMECTR            ; $4017 = $40: disable APU frame IRQ
        ldx #$FF
        txs                         ; stack pointer -> $01FF
        inx                         ; X = 0
        stx PPUCTRL                 ; NMI off, rendering config cleared
        stx PPUMASK                 ; rendering off
        stx APU_DMC_FREQ            ; $4010 = 0: DMC IRQ disabled
        stx APU_STATUS              ; $4015 = 0: all channels silenced
        bit PPUSTATUS               ; clear a possibly-set vblank latch

        ; ---- MMC3: disable mapper IRQs before anything else can trip them ----
        stx MMC3_IRQ_DISABLE        ; X = 0; any write to $E000 ack+disables

        ; ---- first vblank wait (PPU warm-up) ----
vblank1:
        bit PPUSTATUS
        bpl vblank1

        ; ---- deterministic clear of internal RAM $0000-$07FF ----
        ; $0200-$02FF (OAM shadow) is filled with $FF afterwards so that every
        ; sprite starts off-screen rather than at Y = 0.
        lda #$00
        tax
clear_ram:
        sta $0000, x
        sta $0100, x
        sta $0200, x
        sta $0300, x
        sta $0400, x
        sta $0500, x
        sta $0600, x
        sta $0700, x
        inx
        bne clear_ram

        lda #$FF
        ldx #$00
clear_oam:
        sta oam_buffer, x
        inx
        bne clear_oam

        ; ---- second vblank wait: PPU is now fully warmed up ----
        ; Writes to $2000, $2001, $2005 and $2006 are ignored for about 29,658
        ; CPU cycles after reset (NESdev, PPU power-up state). Two vblank waits
        ; with the RAM clear between them is comfortably longer than that, which
        ; is why the $2000/$2001 writes above are repeated by ppu_init and
        ; ppu_render_off after this point rather than trusted.
vblank2:
        bit PPUSTATUS
        bpl vblank2

        ; ---- mapper, APU, input, frame scheduler ----
        jsr mmc3_init               ; explicit MMC3 state, IRQs left disabled
        jsr apu_init
        jsr input_init
        jsr frame_init

        ; ---- graphics state, rendering still off ----
        jsr ppu_init                ; PPUCTRL/PPUMASK shadows, scroll = 0
        jsr ppu_clear_nametables
        jsr ppu_load_palette
        jsr ppu_clear_oam

        ; ---- hand over to the application ----
        ; The application enables rendering and NMI itself, once its first screen has
        ; been drawn, so the very first visible frame is already correct.
        ; The application entry point, not the diagnostic's by name. Each ROM
        ; target supplies app_main, which is what lets this boot sequence be
        ; SHARED between the accepted diagnostic ROM and the production engine
        ; rather than forked. The diagnostic's binding is in
        ; src/diagnostics/app_entry.s and the production one in
        ; src/world/app_entry.s; both are aliases, so this assembles to exactly
        ; the three bytes `jmp diag_main` did and the diagnostic ROM's machine
        ; code is unchanged.
        jmp app_main
.endproc
