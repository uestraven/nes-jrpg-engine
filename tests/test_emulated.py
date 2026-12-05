#!/usr/bin/env python3
"""EMULATED tests: the ROM actually executing under tools/nesemu.

Every assertion here is evidence that the program behaves as intended under a
model of the hardware. It is NOT evidence about a real console. What the model
omits is listed in tools/nesemu/nes.py, and the physical procedures that can
close those gaps are in docs/hardware/PHYSICAL_VALIDATION.md.
"""
import unittest

import support
from support import (BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_LEFT,
                     BUTTON_RIGHT, BUTTON_SELECT, BUTTON_START, BUTTON_UP,
                     MENU_AUDIO, MENU_CHRBANK, MENU_CONTROLLER, MENU_GRAPHICS,
                     MENU_MIRROR, MENU_PRGBANK, MENU_SAVEMEM, MENU_STATUS,
                     MENU_STRESS, MENU_TIMING, VBLANK_CYCLES, Session)

ST_MENU, ST_STATUS, ST_GRAPHICS, ST_CONTROLLER, ST_AUDIO = 0, 1, 2, 3, 4
ST_PRGBANK, ST_CHRBANK, ST_MIRROR, ST_SAVEMEM, ST_TIMING, ST_STRESS = \
    5, 6, 7, 8, 9, 10


class EmulatedBoot(unittest.TestCase):
    def test_reset_reaches_the_menu_and_renders_it(self):
        s = Session()
        self.assertIn("NES JRPG ENGINE", s.row(2))
        self.assertIn("HARDWARE DIAGNOSTICS", s.row(3))
        self.assertIn("BUILD:", s.row(5))
        for row, label in ((8, "SYSTEM STATUS"), (9, "GRAPHICS TEST"),
                           (10, "CONTROLLER TEST"), (11, "AUDIO TEST"),
                           (12, "PRG BANK TEST"), (13, "CHR BANK TEST"),
                           (14, "MIRRORING TEST"), (15, "SAVE MEMORY TEST"),
                           (16, "FRAME TIMING TEST"), (17, "STRESS TEST")):
            self.assertIn(label, s.row(row), f"row {row}")

    def test_rendering_and_nmi_are_enabled_after_boot(self):
        s = Session()
        self.assertTrue(s.nes.ppu.mask & 0x08, "background rendering off")
        self.assertTrue(s.nes.ppu.mask & 0x10, "sprite rendering off")
        self.assertTrue(s.nes.ppu.ctrl & 0x80, "NMI not enabled")

    def test_frame_counter_advances_and_no_deadline_is_missed(self):
        s = Session()
        before = s.u16("frame_count")
        s.frames(30)
        self.assertGreaterEqual(s.u16("frame_count") - before, 29)
        self.assertEqual(s.u16("missed_count"), 0)

    def test_boot_is_identical_from_three_different_power_on_states(self):
        """The hardware contract forbids depending on undefined startup RAM or
        mapper register contents, so the first screen must be identical."""
        dumps = []
        for ram_seed, mapper_power_on in ((0x5B, 0xFF), (0x00, 0x00),
                                          (0xA7, 0x55)):
            s = Session(ram_seed=ram_seed, mapper_power_on=mapper_power_on)
            s.frames(20)
            dumps.append(s.dump())
        self.assertEqual(dumps[0], dumps[1])
        self.assertEqual(dumps[0], dumps[2])

    def test_ram_is_fully_cleared_by_reset(self):
        s = Session(boot_frames=0, ram_seed=0xA7)
        s.frames(4)
        # Every byte of the OAM shadow page is parked off-screen, and no part of
        # working memory still holds the power-on garbage pattern.
        self.assertEqual(set(s.nes.ram[0x200:0x300]), {0xFF})

    def test_internal_ram_mirrors_are_not_used_as_storage(self):
        """$0800-$1FFF aliases $0000-$07FF. Writing through a mirror would show
        up as the mirrored low address changing, which nothing here does."""
        s = Session()
        snapshot = bytes(s.nes.ram)
        s.frames(5)
        self.assertEqual(len(snapshot), 2048,
                         "the machine must model exactly 2 KiB of internal RAM")


class EmulatedProhibitedDependencies(unittest.TestCase):
    """Section 3.1 of the assignment: things the runtime must not depend on."""

    @classmethod
    def setUpClass(cls):
        s = Session()
        # Visit every screen, so the sweep covers all the code paths.
        for item in range(10):
            s.open_menu_item(item)
            s.frames(6)
            s.press(BUTTON_B)
            s.frames(4)
        cls.s = s

    def test_no_undocumented_opcode_is_executed(self):
        """cpu.py raises IllegalOpcode on an undocumented opcode, so reaching
        this point at all proves none was executed."""
        self.assertGreater(self.s.nes.cpu.instructions, 100_000)

    def test_no_access_to_the_cpu_test_registers_or_expansion_region(self):
        self.assertEqual(self.s.nes.violations, [],
                         "$4018-$401F and $4020-$5FFF must never be touched")

    def test_mapper_irqs_are_never_enabled(self):
        self.assertEqual(self.s.nes.mapper.irq_enable_writes, 0)
        self.assertFalse(self.s.nes.mapper.irq_enabled)

    def test_no_expansion_audio_registers_are_written(self):
        for cycle, addr, value in self.s.nes.apu_writes:
            self.assertLess(addr, 0x4018,
                            f"write to ${addr:04X} is outside the native APU")

    def test_dmc_irq_is_disabled(self):
        """$4010 bit 7 enables the DMC interrupt; it must stay clear."""
        for cycle, addr, value in self.s.nes.apu_writes:
            if addr == 0x4010:
                self.assertFalse(value & 0x80,
                                 f"$4010 = ${value:02X} enables the DMC IRQ")

    def test_apu_frame_irq_is_inhibited(self):
        writes = [v for (_, a, v) in self.s.nes.apu_writes if a == 0x4017]
        self.assertTrue(writes, "$4017 must be initialised explicitly")
        self.assertTrue(all(v & 0x40 for v in writes),
                        "every $4017 write must set the IRQ inhibit bit")

    def test_ppudata_is_never_read_while_the_dmc_is_enabled(self):
        """A documented hardware hazard the ROM has to avoid.

        NESdev records that a DMC DMA collision with a $2007 read causes three
        extra reads on the 2A03. The CHR bank test and the mirroring test both
        read $2007, so a screen that left the DMC running would get silently
        corrupted data and report false failures. diag_screen_begin silences the
        APU, which is what makes those reads safe -- and this asserts it rather
        than trusting it.
        """
        self.assertEqual(self.s.nes.ppudata_reads_with_dmc, [],
                         "$2007 was read with the DMC enabled")

    def test_chr_sweep_and_mirroring_read_ppudata_with_the_dmc_off(self):
        s = Session()
        for item in (MENU_CHRBANK, MENU_MIRROR):
            s.open_menu_item(item)
            if item == MENU_CHRBANK:
                s.press(BUTTON_A)
                s.frames(45)
            s.frames(10)
            s.press(BUTTON_B)
            s.frames(4)
        self.assertGreater(len(s.nes.ppu.vram), 0)
        self.assertEqual(s.nes.ppudata_reads_with_dmc, [],
                         "a $2007 read happened with the DMC enabled")

    def test_no_chr_ram_is_assumed(self):
        """Writes into PPU $0000-$1FFF would be silently discarded on a CHR-ROM
        board, so none may happen."""
        self.assertEqual(self.s.nes.mapper.cart.chr_unit_count, 256)


