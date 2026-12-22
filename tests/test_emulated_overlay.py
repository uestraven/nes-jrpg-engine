"""M2-E's scene overlay, under the verification emulator.

ASSIGNMENT 021-B §5 and §6.2. Two kinds of claim live here and they are not
conflated:

  FIXTURE-AUTHENTIC   the overlay-qualification ROM, running unmodified, with
                      its battle-side writer exercising the approved aliases
                      through executed 6502 instructions. Nothing is injected.
                      Evidence about the ENGINE's memory mechanism.

  INSTRUMENTED        a test that writes emulated memory to poison the overlay
                      from outside. Marked in the class docstring, and NEVER
                      describable as unmodified gameplay.

Neither is evidence about the shipped game's content: an observation on a
fixture ROM is an observation about the engine in a state no authored map can
reach. CLAUDE.md §6c.
"""
import unittest

import support


class EmulatedOverlayBattleSideWrites(unittest.TestCase):
    """FIXTURE-AUTHENTIC. The battle side writes all 288 bytes, by CPU.

    §5: "CPU writes to all 288 overlay bytes", "CPU reads verifying the
    written contents through the battle-side interface", "Explicit coverage of
    `$04A2` and `$05C1`".
    """

    @classmethod
    def setUpClass(cls):
        support.require_overlay_build()

    def test_the_probe_runs_and_reports_no_mismatch(self):
        """The read pass is the fixture's own verification: it writes 288
        bytes and reads all 288 back. A non-zero mismatch count means the
        overlay did not hold what the CPU put there."""
        s = support.OverlaySession()
        s.enter_battle()
        s.nes.run_frames(30)
        magic, index, mism, frames = s.probe_result()
        self.assertEqual(magic, support.OVP_MAGIC,
                         "the battle-side writer never ran: no magic in the "
                         "overlay's result block")
        self.assertGreater(frames, 0, "no pass completed")
        self.assertEqual(mism, 0,
                         f"the battle-side read pass found {mism} bytes that "
                         f"did not hold what it wrote")
        self.assertLess(index, support.OVP_PATTERNS)

    def test_the_whole_range_holds_the_pattern_the_probe_reports(self):
        """INDEPENDENT OF THE PROBE'S OWN VERDICT. The probe says which
        pattern it applied; this recomputes that pattern here and compares
        every byte outside the four result bytes. A probe that wrote nothing
        and reported success cannot pass this."""
        s = support.OverlaySession()
        s.enter_battle()
        s.nes.run_frames(30)
        magic, index, mism, frames = s.probe_result()
        self.assertEqual(magic, support.OVP_MAGIC)
        want = support.overlay_expected(index)
        got = s.overlay()
        # **THE SAMPLE IS TAKEN A FRAME LATER THAN THE PROBE'S OWN PASS, SO A
        # BYTE THE ENGINE WRITES EVERY FRAME IS NOT A PROBE FAILURE.**
        # `ovp_tick` writes and reads back to back with no engine code between
        # them; this test re-derives the pattern and samples at a FRAME
        # BOUNDARY, by which time `battle_frame` has run again. That was a
        # distinction without a difference while the only engine write to the
        # overlay outside the combat model was `cb_initialize`'s one-time
        # zeroing.
        #
        # 025-C's MP refresh changed it: the outcome publication sets
        # `q_pending` and `bt_update` decrements it on each of the next four
        # frames, so the byte legitimately differs from the pattern.
        # Measured on the first run after the change: `[230] != []`, one byte
        # of 284.
        #
        # It is excluded BY SYMBOL and the other 283 stay strict -- naming the
        # offset as a literal is how this exclusion would quietly come to
        # cover the wrong byte.
        # **AND 025-F-R2 ADDED A SECOND.** F5-PRES-002 changed
        # `bt_hurt_tick`'s producer from `act_stage != 0` to
        # `== ACT_STAGE_PLAY`, so the latch-release path now runs on every
        # stage that is not playback rather than on stage 0 alone. The old
        # form reached `live_action` for a non-zero stage, found the probe's
        # own pattern in `anm_kind`, read it as "already shown for this
        # action" and returned WITHOUT writing; the new form writes 0.
        # Measured on the first run after the change: `[224] != []`, one byte
        # of 284, and 224 is `anm_kind`.
        #
        # That write is correct -- clearing the latch outside playback is
        # what makes one action produce exactly one reaction -- so the byte
        # is engine-owned on more frames than before, not wrongly written.
        # The reaction's ordering is qualified by `EmulatedActionSequencing`,
        # which watches the rendered nametable; this probe is about who may
        # write the overlay, and `anm_kind` belongs to the engine.
        # **AND 027-B ADDED A THIRD, FOR A DIFFERENT REASON.** `cb_outcome`
        # is released by the probe itself at the end of every pass: since
        # 027-B a non-zero outcome ends the scene, and the pattern writes
        # `$AA` there. The byte IS written and IS read back inside the pass
        # -- which is all §5 requires -- and then cleared, so at a frame
        # boundary it legitimately holds zero rather than the pattern. See
        # `ovp_tick`.
        engine_owned = {s.addr("q_pending") - s.addr("cbv_base"),
                        s.addr("anm_kind") - s.addr("cbv_base"),
                        s.addr("cb_outcome") - s.addr("cbv_base")}
        bad = [i for i in range(support.OVP_RESULT)
               if got[i] != want[i] and i not in engine_owned]
        self.assertEqual(bad[:12], [],
                         f"{len(bad)} of {support.OVP_RESULT} bytes do not "
                         f"hold pattern {index} (excluding the engine-owned "
                         f"{sorted(engine_owned)})")

    def test_the_first_and_last_overlay_bytes_are_covered(self):
        """§5 requires EXPLICIT coverage of the boundary bytes. They are the
        two a loop bound is most likely to miss, and a 286-byte pass would
        otherwise look identical to a 288-byte one."""
        s = support.OverlaySession()
        s.enter_battle()
        s.nes.run_frames(30)
        _, index, _, _ = s.probe_result()
        want = support.overlay_expected(index)
        self.assertEqual(s.nes.cpu_read(support.BOV_BASE), want[0],
                         "$04A2, the overlay's first byte, was not written")
        last = support.BOV_END - 1
        self.assertEqual(last, 0x05C1)
        # The final four bytes carry the result block, which the probe writes
        # AFTER its pass -- so $05C1 holds the frame count, and the proof that
        # the pass reached it is that the probe's own read pass found no
        # mismatch there before overwriting it.
        self.assertEqual(s.nes.cpu_read(last), s.probe_result()[3],
                         "$05C1 is not the result block's last byte")

    def test_all_five_patterns_are_exercised(self):
        """§6.2 prescribes $00, $FF, $AA, $55 and an address-dependent
        pattern. One per battle frame, cycling, so a long enough battle runs
        all five."""
        s = support.OverlaySession()
        s.enter_battle()
        seen = set()
        for _ in range(60):
            s.nes.run_frames(2)
            magic, index, mism, frames = s.probe_result()
            if magic == support.OVP_MAGIC and frames:
                seen.add(index)
                self.assertEqual(mism, 0,
                                 f"pattern {index} reported {mism} "
                                 f"mismatches")
            if len(seen) == support.OVP_PATTERNS:
                break
        self.assertEqual(sorted(seen), list(range(support.OVP_PATTERNS)),
                         f"only patterns {sorted(seen)} ran; all five are "
                         f"required and a constant-only set cannot "
                         f"distinguish a written byte from an unchanged one")

    def test_nothing_immediately_outside_the_range_is_overwritten(self):
        """§5: "Verification that no address immediately outside the range is
        overwritten."

        `act_pending` at $04A1 and `ent_def[0]` at $05C2 are the bytes a
        one-off loop bound would hit first. Both are legitimate mutable
        exploration fields, so this samples them across the battle -- during
        which NO exploration code runs at all -- rather than demanding they
        never change in the ROM's whole lifetime.
        """
        s = support.OverlaySession()
        lo, hi = support.BOV_BASE - 1, support.BOV_END
        self.assertEqual(lo, s.addr("act_pending"))
        self.assertEqual(hi, s.addr("ent_def"))
        s.enter_battle()
        before = (s.nes.cpu_read(lo), s.nes.cpu_read(hi))
        for _ in range(40):
            s.nes.run_frames(2)
            self.assertEqual((s.nes.cpu_read(lo), s.nes.cpu_read(hi)), before,
                             "a byte immediately outside the overlay changed "
                             "while the battle owned it")

    def test_the_probe_cannot_run_in_the_production_build(self):
        """§5: "Prove that the qualification-only writer cannot execute in the
        production build."

        Not an inference from the Makefile: the production ROM's own linker
        map must not carry the writer's symbols at all.
        """
        from pathlib import Path
        prod = Path(support.WORLD_MAP)
        if not prod.exists():
            self.skipTest("run `make world` first")
        text = prod.read_text()
        for name in ("ovp_init", "ovp_tick", "ovp_pattern"):
            self.assertNotIn(name, text,
                             f"{name} is linked into the production ROM")


