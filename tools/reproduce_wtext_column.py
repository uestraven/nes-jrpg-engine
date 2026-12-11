#!/usr/bin/env python3
"""Reproduce assignment 018-A §1: an invalid starting column aliases.

THE DEFECT. `wtext_cursor` folds the column into the nametable address --
`tmp0/tmp1 = $2000 + row * 32 + column` -- and `wtext_check` then recovers the
column from it with `and #31`. That recovery is only correct while the column
is already in range. A column of 32 makes the address `row * 32 + 32`, which
IS column 0 of row + 1, and `and #31` reads it back as 0: a legal-looking
column on a row the validator never re-derives.

  * column 32, row 29 -> $2000 + 29*32 + 32 = $23C0, THE ATTRIBUTE TABLE.
    Up to WTEXT_MAX bytes of glyph indices land on the palette bytes for the
    top of the screen. Measured: 8 attribute bytes changed by one
    `wtext_clear`, 15 by a 16-character `wtext_write`.
  * column 255, row 29 -> $249F, past `$23BF` entirely.

Neither is refused and neither is counted, because `cnt0` holds a row of 29
and the recovered column is in range.

NAMETABLE 1 IS NOT USABLE AS AN ORACLE HERE, and the first version of this
tool used it and produced four false positives plus a false control failure.
Measured on the fixture: writing `$2000` makes `$2400` read back the same
byte, so under this map's mirroring the second nametable IS the first one and
7-15 of its bytes change on every frame whatever the renderer does. The sound,
mirroring-independent oracle is the ADDRESS: `wtext` is documented to write
`$2000-$23BF` and nothing else. The attribute-table bytes are checked too,
because that is the consequence that matters and it discriminates -- they
change on the broken build and must not on the fixed one.

WHAT THIS TOOL DOES. It calls `wtext_cursor` and then an emitter through the
same sentinel-return mechanism `tests/test_emulated_text.py` uses, and reports
the address the renderer computed, whether the request was refused, and whether
attribute or foreign-nametable bytes changed. Exit 1 means the defect is
present. **It is expected to exit 1 on b8e8ece and 0 once §1 is corrected**,
so it serves as the before/after evidence and then as a permanent check.

INSTRUMENTED EXECUTION. The probe never makes an illegal request, so there is
no authentic path to this state; the PC is forced. That is the same labelled
mechanism the emulated limit tests use.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tests"))

import support  # noqa: E402

NT_BASE = 0x2000
ATTR_BASE = 0x23C0
NT1_BASE = 0x2400
SENTINEL_SP_GUARD = 8000


class Driver:
    def __init__(self):
        support.require_text_build()
        self.s = support.TextSession()
        self.s.nes.run_frames(60)

    def _call(self, routine):
        s = self.s
        sentinel = s.addr("wtext_cursor")
        ret = (sentinel - 1) & 0xFFFF
        sp = s.nes.cpu.sp
        s.nes.cpu_write(0x0100 + sp, ret >> 8)
        s.nes.cpu_write(0x0100 + ((sp - 1) & 0xFF), ret & 0xFF)
        s.nes.cpu.sp = (sp - 2) & 0xFF
        s.nes.cpu.pc = s.addr(routine)
        for _ in range(SENTINEL_SP_GUARD):
            s.nes.step_instruction()
            if s.nes.cpu.pc == sentinel:
                break
        else:
            raise SystemExit(f"{routine} never returned to the sentinel")
        if s.nes.cpu.sp != sp:
            raise SystemExit(f"{routine} left the stack unbalanced")

    def cursor_address(self, col, row):
        """-> (address, accepted) for (col, row).

        `accepted` IS READ FROM cnt0, NOT INFERRED FROM THE ADDRESS. A
        rejected cursor deliberately leaves tmp0/tmp1 alone -- so that a bad
        call cannot corrupt a later good one -- which means the address bytes
        still hold the PREVIOUS cursor and reading them alone would report a
        refusal as a perfectly legal `$23BF`. The first version of this tool
        printed exactly that. The sentinel is a row of $FF in cnt0, and that
        is the thing to look at.
        """
        s = self.s
        s.nes.cpu.a, s.nes.cpu.x = col, row
        self._call("wtext_cursor")
        lo = s.nes.cpu_read(s.addr("tmp1"))
        hi = s.nes.cpu_read(s.addr("tmp0"))
        accepted = s.nes.cpu_read(s.addr("cnt0")) < 30
        return (hi << 8) | lo, accepted

    def attempt(self, routine, col, row, length=None, ptr=None):
        """Set the cursor and call an emitter. -> a dict of observations."""
        s = self.s
        bad0, ref0 = s.u8("wtext_bad"), s.u8("wtext_refused")
        qlen0 = s.u8("ppubuf_len")
        attr0 = [s.nes.ppu.vram_read(ATTR_BASE + i) for i in range(64)]

        addr, accepted = self.cursor_address(col, row)
        if ptr is not None:
            s.nes.cpu_write(s.addr("ptr"), ptr & 0xFF)
            s.nes.cpu_write(s.addr("ptr") + 1, ptr >> 8)
        if length is not None:
            s.nes.cpu.y = length
        self._call(routine)
        carry = bool(s.nes.cpu.p & 0x01)

        # Let the NMI drain whatever was queued, so a queued write to a
        # forbidden address is observed in PPU memory and not just in the queue.
        s.nes.run_frames(3)
        attr1 = [s.nes.ppu.vram_read(ATTR_BASE + i) for i in range(64)]
        return {
            "addr": addr,
            "cursor_accepted": accepted,
            "in_region": accepted and NT_BASE <= addr <= ATTR_BASE - 1,
            "carry": carry,
            "d_bad": s.u8("wtext_bad") - bad0,
            "d_refused": s.u8("wtext_refused") - ref0,
            "d_queue": s.u8("ppubuf_len") - qlen0,
            "attr_changed": sum(1 for a, b in zip(attr0, attr1) if a != b),
        }


def main():
    failures = []
    print("ASSIGNMENT 018-A §1 -- invalid starting column\n")

    # The address arithmetic, with no emitter involved: this is the aliasing
    # itself, independent of whether anything refuses it.
    d = Driver()
    print("  what wtext_cursor does with (column, row)")
    for col, row, note in ((0, 0, "the origin"),
                           (31, 29, "the last legal cell"),
                           (32, 29, "column 32 -- aliases column 0 of row+1"),
                           (255, 29, "column 255")):
        addr, accepted = d.cursor_address(col, row)
        if not accepted:
            print(f"    col {col:>3} row {row:>2}  -> REJECTED at the cursor "
                  f"(sentinel)       {note}")
            continue
        where = ("tiles" if NT_BASE <= addr < ATTR_BASE else
                 "ATTRIBUTES" if ATTR_BASE <= addr < NT1_BASE else
                 "PAST $23BF")
        print(f"    col {col:>3} row {row:>2}  -> accepted, ${addr:04X}  "
              f"{where:<12}  {note}")

    print("\n  what an emitter does with it  (a refusal must be C=1, "
          "wtext_bad +1, queue unchanged)")
    ptr = d.s.addr("str_alpha")
    cases = [
        ("wtext_clear", 32, 29, 8, None, "column 32 at row 29"),
        # LENGTH 1, DELIBERATELY. With length 8 the wrap check refuses this
        # one incidentally -- $9F & 31 is 31, and 31 + 8 passes 32 -- so it
        # would look correct for a reason that has nothing to do with the
        # column. At length 1 nothing else catches it.
        ("wtext_clear", 255, 29, 1, None, "column 255 at row 29, length 1"),
        ("wtext_write", 32, 29, None, ptr, "a 16-char write at column 32"),
        ("wtext_clear", 32, 0, 8, None, "column 32 at row 0"),
    ]
    for routine, col, row, length, p, note in cases:
        d2 = Driver()            # a fresh session, so the cases cannot interact
        r = d2.attempt(routine, col, row, length=length, ptr=p)
        ok = (r["carry"] and r["d_bad"] == 1 and r["d_refused"] == 0
              and r["d_queue"] == 0 and r["attr_changed"] == 0)
        where = (f"${r['addr']:04X}" if r["cursor_accepted"]
                 else "cursor rejected")
        print(f"    {note:<38} {where:<16} C={int(r['carry'])}  "
              f"bad+{r['d_bad']}  queue+{r['d_queue']:<3} "
              f"attr {r['attr_changed']} changed  "
              f"{'OK' if ok else 'DEFECT'}")
        if not ok:
            failures.append((note, r))

    print("\n  the control: a request that MUST still be accepted")
    d3 = Driver()
    r = d3.attempt("wtext_clear", 31, 29, length=1)
    ctrl_ok = (not r["carry"] and r["d_bad"] == 0 and r["in_region"]
               and r["attr_changed"] == 0)
    print(f"    one tile at column 31 row 29           ${r['addr']:04X}  "
          f"C={int(r['carry'])}  bad+{r['d_bad']}  "
          f"{'OK' if ctrl_ok else 'BROKEN -- the fix is too strict'}")
    if not ctrl_ok:
        failures.append(("the legal edge control", r))

    print()
    if failures:
        print(f"VERDICT: DEFECT PRESENT -- {len(failures)} case(s). An invalid "
              f"column is accepted and writes outside the tile region.")
        return 1
    print("VERDICT: every invalid column is refused and counted, the queue is "
          "untouched, no attribute byte changed, and the legal edge at column "
          "31 row 29 is still accepted.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