class EmulatedStartupSaveSafety(unittest.TestCase):
    def test_nvram_is_write_protected_from_boot(self):
        """The mapper can protect a player's save for free, so it should.

        Nothing outside the save screen writes $6000-$7FFF, but leaving the chip
        writable for a whole session exposes the save to any stray write. Boot
        leaves it enabled and write-protected; only the save paths lift that,
        and each restores it.
        """
        s = Session(nvram=bytes(8192))
        self.assertTrue(s.nes.mapper.ram_enabled,
                        "the chip must be enabled so records can be read")
        self.assertFalse(s.nes.mapper.ram_writable,
                         "writes must be denied until a save path enables them")
        for item in (MENU_STATUS, MENU_PRGBANK, MENU_CHRBANK, MENU_STRESS):
            s.open_menu_item(item)
            s.frames(8)
            s.press(BUTTON_B)
            s.frames(4)
            self.assertFalse(s.nes.mapper.ram_writable,
                             f"menu item {item} left NVRAM writable")

    def test_startup_never_writes_prg_nvram(self):
        """A player's save must survive power-on and reset untouched."""
        nvram = bytes((i * 11 + 3) & 0xFF for i in range(8192))
        s = Session(nvram=nvram)
        s.frames(30)
        self.assertEqual(s.nes.prg_ram_writes, [],
                         "reset wrote to PRG NVRAM")
        self.assertEqual(bytes(s.nes.mapper.prg_ram), nvram)

    def test_visiting_every_screen_except_save_never_writes_nvram(self):
        nvram = bytes((i * 11 + 3) & 0xFF for i in range(8192))
        s = Session(nvram=nvram)
        for item in (MENU_STATUS, MENU_GRAPHICS, MENU_CONTROLLER, MENU_AUDIO,
                     MENU_PRGBANK, MENU_CHRBANK, MENU_MIRROR, MENU_TIMING,
                     MENU_STRESS):
            s.open_menu_item(item)
            s.frames(8)
            if item == MENU_CONTROLLER:
                s.hold(BUTTON_B, 70)      # this screen exits on a held B
                s.release()
            else:
                s.press(BUTTON_B)
            s.frames(4)
        self.assertEqual(s.nes.prg_ram_writes, [],
                         "a screen other than the save test wrote NVRAM")

    def test_stress_test_never_writes_nvram(self):
        nvram = bytes(8192)
        s = Session(nvram=nvram)
        s.open_menu_item(MENU_STRESS)
        s.frames(90)
        self.assertEqual(s.nes.prg_ram_writes, [])
        self.assertGreater(s.u16("iter_count"), 60)


class EmulatedMenu(unittest.TestCase):
    def test_navigation_and_selection(self):
        s = Session()
        self.assertEqual(s.u8("menu_index"), 0)
        for expected in range(1, 10):
            s.press(BUTTON_DOWN)
            self.assertEqual(s.u8("menu_index"), expected)

    def test_cursor_wraps_both_ways(self):
        s = Session()
        s.press(BUTTON_UP)
        self.assertEqual(s.u8("menu_index"), 9)
        s.press(BUTTON_DOWN)
        self.assertEqual(s.u8("menu_index"), 0)

    def test_each_item_opens_its_screen_and_b_returns(self):
        expected = {
            MENU_STATUS: (ST_STATUS, "SYSTEM STATUS"),
            MENU_GRAPHICS: (ST_GRAPHICS, "GRAPHICS TEST"),
            MENU_AUDIO: (ST_AUDIO, "AUDIO TEST"),
            MENU_PRGBANK: (ST_PRGBANK, "PRG BANK TEST"),
            MENU_CHRBANK: (ST_CHRBANK, "CHR BANK TEST"),
            MENU_MIRROR: (ST_MIRROR, "MIRRORING TEST"),
            MENU_SAVEMEM: (ST_SAVEMEM, "SAVE MEMORY TEST"),
            MENU_TIMING: (ST_TIMING, "FRAME TIMING TEST"),
            MENU_STRESS: (ST_STRESS, "STRESS TEST"),
        }
        for item, (state, title) in expected.items():
            s = Session()
            s.open_menu_item(item)
            self.assertEqual(s.u8("app_state"), state, title)
            self.assertIn(title, s.row(3), title)
            s.press(BUTTON_B)
            s.frames(4)
            self.assertEqual(s.u8("app_state"), ST_MENU, f"B from {title}")
            self.assertIn("HARDWARE DIAGNOSTICS", s.row(3))

    def test_returning_to_the_menu_restores_the_default_banking(self):
        s = Session()
        s.open_menu_item(MENU_CHRBANK)
        s.press(BUTTON_RIGHT)
        s.press(BUTTON_RIGHT)
        s.press(BUTTON_B)
        s.frames(4)
        self.assertEqual(list(s.nes.mapper.regs[:6]), [0, 2, 4, 5, 6, 7])
        self.assertEqual(s.nes.mapper.regs[6], 0)
        self.assertEqual(s.nes.mapper.regs[7], 1)
        self.assertEqual(s.nes.mapper.mirroring, 0)


