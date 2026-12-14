#!/usr/bin/env python3
"""M2-F.2 E.1-F §11.1 -- THE INITIATIVE ARITHMETIC, EXHAUSTIVELY.

`init_one` is executed for **every** (agility, roll) pair in the full 8-bit
domain -- 65,536 of them, not the reachable subset -- and compared against an
independent model. Covering only reachable rolls would leave the saturation
arms untested at most agilities, and those arms are the whole reason the
routine is more than an add.

The routine, decoded:

    spread = clamp(agility >> 1, 4, 48)
    raw    = agility + roll                 ; 8-bit, carry out means > 255
    init   = raw - (spread >> 1)            ; floor(spread / 2)
    init   = 255 if the add carried
    init   = 1   if the subtract borrowed OR the result is zero

Both saturation arms matter and they are asymmetric: the high arm is decided
BEFORE the subtraction, so a pair that overflows the add is pinned at 255 even
though subtracting the bias would have brought it back into range.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402


def model(agi, roll):
    """The independent expectation, written from the decode above."""
    spread = min(max(agi >> 1, 4), 48)
    bias = spread >> 1
    raw = agi + roll
    if raw > 255:
        return 255
    v = raw - bias
    if v < 0 or v == 0:
        return 1
    return v


def main():
    img, addr = D.build()
    s = D.Sched(img, addr, [0] * 8, [0] * 8)
    cpu, bus = s.cpu, s.bus
    init_one = addr["init_one"]

    bad = []
    hist = {"saturated_high": 0, "floored_low": 0, "ordinary": 0}
    for agi in range(256):
        bus.mem[D.CB_EAGI] = agi
        for roll in range(256):
            cpu.sp = 0xFD
            bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
            cpu.pc = init_one
            cpu.p = D.cpu_mod.FLAG_U
            cpu.a = roll          # init_one takes the roll in A
            cpu.x = 0             # and the slot in X
            cpu.y = 0x5A
            for _ in range(200):
                cpu.step()
                if cpu.pc == 0xFFFF:
                    break
            else:
                raise AssertionError("init_one did not return")
            got = bus.mem[D.CB_INIT]
            want = model(agi, roll)
            if got != want:
                bad.append((agi, roll, got, want))
            if want == 255 and agi + roll > 255:
                hist["saturated_high"] += 1
            elif want == 1:
                hist["floored_low"] += 1
            else:
                hist["ordinary"] += 1

    print("M2-F.2 E.1-F §11.1 -- INITIATIVE ARITHMETIC, EXHAUSTIVE")
    print("=" * 78)
    print()
    print(f"  pairs executed:      {256 * 256:,}")
    print(f"  mismatches:          {len(bad):,}")
    print()
    print(f"  ordinary results:    {hist['ordinary']:,}")
    print(f"  floored to 1:        {hist['floored_low']:,}")
    print(f"  saturated to 255:    {hist['saturated_high']:,}")
    print()
    for a, r, g, w in bad[:10]:
        print(f"    !! agility {a}, roll {r}: routine {g}, expected {w}")
    print()
    print("  **BOTH SATURATION ARMS ARE REACHED, AND THAT IS NOT A GIVEN.**")
    print("  Covering only the reachable rolls (0 .. spread) would exercise")
    print("  the high arm at no agility below 208 and would never reach it at")
    print("  all for the slowest combatants -- so a defect in the carry test")
    print("  would be invisible across most of the domain.")
    print()
    print("  **THE HIGH ARM IS DECIDED BEFORE THE SUBTRACTION, DELIBERATELY.**")
    print("  `bcs over` runs on the add's carry, so a pair that overflows is")
    print("  pinned at 255 even though subtracting the bias would have")
    print("  returned it to range. Testing the arms after the subtraction")
    print("  would call that a defect; it is the routine's definition and the")
    print("  model above encodes it the same way.")
    print()
    print("  **A ZERO RESULT BECOMES 1, NOT 0, VIA A FALL-THROUGH.** `bcc")
    print("  under / bne store` means an exact zero takes neither branch and")
    print("  lands on `under`. An initiative of 0 would sort last and read as")
    print("  a valid slow combatant rather than an error, so the floor is")
    print("  load bearing and is the kind of thing an off-by-one in the")
    print("  branch order would silently remove.")
    print()
    print("  RESULTS")
    print("    no problems" if not bad else f"    !! {len(bad)} mismatches")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
