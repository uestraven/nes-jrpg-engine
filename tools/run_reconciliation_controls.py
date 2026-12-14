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
#: name the failure, what the control is about)
CONTROLS = {
    "no_invalidation": (
        "break_prod_no_invalidation.py", "world", "world-combat",
        "completion-invalidated",
        "a formation replacement that does not invalidate the obsolete round "
        "-- the §6.3 obligation the reconciled formation block added"),
    "enemy_to_party": (
        "break_prod_enemy_to_party.py", "world", "world-combat",
        "presentation-actor",
        "an enemy actor published into the party-indexed presentation -- the "
        "§6.1 ownership obligation that replaced `act_actor == $FF`"),
    "index_bounds": (
        "break_prod_index_bounds.py", "world", "world-combat",
        "order-derived",
        "an unbounded order index, against the INDEPENDENTLY DERIVED order "
        "that replaced the identity-permutation expectation"),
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
        patch, target, item, expect, about = CONTROLS[name]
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
