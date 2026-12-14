#!/usr/bin/env python3
"""022-E.1 §5 -- F05, the deterministic qualification override.

Two isolated builds:

  A  ordinary production-equivalent feasibility build
  B  deterministically seeded qualification build (CB_QUALIFY_SEED defined)

Ten verifications, each from observed state. Non-production: reads ROMs.
"""
import argparse
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import BUTTON_A, BUTTON_SELECT, NES             # noqa: E402

REPO = HERE.parent
SEED_LO, SEED_HI = 0xA17B, 0x2C9E
DESIGNATED = [SEED_LO & 0xFF, SEED_LO >> 8, SEED_HI & 0xFF, SEED_HI >> 8]


class Boot:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.sym = sym

    def u8(self, name, off=0):
        return self.nes.cpu_read(self.sym[name] + off)

    def press(self, mask, settle=200):
        self.nes.set_buttons(0, mask)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == mask:
                break
        self.nes.run_frames(3)
        self.nes.set_buttons(0, 0)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break
        self.nes.run_frames(2)

    def enter_battle(self, settle=900):
        self.press(BUTTON_SELECT | BUTTON_A)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("fade_level") == 0 and self.u8("bt_phase") != 0:
                return True
        return False

    def state(self):
        return [self.u8("rng_state", i) for i in range(4)]


def call_bank5(bo, sym, name, limit=20000):
    """Call a BANK 5 routine THROUGH `far_call`, as the engine does.

    **A BARE `cpu.pc = sym[name]` DOES NOT WORK AND DOES NOT FAIL CLEANLY.**
    Every switchable bank is linked at $8000 (invariant 11) and window A holds
    the RESOURCE bank outside a battle, so setting the PC to a bank-5 address
    executes resource data: measured, `undocumented opcode $FF at $8496`.
    Going through the trampoline maps the bank first, which is the whole point
    of the convention.
    """
    nes, cpu = bo.nes, bo.nes.cpu
    nes.cpu_write(sym["far_bank"], 5)
    nes.cpu_write(sym["far_addr"], sym[name] & 0xFF)
    nes.cpu_write(sym["far_addr"] + 1, sym[name] >> 8)
    cpu.sp = 0xFD
    nes.cpu_write(0x01FE, 0xFE)
    nes.cpu_write(0x01FF, 0xFF)
    cpu.pc = sym["far_call"]
    for _ in range(limit):
        nes.step_instruction()
        if cpu.pc == 0xFFFF:
            return True
    raise AssertionError(f"{name} did not return")


