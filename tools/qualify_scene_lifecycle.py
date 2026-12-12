#!/usr/bin/env python3
"""M2-E §11G: the execution-lifecycle oracle for the scene-return boundary.

    python3 -I tools/qualify_scene_lifecycle.py
    python3 -I tools/qualify_scene_lifecycle.py --artifacts /path/to/build

WHAT IT ASSERTS, AND WHY IT IS NOT A MEMORY ORACLE.

Assignment 021-A.1 §3 requires a control that detects prohibited exploration
execution "independently of visible corruption", and 021-B §4.1 requires this
oracle alongside the return boundary. The reason is measured, not theoretical:
on the accepted baseline a complete frame of exploration simulation runs after
`battle_restore` and before `load_scene`, and **it reads none of the 288
overlay bytes on that frame**, because entry at a completed step leaves `cam_x`
a multiple of 8 and one pixel of continuation movement crosses neither a tile
boundary nor an attribute-ownership boundary. So an oracle that asks "did the
restored scene come out wrong?" answers NO on a build with no boundary at all.

This oracle asks a different question: **did the prohibited code run?**

THE WINDOW, AND A CORRECTION TO §11G's DEFINITION.

§11G of the architectural assessment proposed the window
`[battle_restore entry, stream_prepare_scene return]`. That definition produces
FALSE POSITIVES, because `load_scene` itself calls five of the prohibited
routines as part of reconstruction -- `camera_commit`, `ms_begin`,
`player_draw`, `ent_draw_all`, `ms_end` -- and three of those run AFTER
`stream_prepare_scene` has returned. 021-B §4.1 requires the oracle to
"distinguish legitimate reconstruction routines from prohibited steady-state
simulation", so the window is:

    PHASE A   [battle_restore entry, load_scene entry)
              the transfer window. The overlay has no valid owner. Any entry
              to a steady-state exploration routine is a VIOLATION.

    PHASE B   load_scene's dynamic extent, detected by stack pointer rather
              than by address range, so every routine it calls at any depth is
              inside it. Prohibited-set entries here are RECONSTRUCTION. They
              are recorded and reconciled against an expected inventory, so a
              change in what reconstruction does is visible, but they are not
              violations.

VERDICT: PASS iff phase A records zero entries AND the window actually closed
(`load_scene` was reached) AND phase B's inventory matches.

A window that never closed would otherwise pass vacuously, which is the
seventh shape of vacuous test this project has recorded.
"""
import argparse
import bisect
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import support  # noqa: E402

#: Steady-state exploration simulation. `world_main`'s path from
#: `player_update` to `ms_end`, which is exactly the inventory the 021-A trace
#: observed on the baseline. Resolved from the linker map by name, never by
#: literal address.
PROHIBITED = [
    "player_update", "interact_update", "npc_tick", "ent_update_all",
    "camera_update", "stream_update", "camera_commit", "ms_begin",
    "player_draw", "ent_draw_all", "ms_end",
]

#: What `load_scene` legitimately re-enters from the prohibited set while it
#: reconstructs. 021-B §4.1 requires this inventory be RECONCILED against the
#: measured counts rather than assumed, and the reconciliation is exact:
#:
#:   camera_update  x1   `camera_init` calls it (camera.s)
#:   camera_commit  x2   ONCE as `camera_init`'s tail call, and once from
#:                       `load_scene` itself after the scene is drawn
#:   ms_begin       x1   `load_scene`'s closing composition, so the first
#:   player_draw    x1   restored frame carries the player and the NPCs
#:   ent_draw_all   x1   rather than the parked OAM `ms_init` left
#:   ms_end         x1
#:
#: A first version of this table guessed `camera_commit: 1` and omitted
#: `camera_update` entirely, and the oracle failed on a CORRECT build -- which
#: is the right failure: the inventory is part of the contract, so a change in
#: what reconstruction does must be read rather than absorbed.
EXPECTED_RECONSTRUCTION = {
    "camera_update": 1, "camera_commit": 2, "ms_begin": 1,
    "player_draw": 1, "ent_draw_all": 1, "ms_end": 1,
}

