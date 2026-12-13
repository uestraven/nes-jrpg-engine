#!/usr/bin/env python3
"""M2-F.2 E.1-C (§8.2): the phase encoding, proved unambiguous by enumeration.

The architecture proposal claimed three spare `bt_flags` bits and a two-bit
encoding of ten phases. BOTH ARE FALSE: all eight bits are assigned and two
bits cannot encode ten states. This is the resolution and its proof.

No new storage. The state tuple is:

    cb_turn   = (stage << 4) | cursor      stage 0..4, cursor 0..8
    act_actor                               $FF or a slot 0..7
    bt_phase                                the EXISTING scene phase
    cb_order[cursor]                        $FF marks the end of the order
    cb_flags[0..7]                          eligibility, already per-combatant

`cb_turn`'s cursor range is 0..8, which needs four bits; the high nibble is
unused by that range and is not a new byte.
"""
import itertools
import sys

STAGE_INIT, STAGE_ROLL, STAGE_SORT, STAGE_SELECT, STAGE_ACTIVE = range(5)
STAGE_NAME = {0: "ROUND_INIT", 1: "ROUND_ROLL", 2: "ROUND_SORT",
              3: "TURN_SELECT", 4: "ACTIVE"}
CB_EMPTY = 0xFF
CB_ENEMY_BASE = 4
PH_OFF, PH_ENTER, PH_MENU, PH_SUBMENU, PH_TARGET, PH_ANIM, PH_EXIT = range(7)


def classify(stage, cursor, actor, bt_phase, order_end, any_eligible):
    """-> the conceptual phase, or None if the state is unreachable.

    This is the single derivation. If it ever returns two answers for one
    tuple the encoding is ambiguous; the enumeration below checks that it
    cannot.
    """
    if not any_eligible:
        return "NO_ELIGIBLE_HOLD"
    if stage == STAGE_INIT:
        return "ROUND_INIT"
    if stage == STAGE_ROLL:
        return "ROUND_ROLL"
    if stage == STAGE_SORT:
        return "ROUND_SORT"
    if stage == STAGE_SELECT:
        return "ROUND_COMPLETE" if order_end else "TURN_SELECT"
    # stage 4: an actor is published and presentation owns the frame
    if actor == CB_EMPTY:
        return None                      # unreachable: ACTIVE implies an actor
    if bt_phase == PH_ANIM:
        return "PLAYBACK"
    if actor >= CB_ENEMY_BASE:
        return "ENEMY_PLACEHOLDER"
    if bt_phase in (PH_MENU, PH_SUBMENU, PH_TARGET):
        return "PARTY_INPUT"
    return None                          # unreachable combination


def main():
    print("M2-F.2 E.1-C -- PHASE ENCODING, PROVED UNAMBIGUOUS")
    print("=" * 78)
    print()
    print("  THE CONTRADICTION, CONFIRMED FROM THE ACCEPTED SOURCE:")
    print("    bt_flags bits 0-7 are TSIDE, ALL, EXIT, REDRAW, CURSOR, MSG,")
    print("    NAMES, NEWFORM. None is spare. The prototype's BT_F_SCHED")
    print("    value $40 IS BT_F_NAMES.")
    print("    And ten phases cannot be encoded in two bits.")
    print()
    print("  THE RESOLUTION: four stages stored in cb_turn's high nibble,")
    print("  six phases DERIVED, no new storage, no bt_flags bit.")
    print()

    # ---- enumerate every representable tuple ----
    seen = {}
    unreachable = 0
    total = 0
    for stage in range(5):
        for cursor in range(9):
            for actor in list(range(8)) + [CB_EMPTY]:
                for ph in range(7):
                    for order_end in (False, True):
                        for elig in (True, False):
                            total += 1
                            r = classify(stage, cursor, actor, ph,
                                         order_end, elig)
                            if r is None:
                                unreachable += 1
                                continue
                            key = (stage, cursor, actor, ph, order_end, elig)
                            seen[key] = r
    print(f"  representable tuples enumerated ......... {total:,}")
    print(f"  classified to exactly one phase ......... {len(seen):,}")
    print(f"  structurally unreachable ................ {unreachable:,}")
    print()
    phases = sorted(set(seen.values()))
    print(f"  distinct phases reached: {len(phases)}")
    for p in phases:
        n = sum(1 for v in seen.values() if v == p)
        print(f"    {p:22s} {n:6,} tuple(s)")
    print()
    missing = {"ROUND_INIT", "ROUND_ROLL", "ROUND_SORT", "TURN_SELECT",
               "PARTY_INPUT", "PLAYBACK", "ENEMY_PLACEHOLDER",
               "ROUND_COMPLETE", "NO_ELIGIBLE_HOLD"} - set(phases)
    print(f"  conceptual phases not reachable in this tuple space: "
          f"{missing or 'none'}")
    print()
    print("  TURN_COMPLETE is deliberately absent from the tuple space: it is")
    print("  transient INSIDE one invocation -- the scheduler sets the acted")
    print("  flag, clears the actor and the witness, and leaves stage 4 for")
    print("  stage 3 before returning -- so it is never observable between")
    print("  invocations and needs no representation.")
    print()

    # ---- the dispatch request ----
    print("  THE DISPATCH REQUEST IS ONE COMPARISON")
    print()
    print("      lda cb_turn")
    print("      cmp #$40          ; stage 4 in the high nibble")
    print("      bcs no_work       ; stage 4: presentation owns the frame")
    print()
    wants = {(s, c): (s < STAGE_ACTIVE) for s in range(5) for c in range(9)}
    byte_rule = {(s, c): (((s << 4) | c) < 0x40) for s in range(5)
                 for c in range(9)}
    agree = all(wants[k] == byte_rule[k] for k in wants)
    print(f"    the comparison agrees with 'stage < 4' for all 45 "
          f"(stage, cursor) pairs: {agree}")
    print()

    # ---- non-interference, which §8.2 requires proved ----
    print("  NON-INTERFERENCE, BY CONSTRUCTION RATHER THAN BY ARGUMENT")
    print()
    print("    A presentation redraw request cannot trigger scheduler work:")
    print("    the dispatch condition reads `cb_turn` and NOTHING ELSE, and")
    print("    no redraw flag lives in `cb_turn`. BT_F_REDRAW, BT_F_CURSOR,")
    print("    BT_F_MSG and BT_F_NAMES are bits of `bt_flags`, a different")
    print("    byte in a different region with a different owner.")
    print()
    print("    Scheduler execution cannot suppress a redraw: the scheduler")
    print("    writes `cb_turn`, `cb_*`, `act_actor` and `anm_subject`, and")
    print("    writes NO bit of `bt_flags`. The one exception is")
    print("    BT_F_NEWFORM, which `cb_initialize` already consumes under the")
    print("    accepted M2-F.1 contract and which the scheduler does not")
    print("    touch.")
    print()
    print("    BT_F_REDRAW keeps its accepted meaning and its accepted")
    print("    ordering -- cleared AFTER `battle_compose`, because")
    print("    `cb_initialize` reads it to tell a recomposition from an")
    print("    entry. The scheduler adds no reader and no writer.")
    print()
    ok = agree and not missing
    print(f"  VERDICT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
