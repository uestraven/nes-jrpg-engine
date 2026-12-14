#!/usr/bin/env python3
"""M2-F.2 E.1-H / 022-E.1 interim disposition §3 -- COMPLETION-EVENT FRESHNESS.

§3 requires the publication, phase-ownership, consumption and invalidation
contract be established through the ACTUAL presentation and scheduler
transitions, and that a completion from an earlier playback be shown unable to
consume a later turn of the same actor -- or, where that is structurally
impossible, proved so through transition ownership and executed boundary
coverage.

**THE PRESENTATION IS EXECUTED CODE HERE, NOT A HOST WRITING BYTES.** That is
the whole correction. The earlier functional driver played bank 4's part from
Python, which let it write `act_actor` -- a field bank 4 does not own and
cannot write -- and so manufactured a "stale completion" that the real
architecture cannot produce. `cb_present` in the prototype has bank 4's
authority and no more.

A FRAME IS `cb_present` THEN `cb_schedule`, in that order, because the scene
runs before its far call to the scheduler.

**THE ELEVEN FIXTURES BELOW ARE DERIVED FROM THE CONTRACT, NOT TRANSCRIBED
FROM §13.2.** Assignment 022-E's §13.2 enumeration is not recorded in this
repository, so these eleven are derived from the four contract elements §3
names and must be RECONCILED against the assignment's list before E.1-H is
claimed complete. Any §13.2 fixture absent here is outstanding.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402

PRES_IDLE, PRES_PLAYING = 0, 1
BT_PHASE_MENU, BT_PHASE_ANIM = 0, 2
PAD_A, PAD_B, PAD_SELECT, PAD_START = 0x80, 0x40, 0x20, 0x10
LIVE, ENEMY, ALIVE, ACTED = D.LIVE, D.ENEMY, D.ALIVE, D.ACTED
EMPTY = D.EMPTY
AGIS = [90, 70, 50, 30, 80, 60, 40, 20]


class Battle(D.Sched):
    """A battle frame: the presentation runs, then the scheduler."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        base = self.addr_of_cmb()
        self.PRES_STATE = base + 6
        self.PRES_ACTOR = base + 7
        self.PRES_LEFT = base + 8
        self.PRES_LEFT = base + 8
        self.BT_FLAGS = base + 14
        self.BT_PHASE = base + 15
        self.PAD_CUR = base + 16
        self.PAD_PREV = base + 17
        self.IN_ACCEPT = base + 18
        self.IN_DISCARD = base + 19
        self.bus.mem[self.PRES_STATE] = PRES_IDLE
        self.bus.mem[self.PRES_ACTOR] = EMPTY
        self.bus.mem[self.BT_PHASE] = BT_PHASE_MENU
        self.publications = []
        self.episodes = []
        self.consumptions = []
        #: F13 -- every frame-boundary observation of `cb_order` must be
        #: either untouched sentinels or a COMPLETE order. A partial order
        #: becoming visible is the defect; sampling only at the stage
        #: transition would never see one.
        self.order_states = []
        self.partial_orders = []

    def addr_of_cmb(self):
        """`cmb_a`, read from the link rather than hard-coded.

        A second copy of the address is a second place for it to be wrong,
        and the state-overlap control moves it.
        """
        return D.CB_FLAGS + 0x60

    def call(self, pc):
        cpu, bus = self.cpu, self.bus
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = pc
        cpu.p = D.cpu_mod.FLAG_U
        cpu.a = cpu.x = cpu.y = 0x5A
        for _ in range(200000):
            cpu.step()
            if cpu.pc == 0xFFFF:
                return bool(cpu.p & 1)
        raise AssertionError(f"routine at ${pc:04X} did not return")

    def frame(self, n=None, pad=None):
        """One battle frame: input, presentation, scheduler -- in that order.

        **THE ORDER IS THE ENGINE'S.** Input is polled, the scene acts on it,
        and the scene far-calls the scheduler. Running the scheduler first
        would let a turn be selected and consumed in the same frame the input
        that chose it arrived, which no real frame can do.
        """
        if pad is None:
            # auto-confirm: produce an A edge on the first interactive frame
            # of each actor, and nothing otherwise.
            interactive = (self.stage == 0x40
                           and self.u8(D.ACT_ACTOR) < 4
                           and self.u8(self.BT_PHASE) != BT_PHASE_ANIM)
            pad = PAD_A if (interactive and self.u8(self.PAD_PREV) == 0) else 0
        self.bus.mem[self.PAD_CUR] = pad
        self.call(self.addr["cb_input"])
        pre_state = self.u8(self.PRES_STATE)
        pre_subject = self.u8(D.ANM_SUBJECT)
        pre_stage = self.stage
        pre_actor = self.u8(D.ACT_ACTOR)
        pre_flags = [self.u8(D.CB_FLAGS + i) for i in range(8)]

        self.call(self.addr["cb_present"])

        # a publication is the presentation's playing -> idle transition
        if pre_state == PRES_PLAYING and self.u8(self.PRES_STATE) == PRES_IDLE:
            self.publications.append(
                dict(frame=n, actor=self.u8(D.ANM_SUBJECT),
                     round=self.u8(D.CB_ROUND), act_actor=pre_actor))
        # an episode begins when the presentation picks the actor up
        if pre_state == PRES_IDLE and self.u8(self.PRES_STATE) == PRES_PLAYING:
            self.episodes.append(
                dict(frame=n, actor=self.u8(self.PRES_ACTOR),
                     round=self.u8(D.CB_ROUND)))

        if self.u8(D.CB_TURN) < 0x40:
            self.call(self.addr["cb_schedule"])

        self.observe_order()
        post_flags = [self.u8(D.CB_FLAGS + i) for i in range(8)]
        for i in range(8):
            if not (pre_flags[i] & ACTED) and (post_flags[i] & ACTED):
                self.consumptions.append(
                    dict(frame=n, actor=i, round=self.u8(D.CB_ROUND),
                         stage=pre_stage, subject=pre_subject))
        return self

    def run(self, frames):
        for n in range(frames):
            self.frame(n)
        return self


    def observe_order(self):
        """Classify `cb_order` as it stands at this frame boundary."""
        order = [self.u8(D.CB_ORDER + i) for i in range(8)]
        empty = sum(1 for v in order if v == EMPTY)
        real = [v for v in order if v != EMPTY]
        if empty == 8:
            self.order_states.append("sentinels")
            return
        # a complete order: the sentinels, if any, are a SUFFIX, and the real
        # entries are distinct and sorted by (-initiative, -tie, slot)
        suffix = order[len(real):] == [EMPTY] * empty
        distinct = len(set(real)) == len(real)
        init = [self.u8(D.CB_INIT + i) for i in range(8)]
        tie = [self.u8(D.CB_TIE + i) for i in range(8)]
        want = sorted(real, key=lambda i: (-init[i], -tie[i], i))
        if suffix and distinct and real == want:
            self.order_states.append("complete")
        else:
            self.order_states.append("PARTIAL")
            self.partial_orders.append(
                dict(order=order, stage=self.stage, init=init, tie=tie))


