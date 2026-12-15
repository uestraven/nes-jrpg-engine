#!/usr/bin/env python3
"""NEGATIVE CONTROL (022-E.9 §9) -- restore the premature highlight.

    python3 -I tools/break_prod_premature_highlight.py [module]

Removes the ownership guard 022-E.9 added at the top of `bt_load`, which is
the whole correction: without it `battle_init_state`'s default of 0 survives
into the first composition and slot 0 is highlighted before the scheduler has
published anyone -- M2F2-PRES-001 exactly as the Executive reported it.

**SIZE-NEUTRAL, SO THE ONLY DIFFERENCE IS THE DEFECT.** The four instructions
become ten `nop`s, so every later address in bank 4 is unmoved and nothing
else about the build changes.

**IT MUST FAIL THE DEDICATED ENTRY QUALIFICATION, NOT THE SHARED HELPER.**
`settle_presentation` deliberately cannot see the pre-ownership interval --
022-E.9-R §3 -- so the assertions that catch this are
`EmulatedBattleHighlightOwnership.test_no_name_is_highlighted_before_ownership`
and `tools/measure_highlight_ownership.py`. A control that only moved the
shared helper would prove nothing about the defect.

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** `isolated_build.sh` runs a patch with no arguments from the
worktree root, so the production module is the default.
"""
import pathlib
import sys

DEFAULT = "src/world/battle.s"
ANCHOR = """        lda act_actor
        cmp #CB_EMPTY
        bne :+                      ; ownership stands: environment-only
        sta bt_actor                ; A = CB_EMPTY: nobody is acting yet
:"""
#: `lda abs` 3 + `cmp #` 2 + `bne` 2 + `sta abs` 3 = 10 bytes.
REPLACEMENT = "\n".join(["        nop"] * 10)


def main():
    if len(sys.argv) > 2:
        raise SystemExit(__doc__)
    p = pathlib.Path(sys.argv[1] if len(sys.argv) == 2 else DEFAULT)
    t = p.read_text()
    n = t.count(ANCHOR)
    assert n == 1, f"the ownership guard matched {n} times, expected 1"
    t = t.replace(ANCHOR, REPLACEMENT, 1)
    assert "sta bt_actor" not in t.split(".proc bt_load")[1].split(".endproc")[0], \
        "a write to bt_actor survived inside bt_load"
    p.write_text(t)
    print("negative control applied: the ownership guard is gone, so the "
          "default actor index is highlighted before any publication")


if __name__ == "__main__":
    main()
