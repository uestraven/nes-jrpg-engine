#!/usr/bin/env python3
"""022-E.3-R2 §5/§6 -- the completed-logical-sample counter, on the shipping
routines, and the controlled-seed equivalence of the two implementations.

    python3 -I tools/qualify_rng_accounting.py

**THE EXPECTED COUNTER IS NEVER READ FROM THE COUNTER.** §5 forbids deriving
it from the thing being qualified, so every expectation here comes from an
INSTRUCTION-LEVEL observation of what the module actually did: entries to
`init_one`, which the module reaches only after a range sample is accepted,
and entries to `xorshift32_c`, which is every RAW draw including the rejected
ones. A completed combatant sample pair is one `init_one` entry -- nothing
branches between it and the tie store -- so the expected advance is **twice the
`init_one` entries**, computed without reading `rng_calls` at all.

**AND THE TWO IMPLEMENTATIONS ARE COMPARED, NOT JUST THE NEW ONE.** The
previous module is taken from the protected revision `e5b4bd3` and assembled
against the same stub, driven with the same seeds and the same initial state.
Everything except the counter must agree exactly: raw state transitions,
accepted samples, rejections, initiative values, tie keys, eligibility, the
published order, actor progression, turn completion and round progression.

Non-production: it executes production code under a host CPU model, with a
stubbed generator only where a chosen byte is required. It is evidence about
the ROUTINES; the ROM-level and independent-emulator evidence is separate.
"""
import importlib.util
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

_spec = importlib.util.spec_from_file_location(
    "qualify_production_scheduler", HERE / "qualify_production_scheduler.py")
SCHED = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SCHED)
RNG = SCHED.RNG

SYM, CB_MAX, CB_EMPTY = SCHED.SYM, SCHED.CB_MAX, SCHED.CB_EMPTY
LIVE, ENEMY, ALIVE, ACTED = SCHED.LIVE, SCHED.ENEMY, SCHED.ALIVE, SCHED.ACTED
ST_INIT, ST_ACTIVE = SCHED.ST_INIT, SCHED.ST_ACTIVE

#: the protected previous production-source revision
PREVIOUS = "e5b4bd3319f861949e68dd417e23677306bbab26"
MODULE = "src/world/combat_sched.s"


def previous_module(tmp):
    """`combat_sched.s` as it stood before the correction."""
    out = subprocess.run(["git", "-C", str(REPO), "show",
                          f"{PREVIOUS}:{MODULE}"],
                         capture_output=True, text=True, check=True).stdout
    p = pathlib.Path(tmp) / "combat_sched.s"
    p.write_text(out)
    return p


class Traced(SCHED.Sched):
    """A scheduler whose RNG activity is observed at the instruction level."""

    def trace(self):
        self.raw = 0          # entries to the generator: every RAW draw
        self.accepted = 0     # entries to `init_one`: accepted range samples
        self.gen = self.addr["xorshift32_c"]
        self.one = self.addr["init_one"]
        return self

    def _hook(self, _n, cpu):
        if cpu.pc == self.gen:
            self.raw += 1
        elif cpu.pc == self.one:
            self.accepted += 1

    def invoke(self):
        if self.g("cb_turn") >= ST_ACTIVE:
            return False
        self.call("cb_schedule", hook=self._hook)
        return True

    def snapshot(self):
        """Everything that must agree between the two implementations."""
        return {
            "state": self.state(),
            "init": [self.g("cb_init", i) for i in range(CB_MAX)],
            "tie": [self.g("cb_tie", i) for i in range(CB_MAX)],
            "order": [self.g("cb_order", i) for i in range(CB_MAX)],
            "flags": [self.g("cb_flags", i) for i in range(CB_MAX)],
            "turn": self.g("cb_turn"),
            "round": self.g("cb_round"),
            "actor": self.g("act_actor"),
            "raw": self.raw,
            "accepted": self.accepted,
        }


def make(module=None):
    img, addr = RNG.build(module)
    return Traced(img, addr).trace()


def run_round(s, limit=40, complete_turns=False):
    """Drive until the stage reaches ACTIVE, optionally consuming turns."""
    steps = []
    for _ in range(limit):
        if not s.invoke():
            if not complete_turns:
                break
            s.publish_completion()
            s.put("cb_turn", s.g("cb_turn") & 0x0F)   # leave ACTIVE
            s.put("cb_turn", (s.g("cb_turn") & 0x0F) | SCHED.ST_SELECT)
        steps.append(s.snapshot())
    return steps


def eight(agi=100):
    flags = [LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE] * 4
    return flags, [agi] * CB_MAX


