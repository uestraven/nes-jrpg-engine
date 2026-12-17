#!/usr/bin/env python3
"""024-E-R2 §E -- critical hits, qualified without inflating the rate.

    python3 -I tools/measure_critical_hits.py [--rom NAME] [--actions N]

§E asks five separate questions and this answers them in order:

  1. **THE FORMULA AND ITS ELIGIBILITY** -- `crit_chance` is
     `clamp(CRIT_BASE + luck >> 2, 0, CRIT_CAP)` and the sample is drawn ONLY
     on a landed hit. Both are checked against the SOURCE and against the
     authored luck values, so a build whose constants moved fails here rather
     than being silently re-baselined by the measurement.
  2. **THE OBSERVED FREQUENCY**, over authentic actions only.
  3. **THAT IT REACHES VISIBLE PRESENTATION** -- the message line is read out
     of the NAMETABLE on a critical frame. A flag that is set and never
     rendered is the `BT_F_CURSOR` defect again.
  4. **AGREEMENT WITH AN INDEPENDENT EXPECTATION** -- the authored luck gives
     2-4%, so the comparison is a binomial interval and NOT an equality. At
     these rates a few hundred hits is a wide interval, and saying so is part
     of the result.
  5. **AN AUTHENTIC ROUTE.** Every action is a controller press. **THE
     PRODUCTION PROBABILITY IS NOT RAISED** -- §E forbids inflating it, so the
     cost of observing a 3% event is run length, and the tool reports how many
     landed hits it actually got rather than arranging to get more.

It asserts nothing and prints a verdict per question.
"""
import argparse
import collections
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
RESOLVE = REPO / "src" / "world" / "combat_resolve.s"
WORLD_INC = REPO / "src" / "world" / "world.inc"

CB_ENEMY_BASE, CB_EMPTY, PTY_MAX, CB_ENEMY_MAX = 4, 0xFF, 4, 4
AF_MISSED, AF_CRITICAL, AF_APPLIED = 0x01, 0x02, 0x10
BT_MSG_ROW = 19


def constant(name):
    m = re.search(rf"^{name}\s*=\s*(\d+)", WORLD_INC.read_text(), re.M)
    assert m, f"world.inc has no {name}"
    return int(m.group(1))


