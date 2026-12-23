; -----------------------------------------------------------------------------
; world.inc -- shared declarations for the production world engine.
;
; The production counterpart of src/engine.inc. It declares the hardware
; registers and the shared-service symbols the reused runtime needs, plus the
; world engine's own state and routines.
;
; It deliberately does NOT include engine.inc. engine.inc also declares the
; diagnostic application's variables, and while an unreferenced import costs no
; bytes, importing forty names this ROM has no business touching would make it
; impossible to tell by reading what the production engine actually uses.
;
; Engine-owned, per decision record 0002: nothing here names a map, a tileset,
; a character or a place. The only generated identifiers come from
; world_defs.inc, which the asset pipeline writes from the authored resource
; set.
; -----------------------------------------------------------------------------

.ifndef WORLD_INC
WORLD_INC = 1

.include "nes.inc"
.include "world_defs.inc"
.include "oamdma.inc"

; ============================================================ RAM symbols ===
; Allocated in src/world/ram_world.s, the single production RAM module.

; ---- shared hardware service state (names fixed by the reused services) ----
.globalzp frame_count, nmi_count, nmi_ready, missed_count
.globalzp idle_lo, idle_hi, spare_lo, spare_hi
.globalzp ppu_ctrl, ppu_mask, scroll_x, scroll_y, ppubuf_len, oam_dirty
.globalzp band_on
.globalzp pad1, pad1_prev, pad1_new, pad2, pad2_prev, pad2_new
.globalzp mmc3_select, mmc3_mirror, mmc3_ram_prot, mmc3_banks
.globalzp ptr
.globalzp tmp0, tmp1, tmp2, tmp3, tmp4, tmp5, tmp6, tmp7, cnt0, cnt1
.globalzp nmi_tmp0, nmi_tmp1, nmi_tmp2, nmi_tmp3

; ---- world engine state ----
.globalzp map_id, map_width, map_height, map_palette, map_rows_ptr
.globalzp view_mt_x, view_mt_y, map_init_mt_x, map_init_mt_y
.globalzp row_ptr, mt_index, rend_row, rend_col, vram_hi, vram_lo
.globalzp demo_map, demo_region, demo_redraw, demo_errors

; ---- player entity (M1-B) ----
.globalzp player_mt_x, player_mt_y, player_off_x, player_off_y
.globalzp player_dir, player_step, player_move_dir
.globalzp player_pose, player_walk, player_buffer, player_blocked
.globalzp ms_count, ms_prev, ms_px, ms_px_hi, ms_py, ms_py_hi

; ---- entity table (M1-D.0) ----
.globalzp ent_count, ent_visible, ent_drawn, ent_state, ent_refused
.global ent_def, ent_mt_x, ent_mt_y, ent_off_x, ent_off_y
.global ent_dir, ent_step, ent_pose, ent_walk, ent_flags, ent_timer
.global ent_beh
.global entry_valid, entry_mt_x, entry_mt_y, entry_dir
.global trans_sup_valid, trans_sup_x, trans_sup_y
.global trans_pending, player_arrived, trans_was_walk
.globalzp map_trans_ptr, map_trans_count
.globalzp map_npc_ptr, map_npc_count
.global npc_refused, npc_tier2

; ---- interaction dispatch (M1-D.4) ----
.global interact_update, interact_clear
.global act_result, act_def, act_id, act_map, act_flash, act_pending

; act_result -- THE ONE-FRAME PUBLICATION. Set only on the frame a deliberate
; press resolves, cleared at the top of every interaction step. A non-zero
; value therefore means "an interaction event happened THIS frame"; it is
; never a standing request, and a retained value can never be mistaken for a
; new one because there is no retained value.
ACT_NONE            = 0         ; no target this frame
ACT_NO_REF          = 1         ; a target, but its interaction reference is 0
ACT_RESOLVED        = 2         ; a target with a non-zero reference

; ZERO IS THE RESERVED NO-INTERACTION REFERENCE. The asset compiler defaults
; the field to 0 when it is absent and no authored NPC used 0 before M1-D.4,
; so adopting it cost nothing. References are deliberately NOT unique --
; the interior's patron and sweeper both carry 6.
ACT_NO_INTERACTION  = 0

; Demonstration feedback, in rendered frames. Approved durations, assignment
; 012's architecture approval section 7.
ACT_FLASH_NO_REF    = 6
ACT_FLASH_RESOLVED  = 18

; THE FEEDBACK BIT IS GREEN, NOT RED. The vblank timing band owns
; PPUMASK_EMPH_R and its behaviour is preserved untouched, so the two
; instruments stay distinguishable when both are active.
ACT_FLASH_BIT       = PPUMASK_EMPH_G

; ---- entity occupancy (M1-D.3) ----
.global tile_occupied, player_tile_free, npc_tile_free
.global occ_queries, occ_src_refuse, occ_dst_refuse
.global occ_mover_seen, occ_player_blk, occ_npc_blk

.global npc_load, npc_tick, npc_activate, npc_deactivate
.global npc_read_header
.global npc_eligible, npc_field, npc_slot_of, npc_free_slot
.global trans_check, trans_validate
; Shared with trans_check, which refuses a malformed destination and
; counts it the same way every other rejected engine operation is counted.
.global count_error
.global fade_level, fade_buf, fade_refused, fade_seq
.global fade_apply, fade_out, fade_in, fade_colour

; ---- transition presentation (Assignment 009, owner-approved) ----
; THE OWNER SELECTED CANDIDATE B2 and the artistic decision is final
; (assignment 009 final approval, §1-§2). There is now ONE presentation for an
; ordinary map transition: the twelve-frame palette fade below. The comparison
; machinery that carried three candidates -- `trans_style`, the boot-style
; define, the six-frame Candidate B ramp and the START+B gesture -- is gone
; from the runtime, because a shipped engine should not carry a decision the
; owner has already made. §3 is explicit that this must NOT become a
; configurable transition-effects framework.
;
; The superseded candidates survive as EVIDENCE, not as code: their
; measurements are in docs/milestones/M1D1_TRANSITION_REVIEW.md and the two
; ROMs the owner actually validated are preserved byte-for-byte in
; evidence/owner-validation/.

; Four distinct darkness levels reach black from any authored colour: the
; brightest the tileset uses is row 3 ($31, $30), so four subtractions of $10
; exhaust it.
FADE_MAX_LEVEL      = 4

; THE APPROVED RAMP IS TWELVE FRAMES EACH WAY, and the length is not a free
; parameter: §2 says preserve it exactly and do not shorten or lengthen it.
; `fade_seq` in src/world/fade.s holds the approved shape and this must equal
; its length -- HostFadeRamp asserts that rather than trusting the two to stay
; in step.
FADE_FRAMES         = 12

; The NES palette's unsafe entry. The architect confirmed through NESdev's
; Errata and PPU palettes pages that $0D can cause video instability on some
; televisions, so no fade output may be it; $0F is this project's black and
; every authored palette already uses it as the backdrop.
COLOUR_BLACK        = $0F
COLOUR_UNSAFE       = $0D

; ---- camera and terrain streaming (M1-C) ----
.globalzp cam_x, cam_y, cam_shown_x, cam_shown_y, cam_max_x, cam_max_y
.globalzp str_col, str_row, str_attr_phase
.globalzp str_tmp0, str_tmp1, str_tmp2, str_tmp3
.globalzp cam_tcol, cam_trow
.globalzp str_i, str_vcol, str_sel, str_dir
.globalzp str_sel_pal, str_row_phys, str_keep, str_winbase
.globalzp str_qbyte, str_qnew, str_failed, str_partcol, str_partpal
.globalzp str_usepart, str_switched, str_ownnow, str_stagedali
.globalzp str_staged
.globalzp str_mtrow, str_mtidx, str_mtpal
.globalzp str_cam_col, str_cam_row, str_cam_valid
.globalzp str_overflow, str_cols, str_rows, str_attrs, str_skipped
.globalzp str_qpeak

.global audio_channel, audio_playing, audio_timer, audio_step
.global enabled_mask
.global oam_buffer, ppu_queue
.global row_buf_top, row_buf_bot, attr_buf, scene_tmp
.global attr_shadow, attr_mirror, attr_stage, attr_stage_part

; ====================================================== shared services ===
; Reused unchanged from the accepted M0 foundation.

.global reset_handler, nmi_handler, irq_handler
.global frame_init, wait_frame, frame_begin
.global ppu_init, ppu_render_off, ppu_render_on, ppu_load_palette
.global ppu_set_addr, ppu_fill_vram, ppu_write_vram
.global ppu_write_byte, ppu_read_byte
.global ppu_clear_nametables, ppu_clear_oam
.global queue_reset, queue_write_bytes, queue_write_fill, queue_flush
.global palette_default
.global apu_init, apu_silence, apu_tick
.global input_init, input_poll
.global mmc3_init, mmc3_default_banks, mmc3_set_prg_a, mmc3_set_prg_b
.global mmc3_set_chr_reg, mmc3_set_mirroring, mmc3_set_chr_mode

; M1-E animated water. `water_banks` is generated into world_defs.inc.
.global water_init, water_tick
.global mmc3_prg_ram_on, mmc3_prg_ram_readonly, mmc3_prg_ram_off, mmc3_irq_off

; The application entry point reset.s jumps to. Each ROM target defines its
; own; this indirection is what lets the boot sequence be shared rather than
; forked. See src/world/app_entry.s.
.global app_main

; ========================================================= world engine ===
.global world_main
.global world_load_map, world_render_view, world_set_view
.global world_load_palettes, world_configure_banks

; ---- M2-E's scene overlay (D1/D4) ----
; ADDRESS-VALUED ALIASES, declared in `ram_world.s` and `.export`ed there.
; `.global` here so a battle-side consumer can name them; they are absolute
; addresses, not zero page, so `.global` rather than `.globalzp`.
.global bov_base, bov_last