STEP_LIMIT = 6_000_000


class Oracle:
    def __init__(self, session):
        self.s = session
        sym = session.sym
        self.sym = sym
        self.restore = sym["battle_restore"]
        self.load_scene = sym["load_scene"]
        self.watch = {sym[n]: n for n in PROHIBITED}
        items = sorted((a, n) for n, a in sym.items() if 0x8000 <= a <= 0xFFFF)
        self._addrs = [a for a, _ in items]
        self._names = [n for _, n in items]

    def who(self, pc):
        i = bisect.bisect_right(self._addrs, pc) - 1
        return self._names[i] if i >= 0 else f"${pc:04X}"

    def run_one_round(self):
        """-> (phase_a, phase_b, instructions, closed) for one battle exit."""
        s, nes = self.s, self.s.nes
        s.chord(s.BATTLE_EXIT)

        phase_a = collections.Counter()
        phase_b = collections.Counter()
        order_a = []
        in_window = False
        in_load = False
        load_sp = None
        closed = False
        steps = 0
        while steps < STEP_LIMIT:
            pc = nes.cpu.pc
            if not in_window:
                if pc == self.restore:
                    in_window = True
                    start = steps
            else:
                if not in_load:
                    if pc == self.load_scene:
                        # ENTERED RECONSTRUCTION. Record the stack pointer so
                        # the extent is the DYNAMIC one: every routine
                        # load_scene calls, at any depth, is inside it.
                        in_load = True
                        closed = True
                        load_sp = nes.cpu.sp
                    else:
                        name = self.watch.get(pc)
                        if name is not None:
                            phase_a[name] += 1
                            if name not in order_a:
                                order_a.append(name)
                else:
                    if nes.cpu.sp > load_sp:
                        break               # load_scene returned
                    name = self.watch.get(pc)
                    if name is not None:
                        phase_b[name] += 1
            nes.step_instruction()
            steps += 1
        else:
            raise AssertionError("the instruction limit expired before "
                                 "load_scene returned")
        return phase_a, phase_b, order_a, steps - start, closed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifacts", help="a build/ directory to test instead "
                                       "of this tree's")
    ap.add_argument("--expect-fail", action="store_true",
                    help="invert the verdict: for the baseline demonstration "
                         "and the negative control, where violations are the "
                         "REQUIRED outcome")
    a = ap.parse_args()

    if a.artifacts:
        d = pathlib.Path(a.artifacts)
        rom = d / "jrpg-engine-demo.nes"
        mp = d / "jrpg-engine-demo.map"
        dbg = d / "jrpg-engine-demo.dbg"
        for p in (rom, mp, dbg):
            if not p.exists():
                raise SystemExit(f"missing artifact: {p}")

        class Sess(support.BattleSession):
            ARTIFACTS = staticmethod(lambda: (str(rom), str(mp), str(dbg)))
            REQUIRE = staticmethod(lambda: None)
        session_cls = Sess
        print(f"artifacts: {d}")
    else:
        session_cls = support.BattleSession
        print("artifacts: this tree's build/")

    import hashlib
    romfile = (pathlib.Path(a.artifacts) / "jrpg-engine-demo.nes"
               if a.artifacts
               else HERE.parent / "build" / "jrpg-engine-demo.nes")
    print(f"ROM sha256: {hashlib.sha256(romfile.read_bytes()).hexdigest()}")

    # TWO SCENARIOS, because §7 established that the boundary's necessity is
    # map-dependent in what it would CORRUPT, though not in what it EXECUTES.
    # A scrolling map with a staged column crossing and a direction held
    # through the exit is the harshest case; the boot map is the simplest.
    scenarios = [
        ("boot map (16x15, cannot scroll)", False, None),
        ("scrolling map, column staged, direction held through the exit",
         True, support.BUTTON_RIGHT),
    ]

    failures = 0
    for label, scrolling, hold in scenarios:
        print(f"\n{'=' * 70}\n{label}\n{'=' * 70}")
        s = session_cls()
        s.nes.run_frames(60)
        if scrolling:
            for _ in range(8):
                if s.u16("cam_max_x") != 0:
                    break
                s.cycle_map()
            assert s.u16("cam_max_x") != 0, "no scrolling map reached"
            for button in (support.BUTTON_RIGHT, support.BUTTON_LEFT):
                for _ in range(10):
                    if s.u8("str_staged") != 0:
                        break
                    s.nes.set_buttons(0, button)
                    s.nes.run_frames(2)
                    s.nes.set_buttons(0, 0)
                    s.nes.run_frames(22)
            assert s.u8("str_staged") != 0, "attr_stage was never staged"

        o = Oracle(s)
        s.enter_battle()
        if hold is not None:
            # START alone first: `bt_update` tests the d-pad before START and
            # each handler returns, so START together with a direction never
            # exits. The direction is held during `battle_fade_out`, which
            # reads no input, so it is still held on the continuation frame.
            s.chord(s.BATTLE_EXIT)
            s.nes.set_buttons(0, hold)
            pa, pb, order, n, closed = _resume(o)
        else:
            pa, pb, order, n, closed = o.run_one_round()

        total = sum(pa.values())
        print(f"window closed (load_scene reached): {closed}")
        print(f"instructions in the window: {n}")
        print(f"\nPHASE A -- transfer window, prohibited: {total} entries")
        for name in order:
            print(f"    {name:18s} x{pa[name]}")
        if not order:
            print("    (none)")
        print(f"\nPHASE B -- inside load_scene, reconstruction: "
              f"{sum(pb.values())} entries")
        for name, c in sorted(pb.items()):
            print(f"    {name:18s} x{c}")

        ok = closed and total == 0 and dict(pb) == EXPECTED_RECONSTRUCTION
        if not closed:
            print("\n  FAIL: load_scene was never reached -- the window never "
                  "closed, so a zero count would be vacuous")
        if total:
            print(f"\n  VIOLATION: {total} prohibited entries in the transfer "
                  f"window")
        if dict(pb) != EXPECTED_RECONSTRUCTION:
            print(f"\n  INVENTORY MISMATCH: reconstruction re-entered "
                  f"{dict(pb)}, expected {EXPECTED_RECONSTRUCTION}")
        print(f"\n  verdict: {'PASS' if ok else 'FAIL'}")
        failures += not ok

    print(f"\n{'=' * 70}")
    if a.expect_fail:
        if failures:
            print(f"EXPECTED FAILURE OBSERVED in {failures} of "
                  f"{len(scenarios)} scenarios -- the oracle discriminates.")
            return 0
        print("THE ORACLE DID NOT FAIL, AND IT WAS REQUIRED TO. "
              "It is not discriminating.")
        return 1
    if failures:
        print(f"FAIL: {failures} of {len(scenarios)} scenarios violated the "
              f"scene-return boundary.")
        return 1
    print(f"PASS: {len(scenarios)} of {len(scenarios)} scenarios. No "
          f"steady-state exploration routine executed in the transfer "
          f"window, the window closed in every scenario, and reconstruction's "
          f"inventory matched.")
    return 0


def _resume(o):
    """Trace from a battle exit whose START press has already been issued."""
    s, nes = o.s, o.s.nes
    phase_a, phase_b, order_a = collections.Counter(), collections.Counter(), []
    in_window = in_load = closed = False
    load_sp = None
    steps = 0
    start = 0
    while steps < STEP_LIMIT:
        pc = nes.cpu.pc
        if not in_window:
            if pc == o.restore:
                in_window = True
                start = steps
        elif not in_load:
            if pc == o.load_scene:
                in_load = True
                closed = True
                load_sp = nes.cpu.sp
            else:
                name = o.watch.get(pc)
                if name is not None:
                    phase_a[name] += 1
                    if name not in order_a:
                        order_a.append(name)
        else:
            if nes.cpu.sp > load_sp:
                break
            name = o.watch.get(pc)
            if name is not None:
                phase_b[name] += 1
        nes.step_instruction()
        steps += 1
    else:
        raise AssertionError("the instruction limit expired before "
                             "load_scene returned")
    return phase_a, phase_b, order_a, steps - start, closed


if __name__ == "__main__":
    sys.exit(main())
