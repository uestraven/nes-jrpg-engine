"""F16 -- EX11 properly: scene calls per LOGICAL ITERATION, not per frame.

`F12_execution.py` reported `far_call` invocations per FRAME -- 1 median, 2
maximum -- and the report recorded EX11 as PARTIAL because "per logical
iteration is not re-derived from the main loop's own structure". It can be:
the battle loop's iteration boundary is its `wait_frame` return, so bracketing
on that symbol counts calls per iteration directly rather than per PPU frame.

**A FRAME BOUNDARY IS NOT AN ITERATION BOUNDARY.** The two coincide only while
the loop keeps up; `wait_frame` is where the loop yields, and a frame boundary
can fall anywhere inside the work -- including inside a per-frame far call,
which is why a test that asserted the resource bank at every frame boundary
once read 4 and blamed `far_call`.
"""
import os, sys, pathlib, pathlib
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
wait = s.sym["wait_frame"]
farcall = s.sym["far_call"]
banksh = s.addr("mmc3_banks") + 6

s.enter_battle()
s.wait_for_a_turn()
a = s.u8('act_actor')
nes.ram[(s.addr('cb_eagi') + a) & 0x07FF] = 99
nes.ram[(s.addr('cb_eagi') + 4) & 0x07FF] = 1
s.chord(support.BUTTON_A)
s.chord(support.BUTTON_A)

per_iter = []
banks_called = {}
calls = 0
targets = {}
seq = []
pairs = {}
in_wait = None
iters = 0
n = 0
while n < 6_000_000 and iters < 240:
    pc = nes.cpu.pc
    if pc == wait and in_wait is None:
        in_wait = nes.cpu.sp
    elif pc == farcall:
        calls += 1
        # WHICH callee: `far_bank` and `far_addr` are set by the caller
        # immediately before the `jsr`, so they name the target at entry.
        tgt = (nes.ram[s.addr("far_bank") & 0x07FF],
               nes.ram[s.addr("far_addr") & 0x07FF]
               | (nes.ram[(s.addr("far_addr") + 1) & 0x07FF] << 8))
        targets[tgt] = targets.get(tgt, 0) + 1
        seq.append(tgt)
        banks_called[nes.ram[banksh & 0x07FF]] = \
            banks_called.get(nes.ram[banksh & 0x07FF], 0) + 1
    nes.step_instruction(); n += 1
    if in_wait is not None and nes.cpu.sp > in_wait:
        # wait_frame has returned: one logical iteration has elapsed
        per_iter.append(calls)
        if calls > 1:
            pairs[tuple(seq[-calls:])] = pairs.get(tuple(seq[-calls:]), 0) + 1
        calls = 0
        iters += 1
        in_wait = None

print("F16 -- EX11: SCENE CALLS PER LOGICAL ITERATION")
print("=" * 74)
print(f"  wait_frame             ${wait:04X}")
print(f"  far_call               ${farcall:04X}")
print(f"  instructions stepped   {n}")
print(f"  iterations observed    {iters}")
if not per_iter:
    print("  NO ITERATION BOUNDARY WAS OBSERVED -- this run establishes nothing")
    raise SystemExit(1)
hist = {}
for c in per_iter:
    hist[c] = hist.get(c, 0) + 1
print(f"  far_call per iteration min {min(per_iter)} / median "
      f"{sorted(per_iter)[len(per_iter)//2]} / max {max(per_iter)}")
print(f"  distribution           "
      + ", ".join(f"{k} call(s): {v} iteration(s)" for k, v in sorted(hist.items())))
print(f"  window-A bank at the call  "
      + ", ".join(f"bank {k}: {v}" for k, v in sorted(banks_called.items())))
print()
print("  far-call TARGETS (bank, address):")
for (bank, addr), cnt in sorted(targets.items(), key=lambda kv: -kv[1]):
    print(f"    bank {bank}, ${addr:04X}   {cnt} call(s)")
print()
print("  ITERATIONS WITH MORE THAN ONE CALL -- the pairs, in order:")
for seqk, cnt in sorted(pairs.items(), key=lambda kv: -kv[1]):
    print("    " + " then ".join(f"bank {b} ${a:04X}" for b, a in seqk)
          + f"   x{cnt}")
print()
# **EX11 IS NOW AN APPROVED EXCEPTION, SO THE VERDICT ASKS THE APPROVED
# QUESTION.** 023-D section 4 authorises up to TWO sequential scene-level far
# calls per logical iteration -- bank 4 presentation, then bank 5 scheduler and
# resolver servicing -- with nesting depth 1, no third call, no unauthorized
# mapper write and no missed deadline all still mandatory. Measuring against
# the pre-approval wording would report a compliant build as a violation,
# which is how a stale check turns correct behaviour into a failure.
APPROVED_MAX_CALLS = 2
ok = max(per_iter) <= APPROVED_MAX_CALLS
print(f"  far calls per iteration, limit {APPROVED_MAX_CALLS} (023-D section 4)")
print(f"  VERDICT: {'WITHIN THE APPROVED EX11 EXCEPTION' if ok else f'UP TO {max(per_iter)} CALLS -- ABOVE THE APPROVED TWO'}")