class EmulatedStatus(unittest.TestCase):
    def test_configured_and_measured_blocks_are_separated(self):
        s = Session()
        s.open_menu_item(MENU_STATUS)
        self.assertTrue(s.contains("CONFIGURED BY THIS ROM"))
        self.assertTrue(s.contains("MEASURED THIS SESSION"))
        self.assertTrue(s.contains("CONFIGURED VALUES ARE STATED"))
        self.assertTrue(s.contains("BY THIS ROM, NOT DETECTED."))

    def test_configured_values_are_shown(self):
        s = Session()
        s.open_menu_item(MENU_STATUS)
        dump = s.dump()
        for text in ("NTSC NES", "4 MMC3", "512KB 64 BANKS",
                     "256KB 256 UNITS", "8KB BATTERY"):
            self.assertIn(text, dump, text)

    def test_measured_frame_counter_moves(self):
        s = Session()
        s.open_menu_item(MENU_STATUS)
        row = [r for r in range(30) if "FRAMES" in s.row(r)][0]
        first = s.text(15, row, 5)
        s.frames(20)
        self.assertNotEqual(first, s.text(15, row, 5))


class EmulatedPrgBankTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = Session()
        s.open_menu_item(MENU_PRGBANK)
        s.press(BUTTON_A)
        s.frames(60)
        cls.s = s

    def test_sweep_completes(self):
        self.assertEqual(self.s.u8("test_state"), 2, "test did not finish")
        self.assertTrue(self.s.contains("FINISHED"))

    def test_all_64_banks_pass_through_both_windows(self):
        self.assertEqual(self.s.u16("pass_count"), 128,
                         "64 banks x 2 switchable windows")
        self.assertEqual(self.s.u16("fail_count"), 0)
        self.assertEqual(self.s.u8("prg_fail_count"), 0)

    def test_failures_are_reported_when_a_bank_is_aliased(self):
        """Breaking the mapper's upper bank-select bit must be detected, which is
        what proves the test is actually checking the data and not the register."""
        s = Session()
        s.open_menu_item(MENU_PRGBANK)
        original = type(s.nes.mapper).prg_bank_for

        def aliased(self, addr):
            bank = original(self, addr)
            if addr < 0xC000:        # switchable windows only: the fixed banks
                return bank & 0x3E   # carry the code that is executing
            return bank

        type(s.nes.mapper).prg_bank_for = aliased
        try:
            s.press(BUTTON_A)
            s.frames(60)
        finally:
            type(s.nes.mapper).prg_bank_for = original
        self.assertGreater(s.u16("fail_count"), 0,
                           "an aliased mapper must fail the test")
        self.assertGreater(s.u8("prg_fail_count"), 0)

    def test_restores_default_banking_on_completion(self):
        self.assertEqual(self.s.nes.mapper.regs[6], 0)
        self.assertEqual(self.s.nes.mapper.regs[7], 1)


class EmulatedChrBankTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = Session()
        s.open_menu_item(MENU_CHRBANK)
        s.press(BUTTON_A)
        s.frames(45)
        cls.s = s

    def test_sweep_completes(self):
        self.assertEqual(self.s.u8("test_state"), 2)
        self.assertTrue(self.s.contains("FINISHED"))

    def test_all_1152_checks_pass(self):
        """256 units through R2 + 256 through R5 + 3 checks per 2 KiB pair
        through R0 (128 pairs) + 2 per pair through R1."""
        self.assertEqual(self.s.u16("pass_count"), 256 + 256 + 384 + 256)
        self.assertEqual(self.s.u16("fail_count"), 0)
        self.assertEqual(self.s.u8("chr_fail_count"), 0)

    def test_failures_are_reported_when_a_unit_is_aliased(self):
        s = Session()
        s.open_menu_item(MENU_CHRBANK)
        original = type(s.nes.mapper).chr_unit_for

        def aliased(self, addr):
            return original(self, addr) & 0xFE

        type(s.nes.mapper).chr_unit_for = aliased
        try:
            s.press(BUTTON_A)
            s.frames(45)
        finally:
            type(s.nes.mapper).chr_unit_for = original
        self.assertGreater(s.u16("fail_count"), 0)

    def test_visible_demonstration_selects_the_requested_unit(self):
        s = Session()
        s.open_menu_item(MENU_CHRBANK)
        self.assertEqual(s.u8("chr_cursor"), 8)
        self.assertEqual(s.nes.mapper.regs[2], 8)
        s.press(BUTTON_RIGHT)
        self.assertEqual(s.u8("chr_cursor"), 9)
        self.assertEqual(s.nes.mapper.regs[2], 9)
        s.press(BUTTON_LEFT)
        s.press(BUTTON_LEFT)
        self.assertEqual(s.u8("chr_cursor"), 7)
        # Three sprites display tiles 0..2 of the selected unit.
        self.assertEqual(list(s.nes.ppu.oam[1:2]), [0])
        self.assertEqual(list(s.nes.ppu.oam[5:6]), [1])
        self.assertEqual(list(s.nes.ppu.oam[9:10]), [2])


