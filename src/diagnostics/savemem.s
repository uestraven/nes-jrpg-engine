; -----------------------------------------------------------------------------
; savemem.s -- battery-backed PRG NVRAM diagnostic.
;
; Nothing here runs automatically except reading and classifying the two
; diagnostic records and the write-protect check, neither of which modifies
; stored data. Reset and power-on never touch $6000-$7FFF at all (see
; src/boot/reset.s), so a valid record survives both.
;
; Operator actions:
;   A             write the next record (sequence number + 1) into the older slot
;   SELECT        safe bit scan of $6040-$7FFF: each byte is read, written with
;                 two complementary patterns, verified and restored. This finds
;                 stuck bits and unwritable bytes. It CANNOT find address
;                 aliasing, because each byte is restored before the next is
;                 touched -- an aliased pair would still read back correctly.
;   START         deliberately corrupt slot B's payload, to demonstrate that the
;                 checksum detects it
;   SELECT+START  open the destructive full-address test, which requires an
;                 explicit confirmation. That test fills all 8 KiB with
;                 address-derived values and reads the whole region back, which
;                 does detect aliasing, and destroys both records.
;
; Limitations of this preliminary format (the production save system is M3 work):
;   * One 32-byte record per slot, two slots, no wear levelling and no
;     journalling. The validity marker is written last, so an interrupted write
;     leaves that slot detectably invalid and the other slot intact, but a write
;     that physically corrupts an untouched byte is not survivable.
;   * The checksum is a 16-bit sum: it detects the corruption this diagnostic
;     injects and ordinary bit rot, but it is not a cryptographic integrity check.
;   * Actual battery retention across a real power cycle cannot be established in
;     an emulator. It requires the physical procedure in
;     docs/hardware/PHYSICAL_VALIDATION.md.
; -----------------------------------------------------------------------------

.include "diag.inc"

C_VAL    = COL_LEFT + 9
R_SLOTA  = ROW_BODY
R_SLOTB  = ROW_BODY + 1
R_WP     = ROW_BODY + 3
R_SCAN   = ROW_BODY + 4
R_ACTION = ROW_BODY + 5
R_HELP   = ROW_BODY + 7

CLASS_VALID      = 0
CLASS_BAD_CKSUM  = 1
CLASS_NO_RECORD  = 2
CLASS_INCOMPLETE = 3

ACT_NONE    = 0
ACT_WRITE   = 1
ACT_SCAN    = 2
ACT_CORRUPT = 3
ACT_ERASE   = 4

PAGE_MAIN    = 0
PAGE_CONFIRM = 1

.segment "DIAG"

.proc savemem_enter
        jsr diag_screen_begin
        lda #PAGE_MAIN
        sta sub_page
        lda #ACT_NONE
        sta sm_action
        lda #0
        sta sm_scan
        sta save_slot
        jsr wp_test
        jsr refresh_slots
        jsr draw_main
        jmp diag_screen_end
.endproc

; -----------------------------------------------------------------------------
; refresh_slots -- read and classify both slots. Read-only.
; -----------------------------------------------------------------------------
.proc refresh_slots
        lda #0
        jsr save_load
        jsr classify
        sta sm_a_class
        lda save_work + SAVE_OFF_SEQ
        sta sm_seq_a
        lda save_work + SAVE_OFF_SEQ + 1
        sta sm_seq_a + 1

        lda #1
        jsr save_load
        jsr classify
        sta sm_b_class
        lda save_work + SAVE_OFF_SEQ
        sta sm_seq_b
        lda save_work + SAVE_OFF_SEQ + 1
        sta sm_seq_b + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; classify -- A = status bits from save_verify; returns a CLASS_* value in A.
; -----------------------------------------------------------------------------
.proc classify
        sta tmp6
        and #SAVESTAT_MAGIC_BAD
        beq :+
        lda #CLASS_NO_RECORD
        rts
:       lda tmp6
        and #SAVESTAT_CKSUM_BAD
        beq :+
        lda #CLASS_BAD_CKSUM
        rts
:       lda tmp6
        and #SAVESTAT_VALID
        beq :+
        lda #CLASS_VALID
        rts
:       lda #CLASS_INCOMPLETE
        rts
.endproc

