; -----------------------------------------------------------------------------
; ram.s -- the entire internal-RAM allocation for the M0 diagnostic ROM.
;
; This file is the single place where internal RAM is reserved. Nothing else in
; the project may declare storage. The allocation contract is documented in
; docs/architecture/MEMORY_MAP.md and enforced by tests/test_memory_map.py,
; which reads the linker map file and checks that no region overflows and that
; nothing is placed in the $0800-$1FFF RAM mirrors.
;
; Internal CPU RAM is 2048 bytes, $0000-$07FF:
;   $0000-$00FF  zero page        (variables below)
;   $0100-$01FF  CPU stack        (reserved, never used as storage)
;   $0200-$02FF  OAM shadow       (OAM DMA source page)
;   $0300-$03FF  PPU update queue
;   $0400-$07FF  working memory
; -----------------------------------------------------------------------------

.include "engine.inc"

; =============================================================== zero page ===
.segment "ZEROPAGE"

; ---- frame scheduler (shared between main thread and NMI) ----
frame_count:    .res 2      ; 16-bit frame counter, incremented by the NMI
nmi_count:      .res 1      ; wraps every 256 NMIs; main thread spins on changes
nmi_ready:      .res 1      ; main -> NMI: this frame's updates are prepared
frame_missed:   .res 1      ; NMI -> main: NMI arrived with nmi_ready clear
missed_count:   .res 2      ; saturating count of missed frame deadlines
idle_lo:        .res 1      ; live idle-loop counter (main thread)
idle_hi:        .res 1
spare_lo:       .res 1      ; idle count latched at the previous frame boundary
spare_hi:       .res 1

; ---- PPU shadow state (written to hardware only during vertical blank) ----
ppu_ctrl:       .res 1      ; shadow of $2000
ppu_mask:       .res 1      ; shadow of $2001
scroll_x:       .res 1
scroll_y:       .res 1
ppubuf_len:     .res 1      ; bytes currently used in the PPU update queue
oam_dirty:      .res 1      ; non-zero: perform OAM DMA this frame
pal_dirty:      .res 1      ; non-zero: rewrite the 32-byte palette this frame
band_on:        .res 1      ; non-zero: tint the screen red for the duration of
                            ; the NMI handler (vblank-overrun instrument)

; ---- controller state ----
pad1:           .res 1      ; held buttons, port 1
pad1_prev:      .res 1
pad1_new:       .res 1      ; buttons newly pressed this frame
pad2:           .res 1
pad2_prev:      .res 1
pad2_new:       .res 1

; ---- MMC3 shadow: the mapper is write-only, so the shadow is authoritative ----
mmc3_select:    .res 1      ; last value written to $8000
mmc3_mirror:    .res 1      ; last value written to $A000
mmc3_ram_prot:  .res 1      ; last value written to $A001
mmc3_banks:     .res 8      ; shadow of R0..R7

; ---- general scratch, main thread only; never touched by the NMI ----
ptr:            .res 2
ptr2:           .res 2
tmp0:           .res 1
tmp1:           .res 1
tmp2:           .res 1
tmp3:           .res 1
tmp4:           .res 1
tmp5:           .res 1
tmp6:           .res 1
tmp7:           .res 1
cnt0:           .res 1
cnt1:           .res 1

; ---- NMI-private scratch; never touched by the main thread ----
nmi_tmp0:       .res 1
nmi_tmp1:       .res 1
nmi_tmp2:       .res 1
nmi_tmp3:       .res 1

; ---- diagnostic application state ----
app_state:      .res 1      ; current screen id
app_prev_state: .res 1
menu_index:     .res 1
redraw:         .res 1
sub_page:       .res 1      ; sub-screen index within a test
rng:            .res 2      ; stress-test pseudo-random state

zp_end:
.assert zp_end <= $0100, error, "zero page overflow"

; ================================================== OAM shadow buffer ($0200) ===
.segment "OAM"
oam_buffer:     .res 256

; =================================================== PPU update queue ($0300) ===
.segment "PPUQUEUE"
ppu_queue:      .res 256

; ====================================================== working memory ($0400) ===
.segment "BSS"

; ---- shared diagnostic screen state ----
hold_timer:     .res 1      ; frames a button has been held (exit gestures)
test_state:     .res 1      ; 0 = idle, 1 = running, 2 = finished
test_index:     .res 1      ; sweep cursor for the banking tests
idle_min:       .res 2      ; smallest idle count seen since the screen opened
chr_mode_sel:   .res 1      ; CHR banking mode selected by the CHR test
mirror_sel:     .res 1      ; mirroring mode selected by the mirroring test
mirror_res:     .res 4      ; four nametable alias check results, 0 = pass

; ---- shared diagnostic result state ----
err_count:      .res 2      ; detected errors (saturating)
iter_count:     .res 2      ; completed iterations (stress test)
pass_count:     .res 2
fail_count:     .res 2

; ---- PRG bank test ----
prg_cursor:     .res 1      ; bank currently under test / displayed
prg_fail_count: .res 1
prg_fail_list:  .res 16     ; first 16 failing bank numbers
prg_obs:        .res 4      ; observed magic/bank bytes for the reported failure

; ---- CHR bank test ----
chr_cursor:     .res 1      ; 1 KiB unit currently under test / displayed
chr_fail_count: .res 1
chr_fail_list:  .res 16     ; first 16 failing unit numbers
chr_readback:   .res 16     ; one tile read back through $2007
chr_expect:     .res 16

; ---- save memory test ----
save_slot:      .res 1
save_status:    .res 1
save_seq:       .res 2
save_work:      .res 32     ; staging copy of a save record
save_scan_hi:   .res 1      ; non-destructive addressability scan cursor
save_confirm:   .res 1      ; destructive-test confirmation state
sm_a_class:     .res 1      ; slot A classification (0 valid, 1 bad checksum,
                            ; 2 no record, 3 incomplete)
sm_b_class:     .res 1      ; slot B classification
sm_wp:          .res 1      ; write-protect check result, 0 = honoured
sm_scan:        .res 1      ; 0 not run, 1 pass, 2 fail
sm_action:      .res 1      ; last action performed, index into a label table
sm_seq_a:       .res 2      ; slot A sequence number
sm_seq_b:       .res 2      ; slot B sequence number
sm_fail_lo:     .res 1      ; low byte of the first failing scan address
sm_fail_hi:     .res 1

; ---- audio test ----
audio_channel:  .res 1
enabled_mask:   .res 1      ; shadow of the $4015 channel-enable mask
audio_playing:  .res 1
audio_timer:    .res 1
audio_step:     .res 1

; ---- graphics / sprite tests ----
anim_phase:     .res 1
sprite_count:   .res 1
spr_x:          .res 1
spr_y:          .res 1

; ---- text formatting scratch ----
text_buf:       .res 36

; ---- stress test ----
stress_phase:   .res 1
stress_bank:    .res 1
stress_chr:     .res 1

bss_end:
.assert bss_end <= $0800, error, "working memory overflow past $07FF"

; ================================ cartridge PRG NVRAM layout ($6000-$7FFF) ===
; Declared as bss in the SRAM memory area: the linker reserves the addresses but
; emits no data, so nothing in the ROM image can overwrite a player's save.
.segment "SRAMDATA"
save_slot_a:    .res 32
save_slot_b:    .res 32
save_scratch:   .res (PRG_RAM_SIZE - 64)
sram_end:
.assert sram_end <= $8000, error, "PRG NVRAM allocation overflow"