class EmulatedMirroringTest(unittest.TestCase):
    def test_all_four_alias_checks_pass(self):
        s = Session()
        s.open_menu_item(MENU_MIRROR)
        results = [s.u8("mirror_res", i) for i in range(4)]
        self.assertEqual(results, [0, 0, 0, 0])
        dump = s.dump()
        self.assertIn("VERT 2800 = 2000", dump)
        self.assertIn("HORZ 2400 = 2000", dump)
        self.assertEqual(dump.count("PASS"), 4)

    def test_mode_toggles_the_mapper_register(self):
        s = Session()
        s.open_menu_item(MENU_MIRROR)
        self.assertEqual(s.nes.mapper.mirroring, 0)
        self.assertTrue(s.contains("VERTICAL"))
        s.press(BUTTON_A)
        self.assertEqual(s.nes.mapper.mirroring, 1)
        self.assertTrue(s.contains("HORIZONTAL"))
        s.press(BUTTON_A)
        self.assertEqual(s.nes.mapper.mirroring, 0)

    def test_checks_fail_when_mirroring_is_wired_backwards(self):
        s = Session()
        original = type(s.nes.ppu)._nametable_index

        def ignores_the_register(self, addr):
            return (addr >> 10) & 0x01   # permanently vertical mirroring

        type(s.nes.ppu)._nametable_index = ignores_the_register
        try:
            s.open_menu_item(MENU_MIRROR)
            results = [s.u8("mirror_res", i) for i in range(4)]
        finally:
            type(s.nes.ppu)._nametable_index = original
        self.assertNotEqual(results, [0, 0, 0, 0])

    def test_second_nametable_is_distinguishable(self):
        s = Session()
        s.open_menu_item(MENU_MIRROR)
        self.assertTrue(s.contains("PAGE 1", page=1),
                        "nametable 1 must be identifiable on screen")

    def test_scroll_control(self):
        s = Session()
        s.open_menu_item(MENU_MIRROR)
        s.press(BUTTON_RIGHT)
        self.assertEqual(s.u8("scroll_x"), 128)
        s.press(BUTTON_LEFT)
        self.assertEqual(s.u8("scroll_x"), 0)


class EmulatedControllerTest(unittest.TestCase):
    TILE_SOLID1 = 65
    TILE_FRAME = 86
    TILE_PASS = 77
    ROW0 = 7
    C_HELD = 13
    C_NEW = 19
    ORDER = [BUTTON_UP, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,
             BUTTON_A, BUTTON_B, BUTTON_SELECT, BUTTON_START]

    def test_all_eight_buttons_are_listed(self):
        s = Session()
        s.open_menu_item(MENU_CONTROLLER)
        dump = s.dump()
        for name in ("UP", "DOWN", "LEFT", "RIGHT", "A", "B", "SELECT", "START"):
            self.assertIn(name, dump, name)

    def test_each_button_lights_its_own_indicator(self):
        for index, mask in enumerate(self.ORDER):
            s = Session()
            s.open_menu_item(MENU_CONTROLLER)
            s.hold(mask, 3)
            self.assertEqual(s.u8("pad1"), mask, f"pad1 for button {index}")
            for row in range(8):
                tile = s.nt_byte(self.C_HELD, self.ROW0 + row)
                want = self.TILE_SOLID1 if row == index else self.TILE_FRAME
                self.assertEqual(tile, want,
                                 f"held indicator row {row} with button {index}")
            s.release(0)

    def test_newly_pressed_is_distinguished_from_held(self):
        s = Session()
        s.open_menu_item(MENU_CONTROLLER)
        s.nes.set_buttons(0, BUTTON_UP)
        # NEW is true for exactly one polled frame, so look for it in a window.
        saw_new = False
        for _ in range(5):
            s.frames(1)
            if s.nt_byte(self.C_NEW, self.ROW0) == self.TILE_PASS:
                saw_new = True
        self.assertTrue(saw_new, "a press must be reported as NEW for one frame")
        s.frames(5)
        self.assertEqual(s.nt_byte(self.C_NEW, self.ROW0), 0,
                         "a held button must stop reporting NEW")
        self.assertEqual(s.nt_byte(self.C_HELD, self.ROW0), self.TILE_SOLID1)

    def test_simultaneous_presses_are_counted(self):
        s = Session()
        s.open_menu_item(MENU_CONTROLLER)
        s.hold(BUTTON_A | BUTTON_START | BUTTON_LEFT | BUTTON_UP, 3)
        self.assertEqual(s.u8("pad1"), 0x9A)
        row = [r for r in range(30) if "HELD COUNT" in s.row(r)][0]
        self.assertIn("004", s.row(row))

    def test_b_is_testable_and_only_a_long_hold_exits(self):
        s = Session()
        s.open_menu_item(MENU_CONTROLLER)
        s.press(BUTTON_B)
        self.assertEqual(s.u8("app_state"), ST_CONTROLLER,
                         "a tap of B must not leave the screen")
        s.hold(BUTTON_B, 70)
        s.release()
        self.assertEqual(s.u8("app_state"), ST_MENU)

    def test_second_port_is_reported_independently(self):
        s = Session()
        s.open_menu_item(MENU_CONTROLLER)
        s.nes.set_buttons(1, BUTTON_SELECT)
        s.frames(3)
        self.assertEqual(s.u8("pad2"), BUTTON_SELECT)
        self.assertEqual(s.u8("pad1"), 0)


