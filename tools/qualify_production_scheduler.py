#!/usr/bin/env python3
"""022-E.2 E.2-C/D -- INITIATIVE AND ORDERING, ON THE SHIPPING ROUTINES.

The companion to `qualify_production_rng.py`, sharing its build: it assembles
`src/world/combat_sched.s` against a stub of its twenty-two imports and drives
the module's own `cb_schedule`, `roll_one`, `participates`, `schedulable` and
`before` -- not a transcription of them.

**THIS IS WHY THE MODULE IS QUALIFIED HERE AND NOT ONLY ON THE ROM.** An
exhaustive claim needs chosen inputs, and on the ROM the agilities come from
the authored party and the authored formations. 022-E.2 §13.2 forbids
qualifying a parallel transcription as a substitute, so the choice is between
driving the production module under a host CPU model and not making the claim
at all.

Eight qualifications:

  S1  Candidate A, EXHAUSTIVE: 65,536 (agility, raw byte) pairs
  S2  forced rejection exhaustion suspends the sample and resumes unbiased
  S3  the two-combatant invocation bound, counted at `roll_one`
  S4  eligibility, exhaustive over all 256 flag values, three predicates
  S5  the compact order: eligible indices only, strictly ordered, sentinel-filled
  S6  invalid order entries ($08-$FE) publish no actor and index nothing
  S7  one permitted turn per round, by round and by actor
  S8  the empty-population hold is bounded and consumes no RNG

Non-production: it executes production code under a host CPU model with a
stubbed generator where a chosen byte is required. It is evidence about the
ROUTINES. The ROM-level behaviour is `qualify_integrated_lifecycle.py`'s.
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from nesemu import cpu as cpu_mod                                  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "qualify_production_rng", HERE / "qualify_production_rng.py")
RNG = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RNG)

SYM = RNG.SYM
LOAD = RNG.LOAD
SEQ_IDX, SEQ_BUF = RNG.SEQ_IDX, RNG.SEQ_BUF
STUB_GEN = RNG.STUB_GEN

CB_MAX, CB_ENEMY_BASE, CB_EMPTY = 8, 4, 0xFF
LIVE, ENEMY, ALIVE, DEFEND, ACTED, FLED, SPARE, REVIVED = (
    0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80)
ST_INIT, ST_ROLL, ST_SORT, ST_SELECT, ST_ACTIVE = (
    0x00, 0x10, 0x20, 0x30, 0x40)
STAGE = {ST_INIT: "ROUND_INIT", ST_ROLL: "ROUND_ROLL", ST_SORT: "ROUND_SORT",
         ST_SELECT: "TURN_SELECT", ST_ACTIVE: "ACTIVE"}


class Sched(RNG.Run):
    """One scheduler, driven only through `cb_schedule` unless stated."""

    def setup(self, flags, agis, seed=0x2C9EA17B):
        b = self.bus.mem
        for i in range(CB_MAX):
            b[SYM["cb_flags"] + i] = flags[i]
            b[SYM["cb_eagi"] + i] = agis[i]
            b[SYM["cb_init"] + i] = 0
            b[SYM["cb_tie"] + i] = 0
            b[SYM["cb_order"] + i] = CB_EMPTY
        self.set_state([(seed >> (8 * i)) & 0xFF for i in range(4)])
        b[SYM["cb_turn"]] = ST_INIT
        b[SYM["cb_round"]] = 0
        b[SYM["act_actor"]] = CB_EMPTY
        b[SYM["anm_subject"]] = CB_EMPTY
        return self

    def g(self, name, i=0):
        return self.bus.mem[SYM[name] + i]

    def put(self, name, value, i=0):
        self.bus.mem[SYM[name] + i] = value

    @property
    def stage(self):
        return self.g("cb_turn") & 0xF0

    @property
    def cursor(self):
        return self.g("cb_turn") & 0x0F

    def invoke(self):
        """One dispatcher crossing, exactly as `battle_entry.s` would make it.

        **THE CONDITIONAL DISPATCH IS PART OF THE CONTRACT, NOT THE HARNESS'S
        CONVENIENCE.** The fixed bank compares `cb_turn` against
        `CB_STAGE_ACTIVE` and does not enter bank 5 at all above it, so a
        driver that called anyway would exercise a path the ROM cannot reach.
        """
        if self.g("cb_turn") >= ST_ACTIVE:
            return False
        self.call("cb_schedule")
        return True

    def publish_completion(self):
        """Play bank 4's part: claim the completion the presentation owns."""
        self.put("anm_subject", self.g("act_actor"))


