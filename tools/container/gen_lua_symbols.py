#!/usr/bin/env python3
"""Write a Lua prelude defining RAM symbol addresses for the Mesen script.

The verification script hard-codes no addresses. This prelude is concatenated in
front of it by tools/container/mesen.sh, so the addresses always come from the
build's own map and debug files and cannot drift from the ROM.

A prelude rather than a separate file because Mesen 2 sandboxes Lua: there is no
`io` library and `dofile` cannot read from disk.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import maplib  # noqa: E402

NEEDED = (
    # frame scheduler and PPU shadows
    "frame_count", "nmi_count", "nmi_ready", "missed_count",
    "idle_lo", "idle_hi", "spare_lo", "idle_min", "band_on",
    "ppu_ctrl", "ppu_mask", "scroll_x", "scroll_y", "ppubuf_len", "ppu_queue",
    # mapper shadows
    "mmc3_select", "mmc3_mirror", "mmc3_ram_prot", "mmc3_banks",
    # input
    "pad1", "pad1_new", "pad2", "hold_timer",
    # application state
    "app_state", "menu_index", "sub_page",
    # shared diagnostic results
    "test_state", "test_index",
    "pass_count", "fail_count", "err_count", "iter_count",
    "prg_fail_count", "prg_fail_list", "prg_obs",
    "chr_fail_count", "chr_fail_list", "chr_cursor",
    "mirror_res", "mirror_sel",
    # save diagnostic
    "sm_a_class", "sm_b_class", "sm_wp", "sm_scan", "sm_action",
    "sm_seq_a", "sm_seq_b", "sm_fail_lo", "sm_fail_hi",
    "save_seq", "save_work", "save_slot_a", "save_slot_b", "save_scratch",
    # audio diagnostic
    "audio_channel", "audio_playing", "audio_step", "enabled_mask",
    # graphics and stress
    "sprite_count", "anim_phase", "stress_bank", "stress_chr", "oam_buffer",
    # code addresses used for execution breakpoints
    "nmi_handler", "reset_handler", "irq_handler", "queue_flush",
)


# The production world engine's symbol set. A separate list because the two
# ROMs have different RAM allocations and almost nothing in common beyond the
# shared hardware services -- see docs/architecture/PRODUCTION_MEMORY_MAP.md.
WORLD_NEEDED = (
    # shared frame scheduler and PPU shadows
    "frame_count", "nmi_count", "missed_count", "idle_lo", "idle_hi",
    "spare_lo", "spare_hi", "band_on",
    "ppu_ctrl", "ppu_mask", "scroll_x", "scroll_y", "ppubuf_len", "oam_dirty",
    # mapper shadows
    "mmc3_select", "mmc3_mirror", "mmc3_ram_prot", "mmc3_banks",
    # input
    "pad1", "pad1_new", "pad2",
    # active map state
    "map_id", "map_width", "map_height", "map_palette", "map_rows_ptr",
    "view_mt_x", "view_mt_y",
    # renderer state
    "row_ptr", "mt_index", "rend_row", "rend_col", "vram_hi", "vram_lo",
    "row_buf_top", "row_buf_bot", "attr_buf",
    # demonstration application state
    "demo_map", "demo_region", "demo_redraw", "demo_errors",
    # player entity and metasprite state (M1-B)
    "player_mt_x", "player_mt_y", "player_off_x", "player_off_y",
    # M1-D.1 map transitions. A Mesen script raises on a symbol that is not
    # in this prelude, so a new variable a qualification needs must be added
    # here deliberately -- CLAUDE.md §6b.
    "ms_prev", "ent_drawn",
    "trans_pending", "trans_was_walk", "trans_sup_valid",
    # M1-D.2 production NPCs. A Mesen script raises on a symbol that
    # is not in the prelude, so these must be exported for the NPC
    # qualification to read them at all.
    "npc_refused", "npc_tier2", "map_npc_count",
    # M1-D.3 entity collision. Six 16-bit saturating counters, read low byte
    # first. The production ROM has no text renderer, so these are the only
    # way a qualification can see how often the occupancy query ran and why
    # it refused -- and a Mesen script raises on a symbol absent here.
    "occ_queries", "occ_src_refuse", "occ_dst_refuse",
    "occ_mover_seen", "occ_player_blk", "occ_npc_blk",
    # M1-D.4 interaction dispatch. The four result bytes ARE the interface a
    # future gameplay system reads, and the production ROM has no text
    # renderer -- so a Mesen script can only see a dispatch through these.
    # act_flash is the demonstration feedback countdown.
    "act_result", "act_def", "act_id", "act_map", "act_flash",
    # M1-D.4-A: the one buffered-request byte.
    "act_pending",
    # M1-E animated water. These are ROUTINES, not variables, and they are
    # exported so a qualification can tell an ANIMATED build from a STATIC
    # one. The water harness used `H.has("water_tick")` for exactly that and
    # silently took the static path on an animated ROM, asserting the symbol's
    # own absence and passing -- so the discriminator is now the authored
    # WATER_PLAN and these are belt and braces.
    "water_tick", "water_init",
    # ent_state and map_npc_count are what distinguish an authored
    # population from a synthetic one, and bound a valid authored identity.
    # Both are already exported below with the entity table.
    # ent_dir, ent_step, ent_mt_* and ent_flags -- what the contract derives a
    # reservation from -- are already exported below with the rest of the
    # entity table, so collision needs no entity symbols of its own.
    "trans_sup_x", "trans_sup_y", "entry_valid", "entry_mt_x", "entry_mt_y",
    "entry_dir", "player_arrived", "fade_level", "fade_refused",
    "map_trans_count",
    "player_dir", "player_step", "player_move_dir",
    "player_pose", "player_walk", "player_buffer", "player_blocked",
    "ms_count",
    # camera and streaming (M1-C)
    "cam_x", "cam_y", "cam_shown_x", "cam_shown_y", "cam_max_x", "cam_max_y",
    "cam_tcol", "cam_trow",
    "str_col", "str_row", "str_attr_phase",
    "str_overflow", "str_cols", "str_rows", "str_attrs", "str_skipped",
    "str_qpeak",
    "attr_shadow", "attr_stage",
    "map_init_mt_x", "map_init_mt_y",
    # M2-E's scene overlay (decision D1/D4). THESE ARE `=` ALIASES, not
    # `.res` declarations: they name the same 288 bytes at $04A2-$05C1 that
    # attr_shadow, attr_mirror, attr_stage and attr_stage_part reserve. A
    # Mesen script needs them to read the overlay from the battle side, and
    # until `maplib.parse_dbg_symbols` learned to recognise an address-valued
    # equate they could not appear here at all -- an alias exports with ld65
    # map type `REA` and is `type=equ` in the debug file, and neither pattern
    # matched. `attr_mirror` is listed with them because the reconstruction
    # contract is about both halves of the 256 reconstructed bytes.
    "bov_base", "bov_last", "attr_mirror", "attr_stage_part",
    # `str_staged` is the GATE that authorises reading the staging arrays and
    # `str_failed` says a streamed line was refused -- the two the overlay's
    # reconstruction contract turns on. Both are zero page, so neither is
    # overlaid, and that asymmetry is the whole point: they survive a battle
    # while the BSS arrays they govern do not.
    "str_staged", "str_failed",
    # compiled resources, for reading metatile tables out of PRG directly
    "world_map_table", "world_palettes", "world_tileset_header",
    "mt_tile_tl", "mt_tile_tr", "mt_tile_bl", "mt_tile_br", "mt_flags",
    # code addresses, for execution breakpoints
    "nmi_handler", "reset_handler", "irq_handler", "queue_flush",
    "world_main", "world_render_view", "world_load_map", "world_set_view",
    "player_update", "player_try_step", "player_screen_pos",
    "ms_draw_16x16", "ms_draw_16x16_at",
    # the entity table and its benchmark (M1-D.0). Every one of these is a
    # name a Mesen script must be able to read: the production ROM has no text
    # renderer, so a figure that is not a named variable cannot be observed
    # during authentic qualification at all.
    "ent_count", "ent_visible", "ent_drawn", "ent_refused", "ent_state",
    "ent_def", "ent_mt_x", "ent_mt_y", "ent_off_x", "ent_off_y",
    "ent_dir", "ent_step", "ent_pose", "ent_walk", "ent_flags", "ent_timer",
    # ent_beh is the 008-C.2 behaviour cache. M1-D.2 reads it from Mesen
    # to prove each production NPC carries its AUTHORED classification,
    # which is the one thing a missed cache write would not show in the
    # rendered output.
    "ent_beh",
    "ent_init", "ent_set_state", "ent_update_all", "ent_draw_all",
    "ent_screen_pos", "ent_def_table", "ent_def_crowd",
    "ent_bench_counts", "ent_bench_layout",
    "camera_update", "camera_commit", "stream_update", "stream_prepare_scene",
    # compiled sprite resource
    "player_sprite_palette", "player_frame_tile",
)

#: M2-B: the text-rendering demonstration build. The world profile plus the
#: renderer's own state and the probe's counters.
#:
#: A SEPARATE PROFILE, not an addition to "world": the probe symbols do not
#: exist in the production ROM, and `gen_lua_symbols.py` fails on a symbol it
#: cannot find -- which is the behaviour that catches a stale profile rather
#: than letting a script silently reference nothing.
TEXT_NEEDED = WORLD_NEEDED + (
    # the production renderer's state
    "wtext_buf", "wtext_refused", "wtext_bad",
    "wtext_cursor", "wtext_write", "wtext_clear",
    "wtext_dec8", "wtext_dec16",
    # the demonstration probe's
    "wtp_writes", "wtp_refused", "wtp_phase", "wtp_tick", "wtp_init",
)

#: M2-C party state: the engine's party arrays and interface, plus the
#: qualification probe's counters. A SEPARATE PROFILE for the same reason
#: TEXT_NEEDED is one -- the probe symbols do not exist in the production ROM
#: and gen_lua_symbols fails on a symbol it cannot find, which is what
#: catches a stale profile instead of letting a script reference nothing.
PARTY_NEEDED = WORLD_NEEDED + (
    # the engine's persistent state
    "pty_id", "pty_level", "pty_status", "pty_bad",
    "pty_atk", "pty_def", "pty_agi", "pty_mag",
    "pty_eq_wep", "pty_eq_arm", "pty_eq_acc",
    "pty_xp_lo", "pty_xp_hi",
    "pty_hp_lo", "pty_hp_hi", "pty_hpmax_lo", "pty_hpmax_hi",
    "pty_mp_lo", "pty_mp_hi", "pty_mpmax_lo", "pty_mpmax_hi",
    # its interface
    "party_init", "party_clear", "party_count", "party_add", "party_remove",
    "party_get", "party_put",
    # the qualification probe's
    "ptp_ok", "ptp_fail", "ptp_passes", "ptp_setup_done", "ptp_canary",
    "ptp_init", "ptp_tick",
)

#: M2-D battle scene. ADDED TO THE "world" PROFILE RATHER THAN ITS OWN,
#: because unlike the probes the battle scene IS production code: §4 puts it
#: in a switchable bank of the shipped ROM, so every symbol here exists in
#: the production build and any world script may name one.
BATTLE_SYMBOLS = (
    "bt_phase", "bt_actor", "bt_cmd", "bt_sub", "bt_target", "bt_flags",
    "bt_timer", "bt_msg", "bt_sel", "bt_adv", "bt_pose", "bt_mark",
    "bt_ehit",
    "battle_enter", "battle_frame", "battle_compose", "battle_restore",
    "ms_draw_16x24_at", "ms_draw_8x8",
    # THE TWO COMPILED TABLES THE POSE RENDERER INDEXES, added for CH002-C.
    # `bt_draw_party` computes bt_pose_tile[bt_char_offset[slot] + pose], so a
    # script that wants to check what reached OAM against what the resources
    # SAY should be there needs both -- otherwise it can only compare OAM
    # against a number written into the script, which is a second copy of the
    # layout and the fourth defect class CLAUDE.md records. They live in the
    # battle resource bank, readable through window B while a battle runs.
    "bt_pose_tile", "bt_char_offset",
)
#: PARTY AND TEXT STATE ARE PRODUCTION SYMBOLS NOW, and the battle scene is
#: why. Before M2-D they were reachable only from their own fixtures, so the
#: "world" profile did not carry them; the battle scene reads party state for
#: its status panel and draws every label with the production text renderer,
#: so a world script legitimately needs both. The `world-battle` item failed
#: with "symbol not in the prelude: pty_id" until this was added -- which is
#: gen_lua_symbols doing its job: it raises on a symbol a script names and
#: the profile lacks, rather than letting the script read address zero.
M2_PRODUCTION_SYMBOLS = (
    "pty_id", "pty_hp_lo", "pty_hp_hi", "pty_mp_lo", "pty_mp_hi",
    "pty_level", "pty_bad",
    "wtext_refused", "wtext_bad",
    # THE MAXIMA, added for BPI-001-B. `bt_pose_rest` derives the WEAK pose
    # from current HP against a quarter of the maximum, so a script that
    # wants to drive that producer -- rather than write the pose byte the
    # producer immediately overwrites -- has to read the same maximum the
    # engine reads. Without them the pose-review script raised "symbol not in
    # the prelude: pty_hpmax_lo", which is gen_lua_symbols doing its job.
    "pty_hpmax_lo", "pty_hpmax_hi",
)
#: M2-F.1 combatant state. **IN THE "world" PROFILE FOR THE SAME REASON THE
#: BATTLE SCENE IS**: the model is established by production code in the
#: shipped ROM.
#:
#: **EVERY ONE OF THESE IS AN `=` ALIAS, WHICH IS WHY 021-B's
#: `parse_exports` CORRECTION MATTERS HERE.** An address-valued alias exports
#: with ld65 map type `REA` and appears in the debug file as `type=equ` with
#: a `seg=` field; before that correction `maplib.symbols` could not see one
#: at all, and a script naming any of these would have raised "symbol not in
#: the prelude" -- or worse, if the raise had been missing, read address zero.
COMBAT_SYMBOLS = (
    "cbv_base", "cbv_last",
    "cb_id", "cb_flags", "cb_hp_lo", "cb_hp_hi",
    "cb_eatk", "cb_edef", "cb_eagi", "cb_emag", "cb_eres", "cb_elck",
    "cb_init", "cb_tie",
    "cb_st_incap", "cb_st_speed", "cb_st_pois_sil", "cb_st_blind",
    "cb_mark", "cb_mark_meta", "cb_ai", "cb_limit",
    "cb_order", "cb_vis_pose", "act_tseq",
    "cb_round", "cb_turn", "cb_outcome",
    "act_actor", "act_ability", "act_target", "act_kind", "act_stage",
    "act_hit_idx", "act_hits", "act_dmg_lo", "act_dmg_hi", "act_flags",
    "act_mark_roll", "act_react_src", "act_cost_paid", "act_committed",
    "act_entry_done", "act_res_done", "act_sec_done",
    "cmb_a", "cmb_prod", "rng_state", "rng_calls",
    "anm_stage", "anm_timer", "anm_subject", "anm_kind", "anm_shake",
    "anm_epos", "anm_eleft",
    "cb_mp_lo", "cb_mp_hi",
    # 027-D: the published victory reward. A Mesen script RAISES on a
    # symbol the prelude lacks, so a new overlay field must join here in
    # the same change that declares it.
    "cb_reward_lo", "cb_reward_hi",
    "dmg_show", "mark_draw",
    "q_pending", "q_which", "q_row", "q_stage", "q_cursor",
    #: The initializer itself, so a script can watch bank 5 execute.
    "cb_initialize", "battle_init_combat",
    #: The persistent party statistics the model derives its six effective
    #: values from. **THE BASE FOUR WERE NEVER IN ANY PROFILE**: M2-D added
    #: `pty_id`, `pty_hp_*`, `pty_mp_*` and `pty_level` because the status
    #: panel reads them, and nothing had needed `pty_atk` until a script
    #: wanted to check `cb_eatk` against its source. `world-combat` failed
    #: with "symbol not in the prelude: pty_atk" -- which is
    #: `gen_lua_symbols` doing its job rather than letting the script read
    #: address zero.
    "pty_atk", "pty_def", "pty_agi", "pty_mag", "pty_res", "pty_lck",
)

WORLD_NEEDED = (WORLD_NEEDED + BATTLE_SYMBOLS + M2_PRODUCTION_SYMBOLS
                + COMBAT_SYMBOLS)
TEXT_NEEDED = TEXT_NEEDED + BATTLE_SYMBOLS + M2_PRODUCTION_SYMBOLS
PARTY_NEEDED = PARTY_NEEDED + BATTLE_SYMBOLS

PROFILES = {"diagnostic": NEEDED, "world": WORLD_NEEDED,
            "text": TEXT_NEEDED, "party": PARTY_NEEDED}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--profile", default="diagnostic",
                    choices=sorted(PROFILES),
                    help="which ROM target's symbol set to emit")
    a = ap.parse_args()

    table = maplib.symbols(a.map, a.dbg)
    wanted = PROFILES[a.profile]
    missing = [n for n in wanted if n not in table]
    if missing:
        print(f"error: symbols not found in the build: {', '.join(missing)}",
              file=sys.stderr)
        return 1

    lines = [
        "-- GENERATED PRELUDE -- do not edit.",
        "-- Produced by tools/container/gen_lua_symbols.py from the build's",
        "-- linker map and debug files, and prepended to mesen_verify.lua.",
        "SYM = {",
    ]
    for name in wanted:
        lines.append(f"  {name} = 0x{table[name]:04X},")
    lines.append("}")
    pathlib.Path(a.out).write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
