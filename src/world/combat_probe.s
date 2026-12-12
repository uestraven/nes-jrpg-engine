; =============================================================================
; combat_probe.s -- the QUALIFICATION-ONLY bank 5 workload, assignment 022-B.3
;
; **THIS IS NOT COMBAT AND IT IS NOT IN THE PRODUCTION ROM.** 022-B §6 forbids
; functional combatant state, damage, initiative, statuses, AI, Resonance and
; outcome mechanics in either dispatcher candidate, and requires bank 5 be
; exercised by "narrowly scoped synthetic workloads or qualification-only state
; transitions". That is all this is: a bounded arithmetic loop that burns a
; measured number of cycles, plus a frame counter, so that a dispatcher sending
; a frame to bank 5 can be SHOWN to have executed there rather than assumed to.
;
; It is linked only by `make candidate-a` and `make candidate-b`, each of which
; defines DISPATCH_A or DISPATCH_B. The production `make world` links no part
; of it, and a host test asserts that.
;
; WHERE ITS STATE LIVES. In the M2-E scene overlay's SPARE region -- the bytes
; the M2-F assessment's proposed layout leaves unused at $0585-$05C1. That is
; not a permanent allocation: the overlay is battle-owned for the duration of a
; battle and exploration reconstructs it at `load_scene`. 022-B §3 authorises no
; new permanent RAM and this takes none. The same reasoning licensed
; `overlay_probe.s` to keep its bookkeeping in the overlay's last four bytes.
;
; EXECUTION. Bank 5 is linked at $8000 and is reached ONLY through `far_call`
; with the bank in window A, which is what invariant 11 requires. Nothing here
; is called directly, nothing here calls out of the bank, and nothing here
; makes a far call -- so no nesting is introduced.
; =============================================================================

.include "world.inc"

; ---- the probe's qualification-only state, in the overlay's spare region ----
; Offsets from `bov_base`. The assessment's proposed combat layout ends at
; offset 226; these sit well above it so a future layout change cannot silently
; overlap them, and a link-time assertion below pins them inside the overlay.
CP_OFF_FRAMES   = 240           ; frames executed in bank 5, 16-bit
CP_OFF_ACC      = 242           ; the workload's accumulator, 16-bit
CP_OFF_LATCH    = 244           ; Candidate A's coalescing input latch
CP_OFF_MAGIC    = 245           ; $5A once the probe has ever run
CP_OFF_RESOLVE  = 246           ; Candidate B's resolve-window countdown
CP_OFF_PREV     = 247           ; Candidate B's previous bt_phase, for the edge

cp_frames       = bov_base + CP_OFF_FRAMES
cp_acc          = bov_base + CP_OFF_ACC
cp_latch        = bov_base + CP_OFF_LATCH
cp_magic        = bov_base + CP_OFF_MAGIC
cp_resolve      = bov_base + CP_OFF_RESOLVE
cp_prev_phase   = bov_base + CP_OFF_PREV

; CANDIDATE B's resolve window, in frames. A BOUNDED, FIXED offset rather than
; a rate change: it adds 4 frames ONCE to a playback that already ignores
; input, instead of halving the rate at which `bt_timer` is decremented. That
; is the difference between an animation that takes 4 frames longer and one
; that takes TWICE AS LONG, which is the hazard 022-B §8 names.
CP_RESOLVE_FRAMES = 4

CP_MAGIC        = $5A

; Every byte the probe owns must be inside the approved overlay. These are
; LITERAL bounds for the same reason `ram_world.s`'s thirteen assertions are:
; an arithmetic slip that walked off the end would otherwise be invisible.
.assert cp_frames >= ::BOV_BASE_ADDR, error, "cp_frames below the overlay"
.assert cp_magic < ::BOV_END_ADDR, error, "cp_magic past the overlay"
.assert CP_OFF_PREV < ::BOV_SIZE, error, "probe state past BOV_SIZE"

.export cp_tick, cp_frame_a, cp_latch_input
.export cp_frames, cp_acc, cp_latch, cp_magic
.export cp_resolve, cp_prev_phase
.exportzp CP_RESOLVE_FRAMES

.segment "BANK05"

; -----------------------------------------------------------------------------
; cp_tick -- one synthetic execution frame. THE FAR-CALL TARGET for bank 5.
;
; A bounded loop, deliberately: 022-B §9 asks for the dispatcher and the
; synthetic workload to be measured independently where practical, and a
; workload whose cost depends on state could not be subtracted from a frame
; measurement. 64 iterations of a 16-bit add is ~1,100 cycles -- enough to be
; unambiguously present in a frame budget, small enough that it cannot be
; mistaken for a plausible combat cost.
;
; Clobbers A, X. Y is NOT used: `far_call` preserves Y and a future caller may
; rely on that.
; -----------------------------------------------------------------------------
.proc cp_tick
        lda #CP_MAGIC
        sta cp_magic

        inc cp_frames
        bne :+
        inc cp_frames + 1
:
        ldx #64
loop:   clc
        lda cp_acc
        adc #7
        sta cp_acc
        lda cp_acc + 1
        adc #0
        sta cp_acc + 1
        dex
        bne loop
        rts
.endproc

; -----------------------------------------------------------------------------
; cp_latch_input -- CANDIDATE A ONLY: fold this frame's edges into the latch.
;
; **WHY CANDIDATE A NEEDS THIS AND CANDIDATE B DOES NOT.** `input_poll` runs in
; the NMI and rewrites `pad1_new` every frame, so an edge survives exactly one
; frame. Candidate A sends every other frame to bank 5, where `bt_input` does
; not run -- so a single-frame press made on a compute frame would be gone
; before the presentation frame could read it. Measured on the first draft:
; every edge pressed on a compute frame was lost.
;
; THE BUFFER'S CONTRACT, which 022-B §7 requires be explicit:
;   ownership     written here (bank 5, once per compute frame) and by the
;                 dispatcher in bank 63; consumed and cleared by bank 4.
;   capacity      ONE byte. Bounded by construction.
;   semantics     COALESCING, not queueing -- `ora`, so two presses of the same
;                 button between presentation frames are one edge, exactly as
;                 `act_pending` coalesces interaction requests. A press of a
;                 DIFFERENT button is preserved alongside it.
;   consumption   bank 4 reads `pad1_new OR cp_latch` and clears the latch.
;   cost          1 byte, in the overlay's spare region. ZERO permanent RAM.
;
; It cannot reorder edges, because it does not preserve order at all -- which is
; the honest limitation of a one-byte coalescing latch and is reported as such.
; -----------------------------------------------------------------------------
.proc cp_latch_input
        lda pad1_new
        ora cp_latch
        sta cp_latch
        rts
.endproc

; -----------------------------------------------------------------------------
; cp_frame_a -- CANDIDATE A's far-call target for a compute frame.
;
; Latch first, then the workload: an edge must be captured even if the
; workload were ever to grow long enough to matter. Both are in THIS bank, so
; this is an ordinary `jsr`/`jmp` pair and introduces NO nested far call --
; which is the constraint that rules out putting the latch in bank 4.
; -----------------------------------------------------------------------------
.proc cp_frame_a
        jsr cp_latch_input
        jmp cp_tick
.endproc
