"""Emulated tests for M2-C persistent party state.

ASSIGNMENT 019 §6, on `jrpg-party-fixture` -- a TEST-ONLY build: the
production engine plus `src/world/party_probe.s` and two conditional call
sites in `demo.s`. **The production ROM contains neither.** It does contain
`src/world/party.s`, which is the deliverable.

THE EXPECTATION IS INDEPENDENT, THREE TIMES OVER. The runtime copies the ROM
definitions; `ptp_verify` recomputes its expectations from the slot index and
those same ROM tables; and `support.party_expected_after_probe_setup` derives
them a third time from the authored JSON the asset compiler consumed. The
JSON is the input, so where they disagree it is right.

TWO EXECUTION CLASSES, KEPT APART AND LABELLED:

  * AUTHENTIC -- the probe scripts itself from `frame_count` and these tests
    only observe RAM. Initialization, four-member capacity, independent
    state, persistence across transitions.
  * INSTRUMENTED -- the PC is forced so a routine can be handed an argument
    no code in the ROM would hand it. Invalid indices, invalid field ids,
    out-of-range values. An authentic build cannot reach these, which is
    exactly why the bounds check needs them.
"""
import unittest

import support


class _Party(unittest.TestCase):
    def setUp(self):
        support.require_party_build()
        self.s = support.PartySession()

    def settle(self, frames=None):
        """Long enough for at least one full verification pass to have run."""
        self.s.nes.run_frames(frames if frames is not None
                              else support.PTP_PERIOD * 2 + 8)

    # ---- the instrumented call mechanism ---------------------------------

    def _call(self, routine):
        """Call a routine with a SENTINEL RETURN ADDRESS pushed.

        The same mechanism `test_emulated_text.py` uses, and for the same
        reason: forcing the PC without pushing a return address leaves the
        closing `rts` popping two bytes nobody pushed, the stack pointer
        drifts up two per call, and after a few calls the CPU runs into zero
        page. A known return address goes on the stack and the run stops when
        the PC reaches it, leaving the stack exactly as it was.
        """
        s = self.s
        sentinel = s.addr("party_init")     # any ROM address; never executed
        ret = (sentinel - 1) & 0xFFFF
        sp = s.nes.cpu.sp
        s.nes.cpu_write(0x0100 + sp, ret >> 8)
        s.nes.cpu_write(0x0100 + ((sp - 1) & 0xFF), ret & 0xFF)
        s.nes.cpu.sp = (sp - 2) & 0xFF
        s.nes.cpu.pc = s.addr(routine)
        for _ in range(20000):
            s.nes.step_instruction()
            if s.nes.cpu.pc == sentinel:
                break
        else:
            self.fail(f"{routine} did not return to the sentinel")
        self.assertEqual(s.nes.cpu.sp, sp,
                         f"{routine} left the stack unbalanced")

    def put(self, slot, field, value, settle=True):
        """party_put. -> (carry, d_bad). INSTRUMENTED."""
        s = self.s
        if settle:
            self.settle(8)
        bad0 = s.u8("pty_bad")
        s.nes.cpu_write(s.addr("tmp4"), value & 0xFF)
        s.nes.cpu_write(s.addr("tmp5"), (value >> 8) & 0xFF)
        s.nes.cpu.a, s.nes.cpu.x = field, slot
        self._call("party_put")
        return bool(s.nes.cpu.p & 0x01), s.u8("pty_bad") - bad0

    def get(self, slot, field, settle=True):
        """party_get. -> (carry, value, d_bad). INSTRUMENTED."""
        s = self.s
        if settle:
            self.settle(8)
        bad0 = s.u8("pty_bad")
        # Poison tmp4/tmp5 first: a REFUSED read must leave them alone, and
        # if they already held zero a refusal would be indistinguishable
        # from a value of zero.
        s.nes.cpu_write(s.addr("tmp4"), 0x5A)
        s.nes.cpu_write(s.addr("tmp5"), 0x5A)
        s.nes.cpu.a, s.nes.cpu.x = field, slot
        self._call("party_get")
        value = (s.nes.cpu_read(s.addr("tmp4"))
                 | (s.nes.cpu_read(s.addr("tmp5")) << 8))
        return bool(s.nes.cpu.p & 0x01), value, s.u8("pty_bad") - bad0


# =============================================================== authentic ==

