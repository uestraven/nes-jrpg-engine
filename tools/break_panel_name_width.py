#!/usr/bin/env python3
"""NEGATIVE CONTROL: narrow the asset compiler's name field back to eight.

negative control applied to tools/gen_world_assets.py: the compiler's name field reverted to eight

**THIS CONTROL TARGETS THE COMPILER, AND THE FIRST VERSION TARGETING THE
ENGINE TAUGHT ME WHY.** Reverting `world.inc`'s BT_PANEL_NAME_MAX to 8
changed nothing observable: the full name still rendered. The reason is that
**NOTHING IN THE ENGINE READS BT_PANEL_NAME_MAX.** Only BT_PANEL_NAME_COL is
used -- the write POSITION -- and `bt_member_name` hands `wtext_write` a
NUL-terminated string, so the renderer writes until the terminator and the
field width bounds nothing at run time.

So the only thing standing between an over-long name and the HP figure is the
ASSET COMPILER's refusal, and that is what this control removes. The expected
discriminator is therefore a BUILD FAILURE carrying the overflow message:
with the bound back at eight, CELESTINA is refused and the game ROM cannot be
produced at all.

A control whose must-fail half is "the build is refused" is unusual and is
the honest shape here: the protection being tested IS the refusal.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("tools") / "gen_world_assets.py"
OLD = "BT_PANEL_NAME_MAX = 9"
NEW = "BT_PANEL_NAME_MAX = 8"


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(OLD) != 1:
        print(f"FATAL: {TARGET} contains {text.count(OLD)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    path.write_text(text.replace(OLD, NEW))
    print("negative control applied to tools/gen_world_assets.py: the "
          "compiler's name field reverted to eight")
    return 0


if __name__ == "__main__":
    sys.exit(main())