def spread_of(a):
    return min(max(a >> 1, 4), 48)


def model_init(a, roll):
    spread = spread_of(a)
    s = a + roll
    if s > 255:
        return 255
    s -= spread >> 1
    return 1 if s <= 0 else s


def say(n, title, detail, ok):
    print(f"  {n}. {title}")
    for line in detail:
        print(f"       {line}")
    print(f"       -> {'PASS' if ok else 'FAIL'}")
    print()
    return ok


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default=None,
                    help="an alternative module source (negative controls)")
    args = ap.parse_args()
    module = pathlib.Path(args.module) if args.module else None
    img, addr = RNG.build(module)
    print("INITIATIVE AND ORDERING, ON THE SHIPPING ROUTINES")
    print("=" * 78)
    print()
    print(f"  module under test  {module or 'src/world/combat_sched.s'}, "
          f"{len(img):,} bytes")
    print(f"  routines driven    cb_schedule, roll_one, participates, "
          f"schedulable, before")
    print()
    r = []

    # ---- S1: Candidate A, exhaustive ---------------------------------------
    s = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [0] * CB_MAX)
    s.stub_generator()
    pairs = wrong_accept = wrong_init = out_of_range = 0
    saturated_hi = floored = 0
    for a in range(256):
        s.put("cb_eagi", a, 0)
        n = spread_of(a) + 1
        for byte in range(256):
            s.bus.mem[SEQ_IDX] = 0
            s.bus.mem[SEQ_BUF] = byte
            s.bus.mem[SEQ_BUF + 1] = 0           # the retry and the tie draw
            s.put("cb_init", 0, 0)
            _a, _x, _y, carry, _n = s.call("roll_one", x=0)
            pairs += 1
            if (n & (n - 1)) == 0:
                want_acc, roll = True, byte & (n - 1)
            else:
                thr = 256 - (256 % n)
                want_acc = byte < thr
                roll = byte % n
            if not want_acc:
                # A rejected first byte retries with the stub's $00, which is
                # always accepted, so the routine still completes -- what must
                # hold is that it completed on a LATER draw, not that it
                # refused. Compare against the retry's value.
                roll = 0 if (n & (n - 1)) else 0
            got = s.g("cb_init", 0)
            want = model_init(a, roll)
            if carry is not True:
                wrong_accept += 1
            elif got != want:
                wrong_init += 1
            elif not 1 <= got <= 255:
                out_of_range += 1
            if want == 255:
                saturated_hi += 1
            if want == 1:
                floored += 1
    r.append(say(
        "S1", "Candidate A, exhaustive over every (agility, raw byte) pair",
        [f"pairs driven **{pairs:,}** (256 agilities x 256 raw bytes)",
         f"invocations that did not complete **{wrong_accept}**; wrong "
         f"initiative values **{wrong_init}**; values outside 1..255 "
         f"**{out_of_range}**",
         f"pairs saturating at 255 **{saturated_hi:,}**; pairs floored at 1 "
         f"**{floored:,}** -- both ends of §8.1's saturation are exercised",
         "The model is `a + roll - floor(spread/2)` with "
         "`spread = clamp(a >> 1, 4, 48)`, saturated to 1..255, and the "
         "high-side saturation happens BEFORE the subtraction, which is what "
         "`init_one`'s `bcs over` does"],
        pairs == 65536 and not (wrong_accept or wrong_init or out_of_range)
        and saturated_hi and floored))

    # ---- S2: forced rejection exhaustion and resumption --------------------
    # A bound whose threshold leaves a rejection region, fed nothing but
    # rejected bytes: the invocation must SUSPEND -- cursor unchanged, no
    # value substituted -- and a later invocation must complete it.
    s = Sched(img, addr).setup([LIVE | ALIVE] + [0] * 7, [100] + [0] * 7)
    s.stub_generator()
    n = spread_of(100) + 1                       # 48 + 1 = 49
    thr = 256 - (256 % n)
    reject = thr                                 # the first rejected byte
    s.bus.mem[SEQ_BUF:SEQ_BUF + 64] = bytes([reject]) * 64
    s.bus.mem[SEQ_IDX] = 0
    s.put("cb_turn", ST_ROLL)
    s.put("cb_init", 0, 0)
    s.call("cb_schedule")
    suspended = (s.g("cb_turn") == ST_ROLL and s.cursor == 0
                 and s.g("cb_init", 0) == 0)
    # now let the generator serve an acceptable byte and resume
    s.bus.mem[SEQ_IDX] = 0
    s.bus.mem[SEQ_BUF] = 7
    s.bus.mem[SEQ_BUF + 1] = 0
    s.call("cb_schedule")
    resumed = s.g("cb_init", 0) == model_init(100, 7 % n)
    r.append(say(
        "S2", "an exhausted retry budget SUSPENDS the sample and resumes "
              "unbiased",
        [f"bound {n}, rejection threshold {thr}; the generator served "
         f"${reject:02X} for every draw of the first invocation",
         f"after the exhausted invocation: stage "
         f"{STAGE.get(s.g('cb_turn') & 0xF0)}, cursor 0, `cb_init[0]` still "
         f"0 -- **{'suspended' if suspended else 'NOT SUSPENDED'}**",
         f"the next invocation, with an acceptable byte, produced "
         f"{s.g('cb_init', 0)} and the model gives "
         f"{model_init(100, 7 % n)} -- "
         f"**{'resumed' if resumed else 'DID NOT RESUME'}**",
         "§7.4: an exhausted budget shall suspend the unfinished sample, not "
         "substitute a value. Substituting would bias every initiative drawn "
         "under generator pressure towards one number"],
        suspended and resumed))

    # ---- S3: the two-combatant invocation bound ----------------------------
    # Counted at `roll_one`'s entry address rather than by a variable, so the
    # bound is observed in execution and not in bookkeeping the routine could
    # get wrong in the same way twice.
    s = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [60] * CB_MAX)
    s.invoke()                                   # ROUND_INIT -> ROUND_ROLL
    per_invocation = []
    for _ in range(12):
        if s.stage != ST_ROLL:
            break
        hits = []

        def hook(_n, cpu, h=hits):
            if cpu.pc == addr["roll_one"]:
                h.append(cpu.pc)
        s.call("cb_schedule", hook=hook)
        per_invocation.append(len(hits))
    worst = max(per_invocation) if per_invocation else 0
    r.append(say(
        "S3", "at most two combatants are rolled per invocation",
        [f"`roll_one` entries per invocation across the whole roll stage: "
         f"{per_invocation}",
         f"worst **{worst}**, bound **2**",
         "Counted at the routine's entry ADDRESS, not from a variable. The "
         "feasibility kept this budget in `tmp2`, which the generator "
         "clobbers, and one invocation sampled all eight -- 2,787 "
         "instructions against about 700. Nothing functional broke, which is "
         "why only a bound measured in execution could see it"],
        worst == 2 and len(per_invocation) >= 4))

    # ---- S4: eligibility, exhaustive over all flag values ------------------
    s = Sched(img, addr).setup([0] * CB_MAX, [0] * CB_MAX)
    bad_part = bad_sched = 0
    for f in range(256):
        s.put("cb_flags", f, 3)
        _a, _x, _y, c_part, _n = s.call("participates", x=3)
        _a, _x, _y, c_sched, _n = s.call("schedulable", x=3)
        want_part = bool(f & LIVE) and bool(f & ALIVE) and not (f & FLED)
        want_sched = want_part and not (f & ACTED) and not (f & REVIVED)
        if c_part != want_part:
            bad_part += 1
        if c_sched != want_sched:
            bad_sched += 1
    r.append(say(
        "S4", "eligibility keeps its six meanings independent",
        [f"flag values driven **256**; wrong `participates` verdicts "
         f"**{bad_part}**; wrong `schedulable` verdicts **{bad_sched}**",
         "LIVE, ENEMY, ALIVE, DEFEND, ACTED, FLED and REVIVED each mean one "
         "thing. **AN ABSENT SLOT HAS LIVE AND ALIVE BOTH CLEAR**, so the "
         "two checks are NOT independent on real data -- a feasibility "
         "control that bypassed LIVE alone changed nothing observable. "
         "Driving all 256 values is what separates them",
         "§8.3 also forbids inferring slot presence from a roster count, and "
         "nothing here reads one"],
        bad_part == 0 and bad_sched == 0))

    # ---- S5: the compact order ---------------------------------------------
    # **ACTED IS PER-ROUND AND `do_init` CLEARS IT, so a slot carrying it
    # into a new round is NOT excluded** -- the first version of this fixture
    # expected slot 7 to be absent from the order and the scheduler was
    # right: `and #<~(CB_F_ACTED | CB_F_REVIVED)` is the round boundary doing
    # exactly what §9.2 requires. FLED and slot absence are the persistent
    # exclusions; the within-round ACTED exclusion is checked below and
    # exhaustively in S4.
    flags = [LIVE | ALIVE, 0, LIVE | ALIVE, LIVE | ALIVE | FLED,
             LIVE | ENEMY | ALIVE, LIVE | ENEMY | ALIVE, 0,
             LIVE | ENEMY | ALIVE | ACTED]
    s = Sched(img, addr).setup(flags, [90, 0, 70, 70, 120, 35, 0, 200])
    for _ in range(40):
        if s.stage >= ST_SELECT:
            break
        s.invoke()
    order = [s.g("cb_order", i) for i in range(CB_MAX)]
    persistent = [i for i in range(CB_MAX)
                  if (flags[i] & (LIVE | ALIVE)) == (LIVE | ALIVE)
                  and not flags[i] & FLED]
    expect = sorted(persistent,
                    key=lambda i: (-s.g("cb_init", i), -s.g("cb_tie", i), i))
    filled = [v for v in order if v != CB_EMPTY]
    keys = [(s.g("cb_init", v), s.g("cb_tie", v), v) for v in filled]
    strictly = all((keys[i][0], keys[i][1], -keys[i][2])
                   > (keys[i + 1][0], keys[i + 1][1], -keys[i + 1][2])
                   for i in range(len(keys) - 1))

    # the WITHIN-round exclusion: mark one of the order's own entries ACTED
    # and confirm `do_select` skips it rather than publishing it again.
    victim = filled[1]
    s.put("cb_flags", s.g("cb_flags", victim) | ACTED, victim)
    s.put("cb_turn", ST_SELECT)
    s.put("act_actor", CB_EMPTY)
    s.put("anm_subject", CB_EMPTY)
    published = []
    for _ in range(CB_MAX + 2):
        if s.g("cb_turn") >= ST_ACTIVE:
            s.publish_completion()
            s.put("cb_turn", (s.g("cb_turn") & 0x0F) | ST_SELECT)
        s.call("cb_schedule")
        a = s.g("act_actor")
        if a != CB_EMPTY:
            published.append(a)
    skipped = victim not in published

    r.append(say(
        "S5", "the compact order holds eligible indices only, strictly "
              "ordered",
        [f"population: slots 1 and 6 absent, slot 3 FLED, slot 7 carrying a "
         f"stale ACTED -- eligible after the round boundary {sorted(expect)}",
         f"`cb_order` = {order}",
         f"entries filled **{len(filled)}**, expected **{len(expect)}**; "
         f"order matches the comparator: **{filled == expect}**",
         f"the sort keys descend strictly on (initiative, tie, -slot): "
         f"**{strictly}** -- {keys}",
         f"slot 7's stale ACTED did NOT exclude it, because `do_init` clears "
         f"ACTED and REVIVED at the round boundary -- that is §9.2's "
         f"contract, not a leak",
         f"and the WITHIN-round exclusion holds: slot {victim} marked ACTED "
         f"mid-round was skipped by `do_select` "
         f"(**{'skipped' if skipped else 'PUBLISHED AGAIN'}**), published "
         f"order {published}",
         "Unused entries stay at the $FF sentinel, and ties are NOT "
         "rerolled: the full-byte tie key breaks them and the slot index "
         "breaks the tie key"],
        filled == expect and strictly and skipped
        and all(v == CB_EMPTY for v in order[len(filled):])))

    # ---- S6: invalid order entries -----------------------------------------
    escapes = []
    for bad in list(range(CB_MAX, 0xFF, 7)) + [0xFE]:
        s = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [60] * CB_MAX)
        s.put("cb_turn", ST_SELECT)
        for i in range(CB_MAX):
            s.put("cb_order", bad, i)
        s.put("act_actor", CB_EMPTY)
        s.call("cb_schedule")
        a = s.g("act_actor")
        if a != CB_EMPTY and a >= CB_MAX:
            escapes.append((bad, a))
    r.append(say(
        "S6", "an invalid order entry publishes no actor and indexes nothing",
        [f"invalid entries driven **{len(list(range(CB_MAX, 0xFF, 7))) + 1}** "
         f"across $08-$FE; invalid actors published **{len(escapes)}** "
         f"{escapes if escapes else ''}",
         "$00-$07 are valid indices, $FF is the end-of-order sentinel and "
         "$08-$FE are invalid. `do_select`'s `cmp #CB_MAX / bcs round_done` "
         "treats BOTH the sentinel and an invalid entry as the end of the "
         "round, which is bounded and introduces no victory or defeat "
         "processing -- §8.5",
         "An invalid entry reaching `act_actor` would then reach `bt_actor` "
         "and index `pty_id`, `bt_pose` and the name highlight, all four "
         "entries long"],
        not escapes))

    # ---- S7: one permitted turn per round, by round and by actor -----------
    s = Sched(img, addr).setup(
        [LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE] * 4,
        [90, 80, 70, 60, 120, 110, 100, 50])
    ledger = {}
    for _ in range(4000):
        if len(ledger) >= 4 and all(len(v) >= 8 for v in ledger.values()):
            break
        if not s.invoke():
            s.publish_completion()               # bank 4's claim
            s.put("cb_turn", (s.g("cb_turn") & 0x0F) | ST_SELECT)
            continue
        a = s.g("act_actor")
        if a != CB_EMPTY and s.stage == ST_ACTIVE:
            ledger.setdefault(s.g("cb_round"), []).append(a)
    whole = {rd: v for rd, v in ledger.items() if len(v) == CB_MAX}
    dupes = {rd: v for rd, v in whole.items() if len(set(v)) != len(v)}
    missing = {rd: sorted(set(range(CB_MAX)) - set(v))
               for rd, v in whole.items() if set(v) != set(range(CB_MAX))}
    r.append(say(
        "S7", "each eligible combatant takes exactly one turn per round",
        [f"rounds observed **{len(ledger)}**, of which complete "
         f"**{len(whole)}**: "
         f"{ {rd: v for rd, v in sorted(whole.items())} }",
         f"rounds with a duplicate consumption **{len(dupes)}** "
         f"{dupes if dupes else ''}",
         f"rounds missing an eligible combatant **{len(missing)}** "
         f"{missing if missing else ''}",
         "**RECORDED BY ROUND AND BY ACTOR, NOT AS A UNION** -- §13.2. A "
         "cursor that failed to advance would cover the whole set by "
         "revisiting one combatant, and a union cannot tell the two apart. "
         "Only rounds a boundary both opened and closed are judged"],
        len(whole) >= 2 and not dupes and not missing))

    # ---- S8: the empty-population hold -------------------------------------
    s = Sched(img, addr).setup([LIVE | ALIVE] * 4 + [0] * 4, [90] * CB_MAX)
    before_state = s.state()
    rounds, actors = set(), set()
    for _ in range(200):
        s.invoke()
        rounds.add(s.g("cb_round"))
        actors.add(s.g("act_actor"))
    r.append(say(
        "S8", "an empty enemy side holds, bounded, consuming no RNG",
        [f"200 invocations with no living enemy: stage "
         f"{STAGE.get(s.stage)}, actors published {sorted(actors)}, round "
         f"values seen {sorted(rounds)}",
         f"`rng_state` unchanged across the hold: "
         f"**{s.state() == before_state}**",
         "The hold publishes `$FF` and nothing else, does not reinitialize "
         "the round repeatedly -- `cb_round` never advances -- and consumes "
         "no generator work. **IT IS NOT VICTORY**: §9.6 forbids victory and "
         "defeat, and normal exhaustion of a completed round is a different "
         "state that returns to ROUND_INIT with a living opponent"],
        actors == {CB_EMPTY} and len(rounds) == 1
        and s.state() == before_state))

    print("  RESULTS")
    print(f"    {sum(1 for x in r if x)} of {len(r)} checks pass")
    return 0 if all(bool(x) for x in r) else 1


if __name__ == "__main__":
    raise SystemExit(main())
