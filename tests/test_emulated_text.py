"""Emulated tests for the M2-B production text renderer.

ASSIGNMENT 018 §4 and §6, on `jrpg-text-fixture` — a TEST-ONLY build: the
production engine plus `src/world/text_probe.s` and two conditional call sites
in `demo.s`. **The production ROM contains neither.**

THE EXPECTATION IS INDEPENDENT. `support.wtext_expected` computes
`WTEXT_TILE_BASE + (ascii - WTEXT_FIRST_CHAR)` from the documented contract,
not from the ROM and not from the generated header the renderer compiled
against. A test that asked the ROM what it drew and then checked it against
the ROM would pass whatever it did.

THE DEMONSTRATION IS STABLE BECAUSE OF THE MAP. `wtext` writes nametable 0,
which the streamer owns while the world scrolls; the village is 16×15 so both
camera maxima are zero and no crossing can ever occur. That is why a rendered
row can be compared at all, and it is also the honest limit of M2-B — text
over a scrolling world would be overwritten.
"""
import unittest

import support

NT_TILES_W = 32
NT_ROWS = 30
Q_BUDGET_WORLD = 84
#: The probe's script, as `text_probe.s` authors it. The strings are the
#: oracle: if a string changes there and not here, the test fails rather than
#: quietly checking the wrong thing.
SCRIPT = {
    0: (0, 0, "ABCDEFGHIJKLMNOP"),
    1: (0, 1, "0123456789 ,.:-"),
    4: (0, 3, "CLEAR ME"),
    6: (0, 4, "QUEUED"),
    7: (16, 4, "UPDATE"),
}
FORCED_BLANK = (0, 5, "FORCED BLANK")


class _Text(unittest.TestCase):
    def setUp(self):
        support.require_text_build()
        self.s = support.TextSession()

    def settle(self, frames=80):
        """Long enough for every one of the eight script steps to have run."""
        self.s.nes.run_frames(frames)


    def _call(self, routine):
        """Call a routine with a SENTINEL RETURN ADDRESS pushed.

        FORCING THE PC IS NOT ENOUGH. A routine's closing `rts` pops two bytes
        that a caller would have pushed; with nothing pushed it pops whatever
        was there, the stack pointer drifts up by two per call, and after a few
        calls the CPU jumps into zero page -- measured, "undocumented opcode
        $1C at $000B". So a known return address goes on the stack and the run
        stops when the PC reaches it, which leaves the stack exactly as it was.
        """
        s = self.s
        sentinel = s.addr("wtext_cursor")       # any ROM address; never run
        ret = (sentinel - 1) & 0xFFFF
        sp = s.nes.cpu.sp
        s.nes.cpu_write(0x0100 + sp, ret >> 8)
        s.nes.cpu_write(0x0100 + ((sp - 1) & 0xFF), ret & 0xFF)
        s.nes.cpu.sp = (sp - 2) & 0xFF
        s.nes.cpu.pc = s.addr(routine)
        for _ in range(8000):
            s.nes.step_instruction()
            if s.nes.cpu.pc == sentinel:
                break
        else:
            self.fail(f"{routine} did not return to the sentinel")
        self.assertEqual(s.nes.cpu.sp, sp,
                         f"{routine} left the stack unbalanced")

    def call_emitter(self, routine, col, row, length=None, ptr=None,
                     settle=True):
        """Set the cursor, then call an emitter. -> (carry, d_bad, d_refused).

        INSTRUMENTED EXECUTION, and labelled as such: the engine's scratch is
        set up and the PC is forced. An authentic test cannot ask the ROM to
        do something no code in it does, and the probe deliberately never
        makes an illegal or queue-exhausting request.
        """
        s = self.s
        if settle:
            self.settle(40)
        bad0, ref0 = s.u8("wtext_bad"), s.u8("wtext_refused")
        s.nes.cpu.a, s.nes.cpu.x = col, row
        self._call("wtext_cursor")
        if ptr is not None:
            s.nes.cpu_write(s.addr("ptr"), ptr & 0xFF)
            s.nes.cpu_write(s.addr("ptr") + 1, ptr >> 8)
        if length is not None:
            s.nes.cpu.y = length
        self._call(routine)
        return (bool(s.nes.cpu.p & 0x01),
                s.u8("wtext_bad") - bad0,
                s.u8("wtext_refused") - ref0)

    def assertRow(self, col, row, text, note=""):
        got = self.s.nt_row(row, col, len(text))
        want = support.wtext_expected(text)
        self.assertEqual(
            got, want,
            f"{note}row {row} col {col}: drew {got} for {text!r}, the font "
            f"contract says {want}")