; ---- player entity and movement (M1-B) ----
.global player_init, player_update, player_draw, player_try_step
.global player_screen_pos
.global player_terrain_at, player_can_enter

; ---- metasprite rendering (M1-B) ----
.global ms_init, ms_begin, ms_draw_16x16, ms_draw_16x16_at, ms_end
.global ms_load_sprite_palette
.global ent_init, ent_update_all, ent_draw_all, ent_set_state
.global ent_def_table, ent_bench_counts, ent_bench_layout

; ---- camera (M1-C) ----
.global camera_init, camera_update, camera_commit, camera_limits

; ---- terrain streaming (M1-C) ----
.global stream_init, stream_update, stream_prepare_scene
.global stream_tile_addr, stream_attr_apply
; THE PRODUCTION QUEUE GATE. It refuses a command whole rather than
; truncating it and returns the refusal in C; M2-B's text renderer goes
; through it for the same reason the streamer does.
.global stream_queue_bytes

; ====================================================== compiled resources ===
; Linked into PRG bank 0 at $8000 (tileset) and bank 1 at $A000 (maps), and
; read through the mapped windows with no pointer fixup. See
; docs/architecture/MAP_FORMAT.md.
.global world_tileset_header, world_palettes
.global mt_tile_tl, mt_tile_tr, mt_tile_bl, mt_tile_br, mt_flags
.global world_map_table
.global player_sprite_palette, player_frame_tile

; ---- M2-A: the fixed-bank far-call convention ----
; The ABI, the ranges and the ownership rules are in
; docs/architecture/BANKED_EXECUTION.md and src/world/farcall.s.
.global far_bank, far_addr, far_retv
.global far_call, far_thunk

; The MMC3 bank-register indices into `mmc3_banks`. R6 is window A
; ($8000-$9FFF), which is what a far call switches; R7 is window B
; ($A000-$BFFF), the maps, which a far call must not touch.
MMC3_R_PRG_A        = 6
MMC3_R_PRG_B        = 7

; VALID FAR-CALL TARGET RANGE. Banks 0 and 1 are resources, 62 and 63 are
; fixed and reachable with an ordinary `jsr`. Not checked at run time -- see
; farcall.s on why, and `HostBankedExecutionAbi` for what checks it instead.
FAR_BANK_FIRST      = 2
FAR_BANK_LAST       = 61
FAR_ADDR_FIRST      = $8000
FAR_ADDR_LAST       = $9FFF

; ---- M2-B: the production text renderer ----
; The interface, the repertoire and the queue contract are in
; docs/architecture/TEXT_RENDERING.md and src/world/wtext.s. The font's tile
; base and character range come from the GENERATED world_text.inc, which
; wtext.s includes -- they are a property of the compiled CHR, not of the
; engine source.
.global wtext_buf, wtext_refused, wtext_bad
.global wtext_emit
.global wtext_cursor, wtext_write, wtext_write_alt, wtext_clear
.global wtext_dec8, wtext_dec16
; **TWO EXPORTS FOR A FIELD WIDTH OTHER THAN 3 OR 5.** Both take the 16-bit
; value in tmp4/tmp5 and the digit count in cnt1, 1..5:
;
;   wtext_dec    leading ZEROS -- `0048`. Unchanged, and what `wtext_dec8`
;                and `wtext_dec16` are built on.
;   wtext_decr   leading SPACES, right aligned -- `  48`. 020-D §2, for the
;                battle status panel. Zero still shows one `0`.
;
; A value that needs more digits than the field renders WRONG rather than
; clipping, so the asset compiler refuses a character whose maximum exceeds
; the field; see BT_PANEL_DIGITS.
.global wtext_dec, wtext_decr

; THE LENGTH BOUND IS PART OF THE INTERFACE, so it lives here rather than in
; wtext.s: a caller needs it to know what it may ask for, and a string longer
; than this is REFUSED rather than truncated.
;
; SIXTEEN BECAUSE THE QUEUE BUDGET CHOSE IT. A queued byte run costs its
; payload plus FOUR -- the header; the terminator is written past the length
; and overwritten by the next command, so it is not charged. The streamer's
; worst frame is a 48-byte row crossing, and 48 + 16 + 4 = 68 of the 84-byte
; budget: one text update coexists with the worst streaming frame and two
; (88) do not. Measured in evidence/m2b-text/wtext_cost.txt.
WTEXT_MAX           = 16

; ---- M2-C: persistent party state ----
; The architecture, the field table and the lifecycle are in
; docs/architecture/PARTY_STATE.md; the character definitions come from the
; GENERATED world_party.inc, which party.s includes, because they are
; CONTENT and belong to the resource root rather than to the engine
; (decision record 0002).
.global pty_res, pty_lck
.global pty_id, pty_level, pty_status, pty_bad
.global pty_atk, pty_def, pty_agi, pty_mag
.global pty_eq_wep, pty_eq_arm, pty_eq_acc
.global pty_xp_lo, pty_xp_hi
.global pty_hp_lo, pty_hp_hi, pty_hpmax_lo, pty_hpmax_hi
.global pty_mp_lo, pty_mp_hi, pty_mpmax_lo, pty_mpmax_hi
.global party_init, party_clear, party_count, party_slot_ok
.global party_occupied, party_add, party_remove, party_get, party_put

; FOUR MEMBERS. §2's "traditional four-member JRPG party", and the number is
; in the interface because a caller iterating the roster needs it.
PTY_MAX             = 4

; THE EMPTY-SLOT REPRESENTATION, and it is a character id that cannot exist.
; $FF is chosen for the reason ENT_FREE is: a power-on RAM fill of $FF reads
; as "empty" rather than as a plausible member, so a missing initializer
; cannot look like a valid party.
PTY_EMPTY           = $FF

; THE FIELD IDS for party_get and party_put. Dense from 0 so the accessor can
; index its tables directly, and PF_COUNT is the bound the accessor checks.
;
; THESE ARE PERSISTENT MUTABLE STATE AND NOTHING ELSE. An IMMUTABLE starting
; value lives in the ROM character definition; an EFFECTIVE combat statistic
; -- base plus equipment -- is DERIVED and deliberately absent, because
; assignment 019 §4 forbids finalizing equipment effects. See
; PARTY_STATE.md §3.
PF_ID               = 0         ; character identity, or PTY_EMPTY
PF_LEVEL            = 1
PF_XP               = 2         ; 16-bit
PF_HP               = 3         ; 16-bit
PF_HP_MAX           = 4         ; 16-bit
PF_MP               = 5         ; 16-bit
PF_MP_MAX           = 6         ; 16-bit
PF_ATK              = 7
PF_DEF              = 8
PF_AGI              = 9
PF_MAG              = 10
PF_EQ_WEAPON        = 11
PF_EQ_ARMOR         = 12
PF_EQ_ACCESSORY     = 13
PF_STATUS           = 14
; ---- M2-F.1, assignment 022-C §8.2. Appended, so every existing field id
; ---- keeps its value: a renumbering would silently repoint every caller.
PF_RES              = 15
PF_LCK              = 16
PF_COUNT            = 17

; ---- M2-D: the battle scene ----
; The scene, its composition and its lifecycle are in
; docs/architecture/BATTLE_SCENE.md; the approved design is
; docs/design/BATTLE_SYSTEM_DESIGN.md. NO MECHANIC IS IMPLEMENTED.
.global bt_phase, bt_actor, bt_cmd, bt_sub, bt_target, bt_flags
.global bt_timer, bt_msg, bt_sel, bt_adv, bt_pose, bt_mark, bt_ehit
.global battle_enter, battle_frame, battle_compose, battle_restore
.global battle_fade_in, battle_fade_out
.global ms_draw_16x24_at, ms_draw_8x8
; BPI-002: the action effect player, in bank 4 beside the scene body, so the
; call is an ordinary `jsr` and not a far call.
.global bt_fx_tick

; THE SWITCHABLE BANK THE SCENE BODY OCCUPIES. Bank 2 is the M2-A probe's and
; bank 3 its decoy, so the battle scene takes bank 4. Code AND its background
; data share the one bank: the code runs in window A, so its own tables are
; addressable with ordinary absolute addressing and no second window has to
; be juggled.
BATTLE_BANK         = 4
; ---------------------------------------------------------------------------
; BATTLE_BANK_RES -- the battle RESOURCE bank, mapped into window B.
;
; 022-B.2. The battlefield tiles, attributes, palettes, scene tile lists and
; interface strings used to live in BANK04 beside the battle code: 3,365 of
; that bank's 6,020 bytes, 55.9% of an EXECUTABLE bank holding no code. They
; now live in bank 6, which the linker places at $A000 so that an absolute
; `lda label, x` in bank 4 resolves to an $A0xx address and the EXISTING
; reads work unchanged -- no pointer rewrite at any access site.
;
; IT IS READ THROUGH WINDOW B AND NEVER EXECUTED, so invariant 11 holds by
; construction. `battle_enter` maps it BEFORE `battle_init_state`, which is
; the first thing that reads a relocated byte, and `battle_restore` puts
; WORLD_BANK_MAPS back before any map access resumes.
BATTLE_BANK_RES     = 6
; ---------------------------------------------------------------------------
; COMBAT_BANK -- switchable bank 5, reserved by 022-B §3 for combat execution.
;
; **M2-F.1 LINKS REAL WORK INTO IT.** `src/world/combat.s` holds
; `cb_initialize`, the combatant-state initializer, and it is the only thing
; in bank 5. It is linked at $8000 and reached only through `far_call` with
; the bank in window A, as invariant 11 requires. 022-B.3's synthetic
; `combat_probe.s` is gone: the retired dispatcher candidates were its only
; caller.
COMBAT_BANK         = 5