class EmulatedPartyInitialization(_Party):
    """§6: party initialization. AUTHENTIC -- nothing is injected."""

    def test_the_authored_starting_roster_is_instantiated(self):
        """`party_init` runs once from `world_main`, before the first scene.

        Observed on the PRODUCTION path: the fixture's probe fills the table
        to four afterwards, so this is checked from a session that has not
        yet run `ptp_init`... which is impossible, because both run before
        the first frame. So the authored roster is checked against the
        generated starting ids instead, via the probe's own first check --
        see `test_the_probe_observed_party_init_before_touching_it`.
        """
        chars, start = support.character_roster()
        # FOUR SINCE M2-D. The roster grew from two to four so the Executive
        # can evaluate all four battle character designs and the front/back
        # row pairing by playing -- the battle scene draws one design per
        # party SLOT. The empty-slot cases this used to cover from authored
        # data are covered by instrumented tests that force holes.
        self.assertEqual(start, [0, 1, 2, 3],
                         "this test is written against the four-member "
                         "authored roster; the content changed")
        self.assertGreaterEqual(len(chars), support.PTY_MAX)

    def test_the_probe_observed_party_init_before_touching_it(self):
        """`ptp_init`'s FIRST check is `party_count == PTY_START_COUNT`.

        That is the only moment the authored roster is observable, because
        the probe then fills the table to four. It is recorded in `ptp_ok`,
        and `ptp_fail` staying zero is what says it passed.
        """
        s = self.s
        self.settle(8)
        self.assertEqual(s.u8("ptp_setup_done"), 1,
                         "the probe's setup did not run")
        self.assertEqual(s.u16("ptp_fail"), 0,
                         "the probe recorded a failure during setup, which "
                         "includes party_init's own result")

    def test_a_new_session_leaves_no_slot_uninitialized(self):
        """Every slot is either a defined character or PTY_EMPTY.

        Power-on RAM is arbitrary, so this is what says `party_clear` ran.
        A slot holding, say, $3C would be a plausible-looking character id
        that the ROM has no definition for.
        """
        s = self.s
        self.settle(8)
        chars, _ = support.character_roster()
        for slot in range(support.PTY_MAX):
            ident = s.field(slot, "ID")
            self.assertTrue(
                ident == support.PTY_EMPTY or ident < len(chars),
                f"slot {slot} holds character id {ident}, which is neither "
                f"PTY_EMPTY nor one of the {len(chars)} defined characters")

    def test_pty_bad_is_zero_before_anything_invalid_is_asked(self):
        """The probe makes four DELIBERATE out-of-range calls during setup,
        so the count is exactly four -- not zero, and not more.

        A larger number would mean something in the engine is making a bad
        request of its own.
        """
        self.settle(8)
        self.assertEqual(
            self.s.u8("pty_bad"), 4,
            "pty_bad should be exactly the four refusals ptp_init asks for; "
            "anything else means an unintended out-of-range request")


class EmulatedPartyCapacity(_Party):
    """§6: four-member capacity, and independent character state."""

    def test_four_members_are_held_simultaneously(self):
        s = self.s
        self.settle(8)
        ids = [s.field(i, "ID") for i in range(support.PTY_MAX)]
        self.assertEqual(ids, [0, 1, 2, 3],
                         f"the four slots hold {ids}; the probe fills every "
                         f"slot, so a party of four must be representable")

    def test_every_field_of_every_member_is_what_the_json_says(self):
        """§6's independent expected values, and the strongest single test
        here: 15 fields x 4 members, all derived from the authored JSON."""
        s = self.s
        self.settle(8)
        want = support.party_expected_after_probe_setup()
        for slot in range(support.PTY_MAX):
            for name, expected in want[slot].items():
                with self.subTest(slot=slot, field=name):
                    self.assertEqual(
                        s.field(slot, name), expected,
                        f"slot {slot} field {name}")

    def test_character_state_is_independent(self):
        """Writing one member must not disturb another.

        THE ARRAYS MAKE THIS THE INTERESTING CASE: a field's four members are
        four CONSECUTIVE bytes, so an off-by-one index lands on a neighbour
        with no fault at all.
        """
        s = self.s
        self.settle(8)
        before = [s.field(i, "HP") for i in range(support.PTY_MAX)]
        carry, bad = self.put(1, support.PF["HP"], 777)
        self.assertFalse(carry, "a legal HP write was refused")
        self.assertEqual(bad, 0)
        after = [s.field(i, "HP") for i in range(support.PTY_MAX)]
        self.assertEqual(after[1], 777)
        for i in (0, 2, 3):
            self.assertEqual(
                after[i], before[i],
                f"writing slot 1's HP changed slot {i}'s from {before[i]} to "
                f"{after[i]}")

    def test_the_sixteen_bit_fields_hold_the_authored_maximum(self):
        """WREN's HP and MP maxima are 999, authored precisely so that the
        16-bit width is exercised by CONTENT and not only by a test."""
        s = self.s
        self.settle(8)
        chars, _ = support.character_roster()
        big = max(c["hp_max"] for c in chars)
        self.assertGreater(big, 255,
                           "no authored character exceeds 255 HP, so the "
                           "16-bit fields are not exercised by content")
        slot = next(i for i in range(support.PTY_MAX)
                    if chars[i]["hp_max"] == big)
        self.assertEqual(s.field(slot, "HP_MAX"), big)


