"""F08 -- far-call depth, frequency and scene calls per logical iteration,
measured on the FEASIBILITY artifact during a resolving battle.

tools/measure_farcall.py takes no --rom and measures the default build, so it
says nothing about this artifact."""
import sys, os, collections
REPO = "/local/home/paulcoh/workplace/jrpg-engine"
os.chdir(REPO); sys.path.insert(0, REPO + "/tests")
import support

class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)

s = R()
FC = s.addr("far_call")
cpu = s.nes.cpu
st = dict(depth=0, maxdepth=0, this_frame=0, maxframe=0, total=0,
          ret_sp=[], frames=0)
orig = cpu.step

def hooked(*a, **k):
    pc = cpu.pc
    if pc == FC:
        st["depth"] += 1
        st["total"] += 1
        st["this_frame"] += 1
        if st["depth"] > st["maxdepth"]:
            st["maxdepth"] = st["depth"]
        st["ret_sp"].append(cpu.sp)
    elif st["ret_sp"] and cpu.sp > st["ret_sp"][-1]:
        st["ret_sp"].pop()
        st["depth"] = max(0, st["depth"] - 1)
    return orig(*a, **k)

s.enter_battle(); s.wait_for_a_turn()
cpu.step = hooked
s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
for _ in range(40):
    st["this_frame"] = 0
    s.nes.run_frames(1); st["frames"] += 1
    st["maxframe"] = max(st["maxframe"], st["this_frame"])
    if s.u8('act_committed'): break
for _ in range(160):
    st["this_frame"] = 0
    s.nes.run_frames(1); st["frames"] += 1
    st["maxframe"] = max(st["maxframe"], st["this_frame"])
    if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
cpu.step = orig

print("F08 -- FAR CALL AND SCENE CALLS, ON THE FEASIBILITY ARTIFACT")
print("=" * 70)
print(f"  far_call entry point           ${FC:04X}")
print(f"  video frames measured          {st['frames']}")
print(f"  far calls completed            {st['total']}")
print(f"  MAXIMUM NESTING DEPTH          {st['maxdepth']}")
print(f"  MAXIMUM FAR CALLS PER FRAME    {st['maxframe']}")
print()
print("  THE CONTRACT: depth must be 1 -- no nested far call has ever")
print("  executed in production and nesting is explicitly unqualified -- and")
print("  the per-frame bound is 2, the inherited figure: bt_update then,")
print("  conditionally, cb_entry. The resolver is a SERVICE of the existing")
print("  bank-5 call, not a third call, so one scene call per logical")
print("  iteration is preserved by construction.")
print()
d, pf = st["maxdepth"], st["maxframe"]
print(f"  depth {d}: {'OK' if d <= 1 else '*** NESTING OBSERVED'}")
print(f"  per frame {pf}: {'OK' if pf <= 2 else '*** ABOVE THE BOUND OF 2'}")
print()
print("  SAMPLED, NOT A PROVEN BOUND: this is one battle resolving one")
print("  ordinary attack. A path it does not reach is not represented.")
