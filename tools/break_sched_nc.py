"""022-E.1 §7 -- the NC01-NC29 objective controls, parameterised.

    python3 -I tools/break_sched_nc.py NC07

**ONE FILE RATHER THAN TWENTY-TWO, AND THE CHOICE IS DELIBERATE.** The
project's convention is one `break_*.py` per control, and it is a good one
when each patches a different place for a different reason. These patch ONE
prototype module, most of them by replacing a single branch, and twenty-two
near-identical files would hide the one thing a reader needs to see -- which
objective each defect is aimed at and what the defective path actually is.
The table below is that view. Each entry still asserts its own anchor matches
exactly once, which is the property the convention exists to guarantee.

Runs with the throwaway worktree as its working directory.
"""
import pathlib
import sys

SCHED = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
#: **FOUR OBJECTIVES LIVE IN A DIFFERENT FILE.** NC02, NC21 and NC28 are
#: defects of `range_reject` and `reduce`, which the prototype IMPORTS from
#: the planning source rather than duplicating. Assuming one target file
#: reported four anchors as matching zero times.
RNGSRC = pathlib.Path('evidence/m2f2-planning/rng_candidates.s')
TARGET = {"NC02": RNGSRC, "NC21": RNGSRC, "NC28": RNGSRC}

#: NC id -> (description, anchor, replacement)
PATCHES = {
    # ---- 022-E.3 §4 B1: the mandatory outstanding objectives ----
    # Each mutation is chosen so it REACHES the intended condition rather than
    # merely touching the routine, and each names the assertion that sees it.
    "NC01": (
        "the deterministic non-zero fallback is removed, so a zero-assembling "
        "seed is left at the generator's fixed point",
        "        bne ok\n        lda #<::CB_RNG_SEED_LO16\n",
        "        bne ok\n        jmp ok                  ; CONTROL: no fallback\n"
        "        lda #<::CB_RNG_SEED_LO16\n"),
    "NC24": (
        "the strict comparator always reports 'before', so construction and "
        "sorting both terminate and the order comes out UNSORTED",
        "        lda cb_init, x\n        cmp cb_init, y\n        bcc no\n",
        "        lda cb_init, x\n        cmp cb_init, y\n"
        "        jmp yes                 ; CONTROL: always 'before'\n"
        "        bcc no\n"),
    "NC26": (
        "the completion witness is collapsed, so a claim for ANY actor "
        "consumes the current one's turn",
        "        cmp anm_subject\n        bne none                ; unclaimed or stale: reject, never migrate\n",
        "        cmp anm_subject\n        nop                     ; CONTROL: witness collapsed\n"
        "        nop\n"),

    # **A TERMINATING DUPLICATE, SEPARATE FROM NC05's NONTERMINATION.**
    # Pinning the SELECTION cursor was tried first and is masked by the ACTED
    # check: the entry is marked consumed, so the next scan skips it and the
    # round progresses normally. Inserting each eligible index TWICE during
    # construction produces the duplicate the objective is about, and the
    # routine still terminates.
    "NC05B": (
        "each eligible index is inserted TWICE, so the order carries "
        "duplicates -- duplicate insertion WITHOUT nontermination",
        "        txa\n        sta cb_order, y\n        iny\n",
        "        txa\n        sta cb_order, y\n        iny\n"
        "        sta cb_order, y         ; CONTROL: insert it again\n"
        "        iny\n"),

    # ---- RNG and range mapping ----
    "NC02": (
        "the rejection threshold is ignored: every byte is accepted",
        "        sbc rng_n\n",
        "        sbc rng_n\n        lda #$00        ; CONTROL: threshold 0 -> accept all\n"),
    "NC21": (
        "a power-of-two bound takes the threshold path instead of the mask",
        "        and rng_n\n        bne has_rem             ; n & (n-1) != 0  ->  not a power of two\n",
        "        and rng_n\n        jmp has_rem             ; CONTROL: never take the mask path\n"),
    "NC22": (
        "rejection-budget exhaustion is ignored: the cursor advances anyway",
        "sample: jsr roll_one            ; C set on a completed sample\n"
        "        bcc exhausted\n",
        "sample: jsr roll_one            ; C set on a completed sample\n"
        "        nop                     ; CONTROL: ignore exhaustion\n"
        "        nop\n"),
    "NC28": (
        "the range reduction becomes a biased mask over a non-power-of-two n",
        "accept: jsr reduce\n        sec\n        rts\n",
        "accept: and rng_nm1             ; CONTROL: biased mask shortcut\n"
        "        sec\n        rts\n"),
    # ---- initiative arithmetic ----
    "NC03": (
        "the initiative add's carry is ignored, so the sum wraps",
        "        adc tmp0\n        bcs over                ; > 255 before the subtraction\n",
        "        adc tmp0\n        nop                     ; CONTROL: let the sum wrap\n"
        "        nop\n"),
    "NC27": (
        "the inclusive initiative range is treated as exclusive",
        ":       clc\n        adc #1                  ; the bound n = spread + 1\n",
        ":       clc\n        nop\n        nop             ; CONTROL: n = spread, exclusive\n"),
    # ---- ordering ----
    "NC04": (
        "the tie comparison is dropped: equal initiative falls to slot order",
        "        lda cb_tie, x\n",
        "        lda cb_init, x          ; CONTROL: compare initiative twice\n"),
    "NC05": (
        "the order-construction cursor does not advance, inserting duplicates",
        "skip:   inx\n        cpx #CB_MAX\n        bcc scan\n",
        "skip:   nop\n        cpx #CB_MAX\n        bcc scan\n"),
    "NC23": (
        "the sort's outer cursor is left uninitialised",
        "        bcc done\n        ldy #1\n",
        "        bcc done\n        ldy #0          ; CONTROL: stale outer cursor\n"),
    "NC29": (
        "the empty-order early return is removed",
        "        lda cb_order, y\n        cmp #CB_MAX\n        bcs round_done\n",
        "        lda cb_order, y\n        cmp #CB_MAX\n"
        "        nop                     ; CONTROL: no early return\n"
        "        nop\n"),
    # ---- eligibility ----
    "NC06": (
        "a sparse slot is skipped: the roll cursor jumps past a hole",
        "        ; not a participant: advance and try again, at no RNG cost\n"
        "        inc cb_turn\n        jmp next\n",
        "        ; CONTROL: advance TWICE past a hole\n"
        "        inc cb_turn\n        inc cb_turn\n        jmp next\n"),
    "NC07": (
        "an absent combatant is selected: participation is unconditional",
        # **BYPASSING THE LIVE BIT ALONE CHANGES NOTHING, AND THAT IS A
        # FINDING.** An absent slot has LIVE *and* ALIVE clear, so the ALIVE
        # test masks the LIVE test entirely: the first version of this control
        # nop'd `beq no` after `and #CB_F_LIVE` and no oracle failed, because
        # the slot was still rejected one instruction later. The two checks are
        # not independent for an empty slot. To select an ABSENT combatant,
        # participation has to be unconditional.
        ".proc participates\n        lda cb_flags, x\n",
        ".proc participates\n        sec\n        rts             ; CONTROL: everything participates\n        lda cb_flags, x\n"),
    "NC08": (
        "a KO combatant is selected: the ALIVE bit is not required",
        "        and #CB_F_ALIVE\n        beq no\n",
        "        and #CB_F_ALIVE\n        nop\n        nop            ; CONTROL: ALIVE not required\n"),
    "NC09": (
        "a combatant that already acted is selected again",
        "        lda cb_flags, x\n        and #CB_F_ACTED\n        bne no\n",
        "        lda cb_flags, x\n        and #CB_F_ACTED\n"
        "        nop                     ; CONTROL: ACTED not checked\n"
        "        nop\n"),
    "NC10": (
        "a revived combatant receives a prohibited same-round turn",
        "        lda cb_flags, x\n        and #CB_F_REVIVED\n        bne no\n",
        "        lda cb_flags, x\n        and #CB_F_REVIVED\n"
        "        nop                     ; CONTROL: REVIVED not checked\n"
        "        nop\n"),
    "NC15": (
        "an empty roster enters the scheduling loop instead of holding",
        "        jsr both_sides_live\n        bcs begin\n",
        "        jsr both_sides_live\n"
        "        jmp begin               ; CONTROL: schedule regardless\n"),
    # ---- the turn lifecycle ----
    "NC11": (
        "the round completes prematurely, at the first unavailable entry",
        "        bcs found\n        iny                     ; skip an unavailable entry\n"
        "        jmp loop\n",
        "        bcs found\n        jmp round_done          ; CONTROL: end the round\n"
        "        nop\n"),
    "NC12": (
        "a turn completion is consumed twice: the ACTED re-check is gone",
        "        lda cb_flags, x\n        and #CB_F_ACTED\n"
        "        bne none                ; already consumed\n",
        "        lda cb_flags, x\n        and #CB_F_ACTED\n"
        "        nop                     ; CONTROL: no duplicate check\n"
        "        nop\n"),
    "NC13": (
        "a cancelled command consumes a turn: B confirms during playback",
        "        lda bt_phase\n        cmp #BT_PHASE_ANIM\n"
        "        beq discard             ; playback input isolation\n",
        "        lda bt_phase\n        cmp #BT_PHASE_ANIM\n"
        "        nop                     ; CONTROL: input reaches playback\n"
        "        nop\n"),
    "NC14": (
        "an enemy index reaches the party presentation path",
        "        cmp #CB_ENEMY_BASE\n        bcs begin\n",
        "        cmp #CB_ENEMY_BASE\n"
        "        nop                     ; CONTROL: enemies take the party path\n"
        "        nop\n"),
    "NC16": (
        "formation replacement retains the obsolete order",
        "        lda bt_flags\n        and #BT_F_NEWFORM\n"
        "        beq env_only            ; set without NEWFORM: environment only\n",
        "        lda bt_flags\n        and #BT_F_NEWFORM\n"
        "        jmp env_only            ; CONTROL: never rebuild\n"),
    "NC19": (
        "a far call is made from inside banked execution, nesting it",
        None, None),      # deferred: see DEFERRED below
}

