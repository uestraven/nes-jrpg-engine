#!/usr/bin/env python3
"""M2-F.2 planning: output-byte distribution quality of the leading candidate.

§6.2 requires distribution quality and output-byte selection to be
established. A xorshift's low byte is not automatically as good as its high
byte, and which byte the 6502 routine returns is free to choose -- so the
choice has to be made on evidence.
"""
MASK = 0xFFFFFFFF


def step(x, a=8, b=9, c=23):
    x ^= (x << a) & MASK
    x ^= x >> b
    x ^= (x << c) & MASK
    return x & MASK


def chi2_uniform(counts):
    n = sum(counts)
    e = n / len(counts)
    return sum((c - e) ** 2 / e for c in counts)


def main():
    print("M2-F.2 PLANNING -- OUTPUT BYTE QUALITY, xorshift32 (8,9,23)")
    print("=" * 74)
    print()
    N = 1 << 20
    print(f"{N:,} consecutive outputs from the M2-F.1 seed $2C9EA17B.")
    print()
    # 255 degrees of freedom: the 99.9% critical value is about 330.5, and
    # the 0.1% lower tail about 186.0 -- a value OUTSIDE that band is the
    # signal, in either direction.
    print("  byte-position chi-square over 256 bins, 255 d.o.f.")
    print("  (99.9%% band is roughly 186.0 .. 330.5; both tails matter --")
    print("   a suspiciously LOW value is as much a finding as a high one)")
    print()
    x = 0x2C9EA17B
    buckets = [[0] * 256 for _ in range(4)]
    seq = []
    for _ in range(N):
        x = step(x)
        for k in range(4):
            buckets[k][(x >> (8 * k)) & 0xFF] += 1
        seq.append(x & 0xFF)
    print("  %-14s %14s %12s" % ("byte", "chi-square", "verdict"))
    for k in range(4):
        c = chi2_uniform(buckets[k])
        ok = 186.0 <= c <= 330.5
        print("  %-14s %14.1f %12s"
              % (f"bits {8*k}-{8*k+7}", c, "uniform" if ok else "OUTSIDE"))
    print()

    # ---- serial correlation of the chosen byte ----
    print("  SERIAL CORRELATION of the low byte, lag 1..4")
    m = sum(seq) / len(seq)
    var = sum((v - m) ** 2 for v in seq) / len(seq)
    for lag in range(1, 5):
        cov = sum((seq[i] - m) * (seq[i + lag] - m)
                  for i in range(len(seq) - lag)) / (len(seq) - lag)
        print(f"    lag {lag}: r = {cov / var:+.5f}")
    print()
    print("  A 32-BIT XORSHIFT IS NOT A CRYPTOGRAPHIC GENERATOR AND THIS DOES")
    print("  NOT CLAIM IT IS. What these figures establish is that the output")
    print("  byte is uniform and has no gross serial structure at the scale a")
    print("  battle uses -- at most a few hundred draws per encounter. They")
    print("  are not a substitute for the published spectral analysis, and no")
    print("  claim beyond uniformity at this scale is made.")
    print()

    # ---- the whole-round initiative order, end to end ----
    print("  END-TO-END: eight combatants at identical agility, 100,000")
    print("  rounds, counting how often each SLOT acts first.")
    print()
    for agi in (100, 255):
        s = max(4, min(48, agi // 2))
        n = s + 1
        thr = (256 // n) * n
        x = 0x2C9EA17B
        first = [0] * 8
        slot_decided = 0
        for _ in range(100000):
            init, tie = [], []
            for _slot in range(8):
                while True:
                    x = step(x)
                    v = x & 0xFF
                    if v < thr:
                        break
                roll = v % n
                init.append(max(1, min(255, agi + roll - s // 2)))
                x = step(x)
                tie.append(x & 0xFF)
            order = sorted(range(8), key=lambda i: (-init[i], -tie[i], i))
            first[order[0]] += 1
            top = order[0]
            if any(init[j] == init[top] and tie[j] == tie[top] and j != top
                   for j in range(8)):
                slot_decided += 1
        lo, hi = min(first), max(first)
        print(f"    agi {agi}: first-actor counts {first}")
        print(f"             spread {hi - lo} of 12,500 expected "
              f"({100.0 * (hi - lo) / 12500:.2f}% of the mean), "
              f"slot decided the LEAD in {slot_decided / 1000:.2f}% of rounds")
    print()
    print("  THE LEAD-POSITION FIGURE IS NOT THE SAME AS 'SOME PAIR WAS")
    print("  DECIDED BY SLOT', which initiative_math.txt §4 computes exactly.")
    print("  This one counts only collisions at the TOP of the order, which is")
    print("  the case a player could actually notice.")


if __name__ == "__main__":
    main()
