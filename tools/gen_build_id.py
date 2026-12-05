#!/usr/bin/env python3
"""Emit build/generated/build_id.inc, the 8-character build identifier.

The identifier is derived only from committed repository state, so two clean
builds of the same commit produce byte-identical ROMs:

    <short commit>   8 uppercase hex characters, when HEAD is clean
    <short commit>+  7 hex characters plus '+', when the tree is dirty
    NOCOMMIT         when there is no git history yet

No timestamp, hostname, path or build counter is ever embedded in the ROM.
"""
import argparse
import pathlib
import subprocess
import sys


def git(*args: str) -> str | None:
    try:
        out = subprocess.run(("git",) + args, capture_output=True, text=True,
                             timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip()


def build_id() -> str:
    commit = git("rev-parse", "--short=8", "HEAD")
    if not commit:
        return "NOCOMMIT"
    commit = commit.upper()
    dirty = git("status", "--porcelain")
    if dirty:
        return (commit[:7] + "+")
    return commit[:8]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--print", action="store_true")
    a = ap.parse_args()
    bid = build_id()
    assert len(bid) == 8, bid
    assert all(32 <= ord(c) <= 94 for c in bid), bid
    text = (
        "; GENERATED FILE -- do not edit. Produced by tools/gen_build_id.py.\n"
        "; The build identifier is derived from committed repository state only.\n"
        "\n"
        "BUILD_ID_LEN = 8\n"
        "\n"
        ".macro BUILD_ID_BYTES\n"
        f'        .byte "{bid}", 0\n'
        ".endmacro\n"
    )
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    if not outp.exists() or outp.read_text() != text:
        outp.write_text(text)
    if a.print:
        print(bid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
