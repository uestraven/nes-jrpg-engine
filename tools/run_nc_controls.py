#!/usr/bin/env python3
"""022-E.1 §7 -- execute the NC01-NC29 objective controls.

For each objective: apply its defect to a COPY of the prototype tree, then run
the feasibility scripts in order until one fails. The script that fails is the
**observed** discriminator, recorded rather than predicted -- §7.2 asks for the
executed defective path and the observed failure, not an expectation.

A control that no script catches is reported as NOT DISCRIMINATING, which is a
result about the ORACLES, not about the defect.

    python3 tools/run_nc_controls.py [NCxx ...]
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TREE = ("evidence/m2f2-feasibility", "evidence/m2f2-planning", "tools/nesemu")

#: Ordered so the cheapest and most likely detector runs first.
SCRIPTS = [
    "sampler_exhaustive.py",
    "sampler_real.py",
    "initiative_exhaustive.py",
    "ordering_extended.py",
    "scheduler_budget.py",
    "scheduler_drive.py",
    "scheduler_rng.py",
    "freshness_authoritative.py",
    "scheduler_freshness.py",
    "input_policy.py",
    "lifecycle_recomposition.py",
    "seed_qualification.py",
]

#: NC -> the objectives a single defect establishes. One control may serve
#: several where the evidence genuinely establishes each; §7.1 permits it.
ALSO = {
    "NC29": ("partial-order publication prevention",),
}


def work_tree(d):
    w = pathlib.Path(d) / "tree"
    for sub in TREE:
        (w / sub).parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(REPO / sub, w / sub)
    return w


def run(w, rel, timeout=1800):
    return subprocess.run(
        [sys.executable, "-I", str(w / "evidence/m2f2-feasibility" / rel)],
        cwd=w, capture_output=True, text=True, timeout=timeout)


def main():
    sys.path.insert(0, str(REPO / "tools"))
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "nc", REPO / "tools/break_sched_nc.py")
    nc_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nc_mod)

    wanted = sys.argv[1:] or sorted(
        k for k, (d, a, r) in nc_mod.PATCHES.items() if a is not None)

    print("M2-F.2 §7 -- NC OBJECTIVE CONTROL EXECUTION")
    print("=" * 78)
    print()

    # ---- baseline ----
    print("  BASELINE -- the unpatched tree must pass every script")
    with tempfile.TemporaryDirectory() as d:
        w = work_tree(d)
        base_fail = []
        for s in SCRIPTS:
            if not (w / "evidence/m2f2-feasibility" / s).exists():
                print(f"    {s:30s} ABSENT")
                continue
            r = run(w, s)
            if r.returncode != 0:
                base_fail.append(s)
                print(f"    {s:30s} FAILED unpatched")
        if base_fail:
            print("  REFUSING TO SWEEP on a tree that does not pass "
                  "unpatched.")
            return 2
        print(f"    all {len(SCRIPTS)} scripts pass unpatched")
    print()

    results = {}
    for nc in wanted:
        desc = nc_mod.PATCHES[nc][0]
        print("-" * 78)
        print(f"  {nc} -- {desc}")
        with tempfile.TemporaryDirectory() as d:
            w = work_tree(d)
            r = subprocess.run(
                [sys.executable, "-I", str(REPO / "tools/break_sched_nc.py"),
                 nc], cwd=w, capture_output=True, text=True)
            if r.returncode != 0:
                print(f"    !! PATCH FAILED: "
                      f"{(r.stderr or r.stdout).strip().splitlines()[-1]}")
                results[nc] = ("PATCH FAILED", "", "")
                continue
            print(f"    patch: {r.stdout.strip()}")
            caught = None
            evidence = ""
            for s in SCRIPTS:
                if not (w / "evidence/m2f2-feasibility" / s).exists():
                    continue
                g = run(w, s)
                if g.returncode != 0:
                    caught = s
                    out = (g.stdout + g.stderr).splitlines()
                    probs = [l.strip() for l in out
                             if l.strip().startswith("!!")]
                    errs = [l for l in out if "Error" in l]
                    evidence = (probs or errs or ["(no reported problem)"])[0]
                    break
            if caught:
                print(f"    OBSERVED FAILURE in {caught}")
                print(f"      {evidence[:150]}")
                results[nc] = ("DISCRIMINATING", caught, evidence)
            else:
                print("    !! NOT DISCRIMINATING -- no script failed")
                results[nc] = ("NOT DISCRIMINATING", "", "")
        print()

    print("=" * 78)
    print("  SUMMARY -- read the per-objective entries above, not this line")
    print()
    print(f"    {'objective':10s} {'verdict':20s} discriminated by")
    for nc in wanted:
        v, s, _e = results[nc]
        print(f"    {nc:10s} {v:20s} {s}")
    print()
    good = sum(1 for v, _s, _e in results.values() if v == "DISCRIMINATING")
    print(f"    {good} of {len(results)} objectives discriminated by an "
          f"executed control")
    print()
    print("  DEFERRED OBJECTIVES, with the reason recorded (§7.2)")
    for nc, val in sorted(nc_mod.DEFERRED.items()):
        reason = val[0] if isinstance(val, tuple) else val
        print(f"    {nc}: {reason}")
    return 0 if good == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