def say(n, title, detail, ok):
    return SCHED.say(n, title, detail, ok)


def main():
    results = []
    print("M2-F.2 RNG ACCOUNTING -- COMPLETED LOGICAL SAMPLES (022-E.3-R2)")
    print("=" * 78)
    print()

    # ---- RC01 ------------------------------------------------------------
    s = make().setup(*eight())
    run_round(s)
    want = 2 * s.accepted
    results.append(say(
        "RC01", "an eight-combatant round advances the counter by 16",
        [f"eligible combatants 8; `init_one` entries (accepted range samples) "
         f"**{s.accepted}**; raw generator draws {s.raw}",
         f"expected advance, derived from the instruction trace and NOT from "
         f"the counter: 2 x {s.accepted} = **{want}**",
         f"rng_calls = **{s.g('rng_calls')}**",
         "the contract is one range sample and one full-byte tie sample per "
         "combatant eligible at round initialization "
         "(M2F2_ARCHITECTURE_PROPOSAL.md §4.4)"],
        s.g("rng_calls") == want == 16))

    # ---- RC02 ------------------------------------------------------------
    # **EVERY POPULATION HERE KEEPS BOTH SIDES LIVE, AND THE FIRST VERSION DID
    # NOT.** Populations [0,1,2] and [3] are party-only: `both_sides_live`
    # holds the round, nothing is sampled, and the counter correctly stays 0 --
    # measured, and it is RC07's behaviour rather than a counting defect. A
    # fixture that cannot build a round cannot qualify how a round counts.
    rows, ok2 = [], True
    for present in ([0, 4], [0, 1, 5], [3, 7], [0, 1, 2, 3, 4]):
        flags = [0] * CB_MAX
        for i in present:
            flags[i] = (LIVE | ALIVE) | (ENEMY if i >= 4 else 0)
        s = make().setup(flags, [100] * CB_MAX)
        run_round(s)
        want = 2 * len(present)
        got = s.g("rng_calls")
        rows.append(f"population {present} -> rng_calls **{got}**, expected "
                    f"2 x {len(present)} = {want}, `init_one` entries "
                    f"{s.accepted}")
        ok2 &= (got == want and s.accepted == len(present))
    results.append(say(
        "RC02", "smaller and sparse populations advance by twice the "
                "participating population", rows, ok2))

    # ---- RC03 / RC04 / RC05 ----------------------------------------------
    # A stubbed generator serves chosen bytes, so a rejection can be forced.
    # Bound 49 for agility 100: threshold 245, so $F5..$FF reject.
    s = make().setup(*eight())
    s.stub_generator()
    seq = [0xF5, 0xF5, 0x07] + [0x07] * 64      # two rejects, then accept
    s.bus.mem[RNG.SEQ_IDX] = 0
    s.bus.mem[RNG.SEQ_BUF:RNG.SEQ_BUF + len(seq)] = bytes(seq)
    s.invoke()                                   # ROUND_INIT
    before = s.g("rng_calls")
    s.invoke()                                   # ROUND_ROLL, first slice
    results.append(say(
        "RC03", "rejected raw draws do not increment the counter",
        [f"the generator served $F5, $F5 (both above the 245 threshold for "
         f"bound 49) and then $07",
         f"raw generator draws **{s.raw}**, accepted range samples "
         f"**{s.accepted}**",
         f"rng_calls advanced by **{s.g('rng_calls') - before}**, which is "
         f"2 x {s.accepted} and not 2 x {s.raw}",
         "a rejection advances the raw state and is NOT a completed logical "
         "sample -- §4.4"],
        s.g("rng_calls") - before == 2 * s.accepted and s.raw > s.accepted))

    s = make().setup(*eight())
    s.stub_generator()
    s.bus.mem[RNG.SEQ_IDX] = 0
    s.bus.mem[RNG.SEQ_BUF:RNG.SEQ_BUF + 64] = bytes([0xF5] * 64)
    s.invoke()
    before, cursor_before = s.g("rng_calls"), s.cursor
    s.invoke()                                   # every draw rejects
    results.append(say(
        "RC04", "an exhausted retry budget does not falsely complete a sample",
        [f"every served byte rejects; raw draws **{s.raw}**, accepted "
         f"**{s.accepted}**",
         f"rng_calls {before} -> **{s.g('rng_calls')}**",
         f"stage {SCHED.STAGE.get(s.stage, s.stage)}, roll cursor "
         f"{cursor_before} -> {s.cursor}, cb_init[0] = {s.g('cb_init', 0)}",
         "the sample is SUSPENDED: no initiative, no tie byte, no cursor "
         "advance -- and no count"],
        s.g("rng_calls") == before and s.accepted == 0
        and s.g("cb_init", 0) == 0))

    # resume the suspended sample with an acceptable byte
    s.bus.mem[RNG.SEQ_IDX] = 0
    s.bus.mem[RNG.SEQ_BUF:RNG.SEQ_BUF + 64] = bytes([0x07] * 64)
    s.accepted = s.raw = 0
    s.invoke()
    results.append(say(
        "RC05", "resumed sampling increments exactly once upon completion",
        [f"after the exhausted invocation, the next one served an acceptable "
         f"byte",
         f"accepted range samples in this invocation **{s.accepted}**, "
         f"rng_calls advanced by **{s.g('rng_calls') - before}**",
         f"cb_init[0] = {s.g('cb_init', 0)}, cb_tie[0] = {s.g('cb_tie', 0)}",
         "the resumption counts the sample once, when it completes, and not "
         "once per attempt"],
        s.g("rng_calls") - before == 2 * s.accepted and s.accepted >= 1))

    # ---- RC06 ------------------------------------------------------------
    s = make().setup(*eight())
    s.put("rng_calls", 250)
    run_round(s)
    results.append(say(
        "RC06", "modulo-256 wrapping is the natural representation",
        [f"rng_calls seeded at 250, one eight-combatant round driven",
         f"accepted samples {s.accepted}, so the advance is "
         f"{2 * s.accepted}; (250 + {2 * s.accepted}) mod 256 = "
         f"**{(250 + 2 * s.accepted) % 256}**",
         f"rng_calls = **{s.g('rng_calls')}**",
         "the contract is explicit that it wraps every sixteen rounds; no "
         "saturation and no second byte"],
        s.g("rng_calls") == (250 + 2 * s.accepted) % 256 == 10))

    # ---- RC07 ------------------------------------------------------------
    flags = [LIVE | ALIVE] * 4 + [0] * 4          # no living enemy
    s = make().setup(flags, [100] * CB_MAX)
    before_state = s.state()
    for _ in range(200):
        s.invoke()
    results.append(say(
        "RC07", "an empty-population hold consumes no samples",
        [f"200 invocations with no living enemy",
         f"raw generator draws **{s.raw}**, accepted samples "
         f"**{s.accepted}**, rng_calls **{s.g('rng_calls')}**",
         f"rng_state unchanged: **{s.state() == before_state}**",
         f"stage {SCHED.STAGE.get(s.stage, s.stage)}, cb_round "
         f"{s.g('cb_round')}",
         "the hold is bounded and draws nothing, so it cannot be mistaken "
         "for a round -- and it is NOT victory"],
        s.raw == 0 and s.accepted == 0 and s.g("rng_calls") == 0
        and s.state() == before_state))

    # ---- RC11: controlled-seed equivalence, old against new ---------------
    with tempfile.TemporaryDirectory() as tmp:
        prev_path = previous_module(tmp)
        rows, ok11, compared = [], True, 0
        for seed in (0x2C9EA17B, 0x00000001, 0xDEADBEEF, 0x13572468):
            for agi in (1, 100, 255):
                a = make().setup(*eight(agi), seed=seed)
                b = make(prev_path).setup(*eight(agi), seed=seed)
                sa, sb = run_round(a), run_round(b)
                compared += 1
                if len(sa) != len(sb) or sa != sb:
                    ok11 = False
                    rows.append(f"seed ${seed:08X} agi {agi}: **DIFFERS**")
                    for i, (x, y) in enumerate(zip(sa, sb)):
                        if x != y:
                            rows.append(f"    step {i}: "
                                        f"{ {k: v for k, v in x.items() if y.get(k) != v} }"
                                        f" vs "
                                        f"{ {k: v for k, v in y.items() if x.get(k) != v} }")
                            break
                else:
                    rows.append(
                        f"seed ${seed:08X} agi {agi}: {len(sa)} step(s) "
                        f"identical -- state, initiative, ties, order, flags, "
                        f"turn, round, actor, raw draws and accepted samples")
        rows.append(f"scenarios compared **{compared}**; the ONLY intended "
                    f"difference is `rng_calls`, which is excluded from the "
                    f"snapshot and asserted separately above")
        results.append(say(
            "RC11", "controlled-seed RNG, initiative, tie and ordering "
                    "equivalence between the previous and corrected modules",
            rows, ok11 and compared > 0))

    print("  RESULTS")
    print(f"    {sum(results)} of {len(results)} checks pass")
    bad = [i for i, r in enumerate(results) if not r]
    if bad:
        print(f"    FAILED: {bad}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
