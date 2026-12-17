#!/usr/bin/env python3
"""NEGATIVE CONTROL: the status panel reads persistent party HP again.

024-E-R1 §7 requires a discriminating control for stale or incorrect
status-panel HP, IN ADDITION to authoritative HP-state checks. This is that
control, and it restores the exact defect the Executive rejected: the panel
sourced HP from `party_get(PF_HP)` -- `pty_hp_*`, which no battle writes --
while the resolver damaged `cb_hp_*`.

**EVERY AUTHORITATIVE-STATE ORACLE PASSES ON THIS BUILD.** The resolver still
applies the correct damage exactly once, `cb_hp_*` still falls, hurt still
fires, weak and KO still follow combatant state, and the outcome message
still reports the right figure. Measured on the rejected candidate: six
damaging attacks, `cb_hp` decreased six times, rendered digits changed ZERO
times. Only an oracle that reads the SCREEN can see it -- which is precisely
why §7 asks for this control and why the original qualification passed.

What must FAIL: the rendered-digit checks.
What must still PASS: the damage itself, the hurt reaction, the pose
precedence and the message figure.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "battle.s"
ANCHOR = """.proc bt_hp_emit
        lda cb_hp_lo, x
        sta tmp4
        lda cb_hp_hi, x
        sta tmp5"""
REPLACEMENT = """.proc bt_hp_emit
        ; CONTROL: the panel reads the PERSISTENT party copy again, which no
        ; battle writes, so the figures freeze at their pre-battle values.
        lda #PF_HP
        jsr party_get
        bcs ctl_out
        jmp bt_figure_emit
ctl_out:
        rts
        lda cb_hp_lo, x
        sta tmp4
        lda cb_hp_hi, x
        sta tmp5"""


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
    print("negative control applied to src/world/battle.s: the status panel "
          "reads persistent party HP")
    return 0


if __name__ == "__main__":
    sys.exit(main())