; Scene phases. **ZERO MEANS NOT IN A BATTLE AT ALL**, which is what the
; exploration loop tests -- one byte serves as both the phase and the "is a
; battle running" flag, and §10 asks for allocations to be minimal.
BT_PHASE_OFF        = 0         ; exploration; no battle scene exists
BT_PHASE_ENTER      = 1         ; composing, before the first visible frame
BT_PHASE_MENU       = 2         ; the six-command menu
BT_PHASE_SUBMENU    = 3         ; a MAGIC or SKILL list
BT_PHASE_TARGET     = 4         ; choosing an enemy or a party member
BT_PHASE_ANIM       = 5         ; playing a demonstration animation
BT_PHASE_EXIT       = 6         ; the Executive asked to leave
BT_PHASE_COUNT      = 7

; ===================== M2-E: the scene-exclusive BSS overlay ===============
; THE APPROVED RANGE, as constants, so that every module and every assertion
; reads the same three numbers. Headquarters decision D4 approves EXACTLY
; 288 bytes at $04A2-$05C1; the storage itself is declared once, in
; `ram_world.s`, as `=` aliases over the attribute-streaming arrays that
; already reserve those bytes.
;
; THESE ARE CONSTANTS AND MUST STAY CONSTANTS. A constant cannot be imported
; across modules the way a label can, which is why the capacity lives here
; rather than beside the aliases: `ram_world.s` includes this file, so the
; declaration and its consumers share one definition. The address-valued
; names -- `bov_base` and `bov_last` -- are the opposite case and are
; `.global` below.
BOV_SIZE            = 288       ; capacity, in bytes
BOV_BASE_ADDR       = $04A2     ; first byte
BOV_END_ADDR        = $05C2     ; one past the last byte

; bt_flags bits.
BT_F_TSIDE          = $01       ; 0 = targeting enemies, 1 = party
BT_F_ALL            = $02       ; the single/all-target toggle
BT_F_EXIT           = $04       ; an exit was requested this frame
BT_F_REDRAW         = $08       ; the whole scene needs recomposing
BT_F_CURSOR         = $10       ; the menu column needs redrawing
; **020-E's DEFERRED MESSAGE, AND THE QUEUE IS WHY.** Redrawing the menu
; column costs 66 of the 84-byte budget and a message line costs 30, so the
; two cannot share a frame -- `stream_queue_bytes` would refuse one WHOLE and
; count it in `wtext_refused`, leaving the display wrong. So `bt_message`
; records the id in `bt_msg` and raises this flag, and `bt_update` writes at
; most ONE of the two per frame. No new RAM: a spare bit of `bt_flags`.
BT_F_MSG            = $20       ; bt_msg is published but not yet written
BT_F_NAMES          = $40       ; the party names need rewriting

; **THE FORMATION-REPLACEMENT SIGNAL, 022-C INTERIM REVIEW §1.** Bit 7 was
; Candidate A's alternation bit and is free since 022-C.1 retired it.
;
; WHY A SECOND BIT IS NEEDED AT ALL. `BT_F_REDRAW` says "recompose the scene"
; and BOTH selectors raise it -- SELECT changes the environment, B held +
; SELECT changes the formation. The two have OPPOSITE combatant-state
; requirements: an environment change must preserve every combatant gameplay
; field, a formation change must reinitialize every enemy instance. One bit
; cannot say which, so `bt_next_form` raises this one and `bt_next_env` does
; not. It is set in bank 4 -- free space -- and consumed and cleared in bank
; 5, so distinguishing the two costs ZERO fixed-bank bytes.
;
; THE THREE CASES, AND NOTHING COMPARES ANYTHING. `cb_initialize` reads the
; pair (`BT_F_REDRAW`, `BT_F_NEWFORM`) at the top of its one call site:
;
;   REDRAW clear                 -> battle ENTRY: establish every field of
;                                   every slot unconditionally.
;   REDRAW set, NEWFORM set      -> FORMATION REPLACEMENT: re-establish every
;                                   enemy slot unconditionally -- including a
;                                   slot whose definition id and position are
;                                   identical to the outgoing formation's --
;                                   and leave every party slot alone.
;   REDRAW set, NEWFORM clear    -> ENVIRONMENT ONLY: touch nothing.
;
; **NO (id, presence) COMPARISON EXISTS**, which is the correction the interim
; review required: two instances may share a definition id and a slot position
; and still differ in every mutable field, so a comparison would preserve the
; outgoing instance's depleted HP, expired mark and applied statuses under the
; incoming one's identity. Unconditional re-establishment makes that
; unrepresentable rather than merely unlikely.
BT_F_NEWFORM        = $80       ; the pending recomposition CHANGES THE FORMATION

; ===========================================================================
; M2-F.1 COMBATANT STATE -- the overlay-resident battle model.
;
; Assignment 022-C §9. The storage is `ram_world.s`'s M2-F.1 alias block, laid
; over the M2-E scene overlay at $04A2-$05C1; nothing here reserves anything
; and no permanent RAM is involved. `M2F_SPECIFICATION_ADDENDUM.md` §6 is the
; approved ledger and `docs/architecture/BATTLE_SCENE.md` §9 the contract.
; ---------------------------------------------------------------------------

; EIGHT COMBATANTS: four party slots and four enemy slots. The number is in
; the interface because a caller iterating the model needs it, exactly as
; PTY_MAX and ENT_MAX are.
;
; **THE SPLIT IS FIXED AND LOW-PARTY**: slots 0-3 are the party in party-slot
; order, slots 4-7 the enemy instances in formation-member order. Fixed so
; that `cb_party_slot(i) = i` and `cb_enemy_slot(i) = CB_ENEMY_BASE + i` are
; identities rather than lookups, and low-party so that a party index taken
; from `pty_*` needs no adjustment at all.
CB_MAX              = 8
CB_PARTY_BASE       = 0
CB_ENEMY_BASE       = 4
CB_ENEMY_MAX        = 4

; THE EMPTY-SLOT REPRESENTATION, and it is chosen for the reason PTY_EMPTY and
; ENT_FREE are: a power-on RAM fill of $FF reads as "empty" rather than as a
; plausible combatant, so a missing initializer cannot look like a live one.
; It is stored in `cb_id`.
CB_EMPTY            = $FF

; cb_flags bits. Bit 7 is the revived-this-round bit the addendum §2.1 names;
; the rest are the M2-F.1 identity and liveness bits.
CB_F_LIVE           = $01       ; the slot holds a combatant at all
CB_F_ENEMY          = $02       ; 0 = party member, 1 = enemy instance
CB_F_ALIVE          = $04       ; not incapacitated
CB_F_DEFEND         = $08       ; defending; cleared when its turn is reached
CB_F_ACTED          = $10       ; has acted this round
CB_F_FLED           = $20       ; has left the battle
; **D22: THE SPARE BIT IS NOW THE BACK-ROW FLAG.** Verified before
; reassignment: nothing READ CB_F_SPARE. Its only appearances were this
; declaration and two NAME-ONLY mirrors in tests/test_host_world.py and
; tests/support.py, so no inherited behaviour depended on it staying spare.
; The row itself is AUTHORED -- `party_back_row = [1, 3]` in
; assets/world/battle/battle.json, already compiled to `bt_party_back` in
; bank 6 -- so this bit carries authored data rather than inventing it.
CB_F_ROW_BACK       = $40       ; back row; melee halved both ways
CB_F_REVIVED        = $80       ; revived THIS round -- addendum §2.1 step 1

; `cb_mark` when no Resonance mark is held. The same sentinel `bt_mark` uses,
; and for the same reason: zero is enemy 0, not "none".
CB_NO_MARK          = $FF

; The initiative floor and ceiling the addendum §3.2 clamps to at BOTH ends.
; Declared here so the clamp cannot be written from memory a second time.
CB_INIT_MIN         = 1
CB_INIT_MAX         = 255

; **THE COMBAT MODEL'S FOOTPRINT INSIDE THE OVERLAY, AS A LITERAL.**
; `M2F_SPECIFICATION_ADDENDUM.md` §6 approves exactly 235 bytes of the 288,
; leaving 53 spare. A constant rather than a derived expression for the reason
; BOV_SIZE is one: a derived figure follows the declarations when they move,
; which is precisely the mistake the assertion exists to catch. The 53 spare
; bytes are NOT a pool -- §6 records them as the approved remainder and no
; M2-F.1 field may be added without a new ledger.
;
; **024-E-R2 §B IS THAT NEW LEDGER, AND IT DRAWS THREE OF THE FIFTY-THREE.**
; The enemy animation repaints ONE enemy's composited tiles, and the two large
; creatures do not fit the 84-byte queue budget in a single frame -- measured,
; a WARDEN costs 92 queue bytes to repaint and a COLOSSUS 134 -- so the paint
; RESUMES across frames and the walker's position has to survive one.
; `anm_epos` (2) is that position and `anm_eleft` (1) the cells still to
; paint; zero means no pass is in progress. **ZERO NEW PERMANENT RAM**: these
; are overlay aliases like every other `cbv_*` field, reclaimed by exploration
; at the next `load_scene`.
;
; **025-B's ESCALATION DREW EIGHT MORE FOR BATTLE-LOCAL MP, AND HEADQUARTERS
; APPROVED THEM.** Functional MP costs exposed a legitimate architectural
; omission: the combatant model had no MP at all, so there was nowhere
; battle-local to spend it -- and writing persistent party state would breach
; the separation between combat and exploration. Four 16-bit party values;
; **enemy MP storage is not authorized** and none is allocated.
;: 027-D drew two of the protected reserve for the published reward.
CBV_SIZE            = 248
;: 288 - 248, and the link-time assertion proves it.
CBV_SPARE           = 40