#: Objectives that cannot be established in the isolated prototype and the
#: precise reason, per §7.2's requirement to record what is deferred and why.
DEFERRED = {
    "NC19": (
        "Excessive or nested far-call execution. **The prototype cannot nest "
        "a far call because it contains no far call at all** -- it is linked "
        "flat and calls its own routines with `jsr`. Nesting is a property of "
        "the INTEGRATED build, where depth was measured at 1 over 318 calls "
        "and 801 entries across two separate runs. A control would have to "
        "add a `far_call` inside bank-5 code, which 022-B §4 forbids and "
        "which §11 does not authorise in a committed source. **Outstanding "
        "production obligation: a nesting control belongs with the E.2 "
        "integration, where `combat.s` is already asserted not to name "
        "`far_call`.**"),
}


def main():
    # **A SECOND ARGUMENT RETARGETS THE PATCH AT THE PRODUCTION MODULE.**
    # 022-E.2 §13.3 requires every NC objective reconciled against the actual
    # production implementation, and 19 of these 22 anchors apply to
    # `src/world/combat_sched.s` VERBATIM -- the scheduler and the range
    # mapper were transferred unchanged, so the defect each objective
    # describes is reachable in the shipping routine by the same edit. The
    # three that do not are named in `run_nc_production.py`.
    #
    # The production module holds the range mapper too, so `TARGET`'s
    # four-objectives-live-elsewhere split collapses to one file.
    if len(sys.argv) not in (2, 3):
        print(f"usage: {sys.argv[0]} <NCxx> [module]", file=sys.stderr)
        return 2
    nc = sys.argv[1]
    override = pathlib.Path(sys.argv[2]) if len(sys.argv) == 3 else None
    if nc in DEFERRED:
        print(f"{nc} is DEFERRED: {DEFERRED[nc][0][:60]}...", file=sys.stderr)
        return 3
    if nc not in PATCHES:
        print(f"unknown objective {nc}; have {', '.join(sorted(PATCHES))}",
              file=sys.stderr)
        return 2
    desc, anchor, repl = PATCHES[nc]
    mod = override or TARGET.get(nc, SCHED)
    t = mod.read_text()
    n = t.count(anchor)
    assert n == 1, (f"{nc}: anchor matched {n} times in {mod}, "
                    f"expected exactly 1")
    mod.write_text(t.replace(anchor, repl, 1))
    print(f"{nc} applied: {desc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
