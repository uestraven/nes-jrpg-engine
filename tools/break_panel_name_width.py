#!/usr/bin/env python3
"""NEGATIVE CONTROL: narrow the name field back to eight columns.

negative control applied to src/world/world.inc: the name field reverted to eight

BPI-001-D widened the status panel's name field to nine by moving the panel
border. This reverts the ENGINE's half only -- the asset compiler still
accepts a nine-character name, so the build succeeds and CELESTINA is
rendered into a field one column too narrow.

What must FAIL: the full-name rendering test. What must still PASS: the
figures and the command labels, because the border is left where BPI-001-D
put it -- so the control is a statement about the NAME FIELD specifically
and not about the redistribution.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "world.inc"
OLD = "BT_PANEL_NAME_MAX   = 9"
NEW = "BT_PANEL_NAME_MAX   = 8"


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
    print("negative control applied to src/world/world.inc: the name field "
          "reverted to eight")
    return 0


if __name__ == "__main__":
    sys.exit(main())
