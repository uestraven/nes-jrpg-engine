#!/usr/bin/env python3
"""022-E.2 -- the negative controls for the PRODUCTION scheduler.

Six objectives, each discriminating a claim the production implementation
makes that the feasibility either did not make or made differently. They are
NOT a re-run of NC01-NC29: those were measured against the prototype and the
isolated integration and their evidence stands. What is new here is that the
code under test is committed production source, so a control patches
`src/world/combat_sched.s`, `combat_adapt.s`, `battle.s` or `battle_entry.s`
directly and needs no integration patch applied ahead of it.

EACH CONTROL MUST SATISFY THE SAME THREE THINGS 020-G §4 made mandatory:

  the patch MUST APPLY to the current sources;
  the MUST-FAIL check must SELECT A NON-ZERO NUMBER OF TESTS and fail;
  the MUST-PASS check must select tests too, and must pass.

**THE MUST-PASS HALVES CARRY THE FINDINGS HERE.** Two of them are the point of
the control rather than a sanity check: NC30's counter-arrival check passes
under an incoherent read, so an oracle that merely watches the counter reach
the seed is blind to the defect; and NC31 leaves every ownership oracle
passing, because the gate still refuses an unowned stage and only the
ACCEPTED-edge half changes.

Worktrees carry a UNIQUE PATH PER RUN and a cleanup failure is REPORTED rather
than swallowed.
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/production-controls")
RUN_ID = os.getpid()
ROM = "build/jrpg-engine-demo.nes"
MAP = "build/jrpg-engine-demo.map"
DBG = "build/jrpg-engine-demo.dbg"


class Tool:
    """A qualification tool that must exit non-zero to discriminate."""

    def __init__(self, script, args=()):
        self.script, self.args = script, list(args)
        self.key = script

    def __str__(self):
        return f"tool:{self.script}"

    def run(self, wt, log):
        cmd = [sys.executable, "-I", str(wt / "tools" / self.script)]
        for a in self.args:
            cmd.append(a.replace("@WT@", str(wt)))
        r = subprocess.run(cmd, cwd=wt, capture_output=True, text=True)
        text = r.stdout + r.stderr
        log.write_text(text)
        # **A MISSING SCRIPT IS NOT A DISCRIMINATING FAILURE.** Measured: a
        # tool added but not yet committed is absent from the worktree, and
        # `can't open file ...` exited non-zero -- which the driver read as
        # "failed as required". 022-E.2 supplement §3 forbids an arbitrary
        # exception satisfying a must-fail selection, and this is that defect
        # in the production driver rather than the NC one. Zero selected
        # checks is how the driver already reports a stale key.
        if ("can't open file" in text or "No such file or directory" in text
                or "ModuleNotFoundError" in text):
            return r.returncode, text, 0
        # A tool is one check; it always "selects" one.
        return r.returncode, text, 1


class Unit:
    """A test selection, host or emulated."""

    def __init__(self, key, pattern="test_host_*.py"):
        self.key, self.pattern = key, pattern

    def __str__(self):
        return f"unit:{self.key}"

    def run(self, wt, log):
        r = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests",
             "-p", self.pattern, "-k", self.key, "-v"],
            cwd=wt, capture_output=True, text=True)
        txt = r.stdout + r.stderr
        log.write_text(txt)
        n = 0
        for line in txt.splitlines():
            if line.startswith("Ran ") and " test" in line:
                try:
                    n = int(line.split()[1])
                except ValueError:
                    pass
        return r.returncode, txt, n


def rom_tool(script, extra=()):
    return Tool(script, ["--rom", "@WT@/" + ROM, "--map", "@WT@/" + MAP,
                         "--dbg", "@WT@/" + DBG, *extra])


#: name -> (patch, build targets, must-fail checks, must-pass checks)
CONTROLS = {
    # ---- P05, the one substantive deviation from accepted feasibility code --
    "incoherent_seed": (
        "break_prod_incoherent_seed.py", [],
        [Tool("qualify_production_rng.py",
              ["--module", "@WT@/src/world/combat_sched.s"]),
         Unit("test_the_seed_reads_the_frame_counter_coherently")],
        # **THE FINDING IS IN THIS HALF.** R5 watches the counter arrive in
        # both bytes of the seed and passes under the broken read, so a
        # qualification built around "the counter reaches the seed" would
        # have reported this defect as absent.
        [Unit("HostCombatOverlayLedger")]),

    # ---- P03, the accepted-edge half the feasibility did not cover ---------
    "edge_on_refusal_only": (
        "break_prod_edge_on_refusal_only.py", ["world"],
        [Unit("test_one_logical_iteration_consumes_at_most_one_input_edge")],
        # **EVERY OWNERSHIP ORACLE STILL PASSES**: the gate still refuses an
        # unowned stage, and only the accepted-edge half changed. A bypass
        # control cannot say this.
        [rom_tool("qualify_input_ownership.py")]),

    # ---- P02, the input-ownership boundary itself -------------------------
    "input_gate": (
        "break_integ_input_gate.py", ["world"],
        [rom_tool("qualify_input_ownership.py")],
        [rom_tool("qualify_integrated_lifecycle.py")]),

    # ---- P06, the retired manual actor cycle (022-E.2-R B1) ---------------
    # **022-E.2 SUPPLEMENT §2: NEXT-UPDATE RESTORATION IS NOT PREVENTION.**
    # The first disposition recorded this as a prevented condition because
    # `cb_sync_actor` restores `bt_actor` on the next frame. The review
    # rejects that: a TRANSIENT unauthorized presentation actor is still an
    # unauthorized actor selection. The must-fail half is now the STRUCTURAL
    # retirement test plus the instruction-level observer, which reports
    # whether `bt_next_actor` is entered at all and whether `bt_actor` ever
    # holds a value the scheduler had not published AT THAT INSTANT.
    #
    # On the clean build: `bt_next_actor` entered **0** times, 0 writes to
    # `bt_actor`, 0 unauthorized values, 0 frames of disagreement.
    "manual_cycle": (
        "break_prod_manual_cycle.py", ["world"],
        [Unit("HostSchedulerDiscipline"),
         rom_tool("qualify_manual_cycle.py")],
        # The composition is unaffected either way, which is why it stays.
        [Unit("EmulatedBattleComposition", "test_emulated_battle.py")]),

    # ---- 022-E.3 §4 B1: the ROM-level mandatory objectives ----------------
    "cancel_consumes": (
        "break_prod_cancel_consumes.py", ["world"],
        [rom_tool("qualify_integrated_lifecycle.py")],
        # The composition is untouched by when a turn is consumed.
        [Unit("EmulatedBattleComposition", "test_emulated_battle.py")]),
    "enemy_to_party": (
        "break_prod_enemy_to_party.py", ["world"],
        [rom_tool("qualify_integrated_lifecycle.py"),
         Unit("test_an_enemy_actor_never_becomes_a_party_array_index",
              "test_emulated_scheduler.py")],
        [Unit("EmulatedBattleComposition", "test_emulated_battle.py")]),
    "no_invalidation": (
        "break_prod_no_invalidation.py", ["world"],
        [Unit("EmulatedCombatFormationReplacement",
              "test_emulated_combat.py")],
        # An environment-only recomposition is unaffected: the mutation only
        # redirects the FORMATION case, so the preservation half still holds.
        [Unit("EmulatedCombatEnvironmentPreservation",
              "test_emulated_combat.py")]),

    "presentation_advances": (
        "break_prod_presentation_advances.py", ["world"],
        [rom_tool("qualify_presentation_isolation.py")],
        [Unit("EmulatedBattleComposition", "test_emulated_battle.py")]),

    # ---- P09, banked execution --------------------------------------------
    "double_scene_call": (
        "break_integ_double_scene_call.py", ["world"],
        [rom_tool("qualify_scene_calls.py")],
        # **NOT THE LIFECYCLE.** Measured: calling `bt_update` twice per
        # iteration ticks the animation twice and the lifecycle oracle fails
        # too, so it cannot say "the oracle noticed" rather than "nothing
        # worked". The composition is genuinely blind to the duplicate call,
        # which is the point of the per-iteration count.
        [Unit("EmulatedBattleComposition", "test_emulated_battle.py")]),
    "far_nesting": (
        "break_integ_far_nesting.py", ["world"],
        [rom_tool("measure_sched_frames.py", ["--frames", "240"])],
        # **NOT `HostSchedulerDiscipline`.** It asserts neither bank-4 nor
        # bank-5 module names `far_call`, which is exactly what this control
        # violates -- so it fails for the right reason and makes the verdict
        # unreadable. 020-G's rule about a must-pass key that contains the
        # defect applies to a static source check as much as to a class.
        [rom_tool("qualify_input_ownership.py")]),
    "far_excess": (
        "break_integ_far_excess.py", ["world"],
        [rom_tool("measure_sched_frames.py", ["--frames", "240"])],
        [Unit("HostSchedulerDiscipline")]),
}

#: **RETIRED WITH A RECORDED REASON, NOT DELETED.** A control that quietly
#: vanishes from a driver is indistinguishable from one nobody noticed was
#: stale -- the lesson `run_dispatch_controls.py`'s table carries.
RETIRED = {
    "integrate_input_gate_bypass.py":
        "superseded by break_integ_input_gate.py applied directly to "
        "production source; the integration no longer needs a patch layer",
    "integrate_double_scene_call.py": "same -- the patch layer is retired",
    "integrate_nc19_nesting.py": "same -- the patch layer is retired",
    "integrate_nc19_excess.py": "same -- the patch layer is retired",
    "integrate_sched_e1g.py":
        "the isolated integration patch; 022-E.2 moved its four edits into "
        "committed production source. Retained as the feasibility record of "
        "what was integrated and how",
    "integrate_sched_e1g_fast.py":
        "CB_FAST_PLAYBACK; §10.1 forbids accelerated playback in the "
        "ordinary production ROM and it is not carried",
}


def sh(cmd, cwd, log):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    log.write_text(r.stdout + r.stderr)
    return r.returncode, r.stdout + r.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("revision", nargs="?", default="HEAD")
    ap.add_argument("--only", action="append")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    names = a.only or list(CONTROLS)
    results = {}

    for name in names:
        patch, targets, must_fail, must_pass = CONTROLS[name]
        print("=" * 72)
        print(f"CONTROL: {name}  ({patch})")
        print("=" * 72, flush=True)
        wt = pathlib.Path(f"/tmp/production-control-{name}-{RUN_ID}")
        if wt.exists():
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                           cwd=REPO, capture_output=True)
            try:
                shutil.rmtree(wt)
            except OSError as exc:
                print(f"  cannot reclaim {wt}: {exc}", flush=True)

        rc, _ = sh(["git", "worktree", "add", "--detach", str(wt), a.revision],
                   REPO, OUT / f"{name}.worktree")
        if rc:
            print("  *** could not create the worktree")
            results[name] = False
            continue

        rc, txt = sh([sys.executable, "-I", str(REPO / "tools" / patch)],
                     wt, OUT / f"{name}.patch")
        if rc or "negative control applied" not in txt:
            print("  *** THE PATCH DID NOT APPLY -- the control proves "
                  "nothing")
            if txt.strip():
                print("     " + txt.strip().splitlines()[-1][:120])
            results[name] = False
            continue
        print("  patch applied", flush=True)

        built = True
        for tgt in targets:
            if tgt == "world":
                rc, _ = sh(["make", "world-assets"], wt,
                           OUT / f"{name}.assets")
                if rc == 0:
                    rc, _ = sh(["make", "world"], wt,
                               OUT / f"{name}.build-world")
            else:
                rc, _ = sh(["make", tgt], wt, OUT / f"{name}.build-{tgt}")
            if rc:
                print(f"  *** BUILD FAILED for target {tgt}")
                built = False
                break
        if targets and not built:
            results[name] = False
            continue
        if targets:
            print(f"  built: {', '.join(targets)}", flush=True)

        verdicts = []
        if not must_fail:
            print("  CONDITION PREVENTED BY A SECOND MECHANISM -- the "
                  "must-fail half is deliberately empty; see the table's "
                  "note for the measured reason")
        for c in must_fail:
            rc, txt, n = c.run(wt, OUT / f"{name}.mustfail.{c.key}.log")
            if n == 0:
                verdicts.append((False, "MUST FAIL", str(c),
                                 "SELECTED NO TESTS -- STALE KEY"))
            elif rc != 0:
                verdicts.append((True, "MUST FAIL", str(c),
                                 f"{n} check(s) selected, failed as required"))
            else:
                verdicts.append((False, "MUST FAIL", str(c),
                                 f"{n} check(s) selected and ALL PASSED"))
        for c in must_pass:
            rc, txt, n = c.run(wt, OUT / f"{name}.mustpass.{c.key}.log")
            if n == 0:
                verdicts.append((False, "MUST PASS", str(c),
                                 "SELECTED NO TESTS -- STALE KEY"))
            elif rc == 0:
                verdicts.append((True, "MUST PASS", str(c),
                                 f"{n} check(s) passed"))
            else:
                verdicts.append((False, "MUST PASS", str(c),
                                 f"{n} check(s) selected and FAILED -- the "
                                 f"control broke more than it should"))

        for good, half, what, why in verdicts:
            print(f"  [{'OK ' if good else '!! '}] {half:9s} {what:52s} {why}")
        results[name] = all(g for g, _h, _w, _y in verdicts)
        verdict = ("CONDITION PREVENTED (reconfirmed)" if not must_fail
                   else "DISCRIMINATING" if results[name] else "NOT PROVEN")
        print(f"  => {name}: {verdict}",
              flush=True)

        subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                       cwd=REPO, capture_output=True)
        if wt.exists():
            try:
                shutil.rmtree(wt)
            except OSError as exc:
                print(f"  cannot reclaim {wt}: {exc}", flush=True)

    print()
    print("=" * 72)
    print("SUMMARY -- READ THE PER-CONTROL HALVES ABOVE, NOT THIS LINE")
    print("=" * 72)
    for name in names:
        print(f"  {name:28s} "
              f"{'DISCRIMINATING' if results.get(name) else 'NOT PROVEN'}")
    print(f"\n  {sum(results.values())} of {len(names)} discriminating")
    print(f"  {len(RETIRED)} retired objectives, each with a recorded reason")
    return 0 if all(results.get(n) for n in names) else 1


if __name__ == "__main__":
    raise SystemExit(main())
