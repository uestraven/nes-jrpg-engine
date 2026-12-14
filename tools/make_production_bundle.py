#!/usr/bin/env python3
"""022-E.2-R §9.4 -- the LOCAL production review archive.

Collects the production implementation evidence into one directory with a
manifest. **It pushes and publishes nothing**: the archive is local, no tag is
created and no accepted artifact is replaced.

    python3 tools/make_production_bundle.py [--out release-m2f2-production]

The feasibility bundle it is derived from is retained unchanged as
`make_e1g_bundle.py`, because the feasibility archive is a separate record.
"""
_SUPERSEDED_DOCSTRING = """022-E.1 §1 -- the LOCAL review bundle.

Collects the final feasibility evidence into one directory with a manifest.
**It pushes and publishes nothing**; §1 is explicit that the remote branch
stays at `21c4c71` and the bundle is local.

    python3 tools/make_e1g_bundle.py [--out release-m2f2-feasibility]
"""
import argparse
import hashlib
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent

#: **GLOBBED, NOT ENUMERATED.** The hand-written list omitted
#: `qualify_integrated_lifecycle.py`, `qualify_diagnostic_transitions.py` and
#: `qualify_phase_authority.py` -- the independent review found them missing
#: from the archive. An enumeration has to be updated every time a tool is
#: added and silently drops the ones nobody remembers; a glob cannot.
ITEMS = [
    ("docs/milestones/M2F2_PRODUCTION_IMPLEMENTATION.md",
     "the production implementation report, Parts I and II"),
    ("docs/milestones/M2F2_IMPLEMENTATION_FEASIBILITY.md",
     "the feasibility report it implements"),
    ("evidence/m2f2-production", "all production implementation evidence"),
    ("src/world/combat_sched.s", "the bank-5 round machine, as shipped"),
    ("src/world/combat_adapt.s", "the bank-4 adapter and diagnostic authority"),
    ("tests/support.py", "the session readiness and combat-model accessors"),
    ("tests/test_emulated_scheduler.py", "M2-F.2's gate-resident coverage"),
    ("tests/test_emulated_battle.py", "the reconciled inherited battle suite"),
    ("tests/test_emulated_combat.py", "the reconciled inherited combat suite"),
    ("tests/test_host_world.py", "the resource, discipline and anchor checks"),
    ("tests/test_host_gate_runner.py", "the D05 subtest-outcome correction"),
]

#: every tool this work package produced, by pattern
TOOL_GLOBS = ("qualify_*.py", "measure_sched*.py",
              "measure_production_playback.py", "investigate_queue_producer.py",
              "count_acceptance_matrix.py", "run_nc_production.py",
              "run_production_controls.py", "break_sched_nc.py",
              "break_prod_*.py", "break_integ_*.py", "break_combat_*.py")

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    # **NOT `release-*`.** §9 forbids giving the isolated feasibility ROM a
    # release-package designation, and every other `release*/` directory in
    # this repository IS an accepted package. A bundle named `release-…`
    # would read as one at a glance.
    ap.add_argument("--out", default="review-m2f2-feasibility")
    a = ap.parse_args()
    out = REPO / a.out
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    manifest = []
    for rel, what in ITEMS:
        src = REPO / rel
        if not src.exists():
            print(f"  !! missing: {rel}")
            return 1
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
            for f in sorted(dst.rglob("*")):
                if f.is_file():
                    manifest.append((str(f.relative_to(out)), sha(f)))
        else:
            shutil.copy2(src, dst)
            manifest.append((rel, sha(dst)))

    # every tool, by pattern -- see TOOL_GLOBS
    seen = set()
    for pat in TOOL_GLOBS:
        for g in sorted((REPO / "tools").glob(pat)):
            if g.name in seen:
                continue
            seen.add(g.name)
            dst = out / "tools" / g.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(g, dst)
            manifest.append((f"tools/{g.name}", sha(dst)))
    assert len(seen) >= 30, f"only {len(seen)} tools collected; a glob broke"

    head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"],
                            capture_output=True, text=True).stdout
    prod = [l for l in status.splitlines()
            if l[3:].startswith(("src/", "assets/", "config/", "Makefile",
                                 "release/"))]
    rom = REPO / "build/jrpg-engine-demo.nes"
    chr_ = REPO / "build/jrpg-engine-demo.chr"

    lines = [
        "M2-F.2 PRODUCTION IMPLEMENTATION REVIEW ARCHIVE (022-E.2 / 022-E.2-R)",
        "=" * 78,
        "",
        "  **LOCAL REVIEW ARCHIVE. NOTHING IS PUSHED OR PUBLISHED.**",
        "  No push, no main integration, no milestone tag and no accepted",
        "  artifact replacement. This directory is NOT a release package and",
        "  the production candidate it describes is NOT an accepted artifact:",
        "  the Executive validation applies to the accepted M2-F.1 ROM only.",
        "",
        f"  local commit          {head}",
        f"  working tree          {len(status.splitlines())} changed paths",
        f"  production paths      {len(prod)} "
        f"({'none' if not prod else 'SEE BELOW'})",
        "",
        f"  ACCEPTED M2-F.1 ROM   {sha(REPO / 'release-m2f1-candidate/jrpg-engine-demo.nes')}",
        "                        preserved, unmodified, NOT replaced",
        "",
        "  THE PRODUCTION CANDIDATE",
        "",
        f"    production ROM      {sha(REPO / 'build/jrpg-engine-demo.nes')}",
        f"    production CHR      {sha(REPO / 'build/jrpg-engine-demo.chr')}",
        "",
        "    Reproduce with a clean `make world` from the committed revision",
        "    above. The CHR is byte-identical to the accepted M2-F.1 image.",
        "",
        "  SUPERSEDED CANDIDATE IDENTITIES -- recorded, not reused:",
        "",
        "    53c84c50...  the FIRST production candidate, whose regression",
        "                 gate FAILED. Part I section 25 records that result",
        "                 and it is deliberately not erased.",
        "",
        "  ISOLATED FEASIBILITY ARTIFACTS belong to the feasibility archive",
        "  and are NOT restated here: the integration they describe is now",
        "  committed production source, and quoting their hashes beside a",
        "  production candidate would invite them to be read as current.",
        "",
        "  **NEITHER THE CURRENT NOR ANY SUPERSEDED ROM IS AN ACCEPTED",
        "  ARTIFACT OR A RELEASE PACKAGE.** The Executive validation applies",
        "  to the accepted M2-F.1 ROM only.",
        "",
    ]
    if prod:
        lines += ["  PRODUCTION PATHS CHANGED -- this must be empty:", ""]
        lines += [f"    {l}" for l in prod] + [""]
    lines += [f"  {len(manifest)} files", "", "  SHA-256 MANIFEST", ""]
    for rel, h in sorted(manifest):
        lines.append(f"  {h}  {rel}")
    (out / "MANIFEST.txt").write_text("\n".join(lines) + "\n")

    print("\n".join(lines[:28]))
    # `relative_to` raises when the bundle is written OUTSIDE the repository,
    # which is the normal case: keeping it out of the tree is what lets the
    # working tree stay clean after the evidence commits.
    try:
        shown = out.relative_to(REPO)
    except ValueError:
        shown = out
    print(f"  bundle written to {shown}/")
    return 1 if prod else 0


if __name__ == "__main__":
    sys.exit(main())