class EmulatedPartyPersistence(_Party):
    """§6: persistence across repeated map transitions. AUTHENTIC."""

    def test_the_party_survives_repeated_map_transitions(self):
        """THE CENTRAL M2-C PROPERTY. §5: scene initialization must not reset
        persistent party state.

        The map selector is driven rather than the player walked, because
        what matters is that `load_scene` ran -- and `cycle_map` is the one
        definition of that gesture (`B held + A`, M1-D.4).
        """
        s = self.s
        self.settle(8)
        want = support.party_expected_after_probe_setup()
        # AND THE TRANSITIONS MUST ACTUALLY HAPPEN. "It survived six
        # transitions" passes just as well if `cycle_map` did nothing --
        # the vacuous shape this project has found six times. The distinct
        # maps visited are collected and asserted below.
        maps = {s.u8("demo_map")}
        for round_ in range(6):
            s.cycle_map()
            s.nes.run_frames(40)
            maps.add(s.u8("demo_map"))
            for slot in range(support.PTY_MAX):
                for name in ("ID", "HP", "MP", "XP", "LEVEL", "STATUS",
                             "HP_MAX"):
                    self.assertEqual(
                        s.field(slot, name), want[slot][name],
                        f"after {round_ + 1} transition(s), slot {slot} "
                        f"field {name} changed; load_scene must not touch "
                        f"party state")
        self.assertGreaterEqual(
            len(maps), 2,
            f"only {len(maps)} distinct map(s) were visited; every check "
            f"above would pass whether or not a scene ever loaded")

    def test_the_probe_keeps_verifying_and_never_fails(self):
        """The probe re-verifies every PTP_PERIOD frames, which spans the
        transitions above. A `load_scene` that reset the party would show up
        as `ptp_fail` climbing."""
        s = self.s
        self.settle()
        for _ in range(4):
            s.cycle_map()
            s.nes.run_frames(support.PTP_PERIOD + 8)
        passes = s.u8("ptp_passes")
        self.assertGreaterEqual(
            passes, 3,
            f"only {passes} verification pass(es) ran; the test cannot say "
            f"anything about persistence")
        self.assertEqual(s.u16("ptp_fail"), 0,
                         f"the probe recorded {s.u16('ptp_fail')} failed "
                         f"check(s) across {passes} passes")
        self.assertGreater(s.u16("ptp_ok"), 100)

    def test_the_party_is_not_an_entity(self):
        """§4: party members must not be overworld movement entities.

        THE OCCUPANCY TEST IS `ent_def == ENT_FREE`, NOT `ent_state`.
        `ENT_FREE` ($FF) is documented as "ent_def of an empty slot" and is
        reserved exclusively for it; the first version of this test read
        `ent_state` and reported 8 of 8 slots occupied on a map with 5
        authored NPCs, which was the test being wrong rather than the engine.

        The structural half of §4 -- that no code links a party slot to an
        entity slot -- is a source property and lives in
        `HostPartyEntitySeparation`.
        """
        s = self.s
        self.settle(8)
        occupied = sum(1 for i in range(8)
                       if s.u8_at(s.addr("ent_def") + i) != 0xFF)
        authored = s.u8("map_npc_count")
        self.assertEqual(
            occupied, authored,
            f"{occupied} entity slots are occupied against {authored} "
            f"authored NPCs; the entity population must be exactly what the "
            f"map authored, with no party member given a slot")


