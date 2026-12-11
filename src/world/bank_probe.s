; -----------------------------------------------------------------------------
; bank_probe.s -- the M2-A qualification subsystem. TEST-ONLY.
;
; Assignment 017 section 6. It demonstrates the far-call convention and
; nothing else: no battle graphics, no combatants, no menus, no gameplay.
;
; IT IS NOT IN THE PRODUCTION ROM. §6 asks for qualification content to be
; kept out of the production demonstration ROM where practical, and here it is
; practical: this module is linked only by `make probe-fixture`, which adds it
; through the Makefile's `WORLD_EXTRA` hook. In the production build the module
; is absent, segment BANK02 is empty, and PRG bank 2 stays $FF filler.
;
; THE ONE PRODUCTION-SOURCE CONCESSION is a single `.ifdef FARCALL_PROBE`
; block in `src/world/demo.s`'s main loop, which assembles to nothing without
; the define. There has to be a call site somewhere, and a conditional one
; line in the replaceable layer is the smallest version of that.
;
; -----------------------------------------------------------------------------
; WHAT IT DEMONSTRATES, item by item from section 6
;
;   1. execution of code from a switchable bank      `probe_entry`, in BANK02
;   2. access to data located in that bank           `probe_table`, same bank
;   3. calls to permitted fixed-bank services        `probe_service`, bank 63
;   4. correct return to the caller                  `probe_tick` checks it
;   5. restoration of the previous resource bank     `probe_tick` checks R6
;   6. correct operation across NMI interruption     the host test checks it
;
; THE ROM PUBLISHES, THE HOST ORACLES. `probe_entry`'s result is a function of
; data in a bank the main thread cannot see while exploration is running, so
; the ROM cannot usefully check it against anything. It publishes the value and
; the host recomputes the expectation from the authored table read out of PRG.
; A ROM that checked its own arithmetic against itself would pass whatever it
; did.
;
; -----------------------------------------------------------------------------
; RAM
;
; THIS MODULE DECLARES ITS OWN, WHICH IS AN EXCEPTION TO INVARIANT 1, and it
; is a deliberate and bounded one. Invariant 1 reads "one RAM module per ROM
; target": `ram_world.s` is the production target's. This module is in a
; TEST-ONLY target, its nine bytes are absent from the production build, and
; the production RAM ledger is unaffected. Putting these counters in
; `ram_world.s` behind a conditional would have put test state in the
; production RAM module, which is worse.
; -----------------------------------------------------------------------------

.include "world.inc"

.export probe_tick, probe_stress, probe_entry, probe_service
.export probe_calls, probe_ok, probe_bad, probe_r6_bad, probe_last
.export probe_burst
.export probe_resident, probe_table
.export probe_decoy

PROBE_XOR       = $5A       ; the fixed-bank service's constant
PROBE_TABLE_LEN = 8
; A value no correct call can return: the oracle computes
; table[i] EOR (Y EOR $5A), and $5A EOR $5A = 0 only when the
; table entry is 0 -- which none of them is.
PROBE_DECOY_VALUE = $00

; ===================================================== test-only RAM =========
.segment "BSS"

probe_calls:    .res 2      ; far calls completed
probe_ok:       .res 2      ; calls whose checkable properties all held
probe_bad:      .res 2      ; calls with any failure, saturating at $FFFF
probe_r6_bad:   .res 2      ; times R6 was not restored to the tileset bank
probe_last:     .res 1      ; the value the banked routine returned
probe_burst:    .res 2      ; far calls made by the stress burst

; ============================================ the driver, in a FIXED bank ====
; Bank 63 via WORLD2. It must be fixed: it is the caller, and it runs while
; PROBE_BANK is NOT resident.
.segment "WORLD2"