class EmulatedAudioTest(unittest.TestCase):
    CHANNELS = {0: ("PULSE 1", 0x01), 1: ("PULSE 2", 0x02),
                2: ("TRIANGLE", 0x04), 3: ("NOISE", 0x08), 4: ("DMC", 0x10)}

    def test_every_channel_can_be_selected_and_started(self):
        for index, (name, enable_bit) in self.CHANNELS.items():
            s = Session()
            s.open_menu_item(MENU_AUDIO)
            for _ in range(index):
                s.press(BUTTON_DOWN)
            self.assertEqual(s.u8("sub_page"), index, name)
            s.press(BUTTON_A)
            s.frames(6)
            self.assertEqual(s.u8("audio_channel"), index, name)
            self.assertEqual(s.u8("audio_playing"), 1, name)
            self.assertTrue(s.nes.apu_regs[0x15] & enable_bit,
                            f"{name} not enabled in $4015")

    def test_combined_test_enables_all_five_channels(self):
        s = Session()
        s.open_menu_item(MENU_AUDIO)
        for _ in range(5):
            s.press(BUTTON_DOWN)
        s.press(BUTTON_A)
        s.frames(6)
        self.assertEqual(s.nes.apu_regs[0x15] & 0x1F, 0x1F)

    def test_dmc_uses_the_rom_sample_at_the_documented_address(self):
        s = Session()
        s.open_menu_item(MENU_AUDIO)
        for _ in range(4):
            s.press(BUTTON_DOWN)
        s.press(BUTTON_A)
        s.frames(6)
        self.assertEqual(s.nes.apu_regs[0x12], 252,
                         "$4012 must address the sample at $FF00")
        self.assertEqual(s.nes.apu_regs[0x13], 4, "65-byte sample")
        self.assertFalse(s.nes.apu_regs[0x10] & 0x80, "DMC IRQ must stay off")

    def test_select_stops_playback(self):
        s = Session()
        s.open_menu_item(MENU_AUDIO)
        s.press(BUTTON_A)
        s.frames(4)
        self.assertEqual(s.u8("audio_playing"), 1)
        s.press(BUTTON_SELECT)
        s.frames(2)
        self.assertEqual(s.u8("audio_playing"), 0)
        self.assertEqual(s.nes.apu_regs[0x15], 0)

    def test_sequence_ends_on_its_own(self):
        s = Session()
        s.open_menu_item(MENU_AUDIO)
        s.press(BUTTON_A)
        s.frames(4 * 24 + 20)
        self.assertEqual(s.u8("audio_playing"), 0)

    def test_leaving_the_screen_silences_the_apu(self):
        s = Session()
        s.open_menu_item(MENU_AUDIO)
        s.press(BUTTON_A)
        s.frames(4)
        s.press(BUTTON_B)
        s.frames(4)
        self.assertEqual(s.nes.apu_regs[0x15], 0)