class EmulatedOverlayRestoration(unittest.TestCase):
    """FIXTURE-AUTHENTIC. Exploration comes back correct after the overlay has
    been deliberately filled with something else.

    §5: "Multiple battle transitions with different poison patterns.
    Verification of restored exploration after every transition."

    THE FIXTURE IS THE POISON. Its battle-side writer leaves the overlay full
    of $00, $FF, $AA, $55 or address bytes -- whatever the last pass applied
    -- which is exactly the hostile state a real battle's working memory would
    leave. No injection is needed to produce it, so these tests are authentic
    on the fixture.
    """

    @classmethod
    def setUpClass(cls):
        support.require_overlay_build()

    def test_the_attribute_shadow_is_rebuilt_after_every_transition(self):
        """§4.5: `attr_shadow` and `attr_mirror` are RECONSTRUCTED -- all 256
        bytes -- by the returning scene load. If the overlay still held the
        probe's pattern afterwards, reconstruction did not happen."""
        s = support.OverlaySession()
        s.nes.run_frames(60)
        for round_no in range(4):
            s.enter_battle()
            s.nes.run_frames(12)
            magic, index, _, frames = s.probe_result()
            self.assertEqual(magic, support.OVP_MAGIC,
                             f"round {round_no}: the probe never ran")
            poisoned = s.overlay()
            s.leave_battle()
            after = s.overlay()
            self.assertNotEqual(after[:256], poisoned[:256],
                                f"round {round_no}: the 256 reconstructed "
                                f"bytes still hold the battle's pattern")
            # And they must agree with the mirror's contract: `copy_mirror`
            # copies the shadow, so the two halves are equal after a load.
            shadow, mirror = after[:128], after[128:256]
            self.assertEqual(shadow, mirror,
                             f"round {round_no}: attr_mirror is not a copy "
                             f"of attr_shadow after reconstruction")

    def test_the_staging_arrays_are_invalidated_not_merely_left(self):
        """§4.5: the 32 staging bytes are EXPLICITLY INVALIDATED rather than
        rewritten, and `str_staged` is what invalidates them. After a return,
        `str_staged` must be clear -- otherwise a consumer could read staging
        data the battle wrote."""
        s = support.OverlaySession()
        s.nes.run_frames(60)
        s.enter_battle()
        s.nes.run_frames(12)
        s.leave_battle()
        self.assertEqual(s.u8("str_staged"), 0,
                         "str_staged is set after a battle return, so "
                         "attr_track_owner would read the battle's data out "
                         "of attr_stage")

    def test_exploration_is_controllable_and_streams_after_every_round(self):
        """The first subsequent streaming operations, §6.3. A return that left
        the streamer unable to stream would satisfy every static check."""
        s = support.OverlaySession()
        s.nes.run_frames(60)
        for _ in range(8):
            if s.u16("cam_max_x") != 0:
                break
            s.cycle_map()
        self.assertNotEqual(s.u16("cam_max_x"), 0, "no scrolling map reached")

        for round_no in range(3):
            s.enter_battle()
            s.nes.run_frames(12)
            s.leave_battle()
            cols, rows = s.u16("str_cols"), s.u16("str_rows")
            for button in (support.BUTTON_RIGHT, support.BUTTON_DOWN):
                for _ in range(6):
                    s.nes.set_buttons(0, button)
                    s.nes.run_frames(2)
                    s.nes.set_buttons(0, 0)
                    s.nes.run_frames(22)
            self.assertGreater(
                s.u16("str_cols") + s.u16("str_rows"), cols + rows,
                f"round {round_no}: nothing streamed after the return, so "
                f"the streamer did not recover")
            self.assertEqual(s.u8("str_failed"), 0,
                             f"round {round_no}: a streamed line was refused")
            self.assertEqual(s.u16("str_overflow"), 0,
                             f"round {round_no}: the queue refused a VRAM "
                             f"update")

    def test_the_party_survives_every_transition(self):
        """§6.2: all 81 persistent party bytes. The overlay ends 95 bytes
        below `pty_id`, and an off-by-one in the write pass would not reach
        it -- which is why this checks the whole block rather than a
        boundary."""
        s = support.OverlaySession()
        s.nes.run_frames(60)
        # DERIVED FROM THE SYMBOLS, not hard-coded: the block is contiguous
        # only because `ram_world.s` declares the arrays consecutively, and a
        # literal extent would stop meaning anything after a reorder. Same
        # rule `WorldSession.party_core_block` follows -- and it ASSERTS the
        # contiguity rather than assuming it, because 022-C §8's `pty_res`
        # and `pty_lck` are deliberately NOT part of the run.
        #
        # ALL EIGHTY-ONE, AND THE EIGHTY-FIRST IS `pty_bad`. The twenty
        # arrays are 20 x PTY_MAX = 80 bytes; `pty_bad` is the single
        # saturating counter declared after them, and §6.2 asks for 81. It is
        # the strictest of the lot: it must be zero before AND after, because
        # a non-zero value would mean the battle made an invalid party
        # request.
        addrs = [s.addr(n) for n in support.PTY_ARRAYS]
        first = min(addrs)
        last = s.addr("pty_bad") + 1
        before = bytes(s.nes.cpu_read(a) for a in range(first, last))
        self.assertEqual(len(before), 81,
                         "the party block is not 81 bytes; the mirror has "
                         "drifted from ram_world.s")
        self.assertEqual(before[-1], 0, "pty_bad is already non-zero")
        for round_no in range(4):
            s.enter_battle()
            s.nes.run_frames(12)
            s.leave_battle()
            after = bytes(s.nes.cpu_read(a) for a in range(first, last))
            self.assertEqual(after, before,
                             f"round {round_no}: persistent party state "
                             f"changed across a battle")

    def test_the_environment_selection_persists(self):
        """§6.3: `bt_sel`'s lifetime crosses scene boundaries by design, and
        D5 keeps it OUTSIDE the overlay for exactly that reason. If it were
        inside, exploration would destroy it between battles."""
        s = support.OverlaySession()
        s.nes.run_frames(60)
        s.enter_battle()
        s.nes.run_frames(8)
        sel = s.u8("bt_sel")
        s.leave_battle()
        self.assertEqual(s.u8("bt_sel"), sel,
                         "bt_sel changed across the return")
        s.enter_battle()
        s.nes.run_frames(8)
        self.assertEqual(s.u8("bt_sel"), sel,
                         "bt_sel did not survive into the next battle")
        s.leave_battle()


