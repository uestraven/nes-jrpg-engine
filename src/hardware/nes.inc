; -----------------------------------------------------------------------------
; nes.inc -- NES hardware register and constant definitions.
;
; Addresses and semantics per the NESdev Wiki PPU/APU/input register references
; (see docs/hardware/REFERENCES.md). Only documented registers are declared;
; $4018-$401F (CPU test registers) are deliberately absent.
; -----------------------------------------------------------------------------

.ifndef NES_INC
NES_INC = 1

; ---- PPU ($2000-$2007, mirrored every 8 bytes through $3FFF) ----
PPUCTRL     = $2000
PPUMASK     = $2001
PPUSTATUS   = $2002
OAMADDR     = $2003
OAMDATA     = $2004
PPUSCROLL   = $2005
PPUADDR     = $2006
PPUDATA     = $2007

; PPUCTRL bits
PPUCTRL_NMI         = $80
PPUCTRL_SPR8X16     = $20
PPUCTRL_BGTBL_1000  = $10
PPUCTRL_SPRTBL_1000 = $08
PPUCTRL_INC32       = $04
PPUCTRL_NT_2000     = $00
PPUCTRL_NT_2400     = $01
PPUCTRL_NT_2800     = $02
PPUCTRL_NT_2C00     = $03

; PPUMASK bits
PPUMASK_EMPH_B      = $80
PPUMASK_EMPH_G      = $40
PPUMASK_EMPH_R      = $20
PPUMASK_SPR_ON      = $10
PPUMASK_BG_ON       = $08
PPUMASK_SPR_LEFT    = $04
PPUMASK_BG_LEFT     = $02
PPUMASK_GREY        = $01

; PPUSTATUS bits
PPUSTATUS_VBLANK    = $80
PPUSTATUS_SPR0      = $40
PPUSTATUS_OVERFLOW  = $20

; ---- APU / DMA / input ($4000-$4017) ----
APU_PULSE1_CTRL = $4000
APU_PULSE1_SWEEP= $4001
APU_PULSE1_LO   = $4002
APU_PULSE1_HI   = $4003
APU_PULSE2_CTRL = $4004
APU_PULSE2_SWEEP= $4005
APU_PULSE2_LO   = $4006
APU_PULSE2_HI   = $4007
APU_TRI_CTRL    = $4008
APU_TRI_LO      = $400A
APU_TRI_HI      = $400B
APU_NOISE_CTRL  = $400C
APU_NOISE_PERIOD= $400E
APU_NOISE_LEN   = $400F
APU_DMC_FREQ    = $4010
APU_DMC_RAW     = $4011
APU_DMC_START   = $4012
APU_DMC_LEN     = $4013
OAMDMA          = $4014
APU_STATUS      = $4015
JOY1            = $4016
JOY2            = $4017
APU_FRAMECTR    = $4017

; APU_STATUS ($4015) write bits
APU_EN_PULSE1   = $01
APU_EN_PULSE2   = $02
APU_EN_TRI      = $04
APU_EN_NOISE    = $08
APU_EN_DMC      = $10

; ---- Controller button bits, in $4016 serial read order ----
PAD_A           = $80
PAD_B           = $40
PAD_SELECT      = $20
PAD_START       = $10
PAD_UP          = $08
PAD_DOWN        = $04
PAD_LEFT        = $02
PAD_RIGHT       = $01

; ---- MMC3 (mapper 4) registers ----
; Even address in a pair = bank select / control, odd = bank data.
MMC3_BANK_SELECT = $8000
MMC3_BANK_DATA   = $8001
MMC3_MIRROR      = $A000
MMC3_PRG_RAM_PROT= $A001
MMC3_IRQ_LATCH   = $C000
MMC3_IRQ_RELOAD  = $C001
MMC3_IRQ_DISABLE = $E000
MMC3_IRQ_ENABLE  = $E001

; MMC3_BANK_SELECT bits
MMC3_CHR_INVERT  = $80   ; 0 = 2 KiB windows at PPU $0000/$0800
MMC3_PRG_INVERT  = $40   ; 0 = R6 at $8000, fixed second-to-last at $C000

; MMC3 mirroring values ($A000 bit 0) -- ignored by four-screen boards.
;
; The naming here is stated in terms of the cartridge wiring, because the words
; "horizontal" and "vertical" are used for opposite things depending on whether
; one is describing the ARRANGEMENT of the nametables or the MIRRORING of them:
;
;   $00  CIRAM A10 = PPU A10.  $2000 aliases $2800 and $2400 aliases $2C00.
;        The two nametables sit side by side (horizontal arrangement), which is
;        what the NESdev wiki calls VERTICAL MIRRORING. Use for horizontal
;        scrolling. The MMC3 register page labels this bit value "horizontal
;        (A10)", meaning the arrangement.
;
;   $01  CIRAM A10 = PPU A11.  $2000 aliases $2400 and $2800 aliases $2C00.
;        The two nametables sit one above the other (vertical arrangement),
;        which the wiki calls HORIZONTAL MIRRORING. Use for vertical scrolling.
;
; The diagnostic's mirroring test asserts exactly those alias relationships, so
; the convention is verified rather than assumed. See
; docs/architecture/BANKING_CONTRACT.md.
MMC3_MIRROR_VERT = $00
MMC3_MIRROR_HORZ = $01

; MMC3 PRG-RAM protect ($A001)
MMC3_RAM_ENABLE  = $80
MMC3_RAM_DENY_WR = $40

; ---- Cartridge PRG NVRAM ----
PRG_RAM_BASE     = $6000
PRG_RAM_SIZE     = $2000

; ---- PPU address space ----
VRAM_NT0         = $2000
VRAM_AT0         = $23C0
VRAM_NT1         = $2400
VRAM_AT1         = $27C0
VRAM_NT2         = $2800
VRAM_NT3         = $2C00
VRAM_PALETTE     = $3F00

; ---- Screen geometry ----
SCREEN_COLS      = 32
SCREEN_ROWS      = 30
; Conservative CRT-safe area: inset two tiles on every edge.
SAFE_LEFT        = 2
SAFE_RIGHT       = 29
SAFE_TOP         = 2
SAFE_BOTTOM      = 27

.endif
