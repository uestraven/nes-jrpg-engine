"""Emulated tests for the M2-A far-call convention.

ASSIGNMENT 017 §4, §5 and §6. They run against `jrpg-probe-fixture`, a
TEST-ONLY build: the production engine plus `src/world/bank_probe.s` in
switchable PRG bank 2 and one conditional call site in `demo.s`'s main loop.
**The production ROM contains neither**, so PRG bank 2 stays `$FF` filler
there and no far call is ever made.

THE ORACLE IS THE PRG IMAGE, NOT THE ROM'S OPINION. `probe_entry` returns
`probe_table[tmp0 & 7] EOR (Y EOR $5A)` with its table in bank 2; the
expectation is recomputed here from that table read out of the PRG image.
Reading it through the mapper would map the bank in and change what the
running ROM sees; asking the ROM to check its own arithmetic would pass
whatever it did.

WHAT IS MEASURED RATHER THAN ASSERTED lives in
`tools/measure_farcall.py` and `evidence/m2a-farcall/farcall.txt`: the
round-trip cost, the stack depth, the mapper-write count and the NMI
coincidences. These tests assert the CONTRACT; that tool measures the COST.
"""
import unittest

import support

PROBE_XOR = 0x5A
#: `probe_entry`'s own bank, and the bank the engine keeps in window A.
PROBE_BANK = support.PROBE_BANK
TILESET_BANK, MAPS_BANK = 0, 1
R_PRG_A, R_PRG_B = 6, 7


class _Probe(unittest.TestCase):
    """Shared setup: a booted probe build and its bank-2 data."""

    def setUp(self):
        support.require_probe_build()
        self.s = support.ProbeSession()
        self.table = [self.s.bank_read(PROBE_BANK,
                                       self.s.addr("probe_table") + i)
                      for i in range(8)]

    def bank(self, index):
        return self.s.u8_at(self.s.addr("mmc3_banks") + index)

    def expect(self, frame):
        """`probe_entry`'s contract, recomputed from the authored table."""
        return self.table[frame & 7] ^ ((frame ^ PROBE_XOR) & 0xFF)

    def one_call(self):
        """Run to the next completed far call. -> (frame_count, A, P).

        Stepping to `far_call`'s `rts` is how the FLAG contract is checked:
        the ABI promises Z and N reflect the RETURNED value rather than the
        callee's own flags, and that is a property of the instruction stream
        rather than of anything in RAM.
        """
        s = self.s
        entry = s.addr("far_call")
        for _ in range(400_000):
            if s.nes.cpu.pc == entry:
                break
            s.nes.step_instruction()
        else:
            self.fail("no far call was reached; is the probe hook running?")
        depth = s.nes.cpu.sp
        frame = s.u8("frame_count")
        for _ in range(100_000):
            s.nes.step_instruction()
            if s.nes.cpu.sp > depth:
                return frame, s.nes.cpu.a, s.nes.cpu.p
        self.fail("the far call never returned")


