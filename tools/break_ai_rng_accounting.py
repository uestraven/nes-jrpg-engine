#!/usr/bin/env python3
"""NEGATIVE CONTROL: stop counting the AI's logical sample.

024 §10 requires discriminating incorrect RNG accounting and §5.4 preserves
"completed logical-sample accounting". `ai_target` increments `rng_calls`
exactly once per accepted draw, the same contract the resolver's own draws
observe -- `range_reject` increments nothing, so a rejected draw and an
exhausted budget both count zero. This removes the increment.

**THE DRAW STILL HAPPENS**, so the RNG state advances and target selection is
unchanged: only the accounting is wrong. A test comparing enemy behaviour
would pass; only one that reconciles logical samples against the state's
advance can see it.

What must FAIL: the RNG accounting reconciliation.

What must still PASS: everything about the action itself -- selection,
damage, presentation and retirement.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_sched.s"
ANCHOR = """        inc rng_calls
        sta tmp7"""
REPLACEMENT = """        ; CONTROL: the logical sample is not counted.
        sta tmp7"""


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(ANCHOR) != 1:
        print(f"FATAL: {TARGET} contains {text.count(ANCHOR)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    path.write_text(text.replace(ANCHOR, REPLACEMENT, 1))
    print("negative control applied to src/world/combat_sched.s: the AI's "
          "logical sample is not counted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
