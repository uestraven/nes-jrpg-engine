#!/usr/bin/env python3
"""NEGATIVE CONTROL: displace the bottom half of every 16x16 metasprite.

negative control applied to src/world/metasprite.s: bottom quadrant offset 8 -> 9

CH001-D section 9 asks for evidence of "no apparent clipping or quadrant
displacement" and "stable alignment across pose changes". This control
produces a one-pixel vertical seam between a character's top and bottom
halves -- small enough that a screenshot reviewer might take it for the
artwork, and invisible to every oracle that looks only at tile indices.

Anchored on the trailing comment, which is the only text distinguishing the
bottom-quadrant add from the right-quadrant one eight lines above it. An
anchor of `adc #8` alone would match the X offset, break the HORIZONTAL
geometry instead, and still report itself applied.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.

Invoked by tools/isolated_build.sh WITH NO ARGUMENTS and with the
worktree as its working directory, which is the convention every engine
control in tools/ follows.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "metasprite.s"
OLD = "        adc #8                      ; bottom quadrants\n"
NEW = "        adc #9                      ; bottom quadrants\n"


def main():
    # The worktree is the working directory; see the header. Accepting an
    # optional root as well keeps the script runnable by hand for a dry run.
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(OLD) != 1:
        print(f"FATAL: {TARGET} contains {text.count(OLD)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    path.write_text(text.replace(OLD, NEW))
    print(f"negative control applied to {TARGET}: bottom quadrant vertical "
          f"offset 8 -> 9")
    return 0


if __name__ == "__main__":
    sys.exit(main())