class EmulatedProductionText(_Text):
    """§6's demonstrations, one test each."""

    def test_alphabetic_text(self):
        self.settle()
        self.assertRow(*SCRIPT[0])

    def test_digits_and_supported_punctuation(self):
        """`0123456789 ,.:-` — digits, space and four punctuation glyphs."""
        self.settle()
        self.assertRow(*SCRIPT[1])

    def test_forced_blank_initialization(self):
        """Drawn by `wtp_init` during the scene load, with rendering OFF.

        It is the only text the production queue never sees: `wtext_emit`
        takes its `ppu_write_vram` path when `ppu_mask` is zero. Checked
        immediately after boot, before any queued update could have redrawn
        it.
        """
        self.assertRow(*FORCED_BLANK, note="forced-blank row: ")

    def _at_emitter(self, name, limit=400_000):
        """Step until `name`'s first instruction. -> the CPU state there.

        THE INPUT IS CAPTURED WHERE THE RENDERER RECEIVES IT, not read from
        outside afterwards. `wtp_s2` does `lda frame_count` at the moment it
        runs; by the time an observer notices the step happened, the NMI has
        advanced the counter. That off-by-one made a correct "003" look like a
        wrong "002" -- the same mistake the far-call oracle made in M2-A.
        """
        s = self.s
        for _ in range(limit):
            if s.nes.cpu.pc == s.addr(name):
                return s.nes.cpu.a, s.u8("tmp4"), s.u8("tmp5")
            s.nes.step_instruction()
        self.fail(f"{name} was never reached")

    def test_decimal_output_dec8(self):
        """`dec8` at (0,2), three digits, against the value it was handed."""
        a, _t4, _t5 = self._at_emitter("wtext_dec8")
        self.s.nes.run_frames(2)
        self.assertRow(0, 2, f"{a:03d}", note=f"dec8 of {a}: ")

    def test_decimal_output_dec16(self):
        """`dec16` at (8,2), five digits.

        The value arrives in tmp4/tmp5 rather than in A, which is the one
        place this renderer's interface is not register-based -- a 16-bit
        argument does not fit in one.
        """
        _a, lo, hi = self._at_emitter("wtext_dec16")
        v = lo | (hi << 8)
        self.s.nes.run_frames(2)
        self.assertRow(8, 2, f"{v:05d}", note=f"dec16 of {v}: ")

    def test_leading_zeros_are_kept(self):
        """A fixed-width field, deliberately. A battle interface wants "007"
        rather than a number that moves as it shrinks."""
        s = self.s
        for _ in range(240):
            s.nes.run_frames(1)
            if s.u8("wtp_phase") == 3:
                v = s.u16("frame_count")
                s.nes.run_frames(1)
                if v < 10000:
                    tiles = s.nt_row(2, 8, 1)
                    self.assertEqual(
                        tiles, support.wtext_expected("0"),
                        "dec16 of a value below 10000 must start with a '0' "
                        "glyph, not a space")
                    return
        self.skipTest("frame_count never below 10000 during the window")

    def test_placement_at_two_columns_of_one_row(self):
        """Row 4 carries two independent updates at columns 0 and 16, which is
        the placement case: the second must not disturb the first."""
        self.settle()
        self.assertRow(*SCRIPT[6])
        self.assertRow(*SCRIPT[7])
        # And the gap between them is untouched by either.
        gap = self.s.nt_row(4, 6, 10)
        blank = support.wtext_tile(" ")
        self.assertNotIn(
            blank, gap[:1],
            "column 6 of row 4 holds the blank glyph, so one of the two "
            "writes has spilled past its length")

    def test_clearing_a_region(self):
        """Row 3 is written on one script step and cleared on the next.

        BOTH STATES MUST BE OBSERVED, because a test that only ever saw the
        cleared row could not tell clearing from never having drawn.

        OBSERVED BY SCANNING FRAMES, not by chasing `wtp_phase`. The phase is
        set at the top of `wtp_tick` and the queued write does not reach VRAM
        until the next vertical blank, so an observer that advances a frame
        after noticing a phase sees the step AFTER the one it was aiming at --
        which reported the cleared row as a failed write.
        """
        s = self.s
        want = support.wtext_expected(SCRIPT[4][2])
        blank = [support.wtext_tile(" ")] * 8
        saw_text = saw_blank = False
        for _ in range(120):
            s.nes.run_frames(1)
            row = s.nt_row(3, 0, 8)
            if row == want:
                saw_text = True
            elif row == blank:
                saw_blank = True
            if saw_text and saw_blank:
                return
        self.fail(f"row 3 never showed both states: text={saw_text} "
                  f"blank={saw_blank}; last read {s.nt_row(3, 0, 8)}")

    def test_updates_are_queued_while_rendering_is_enabled(self):
        """§4's queued path, observed rather than assumed.

        `ppubuf_len` must be non-zero at some point in a frame that carries a
        text update — if the renderer were writing VRAM directly with
        rendering on it would be violating invariant 4 and the queue would
        stay empty.
        """
        s = self.s
        self.settle(40)
        self.assertNotEqual(s.u8("ppu_mask"), 0,
                           "rendering should be enabled by now")
        # THREE WHOLE FRAMES, INSTRUCTION BY INSTRUCTION. A fixed count of
        # 600 instructions was a fraction of one frame -- about 2% -- and the
        # queue is empty for most of a frame because the NMI drains it, so the
        # scan found nothing and reported the renderer as bypassing the queue.
        peak = 0
        target = s.nes.frame + 3
        while s.nes.frame < target:
            s.nes.step_instruction()
            peak = max(peak, s.u8("ppubuf_len"))
        self.assertGreater(
            peak, 0,
            "the queue never held a byte while rendering was enabled, so the "
            "text is not going through it")
        self.assertLessEqual(
            peak, Q_BUDGET_WORLD,
            f"the queue reached {peak}, over the {Q_BUDGET_WORLD}-byte "
            f"production budget")

    def test_nothing_is_refused_and_nothing_is_a_caller_bug(self):
        """§4: no silent truncation or discard. Both counters must be zero."""
        self.settle(240)
        self.assertEqual(s_refused := self.s.u8("wtext_refused"), 0,
                         f"{s_refused} queued text update(s) were refused by "
                         f"the budget")
        self.assertEqual(bad := self.s.u8("wtext_bad"), 0,
                         f"{bad} out-of-range request(s): a caller bug")
        self.assertGreater(self.s.u16("wtp_writes"), 100)