class EmulatedOverlayOwnershipWindow(unittest.TestCase):
    """FIXTURE-AUTHENTIC. Ownership, observed over the full window.

    §6.2: "Observe the full ownership window rather than inferring safety from
    `bt_phase` alone." So this watches the overlay across the whole return --
    including the frame after `battle_restore`, which on the accepted baseline
    ran a complete frame of exploration simulation.
    """

    @classmethod
    def setUpClass(cls):
        support.require_overlay_build()

    def test_no_exploration_write_lands_in_the_overlay_during_a_battle(self):
        """The battle owns it, so the only writer may be the battle side.

        Hooked at the bus, so an indirect or indexed write is seen too.

        **AN ADDRESS WINDOW CANNOT ATTRIBUTE A WRITE AND THIS TEST TRIED TO.**
        The original form required every writing PC to lie within 512 bytes
        below `ovp_tick`, which was true when 021-B wrote it and the probe was
        the only battle-side consumer of those bytes. M2-F.1 then laid the
        235-byte combatant model over the same 288 bytes, so the bank-5
        scheduler writes `act_actor` and `anm_subject` every round -- measured,
        PCs $8257 and $825A -- and those are writes BY THE OWNING SIDE. The
        check could never have expressed that: every switchable bank is linked
        at $8000 (invariant 11), so an address alone names no bank.

        **AND IT WAS GREEN FOR THREE MILESTONES BECAUSE THE ARTIFACT WAS
        STALE.** No gate target depended on `test-fixtures`, so
        `build/jrpg-overlay-fixture.nes` had not been rebuilt since before the
        M2-F.3 branch point. Rebuilding it turned this red at once. The
        Makefile dependency is part of the same change.

        The criterion is now the MAPPED BANK, which is what ownership actually
        means, and it is stricter: a fixed-bank exploration routine inside the
        old +/-512-byte window would have passed and now cannot.
        """
        s = support.OverlaySession()
        s.nes.run_frames(60)
        s.enter_battle()

        writers = []
        raw = s.nes.cpu_write
        cpu = s.nes.cpu
        ovp_lo, ovp_hi = support.BOV_BASE, support.BOV_END - 1
        bank_a = s.addr("mmc3_banks") + 6       # R6 is window A

        def hooked(addr, value):
            if ovp_lo <= addr <= ovp_hi:
                writers.append((cpu.pc, s.nes.ram[bank_a & 0x07FF]))
            return raw(addr, value)

        s.nes.cpu_write = hooked
        try:
            s.nes.run_frames(20)
        finally:
            s.nes.cpu_write = raw
        self.assertTrue(writers,
                        "nothing wrote the overlay during a battle, so this "
                        "test proves nothing: the probe should be writing it")

        # Two sanctioned writers, and they are distinguished by WHERE THEY
        # EXECUTE FROM, not by how close their address is to a symbol:
        #   * the fixture probe, in the FIXED bank, identified by its extent;
        #   * anything in a SWITCHABLE bank while the battle bank is mapped
        #     into window A -- the battle scene and the resolver.
        # The probe's extent comes from ITS OWN FIRST AND LAST SYMBOLS, not
        # from a window around one of them. An earlier draft of this very
        # correction carried the +/-512-byte fudge into the fixed-bank arm,
        # which would have accepted `battle_init_state` at $EFB2 -- a
        # fixed-bank routine that is not the probe and sits inside the window.
        probe_lo, probe_hi = s.addr("ovp_init"), s.addr("ovp_count")
        self.assertLess(probe_lo, probe_hi,
                        "the probe's symbols are not in the expected order, "
                        "so this extent is not the probe's")
        battle_banks = {4, 5}
        strays = []
        for pc, bank in writers:
            if pc >= 0xC000:                      # fixed bank: must be the probe
                if not probe_lo <= pc <= probe_hi:
                    strays.append((pc, bank, "fixed bank, outside the probe"))
            elif 0x8000 <= pc < 0xC000:           # a window: must be the battle
                if bank not in battle_banks:
                    strays.append((pc, bank, "switchable bank, not the battle"))
            else:
                strays.append((pc, bank, "neither a window nor the fixed bank"))
        self.assertEqual(
            strays, [],
            "a write to the overlay during a battle came from somewhere that "
            "does not own it: "
            + ", ".join(f"PC ${pc:04X} (window A = bank {b}): {why}"
                        for pc, b, why in strays[:8]))

        # AND THE BATTLE SIDE MUST ACTUALLY BE SEEN WRITING IT, or the
        # criterion above is satisfied by a run in which only the probe ran.
        self.assertTrue(
            any(0x8000 <= pc < 0xC000 and b in battle_banks
                for pc, b in writers),
            "no switchable-bank write was observed, so this run cannot "
            "distinguish the battle side from the probe")

    def test_the_overlay_is_not_read_between_release_and_reconstruction(self):
        """The transfer window, §4.4 phases 7 and 8. The scene-return boundary
        is what makes this true; without it a full exploration frame runs
        here."""
        s = support.OverlaySession()
        s.nes.run_frames(60)
        s.enter_battle()
        s.nes.run_frames(12)

        restore = s.addr("battle_restore")
        load_scene = s.addr("load_scene")
        reads = []
        raw_r = s.nes.cpu_read
        cpu = s.nes.cpu
        lo, hi = support.BOV_BASE, support.BOV_END - 1
        state = {"in": False, "closed": False}

        def hooked_read(addr):
            if state["in"] and not state["closed"] and lo <= addr <= hi:
                reads.append((cpu.pc, addr))
            return raw_r(addr)

        s.nes.cpu_read = hooked_read
        try:
            s.chord(s.BATTLE_EXIT)
            for _ in range(400_000):
                pc = s.nes.cpu.pc
                if pc == restore:
                    state["in"] = True
                elif state["in"] and pc == load_scene:
                    state["closed"] = True
                    break
                s.nes.step_instruction()
        finally:
            s.nes.cpu_read = raw_r
        self.assertTrue(state["closed"],
                        "load_scene was never reached, so a zero count here "
                        "would be vacuous")
        self.assertEqual(reads, [],
                         f"the overlay was read in the transfer window: "
                         f"{reads[:6]}")


