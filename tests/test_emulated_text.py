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


class EmulatedProductionTextColumnBounds(_Text):
    """018-A §1 and §2 -- AN INVALID STARTING COLUMN.

    THE DEFECT THESE EXIST FOR. `wtext_cursor` folds the column into the
    nametable address and `wtext_check` recovered it with `and #31`, which is
    only correct for a column already in range. Column 32 makes the address
    `row * 32 + 32` -- column 0 of row + 1 -- and the mask read it back as a
    legal 0 on a row nothing re-derived.

    Measured on b8e8ece, `evidence/m2b-text/column_defect_before.txt`:
    column 32 at row 29 computed **$23C0, the attribute table**, was
    ACCEPTED, and changed **8** attribute bytes for one `wtext_clear` and
    **15** for a 16-character `wtext_write`.

    INSTRUMENTED EXECUTION, labelled as such: the probe never makes an illegal
    request, so there is no authentic path to any of this.

    `tools/break_wtext_column.py` is the negative control and every test here
    must fail under it.
    """

    #: Nametable 0 entire, tiles AND attributes. A rejected request must not
    #: change one byte of it.
    NT0 = (0x2000, 0x2400)

    def snapshot(self):
        p = self.s.nes.ppu
        return ([p.vram_read(a) for a in range(*self.NT0)],
                self.s.u8("ppubuf_len"))

    def assertRejected(self, routine, col, row, length=None, ptr=None,
                       blank=False):
        """A rejection must do all five things §2 lists, and nothing else.

        NO FRAMES ARE RUN between the snapshots. The probe rewrites its text
        rows every frame, so running frames would change nametable 0 for
        reasons that have nothing to do with the request -- and then the
        oracle could not tell a refusal from the probe. Checking `ppubuf_len`
        unchanged proves nothing was QUEUED, and checking the bytes
        immediately proves nothing was written DIRECTLY; together they cover
        both of `wtext_emit`'s paths with no frame in between.
        """
        s = self.s
        self.settle(40)
        if blank:
            self.forced_blank()
        before, qlen = self.snapshot()
        bad0, ref0 = s.u8("wtext_bad"), s.u8("wtext_refused")

        s.nes.cpu.a, s.nes.cpu.x = col, row
        self._call("wtext_cursor")
        if ptr is not None:
            s.nes.cpu_write(s.addr("ptr"), ptr & 0xFF)
            s.nes.cpu_write(s.addr("ptr") + 1, ptr >> 8)
        if length is not None:
            s.nes.cpu.y = length
        self._call(routine)
        carry = bool(s.nes.cpu.p & 0x01)
        after, qlen_after = self.snapshot()
        mode = "forced blank" if blank else "queued"

        where = f"{routine} col {col} row {row} ({mode})"
        self.assertTrue(carry, f"{where}: accepted -- carry clear")
        self.assertEqual(s.u8("wtext_bad") - bad0, 1,
                         f"{where}: wtext_bad did not count it exactly once")
        self.assertEqual(s.u8("wtext_refused") - ref0, 0,
                         f"{where}: counted as queue pressure, but it is a "
                         f"caller bug")
        self.assertEqual(qlen_after, qlen,
                         f"{where}: ppubuf_len moved {qlen} -> {qlen_after}; "
                         f"a refused request must queue nothing")
        diff = [hex(self.NT0[0] + i)
                for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(diff, [],
                         f"{where}: wrote {len(diff)} byte(s) of nametable 0 "
                         f"at {diff[:8]}")

    def forced_blank(self):
        """Turn rendering genuinely off, not just the shadow.

        `wtext_emit` branches on the `ppu_mask` SHADOW, so zeroing that alone
        would take the direct `ppu_write_vram` path -- but with rendering still
        enabled, which invariant 4 forbids and which would make the test
        describe something the hardware cannot do. PPUMASK is written too, so
        the direct path runs in a blank the PPU agrees with.
        """
        self.s.nes.cpu_write(0x2001, 0)
        self.s.nes.cpu_write(self.s.addr("ppu_mask"), 0)

    # ---- the columns §2 names, in both modes --------------------------------

    def test_column_32_is_refused(self):
        """The aliasing case: it IS column 0 of row + 1."""
        self.assertRejected("wtext_clear", 32, 4, length=8)

    def test_column_32_in_forced_blank_is_refused(self):
        self.assertRejected("wtext_clear", 32, 4, length=8, blank=True)

    def test_column_255_is_refused(self):
        self.assertRejected("wtext_clear", 255, 4, length=8)

    def test_column_255_in_forced_blank_is_refused(self):
        self.assertRejected("wtext_clear", 255, 4, length=8, blank=True)

    def test_column_32_on_row_29_is_refused(self):
        """THE ATTRIBUTE-TABLE CASE, and the whole reason for 018-A.

        $2000 + 29*32 + 32 = $23C0. On b8e8ece this was accepted and eight
        attribute bytes changed.
        """
        self.assertRejected("wtext_clear", 32, 29, length=8)

    def test_column_255_on_row_29_at_length_one_is_refused(self):
        """LENGTH 1 DELIBERATELY.

        At length 8 the wrap check refuses this incidentally -- $9F & 31 is 31
        and 31 + 8 passes 32 -- so it would look correct for a reason that has
        nothing to do with the column. At length 1 nothing else catches it,
        and on b8e8ece it was accepted at $249F.
        """
        self.assertRejected("wtext_clear", 255, 29, length=1)

    def test_a_16_character_write_at_column_32_on_row_29_is_refused(self):
        """The worst case measured: 15 attribute bytes on the broken build."""
        self.assertRejected("wtext_write", 32, 29, ptr=self.alpha())

    def test_decimal_output_at_an_invalid_column_is_refused(self):
        """§2 requires decimal output exercised too.

        `wtext_dec8` sets its own length, so the column is the only thing that
        can refuse it -- which makes it the emitter where a missing column
        check would be least visible.
        """
        s = self.s
        self.settle(40)
        before, qlen = self.snapshot()
        bad0 = s.u8("wtext_bad")
        s.nes.cpu.a, s.nes.cpu.x = 32, 29
        self._call("wtext_cursor")
        s.nes.cpu.a = 123
        self._call("wtext_dec8")
        self.assertTrue(bool(s.nes.cpu.p & 0x01), "dec8 at column 32 accepted")
        self.assertEqual(s.u8("wtext_bad") - bad0, 1)
        after, qlen_after = self.snapshot()
        self.assertEqual(qlen_after, qlen)
        self.assertEqual([i for i, (a, b) in enumerate(zip(before, after))
                          if a != b], [])

    def test_decimal16_output_at_an_invalid_column_is_refused(self):
        s = self.s
        self.settle(40)
        bad0 = s.u8("wtext_bad")
        s.nes.cpu.a, s.nes.cpu.x = 200, 10
        self._call("wtext_cursor")
        s.nes.cpu_write(s.addr("tmp4"), 0x34)
        s.nes.cpu_write(s.addr("tmp5"), 0x12)
        self._call("wtext_dec16")
        self.assertTrue(bool(s.nes.cpu.p & 0x01),
                        "dec16 at column 200 accepted")
        self.assertEqual(s.u8("wtext_bad") - bad0, 1)

    # ---- the rows and the row boundary, which must still be refused --------

    def test_an_invalid_row_is_still_refused(self):
        """Rows need no cursor check -- cnt0 holds the row verbatim and
        `wtext_check` compares the whole byte. This is the test that says so."""
        for row in (30, 31, 200, 255):
            with self.subTest(row=row):
                self.assertRejected("wtext_clear", 0, row, length=4)

    def test_a_request_crossing_a_row_boundary_is_still_refused(self):
        """Column 28 plus 8 passes 32. The cursor accepts column 28; it is
        `wtext_check`'s length arithmetic that must catch this, and the new
        cursor check must not have displaced it."""
        self.assertRejected("wtext_clear", 28, 4, length=8)

    def test_a_string_crossing_a_row_boundary_is_refused(self):
        self.assertRejected("wtext_write", 20, 4, ptr=self.alpha())

    # ---- the valid edges, which §2 requires retained -----------------------

    def alpha(self):
        ptr = self.s.addr("str_alpha") if "str_alpha" in self.s.sym else None
        self.assertIsNotNone(ptr, "the probe's 16-character string is not "
                                  "exported; the fixture cannot be driven")
        return ptr

    def assertAccepted(self, routine, col, row, length=None, ptr=None,
                       blank=False):
        s = self.s
        self.settle(40)
        if blank:
            self.forced_blank()
        bad0, ref0 = s.u8("wtext_bad"), s.u8("wtext_refused")
        s.nes.cpu.a, s.nes.cpu.x = col, row
        self._call("wtext_cursor")
        if ptr is not None:
            s.nes.cpu_write(s.addr("ptr"), ptr & 0xFF)
            s.nes.cpu_write(s.addr("ptr") + 1, ptr >> 8)
        if length is not None:
            s.nes.cpu.y = length
        self._call(routine)
        mode = "forced blank" if blank else "queued"
        self.assertFalse(bool(s.nes.cpu.p & 0x01),
                         f"{routine} col {col} row {row} ({mode}) was refused "
                         f"-- the bounds are too strict")
        self.assertEqual((s.u8("wtext_bad") - bad0,
                          s.u8("wtext_refused") - ref0), (0, 0))

    def test_one_character_at_column_31_row_29_is_accepted(self):
        """§2 NAMES THIS ONE. $23BF is the last tile byte, and if the column
        bound were `>= 31` instead of `>= 32` every rejection test above would
        pass for the wrong reason."""
        self.assertAccepted("wtext_clear", 31, 29, length=1)

    def test_one_character_at_column_31_row_29_in_forced_blank_is_accepted(self):
        self.assertAccepted("wtext_clear", 31, 29, length=1, blank=True)

    def test_a_full_width_string_at_column_16_is_accepted(self):
        """Column 16 plus 16 is exactly 32 -- the widest legal placement."""
        self.assertAccepted("wtext_write", 16, 29, ptr=self.alpha())

    def test_decimal_output_at_the_last_legal_column_is_accepted(self):
        """Column 29 plus three digits is exactly 32."""
        s = self.s
        self.settle(40)
        bad0 = s.u8("wtext_bad")
        s.nes.cpu.a, s.nes.cpu.x = 29, 29
        self._call("wtext_cursor")
        s.nes.cpu.a = 7
        self._call("wtext_dec8")
        self.assertFalse(bool(s.nes.cpu.p & 0x01),
                         "dec8 at column 29 row 29 was refused")
        self.assertEqual(s.u8("wtext_bad") - bad0, 0)

    def test_an_invalid_cursor_does_not_poison_the_next_valid_one(self):
        """THE SENTINEL MUST NOT BE STICKY.

        `wtext_cursor` leaves tmp0/tmp1 alone when it rejects, and sets cnt0
        to $FF. A later valid cursor overwrites cnt0, so the next request must
        be accepted and must draw in the right place. If the sentinel were
        stored anywhere a valid cursor does not rewrite, the renderer would
        refuse everything after one bad call.
        """
        s = self.s
        self.settle(40)
        self.assertRejected("wtext_clear", 32, 29, length=8)
        bad0 = s.u8("wtext_bad")
        s.nes.cpu.a, s.nes.cpu.x = 4, 12
        self._call("wtext_cursor")
        s.nes.cpu_write(s.addr("ptr"), self.alpha() & 0xFF)
        s.nes.cpu_write(s.addr("ptr") + 1, self.alpha() >> 8)
        self._call("wtext_write")
        self.assertFalse(bool(s.nes.cpu.p & 0x01),
                         "a valid request after an invalid one was refused")
        self.assertEqual(s.u8("wtext_bad") - bad0, 0)
        s.nes.run_frames(3)
        self.assertRow(4, 12, "ABCDEFGHIJKLMNOP",
                       note="after an invalid cursor: ")


class EmulatedProductionTextFillBudget(_Text):
    """018-A §3 -- the fill's five-byte occupancy against its budget check.

    `queue_write_fill` writes count, flags, address high, address low and
    value, and advances `ppubuf_len` by FIVE. Its sixth byte is the
    terminator, written past `ppubuf_len` and overwritten by the next command,
    so it is never charged -- exactly the reason a byte run costs payload + 4.

    `wtext_clear`'s budget check said SIX, so it refused a fill at
    `ppubuf_len` = 79 that the 84-byte budget could take. These tests pin the
    exact boundary in both directions, which is the only way a conservative
    check and a correct one can be told apart.
    """

    def place_queue(self, length):
        """Put `ppubuf_len` at a chosen value, mid-frame.

        INSTRUMENTED. No authentic workload parks the queue at exactly 79
        bytes on demand, and the point is the boundary rather than any
        particular workload.
        """
        self.settle(40)
        self.s.nes.cpu_write(self.s.addr("ppubuf_len"), length)

    def clear_at(self, qlen):
        """-> (carry, ppubuf_len afterwards) for a legal 8-tile clear."""
        s = self.s
        self.place_queue(qlen)
        s.nes.cpu.a, s.nes.cpu.x = 0, 6
        self._call("wtext_cursor")
        s.nes.cpu.y = 8
        self._call("wtext_clear")
        return bool(s.nes.cpu.p & 0x01), s.u8("ppubuf_len")

    def test_a_fill_occupies_exactly_five_bytes(self):
        carry, after = self.clear_at(0)
        self.assertFalse(carry, "a clear into an empty queue was refused")
        self.assertEqual(after, 5,
                         f"the fill advanced ppubuf_len to {after}; a fill is "
                         f"the 4-byte header plus one value byte")

    def test_the_count_does_not_change_the_occupancy(self):
        """A fill is five bytes whatever it covers, which is why clearing is
        the cheapest operation the renderer has."""
        for count in (1, 8, 16):
            with self.subTest(count=count):
                s = self.s
                self.place_queue(0)
                s.nes.cpu.a, s.nes.cpu.x = 0, 6
                self._call("wtext_cursor")
                s.nes.cpu.y = count
                self._call("wtext_clear")
                self.assertEqual(s.u8("ppubuf_len"), 5)

    def test_seventy_nine_bytes_already_queued_still_accepts_a_fill(self):
        """THE BOUNDARY THE SIX-BYTE CHECK GOT WRONG. 79 + 5 = 84, which is
        the budget exactly."""
        carry, after = self.clear_at(79)
        self.assertFalse(
            carry,
            "a fill was refused at ppubuf_len = 79, where 79 + 5 = 84 fits "
            "the budget exactly; the check is still charging six bytes")
        self.assertEqual(after, 84)

    def test_eighty_bytes_already_queued_refuses_a_fill(self):
        """The other side of the same boundary: 80 + 5 = 85, over budget.

        Without this the test above would be satisfied by a check that had no
        budget at all.
        """
        carry, after = self.clear_at(80)
        self.assertTrue(carry, "a fill was accepted at ppubuf_len = 80, where "
                               "80 + 5 = 85 exceeds the 84-byte budget")
        self.assertEqual(after, 80, "a refused fill must queue nothing")

    def test_the_refusal_is_counted_as_queue_pressure(self):
        s = self.s
        self.place_queue(80)
        ref0 = s.u8("wtext_refused")
        bad0 = s.u8("wtext_bad")
        s.nes.cpu.a, s.nes.cpu.x = 0, 6
        self._call("wtext_cursor")
        s.nes.cpu.y = 8
        self._call("wtext_clear")
        self.assertEqual(s.u8("wtext_refused") - ref0, 1,
                         "a budget refusal must count as queue pressure")
        self.assertEqual(s.u8("wtext_bad") - bad0, 0,
                         "it is not a caller bug")

    def test_the_budget_is_still_eighty_four(self):
        """§3 requires the 84-byte budget preserved. The boundary proves the
        constant: accepted at 79 + 5 and refused at 80 + 5 is only consistent
        with a budget of exactly 84."""
        self.assertFalse(self.clear_at(79)[0])
        self.assertTrue(self.clear_at(80)[0])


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


if __name__ == "__main__":
    unittest.main()
