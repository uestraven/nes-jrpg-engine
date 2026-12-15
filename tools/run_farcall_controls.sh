#!/bin/sh
# The three M2-A negative controls, with both halves of each reported.
#
# ASSIGNMENT 017 §8 requires DISCRIMINATING controls for a missing bank
# restoration, an incorrect target bank and a corrupted return context.
# Discriminating means each must fail what it is about AND leave what it is
# not about passing -- a control that broke everything would prove only that
# the suite notices a broken build.
#
# EACH CONTROL ALSO REBUILDS THE PRODUCTION ROM, and its hash is EXPECTED TO
# CHANGE. The trampoline is production code -- it is the deliverable -- so
# patching it changes the production image. What is unaffected is the
# production ROM's BEHAVIOUR, because it contains no caller and makes no far
# call; that is checked by the production regression suite, not by comparing
# hashes. A first version of this script asserted the hashes were unchanged
# and was simply wrong about what the convention is.
#
#   tools/run_farcall_controls.sh [revision]
#
# M2-B ADDED THREE MORE, for the text renderer, 018-A a fourth, M2-C
# THREE for party state, M2-D THREE for the battle scene, the M2-D review one
# for the black return and the Executive playtest one for the missing command
# cursor, 020-C one for the formation triple cursor and 020-D one for the
# flat filler and 020-E two for the selection interface --
# NINETEEN in all, driven the same way.
set -u
REV="${1:-HEAD}"
# An optional NAME FILTER, so one control can be re-run without rebuilding
# the other nine. Added after `party-fixture` was missing from
# isolated_build.sh's target allowlist: three controls failed to BUILD, and
# re-running all ten to re-check three is twelve minutes for nothing.
ONLY="${2:-}"
REPO=$(git rev-parse --show-toplevel)
OUT=/tmp/farcall-controls
rm -rf "$OUT"; mkdir -p "$OUT"

run() {
    name="$1"; patch="$2"; must_fail="$3"; must_pass="$4"
    if [ -n "$ONLY" ] && [ "$ONLY" != "$name" ]; then return 0; fi
    target="${5:-probe-fixture}"; pat="${6:-test_emulated_banked.py}"
    wt="/tmp/farcall-control-$name"
    rm -rf "$wt"; git worktree remove --force "$wt" 2>/dev/null
    echo "=============================================================="
    echo "CONTROL: $name  ($patch)"
    echo "=============================================================="
    if ! "$REPO/tools/isolated_build.sh" "$REV" "$wt" \
            "$REPO/tools/$patch" "$target" > "$OUT/$name.build" 2>&1; then
        echo "  BUILD FAILED"; tail -15 "$OUT/$name.build"; return 1
    fi
    echo "  built: $(grep '^sha256' "$OUT/$name.build" | head -1)"
    # test_emulated_world reads build/generated/world_defs.inc at import time
    # and a fixture-only build never produces it.
    ( cd "$wt" && make world-assets ) >> "$OUT/$name.build" 2>&1 || {
        echo "  GENERATING PRODUCTION ASSETS FAILED"; return 1; }

    # **A KEY THAT SELECTS ZERO TESTS IS A HARD ERROR, NOT A RESULT.**
    # `unittest -k` with a name nothing matches prints "Ran 0 tests" and
    # exits NON-ZERO under discovery -- which this driver read as "FAILED as
    # required". So a must-fail key naming a test that had been RENAMED
    # reported the control as discriminating while nothing ran at all.
    # Measured on 020-E's final qualification:
    # `test_the_cursor_survives_targeting_and_submenu_transitions` had become
    # `test_the_menu_cursor_disappears_and_returns_across_every_phase`, and
    # `btstalecur` passed on zero tests. The ninth vacuous shape found here.
    selects() {
        grep -qE '^Ran [1-9]' "$1"
    }
    for k in $must_fail; do
        ( cd "$wt" && python3 -I -m unittest discover -s tests -t tests \
            -p "$pat" -k "$k" -v ) \
            > "$OUT/$name.$k.log" 2>&1
        rc=$?
        if ! selects "$OUT/$name.$k.log"; then
            echo "  MUST FAIL  $k ... *** SELECTED NO TESTS -- STALE KEY ***"
            grep -E '^Ran ' "$OUT/$name.$k.log" | sed 's/^/      /'
        elif [ "$rc" -ne 0 ]; then
            echo "  MUST FAIL  $k ... FAILED as required"
            grep -E '^(FAILED|Ran )' "$OUT/$name.$k.log" | sed 's/^/      /'
        else
            echo "  MUST FAIL  $k ... *** PASSED -- NOT DISCRIMINATING ***"
            grep -E '^Ran ' "$OUT/$name.$k.log" | sed 's/^/      /'
        fi
    done
    for k in $must_pass; do
        ( cd "$wt" && python3 -I -m unittest discover -s tests -t tests \
            -p "$pat" -k "$k" -v ) \
            > "$OUT/$name.$k.log" 2>&1
        rc=$?
        if ! selects "$OUT/$name.$k.log"; then
            echo "  MUST PASS  $k ... *** SELECTED NO TESTS -- STALE KEY ***"
            grep -E '^Ran ' "$OUT/$name.$k.log" | sed 's/^/      /'
        elif [ "$rc" -eq 0 ]; then
            echo "  MUST PASS  $k ... passed as required"
            grep -E '^Ran ' "$OUT/$name.$k.log" | sed 's/^/      /'
        else
            echo "  MUST PASS  $k ... *** FAILED -- too broad ***"
            grep -E '^(FAILED|Ran )' "$OUT/$name.$k.log" | sed 's/^/      /'
        fi
    done
    # The production ROM's hash, recorded for the report. It differs from the
    # shipped one BY DESIGN: the patch is in production code that the
    # production ROM never calls.
    ( cd "$wt" && make world > /dev/null 2>&1 \
        && sha256sum build/jrpg-engine-demo.nes ) \
        | sed 's/^/      prod (expected to differ) /'
    echo "  worktree kept at $wt"
    echo
}

