; -----------------------------------------------------------------------------
; engine.inc -- shared declarations for the M0 runtime.
;
; Symbols are declared with .global / .globalzp so that the module which defines
; them (src/runtime/ram.s for storage, the respective module for routines)
; exports, and every other module imports, from a single declaration.
; -----------------------------------------------------------------------------

.ifndef ENGINE_INC
ENGINE_INC = 1

.include "nes.inc"

; ======================================================= RAM: zero page ===
.globalzp frame_count, nmi_count, nmi_ready, missed_count
.globalzp idle_lo, idle_hi, spare_lo, spare_hi
.globalzp ppu_ctrl, ppu_mask, scroll_x, scroll_y, ppubuf_len, oam_dirty
.globalzp band_on
.globalzp pad1, pad1_prev, pad1_new, pad2, pad2_prev, pad2_new
.globalzp mmc3_select, mmc3_mirror, mmc3_ram_prot, mmc3_banks
.globalzp ptr
.globalzp tmp0, tmp1, tmp2, tmp3, tmp4, tmp5, tmp6, tmp7, cnt0, cnt1
.globalzp nmi_tmp0, nmi_tmp1, nmi_tmp2, nmi_tmp3
.globalzp app_state, app_prev_state, menu_index, redraw, sub_page, rng

; ============================================== RAM: buffers and work area ===
.global oam_buffer, ppu_queue
.global hold_timer, test_state, test_index, idle_min
.global mirror_sel, mirror_res
.global err_count, iter_count, pass_count, fail_count
.global prg_fail_count, prg_fail_list, prg_obs
.global chr_cursor, chr_fail_count, chr_fail_list, chr_readback, chr_expect
.global save_seq, save_work
.global sm_a_class, sm_b_class, sm_wp, sm_scan, sm_action
.global sm_seq_a, sm_seq_b, sm_fail_lo, sm_fail_hi
.global audio_channel, audio_playing, audio_timer, audio_step, enabled_mask
.global anim_phase, sprite_count
.global text_buf
.global stress_bank, stress_chr

; ================================================ PRG NVRAM ($6000-$7FFF) ===
.global save_slot_a, save_slot_b, save_scratch

; ======================================================== boot / runtime ===
; The application entry point reset.s hands control to. Each ROM target
; defines its own alias, which is what lets the boot sequence be shared
; between the diagnostic ROM and the production engine. See
; src/diagnostics/app_entry.s and src/world/app_entry.s.
.global app_main

.global reset_handler, nmi_handler, irq_handler
.global frame_init, wait_frame, frame_begin

; ------------------------------------------------------------------- PPU ---
.global ppu_init, ppu_render_off, ppu_render_on, ppu_load_palette
.global ppu_set_addr, ppu_fill_vram, ppu_write_vram, ppu_read_vram_tile
.global ppu_write_byte, ppu_read_byte
.global ppu_clear_nametables, ppu_clear_oam
.global queue_reset, queue_write_bytes, queue_write_fill, queue_flush
.global palette_default

; ------------------------------------------------------------------- APU ---
.global apu_init, apu_silence, apu_tone, apu_noise, apu_triangle, apu_dmc_start
.global apu_channel_test, apu_all_test, apu_tick

; ----------------------------------------------------------------- input ---
.global input_init, input_poll

; ----------------------------------------------------------------- MMC3 ---
.global mmc3_init, mmc3_default_banks, mmc3_set_prg_a, mmc3_set_prg_b
.global mmc3_set_chr_reg, mmc3_set_mirroring, mmc3_set_chr_mode
.global mmc3_prg_ram_on, mmc3_prg_ram_readonly, mmc3_prg_ram_off, mmc3_irq_off
.global mmc3_call_bank_identity

; ------------------------------------------------------------------ text ---
.global text_cursor_set, text_write, text_at, text_emit
.global text_hex8, text_dec8, text_dec16, text_fill, text_attr_fill, text_clear

; ------------------------------------------------------------------ save ---
.global save_build_record, save_store, save_load, save_checksum, save_verify

; =============================================================== constants ===
; Application states (indices into the diagnostic jump table).
ST_MENU       = 0
ST_STATUS     = 1
ST_GRAPHICS   = 2
ST_CONTROLLER = 3
ST_AUDIO      = 4
ST_PRGBANK    = 5
ST_CHRBANK    = 6
ST_MIRROR     = 7
ST_SAVEMEM    = 8
ST_TIMING     = 9
ST_STRESS     = 10
ST_COUNT      = 11

; DMC sample placement. The sample is linked into its own memory area at a
; fixed address so that the $4012 register value (address in 64-byte units
; above $C000) is a build-time constant.
DMC_SAMPLE_ADDR = $FF00
DMC_SAMPLE_REG  = (DMC_SAMPLE_ADDR - $C000) / 64

; CPU addresses of the two switchable PRG windows.
PRG_WINDOW_A  = $8000
PRG_WINDOW_B  = $A000

; Default MMC3 configuration used by the menu and restored on return from any
; test that changes banking (see docs/architecture/BANKING_CONTRACT.md).
DEF_CHR_R0    = 0      ; PPU $0000-$07FF  <- CHR units 0,1 (font + UI)
DEF_CHR_R1    = 2      ; PPU $0800-$0FFF  <- CHR units 2,3 (patterns)
DEF_CHR_R2    = 4      ; PPU $1000-$13FF  <- CHR unit 4 (sprites)
DEF_CHR_R3    = 5      ; PPU $1400-$17FF  <- CHR unit 5
DEF_CHR_R4    = 6      ; PPU $1800-$1BFF  <- CHR unit 6
DEF_CHR_R5    = 7      ; PPU $1C00-$1FFF  <- CHR unit 7
DEF_PRG_R6    = 0      ; $8000-$9FFF      <- PRG bank 0 (shared data)
DEF_PRG_R7    = 1      ; $A000-$BFFF      <- PRG bank 1

; PPU update queue command flags.
Q_VERTICAL    = $80    ; use +32 VRAM address increment
Q_FILL        = $40    ; single data byte repeated `length` times

; Per-frame queue budget. NTSC vertical blank is about 2273 CPU cycles; OAM DMA
; costs 514 of them and the fixed NMI overhead about 110, leaving roughly 1650
; cycles. queue_flush transfers a byte in 15 cycles plus ~40 per command, so
; about 96 bytes per frame is the safe ceiling while OAM DMA is also performed.
; The frame timing test deliberately allows the operator to exceed this in order
; to demonstrate the overrun; nothing else in the ROM may.
Q_BUDGET_BYTES = 96

; Save-record format (see docs/architecture/MEMORY_MAP.md and src/runtime/save.s).
SAVE_MAGIC0   = $4E     ; 'N'
SAVE_MAGIC1   = $4A     ; 'J'
SAVE_MAGIC2   = $44     ; 'D'
SAVE_MAGIC3   = $30     ; '0'
SAVE_VERSION  = 1
SAVE_PAYLOAD_LEN = 16
SAVE_VALID_MARK  = $5A
SAVE_RECORD_SIZE = 32
SAVE_OFF_MAGIC   = 0
SAVE_OFF_VERSION = 4
SAVE_OFF_SEQ     = 5     ; 16-bit, little endian
SAVE_OFF_LEN     = 7
SAVE_OFF_PAYLOAD = 8
SAVE_OFF_CKSUM   = 24    ; 16-bit, little endian
SAVE_OFF_VALID   = 26

; Status bits returned by save_verify.
SAVESTAT_VALID     = $01
SAVESTAT_CKSUM_BAD = $04
SAVESTAT_MAGIC_BAD = $08

.include "oamdma.inc"

.endif
