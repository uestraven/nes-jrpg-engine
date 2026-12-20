#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- apply the magnitude TWICE for one entry.

    python3 -I tools/break_resolve_double_apply.py [module]

INTENDED INVARIANT: HP is applied exactly once per entry

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'
# RE-ANCHORED AT 025-C: `do_apply` gained the four-way effect dispatch and
# the status rider, so `apply_hp` is now followed by a jump to the shared
# tail rather than by the latch. The DEFECT is unchanged -- the magnitude is
# applied twice for one entry -- and it is still on the damage arm, which is
# the arm `act_entry_done` guards.
#
# RE-ANCHORED AGAIN AT 025-F: F5-PRES-001 put the struck-set accumulation
# between `jsr apply_hp` and the jump to the tail, so the two lines are no
# longer adjacent. The anchor is the LABEL plus the call -- which is what
# identifies the damage arm's entry point and cannot be confused with the
# heal, revive or cleanse arms -- and the duplicate call still goes
# immediately after the first, so the defect is byte-for-byte the same one.
# RE-ANCHORED AGAIN AT 026-B: the Resonance evaluation sits between `hp_path:`
# and `jsr apply_hp`, because a reaction scales `act_dmg_lo/hi` and `apply_hp`
# is what reads it -- so the label and the call are no longer adjacent either.
# The anchor is now the CALL ALONE, which occurs exactly once in the file and
# is the thing the defect duplicates; `HostPythonDriverControlAnchors` checks
# the count on every gate run, which is how this was caught within a second of
# the hook being added.
ANCHOR = '        jsr apply_hp\n'
REPLACE = ('        jsr apply_hp\n'
           '        jsr apply_hp            ; DEFECT: applied twice\n')


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {path}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, REPLACE))
    # THE DRIVER GREPS FOR THIS EXACT PHRASE and treats its absence as a
    # failed patch; `HostPythonDriverControlAnchors` enforces it.
    print(f"negative control applied to {path}: apply the magnitude TWICE for one entry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