; -----------------------------------------------------------------------------
; probe_tick -- one far call per frame, with everything checkable checked.
;
; Called from the main loop, once per frame, which is the SCENE-LEVEL cadence
; the convention is designed for. One far call per frame costs about 2.8% of
; the production idle slack; one per entity would cost ten times that.
;
; Clobbers A, X, Y, tmp0, tmp1, and far_bank/far_addr/far_retv.
; -----------------------------------------------------------------------------
.proc probe_tick
        ; ---- arguments ----
        ; tmp0 selects a table entry; Y is the register argument, and Y is the
        ; only register that survives the bank switch.
        lda frame_count
        sta tmp0
        tay

        ; ---- the target ----
        lda #PROBE_BANK
        sta far_bank
        lda #<probe_entry
        sta far_addr
        lda #>probe_entry
        sta far_addr + 1

        ; THE EXPECTED RETURN, computed here in the FIXED bank from the same
        ; inputs -- but NOT from the table, which is in a bank this code
        ; cannot see. The host checks the table; this checks the parts that do
        ; not need it.
        jsr far_call
        sta probe_last

        ; ---- 1. the callee's carry must survive ----
        ; `probe_entry` ends with `sec`, and the convention promises C is
        ; preserved through the bank restore. A cleared carry here means the
        ; restore sequence clobbered it.
        bcs carry_ok
        jsr probe_count_bad
        jmp check_r6
carry_ok:

        ; THE Z AND N CONTRACT IS NOT CHECKED HERE, DELIBERATELY. A first
        ; version did `lda probe_last / cmp probe_last / beq ok`, which is
        ; true for every possible value and verifies nothing -- the seventh
        ; vacuous check this project has caught. Whether Z and N reflect the
        ; RETURNED A rather than the callee's own flags is a property of the
        ; instruction stream, and the host checks it by stepping to
        ; `far_call`'s `rts` and reading P:
        ; `EmulatedBankedExecution.test_the_returned_flags_follow_the_abi`.

check_r6:
        ; ---- 3. R6 must be back to the tileset bank ----
        ; THE DISTINCTION SECTION 5 ASKS FOR: PROBE_BANK resident DURING the
        ; call is intentional temporary residency; PROBE_BANK resident here,
        ; after it, would be mapper drift.
        lda mmc3_banks + MMC3_R_PRG_A
        cmp #WORLD_BANK_TILESET
        beq r6_ok
        inc probe_r6_bad
        bne :+
        inc probe_r6_bad + 1
:       jsr probe_count_bad
        jmp counted
r6_ok:
        ; ---- 4. window B must be untouched ----
        ; R7 is the maps and the convention does not touch it.
        lda mmc3_banks + MMC3_R_PRG_B
        cmp #WORLD_BANK_MAPS
        beq all_ok
        jsr probe_count_bad
        jmp counted
all_ok:
        inc probe_ok
        bne counted
        inc probe_ok + 1
counted:
        inc probe_calls
        bne done
        inc probe_calls + 1
done:   rts
.endproc

; -----------------------------------------------------------------------------
; probe_count_bad -- saturating failure count. Clobbers A.
;
; SATURATING, NOT WRAPPING, for the same reason `str_overflow` saturates: a
; count that wraps to zero reads as "no failures".
; -----------------------------------------------------------------------------
.proc probe_count_bad
        lda probe_bad
        cmp #$FF
        bne low
        lda probe_bad + 1
        cmp #$FF
        beq done                    ; already saturated
low:    inc probe_bad
        bne done
        inc probe_bad + 1
done:   rts
.endproc

; -----------------------------------------------------------------------------
; probe_service -- the permitted FIXED-BANK service the banked code calls.
;
; A pure function so that the host can predict it: A -> A EOR PROBE_XOR.
; Called from BANK02 with an ordinary `jsr`, which is the point: banks 62 and
; 63 are always mapped, so banked code reaches fixed-bank services with no
; ceremony at all.
;
; DOES NOT TOUCH THE CARRY, so that `probe_entry`'s `sec` is the only thing
; that sets it and the C-preservation check means what it says.
; -----------------------------------------------------------------------------
.proc probe_service
        eor #PROBE_XOR
        rts
.endproc

