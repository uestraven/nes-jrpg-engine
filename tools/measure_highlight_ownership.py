#!/usr/bin/env python3
"""022-E.9 §3/§7 -- frame-by-frame highlight ownership from battle entry.

    python3 -I tools/measure_highlight_ownership.py [--rom build/...nes]

**THE DEFECT IS TRANSIENT, SO A SETTLED SCREENSHOT CANNOT SEE IT.** §7 is
explicit: the evidence has to be consecutive VISIBLE frames across the initial
composition, the fade-in, initiative construction, the first actor publication,
the name redraw and the first settled turn. This records, per frame:

  * the scheduler stage and cursor from `cb_turn`
  * `act_actor`, the scheduler's publication -- the ONLY valid ownership
  * `bt_actor`, the presentation's displayed actor
  * `bt_phase`, `ppu_mask` and `fade_level`, so "visible" is a measurement
    rather than an assumption
  * **which status rows are actually rendered in the HIGHLIGHT glyph set**,
    read from the nametable rather than inferred from a variable

A frame is a VIOLATION when a name is highlighted while no party actor owns
the turn -- `act_actor` is `$FF` or names an enemy. That is the Executive's
requirement stated as a predicate over observable state.

Authentic: the battle is entered through the controller and nothing is
injected. The three controlled scenarios §7 asks for are reached by entering
repeatedly and reporting which first actor each entry produced; the seed is
mixed from the frame counter, so the first actor varies between entries and
cannot be chosen without instrumentation.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tests"))
import support                                                   # noqa: E402

PTY_MAX, CB_EMPTY, ENEMY_BASE = 4, 0xFF, 4
STAGE = {0x00: "ROUND_INIT", 0x10: "ROUND_ROLL", 0x20: "ROUND_SORT",
         0x30: "TURN_SELECT", 0x40: "ACTIVE"}


def rows(s):
    """[(highlighted?, first tile)] for the four status rows, from the NT."""
    out = []
    for slot in range(PTY_MAX):
        row = support.BT_UI_ROW + 2 + slot
        span = s.nt_span(support.BT_PANEL_NAME_COL, row,
                         support.BT_PANEL_NAME_MAX)
        out.append((any(t >= support.WTEXT_TILE_ALT_BASE for t in span),
                    span[0] if span else None))
    return out


def owned(s):
    """The party slot that legitimately owns the turn, or None."""
    if (s.u8("cb_turn") & 0xF0) != 0x40:
        return None
    a = s.u8("act_actor")
    if a == CB_EMPTY or a >= ENEMY_BASE:
        return None
    return a


def trace(s, frames):
    out = []
    for n in range(frames):
        hl = [i for i, (hi, _t) in enumerate(rows(s)) if hi]
        out.append({
            "frame": n,
            "stage": STAGE.get(s.u8("cb_turn") & 0xF0, "?"),
            "cursor": s.u8("cb_turn") & 0x0F,
            "act_actor": s.u8("act_actor"),
            "bt_actor": s.u8("bt_actor"),
            "phase": s.u8("bt_phase"),
            "mask": s.u8("ppu_mask"),
            "fade": s.u8("fade_level"),
            "highlighted": hl,
            "owner": owned(s),
        })
        s.nes.run_frames(1)
    return out


def forced_first(slot, frames, stale_actor=False):
    """INSTRUMENTED. Force `slot` to the head of the published order.

    **IDENTIFIED SEPARATELY BECAUSE IT IS NOT ORDINARY EXECUTION.** §7 asks
    for three controlled scenarios -- party slot 0 first, another slot first,
    an enemy first -- and the production seed is mixed from the frame counter,
    so an authentic entry cannot be made to produce a chosen first actor. The
    battle is still ENTERED through the controller; what is injected is the
    contents of `cb_order` plus a stage reset to TURN_SELECT, after which the
    engine's own `do_select` publishes from that order and the engine's own
    presentation reacts. Nothing about the highlight path is bypassed.
    """
    s = support.BattleSession()
    s.nes.run_frames(40)
    s.enter_battle()
    # **INJECT BEFORE OWNERSHIP IS EVER ESTABLISHED, NOT AFTER.** The first
    # version waited for stage ACTIVE -- i.e. for a real party actor to be
    # published and highlighted -- and then rewrote the order, so the trace
    # opened with the PREVIOUS actor's highlight still rendered and the
    # analysis called that premature. Measured: forced slot 5 reported one
    # premature frame with `bt_actor` 3 left over from the real round. An
    # "enemy first" scenario is about a battle in which an enemy acts FIRST,
    # so the injection has to happen while `bt_actor` is still the sentinel.
    #
    # The order exists only once the sort completes, so this waits for a
    # filled `cb_order` and stops short of ACTIVE.
    injected_before_ownership = False
    for _ in range(240):
        stage = s.u8("cb_turn") & 0xF0
        if stage == 0x40:
            break                       # too late: fall through and say so
        if s.u8("cb_order", 0) != CB_EMPTY and stage >= 0x20:
            injected_before_ownership = True
            break
        s.nes.run_frames(1)
    order = [s.u8("cb_order", i) for i in range(8)]
    rest = [v for v in order if v != CB_EMPTY and v != slot]
    new_order = [slot] + rest + [CB_EMPTY] * (8 - 1 - len(rest))
    for i, v in enumerate(new_order):
        s.nes.cpu_write(s.addr("cb_order") + i, v)
    s.nes.cpu_write(s.addr("act_actor"), CB_EMPTY)
    if stale_actor:
        # **ONLY WITH `--stale-actor`, AND IT IS A PROBE, NOT THE SHIPPED
        # PATH.** Writing 0 here recreates the pre-correction condition: a
        # legitimate slot-0 turn arriving while `bt_actor` already reads 0, so
        # `cb_sync_actor` compares equal and requests NO redraw. Measured that
        # way, slot 0 is never highlighted at all -- which is exactly why the
        # correction sets the SENTINEL rather than leaving the default, and is
        # the discrimination §9 asks for against a missing redraw.
        s.nes.cpu_write(s.addr("bt_actor"), 0)
    s.nes.cpu_write(s.addr("cb_turn"), 0x30)      # TURN_SELECT, cursor 0
    return new_order, trace(s, frames), injected_before_ownership


#: Frames allowed between ownership being established and the highlight
#: appearing. The name redraw is queued and drained by the NMI, so it cannot
#: land in the same frame -- 022-E.7 measured that pipeline at two frames and
#: this is that contract, not an allowance invented here.
SETTLE = 3


def classify(tr):
    """Three distinct faults, because one counter cannot tell them apart.

    **THE FIRST VERSION OF THIS ANALYSIS WAS TOO LOOSE IN BOTH DIRECTIONS.**
    It counted "something highlighted while owned" rather than "the OWNER's
    row highlighted", so a stale highlight of the previous actor read as a
    pass; and its verdict only looked for premature highlights, so a build
    that highlighted NOTHING AT ALL also passed. Both were observed on real
    traces before this was corrected.

      premature -- a name highlighted before ownership has EVER been
                   established in this battle. The Executive's requirement.
      stale     -- a name other than the owner's highlighted more than SETTLE
                   frames after ownership changed.
      missing   -- ownership held for more than SETTLE frames with NO name
                   highlighted. The slot-zero redraw failure.
    """
    premature, stale, missing = [], [], []
    established = False
    owner_since = None
    last_owner = object()
    for r in tr:
        visible = r["mask"] != 0 and r["fade"] == 0
        if r["owner"] is not None:
            established = True
        if r["owner"] != last_owner:
            last_owner, owner_since = r["owner"], r["frame"]
        age = r["frame"] - owner_since
        if not visible:
            continue
        if r["highlighted"] and not established:
            premature.append(r)
        elif r["owner"] is not None and age >= SETTLE:
            if not r["highlighted"]:
                missing.append(r)
            elif r["highlighted"] != [r["owner"]]:
                stale.append(r)
    return {"premature": premature, "stale": stale, "missing": missing,
            "established": established, "frames": len(tr)}


def report(cls):
    print()
    print(f"  visible frames with a PREMATURE highlight "
          f"(before any ownership):   {len(cls['premature'])}")
    print(f"  visible frames with a STALE highlight "
          f"(not the owner, past {SETTLE}):    {len(cls['stale'])}")
    print(f"  visible frames with a MISSING highlight "
          f"(owned, none shown):     {len(cls['missing'])}")
    print(f"  ownership established at all: {cls['established']}")
    for name in ("premature", "stale", "missing"):
        if cls[name]:
            r = cls[name][0]
            print(f"    first {name}: frame {r['frame']}, stage {r['stage']}, "
                  f"act_actor {r['act_actor']}, bt_actor {r['bt_actor']}, "
                  f"highlighted {r['highlighted']}, owner {r['owner']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--forced", type=int,
                    help="INSTRUMENTED: force this slot to act first "
                         "(0-3 a party member, 4-7 an enemy)")
    ap.add_argument("--stale-actor", action="store_true",
                    help="INSTRUMENTED PROBE: also pre-set bt_actor to 0, "
                         "recreating the pre-correction redraw condition")
    ap.add_argument("--rom")
    ap.add_argument("--map")
    ap.add_argument("--dbg")
    ap.add_argument("--entries", type=int, default=6)
    ap.add_argument("--frames", type=int, default=40)
    a = ap.parse_args()

    print("M2F2-PRES-001 -- HIGHLIGHT OWNERSHIP, FRAME BY FRAME")
    print("=" * 78)
    print()
    print("  A frame VIOLATES the requirement when a status row is rendered in")
    print("  the highlight glyph set while no party actor owns the turn.")
    print()

    if a.forced is not None:
        print(f"  **INSTRUMENTED FIXTURE** -- slot {a.forced} forced to the "
              f"head of the order.")
        print("  The entry is authentic; the order and the stage are injected.")
        print()
        order, tr, early = forced_first(a.forced, a.frames, a.stale_actor)
        print(f"  injected BEFORE any ownership was established: {early}")
        if not early:
            print("  **the injection happened after a real actor was already "
                  "published, so any leading highlight is a LEFTOVER of that "
                  "round and not a premature one**")
        print(f"  injected cb_order: {order}")
        print(f"      frame  stage        cur act bt ph mask fade  "
              f"highlighted  owner")
        for r in tr[:16]:
            print(f"      {r['frame']:>5}  {r['stage']:<12} "
                  f"{r['cursor']:>3} {r['act_actor']:>3} {r['bt_actor']:>2} "
                  f"{r['phase']:>2} {r['mask']:>4} {r['fade']:>4}  "
                  f"{str(r['highlighted']):<12} {r['owner']}")
        cls = classify(tr)
        report(cls)
        print()
        ok = (not cls["premature"]) and (not cls["missing"])
        print(f"  VERDICT: {'correct' if ok else 'INCORRECT'}")
        return 0 if ok else 1

    scenarios, violations_total, visible_violations = {}, 0, 0
    for entry in range(a.entries):
        s = support.BattleSession()
        s.nes.run_frames(40)
        s.enter_battle()
        tr = trace(s, a.frames)
        first = next((r["owner"] for r in tr if r["owner"] is not None), None)
        kind = ("party slot 0 first" if first == 0 else
                f"party slot {first} first" if first is not None else
                "no party actor within the window")
        # an enemy-first entry is one where the stage reached ACTIVE with an
        # enemy published before any party actor
        for r in tr:
            if (r["stage"] == "ACTIVE" and r["act_actor"] != CB_EMPTY
                    and r["act_actor"] >= ENEMY_BASE):
                kind = "enemy first"
                break
        cls = classify(tr)
        violations_total += (len(cls["premature"]) + len(cls["stale"])
                             + len(cls["missing"]))
        visible_violations += len(cls["premature"]) + len(cls["missing"])
        scenarios.setdefault(kind, []).append(entry)

        print(f"  --- entry {entry}: {kind}")
        print(f"      frame  stage        cur act bt ph mask fade  "
              f"highlighted  owner")
        for r in tr[:14]:
            print(f"      {r['frame']:>5}  {r['stage']:<12} "
                  f"{r['cursor']:>3} {r['act_actor']:>3} {r['bt_actor']:>2} "
                  f"{r['phase']:>2} {r['mask']:>4} {r['fade']:>4}  "
                  f"{str(r['highlighted']):<12} {r['owner']}")
        if len(tr) > 14:
            print(f"      ... {len(tr) - 14} further frames recorded")
        report(cls)
        print()

    print("  SCENARIO COVERAGE")
    for kind, which in sorted(scenarios.items()):
        print(f"    {kind:<34} entries {which}")
    print()
    print(f"  TOTAL frames with a highlight and no valid owner  "
          f"{violations_total}")
    print(f"  of which VISIBLE                                  "
          f"{visible_violations}")
    print()
    print(f"  VERDICT: {'NO premature highlight observed' if visible_violations == 0 else 'PREMATURE HIGHLIGHT REPRODUCED'}")
    return 0 if visible_violations == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
