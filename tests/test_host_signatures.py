#!/usr/bin/env python3
"""HOST tests: bank signature generation in the built image.

The point of these is that the ROM really does contain 64 distinct PRG bank
signatures and 256 distinct CHR unit signatures. If the generators were wrong,
the on-target bank tests would be comparing data against itself and would pass
regardless of what the hardware did.
"""
import unittest

import support   # must come first: it puts tools/ on sys.path

import romsig  # noqa: E402


class HostPrgSignatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.require_build()
        cls.cfg = support.config()
        cls.prg = support.PRG.read_bytes()
        cls.size = cls.cfg["prg_bank_size"]

    def test_every_bank_has_the_expected_signature_block(self):
        for b in range(self.cfg["prg_bank_count"]):
            off = b * self.size
            self.assertEqual(self.prg[off:off + 36], romsig.prg_sig_block(b),
                             f"PRG bank {b}")

    def test_every_bank_has_the_expected_identity_routine(self):
        for b in range(self.cfg["prg_bank_count"]):
            off = b * self.size + romsig.PRG_IDENTITY_OFFSET
            self.assertEqual(self.prg[off:off + 3], romsig.prg_identity_code(b),
                             f"PRG bank {b} identity routine")

    def test_all_bank_signatures_are_distinct(self):
        seen = {}
        for b in range(self.cfg["prg_bank_count"]):
            key = self.prg[b * self.size:b * self.size + 36]
            self.assertNotIn(key, seen,
                             f"banks {seen.get(key)} and {b} are indistinguishable")
            seen[key] = b

    def test_signature_formula_matches_the_assembly_macro(self):
        """romsig.py and src/hardware/mapper/bank_sig.inc must agree; the built
        ROM is the arbiter."""
        for b in (0, 1, 29, 62, 63):
            for i in range(romsig.PRG_TABLE_LENGTH):
                expected = romsig.prg_sig_byte(b, i)
                got = self.prg[b * self.size + romsig.PRG_TABLE_OFFSET + i]
                self.assertEqual(got, expected, f"bank {b} byte {i}")


class HostChrSignatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.require_build()
        cls.cfg = support.config()
        cls.chr = support.CHR.read_bytes()
        cls.unit = cls.cfg["chr_unit_size"]

    def test_every_unit_has_the_expected_signature_tile(self):
        for u in range(self.cfg["chr_unit_count"]):
            off = u * self.unit + romsig.CHR_SIG_OFFSET
            self.assertEqual(self.chr[off:off + 16], romsig.chr_sig_tile(u),
                             f"CHR unit {u}")

    def test_all_unit_signatures_are_distinct(self):
        seen = {}
        for u in range(self.cfg["chr_unit_count"]):
            off = u * self.unit + romsig.CHR_SIG_OFFSET
            key = self.chr[off:off + 16]
            self.assertNotIn(key, seen,
                             f"CHR units {seen.get(key)} and {u} are "
                             "indistinguishable")
            seen[key] = u

    def test_signature_tile_is_the_last_tile_of_each_unit(self):
        self.assertEqual(romsig.CHR_SIG_OFFSET, 63 * 16)
        self.assertEqual(romsig.CHR_SIG_OFFSET + 16, self.unit)

    def test_signature_units_render_their_own_number(self):
        """Units 8..255 draw their decimal number in tiles 0..2, which is what
        the CHR test's visible demonstration shows on screen."""
        import font5x7
        for u in (8, 42, 128, 255):
            text = f"{u:03d}"
            for i, ch in enumerate(text):
                off = u * self.unit + i * 16
                self.assertEqual(self.chr[off:off + 16], font5x7.glyph_tile(ch),
                                 f"CHR unit {u} digit {i}")

    def test_chr_is_exactly_256_units(self):
        self.assertEqual(len(self.chr), self.cfg["chr_unit_count"] * self.unit)


if __name__ == "__main__":
    unittest.main()
