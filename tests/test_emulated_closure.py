"""M2-F.1 closure: the supplemental population fixtures Headquarters requires.

ASSIGNMENT 022-D §2, on the PRODUCTION ROM. Five fixture families are
required; **S05 is already established by `test_emulated_combat.py` and is
cited rather than duplicated**, as §2 directs. The four families below were
genuine gaps:

  S01  sparse and NON-CONTIGUOUS enemy slots
  S02  an entirely empty party roster
  S03  an occupied but entirely KO party roster
  S04  mixed living, KO and absent party members in one roster

**NONE OF THESE IS REACHABLE FROM AUTHORED DATA**, which is why they were
missing rather than overlooked: every authored formation fills its enemy slots
from slot 4 upward with no holes, the shipped roster occupies all four party
slots, and nobody in it is at zero HP. §2 authorises isolated resource
injection for exactly this, and forbids modifying the production resource
definitions, the compiler or the accepted ROM to manufacture coverage.

So S01 patches **the emulator's in-memory copy of the PRG image** before the
battle starts. The ROM file on disk is never written, and the accepted
artifact's SHA-256 is verified unchanged by the closure report.

EVIDENCE CLASS: instrumented execution of the ACTUAL production initializer.
Nothing here is a host-side calculation and nothing here is authentic
execution -- §3 requires the three kept apart.
"""
import unittest

import support

#: `bt_form_edef`'s offset in the PRG image: bank 6 is linked at $A000, so
#: the offset is bank * 8192 + (address - $A000). Derived from the build's own
#: symbols rather than hard-coded, so a relocation fails loudly.
BANK6, WINDOW_B = 6, 0xA000


class _Closure(unittest.TestCase):
    def setUp(self):
        self.s = support.BattleSession()
        self.s.nes.run_frames(40)
        self.res = support.battle_resources()

    # ---- isolated resource injection ----------------------------------

    def patch_roster(self, form, row):
        """INSTRUMENTED. Rewrite one formation's enemy roster in the
        emulator's PRG copy, before the battle reads it.

        `cart.prg` is `bytes`, so it is replaced wholesale rather than
        mutated -- and the ROM FILE is untouched either way.
        """
        s = self.s
        base = s.addr("bt_form_edef")
        self.assertGreaterEqual(base, WINDOW_B,
                                "bt_form_edef is not in window B; the PRG "
                                "offset derivation below would be wrong")
        off = BANK6 * 8192 + (base - WINDOW_B) + form * support.CB_ENEMY_MAX
        prg = bytearray(s.nes.cart.prg)
        for i, v in enumerate(row):
            prg[off + i] = v
        s.nes.cart.prg = bytes(prg)
        return off

    def enemy(self, i, name):
        return self.s.u8(name, support.CB_ENEMY_BASE + i)