class EmulatedPartyMemoryIsolation(_Party):
    """§6: preservation of unrelated runtime memory.

    THE LAYOUT-INDEPENDENT ORACLE. The probe's canary is the cheap authentic
    version; this snapshots all of internal RAM OUTSIDE the party block and
    asserts a party write changes nothing in it.
    """

    #: THE STACK PAGE IS NOT "UNRELATED MEMORY". $0100-$01FF is where every
    #: `jsr` puts its return address, so a routine that writes nothing at all
    #: still changes it -- measured: a refused party_put showed five changed
    #: bytes at $01F9-$01FD, which was this test's own call mechanism and the
    #: routine's own `jsr`. Excluding it is not a weakening: the stack is
    #: scratch by definition, and `tools/measure_party.py` measures the depth
    #: separately.
    STACK_PAGE = (0x0100, 0x0200)

    def ram_outside_party(self):
        """Every internal-RAM byte that is NOT a party byte.

        **THE PARTY IS A SET OF ADDRESSES, NOT A RANGE.** 022-C §8 put
        `pty_res` and `pty_lck` at the end of BSS, so `min..max` over the
        arrays came to cover every `bt_*` variable in between -- 25 bytes
        that this oracle would then have excluded from "outside the party",
        making a `party_put` that corrupted `bt_flags` invisible to it.
        `party_addresses` is the set, so those 25 bytes are watched again.
        """
        s = self.s
        party = s.party_addresses()
        return {a: s.nes.cpu_read(a)
                for a in range(0x0000, 0x0800)
                if a not in party
                and not self.STACK_PAGE[0] <= a < self.STACK_PAGE[1]}

    def test_a_party_write_changes_nothing_outside_the_party_block(self):
        s = self.s
        self.settle(8)
        before = self.ram_outside_party()
        # No frames in between: the engine is running and would change its
        # own state for reasons unrelated to the write.
        s.nes.cpu_write(s.addr("tmp4"), 0x11)
        s.nes.cpu_write(s.addr("tmp5"), 0x22)
        s.nes.cpu.a, s.nes.cpu.x = support.PF["HP"], 2
        self._call("party_put")
        after = self.ram_outside_party()
        # party_put is documented to clobber A, X, Y and `ptr`, and tmp4/tmp5
        # ARE its argument -- so those are expected to differ.
        allowed = {s.addr("ptr"), s.addr("ptr") + 1,
                   s.addr("tmp4"), s.addr("tmp5")}
        diff = {hex(a) for a in before
                if before[a] != after[a] and a not in allowed}
        self.assertEqual(diff, set(),
                         f"party_put changed {len(diff)} byte(s) outside the "
                         f"party block: {sorted(diff)[:12]}")

    def test_an_out_of_range_write_changes_nothing_at_all(self):
        """§5: "Prevent invalid indices from modifying adjacent memory."

        The whole of internal RAM, party block included, must be untouched --
        a refused request writes nothing anywhere except its own counter.
        """
        s = self.s
        self.settle(8)
        before = [s.nes.cpu_read(a) for a in range(0x0000, 0x0800)]
        bad_addr = s.addr("pty_bad")
        stack = range(*self.STACK_PAGE)
        s.nes.cpu_write(s.addr("tmp4"), 0xEE)
        s.nes.cpu_write(s.addr("tmp5"), 0x00)
        s.nes.cpu.a, s.nes.cpu.x = support.PF["HP"], support.PTY_MAX
        self._call("party_put")
        self.assertTrue(bool(s.nes.cpu.p & 0x01), "slot 4 was accepted")
        after = [s.nes.cpu_read(a) for a in range(0x0000, 0x0800)]
        allowed = {s.addr("ptr"), s.addr("ptr") + 1,
                   s.addr("tmp4"), s.addr("tmp5"), bad_addr}
        diff = [hex(a) for a in range(0x0800)
                if before[a] != after[a] and a not in allowed
                and a not in stack]
        self.assertEqual(diff, [],
                         f"a refused party_put wrote {len(diff)} byte(s): "
                         f"{diff[:12]}")

    def test_the_canary_is_adjacent_to_the_party_block(self):
        """Makes the probe's comment true or fails.

        `party_probe.s` says its canary "usually lands immediately above the
        party arrays", which is a claim about link order. If a future change
        moves it, the probe's canary stops being a witness to an index that
        overran `pty_mpmax_hi` -- and the comment would quietly be wrong.
        """
        s = self.s
        _lo, hi = s.party_core_block()
        canary = s.addr("ptp_canary")
        self.assertLess(
            abs(canary - hi), 64,
            f"ptp_canary is at ${canary:04X} and the party block ends at "
            f"${hi:04X}; the canary is no longer near the arrays it watches")

    def test_the_canary_is_intact_after_many_passes(self):
        s = self.s
        self.settle()
        vals = [s.u8_at(s.addr("ptp_canary") + i)
                for i in range(support.PTP_CANARY_LEN)]
        self.assertEqual(vals, [support.PTP_CANARY] * support.PTP_CANARY_LEN)


# ============================================================ instrumented ==

