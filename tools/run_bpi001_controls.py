#!/usr/bin/env python3
"""BPI-001's and BPI-001-R1's negative controls, with both halves reported.

    python3 -I tools/run_bpi001_controls.py [revision] [--only NAME]

**THESE SIX HAD NO DRIVER AND THAT WAS A REPORTING DEFECT, NOT AN OVERSIGHT
WORTH HIDING.** BPI-001 wrote five controls, swept them by hand and quoted
"five, all discriminating" in its report -- while `HostNegativeControlAnchors`
reads only `run_farcall_controls.sh` and `HostPythonDriverControlAnchors` reads
only the five Python drivers it names, so not one of the five was anchor-checked
by the gate. 020-G §4 makes two checks mandatory for any qualification and a
report may not quote a control count without them. The first draft of
BPI-001's report said the gate had re-established that their patches still
apply; it had not, and the fix is to make that true rather than to reword it.

**WHY NOT `run_farcall_controls.sh`.** That driver expresses one kind of
check, a `unittest -k` selection. Three of these six do not have that shape:
two are measured by MESEN ITEMS, because the targeting oracle that catches
them reads the rendered interface, and one discriminates by THE BUILD BEING
REFUSED -- `BT_PANEL_NAME_MAX` bounds nothing at run time, so the asset
compiler's refusal is the only protection the name field has and the only
thing a control can break. `run_overlay_controls` already runs all four kinds,
so its primitives are imported rather than copied -- a second copy of a runner
is the same defect as a second copy of an oracle, which this project has paid
for four times.

Two small generalisations were made there to allow it, both preserving the
overlay driver's behaviour exactly: a `mesen` check carries the text its
intended assertion must contain, instead of that text being hardcoded for the
overlay set's two controls; and a `unit` check carries the test tree it
discovers from, because the pose-precedence oracle is GAME-OWNED and lives
outside `tests/`.
"""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from run_overlay_controls import (Check, run_mesen, run_unit,  # noqa: E402
                                  sh)

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/bpi001-controls")
GAME_TESTS = "game/celestina-demo/tests"


def battle(key):
    """A selection from the inherited battle suite."""
    return Check("unit", key, "test_emulated_battle.py")


def host(key):
    """A selection from the host suite."""
    return Check("unit", key, "test_host_world.py")


def combat(key):
    """An unaffected must-pass selection from the inherited combat suite."""
    return Check("unit", key, "test_emulated_combat.py")


def game(key, pattern="test_game_celestina_battle.py"):
    """A GAME-OWNED selection, discovered from the game's own test tree."""
    return Check("unit", key, pattern, root=GAME_TESTS)


#: **THE TARGETING DEFECT MANIFESTS AS A TURN STALL, NOT AS A MESSAGE SAYING
#: "DEFEATED".** The first registration attributed these two controls on the
#: word "defeated" and both reported NOT PROVEN while the item was failing
#: eight checks -- a reporting error, not a weak oracle. With the pointer able
#: to rest on a defeated enemy, confirming an action does nothing at all, so
#: the round never grants the next turn: exactly the "four A presses do
#: nothing" BPI-001 §2 measured by hand. This is the assertion that observes
#: it.
TURN_STALL = "no scheduled party turn became owned"


def mesen(item, want):
    """A pinned-Mesen item, with the text its intended failure must carry.

    The driver requires the failure NAME the intended assertion rather than
    being any failure at all -- a control that crashes the item proves the
    emulator notices a broken build and nothing about the oracle.
    """
    return Check("mesen", item, want=want)


def static(message):
    """THE BUILD REFUSAL IS THE EVIDENCE, and it must be the NAMED guard."""
    return Check("static", message)


