#!/usr/bin/env python3
"""The negative controls 022-C §14 requires, fourteen of them.

EACH CONTROL MUST SATISFY THREE THINGS, and this driver checks all three
because 020-G §4 made two of them mandatory and M2-D paid an hour learning
why:

  the patch MUST APPLY to the current sources -- a control anchored on code a
    later assignment rewrote prints BUILD FAILED and proves nothing;
  the MUST-FAIL check must SELECT A NON-ZERO NUMBER OF TESTS -- `unittest -k`
    with a name nothing matches exits non-zero under discovery, which a driver
    can misread as "failed as required";
  the MUST-PASS check must select tests too, and must pass.

**AND THE MUST-PASS HALF IS NOT DECORATION HERE.** Most of these controls
break the combatant model and nothing else, so the layout tests, the asset
tests and the composition tests must all still pass -- a control that broke
the build would fail the must-fail half for the wrong reason, and the
must-pass half is what distinguishes "the oracle noticed" from "nothing
worked".

WHY MOST CONTROLS RUN EMULATED TESTS. The model is established by production
code and read from RAM, so a host test cannot see a wrong VALUE -- only a
wrong LAYOUT. `HostCombatOverlayLedger` covers the layout and is the
must-pass half of almost every control; the discriminating oracle is
`test_emulated_combat.py`.

Worktrees carry a UNIQUE PATH PER RUN and a cleanup failure is REPORTED
rather than swallowed: an aborted run can leave a directory without owner
write permission, and `ignore_errors=True` hid that until every later run of
the same control reported BUILD FAILED for a reason unrelated to the control.
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/combat-controls")
RUN_ID = os.getpid()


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


def E(key):
    """An emulated-combat selection."""
    return Unit(key, "test_emulated_combat.py")


def B(key):
    """An emulated-battle selection -- the inherited scene behaviour."""
    return Unit(key, "test_emulated_battle.py")


# name -> (patch, targets to build, must-fail checks, must-pass checks)
CONTROLS = {
    # ---- the model is not established at all ----
    "init_absent": (
        "break_combat_init_absent.py", ["world"],
        [E("EmulatedCombatInitialization")],
        [Unit("HostCombatOverlayLedger")]),
    "scalars_absent": (
        "break_combat_scalars_absent.py", ["world"],
        # Deliberately NOT the per-combatant class: the slots are still
        # right, and a control whose must-fail key names a test the defect
        # cannot reach reports as non-discriminating. 020-G's lesson.
        [E("test_the_turn_order_is_the_identity_permutation"),
         E("test_the_rng_is_seeded_non_zero")],
        # **NOT `EmulatedCombatInitialization`, WHICH CONTAINS BOTH MUST-FAIL
        # TESTS.** The first version used the class and the control reported
        # NOT PROVEN with "the control broke more than it should" -- while
        # both must-fail halves were OK. A must-pass key that is a superset
        # of a must-fail key can never pass, and the verdict says nothing
        # about the control. `HostPythonDriverControlAnchors` now forbids the
        # overlap. The per-combatant tests are what the defect genuinely
        # cannot reach: `init_scalars` writes no per-slot array.
        [E("test_the_party_slots_are_derived_from_persistent_party_state"),
         E("test_the_enemy_slots_are_the_selected_formation")]),
    "party_absent": (
        "break_combat_party_absent.py", ["world"],
        [E("test_the_party_slots_are_derived_from_persistent_party_state")],
        [E("test_the_enemy_slots_are_the_selected_formation")]),
    "enemies_absent": (
        "break_combat_enemies_absent.py", ["world"],
        [E("test_the_enemy_slots_are_the_selected_formation")],
        [E("test_the_party_slots_are_derived_from_persistent_party_state")]),

    # ---- the per-round fields ----
    "volatile_not_cleared": (
        "break_combat_volatile_not_cleared.py", ["world"],
        [E("EmulatedCombatFormationReplacement")],
        [Unit("HostCombatOverlayLedger")]),
    "mark_cleared_to_zero": (
        "break_combat_mark_cleared_to_zero.py", ["world"],
        [E("test_every_volatile_field_starts_cleared_and_the_mark_is_the_sentinel")],
        [E("test_the_turn_order_is_the_identity_permutation")]),

    # ---- the lifecycle discriminator ----
    "newform_never_raised": (
        "break_combat_newform_never_raised.py", ["world"],
        [E("EmulatedCombatFormationReplacement")],
        # The scene still composes correctly, which is the point: every
        # composition oracle is blind to this.
        [B("EmulatedBattleComposition")]),
    "newform_always_raised": (
        "break_combat_newform_always_raised.py", ["world"],
        [E("EmulatedCombatEnvironmentPreservation")],
        [E("EmulatedCombatInitialization")]),
    "redraw_cleared_early": (
        "break_combat_redraw_cleared_early.py", ["world"],
        [E("test_the_party_survives_a_formation_replacement"),
         E("test_the_scene_scalars_survive_a_formation_replacement")],
        [E("EmulatedCombatInitialization")]),
    "newform_not_consumed": (
        "break_combat_newform_not_consumed.py", ["world"],
        [E("test_the_formation_signal_is_consumed")],
        [E("EmulatedCombatInitialization")]),

    # ---- THE REJECTED DESIGN ----
    "identity_comparison": (
        "break_combat_identity_comparison.py", ["world"],
        [E("EmulatedCombatFormationReplacement")],
        # **EVERY COMPOSITION ORACLE STILL PASSES**, which is the finding
        # this control exists to record.
        [B("EmulatedBattleComposition")]),
    "party_rederived": (
        "break_combat_party_rederived.py", ["world"],
        [E("test_the_party_survives_a_formation_replacement")],
        [E("test_the_enemy_slots_are_the_selected_formation")]),

    # ---- the RNG and the compiler ----
    "rng_seed_zero": (
        "break_combat_rng_seed_zero.py", ["world"],
        [E("test_the_rng_is_seeded_non_zero")],
        [E("EmulatedCombatFormationReplacement")]),
    # ---- the three paths 022-C's final disposition item 4 asked about ----
    # **REUSED WHERE APPLICABLE, NEW WHERE NOT.** `party_absent` already
    # breaks the A13 and A16 tests, but for the WRONG REASON -- it removes
    # `init_party` entirely, so the slot is never written at all and the
    # tests fail on an absent initializer rather than on a wrong decision.
    # A control must break the thing the test is about.
    "alive_unconditional": (
        "break_combat_alive_unconditional.py", ["world"],
        [E("test_a_member_at_zero_hp_enters_incapacitated")],
        # The alive case must STILL PASS: the defect sets the bit always, so
        # a control that broke both halves would not distinguish "the test
        # reads the bit" from "the test reads nothing".
        [E("test_a_member_above_zero_hp_enters_alive"),
         E("test_the_party_slots_are_derived_from_persistent_party_state")]),
    "party_writeback": (
        "break_combat_party_writeback.py", ["world"],
        [E("EmulatedCombatPartyPersistence")],
        # **EVERY SYMMETRIC COMPARISON STILL PASSES**, which is the finding:
        # `cb_hp_lo` equals `pty_hp_lo` either way, because the defect makes
        # the party match the model instead of the other way round.
        [E("test_the_effective_statistic_currently_equals_the_base")]),
    "empty_slot_skipped": (
        "break_combat_empty_slot_skipped.py", ["world"],
        [E("test_an_unoccupied_party_slot_becomes_an_empty_combatant")],
        [E("test_the_occupied_slots_either_side_are_unaffected")]),

    "stats_unvalidated": (
        "break_combat_stats_unvalidated.py", [],
        [Unit("HostBattleCombatValidation")],
        [Unit("HostBattleEnemyCombatStats")]),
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
        wt = pathlib.Path(f"/tmp/combat-control-{name}-{RUN_ID}")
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
                # ASSETS FIRST. "Regenerating assets is a build": linking
                # against stale generated tables compares new tables with an
                # old ROM, and the symptom is arithmetic that cannot be wrong.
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
        for c in must_fail:
            rc, txt, n = c.run(wt, OUT / f"{name}.mustfail.{c.key}.log")
            if n == 0:
                verdicts.append((False, "MUST FAIL", str(c),
                                 "SELECTED NO TESTS -- STALE KEY"))
            elif rc != 0:
                verdicts.append((True, "MUST FAIL", str(c),
                                 f"{n} test(s) selected, failed as required"))
            else:
                verdicts.append((False, "MUST FAIL", str(c),
                                 f"{n} test(s) selected and ALL PASSED"))
        for c in must_pass:
            rc, txt, n = c.run(wt, OUT / f"{name}.mustpass.{c.key}.log")
            if n == 0:
                verdicts.append((False, "MUST PASS", str(c),
                                 "SELECTED NO TESTS -- STALE KEY"))
            elif rc == 0:
                verdicts.append((True, "MUST PASS", str(c),
                                 f"{n} test(s) passed"))
            else:
                verdicts.append((False, "MUST PASS", str(c),
                                 f"{n} test(s) selected and FAILED -- the "
                                 f"control broke more than it should"))

        for good, half, what, why in verdicts:
            print(f"  [{'OK ' if good else '!! '}] {half:9s} {what:62s} {why}")
        results[name] = all(g for g, _h, _w, _y in verdicts)
        print(f"  => {name}: "
              f"{'DISCRIMINATING' if results[name] else 'NOT PROVEN'}",
              flush=True)

        subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                       cwd=REPO, capture_output=True)
        if wt.exists():
            try:
                shutil.rmtree(wt)
            except OSError as exc:
                print(f"  CLEANUP FAILED, reported rather than swallowed: "
                      f"{exc}", flush=True)

    print()
    print("=" * 72)
    print("SUMMARY -- and the summary line is not the result: read the "
          "per-control halves")
    print("=" * 72)
    for name in names:
        print(f"  {name:26s} "
              f"{'DISCRIMINATING' if results.get(name) else 'NOT PROVEN'}")
    bad = [n for n in names if not results.get(n)]
    print(f"\n{len(names) - len(bad)} of {len(names)} controls discriminating")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
