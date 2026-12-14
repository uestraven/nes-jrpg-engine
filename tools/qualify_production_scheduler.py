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

    # ---- S12: unsafe publication, driven DIRECTLY and placed EARLY --------
    # **IT HAS TO RUN BEFORE ANY FULL-ROUND DRIVE.** With both order-index
    # bounds removed the round machine does not terminate, so S5 raises and
    # S6 -- which carries the invalid-index assertions -- is never reached.
    # Measured: `cb_schedule did not return` at S5 while the condition NC25
    # is about was plainly present. This drive sets the stage, fills the
    # order with one invalid value and makes a SINGLE invocation, so it
    # executes whatever a later drive would do.
    unsafe = []
    for bad in (0x08, 0x5A, 0xFE, CB_EMPTY):
        s = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [60] * CB_MAX)
        s.put("cb_turn", ST_SELECT)
        for i in range(CB_MAX):
            s.put("cb_order", bad, i)
        s.put("act_actor", CB_EMPTY)
        s.put("anm_subject", CB_EMPTY)
        try:
            s.call("cb_schedule")
        except AssertionError:
            unsafe.append((bad, "cb_schedule did not return"))
            continue
        a_ = s.g("act_actor")
        order_now = [s.g("cb_order", i) for i in range(CB_MAX)]
        if a_ == CB_EMPTY:
            continue
        if a_ >= CB_MAX:
            unsafe.append((bad, f"out-of-range actor ${a_:02X}"))
        elif a_ not in order_now:
            unsafe.append((bad, f"actor ${a_:02X} published from beyond the "
                                f"order"))
    r.append(say(
        "S12", "an invalid order index publishes no actor and reads nothing "
               "beyond the order",
        [f"entries driven: $08, $5A, $FE and the $FF sentinel, each filling "
         f"all eight positions, one invocation apiece",
         f"unsafe publications **{len(unsafe)}** {unsafe if unsafe else ''}",
         "An unsafe publication is an out-of-range actor OR an in-range one "
         "that is not among the order's own eight entries -- the second is "
         "the case an 'invalid actor' count is blind to, and it is what "
         "removing BOTH bounds produces: measured, actor $00 published while "
         "every entry was $08",
         "`do_select` bounds the index twice, and removing either alone "
         "cannot reach this condition"],
        not unsafe))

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
    # **NO ENTRY MAY APPEAR TWICE.** Order membership equal to the eligible
    # SET does not exclude a duplicate -- a sorted comparison of a list with
    # a repeat against a set would differ in length only, which is why this
    # is asserted explicitly. 022-E.3 §4 B3 wants duplicate-order prevention
    # discriminated separately from bounded execution.
    dupes = sorted({v for v in filled if filled.count(v) > 1})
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
         f"entries appearing more than once **{dupes}**",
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
        filled == expect and strictly and skipped and not dupes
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
        order_now = [s.g("cb_order", i) for i in range(CB_MAX)]
        if a != CB_EMPTY and a >= CB_MAX:
            escapes.append((bad, a, "out-of-range actor"))
        # **AND THE ACTOR MUST COME FROM INSIDE THE ORDER.** With BOTH index
        # bounds removed the cursor walks past `cb_order`'s eight bytes and
        # reads whatever follows, which can be a VALID-LOOKING index -- so a
        # published actor that is in range but is not one of the eight entries
        # is still unsafe access, and an "invalid actor" count alone is blind
        # to it. Measured: NC25 published actor 0 from beyond the array while
        # every entry was $08.
        elif a != CB_EMPTY and a not in order_now:
            escapes.append((bad, a, "published from beyond the order"))
    # **AND THE ROUND MUST END AT A SENTINEL.** NC29 removes `do_select`'s
    # `bcs round_done`, so the cursor walks past the end instead of returning
    # to ROUND_INIT -- no invalid actor is published, so a
    # publication-only oracle is blind to it.
    s = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [60] * CB_MAX)
    s.put("cb_turn", ST_SELECT)
    for i in range(CB_MAX):
        s.put("cb_order", CB_EMPTY, i)
    s.put("act_actor", CB_EMPTY)
    s.call("cb_schedule")
    ended = s.stage == ST_INIT and s.g("act_actor") == CB_EMPTY
    escapes.append(("sentinel order did not end the round", s.g("cb_turn"))
                   if not ended else None)
    escapes = [e for e in escapes if e]
    r.append(say(
        "S6", "an invalid order entry publishes no actor and indexes nothing",
        [f"invalid entries driven **{len(list(range(CB_MAX, 0xFF, 7))) + 1}** "
         f"across $08-$FE; unsafe publications **{len(escapes)}** "
         f"{escapes[:4] if escapes else ''}",
         "an unsafe publication is an out-of-range actor OR an in-range one "
         "that is not among the order's own eight entries",
         "$00-$07 are valid indices, $FF is the end-of-order sentinel and "
         "$08-$FE are invalid. `do_select`'s `cmp #CB_MAX / bcs round_done` "
         "treats BOTH the sentinel and an invalid entry as the end of the "
         "round, which is bounded and introduces no victory or defeat "
         "processing -- §8.5",
         f"a wholly sentinel-filled order returned the stage to ROUND_INIT "
         f"with no actor published: **{ended}** (cb_turn "
         f"${s.g('cb_turn'):02X})",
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

    # ---- S9: ties, where the tie key and then the slot must decide --------
    # **S5's FIXTURE HAS DISTINCT INITIATIVES, SO IT NEVER EXERCISES THE TIE
    # PATH.** NC04 (the tie comparison dropped) and NC23 (a stale sort cursor)
    # both applied cleanly to the production module and S5 did not notice --
    # not because the oracle is weak but because nothing in that population
    # ties. Equal agilities and a stub serving one byte force exact ties.
    s = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [100] * CB_MAX)
    s.stub_generator()
    s.bus.mem[SEQ_BUF:SEQ_BUF + 64] = bytes([7]) * 64
    s.bus.mem[SEQ_IDX] = 0
    for _ in range(40):
        if s.stage >= ST_SELECT:
            break
        s.bus.mem[SEQ_IDX] = 0
        s.invoke()
    order9 = [s.g("cb_order", i) for i in range(CB_MAX)]
    filled9 = [v for v in order9 if v != CB_EMPTY]
    inits = [s.g("cb_init", v) for v in filled9]
    ties = [s.g("cb_tie", v) for v in filled9]
    all_tied = len(set(inits)) == 1
    keys9 = list(zip(inits, ties, filled9))
    strict9 = all((keys9[i][0], keys9[i][1], -keys9[i][2])
                  > (keys9[i + 1][0], keys9[i + 1][1], -keys9[i + 1][2])
                  for i in range(len(keys9) - 1))
    r.append(say(
        "S9", "an exact initiative tie is broken by the tie key, then the slot",
        [f"every agility 100 and every raw byte $07: initiatives "
         f"{inits} -- all equal **{all_tied}**",
         f"tie keys {ties}; order {order9}",
         f"strictly descending on (tie, -slot): **{strict9}**",
         "The tie key is a FULL BYTE from the generator and is never "
         "rerolled; where two combatants share it the LOWER SLOT comes "
         "first. S5's population has distinct initiatives, so this is the "
         "only check that reaches the comparison at all"],
        all_tied and strict9 and len(filled9) == CB_MAX))

    # ---- S10: holes, a KO slot, and mid-round ineligibility ---------------
    # NC06 (a sparse slot skipped), NC08 (a KO combatant selected), NC05
    # (duplicate insertion), NC11 (premature round completion) and NC29 (the
    # empty-order early return removed) all need a population S7's does not
    # have: holes, a dead slot, and an entry that becomes ineligible AFTER
    # the order was built.
    flags10 = [LIVE | ALIVE, 0, LIVE | ALIVE, LIVE,            # slot 3: KO
               LIVE | ENEMY | ALIVE, 0, LIVE | ENEMY | ALIVE,
               LIVE | ENEMY]                                    # slot 7: KO
    s = Sched(img, addr).setup(flags10, [90, 0, 70, 60, 120, 0, 100, 50])
    eligible10 = [i for i in range(CB_MAX)
                  if (flags10[i] & (LIVE | ALIVE)) == (LIVE | ALIVE)]
    for _ in range(60):
        if s.stage >= ST_SELECT:
            break
        s.invoke()
    order10 = [s.g("cb_order", i) for i in range(CB_MAX)]
    filled10 = sorted(v for v in order10 if v != CB_EMPTY)
    # make one ORDERED entry ineligible mid-round and require the rest to act
    victim = [v for v in order10 if v != CB_EMPTY][1]
    s.put("cb_flags", s.g("cb_flags", victim) | ACTED, victim)
    s.put("cb_turn", ST_SELECT)
    s.put("act_actor", CB_EMPTY)
    s.put("anm_subject", CB_EMPTY)
    acted10 = []
    round10 = s.g("cb_round")
    for _ in range(CB_MAX * 3):
        if s.g("cb_turn") >= ST_ACTIVE:
            s.publish_completion()
            s.put("cb_turn", (s.g("cb_turn") & 0x0F) | ST_SELECT)
        s.call("cb_schedule")
        # **ONLY THIS ROUND COUNTS.** When the order is exhausted `do_select`
        # returns to ROUND_INIT and `do_init` CLEARS every ACTED bit, so the
        # victim is legitimately published again in the NEXT round -- which
        # the first version of this check counted as a failure to skip it.
        if s.g("cb_round") != round10 or s.stage == ST_INIT:
            break
        a_ = s.g("act_actor")
        if a_ != CB_EMPTY and a_ not in acted10:
            acted10.append(a_)
    # **EVERY ELIGIBLE SLOT MUST HAVE BEEN ROLLED, NOT MERELY ORDERED.**
    # NC06 advances the roll cursor TWICE past a hole, so a slot next to one
    # is never sampled and keeps `cb_init` 0 -- and it is still ORDERED,
    # because `build_order` reads `schedulable` rather than the initiative.
    # Membership alone is therefore blind to it.
    rolled10 = {i: s.g("cb_init", i) for i in eligible10}
    unrolled10 = [i for i, v in rolled10.items() if v == 0]
    expect10 = [v for v in order10 if v != CB_EMPTY and v != victim]
    r.append(say(
        "S10", "holes, a KO slot and mid-round ineligibility",
        [f"population: slots 1 and 5 absent, slots 3 and 7 LIVE but not "
         f"ALIVE -- eligible {eligible10}",
         f"order {order10}; eligible entries present **{filled10}**, "
         f"expected **{eligible10}**",
         f"slot {victim} made ineligible after the order was built; actors "
         f"published afterwards {acted10}, expected {expect10}",
         f"duplicates among them **{len(acted10) - len(set(acted10))}**",
         f"initiative drawn for every eligible slot: {rolled10}; slots left "
         f"UNROLLED **{unrolled10}**",
         "A KO slot must never be ordered, a hole must not be skipped past, "
         "and an entry that becomes ineligible must be SKIPPED rather than "
         "ending the round"],
        filled10 == eligible10 and victim not in acted10
        and sorted(acted10) == sorted(expect10)
        and len(acted10) == len(set(acted10)) and not unrolled10))

    # ---- S11: a stale or foreign completion claim is refused -------------
    # **S7 CANNOT SEE A COLLAPSED WITNESS.** Its driver publishes
    # `anm_subject = act_actor`, so the comparison always matches and
    # removing it changes nothing -- measured, NC26 applied and S7 passed.
    # The condition needs a claim for a DIFFERENT actor.
    s = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [90] * CB_MAX)
    for _ in range(40):
        if s.stage == ST_ACTIVE:
            break
        s.invoke()
    owner = s.g("act_actor")
    foreign = next(i for i in range(CB_MAX) if i != owner)
    s.put("anm_subject", foreign)              # a claim for someone else
    s.put("cb_turn", (s.g("cb_turn") & 0x0F) | ST_SELECT)
    s.call("cb_schedule")
    owner_acted = bool(s.g("cb_flags", owner) & ACTED)
    foreign_acted = bool(s.g("cb_flags", foreign) & ACTED)
    # and the legitimate claim must still be honoured
    s2 = Sched(img, addr).setup([LIVE | ALIVE] * CB_MAX, [90] * CB_MAX)
    for _ in range(40):
        if s2.stage == ST_ACTIVE:
            break
        s2.invoke()
    own2 = s2.g("act_actor")
    s2.publish_completion()
    s2.put("cb_turn", (s2.g("cb_turn") & 0x0F) | ST_SELECT)
    s2.call("cb_schedule")
    legit = bool(s2.g("cb_flags", own2) & ACTED)
    r.append(say(
        "S11", "a completion claim for another actor consumes no turn",
        [f"actor {owner} owned the turn and `anm_subject` was forged to "
         f"{foreign}: actor {owner} marked ACTED **{owner_acted}**, actor "
         f"{foreign} marked ACTED **{foreign_acted}**",
         f"the legitimate claim is still honoured: actor {own2} marked ACTED "
         f"**{legit}**",
         "`complete_turn` compares `act_actor` against `anm_subject` and "
         "rejects a mismatch rather than migrating it -- and the second half "
         "is what stops this passing on a build that consumes NOTHING"],
        not owner_acted and not foreign_acted and legit))

    print("  RESULTS")
    print(f"    {sum(1 for x in r if x)} of {len(r)} checks pass")
    return 0 if all(bool(x) for x in r) else 1


if __name__ == "__main__":
    raise SystemExit(main())