class EmulatedBankedExecution(_Probe):
    """§6's six demonstrations, one test each."""

    def test_code_executes_from_a_switchable_bank(self):
        """§6.1. The PC must actually enter window A with bank 2 resident.

        Both halves matter: a PC in `$8000-$9FFF` with the TILESET resident
        would be executing compiled resource bytes, which is what invariant 11
        exists to forbid.
        """
        s = self.s
        entry = s.addr("far_call")
        for _ in range(400_000):
            if s.nes.cpu.pc == entry:
                break
            s.nes.step_instruction()
        seen = 0
        depth = s.nes.cpu.sp
        for _ in range(100_000):
            s.nes.step_instruction()
            if 0x8000 <= s.nes.cpu.pc <= 0x9FFF:
                seen += 1
                self.assertEqual(
                    self.bank(R_PRG_A), PROBE_BANK,
                    f"PC ${s.nes.cpu.pc:04X} is in window A while bank "
                    f"{self.bank(R_PRG_A)} is resident; invariant 11 requires "
                    f"the executing bank to be the resident one")
            if s.nes.cpu.sp > depth:
                break
        self.assertGreater(seen, 0,
                           "the far call never executed an instruction in "
                           "window A, so nothing ran from the switchable bank")

    def test_the_banked_routine_reads_its_own_banks_data(self):
        """§6.2, and the oracle is the authored table.

        `probe_table` is a distinctive pattern precisely so that a call into
        the wrong bank -- which is `$FF` filler -- cannot produce a matching
        answer. `tools/break_farcall_wrong_bank.py` is that control.
        """
        frame, a, _p = self.one_call()
        self.assertEqual(
            a, self.expect(frame),
            f"returned ${a:02X}; the bank-2 table says the answer for "
            f"frame_count ${frame:02X} is ${self.expect(frame):02X}")

    def test_the_banked_routine_calls_a_fixed_bank_service(self):
        """§6.3. `probe_service` lives in bank 63 and is reached from bank 2
        with an ordinary `jsr` -- the fixed banks are always mapped.

        Asserted by its effect rather than by tracing the call: the returned
        value contains `EOR $5A`, which only `probe_service` applies, so a
        return value that matched a table entry alone would fail.
        """
        frame, a, _p = self.one_call()
        without_service = self.table[frame & 7]
        self.assertEqual(a, self.expect(frame))
        if (frame ^ PROBE_XOR) & 0xFF:
            self.assertNotEqual(
                a, without_service,
                "the returned value is the raw table entry, so the "
                "fixed-bank service contributed nothing")

    def test_the_outgoing_bank_is_restored(self):
        """§6.5 and §5's residency-versus-drift distinction.

        Checked at two moments: bank 2 WHILE the callee runs is intentional
        temporary residency; bank 2 after the call would be drift.
        """
        s = self.s
        s.nes.run_frames(120)
        self.assertEqual(
            self.bank(R_PRG_A), TILESET_BANK,
            "window A does not hold the tileset at a frame boundary; the "
            "far call did not restore it")
        self.assertEqual(s.u16("probe_r6_bad"), 0,
                         "the ROM counted an unrestored bank")

    def test_window_b_is_untouched(self):
        """R7 is the maps and the convention must not touch it. §5."""
        s = self.s
        s.nes.run_frames(120)
        self.assertEqual(self.bank(R_PRG_B), MAPS_BANK)

    def test_the_returned_value_survives_the_restore(self):
        """The ABI's first promise: A comes back from the callee.

        `tools/break_farcall_return_context.py` removes the stash that makes
        this true, and this is the test it must fail.
        """
        # SEVERAL CALLS, because a lost stash returns the OUTGOING BANK
        # NUMBER -- 0 -- and a frame whose correct answer happens to be 0
        # would pass with the stash removed. Checking a few makes at least
        # one of them discriminating, and the test says so rather than
        # relying on luck.
        answers = []
        for _ in range(6):
            frame, a, _p = self.one_call()
            self.assertEqual(
                a, self.expect(frame),
                f"frame_count ${frame:02X}: returned ${a:02X}, the table "
                f"says ${self.expect(frame):02X}")
            answers.append(a)
        self.assertTrue(
            any(x != TILESET_BANK for x in answers),
            f"every observed answer was ${TILESET_BANK:02X}, which is also "
            f"what a lost stash returns, so this run could not discriminate")

    def test_the_returned_flags_follow_the_abi(self):
        """The ABI's flag contract, checked at `far_call`'s `rts`.

        C is PRESERVED from the callee -- `probe_entry` ends with `sec`.
        Z and N reflect the RETURNED value, not the callee's own flags, which
        is a consequence of the final `lda far_retv`.
        """
        frame, a, p = self.one_call()
        self.assertTrue(p & 0x01,
                        "the callee set C and the restore sequence lost it")
        self.assertEqual(bool(p & 0x02), a == 0,
                         f"Z is {bool(p & 0x02)} for a returned ${a:02X}")
        self.assertEqual(bool(p & 0x80), bool(a & 0x80),
                         f"N is {bool(p & 0x80)} for a returned ${a:02X}")
        self.assertEqual(a, self.expect(frame))

    def test_the_rom_reports_every_call_correct(self):
        """§6.4. The ROM's own checks, which are the ones it can make:
        the carry survived, the bank came back and window B is untouched."""
        s = self.s
        s.nes.run_frames(240)
        calls = s.u16("probe_calls")
        self.assertGreater(calls, 100, "the per-frame hook is not running")
        self.assertEqual(s.u16("probe_bad"), 0)
        self.assertEqual(s.u16("probe_r6_bad"), 0)
        self.assertEqual(s.u16("probe_ok"), calls,
                         f"{calls - s.u16('probe_ok')} call(s) failed a check "
                         f"the ROM makes")
        self.assertGreater(s.u16("probe_burst"), 0,
                           "the stress burst made no calls, so the NMI "
                           "coincidence was never created")