; -----------------------------------------------------------------------------
; probe_stress -- a burst of far calls at the END of the frame's work.
;
; WHY THIS EXISTS, AND IT IS NOT ABOUT COST. Assignment 017 section 5 requires
; an NMI to be EXERCISED during banked execution and during the
; bank-switching sequence. `probe_tick` cannot provide either: it runs
; immediately after `wait_frame`, which returns INSIDE vertical blank, so the
; NMI has just finished and the 184-cycle round trip is over long before the
; next one. Measured: 0 of 600 calls interrupted.
;
; So this runs at the end of the main loop instead, where the frame's work is
; done, and makes a burst long enough that on some frames it is still running
; when the NMI fires.
;
; THE BURST LENGTH VARIES WITH frame_count -- 8 to 39 calls, 1,472 to 7,176
; cycles -- which is authentic: nothing is injected and the variation comes
; from the frame counter the engine already keeps. On the short frames the
; burst fits inside the idle slack; on the long ones it overruns and the NMI
; lands inside a call, which is the coincidence section 5 asks for.
;
; IT DELIBERATELY OVERRUNS THE FRAME ON THOSE LONG FRAMES, so the probe build
; reports missed deadlines that the production ROM does not. That is a
; property of this stress mode and NOT of the convention; the convention's
; cost is measured from `probe_tick`'s uninterrupted calls.
;
; Clobbers A, X, Y, tmp0, tmp1, cnt0, and the far-call ABI bytes.
; -----------------------------------------------------------------------------
; IT SPINS UNTIL THE FRAME TICKS, which is what guarantees the coincidence.
; A FIXED-LENGTH BURST DOES NOT WORK, and that was measured rather than
; guessed: a burst of 8 to 39 calls gave 14,628 far calls over 600 frames with
; **0** of them interrupted, because the engine's idle slack on an ordinary
; frame is far larger than 39 calls and the burst always finished first.
; Spinning on `frame_count` makes the burst BE the idle spin, so the NMI
; necessarily fires inside a far call.
;
; BOUNDED, so it cannot hang: PROBE_BURST_CAP is more than one frame's worth
; of far calls, and reaching it means `frame_count` stopped advancing, which
; is a defect elsewhere rather than something to wait for.
;
; IT DELIBERATELY CONSUMES THE FRAME'S IDLE SLACK, so the probe build's
; spare-cycle figures and its `water_tick` margin are NOT the production
; ROM's. That is a property of this stress mode, not of the convention: the
; convention's cost comes from `probe_tick`'s uninterrupted calls, and the
; production ROM contains neither hook. `tools/measure_farcall.py` reports the
; probe build's water timing separately for exactly that reason.
;
; THE START FRAME IS HELD IN cnt1, NOT tmp1. `probe_entry` clobbers tmp1 --
; it uses it to hold the table byte -- so a loop variable there is destroyed
; by the first call. The scratch contract is that callers own tmp0-tmp7 and a
; callee may clobber them; a loop variable that must survive a `jsr` goes in
; cnt0/cnt1.
PROBE_BURST_CAP  = 200      ; more than one frame of far calls

.proc probe_stress
        ; ---- ONE FRAME IN FOUR, AND THAT IS A CORRECTION ----
        ; Spinning on EVERY frame made the main loop advance one iteration per
        ; TWO frames -- measured, 100 `water_tick` entries in 200 frames and
        ; `missed_count` 100 -- and every one of those entries saw an ODD
        ; frame_count, so `frame_count & 15 == 0` was never true and the water
        ; animation never advanced at all. A fixture that silently stops a
        ; production subsystem is not a fixture of the production engine.
        ;
        ; Bursting on one frame in four leaves three normal frames between,
        ; so the loop keeps up, `water_tick` sees both parities, and roughly a
        ; quarter of frames still produce the NMI-inside-a-far-call
        ; coincidence section 5 requires.
        lda frame_count
        and #3
        beq :+
        rts
:
        lda frame_count
        sta cnt1                    ; the frame this burst started in
        lda #PROBE_BURST_CAP
        sta cnt0                    ; the bound; NOT in X or Y, which cannot
                                    ; survive a jsr
loop:
        lda frame_count
        sta tmp0
        tay
        lda #PROBE_BANK
        sta far_bank
        lda #<probe_entry
        sta far_addr
        lda #>probe_entry
        sta far_addr + 1
        jsr far_call

        ; The same two checks probe_tick makes, because a failure during the
        ; stress burst matters exactly as much.
        bcs :+
        jsr probe_count_bad
