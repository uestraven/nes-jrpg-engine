#!/usr/bin/env python3
"""Verify that an independent clean build produces byte-identical artifacts.

Runs `make BUILD=<fresh temporary directory> build`, which regenerates every
generated file, reassembles every source and relinks from scratch, then compares
the resulting .nes, .prg and .chr byte for byte against the artifacts already in
build/.

No post-processing of build output is performed anywhere in this project; the
determinism therefore comes from the toolchain and the generators, not from
rewriting the image after the fact.
"""
import argparse
import hashlib
import pathlib
import shutil
import subprocess
import sys
import tempfile


def sha256(path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    # Which make target to rebuild. The repository now has two ROM targets and
    # each must be independently reproducible, so the target is a parameter
    # rather than hardcoded to the diagnostic ROM's.
    ap.add_argument("--target", default="build",
                    help="make target to rebuild (build, world)")
    ap.add_argument("--keep", action="store_true",
                    help="keep the second build directory for inspection")
    a = ap.parse_args()

    repo = pathlib.Path(__file__).resolve().parent.parent
    rom = pathlib.Path(a.rom).resolve()
    name = rom.stem

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="nesdet-", dir=repo / "build"))
    try:
        proc = subprocess.run(["make", f"BUILD={tmp}", a.target], cwd=repo,
                              capture_output=True, text=True, timeout=1800)
        if proc.returncode != 0:
            print("second build failed:", file=sys.stderr)
            print(proc.stdout[-4000:], file=sys.stderr)
            print(proc.stderr[-4000:], file=sys.stderr)
            return 1

        ok = True
        for ext in (".nes", ".prg", ".chr"):
            first = rom.with_suffix(ext)
            second = tmp / f"{name}{ext}"
            h1, h2 = sha256(first), sha256(second)
            status = "identical" if h1 == h2 else "DIFFERENT"
            print(f"{ext[1:]:>3}: {status}  {h1}")
            if h1 != h2:
                ok = False
                print(f"     second build: {h2}", file=sys.stderr)
        if ok:
            print("determinism check passed: both builds are byte-identical")
            return 0
        print("determinism check FAILED", file=sys.stderr)
        return 1
    finally:
        if not a.keep:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
