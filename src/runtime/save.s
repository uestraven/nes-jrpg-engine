; -----------------------------------------------------------------------------
; save.s -- preliminary M0 diagnostic save record.
;
; THIS IS NOT THE PRODUCTION SAVE SYSTEM. It exists only to prove that the
; cartridge's 8 KiB battery-backed PRG NVRAM is addressable, writable,
; write-protectable and retentive. The production format (multi-slot, versioned,
; migration-capable) belongs to M3. Limitations are listed in
; docs/architecture/MEMORY_MAP.md.
;
; Record layout (32 bytes, two slots at $6000 and $6020):
;   +$00  4  magic 'N' 'J' 'D' '0'
;   +$04  1  format version
;   +$05  2  sequence number, little endian
;   +$07  1  payload length
;   +$08 16  payload: payload[i] = (seq_lo + i*17) EOR $A5
;   +$18  2  checksum: 16-bit sum of bytes $00..$17, little endian
;   +$1A  1  validity marker ($5A), written LAST
;   +$1B  5  reserved, written as $00
;
; Write ordering: the validity marker of the target slot is cleared first, the
; body and checksum are written next, and the marker is written last. A power
; loss at any point therefore leaves the target slot detectably invalid while
; the other slot remains intact. This is a single-fault-tolerant scheme, not a
; journalling one; it cannot survive a write that physically corrupts a byte it
; was not writing.
; -----------------------------------------------------------------------------

.include "engine.inc"

.segment "CODE"

; -----------------------------------------------------------------------------
; save_slot_ptr -- A = slot (0 or 1); sets ptr to that slot's base address.
; -----------------------------------------------------------------------------
.proc save_slot_ptr
        cmp #0
        bne slot_b
        lda #<save_slot_a
        sta ptr
        lda #>save_slot_a
        sta ptr+1
        rts
slot_b:
        lda #<save_slot_b
        sta ptr
        lda #>save_slot_b
        sta ptr+1
        rts
.endproc

; -----------------------------------------------------------------------------
; save_build_record -- fill save_work from save_seq.
; -----------------------------------------------------------------------------
.proc save_build_record
        lda #SAVE_MAGIC0
        sta save_work + SAVE_OFF_MAGIC + 0
        lda #SAVE_MAGIC1
        sta save_work + SAVE_OFF_MAGIC + 1
        lda #SAVE_MAGIC2
        sta save_work + SAVE_OFF_MAGIC + 2
        lda #SAVE_MAGIC3
        sta save_work + SAVE_OFF_MAGIC + 3
        lda #SAVE_VERSION
        sta save_work + SAVE_OFF_VERSION
        lda save_seq
        sta save_work + SAVE_OFF_SEQ
        lda save_seq+1
        sta save_work + SAVE_OFF_SEQ + 1
        lda #SAVE_PAYLOAD_LEN
        sta save_work + SAVE_OFF_LEN

        ; payload[i] = (seq_lo + i*17) EOR $A5
        lda save_seq
        ldx #0
payload:
        pha
        eor #$A5
        sta save_work + SAVE_OFF_PAYLOAD, x
        pla
        clc
        adc #17
        inx
        cpx #SAVE_PAYLOAD_LEN
        bne payload

        ; reserved bytes
        lda #0
        ldx #(SAVE_OFF_VALID + 1)
reserved:
        sta save_work, x
        inx
        cpx #SAVE_RECORD_SIZE
        bne reserved

        jsr save_checksum
        lda tmp4
        sta save_work + SAVE_OFF_CKSUM
        lda tmp5
        sta save_work + SAVE_OFF_CKSUM + 1
        lda #SAVE_VALID_MARK
        sta save_work + SAVE_OFF_VALID
        rts
.endproc

; -----------------------------------------------------------------------------
; save_checksum -- 16-bit sum of save_work bytes $00..$17 into tmp4/tmp5.
; -----------------------------------------------------------------------------
.proc save_checksum
        lda #0
        sta tmp4
        sta tmp5
        ldx #0
loop:
        lda tmp4
        clc
        adc save_work, x
        sta tmp4
        bcc :+
        inc tmp5
:       inx
        cpx #SAVE_OFF_CKSUM
        bne loop
        rts
.endproc

; -----------------------------------------------------------------------------
; save_store -- A = slot. Writes save_work to NVRAM in the safe order.
;               PRG NVRAM is left write-protected on return.
; -----------------------------------------------------------------------------
.proc save_store
        pha
        jsr mmc3_prg_ram_on
        pla
        jsr save_slot_ptr

        ldy #SAVE_OFF_VALID         ; 1. invalidate the target slot
        lda #0
        sta (ptr), y

        ldy #0                      ; 2. body and checksum
body:
        lda save_work, y
        sta (ptr), y
        iny
        cpy #SAVE_OFF_VALID
        bne body

        ldy #(SAVE_OFF_VALID + 1)   ; 3. reserved bytes after the marker
tail:
        lda save_work, y
        sta (ptr), y
        iny
        cpy #SAVE_RECORD_SIZE
        bne tail

        ldy #SAVE_OFF_VALID         ; 4. validity marker last
        lda #SAVE_VALID_MARK
        sta (ptr), y

        jmp mmc3_prg_ram_readonly   ; 5. re-protect
.endproc

; -----------------------------------------------------------------------------
; save_load -- A = slot. Copies the slot into save_work and validates it.
;              Returns the status bits in A (see SAVESTAT_* in engine.inc).
; -----------------------------------------------------------------------------
.proc save_load
        jsr save_slot_ptr
        ldy #0
copy:
        lda (ptr), y
        sta save_work, y
        iny
        cpy #SAVE_RECORD_SIZE
        bne copy
        jmp save_verify
.endproc

; -----------------------------------------------------------------------------
; save_verify -- validate save_work. Returns status bits in A.
; -----------------------------------------------------------------------------
.proc save_verify
        lda #0
        sta tmp6

        lda save_work + SAVE_OFF_MAGIC + 0
        cmp #SAVE_MAGIC0
        bne bad_magic
        lda save_work + SAVE_OFF_MAGIC + 1
        cmp #SAVE_MAGIC1
        bne bad_magic
        lda save_work + SAVE_OFF_MAGIC + 2
        cmp #SAVE_MAGIC2
        bne bad_magic
        lda save_work + SAVE_OFF_MAGIC + 3
        cmp #SAVE_MAGIC3
        beq magic_ok
bad_magic:
        lda #SAVESTAT_MAGIC_BAD
        sta tmp6
        jmp finish

magic_ok:
        jsr save_checksum
        lda tmp4
        cmp save_work + SAVE_OFF_CKSUM
        bne bad_cksum
        lda tmp5
        cmp save_work + SAVE_OFF_CKSUM + 1
        beq cksum_ok
bad_cksum:
        lda tmp6
        ora #SAVESTAT_CKSUM_BAD
        sta tmp6
        jmp finish

cksum_ok:
        lda save_work + SAVE_OFF_VALID
        cmp #SAVE_VALID_MARK
        bne finish
        lda tmp6
        ora #SAVESTAT_A_VALID       ; caller maps this onto the slot it asked for
        sta tmp6

finish:
        lda tmp6
        rts
.endproc