run norestore break_farcall_no_restore.py \
    "test_the_outgoing_bank_is_restored" \
    "test_the_returned_value_survives_the_restore"

# The wrong-bank control lands on the DECOY in bank 3, which returns a value
# the oracle rejects and otherwise behaves correctly -- so the data test fails
# and the restore test still passes. Before the decoy existed, bank 3 was $FF
# filler, the ROM executed an undocumented opcode and the control failed
# everything by crashing. See bank_probe.s's BANK03 section.
run wrongbank break_farcall_wrong_bank.py \
    "test_the_banked_routine_reads_its_own_banks_data" \
    "test_the_outgoing_bank_is_restored"

run retcontext break_farcall_return_context.py \
    "test_the_returned_value_survives_the_restore" \
    "test_the_outgoing_bank_is_restored"

# ---- M2-B: the text renderer's three controls ----
run textbase break_wtext_base.py \
    "EmulatedProductionText" \
    "EmulatedProductionTextLimits" \
    text-fixture test_emulated_text.py

run textrefusal break_wtext_no_refusal.py \
    "EmulatedProductionTextQueuePressure" \
    "EmulatedProductionTextLimits" \
    text-fixture test_emulated_text.py

run textrange break_wtext_range.py \
    "test_a_row_past_the_tile_region_is_refused" \
    "test_a_legal_request_at_the_very_edge_is_accepted" \
    text-fixture test_emulated_text.py

# ---- 018-A: the column bound, which is a SEPARATE decision ----
# The two must-pass keys are the discriminating half and they are chosen to
# separate this control from `textrange`. 018-A put the column bound in
# `wtext_cursor`; the row and wrap bounds stay in `wtext_check`. So removing
# the column bound must leave the ROW cases passing -- which is also the
# reason the defect survived M2-B's 951-test gate.
run textcolumn break_wtext_column.py \
    "test_column_32_on_row_29_is_refused" \
    "test_an_invalid_row_is_still_refused test_one_character_at_column_31_row_29_is_accepted" \
    text-fixture test_emulated_text.py

# ---- 019: M2-C party state. Three controls, three separate decisions ----
# The must-pass keys are chosen so that each control can be told apart from
# the others: the index bound, the id VALUE check and the persistence rule
# are three decisions in two files, and a control that broke all three would
# prove only that the suite notices a broken build.
run partybounds break_party_bounds.py \
    "EmulatedPartyBounds" \
    "test_every_valid_slot_and_field_is_accepted test_an_invalid_field_id_is_refused" \
    party-fixture test_emulated_party.py

run partypersist break_party_persistence.py \
    "EmulatedPartyPersistence" \
    "EmulatedPartyBounds EmulatedPartyInitialization" \
    party-fixture test_emulated_party.py

run partyid break_party_id_validation.py \
    "test_a_character_id_the_rom_does_not_define_is_refused" \
    "test_a_defined_character_id_and_pty_empty_are_accepted test_a_value_that_does_not_fit_an_eight_bit_field_is_refused" \
    party-fixture test_emulated_party.py

# ---- 020: M2-D battle scene. Three controls, three separate decisions ----
# §11 asks for controls demonstrating that the tests detect broken scene
# restoration, stale OAM publication and invalid interface boundaries. Each
# must-pass key is chosen so no control can stand in for another: the
# restoration lives in battle_entry's battle_restore, the flush in its
# battle_compose, and the cursor bound in battle.s.
#
# THE TARGET IS `world`, NOT A FIXTURE. §4 puts the battle scene in a
# switchable bank of the SHIPPED ROM, so there is no battle fixture -- the
# control patches production code and the production ROM is what gets built.
run btrestore break_battle_restore.py \
    "EmulatedBattleReturnLifecycle" \
    "EmulatedBattleEntryExit EmulatedBattleComposition" \
    world test_emulated_battle.py