class EmulatedBankedInterruptSafety(_Probe):
    """§5, exercised rather than argued.

    An NMI during banked execution, and an NMI inside the bank-switching
    sequence itself -- between the write to `$8000` and the write to `$8001`.
    That window is what invariant 3 exists to make safe.
    """

    def _sweep(self, frames=240):
        """Step `frames` frames, recording NMI coincidences."""
        s = self.s
        nmi = s.addr("nmi_handler") if "nmi_handler" in s.sym else None
        prg = support.PROBE_ROM.with_suffix(".prg").read_bytes()
        nmi = prg[-6] | (prg[-5] << 8)
        entry = s.addr("far_call")
        in_call = in_nmi = False
        between = False
        depth = nmi_sp = None
        found_in_call = found_in_switch = 0
        orig = s.nes.cpu_write

        def hooked(addr, value):
            nonlocal between
            if addr == 0x8000:
                between = True
            elif addr == 0x8001:
                between = False
            return orig(addr, value)

        s.nes.cpu_write = hooked
        s.nes.cpu.write = hooked
        target = s.nes.frame + frames
        while s.nes.frame < target:
            pc, sp = s.nes.cpu.pc, s.nes.cpu.sp
            if pc == entry and not in_call:
                in_call, depth = True, sp
            if pc == nmi and not in_nmi:
                in_nmi, nmi_sp = True, sp
                if in_call:
                    found_in_call += 1
                    if between:
                        found_in_switch += 1
            s.nes.step_instruction()
            if in_nmi and s.nes.cpu.sp > nmi_sp:
                in_nmi = False
            if in_call and s.nes.cpu.sp > depth:
                in_call = False
        return found_in_call, found_in_switch

    def test_an_nmi_lands_during_banked_execution(self):
        in_call, _in_switch = self._sweep()
        self.assertGreater(
            in_call, 0,
            "no NMI landed inside a far call, so §5's first condition was "
            "not exercised. The stress burst exists to create this "
            "coincidence; check that probe_stress is running")

    def test_an_nmi_lands_inside_the_bank_switching_sequence(self):
        """BETWEEN the bank-select and bank-data writes.

        Invariant 3 -- the NMI writes no MMC3 register -- is what makes this
        safe without masking interrupts, and this is the test that the
        condition is reached rather than reasoned about.
        """
        _in_call, in_switch = self._sweep()
        self.assertGreater(
            in_switch, 0,
            "no NMI landed between the write to $8000 and the write to "
            "$8001, so §5's second condition was not exercised")

    def test_the_mapper_survives_the_coincidence(self):
        """The point of the two tests above: nothing breaks.

        Checked AFTER the sweep, on the ROM's own counters and the shadow.
        """
        in_call, in_switch = self._sweep()
        self.assertGreater(in_call, 0)
        self.assertGreater(in_switch, 0)
        s = self.s
        self.assertEqual(s.u16("probe_bad"), 0,
                         "a far call failed a check during the sweep that "
                         "exercised NMI coincidence")
        self.assertEqual(s.u16("probe_r6_bad"), 0)
        self.assertEqual(self.bank(R_PRG_A), TILESET_BANK)
        self.assertEqual(self.bank(R_PRG_B), MAPS_BANK)

    def test_the_nmi_never_writes_a_mapper_register(self):
        """INVARIANT 3, asserted on this build rather than assumed.

        It is the premise the whole convention rests on: if the handler wrote
        a mapper register, an NMI between the select and data writes would
        corrupt the switch and no amount of care in `far_call` would help.
        """
        s = self.s
        prg = support.PROBE_ROM.with_suffix(".prg").read_bytes()
        nmi = prg[-6] | (prg[-5] << 8)
        writes = []
        in_nmi, nmi_sp = False, None
        orig = s.nes.cpu_write

        def hooked(addr, value):
            if in_nmi and (0x8000 <= addr <= 0xFFFF):
                writes.append((s.nes.cpu.pc, addr, value))
            return orig(addr, value)

        s.nes.cpu_write = hooked
        s.nes.cpu.write = hooked
        target = s.nes.frame + 180
        while s.nes.frame < target:
            if s.nes.cpu.pc == nmi and not in_nmi:
                in_nmi, nmi_sp = True, s.nes.cpu.sp
            s.nes.step_instruction()
            if in_nmi and s.nes.cpu.sp > nmi_sp:
                in_nmi = False
        self.assertEqual(writes[:4], [],
                         f"the NMI handler wrote {len(writes)} mapper "
                         f"register(s): {writes[:4]}")


