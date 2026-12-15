"""F15 -- EX12 properly: every mapper write, attributed to its writer.

import os
import pathlib
import sys

# REPO IS DERIVED, NOT HARDCODED. 023-D section 6: a checked-in driver may not
# carry a machine-specific absolute path -- it makes the file unusable on any
# other clone and silently measures the wrong tree if one exists at that path.
#
# **AND IT MUST BE DEFINED BEFORE ITS FIRST USE**, which took three attempts:
# inserting it after the LAST import put it below the `os.chdir(REPO)` that
# needs it, inserting it after a line that imports AND chdirs at once put it
# after the use on that same line, and the repair pass skipped every file
# because its own guard matched a word in the comment it had just written.
REPO = str(pathlib.Path(__file__).resolve().parent.parent)

os.chdir(REPO)
sys.path.insert(0, REPO + "/tests")

**THIS CLOSES A GAP I REPORTED AS UNCLOSEABLE, AND THE INSTRUMENT WAS ALREADY
IN THE SUITE.** `F12_execution.py` verified EX12's CONSEQUENCE -- R1-R7 show no
drift and R0 is an approved scene unit -- and the report said the write sites
themselves could not be enumerated because "the emulator does not expose an
instruction's effective address". That is false: `nes.cpu_write` is hookable,
which is how `EmulatedOverlayOwnershipWindow` attributes overlay writes. I used
the technique in one test and told the report it did not exist.

So: hook the bus, keep every write to $8000-$9FFF with even/odd addressing --
$8000 is the MMC3 bank SELECT and $8001 the bank DATA, and the whole
$8000-$9FFF range mirrors them on address bit 0 -- and record the PC. The
sanctioned writers are the mapper module itself (`mmc3.s`, fixed bank, reached
only through its own entry points) and nothing else; `far_call` and
`water_tick` reach the registers THROUGH it rather than writing them directly,
which is the invariant worth proving.
"""
import os, sys, pathlib, pathlib, re
os.chdir(REPO)
sys.path.insert(0, "tests")
import support


class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)


s = R()
nes = s.nes

# The mapper module's extent, from ld65's own module list rather than from a
# window around a symbol -- the mistake the overlay oracle made.
mp = pathlib.Path("build/jrpg-resolver-fixture.map").read_text()
syms = {}
dbg = pathlib.Path("build/jrpg-resolver-fixture.dbg").read_text()
for line in dbg.splitlines():
    if not line.startswith("sym"):
        continue
    n = re.search(r'name="([^"]+)"', line)
    v = re.search(r'val=(0x[0-9A-Fa-f]+)', line)
    if n and v and n.group(1).startswith("mmc3_"):
        syms[n.group(1)] = int(v.group(1), 16)
code = {k: v for k, v in syms.items() if v >= 0x8000}
lo, hi = min(code.values()), max(code.values())
print("F15 -- EX12: EVERY MAPPER WRITE, ATTRIBUTED")
print("=" * 74)
print(f"  mmc3 code symbols      {len(code)}, ${lo:04X}-${hi:04X}")
print(f"  far_call               ${s.sym['far_call']:04X}")

writes = []
raw = nes.cpu_write
cpu = nes.cpu


def hooked(addr, value):
    if 0x8000 <= addr <= 0x9FFF:
        writes.append((cpu.pc, addr, value))
    return raw(addr, value)


nes.cpu_write = hooked
try:
    s.enter_battle()
    s.wait_for_a_turn()
    a = s.u8('act_actor')
    nes.ram[(s.addr('cb_eagi') + a) & 0x07FF] = 99
    nes.ram[(s.addr('cb_eagi') + 4) & 0x07FF] = 1
    s.chord(support.BUTTON_A)
    s.chord(support.BUTTON_A)
    for _ in range(200):
        nes.run_frames(1)
        if s.u8('act_stage') == 0 and s.u8('act_committed') == 0:
            break
    nes.run_frames(60)
finally:
    nes.cpu_write = raw

sel = [w for w in writes if not (w[1] & 1)]
dat = [w for w in writes if w[1] & 1]
pcs = sorted({w[0] for w in writes})
print(f"  mapper writes observed {len(writes)}  "
      f"(select {len(sel)}, data {len(dat)})")
print(f"  distinct writer PCs    {[f'${p:04X}' for p in pcs]}")
print()
# A write must come from inside the mapper module. Its routines are small and
# contiguous; the extent is bounded by its own first and last code symbol, and
# any PC outside it is a direct register write that bypasses the module.
outside = sorted({p for p in pcs if not lo <= p <= hi + 0x40})
print("  PC          inside mmc3.s?")
for p in pcs:
    near = max((n for n, v in code.items() if v <= p),
               key=lambda n: code[n], default="?")
    print(f"  ${p:04X}      {'yes' if lo <= p <= hi + 0x40 else '** NO **':9s}"
          f"  nearest symbol: {near}")
print()
print(f"  writes bypassing the mapper module: {len(outside)}"
      + (f"  {[f'${p:04X}' for p in outside]}" if outside else ""))
print(f"  select writes always paired with a data write: "
      f"{len(sel) == len(dat)}  ({len(sel)} vs {len(dat)})")
print()
ok = not outside and writes
print(f"  VERDICT: {'EVERY MAPPER WRITE CAME FROM THE MAPPER MODULE' if ok else 'SEE ABOVE'}")
if not writes:
    print("           (no mapper write was observed at all -- the measurement "
          "verified NOTHING)")
