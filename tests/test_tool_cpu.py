#!/usr/bin/env python3
"""TOOL tests: the 6502 core used by the verification emulator.

These do not test the ROM. They test the instrument, so that an EMULATED test
failure can be attributed to the ROM rather than to the emulator. Cases are
hand-computed from the published instruction reference.
"""
import unittest

import support   # must come first: it puts tools/ on sys.path

from nesemu import cpu as cpu_mod  # noqa: E402


class FlatBus:
    """64 KiB of RAM, nothing else."""

    def __init__(self):
        self.mem = bytearray(0x10000)

    def cpu_read(self, addr):
        return self.mem[addr]

    def cpu_write(self, addr, value):
        self.mem[addr] = value


def run(code, *, setup=None, start=0x0200, steps=1):
    bus = FlatBus()
    bus.mem[start:start + len(code)] = bytes(code)
    cpu = cpu_mod.CPU(bus)
    cpu.pc = start
    cpu.sp = 0xFD
    cpu.p = cpu_mod.FLAG_U
    if setup:
        setup(cpu, bus)
    used = 0
    for _ in range(steps):
        used += cpu.step()
    return cpu, bus, used


class ToolCpuOpcodeTable(unittest.TestCase):
    def test_all_documented_opcodes_present(self):
        self.assertEqual(len(cpu_mod.OPCODES), 151,
                         "the 6502 has 151 documented opcodes")

    def test_undocumented_opcode_raises(self):
        with self.assertRaises(cpu_mod.IllegalOpcode):
            run([0x02])

    def test_every_entry_has_a_handler(self):
        for code, (name, mode, cyc, pen) in cpu_mod.OPCODES.items():
            self.assertTrue(hasattr(cpu_mod.CPU, "_i_" + name),
                            f"${code:02X} {name} has no handler")
            self.assertGreaterEqual(cyc, 2)


class ToolCpuLoadStore(unittest.TestCase):
    def test_lda_immediate_sets_flags_and_cycles(self):
        cpu, _, used = run([0xA9, 0x00])
        self.assertEqual(cpu.a, 0x00)
        self.assertTrue(cpu.p & cpu_mod.FLAG_Z)
        self.assertFalse(cpu.p & cpu_mod.FLAG_N)
        self.assertEqual(used, 2)

        cpu, _, _ = run([0xA9, 0x80])
        self.assertTrue(cpu.p & cpu_mod.FLAG_N)
        self.assertFalse(cpu.p & cpu_mod.FLAG_Z)

    def test_lda_absolute_x_page_cross_costs_one_more(self):
        _, _, used = run([0xBD, 0xFF, 0x30],
                         setup=lambda c, b: setattr(c, "x", 0x01))
        self.assertEqual(used, 5, "page cross adds a cycle")
        _, _, used = run([0xBD, 0x00, 0x30],
                         setup=lambda c, b: setattr(c, "x", 0x01))
        self.assertEqual(used, 4)

    def test_sta_absolute_x_always_costs_five(self):
        _, _, used = run([0x9D, 0xFF, 0x30],
                         setup=lambda c, b: setattr(c, "x", 0x01))
        self.assertEqual(used, 5, "writes do not get a conditional penalty")

    def test_zero_page_indexed_wraps_within_page_zero(self):
        def setup(c, b):
            c.x = 0x10
            b.mem[0x000F] = 0x42
        cpu, _, _ = run([0xB5, 0xFF], setup=setup)   # lda $FF,x -> $0F
        self.assertEqual(cpu.a, 0x42)

    def test_indirect_y_crossing_page(self):
        def setup(c, b):
            c.y = 0x01
            b.mem[0x20] = 0xFF
            b.mem[0x21] = 0x30
            b.mem[0x3100] = 0x77
        cpu, _, used = run([0xB1, 0x20], setup=setup)
        self.assertEqual(cpu.a, 0x77)
        self.assertEqual(used, 6)

    def test_indirect_x_pointer_wraps_in_page_zero(self):
        def setup(c, b):
            c.x = 0x01
            b.mem[0x00] = 0x34
            b.mem[0xFF] = 0x12      # pointer low at $FF, high wraps to $00
            b.mem[0x3412] = 0x5A
        cpu, _, _ = run([0xA1, 0xFE], setup=setup)
        self.assertEqual(cpu.a, 0x5A)

    def test_absolute_y_indexing(self):
        def setup(c, b):
            c.y = 0x05
            b.mem[0x3005] = 0x99
        cpu, _, _ = run([0xB9, 0x00, 0x30], setup=setup)
        self.assertEqual(cpu.a, 0x99)


