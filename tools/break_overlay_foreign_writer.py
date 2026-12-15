#!/usr/bin/env python3
"""NEGATIVE CONTROL -- a FIXED-BANK non-owner writes the overlay during a battle.

    python3 -I tools/break_overlay_foreign_writer.py [module]

INTENDED INVARIANT: during a battle the overlay is written only by the fixture
probe (fixed bank) or by code executing from the battle bank in window A.

**THIS IS THE BLIND SPOT THE CORRECTED ORACLE EXISTS TO CLOSE.** The original
check required every writing PC to lie within 512 bytes below `ovp_tick`
($F025), i.e. $EE25 upwards -- and `battle_entry.s` lives in exactly that
range: `battle_init_state` is at $EFB2. So a fixed-bank routine that is not the
probe could write the overlay freely and the old check would pass it. The
mutation does precisely that, from inside the battle loop so it runs every
frame of a battle, and the corrected oracle must fail.

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated overlay-fixture
configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/battle_entry.s'
ANCHOR = """        .ifdef ::OVERLAY_PROBE
        .import ovp_tick
        jsr ovp_tick
        .endif"""
REPLACE = """        .ifdef ::OVERLAY_PROBE
        .import ovp_tick
        ; DEFECT: a FIXED-BANK routine that is not the probe writes the
        ; overlay during a battle. `act_stage` is an `=` alias inside the
        ; 288 bytes, so this is a genuine foreign write, not a near miss.
        lda #0
        sta act_stage
        jsr ovp_tick
        .endif"""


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
    # failed patch, which `HostPythonDriverControlAnchors` caught within a
    # second of this control being registered.
    print(f"negative control applied to {path}: a fixed-bank non-owner "
          f"writes the overlay during a battle")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