#: name -> (patch, make target, must_fail, must_pass, needs_game)
#
# THE MUST-PASS HALF IS AS LOAD BEARING AS THE MUST-FAIL HALF. A control that
# broke everything would prove only that the suite notices a broken build.
CONTROLS = {
    # ---- BPI-001-A: the targeting eligibility predicate ----
    "targetcontig": (
        "break_target_contiguous.py", "world",
        [mesen("world-battle", TURN_STALL)],
        [battle("EmulatedBattleTargetMode"),
         combat("EmulatedCombatInitialization")],
        False,
    ),
    "attacknosettle": (
        "break_attack_no_settle.py", "world",
        [mesen("world-battle", TURN_STALL)],
        [battle("EmulatedBattleTargetMode"),
         combat("EmulatedCombatInitialization")],
        False,
    ),
    # ---- BPI-001-B: the derived resting pose ----
    # **THE ORACLE IS GAME-OWNED AND SO THE GAME ROM MUST BE BUILT IN THE
    # MUTATED WORKTREE.** The precedence is observed on the Celestina
    # demonstration ROM's party rather than on the engine's placeholder
    # roster, and its `setUpClass` SKIPS when that ROM is absent -- which the
    # first registration produced: `OK (skipped=1)`, `Ran 0 tests`, reported
    # as a STALE KEY. The key was never stale; nothing had built the artifact
    # it reads.
    "poseprio": (
        "break_pose_priority.py", "world",
        [game("GameEmulatedPosePrecedence")],
        [battle("EmulatedBattleInterface")],
        True,
    ),
    # ---- BPI-001-C: the action sequencer ----
    "animhold": (
        "break_anim_hold.py", "world",
        [mesen("world-battle-poses", "WALK")],
        [mesen("world-combat", "")],
        False,
    ),
    # ---- BPI-001-D: the nine-character name field ----
    # **THE ENGINE DOES NOT BOUND THE NAME WRITE AND THAT IS WHY THIS IS A
    # STATIC CONTROL.** Nothing reads `BT_PANEL_NAME_MAX` at run time -- only
    # `BT_PANEL_NAME_COL`, the write position -- and `wtext_write` runs to the
    # NUL terminator, so a name too wide for the field overruns the HP figure
    # with no refusal and no counter. The asset compiler's refusal is the ONLY
    # protection, so the build failing IS the discrimination.
    #
    # **AND IT IS THE *GAME* BUILD THAT MUST BE REFUSED, WHICH IS THE WHOLE
    # POINT OF THE CONTROL.** The engine's own placeholder roster has no name
    # longer than eight characters, so narrowing the field changes nothing
    # there and the `world` build SUCCEEDS -- correctly. Only the game root
    # carries `CELESTINA`. The first registration attributed the refusal to
    # the world build and reported NOT PROVEN on a control that was working:
    # BPI-001 §5's measured result is "the game build is refused, the engine
    # ROM still builds", and BOTH halves are build outcomes.
    "panelname": (
        "break_panel_name_width.py", "world",
        [static("would be drawn over the HP figure")],
        [],
        True,
    ),
    # ---- BPI-001-R1: duration and reach, decoupled ----
    "r1reach": (
        "break_r1_recoupled_reach.py", "world",
        [battle("test_the_actor_advances_and_returns"),
         host("test_the_reach_is_not_derived_from_the_duration"),
         mesen("world-battle-poses", "peak displacement")],
        # The duration, the sequence and DEFEND are untouched by a reach
        # change, which is what makes this control narrow rather than broad.
        [host("test_the_executive_pacing_figures_are_the_ones_in_the_rom"),
         combat("EmulatedCombatInitialization")],
        False,
    ),
}

#: Nothing is retired yet. The table exists so a future retirement is recorded
#: with its reason rather than quietly vanishing -- a control that disappears
#: from a driver is indistinguishable from one nobody noticed was stale.
RETIRED = {}


