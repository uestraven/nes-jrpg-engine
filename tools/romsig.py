#!/usr/bin/env python3
"""Deterministic PRG/CHR signature formulas.

Single source of truth shared by the CHR generator (tools/gen_chr.py), the
host-side test suite (tests/) and -- by mirrored implementation -- the 6502
verification routines in src/diagnostics/. The ca65 side lives in
src/hardware/mapper/bank_sig.inc and src/diagnostics/chrbank.s; tests/test_signatures.py
cross-checks the assembled ROM against these functions.
"""

PRG_MAGIC = (0xA5, 0x5A)
PRG_TABLE_OFFSET = 4
PRG_TABLE_LENGTH = 32
PRG_IDENTITY_OFFSET = 0x40
CHR_SIG_TILE = 63
CHR_SIG_OFFSET = CHR_SIG_TILE * 16  # 1008 within the 1 KiB unit


def prg_sig_byte(bank: int, i: int) -> int:
    """Signature byte i of PRG bank `bank`."""
    return (((bank * 29 + i * 7) & 0xFF) ^ ((i * 2) & 0xFF)) & 0xFF


def prg_sig_block(bank: int) -> bytes:
    """The 4-byte header + 32-byte signature table placed at offset 0 of every PRG bank."""
    head = bytes((PRG_MAGIC[0], PRG_MAGIC[1], bank & 0xFF, (~bank) & 0xFF))
    table = bytes(prg_sig_byte(bank, i) for i in range(PRG_TABLE_LENGTH))
    return head + table


def prg_identity_code(bank: int) -> bytes:
    """`lda #bank / rts` -- executed from whichever window the bank is mapped into."""
    return bytes((0xA9, bank & 0xFF, 0x60))


def chr_sig_tile(unit: int) -> bytes:
    """The 16-byte signature tile (tile 63) of CHR 1 KiB unit `unit`."""
    plane0 = bytes((((unit * 37 + row * 11) & 0xFF) ^ 0x5A) for row in range(8))
    plane1 = bytes(((unit ^ (row * 29)) & 0xFF) for row in range(8))
    return plane0 + plane1


def chr_noise_tile(unit: int, tile: int) -> bytes:
    """Filler pattern for non-signature tiles of a CHR signature unit."""
    plane0 = bytes((((unit * 37 + tile * 11 + row * 5) & 0xFF) ^ 0x33) for row in range(8))
    plane1 = bytes((((unit * 13 + tile * 7) ^ (row * 19)) & 0xFF) for row in range(8))
    return plane0 + plane1