; **THE COMBAT RNG's FIXED SEED, AND ITS TWO PROPERTIES ARE BOTH LOAD
; BEARING.** NON-ZERO, because the state is an LFSR-shaped 32-bit word and
; zero is a fixed point -- a battle seeded with zero would draw zero for ever
; and every random outcome would be the same one. FIXED, because M2-F.1 has
; no entropy source it is entitled to use: seeding from `frame_count` would
; make a battle's sequence depend on when it started, which is the obvious
; choice and was NOT authorised at M2-F.1. The value is arbitrary beyond being
; non-zero and having bits set in all four bytes, so that a draw that fails to
; shift one of them is observable.
;
; **022-E.2 §7.2 DECIDED THE ENTROPY SOURCE AND THIS SEED KEPT BOTH ITS JOBS.**
; `cb_seed` now mixes the frame counter, the map and the player's metatile
; coordinates over `rng_state` at battle entry -- so the paragraph above
; describes M2-F.1's state and not the current one. The literal remains
; because it is still (a) the DETERMINISTIC FALLBACK when the mix happens to
; produce zero, which 1 input combination in 2^40 does, and (b) the value the
; `CB_QUALIFY_SEED` build-time override installs so the exact-byte assertions
; stay writable. A production battle does not use it.
CB_RNG_SEED_LO16    = $A17B
CB_RNG_SEED_HI16    = $2C9E

; **THE FIVE ROUND STAGES, PACKED INTO `cb_turn`'s HIGH NIBBLE.**
; `cb_turn` is `(stage << 4) | cursor`: one byte carries both where the round
; is and how far through the order it has got, which is why the progression
; costs no additional overlay field.
;
; They are declared HERE, and not in bank 5 where the scheduler implements
; them, because the per-frame dispatch in `battle_entry.s` (fixed bank 63)
; must distinguish ACTIVE from every other stage to decide whether to enter
; bank 5 at all. Two banks reading one constant is the whole reason this is a
; shared declaration rather than a local one.
CB_STAGE_INIT       = $00       ; establish the round: clear ACTED, bump cb_round
CB_STAGE_ROLL       = $10       ; draw each participant's initiative
CB_STAGE_SORT       = $20       ; build and order the turn list
CB_STAGE_SELECT     = $30       ; choose the next eligible combatant
CB_STAGE_ACTIVE     = $40       ; a turn is in progress; the presentation owns it
CB_STAGE_MASK       = $F0
CB_CURSOR_MASK      = $0F

; ---------------------------------------------------------------------------
; **THE ACTION RESOLUTION POSITIONS, IN THE EXISTING `act_stage` BYTE.**
; cbv_base+191, allocated by M2-F.1, written by cb_initialize and -- until
; 023-C.2 -- read by nothing at all.
;
; ACT_STAGE_IDLE IS ZERO, and that is load bearing twice over: a `$FF`
; power-on fill is not a valid position, and the fixed-bank dispatcher's test
; for "is a resolution pending" is `lda act_stage / beq`, which is five bytes
; because zero needs no comparison.
;
; ACC and CRIT are SEPARATE positions because the aggregate four-raw-draw
; invocation limit is per invocation: a suspended accuracy sample resumes in a
; later invocation with a fresh budget, and the position is what tells it not
; to redraw the sample that already completed.
; ---------------------------------------------------------------------------
ACT_STAGE_IDLE      = 0         ; nothing in flight; the dispatcher's test
ACT_STAGE_REQ       = 1         ; bank 4 published a request; unvalidated
ACT_STAGE_ENTRY     = 2         ; per-entry guards cleared, target re-checked
ACT_STAGE_ACC       = 3         ; accuracy sampling, resumable
ACT_STAGE_CRIT      = 4         ; critical sampling, resumable
ACT_STAGE_APPLY     = 5         ; magnitude resolved, application pending
ACT_STAGE_READY     = 6         ; resolution complete; playback may begin
ACT_STAGE_PLAY      = 7         ; bank 4 has armed playback
ACT_STAGE_COUNT     = 8

; ---- 027: the battle's terminal outcomes, in `cb_outcome` -----------------
;: **ZERO IS "NOTHING HAS CONCLUDED" AND IS THE VALUE `cb_initialize` WRITES**,
;: so a battle in progress is distinguishable from one whose outcome has been
;: evaluated and found to be none -- there is no such state. Every non-zero
;: value is terminal and the scene is over.
;:
;: **DEFEAT OUTRANKS VICTORY WHEN BOTH SIDES ARE EXHAUSTED**, per the binding
;: specification, which is why it is evaluated first rather than being given a
;: higher number: the ORDER of the two tests is the precedence, and a numeric
;: ranking would be a second place for the same fact to live.
;: 027-D: the PERSISTENT status bits, in `pty_status`. M2-C declared the array
;: with "bit meanings TBD"; these are the two 027-D authorises crossing the
;: boundary, and the array already exists so this costs no RAM.
;:
;: **PRESENCE, NOT DURATION.** A remaining count is a property of the battle
;: that produced it, and carrying one would need a decrement in exploration
;: that no system owns.
PTY_ST_POISON       = $01
PTY_ST_BLIND        = $02

CB_OUT_NONE         = 0
CB_OUT_VICTORY      = 1
CB_OUT_DEFEAT       = 2
CB_OUT_ESCAPE       = 3

; act_flags bits. Bits 0-4 are PER ENTRY in meaning and action-wide in
; storage -- addendum §1.3 -- so all five are cleared at the top of each
; entry, not at the top of the action.
AF_MISSED           = $01
AF_CRITICAL         = $02
AF_NEGATED          = $04
AF_REACTION         = $08
AF_APPLIED          = $10
AF_PER_ENTRY        = $1F       ; bits 0-4, cleared per entry
AF_ALL_TARGET       = $20       ; action-wide, set at COMMIT
AF_HEALING          = $40       ; action-wide, a property of the ability
; **BIT 7: THE OUTCOME MESSAGE IS PUBLISHED BUT NOT YET WRITTEN.** Every
; `wtext` emitter returns CARRY SET on refusal and `cb_outcome_msg` discarded
; it, so a message refused under queue contention was lost PERMANENTLY -- the
; emitter is called once, on the READY path, and nothing re-requested it. The
; resolver now retries while this bit is set, which it can do because PLAY
; lasts the whole animation. It lives in `act_flags` bit 7 because all eight
; `bt_flags` bits are taken and the combat overlay is capped at 235 of 288:
; this costs ZERO new RAM and zero overlay growth.
AF_MSG_PENDING      = $80       ; retry the outcome message

; The ratified damage and accuracy constants, D1 through D3. They are here
; rather than in the resolver so the qualification drivers and the asset
; compiler read the same numbers the code does.
ATK_POWER_ORDINARY  = 16        ; 16/16 -- the IDENTITY, see combat_resolve.s
ACC_BASE            = 90
ACC_FLOOR           = 5
ACC_CEILING         = 99
CRIT_BASE           = 2
CRIT_CAP            = 25
DMG_MAX             = 9999
DMG_MIN             = 1

; **THE TWO M2-F.5 STATUS CONSTANTS THAT CANNOT BE GAME CONTENT**, authorized
; by Headquarters at the 025-B feasibility acceptance. 025-A D4 puts every
; balance parameter the resource tree can carry in the resource tree; these two
; cannot be carried there because the paths that read them have no ability
; record in hand. The accuracy ladder applies Blind to an ORDINARY ATTACK,
; which has no record at all, and Poison is charged at the ROUND BOUNDARY,
; long after the ability that applied it has been forgotten.
;
; Every other balance figure in M2-F.5 -- power, flat amounts, accuracies,
; costs, status chances and durations -- is authored in `battle.json` and
; reaches the ROM as a generated table.
BLIND_PENALTY       = 40        ; accuracy points, subtracted
POISON_STEP         = 4         ; HP per round, floored at 1 HP

.global cb_initialize
; 022-E.2: the bank-5 service entry, the bank-4 actor synchroniser, and the
; inherited names-redraw request the synchroniser publishes through.
.global cb_entry, cb_sync_actor, bt_names_dirty, bt_menu_dirty
;: 026-G-R1: the command-visibility accessors, shared with `combat_adapt.s`
.global bt_cmd_index, bt_row_cmd, bt_char_cmd_row
; 024-E-R2 §3 A1: the adapter publishes the command prompt at the one
; edge where a PARTY actor newly owns a turn, so the prompt is a
; statement about ownership rather than about elapsed time.
.global bt_message
; 022-E.2-R: the diagnostic transition authority, and the two inherited
; transition requesters it is now the single caller of.
.global cb_diag_request, bt_next_env, bt_next_form
.global cb_id, cb_flags, cb_hp_lo, cb_hp_hi
.global cb_eatk, cb_edef, cb_eagi, cb_emag, cb_eres, cb_elck
.global cb_init, cb_tie
.global cb_st_incap, cb_st_speed, cb_st_pois_sil, cb_st_blind
.global cb_mark, cb_mark_meta, cb_ai, cb_limit
.global cb_order, cb_vis_pose, act_tseq
.global cb_round, cb_turn, cb_outcome
.global act_actor, act_ability, act_target, act_kind, act_stage
.global act_hit_idx, act_hits, act_dmg_lo, act_dmg_hi, act_flags
.global act_mark_roll, act_react_src, act_cost_paid, act_committed
.global act_entry_done, act_res_done, act_sec_done
.global cmb_a, cmb_prod, rng_state, rng_calls
.global anm_stage, anm_timer, anm_subject, anm_kind, anm_shake
.global anm_epos, anm_eleft
.global cb_mp_lo, cb_mp_hi
;: 027-D: the published reward, a draw on the overlay's protected reserve
.global cb_reward_lo, cb_reward_hi
;: 027-B: the battle's terminal outcome services
.global cb_terminal, cb_side_alive, cb_escape, cb_conclude
.global cb_export_party, cb_status_export, cb_reward
.global dmg_show, mark_draw, q_pending, q_which, q_row, q_stage, q_cursor
.global cbv_base, cbv_last