if __name__ == "__main__":
    unittest.main()


class EmulatedOverlayPoisonInstrumented(unittest.TestCase):
    """**INSTRUMENTED EXECUTION. NOT UNMODIFIED GAMEPLAY.**

    ASSIGNMENT 021-B §6.2, items B1, B5, B6 and B8. Every test in this class
    WRITES EMULATED MEMORY from outside the ROM, and no result here may be
    described as unmodified production gameplay. CLAUDE.md §5 requires the two
    kinds of evidence be kept apart, and the class name and this docstring are
    how that is done for the Python emulator -- the Mesen harness keeps them
    in separate directories.

    WHY IT RUNS ON THE PRODUCTION ROM AND THE FIXTURE DOES NOT REPLACE IT.
    The fixture poisons the overlay authentically, but only the fixture has a
    battle-side writer. The production build has none -- so without injection
    its overlay simply keeps exploration's values through a battle, and a
    restoration test on it would pass whether or not reconstruction happened.
    Injection is what makes the production ROM's reconstruction observable.
    """

    #: §6.2's prescribed patterns. The fifth is address-dependent.
    PATTERNS = (0x00, 0xFF, 0xAA, 0x55, None)

    @staticmethod
    def label(p):
        return "address-dependent" if p is None else f"${p:02X}"

    def poison(self, s, pattern):
        """Fill the overlay from outside the ROM. -> the bytes written."""
        out = bytearray()
        for i in range(support.BOV_SIZE):
            v = ((support.BOV_BASE + i) & 0xFF) if pattern is None else pattern
            s.nes.cpu_write(support.BOV_BASE + i, v)
            out.append(v)
        return bytes(out)

    def test_every_pattern_is_fully_reconstructed_after_the_return(self):
        """B1 and B8: repeated transitions, a different pattern each round,
        and the restored scene verified after every one."""
        s = support.BattleSession()
        s.nes.run_frames(60)
        for pattern in self.PATTERNS:
            with self.subTest(pattern=self.label(pattern)):
                s.enter_battle()
                s.nes.run_frames(6)
                written = self.poison(s, pattern)
                self.assertEqual(s.overlay_bytes(), written,
                                 "the injection did not take")
                s.leave_battle()
                after = s.overlay_bytes()
                # The 256 RECONSTRUCTED bytes must no longer hold the poison.
                self.assertNotEqual(
                    after[:256], written[:256],
                    f"{self.label(pattern)}: attr_shadow and attr_mirror "
                    f"still hold the injected pattern, so reconstruction "
                    f"did not happen")
                self.assertEqual(
                    after[:128], after[128:256],
                    f"{self.label(pattern)}: attr_mirror is not a copy of "
                    f"attr_shadow after reconstruction")
                # The 32 STAGING bytes are invalidated, not rewritten -- §4.5
                # is explicit that claiming all 288 are rewritten would be
                # false. What must hold is that nothing may READ them.
                self.assertEqual(
                    s.u8("str_staged"), 0,
                    f"{self.label(pattern)}: str_staged is set, so the "
                    f"staging arrays are readable while still poisoned")

    def test_the_party_and_the_boundary_bytes_are_untouched(self):
        """B3 and B4. The sentinels are `act_pending` at $04A1 and
        `ent_def[0]` at $05C2 -- the bytes an off-by-one would reach first.

        THEY ARE LEGITIMATE MUTABLE FIELDS, so this brackets the battle: the
        comparison is taken while the battle owns the overlay, during which no
        exploration code runs at all. §6.2 requires exactly that rather than
        an indiscriminate "never changes".
        """
        s = support.BattleSession()
        s.nes.run_frames(60)
        lo, hi = support.BOV_BASE - 1, support.BOV_END
        self.assertEqual(lo, s.addr("act_pending"))
        self.assertEqual(hi, s.addr("ent_def"))

        addrs = [s.addr(n) for n in support.PTY_ARRAYS]
        first, last = min(addrs), s.addr("pty_bad") + 1
        party = bytes(s.nes.cpu_read(a) for a in range(first, last))
        self.assertEqual(len(party), 81)

        s.enter_battle()
        s.nes.run_frames(6)
        before = (s.nes.cpu_read(lo), s.nes.cpu_read(hi))
        for pattern in self.PATTERNS:
            self.poison(s, pattern)
            self.assertEqual(
                (s.nes.cpu_read(lo), s.nes.cpu_read(hi)), before,
                f"{self.label(pattern)}: a 288-byte fill reached outside the "
                f"overlay")
        s.leave_battle()
        self.assertEqual(
            bytes(s.nes.cpu_read(a) for a in range(first, last)), party,
            "persistent party state changed across a poisoned battle")

    def test_no_nvram_or_write_protection_activity(self):
        """B5. `$6000-$7FFF` is the battery-backed save and `$A001` is its
        protection register. A battle must touch neither: invariant 8 says a
        player's save survives power-on, and only the save paths may lift the
        protection."""
        s = support.BattleSession()
        s.nes.run_frames(60)
        s.enter_battle()

        hits = []
        raw = s.nes.cpu_write
        cpu = s.nes.cpu

        def hooked(addr, value):
            if 0x6000 <= addr <= 0x7FFF or addr == 0xA001:
                hits.append((cpu.pc, addr, value))
            return raw(addr, value)

        s.nes.cpu_write = hooked
        try:
            s.nes.run_frames(10)
            self.poison(s, 0xAA)
            s.leave_battle()
        finally:
            s.nes.cpu_write = raw
        self.assertEqual(hits, [],
                         f"NVRAM or its protection register was written: "
                         f"{hits[:4]}")

    def test_shared_infrastructure_is_still_valid_after_the_return(self):
        """B6. The queue, OAM, the pads, the mapper shadow, the far-call ABI,
        the text renderer and the APU driver all live OUTSIDE the overlay, and
        a 288-byte fill that strayed would show up here."""
        s = support.BattleSession()
        s.nes.run_frames(60)
        s.enter_battle()
        s.nes.run_frames(6)
        self.poison(s, 0xFF)
        s.leave_battle()

        self.assertEqual(s.u8("wtext_bad"), 0, "a text request was invalid")
        self.assertEqual(s.u8("wtext_refused"), 0, "a text update was refused")
        self.assertEqual(s.u8("fade_refused"), 0, "a fade write was refused")
        self.assertEqual(s.u16("str_overflow"), 0, "the queue refused a VRAM "
                                                   "update")
        self.assertEqual(s.u8("pty_bad"), 0, "an invalid party request")
        self.assertEqual(s.u8("far_bank"), 4,
                         "the far-call ABI's bank byte is not the battle "
                         "bank's")
        self.assertNotEqual(s.u8("ppu_mask"), 0,
                            "exploration came back with rendering off")
        # R1 holds the font and must never be switched; R0 is the water
        # animation's and may legitimately be 0, 8, 10 or 12.
        self.assertIn(s.u8_at(s.addr("mmc3_banks") + 0), (0, 8, 10, 12))