run btoam break_battle_oam_flush.py \
    "test_no_stale_sprite_survives_either_transition" \
    "test_the_gesture_enters_the_battle_scene EmulatedBattleCharacterRendering" \
    world test_emulated_battle.py

run btbounds break_battle_bounds.py \
    "test_the_target_cursor_stays_inside_the_formation" \
    "test_the_command_cursor_moves_and_wraps test_a_dispatch_changes_no_party_state" \
    world test_emulated_battle.py

# ---- the M2-D review's BLACK-RETURN defect ----
# THE MUST-PASS HALF IS THE LESSON. With the defect restored, every LOGICAL
# return assertion still passes while the screen is black -- which is exactly
# how it reached an Executive review. A control that broke those too would
# have hidden that.
run btpalette break_battle_return_palette.py \
    "test_the_returned_palette_is_restored_byte_for_byte test_the_scene_load_runs_at_full_brightness_on_the_direct_path" \
    "test_every_preserved_field_is_identical_after_one_battle test_repeated_transitions_are_stable" \
    world test_emulated_battle.py

# ---- the Executive playtest's MISSING COMMAND CURSOR ----
# THE MUST-PASS HALF IS AGAIN THE LESSON. `BT_F_CURSOR` was set on every move
# and read by nothing, so `bt_cmd` was always right and every navigation
# assertion passed -- including `test_the_command_cursor_moves_and_wraps`,
# which is named in the must-pass list deliberately. Only a NAMETABLE read
# sees a missing cursor.
run btcursor break_battle_cursor.py \
    "EmulatedBattleCommandCursor" \
    "test_the_command_cursor_moves_and_wraps EmulatedBattleInterface EmulatedBattleComposition" \
    world test_emulated_battle.py

# ---- 020-C: the 8-bit triple cursor the 80x80 enemy exposed ----
# THE MUST-PASS HALF IS THE LESSON AGAIN. `composites_its_authored_tiles` is
# the check that existed before 020-C: it asserts every enemy cell is
# non-backdrop, and the stray writes are non-zero, so it passes with 17 of
# 100 cells wrong. And the three formations under 86 triples are completely
# unaffected, which is why no earlier milestone could have found it.
run btformcursor break_battle_formation_cursor.py \
    "test_no_formation_writes_a_tile_outside_its_enemies test_every_repeated_composite_uses_one_tile_index" \
    "test_every_formation_composites_its_authored_tiles test_the_four_enemy_formation_is_supported" \
    world test_emulated_battle.py

# ---- 020-D: the flat filler the Executive rejected ----
# THE MUST-PASS HALF IS THE LESSON, AND IT IS THE SHARPEST ONE YET: every
# tile INDEX is still correct and in the right place, so the nametable
# oracles pass completely. Only rendered pixels see it, which is why 020-D
# section 5 requires them.
run btfiller break_battle_flat_filler.py \
    "test_the_terrain_survives_under_every_transparent_pixel" \
    "test_no_formation_writes_a_tile_outside_its_enemies test_every_formation_composites_its_authored_tiles" \
    world test_emulated_battle.py

# ---- 020-E and 020-E.1: the two selection-interface controls ----
# BOTH MUST-PASS HALVES SAY THE SAME THING: these are DRAWING defects and no
# variable reveals them. `bt_actor`, `bt_cmd`, `bt_sub` and `bt_phase` stay
# correct in each, which is why 020-E §10 required rendered evidence.
run btnamehl break_battle_name_highlight.py \
    "test_exactly_one_name_is_highlighted_and_it_is_the_actor test_the_highlight_survives_every_selection_phase" \
    "test_every_member_stands_at_its_authored_position_while_choosing EmulatedBattleInterface" \
    world test_emulated_battle.py

# THE MUST-FAIL KEYS MUST OBSERVE THE MENU CURSOR. `EmulatedBattleTargetMode`
# was in this list and legitimately passed: it tests the single/all toggle and
# the BATTLEFIELD pointer count, neither of which a stale MENU cursor touches.
# A must-fail key that the defect cannot reach is a reporting error, not a
# finding.
run btstalecur break_battle_stale_cursor.py \
    "test_the_menu_cursor_disappears_and_returns_across_every_phase test_no_cursor_of_any_kind_survives_into_the_animation" \
    "EmulatedBattleInterface EmulatedBattleTargetMode test_every_member_stands_at_its_authored_position_while_choosing" \
    world test_emulated_battle.py

echo "logs in $OUT"