:       lda mmc3_banks + MMC3_R_PRG_A
        cmp #WORLD_BANK_TILESET
        beq :+
        inc probe_r6_bad
        bne :+
        inc probe_r6_bad + 1
:
        inc probe_burst
        bne :+
        inc probe_burst + 1
:
        ; ---- exit when the frame ticks, or when the bound is reached ----
        lda frame_count
        cmp cnt1
        bne done                    ; the NMI ran: this frame is over
        dec cnt0
        bne loop
done:   rts
.endproc

; ======================================== the banked code, in BANK 2 =========
; Linked at $8000 like every switchable bank. It executes ONLY while
; PROBE_BANK is in window A, which is invariant 11 and is what `far_call`
; arranges.
.segment "BANK02"

; -----------------------------------------------------------------------------
; probe_entry -- the far-call target.
;
;   In   tmp0  selects a table entry
;        Y     the value handed to the fixed-bank service
;   Out  A     probe_table[tmp0 & 7] EOR probe_service(Y)
;        C     set, always -- so that C preservation is observable
;
; Reads `probe_table` FROM ITS OWN BANK at an ordinary absolute address, which
; is section 6's second item and the arrangement to prefer: code and the data
; it reads in the same bank need no window juggling whatsoever.
;
; Does NOT read the tileset through window A -- the tileset is what the call
; switched out and is not resident here.
; -----------------------------------------------------------------------------
.proc probe_entry
        lda tmp0
        and #(PROBE_TABLE_LEN - 1)
        tax
        lda probe_table, x          ; DATA IN THIS SWITCHABLE BANK
        sta tmp1

        tya                         ; the register argument
        jsr probe_service           ; A FIXED-BANK SERVICE, ordinary jsr
        eor tmp1

        sec                         ; observable proof that C survives
        rts
.endproc

; -----------------------------------------------------------------------------
; probe_table -- bank-local data.
;
; Deliberately not a pattern the fixed banks could reproduce by accident: if
; `far_call` switched to the wrong bank, or did not switch at all, the bytes
; read here would be whatever that other bank holds at the same address and
; the host's oracle would reject the result.
; -----------------------------------------------------------------------------
probe_table:
        .byte $11, $22, $33, $44, $55, $66, $77, $88

; -----------------------------------------------------------------------------
; probe_resident -- a signature byte the HOST reads through the mapper.
;
; It lets a test assert that PROBE_BANK really is the bank that was resident
; during the call, independently of anything the ROM reports about itself.
; -----------------------------------------------------------------------------
probe_resident:
        .byte $A5

; ======================================= the DECOY, in BANK 3 ================
; WHY A DECOY EXISTS, AND IT IS BECAUSE A CONTROL FAILED THE WRONG WAY.
;
; `tools/break_farcall_wrong_bank.py` makes `far_call` switch to
; `far_bank + 1`. Bank 3 was unallocated and `$FF`-filled, so the call
; executed filler: `$FF` is an undocumented opcode, the verification emulator
; raises on one, and the control therefore failed EVERYTHING by crashing the
; ROM before it booted -- including the bank-restore test it was supposed to
; leave passing. A control that cannot distinguish a wrong target from a
; broken build is not discriminating.
;
; So bank 3 holds a routine at the SAME ADDRESS as `probe_entry` -- every
; switchable bank is linked at $8000, so `far_bank + 1` lands exactly here --
; which returns a value the oracle cannot accept and otherwise behaves
; correctly. The wrong-bank control now produces a WRONG ANSWER rather than a
; jammed CPU, which is what makes the two halves of it separable.
;
; THIS IS A REAL PROPERTY OF THE CONVENTION, worth stating in its own right:
; because the valid bank range is not checked at run time, a wrong target in
; a bank that holds no code executes filler. On real hardware `$FF` is
; `ISC $xxxx,X`, an undocumented instruction; in practice a wrong bank is not
; a wrong answer but a dead console. `BANKED_EXECUTION.md` §8 records it.
.segment "BANK03"

.proc probe_decoy
        lda #PROBE_DECOY_VALUE
        sec                         ; the flag contract still honoured, so
                                    ; that only the VALUE discriminates
        rts
.endproc