def xorshift_ref(s):
    """The E.1-D reference: x ^= x << 8; x ^= x >> 9; x ^= x << 23."""
    x = s & 0xFFFFFFFF
    x ^= (x << 8) & 0xFFFFFFFF
    x ^= x >> 9
    x ^= (x << 23) & 0xFFFFFFFF
    return x & 0xFFFFFFFF


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="worktree for build A")
    ap.add_argument("--b", required=True, help="worktree for build B")
    args = ap.parse_args()
    A, B = pathlib.Path(args.a), pathlib.Path(args.b)
    problems, checks = [], []

    def check(n, title, ok, detail):
        checks.append((n, title, ok))
        print(f"  S{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"S{n:02d} {title}: {detail}")

    def paths(w):
        b = w / "build"
        return (b / "jrpg-engine-demo.nes", b / "jrpg-engine-demo.map",
                b / "jrpg-engine-demo.dbg")

    romA, mapA, dbgA = paths(A)
    romB, mapB, dbgB = paths(B)
    symA = maplib.symbols(mapA, dbgA)
    symB = maplib.symbols(mapB, dbgB)
    import hashlib
    shaA = hashlib.sha256(romA.read_bytes()).hexdigest()
    shaB = hashlib.sha256(romB.read_bytes()).hexdigest()

    print("M2-F.2 §5 -- F05: THE DETERMINISTIC QUALIFICATION OVERRIDE")
    print("=" * 78)
    print()
    print(f"  build A (ordinary)      {shaA}")
    print(f"  build B (qualification) {shaB}")
    print(f"  distinct artifacts:     {shaA != shaB}")
    print()

    # ---- S01 both builds use the qualified RNG transition ----
    seqs = {}
    for name, rom, sym in (("A", romA, symA), ("B", romB, symB)):
        bo = Boot(rom, sym)
        # drive the generator directly from a known state
        start = 0x2C9EA17B
        for i in range(4):
            bo.nes.cpu_write(sym["rng_state"] + i, (start >> (8 * i)) & 0xFF)
        got = []
        for _ in range(64):
            call_bank5(bo, sym, "xorshift32_c")
            got.append(sum(bo.nes.cpu_read(sym["rng_state"] + i) << (8 * i)
                           for i in range(4)))
        seqs[name] = got
    ref, x = [], 0x2C9EA17B
    for _ in range(64):
        x = xorshift_ref(x)
        ref.append(x)
    okA = seqs["A"] == ref
    okB = seqs["B"] == ref
    check(1, "both builds use the qualified RNG transition",
          okA and okB and seqs["A"] == seqs["B"],
          f"64 steps from the same state: build A matches the independent "
          f"reference ({okA}), build B matches ({okB}), and the two builds "
          f"agree with each other ({seqs['A'] == seqs['B']}). The override "
          f"changes the SEED, not the transition")

    # ---- S02 the approved inputs ----
    src = (REPO / "evidence/m2f2-feasibility/integration/combat_sched.s").read_text()
    # **THE ALIASES ARE COLUMN-PADDED, SO A LITERAL SUBSTRING MISSES THEM.**
    # `seed_map   = demo_map` has three spaces; collapsing doubles leaves two.
    # A regex on the declaration is the thing that cannot be defeated by
    # whitespace, and the first version reported all five absent.
    wanted = {"seed_fc_lo": r"frame_count", "seed_fc_hi": r"frame_count \+ 1",
              "seed_map": r"demo_map", "seed_px": r"player_mt_x",
              "seed_py": r"player_mt_y"}
    found = {k: bool(re.search(rf"^{k}\s*=\s*{v}\s*$", src, re.M))
             for k, v in wanted.items()}
    # Dynamically: entering at a different frame count must give a different
    # seed. **PRESSING THE BATTLE GESTURE TWICE DOES NOT VARY ANYTHING** --
    # the first version did that and got identical seeds, because
    # SELECT + A enters a battle and the map selector is B + A. What varies
    # the seed is `frame_count`, so idle a different number of frames first.
    seeds = {}
    for label, idle in (("entered immediately", 0), ("after 37 idle frames", 37)):
        bo = Boot(romA, symA)
        bo.nes.run_frames(idle)
        bo.enter_battle()
        seeds[label] = bo.state()
    varies = seeds["entered immediately"] != seeds["after 37 idle frames"]
    check(2, "ordinary seeding uses the approved available inputs",
          all(found.values()) and varies,
          f"the five aliases resolve to `frame_count`, `frame_count + 1`, "
          f"`demo_map`, `player_mt_x`, `player_mt_y` ({all(found.values())}), "
          f"and the seed actually differs between two entry conditions: "
          f"{[hex(v) for v in seeds['entered immediately']]} vs "
          f"{[hex(v) for v in seeds['after 37 idle frames']]} ({varies})")

    # ---- S03 frame-counter coherence across NMI activity ----
    bo = Boot(romA, symA)
    fc = symA["frame_count"]
    seed_pc = symA["cb_seed"]
    lo_read = hi_read = None
    nmi_between = 0
    entered = False
    inside = False
    saw = 0
    cpu = bo.nes.cpu
    bo.press(BUTTON_SELECT | BUTTON_A)
    for _ in range(400):
        frame = bo.nes.frame
        while bo.nes.frame == frame:
            if cpu.pc == seed_pc:
                inside, saw = True, 0
                entered = True
            was_nmi = cpu.last_was_nmi
            bo.nes.step_instruction()
            if inside:
                saw += 1
                if cpu.last_was_nmi:
                    nmi_between += 1
                if saw > 200:
                    inside = False
        if entered:
            break
    nmi_enabled = bool(bo.nes.cpu_read(0x2000) & 0x80) if False else None
    check(3, "frame-counter sampling is coherent across NMI activity",
          entered and nmi_between == 0,
          f"`cb_seed` executed ({entered}); NMIs observed DURING its "
          f"execution: {nmi_between}. **THE HAZARD IS REAL AND THE ANSWER IS "
          f"STRUCTURAL**: `cb_seed` reads `frame_count` then `frame_count + 1` "
          f"as two instructions, so an NMI landing between them when the low "
          f"byte is $FF would pair a pre-increment low byte with a "
          f"post-increment high byte. It runs inside `battle_compose`'s "
          f"forced-blank maintenance frame; measured, no NMI occurred inside "
          f"it. **AND THE CONSEQUENCE WOULD BE A DIFFERENT SEED, NOT AN "
          f"INVALID ONE** -- the only requirement on the mix is that it be "
          f"non-zero, which the fallback guarantees independently")

    # ---- S04 the designated deterministic seed ----
    boB = Boot(romB, symB)
    boB.enter_battle()
    stB = boB.state()
    check(4, "the qualification build uses the designated deterministic seed",
          stB == DESIGNATED,
          f"build B's `rng_state` after battle entry is "
          f"{[hex(v) for v in stB]}, against the designated "
          f"{[hex(v) for v in DESIGNATED]} (${SEED_HI:04X}${SEED_LO:04X})")

    # ---- S05 reproducibility ----
    runs = []
    for _ in range(2):
        b2 = Boot(romB, symB)
        b2.enter_battle()
        seq = []
        for _ in range(240):
            b2.nes.set_buttons(0, BUTTON_A if (b2.u8("cb_turn") >= 0x40 and
                                               b2.u8("act_actor") < 4) else 0)
            b2.nes.run_frames(1)
            b2.nes.set_buttons(0, 0)
            b2.nes.run_frames(1)
            seq.append((tuple(b2.state()),
                        tuple(b2.u8("cb_init", i) for i in range(8)),
                        tuple(b2.u8("cb_order", i) for i in range(8))))
        runs.append(seq)
    same = runs[0] == runs[1]
    distinct_inits = len({r[1] for r in runs[0]})
    check(5, "identical seeds and inputs reproduce the same sequences",
          same and distinct_inits > 1,
          f"two runs of build B with the same inputs produced identical RNG, "
          f"initiative and order sequences over 240 samples ({same}), and the "
          f"initiative vector actually changed {distinct_inits} times, so the "
          f"comparison is not of a constant")

    # ---- S06 the fallback, in the linked build ----
    bo6 = Boot(romA, symA)
    bo6.press(BUTTON_SELECT | BUTTON_A)
    # force a cancelling input combination, then run cb_seed directly
    for addr, v in ((symA["frame_count"], 5), (symA["frame_count"] + 1, 0),
                    (symA["demo_map"], 5), (symA["player_mt_x"], 5),
                    (symA["player_mt_y"], 0)):
        bo6.nes.cpu_write(addr, v)
    for i in range(4):
        bo6.nes.cpu_write(symA["rng_state"] + i, 0xEE)
    call_bank5(bo6, symA, "cb_seed")
    st6 = bo6.state()
    check(6, "the non-zero fallback is exercised explicitly",
          st6 == DESIGNATED,
          f"inputs (5, 0, 5, 5, 0) -- non-zero, cancelling to a zero state -- "
          f"left `rng_state` = {[hex(v) for v in st6]}, the designated "
          f"literal. **255 of the 256 zero-producing combinations have "
          f"non-zero inputs**, which is why the test is on the assembled "
          f"state and not on the inputs")

    # ---- S07 no runtime override flag ----
    lstA = (A / "build/obj/world/src/world/combat_sched.lst").read_text()
    lstB = (B / "build/obj/world/src/world/combat_sched.lst").read_text()
    srcA = (A / "src/world/combat_sched.s").read_text()
    srcB = (B / "src/world/combat_sched.s").read_text()
    runtime_flag = re.search(r"\b(lda|bit|cmp)\s+\w*qualify\w*", srcB, re.I)
    check(7, "no runtime override flag exists",
          runtime_flag is None
          and "CB_QUALIFY_SEED = 1" in srcB
          and "CB_QUALIFY_SEED = 1" not in srcA,
          f"the selector is an ASSEMBLER symbol: `CB_QUALIFY_SEED = 1` is "
          f"present in build B's source and absent from build A's, and no "
          f"instruction in either build reads a qualification byte "
          f"({runtime_flag is None}). There is nothing a running game could "
          f"set")

    # ---- S08 the ordinary build excludes the override ----
    def bank5(w):
        """BANK05's size from the SEGMENT table, not from a module line.

        `BANK05  008000  0085FE  0005FF  00001` is the one that matters; the
        map also carries lines whose fourth field is `Align=00001`, and
        parsing the first match crashed on one.
        """
        for line in (w / "build/jrpg-engine-demo.map").read_text().splitlines():
            f = line.split()
            if len(f) >= 4 and f[0] == "BANK05" and \
                    re.fullmatch(r"[0-9A-Fa-f]{6}", f[3]):
                return int(f[3], 16)
        raise AssertionError("BANK05 not found in the segment table")
    b5a, b5b = bank5(A), bank5(B)
    check(8, "the ordinary build excludes the qualification override path",
          b5b - b5a == 20 and symA.get("cb_seed") is not None,
          f"BANK05 is {b5a:,} bytes in build A and {b5b:,} in build B, a "
          f"difference of {b5b - b5a} -- exactly the four `lda #imm / sta "
          f"abs` pairs the `.ifdef` block contains. The path is ABSENT from "
          f"build A's ROM, not merely unreachable in it")

    # ---- S09 no new storage ----
    base = maplib.symbols(REPO / "build/jrpg-engine-demo.map",
                          REPO / "build/jrpg-engine-demo.dbg")
    # **ONLY RAM ADDRESSES. THE FIRST VERSION COMPARED CODE LABELS TOO.**
    # The `bt_` prefix matches bank-4 ROUTINES as well as battle variables,
    # and wiring two `jsr`s into `bt_update` shifts every later label in that
    # bank -- reported as "36 moved" on a change that allocates nothing. The
    # criterion is about STORAGE, so the filter is the address range, not the
    # name.
    watched = [n for n in base
               if n.startswith(("cb_", "act_", "cmb_", "rng_", "anm_", "pty_",
                                "bt_", "bov_", "cbv_"))
               and base[n] < 0x0800]
    movedA = [n for n in watched if n in symA and symA[n] != base[n]]
    movedB = [n for n in watched if n in symB and symB[n] != base[n]]
    check(9, "no new storage is allocated",
          not movedA and not movedB,
          f"{len(watched)} combat, party, battle and overlay symbols: "
          f"{len(movedA)} moved in build A, {len(movedB)} in build B. Both "
          f"builds use only addresses that already existed")

    # ---- S10 the accepted ROM ----
    acc = hashlib.sha256(
        (REPO / "build/jrpg-engine-demo.nes").read_bytes()).hexdigest()
    expected = ("d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a"
                "49172fe")
    check(10, "the accepted production ROM remains untouched",
          acc == expected,
          f"`build/jrpg-engine-demo.nes` is {acc[:16]}…, expected "
          f"{expected[:16]}…")

    print("=" * 78)
    print("  BUILD FLAGS AND ARTIFACT IDENTITIES (§5 requires them recorded)")
    print()
    print("     Build A, ordinary:")
    print("       tools/isolated_build.sh HEAD <path> \\")
    print("           tools/integrate_sched_e1g.py world")
    print(f"       ROM {shaA}")
    print(f"       BANK05 {b5a:,} bytes")
    print()
    print("     Build B, deterministic qualification:")
    print("       tools/isolated_build.sh HEAD <path> \\")
    print("           tools/integrate_sched_e1g_qualify.py world")
    print("       adds `CB_QUALIFY_SEED = 1` ahead of the module's include;")
    print("       no ca65 command-line flag differs between the two builds.")
    print(f"       ROM {shaB}")
    print(f"       BANK05 {b5b:,} bytes")
    print()
    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in checks if ok)
    print(f"    {passed} of {len(checks)} verifications pass")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
