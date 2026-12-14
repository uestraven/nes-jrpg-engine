#!/usr/bin/env python3
"""M2-F.2 E.1-D / F05 -- THE SEED PROCEDURE AND ITS NON-ZERO FALLBACK.

§7.1 records the revised inputs and states that the deterministic non-zero
fallback and the build-time override "stand as specified; neither has been
exercised yet". This exercises the fallback.

What is qualified here is the MIXING and the FALLBACK. The availability of the
production inputs is a separate, recorded question: `frame_count` is 16-bit
and unexported, and `pad1_hold` does not exist.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402

SEED_LO, SEED_HI = 0xA17B, 0x2C9E
FALLBACK = [SEED_LO & 0xFF, SEED_LO >> 8, SEED_HI & 0xFF, SEED_HI >> 8]


def model(fc_lo, fc_hi, mp, px, py):
    return [fc_lo ^ px, fc_hi ^ py, mp ^ fc_lo, fc_hi ^ mp ^ px]


class Seeder(D.Sched):
    def seed(self, fc_lo, fc_hi, mp, px, py):
        base = D.CB_FLAGS + 0x60          # cmb_a
        for off, v in enumerate((fc_lo, fc_hi, mp, px, py), start=9):
            self.bus.mem[base + off] = v
        for i in range(4):
            self.bus.mem[D.STATE + i] = 0xEE      # poison
        cpu, bus = self.cpu, self.bus
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = self.addr["cb_seed"]
        cpu.p = D.cpu_mod.FLAG_U
        for _ in range(500):
            cpu.step()
            if cpu.pc == 0xFFFF:
                break
        else:
            raise AssertionError("cb_seed did not return")
        return [self.bus.mem[D.STATE + i] for i in range(4)]


def main():
    img, addr = D.build()
    problems = []
    print("M2-F.2 -- SEED PROCEDURE AND NON-ZERO FALLBACK (F05)")
    print("=" * 78)
    print()

    # ---- 1. the mixing ----
    print("  1. THE MIXING, against an independent model")
    wrong = 0
    checked = 0
    step = 17
    for fc_lo in range(0, 256, step):
        for fc_hi in range(0, 256, step):
            for mp in range(0, 6):
                for px in range(0, 256, 61):
                    for py in range(0, 256, 61):
                        s = Seeder(img, addr, [0] * 8, [0] * 8)
                        got = s.seed(fc_lo, fc_hi, mp, px, py)
                        want = model(fc_lo, fc_hi, mp, px, py)
                        if want == [0, 0, 0, 0]:
                            want = FALLBACK
                        checked += 1
                        if got != want:
                            wrong += 1
                            if wrong == 1:
                                problems.append(
                                    f"mixing: ({fc_lo},{fc_hi},{mp},{px},{py})"
                                    f" -> {got}, expected {want}")
    print(f"     {checked:,} input combinations executed, {wrong} wrong")
    print()

    # ---- 2. the zero-state preimage ----
    print("  2. HOW MANY INPUTS ASSEMBLE TO A ZERO STATE")
    print()
    zeros = [(a, b, c, d, e)
             for a in range(256) for b in (0,) for c in range(256)
             for d in range(256) for e in (0,)
             if model(a, b, c, d, e) == [0, 0, 0, 0]]
    print(f"     solving the four equations gives: fc_hi = 0, py = 0,")
    print(f"     px = fc_lo and demo_map = fc_lo -- so there are exactly")
    print(f"     {len(zeros)} zero-producing combinations, ONE FOR EVERY VALUE")
    print(f"     OF `frame_count` low byte, and {len(zeros) - 1} of them have")
    print(f"     NON-ZERO INPUTS.")
    print()
    print("     **SO A FALLBACK CONDITIONED ON THE INPUTS WOULD MISS 255 OF")
    print(f"     THE {len(zeros)}.** The implementation tests the ASSEMBLED")
    print("     STATE with `ora` across all four bytes, which catches every")
    print("     cancellation regardless of how it arose. This is the whole")
    print("     justification for the design and it is arithmetic, not taste.")
    print()
    print("     Reachability is a separate matter. The joint condition is")
    print("     `frame_count` high byte = 0, `frame_count` low byte =")
    print("     `demo_map`, player metatile x = `demo_map`, player metatile")
    print("     y = 0 -- so the player must stand on row 0 at column 0..5 AND")
    print("     the 16-bit frame counter must be under 256 with its low byte")
    print("     equal to the map id. `frame_count` is free-running, so the")
    print("     counter condition holds on 1 frame in 65,536; the position")
    print("     condition depends on the map and is not quantified here.")
    print("     **RARE IS NOT THE SAME AS IMPOSSIBLE, AND A FIXED POINT IS")
    print("     PERMANENT ONCE ENTERED** -- every battle for the rest of the")
    print("     session would deal the same order.")
    print()

    # ---- 3. the fallback itself ----
    print("  3. THE FALLBACK, EXERCISED")
    for name, args in (("all inputs zero", (0, 0, 0, 0, 0)),
                       ("non-zero inputs cancelling to zero", (5, 0, 5, 5, 0)),
                       ("another cancellation", (200, 0, 200, 200, 0))):
        s = Seeder(img, addr, [0] * 8, [0] * 8)
        got = s.seed(*args)
        ok = got == FALLBACK
        print(f"     {name:36s} -> "
              f"{' '.join(f'${v:02X}' for v in got)}  "
              f"{'ok' if ok else 'WRONG'}")
        if not ok:
            problems.append(f"fallback not installed for {name}: {got}")
    print(f"     the installed literals are M2-F.1's accepted seed "
          f"${SEED_HI:04X}${SEED_LO:04X}")
    print()

    # ---- 4. the fallback state actually runs ----
    print("  4. THE FALLBACK STATE IS A WORKING STATE, not merely non-zero")
    s = Seeder(img, addr, [0] * 8, [0] * 8)
    s.seed(0, 0, 0, 0, 0)
    seen = set()
    cpu, bus = s.cpu, s.bus
    for _ in range(400):
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = addr["xorshift32_c"]
        cpu.p = D.cpu_mod.FLAG_U
        for _ in range(2000):
            cpu.step()
            if cpu.pc == 0xFFFF:
                break
        seen.add(tuple(bus.mem[D.STATE + i] for i in range(4)))
    stuck = len(seen) == 1
    print(f"     400 steps from the fallback state visited "
          f"{len(seen)} distinct states")
    print(f"     not a fixed point:                       {not stuck}")
    if stuck:
        problems.append("the fallback state is itself a fixed point")
    print()
    print("     A non-zero check alone would accept any value; this confirms")
    print("     the specific literal installed is one the generator advances")
    print("     from. E.1-D proved the full period for this seed, so 400")
    print("     distinct states is a consistency check, not the period proof.")
    print()

    print("  RESULTS")
    if problems:
        for p_ in problems:
            print(f"    !! {p_}")
    else:
        print("    no problems")
    print()
    print("    **WHAT IS STILL NOT QUALIFIED: THE INPUTS.** §7.1 stands --")
    print("    `frame_count` is 16-bit and not exported, `pad1_hold` does not")
    print("    exist, and `cb_round` is 0 at entry. The stand-ins here")
    print("    establish the mixing and the fallback only. The build-time")
    print("    `.ifdef` qualification override is NOT exercised: it needs an")
    print("    isolated build, which is resumption item 8.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
