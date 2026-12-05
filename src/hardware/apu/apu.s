; -----------------------------------------------------------------------------
; apu.s -- native APU initialisation and the M0 audio diagnostic tone driver.
;
; References: https://www.nesdev.org/wiki/APU, https://www.nesdev.org/wiki/APU_DMC
; and https://www.nesdev.org/wiki/APU_basics (verified 2026-12-05).
;
; This is deliberately NOT a music engine: it is a four-step tone sequencer whose
; only job is to prove each of the five native channels is reachable and audible.
; The production sound engine belongs to a later milestone.
;
; All tones and the DMC sample are original to this project.
;
; apu_tick runs in NMI context and uses nmi_tmp0 only.
; -----------------------------------------------------------------------------

.include "engine.inc"

AUDIO_STEP_FRAMES = 24          ; ~0.4 s per note at 60 Hz
AUDIO_STEPS       = 4

CH_PULSE1 = 0
CH_PULSE2 = 1
CH_TRI    = 2
CH_NOISE  = 3
CH_DMC    = 4
CH_ALL    = 5
CH_COUNT  = 6

.segment "CODE"

; -----------------------------------------------------------------------------
; apu_init -- put every channel into a known, silent state.
;
; $4017 = $40 selects the 4-step frame sequencer with the frame IRQ inhibited;
; $4010 = 0 disables the DMC IRQ. Both are required by the M0 hardware contract
; (no interrupt source other than the PPU NMI may be active).
; -----------------------------------------------------------------------------
.proc apu_init
        lda #0
        sta enabled_mask
        sta APU_STATUS              ; all channels disabled
        lda #$40
        sta APU_FRAMECTR            ; 4-step sequencer, frame IRQ inhibited
        lda #0
        sta APU_DMC_FREQ            ; DMC IRQ disabled, rate 0, no loop
        sta APU_DMC_RAW
        sta APU_DMC_START
        sta APU_DMC_LEN

        lda #$30                    ; constant volume 0: silent but defined
        sta APU_PULSE1_CTRL
        sta APU_PULSE2_CTRL
        sta APU_NOISE_CTRL
        lda #$08                    ; sweep disabled (period 0, shift 0)
        sta APU_PULSE1_SWEEP
        sta APU_PULSE2_SWEEP
        lda #0
        sta APU_TRI_CTRL
        sta APU_PULSE1_LO
        sta APU_PULSE1_HI
        sta APU_PULSE2_LO
        sta APU_PULSE2_HI
        sta APU_TRI_LO
        sta APU_TRI_HI
        sta APU_NOISE_PERIOD
        sta APU_NOISE_LEN

        sta audio_playing
        sta audio_step
        sta audio_timer
        sta audio_channel
        rts
.endproc

; -----------------------------------------------------------------------------
; apu_silence -- stop all sound immediately.
; -----------------------------------------------------------------------------
.proc apu_silence
        lda #0
        sta enabled_mask
        sta APU_STATUS
        sta APU_DMC_RAW
        sta audio_playing
        lda #$30
        sta APU_PULSE1_CTRL
        sta APU_PULSE2_CTRL
        sta APU_NOISE_CTRL
        lda #0
        sta APU_TRI_CTRL
        rts
.endproc

; -----------------------------------------------------------------------------
; apu_channel_test -- A = channel id (CH_PULSE1..CH_ALL). Starts the sequence.
; -----------------------------------------------------------------------------
.proc apu_channel_test
        sta audio_channel
        lda #0
        sta audio_step
        lda #1
        sta audio_playing
        lda #1
        sta audio_timer             ; fire on the next tick
        rts
.endproc

; -----------------------------------------------------------------------------
; apu_tick -- advance the tone sequencer. Called once per NMI.
; -----------------------------------------------------------------------------
.proc apu_tick
        lda audio_playing
        bne :+
        rts
:       dec audio_timer
        beq advance
        rts

advance:
        lda audio_step
        cmp #AUDIO_STEPS
        bcc play
        ; sequence finished
        jmp apu_silence

play:
        sta nmi_tmp0                ; current step index
        inc audio_step
        lda #AUDIO_STEP_FRAMES
        sta audio_timer

        lda audio_channel
        cmp #CH_PULSE1
        bne :+
        jmp do_pulse1
:       cmp #CH_PULSE2
        bne :+
        jmp do_pulse2
:       cmp #CH_TRI
        bne :+
        jmp do_tri
:       cmp #CH_NOISE
        bne :+
        jmp do_noise
:       cmp #CH_DMC
        bne :+
        jmp do_dmc
:       ; CH_ALL: every channel at once
        jsr do_pulse1
        jsr do_pulse2
        jsr do_tri
        jsr do_noise
        jmp do_dmc
.endproc

; ---- individual channel note setters; nmi_tmp0 = step index -----------------

.proc do_pulse1
        lda #APU_EN_PULSE1          ; $4015 reads status, so the enable mask is
        ora enabled_mask            ; tracked in RAM and always written in full
        sta enabled_mask
        sta APU_STATUS
        lda #$BF                    ; duty 50%, length halt, constant volume 15
        sta APU_PULSE1_CTRL
        lda #$08
        sta APU_PULSE1_SWEEP
        ldx nmi_tmp0
        lda pulse_lo, x
        sta APU_PULSE1_LO
        lda pulse_hi, x
        sta APU_PULSE1_HI
        rts