class EmulatedOverlayArrivalRecord(unittest.TestCase):
    """FIXTURE-AUTHENTIC. The return comes back through the arrival mechanism.

    §4.5: "Retain the current map, region, coordinates and facing through the
    established arrival mechanism."

    THE OVERLAY MUST NOT REACH `entry_*`. `battle_restore` writes the live
    player position into the EXISTING arrival record and lets `load_scene`
    replay it -- which is why the return costs zero RAM, and why the 021-A
    assessment recorded that an overlay clobbering `entry_*` or `trans_sup_*`
    "breaks the return itself". `entry_valid` is at $0622, 96 bytes above the
    overlay's end, so only a write that escaped the range could reach it.
    """

    @classmethod
    def setUpClass(cls):
        support.require_overlay_build()

    def test_the_player_returns_to_the_tile_and_facing_it_left(self):
        s = support.OverlaySession()
        s.nes.run_frames(60)
        for _ in range(8):
            if s.u16("cam_max_x") != 0:
                break
            s.cycle_map()

        # Move off the authored spawn first, so a return that silently used
        # the map's own spawn instead of the arrival record would be visible.
        for _ in range(3):
            s.nes.set_buttons(0, support.BUTTON_RIGHT)
            s.nes.run_frames(2)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(22)

        before = (s.u8("demo_map"), s.u8("demo_region"), s.u8("player_mt_x"),
                  s.u8("player_mt_y"), s.u8("player_dir"))
        self.assertNotEqual((before[2], before[3]),
                            (s.u8("map_init_mt_x"), s.u8("map_init_mt_y")),
                            "the player is still on the authored spawn, so a "
                            "return that ignored the arrival record would "
                            "look correct")

        for round_no in range(3):
            s.enter_battle()
            s.nes.run_frames(12)
            s.leave_battle()
            after = (s.u8("demo_map"), s.u8("demo_region"),
                     s.u8("player_mt_x"), s.u8("player_mt_y"),
                     s.u8("player_dir"))
            self.assertEqual(
                after, before,
                f"round {round_no}: the return did not restore "
                f"(map, region, x, y, dir)")

    def test_the_transition_suppression_is_armed_at_the_arrival_tile(self):
        """`player_init` arms `trans_sup_*` at the arrival tile, so the
        player does not immediately re-trigger whatever they are standing
        on. If the overlay reached `trans_sup_*` this would be wrong."""
        s = support.OverlaySession()
        s.nes.run_frames(60)
        s.enter_battle()
        s.nes.run_frames(12)
        s.leave_battle()
        self.assertNotEqual(s.u8("trans_sup_valid"), 0,
                            "transition suppression is not armed after a "
                            "return")
        self.assertEqual(s.u8("trans_sup_x"), s.u8("player_mt_x"))
        self.assertEqual(s.u8("trans_sup_y"), s.u8("player_mt_y"))
        self.assertEqual(s.u8("trans_pending"), 0,
                         "a transition is pending straight after a return")
