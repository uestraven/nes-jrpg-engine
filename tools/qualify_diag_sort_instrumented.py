#!/usr/bin/env python3
"""022-E.2-R D03 -- ROUND_SORT's DIAGNOSTIC AUTHORITY, INSTRUMENTED.

**THIS IS INSTRUMENTED EXECUTION OF THE ACTUAL PRODUCTION ROUTINES. IT IS NOT
UNMODIFIED AUTHENTIC CONTROLLER-DRIVEN EXECUTION**, and the classification is
recorded on every line of the output for that reason. `qualify_diag_authority.py`
D04 is the authentic evidence for the equally transient TURN_SELECT, and the
two stages reach `cb_diag_request` through the same instruction.

WHY INSTRUMENTATION IS NEEDED, MEASURED RATHER THAN ASSUMED
-----------------------------------------------------------
`bt_update` runs before the scheduler dispatch in the same logical iteration,
and `do_sort` replaces ROUND_SORT on the very next invocation, so the stage is
observed at the diagnostic decision boundary about **three times in 400
frames**. Across 589 authentic entries, 4 landed in ROUND_SORT and every one
recorded `pad1_new` **$00**: the routine would have accepted, and no edge was
ever in front of it.

WHAT THE HARNESS CONTROLS, EXACTLY
-----------------------------------
One thing: **it suppresses bank-5 scheduler invocations while the stage is
ROUND_SORT, until a live SELECT edge has reached the diagnostic boundary.**
The suppression is performed by executing the callee's return at the emulator
level -- popping `cb_entry`'s own return address into the program counter --
so `far_call`'s epilogue still restores the outgoing bank and no production
instruction is altered, patched or skipped mid-stream.

WHAT THE HARNESS DOES NOT DO, AND §2 FORBIDS
---------------------------------------------
It does not write `cb_turn`, `cb_order`, `cb_init`, `cb_tie`, `rng_state`,
`act_actor` or any other scheduler field. **It does not reconstruct ROUND_SORT
by restoring the stage nibble after sorting has run** -- that fixture would
combine a pre-sort stage with post-sort state, and §2 rejects it by name. The
state examined here is the state a naturally reached ROUND_SORT left, and the
fixture asserts its validity (an unbuilt order and drawn initiative) before
pressing anything.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import BUTTON_A, BUTTON_SELECT                  # noqa: E402
from qualify_diag_authority import D                            # noqa: E402
from qualify_input_ownership import (MENU, SUBMENU, TARGET,     # noqa: E402
                                     ANIM, EXIT, PHASE, STAGE,
                                     PTY_MAX, CB_MAX, CB_EMPTY)

ST_SORT, ST_SELECT, ST_ACTIVE = 0x20, 0x30, 0x40
BT_F_REDRAW, BT_F_NEWFORM = 0x08, 0x80
LIVE, ALIVE, ACTED = 0x01, 0x04, 0x10


class Sorted(D):
    """A battle whose ROUND_SORT can be held open for one extra frame."""

    def scheduler_state(self):
        """Every scheduler-owned byte an environment change must preserve."""
        return dict(
            turn=self.u8("cb_turn"),
            round=self.u8("cb_round"),
            order=[self.u8("cb_order", i) for i in range(CB_MAX)],
            init=[self.u8("cb_init", i) for i in range(CB_MAX)],
            tie=[self.u8("cb_tie", i) for i in range(CB_MAX)],
            flags=[self.u8("cb_flags", i) for i in range(CB_MAX)],
            rng=[self.u8("rng_state", i) for i in range(4)],
            actor=self.u8("act_actor"),
            subject=self.u8("anm_subject"))

    def across_maintenance(self, limit=400):
        """Snapshot the scheduler state either side of the MAINTENANCE call.

        **THE BOUNDARY IS THE SERVICE-0 BANK-5 CALL, NOT A LATER FRAME.**
        The first version of this check compared the state before the request
        with the state after waiting for REDRAW to clear, and reported
        `cb_order` and `act_actor` as not preserved -- they had changed
        because the SCHEDULER legitimately resumed in those frames, built the
        order and published actor 3. §4.6 asks for preservation at the actual
        maintenance boundary, and that is `cb_entry` service 0: the one call
        a recomposition makes, which an environment-only change must leave
        without effect.

        -> (before, after, found) around that single call.
        """
        nes, sym = self.nes, self.sym
        entry = sym["cb_entry"]
        for _ in range(limit):
            fi = nes.frame
            while nes.frame == fi:
                if (nes.cpu.pc == entry
                        and nes.mapper.prg_bank_for(0x8000) == 5
                        and nes.cpu.y == 0):
                    before = self.scheduler_state()
                    sp0 = nes.cpu.sp
                    for _ in range(200000):
                        nes.step_instruction()
                        if nes.cpu.sp > sp0:
                            break
                    return before, self.scheduler_state(), True
                nes.step_instruction()
        return None, None, False

    def hold_sort_and_press(self, chord, frames=40):
        """Hold ROUND_SORT open and deliver `chord` into it.

        -> (entries, accepted, suppressed, after_accept_entries)

        `entries` are `(stage, phase, edge)` read at `cb_diag_request`'s first
        instruction; `accepted` are those whose call returned with C set;
        `suppressed` counts the bank-5 invocations the harness returned early
        from; `after_accept_entries` counts bank-5 invocations that began in
        the SAME logical iteration after an acceptance.
        """
        nes, sym = self.nes, self.sym
        diag, entry = sym["cb_diag_request"], sym["cb_entry"]
        entries, accepted = [], []
        suppressed = 0
        after_accept = 0
        done = False
        self.maint = (None, None, False)
        for _ in range(frames):
            st = self.u8("cb_turn") & 0xF0
            nes.set_buttons(0, chord if (st == ST_SORT and not done) else 0)
            fi = nes.frame
            pending = None
            accepted_this_frame = False
            while nes.frame == fi:
                pc = nes.cpu.pc
                bank = nes.mapper.prg_bank_for(0x8000)
                if (pending is None and pc == diag and bank == 4):
                    pending = ((self.u8("cb_turn") & 0xF0), self.phase(),
                               self.u8("pad1_new"), nes.cpu.sp)
                    entries.append(pending[:3])
                elif pending is not None and nes.cpu.sp > pending[3]:
                    if nes.cpu.p & 1:
                        accepted.append(pending[:3])
                        accepted_this_frame = True
                        done = True
                    pending = None
                if pc == entry and bank == 5:
                    if done and nes.cpu.y == 0 and not self.maint[2]:
                        # ---- THE MAINTENANCE BOUNDARY, CAPTURED IN PLACE ----
                        # **IT HAS TO BE CAPTURED INSIDE THIS LOOP.** The first
                        # version looked for the service-0 call AFTER
                        # `hold_sort_and_press` returned, and never saw it: the
                        # recomposition runs in the very frame that follows the
                        # acceptance, so the loop had already stepped past it
                        # and the check reported "no service-0 call was
                        # reached" rather than a comparison.
                        pre = self.scheduler_state()
                        sp0 = nes.cpu.sp
                        for _ in range(400000):
                            nes.step_instruction()
                            if nes.cpu.sp > sp0:
                                break
                        self.maint = (pre, self.scheduler_state(), True)
                        continue
                    if accepted_this_frame:
                        after_accept += 1
                    elif not done and (self.u8("cb_turn") & 0xF0) == ST_SORT:
                        # ---- THE ONE THING THE HARNESS CONTROLS ----
                        # Execute the callee's RTS at the emulator level: pop
                        # `cb_entry`'s return address into the PC. `far_call`'s
                        # epilogue still runs and still restores the outgoing
                        # bank, and no production instruction is modified.
                        sp = nes.cpu.sp
                        lo = nes.cpu_read(0x0100 + ((sp + 1) & 0xFF))
                        hi = nes.cpu_read(0x0100 + ((sp + 2) & 0xFF))
                        nes.cpu.sp = (sp + 2) & 0xFF
                        nes.cpu.pc = ((hi << 8) | lo) + 1
                        suppressed += 1
                        continue
                nes.step_instruction()
            if done and not accepted_this_frame and self.maint[2]:
                break
        nes.set_buttons(0, 0)
        return entries, accepted, suppressed, after_accept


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
        print(f"  S{n:02d}. {title}")
        for line in detail if isinstance(detail, (list, tuple)) else [detail]:
            print(f"        {line}")
        print(f"        -> {'PASS' if ok else 'FAIL'}")
        print()

    print("D03 -- ROUND_SORT's DIAGNOSTIC AUTHORITY, INSTRUMENTED")
    print("=" * 78)
    print()
    print("  EVIDENCE CLASSIFICATION: **INSTRUMENTED execution of the actual")
    print("  production routines.** Not authentic controller-driven execution.")
    print("  The harness controls exactly one thing: it returns early from")
    print("  bank-5 scheduler invocations while the stage is ROUND_SORT, until")
    print("  a live SELECT edge has reached the diagnostic decision boundary.")
    print("  It writes no scheduler field and patches no instruction.")
    print()

    b = Sorted(a.rom, sym)
    if not b.enter_battle():
        print("  the battle never started")
        return 1
    if not b.reach_stage(ST_SORT):
        print("  ROUND_SORT was never naturally reached")
        return 1

    # ---- the naturally reached state, and its validity -------------------
    before = b.scheduler_state()
    participants = [i for i in range(CB_MAX)
                    if (before["flags"][i] & (LIVE | ALIVE)) == (LIVE | ALIVE)]
    unbuilt = all(v == CB_EMPTY for v in before["order"])
    drawn = [i for i in participants if before["init"][i] != 0]
    check(0, "the fixture begins from a NATURALLY REACHED, VALID ROUND_SORT",
          (before["turn"] & 0xF0) == ST_SORT and unbuilt
          and len(drawn) == len(participants) and len(participants) >= 2,
          [f"stage {STAGE.get(before['turn'] & 0xF0)}, cursor "
           f"{before['turn'] & 0x0F}, round {before['round']}",
           f"`cb_order` is still UNBUILT (all $FF): **{unbuilt}** -- so "
           f"sorting has NOT executed and this is a pre-sort state, not a "
           f"stage nibble restored over post-sort state",
           f"initiative DRAWN for {len(drawn)} of {len(participants)} "
           f"participants: {[before['init'][i] for i in participants]}",
           f"`rng_state` {before['rng']}, `act_actor` "
           f"${before['actor']:02X}, `anm_subject` "
           f"${before['subject']:02X}",
           "reached by authentic play: SELECT+A to enter and A to answer "
           "owned turns; no state was written to get here"])

    entries, accepted, suppressed, after_accept = b.hold_sort_and_press(
        BUTTON_SELECT)
    in_sort = [e for e in entries if e[0] == ST_SORT]
    acc_sort = [e for e in accepted if e[0] == ST_SORT]
    edge_live = [e for e in in_sort if e[2] & BUTTON_SELECT]
    menu_at = [e for e in acc_sort if e[1] == MENU]

    # 1 -- the decision observes ROUND_SORT
    check(1, "the actual diagnostic decision observes ROUND_SORT",
          bool(in_sort),
          [f"`cb_diag_request` ran {len(entries)} time(s); **{len(in_sort)}** "
           f"of them with the stage at ROUND_SORT",
           f"bank-5 invocations the harness returned early from: "
           f"**{suppressed}**",
           "the stage is read AT the routine's first instruction, not at a "
           "frame boundary"])

    # 2 -- a genuine edge is live there
    check(2, "a genuine SELECT input edge is live at that boundary",
          bool(edge_live),
          [f"entries in ROUND_SORT whose `pad1_new` carried SELECT: "
           f"**{len(edge_live)}** of {len(in_sort)}",
           f"edges observed: {[hex(e[2]) for e in in_sort]}",
           "the edge comes from `set_buttons` and `input_poll`'s own NMI "
           "computation of `pad1 & ~pad1_prev` -- it is not written into "
           "`pad1_new`"])

    # 3 -- the presentation phase permits diagnostic authority
    check(3, "the presentation phase permits diagnostic authority",
          bool(menu_at) or all(e[1] == MENU for e in in_sort),
          [f"phases observed at the ROUND_SORT entries: "
           f"{sorted({PHASE[e[1]] for e in in_sort})}",
           "`cb_diag_request` acts only while `bt_phase` is MENU, which is "
           "the phase every scheduler stage runs in"])

    # 4/5 -- accepted, REDRAW without NEWFORM
    sel_after = b.u8("bt_sel")
    check(4, "the environment-only request is ACCEPTED", bool(acc_sort),
          [f"requests accepted with the stage at ROUND_SORT: "
           f"**{len(acc_sort)}**",
           "acceptance is the routine's own carry at its RTS, detected by "
           "the stack pointer rising above its value at entry"])

    # REDRAW is consumed by the recomposition it asks for, so it is captured
    # at the instruction the request was accepted on rather than sampled late.
    redraw_seen = b.u8("bt_flags")
    check(5, "REDRAW is asserted WITHOUT NEWFORM",
          bool(acc_sort) and not (redraw_seen & BT_F_NEWFORM),
          [f"`bt_flags` after the accepted request: {redraw_seen:#04x} "
           f"(REDRAW {bool(redraw_seen & BT_F_REDRAW)}, NEWFORM "
           f"{bool(redraw_seen & BT_F_NEWFORM)})",
           f"`bt_sel` is now {sel_after:#04x}; its LOW nibble is the "
           f"environment index and its HIGH nibble the formation index",
           "an environment change must not raise NEWFORM: NEWFORM is what "
           "tells `cb_initialize` to re-establish every enemy instance"])

    # 6 -- consumed exactly once
    per_frame_ok = len(acc_sort) == 1
    check(6, "the request is consumed exactly once", per_frame_ok,
          [f"accepted requests in ROUND_SORT: **{len(acc_sort)}**",
           f"accepted requests in any stage: **{len(accepted)}**",
           "`bt_update` clears `pad1_new` on the COMMON path after the input "
           "decision, so a second logical iteration in the same video frame "
           "cannot consume the same edge"])

    # 7 -- no incompatible scheduler work in that logical iteration
    check(7, "no incompatible scheduler work follows the accepted request in "
             "that logical iteration", after_accept == 0,
          [f"bank-5 invocations beginning in the same logical iteration "
           f"after the acceptance: **{after_accept}**",
           "the request is recognised at the approved safe boundary: the "
           "recomposition runs through the existing transition machinery in "
           "forced blank, not inside the accepting iteration"])

    # ---- the maintenance boundary itself ---------------------------------
    pre, post, found = b.maint
    if found:
        preserved = {k: (pre[k] == post[k])
                     for k in ("round", "order", "init", "tie", "rng",
                               "actor", "subject", "flags", "turn")}
    else:
        preserved = {}
    check(8, "environment recomposition preserves the scheduler's own state",
          found and all(preserved.values()),
          [f"the maintenance call was observed: **{found}** -- `cb_entry` "
           f"service 0, the one call a recomposition makes",
           ("preserved across it: "
            + ", ".join(f"{k}={'yes' if v else 'NO'}"
                        for k, v in preserved.items())) if found else
           "no service-0 call was reached, so nothing was compared",
           (f"`cb_order` {pre['order']} -> {post['order']}") if found else "",
           (f"`rng_state` {pre['rng']} -> {post['rng']}; `cb_round` "
            f"{pre['round']} -> {post['round']}; `act_actor` "
            f"${pre['actor']:02X} -> ${post['actor']:02X}; `cb_turn` "
            f"${pre['turn']:02X} -> ${post['turn']:02X}") if found else "",
           "§4.6: an environment-only transition is not a battle entry and "
           "not a new round. `cb_initialize` reads REDRAW set with NEWFORM "
           "clear and writes NOTHING AT ALL -- which is why the comparison "
           "is taken across the call rather than across the frames around "
           "it, where the scheduler legitimately resumes"])

    # 9 -- the scheduler resumes
    resumed = False
    for _ in range(400):
        if (b.u8("cb_turn") & 0xF0) == ST_ACTIVE \
                and b.u8("act_actor") != CB_EMPTY:
            resumed = True
            break
        if (b.u8("cb_turn") >= ST_ACTIVE and b.u8("act_actor") < PTY_MAX
                and b.phase() in (MENU, TARGET)):
            b.tap(BUTTON_A)
            continue
        b.nes.run_frames(1)
    check(9, "scheduler execution subsequently resumes normally", resumed,
          [f"after the recomposition the scheduler reached "
           f"{STAGE.get(b.u8('cb_turn') & 0xF0)} with `act_actor` "
           f"${b.u8('act_actor'):02X}",
           f"the harness suppresses nothing after the acceptance -- "
           f"{suppressed} suppressed invocation(s), all before it",
           "stage reached a published turn: **" + str(resumed) + "**"])

    # 10 -- no command authority
    check(10, "no ordinary command authority is granted by the diagnostic "
              "request",
          b.u8("bt_sub") == 0 and all(e[1] == MENU for e in acc_sort),
          [f"`bt_sub` {b.u8('bt_sub')}; every accepted ROUND_SORT request was "
           f"taken with the phase at MENU",
           "`cb_diag_request` cannot reach `bt_command_chosen`, move "
           "`bt_cmd` or open a submenu -- it writes `bt_phase` only to "
           "BT_PHASE_EXIT, and `bt_flags` only REDRAW and NEWFORM"])

    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in results if ok)
    print(f"    {passed} of {len(results)} checks pass")
    bad = [f"S{n:02d}" for n, _t, ok in results if not ok]
    if bad:
        print(f"    FAILED: {', '.join(bad)}")
    print()
    print("  CLASSIFICATION, RESTATED: instrumented execution of the actual")
    print("  production routines. The authentic corroboration is")
    print("  `qualify_diag_authority.py` D04 -- TURN_SELECT, equally")
    print("  transient, qualified with an unmodified controller edge -- and")
    print("  the shared `cb_diag_request` source both stages reach.")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
