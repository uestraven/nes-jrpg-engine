#!/usr/bin/env python3
"""Build the M2-F.2 refinement closure review archive (022-E.11 §14).

**FOCUSED, not cumulative.** §14 asks for the seventeen closure deliverables
and the records they rest on -- not another copy of the 554-entry highlight
archive. The earlier archives are preserved and are cited by identity rather
than restated, because an archive that re-contains its predecessors makes a
reader guess which copy is current.

Verified TWICE and differently, as 022-E.3 §9 established:

* every manifest entry re-hashed after a **clean extraction**, and
* the **seventeen deliverables** located by glob inside the extracted tree.

An archive that is internally consistent and missing a deliverable passes the
first check and fails the second; that is the whole point of running both.
"""

import argparse
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent

#: **THE SEVENTEEN DELIVERABLES, 022-E.11 §14.** Each entry is
#: `(what §14 asks for, a glob that must match inside the archive)`.
REQUIRED = [
    ("the closure report",
     "docs/milestones/M2F2_REFINEMENT_CLOSURE.md"),
    ("the defect record",
     "docs/milestones/M2F2_HIGHLIGHT_CORRECTION.md"),
    ("the presentation refinement record",
     "docs/milestones/M2F2_PRESENTATION_REFINEMENT.md"),
    ("the accounting correction record",
     "docs/milestones/M2F2_RNG_ACCOUNTING_CORRECTION.md"),
    ("the superseded M2-F.2 closure, retained",
     "docs/milestones/M2F2_CLOSURE.md"),
    ("the handoff carrying the R4 baseline",
     "docs/milestones/M2F_HANDOFF.md"),
    ("Executive provenance",
     "evidence/m2f2-refinement-closure/A_executive_provenance.txt"),
    ("the defect closure record",
     "evidence/m2f2-refinement-closure/B_defect_closure.md"),
    ("the consolidated acceptance matrix",
     "evidence/m2f2-refinement-closure/C_acceptance_matrix.md"),
    ("the documentary dispositions",
     "evidence/m2f2-refinement-closure/D_documentary_dispositions.md"),
    ("the resource and execution ledger",
     "evidence/m2f2-refinement-closure/E_resource_ledger.txt"),
    ("the final release verification",
     "evidence/m2f2-refinement-closure/F_release.txt"),
    ("the ten pre-integration prerequisites",
     "evidence/m2f2-refinement-closure/H_prerequisites.txt"),
    ("post-integration verification",
     "evidence/m2f2-refinement-closure/J_post_integration.txt"),
    ("the publication plan",
     "evidence/m2f2-refinement-closure/K_publication_plan.md"),
    ("the production correction itself",
     "src/world/battle.s"),
    ("the accepted production ROM",
     "release-m2f2-r1/jrpg-engine-demo.nes"),
]

