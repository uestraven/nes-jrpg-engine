#!/usr/bin/env python3
"""HOST tests: ROM image structure, header, vectors, artifacts and manifest."""
import hashlib
import json
import pathlib
import unittest

import support


class HostRomImage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.require_build()
        cls.cfg = support.config()
        cls.rom = support.ROM.read_bytes()
        cls.hdr = cls.rom[:16]
        cls.prg = cls.rom[16:16 + cls.cfg["prg_rom_bytes"]]
        cls.chr = cls.rom[16 + cls.cfg["prg_rom_bytes"]:]

    def test_total_file_length(self):
        self.assertEqual(len(self.rom), 786448)
        self.assertEqual(len(self.rom), self.cfg["total_file_bytes"])
        self.assertEqual(len(self.rom),
                         16 + self.cfg["prg_rom_bytes"] + self.cfg["chr_rom_bytes"])

    def test_header_magic_and_sizes(self):
        self.assertEqual(self.hdr[0:4], b"NES\x1a")
        self.assertEqual(self.hdr[4], self.cfg["prg_rom_bytes"] // 16384)
        self.assertEqual(self.hdr[5], self.cfg["chr_rom_bytes"] // 8192)
        self.assertEqual(self.hdr[9], 0, "PRG/CHR size MSB nibbles must be zero")

    def test_header_is_nes20(self):
        self.assertEqual(self.hdr[7] & 0x0C, 0x08,
                         "bits 2-3 of byte 7 must be %10 to mark NES 2.0")

    def test_header_mapper_is_standard_mmc3(self):
        mapper = (self.hdr[6] >> 4) | (self.hdr[7] & 0xF0) \
            | ((self.hdr[8] & 0x0F) << 8)
        self.assertEqual(mapper, 4)
        self.assertEqual(self.hdr[8] >> 4, 0, "submapper must be 0 (standard MMC3)")

    def test_header_battery_and_no_trainer(self):
        self.assertTrue(self.hdr[6] & 0x02, "battery bit must be set")
        self.assertFalse(self.hdr[6] & 0x04, "no trainer is permitted")
        self.assertFalse(self.hdr[6] & 0x08, "four-screen must not be declared")

    def test_header_nvram_metadata(self):
        shift = self.hdr[10] >> 4
        self.assertEqual(64 << shift, self.cfg["prg_nvram_bytes"])
        self.assertEqual(self.hdr[10] & 0x0F, 0,
                         "no volatile PRG-RAM is part of the contract")
        self.assertEqual(self.hdr[11], 0, "CHR-RAM must not be declared")

    def test_header_ntsc_timing_and_expansion(self):
        self.assertEqual(self.hdr[12], 0, "CPU/PPU timing must be NTSC NES")
        self.assertEqual(self.hdr[13], 0)
        self.assertEqual(self.hdr[14], 0, "no miscellaneous ROMs")
        self.assertEqual(self.hdr[15], 1, "default expansion device = standard pad")

    def test_header_matches_source_file(self):
        """src/boot/header.s is the authority the ROM is built from; this checks
        the built bytes against config/rom.json, so the two cannot drift."""
        self.assertEqual(self.hdr[4] * 16384, self.cfg["prg_rom_bytes"])
        self.assertEqual(self.hdr[5] * 8192, self.cfg["chr_rom_bytes"])

    def test_interrupt_vectors_are_in_the_fixed_bank(self):
        vectors = self.prg[-6:]
        nmi = vectors[0] | (vectors[1] << 8)
        reset = vectors[2] | (vectors[3] << 8)
        irq = vectors[4] | (vectors[5] << 8)
        sym = support.symbols()
        self.assertEqual(nmi, sym["nmi_handler"])
        self.assertEqual(reset, sym["reset_handler"])
        self.assertEqual(irq, sym["irq_handler"])
        for name, addr in (("NMI", nmi), ("RESET", reset), ("IRQ", irq)):
            self.assertGreaterEqual(addr, 0xE000, f"{name} vector outside bank 63")
            self.assertLessEqual(addr, 0xFFF9, f"{name} vector overlaps the vectors")

    def test_prg_and_chr_artifacts_match_the_rom(self):
        self.assertEqual(support.PRG.read_bytes(), self.prg)
        self.assertEqual(support.CHR.read_bytes(), self.chr)
        self.assertEqual(support.PRG.stat().st_size, self.cfg["prg_rom_bytes"])
        self.assertEqual(support.CHR.stat().st_size, self.cfg["chr_rom_bytes"])

    def test_artifacts_contain_no_nes_header(self):
        self.assertNotEqual(support.PRG.read_bytes()[:4], b"NES\x1a")
        self.assertNotEqual(support.CHR.read_bytes()[:4], b"NES\x1a")

    def test_debug_and_map_files_exist(self):
        self.assertTrue(support.MAP.exists())
        self.assertTrue(support.DBG.exists())
        self.assertGreater(support.DBG.stat().st_size, 0)


class HostManifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.require_build()
        cls.m = json.loads(support.MANIFEST.read_text())
        cls.cfg = support.config()

    def test_required_fields(self):
        for key in ("build_id", "git", "toolchain", "rom_configuration",
                    "artifacts", "prg_banks", "rom_utilisation", "internal_ram"):
            self.assertIn(key, self.m)

    def test_build_id_is_eight_characters(self):
        self.assertEqual(len(self.m["build_id"]), 8)

    def test_hashes_are_correct(self):
        for art in self.m["artifacts"]:
            path = pathlib.Path(art["path"])
            if not path.is_absolute():
                path = support.REPO / path
            data = path.read_bytes()
            self.assertEqual(art["bytes"], len(data), art["path"])
            self.assertEqual(art["sha256"], hashlib.sha256(data).hexdigest(),
                             art["path"])

    def test_per_bank_usage_present_for_every_bank(self):
        banks = self.m["prg_banks"]
        self.assertEqual(len(banks), self.cfg["prg_bank_count"])
        for entry in banks:
            self.assertLessEqual(entry["linked_bytes"], self.cfg["prg_bank_size"])
            self.assertGreater(entry["non_fill_bytes"], 0,
                               f"bank {entry['bank']} is entirely fill")

    def test_rom_configuration_matches_config_file(self):
        rc = self.m["rom_configuration"]
        self.assertEqual(rc["mapper"], self.cfg["mapper"])
        self.assertEqual(rc["prg_rom_bytes"], self.cfg["prg_rom_bytes"])
        self.assertEqual(rc["chr_rom_bytes"], self.cfg["chr_rom_bytes"])
        self.assertEqual(rc["prg_nvram_bytes"], self.cfg["prg_nvram_bytes"])

    def test_internal_ram_reported_and_within_2kib(self):
        ram = self.m["internal_ram"]
        self.assertEqual(ram["total_bytes"], 2048)
        self.assertEqual(ram["compiler_runtime_bytes"], 0)
        self.assertIn("ZEROPAGE", ram["segments"])
        self.assertIn("BSS", ram["segments"])


if __name__ == "__main__":
    unittest.main()