def main():
    args = list(sys.argv[1:])
    only = None
    if "--only" in args:
        only = args[args.index("--only") + 1]
    rev = next((a for a in args if not a.startswith("--") and a != only),
               "HEAD")
    names = [only] if only else list(CONTROLS)
    OUT.mkdir(parents=True, exist_ok=True)
    results = {}
    for name in names:
        patch, target, must_fail, must_pass, needs_game = CONTROLS[name]
        print("=" * 70)
        print(f"CONTROL: {name}  ({patch} -> {target})")
        print("=" * 70, flush=True)
        # A UNIQUE WORKTREE PATH PER RUN. An aborted run leaves a directory
        # `isolated_build.sh` then correctly refuses, and a driver that reuses
        # one path reports BUILD FAILED for a reason unrelated to the control.
        wt = pathlib.Path(f"/tmp/bpi001-ctl-{name}-{os.getpid()}")
        log = OUT / f"{name}.build.log"
        rc = sh(["bash", str(REPO / "tools" / "isolated_build.sh"), rev,
                 str(wt), f"tools/{patch}", target], log=log)
        rc = rc[0] if isinstance(rc, tuple) else rc
        text = log.read_text() if log.exists() else ""

        # **THE GAME ROM, BUILT IN THE MUTATED WORKTREE.** Three of these six
        # need it and for two different reasons. A game-owned oracle READS it
        # and skips without it, which reports as a stale key rather than as a
        # missing artifact; and the name-field control is refused only by the
        # game roster, because the engine's placeholder names all fit. Its
        # output is kept SEPARATE from the world build's so a `static` check
        # is attributed to the build it actually names.
        game_rc, game_text = None, ""
        if needs_game and rc == 0:
            glog = OUT / f"{name}.gamebuild.log"
            g = sh(["sh", "game/celestina-demo/build-ch002c.sh"],
                   cwd=wt, log=glog)
            game_rc = g[0] if isinstance(g, tuple) else g
            game_text = glog.read_text() if glog.exists() else ""
            print(f"  game build: {'refused' if game_rc else 'built'}"
                  f" -- see {glog}")

        verdicts = []
        statics = [c for c in must_fail if c.kind == "static"]
        if statics and needs_game:
            # The refusal under test is the GAME build's, and the world build
            # succeeding is the must-pass half rather than a precondition.
            for c in statics:
                if rc != 0:
                    verdicts.append((False, str(c),
                                     "the ENGINE build failed, so the control "
                                     "is too broad to say anything about the "
                                     "game roster"))
                elif game_rc == 0:
                    verdicts.append((False, str(c),
                                     "the game build SUCCEEDED; the compiler "
                                     "did not refuse the over-wide name"))
                elif c.spec in game_text:
                    verdicts.append((True, str(c),
                                     "the game build was refused by the NAMED "
                                     "compiler guard, and the engine ROM still "
                                     "built"))
                else:
                    verdicts.append((False, str(c),
                                     "the game build failed for some OTHER "
                                     "reason, which proves nothing about the "
                                     "guard"))
            statics = []                       # handled; do not re-handle
            must_fail = [c for c in must_fail if c.kind != "static"]
        if statics:
            for c in statics:
                if rc == 0:
                    verdicts.append((False, str(c), "the build SUCCEEDED; the "
                                                    "compiler did not refuse "
                                                    "it"))
                elif c.spec in text:
                    verdicts.append((True, str(c),
                                     "refused by the NAMED compiler guard"))
                else:
                    verdicts.append((False, str(c),
                                     "the build failed for some OTHER reason, "
                                     "which proves nothing about the guard"))
        elif rc != 0:
            print(f"  BUILD FAILED -- see {log}")
            results[name] = (False, "build failed")
            sh(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)
            continue

        # A static control's build does not exist, so nothing else can run
        # against it. Every other check needs the mutated artifact.
        runnable = ([(c, True) for c in must_fail if c.kind != "static"]
                    + [(c, False) for c in must_pass]) if not statics else []
        for c, expect_fail in runnable:
            clog = OUT / f"{name}.{c.kind}.{c.spec.replace('/', '_')}.log"
            if c.kind == "unit":
                r = run_unit(wt, c, clog)
                if r["ran"] == 0:
                    verdicts.append((False, str(c),
                                     "SELECTED NO TESTS -- STALE KEY"))
                elif expect_fail:
                    ok = r["failures"] > 0
                    verdicts.append((ok, str(c),
                                     f"{r['failures']} assertion failure(s) "
                                     f"of {r['ran']}" if ok else
                                     "no assertion failure -- NOT "
                                     "DISCRIMINATING"))
                else:
                    ok = r["failures"] == 0 and r["errors"] == 0
                    verdicts.append((ok, str(c),
                                     f"{r['ran']} passed" if ok else
                                     f"{r['failures']}f/{r['errors']}e in a "
                                     f"MUST-PASS selection"))
            else:                                   # mesen
                r = run_mesen(wt, c, clog, c.want or None)
                if expect_fail:
                    ok = (r["rc"] != 0 and not r["traceback"]
                          and (r["attributed"] is not False))
                    verdicts.append((ok, str(c),
                                     f"failed through the intended assertion "
                                     f"({len(r['fails'])} failing check(s))"
                                     if ok else
                                     ("the item CRASHED" if r["traceback"]
                                      else "did not fail through the intended "
                                           "assertion")))
                else:
                    ok = r["rc"] == 0
                    verdicts.append((ok, str(c), "the item passed" if ok else
                                     "the item FAILED -- too broad"))

        for ok, what, why in verdicts:
            print(f"  {'PASS' if ok else '**FAIL**':10} {what:52} {why}")
        results[name] = (bool(verdicts) and all(v[0] for v in verdicts), "")
        sh(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)

    print("=" * 70)
    bad = [n for n, (ok, _w) in results.items() if not ok]
    for n, (ok, why) in sorted(results.items()):
        print(f"  {'DISCRIMINATING' if ok else '*** NOT PROVEN':18} {n}  {why}")
    print(f"\n  {len(results)} control(s), {len(results) - len(bad)} "
          f"discriminating, {len(bad)} not proven")
    print(f"  {len(RETIRED)} retired")
    print("\n  READ THE PER-CONTROL HALVES, NOT THIS SUMMARY. \"19 controls\" "
          "was true\n  of M2-D and three of them verified nothing.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
