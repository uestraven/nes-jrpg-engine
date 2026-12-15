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
    ("docs/milestones/M2F2_PRODUCTION_QUALIFICATION.md",
     "the formal production qualification report (022-E.3)"),
    ("docs/milestones/M2F2_MESEN_RECONCILIATION.md",
     "the independent-emulator harness reconciliation (022-E.3-R)"),
    ("docs/milestones/M2F2_RNG_ACCOUNTING_CORRECTION.md",
     "the rng_calls accounting correction and its qualification (022-E.3-R2)"),
    ("docs/milestones/M2F2_CLOSURE.md",
     "the administrative closure record (022-E.5)"),
    ("docs/milestones/M2F2_PRESENTATION_REFINEMENT.md",
     "the active-turn presentation refinement (022-E.7)"),
    ("docs/milestones/M2F2_HIGHLIGHT_CORRECTION.md",
     "the highlight ownership correction, M2F2-PRES-001 (022-E.9)"),
    ("evidence/m2f2-highlight-correction",
     "all highlight-correction evidence, raw"),
    ("release-m2f2-candidate-r4", "the revised candidate, ROM and captures"),
    ("tools/measure_highlight_ownership.py",
     "the frame-by-frame highlight ownership measurement"),
    ("tools/break_prod_premature_highlight.py",
     "HL16's mutation: the ownership guard removed"),
    ("evidence/m2f2-presentation-refinement",
     "all refinement evidence, raw"),
    ("release-m2f2-candidate-r3", "the revised candidate, ROM and captures"),
    ("tools/break_prod_ready_displacement.py",
     "the discriminating control: the displacement put back"),
    ("evidence/m2f2-closure", "all closure evidence, raw"),
    ("docs/milestones/M2F_HANDOFF.md",
     "the milestone handoff, with the M2-F.2 section"),
    ("release-m2f2/README.md", "the final release package's record"),
    ("release-m2f2/PACKAGE.json", "its metadata"),
    ("release-m2f2/SHA256SUMS.txt", "its checksum manifest"),
    ("tools/build_closure_matrix.py",
     "the consolidated matrix, derived from the source documents"),
    ("evidence/m2f2-rng-accounting-correction",
     "all accounting-correction evidence, raw"),
    ("docs/milestones/M2F2_ARCHITECTURE_PROPOSAL.md",
     "the approved consumption contract, §4.4"),
    ("tools/qualify_rng_accounting.py",
     "RC01-RC07 and RC11, on the shipping routines and against the previous "
     "module"),
    ("tools/break_prod_rng_accounting.py", "RC12's size-neutral mutation"),
    ("release-m2f2-candidate-r2/README.md",
     "the corrected candidate's checklist and identity"),
    ("release-m2f2-candidate-r2/PACKAGE.json", "its machine identity"),
    ("release-m2f2-candidate-r2/SHA256SUMS.txt", "its checksums"),
    ("evidence/m2f2-qualification-reconciliation",
     "all reconciliation evidence, raw, including the original harnesses, "
     "the historical output and the attributable captures"),
    ("tools/container/harness/qualify_world_battle.lua",
     "the reconciled battle harness, as executed"),
    ("tools/container/harness/qualify_world_combat.lua",
     "the reconciled combat harness, as executed"),
    ("tools/container/harness/qualify_world_overlay.lua",
     "the overlay harness, PRESERVED UNCHANGED"),
    ("tools/container/qualify.py",
     "the Mesen runner, with its summary provenance corrected"),
    ("docs/PUBLICATION_AUTHORIZATION.md",
     "the publication-authorization record and the nonconformance entry"),
    ("evidence/m2f2-qualification", "all qualification evidence, raw"),
    ("src/world/battle.s", "the battle scene, as shipped -- 022-E.3 §9 names it"),
    ("src/world/battle_entry.s",
     "the fixed-bank entry and dispatch -- 022-E.3 §9 names it"),
    ("src/world/combat.s", "the M2-F.1 initializer the scheduler is reached through"),
    ("src/world/world.inc", "the shared constants, including the stage encoding"),
    ("src/world/ram_world.s", "the RAM ledger and its link-time assertions"),
    ("config/engine-demo.json", "the final configuration -- 022-E.3 §9 names it"),
    ("release-m2f2-candidate/README.md",
     "the proposed Executive checklist, twelve observable behaviours"),
    ("release-m2f2-candidate/PACKAGE.json", "the candidate's machine identity"),
    ("release-m2f2-candidate/SHA256SUMS.txt", "its checksums"),
    ("Makefile", "the build definition"),
    ("build/jrpg-engine-demo.map", "the ACTUAL linked production map"),
    ("build/jrpg-engine-demo-manifest.json",
     "artifact identities and the pinned toolchain"),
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