class EmulatedBankedWorldUnaffected(_Probe):
    """§8: the exploration engine still works with far calls running.

    Not a substitute for the production regression suite, which runs against
    the production ROM. This checks that the convention does not break the
    engine in the build that exercises it -- a different claim, and the one
    the probe build can make.
    """

    def test_the_world_still_renders_correctly(self):
        """The displayed attribute palettes, against the compiled map.

        The same oracle the world tests use, on the build that makes 2,000-odd
        far calls per hundred frames.
        """
        import test_emulated_world as tew
        s = self.s
        s.nes.run_frames(120)
        bad = tew.displayed_palette_mismatches(s, s.u8("demo_map"))
        self.assertEqual(bad[:6], [],
                         f"{len(bad)} displayed palette regions wrong while "
                         f"far calls were running")

    def test_the_player_still_moves(self):
        s = self.s
        before = (s.u8("player_mt_x"), s.u8("player_mt_y"))
        s.nes.set_buttons(0, support.BUTTON_DOWN)
        s.nes.run_frames(80)
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(20)
        self.assertNotEqual(
            (s.u8("player_mt_x"), s.u8("player_mt_y")), before,
            "the player did not move; the probe hooks have broken movement")

    def test_animated_water_still_advances(self):
        """A CORRECTION MADE DURING M2-A, pinned so it cannot regress.

        The stress burst first ran on EVERY frame, which halved the main
        loop's rate: `water_tick` then only ever saw odd frame counts,
        `frame_count & 15 == 0` was never true, and the animation silently
        stopped. A fixture that disables a production subsystem is not a
        fixture of the production engine.
        """
        s = self.s
        defs = support.world_defs(support.PROBE_GEN)
        approved = {defs[f"WATER_BANK{i}"]
                    for i in range(defs["WATER_FRAMES"])}
        seen = set()
        for _ in range(defs["WATER_PERIOD"] * defs["WATER_FRAMES"] + 16):
            s.nes.run_frames(1)
            seen.add(self.bank(0))
        self.assertTrue(seen <= approved,
                        f"R0 took unapproved banks {sorted(seen - approved)}")
        self.assertGreater(
            len(seen), 1,
            f"R0 never changed (stuck at {sorted(seen)}): the probe hooks "
            f"have stopped the water animation advancing")


if __name__ == "__main__":
    unittest.main()
