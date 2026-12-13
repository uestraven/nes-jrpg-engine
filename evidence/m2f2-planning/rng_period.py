#!/usr/bin/env python3
"""M2-F.2 planning: VERIFY each candidate's period instead of citing it.

§6.2 requires "verified period or published mathematical basis". A xorshift
step is a LINEAR map over GF(2), so its period is the multiplicative order of
its 32x32 transition matrix -- which can be checked exactly, in under a
second, without iterating four billion states.

2^32 - 1 = 3 * 5 * 17 * 257 * 65537, all prime. A matrix has order exactly
2^32 - 1 iff M^(2^32-1) = I and M^((2^32-1)/p) != I for every prime factor p.
"""
N = 32
MASK = 0xFFFFFFFF
FACTORS = (3, 5, 17, 257, 65537)
ORDER = MASK          # 2^32 - 1


def mat_of(step):
    """-> the 32x32 GF(2) matrix of a linear step, as a list of row ints.

    Column j is the image of the unit vector e_j, which is exactly what the
    step produces from the state 1 << j.
    """
    cols = [step(1 << j) for j in range(N)]
    return [sum(((cols[j] >> i) & 1) << j for j in range(N)) for i in range(N)]


def mul(a, b):
    """GF(2) matrix product. Row i of a*b is the XOR of b's rows selected by
    the set bits of a's row i."""
    out = []
    for r in a:
        acc = 0
        while r:
            low = r & -r
            acc ^= b[low.bit_length() - 1]
            r ^= low
        out.append(acc)
    return out


def mpow(m, e):
    r = [1 << i for i in range(N)]
    while e:
        if e & 1:
            r = mul(r, m)
        m = mul(m, m)
        e >>= 1
    return r


IDENT = [1 << i for i in range(N)]


def xorshift(a, b, c):
    def step(x):
        x ^= (x << a) & MASK
        x ^= x >> b
        x ^= (x << c) & MASK
        return x & MASK
    return step


def lfsr(taps):
    def step(x):
        carry = x & 1
        x >>= 1
        if carry:
            x ^= taps
        return x & MASK
    return step


def verify(name, step, claim):
    m = mat_of(step)
    full = mpow(m, ORDER) == IDENT
    proper = {p: mpow(m, ORDER // p) == IDENT for p in FACTORS}
    ok = full and not any(proper.values())
    print(f"  {name:28s} M^(2^32-1)=I: {'yes' if full else 'NO':3s}   "
          f"any proper divisor = I: "
          f"{'yes -- SHORTER PERIOD' if any(proper.values()) else 'no':22s}"
          f" -> {'FULL PERIOD 2^32-1' if ok else 'NOT FULL PERIOD'}")
    if claim is not None and ok != claim:
        print(f"    *** this CONTRADICTS the claim made for it")
    return ok


def main():
    print("M2-F.2 PLANNING -- VERIFIED PERIODS")
    print("=" * 74)
    print()
    print("Exact GF(2) matrix-order check. A xorshift/LFSR step is linear, so")
    print("the period of the non-zero orbit is the multiplicative order of its")
    print("transition matrix. 2^32 - 1 = 3 * 5 * 17 * 257 * 65537.")
    print()
    results = {}
    results["xorshift32 (13,17,5)"] = verify(
        "xorshift32 (13,17,5)", xorshift(13, 17, 5), True)
    results["xorshift32 (8,9,23)"] = verify(
        "xorshift32 (8,9,23)", xorshift(8, 9, 23), None)
    for trip in ((1, 3, 10), (5, 17, 13), (2, 7, 25), (8, 23, 9),
                 (17, 15, 26), (16, 9, 23), (24, 9, 23)):
        results[f"xorshift32 {trip}"] = verify(
            f"xorshift32 {trip}", xorshift(*trip), None)
    results["LFSR taps $A3000000"] = verify(
        "LFSR taps $A3000000", lfsr(0xA3000000), None)
    print()
    print("ZERO IS A FIXED POINT FOR EVERY ONE OF THEM, by construction: a")
    print("linear map sends 0 to 0. The orbit above is the 2^32 - 1 NON-ZERO")
    print("states, and a seed of zero yields zero for ever -- which is why")
    print("M2-F.1 seeds a fixed NON-ZERO value and why control 13")
    print("(`rng_seed_zero`) exists.")
    print()
    full = [k for k, v in results.items() if v]
    print(f"FULL-PERIOD CANDIDATES: {len(full)} of {len(results)}")
    for k in full:
        print(f"  {k}")
    bad = [k for k, v in results.items() if not v]
    if bad:
        print()
        print("NOT FULL PERIOD -- these must not be proposed:")
        for k in bad:
            print(f"  {k}")


if __name__ == "__main__":
    main()
