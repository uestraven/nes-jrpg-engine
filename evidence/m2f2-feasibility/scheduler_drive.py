#!/usr/bin/env python3
"""M2-F.2 E.1-G / Q1-Q2: the scheduler driven through COMPLETE TRANSITIONS.

§7's Q1 requires the prototype exercise complete transitions rather than a
host calling component routines independently. This driver only ever calls
`cb_schedule` -- one invocation at a time, exactly as the dispatcher would --
and plays the presentation's part by publishing a completion the way bank 4
would.
"""
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
PLAN = REPO / "evidence" / "m2f2-planning"
sys.path.insert(0, str(REPO / "tools"))
from nesemu import cpu as cpu_mod                                  # noqa: E402

CA65 = "/home/paulcoh/.local/cc65-2.19/bin/ca65"
LD65 = "/home/paulcoh/.local/cc65-2.19/bin/ld65"
LOAD, STATE = 0x0200, 0x0100
# **ABOVE THE LINKED IMAGE, WHICH REACHES $0615.** See scheduler_e1g.s.
CB_FLAGS, CB_EAGI, CB_INIT, CB_TIE = 0x0A00, 0x0A10, 0x0A20, 0x0A28
CB_ORDER, CB_ROUND, CB_TURN = 0x0A30, 0x0A41, 0x0A42
ACT_ACTOR, ANM_SUBJECT = 0x0A43, 0x0A44
EMPTY = 0xFF
LIVE, ENEMY, ALIVE, ACTED, FLED, REVIVED = 1, 2, 4, 0x10, 0x20, 0x80
ST = {0x00: "ROUND_INIT", 0x10: "ROUND_ROLL", 0x20: "ROUND_SORT",
      0x30: "TURN_SELECT", 0x40: "ACTIVE"}

CFG = """MEMORY { RAM: start = $0200, size = $0E00, file = %O, fill = yes, fillval = $00; }
SEGMENTS {
  PLAN1: load = RAM, type = ro, optional = yes;
  PLAN2: load = RAM, type = ro, optional = yes;
  PLAN3: load = RAM, type = ro, optional = yes;
  PLAN4: load = RAM, type = ro, optional = yes;
  SCHED: load = RAM, type = ro;
}
"""


class Bus:
    def __init__(self, img):
        self.mem = bytearray(0x10000)
        self.mem[LOAD:LOAD + len(img)] = img

    def cpu_read(self, a):
        return self.mem[a]

    def cpu_write(self, a, v):
        self.mem[a] = v


def build():
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        objs = []
        for src in (HERE / "scheduler_e1g.s", PLAN / "rng_candidates.s"):
            o = d / (src.name + ".o")
            subprocess.run([CA65, "--cpu", "6502", "-g", "-t", "none",
                            "-o", str(o), str(src)], check=True,
                           capture_output=True)
            objs.append(str(o))
        cfg = d / "s.cfg"
        cfg.write_text(CFG)
        img, dbg = d / "s.bin", d / "s.dbg"
        subprocess.run([LD65, "-C", str(cfg), "-o", str(img),
                        "--dbgfile", str(dbg)] + objs, check=True,
                       capture_output=True)
        addr = {}
        for line in dbg.read_text().splitlines():
            if line.startswith("sym") and "type=lab" in line:
                m = re.search(r'name="([^"]+)".*?val=0x([0-9A-Fa-f]+)', line)
                if m:
                    addr.setdefault(m.group(1), int(m.group(2), 16))
        return img.read_bytes(), addr


