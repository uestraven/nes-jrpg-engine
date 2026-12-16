#!/usr/bin/env python3
"""NEGATIVE CONTROL: draw the player with the horizontal flip bit set.

negative control applied to src/world/player.s: OAM horizontal flip forced on

CH001-C Revision 3 authors the left-facing and right-facing artwork
explicitly and CH001-D section 6 forbids runtime mirroring. This control
introduces exactly that: `draw_player` sets OAM_ATTR_FLIP_H, so every
quadrant is drawn mirrored.

What makes it worth having is that the tile indices do not change. The
compiled frame is still selected correctly, the frame table is untouched,
the artwork in CHR is untouched, and the quadrant POSITIONS are untouched --
the PPU mirrors inside each 8x8 tile. So the CHR digest passes, the tile
check passes, and the geometry check passes. Only an oracle that reads the
OAM ATTRIBUTE BYTE sees it, and the character comes out with its features
on the wrong side and its two halves exchanged.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.

Invoked by tools/isolated_build.sh WITH NO ARGUMENTS and with the
worktree as its working directory, which is the convention every engine
control in tools/ follows.
"""
import pathlib
import sys

# Anchored on the PLAYER's site specifically. entity.s carries a
# near-identical line for NPCs, and a control that patched that one instead
# would leave the player unmirrored while reporting itself applied -- the
# `init_party` / `init_enemies` mistake, which cost an hour the first time.
TARGET = pathlib.Path("src") / "world" / "player.s"
OLD = "        lda #OAM_ATTR_PAL0\n"
NEW = "        lda #OAM_ATTR_PAL0 | OAM_ATTR_FLIP_H\n"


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
    print(f"negative control applied to {TARGET}: OAM horizontal flip forced "
          f"on for the player metasprite")
    return 0


if __name__ == "__main__":
    sys.exit(main())