; **THE READY POSITION, 020-E §6.1.** The acting party member steps this far
; TOWARD THE ENEMIES, which are on the left, so it is subtracted from its x.
; It is a presentation offset only: `bt_party_x` is untouched and the member's
; front/back row assignment is preserved, because the offset applies equally
; to either row.
BT_READY_OFFSET     = 8

; The menu column's field: one cursor character plus a six-character label,
; then a three-character RESOURCE COST suffix.
;
; **F5-UI-001: THE COST IS PART OF THE ROW, NOT A SECOND PRODUCER.** The
; Executive could not tell before committing that LUNGE spends HP -- its
; authored cost is `hp`, amount 5, behaving exactly as written -- because the
; row was cursor + label and nothing else. A separate cost column would be a
; second queued command in the same frame, and the menu column plus a 4-row
; cost column is 66 + 28 = 94, over the 84-byte budget; `stream_queue_bytes`
; refuses a command WHOLE, so one of the two would simply not appear.
;
; Widening the existing field keeps it at ONE command per row:
; 6 * (10 + Q_CMD_HEADER) = 84, which is EXACTLY the budget and is accepted
; (the boundary is `ppubuf_len + payload + Q_CMD_HEADER <= Q_BUDGET_WORLD`).
; The chain gates on `ppubuf_len == 0`, so the column starts from an empty
; queue; there is no margin left for a second producer in that frame, and
; that is a deliberate consequence rather than an oversight.
;
; The suffix is three characters because the asset compiler refuses an
; authored amount over 9: `4MP`, `5HP`, `x2` for a limited-use charge count,
; and three spaces for a free ability.
BT_MENU_COL         = 1
BT_MENU_LABEL       = 7         ; cursor + six label characters
BT_MENU_COST        = 3         ; the resource-cost suffix
BT_MENU_FIELD       = BT_MENU_LABEL + BT_MENU_COST

; How many frames a demonstration animation runs. Even, because the advance
; and the return are each half of it.
;
; **BPI-001-R1: 48, NOT 32, AND THE REACH IS NO LONGER DERIVED FROM IT.** The
; Executive judged the action too fast at 32 frames (0.53 s) and asked for 48
; (0.80 s) at the SAME 32-pixel reach. Those two were one number: the
; displacement was `(BT_ANIM_FRAMES - bt_timer) * 2`, so raising the duration
; alone would have carried the actor 48 pixels -- half again as far -- into
; the enemy ranks. `BT_ADV_PIXELS` is now the reach and this is now only the
; duration, and the pose stages below are expressed as FRACTIONS of the
; duration so the sequence rescaled with it rather than needing re-timing.
BT_ANIM_FRAMES      = 48

; **THE PEAK FORWARD REACH IN PIXELS, BPI-001-R1 §1.** Held at 32 while the
; duration grew by half. The advance and the return each distribute this
; across `BT_ANIM_FRAMES / 2` frames, so the per-frame step is 32/24 -- not an
; integer, and not a shift. `bt_adv_ramp` in `battle.s` is that ramp,
; COMPUTED FROM THESE TWO CONSTANTS at assembly time rather than tabulated by
; hand, so a future change to either cannot leave a stale table behind.
BT_ADV_PIXELS       = 32
; One side of the triangle. Named because three places index by it.
BT_ADV_HALF         = BT_ANIM_FRAMES / 2
; **THE OUTCOME'S READING TIME, 023-D.1 P01.** The outcome is published when the
; animation ENDS and the command prompt is withheld for this many frames after
; it, so the player reads a result rather than catching it mid-movement. It
; reuses `bt_timer` -- the same byte the animation uses, re-armed once the
; animation has released it -- so this costs NO new RAM, which the assignment
; requires. 48 frames is about four fifths of a second at 60 Hz.
BT_READ_FRAMES      = 48

; **THE DAMAGE REACTION'S SPAN, BPI-001-B.** §4 requires hurt be TRANSIENT and
; restore the correct persistent state afterward, so it is a countdown rather
; than a state: `bt_hurt_tick` arms `anm_timer` with this and re-derives the
; resting pose when it reaches zero. 20 frames is about a third of a second --
; long enough to read as a flinch and short enough that it cannot be mistaken
; for a persistent condition, which WEAK and KO are.
;
; It reuses `anm_timer`, one of the three overlay bytes `combat_sched.s`
; records as reserved and unused, so the reaction costs NO new RAM.
BT_HURT_FRAMES      = 20

; bt_mark holds an enemy index, or this when no mark is shown.
BT_NO_MARK          = $FF

; How many rows the ability submenu holds. **IT IS NO LONGER AN ILLUSTRATIVE
; COUNT**: 025-C made the list authored content, so this is the presentation's
; capacity and the asset compiler's `AB_PER_CHARACTER` is the authoring bound.
; A link-time assertion in `battle.s` holds the two equal, because they are two
; statements of one fact and the generated one is where an author would change
; it.
BT_SUB_COUNT        = 4
; **`BT_SUB_FIRST_ALLY` AND `BT_SUB_SINGLE_ONLY` ARE GONE.** They said that
; submenu rows 2-3 target allies and that row 3 forbids group targeting --
; POSITIONAL stand-ins for authored data that did not exist while nothing
; executed an ability. The `target` field exists now, `bt_sub_publish` and
; `bt_group_ok` read it, and a positional rule would have mis-targeted the
; moment a character's list was reordered. Removed rather than deprecated: a
; constant nothing reads is a constant someone will read again.

; Demonstration message ids, dense from 0 and indexing bt_msg_lo/hi.
BT_MSG_CHOOSE       = 0
BT_MSG_PICK_ABILITY = 1
BT_MSG_PICK_TARGET  = 2
BT_MSG_ATTACK       = 3
BT_MSG_CAST_ONE     = 4
BT_MSG_CAST_ALL     = 5
BT_MSG_DEFEND       = 6
BT_MSG_ITEM         = 7
BT_MSG_FLEE         = 8
BT_MSG_TOGGLE       = 9
BT_MSG_COUNT        = 10

; The six approved commands, in menu order. §9.
BT_CMD_ATTACK       = 0
BT_CMD_MAGIC        = 1
BT_CMD_SKILL        = 2
BT_CMD_DEFEND       = 3
BT_CMD_ITEM         = 4
BT_CMD_FLEE         = 5
BT_CMD_COUNT        = 6
;: 026-G-R1: the absent-command sentinel, for a compacted menu's rows below its
;: last command and for a command the acting character cannot choose. $FF for
;: the reason `AB_EMPTY`, `CB_EMPTY` and `ENT_FREE` are: command 0 is ATTACK.
BT_CMD_NONE         = $FF

; ---- the screen composition, §6. TILE ALIGNED, and the numbers are the
; ---- contract: BATTLE_SCENE.md §4 derives every one of them.
BT_COLS             = 32        ; the screen, in tiles
BT_FIELD_TOP        = 0         ; the battlefield, tile rows 0..17
BT_FIELD_ROWS       = 18
BT_SEP_ROW          = 18        ; the separator
BT_MSG_ROW          = 19        ; the message area, rows 19..21
BT_MSG_ROWS         = 3
BT_UI_ROW           = 22        ; command + status, rows 22..29
BT_CMD_COL          = 1         ; the command menu, cols 1..12
BT_STATUS_COL       = 15        ; party status, cols 15..31
; **THE STATUS PANEL'S FIELD LAYOUT, 020-D §2.** The panel's border is column
; 14 and column 31, so its interior is columns 15-30 -- SIXTEEN columns --
; carrying a name, HP and MP.
;
;   14..22  name (9)      23..26  HP (4)      27..30  MP (4)
;
; **BPI-001-D WIDENED THE NAME TO NINE BY MOVING THE PANEL BORDER, NOT BY
; TAKING A DIGIT.** §6 asks for CELESTINA -- nine characters -- with the HP
; and MP capacities preserved and no truncation, and sixteen interior columns
; cannot hold 9 + 4 + 4. The columns came from the COMMAND panel, which was
; measured rather than assumed: it occupies columns 0..13, its interior is
; 1..12, and the menu uses 1..7 -- a cursor plus a six-character label, the
; widest being ATTACK and DEFEND. Five interior columns were slack. Moving
; the boundary one column left makes the command panel 0..12 (interior 1..11,
; four still spare, every label intact) and the status panel 13..31, whose
; interior 14..30 is SEVENTEEN columns.
;
; HP and MP did not move: their columns are still 23..26 and 27..30. Only the
; name's start and width changed, which is the smallest edit that reaches
; nine.
;
; The whole row band 22..29 is background palette 3 in both environments, so
; moving a border within it changes no attribute byte -- the alignment
; requirement §6 preserves is unaffected by construction rather than by
; inspection.
;
; **EIGHT CHARACTERS OF NAME, AND RIGHT-ALIGNED FIGURES ARE WHAT PAID FOR
; IT.** 020-C spent two columns on spaces between the fields and could
; therefore afford only six characters of name -- which §2 refused to accept
; as a permanent engine limitation, correctly. Suppressing leading zeros
; separates the fields visually instead: a two-digit HP renders `  48`, so the
; gap is in the number rather than in the layout, and the roster's original
; eight-character contract (`PTY_NAME_MAX`) is intact.
;
; The figures are still FOUR digits. Five would need 8 + 5 + 5 = 18 columns of
; the sixteen there are, so the asset compiler refuses a character whose
; maximum HP or MP exceeds 9999 -- a value too wide for its field renders
; WRONG rather than clipping. That is the one remaining reduction against
; party state's 16-bit range and it is reported, not hidden.
BT_PANEL_NAME_COL   = 14
BT_PANEL_NAME_MAX   = 9
BT_PANEL_HP_COL     = 23
BT_PANEL_MP_COL     = 27
BT_PANEL_DIGITS     = 4

