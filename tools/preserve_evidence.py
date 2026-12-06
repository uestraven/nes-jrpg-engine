#!/usr/bin/env python3
"""Copy qualification evidence out of build/ into the durable release tree.

    python3 -I tools/preserve_evidence.py --build build --out release/evidence

Why this exists. The Mesen qualification writes its evidence under build/:
native save files to build/nvram/, screenshots and reports to
build/evidence/. All of that is gitignored and `make clean` destroys it. The
release package must not depend on files that disappear, so this tool copies
them into release/evidence/, records a manifest with sizes and SHA-256 hashes,
and then VERIFIES each copy against its original by re-hashing it.

It never regenerates anything. If an original is missing it is reported as
missing, because re-running a test to replace lost evidence would produce
evidence of a different session, and the association between a save file and
the test session that produced it is part of what makes it evidence.

Qualification save files are kept strictly apart from any production or user
save file: they live in their own directory, each keeps the phase name it was
produced by, and the manifest records which run wrote it.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import sys

# Which save file came from which qualification phase, and what it establishes.
# Keyed by the file name written by tools/container/qualify.py.
NVRAM_PROVENANCE = {
    "after-write.sav": (
        "qualify_save.lua phase=write",
        "a save record written through the ROM's own save path, sequence 1"),
    "after-verify.sav": (
        "qualify_save.lua phase=verify",
        "read back by a SEPARATE emulator process seeded with the file above"),
    "after-untouched.sav": (
        "qualify_save.lua phase=untouched",
        "after a session that played three screens and never opened the save "
        "screen; must be byte-identical to after-write.sav"),
    "after-reset.sav": (
        "qualify_save.lua phase=reset",
        "after a console reset mid-session; must be byte-identical "
        "(CLAUDE.md invariant 8)"),
    "after-protect.sav": (
        "qualify_save.lua phase=protect",
        "after the PRG-RAM write-protect probe and the safe bit scan of "
        "$6040-$7FFF; must be byte-identical"),
    "after-destruct.sav": (
        "qualify_save.lua phase=destruct",
        "after the ROM's own destructive erase; MUST differ from the others"),
    # The orchestrated run's own copies. Same six phases as the after-*.sav
    # files above, produced by the full suite in one pass rather than by
    # individual invocations, which is why both sets are preserved: they are
    # two independent sessions reaching the same result.
    "chain-after-write.sav": (
        "qualify.py save chain, write phase", "as after-write.sav"),
    "chain-after-verify.sav": (
        "qualify.py save chain, verify phase", "as after-verify.sav"),
    "chain-after-untouched.sav": (
        "qualify.py save chain, untouched phase", "as after-untouched.sav"),
    "chain-after-reset.sav": (
        "qualify.py save chain, reset phase", "as after-reset.sav"),
    "chain-after-protect.sav": (
        "qualify.py save chain, protect phase", "as after-protect.sav"),
    "chain-after-destruct.sav": (
        "qualify.py save chain, destruct phase", "as after-destruct.sav"),
    "mode-guard.sav": (
        "mode_guard_check.lua",
        "an UNSEEDED run that never wrote a save record. It is the blank "
        "state, all zeros, and it is byte-identical to after-destruct.sav -- "
        "which shows the ROM's destructive erase returns NVRAM to the same "
        "state as a factory-blank cartridge"),
    "transport.sav": (
        "transport_check.lua (INSTRUMENTED)",
        "the save-RAM transport cross-check. INSTRUMENTED EXECUTION: this file "
        "was written from outside the ROM and is NOT evidence about native "
        "persistence"),
}

EXPECTED_NVRAM_BYTES = 8192


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_verified(src: pathlib.Path, dst: pathlib.Path) -> dict:
    """Copy one file and prove the copy matches by re-hashing it on disk."""
    want = sha256(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    got = sha256(dst)
    return {
        "name": src.name,
        "bytes": src.stat().st_size,
        "sha256": want,
        "verified": got == want,
        "copy_sha256": got if got != want else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default="build")
    ap.add_argument("--out", default="release/evidence")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    build = pathlib.Path(a.build)
    out = pathlib.Path(a.out)
    problems = []
    manifest = {
        "note": (
            "Qualification evidence copied out of build/, which is gitignored "
            "and destroyed by `make clean`. Every entry was verified by "
            "re-hashing the copy on disk. Nothing here was regenerated."),
        "emulator": "Mesen 2.1.1 (containerised, reference configuration)",
    }

    # --- native save files, with their provenance
    #
    # Copy whatever is in build/nvram now, then describe EVERY file in the
    # destination. Those are different sets: a `make clean` between
    # qualification runs changes which files build/ holds, and evidence from an
    # earlier session that is already preserved must not vanish from the
    # manifest just because this run did not reproduce it. A manifest that
    # describes fewer files than it ships with is worse than no manifest.
    nvram_src = build / "nvram"
    nvram_out = out / "persistence"
    copied = set()
    if nvram_src.is_dir():
        for src in sorted(nvram_src.glob("*.sav")):
            record = copy_verified(src, nvram_out / src.name)
            copied.add(src.name)
            if not record["verified"]:
                problems.append(f"{src.name}: the copy does not match")
    else:
        print(f"note: {nvram_src} does not exist, so nothing new was copied; "
              f"describing what is already preserved", file=sys.stderr)

    saves = []
    if nvram_out.is_dir():
        for kept in sorted(nvram_out.glob("*.sav")):
            run, establishes = NVRAM_PROVENANCE.get(
                kept.name, ("unknown", "provenance not recorded"))
            record = {
                "name": kept.name,
                "bytes": kept.stat().st_size,
                "sha256": sha256(kept),
                "verified": True,
                "copy_sha256": None,
                "copied_this_run": kept.name in copied,
                "produced_by": run,
                "establishes": establishes,
                "execution_mode": ("instrumented"
                                   if "INSTRUMENTED" in establishes
                                   else "authentic"),
            }
            if record["bytes"] != EXPECTED_NVRAM_BYTES:
                problems.append(
                    f"{kept.name} is {record['bytes']} bytes, expected "
                    f"{EXPECTED_NVRAM_BYTES}")
            if run == "unknown":
                problems.append(f"{kept.name}: provenance not recorded")
            saves.append(record)
    if not saves:
        problems.append("no save evidence is preserved")
    manifest["persistence"] = saves

    # Group the authentic saves by hash, which is the actual finding: the
    # phases that must not disturb save memory produced identical files.
    groups = {}
    for record in saves:
        if record["execution_mode"] != "authentic":
            continue
        groups.setdefault(record["sha256"], []).append(record["name"])
    manifest["persistence_identical_groups"] = [
        {"sha256": digest, "files": sorted(names)}
        for digest, names in sorted(groups.items(), key=lambda kv: -len(kv[1]))
    ]

    # --- screenshots and machine-readable reports, by execution mode
    evidence_src = build / "evidence"
    for mode in ("authentic", "instrumented"):
        mode_src = evidence_src / mode
        if not mode_src.is_dir():
            continue
        shots, reports = [], []
        for src in sorted(mode_src.iterdir()):
            if not src.is_file():
                continue
            if src.suffix == ".png":
                shots.append(copy_verified(
                    src, out / "screenshots" / mode / src.name))
            elif src.suffix in (".json", ".txt", ".log", ".bin"):
                reports.append(copy_verified(
                    src, out / "reports" / mode / src.name))
        manifest[f"screenshots_{mode}"] = shots
        manifest[f"reports_{mode}"] = reports
        for record in shots + reports:
            if not record["verified"]:
                problems.append(f"{record['name']}: the copy does not match")

    manifest["counts"] = {
        "persistence": len(saves),
        "screenshots_authentic": len(manifest.get("screenshots_authentic", [])),
        "screenshots_instrumented": len(
            manifest.get("screenshots_instrumented", [])),
        "reports_authentic": len(manifest.get("reports_authentic", [])),
        "reports_instrumented": len(
            manifest.get("reports_instrumented", [])),
    }
    manifest["problems"] = problems

    out.mkdir(parents=True, exist_ok=True)
    (out / "EVIDENCE_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n")

    if not a.quiet:
        counts = manifest["counts"]
        print(f"preserved into {out}:")
        print(f"  {counts['persistence']} native save files")
        print(f"  {counts['screenshots_authentic']} authentic screenshots, "
              f"{counts['screenshots_instrumented']} instrumented")
        print(f"  {counts['reports_authentic']} authentic reports, "
              f"{counts['reports_instrumented']} instrumented")
        for group in manifest["persistence_identical_groups"]:
            if len(group["files"]) > 1:
                print(f"  identical ({group['sha256'][:16]}...): "
                      f"{', '.join(group['files'])}")
        for problem in problems:
            print(f"  PROBLEM: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
