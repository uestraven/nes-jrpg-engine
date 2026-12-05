#!/usr/bin/env python3
"""HOST tests: linker memory boundaries, bank allocation and RAM allocation.

These enforce the memory contract in docs/architecture/MEMORY_MAP.md directly
against the linker's own output, so the contract cannot silently drift from the
build.
"""
import unittest

import support   # must come first: it puts tools/ on sys.path

import maplib  # noqa: E402

RAM_LIMITS = {
    "ZEROPAGE": (0x0000, 0x00FF),
    "OAM": (0x0200, 0x02FF),
    "PPUQUEUE": (0x0300, 0x03FF),
    "BSS": (0x0400, 0x07FF),
}
ROM_LIMITS = {
    "HEADER": (0x0000, 0x000F),
    "VECTORS": (0xFFFA, 0xFFFF),
    "DMCSAMPLE": (0xFF00, 0xFFF9),
    "SRAMDATA": (0x6000, 0x7FFF),
}


class HostMemoryMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.require_build()
        cls.cfg = support.config()
        cls.seg = maplib.parse_segments(support.MAP)

    def test_every_expected_segment_exists(self):
        expected = set(RAM_LIMITS) | set(ROM_LIMITS) | {
            "CHR", "BANK62", "BANK63", "DIAG", "DIAGRO", "DIAG2", "DIAGRO2",
            "CODE", "RODATA"}
        missing = expected - set(self.seg)
        self.assertEqual(missing, set(), f"segments missing from the map: {missing}")

    def test_ram_segments_stay_inside_their_regions(self):
        for name, (lo, hi) in RAM_LIMITS.items():
            s = self.seg[name]
            self.assertGreaterEqual(s["start"], lo, name)
            self.assertLessEqual(s["end"], hi, name)

    def test_rom_segments_stay_inside_their_regions(self):
        for name, (lo, hi) in ROM_LIMITS.items():
            s = self.seg[name]
            self.assertGreaterEqual(s["start"], lo, name)
            self.assertLessEqual(s["end"], hi, name)

    def test_nothing_is_placed_in_the_internal_ram_mirrors(self):
        """$0800-$1FFF mirrors $0000-$07FF. Using it as extra storage would be a
        silent 4x aliasing bug, so no segment may start there."""
        for name, s in self.seg.items():
            if name == "CHR":
                continue
            self.assertFalse(0x0800 <= s["start"] <= 0x1FFF,
                             f"{name} starts at ${s['start']:04X}, inside the mirrors")

    def test_ram_segments_do_not_overlap(self):
        spans = sorted((self.seg[n]["start"], self.seg[n]["end"], n)
                       for n in RAM_LIMITS if self.seg[n]["size"] > 0)
        for (s1, e1, n1), (s2, e2, n2) in zip(spans, spans[1:]):
            self.assertLess(e1, s2, f"{n1} and {n2} overlap")

    def test_stack_page_is_not_used_as_storage(self):
        """$0100-$01FF belongs to the CPU stack alone."""
        for name, s in self.seg.items():
            if name == "CHR":
                continue
            overlaps = not (s["end"] < 0x0100 or s["start"] > 0x01FF)
            if overlaps and s["start"] < 0x6000:
                self.fail(f"{name} (${s['start']:04X}-${s['end']:04X}) "
                          "intrudes on the stack page")

    def test_zero_page_fits(self):
        self.assertLessEqual(self.seg["ZEROPAGE"]["size"], 256)

    def test_total_internal_ram_use_fits_2kib(self):
        total = sum(self.seg[n]["size"] for n in RAM_LIMITS)
        # Plus the 256-byte stack page, which is reserved rather than allocated.
        self.assertLessEqual(total + 256, 2048)

    def test_switchable_banks_are_linked_at_8000(self):
        for b in range(self.cfg["prg_bank_count"] - 2):
            name = f"BANK{b:02d}"
            self.assertEqual(self.seg[name]["start"], 0x8000, name)

    def test_fixed_banks_are_linked_at_their_hardwired_addresses(self):
        self.assertEqual(self.seg["BANK62"]["start"], 0xC000)
        self.assertEqual(self.seg["BANK63"]["start"], 0xE000)
        for name in ("DIAG", "DIAGRO"):
            self.assertGreaterEqual(self.seg[name]["start"], 0xC000)
            self.assertLessEqual(self.seg[name]["end"], 0xDFFF)
        for name in ("CODE", "RODATA", "DIAG2", "DIAGRO2"):
            self.assertGreaterEqual(self.seg[name]["start"], 0xE000)
            self.assertLessEqual(self.seg[name]["end"], 0xFEFF)

    def test_no_bank_overflows(self):
        usage = maplib.bank_usage(self.seg, self.cfg["prg_bank_count"])
        for bank, used in usage.items():
            self.assertLessEqual(used, self.cfg["prg_bank_size"],
                                 f"PRG bank {bank} overflows")

    def test_every_bank_has_its_signature_block(self):
        usage = maplib.bank_usage(self.seg, self.cfg["prg_bank_count"])
        for bank, used in usage.items():
            self.assertGreaterEqual(used, 0x43, f"PRG bank {bank} has no signature")

    def test_prg_nvram_reservation_is_exactly_8kib(self):
        self.assertEqual(self.seg["SRAMDATA"]["size"], self.cfg["prg_nvram_bytes"])

    def test_chr_segment_is_the_full_256kib(self):
        self.assertEqual(self.seg["CHR"]["size"], self.cfg["chr_rom_bytes"])

    def test_dmc_sample_is_64_byte_aligned(self):
        start = self.seg["DMCSAMPLE"]["start"]
        self.assertEqual(start % 64, 0,
                         "$4012 addresses the sample in 64-byte units")
        self.assertEqual((start - 0xC000) // 64, 252,
                         "the $4012 register value the ROM uses is 252")


if __name__ == "__main__":
    unittest.main()