class EmulatedPartyBounds(_Party):
    """§6: valid and invalid member access. INSTRUMENTED, and labelled.

    The probe makes four out-of-range calls authentically; everything here
    forces the PC, because an authentic build cannot ask a routine for
    something no code in it asks for.

    `tools/break_party_bounds.py` is the negative control and every test here
    must fail under it.
    """

    def test_an_index_one_past_the_last_slot_is_refused(self):
        """THE ADJACENT-FIELD CASE. Slot 4 of `pty_hp_lo` IS slot 0 of
        `pty_hp_hi` -- a different field of the same member, with no fault
        and a value that looks entirely plausible."""
        carry, bad = self.put(support.PTY_MAX, support.PF["HP"], 0x1234)
        self.assertTrue(carry, "slot 4 was accepted")
        self.assertEqual(bad, 1, "the refusal was not counted")

    def test_a_far_out_of_range_index_is_refused(self):
        for slot in (5, 20, 128, 255):
            with self.subTest(slot=slot):
                carry, bad = self.put(slot, support.PF["HP"], 1)
                self.assertTrue(carry, f"slot {slot} was accepted")
                self.assertEqual(bad, 1)

    def test_an_out_of_range_index_is_refused_by_get_too(self):
        carry, value, bad = self.get(support.PTY_MAX, support.PF["HP"])
        self.assertTrue(carry, "party_get accepted slot 4")
        self.assertEqual(bad, 1)
        self.assertEqual(value, 0x5A5A,
                         "a refused party_get overwrote tmp4/tmp5; a caller "
                         "cannot then tell a refusal from a value")

    def test_an_invalid_field_id_is_refused(self):
        for field in (support.PF_COUNT, support.PF_COUNT + 1, 100, 255):
            with self.subTest(field=field):
                carry, bad = self.put(0, field, 1)
                self.assertTrue(carry, f"field {field} was accepted")
                self.assertEqual(bad, 1)

    def test_every_valid_slot_and_field_is_accepted(self):
        """THE CONTROL FOR EVERY REFUSAL TEST ABOVE.

        If the bounds were off by one -- `>=` where `>` belongs -- slot 3 or
        field 14 would be refused and the refusal tests would all pass for
        the wrong reason.
        """
        for slot in range(support.PTY_MAX):
            for name, field in support.PF.items():
                if name == "ID":
                    continue        # its value range is checked separately
                with self.subTest(slot=slot, field=name):
                    carry, _value, bad = self.get(slot, field, settle=False)
                    self.assertFalse(
                        carry, f"party_get refused the legal slot {slot} "
                               f"field {name}")
                    self.assertEqual(bad, 0)

    def test_the_last_slot_and_the_last_field_are_accepted(self):
        """The two exact boundary values, named, because they are the ones an
        off-by-one moves."""
        carry, _v, bad = self.get(support.PTY_MAX - 1, support.PF_COUNT - 1)
        self.assertFalse(carry, "slot 3, field 14 was refused")
        self.assertEqual(bad, 0)


class EmulatedPartyNumericBounds(_Party):
    """§6: numeric boundary values. INSTRUMENTED."""

    def test_a_sixteen_bit_field_holds_zero_and_sixty_five_thousand(self):
        s = self.s
        self.settle(8)
        for value in (0, 1, 255, 256, 999, 1000, 0xFFFE, 0xFFFF):
            with self.subTest(value=value):
                carry, bad = self.put(0, support.PF["HP"], value,
                                      settle=False)
                self.assertFalse(carry, f"HP = {value} was refused")
                self.assertEqual(bad, 0)
                self.assertEqual(s.field(0, "HP"), value)

    def test_an_eight_bit_field_holds_zero_and_two_hundred_fifty_five(self):
        s = self.s
        self.settle(8)
        for value in (0, 1, 254, 255):
            with self.subTest(value=value):
                carry, bad = self.put(2, support.PF["ATK"], value,
                                      settle=False)
                self.assertFalse(carry, f"ATK = {value} was refused")
                self.assertEqual(bad, 0)
                self.assertEqual(s.field(2, "ATK"), value)

    def test_a_value_that_does_not_fit_an_eight_bit_field_is_refused(self):
        """REFUSED, NOT TRUNCATED. Storing 300 as 44 would give the caller
        something it did not ask for, silently."""
        s = self.s
        self.settle(8)
        before = s.field(2, "ATK")
        for value in (256, 300, 0xFFFF):
            with self.subTest(value=value):
                carry, bad = self.put(2, support.PF["ATK"], value,
                                      settle=False)
                self.assertTrue(carry, f"ATK = {value} was accepted into a "
                                       f"one-byte field")
                self.assertEqual(bad, 1)
                self.assertEqual(s.field(2, "ATK"), before,
                                 "a refused write changed the field anyway")

    def test_a_character_id_the_rom_does_not_define_is_refused(self):
        """PF_ID IS THE ONE FIELD WHOSE VALUE IS VALIDATED, because the
        engine DEREFERENCES it -- `chardef_name`, `chardef_sprite`. An id
        past the table would read past the ROM arrays, which is the hazard
        CLAUDE.md records for `ent_def`."""
        s = self.s
        self.settle(8)
        chars, _ = support.character_roster()
        before = s.field(1, "ID")
        for value in (len(chars), len(chars) + 1, 200, 254):
            with self.subTest(value=value):
                carry, bad = self.put(1, support.PF["ID"], value,
                                      settle=False)
                self.assertTrue(carry, f"character id {value} was accepted "
                                       f"with only {len(chars)} defined")
                self.assertEqual(bad, 1)
                self.assertEqual(s.field(1, "ID"), before)

    def test_a_defined_character_id_and_pty_empty_are_accepted(self):
        """THE CONTROL for the test above: every id the ROM defines, and the
        empty marker, must still be writable."""
        s = self.s
        self.settle(8)
        chars, _ = support.character_roster()
        for value in list(range(len(chars))) + [support.PTY_EMPTY]:
            with self.subTest(value=value):
                carry, bad = self.put(3, support.PF["ID"], value,
                                      settle=False)
                self.assertFalse(carry, f"character id {value} was refused")
                self.assertEqual(bad, 0)
                self.assertEqual(s.field(3, "ID"), value)

    def test_pty_bad_saturates(self):
        """A count that wrapped to zero would read as "no failures"."""
        s = self.s
        self.settle(8)
        s.nes.cpu_write(s.addr("pty_bad"), 0xFE)
        self.put(support.PTY_MAX, support.PF["HP"], 0, settle=False)
        self.assertEqual(s.u8("pty_bad"), 0xFF)
        self.put(support.PTY_MAX, support.PF["HP"], 0, settle=False)
        self.assertEqual(s.u8("pty_bad"), 0xFF,
                         "pty_bad wrapped past 255")


