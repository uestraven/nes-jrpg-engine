#!/usr/bin/env python3
"""Emit build/generated/build_id.inc, the 8-character build identifier.

The identifier is derived only from committed repository state, so two clean
builds of the same revision produce byte-identical ROMs:

    <short revision>   8 uppercase hex characters, when the inputs are clean
    <short revision>+  7 hex characters plus '+', when an input is modified
    NOCOMMIT           when there is no git history yet

No timestamp, hostname, path or build counter is ever embedded in the ROM.

IT TRACKS THE ROM'S INPUTS, NOT HEAD, and that distinction is the point.

The identifier used to be HEAD's short hash. Because it is embedded in the ROM,
*every* commit changed the ROM -- including commits that touched only tests,
documentation or evidence. Three consequences, all bad:

  * a release package could never be committed, because committing it changed
    the commit, which changed the build id, which changed the ROM it contained;
  * a SHA-256 recorded in a committed document invalidated itself on the next
    commit;
  * "does this verification-only commit change runtime bytes?" had the answer
    "yes, by eight characters", which is true and useless.

Assignment 007-C section 2 requires that build identifiers "not create a
requirement for a self-referential packaging commit". So the identifier is now
the last revision that touched anything the ROM is actually built from. A
docs-only or tests-only commit leaves the ROM byte-identical, and a recorded
checksum stays true.

RUNTIME_INPUTS is the whole of that definition. It is asserted against the
build's real dependency graph by HostBuildIdentity in
tests/test_host_build_system.py -- a path missing from this list would mean a
ROM that changed without its identifier changing, which is worse than the
problem being fixed, so it is a tested property rather than a careful comment.
"""
import argparse
import pathlib
import subprocess
import sys


# Everything the ROM is built from. Not tests, docs, evidence, the release
# package, or the Mesen container harness -- none of which can alter a byte of
# the artifact. Generators that run BEFORE ld65 are inputs; split_rom.py,
# make_manifest.py, validate_rom.py and make_release.py all run after it and
# cannot change the ROM.
RUNTIME_INPUTS = (
    "src",
    "assets",
    "config",
    "Makefile",
    "tools/gen_build_id.py",
    "tools/gen_chr.py",
    "tools/gen_linker_cfg.py",
    "tools/gen_world_assets.py",
    "tools/romsig.py",
)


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
    """The short revision of the last commit to touch a ROM input."""
    commit = git("log", "-1", "--format=%h", "--abbrev=8",
                 "--", *RUNTIME_INPUTS)
    if not commit:
        # No history yet, or no commit has ever touched an input.
        commit = git("rev-parse", "--short=8", "HEAD")
    if not commit:
        return "NOCOMMIT"
    commit = commit.upper()
    # Dirty only counts if an INPUT is dirty. An edited document does not make
    # the ROM provisional, and saying it does is what forced the packaging
    # commit to be self-referential.
    dirty = git("status", "--porcelain", "--", *RUNTIME_INPUTS)
    if dirty:
        return (commit[:7] + "+")
    return commit[:8]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=False)
    ap.add_argument("--print", action="store_true")
    ap.add_argument("--print-inputs", action="store_true",
                    help="list the paths the identifier is derived from, so "
                         "tests read the definition rather than copying it")
    a = ap.parse_args()
    if a.print_inputs:
        for path in RUNTIME_INPUTS:
            print(path)
        return 0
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
    if not a.out:
        if a.print:
            print(bid)
        return 0
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    if not outp.exists() or outp.read_text() != text:
        outp.write_text(text)
    if a.print:
        print(bid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