#: **THE REQUIRED DELIVERABLE INVENTORY, 022-E.3 §9.** Verified SEPARATELY
#: from the manifest: an archive that is internally consistent and missing a
#: deliverable passes a manifest check and fails this one. Each entry is
#: `(what §9 asks for, a glob that must match inside the archive)`.
REQUIRED = [
    ("modified production sources, incl. battle.s", "src/world/battle.s"),
    ("modified production sources, incl. battle_entry.s",
     "src/world/battle_entry.s"),
    ("the scheduler itself", "src/world/combat_sched.s"),
    ("the bank-4 adapter", "src/world/combat_adapt.s"),
    ("final configuration", "config/engine-demo.json"),
    ("the actual linked production map", "build/jrpg-engine-demo.map"),
    ("pinned toolchain and artifact identities",
     "build/jrpg-engine-demo-manifest.json"),
    ("reproducible build instructions", "MANIFEST.txt"),
    ("the qualification report", "docs/milestones/M2F2_PRODUCTION_QUALIFICATION.md"),
    ("the implementation report", "docs/milestones/M2F2_PRODUCTION_IMPLEMENTATION.md"),
    ("qualification drivers", "tools/qualify_production_scheduler.py"),
    ("independent reference implementations", "tools/qualify_production_rng.py"),
    ("negative-control mutations", "tools/break_prod_*.py"),
    ("negative-control drivers", "tools/run_production_controls.py"),
    ("raw qualification outputs", "evidence/m2f2-qualification/C_*.txt"),
    ("resource evidence", "evidence/m2f2-qualification/D1_resources.txt"),
    ("timing evidence", "evidence/m2f2-qualification/D3_water_vblank.txt"),
    ("complete regression identity inventories",
     "evidence/m2f2-qualification/E1_*_identities.txt"),
    ("the raw gate output", "evidence/m2f2-qualification/E2_gate.log"),
    ("retained failing independent-emulator output",
     "evidence/m2f2-qualification/E3_mesen_battle_items.txt"),
    ("final acceptance matrices", "evidence/m2f2-qualification/F_matrix_totals.txt"),
    ("symbols and address evidence", "build/jrpg-engine-demo.map"),
    ("the complete artifact and evidence manifest", "MANIFEST.txt"),
    ("the proposed Executive candidate and its checklist",
     "release-m2f2-candidate/README.md"),
    ("the corrected candidate package",
     "release-m2f2-candidate-r2/PACKAGE.json"),
    ("the revised candidate ROM", "release-m2f2-candidate-r3/jrpg-engine-demo.nes"),
    ("the r4 candidate ROM", "release-m2f2-candidate-r4/jrpg-engine-demo.nes"),
    ("the highlight correction diff",
     "evidence/m2f2-highlight-correction/C_production_correction.diff"),
    ("the R3 defect reproduction",
     "evidence/m2f2-highlight-correction/A_r3_reproduction.txt"),
    ("frame-by-frame highlight evidence",
     "evidence/m2f2-highlight-correction/B_after_correction.txt"),
    ("the controlled scenarios",
     "evidence/m2f2-highlight-correction/B_forced_scenarios.txt"),
    ("the HL16 negative control",
     "evidence/m2f2-highlight-correction/H_hl16_control.txt"),
    ("the reconciled helper's discrimination",
     "evidence/m2f2-highlight-correction/G_helper_discrimination.txt"),
    ("the escalation and reconciliation record",
     "evidence/m2f2-highlight-correction/G_escalation.txt"),
    ("the highlight-correction gate",
     "evidence/m2f2-highlight-correction/E_gate.log"),
    ("r4 reproducibility and package verification",
     "evidence/m2f2-highlight-correction/K_candidate.txt"),
    ("the complete production correction",
     "evidence/m2f2-presentation-refinement/B_production_correction.diff"),
    ("changed assertion sources",
     "evidence/m2f2-presentation-refinement/D_changed_assertions.diff"),
    ("the PR01-PR14 qualification record",
     "docs/milestones/M2F2_PRESENTATION_REFINEMENT.md"),
    ("resource measurements",
     "evidence/m2f2-presentation-refinement/G_resources.txt"),
    ("framebuffer evidence", "release-m2f2-candidate-r3/*.png"),
    ("the action-playback comparison",
     "evidence/m2f2-presentation-refinement/H_timing.txt"),
    ("reproducibility evidence",
     "evidence/m2f2-presentation-refinement/I_candidate.txt"),
    ("the protected regression inventory",
     "evidence/m2f2-presentation-refinement/D_identities.txt"),
    ("the assertion reconciliation ledger",
     "evidence/m2f2-presentation-refinement/D_reconciliation.txt"),
    ("the discriminating control's evidence",
     "evidence/m2f2-presentation-refinement/E_control.txt"),
    ("complete provenance reconciliation",
     "evidence/m2f2-closure/A_provenance.txt"),
    ("the Executive validation record",
     "evidence/m2f2-closure/C_acceptance_matrix.md"),
    ("the consolidated acceptance matrix",
     "evidence/m2f2-closure/C_acceptance_matrix.md"),
    ("the protected test inventory",
     "evidence/m2f2-closure/C_protected_inventory.txt"),
    ("negative-control dispositions, incl. the counter-removal control",
     "evidence/m2f2-closure/rc12/rng_accounting.build"),
    ("documentary limitation dispositions",
     "evidence/m2f2-closure/D_documentary.txt"),
    ("the final resource and timing ledger",
     "evidence/m2f2-closure/E_resource_timing.txt"),
    ("the final release package metadata and manifest",
     "evidence/m2f2-closure/F_release_package.txt"),
    ("the repository nonconformance record",
     "docs/PUBLICATION_AUTHORIZATION.md"),
    ("the recommended integration and tagging strategy",
     "evidence/m2f2-closure/H_integration_strategy.md"),
    ("repository revisions and working-tree status",
     "evidence/m2f2-closure/H_repository.txt"),
    ("the closure record itself",
     "docs/milestones/M2F2_CLOSURE.md"),
    ("the accounting-correction report",
     "docs/milestones/M2F2_RNG_ACCOUNTING_CORRECTION.md"),
    ("the approved consumption contract",
     "docs/milestones/M2F2_ARCHITECTURE_PROPOSAL.md"),
    ("the exact implementation diff",
     "evidence/m2f2-rng-accounting-correction/B_diff.txt"),
    ("RC01-RC11 raw output",
     "evidence/m2f2-rng-accounting-correction/D_rc01_rc11.txt"),
    ("RC12 counter-removal control evidence",
     "evidence/m2f2-rng-accounting-correction/D_rc12_control.txt"),
    ("corrected Mesen raw output",
     "evidence/m2f2-rng-accounting-correction/E_mesen_run2.txt"),
    ("the corrected resource ledger",
     "evidence/m2f2-rng-accounting-correction/G_resources.txt"),
    ("corrected timing evidence",
     "evidence/m2f2-rng-accounting-correction/G_water_vblank.txt"),
    ("the clean isolated reproduction",
     "evidence/m2f2-rng-accounting-correction/H_reproduction.txt"),
    ("the corrected regression inventory",
     "evidence/m2f2-rng-accounting-correction/F_identity_reconciliation.txt"),
    ("original and corrected harness sources",
     "evidence/m2f2-qualification-reconciliation/original/*.original"),
    ("complete harness diffs",
     "evidence/m2f2-qualification-reconciliation/R2_diff_*.diff"),
    ("the nine-field assertion reconciliation ledger",
     "evidence/m2f2-qualification-reconciliation/R2_assertion_ledger.md"),
    ("historical and final failure accounting",
     "evidence/m2f2-qualification-reconciliation/R1_failure_accounting.txt"),
    ("raw Mesen outputs, final",
     "evidence/m2f2-qualification-reconciliation/R6_mesen_final.txt"),
    ("exact per-item artifact identities",
     "evidence/m2f2-qualification-reconciliation/R6_mesen_summary.json"),
    ("attributable framebuffer evidence",
     "evidence/m2f2-qualification-reconciliation/captures/*.png"),
    ("applicable discriminating controls",
     "evidence/m2f2-qualification-reconciliation/R5_controls_final.txt"),
    ("production identity verification",
     "evidence/m2f2-qualification-reconciliation/R1_baseline.txt"),
    ("regression preservation evidence",
     "evidence/m2f2-qualification-reconciliation/R7_regression.txt"),
    ("the repository nonconformance record",
     "evidence/m2f2-qualification-reconciliation/R8_publication_gate.txt"),
    ("the reconciliation report",
     "docs/milestones/M2F2_MESEN_RECONCILIATION.md"),
]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify_archive(zip_path, out_name):
    """Extract to a scratch directory and verify BOTH ways.

    022-E.3 §9: "Verify archive completeness against the required deliverable
    inventory, not merely against its own manifest" and "verify every manifest
    entry after clean extraction". Those are two checks and this runs both.
    """
    import re
    import tempfile
    import zipfile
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
    # **NOT `release-*`.** §9 forbids giving the isolated feasibility ROM a
    # release-package designation, and every other `release*/` directory in
    # this repository IS an accepted package. A bundle named `release-…`
    # would read as one at a glance.
    ap.add_argument("--out", default="review-m2f2-feasibility")
    ap.add_argument("--zip", action="store_true",
                    help="also write <out>.zip and verify it after a clean "
                         "extraction, both against its manifest and against "
                         "the required deliverable inventory")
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

    if not a.zip:
        return 1 if prod else 0

    import zipfile
    zip_path = out.parent / (out.name + ".zip")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob("*")):
            if f.is_file():
                z.write(f, str(pathlib.Path(out.name) / f.relative_to(out)))
    bad, missing, n = verify_archive(zip_path, out.name)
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
    if bad or missing:
        return 1
    return 1 if prod else 0


if __name__ == "__main__":
    sys.exit(main())