class EmulatedPartyLifecycle(_Party):
    """§6: reset behaviour, and the add/remove lifecycle. INSTRUMENTED."""

    def call(self, routine, a=None, x=None):
        s = self.s
        if a is not None:
            s.nes.cpu.a = a
        if x is not None:
            s.nes.cpu.x = x
        self._call(routine)
        return bool(s.nes.cpu.p & 0x01)

    def test_party_clear_empties_every_slot(self):
        s = self.s
        self.settle(8)
        self._call("party_clear")
        for slot in range(support.PTY_MAX):
            self.assertEqual(s.field(slot, "ID"), support.PTY_EMPTY,
                             f"slot {slot} is not empty after party_clear")
            for name in ("LEVEL", "HP", "MP", "XP", "ATK", "STATUS"):
                self.assertEqual(
                    s.field(slot, name), 0,
                    f"slot {slot} field {name} survived party_clear; a "
                    f"removed member's values must not be findable")

    def test_party_clear_does_not_clear_the_refusal_count(self):
        """A diagnostic count outlives the party being rebuilt. Only reset
        clears it."""
        s = self.s
        self.settle(8)
        before = s.u8("pty_bad")
        self.assertGreater(before, 0, "the probe should have left refusals")
        self._call("party_clear")
        self.assertEqual(s.u8("pty_bad"), before)

    def test_party_init_rebuilds_the_authored_roster(self):
        """RESET BEHAVIOUR. Calling it again returns the party to exactly a
        new session's state -- which is what makes it a *new session*
        initializer rather than a load."""
        s = self.s
        self.settle(8)
        self.put(0, support.PF["HP"], 7)
        self._call("party_init")
        chars, start = support.character_roster()
        for slot in range(support.PTY_MAX):
            ident = s.field(slot, "ID")
            if slot < len(start):
                self.assertEqual(ident, start[slot])
                self.assertEqual(
                    s.field(slot, "HP"), chars[start[slot]]["hp_max"],
                    "a newly instantiated member starts at full HP")
                self.assertEqual(s.field(slot, "XP"), 0)
            else:
                self.assertEqual(
                    ident, support.PTY_EMPTY,
                    f"slot {slot} is not empty, but the authored roster has "
                    f"only {len(start)} members")

    def test_party_remove_empties_one_slot_and_leaves_the_others(self):
        s = self.s
        self.settle(8)
        before = [s.field(i, "HP") for i in range(support.PTY_MAX)]
        self.assertFalse(self.call("party_remove", x=1))
        self.assertEqual(s.field(1, "ID"), support.PTY_EMPTY)
        self.assertEqual(s.field(1, "HP"), 0)
        for i in (0, 2, 3):
            self.assertEqual(s.field(i, "HP"), before[i],
                             f"removing slot 1 changed slot {i}")

    def test_party_remove_refuses_an_invalid_slot(self):
        s = self.s
        self.settle(8)
        bad0 = s.u8("pty_bad")
        self.assertTrue(self.call("party_remove", x=support.PTY_MAX))
        self.assertEqual(s.u8("pty_bad") - bad0, 1)

    def test_party_add_refuses_an_undefined_character(self):
        s = self.s
        self.settle(8)
        chars, _ = support.character_roster()
        bad0 = s.u8("pty_bad")
        self.assertTrue(self.call("party_add", a=len(chars), x=0))
        self.assertEqual(s.u8("pty_bad") - bad0, 1)

    def test_party_add_refuses_an_invalid_slot(self):
        s = self.s
        self.settle(8)
        bad0 = s.u8("pty_bad")
        self.assertTrue(self.call("party_add", a=0, x=support.PTY_MAX))
        self.assertEqual(s.u8("pty_bad") - bad0, 1)

    def test_party_add_preserves_x(self):
        """The header promises it, `party_init` and `ptp_init` both keep
        their counter in `cnt0` anyway, and a test says so rather than
        leaving the promise to inspection."""
        s = self.s
        self.settle(8)
        s.nes.cpu.a, s.nes.cpu.x = 2, 3
        self._call("party_add")
        self.assertEqual(s.nes.cpu.x, 3,
                         "party_add clobbered the slot index in X")

    def test_party_count_counts_a_hole(self):
        """A PARTY OF TWO CAN OCCUPY SLOTS 0 AND 3.

        `party_count` is a routine and not a variable precisely so this
        cannot go stale -- and nothing may use its result as an iteration
        bound, which is the defect `ent_count` produced.
        """
        s = self.s
        self.settle(8)
        self.call("party_remove", x=1)
        self.call("party_remove", x=2)
        self._call("party_count")
        self.assertEqual(s.nes.cpu.a, 2,
                         "party_count did not count slots 0 and 3 as two")
        self.assertEqual(s.field(3, "ID"), 3,
                         "the member above the hole was removed too")

    def test_party_occupied_distinguishes_empty_from_invalid(self):
        s = self.s
        self.settle(8)
        self.call("party_remove", x=2)
        bad0 = s.u8("pty_bad")
        self.assertFalse(self.call("party_occupied", x=0),
                         "an occupied slot reported empty")
        self.assertTrue(self.call("party_occupied", x=2),
                        "an emptied slot reported occupied")
        self.assertEqual(s.u8("pty_bad") - bad0, 0,
                         "asking about a valid empty slot was counted as a "
                         "caller bug; it is an answer, not an error")
        self.assertTrue(self.call("party_occupied", x=support.PTY_MAX))
        self.assertEqual(s.u8("pty_bad") - bad0, 1,
                         "an out-of-range index was not counted")