class ToolCpuArithmetic(unittest.TestCase):
    def test_adc_carry_and_overflow(self):
        cpu, _, _ = run([0xA9, 0x7F, 0x18, 0x69, 0x01], steps=3)
        self.assertEqual(cpu.a, 0x80)
        self.assertTrue(cpu.p & cpu_mod.FLAG_V, "0x7F + 1 overflows signed")
        self.assertTrue(cpu.p & cpu_mod.FLAG_N)
        self.assertFalse(cpu.p & cpu_mod.FLAG_C)

        cpu, _, _ = run([0xA9, 0xFF, 0x18, 0x69, 0x02], steps=3)
        self.assertEqual(cpu.a, 0x01)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C)
        self.assertFalse(cpu.p & cpu_mod.FLAG_V)

    def test_adc_uses_incoming_carry(self):
        cpu, _, _ = run([0xA9, 0x10, 0x38, 0x69, 0x01], steps=3)
        self.assertEqual(cpu.a, 0x12)

    def test_sbc_borrow_semantics(self):
        cpu, _, _ = run([0xA9, 0x05, 0x38, 0xE9, 0x03], steps=3)
        self.assertEqual(cpu.a, 0x02)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C, "no borrow leaves carry set")

        cpu, _, _ = run([0xA9, 0x03, 0x38, 0xE9, 0x05], steps=3)
        self.assertEqual(cpu.a, 0xFE)
        self.assertFalse(cpu.p & cpu_mod.FLAG_C, "borrow clears carry")

    def test_sbc_signed_overflow(self):
        cpu, _, _ = run([0xA9, 0x80, 0x38, 0xE9, 0x01], steps=3)
        self.assertEqual(cpu.a, 0x7F)
        self.assertTrue(cpu.p & cpu_mod.FLAG_V)

    def test_cmp_sets_carry_when_greater_or_equal(self):
        cpu, _, _ = run([0xA9, 0x40, 0xC9, 0x40], steps=2)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C)
        self.assertTrue(cpu.p & cpu_mod.FLAG_Z)
        cpu, _, _ = run([0xA9, 0x3F, 0xC9, 0x40], steps=2)
        self.assertFalse(cpu.p & cpu_mod.FLAG_C)

    def test_inc_dec_memory(self):
        def setup(c, b):
            b.mem[0x50] = 0xFF
        cpu, bus, used = run([0xE6, 0x50], setup=setup)
        self.assertEqual(bus.mem[0x50], 0x00)
        self.assertTrue(cpu.p & cpu_mod.FLAG_Z)
        self.assertEqual(used, 5)


class ToolCpuShiftsAndLogic(unittest.TestCase):
    def test_asl_accumulator(self):
        cpu, _, _ = run([0xA9, 0x81, 0x0A], steps=2)
        self.assertEqual(cpu.a, 0x02)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C)

    def test_lsr_memory(self):
        def setup(c, b):
            b.mem[0x60] = 0x03
        cpu, bus, _ = run([0x46, 0x60], setup=setup)
        self.assertEqual(bus.mem[0x60], 0x01)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C)

    def test_rol_rotates_carry_in(self):
        cpu, _, _ = run([0xA9, 0x80, 0x38, 0x2A], steps=3)
        self.assertEqual(cpu.a, 0x01)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C)

    def test_ror_rotates_carry_in(self):
        cpu, _, _ = run([0xA9, 0x01, 0x38, 0x6A], steps=3)
        self.assertEqual(cpu.a, 0x80)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C)

    def test_bit_copies_bits_6_and_7(self):
        def setup(c, b):
            c.a = 0x00
            b.mem[0x70] = 0xC0
        cpu, _, _ = run([0x24, 0x70], setup=setup)
        self.assertTrue(cpu.p & cpu_mod.FLAG_Z)
        self.assertTrue(cpu.p & cpu_mod.FLAG_N)
        self.assertTrue(cpu.p & cpu_mod.FLAG_V)

    def test_eor_and_ora(self):
        cpu, _, _ = run([0xA9, 0xF0, 0x49, 0xFF], steps=2)
        self.assertEqual(cpu.a, 0x0F)
        cpu, _, _ = run([0xA9, 0xF0, 0x09, 0x0F], steps=2)
        self.assertEqual(cpu.a, 0xFF)