def fresh(img, addr, flags=None, agis=None, seed=0x2C9EA17B):
    flags = flags or ([LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE] * 4)
    return Battle(img, addr, flags, agis or AGIS, seed=seed)


def main():
    img, addr = D.build()
    problems = []
    results = []

    def check(n, title, ok, detail):
        results.append((n, title, ok))
        print(f"  F{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"F{n:02d} {title}: {detail}")

    print("M2-F.2 E.1-H -- COMPLETION-EVENT FRESHNESS, ELEVEN FIXTURES")
    print("=" * 78)
    print()
    print("  A frame is `cb_present` then `cb_schedule`. The presentation's")
    print("  entire authority is `anm_subject` and the stage nibble; it never")
    print("  writes `act_actor`, never sets an ACTED bit, never moves the")
    print("  cursor.")
    print()

    # ---- 1 ----
    b = fresh(img, addr)
    for _ in range(12):
        if b.stage >= 0x40:
            break
        b.frame()
    pubs_before_active = len(b.publications)
    cons = len(b.consumptions)
    check(1, "no publication without an active playback",
          pubs_before_active == 0 and cons == 0,
          f"{pubs_before_active} publications and {cons} consumptions across "
          f"the INIT/ROLL/SORT stages, where the presentation is idle")

    # ---- 2 ----
    b = fresh(img, addr).run(60)
    per_episode = len(b.publications), len(b.episodes)
    check(2, "exactly one publication per playback episode",
          len(b.publications) == len(b.episodes) and len(b.episodes) > 0,
          f"{len(b.episodes)} episodes produced {len(b.publications)} "
          f"publications over 60 frames")

    # ---- 3 ----
    mismatched = [p for p in b.publications if p["actor"] != p["act_actor"]]
    check(3, "a publication names the actor the scheduler published",
          not mismatched and len(b.publications) > 0,
          f"{len(b.publications)} publications, {len(mismatched)} naming an "
          f"actor other than the live `act_actor`")

    # ---- 4 ----
    b2 = fresh(img, addr)
    for _ in range(80):
        b2.frame()
        if b2.consumptions:
            break
    cleared = (b2.u8(D.ACT_ACTOR), b2.u8(D.ANM_SUBJECT))
    # the scheduler selects the next actor in the same invocation, so the
    # observable is that the SUBJECT is cleared and not left matching.
    check(4, "consumption clears the claim",
          b2.u8(D.ANM_SUBJECT) == EMPTY and len(b2.consumptions) == 1,
          f"after the first consumption anm_subject = "
          f"${cleared[1]:02X} and act_actor = ${cleared[0]:02X} "
          f"(the next actor, selected in the same invocation)")

    # ---- 5 ----
    b3 = fresh(img, addr)
    for _ in range(80):
        b3.frame()
        if b3.consumptions:
            break
    done_actor = b3.consumptions[0]["actor"]
    before = [b3.u8(D.CB_FLAGS + i) for i in range(8)]
    # the presentation re-publishes its last actor: the only forgery it can
    # physically make, since `anm_subject` is the one byte it owns.
    b3.bus.mem[D.ANM_SUBJECT] = done_actor
    b3.bus.mem[D.CB_TURN] = 0x30 | b3.cursor
    b3.call(addr["cb_schedule"])
    after = [b3.u8(D.CB_FLAGS + i) for i in range(8)]
    check(5, "a duplicate claim for a consumed actor consumes nothing",
          before == after,
          f"re-publishing actor {done_actor} after its turn was consumed "
          f"changed {sum(1 for i in range(8) if before[i] != after[i])} flag "
          f"bytes")

    # ---- 6 ----
    b4 = fresh(img, addr)
    b4.frame()                                   # INIT -> ROLL
    before = [b4.u8(D.CB_FLAGS + i) for i in range(8)]
    turn_before = b4.u8(D.CB_TURN)
    b4.bus.mem[D.ANM_SUBJECT] = 0                # a claim with no episode
    b4.bus.mem[D.CB_TURN] = 0x30 | 0
    b4.call(addr["cb_schedule"])
    after = [b4.u8(D.CB_FLAGS + i) for i in range(8)]
    # act_actor is $FF during construction, so the comparison cannot match
    check(6, "a claim injected during construction consumes nothing",
          before == after,
          f"at stage ${turn_before:02X} with act_actor = $FF, a forged claim "
          f"for actor 0 changed "
          f"{sum(1 for i in range(8) if before[i] != after[i])} flag bytes")

    # ---- 7 ----
    b5 = fresh(img, addr)
    for _ in range(80):
        b5.frame()
        if b5.stage >= 0x40 and b5.u8(b5.PRES_STATE) == PRES_PLAYING:
            break
    live_actor = b5.u8(D.ACT_ACTOR)
    other = next(i for i in range(8) if i != live_actor)
    before = [b5.u8(D.CB_FLAGS + i) for i in range(8)]
    b5.bus.mem[D.ANM_SUBJECT] = other
    b5.bus.mem[D.CB_TURN] = 0x30 | b5.cursor
    b5.call(addr["cb_schedule"])
    after = [b5.u8(D.CB_FLAGS + i) for i in range(8)]
    host_ok = before == after
    # ---- 7b: the same forgery made BY THE PRESENTATION ----
    # **THE HOST VERSION ALONE DOES NOT TEST OWNERSHIP.** Writing
    # `anm_subject` from Python exercises `complete_turn`'s comparison, but it
    # never involves the presentation at all -- so a presentation that ALSO
    # wrote `act_actor` would pass it. Control `presowner` proved exactly
    # that: it reported NOT PROVEN because on the normal path the extra write
    # stores the value `act_actor` already holds, and nothing in eleven
    # fixtures could see it. The forgery has to be driven THROUGH the
    # presentation to make ownership load bearing.
    b5b = fresh(img, addr)
    for _ in range(200):
        b5b.frame()
        if b5b.stage == 0x30 and b5b.u8(b5b.PRES_STATE) == PRES_IDLE:
            break
    ghost = next((i for i in range(8)
                  if not (b5b.u8(D.CB_FLAGS + i) & ACTED)
                  and (b5b.u8(D.CB_FLAGS + i) & ALIVE)), None)
    pres_ok, ghost_detail = True, "no un-acted slot available"
    if ghost is not None:
        # a presentation that believes it finished an episode for `ghost`,
        # while the scheduler has selected nobody. The ONLY thing standing
        # between this and a free turn is that it cannot write `act_actor`.
        b5b.bus.mem[b5b.PRES_ACTOR] = ghost
        b5b.bus.mem[b5b.PRES_LEFT] = 1
        b5b.bus.mem[b5b.PRES_STATE] = PRES_PLAYING
        pre = [b5b.u8(D.CB_FLAGS + i) for i in range(8)]
        pre_actor = b5b.u8(D.ACT_ACTOR)
        b5b.frame()
        post = [b5b.u8(D.CB_FLAGS + i) for i in range(8)]
        pres_ok = not (post[ghost] & ACTED) or (pre[ghost] & ACTED)
        ghost_detail = (f"a presentation publishing for un-acted slot "
                        f"{ghost} while act_actor = ${pre_actor:02X} "
                        f"{'granted' if not pres_ok else 'was refused'} it a "
                        f"turn it was never selected for")
    check(7, "a claim naming a different actor is rejected, whoever makes it",
          host_ok and pres_ok,
          f"host forgery: live actor {live_actor}, claim for {other}, "
          f"{sum(1 for i in range(8) if before[i] != after[i])} flag bytes "
          f"changed. presentation forgery: {ghost_detail}")

    # ---- 8 ----
    b6 = fresh(img, addr)
    crossings, dirty = 0, 0
    prev = b6.stage
    for n in range(600):
        b6.frame(n)
        if prev != 0x00 and b6.stage == 0x00:
            crossings += 1
            if b6.u8(b6.PRES_STATE) != PRES_IDLE:
                dirty += 1
        prev = b6.stage
    check(8, "no outstanding playback crosses a round boundary",
          crossings > 0 and dirty == 0,
          f"{crossings} round boundaries observed, {dirty} with the "
          f"presentation still playing. **THE STAGE-4 BLOCK IS WHY**: the "
          f"scheduler is not called at all while ACTIVE, so the round cannot "
          f"reach its end until every episode has published")

    # ---- 9 ----
    pub_rounds = {}
    early = []
    for p in b6.publications:
        pub_rounds.setdefault((p["round"], p["actor"]), 0)
        pub_rounds[(p["round"], p["actor"])] += 1
    for c in b6.consumptions:
        # a consumption must be matched by a publication in the SAME round
        if (c["round"], c["actor"]) not in pub_rounds and c["actor"] < 4:
            early.append(c)
    repeats = len(b6.consumptions) - len(
        {(c["round"], c["actor"]) for c in b6.consumptions})
    check(9, "the same actor acting in consecutive rounds is not consumed "
             "early",
          not early,
          f"{len(b6.consumptions)} consumptions over {crossings} rounds, every "
          f"party consumption matched to a publication in its own round; "
          f"{repeats} duplicate (round, actor) consumptions")

    # ---- 10 ----
    b7 = fresh(img, addr)
    for _ in range(80):
        b7.frame()
        if b7.stage >= 0x40 and b7.u8(b7.PRES_STATE) == PRES_PLAYING:
            break
    victim = b7.u8(D.ACT_ACTOR)
    b7.bus.mem[D.CB_FLAGS + victim] &= ~ALIVE & 0xFF   # dies mid-playback
    for _ in range(8):
        b7.frame()
    consumed_dead = any(c["actor"] == victim for c in b7.consumptions)
    published = any(p["actor"] == victim for p in b7.publications)
    # **`stage != $40` IS THE WRONG ORACLE AND THE FIRST VERSION USED IT.**
    # The stage is ACTIVE again as soon as the NEXT episode begins, which is
    # precisely what progress looks like -- so the fixture failed on a
    # correct implementation. What must hold is that the victim's episode
    # was released and the scheduler moved to a different actor.
    advanced = published and b7.u8(D.ACT_ACTOR) != victim
    check(10, "an actor incapacitated mid-playback still releases the stage",
          advanced,
          f"actor {victim} lost ALIVE during its episode; its publication "
          f"{'did' if published else 'did NOT'} release stage 4 and the "
          f"current actor is now ${b7.u8(D.ACT_ACTOR):02X}, not {victim}. "
          f"Its turn {'was' if consumed_dead else 'was not'} consumed -- "
          f"**the scheduler does not re-check eligibility at consumption, "
          f"only at selection**, which is recorded here, not asserted: "
          f"re-checking would strand the stage with a claim nothing can "
          f"consume")

    # ---- 11 ----
    b8 = fresh(img, addr).run(2400)
    pubs, eps = len(b8.publications), len(b8.episodes)
    unmatched = 0
    pending = []
    for ev in sorted(b8.episodes + b8.publications,
                     key=lambda e: (e["frame"] or 0)):
        if "act_actor" in ev:                       # a publication
            if not pending or pending[-1] != ev["actor"]:
                unmatched += 1
            else:
                pending.pop()
        else:
            pending.append(ev["actor"])
    rounds_seen = b8.u8(D.CB_ROUND)
    check(11, "freshness holds over repeated turns of the same actor",
          unmatched == 0 and abs(pubs - eps) <= 1 and pubs > 100,
          f"{rounds_seen} rounds, {eps} episodes, {pubs} publications, "
          f"{unmatched} publications not matching the episode immediately "
          f"preceding them")

    print("=" * 78)
    print("  F13 -- NO PARTIAL ORDER IS EVER OBSERVABLE")
    print()
    import collections as _c
    tally = _c.Counter(b8.order_states)
    print(f"     {len(b8.order_states):,} frame-boundary observations over "
          f"{rounds_seen} rounds:")
    for k in ("sentinels", "complete", "PARTIAL"):
        print(f"       {k:12s} {tally.get(k, 0):>7,}")
    partial_ok = tally.get("PARTIAL", 0) == 0 and tally["complete"] > 0 \
        and tally["sentinels"] > 0
    print(f"     -> {'PASS' if partial_ok else 'FAIL'}")
    if not partial_ok:
        problems.append(
            f"F13: {tally.get('PARTIAL', 0)} partial orders observed, "
            f"e.g. {b8.partial_orders[:1]}")
    print()
    print("     `do_sort` BUILDS AND SORTS IN ONE INVOCATION, which is what")
    print("     makes this hold at zero cost. Splitting construction from")
    print("     sorting across invocations would put a partial order in")
    print("     `cb_order` at a frame boundary, and `do_select` reads")
    print("     `cb_order` without knowing which it is looking at. **BOTH")
    print("     CLASSES MUST APPEAR**: a run that observed only sentinels")
    print("     would pass while never building an order at all.")
    print()
    print("=" * 78)
    print("  THE STRUCTURAL ARGUMENT, stated plainly")
    print()
    print("  A completion from an earlier playback cannot consume a later turn")
    print("  of the same actor, and the reason is OWNERSHIP plus the STAGE-4")
    print("  BLOCK, not a timestamp:")
    print()
    print("   1. `act_actor` is written only by the scheduler's selection and")
    print("      cleared only by its consumption. The presentation cannot")
    print("      write it, so it cannot make a claim match by moving the")
    print("      target.")
    print("   2. The presentation's only claim is `anm_subject`, and its only")
    print("      value is the actor of the episode it is finishing.")
    print("   3. A publication IS the playing -> idle transition, so there is")
    print("      exactly one per episode and no second edge to fire on.")
    print("   4. Stage 4 blocks the scheduler entirely, so a round cannot")
    print("      reach its end while an episode is unpublished -- F08, 0 of")
    print(f"      {crossings} boundaries dirty.")
    print("   5. Therefore an unconsumed publication cannot exist at the")
    print("      start of a later round, and a claim arriving later names an")
    print("      actor that is no longer current -- F07.")
    print()
    print("  **WHAT THIS DOES NOT PROVE.** It is a property of the modelled")
    print("  presentation, which has bank 4's authority by construction. If")
    print("  the shipped scene ever writes `act_actor`, publishes outside the")
    print("  playing -> idle edge, or runs the scheduler while a playback is")
    print("  outstanding, every step above fails. F16 and F18 remain BLOCKED")
    print("  and the production-side obligation is to hold bank 4 to exactly")
    print("  these three restrictions.")
    print()
    print("  **AND A ROUND NUMBER IS NOT AVAILABLE AS A FRESHNESS TOKEN.**")
    print("  `cb_round` is one byte and wraps at 256 (RNG accounting §4), so")
    print("  a design that compared round numbers would have a correctness")
    print("  boundary at 255 -> 0. The contract above needs no counter and")
    print("  no new storage.")
    print()
    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in results if ok)
    print(f"    {passed} of {len(results)} fixtures pass")
    if problems:
        for p_ in problems:
            print(f"    !! {p_}")
    print()
    print("    **ELEVEN FIXTURES RUN; §13.2's ELEVEN ARE NOT KNOWN TO BE")
    print("    THESE ELEVEN.** The assignment's enumeration is not recorded in")
    print("    this repository. Reconciliation is outstanding and E.1-H is NOT")
    print("    claimed complete.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
