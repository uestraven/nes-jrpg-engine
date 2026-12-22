#!/usr/bin/env python3
"""NEGATIVE CONTROL: commit an ability the actor cannot afford.

CT06 and §6's revalidation requirement. The resolver checks affordability
immediately before `commit`; removing that check lets an unaffordable ability
commit the turn, saturate the pool at zero and resolve as though it had been
paid for.

**THE POOL STILL CANNOT GO NEGATIVE**, because `abil_pay` saturates -- so a
test that only watched for an impossible MP value would pass. What changes is
that the turn is CONSUMED and the effect APPLIED for an action the actor could
not pay for.

What must FAIL: the unaffordable-refusal oracle.
What must still PASS: the HP-cost floor, which is a different arm.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_resolve.s"
#: **REPOINTED BY F7-UI-001.** The refusal arms are named now -- the
#: cost refusal has to pass its reason to `cb_reject_msg` -- so the
#: branch target moved from `refuse` to `refuse_cost`. The DEFECT is
#: unchanged: affordability is not re-validated at commitment.
ANCHOR = '        jsr abil_affordable\n        bcc refuse_cost\n        jsr commit'
REPLACE = '        ; CONTROL: affordability is not revalidated at commitment.\n        jsr commit'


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
    print(f"negative control applied to {TARGET}: an unaffordable ability commits")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