; The switchable bank the M2-A qualification subsystem occupies. TEST-ONLY:
; `src/world/bank_probe.s` is linked by `make probe-fixture` and by nothing
; else, so in the production ROM this bank stays $FF filler.
PROBE_BANK          = 2

; ============================================================== constants ===

; Resource banks. Window A holds the tileset, window B the maps, and neither
; moves during M1-A, so a metatile lookup needs no bank switch.
WORLD_BANK_TILESET  = 0
WORLD_BANK_MAPS     = 1

; CHR: background pattern table at PPU $0000-$0FFF comes from CHR units 0-3
; through the MMC3's two 2 KiB registers. R0 selects units 0-1, R1 units 2-3.
; The 2 KiB registers ignore bit 0, which is why these are 0 and 2.
WORLD_CHR_BG_R0     = 0
WORLD_CHR_BG_R1     = 2

; Map header field offsets. See MAP_FORMAT.md.
MAP_OFF_MAGIC       = 0
MAP_OFF_VERSION     = 2
MAP_OFF_ID          = 3
MAP_OFF_WIDTH       = 4
MAP_OFF_HEIGHT      = 5
MAP_OFF_TILESET     = 6
MAP_OFF_PALETTE     = 7
MAP_OFF_VIEW_X      = 8
MAP_OFF_VIEW_Y      = 9
MAP_OFF_FLAGS       = 10
MAP_OFF_ROWS        = 12
MAP_OFF_SPAWN_X     = 14        ; map format 2
MAP_OFF_SPAWN_Y     = 15
; ---- map format 3: connected environments ----
; THE HEADER IS TWENTY BYTES. Format 2 emitted eighteen while its own
; validator and comment said sixteen -- two padding bytes nothing accounted
; for. Format 3 uses them for the transition list and declares the size;
; HostMapFormat asserts these offsets against the generator's own constants
; rather than trusting either copy.
MAP_OFF_TRANS_PTR   = 16        ; pointer to this map's transition list
MAP_OFF_TRANS_COUNT = 18        ; how many records it holds; 0 = none
; A transition record, six bytes, one field each. No bit packing: a packed
; facing would save one byte per connection against a handful per map.
TRANS_OFF_AT_X      = 0
TRANS_OFF_AT_Y      = 1
TRANS_OFF_TO_MAP    = 2
TRANS_OFF_TO_X      = 3
TRANS_OFF_TO_Y      = 4
TRANS_OFF_TO_DIR    = 5
; MAP_HEADER_BYTES IS NOT DECLARED HERE. It comes from world_defs.inc,
; which the generator emits from its own MAP_HEADER_BYTES -- the single
; source of truth. This line used to read `MAP_HEADER_BYTES = 16` and was
; the THIRD copy of the header size in the project, alongside the asset
; validator's `+ 16` and an emitter that actually wrote 18 bytes. Two of the
; three were wrong. Sixth duplicated-constant defect here; HostMapFormat now
; asserts the offsets against the generated size.
; ---- map format 4: map-authored production NPCs ----
; Three more bytes; format 3 had no spare left. The header is TWENTY-THREE and
; its size still comes from world_defs.inc, which the generator emits from its
; own MAP_HEADER_BYTES -- one authoritative definition, for the reason the
; comment above records.
MAP_OFF_NPC_PTR     = 20        ; pointer to this map's NPC list
MAP_OFF_NPC_COUNT   = 22        ; how many records it holds; 0 = none

; An NPC record, SEVEN bytes, one field each. No bit packing: the free low
; bits of the flags byte would have saved one byte per NPC against a few dozen
; across the whole demonstration, and the approval forbids packing for its own
; sake.
;
; X AND Y ARE ABSOLUTE MAP-LOCAL METATILES. This is the whole reason the
; record is distinct from ENT_DEF_*, whose X and Y are SIGNED OFFSETS FROM THE
; MAP'S SPAWN so that one synthetic population can follow the benchmark
; selector onto any map. One field meaning "absolute" to one consumer and
; "offset" to another would be worse than two record types.
NPC_OFF_MT_X        = 0
NPC_OFF_MT_Y        = 1
NPC_OFF_DIR         = 2
NPC_OFF_FRAMES      = 3
NPC_OFF_BEH         = 4
NPC_OFF_FLAGS       = 5
NPC_OFF_INTERACT    = 6         ; reserved; carried and ignored this milestone
NPC_BYTES           = 7
; ONE AUTHORITATIVE DEFINITION, ASSERTED NOT ASSUMED. The generator emits its
; own NPC_BYTES_GEN, NPC_MAX_ACTIVE_GEN and NPC_SCANLINE_NPCS_GEN into
; world_defs.inc; these assertions fail the BUILD if the compiler and the
; runtime ever disagree about the record width or the table size. That is the
; lesson of the sixth duplicated-constant defect, applied in advance.
.assert NPC_BYTES = NPC_BYTES_GEN, error, "NPC record width disagrees with the asset compiler"
.assert ENT_MAX = NPC_MAX_ACTIVE_GEN, error, "ENT_MAX disagrees with the compiler's NPC_MAX_ACTIVE"


; THE ACTIVATION WINDOW, in metatiles beyond the viewport.
; The two differ deliberately: a single boundary would let the camera hovering
; on it activate and deactivate a slot every frame. Two metatiles of
; hysteresis is 32 pixels, which at one pixel per frame is 32 frames of camera
; travel -- far more than ordinary movement can oscillate.
NPC_ACTIVATE_MARGIN = 2         ; instantiate before it becomes visible
NPC_RETAIN_MARGIN   = 4         ; never deactivate while it is still visible
.assert NPC_ACTIVATE_MARGIN = NPC_ACT_MARGIN_GEN, error, "activation margin disagrees with the asset compiler"
.assert NPC_RETAIN_MARGIN = NPC_RET_MARGIN_GEN, error, "retention margin disagrees with the asset compiler"
.assert NPC_ACTIVATE_MARGIN < NPC_RETAIN_MARGIN, error, "activation and retention margins must differ, or the camera can churn a slot every frame"

MAP_MAGIC0          = $4D   ; 'M'
MAP_MAGIC1          = $50   ; 'P'

; Metatile flags byte.
MT_PALETTE_MASK     = %00000011
MT_TERRAIN_MASK     = %00011100
MT_TERRAIN_SHIFT    = 2
MT_COLLISION_MASK   = %01100000

; -----------------------------------------------------------------------------
; mt_collision -- extract the collision class from a raw mt_flags byte in A.
;
; ON ENTRY  A = the byte player_terrain_at returned.
; ON EXIT   A = the collision class, shifted down to 0..3.
;           Z is set if and only if the class is COLL_OPEN.
;
; USE THIS, NEVER A BARE COMPARISON AGAINST THE RAW BYTE. The collision class
; is bits 5-6. Bits 2-4 are the TERRAIN class and bits 0-1 are unused, and the
; terrain class is non-zero for nearly every metatile: of the 84 in the
; shipped tileset, exactly ONE has a raw flags byte of zero, and NINETEEN are
; COLL_OPEN with a non-zero raw byte.
;
; So `cmp #COLL_OPEN` against the raw byte accepts 1 metatile in 84 and
; refuses all nineteen walkable ones. THAT MISTAKE HAS BEEN MADE THREE TIMES
; IN THIS PROJECT:
;
;   M1-C   the stability test's collision helper read bits 2-4 and reported
;          the player as standing in blocking terrain on all thirty samples.
;   M1-D.0 can_step compared the raw byte, so no benchmark NPC ever moved --
;          900,000 instructions with zero calls to step_advance.
;   (the third was the same M1-D.0 defect surviving 008-A and 008-B unnoticed,
;    because nothing measured movement.)
;
; Assignment 008-C.1 section 3 asks for a shared compile-time contract. This
; is it: one macro, used by both the player and the entity movement paths, at
; the same runtime cost as the correct open-coded form -- a single `and`.
; -----------------------------------------------------------------------------
.macro mt_collision
        and #MT_COLLISION_MASK
.endmacro
MT_COLLISION_SHIFT  = 5

; -----------------------------------------------------------------------------
; OCC_COUNT -- saturating 16-bit increment of an occupancy counter (M1-D.3).
;
; CLOBBERS A. Every use sits on a path where A is already dead; a macro that
; only sometimes clobbered A would be a trap, so it always does.
;
; Holds at $FFFF instead of wrapping. A counter that wraps reports a small
; number and reads like a quiet run, which is the dangerous failure; a
; saturated counter reads as obviously useless, which is the honest one.
;
; Lives here rather than in occupancy.s because player.s and entity.s both
; count their own refusals, and three copies of a saturating increment is how
; the three benchmark label tables came to disagree (HostBenchmarkLabels).
; -----------------------------------------------------------------------------
.macro OCC_COUNT ctr
        inc ctr
        bne :+
        inc ctr + 1
        bne :+
        lda #$FF
        sta ctr
        sta ctr + 1
:
.endmacro

; Nametable geometry.
NT_BASE             = $2000
NT_ATTR_BASE        = $23C0
NT_TILES_W          = 32
NT_ATTR_BYTES       = 64

; ---- the stacked nametable arrangement (M1-C) --------------------------------
;
; MMC3 $A000 = 1 is what the NESdev wiki calls HORIZONTAL mirroring: the two
; physical nametables are stacked VERTICALLY, giving a 32 x 60 tile virtual
; map. $2000 and $2400 are the same memory; $2800 and $2C00 are the other.
; docs/decisions/0003 derives why this is the only arrangement that permits
; four-directional pixel scrolling on 2 KiB.
;
; The PPU's own wrapping does the rest, and the two thresholds are NOT the
; same number: coarse X wraps at 31 and toggles address bit 10, which this
; mirroring ignores, so horizontal wrap stays inside one nametable; coarse Y
; wraps at 29 -- not 31 -- and toggles bit 11, which selects the other
; nametable. https://www.nesdev.org/wiki/PPU_scrolling (read 2026-12-07).
; A nametable has THIRTY usable tile rows; rows 30 and 31 are the attribute
; table.
NT_SECOND           = $2800
NT_ATTR_SECOND      = $2BC0
NT_ROWS             = 30            ; usable tile rows per nametable
VNT_ROWS            = 60            ; the virtual map: two stacked nametables
VNT_COLS            = 32
VNT_PIXELS_Y         = 480          ; VNT_ROWS * 8
NT_PIXELS_Y         = 240           ; NT_ROWS * 8

