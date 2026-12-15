"""F15 -- EX12 properly: every mapper write, attributed to its writer.

**THIS CLOSED A GAP I HAD REPORTED AS UNCLOSEABLE, AND THE INSTRUMENT WAS
ALREADY IN THE SUITE.** `resolver_f12_execution.py` verified EX12's
CONSEQUENCE -- R1-R7 show no drift and R0 is an approved scene unit -- and the
feasibility report said the write sites themselves could not be enumerated
because "the emulator does not expose an instruction's effective address".
That is false: `nes.cpu_write` is hookable, which is exactly how
`EmulatedOverlayOwnershipWindow` attributes overlay writes. The technique was
in use in one test while the report said it did not exist.

So: hook the bus, keep every write to $8000-$9FFF -- $8000 is the MMC3 bank
SELECT and $8001 the bank DATA, and the range mirrors them on address bit 0 --
and record the PC. The sanctioned writer is the mapper module itself
(`mmc3.s`, fixed bank); `far_call` and `water_tick` reach the registers THROUGH
it rather than writing them directly, which is the invariant worth proving.

**AND THIS FILE WAS REWRITTEN BY HAND AFTER THREE AUTOMATED PASSES MANGLED
IT.** A path-rewrite pass spliced its prologue into the middle of this
docstring, so `REPO` was assigned inside a string literal: the module parsed,
the static check that looked for the assignment found it, and only running the
tool revealed a NameError. A repair pass then inserted the block mid-class and
broke the indentation. Editing code with regular expressions is how all three
happened.
"""
import os
import pathlib
import re
import sys

# REPO IS DERIVED, NOT HARDCODED (023-D section 6): a checked-in driver may not
# carry a machine-specific absolute path.
REPO = str(pathlib.Path(__file__).resolve().parent.parent)

os.chdir(REPO)
sys.path.insert(0, REPO + "/tests")

import support                                              # noqa: E402

# THE PRODUCTION CANDIDATE, not the fixture: 023-D adopted the resolver into
# the ordinary build, so the mapper discipline to qualify is the shipped one.
ARTIFACT = "jrpg-engine-demo"


class R(support.BattleSession):
    pass


s = R()
nes = s.nes

# The mapper module's extent, from its own symbols rather than a window around
# one of them -- the mistake the overlay ownership oracle made.
dbg = pathlib.Path(f"build/{ARTIFACT}.dbg").read_text()
syms = {}
for line in dbg.splitlines():
    if not line.startswith("sym"):
        continue
    n = re.search(r'name="([^"]+)"', line)
    v = re.search(r"val=(0x[0-9A-Fa-f]+)", line)
    if n and v and n.group(1).startswith("mmc3_"):
        syms[n.group(1)] = int(v.group(1), 16)
code = {k: v for k, v in syms.items() if v >= 0x8000}
lo, hi = min(code.values()), max(code.values())

print("F15 -- EX12: EVERY MAPPER WRITE, ATTRIBUTED")
print("=" * 74)
print(f"  artifact               {ARTIFACT}")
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
    a = s.u8("act_actor")
    nes.ram[(s.addr("cb_eatk") + a) & 0x07FF] = 28
    nes.ram[(s.addr("cb_eagi") + a) & 0x07FF] = 99
    nes.ram[(s.addr("cb_eagi") + 4) & 0x07FF] = 1
    s.chord(support.BUTTON_A)
    s.chord(support.BUTTON_A)
    for _ in range(200):
        nes.run_frames(1)
        if s.u8("act_stage") == 0 and s.u8("act_committed") == 0:
            break
    nes.run_frames(60)
finally:
    nes.cpu_write = raw

sel = [w for w in writes if not (w[1] & 1)]
dat = [w for w in writes if w[1] & 1]
pcs = sorted({w[0] for w in writes})
print(f"  mapper writes observed {len(writes)}  "
      f"(select {len(sel)}, data {len(dat)})")
print()
print("  PC          inside mmc3.s?   nearest symbol")
outside = []
for p in pcs:
    inside = lo <= p <= hi + 0x40
    if not inside:
        outside.append(p)
    near = max((n for n, v in code.items() if v <= p),
               key=lambda n: code[n], default="?")
    print(f"  ${p:04X}      {'yes' if inside else '** NO **':14}  {near}")
print()
print(f"  writes bypassing the mapper module  {len(outside)}"
      + (f"  {[f'${p:04X}' for p in outside]}" if outside else ""))
print(f"  select writes paired with data      {len(sel) == len(dat)}  "
      f"({len(sel)} vs {len(dat)})")
print()
ok = not outside and writes
print(f"  VERDICT: "
      f"{'EVERY MAPPER WRITE CAME FROM THE MAPPER MODULE' if ok else 'SEE ABOVE'}")
if not writes:
    print("           (no mapper write was observed at all -- the measurement "
          "verified NOTHING)")