class EmulatedClosureSparseEnemies(_Closure):
    """S01: holes BETWEEN live enemy instances, not merely after them.

    `test_an_enemy_slot_beyond_the_formation_is_empty` in
    `test_emulated_combat.py` covers TRAILING holes, which WARDEN and
    COLOSSUS produce naturally. A hole between two live instances cannot
    arise from authored data at all, because the compiler emits members from
    index 0 upward and pads the tail.
    """

    def test_a_hole_between_live_enemies_is_handled(self):
        s = self.s
        form = s.u8("bt_sel") >> 4
        # definition 0 in slots 4 and 6; holes at 5 and 7.
        self.patch_roster(form, [0, support.CB_EMPTY, 0, support.CB_EMPTY])
        s.enter_battle()
        self.assertEqual(s.u8("bt_sel") >> 4, form,
                         "the formation changed; the patch targeted the "
                         "wrong roster")

        live = [0, 2]
        holes = [1, 3]
        for i in live:
            with self.subTest(slot=support.CB_ENEMY_BASE + i, kind="live"):
                self.assertEqual(self.enemy(i, "cb_id"), 0)
                f = self.enemy(i, "cb_flags")
                self.assertTrue(f & support.CB_F_LIVE)
                self.assertTrue(f & support.CB_F_ENEMY)
                self.assertTrue(f & support.CB_F_ALIVE)
                self.assertNotEqual(
                    self.enemy(i, "cb_hp_lo") | (self.enemy(i, "cb_hp_hi") << 8),
                    0, "a live instance after a hole has no HP")
        for i in holes:
            with self.subTest(slot=support.CB_ENEMY_BASE + i, kind="hole"):
                self.assertEqual(self.enemy(i, "cb_id"), support.CB_EMPTY)
                self.assertEqual(self.enemy(i, "cb_flags"), 0)
                self.assertEqual(self.enemy(i, "cb_hp_lo"), 0)
                self.assertEqual(self.enemy(i, "cb_hp_hi"), 0)
                self.assertEqual(self.enemy(i, "cb_mark"),
                                 support.CB_NO_MARK)

    def test_a_higher_slot_after_a_hole_is_still_initialized(self):
        """The `ent_count` lesson, for the enemy half.

        A prefix bound would stop at the first hole and leave slot 6 holding
        exploration's attribute data. The initializer walks a constant four
        slots for exactly this reason.
        """
        s = self.s
        form = s.u8("bt_sel") >> 4
        self.patch_roster(form, [support.CB_EMPTY, support.CB_EMPTY,
                                 support.CB_EMPTY, 0])
        s.enter_battle()
        last = support.CB_ENEMY_MAX - 1
        self.assertEqual(self.enemy(last, "cb_id"), 0,
                         "the only live enemy is the LAST slot and it was "
                         "not initialized: a prefix bound stopped at the "
                         "first hole")
        self.assertTrue(self.enemy(last, "cb_flags") & support.CB_F_LIVE)
        for i in range(last):
            self.assertEqual(self.enemy(i, "cb_id"), support.CB_EMPTY)

    def test_an_all_empty_roster_leaves_every_enemy_slot_clear(self):
        s = self.s
        form = s.u8("bt_sel") >> 4
        self.patch_roster(form, [support.CB_EMPTY] * support.CB_ENEMY_MAX)
        s.enter_battle()
        for i in range(support.CB_ENEMY_MAX):
            with self.subTest(slot=support.CB_ENEMY_BASE + i):
                self.assertEqual(self.enemy(i, "cb_id"), support.CB_EMPTY)
                self.assertEqual(self.enemy(i, "cb_flags"), 0)
        # and the initializer still terminated: the party half is intact
        self.assertNotEqual(s.u8("cb_id", 0), support.CB_EMPTY,
                            "the party half was not established, so the "
                            "initializer did not run to completion")


class EmulatedClosureEmptyParty(_Closure):
    """S02: an entirely empty party roster."""

    def vacate_all(self):
        s = self.s
        for i in range(support.PTY_MAX):
            s.nes.cpu_write(s.addr("pty_id") + i, support.PTY_EMPTY)
            # poison the model so "written" differs from "already zero"
            for n in support.CB_ARRAYS:
                s.nes.cpu_write(s.addr(n) + i, 0x5A)

    def test_every_party_slot_becomes_an_empty_combatant(self):
        s = self.s
        self.vacate_all()
        self.assertTrue(all(s.u8("pty_id", i) == support.PTY_EMPTY
                            for i in range(support.PTY_MAX)),
                        "the party was not vacated")
        s.enter_battle()
        for i in range(support.PTY_MAX):
            with self.subTest(slot=i):
                self.assertEqual(s.u8("cb_id", i), support.CB_EMPTY)
                self.assertEqual(s.u8("cb_flags", i), 0)
                for n in ("cb_hp_lo", "cb_hp_hi", "cb_eatk", "cb_edef",
                          "cb_eagi", "cb_emag", "cb_eres", "cb_elck",
                          "cb_ai", "cb_init", "cb_tie", "cb_limit"):
                    self.assertEqual(s.u8(n, i), 0,
                                     f"{n} of slot {i} is {s.u8(n, i)}; "
                                     f"0x5A means it was never written")
                self.assertEqual(s.u8("cb_mark", i), support.CB_NO_MARK)

    def test_the_initializer_still_terminates_and_does_the_enemy_half(self):
        s = self.s
        self.vacate_all()
        s.enter_battle()
        want = support.formation_roster(s.u8("bt_sel") >> 4)
        self.assertEqual(self.enemy(0, "cb_id"), want[0],
                         "the enemy half was not established with an empty "
                         "party, so the initializer did not terminate "
                         "normally")
        self.assertEqual(s.u8("cb_round"), 0)
        self.assertEqual([s.u8("cb_order", i) for i in range(support.CB_MAX)],
                         list(range(support.CB_MAX)))


