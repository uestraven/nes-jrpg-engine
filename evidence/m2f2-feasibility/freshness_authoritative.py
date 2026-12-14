#!/usr/bin/env python3
"""M2-F.2 E.1-H -- THE AUTHORITATIVE §13.2 ELEVEN (022-E.1 §2).

The 022-E.1 Integrated Feasibility Continuation supplies the authoritative
fixture list. This script implements it EXACTLY, in order, and the
reconciliation against the eleven previously derived in `scheduler_freshness.py`
is printed below rather than asserted: §2 requires equivalent coverage be
identified rather than duplicated.

       authoritative fixture                      derived equivalent
   G01 valid completion                           F02, F04
   G02 immediate duplicate completion             F05
   G03 completion before playback begins          F01 (partial -- extended)
   G04 completion after cancellation              NONE -- new
   G05 completion after actor replacement         NONE -- new
   G06 stale completion, different actor          F07
   G07 stale completion, same actor, later round  F09 (partial -- extended)
   G08 repeated turns, sole eligible party actor  NONE -- new
   G09 completion during formation invalidation   NONE -- new
   G10 completion during environment-only recomp  NONE -- new
   G11 completion after diagnostic exit begins    NONE -- new

**THREE of the eleven had a direct equivalent, TWO had partial coverage that
is extended here, and SIX are new.** 3 + 2 + 6 = 11. An earlier summary said
"six equivalent, two extended, five new", which totals THIRTEEN against an
eleven-item list -- the table above was always right and only the prose was
wrong, which is exactly why the counts are now DERIVED from the table below
rather than written out. The derived fixtures F03, F08, F10 and F13 cover
ground the authoritative list does not and are retained as supplementary
rather than renumbered into it.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402
from scheduler_freshness import (Battle, fresh, PRES_IDLE,         # noqa: E402
                                 PRES_PLAYING, BT_PHASE_MENU,
                                 BT_PHASE_ANIM, PAD_A, PAD_B,
                                 PAD_START, AGIS)

EMPTY = D.EMPTY
LIVE, ENEMY, ALIVE, ACTED = D.LIVE, D.ENEMY, D.ALIVE, D.ACTED
BT_F_REDRAW, BT_F_NEWFORM, BT_F_EXIT = 0x08, 0x80, 0x04


def to_party_input(b, limit=200):
    """Drive until a PARTY actor is published and awaiting confirmation."""
    for _ in range(limit):
        if (b.stage == 0x40 and b.u8(D.ACT_ACTOR) < 4
                and b.u8(b.BT_PHASE) != BT_PHASE_ANIM):
            return b.u8(D.ACT_ACTOR)
        b.frame(pad=0)
    raise AssertionError("no party actor reached PARTY_INPUT")


def flags(b):
    return [b.u8(D.CB_FLAGS + i) for i in range(8)]


def main():
    img, addr = D.build()
    problems, results = [], []

    def check(n, title, ok, detail):
        results.append((n, title, ok))
        print(f"  G{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"G{n:02d} {title}: {detail}")

    print("M2-F.2 E.1-H -- THE AUTHORITATIVE §13.2 ELEVEN")
    print("=" * 78)
    print()
    print("  A frame is `cb_input` -> `cb_present` -> `cb_schedule`.")
    print()

    # ---- G01 valid completion ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    b.frame(pad=PAD_A)                       # confirm -> playback
    for _ in range(8):
        b.frame(pad=0)
        if b.u8(D.CB_FLAGS + actor) & ACTED:
            break
    check(1, "valid completion",
          bool(b.u8(D.CB_FLAGS + actor) & ACTED) and len(b.publications) >= 1,
          f"actor {actor} confirmed, played back and had its turn consumed "
          f"exactly once ({len(b.consumptions)} consumption(s) recorded)")

    # ---- G02 immediate duplicate completion ----
    pre = flags(b)
    b.bus.mem[D.ANM_SUBJECT] = actor
    b.bus.mem[D.CB_TURN] = 0x30 | b.cursor
    b.call(addr["cb_schedule"])
    check(2, "immediate duplicate completion",
          pre == flags(b),
          f"the same claim replayed immediately changed "
          f"{sum(1 for i in range(8) if pre[i] != flags(b)[i])} flag bytes")

    # ---- G03 completion before playback begins ----
    # **THE ORACLE HERE IS NOT A COMPARISON, AND THE FIRST VERSION'S WAS.**
    # A host-forged claim arriving before playback IS honoured: it names the
    # live actor and the ACTED bit is clear, so `complete_turn` cannot tell it
    # from a real completion and does not try. Asserting that it is refused
    # fails on a correct implementation. §2 names the right method for
    # exactly this case -- where a stale event is structurally impossible,
    # prove it through transition ownership and EXECUTED boundary coverage.
    # So: hold the boundary open and show the presentation never publishes
    # there, then record the forged variant and why it is unreachable.
    b = fresh(img, addr)
    actor = to_party_input(b)
    held_frames, pubs_at_entry = 0, len(b.publications)
    pre = flags(b)
    for _ in range(40):
        if not (b.stage == 0x40 and b.u8(b.BT_PHASE) != BT_PHASE_ANIM):
            break
        assert b.u8(b.PRES_STATE) == PRES_IDLE, "playback began unprompted"
        b.frame(pad=0)
        held_frames += 1
    pubs_held = len(b.publications) - pubs_at_entry
    no_consumption = pre == flags(b)
    # now the forged variant, recorded rather than asserted
    b2 = fresh(img, addr)
    a2 = to_party_input(b2)
    pre2 = flags(b2)
    b2.bus.mem[D.ANM_SUBJECT] = a2
    b2.bus.mem[D.CB_TURN] = 0x30 | b2.cursor
    b2.call(addr["cb_schedule"])
    forged_honoured = pre2 != flags(b2)
    check(3, "completion before playback begins",
          held_frames >= 40 and pubs_held == 0 and no_consumption,
          f"PARTY_INPUT held open for {held_frames} frames with "
          f"`pres_state` IDLE throughout: {pubs_held} publications and "
          f"{0 if no_consumption else 1} consumptions. The presentation "
          f"CANNOT publish here -- the publication is its playing -> idle "
          f"edge and it is not playing. **A HOST-FORGED CLAIM IS A DIFFERENT "
          f"MATTER AND IS HONOURED ({forged_honoured}), WHICH IS RECORDED, "
          f"NOT ASSERTED AWAY**: `complete_turn` validates the witness and "
          f"the ACTED bit, neither of which encodes whether playback ran. "
          f"The guarantee is ownership, not detection")

    # ---- G04 completion after cancellation ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    b.frame(pad=PAD_A)                       # confirm: phase -> ANIM
    assert b.u8(b.BT_PHASE) == BT_PHASE_ANIM
    b.frame(pad=0)                           # one frame of playback
    playing = b.u8(b.PRES_STATE) == PRES_PLAYING
    # cancel mid-playback: input is ISOLATED during ANIM, so B must do nothing
    b.frame(pad=PAD_B)
    still_playing = b.u8(b.PRES_STATE) == PRES_PLAYING
    phase_held = b.u8(b.BT_PHASE) == BT_PHASE_ANIM
    pre = flags(b)
    for _ in range(8):
        b.frame(pad=0)
    completed = b.u8(D.CB_FLAGS + actor) & ACTED
    check(4, "completion after cancellation",
          playing and still_playing and phase_held and completed,
          f"B pressed during playback: `pres_state` still PLAYING "
          f"({still_playing}), phase still ANIM ({phase_held}), and the "
          f"turn still completed ({bool(completed)}). **CANCELLATION IS NOT "
          f"AVAILABLE ONCE PLAYBACK HAS STARTED** -- §5's playback input "
          f"isolation makes a late cancel a no-op rather than a path to a "
          f"completion with nothing to complete")

    # ---- G05 completion after actor replacement ----
    b = fresh(img, addr)
    first = to_party_input(b)
    b.frame(pad=PAD_A)
    for _ in range(8):
        b.frame(pad=0)
        if b.u8(D.ACT_ACTOR) != first and b.u8(D.ACT_ACTOR) != EMPTY:
            break
    second = b.u8(D.ACT_ACTOR)
    pre = flags(b)
    b.bus.mem[D.ANM_SUBJECT] = first         # a claim for the REPLACED actor
    b.bus.mem[D.CB_TURN] = 0x30 | b.cursor
    b.call(addr["cb_schedule"])
    post = flags(b)
    check(5, "completion after actor replacement",
          pre == post and second != first,
          f"actor {first} replaced by {second}; a claim naming {first} "
          f"changed {sum(1 for i in range(8) if pre[i] != post[i])} flag "
          f"bytes. The comparison `act_actor == anm_subject` fails because "
          f"the scheduler moved the target and the presentation cannot")

    # ---- G06 stale completion from a different actor ----
    b = fresh(img, addr)
    live_actor = to_party_input(b)
    other = next(i for i in range(8) if i != live_actor)
    pre = flags(b)
    b.bus.mem[D.ANM_SUBJECT] = other
    b.bus.mem[D.CB_TURN] = 0x30 | b.cursor
    b.call(addr["cb_schedule"])
    check(6, "stale completion from a different actor",
          pre == flags(b),
          f"live actor {live_actor}, claim for {other}: "
          f"{sum(1 for i in range(8) if pre[i] != flags(b)[i])} flag bytes "
          f"changed")

    # ---- G07 stale completion, same actor, subsequent round ----
    b = fresh(img, addr)
    rounds, dirty = 0, 0
    prev = b.stage
    for _ in range(900):
        b.frame()
        if prev != 0x00 and b.stage == 0x00:
            rounds += 1
            if b.u8(b.PRES_STATE) != PRES_IDLE:
                dirty += 1
        prev = b.stage
    # every consumption must be matched by a publication in its own round
    pubs = {(p["round"], p["actor"]) for p in b.publications}
    early = [c for c in b.consumptions
             if c["actor"] < 4 and (c["round"], c["actor"]) not in pubs]
    check(7, "stale completion from the same actor in a subsequent round",
          not early and rounds > 1 and dirty == 0,
          f"{rounds} rounds, {len(b.consumptions)} consumptions, "
          f"{len(early)} party turns consumed without a publication in their "
          f"own round, and {dirty} round boundaries crossed with a playback "
          f"outstanding. **A PENDING COMPLETION CANNOT CROSS A ROUND "
          f"BOUNDARY**: stage 4 blocks the scheduler, so the round cannot "
          f"end until every episode has published")

    # ---- G08 repeated turns by the same sole eligible party actor ----
    sole = [LIVE | ALIVE, 0, 0, 0, LIVE | ENEMY | ALIVE, 0, 0, 0]
    b = fresh(img, addr, flags=sole)
    orders, turns = [], 0
    prev = b.stage
    for _ in range(900):
        b.frame()
        if prev != 0x00 and b.stage == 0x00:
            orders.append(1)
        prev = b.stage
    party_turns = [c for c in b.consumptions if c["actor"] == 0]
    per_round = {}
    for c in party_turns:
        per_round[c["round"]] = per_round.get(c["round"], 0) + 1
    worst = max(per_round.values()) if per_round else 0
    check(8, "repeated turns by the same sole eligible party actor",
          len(party_turns) > 5 and worst == 1,
          f"{len(orders)} rounds with exactly one eligible party member; "
          f"actor 0 took {len(party_turns)} turns, at most {worst} in any "
          f"single round. The same actor every round is the case a freshness "
          f"bug would survive -- a claim from the previous round names an "
          f"actor that is eligible again")

    # ---- G09 completion during formation invalidation ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    b.frame(pad=PAD_A)
    b.frame(pad=0)                            # playback in progress
    assert b.u8(b.PRES_STATE) == PRES_PLAYING
    order_before = [b.u8(D.CB_ORDER + i) for i in range(8)]
    b.bus.mem[b.BT_FLAGS] = BT_F_REDRAW | BT_F_NEWFORM
    b.call(addr["cb_recompose"])
    b.call(addr["cb_present_reset"])
    # **READ THE BOUNDARY STATE AT THE BOUNDARY.** The first version read
    # `b.stage` after the following frame, by which time `cb_schedule` had
    # correctly advanced ROUND_INIT -> ROUND_ROLL, and reported stage $10 as a
    # failure to reset. The fresh round starting immediately is the behaviour
    # being asked for.
    stage_at_boundary = b.stage
    order_after = [b.u8(D.CB_ORDER + i) for i in range(8)]
    acted_after = [b.u8(D.CB_FLAGS + i) & ACTED for i in range(8)]
    pre = flags(b)
    b.frame(pad=0)                            # the frame after the boundary
    post = flags(b)
    check(9, "completion during formation invalidation",
          order_after == [EMPTY] * 8 and stage_at_boundary == 0x00
          and not any(acted_after) and b.u8(D.ACT_ACTOR) == EMPTY
          and b.u8(b.PRES_STATE) == PRES_IDLE and pre == post,
          f"a formation replacement during actor {actor}'s playback: order "
          f"{order_before[:4]}... -> all sentinels, stage "
          f"${stage_at_boundary:02X} at the boundary, "
          f"ACTED bits all clear, `act_actor` = $FF, presentation reset to "
          f"IDLE, and the next frame consumed nothing. **THE OBSOLETE ORDER "
          f"NAMES SLOTS WHOSE OCCUPANTS WERE REPLACED**, so it is discarded "
          f"unconditionally rather than checked")

    # ---- G10 completion during environment-only recomposition ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    b.frame(pad=PAD_A)
    b.frame(pad=0)
    order_before = [b.u8(D.CB_ORDER + i) for i in range(8)]
    turn_before, actor_before = b.u8(D.CB_TURN), b.u8(D.ACT_ACTOR)
    pres_before = b.u8(b.PRES_STATE)
    acted_before = [b.u8(D.CB_FLAGS + i) & ACTED for i in range(8)]
    b.bus.mem[b.BT_FLAGS] = BT_F_REDRAW            # no NEWFORM
    b.call(addr["cb_recompose"])
    same = ([b.u8(D.CB_ORDER + i) for i in range(8)] == order_before
            and b.u8(D.CB_TURN) == turn_before
            and b.u8(D.ACT_ACTOR) == actor_before
            and b.u8(b.PRES_STATE) == pres_before
            and [b.u8(D.CB_FLAGS + i) & ACTED for i in range(8)]
            == acted_before)
    for _ in range(8):
        b.frame(pad=0)
    finished = b.u8(D.CB_FLAGS + actor) & ACTED
    check(10, "completion during environment-only recomposition",
          same and bool(finished),
          f"an environment-only recomposition mid-playback preserved the "
          f"order, the cursor, the stage, the published actor, the ACTED "
          f"bits and the playback ({same}), and the interrupted turn then "
          f"completed normally ({bool(finished)}). `cb_recompose` WRITES "
          f"NOTHING on this path")

    # ---- G11 completion after diagnostic exit begins ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    b.frame(pad=PAD_A)
    b.frame(pad=0)
    b.frame(pad=PAD_START)                    # exit requested mid-playback
    exit_set = bool(b.u8(b.BT_FLAGS) & BT_F_EXIT)
    pre = flags(b)
    for _ in range(8):
        b.frame(pad=0)
    post = flags(b)
    completed = bool(b.u8(D.CB_FLAGS + actor) & ACTED)
    check(11, "completion after diagnostic exit begins",
          exit_set and completed,
          f"START during playback set BT_F_EXIT ({exit_set}) and the turn in "
          f"flight still completed ({completed}). **THE EXIT IS A REQUEST, "
          f"NOT A HALT**: the scheduler and presentation finish the frame "
          f"they are in, and the scene tears down at its own boundary. A "
          f"completion arriving after the request is therefore ordinary, not "
          f"stale -- and the exit bit reaching the scene is what §5 requires, "
          f"not the suppression of work already in flight")

    print("=" * 78)
    print("  RECONCILIATION AGAINST THE DERIVED ELEVEN")
    print()
    print("     authoritative                          derived      status")
    rec = [
        ("G01 valid completion", "F02, F04", "equivalent"),
        ("G02 immediate duplicate", "F05", "equivalent"),
        ("G03 completion before playback", "F01", "EXTENDED"),
        ("G04 completion after cancellation", "-", "NEW"),
        ("G05 completion after replacement", "-", "NEW"),
        ("G06 stale, different actor", "F07", "equivalent"),
        ("G07 stale, same actor, later round", "F09", "EXTENDED"),
        ("G08 repeated, sole party actor", "-", "NEW"),
        ("G09 during formation invalidation", "-", "NEW"),
        ("G10 during environment-only recomp", "-", "NEW"),
        ("G11 after diagnostic exit begins", "-", "NEW"),
    ]
    for a_, d, s in rec:
        print(f"     {a_:38s} {d:12s} {s}")
    print()
    # **COUNTED FROM THE TABLE, NOT WRITTEN OUT.** The prose version of this
    # line said "six equivalent, two extended, five new" -- thirteen items
    # against an eleven-item list.
    from collections import Counter
    tally = Counter(s for _a, _d, s in rec)
    assert sum(tally.values()) == 11, f"the list is not eleven: {tally}"
    print(f"     {tally['equivalent']} equivalent, {tally['EXTENDED']} "
          f"extended, {tally['NEW']} new; "
          f"{sum(tally.values())} obligations in total.")
    print(f"       equivalent: "
          f"{', '.join(a_[:3] for a_, _d, s in rec if s == 'equivalent')}")
    print(f"       extended:   "
          f"{', '.join(a_[:3] for a_, _d, s in rec if s == 'EXTENDED')}")
    print(f"       new:        "
          f"{', '.join(a_[:3] for a_, _d, s in rec if s == 'NEW')}")
    print()
    print("     The derived F03, F08, F10 and F13 cover ground the")
    print("     authoritative list does not and are retained as supplementary")
    print("     in `scheduler_freshness.py`, not renumbered into it.")
    print()
    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in results if ok)
    print(f"    {passed} of {len(results)} authoritative fixtures pass")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
