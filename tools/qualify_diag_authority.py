#!/usr/bin/env python3
"""022-E.2-R §4.7 -- THE DIAGNOSTIC TRANSITION AUTHORITY, QUALIFIED.

Every check drives the ACTUAL linked production interface with real controller
edges and judges acceptance at the instruction where `cb_diag_request` runs,
not at a frame boundary. §4.7 is explicit that a named phase may not be
qualified with evidence that observed a different phase, so each fixture
records the stage and the live edge the routine itself saw and FAILS if it
never met the intended one.

Two fixtures are INSTRUMENTED and say so: the empty-population hold has no
authored route (nothing removes a combatant, because no mechanic exists), so
its enemy slots are cleared by writing memory. Everything else is AUTHENTIC.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT,      # noqa: E402
                        BUTTON_START, BUTTON_DOWN, NES)
from qualify_input_ownership import (B, PHASE, STAGE, OFF, ENTER,  # noqa: E402
                                     MENU, SUBMENU, TARGET, ANIM, EXIT,
                                     PTY_MAX, CB_MAX, CB_EMPTY)

BT_F_ALL, BT_F_REDRAW, BT_F_NEWFORM = 0x02, 0x08, 0x80
LIVE = 0x01


class D(B):
    """A battle driven with an observer on `cb_diag_request`."""

    def observe(self, mask_by_frame, frames, bank=4):
        """Run `frames` video frames, pressing per `mask_by_frame(i)`.

        -> (entries, accepted, per_frame_accepted). An entry is
        `(stage, phase, pad1_new)` read AT the routine's first instruction;
        an entry is ACCEPTED when the routine returns with C SET, which is its
        own verdict rather than an inference from a later sample.

        **THE FIRST VERSION JUDGED ACCEPTANCE ONE INSTRUCTION IN** -- it
        compared `bt_flags` as soon as the PC left the entry address, which is
        before the routine has done anything -- and reported 0 accepted
        requests on a build that plainly accepted them. Six checks failed for
        that reason and none of them was about the engine. Acceptance is now
        taken at the RETURN, detected by the stack pointer rising above its
        value at entry, so an inner `jsr bt_next_env` cannot be mistaken for
        it.
        """
        nes, sym = self.nes, self.sym
        diag = sym["cb_diag_request"]
        entries, accepted, per_frame = [], [], []
        for i in range(frames):
            nes.set_buttons(0, mask_by_frame(i))
            fi = nes.frame
            took = 0
            pending = None
            while nes.frame == fi:
                pc = nes.cpu.pc
                if (pending is None and pc == diag
                        and nes.mapper.prg_bank_for(0x8000) == bank):
                    pending = ((self.u8("cb_turn") & 0xF0), self.phase(),
                               self.u8("pad1_new"), nes.cpu.sp,
                               self.u8("bt_sel"))
                    entries.append(pending[:3])
                elif pending is not None and nes.cpu.sp > pending[3]:
                    if nes.cpu.p & 1:            # C set == request accepted
                        accepted.append(pending[:3] + (self.u8("bt_sel"),
                                                       pending[4]))
                        took += 1
                    pending = None
                nes.step_instruction()
            per_frame.append(took)
        nes.set_buttons(0, 0)
        return entries, accepted, per_frame

    #: The stage each stage is entered FROM. The edge has to be delivered
    #: while the PRECEDING stage is current, for the reason in
    #: `observe_in_stage`'s docstring.
    PRECEDED_BY = {0x00: 0x40, 0x10: 0x00, 0x20: 0x10, 0x30: 0x20,
                   0x40: 0x30}

    def observe_in_stage(self, stage, chord, frames=600, enemy=False,
                         bank=4):
        """Press `chord` only on frames that BEGIN in `stage`.

        **ROUND_SORT AND TURN_SELECT LAST EXACTLY ONE FRAME EACH PER ROUND**,
        because `bt_update` runs before the scheduler dispatch in the same
        logical iteration and each of those stages is replaced by the very
        next invocation. A probe that pressed on alternate frames met
        ROUND_ROLL (four frames per round) and the enemy placeholder easily
        and met SORT and SELECT **zero** times in 40 frames -- which §4.7
        correctly refuses to accept as qualifying those phases.

        **THE PRESS IS SEEN IN THE SAME FRAME, AND TWO WRONG THEORIES WERE
        TESTED BEFORE THAT WAS MEASURED.** A single-frame probe settles it:
        pressing SELECT on frame 3 only, the gate reads `pad1` 32 and
        `pad1_new` 32 **on frame 3**, so arming on a frame that begins in the
        target stage is correct and no predecessor arming is needed. The two
        rejected theories were that the edge arrives a frame late (it does
        not) and that alternating the press across the preceding stage would
        catch it (it released the button on the very frame that mattered, and
        every one of the four ROUND_SORT entries it produced recorded
        `pad1_new` **$00** -- the engine was never the problem).

        What ROUND_SORT really needs is PATIENCE: it is observed at the gate
        about three times in 400 frames, so the frame budget is 600 and the
        loop keeps answering owned turns so further rounds arrive.
        """
        nes = self.nes
        entries, accepted = [], []
        diag = self.sym["cb_diag_request"]
        keep = False
        for _ in range(frames):
            st = self.u8("cb_turn") & 0xF0
            want = st == stage and (not enemy
                                    or self.u8("act_actor") >= PTY_MAX)
            if want:
                mask = chord
            elif (self.u8("cb_turn") >= 0x40
                  and self.u8("act_actor") < PTY_MAX
                  and self.phase() in (MENU, TARGET)):
                # **ANSWERING AN OWNED TURN MUST HAPPEN INSIDE THIS LOOP.**
                # The first version called `tap()` at the end of an iteration,
                # which runs two frames OUTSIDE the observer -- and the
                # one-frame ROUND_SORT kept landing in them. Every ROUND_SORT
                # entry the probe recorded was marked "NOT armed", meaning the
                # loop-top stage read had been something else while the gate
                # saw ROUND_SORT. Driving A from the same per-frame decision
                # keeps every frame instrumented.
                keep = not keep
                mask = BUTTON_A if keep else 0
            else:
                mask = 0
            nes.set_buttons(0, mask)
            fi = nes.frame
            pending = None
            while nes.frame == fi:
                pc = nes.cpu.pc
                if (pending is None and pc == diag
                        and nes.mapper.prg_bank_for(0x8000) == bank):
                    pending = ((self.u8("cb_turn") & 0xF0), self.phase(),
                               self.u8("pad1_new"), nes.cpu.sp)
                    entries.append(pending[:3])
                elif pending is not None and nes.cpu.sp > pending[3]:
                    if nes.cpu.p & 1:
                        accepted.append(pending[:3])
                    pending = None
                nes.step_instruction()
            if any(e[0] == stage for e in accepted):
                break
        nes.set_buttons(0, 0)
        return entries, accepted

    def clear_enemies(self):
        """INSTRUMENTED. Empty the enemy side so the hold is reachable."""
        for i in range(4, CB_MAX):
            a = self.sym["cb_flags"] + i
            self.nes.cpu_write(a, self.nes.cpu_read(a) & ~LIVE & 0xFF)

    def reach_target_phase(self, limit=900, group=False):
        """AUTHENTIC. Drive a party actor into legitimate target selection.

        **`group=True` GOES THROUGH MAGIC, AND IT HAS TO.** ATTACK is
        single-target only, so `bt_group_ok` refuses the all-target toggle and
        SELECT legitimately does nothing there -- the first version of the
        SELECT-preservation check used ATTACK and reported the inherited
        behaviour as broken when it was the fixture that could not reach it.
        """
        for _ in range(limit):
            if self.phase() == TARGET and self.u8("act_actor") < PTY_MAX:
                return True
            if (self.u8("cb_turn") >= 0x40 and self.u8("act_actor") < PTY_MAX
                    and self.phase() == MENU):
                if group:
                    self.tap(BUTTON_DOWN)      # ATTACK -> MAGIC
                self.tap(BUTTON_A)
                if group:
                    self.tap(BUTTON_A)         # choose the first ability
                continue
            self.nes.run_frames(1)
        return False

    def reach_submenu(self, limit=900):
        """AUTHENTIC. MAGIC from the menu opens the ability list."""
        for _ in range(limit):
            if self.phase() == SUBMENU:
                return True
            if (self.u8("cb_turn") >= 0x40 and self.u8("act_actor") < PTY_MAX
                    and self.phase() == MENU):
                self.tap(BUTTON_DOWN)          # ATTACK -> MAGIC
                self.tap(BUTTON_A)
                continue
            if self.phase() == TARGET:
                self.tap(BUTTON_B)
            self.nes.run_frames(1)
        return False

    def reach_anim(self, limit=900):
        """AUTHENTIC. Confirm a target so the inherited animation runs."""
        for _ in range(limit):
            if self.phase() == ANIM:
                return True
            if (self.u8("cb_turn") >= 0x40 and self.u8("act_actor") < PTY_MAX
                    and self.phase() in (MENU, TARGET)):
                self.tap(BUTTON_A)
                continue
            self.nes.run_frames(1)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)
    results = []

    def check(n, title, ok, detail):
        results.append((n, title, bool(ok)))
        print(f"  D{n:02d}. {title}")
        for line in detail if isinstance(detail, (list, tuple)) else [detail]:
            print(f"        {line}")
        print(f"        -> {'PASS' if ok else 'FAIL'}")
        print()

    print("THE DIAGNOSTIC TRANSITION AUTHORITY, ON THE PRODUCTION CANDIDATE")
    print("=" * 78)
    print()
    print(f"  ROM {pathlib.Path(a.rom).name}")
    print("  Every verdict is taken at the instruction where "
          "`cb_diag_request` runs.")
    print()

    # ---- D01-D05: the five newly authorized scheduler phases -------------
    def maintenance_in(stage, label, chord, enemy=False):
        b = D(a.rom, sym)
        if not b.enter_battle():
            return None, "the battle never started"
        if not b.reach_stage(stage, enemy=enemy):
            return None, f"could not reach {label}"
        before_cmd = b.u8("bt_cmd")
        entries, accepted = b.observe_in_stage(stage, chord, enemy=enemy)
        in_stage = [e for e in entries if e[0] == stage]
        acc_in_stage = [e for e in accepted if e[0] == stage]
        return (b, entries, accepted, in_stage, acc_in_stage, before_cmd,
                b.u8("bt_cmd")), None

    for n, (stage, label, chord, enemy, what) in enumerate((
            (0x10, "ROUND_ROLL", BUTTON_SELECT, False, "environment"),
            (0x10, "ROUND_ROLL", BUTTON_SELECT | BUTTON_B, False, "formation"),
            (0x20, "ROUND_SORT", BUTTON_SELECT, False, "environment"),
            (0x30, "TURN_SELECT", BUTTON_SELECT, False, "environment"),
            (0x40, "an enemy placeholder", BUTTON_SELECT, True,
             "environment")), start=1):
        got, err = maintenance_in(stage, label, chord, enemy)
        if err:
            check(n, f"{what} selection during {label}", False, err)
            continue
        (b, entries, accepted, in_stage, acc_in_stage, cmd0, cmd1) = got
        check(n, f"{what} selection during {label}",
              bool(in_stage) and bool(acc_in_stage),
              [f"`cb_diag_request` ran {len(entries)} time(s), "
               f"**{len(in_stage)}** of them with the stage at "
               f"{STAGE.get(stage)}"
               + (" and an enemy owning the turn" if enemy else ""),
               f"requests ACCEPTED in that stage: **{len(acc_in_stage)}**",
               f"`bt_cmd` {cmd0} -> {cmd1}",
               f"the edge is delivered on a frame that BEGINS in "
               f"{STAGE.get(stage)}, and the verdict counts only entries "
               f"whose own stage was {STAGE.get(stage)}; §4.7 forbids "
               f"qualifying a named phase with evidence from another"])

    # ---- D06: both maintenance requests in the empty-population hold -----
    b = D(a.rom, sym)
    ok6 = detail6 = None
    if not b.enter_battle():
        ok6, detail6 = False, ["the battle never started"]
    else:
        b.reach_stage(0x30)
        b.clear_enemies()                      # INSTRUMENTED
        b.reach_stage(0x00)
        held = []
        for chord, name in ((BUTTON_SELECT, "SELECT"),
                            (BUTTON_SELECT | BUTTON_B, "B+SELECT")):
            f0 = b.u8("bt_flags")
            entries, accepted, _pf = b.observe(
                lambda i, c=chord: c if i % 2 == 0 else 0, 24)
            held.append((name, len([e for e in entries if e[0] == 0x00]),
                         len(accepted), b.u8("act_actor")))
        ok6 = all(h[1] > 0 and h[2] > 0 and h[3] == CB_EMPTY for h in held)
        detail6 = [f"INSTRUMENTED: the enemy side is emptied by writing "
                   f"`cb_flags`, because no mechanic removes a combatant",
                   *[f"{n}: {e} entries in ROUND_INIT, {acc} accepted, "
                     f"`act_actor` ${act:02X}" for n, e, acc, act in held],
                   "the hold must publish no actor while accepting "
                   "maintenance"]
    check(6, "both maintenance requests during the empty-population hold",
          ok6, detail6)

    # ---- D07: exit precedence over a simultaneous maintenance request ----
    b = D(a.rom, sym)
    ok7, detail7 = False, ["the battle never started"]
    if b.enter_battle() and b.reach_stage(0x10):
        f0 = b.u8("bt_flags")
        entries, accepted, _pf = b.observe(
            lambda i: (BUTTON_START | BUTTON_SELECT) if i % 2 == 0 else 0, 12)
        ph = b.phase()
        redrew = (b.u8("bt_flags") ^ f0) & (BT_F_REDRAW | BT_F_NEWFORM)
        ok7 = ph == EXIT and not redrew
        detail7 = [f"START and SELECT delivered on the same edge during "
                   f"ROUND_ROLL",
                   f"resulting phase **{PHASE[ph]}**; REDRAW/NEWFORM bits "
                   f"changed: **{redrew:#04x}**",
                   "§4.3 requires an accepted exit to outrank every other "
                   "diagnostic request. **THE INHERITED ORDER WAS THE "
                   "OPPOSITE** -- `bt_input` tested SELECT first and returned "
                   "from the recomposition arm, so START was never reached"]
    check(7, "an accepted exit outranks a simultaneous maintenance request",
          ok7, detail7)

    # ---- D08/D09: the chord, and no unintended cancellation --------------
    # **`bt_sel` IS THE DURABLE EVIDENCE AND `bt_flags` IS NOT.** REDRAW is
    # consumed by the recomposition it asks for, so a sample taken afterwards
    # sees the bits already gone -- which is what the first version of this
    # check read as "the chord did nothing". `bt_sel`'s high nibble is the
    # formation index and its low nibble the environment index, so the chord's
    # effect survives the transition it triggered.
    b = D(a.rom, sym)
    ok8, ok9 = False, False
    detail8 = detail9 = ["the battle never started"]
    if b.enter_battle() and b.reach_stage(0x10):
        sel0, ph0 = b.u8("bt_sel"), b.phase()
        entries, acc, _pf = b.observe(
            lambda i: (BUTTON_SELECT | BUTTON_B) if i % 2 == 0 else 0, 12)
        sel1, ph1 = b.u8("bt_sel"), b.phase()
        form_moved = (sel1 >> 4) != (sel0 >> 4)
        env_moved = (sel1 & 0x0F) != (sel0 & 0x0F)
        ok8 = bool(acc) and form_moved and not env_moved
        detail8 = [f"B held with a SELECT edge, during ROUND_ROLL: "
                   f"{len(acc)} request(s) accepted",
                   f"`bt_sel` {sel0:#04x} -> {sel1:#04x}: formation index "
                   f"moved **{form_moved}**, environment index moved "
                   f"**{env_moved}**",
                   "B is read from `pad1`, the HELD state; SELECT from "
                   "`pad1_new`, the EDGE. The chord must resolve to formation "
                   "replacement and must NOT also read as environment "
                   "selection"]
        ok9 = ph1 in (MENU, ENTER) and b.u8("bt_sub") == 0
        detail9 = [f"after the accepted chord the phase is {PHASE[ph1]} "
                   f"(was {PHASE[ph0]}) and `bt_sub` is {b.u8('bt_sub')}",
                   "cancellation is the B EDGE in the submenu and target "
                   "arms, which `cb_diag_request` never reaches -- so a held "
                   "B cannot cancel anything while it is selecting a "
                   "formation"]
    check(8, "B + SELECT resolves to formation replacement, not environment",
          ok8, detail8)
    check(9, "an accepted formation chord triggers no cancellation", ok9,
          detail9)

    # ---- D10: SELECT keeps its group-targeting meaning --------------------
    b = D(a.rom, sym)
    ok10, detail10 = False, ["could not reach legitimate target selection"]
    if b.enter_battle() and b.reach_target_phase(group=True):
        f0 = b.u8("bt_flags")
        entries, _acc, _pf = b.observe(
            lambda i: BUTTON_SELECT if i % 2 == 0 else 0, 10)
        f1 = b.u8("bt_flags")
        toggled = (f0 ^ f1) & BT_F_ALL
        saw_target = [e for e in entries if e[1] == TARGET]
        ok10 = bool(toggled) and not saw_target
        detail10 = [f"in TARGET with a party actor: BT_F_ALL toggled "
                    f"**{bool(toggled)}** (flags {f0:#04x} -> {f1:#04x})",
                    f"`cb_diag_request` entries observed with the phase at "
                    f"TARGET: **{len(saw_target)}** -- it must be none, "
                    f"because the owned path never calls it and the routine "
                    f"refuses any phase but MENU",
                    "§4.3: do not globally intercept SELECT in a way that "
                    "breaks inherited targeting"]
    check(10, "SELECT keeps its group-targeting meaning during legitimate "
              "target selection", ok10, detail10)

    # ---- D11: the submenu is untouched -----------------------------------
    b = D(a.rom, sym)
    ok11, detail11 = False, ["could not reach the ability submenu"]
    if b.enter_battle() and b.reach_submenu():
        snap0 = b.snap()
        entries, acc, _pf = b.observe(
            lambda i: BUTTON_SELECT if i % 2 == 0 else 0, 10)
        snap1 = b.snap()
        in_sub = [e for e in entries if e[1] == SUBMENU]
        ok11 = snap1["phase"] == SUBMENU and not in_sub and not acc
        detail11 = [f"in SUBMENU: phase {PHASE[snap1['phase']]}, "
                    f"`bt_sub` {snap0['sub']} -> {snap1['sub']}",
                    f"entries with the phase at SUBMENU: **{len(in_sub)}**; "
                    f"requests accepted: **{len(acc)}**",
                    "the matrix requires inherited behaviour preserved here, "
                    "and inherited behaviour is that SELECT does nothing"]
    check(11, "the ability submenu keeps its inherited behaviour", ok11,
          detail11)

    # ---- D12: rejected during unfinished playback ------------------------
    b = D(a.rom, sym)
    ok12, detail12 = False, ["could not reach the animation"]
    if b.enter_battle() and b.reach_anim():
        f0, ph0 = b.u8("bt_flags"), b.phase()
        entries, acc, _pf = b.observe(
            lambda i: (BUTTON_SELECT | BUTTON_START) if i % 2 == 0 else 0, 8)
        in_anim = [e for e in entries if e[1] == ANIM]
        changed = (b.u8("bt_flags") ^ f0) & (BT_F_REDRAW | BT_F_NEWFORM)
        left = b.phase() == EXIT
        ok12 = not any(e[1] == ANIM for e in acc) and not changed and not left
        detail12 = [f"START and SELECT delivered during ANIM: entries with "
                    f"the phase at ANIM **{len(in_anim)}**, of which accepted "
                    f"**{len([e for e in acc if e[1] == ANIM])}**",
                    f"REDRAW/NEWFORM changed **{changed:#04x}**; the battle "
                    f"exited **{left}**",
                    "**THE FIRST VERSION OF THE GATE HONOURED START IN EVERY "
                    "UNOWNED PHASE, INCLUDING PLAYBACK**, which extends START "
                    "into a phase M2-D did not authorise it in -- `bt_input` "
                    "returns immediately for ANIM. §4.2 forbids that by name"]
    check(12, "diagnostic requests are rejected during unfinished playback",
          ok12, detail12)

    # ---- D13: a held button produces one request, not many ---------------
    b = D(a.rom, sym)
    ok13, detail13 = False, ["the battle never started"]
    if b.enter_battle() and b.reach_stage(0x10):
        entries, acc, per_frame = b.observe(lambda i: BUTTON_SELECT, 20)
        ok13 = len(acc) == 1
        detail13 = [f"SELECT HELD for 20 frames: `cb_diag_request` ran "
                    f"{len(entries)} time(s) and accepted **{len(acc)}**",
                    f"accepted per video frame: {per_frame}",
                    "`input_poll` computes `pad1_new` as `pad1 & ~pad1_prev` "
                    "once per NMI, so a held button produces exactly one edge "
                    "frame whatever the phase -- no edge arithmetic is needed "
                    "and none was written"]
    check(13, "a held button produces exactly one accepted request", ok13,
          detail13)

    # ---- D14: single consumption across logical iterations in one frame --
    b = D(a.rom, sym)
    ok14, detail14 = False, ["the battle never started"]
    if b.enter_battle() and b.reach_stage(0x10):
        entries, acc, per_frame = b.observe(
            lambda i: BUTTON_SELECT if i % 3 == 0 else 0, 36)
        multi_entry = [n for n in per_frame if n > 1]
        ok14 = not multi_entry and len(acc) > 0
        detail14 = [f"{len(entries)} entries over 36 frames, {len(acc)} "
                    f"accepted; frames accepting MORE THAN ONE request: "
                    f"**{len(multi_entry)}**",
                    "The feasibility measured `bt_timer` stepping 32, 31, 29 "
                    "across consecutive frame boundaries, so one video frame "
                    "can carry two logical battle-loop iterations; the edge "
                    "is therefore consumed on the COMMON path in `bt_update`, "
                    "which is the same clear the ordinary command path uses"]
    check(14, "an accepted diagnostic edge is consumed exactly once per video "
              "frame", ok14, detail14)

    # ---- D15: no ordinary command authority in an unauthorized phase -----
    # **THE WINDOW MUST END AT THE FIRST OWNED ITERATION.** The first version
    # ran 40 frames and compared `bt_cmd` across all of them; a party turn
    # arrived part way through, DOWN moved the cursor entirely legitimately,
    # and the check reported `bt_cmd` 0 -> 5 as a violation while its own
    # engine metric -- `bt_input` reached while unowned -- read ZERO. The
    # window now closes the moment the gate observes an owned turn.
    b = D(a.rom, sym)
    ok15, detail15 = False, ["the battle never started"]
    if b.enter_battle() and b.reach_stage(0x10):
        inp, sync = sym["bt_input"], sym["cb_sync_actor"]
        nes = b.nes
        reached = 0
        cmd0 = b.u8("bt_cmd")
        frames = 0
        owned_seen = False
        unowned = None
        for i in range(40):
            if owned_seen:
                break
            # **SAMPLED AT THE FRAME'S START, NOT AFTER IT.** `owned_seen`
            # becomes true DURING a frame, and that frame's own owned
            # iteration then processes DOWN entirely legitimately -- which the
            # previous version counted as a violation (`bt_cmd` 0 -> 1) while
            # its engine metric read zero.
            cmd_at_start = b.u8("bt_cmd")
            nes.set_buttons(0, (BUTTON_A | BUTTON_DOWN) if i % 2 == 0 else 0)
            fi = nes.frame
            while nes.frame == fi:
                pc = nes.cpu.pc
                bank = nes.mapper.prg_bank_for(0x8000)
                if pc == sync and bank == 4:
                    st = b.u8("cb_turn") & 0xF0
                    act = b.u8("act_actor")
                    unowned = (st != 0x40 or act == CB_EMPTY
                               or act >= PTY_MAX)
                    if not unowned:
                        owned_seen = True
                if pc == inp and bank == 4 and unowned:
                    reached += 1
                nes.step_instruction()
            frames += 1
        nes.set_buttons(0, 0)
        cmd1 = cmd_at_start if owned_seen else b.u8("bt_cmd")
        ok15 = reached == 0 and cmd1 == cmd0 and frames > 0
        detail15 = [f"A and DOWN delivered for {frames} frame(s), the window "
                    f"closing at the first OWNED iteration "
                    f"(owned observed: {owned_seen})",
                    f"`bt_input` reached while unowned **{reached}** time(s); "
                    f"`bt_cmd` {cmd0} -> {cmd1}",
                    "diagnostic authority is not command authority, and this "
                    "is the half of the separation that must NOT have moved"]
    check(15, "no ordinary command authority during an unauthorized scheduler "
              "phase", ok15, detail15)

    # ---- D16: no obsolete scheduler work after an invalidating request ----
    b = D(a.rom, sym)
    ok16, detail16 = False, ["the battle never started"]
    if b.enter_battle() and b.reach_stage(0x10):
        nes = b.nes
        entry = sym["cb_entry"]
        b.tap(BUTTON_START, hold=2)
        after_request = 0
        for _ in range(40):
            fi = nes.frame
            while nes.frame == fi:
                if nes.cpu.pc == entry and \
                        nes.mapper.prg_bank_for(0x8000) == 5:
                    if b.phase() == EXIT:
                        after_request += 1
                nes.step_instruction()
            if b.phase() == OFF:
                break
        ok16 = after_request == 0
        detail16 = [f"after an accepted START during ROUND_ROLL, bank-5 "
                    f"entries made while `bt_phase` was EXIT: "
                    f"**{after_request}**",
                    f"the battle reached phase {PHASE[b.phase()]}",
                    "§4.4: no obsolete scheduler work may execute after an "
                    "invalidating request. The loop tests `bt_phase` after "
                    "`battle_frame` returns, so the request is recognised at "
                    "the approved safe boundary"]
    check(16, "no obsolete scheduler dispatch follows an invalidating "
              "transition", ok16, detail16)

    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in results if ok)
    print(f"    {passed} of {len(results)} checks pass")
    bad = [f"D{n:02d}" for n, _t, ok in results if not ok]
    if bad:
        print(f"    FAILED: {', '.join(bad)}")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
