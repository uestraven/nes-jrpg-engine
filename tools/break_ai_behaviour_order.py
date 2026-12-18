#!/usr/bin/env python3
"""NEGATIVE CONTROL: emit the behaviour rule lists in the wrong order.

**THE DEFECT THAT WAS REAL, PRESERVED AS A CONTROL.** `cb_ai` holds the index
`BT_AI_*` names, where PASSIVE is 0 and AGGRESSIVE is 1; the first draft of the
emitter listed the classes in its own reading order,
`(aggressive, passive, caster, support)`, which handed every aggressive enemy
the PASSIVE list and vice versa.

**NOTHING CRASHES AND EVERY LEGALITY ORACLE PASSES.** An enemy still publishes
a command the resolver implements, still targets the opposing side, still
targets only the living and still costs exactly one logical sample -- it just
always DEFENDS, because the passive list's only rule is DEFEND. The oracle that
sees it is the one requiring an enemy to actually USE an ability.

What must FAIL: the enemy-uses-an-ability oracle.
What must still PASS: every legality oracle, which is the point.

It patches the GENERATOR rather than the ROM, so the build must regenerate the
assets -- `make world` does.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("tools") / "gen_world_assets.py"
ANCHOR = "        classes = BT_ENEMY_AI"
REPLACE = ('        classes = ("aggressive", "passive", "caster", "support")'
           '  # CONTROL')


def main(argv):
    root = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {TARGET}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, REPLACE, 1))
    print(f"negative control applied to {TARGET}: the behaviour rule lists "
          f"are emitted in the wrong order")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
