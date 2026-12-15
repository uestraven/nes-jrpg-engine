#!/usr/bin/env python3
"""022-E.3-R §7 -- discrimination for the RECONCILED Mesen assertions.

    python3 -I tools/run_reconciliation_controls.py [revision] [--only NAME]

§7 is explicit that positive qualification is not a substitute for negative
control discrimination. The two harnesses now assert M2-F.2's contract, so the
question "would these assertions still catch a defect?" has to be answered
about the NEW assertions, not inherited from the old ones.

Each control applies an EXISTING production mutation -- nothing new is
invented here -- rebuilds the production ROM in its own worktree, and runs the
reconciled Mesen item against that ROM. The control passes only when the item
FAILS and the failure is ATTRIBUTED: the named assertion must appear in the
output, because a generic failure proves nothing about which oracle saw it.

**THE ORCHESTRATION IS IMPORTED, NOT COPIED.** `run_overlay_controls.py`
already builds an isolated worktree, runs a Mesen item inside it and parses the
outcome; its `sh` and `run_mesen` are reused so there is one definition of how
a Mesen control is executed. Only the control table is new.

**THIS DRIVER IS NOT YET ANCHORED IN THE GATE.**
`HostPythonDriverControlAnchors` parses a fixed list of drivers and adding this
one changes the protected 1,430-test inventory, which 022-E.3-R does not
authorize. Anchoring it is a recorded follow-up.
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from run_overlay_controls import sh, run_mesen  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/reconciliation-controls")
RUN_ID = os.getpid()

#: name -> (patch script, make target, Mesen item, the assertion that must
#: name the failure, what the control is about[, tools that must still pass])
#: A sixth element, when present, is a list of module-level qualification
#: tools that must CONTINUE TO PASS inside the mutated worktree -- 022-E.3-R2
#: §6 requires both halves for RC12: the accounting assertion must fail and
#: the unaffected RNG and scheduler assertions must execute and pass.
CONTROLS = {
    # HL16 -- 022-E.9 §9: the premature highlight restored. The dedicated
    # ENTRY qualification must catch it; the shared settlement helper
    # deliberately cannot see that interval.
    "premature_highlight": (
        "break_prod_premature_highlight.py", "world", "world-battle",
        "iface-resting-position",
        "the ownership guard removed, size-neutrally, so the default actor "
        "index is highlighted before any scheduler publication",
        ["qualify_production_rng.py", "qualify_production_scheduler.py"]),
    # PR -- 022-E.7 §8: restoring the retired displacement must FAIL the new
    # resting-position qualification, and the unaffected playback and
    # scheduler assertions must still pass.
    "ready_displacement": (
        "break_prod_ready_displacement.py", "world", "world-battle",
        # Both resting-position checks must now name it; this is the one whose
        # weaker first form could NOT see a displaced 16-wide metasprite, so
        # it is the attribution worth pinning.
        "iface-resting-position",
        "the automatic active-turn forward displacement put back",
        ["qualify_production_rng.py", "qualify_production_scheduler.py"]),
    # RC12 -- 022-E.3-R2 §6
    "rng_accounting": (
        "break_prod_rng_accounting.py", "world", "world-combat",
        "rng-accounting",
        "the completed-logical-sample counts removed size-neutrally, which "
        "reproduces the previous candidate's dormant counter",
        ["qualify_production_rng.py", "qualify_production_scheduler.py"]),
    "no_invalidation": (
        "break_prod_no_invalidation.py", "world", "world-combat",
        "completion-invalidated",
        "a formation replacement that does not invalidate the obsolete round "
        "-- the §6.3 obligation the reconciled formation block added"),
    # **THE ATTRIBUTION WAS WRONG FIRST AND THE ORACLE WAS NOT.** This control
    # was expected to be named by `-presentation-actor`; measured, the item
    # fails six checks and names `-ready` -- `act_actor=5` and `act_actor=7`
    # with the stage ACTIVE and the phase MENU, i.e. an ENEMY slot holding a
    # turn the party interface is waiting for. That is readiness condition 2
    # ("act_actor names a PARTY slot") refusing it, which is exactly the
    # obligation that replaced `act_actor == $FF`, so the expectation moved to
    # the assertion that actually sees the defect rather than the one I
    # guessed. `-presentation-actor` cannot fire, because it is guarded on
    # `actor < PTY_MAX` and an enemy actor is not.
    "enemy_to_party": (
        "break_prod_enemy_to_party.py", "world", "world-combat",
        "ready: no scheduled party turn became owned",
        "an enemy actor published into a party-owned turn -- the §6.1 "
        "ownership obligation that replaced `act_actor == $FF`"),
}

#: **MEASURED NOT APPLICABLE, AND RETAINED WITH ITS REASON RATHER THAN
#: DELETED.** A control that does not fire is a result about reachability --
#: but only once the reason is measured, which is why it was run first.
NOT_APPLICABLE = {
    "index_bounds": (
        "break_prod_index_bounds.py", "world-combat",
        "The patch applied and the ROM built, and the item passed with 0 "
        "failing checks. Removing both order-index bounds only changes "
        "behaviour when `cb_order` HOLDS an invalid entry, and in ordinary "
        "play every entry the scheduler writes is a valid slot -- so the "
        "defect is unreachable without injecting one, which is instrumented "
        "work an authentic item may not do. Its discrimination is retained at "
        "`qualify_production_scheduler.py` S12, where the entries are driven "
        "directly and it DID discriminate (022-E.3 work package B). This is "
        "defence in depth, not a weak oracle."),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("revision", nargs="?", default="HEAD")
    ap.add_argument("--only")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    names = [a.only] if a.only else list(CONTROLS)
    results = {}

    for name in names:
        entry = CONTROLS[name]
        patch, target, item, expect, about = entry[:5]
        must_pass = entry[5] if len(entry) > 5 else []
        print("=" * 72)
        print(f"CONTROL: {name}  ({patch} -> {item})")
        print(f"  {about}")
        print("=" * 72, flush=True)
        wt = pathlib.Path(f"/tmp/recon-control-{name}-{RUN_ID}")
        if wt.exists():
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                           cwd=REPO, capture_output=True)
            try:
                shutil.rmtree(wt)
            except OSError as exc:
                print(f"  cannot reclaim {wt}: {exc}", flush=True)

        rc, text = sh([str(REPO / "tools" / "isolated_build.sh"),
                       a.revision, str(wt), str(REPO / "tools" / patch),
                       target], log=OUT / f"{name}.build")
        if "negative control applied" not in text:
            results[name] = "THE PATCH DID NOT APPLY"
            print("  THE PATCH DID NOT APPLY -- stale anchor")
            continue
        if rc != 0:
            results[name] = "BUILD FAILED"
            print("  BUILD FAILED")
            print("\n".join(text.splitlines()[-12:]))
            continue
        sha = re.search(r"^sha256\s+(\S+)", text, re.M)
        print(f"  built: {sha.group(1)[:16] if sha else '?'}...")
        # the Mesen driver stats the diagnostic ROM even for a production item
        sh(["make", "world-assets"], cwd=wt, log=OUT / f"{name}.assets")
        sh(["make", "build"], cwd=wt, log=OUT / f"{name}.diag")

        r = run_mesen(wt, type("C", (), {"spec": item, "kind": "mesen"})(),
                      OUT / f"{name}.mesen", expect_text=expect)
        if r["traceback"]:
            results[name] = "HARNESS ERROR"
        elif r["rc"] == 0:
            results[name] = "NOT DISCRIMINATING -- the item PASSED"
        elif r["attributed"]:
            results[name] = "DISCRIMINATING"
        else:
            results[name] = (f"FAILED, BUT NOT ATTRIBUTED -- no failure named "
                             f"'{expect}'")
        print(f"  item exit {r['rc']}, {len(r['fails'])} failing check(s)")
        for f in r["fails"][:8]:
            print(f"    {f}")
        # the MUST-PASS half: unaffected qualification must still execute and
        # pass inside the very same mutated worktree
        for tool in must_pass:
            trc, ttext = sh(["python3", "-I", f"tools/{tool}"], cwd=wt,
                            log=OUT / f"{name}.{tool}")
            tail = [l for l in ttext.splitlines() if "checks pass" in l]
            print(f"    MUST PASS {tool}: exit {trc} "
                  f"{tail[-1].strip() if tail else '(no result line)'}")
            if trc != 0:
                results[name] = (f"MUST-PASS {tool} FAILED inside the "
                                 f"mutated worktree")
        print(f"  => {name}: {results[name]}")
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                       cwd=REPO, capture_output=True)

    print()
    print("=" * 72)
    print("SUMMARY -- READ THE PER-CONTROL HALVES ABOVE, NOT THIS LINE")
    print("=" * 72)
    good = 0
    for name in names:
        print(f"  {name:<20} {results.get(name, 'NOT RUN')}")
        good += results.get(name) == "DISCRIMINATING"
    print(f"\n  {good} of {len(names)} discriminating")
    return 0 if good == len(names) else 1


if __name__ == "__main__":
    raise SystemExit(main())