; -----------------------------------------------------------------------------
; wp_test -- check whether the mapper honours the $A001 write-protect bit.
;
; Informational: the MMC3's PRG-RAM protect bits are not implemented identically
; on every board revision, and several emulators ignore them outright. A FAIL
; here means writes were NOT blocked; it does not by itself mean the cartridge
; is defective. Recorded as such in docs/milestones/M0A_REPORT.md.
; -----------------------------------------------------------------------------
.proc wp_test
        jsr mmc3_prg_ram_on
        lda save_scratch
        sta tmp5                    ; remember the operator's byte
        lda #$3C
        sta save_scratch
        jsr mmc3_prg_ram_readonly
        lda #$C3
        sta save_scratch            ; must be rejected by the mapper
        lda save_scratch
        cmp #$3C
        beq honoured
        lda #1
        sta sm_wp
        jmp restore
honoured:
        lda #0
        sta sm_wp
restore:
        ; Put the byte back whether or not protection worked, so this check
        ; leaves save memory exactly as it found it.
        jsr mmc3_prg_ram_on
        lda tmp5
        sta save_scratch
        jmp mmc3_prg_ram_readonly
.endproc

; -----------------------------------------------------------------------------
; write_record -- build and store the next record in the older slot.
; -----------------------------------------------------------------------------
.proc write_record
        ; next sequence number = highest valid sequence seen + 1
        lda #0
        sta save_seq
        sta save_seq+1
        lda sm_a_class
        bne try_b
        lda sm_seq_a
        sta save_seq
        lda sm_seq_a + 1
        sta save_seq + 1
try_b:
        lda sm_b_class
        bne have_seq
        lda sm_seq_b + 1
        cmp save_seq + 1
        bcc have_seq
        bne take_b
        lda sm_seq_b
        cmp save_seq
        bcc have_seq
take_b:
        lda sm_seq_b
        sta save_seq
        lda sm_seq_b + 1
        sta save_seq + 1
have_seq:
        inc save_seq
        bne :+
        inc save_seq + 1
:       jsr save_build_record

        ; Choose the slot holding nothing worth keeping -- slot A first -- and
        ; if both hold valid records, overwrite the older of the two.
        lda sm_a_class
        bne use_a
        lda sm_b_class
        bne use_b
        lda sm_seq_a + 1
        cmp sm_seq_b + 1
        bcc use_a
        bne use_b
        lda sm_seq_a
        cmp sm_seq_b
        bcc use_a
use_b:
        lda #1
        jmp store
use_a:
        lda #0
store:
        jsr save_store
        lda #ACT_WRITE
        sta sm_action
        jmp refresh_slots
.endproc

; -----------------------------------------------------------------------------
; safe_scan -- forced-blank bit scan of $6040-$7FFF, restoring every byte.
; -----------------------------------------------------------------------------
.proc safe_scan
        jsr ppu_render_off
        jsr mmc3_prg_ram_on
        lda #0
        sta sm_fail_lo
        sta sm_fail_hi
        lda #<save_scratch
        sta ptr
        lda #>save_scratch
        sta ptr+1
        ldy #0
        lda #1
        sta sm_scan                 ; assume pass until a byte fails

byte_loop:
        lda (ptr), y
        sta tmp6                    ; original value
        lda #$5A
        sta (ptr), y
        lda (ptr), y
        cmp #$5A
        bne bad
        lda #$A5
        sta (ptr), y
        lda (ptr), y
        cmp #$A5
        bne bad
        lda tmp6
        sta (ptr), y                ; restore
        jmp next
bad:
        lda tmp6
        sta (ptr), y                ; restore even on failure
        lda #2
        sta sm_scan
        lda sm_fail_lo
        ora sm_fail_hi
        bne next                    ; keep the first failing address only
        lda ptr
        sta sm_fail_lo
        lda ptr+1
        sta sm_fail_hi
next:
        inc ptr
        bne byte_loop
        inc ptr+1
        lda ptr+1
        cmp #$80                    ; stop after $7FFF
        bne byte_loop

        jsr mmc3_prg_ram_readonly
        lda #ACT_SCAN
        sta sm_action
        jsr refresh_slots
        jsr draw_main
        jmp diag_screen_end
.endproc