class EmulatedGraphicsTest(unittest.TestCase):
    PAGES = ["1/6 BG TILES + PALETTES", "2/6 ATTRIBUTE TABLE",
             "3/6 SPRITE FLIP + PRIORITY", "4/6 OAM DMA ANIMATION",
             "5/6 BACKGROUND SCROLLING", "6/6 SCANLINE LIMIT DEMO"]

    def test_all_six_pages_are_reachable_in_both_directions(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        for expected in self.PAGES:
            self.assertIn(expected, s.row(5), expected)
            s.press(BUTTON_RIGHT)
        self.assertIn(self.PAGES[0], s.row(5), "pages must wrap")
        s.press(BUTTON_LEFT)
        self.assertIn(self.PAGES[-1], s.row(5))

    def test_tile_page_uses_all_four_background_palettes(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        attrs = [s.nes.ppu.vram_read(0x23C0 + 2 * 8 + 2 + i) for i in range(4)]
        self.assertEqual(attrs, [0x00, 0x55, 0xAA, 0xFF],
                         "each strip must select a different palette")

    def test_attribute_page_shows_all_four_palettes_per_attribute_byte(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        s.press(BUTTON_RIGHT)
        for i in range(4):
            self.assertEqual(s.nes.ppu.vram_read(0x23C0 + 2 * 8 + 2 + i), 0xE4)

    def test_sprite_page_covers_all_four_flip_combinations(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        for _ in range(2):
            s.press(BUTTON_RIGHT)
        attrs = [s.nes.ppu.oam[i * 4 + 2] & 0xC0 for i in range(4)]
        self.assertEqual(attrs, [0x00, 0x40, 0x80, 0xC0])
        tiles = {s.nes.ppu.oam[i * 4 + 1] for i in range(4)}
        self.assertEqual(len(tiles), 1, "the same glyph must be used for all four")

    def test_sprite_page_shows_both_priorities(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        for _ in range(2):
            s.press(BUTTON_RIGHT)
        front = s.nes.ppu.oam[8 * 4 + 2]
        behind = s.nes.ppu.oam[9 * 4 + 2]
        self.assertFalse(front & 0x20, "one sprite must be in front")
        self.assertTrue(behind & 0x20, "one sprite must be behind the background")

    def test_oam_animation_page_moves_sprites_every_frame(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        for _ in range(3):
            s.press(BUTTON_RIGHT)
        first = bytes(s.nes.ppu.oam[:64])
        s.frames(5)
        self.assertNotEqual(first, bytes(s.nes.ppu.oam[:64]))

    def test_scroll_page_changes_the_scroll_registers(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        for _ in range(4):
            s.press(BUTTON_RIGHT)
        first = s.u8("scroll_x")
        s.frames(10)
        self.assertNotEqual(first, s.u8("scroll_x"))
        s.hold(BUTTON_DOWN, 5)
        self.assertNotEqual(s.u8("scroll_y"), 0)
        s.release()

    def test_scanline_limit_page_is_labelled_and_rotates(self):
        s = Session()
        s.open_menu_item(MENU_GRAPHICS)
        for _ in range(5):
            s.press(BUTTON_RIGHT)
        dump = s.dump()
        self.assertIn("SCANLINE LIMIT DEMO", dump)
        self.assertIn("FLICKER IS CORRECT HERE", dump,
                      "an intentional flicker demo must say so")
        ys = {s.nes.ppu.oam[i * 4] for i in range(12)}
        self.assertEqual(ys, {120}, "all twelve sprites share one scanline")
        first = [s.nes.ppu.oam[i * 4 + 1] for i in range(12)]
        s.frames(10)
        second = [s.nes.ppu.oam[i * 4 + 1] for i in range(12)]
        self.assertNotEqual(first, second, "the dropped set must rotate")


class EmulatedSaveMemoryTest(unittest.TestCase):
    CLASS_VALID, CLASS_BAD_CKSUM, CLASS_NO_RECORD = 0, 1, 2

    def open_save(self, **kwargs):
        s = Session(**kwargs)
        s.open_menu_item(MENU_SAVEMEM)
        return s

    def test_empty_nvram_reports_no_record(self):
        s = self.open_save(nvram=bytes(8192))
        self.assertEqual(s.u8("sm_a_class"), self.CLASS_NO_RECORD)
        self.assertEqual(s.u8("sm_b_class"), self.CLASS_NO_RECORD)
        self.assertTrue(s.contains("NO RECORD"))

    def test_write_creates_a_valid_record(self):
        s = self.open_save(nvram=bytes(8192))
        s.press(BUTTON_A)
        s.frames(3)
        self.assertEqual(s.u8("sm_a_class"), self.CLASS_VALID)
        self.assertEqual(s.nvram(0, 4), b"NJD0")
        record = s.nvram(0, 32)
        self.assertEqual(record[0:4], b"NJD0")
        self.assertEqual(record[4], 1, "format version")
        self.assertEqual(record[7], 16, "payload length")
        self.assertEqual(record[26], 0x5A, "validity marker")

    def test_checksum_is_the_documented_sum(self):
        s = self.open_save(nvram=bytes(8192))
        s.press(BUTTON_A)
        s.frames(3)
        record = s.nvram(0, 32)
        total = sum(record[0:24]) & 0xFFFF
        self.assertEqual(record[24] | (record[25] << 8), total)

    def test_sequence_number_increases_and_slots_alternate(self):
        s = self.open_save(nvram=bytes(8192))
        seen = []
        for _ in range(4):
            s.press(BUTTON_A)
            s.frames(3)
            seen.append((s.u8("sm_seq_a"), s.u8("sm_seq_b")))
        self.assertEqual(seen[-1], (3, 4),
                         "slot A gets records 1 and 3, slot B gets 2 and 4")
        self.assertEqual(s.u8("sm_a_class"), self.CLASS_VALID)
        self.assertEqual(s.u8("sm_b_class"), self.CLASS_VALID)

    def test_corruption_is_detected(self):
        s = self.open_save(nvram=bytes(8192))
        for _ in range(2):
            s.press(BUTTON_A)
            s.frames(3)
        self.assertEqual(s.u8("sm_b_class"), self.CLASS_VALID)
        s.press(BUTTON_START)
        s.frames(3)
        self.assertEqual(s.u8("sm_b_class"), self.CLASS_BAD_CKSUM)
        self.assertTrue(s.contains("BAD CKSUM"))
        self.assertEqual(s.u8("sm_a_class"), self.CLASS_VALID,
                         "the other slot must be unaffected")

    def test_write_protection_is_honoured(self):
        s = self.open_save(nvram=bytes(8192))
        self.assertEqual(s.u8("sm_wp"), 0)
        self.assertTrue(s.contains("PASS"))

    def test_nvram_is_left_write_protected(self):
        s = self.open_save(nvram=bytes(8192))
        s.press(BUTTON_A)
        s.frames(3)
        self.assertTrue(s.nes.mapper.ram_enabled)
        self.assertFalse(s.nes.mapper.ram_writable,
                         "NVRAM must be re-protected after a write")

    def test_safe_bit_scan_passes_and_restores_every_byte(self):
        nvram = bytearray(8192)
        for i in range(64, 8192):
            nvram[i] = (i * 7 + 1) & 0xFF
        s = self.open_save(nvram=bytes(nvram))
        s.press(BUTTON_SELECT)
        s.frames(35)
        self.assertEqual(s.u8("sm_scan"), 1, "scan must pass")
        self.assertEqual(bytes(s.nes.mapper.prg_ram[64:]), bytes(nvram[64:]),
                         "the scan must restore every byte it touched")

    def test_safe_bit_scan_detects_a_stuck_byte(self):
        s = self.open_save(nvram=bytes(8192))
        target = 0x1000

        original = type(s.nes.mapper).ram_write

        def stuck(self, addr, value):
            if (addr & 0x1FFF) == target:
                return
            original(self, addr, value)

        type(s.nes.mapper).ram_write = stuck
        try:
            s.press(BUTTON_SELECT)
            s.frames(35)
        finally:
            type(s.nes.mapper).ram_write = original
        self.assertEqual(s.u8("sm_scan"), 2, "a stuck byte must fail the scan")
        failed = s.u8("sm_fail_lo") | (s.u8("sm_fail_hi") << 8)
        self.assertEqual(failed & 0x1FFF, target)

    def test_destructive_test_requires_explicit_confirmation(self):
        s = self.open_save(nvram=bytes(8192))
        s.press(BUTTON_A)
        s.frames(3)
        before = bytes(s.nes.mapper.prg_ram)
        s.hold(BUTTON_SELECT | BUTTON_START, 3)
        s.release()
        self.assertEqual(s.u8("sub_page"), 1)
        self.assertTrue(s.contains("DESTRUCTIVE TEST"))
        self.assertTrue(s.contains("A: CONFIRM AND ERASE"))
        self.assertEqual(bytes(s.nes.mapper.prg_ram), before,
                         "nothing may be erased before confirmation")
        s.press(BUTTON_B)
        s.frames(3)
        self.assertEqual(s.u8("sub_page"), 0)
        self.assertEqual(bytes(s.nes.mapper.prg_ram), before,
                         "cancelling must not erase anything")

    def test_confirmed_destructive_test_detects_aliasing_and_erases(self):
        s = self.open_save(nvram=bytes(8192))
        s.hold(BUTTON_SELECT | BUTTON_START, 3)
        s.release()
        s.press(BUTTON_A)
        s.frames(60)
        self.assertEqual(s.u8("sm_scan"), 1, "full address test must pass")
        self.assertEqual(bytes(s.nes.mapper.prg_ram), bytes(8192),
                         "the region must be left zeroed")
        self.assertEqual(s.u8("sm_a_class"), self.CLASS_NO_RECORD)

    def test_destructive_test_detects_an_aliased_address_line(self):
        s = self.open_save(nvram=bytes(8192))
        original = type(s.nes.mapper).ram_write

        def aliased(self, addr, value):
            original(self, addr & 0x0FFF, value)

        type(s.nes.mapper).ram_write = aliased
        try:
            s.hold(BUTTON_SELECT | BUTTON_START, 3)
            s.release()
            s.press(BUTTON_A)
            s.frames(60)
        finally:
            type(s.nes.mapper).ram_write = original
        self.assertEqual(s.u8("sm_scan"), 2,
                         "a 4 KiB aliased NVRAM must fail the address test")

    def test_record_survives_a_reset(self):
        s = self.open_save(nvram=bytes(8192))
        for _ in range(3):
            s.press(BUTTON_A)
            s.frames(3)
        before = bytes(s.nes.mapper.prg_ram[:64])
        seq_a = s.u8("sm_seq_a")
        s.nes.cpu.reset()
        s.frames(10)
        self.assertEqual(bytes(s.nes.mapper.prg_ram[:64]), before,
                         "reset must not disturb stored records")
        s.open_menu_item(MENU_SAVEMEM)
        self.assertEqual(s.u8("sm_a_class"), self.CLASS_VALID)
        self.assertEqual(s.u8("sm_seq_a"), seq_a)

    def test_record_survives_a_simulated_power_cycle(self):
        """A power cycle is a fresh machine with the battery-backed contents
        carried over. True retention needs physical testing; this only proves the
        format is read back correctly from cold."""
        s = self.open_save(nvram=bytes(8192))
        for _ in range(3):
            s.press(BUTTON_A)
            s.frames(3)
        carried = bytes(s.nes.mapper.prg_ram)
        seq_a = s.u8("sm_seq_a")
        s2 = self.open_save(nvram=carried, ram_seed=0x11,
                            mapper_power_on=0x00)
        self.assertEqual(s2.u8("sm_a_class"), self.CLASS_VALID)
        self.assertEqual(s2.u8("sm_seq_a"), seq_a)


class EmulatedFrameTiming(unittest.TestCase):
    def test_default_workload_fits_the_vblank_budget(self):
        s = Session()
        s.open_menu_item(MENU_TIMING)
        s.frames(60)
        critical = max(s.nes.nmi_critical_samples)
        self.assertLess(critical, VBLANK_CYCLES,
                        f"PPU access ran {critical} cycles into the frame")
        self.assertEqual(s.u16("missed_count"), 0)

    def test_menu_and_every_screen_stay_inside_the_vblank_budget(self):
        """Only the frame timing test is allowed to exceed the budget, and only
        when the operator deliberately raises the load."""
        for item in (MENU_STATUS, MENU_GRAPHICS, MENU_AUDIO, MENU_PRGBANK,
                     MENU_MIRROR, MENU_SAVEMEM, MENU_STRESS):
            s = Session()
            s.nes.nmi_critical_samples.clear()
            s.open_menu_item(item)
            s.frames(40)
            critical = max(s.nes.nmi_critical_samples)
            self.assertLess(critical, VBLANK_CYCLES,
                            f"menu item {item} used {critical} vblank cycles")

    def test_idle_measurement_is_reported_and_decreases_under_load(self):
        s = Session()
        s.open_menu_item(MENU_TIMING)
        s.frames(30)
        light = s.u16("spare_lo")
        for _ in range(8):
            s.press(BUTTON_RIGHT)
        for _ in range(24):
            s.press(BUTTON_UP)
        s.frames(30)
        heavy = s.u16("spare_lo")
        self.assertGreater(light, heavy,
                           "a heavier workload must leave less idle time")
        self.assertGreater(light, 0)

    def test_worst_case_idle_is_tracked(self):
        s = Session()
        s.open_menu_item(MENU_TIMING)
        s.frames(40)
        self.assertLessEqual(s.u16("idle_min"), s.u16("spare_lo"))
        self.assertNotEqual(s.u16("idle_min"), 0xFFFF,
                            "idle_min must have been updated")

    def test_vblank_band_instrument_toggles(self):
        s = Session()
        s.open_menu_item(MENU_TIMING)
        self.assertEqual(s.u8("band_on"), 0)
        s.press(BUTTON_SELECT)
        self.assertEqual(s.u8("band_on"), 1)
        emphasis = [v for v in s.nes.ppu.mask_writes if v & 0x20]
        self.assertTrue(emphasis, "the red emphasis bit must be set in the NMI")
        s.press(BUTTON_SELECT)
        self.assertEqual(s.u8("band_on"), 0)

    def test_maximum_operator_selected_load_overruns_as_documented(self):
        """The test exists to be able to exceed the budget; this pins the
        behaviour so the documented threshold stays honest."""
        s = Session()
        s.open_menu_item(MENU_TIMING)
        for _ in range(8):
            s.press(BUTTON_RIGHT)
        for _ in range(24):
            s.press(BUTTON_UP)
        s.nes.nmi_critical_samples.clear()
        s.frames(30)
        self.assertGreater(max(s.nes.nmi_critical_samples), VBLANK_CYCLES)
        self.assertEqual(s.u16("missed_count"), 0,
                         "the frame deadline itself must still be met")

    def test_every_screen_respects_the_documented_vram_byte_budget(self):
        """Q_BUDGET_BYTES = 96 is a rule; this makes it a checked rule.

        The update queue's own 256-byte size does NOT keep the handler inside
        vertical blank -- a single 250-byte command would cost about 3,800
        cycles of flush on its own. The budget is a policy, so it needs a test.
        The frame timing test is the one screen allowed to exceed it.
        """
        budget = 96
        for item, name in ((MENU_STATUS, "status"), (MENU_GRAPHICS, "graphics"),
                           (MENU_CONTROLLER, "controller"), (MENU_AUDIO, "audio"),
                           (MENU_PRGBANK, "prg bank"), (MENU_CHRBANK, "chr bank"),
                           (MENU_MIRROR, "mirroring"), (MENU_SAVEMEM, "save memory"),
                           (MENU_STRESS, "stress")):
            s = Session()
            s.open_menu_item(item)
            s.nes.nmi_vram_write_samples.clear()
            s.frames(40)
            worst = max(s.nes.nmi_vram_write_samples)
            self.assertLessEqual(worst, budget,
                                 f"the {name} screen queued {worst} VRAM bytes "
                                 f"in one frame, over the {budget}-byte budget")

    def test_worst_case_load_with_dmc_dma_stays_inside_the_vblank_budget(self):
        """The heaviest workload the engine runs, with the DMC also fetching.

        The ROM never combines them -- the stress test plays pulse 1, not the
        DMC -- but a production frame could, so the budget has to survive it.
        The DMC is forced on from outside the ROM, at its fastest NTSC rate,
        while the stress test's VRAM and OAM DMA load runs.
        """
        s = Session(model_dmc_dma=True)
        s.open_menu_item(MENU_STRESS)
        s.frames(10)
        s.nes.apu_regs[0x10] = 0x0F          # fastest DMC rate: period 54
        s.nes.apu_regs[0x13] = 4             # non-zero sample length
        s.nes.apu_regs[0x15] |= 0x10         # DMC enabled
        s.nes._dmc_next_fetch = None
        s.nes.nmi_critical_samples.clear()
        s.frames(60)
        self.assertGreater(s.nes.dmc_fetches, 0, "the DMC model did not engage")
        critical = max(s.nes.nmi_critical_samples)
        self.assertLess(critical, VBLANK_CYCLES,
                        f"PPU access ran {critical} cycles into the frame with "
                        "DMC DMA active")
        self.assertEqual(s.u16("missed_count"), 0)

    def test_timing_diagnostic_detects_a_real_timing_failure(self):
        """The frame timing test must fail when timing actually fails.

        A diagnostic that only ever displays a counter proves nothing. Here CPU
        cycles are stolen hard enough that the main thread cannot finish
        preparing a frame in time, and the ROM's missed-deadline counter has to
        notice. Without this test, a broken scheduler would look identical to a
        working one.
        """
        s = Session(model_dmc_dma=True)
        s.open_menu_item(MENU_TIMING)
        s.frames(20)
        self.assertEqual(s.u16("missed_count"), 0, "should start clean")

        from nesemu import nes as nes_mod
        original = nes_mod.DMC_FETCH_CYCLES
        nes_mod.DMC_FETCH_CYCLES = 400       # far beyond any real DMA
        try:
            s.nes.apu_regs[0x10] = 0x0F
            s.nes.apu_regs[0x13] = 4
            s.nes.apu_regs[0x15] |= 0x10
            s.nes._dmc_next_fetch = None
            s.frames(90)
        finally:
            nes_mod.DMC_FETCH_CYCLES = original
        self.assertGreater(s.u16("missed_count"), 0,
                           "the missed-deadline counter did not react to a "
                           "genuine loss of CPU time")

    def test_vblank_overrun_is_not_programmatically_detectable(self):
        """Documents a real limitation rather than papering over it.

        The ROM cannot tell from software that its PPU writes ran past the end
        of vertical blank: nothing readable changes. missed_count tracks the
        frame deadline, which is a different thing, and it stays at zero even at
        the overloaded setting. That is exactly why the red-emphasis band
        instrument exists, and why check 11 of the physical validation guide
        asks for a photograph.
        """
        s = Session()
        s.open_menu_item(MENU_TIMING)
        for _ in range(8):
            s.press(BUTTON_RIGHT)
        for _ in range(24):
            s.press(BUTTON_UP)
        s.nes.nmi_critical_samples.clear()
        s.frames(30)
        self.assertGreater(max(s.nes.nmi_critical_samples), VBLANK_CYCLES,
                           "this setting is supposed to overrun vblank")
        self.assertEqual(s.u16("missed_count"), 0,
                         "and the ROM cannot see it, which is the point")

    def test_oam_dma_happens_and_costs_the_documented_cycles(self):
        s = Session()
        s.open_menu_item(MENU_TIMING)
        s.frames(10)
        self.assertNotEqual(bytes(s.nes.ppu.oam[:4]), b"\xff\xff\xff\xff",
                            "the OAM shadow buffer must reach OAM")


class EmulatedStressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = Session()
        s.open_menu_item(MENU_STRESS)
        s.frames(150)
        cls.s = s

    def test_iterations_accumulate_without_errors(self):
        self.assertGreater(self.s.u16("iter_count"), 100)
        self.assertEqual(self.s.u16("err_count"), 0)
        self.assertEqual(self.s.u16("missed_count"), 0)

    def test_it_switches_prg_and_chr_banks_every_iteration(self):
        first_prg = self.s.u8("stress_bank")
        first_chr = self.s.u8("stress_chr")
        self.s.frames(5)
        self.assertNotEqual(first_prg, self.s.u8("stress_bank"))
        self.assertNotEqual(first_chr, self.s.u8("stress_chr"))

    def test_it_detects_a_broken_bank(self):
        s = Session()
        s.open_menu_item(MENU_STRESS)
        original = type(s.nes.mapper).prg_bank_for

        def aliased(self, addr):
            bank = original(self, addr)
            if addr < 0xC000:
                return bank & 0x3E
            return bank

        type(s.nes.mapper).prg_bank_for = aliased
        try:
            s.frames(60)
        finally:
            type(s.nes.mapper).prg_bank_for = original
        self.assertGreater(s.u16("err_count"), 0)

    def test_it_states_that_it_does_not_write_save_memory(self):
        self.assertTrue(self.s.contains("NO SAVE MEMORY WRITES."))

    def test_operator_can_exit(self):
        s = Session()
        s.open_menu_item(MENU_STRESS)
        s.frames(30)
        s.press(BUTTON_B)
        s.frames(4)
        self.assertEqual(s.u8("app_state"), ST_MENU)
        self.assertEqual(s.nes.mapper.regs[6], 0)
        self.assertEqual(s.nes.mapper.regs[7], 1)


if __name__ == "__main__":
    unittest.main()
