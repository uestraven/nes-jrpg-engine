#!/usr/bin/env python3
"""Assemble the physical validation release package.

The package is a self-contained directory the project owner can copy to their own
machine: the ROM, the two raw programming images, the build manifest, checksums,
and the documents needed to run the procedure. It requires no toolchain, no
compilation and no access to the engineering environment.

    make release-package

The ROM must be exactly 786,448 bytes and must be byte-identical to the build in
build/; this refuses to package anything else.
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
    ("docs/hardware/PHYSICAL_VALIDATION.md", "PHYSICAL_VALIDATION.md"),
    ("docs/hardware/RESULTS_TEMPLATE.md", "RESULTS_TEMPLATE.md"),
    ("docs/hardware/KNOWN_ISSUES.md", "KNOWN_ISSUES.md"),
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
    a = ap.parse_args()

    repo = pathlib.Path(a.repo).resolve()
    build = repo / a.build
    out = repo / a.out

    artifacts = {
        f"{a.name}.nes": ROM_BYTES,
        f"{a.name}.prg": PRG_BYTES,
        f"{a.name}.chr": CHR_BYTES,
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
    for src, dst in DOCS:
        source = repo / src
        if not source.exists():
            print(f"error: missing document {src}", file=sys.stderr)
            return 1
        shutil.copy2(source, out / dst)

    # SHA256SUMS.txt in the format `shasum -a 256 -c` and `sha256sum -c` accept.
    packaged = sorted(p.name for p in out.iterdir())
    lines = [f"{sha256(out / n)}  {n}" for n in packaged]
    (out / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n")

    # Verify what was just written, rather than assuming the copies are good.
    for name in artifacts:
        if sha256(out / name) != sha256(build / name):
            print(f"error: {name} differs from the build after copying",
                  file=sys.stderr)
            return 1

    print(f"release package: {out}")
    print(f"build id       : {manifest['build_id']}")
    print(f"git commit     : {manifest['git']['commit'][:8]}")
    print(f"dirty tree     : {manifest['git']['working_tree_dirty']}")
    print()
    for name in packaged + ["SHA256SUMS.txt"]:
        p = out / name
        print(f"  {p.stat().st_size:>9}  {sha256(p)}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
