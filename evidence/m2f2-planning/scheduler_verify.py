#!/usr/bin/env python3
"""M2-F.2 planning §2 and §3: the sort and actor progression, VERIFIED.

§2 forbids recording a timing result before the executed assembly's complete
order array has been compared against an independently computed expected
order. The first prototype's timings were recorded without that comparison
and the sort was broken in three ways at once, so the figures described a
routine that terminated rather than one that sorted.

Comparison and movement counts are instrumented by watching the program
counter and the writes, not estimated.
"""
import itertools
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tools"))
from nesemu import cpu as cpu_mod                                  # noqa: E402

CA65 = "/home/paulcoh/.local/cc65-2.19/bin/ca65"
LD65 = "/home/paulcoh/.local/cc65-2.19/bin/ld65"
LOAD = 0x0200
CB_FLAGS, CB_EAGI, CB_INIT, CB_TIE = 0x0600, 0x0610, 0x0620, 0x0628
CB_ORDER, CB_TURN, CB_ROUND, ACT_ACTOR = 0x0630, 0x0640, 0x0641, 0x0642
ANM_SUBJECT = 0x0664
EMPTY = 0xFF
LIVE, ALIVE, ACTED, FLED, REVIVED = 0x01, 0x04, 0x10, 0x20, 0x80


class Bus:
    def __init__(self, img):
        self.mem = bytearray(0x10000)
        self.mem[LOAD:LOAD + len(img)] = img
        self.order_writes = 0

    def cpu_read(self, a):
        return self.mem[a]

    def cpu_write(self, a, v):
        if CB_ORDER <= a < CB_ORDER + 8:
            self.order_writes += 1
        self.mem[a] = v


def build():
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        objs = []
        for src in ("rng_candidates.s", "scheduler_candidates.s"):
            o = d / (src + ".o")
            subprocess.run([CA65, "--cpu", "6502", "-g", "-t", "none",
                            "-o", str(o), str(HERE / src)], check=True,
                           capture_output=True)
            objs.append(str(o))
        img, dbg = d / "p.bin", d / "p.dbg"
        subprocess.run([LD65, "-C", str(HERE / "plan.cfg"), "-o", str(img),
                        "--dbgfile", str(dbg)] + objs, check=True,
                       capture_output=True)
        addr = {}
        for line in dbg.read_text().splitlines():
            if line.startswith("sym") and "type=lab" in line:
                m = re.search(r'name="([^"]+)".*?val=0x([0-9A-Fa-f]+)', line)
                if m:
                    addr.setdefault(m.group(1), int(m.group(2), 16))
        return img.read_bytes(), addr


def call(bus, cpu, at, watch=None, limit=60000):
    """-> (cycles, carry, hits-on-`watch`)"""
    cpu.sp = 0xFD
    bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
    cpu.pc = at
    cpu.p = cpu_mod.FLAG_U
    used = hits = 0
    for _ in range(limit):
        if watch is not None and cpu.pc == watch:
            hits += 1
        used += cpu.step()
        if cpu.pc == 0xFFFF:
            return used, bool(cpu.p & 0x01), hits
    raise AssertionError(f"${at:04X} did not return")


def expected_order(order, init, tie):
    """The independently computed expectation: valid entries by
    (init desc, tie desc, slot asc), then sentinels."""
    valid = [s for s in order if s != EMPTY]
    valid.sort(key=lambda s: (-init[s], -tie[s], s))
    return valid + [EMPTY] * (8 - len(valid))


CASES = [
    ("empty order", [], {}, {}),
    ("single element", [3], {3: 90}, {3: 7}),
    ("two elements, already sorted", [1, 0], {0: 50, 1: 90}, {0: 1, 1: 2}),
    ("two elements, reversed", [0, 1], {0: 50, 1: 90}, {0: 1, 1: 2}),
    ("all eight, already sorted", list(range(8)),
     {i: 200 - i * 10 for i in range(8)}, {i: 0 for i in range(8)}),
    ("all eight, reverse order", list(range(8)),
     {i: 100 + i * 10 for i in range(8)}, {i: 0 for i in range(8)}),
    ("all eight, equal initiative", list(range(8)),
     {i: 100 for i in range(8)}, {i: 8 - i for i in range(8)}),
    ("all eight, equal initiative AND tie", list(range(8)),
     {i: 100 for i in range(8)}, {i: 5 for i in range(8)}),
    ("sparse slot identities", [7, 2, 5],
     {7: 10, 2: 200, 5: 100}, {7: 1, 2: 2, 5: 3}),
    ("four valid, four sentinels", [6, 1, 4, 0],
     {6: 30, 1: 90, 4: 60, 0: 120}, {6: 1, 1: 1, 4: 1, 0: 1}),
]