.endproc

.proc do_pulse2
        lda #APU_EN_PULSE2
        ora enabled_mask
        sta enabled_mask
        sta APU_STATUS
        lda #$7F                    ; duty 25%, length halt, constant volume 15
        sta APU_PULSE2_CTRL
        lda #$08
        sta APU_PULSE2_SWEEP
        ldx nmi_tmp0
        lda pulse2_lo, x
        sta APU_PULSE2_LO
        lda pulse2_hi, x
        sta APU_PULSE2_HI
        rts
.endproc

.proc do_tri
        lda #APU_EN_TRI
        ora enabled_mask
        sta enabled_mask
        sta APU_STATUS
        lda #$FF                    ; linear counter: control set, reload 127
        sta APU_TRI_CTRL
        ldx nmi_tmp0
        lda tri_lo, x
        sta APU_TRI_LO
        lda tri_hi, x
        sta APU_TRI_HI
        rts
.endproc

.proc do_noise
        lda #APU_EN_NOISE
        ora enabled_mask
        sta enabled_mask
        sta APU_STATUS
        lda #$3F                    ; length halt, constant volume 15
        sta APU_NOISE_CTRL
        ldx nmi_tmp0
        lda noise_period, x
        sta APU_NOISE_PERIOD
        lda #$08
        sta APU_NOISE_LEN
        rts
.endproc

; -----------------------------------------------------------------------------
; do_dmc -- play the original 65-byte diagnostic sample.
;
; $4012 holds the sample address in 64-byte units above $C000, so the sample must
; live in one of the two fixed banks and be 64-byte aligned. $4013 holds
; (length - 1) / 16, i.e. 4 selects 65 bytes.
; -----------------------------------------------------------------------------
.proc do_dmc
        lda #APU_EN_DMC
        ora enabled_mask
        sta enabled_mask
        and #<(~APU_EN_DMC)
        sta APU_STATUS              ; stop any sample still playing
        ldx nmi_tmp0
        lda dmc_rate, x
        sta APU_DMC_FREQ            ; rate index; IRQ and loop bits clear
        lda #$40
        sta APU_DMC_RAW             ; centre the 7-bit delta counter
        lda #DMC_SAMPLE_REG
        sta APU_DMC_START
        lda #4
        sta APU_DMC_LEN             ; 4 * 16 + 1 = 65 bytes
        lda enabled_mask
        sta APU_STATUS              ; restart the sample fetch
        rts
.endproc

.segment "RODATA"

; ---- original diagnostic tones -------------------------------------------
; Pulse timer period p for frequency f: p = 1789773 / (16 * f) - 1 (NTSC).
; Sequence: C4, E4, G4, C5.
pulse_lo:
        .byte <427, <338, <284, <213
pulse_hi:
        .byte >427 | $08, >338 | $08, >284 | $08, >213 | $08
; Pulse 2 plays the same sequence a fifth below, to be audibly distinguishable.
pulse2_lo:
        .byte <639, <508, <427, <320
pulse2_hi:
        .byte >639 | $08, >508 | $08, >427 | $08, >320 | $08
; Triangle timer period p for frequency f: p = 1789773 / (32 * f) - 1.
tri_lo:
        .byte <213, <168, <142, <106
tri_hi:
        .byte >213 | $08, >168 | $08, >142 | $08, >106 | $08
; Noise period indices: four distinct noise pitches.
noise_period:
        .byte $00, $04, $08, $0C
; DMC rate indices: four distinct playback rates, IRQ and loop bits clear.
dmc_rate:
        .byte $0F, $0B, $07, $03

; ---- original DMC sample --------------------------------------------------
; 1-bit delta PCM. A full ramp up, a full ramp down, then an alternating-bit
; buzz tail: audibly a short percussive click followed by a tone. Original
; content, authored for this diagnostic.
;
; Linked into its own memory area at the fixed address DMC_SAMPLE_ADDR so that
; the $4012 register value is a build-time constant rather than a link-time
; expression. See config/linker and docs/architecture/MEMORY_MAP.md.
.segment "DMCSAMPLE"
dmc_sample:
        .byte $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF
        .byte $00, $00, $00, $00, $00, $00, $00, $00
        .byte $AA, $AA, $AA, $AA, $AA, $AA, $AA, $AA
        .byte $CC, $CC, $CC, $CC, $CC, $CC, $CC, $CC
        .byte $F0, $F0, $F0, $F0, $F0, $F0, $F0, $F0
        .byte $AA, $55, $AA, $55, $AA, $55, $AA, $55
        .byte $FF, $00, $FF, $00, $FF, $00, $FF, $00
        .byte $92, $49, $24, $92, $49, $24, $92, $49
        .byte $00
dmc_sample_end:
.assert (dmc_sample_end - dmc_sample) = 65, error, "DMC sample must be 65 bytes"