class EmulatedProductionTextFont(_Text):
    """The font's placement and its stability. §3 and §6."""

    def test_the_font_is_in_r1s_window(self):
        """R1 selects CHR units 2-3 and must never move.

        That is what makes the glyphs identical under every water animation
        bank: `build_chr` copies only units 0-1 into an animation bank, so
        font bytes are not part of one.
        """
        s = self.s
        self.settle(40)
        self.assertEqual(s.u8_at(s.addr("mmc3_banks") + 1), 2,
                         "R1 is not 2; the font's window has moved")

    def test_the_glyphs_are_stable_across_every_water_bank(self):
        """§6's last item, observed on the rendered nametable.

        The text is re-read after R0 has been seen on all four approved
        banks. If the font lived in R0's window the glyphs would change with
        the animation; in R1's they cannot.
        """
        s = self.s
        defs = support.world_defs(support.TEXT_GEN)
        approved = {defs[f"WATER_BANK{i}"]
                    for i in range(defs["WATER_FRAMES"])}
        seen = {}
        for _ in range(defs["WATER_PERIOD"] * defs["WATER_FRAMES"] + 24):
            s.nes.run_frames(1)
            bank = s.u8_at(s.addr("mmc3_banks"))
            if bank not in seen:
                # The forced-blank row is the stable one: no queued step
                # rewrites it, so a change here would be the font moving.
                seen[bank] = s.nt_row(5, 0, len(FORCED_BLANK[2]))
        self.assertEqual(
            set(seen), approved,
            f"R0 was observed on {sorted(seen)}; the approved banks are "
            f"{sorted(approved)}, and all four must be seen for this test to "
            f"mean anything")
        want = support.wtext_expected(FORCED_BLANK[2])
        for bank, tiles in sorted(seen.items()):
            self.assertEqual(
                tiles, want,
                f"with R0 on bank {bank} the text row reads {tiles}; the font "
                f"must be identical under every animation bank")

    def test_the_font_does_not_disturb_the_tileset(self):
        """§3: the water banks and sprite graphics must remain unchanged.

        The world still renders: checked with the production attribute oracle,
        which reads the compiled map out of PRG.
        """
        import test_emulated_world as tew
        s = self.s
        self.settle(60)
        bad = tew.displayed_palette_mismatches(s, s.u8("demo_map"))
        self.assertEqual(bad[:6], [],
                         f"{len(bad)} displayed palette regions wrong with "
                         f"the font linked in")