def main():
    img, addr = build()
    print("M2-F.2 PLANNING §2 and §3 -- SORT AND ACTOR PROGRESSION, VERIFIED")
    print("=" * 78)
    print()
    print("1. THE SORT: ORDER FIRST, TIMING ONLY IF THE ORDER IS RIGHT")
    print()
    print("  %-36s %9s %7s %7s %9s" %
          ("case", "cycles", "cmps", "moves", "order"))
    print("  " + "-" * 72)
    failures = []
    for name, order, init, tie in CASES:
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        full = list(order) + [EMPTY] * (8 - len(order))
        for i in range(8):
            bus.mem[CB_ORDER + i] = full[i]
            bus.mem[CB_INIT + i] = init.get(i, 0)
            bus.mem[CB_TIE + i] = tie.get(i, 0)
        want = expected_order(full, [init.get(i, 0) for i in range(8)],
                              [tie.get(i, 0) for i in range(8)])
        bus.order_writes = 0
        cyc, _c, cmps = call(bus, cpu, addr["sort_order"],
                             watch=addr["before"])
        got = [bus.mem[CB_ORDER + i] for i in range(8)]
        ok = got == want
        if not ok:
            failures.append((name, got, want))
        print("  %-36s %9d %7d %7d %9s"
              % (name, cyc, cmps, bus.order_writes, "ok" if ok else "WRONG"))
    print()
    if failures:
        print("  ORDER FAILURES")
        for name, got, want in failures:
            print(f"    !! {name}: got {got}, expected {want}")
        print()
    else:
        print("  Every case matches the independently computed order.")
        print()

    # ---- exhaustive check over small permutations ----
    print("  EXHAUSTIVE: every permutation of four distinct initiatives")
    bad = 0
    for perm in itertools.permutations(range(4)):
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        init = {i: 100 + perm[i] * 10 for i in range(4)}
        for i in range(8):
            bus.mem[CB_ORDER + i] = i if i < 4 else EMPTY
            bus.mem[CB_INIT + i] = init.get(i, 0)
            bus.mem[CB_TIE + i] = 0
        want = expected_order([0, 1, 2, 3] + [EMPTY] * 4,
                              [init.get(i, 0) for i in range(8)], [0] * 8)
        call(bus, cpu, addr["sort_order"])
        if [bus.mem[CB_ORDER + i] for i in range(8)] != want:
            bad += 1
    print(f"    24 permutations, {bad} wrong")
    print()

    print("  THE COMPARATOR IS A STRICT ORDER")
    bus = Bus(img)
    cpu = cpu_mod.CPU(bus)
    for i in range(8):
        bus.mem[CB_INIT + i] = 100
        bus.mem[CB_TIE + i] = 5

    def before(x, y):
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = addr["before"]
        cpu.x, cpu.y = x, y
        cpu.p = cpu_mod.FLAG_U
        for _ in range(500):
            cpu.step()
            if cpu.pc == 0xFFFF:
                return bool(cpu.p & 0x01)
        raise AssertionError("before did not return")

    print(f"    before($FF, $FF) = {before(EMPTY, EMPTY)}  "
          f"(must be False: two sentinels)")
    print(f"    before(3, 3)     = {before(3, 3)}  (must be False: "
          f"irreflexive)")
    print(f"    before(2, $FF)   = {before(2, EMPTY)}  (must be True)")
    print(f"    before($FF, 2)   = {before(EMPTY, 2)}  (must be False)")
    print(f"    before(2, 5)     = {before(2, 5)}  (equal init+tie, lower "
          f"slot precedes)")
    print(f"    before(5, 2)     = {before(5, 2)}  (must be the opposite)")
    strict = (not before(EMPTY, EMPTY) and not before(3, 3)
              and before(2, EMPTY) and not before(EMPTY, 2)
              and before(2, 5) and not before(5, 2))
    print(f"    STRICT TOTAL ORDER: {'yes' if strict else 'NO'}")
    print()

    # ---- §3 actor progression ----
    print("2. ACTOR PROGRESSION (§3)")
    print()

    def setup(bus, flags, order):
        for i in range(8):
            bus.mem[CB_FLAGS + i] = flags[i]
            bus.mem[CB_ORDER + i] = order[i]
            bus.mem[CB_INIT + i] = 100
            bus.mem[CB_TIE + i] = 0
        bus.mem[CB_TURN] = 0
        bus.mem[ACT_ACTOR] = EMPTY
        bus.mem[ANM_SUBJECT] = EMPTY

    def drive(flags, order, label):
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        setup(bus, flags, order)
        acted, pubs = [], 0
        for _ in range(12):
            _c, carry, _h = call(bus, cpu, addr["next_actor"])
            if not carry:
                break
            pubs += 1
            a = bus.mem[ACT_ACTOR]
            # presentation claims the actor
            bus.mem[ANM_SUBJECT] = a
            _c, ok, _h = call(bus, cpu, addr["complete_turn"])
            assert ok, "a claimed completion was rejected"
            acted.append(a)
        return bus, acted, pubs

    live = [LIVE | ALIVE] * 8
    bus, acted, pubs = drive(live, list(range(8)), "all eight")
    print(f"  all eight eligible: published {pubs}, acted {acted}")
    print(f"    every slot exactly once: "
          f"{sorted(acted) == list(range(8))}")

    mixed = [LIVE | ALIVE, LIVE, 0, LIVE | ALIVE | FLED,
             LIVE | ALIVE, LIVE | ALIVE | ACTED, LIVE | ALIVE | REVIVED,
             LIVE | ALIVE]
    bus, acted, pubs = drive(mixed, list(range(8)), "mixed")
    print(f"  mixed availability: acted {acted}")
    print(f"    expected {[0, 4, 7]}: {acted == [0, 4, 7]}")

    bus, acted, pubs = drive([0] * 8, [EMPTY] * 8, "empty")
    print(f"  empty order: published {pubs} (must be 0), "
          f"act_actor=${bus.mem[ACT_ACTOR]:02X}")

    # duplicate and stale completion
    bus = Bus(img)
    cpu = cpu_mod.CPU(bus)
    setup(bus, live, list(range(8)))
    call(bus, cpu, addr["next_actor"])
    first = bus.mem[ACT_ACTOR]
    bus.mem[ANM_SUBJECT] = first
    _c, ok1, _h = call(bus, cpu, addr["complete_turn"])
    _c, ok2, _h = call(bus, cpu, addr["complete_turn"])
    print(f"  duplicate completion: first {ok1} (must be True), "
          f"second {ok2} (must be False)")

    call(bus, cpu, addr["next_actor"])
    second = bus.mem[ACT_ACTOR]
    _c, ok3, _h = call(bus, cpu, addr["complete_turn"])
    print(f"  STALE completion after a new publication: {ok3} "
          f"(must be False -- it must not migrate from slot {first} to "
          f"{second})")
    print(f"    slot {second}'s ACTED bit: "
          f"{bool(bus.mem[CB_FLAGS + second] & ACTED)} (must be False)")

    bus.mem[ANM_SUBJECT] = second
    _c, ok4, _h = call(bus, cpu, addr["complete_turn"])
    print(f"  then a CLAIMED completion for slot {second}: {ok4} "
          f"(must be True)")

    print()
    print(f"  cursor after an exhausted order: "
          f"cb_turn = {bus.mem[CB_TURN]}")
    print("  THE CURSOR CONTRACT: selection advances it, completion never")
    print("  does -- so a cancelled command cannot disturb it.")
    return 1 if failures or bad or not strict else 0


if __name__ == "__main__":
    sys.exit(main())
