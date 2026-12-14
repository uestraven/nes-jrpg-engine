#!/usr/bin/env python3
"""022-E.1 §1 -- the LOCAL review bundle.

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
    ("docs/milestones/M2F2_IMPLEMENTATION_FEASIBILITY.md", "the final report"),
    ("docs/milestones/M2F2_ARCHITECTURE_PROPOSAL.md", "the architecture proposal"),
    ("docs/milestones/M2F2_PLANNING_RECONCILIATION.md", "the planning reconciliation"),
    ("evidence/m2f2-feasibility", "all feasibility evidence and prototypes"),
    ("evidence/m2f2-planning", "the planning evidence"),
]

#: every tool this work package produced, by pattern
TOOL_GLOBS = ("qualify_*.py", "integrate_*.py", "measure_sched*.py",
              "run_scheduler_controls.py", "run_nc_controls.py",
              "break_sched_*.py", "break_integ_*.py")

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
        "M2-F.2 FEASIBILITY REVIEW BUNDLE (022-E.1)",
        "=" * 78,
        "",
        "  **LOCAL REVIEW BUNDLE. NOTHING IS PUSHED OR PUBLISHED.**",
        "  The remote branch accessible to the Milestone Manager remains at",
        "  21c4c71. This directory is a convenience copy; it is NOT a release",
        "  package and the isolated ROMs it describes are NOT accepted",
        "  artifacts.",
        "",
        f"  local commit          {head}",
        f"  working tree          {len(status.splitlines())} changed paths",
        f"  production paths      {len(prod)} "
        f"({'none' if not prod else 'SEE BELOW'})",
        "",
        f"  accepted ROM          {sha(rom)}",
        f"  accepted CHR          {sha(chr_)}",
        "",
        "  ISOLATED FEASIBILITY ARTIFACTS -- the CURRENT reconstructed set.",
        "  Reproduce with:",
        "    tools/isolated_build.sh HEAD <unique-path> <patch> world",
        "",
        "    1956e800e590232042ec29baeb3485960ddc1495b3d9d7409ac4233df8e4a07b"
        "  integrate_sched_e1g.py            the corrected integration",
        "    3db8e7514d37c9acdf780f9c6488ad52a5904ad4d75d8b4307436a81f38f3a43"
        "  integrate_sched_e1g_qualify.py    deterministic qualification seed",
        "    8849897585ae8b81664e6e208c822652078fa5fe66ed48bfab4a647ad2ffcc27"
        "  integrate_input_gate_bypass.py    CONTROL, input gate bypassed",
        "    f679988010de80f2df84b346217f26d6d304e1cb92ae7305744b7c8256c5b730"
        "  integrate_double_scene_call.py    CONTROL, doubled scene call",
        "    cd4140a7f597c58fe63f1e621c60bd0426a5a68423bee4c237e61a84204c6a6b"
        "  integrate_nc19_nesting.py         CONTROL, prohibited nesting",
        "    14e9da2a5bc32ead1f19e73635147ba61b08369ace59c424d1becc61efbf161d"
        "  integrate_nc19_excess.py          CONTROL, excessive far calls",
        "",
        "  SUPERSEDED IDENTITIES -- recorded, not reused. These belong to the",
        "  SECOND-CONTROLLER integration the independent review rejected, and",
        "  to the pre-gate corrected integration:",
        "",
        "    bf6f585f...  second-controller build, accepted playback timing",
        "    354267b0...  its accelerated 3-frame stress variant",
        "    9458f7f6...  its qualification build",
        "    a0fe0bd4...  / 38a0d018...  NC19 controls against it",
        "    2fdb659b...  corrected integration, BEFORE the input gate",
        "    f60e4396...  its qualification build",
        "    f7c61abf...  gated, before the refusal consumed the edge",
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
