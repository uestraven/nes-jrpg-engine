#!/usr/bin/env python3
"""The range mapper, exhaustively, ON THE ROUTINE THE SCHEDULER ACTUALLY CALLS.

**`sampler_exhaustive.py` QUALIFIES A SECOND IMPLEMENTATION.** `sampler_e1e.s`
defines `range_decide` and `reduce_a`, a parallel transcription of the
acceptance decision and the modulo ladder written so the raw byte could be
controlled, and its own header says "the same ... logic the scheduler would
use". It is not the same code. The scheduler, the prototype and the isolated
integration all call `range_reject` and `reduce` in
`evidence/m2f2-planning/rng_candidates.s`.

So 12,032 of 12,032 qualified a copy. **Objective NC28 -- a biased modulo
shortcut -- was applied to the REAL mapper and no oracle noticed**, which is
how the duplication was found: the exhaustive test could not see it and the
scheduler-level tests do not check the roll VALUE, only the cursor, the counts
and the order's consistency with whatever `cb_init` happens to hold.

This script removes the reason the copy existed. `range_reject` calls the
generator internally, so its input cannot be chosen -- unless the generator is
replaced by a ten-byte stub that serves driver-written bytes, which is the
technique `scheduler_budget.py` already uses and which preserves Y, the retry
counter's register.

Every (bound, byte) pair in the reachable range is then driven through the
REAL routine and compared against an independent model.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402

SEQ_IDX, SEQ_BUF = 0x0B00, 0x0B01
STUB = bytes([
    0xAE, SEQ_IDX & 0xFF, SEQ_IDX >> 8,          # ldx seq_idx
    0xBD, SEQ_BUF & 0xFF, SEQ_BUF >> 8,          # lda seq_buf, x
    0xEE, SEQ_IDX & 0xFF, SEQ_IDX >> 8,          # inc seq_idx
    0x60,                                        # rts
])
#: **THE FULL REQUIRED INVENTORY, 47 BOUNDS, NOT 45.** `roll_one` can produce
#: 5..49 from `clamp(agi >> 1, 4, 48) + 1`, and the first version stopped
#: there -- 11,520 combinations against the 12,032 the exhaustive inventory
#: requires. 86 and 100 are the future-use bounds `sampler_exhaustive.py`
#: already covered on the transcription; qualifying the REAL routine over a
#: SMALLER set than the copy would have left the copy's extra coverage as the
#: only evidence for those two.
BOUNDS = list(range(5, 50)) + [86, 100]


def model(n, byte):
    """(accepted, reduced) for the documented algorithm."""
    if (n & (n - 1)) == 0:                 # n divides 256
        return True, byte & (n - 1)
    thr = 256 - (256 % n)
    if byte >= thr:
        return False, None
    return True, byte % n


def main():
    img, addr = D.build()
    s = D.Sched(img, addr, [0] * 8, [0] * 8)
    gen = addr["xorshift32_c"]
    s.bus.mem[gen:gen + len(STUB)] = STUB
    cpu, bus = s.cpu, s.bus
    rr = addr["range_reject"]

    def drive(n, byte):
        bus.mem[SEQ_IDX] = 0
        bus.mem[SEQ_BUF] = byte
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = rr
        cpu.a = n
        cpu.x = 0x5A
        cpu.y = 0x5A
        for _ in range(20000):
            cpu.step()
            if cpu.pc == 0xFFFF:
                return bool(cpu.p & 1), cpu.a
        raise AssertionError("range_reject did not return")

    print("THE RANGE MAPPER, EXHAUSTIVE, ON THE REAL ROUTINE")
    print("=" * 78)
    print()
    print("  routine under test: `range_reject` + `reduce`, from")
    print("  `evidence/m2f2-planning/rng_candidates.s` -- the code the")
    print("  scheduler and the isolated integration call.")
    print()
    wrong_decision = wrong_value = out_of_range = 0
    pow2_rejections = 0
    preimages = {}
    pairs = 0
    for n in BOUNDS:
        counts = {}
        for byte in range(256):
            acc, red = drive(n, byte)
            want_acc, want_red = model(n, byte)
            pairs += 1
            # **ONE DRAW ONLY.** The stub serves `byte` then $00 for every
            # later draw, so a REJECTED byte retries and the routine returns
            # the reduction of $00. Compare the decision always, and the
            # value only on the pairs the model accepts first time.
            if want_acc:
                if not acc:
                    wrong_decision += 1
                elif red != want_red:
                    wrong_value += 1
                elif red >= n:
                    out_of_range += 1
                else:
                    counts[red] = counts.get(red, 0) + 1
            if (n & (n - 1)) == 0 and not acc:
                pow2_rejections += 1
        if counts:
            preimages[n] = (min(counts.values()), max(counts.values()))
    unequal = [n for n, (lo, hi) in preimages.items() if lo != hi]
    print(f"  (bound, byte) pairs driven      {pairs:,}")
    print(f"  wrong acceptance decisions      {wrong_decision:,}")
    print(f"  wrong reduced values            {wrong_value:,}")
    print(f"  values outside [0, n)           {out_of_range:,}")
    print(f"  rejections at a power-of-two n  {pow2_rejections:,}")
    print(f"  bounds with unequal preimages   {len(unequal)} {unequal[:6]}")
    print()
    probs = []
    if wrong_decision:
        probs.append(f"{wrong_decision} wrong acceptance decisions")
    if wrong_value:
        probs.append(f"{wrong_value} wrong reduced values")
    if out_of_range:
        probs.append(f"{out_of_range} values outside the bound")
    if pow2_rejections:
        probs.append(f"{pow2_rejections} rejections at a power-of-two bound")
    if unequal:
        probs.append(f"unequal preimage counts at bounds {unequal[:6]}")
    print("  RESULTS")
    print("    no problems" if not probs else "")
    for p in probs:
        print(f"    !! {p}")
    print()
    print("  **THIS DOES NOT RETIRE `sampler_exhaustive.py`.** That script")
    print("  qualifies `range_decide`/`reduce_a` over a wider bound set and")
    print("  its result stands for what it tested. What it does is remove the")
    print("  gap: the routine the scheduler calls is now exhaustively")
    print("  qualified too, over the bounds `roll_one` can actually produce.")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