class Sched:
    """One scheduler, driven only through `cb_schedule`."""

    def __init__(self, img, addr, flags, agis, seed=0x2C9EA17B):
        self.bus = Bus(img)
        self.cpu = cpu_mod.CPU(self.bus)
        self.addr = addr
        for i in range(8):
            self.bus.mem[CB_FLAGS + i] = flags[i]
            self.bus.mem[CB_EAGI + i] = agis[i]
            self.bus.mem[CB_INIT + i] = 0
            self.bus.mem[CB_TIE + i] = 0
            self.bus.mem[CB_ORDER + i] = EMPTY
        for i in range(4):
            self.bus.mem[STATE + i] = (seed >> (8 * i)) & 0xFF
        self.bus.mem[CB_TURN] = 0x00
        self.bus.mem[CB_ROUND] = 0
        self.bus.mem[ACT_ACTOR] = EMPTY
        self.bus.mem[ANM_SUBJECT] = EMPTY
        self.cycles = []

    def u8(self, a):
        return self.bus.mem[a]

    @property
    def stage(self):
        return self.u8(CB_TURN) & 0xF0

    @property
    def cursor(self):
        return self.u8(CB_TURN) & 0x0F

    def invoke(self):
        """One dispatcher crossing. -> (did_work, cycles)"""
        if self.u8(CB_TURN) >= 0x40:
            return False, 0           # the dispatcher would not call at all
        cpu, bus = self.cpu, self.bus
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = self.addr["cb_schedule"]
        cpu.p = cpu_mod.FLAG_U
        cpu.a = cpu.x = cpu.y = 0x5A      # poisoned: nothing may rely on them
        used = 0
        for _ in range(200000):
            used += cpu.step()
            if cpu.pc == 0xFFFF:
                self.cycles.append(used)
                return bool(cpu.p & 1), used
        raise AssertionError("cb_schedule did not return")

    def present_complete(self):
        """Bank 4's publication: claim the actor and request re-entry.

        **THIS IS ALL BANK 4 DOES.** It cannot set ACTED, cannot advance the
        cursor and cannot choose an actor; bank 5 validates the claim and
        decides whether anything is consumed.
        """
        self.bus.mem[ANM_SUBJECT] = self.u8(ACT_ACTOR)
        self.bus.mem[CB_TURN] = 0x30 | self.cursor


def run_round(s, limit=80):
    """Drive until the stage returns to ROUND_INIT. -> the acting order."""
    acted = []
    for _ in range(limit):
        if s.stage == 0x40:
            a = s.u8(ACT_ACTOR)
            assert a != EMPTY, "ACTIVE with no actor published"
            if a >= 4:
                # an enemy placeholder: the scheduler claimed it itself, so
                # the next invocation completes it. Release the stage.
                s.bus.mem[CB_TURN] = 0x30 | s.cursor
            else:
                s.present_complete()
            acted.append(a)
            continue
        did, _c = s.invoke()
        if s.stage == 0x00 and acted:
            break
    return acted


