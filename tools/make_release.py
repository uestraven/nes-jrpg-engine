#!/usr/bin/env python3
"""Assemble the validation release package.

The package is a self-contained directory the project owner can copy to their own
machine: the ROM, the two raw programming images, the build manifest, checksums,
the documents needed to run the procedure, the reference emulator configuration,
and the qualification evidence. It requires no toolchain, no compilation, no
Docker and no access to the engineering environment.

    make release-package

The ROM must be exactly 786,448 bytes and must be byte-identical to the build in
build/; this refuses to package anything else.

Evidence comes from the committed `evidence/` tree, NOT from `build/`. That
matters: this script rebuilds the output directory from scratch, and `build/` is
destroyed by `make clean`. `tools/preserve_evidence.py` is what moves evidence
out of `build/` into `evidence/`, and it must be run while the evidence is still
there. Packaging straight from `build/` would produce a release whose evidence
vanishes the first time anyone cleans the tree.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import sys

ROM_BYTES = 786448
PRG_BYTES = 524288
CHR_BYTES = 262144

# (source, destination name) -- documents are copied, not linked, so the package
# survives being moved off this machine.
DOCS = (
    ("docs/hardware/QUICK_START.md", "QUICK_START.md"),
    ("docs/hardware/EMULATOR_VALIDATION.md", "EMULATOR_VALIDATION.md"),
    ("docs/hardware/PHYSICAL_VALIDATION.md", "PHYSICAL_VALIDATION.md"),
    ("docs/hardware/RESULTS_TEMPLATE.md", "RESULTS_TEMPLATE.md"),
    ("docs/hardware/KNOWN_ISSUES.md", "KNOWN_ISSUES.md"),
)

# Directory trees copied in whole, (source, destination) relative to the repo.
TREES = (
    ("evidence", "evidence"),
    ("config/reference-emulator", "reference-emulator"),
)

# The ten diagnostic screens plus the menu plus the five further graphics pages
# plus the controller screen under load: the seventeen captures the owner can
# compare their own screen against. Named explicitly so a missing one is an
# error rather than a quietly shorter list.
CANONICAL_SCREENSHOTS = tuple(
    f"qualify_screens-{tag}.png" for tag in (
        "menu", "status", "graphics", "controller", "audio", "prgbank",
        "chrbank", "mirror", "savemem", "timing", "stress",
        "graphics-page2", "graphics-page3", "graphics-page4",
        "graphics-page5", "graphics-page6", "controller-pressed",
    )
)


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--build", default="build")
    ap.add_argument("--out", default="release")
    ap.add_argument("--name", default="m0-diagnostics")
    ap.add_argument("--config", default=None,
                    help="ROM config, for the expected sizes. Defaults to the "
                         "diagnostic ROM's.")
    # The two ROM targets ship different documents and different evidence, so
    # the package contents are parameters rather than constants. Defaults
    # reproduce the accepted M0 package exactly.
    ap.add_argument("--docs", action="append", default=None,
                    metavar="SRC:DST",
                    help="a document to include; repeatable")
    ap.add_argument("--tree", action="append", default=None,
                    metavar="SRC:DST",
                    help="a directory to include whole; repeatable")
    ap.add_argument("--require-screenshots", action="store_true",
                    default=None,
                    help="fail if the canonical screenshot set is incomplete")
    a = ap.parse_args()

    docs = DOCS if a.docs is None else tuple(
        tuple(spec.split(":", 1)) for spec in a.docs)
    trees = TREES if a.tree is None else tuple(
        tuple(spec.split(":", 1)) for spec in a.tree)
    require_shots = (a.docs is None if a.require_screenshots is None
                     else a.require_screenshots)

    repo = pathlib.Path(a.repo).resolve()
    build = repo / a.build
    out = repo / a.out

    cfg_sizes = {}
    if a.config:
        c = json.loads((pathlib.Path(a.repo) / a.config).read_text())
        cfg_sizes = {"rom": c["total_file_bytes"],
                     "prg": c["prg_rom_bytes"], "chr": c["chr_rom_bytes"]}

    artifacts = {
        f"{a.name}.nes": cfg_sizes.get("rom", ROM_BYTES),
        f"{a.name}.prg": cfg_sizes.get("prg", PRG_BYTES),
        f"{a.name}.chr": cfg_sizes.get("chr", CHR_BYTES),
        f"{a.name}-manifest.json": None,
    }

    missing = [n for n in artifacts if not (build / n).exists()]
    if missing:
        print(f"error: run `make build` first; missing: {', '.join(missing)}",
              file=sys.stderr)
        return 1

    for name, expected in artifacts.items():
        actual = (build / name).stat().st_size
        if expected is not None and actual != expected:
            print(f"error: {name} is {actual} bytes, expected {expected}. "
                  "Refusing to package.", file=sys.stderr)
            return 1

    manifest = json.loads((build / f"{a.name}-manifest.json").read_text())
    if manifest["git"]["working_tree_dirty"]:
        print("warning: the working tree was dirty when this ROM was built, so "
              "the build id carries a '+' and the build is not reproducible by "
              "anyone else.", file=sys.stderr)

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    for name in artifacts:
        shutil.copy2(build / name, out / name)
    for src, dst in docs:
        source = repo / src
        if not source.exists():
            print(f"error: missing document {src}", file=sys.stderr)
            return 1
        shutil.copy2(source, out / dst)

    for src, dst in trees:
        source = repo / src
        if not source.is_dir():
            print(f"error: missing directory {src}. Evidence is packaged from "
                  f"the committed evidence/ tree; run "
                  f"`python3 -I tools/preserve_evidence.py` while the "
                  f"qualification output is still in build/.", file=sys.stderr)
            return 1
        shutil.copytree(source, out / dst)

    # The seventeen canonical screenshots must all be present. A release that
    # claims to contain them and does not is worse than one that does not claim.
    shots_dir = out / "evidence" / "screenshots" / "authentic"
    missing_shots = [n for n in CANONICAL_SCREENSHOTS
                     if not (shots_dir / n).exists()] if require_shots else []
    if missing_shots:
        print(f"error: {len(missing_shots)} of "
              f"{len(CANONICAL_SCREENSHOTS)} canonical screenshots are "
              f"missing: {', '.join(missing_shots)}", file=sys.stderr)
        return 1

    # SHA256SUMS.txt in the format `shasum -a 256 -c` and `sha256sum -c`
    # accept, covering every file in the package including the evidence tree.
    # Paths are relative to the package root so verification works after the
    # directory is moved.
    packaged = sorted(
        str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
    lines = [f"{sha256(out / n)}  {n}" for n in packaged]
    (out / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n")

    # Verify what was just written, rather than assuming the copies are good.
    for name in artifacts:
        if sha256(out / name) != sha256(build / name):
            print(f"error: {name} differs from the build after copying",
                  file=sys.stderr)
            return 1
    for src, dst in trees:
        for source in (repo / src).rglob("*"):
            if not source.is_file():
                continue
            copied = out / dst / source.relative_to(repo / src)
            if sha256(copied) != sha256(source):
                print(f"error: {copied} differs from {source} after copying",
                      file=sys.stderr)
                return 1

    print(f"release package: {out}")
    print(f"build id       : {manifest['build_id']}")
    print(f"git commit     : {manifest['git']['commit'][:8]}")
    print(f"dirty tree     : {manifest['git']['working_tree_dirty']}")
    print(f"files          : {len(packaged) + 1}"
          + (f" (including {len(CANONICAL_SCREENSHOTS)} canonical screenshots)"
             if require_shots else ""))
    print()
    for name in packaged:
        if "/" in name:         # the evidence tree is summarised, not listed
            continue
        p = out / name
        print(f"  {p.stat().st_size:>9}  {sha256(p)}  {name}")
    sums = out / "SHA256SUMS.txt"
    print(f"  {sums.stat().st_size:>9}  {sha256(sums)}  SHA256SUMS.txt")
    for src, dst in trees:
        count = sum(1 for p in (out / dst).rglob("*") if p.is_file())
        print(f"  {'':>9}  {'':>64}  {dst}/ ({count} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