; -----------------------------------------------------------------------------
; corrupt_slot_b -- flip one payload byte so the checksum no longer matches.
; -----------------------------------------------------------------------------
.proc corrupt_slot_b
        jsr mmc3_prg_ram_on
        lda save_slot_b + SAVE_OFF_PAYLOAD
        eor #$FF
        sta save_slot_b + SAVE_OFF_PAYLOAD
        jsr mmc3_prg_ram_readonly
        lda #ACT_CORRUPT
        sta sm_action
        jmp refresh_slots
.endproc

; -----------------------------------------------------------------------------
; destructive_test -- fill all 8 KiB with address-derived values, read the whole
;                     region back, then zero it. Detects address aliasing, and
;                     destroys both diagnostic records.
;
; Only reachable after an explicit on-screen confirmation.
; -----------------------------------------------------------------------------
.proc destructive_test
        jsr ppu_render_off
        jsr mmc3_prg_ram_on
        lda #0
        sta sm_fail_lo
        sta sm_fail_hi
        lda #1
        sta sm_scan

        ; pass 1: write value = low EOR high EOR $A5 for every address
        lda #$00
        sta ptr
        lda #$60
        sta ptr+1
        ldy #0
fill:
        lda ptr
        eor ptr+1
        eor #$A5
        sta (ptr), y
        inc ptr
        bne fill
        inc ptr+1
        lda ptr+1
        cmp #$80
        bne fill

        ; pass 2: read the whole region back
        lda #$00
        sta ptr
        lda #$60
        sta ptr+1
check:
        lda ptr
        eor ptr+1
        eor #$A5
        sta tmp6
        lda (ptr), y
        cmp tmp6
        beq advance
        lda #2
        sta sm_scan
        lda sm_fail_lo
        ora sm_fail_hi
        bne advance
        lda ptr
        sta sm_fail_lo
        lda ptr+1
        sta sm_fail_hi
advance:
        inc ptr
        bne check
        inc ptr+1
        lda ptr+1
        cmp #$80
        bne check

        ; leave the region zeroed: no stale record can be mistaken for valid
        lda #$00
        sta ptr
        lda #$60
        sta ptr+1
zero:
        lda #0                      ; must be reloaded: the page check below
        sta (ptr), y                ; uses A
        inc ptr
        bne zero
        inc ptr+1
        lda ptr+1
        cmp #$80
        bne zero

        jsr mmc3_prg_ram_readonly
        lda #ACT_ERASE
        sta sm_action
        lda #PAGE_MAIN
        sta sub_page
        jsr refresh_slots
        jsr diag_screen_begin
        jsr draw_main
        jmp diag_screen_end
.endproc

; =============================================================== drawing ===

.proc draw_main
        lda #<str_save_sub
        sta ptr
        lda #>str_save_sub
        sta ptr+1
        jsr diag_header

        ldy #0
labels:
        sty cnt0
        lda lbl_lo, y
        sta ptr
        lda lbl_hi, y
        sta ptr+1
        ldx lbl_row, y
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #5
        bne labels

        ldy #0
help:
        sty cnt0
        lda help_lo, y
        sta ptr
        lda help_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #R_HELP
        tax
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #5
        bne help

        jsr diag_footer
        jmp draw_values
.endproc

.proc draw_values
        ldx sm_a_class
        lda class_lo, x
        sta ptr
        lda class_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_SLOTA
        jsr text_at
        lda sm_seq_a
        sta tmp4
        lda sm_seq_a + 1
        sta tmp5
        lda #(C_VAL + 11)
        ldx #R_SLOTA
        jsr text_cursor_set
        jsr text_dec16

        ldx sm_b_class
        lda class_lo, x
        sta ptr
        lda class_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_SLOTB
        jsr text_at
        lda sm_seq_b
        sta tmp4
        lda sm_seq_b + 1
        sta tmp5
        lda #(C_VAL + 11)
        ldx #R_SLOTB
        jsr text_cursor_set
        jsr text_dec16

        lda #C_VAL
        ldx #R_WP
        jsr text_cursor_set
        lda sm_wp
        jsr diag_print_pass_fail

        ldx sm_scan
        lda scan_lo, x
        sta ptr
        lda scan_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_SCAN
        jsr text_at

        ldx sm_action
        lda act_lo, x
        sta ptr
        lda act_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_ACTION
        jmp text_at