class ToolCpuControlFlow(unittest.TestCase):
    def test_branch_not_taken_costs_two(self):
        _, _, used = run([0xD0, 0x10],
                         setup=lambda c, b: setattr(c, "p", cpu_mod.FLAG_Z))
        self.assertEqual(used, 2)

    def test_branch_taken_costs_three(self):
        cpu, _, used = run([0xD0, 0x10], start=0x0200)
        self.assertEqual(used, 3)
        self.assertEqual(cpu.pc, 0x0212)

    def test_branch_taken_across_page_costs_four(self):
        _, _, used = run([0xD0, 0x7F], start=0x02F0)
        self.assertEqual(used, 4)

    def test_backward_branch(self):
        cpu, _, _ = run([0xD0, 0xFE], start=0x0200)
        self.assertEqual(cpu.pc, 0x0200, "offset -2 branches to itself")

    def test_jsr_rts_round_trip(self):
        bus = FlatBus()
        bus.mem[0x0200:0x0203] = bytes([0x20, 0x00, 0x03])   # jsr $0300
        bus.mem[0x0300] = 0x60                                # rts
        cpu = cpu_mod.CPU(bus)
        cpu.pc = 0x0200
        cpu.sp = 0xFD
        c1 = cpu.step()
        self.assertEqual(cpu.pc, 0x0300)
        self.assertEqual(c1, 6)
        self.assertEqual(cpu.sp, 0xFB)
        c2 = cpu.step()
        self.assertEqual(cpu.pc, 0x0203)
        self.assertEqual(c2, 6)
        self.assertEqual(cpu.sp, 0xFD)

    def test_indirect_jmp_page_boundary_bug(self):
        def setup(c, b):
            b.mem[0x30FF] = 0x34
            b.mem[0x3000] = 0x12    # high byte wraps within the page
            b.mem[0x3100] = 0xFF
        cpu, _, used = run([0x6C, 0xFF, 0x30], setup=setup)
        self.assertEqual(cpu.pc, 0x1234,
                         "the 6502 does not carry when fetching the high byte")
        self.assertEqual(used, 5)

    def test_nmi_pushes_state_and_vectors(self):
        bus = FlatBus()
        bus.mem[0xFFFA] = 0x00
        bus.mem[0xFFFB] = 0x40
        cpu = cpu_mod.CPU(bus)
        cpu.pc = 0x1234
        cpu.sp = 0xFD
        cpu.p = cpu_mod.FLAG_U
        cpu.nmi_pending = True
        used = cpu.step()
        self.assertEqual(cpu.pc, 0x4000)
        self.assertEqual(used, 7)
        self.assertEqual(cpu.sp, 0xFA)
        self.assertTrue(cpu.p & cpu_mod.FLAG_I)
        self.assertTrue(cpu.last_was_nmi)
        self.assertEqual(bus.mem[0x01FD], 0x12)
        self.assertEqual(bus.mem[0x01FC], 0x34)

    def test_rti_restores_pc_and_flags(self):
        bus = FlatBus()
        bus.mem[0x0200] = 0x40
        bus.mem[0x01FB] = cpu_mod.FLAG_C | cpu_mod.FLAG_U
        bus.mem[0x01FC] = 0x78
        bus.mem[0x01FD] = 0x56
        cpu = cpu_mod.CPU(bus)
        cpu.pc = 0x0200
        cpu.sp = 0xFA
        cpu.step()
        self.assertEqual(cpu.pc, 0x5678)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C)
        self.assertEqual(cpu.sp, 0xFD)

    def test_irq_is_blocked_by_the_interrupt_flag(self):
        bus = FlatBus()
        bus.mem[0x0200] = 0xEA
        cpu = cpu_mod.CPU(bus)
        cpu.pc = 0x0200
        cpu.p = cpu_mod.FLAG_I
        cpu.irq_line = True
        cpu.step()
        self.assertEqual(cpu.pc, 0x0201, "the IRQ must have been ignored")


class ToolCpuStackAndTransfers(unittest.TestCase):
    def test_php_plp_round_trip(self):
        cpu, _, _ = run([0x38, 0x08, 0x18, 0x28], steps=4)
        self.assertTrue(cpu.p & cpu_mod.FLAG_C, "plp restored the carry")

    def test_pha_pla_sets_flags(self):
        cpu, _, _ = run([0xA9, 0x00, 0x48, 0xA9, 0xFF, 0x68], steps=4)
        self.assertEqual(cpu.a, 0x00)
        self.assertTrue(cpu.p & cpu_mod.FLAG_Z)

    def test_stack_wraps_within_page_one(self):
        cpu, bus, _ = run([0x48], setup=lambda c, b: setattr(c, "sp", 0x00))
        self.assertEqual(cpu.sp, 0xFF)
        self.assertEqual(bus.mem[0x0100], cpu.a)

    def test_transfers(self):
        cpu, _, _ = run([0xA9, 0x5A, 0xAA, 0xA8], steps=3)
        self.assertEqual((cpu.x, cpu.y), (0x5A, 0x5A))
        cpu, _, _ = run([0xA2, 0x33, 0x9A, 0xBA], steps=3)
        self.assertEqual(cpu.sp, 0x33)
        self.assertEqual(cpu.x, 0x33)

    def test_txs_does_not_set_flags(self):
        cpu, _, _ = run([0xA2, 0x00, 0x9A], steps=2)
        self.assertTrue(cpu.p & cpu_mod.FLAG_Z, "the Z from ldx #0 must survive")


if __name__ == "__main__":
    unittest.main()