class EmulatedClosureKoParty(_Closure):
    """S03/S04: occupied but KO, and mixed living/KO/absent."""

    def test_an_entirely_ko_party_is_live_and_not_alive(self):
        s = self.s
        for i in range(support.PTY_MAX):
            s.nes.cpu_write(s.addr("pty_hp_lo") + i, 0)
            s.nes.cpu_write(s.addr("pty_hp_hi") + i, 0)
        s.enter_battle()
        seen = 0
        for i in range(support.PTY_MAX):
            if s.u8("pty_id", i) == support.PTY_EMPTY:
                continue
            seen += 1
            f = s.u8("cb_flags", i)
            with self.subTest(slot=i):
                self.assertTrue(f & support.CB_F_LIVE,
                                f"slot {i} flags {f}: an occupied KO member "
                                f"must stay LIVE -- the slot holds someone")
                self.assertFalse(f & support.CB_F_ALIVE,
                                 f"slot {i} flags {f}: a member at zero HP "
                                 f"is ALIVE")
                # IDENTITY AND STATISTICS ARE STILL ESTABLISHED
                self.assertEqual(s.u8("cb_id", i), s.u8("pty_id", i))
                self.assertEqual(s.u8("cb_eatk", i), s.u8("pty_atk", i))
        self.assertGreater(seen, 0, "no member was occupied")

    def test_a_mixed_roster_classifies_each_slot_independently(self):
        """S04. Absent, KO and living in one roster, each distinguishable."""
        s = self.s
        s.nes.cpu_write(s.addr("pty_id") + 1, support.PTY_EMPTY)   # absent
        s.nes.cpu_write(s.addr("pty_hp_lo") + 2, 0)                 # KO
        s.nes.cpu_write(s.addr("pty_hp_hi") + 2, 0)
        s.enter_battle()

        f0 = s.u8("cb_flags", 0)
        self.assertTrue(f0 & support.CB_F_LIVE)
        self.assertTrue(f0 & support.CB_F_ALIVE, "slot 0 should be living")

        self.assertEqual(s.u8("cb_id", 1), support.CB_EMPTY, "slot 1 absent")
        self.assertEqual(s.u8("cb_flags", 1), 0)

        f2 = s.u8("cb_flags", 2)
        self.assertTrue(f2 & support.CB_F_LIVE, "slot 2 is occupied")
        self.assertFalse(f2 & support.CB_F_ALIVE, "slot 2 is KO")
        self.assertEqual(s.u8("cb_id", 2), s.u8("pty_id", 2),
                         "a KO member keeps its identity")

        f3 = s.u8("cb_flags", 3)
        self.assertTrue(f3 & support.CB_F_LIVE)
        self.assertTrue(f3 & support.CB_F_ALIVE,
                        "slot 3 is above the hole and above the KO member "
                        "and should be living")

        # THE THREE STATES ARE DISTINGUISHABLE FROM THE FLAGS ALONE
        states = {0: "living", 1: "absent", 2: "ko", 3: "living"}
        for i, want in states.items():
            f = s.u8("cb_flags", i)
            got = ("absent" if not (f & support.CB_F_LIVE)
                   else "living" if (f & support.CB_F_ALIVE) else "ko")
            self.assertEqual(got, want, f"slot {i} reads as {got}")

    def test_persistent_party_state_survives_every_mixed_case(self):
        """S06, for the mixed roster specifically."""
        s = self.s
        s.nes.cpu_write(s.addr("pty_id") + 1, support.PTY_EMPTY)
        s.nes.cpu_write(s.addr("pty_hp_lo") + 2, 0)
        s.nes.cpu_write(s.addr("pty_hp_hi") + 2, 0)
        before = {a: s.nes.cpu_read(a) for a in sorted(s.party_addresses())}
        s.enter_battle()
        after = {a: s.nes.cpu_read(a) for a in sorted(s.party_addresses())}
        diff = [hex(a) for a in before if before[a] != after[a]]
        self.assertEqual(diff, [],
                         f"initialization changed persistent party state at "
                         f"{diff}")