.endproc

.proc draw_confirm
        lda #<str_save_sub
        sta ptr
        lda #>str_save_sub
        sta ptr+1
        jsr diag_header
        ldy #0
lines:
        sty cnt0
        lda warn_lo, y
        sta ptr
        lda warn_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #ROW_BODY
        tax
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #7
        bne lines
        rts
.endproc

; =============================================================== dispatch ===

.proc savemem_update
        lda sub_page
        bne confirm_page

        ; SELECT + START together opens the destructive test confirmation
        lda pad1
        and #(PAD_SELECT | PAD_START)
        cmp #(PAD_SELECT | PAD_START)
        bne single_actions
        lda #PAGE_CONFIRM
        sta sub_page
        jsr diag_screen_begin
        jsr draw_confirm
        jsr diag_screen_end
        rts

single_actions:
        lda pad1_new
        and #PAD_A
        beq try_scan
        jsr write_record
        jmp done
try_scan:
        lda pad1_new
        and #PAD_SELECT
        beq try_corrupt
        jsr safe_scan
        rts
try_corrupt:
        lda pad1_new
        and #PAD_START
        beq done
        jsr corrupt_slot_b
done:
        jsr draw_values
        jmp diag_back_check

confirm_page:
        lda pad1_new
        and #PAD_A
        beq confirm_cancel
        jmp destructive_test
confirm_cancel:
        lda pad1_new
        and #PAD_B
        beq :+
        lda #PAGE_MAIN
        sta sub_page
        jsr diag_screen_begin
        jsr draw_main
        jsr diag_screen_end
:       rts
.endproc

.segment "DIAGRO"

str_save_sub:   .asciiz "SAVE MEMORY TEST"

lbl_lo:  .byte <sl0, <sl1, <sl2, <sl3, <sl4
lbl_hi:  .byte >sl0, >sl1, >sl2, >sl3, >sl4
lbl_row: .byte R_SLOTA, R_SLOTB, R_WP, R_SCAN, R_ACTION
sl0: .asciiz "SLOT A:"
sl1: .asciiz "SLOT B:"
sl2: .asciiz "WP INFO:"
sl3: .asciiz "BITSCAN:"
sl4: .asciiz "ACTION :"

class_lo: .byte <cls0, <cls1, <cls2, <cls3
class_hi: .byte >cls0, >cls1, >cls2, >cls3
cls0: .asciiz "VALID     "
cls1: .asciiz "BAD CKSUM "
cls2: .asciiz "NO RECORD "
cls3: .asciiz "INCOMPLETE"

scan_lo: .byte <scn0, <scn1, <scn2
scan_hi: .byte >scn0, >scn1, >scn2
scn0: .asciiz "NOT RUN   "
scn1: .asciiz "PASS      "
scn2: .asciiz "FAIL      "

act_lo: .byte <act0, <act1, <act2, <act3, <act4
act_hi: .byte >act0, >act1, >act2, >act3, >act4
act0: .asciiz "NONE      "
act1: .asciiz "WROTE REC "
act2: .asciiz "BIT SCAN  "
act3: .asciiz "CORRUPTED "
act4: .asciiz "ERASED ALL"

help_lo: .byte <hp0, <hp1, <hp2, <hp3, <hp4
help_hi: .byte >hp0, >hp1, >hp2, >hp3, >hp4
hp0: .asciiz "A: WRITE NEXT RECORD"
hp1: .asciiz "SELECT: SAFE BIT SCAN"
hp2: .asciiz "START: CORRUPT SLOT B"
hp3: .asciiz "SELECT+START: ERASE TEST"
hp4: .asciiz "BIT SCAN CANNOT SEE ALIASING"

warn_lo: .byte <wn0, <wn1, <wn2, <wn3, <wn4, <wn5, <wn6
warn_hi: .byte >wn0, >wn1, >wn2, >wn3, >wn4, >wn5, >wn6
wn0: .asciiz "DESTRUCTIVE TEST"
wn1: .asciiz ""
wn2: .asciiz "ERASES ALL 8KB OF SAVE"
wn3: .asciiz "MEMORY, BOTH RECORDS."
wn4: .asciiz ""
wn5: .asciiz "A: CONFIRM AND ERASE"
wn6: .asciiz "B: CANCEL"