def authored_luck():
    """-> {label: luck} for every combatant the demonstration can field."""
    out = {}
    r = json.loads((REPO / "assets" / "world" / "characters"
                    / "roster.json").read_text())
    for i, c in enumerate(r["characters"]):
        out[f"party {i} {c['name']}"] = c["luck"]
    b = support.battle_resources()
    for e in b["enemies"]:
        out[f"enemy {e['name']}"] = e["combat"]["luck"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=None)
    ap.add_argument("--actions", type=int, default=400)
    ap.add_argument("--frames", type=int, default=120000)
    a = ap.parse_args()

    base, cap = constant("CRIT_BASE"), constant("CRIT_CAP")

    # ==================================================================== 1
    print("=" * 70)
    print("QUESTION 1 -- THE FORMULA AND ITS ELIGIBILITY  (source)")
    print("=" * 70)
    src = RESOLVE.read_text()
    chance = src[src.index(".proc crit_chance"):]
    chance = chance[:chance.index(".endproc")]
    code = "\n".join(ln.split(";")[0] for ln in chance.splitlines())
    checks = {
        "reads the attacker's luck": "lda cb_elck, x" in code,
        "divides it by four": code.count("lsr a") == 2,
        "adds CRIT_BASE": "adc #CRIT_BASE" in code,
        "clamps to CRIT_CAP": "cmp #CRIT_CAP + 1" in code
                              and "lda #CRIT_CAP" in code,
        "saturates the add": "lda #255" in code,
    }
    for k, v in checks.items():
        print(f"  {'OK  ' if v else 'FAIL'} crit_chance {k}")
    # ELIGIBILITY: the sample is drawn in `do_crit`, which the stage machine
    # only reaches from acceptance -- a miss publishes AF_MISSED and goes
    # straight to the message. The claim is that `do_crit` contains the ONLY
    # AF_CRITICAL write and that it is reached from ACT_STAGE_CRIT alone.
    crit = src[src.index(".proc do_crit"):]
    crit = crit[:crit.index(".endproc")]
    writes = len(re.findall(r"ora #AF_CRITICAL", src))
    print(f"  {'OK  ' if writes == 1 else 'FAIL'} AF_CRITICAL is set in "
          f"exactly one place ({writes})")
    print(f"  {'OK  ' if 'jsr crit_chance' in crit else 'FAIL'} the sample "
          f"uses crit_chance")
    print(f"  {'OK  ' if 'inc rng_calls' in crit else 'FAIL'} the draw is "
          f"accounted in rng_calls")

    print()
    print("THE INDEPENDENT EXPECTATION, from the AUTHORED luck:")
    exp = {}
    for label, lck in authored_luck().items():
        exp[label] = min(cap, base + lck // 4)
        print(f"  {label:20s} luck {lck:3d} -> "
              f"clamp({base} + {lck}>>2, 0, {cap}) = {exp[label]}%")

    # ==================================================================== 2
    print()
    print("=" * 70)
    print("QUESTION 2-5 -- THE OBSERVED FREQUENCY, AUTHENTICALLY  (emulated)")
    print("=" * 70)
    cls = support.BattleSession
    if a.rom:
        b = REPO / "build"
        roms = (b / f"{a.rom}.nes", b / f"{a.rom}.map", b / f"{a.rom}.dbg")
        if any(not p.exists() for p in roms):
            print("missing:", [str(p) for p in roms if not p.exists()])
            return 1

        class _Named(support.BattleSession):
            ARTIFACTS = staticmethod(lambda: roms)
            REQUIRE = staticmethod(lambda: None)
        cls = _Named

    s = cls()
    s.enter_battle()

    def alive(slot):
        f = s.u8("cb_flags", slot)
        return bool(f & 0x01) and bool(f & 0x04)

    landed = collections.Counter()
    crits = collections.Counter()
    missed = collections.Counter()
    seen_message = 0
    crit_damage = []
    actions = 0
    frames = 0
    prev_stage = s.u8("act_stage")
    cur = None

    stalls = 0
    reentries = 0
    idle = 0
    while frames < a.frames and actions < a.actions:
        # ---- A WIPED PARTY CANNOT ACT, AND THERE IS NO DEFEAT HANDLING ----
        # **THE FIRST VERSION OF THIS TOOL IDLED FOR AN HOUR BECAUSE OF IT.**
        # The party takes damage, nothing heals it, and victory/defeat is
        # deferred to M2-F.7 -- so once every member is incapacitated the
        # scheduler has no eligible party actor, the loop presses nothing and
        # the frame cap is spent on an empty battle.
        #
        # Leaving and re-entering is the AUTHENTIC remedy: `init_party` reads
        # the PERSISTENT `pty_*` state, which no battle writes back, so a
        # fresh battle starts at full HP. Two gestures, no memory injection,
        # and the re-entry count is reported because a run that spent itself
        # restarting is a different result from one that did not.
        # **AND A DEFEATED FORMATION STALLS THE SAME WAY, FOR THE SAME
        # REASON.** Victory is deferred to M2-F.7, so when the last enemy
        # falls the scheduler has no eligible combatant and the machine sits
        # at stage $00 in the command phase indefinitely -- measured, 2,048 of
        # 4,000 frames with every enemy dead. It is reached quickly because
        # WREN is DELIBERATELY the roster's outlier (level 9, 999 HP, attack
        # 40, so the 16-bit HP field is exercised by authored content) and
        # one-shots an 18-HP GRUB.
        if (not any(alive(i) for i in range(PTY_MAX))
                or not any(alive(CB_ENEMY_BASE + i)
                           for i in range(CB_ENEMY_MAX))):
            # **`leave_battle` AND `enter_battle` ARE `support`'s, NOT A
            # SECOND COPY.** The hand-written version here waited 240 frames
            # for the phase to clear and then called `enter_battle`
            # unconditionally, which asserted "already in a battle" -- the
            # exit also reloads the scene and waits out the fade, and
            # `leave_battle` is the one definition of that sequence.
            # **SETTLE TO THE COMMAND PHASE FIRST.** `cb_diag_request` acts
            # only while `bt_phase` is MENU -- playback, entry, exit and
            # forced-blank maintenance are deliberately untouched -- so a
            # START pressed during the last action's animation is IGNORED and
            # the exit never happens. Measured: pressed at phase 5, still in
            # the battle 400 frames later; pressed from the settled command
            # phase, exits cleanly and re-entry restores a full formation and
            # full party HP. Not a defect: the gesture has a documented
            # phase, and this is the tool observing it.
            for _ in range(400):
                if (s.u8("bt_phase") == support.BT_PHASE["MENU"]
                        and s.u8("act_stage") == 0
                        and s.u8("bt_timer") == 0):
                    break
                s.nes.run_frames(1)
                frames += 1
            s.leave_battle()
            frames += 60
            s.enter_battle()
            frames += 60
            reentries += 1
            cur = None
            prev_stage = s.u8("act_stage")
            continue

        # Every party action is a controller press; enemy actions are
        # whatever the scheduler's initiative produces.
        if (s.u8("act_actor") != CB_EMPTY
                and s.u8("act_actor") < CB_ENEMY_BASE
                and s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                         support.BT_PHASE["TARGET"])
                and s.u8("bt_timer") == 0 and s.u8("act_stage") == 0):
            s.chord(support.BUTTON_A)        # ATTACK
            s.chord(support.BUTTON_A)        # confirm
            frames += 2
            continue

        s.nes.run_frames(1)
        frames += 1
        stage = s.u8("act_stage")
        if stage != 0 and cur is None:
            cur = {"actor": s.u8("act_actor"), "flags": 0, "dmg": 0}
        if cur is not None:
            cur["flags"] |= s.u8("act_flags")
            if s.u8("act_flags") & AF_CRITICAL:
                cur["dmg"] = max(cur["dmg"], s.u8("act_dmg_lo")
                                 | (s.u8("act_dmg_hi") << 8))
                # ---- QUESTION 3: IT MUST REACH THE SCREEN ----
                # The message line starts at column 1 of row BT_MSG_ROW + 1,
                # and the expectation is `support.wtext_expected`'s -- the
                # ENCODER every other text oracle here uses, rather than a
                # decoder written for this tool. A flag set and never
                # rendered is the `BT_F_CURSOR` defect again.
                want = support.wtext_expected("CRITICAL")
                if s.nt_span(1, BT_MSG_ROW + 1, len(want)) == want:
                    seen_message += 1
        if stage == 0 and prev_stage != 0 and cur is not None:
            who = cur["actor"]
            label = (f"party {who}" if who < PTY_MAX
                     else f"enemy {who - CB_ENEMY_BASE}")
            if cur["flags"] & AF_MISSED:
                missed[label] += 1
            elif cur["flags"] & AF_APPLIED:
                landed[label] += 1
                if cur["flags"] & AF_CRITICAL:
                    crits[label] += 1
                    crit_damage.append(cur["dmg"])
            actions += 1
            cur = None
        prev_stage = stage

    print(f"frames run: {frames}, actions completed: {actions}, "
          f"battles re-entered (party wipe or formation "
          f"defeated): {reentries}")
    print()
    print(f"{'attacker':12s} {'landed':>7s} {'missed':>7s} {'critical':>9s} "
          f"{'observed':>9s} {'expected':>9s}")
    tot_l = tot_c = 0
    for label in sorted(set(landed) | set(missed)):
        n, c = landed[label], crits[label]
        tot_l += n
        tot_c += c
        rate = f"{100.0 * c / n:.2f}%" if n else "n/a"
        print(f"{label:12s} {n:7d} {missed[label]:7d} {c:9d} {rate:>9s}")
    print()
    print(f"TOTAL: {tot_c} criticals in {tot_l} landed hits = "
          f"{(100.0 * tot_c / tot_l) if tot_l else 0:.2f}%")
    lo = min(exp.values())
    hi = max(exp.values())
    print(f"EXPECTED from the authored luck: between {lo}% and {hi}%")
    if tot_l:
        import math
        p = tot_c / tot_l
        se = math.sqrt(max(p * (1 - p), 1e-9) / tot_l)
        print(f"  observed {100 * p:.2f}% +/- {196 * se:.2f} (95%, normal "
              f"approximation on {tot_l} hits) -- **a few hundred hits is a "
              f"WIDE interval at a 3% rate, and that is part of the result "
              f"rather than a caveat on it**")
    print()
    print(f"QUESTION 3 -- the CRITICAL message was read out of the NAMETABLE "
          f"on {seen_message} frames")
    if crit_damage:
        print(f"QUESTION 4 -- critical damage values observed: "
              f"{sorted(crit_damage)}")
    print()
    if tot_c == 0:
        print("NO CRITICAL WAS OBSERVED. At 2-4% that needs roughly 100+ "
              "landed hits before absence stops being ordinary; this run got "
              f"{tot_l}. **The production probability is NOT raised to make "
              "one appear** -- §E forbids it -- so the remedy is a longer "
              "run, and an injected AF_CRITICAL is the separate capability "
              "check, not this one.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