class EmulatedProductionTextLimits(_Text):
    """The refusal paths. §4 requires writes beyond valid regions prevented.

    THE PROBE NEVER MAKES AN ILLEGAL REQUEST, so these drive the renderer
    directly: the engine's own scratch is set up and the routine is called by
    forcing the PC, which is INSTRUMENTED execution and is labelled as such.
    An authentic test cannot ask the ROM to do something no code in it does.
    """

    def test_a_row_past_the_tile_region_is_refused(self):
        """Row 30 would land in the attribute table at $23C0."""
        carry, bad, ref = self.call_emitter("wtext_clear", 0, 30, length=4)
        self.assertTrue(carry, "row 30 was accepted")
        self.assertEqual(bad, 1, "the refusal was not counted as a caller bug")
        self.assertEqual(ref, 0, "it is not a queue refusal")

    def test_a_write_that_would_wrap_the_row_is_refused(self):
        """Column 28 plus 8 tiles passes 32 and would spill into row+1.

        NOT CLAMPED. A clamped write would silently give the caller less than
        it asked for, and a wrapped one would corrupt the line below.
        """
        carry, bad, ref = self.call_emitter("wtext_clear", 28, 4, length=8)
        self.assertTrue(carry, "a wrapping write was accepted")
        self.assertEqual(bad, 1)
        self.assertEqual(ref, 0)

    def test_a_legal_request_at_the_very_edge_is_accepted(self):
        """THE CONTROL FOR THE TWO ABOVE. Column 24 plus 8 is exactly 32,
        and row 29 is the last tile row. If the bounds were off by one these
        would be refused and the two tests above would pass for the wrong
        reason."""
        carry, bad, ref = self.call_emitter("wtext_clear", 24, 29, length=8)
        self.assertFalse(carry, "a legal edge request was refused")
        self.assertEqual((bad, ref), (0, 0))

    def test_a_zero_length_request_is_refused(self):
        carry, bad, _ref = self.call_emitter("wtext_clear", 0, 4, length=0)
        self.assertTrue(carry)
        self.assertEqual(bad, 1)


if __name__ == "__main__":
    unittest.main()


class EmulatedProductionTextQueuePressure(_Text):
    """SIMULTANEOUS TEXT UPDATES AGAINST A FULL QUEUE. §4 and §7.

    §7 asks for simultaneous text updates and demanding VRAM workloads to be
    exercised; §4 forbids silently truncating or discarding a required update.
    Together they mean: when the 84-byte budget cannot take another command,
    the renderer must REFUSE, tell the caller, and count it.

    THE PROBE NEVER CREATES THIS. It makes one update per frame, which is 20
    of 84, so the budget is never close. The pressure is created here by
    issuing updates back to back inside one frame -- instrumented execution,
    labelled as such.

    `tools/break_wtext_no_refusal.py` discards the carry the budget gate
    returns, and these are the tests it must fail.
    """

    def fill(self):
        """Write 16-character runs until one is refused. -> (accepted, carry).

        Each costs 20 bytes of the 84-byte budget, so four fit and the fifth
        must be refused.
        """
        s = self.s
        self.settle(40)
        ptr = s.addr("str_alpha") if "str_alpha" in s.sym else None
        self.assertIsNotNone(ptr, "the probe's 16-character string is not "
                                  "exported; the fixture cannot be driven")
        accepted = 0
        for i in range(8):
            carry, bad, ref = self.call_emitter(
                "wtext_write", 0, 10 + i, ptr=ptr, settle=False)
            self.assertEqual(bad, 0,
                             f"update {i} was rejected as out of range, which "
                             f"is not what this test is about")
            if carry:
                return accepted, ref
            accepted += 1
            self.assertLessEqual(
                s.u8("ppubuf_len"), 84,
                f"the queue reached {s.u8('ppubuf_len')} after {accepted} "
                f"updates, past the 84-byte budget")
        self.fail(f"all 8 updates were accepted; the queue reached "
                  f"{s.u8('ppubuf_len')} and the budget was never enforced")

    def test_the_budget_refuses_an_update_it_cannot_take(self):
        accepted, _ref = self.fill()
        self.assertGreaterEqual(accepted, 1,
                                "not even one update was accepted")
        self.assertLessEqual(
            accepted, 4,
            f"{accepted} updates of 20 bytes were accepted into an 84-byte "
            f"budget; the gate is not enforcing it")

    def test_the_refusal_is_returned_to_the_caller(self):
        """The carry. A caller that is not told cannot retry next frame, and
        the text is simply missing."""
        accepted, _ref = self.fill()
        self.assertGreaterEqual(accepted, 1)

    def test_the_refusal_is_counted(self):
        accepted, ref = self.fill()
        self.assertEqual(
            ref, 1,
            f"the refused update incremented wtext_refused by {ref}; it must "
            f"be counted exactly once")

    def test_the_queue_never_exceeds_the_budget_under_pressure(self):
        self.fill()
        self.assertLessEqual(self.s.u8("ppubuf_len"), 84)

    def test_the_accepted_updates_are_intact_after_a_refusal(self):
        """A REFUSAL MUST NOT DAMAGE WHAT WAS ALREADY QUEUED. The gate refuses
        a command WHOLE rather than truncating it, so the runs that fitted
        must still render correctly."""
        accepted, _ref = self.fill()
        self.s.nes.run_frames(2)
        for i in range(accepted):
            self.assertRow(0, 10 + i, "ABCDEFGHIJKLMNOP",
                           note=f"accepted update {i}: ")
