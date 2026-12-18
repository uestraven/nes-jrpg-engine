#!/usr/bin/env python3
"""NEGATIVE CONTROL: let a heal restore a knocked-out ally.

FA04 and §5.3: healing must not revive. The guard is `cb_heal_hp`'s ALIVE
test, which is also what forces `abil_revive` to raise the bit BEFORE healing.
Removing it makes a heal resurrect.

**IT IS A TWO-SITE PATCH, AND THE FIRST VERSION WAS NOT.** Removing
`cb_heal_hp`'s guard alone changed nothing measurable, because `do_entry`'s
post-commit re-validation NEGATES a target that is not ALIVE unless the action
is a revival -- so the heal never reached `do_apply` at all and the control
reported NOT DISCRIMINATING. The two checks are not independent: the outer one
masks the inner one completely. This is the same shape as the absent slot
whose LIVE and ALIVE bits are both clear, which CLAUDE.md already records.

**THE ASSET COMPILER MAKES IT UNREPRESENTABLE TOO** -- only a revival may
target `ko_ally` -- so the guards are the second and third of three defences
and the oracle has to reach them by injection. A test driven only through the
menu could not see the patch at all.

What must FAIL: the heal-refuses-a-KO oracle.
What must still PASS: the revival itself, which needs the heal to work.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_resolve.s"
ANCHOR = '        lda cb_flags, x\n        and #CB_F_ALIVE\n        beq none                ; **NEVER SILENTLY REVIVES**'
REPLACE = '        lda cb_flags, x\n        ; CONTROL: the never-silently-revive guard is gone.'

#: The OUTER gate, which masks the inner one completely. `do_entry` admits a
#: non-alive target only for a REVIVE; letting every kind through is what
#: lets the heal reach `do_apply` so the removed guard above can be observed
#: at all.
ANCHOR2 = '        jsr abil_current\n        bcc negate\n        lda bt_abil_kind, y\n        cmp #AK_REVIVE\n        bne negate\nalive:'
REPLACE2 = '        ; CONTROL: every ability admits a non-alive target.\n        jsr abil_current\n        bcc negate\nalive:'


def main(argv):
    root = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    src = path.read_text()
    for label, anchor in (("the heal guard", ANCHOR),
                          ("the entry gate", ANCHOR2)):
        n = src.count(anchor)
        if n != 1:
            print(f"FATAL: {n} match(es) for {label}'s anchor in {TARGET}; "
                  f"expected exactly one. The control is STALE and must be "
                  f"repointed before it can prove anything.", file=sys.stderr)
            return 1
    src = src.replace(ANCHOR, REPLACE, 1).replace(ANCHOR2, REPLACE2, 1)
    path.write_text(src)
    print(f"negative control applied to {TARGET}: a heal restores a knocked-out ally")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