class EmulatedPartyNoNvram(_Party):
    """§6: zero cartridge NVRAM writes.

    §3 forbids NVRAM writes and invariant 8 forbids reset writing $6000-$7FFF
    at all. Party state is INTERNAL RAM; a save system is M3's subject.
    """

    def test_no_byte_of_prg_nvram_is_written(self):
        s = self.s
        before = [s.nes.cpu_read(0x6000 + i) for i in range(0, 0x2000, 97)]
        self.settle()
        for _ in range(3):
            s.cycle_map()
            s.nes.run_frames(support.PTP_PERIOD + 8)
        after = [s.nes.cpu_read(0x6000 + i) for i in range(0, 0x2000, 97)]
        self.assertEqual(before, after,
                         "PRG NVRAM changed while party state was being "
                         "initialized and verified")

    def test_nvram_stays_write_protected(self):
        """Boot leaves `$A001 = $C0` and only the save paths lift it -- and
        the production ROM links no save path at all."""
        self.settle(8)
        self.assertEqual(
            self.s.u8("mmc3_ram_prot"), 0xC0,
            "PRG NVRAM write protection was lifted; nothing in M2-C may do "
            "that")


if __name__ == "__main__":
    unittest.main()


class EmulatedPartyResLck(_Party):
    """M2-F.1: the eight authorized permanent bytes, through EXECUTED 6502.

    §8.5 is explicit that host-side validation or direct memory injection is
    not sufficient proof. Everything here drives the real `party_init`,
    `party_add`, `party_remove` and `party_get`/`party_put` in the party
    probe fixture, and reads the arrays the engine actually wrote.

    THE AUTHORED VALUES ARE DELIBERATELY ALL DIFFERENT. `resistance` is
    5/9/7/4 and `luck` 4/7/3/9 across the roster, and neither sequence equals
    any other statistic's -- so a routine that copied `chardef_mag` into
    `pty_res`, or `pty_res` into `pty_lck`, is caught rather than passing on a
    coincidence. That is the same reason the probe's own patterns differ per
    slot.
    """

    #: From assets/world/characters/roster.json -- PROVISIONAL M2-F.1 data.
    AUTHORED_RES = (5, 9, 7, 4)
    AUTHORED_LCK = (4, 7, 3, 9)

    def call(self, routine, a=None, x=None):
        s = self.s
        if a is not None:
            s.nes.cpu.a = a
        if x is not None:
            s.nes.cpu.x = x
        self._call(routine)
        return bool(s.nes.cpu.p & 0x01)

    def test_party_init_writes_the_authored_res_and_lck(self):
        """§8.3: authored DATA, not character-specific engine behaviour."""
        s = self.s
        self.settle(8)
        self._call("party_init")
        for slot in range(support.PTY_MAX):
            with self.subTest(slot=slot):
                self.assertEqual(s.field(slot, "RES"), self.AUTHORED_RES[slot],
                                 f"slot {slot} RES is not the authored value")
                self.assertEqual(s.field(slot, "LCK"), self.AUTHORED_LCK[slot],
                                 f"slot {slot} LCK is not the authored value")

    def test_res_and_lck_are_not_a_copy_of_another_statistic(self):
        """A routine that copied the wrong chardef array would still pass a
        test that only checked the values were non-zero."""
        s = self.s
        self.settle(8)
        self._call("party_init")
        res = [s.field(i, "RES") for i in range(support.PTY_MAX)]
        lck = [s.field(i, "LCK") for i in range(support.PTY_MAX)]
        self.assertNotEqual(res, lck, "RES and LCK are the same vector")
        for other in ("ATK", "DEF", "AGI", "MAG", "LEVEL"):
            vals = [s.field(i, other) for i in range(support.PTY_MAX)]
            self.assertNotEqual(res, vals, f"RES equals {other}")
            self.assertNotEqual(lck, vals, f"LCK equals {other}")

    def test_party_clear_clears_res_and_lck(self):
        """§8.4: an empty slot holds the documented cleared value."""
        s = self.s
        self.settle(8)
        self._call("party_clear")
        for slot in range(support.PTY_MAX):
            with self.subTest(slot=slot):
                self.assertEqual(s.field(slot, "RES"), 0)
                self.assertEqual(s.field(slot, "LCK"), 0)

    def test_party_remove_clears_res_and_lck(self):
        s = self.s
        self.settle(8)
        self._call("party_init")
        self.assertFalse(self.call("party_remove", x=1), "remove was refused")
        self.assertEqual(s.field(1, "ID"), support.PTY_EMPTY)
        self.assertEqual(s.field(1, "RES"), 0,
                         "a removed member's RES is still findable")
        self.assertEqual(s.field(1, "LCK"), 0,
                         "a removed member's LCK is still findable")

    def test_a_reused_slot_takes_the_new_character_s_attributes(self):
        """§8.4: reusing a removed slot must not inherit the previous
        occupant's values -- which is exactly what a missing clear in
        `pty_wipe_slot` would look like, because `party_add` would overwrite
        every field it copies and leave the ones it does not."""
        s = self.s
        self.settle(8)
        self._call("party_init")
        # slot 1 holds character 1 (RES 9, LCK 7). Remove it and put
        # character 3's attributes (RES 4, LCK 9) in its place.
        self.assertFalse(self.call("party_remove", x=1))
        self.assertFalse(self.call("party_add", a=3, x=1),
                         "party_add was refused")
        self.assertEqual(s.field(1, "RES"), self.AUTHORED_RES[3],
                         "the reused slot inherited the previous occupant's "
                         "RES")
        self.assertEqual(s.field(1, "LCK"), self.AUTHORED_LCK[3],
                         "the reused slot inherited the previous occupant's "
                         "LCK")

    def test_a_write_to_res_cannot_reach_lck_or_anything_else(self):
        """The adjacent-field hazard, for the two newest arrays.

        `pty_res` and `pty_lck` are consecutive PTY_MAX-byte arrays, so
        `sta pty_res, x` with X = 4 writes `pty_lck[0]`. `pty_resolve` is the
        one place that is checked, and this drives a real `party_put`.
        """
        s = self.s
        self.settle(8)
        self._call("party_init")
        before_lck = [s.field(i, "LCK") for i in range(support.PTY_MAX)]
        # `put` takes the NUMERIC field id -- it writes it straight to A --
        # and returns (carry, delta_bad), so it must be unpacked: a non-empty
        # tuple is truthy, and `assertTrue(self.put(...))` would pass for an
        # ACCEPTED write as readily as a refused one.
        refused, _ = self.put(3, support.PF["RES"], 0x5A)
        self.assertFalse(refused, "a valid RES write was refused")
        self.assertEqual(s.field(3, "RES"), 0x5A)
        self.assertEqual([s.field(i, "LCK") for i in range(support.PTY_MAX)],
                         before_lck,
                         "writing RES changed an LCK entry")

    def test_an_out_of_range_slot_cannot_write_res_or_lck(self):
        s = self.s
        self.settle(8)
        self._call("party_init")
        snapshot = [(s.field(i, "RES"), s.field(i, "LCK"))
                    for i in range(support.PTY_MAX)]
        bad = s.u8("pty_bad")
        for field in ("RES", "LCK"):
            for slot in (support.PTY_MAX, 0x7F, 0xFF):
                with self.subTest(field=field, slot=slot):
                    refused, d_bad = self.put(slot, support.PF[field], 0x3C)
                    self.assertTrue(
                        refused,
                        f"slot {slot} field {field} was ACCEPTED")
                    self.assertEqual(
                        d_bad, 1,
                        f"slot {slot} field {field} was refused but not "
                        f"counted")
        self.assertEqual(
            [(s.field(i, "RES"), s.field(i, "LCK"))
             for i in range(support.PTY_MAX)], snapshot,
            "a refused write still modified RES or LCK")
        self.assertGreater(s.u8("pty_bad"), bad,
                           "the refusals were not counted")
