#!/usr/bin/env python3
"""TOOL tests: the Mesen harness's reporting transport and its decoder.

These test the verification tooling itself, not the ROM. The transport is the
only thing standing between a Mesen run and a false report: if the decoder
accepted a truncated screenshot, or read a report from a process that died
half way, every emulation-verified claim downstream would be worth nothing.

So the cases below are mostly about FAILING correctly -- short blobs, bad
CRCs, missing exit lines, a mode that does not match what was declared.

No docker and no emulator are needed; this is pure host-side decoding.
"""
import binascii
import base64
import importlib.util
import pathlib
import unittest

import support   # must come first: it puts tools/ on sys.path

REPO = pathlib.Path(__file__).resolve().parent.parent
RUN_PY = REPO / "tools" / "container" / "run.py"


def _load_run_module():
    """run.py is a script, not a package module, so load it by path."""
    spec = importlib.util.spec_from_file_location("container_run", RUN_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_run_module()


def blob_lines(name, payload, declared_len=None, declared_crc=None):
    """Build the stdout lines the harness emits for one binary payload."""
    length = declared_len if declared_len is not None else len(payload)
    crc = (declared_crc if declared_crc is not None
           else binascii.crc32(payload) & 0xFFFFFFFF)
    out = [f"@@B {name} {length} {crc:08X}"]
    encoded = base64.b64encode(payload).decode("ascii")
    for i in range(0, len(encoded), 76):
        out.append("@@D " + encoded[i:i + 76])
    return out


class ToolTransportDecoder(unittest.TestCase):
    def test_report_lines_and_metadata_are_separated(self):
        text = "\n".join([
            "Loading rom: rom.nes",            # Mesen's own output
            "@@M mode=authentic",
            "@@L PASS something",
            "@@L FAIL something else",
            "@@M failures=1",
            "@@X 1",
        ])
        lines, meta, blobs, code, problems = run.decode_stdout(text)
        self.assertEqual(lines, ["PASS something", "FAIL something else"])
        self.assertEqual(meta, {"mode": "authentic", "failures": "1"})
        self.assertEqual(blobs, {})
        self.assertEqual(code, 1)
        self.assertEqual(problems, [])

    def test_mesen_own_output_is_ignored(self):
        """Mesen writes unprefixed lines to the same stream. None of them may
        be mistaken for a report line."""
        text = "\n".join([
            "[iNes] Mapper: 4 Sub: 0",
            "PASS this is not a report line",
            "@@L PASS this is",
            "@@X 0",
        ])
        lines, _, _, code, problems = run.decode_stdout(text)
        self.assertEqual(lines, ["PASS this is"])
        self.assertEqual(code, 0)
        self.assertEqual(problems, [])

    def test_a_well_formed_blob_round_trips(self):
        payload = bytes(range(256)) * 7
        text = "\n".join(["@@L PASS ok"] + blob_lines("shot", payload)
                         + ["@@X 0"])
        _, _, blobs, code, problems = run.decode_stdout(text)
        self.assertEqual(problems, [])
        self.assertEqual(blobs["shot"], payload)
        self.assertEqual(code, 0)

    def test_several_blobs_in_one_run_are_all_recovered(self):
        a, b = b"\x89PNG-first", b"\x89PNG-second-one"
        text = "\n".join(blob_lines("a", a) + ["@@L PASS between"]
                         + blob_lines("b", b) + ["@@X 0"])
        _, _, blobs, _, problems = run.decode_stdout(text)
        self.assertEqual(problems, [])
        self.assertEqual(blobs, {"a": a, "b": b})

    # ---------------------------------------------------- failing correctly
    def test_a_truncated_blob_is_rejected_not_written(self):
        """The whole point: a short payload must NOT become evidence."""
        payload = b"x" * 4096
        lines = blob_lines("shot", payload)
        truncated = lines[:len(lines) // 2]        # drop half the data lines
        _, _, blobs, _, problems = run.decode_stdout("\n".join(truncated))
        self.assertNotIn("shot", blobs)
        self.assertTrue(any("bytes decoded" in p for p in problems), problems)

    def test_a_blob_with_a_bad_crc_is_rejected(self):
        payload = b"abcdefghij" * 10
        lines = blob_lines("shot", payload, declared_crc=0xDEADBEEF)
        _, _, blobs, _, problems = run.decode_stdout("\n".join(lines))
        self.assertNotIn("shot", blobs)
        self.assertTrue(any("crc32" in p for p in problems), problems)

    def test_a_blob_with_a_wrong_declared_length_is_rejected(self):
        payload = b"0123456789"
        lines = blob_lines("shot", payload, declared_len=99)
        _, _, blobs, _, problems = run.decode_stdout("\n".join(lines))
        self.assertNotIn("shot", blobs)
        self.assertTrue(any("header declared 99" in p for p in problems),
                        problems)

    def test_a_malformed_blob_header_is_reported(self):
        _, _, blobs, _, problems = run.decode_stdout("@@B onlyname\n@@X 0")
        self.assertEqual(blobs, {})
        self.assertTrue(any("malformed blob header" in p for p in problems),
                        problems)

    def test_a_data_line_with_no_header_is_reported(self):
        _, _, _, _, problems = run.decode_stdout("@@D QUJD\n@@X 0")
        self.assertTrue(any("no blob header" in p for p in problems), problems)

    def test_non_base64_data_is_reported(self):
        text = "@@B shot 3 00000000\n@@D !!!not base64!!!\n@@X 0"
        _, _, blobs, _, problems = run.decode_stdout(text)
        self.assertEqual(blobs, {})
        self.assertTrue(problems)

    def test_a_missing_exit_line_leaves_the_code_unknown(self):
        """A run whose process died has no @@X line. The driver must be able to
        tell that apart from a clean exit 0."""
        _, _, _, code, problems = run.decode_stdout("@@L PASS partial")
        self.assertIsNone(code)
        self.assertEqual(problems, [])   # run.py adds the problem, not the decoder

    def test_a_malformed_exit_line_is_reported(self):
        _, _, _, code, problems = run.decode_stdout("@@X not-a-number")
        self.assertIsNone(code)
        self.assertTrue(any("malformed exit line" in p for p in problems),
                        problems)


class ToolSaveRamChannel(unittest.TestCase):
    MAGIC = 0x4D
    CAPACITY = 8188

    def channel(self, kind, payload, declared=None):
        n = declared if declared is not None else len(payload)
        header = bytes([self.MAGIC, kind, (n >> 8) & 0xFF, n & 0xFF])
        sav = header + payload
        return sav + bytes(8192 - len(sav))

    def test_a_text_payload_round_trips(self):
        payload = b"PASS one\nPASS two\n"
        got = run.parse_sram_channel(self.channel(run.KIND_TEXT, payload))
        self.assertEqual(got, (run.KIND_TEXT, payload))

    def test_a_full_capacity_payload_round_trips(self):
        payload = bytes((i * 37) % 256 for i in range(self.CAPACITY))
        kind, got = run.parse_sram_channel(self.channel(run.KIND_PNG, payload))
        self.assertEqual(kind, run.KIND_PNG)
        self.assertEqual(len(got), self.CAPACITY)
        self.assertEqual(got, payload)

    def test_an_unwritten_sav_is_not_mistaken_for_a_report(self):
        """A save file holding a real game save, or nothing at all, must not
        decode as a report."""
        self.assertIsNone(run.parse_sram_channel(bytes(8192)))

    def test_a_real_save_record_is_not_mistaken_for_a_report(self):
        """The ROM's save record starts with the magic 'N' 'J' 'D' '0' (see the
        layout comment in src/runtime/save.s). The reporting channel's magic is
        'M'. They differ by one byte, which is the entire reason a .sav holding
        a genuine save cannot be decoded as a harness report -- so it is worth
        a test of its own rather than a comment."""
        record = b"NJD0" + bytes(28)
        sav = record + bytes(8192 - len(record))
        self.assertIsNone(run.parse_sram_channel(sav))

    def test_the_channel_magic_does_not_collide_with_the_save_magic(self):
        save_s = (REPO / "src" / "runtime" / "save.s").read_text()
        self.assertIn("magic 'N' 'J' 'D' '0'", save_s,
                      "the save record's magic changed; re-check that it still "
                      "differs from the reporting channel's magic byte 0x4D")
        self.assertNotEqual(self.MAGIC, ord("N"))

    def test_a_short_file_is_rejected(self):
        self.assertIsNone(run.parse_sram_channel(b"\x4d\x01"))

    def test_the_declared_length_bounds_the_payload(self):
        """The header's length is authoritative: trailing bytes in save RAM
        must not leak into the payload."""
        payload = b"ABC" + b"\xff" * 100
        kind, got = run.parse_sram_channel(
            self.channel(run.KIND_TEXT, payload, declared=3))
        self.assertEqual(got, b"ABC")


class ToolSaveRamEvidenceIsWrittenAsBytes(unittest.TestCase):
    """Regression: the save-RAM payload must be written to disk as raw bytes.

    It was briefly written by decoding latin-1 and then letting pathlib encode
    UTF-8, which doubles every byte above 0x7F. An 8,188-byte payload became
    12,283 bytes on disk and the byte-for-byte comparison against the stdout
    blob failed -- which is the one thing this channel exists to support.
    """

    def test_a_high_byte_payload_survives_a_latin1_round_trip(self):
        import tempfile
        payload = bytes(range(256)) * 4
        with tempfile.TemporaryDirectory() as tmp:
            raw = pathlib.Path(tmp) / "p.bin"
            raw.write_bytes(payload)
            self.assertEqual(raw.read_bytes(), payload)
            self.assertEqual(len(raw.read_bytes()), len(payload))

            # The old behaviour, shown to be lossy, so the test documents why
            # the code does not do this.
            text = pathlib.Path(tmp) / "p.txt"
            text.write_text(payload.decode("latin-1"))
            self.assertGreater(len(text.read_bytes()), len(payload))

            # And the encoding the driver now passes explicitly does round-trip.
            fixed = pathlib.Path(tmp) / "f.txt"
            fixed.write_text(payload.decode("latin-1"), encoding="latin-1")
            self.assertEqual(fixed.read_bytes(), payload)

    def test_the_driver_writes_the_payload_as_bytes(self):
        source = (REPO / "tools" / "container" / "run.py").read_text()
        self.assertIn('f"{name}-sram.bin").write_bytes(sram[1])', source)
        self.assertIn('encoding="latin-1"', source)


class ToolExitCodeTable(unittest.TestCase):
    def test_every_harness_exit_code_has_a_meaning(self):
        """The harness defines these codes in harness.lua; the driver has to be
        able to explain each one, or a failure report says only a number."""
        harness = (REPO / "tools" / "container" / "harness"
                   / "harness.lua").read_text()
        declared = []
        for line in harness.splitlines():
            stripped = line.strip()
            if stripped.startswith("H.E_") or stripped.startswith("H.OK"):
                _, _, value = stripped.partition("=")
                value = value.split("--")[0].strip()
                if value.isdigit():
                    declared.append(int(value))
        self.assertTrue(declared, "no exit codes found in harness.lua")
        for code in declared:
            self.assertIn(code, run.EXIT_MEANING,
                          f"harness exit code {code} has no meaning in run.py")


if __name__ == "__main__":
    unittest.main()