; The screen, and the part of it the background actually occupies. The leftmost
; 8 pixels are permanently blanked: PPUMASK bit 1 clear. That is the approved
; presentation compromise (Assignment 007-A section 2) and the only thing that
; hides the horizontal tile seam.
SCREEN_PIXELS_X     = 256
SCREEN_PIXELS_Y     = 240
SCREEN_TILES_X      = 32
SCREEN_TILES_Y      = 30
BG_CLIP_PIXELS      = 8
BG_VISIBLE_X        = 248           ; SCREEN_PIXELS_X - BG_CLIP_PIXELS

; The camera centres the player when the map allows it. The player metasprite
; is 16x16, so its centre is +8 from its top-left.
CAM_CENTRE_X        = 120           ; 128 - 8
CAM_CENTRE_Y        = 112           ; 120 - 8

; Attribute scheduling phases. The 16-pixel cycle of horizontal travel, in
; which the quadrant conflict exists for the first 8 and not the second 8.
; Assignment 007-B section 3 selects: LATE at phase 0, EARLY afterwards.
ATTR_PHASE_MASK     = 15

; ---- the visibility-weighted attribute ownership boundary (007-D §4) ------
; The contested quadrant serves two physical columns. With fine scroll s:
;
;   the ALIASED column is visible for s pixels   (x 256-s .. 255; its other
;                                                 occurrence, x 0..7-s, is
;                                                 entirely inside the mask)
;   its PARTNER is visible for 8-s pixels        (x 8 .. 15-s)
;
; Favour whichever is wider, so the error is min(s, 8-s):
;
;   s      0  1  2  3  4  5  6  7
;   owner  P  P  P  P  P  A  A  A
;   error  0  1  2  3  4  3  2  1      max 4, integrated 16
;   edge   -  R  R  R  R  L  L  L
;
; s = 4 is a tie and the policy is deterministic: the PARTNER takes it. That
; keeps the left edge -- the one abutting the blank strip, where the eye is
; already drawn -- correct for five of the eight affected phases, and puts the
; single widest error at the right edge where the incoming column is arriving
; anyway.
ATTR_OWN_PARTNER_MAX = 4        ; s <= this: the partner owns the quadrant
ATTR_LATE_PHASE     = 0

; ---- player entity and movement (M1-B) --------------------------------------

; Facings. The order is a contract with the compiled sprite set: the frame
; index is facing * SPR_POSE_COUNT + pose, and the asset pipeline rejects a
; sprite set whose facings are not declared in this order.
DIR_DOWN            = 0
DIR_UP              = 1
DIR_LEFT            = 2
DIR_RIGHT           = 3
DIR_NONE            = $FF   ; also the empty value of player_buffer

; Animation poses, in the compiled frame order.
POSE_STAND          = 0
POSE_STEP_A         = 1
POSE_STEP_B         = 2

; ---- THE MOVEMENT CONFIGURATION ------------------------------------------
;
; This block is the ONLY place walking speed is set. Four constants, and the
; relationships between them are enforced at assembly time below rather than
; left to a comment and a test, because a combination that does not satisfy
; them produces a player that arrives between metatiles -- and every collision
; query after that is against the wrong tile.
;
; A step crosses exactly one metatile:
;
;   MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES == MT_PIXELS
;
; and the walk cycle divides the step into exactly two poses:
;
;   MOVE_STEP_FRAMES / WALK_FRAMES == 2
;
; SUPPORTED CONFIGURATIONS. Any pair whose product is MT_PIXELS works; these
; are the ones that also give a whole number of frames per walk pose. Speeds
; are at the NTSC frame rate of 60.0988 fps.
;
;   px/frame  frames/step  WALK_FRAMES  ms/metatile  metatiles/s
;   --------  -----------  -----------  -----------  -----------
;      1          16            8          266.2         3.75     <- DEFAULT
;      2           8            4          133.1         7.51
;      4           4            2           66.6        15.02
;      8           2            1           33.3        30.05
;
;   16 px/frame in 1 frame is arithmetically legal and is NOT supported: a step
;   would complete in the frame it began, so WALK_FRAMES could not divide it
;   into two poses and the character would teleport a metatile at a time.
;
; THE DEFAULT IS 1 PIXEL PER FRAME, set by the project owner after playtesting
; the 2 px/frame build and reporting it as too fast (Engineering Assignment
; 006-A §1-2). It is the default for the reusable engine, not a property of the
; demonstration: a game built on this engine changes these four numbers and
; nothing else.
;
; WHY THE WALK CADENCE IS 8 AND NOT 4. The walk cycle is tied to DISTANCE, not
; to time: 1 px/frame for 8 frames is 8 pixels per pose, which is exactly what
; 2 px/frame for 4 frames was. The character's stride covers the same ground
; per footfall as the accepted build and simply takes longer to get there,
; which is what makes a slower walk look slower rather than look wrong.
MT_PIXELS           = 16
MOVE_PX_PER_FRAME   = 1
MOVE_STEP_FRAMES    = 16
WALK_FRAMES         = 8

; Enforced at assembly time: a bad configuration fails the BUILD, which is
; stronger than failing a test, because it cannot produce a ROM at all.
.assert MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES = MT_PIXELS, error, "movement: px/frame * frames/step must equal MT_PIXELS"
.assert MOVE_STEP_FRAMES = WALK_FRAMES * 2, error, "movement: WALK_FRAMES must divide a step into exactly two poses"
.assert MOVE_STEP_FRAMES > 1, error, "movement: a step must span more than one frame"

; Collision classes, from mt_flags bits 6-5. Engine-owned vocabulary.
COLL_OPEN           = 0
COLL_SOLID          = 1
COLL_WATER          = 2

; ---- sprites and OAM --------------------------------------------------------
; OAM holds 64 sprites of 4 bytes. The player's 16x16 metasprite is four of
; them, drawn first so that it has the highest priority and is never the sprite
; dropped by the hardware's 8-per-scanline limit.
OAM_BYTES           = 256
OAM_SPRITES         = 64
OAM_ENTRY_BYTES     = 4
OAM_OFF_Y           = 0     ; screen Y MINUS ONE; see metasprite.s
OAM_OFF_TILE        = 1
OAM_OFF_ATTR        = 2
OAM_OFF_X           = 3
OAM_Y_OFFSCREEN     = $FF   ; any Y >= 239 hides a sprite

; THE TWO CLIPPING THRESHOLDS, NAMED SO THE TWO METASPRITE SIZES CANNOT
; DRIFT APART. ms_draw_16x16_at had them as bare literals; M2-D added
; ms_draw_16x24_at, and two copies of a clip constant is exactly the shape
; this project has been bitten by (the attribute oracle, tile_path,
; bench_labels). HostMetaspriteClipConstants asserts neither proc contains
; the literal any more.
;
; MS_CLIP_X = 249: screen X $F9-$FF puts an 8-pixel cell past the right edge
; with nothing visible. MS_CLIP_Y = 240: OAM Y is the true Y minus one, so
; the first true Y that cannot be shown is 240 -- the hardware clips at
; scanline 239, which is what lets a character stand on the viewport's last
; metatile row.
MS_CLIP_X           = 249
MS_CLIP_Y           = 240

; Sprite attribute byte: palette in bits 1-0, priority bit 5, flips 6-7.
OAM_ATTR_PAL0       = 0
OAM_ATTR_BEHIND_BG  = $20
OAM_ATTR_FLIP_H     = $40
OAM_ATTR_FLIP_V     = $80

; A palette is four entries, background or sprite.
PALETTE_ENTRIES     = 4

; ---- entities (M1-D.0 qualification) ---------------------------------------
; A FIXED-CAPACITY table, sized once at assembly time. Assignment 008 section 7
; asks for a compact fixed-capacity table and forbids a general-purpose
; entity-component framework, and there is a hardware reason beyond taste: a
; variable-length structure needs a pointer per access, and on a 6502 a pointer
; dereference is `lda (ptr),y` where a fixed array is `lda arr,x` -- one
; instruction against four, per field, per entity, per frame.
;
; ENT_MAX IS THE BENCHMARK CAPACITY, NOT A PRODUCTION LIMIT. Assignment 008
; section 8 asks for populations up to twelve to be measured, so the table is
; sized for twelve; what capacity the production engine should adopt is a
; recommendation that follows from the measurements, in M1D0_REPORT.md.
; THE PRODUCTION SLOT TABLE IS EIGHT, and RAM decided it rather than taste.
; There are TWELVE parallel arrays, so a slot costs twelve bytes. At twelve
; slots the build left 522 bytes free against the 512-byte reservation -- a
; ten-byte margin -- so a single new per-slot byte would have breached it.
; Eight frees 48 bytes (12 arrays x 4 slots, confirmed by the linker) and
; costs nothing in capability, because eight ACTIVE slots already exceed the
; three that can be RENDERED on one scanline. Assignment 010's architecture
; approval §1 approves this; M1D2_INVESTIGATION.md §2 has the arithmetic.
;
; ENT_BENCH_RECORDS stays at twelve: the benchmark layout tables keep their
; twelve ROM-resident records, which cost no RAM, and states that declare
; twelve instantiate ENT_MAX of them. The historical twelve-active
; measurements stand as M1-D.0 evidence and are not re-measured.
ENT_MAX             = 8
ENT_BENCH_RECORDS   = 12
ENT_FIELDS          = 11        ; parallel arrays; see ram_world.s
ENT_FREE            = $FF       ; ent_def of an empty slot