#: Directories and files copied whole. The release package is included because
#: the closure's §6 claim is about it; the matrix generator because §3's claim
#: is that the matrix is GENERATED, and a reader cannot check that without it.
ITEMS = [
    ("docs/milestones/M2F2_REFINEMENT_CLOSURE.md", "the closure report"),
    ("docs/milestones/M2F2_HIGHLIGHT_CORRECTION.md", "the defect record"),
    ("docs/milestones/M2F2_PRESENTATION_REFINEMENT.md", "R3"),
    ("docs/milestones/M2F2_RNG_ACCOUNTING_CORRECTION.md", "R2"),
    ("docs/milestones/M2F2_CLOSURE.md", "superseded, retained"),
    ("docs/milestones/M2F2_MESEN_RECONCILIATION.md", "the harness record"),
    ("docs/milestones/M2F2_PRODUCTION_QUALIFICATION.md", "QF01-QF18"),
    ("docs/milestones/M2F2_PRODUCTION_IMPLEMENTATION.md", "P and I"),
    ("docs/milestones/M2F_HANDOFF.md", "the R4 baseline, section 11"),
    ("docs/PUBLICATION_AUTHORIZATION.md", "the gate's authority record"),
    ("evidence/m2f2-refinement-closure", "this assignment's evidence"),
    ("release-m2f2-r1", "the accepted release package"),
    ("src/world/battle.s", "the production correction"),
    ("src/world/combat_sched.s", "byte-identical through R4"),
    ("src/world/combat.s", "the initializer"),
    ("config/engine-demo.json", "final configuration"),
    ("build/jrpg-engine-demo.map", "the linked production map"),
    ("tools/build_closure_matrix.py", "the matrix generator"),
    ("tools/check_publication_authorization.py", "the publication gate"),
    ("tools/break_prod_premature_highlight.py", "the HL16 control"),
    ("tools/measure_highlight_ownership.py", "the ownership measurement"),
]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(zip_path, out_name):
    bad, missing = [], []
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(td)
        root = pathlib.Path(td) / out_name
        if not root.is_dir():
            return [f"the archive does not contain {out_name}/"], [], 0
        text = (root / "MANIFEST.txt").read_text()
        entries = re.findall(r"^  ([0-9a-f]{64})  (.+)$", text, re.M)
        for digest, rel in entries:
            f = root / rel
            if not f.is_file():
                bad.append(f"MISSING after extraction: {rel}")
            elif sha(f) != digest:
                bad.append(f"HASH MISMATCH after extraction: {rel}")
        for what, pattern in REQUIRED:
            if not list(root.glob(pattern)):
                missing.append(f"{what}  ({pattern})")
    return bad, missing, len(entries)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    name = a.out or f"m2f2-refinement-closure-review-{head}"
    out = REPO.parent / name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    manifest = []
    for rel, _what in ITEMS:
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

    full = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"],
                            capture_output=True, text=True).stdout

    lines = [
        "M2-F.2 REFINEMENT CLOSURE REVIEW ARCHIVE (022-E.11 §14)",
        "=" * 78,
        "",
        "  **LOCAL REVIEW ARCHIVE. NOTHING IS PUSHED OR PUBLISHED.**",
        "  Publication is reserved to the Executive and no revision is",
        "  authorized for publication. The local integration and the annotated",
        "  tag m2f2-r1-complete were performed; no remote ref was altered.",
        "",
        f"  closure revision      {full}",
        f"  working tree          {len(status.splitlines())} changed paths",
        "",
        "  THE ACCEPTED ARTIFACT",
        "",
        f"    production ROM      {sha(REPO / 'release-m2f2-r1/jrpg-engine-demo.nes')}",
        "    production source   72438934c95220f87a0f22f3bea8cc2ce11dbcf0",
        "",
        "    Reproduce with a clean `make world` from the production-source",
        "    revision. Every byte-identical rebuild in this stage was performed",
        "    and verified BY ENGINEERING in one workspace; no independent party",
        "    has reproduced any artifact.",
        "",
        "  FOCUSED, NOT CUMULATIVE. The earlier review archives are preserved",
        "  and are cited by identity rather than re-contained:",
        "",
        "    m2f2-closure-review-734a3ea.zip",
        "      2f5c2acc4725b24fa038945c8a33e0c37b8570b39f9db7fa32887e30b9b95bab",
        "    m2f2-highlight-correction-review-2d39969.zip",
        "      df938311455967489a265f73f4d82f11842312302035c00c0a6742a87b072a6e",
        "",
        "  NO COMBAT MECHANIC EXISTS. M2-F.3 is not authorised.",
        "",
        f"  {len(manifest)} files",
        "",
        "  SHA-256 MANIFEST",
        "",
    ]
    for rel, h in sorted(manifest):
        lines.append(f"  {h}  {rel}")
    (out / "MANIFEST.txt").write_text("\n".join(lines) + "\n")

    zip_path = out.parent / (out.name + ".zip")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob("*")):
            if f.is_file():
                z.write(f, str(pathlib.Path(out.name) / f.relative_to(out)))

    bad, missing, n = verify(zip_path, out.name)
    print("\n".join(lines[:32]))
    print()
    print("  ARCHIVE")
    print(f"    path        {zip_path}")
    print(f"    size        {zip_path.stat().st_size} bytes")
    print(f"    SHA-256     {sha(zip_path)}")
    print(f"    manifest    {n} entries verified after clean extraction, "
          f"{len(bad)} problem(s)")
    for b in bad:
        print(f"      !! {b}")
    print(f"    inventory   {len(REQUIRED) - len(missing)} of "
          f"{len(REQUIRED)} required deliverables present")
    for m in missing:
        print(f"      !! MISSING DELIVERABLE: {m}")
    return 1 if (bad or missing) else 0


if __name__ == "__main__":
    sys.exit(main())