def main():
    img, addr = build()
    print("M2-F.2 E.1-G -- THE SCHEDULER, DRIVEN THROUGH COMPLETE TRANSITIONS")
    print("=" * 78)
    print()
    print("  The driver calls `cb_schedule` and nothing else. The")
    print("  presentation's part is played by publishing a completion the way")
    print("  bank 4 would: set the witness, request re-entry, consume nothing.")
    print()

    live = [LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE] * 4
    agis = [90, 70, 50, 30, 80, 60, 40, 20]
    problems = []

    # ---- 1. a complete round ----
    s = Sched(img, addr, live, agis)
    trace = []
    for _ in range(60):
        st, cur, act = s.stage, s.cursor, s.u8(ACT_ACTOR)
        if st == 0x40:
            trace.append(f"ACTIVE({act})")
            if act >= 4:
                s.bus.mem[CB_TURN] = 0x30 | s.cursor
            else:
                s.present_complete()
            continue
        trace.append(f"{ST[st]}:{cur}")
        s.invoke()
        if s.stage == 0x00 and len(trace) > 4:
            trace.append("ROUND_INIT")
            break
    print("  1. ONE COMPLETE ROUND, eight eligible")
    print()
    print("     " + " -> ".join(trace[:28]))
    if len(trace) > 28:
        print("     " + " -> ".join(trace[28:]))
    print()
    acted = [int(t[7:-1]) for t in trace if t.startswith("ACTIVE")]
    print(f"     acting order: {acted}")
    init = [s.u8(CB_INIT + i) for i in range(8)]
    tie = [s.u8(CB_TIE + i) for i in range(8)]
    print(f"     initiative:   {init}")
    print(f"     tie:          {tie}")
    want = sorted(range(8), key=lambda i: (-init[i], -tie[i], i))
    print(f"     expected:     {want}")
    if acted != want:
        problems.append(f"acting order {acted} != expected {want}")
    if sorted(acted) != list(range(8)):
        problems.append(f"not every slot acted exactly once: {acted}")
    print(f"     every slot exactly once: {sorted(acted) == list(range(8))}")
    print(f"     round counter: {s.u8(CB_ROUND)}")
    print()

    # ---- 2. repeated rounds ----
    print("  2. FIVE CONSECUTIVE ROUNDS")
    s = Sched(img, addr, live, agis)
    orders = []
    for r in range(5):
        o = run_round(s)
        orders.append(o)
        if sorted(o) != list(range(8)):
            problems.append(f"round {r}: {o}")
    for i, o in enumerate(orders):
        print(f"     round {i + 1}: {o}")
    print(f"     every round consumed all eight exactly once: "
          f"{all(sorted(o) == list(range(8)) for o in orders)}")
    print(f"     orders differ between rounds: "
          f"{len(set(map(tuple, orders))) > 1}")
    print(f"     cb_round after five: {s.u8(CB_ROUND)}")
    print()

    # ---- 3. populations ----
    print("  3. POPULATIONS")
    cases = [
        ("sparse party, full enemies",
         [LIVE | ALIVE, 0, LIVE | ALIVE, 0] + [LIVE | ENEMY | ALIVE] * 4,
         [0, 2]),
        ("one party member, one enemy",
         [LIVE | ALIVE, 0, 0, 0, LIVE | ENEMY | ALIVE, 0, 0, 0], [0, 4]),
        ("KO party member excluded",
         [LIVE | ALIVE, LIVE, LIVE | ALIVE, 0] + [LIVE | ENEMY | ALIVE] * 4,
         [0, 2]),
        ("FLED enemy excluded",
         [LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE | FLED,
                               LIVE | ENEMY | ALIVE, 0, 0], [0, 1, 2, 3, 5]),
    ]
    for name, flags, expect_subset in cases:
        s = Sched(img, addr, flags, agis)
        o = run_round(s)
        ok = set(o) == set(
            i for i in range(8)
            if (flags[i] & LIVE) and (flags[i] & ALIVE)
            and not (flags[i] & FLED))
        print(f"     {name:34s} acted {o}  {'ok' if ok else 'WRONG'}")
        if not ok:
            problems.append(f"{name}: acted {o}")
    print()

    # ---- 4. the empty-population hold ----
    print("  4. THE EMPTY-POPULATION HOLD")
    for name, flags in (("no enemies", [LIVE | ALIVE] * 4 + [0] * 4),
                        ("no party", [0] * 4 + [LIVE | ENEMY | ALIVE] * 4),
                        ("all KO", [LIVE] * 4 + [LIVE | ENEMY] * 4),
                        ("all fled", [LIVE | ALIVE | FLED] * 4
                         + [LIVE | ENEMY | ALIVE | FLED] * 4),
                        ("nothing at all", [0] * 8)):
        s = Sched(img, addr, flags, agis)
        calls = sum(1 for _ in range(10) if s.invoke()[0] is not None)
        held = (s.stage == 0x00 and s.u8(ACT_ACTOR) == EMPTY
                and all(s.u8(CB_INIT + i) == 0 for i in range(8)))
        rng = tuple(s.u8(STATE + i) for i in range(4))
        fresh = rng == (0x7B, 0xA1, 0x9E, 0x2C)
        print(f"     {name:16s} stage={ST[s.stage]:11s} actor=${s.u8(ACT_ACTOR):02X}"
              f"  no RNG consumed={fresh}  stable={held}")
        if not (held and fresh):
            problems.append(f"hold {name}: stage {s.stage}, rng {rng}")
    print()
    print("     **THE HOLD CONSUMES NO RNG**, which is what makes it stable")
    print("     rather than merely idle: `both_sides_live` reads flags and")
    print("     draws nothing, so ten invocations leave the seed untouched.")
    print()

    # ---- 5. completion-event freshness ----
    print("  5. COMPLETION-EVENT FRESHNESS (E.1-H)")
    print()
    print("     **THE UNCLAIMED CASE NEEDS A PARTY ACTOR.** The first entry")
    print("     of the order above is slot 4, an ENEMY -- and the scheduler")
    print("     self-claims an enemy placeholder by design, so `anm_subject`")
    print("     already matches and 'no claim' is unreachable there. The")
    print("     first version of this check sampled exactly that actor and")
    print("     reported the implementation as consuming an unclaimed turn.")
    print()
    s = Sched(img, addr, live, agis)

    def advance_to_party_actor(s):
        """Drive to an ACTIVE stage whose actor is a party member."""
        for _ in range(60):
            if s.stage == 0x40:
                if s.u8(ACT_ACTOR) < 4:
                    return s.u8(ACT_ACTOR)
                s.bus.mem[CB_TURN] = 0x30 | s.cursor   # release the enemy
                continue
            s.invoke()
        raise AssertionError("no party actor reached")

    # (a) completion BEFORE playback claims the actor
    first = advance_to_party_actor(s)
    assert s.u8(ANM_SUBJECT) == EMPTY, "a party actor must start unclaimed"
    pre = [s.u8(CB_FLAGS + i) for i in range(8)]
    s.bus.mem[CB_TURN] = 0x30 | s.cursor          # request without a claim
    s.invoke()
    post = [s.u8(CB_FLAGS + i) for i in range(8)]
    unclaimed_ok = pre == post
    print(f"     party actor {first} reached with anm_subject = $FF")
    print(f"     completion before the claim consumed nothing: {unclaimed_ok}")
    if not unclaimed_ok:
        problems.append(f"an unclaimed completion changed flags "
                        f"{pre} -> {post}")

    # (b) a claimed completion DOES consume, exactly once
    s = Sched(img, addr, live, agis)
    actor = advance_to_party_actor(s)
    s.present_complete()
    s.invoke()
    consumed = bool(s.u8(CB_FLAGS + actor) & ACTED)
    print(f"     a claimed completion consumes the turn:      {consumed}")
    if not consumed:
        problems.append("a claimed completion consumed nothing")

    # (c) a DUPLICATE of the same completion consumes nothing further
    pre = [s.u8(CB_FLAGS + i) for i in range(8)]
    pre_turn = s.u8(CB_TURN)
    s.bus.mem[ACT_ACTOR] = actor
    s.bus.mem[ANM_SUBJECT] = actor
    s.bus.mem[CB_TURN] = 0x30 | (pre_turn & 0x0F)
    s.invoke()
    dup_ok = pre == [s.u8(CB_FLAGS + i) for i in range(8)]
    print(f"     a duplicate consumes nothing further:        {dup_ok}")
    if not dup_ok:
        problems.append("a duplicate completion consumed a second turn")

    # (d) a stale completion naming the SAME actor in a LATER round
    s = Sched(img, addr, live, agis)
    o1 = run_round(s)
    stale = o1[0]
    for _ in range(12):                 # into the next round, past the rolls
        s.invoke()
        if s.stage == 0x30:
            break
    pre = [s.u8(CB_FLAGS + i) for i in range(8)]
    pre_cursor = s.cursor
    s.bus.mem[ACT_ACTOR] = stale
    s.bus.mem[ANM_SUBJECT] = stale      # a well-formed claim, wrong round
    s.bus.mem[CB_TURN] = 0x30 | pre_cursor
    s.invoke()
    post = [s.u8(CB_FLAGS + i) for i in range(8)]
    changed = [i for i in range(8) if pre[i] != post[i]]
    # The injected actor already acted LAST round; this round its ACTED bit
    # is clear again, so the claim is well formed and IS honoured. What must
    # not happen is a turn consumed for some OTHER slot.
    stale_ok = changed in ([], [stale])
    print(f"     a stale claim for actor {stale} changed slots {changed}")
    print(f"       -- no OTHER slot consumed a turn:          {stale_ok}")
    if not stale_ok:
        problems.append(f"a stale claim consumed turns for {changed}")
    print()
    print("     **A WELL-FORMED CLAIM IS NOT REJECTED BY AGE, AND THAT IS")
    print("     THE OPEN QUESTION FOR §13.** `complete_turn` validates the")
    print("     witness and the ACTED bit, neither of which carries a round")
    print("     number -- so a completion published last round, delivered")
    print("     this round, names a legitimately schedulable actor and is")
    print("     honoured. It consumes that actor's turn EARLY rather than")
    print("     some other actor's, so no turn is duplicated or lost, but")
    print("     the actor is skipped at its scheduled position. Whether the")
    print("     frame-level design can deliver such a completion at all is")
    print("     F18's subject and is NOT resolved here.")
    print()

    # ---- 6. per-stage invocation cost ----
    print("  6. INVOCATION COST BY STAGE (item 9 / Q2)")
    print()
    print("     Every crossing is charged whole: entry at `cb_schedule` to")
    print("     the `rts`, exclusive of the 149-cycle far-call trampoline the")
    print("     caller pays on top. Swept over the populations above and")
    print("     eight rounds each.")
    print()
    cost = {k: [] for k in ST}
    pops = [live] + [f for _n, f, _e in cases]
    for flags in pops:
        s2 = Sched(img, addr, flags, agis)
        for _ in range(8):
            for _ in range(80):
                if s2.stage == 0x40:
                    a = s2.u8(ACT_ACTOR)
                    if a >= 4:
                        s2.bus.mem[CB_TURN] = 0x30 | s2.cursor
                    else:
                        s2.present_complete()
                    continue
                st = s2.stage
                _did, c = s2.invoke()
                cost[st].append(c)
                if s2.stage == 0x00:
                    break
    print(f"     {'stage':14s} {'calls':>6s} {'min':>7s} {'max':>7s}"
          f" {'mean':>7s}")
    worst = 0
    for st in sorted(cost):
        v = cost[st]
        if not v:
            print(f"     {ST[st]:14s} {'0':>6s}       -       -       -")
            continue
        worst = max(worst, max(v))
        print(f"     {ST[st]:14s} {len(v):6d} {min(v):7,d} {max(v):7,d}"
              f" {sum(v) // len(v):7,d}")
    print()
    print(f"     WORST SINGLE INVOCATION: {worst:,} cycles, plus 149 for the")
    print(f"     far call = {worst + 149:,}.")
    print()
    print("     **THIS IS AN ISOLATED FIGURE AND IS NOT A FRAME BUDGET.** It")
    print("     is measured on a RAM-linked prototype with no MMC3, no NMI,")
    print("     no streaming and no presentation; the production layout moves")
    print("     code across page boundaries and F25 is BLOCKED pending an")
    print("     integrated measurement. Do not compose it with the 4,500-cycle")
    print("     reservation to claim headroom.")
    print()

    # ---- 7. rejection exhaustion, resumption and RNG accounting ----
    print("  7. REJECTION EXHAUSTION, RESUMPTION AND RNG ACCOUNTING (item 4)")
    print()
    gen = addr["xorshift32_c"]

    def round_with_rng_count(s):
        """Drive one round, counting generator entries."""
        draws = 0
        for _ in range(120):
            if s.stage == 0x40:
                a = s.u8(ACT_ACTOR)
                if a >= 4:
                    s.bus.mem[CB_TURN] = 0x30 | s.cursor
                else:
                    s.present_complete()
                continue
            cpu, bus = s.cpu, s.bus
            cpu.sp = 0xFD
            bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
            cpu.pc = addr["cb_schedule"]
            cpu.p = cpu_mod.FLAG_U
            for _ in range(200000):
                if cpu.pc == gen:
                    draws += 1
                cpu.step()
                if cpu.pc == 0xFFFF:
                    break
            if s.stage == 0x00:
                break
        return draws

    # (a) accounting over ten seeds
    print("     (a) GENERATOR ENTRIES PER ROUND, eight eligible combatants")
    tally = []
    for k in range(10):
        s3 = Sched(img, addr, live, agis, seed=0x2C9EA17B + k * 0x3B9ACA07)
        tally.append(round_with_rng_count(s3))
    print(f"         per round: {tally}")
    print(f"         minimum {min(tally)}, maximum {max(tally)}")
    print("         Sixteen is the floor: one accepted range draw and one tie")
    print("         byte for each of the eight. Anything above is a retry.")
    if min(tally) < 16:
        problems.append(f"fewer than 16 draws in a round: {min(tally)}")

    # (b) natural exhaustion frequency
    print()
    print("     (b) NATURAL EXHAUSTION over 200 seeded rounds")
    exh = 0
    for k in range(200):
        s3 = Sched(img, addr, live, agis, seed=(0x01000193 * (k + 1)) & 0xFFFFFFFF)
        for _ in range(120):
            if s3.stage == 0x40:
                a = s3.u8(ACT_ACTOR)
                if a >= 4:
                    s3.bus.mem[CB_TURN] = 0x30 | s3.cursor
                else:
                    s3.present_complete()
                continue
            was = s3.u8(CB_TURN)
            did, _c = s3.invoke()
            if (was & 0xF0) == 0x10 and not did:
                exh += 1
            if s3.stage == 0x00:
                break
    print(f"         roll invocations that exhausted the budget: {exh}")
    print("         Zero is EXPECTED, not reassuring. The worst bound in the")
    print("         reachable range 5..49 is n = 43, whose rejection region is")
    print("         256 mod 43 = 41 of 256 = 0.1602, so four consecutive")
    print("         rejections run 6.58e-4 and 1,600 samples predict about 1.")
    print("         These rounds use agilities whose bounds reject less, and")
    print("         none exhausted -- so the resumption path below is reached")
    print("         BY FORCE rather than by luck. A measurement of zero here")
    print("         would be indistinguishable from a path that cannot run.")

    # (c) FORCED exhaustion: stub the generator so every byte is rejected
    print()
    print("     (c) FORCED EXHAUSTION AND RESUMPTION")
    s3 = Sched(img, addr, live, agis)
    s3.invoke()                                   # INIT -> ROLL
    assert s3.stage == 0x10 and s3.cursor == 0
    saved = bytes(s3.bus.mem[gen:gen + 3])
    # lda #$FF / rts -- every draw is >= any threshold, so no draw accepts.
    s3.bus.mem[gen:gen + 3] = bytes([0xA9, 0xFF, 0x60])
    before = (s3.u8(CB_TURN), [s3.u8(CB_INIT + i) for i in range(8)],
              [s3.u8(CB_TIE + i) for i in range(8)])
    did, _c = s3.invoke()
    after = (s3.u8(CB_TURN), [s3.u8(CB_INIT + i) for i in range(8)],
             [s3.u8(CB_TIE + i) for i in range(8)])
    print(f"         agility {agis[0]} -> bound n = 46, not a power of two,")
    print(f"         so the mask path cannot absorb it")
    print(f"         returned C clear (no work done):     {not did}")
    print(f"         cb_turn unchanged (${before[0]:02X}):          "
          f"{before[0] == after[0]}")
    print(f"         no initiative written:               "
          f"{after[1] == before[1] == [0] * 8}")
    print(f"         no tie byte written:                 "
          f"{after[2] == before[2] == [0] * 8}")
    if did or before != after:
        problems.append("an exhausted roll was not a clean no-op")
    # restore and confirm the round completes correctly from where it stopped
    s3.bus.mem[gen:gen + 3] = saved
    acted = run_round(s3)
    print(f"         after restoring the generator, the round completed")
    print(f"         from the SAME cursor: acted {acted}")
    print(f"         every slot exactly once:             "
          f"{sorted(acted) == list(range(8))}")
    if sorted(acted) != list(range(8)):
        problems.append(f"resumption did not complete the round: {acted}")
    print()
    print("     **THE EXHAUSTED CURSOR IS THE WHOLE POINT.** `roll_one`")
    print("     writes `cb_init` and `cb_tie` only after acceptance, and")
    print("     `do_roll` advances the cursor only on a C-set return -- so an")
    print("     exhausted slice leaves a slot with NO initiative and the")
    print("     cursor pointing AT it. Advancing on exhaustion would leave a")
    print("     zero initiative that sorts last and looks like a slow")
    print("     combatant rather than a missing measurement.")
    print()

    # ---- 8. a combatant becomes ineligible AFTER the order is built ----
    print("  8. AN ENTRY THAT BECOMES INELIGIBLE MID-ROUND (NC11)")
    print()
    print("     **THE SKIP PATH IN `do_select` HAD NO FIXTURE AT ALL.** With")
    print("     every slot eligible, no order entry is ever unavailable, so")
    print("     `iny / jmp loop` never executes -- and objective NC11,")
    print("     premature round completion, applied a defect to code nothing")
    print("     reached. The path is only live when a combatant becomes")
    print("     ineligible AFTER its entry was placed in the order.")
    print()
    s8 = Sched(img, addr, live, agis)
    while s8.stage != 0x30:
        s8.invoke()
    order8 = [s8.u8(CB_ORDER + i) for i in range(8)]
    victim = order8[3]
    s8.bus.mem[CB_FLAGS + victim] &= ~ALIVE & 0xFF
    acted8 = []
    for _ in range(120):
        if s8.stage == 0x40:
            a8 = s8.u8(ACT_ACTOR)
            acted8.append(a8)
            if a8 >= 4:
                s8.bus.mem[CB_TURN] = 0x30 | s8.cursor
            else:
                s8.present_complete()
            continue
        s8.invoke()
        if s8.stage == 0x00:
            break
    after_victim = [x for x in order8[4:] if x != EMPTY]
    reached = [x for x in after_victim if x in acted8]
    print(f"     order at the boundary: {order8}")
    print(f"     slot {victim} (position 3) loses ALIVE after the build")
    print(f"     actors that then acted:  {acted8}")
    print(f"     the victim acted:        {victim in acted8}")
    print(f"     entries AFTER it reached: {len(reached)} of "
          f"{len(after_victim)}")
    ok8 = (victim not in acted8
           and len(reached) == len(after_victim) and after_victim)
    print(f"     -> {'PASS' if ok8 else 'FAIL'}")
    if not ok8:
        problems.append(
            f"mid-round ineligibility: victim {victim} acted="
            f"{victim in acted8}, {len(reached)} of {len(after_victim)} "
            f"later entries reached")
    print()
    print("     The round must SKIP the ineligible entry and continue, not")
    print("     end at it. Both halves are asserted: the victim does not act,")
    print("     and every entry after it still does.")
    print()

    print("  RESULTS")
    if problems:
        for p in problems:
            print(f"    !! {p}")
    else:
        print("    no problems")
    print()
    print()
    print("  THE BINDING STAGE IS ROUND_ROLL, AND THE TWO-COMBATANT BUDGET IS")
    print("  WHY. 2,853 cycles for two samples is about 1,426 each -- the")
    print("  generator, the rejection-sampled range reduction and the")
    print("  initiative formula. A budget of ONE combatant per invocation")
    print("  would roughly halve the worst crossing and double the number of")
    print("  invocations a round costs, from 4 to 8. **WHICH TRADE IS RIGHT")
    print("  DEPENDS ON THE INTEGRATED FRAME MEASUREMENT F25 IS BLOCKED ON**,")
    print("  so this prototype keeps 2 and reports the figure rather than")
    print("  choosing. ROUND_ROLL's 53-cycle minimum is the exhausted-cursor")
    print("  exit, not a sample.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