; WHO IS ASKING tile_occupied, when the asker is the player.
;
; The query excludes its caller so that an entity is not blocked by itself,
; and the caller is named by slot index. The player has no slot -- it is
; deliberately not in the entity table -- so it needs a sentinel, and it must
; be a value no real slot can take.
;
; $FE, NOT $FF. ENT_FREE is reserved exclusively for an empty slot
; (CLAUDE.md section 10a) and reusing it here would make "no slot is excluded"
; and "the player is excluded" the same value, which are different questions.
ENT_SELF_PLAYER     = $FE

; ent_flags bits. ACTIVE and SOLID are owned by the simulation and persist;
; VISIBLE and DRAWN are recomputed every frame by ent_draw_all and must never
; be read as though they described anything but the last composed frame.
ENT_F_ACTIVE        = $80
ENT_F_SOLID         = $40
ENT_F_VISIBLE       = $20
ENT_F_DRAWN         = $10

; Behaviour types. Synthetic, which section 8 explicitly permits: the purpose
; is to cost the engine's per-entity work, not to act like a character.
ENT_BEH_STILL       = 0         ; stands, no animation at all
ENT_BEH_ANIM        = 1         ; stands and animates
ENT_BEH_PACE        = 2         ; walks back and forth, HORIZONTALLY
ENT_BEH_PACE_V      = 3         ; walks back and forth, VERTICALLY
ENT_BEH_COUNT       = 4

; 008-C.1 added ENT_BEH_PACE_V because ENT_BEH_PACE can only ever move
; horizontally: it forces the first step to DIR_LEFT and thereafter flips bit
; 0, which keeps a facing in {LEFT, RIGHT} forever. So no benchmark entity
; could move north or south, and section 5 requires all four directions.

; A definition record in ROM. Assignment 008 section 7 asks that immutable
; ROM-backed definitions be distinguished from mutable RAM-backed state; this
; is the ROM half, and nothing in it is ever copied into RAM.
ENT_DEF_BYTES       = 6
ENT_DEF_MT_X        = 0
ENT_DEF_MT_Y        = 1
ENT_DEF_BEH         = 2
ENT_DEF_FRAMES      = 3         ; index of the frame table; 0 is the player set
ENT_DEF_FLAGS       = 4         ; the persistent ent_flags bits
ENT_DEF_INTERACT    = 5         ; interaction id, reserved for M1-D.4

; How far outside the screen an entity may be and still be worth drawing. A
; 16x16 metasprite is visible while its left edge is in -15..255, so the
; visibility test accepts a signed screen position in that range and lets
; ms_draw_16x16_at clip the individual quadrants.
ENT_MARGIN          = 16

; The benchmark population cycle. Assignment 008 section 8 lists the workloads;
; these are those plus the two crowded-scanline arrangements section 9 asks
; for, in the order SELECT steps through them.
ENT_BENCH_STATES    = 10    ; 8 cycling populations, the 008-B
                            ; eight-active/three-rendered STATIONARY
                            ; resource fixture, and 008-C.1's MOVING
                            ; equivalent

; ---- the shared VRAM update queue's command flags -------------------------
; Declared here rather than included from engine.inc, which also declares the
; diagnostic application's forty variables. Q_VERTICAL is what makes a tile
; COLUMN affordable: PPUCTRL bit 2 switches the VRAM address increment from
; +1 to +32, so a run of rows costs one address setup instead of thirty.
Q_VERTICAL          = $80
Q_FILL              = $40
Q_BUDGET_BYTES      = 96        ; the M0 diagnostic budget. NOT used here.
Q_CMD_HEADER        = 4         ; count, flags, address high, address low

; A FILL'S QUEUE OCCUPANCY: the header plus the one value byte. **5, not 6.**
; 018-A §3. `queue_write_fill` writes those five and advances `ppubuf_len` by
; five; the sixth byte it writes is the terminator, which lands PAST
; `ppubuf_len` and is overwritten by the next command, so it is never charged
; -- the same reason a byte run costs its payload plus Q_CMD_HEADER and not
; plus five. A budget check of 6 refused a fill at `ppubuf_len` = 79 that the
; 84-byte budget could take. `queue_write_fill`'s own `adc #6` is NOT this
; number: it is a 256-byte overflow guard, it trips at 250, and it is shared
; with the diagnostic ROM.
Q_FILL_BYTES        = Q_CMD_HEADER + 1

; ---- the RE-DERIVED production vertical-blank budget -----------------------
; Assignment 007 section 13 requires this be re-derived by measurement rather
; than inherited, because the M0 figure of 96 was derived against a vertical
; blank with nothing else in it and OAM DMA now occupies part of one.
;
; WHAT WAS MEASURED, and what the first attempt at it got wrong. Timing the
; WHOLE NMI gives 1,276 + 15.9 x queue_bytes cycles, which at 59 bytes is 2,217
; of the 2,273 available and looks like a 56-cycle margin. That is the wrong
; interval. The handler's last PPU register write is the second PPUSCROLL
; store; input_poll, apu_tick and the frame counters come after it and touch no
; PPU register, so they may legitimately run once rendering has resumed -- they
; need only finish before the next NMI, 29,780 cycles later. Timing entry to
; the final scroll write instead, over 697 frames of streaming in all four
; directions on the 16-screen map:
;
;     vblank-critical cycles = 671 + 15.88 x queue_bytes      (10 points, R~1)
;
; The 671 is OAM DMA (513) plus 158 of register save, PPUMASK, PPUCTRL, the
; $2006 latch reset and the two scroll writes. The 15.88 is per QUEUE byte,
; header bytes included, which is the unit the budget is expressed in.
;
; THE CEILING. 2,273 cycles of NTSC vertical blank, less 13 for the interrupt
; the measurement cannot see (7 for the NMI sequence, up to 6 for the in-flight
; instruction to retire), less the 671 fixed, leaves 1,589 cycles -- exactly
; 100 queue bytes at zero margin.
;
; THE BUDGET. 80, which is what the worst single crossing needs plus room.
;
; A streamed tile COLUMN is the expensive case, and it costs more than the
; naive count:
;   * COL_TILE_ROWS tile bytes, using the +32 increment;
;   * but up to TWO commands, not one, because a column that straddles the
;     physical nametable boundary at row 30 or the ring wrap at row 60 is cut
;     into two runs -- 2 x Q_CMD_HEADER;
;   * plus up to NINE attribute bytes -- not eight -- which are 8 apart in the
;     attribute table and so cannot share a command. One command each:
;     9 x (Q_CMD_HEADER + 1) = 45.
; Total 84.
;
; WHY NINE AND NOT EIGHT. A column's 16 quadrant rows occupy 8 attribute bytes
; only when the camera's top tile row is a multiple of four. The byte
; boundaries are fixed in VRAM at every fourth tile row; the camera's top row
; is wherever the player left it, so three times in four the 31 rows reach into
; a ninth byte row. Assuming eight was a real defect, not a rounding error:
; see the header comment on stream_attr_quadrants.
;
; A streamed ROW is cheaper at 48: one 36-byte command for 32 tiles -- a row
; never straddles a boundary -- and its 8 attribute bytes ARE contiguous, so
; they travel as a single 12-byte command. That figure is not derived, it is
; the measured peak for downward travel, and it agrees exactly.
;
; Measured peak occupancy on the demonstration map is 59; the 84 is the bound,
; reached only where all nine of a column's attribute bytes change at once.
;
;     84 bytes -> 671 + 13 + 1,334 = 2,018 cycles = 88.8% of vertical blank
;     margin                       =   255 cycles = 11.2%
;     59 bytes (measured peak)     = 1,608 cycles = 70.7%, margin 29.3%
;
; So the production budget is LOWER than M0's 96 -- not because 96 overran, but
; because 96 would leave 65 cycles, and 65 cycles is not a margin anyone can
; document. 84 admits every line the streamer can be asked to write, in one
; frame, with a ninth of the vertical blank still unused at the bound and
; nearly a third unused at the measured peak.
;
; ENFORCED by stream_queue_bytes, which refuses any command that would carry
; ppubuf_len past this and counts the refusal in str_overflow. The queue's own
; 256-byte capacity does not protect the budget.
COL_TILE_ROWS       = 31        ; NT_ROWS + 1: a non-zero fine Y scroll exposes
                                ; a partial 31st row at the bottom of the screen
Q_BUDGET_WORLD      = 84
COL_ATTR_BYTES      = 9         ; see above: 8 only when cam_trow mod 4 = 0
Q_WORST_COLUMN      = COL_TILE_ROWS + 2 * Q_CMD_HEADER + COL_ATTR_BYTES * (Q_CMD_HEADER + 1)
Q_WORST_ROW         = VNT_COLS + Q_CMD_HEADER + 8 + Q_CMD_HEADER
.assert Q_WORST_COLUMN <= Q_BUDGET_WORLD, error, "a tile column no longer fits the production VRAM budget in one frame"
.assert Q_WORST_ROW <= Q_BUDGET_WORLD, error, "a tile row no longer fits the production VRAM budget in one frame"
.assert Q_BUDGET_WORLD <= 100, error, "production VRAM budget exceeds the measured vertical-blank ceiling"

; CHR registers for the sprite pattern table. The MMC3's R2-R5 are 1 KiB each
; and fill PPU $1000-$1FFF; the player set is in CHR unit SPR_CHR_UNIT, which
; the asset pipeline generates.
MMC3_CHR_SPR_R2     = 2
MMC3_CHR_SPR_R3     = 3
MMC3_CHR_SPR_R4     = 4
MMC3_CHR_SPR_R5     = 5

.endif
