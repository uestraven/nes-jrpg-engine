wrote evidence/m2e-overlay/ld65_symbol_reconciliation.txt: 224 exported RAM symbols, 223 reconciled, 0 mismatches
wrote evidence/m2e-overlay/ram_ledger.csv: 224 declarations

224 declarations, verified against ld65's exports

| symbol | range | bytes | segment | group | class | overlay | NMI |
|---|---|--:|---|---|---|---|---|
| `frame_count` | $0000-$0001 | 2 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `nmi_count` | $0002 | 1 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `nmi_ready` | $0003 | 1 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `missed_count` | $0004-$0005 | 2 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `idle_lo` | $0006 | 1 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `idle_hi` | $0007 | 1 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `spare_lo` | $0008 | 1 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `spare_hi` | $0009 | 1 | ZEROPAGE | frame scheduler | shared | no | NMI |
| `ppu_ctrl` | $000A | 1 | ZEROPAGE | PPU shadow | shared | no | NMI |
| `ppu_mask` | $000B | 1 | ZEROPAGE | PPU shadow | shared | no | NMI |
| `scroll_x` | $000C | 1 | ZEROPAGE | PPU shadow | shared | no | NMI |
| `scroll_y` | $000D | 1 | ZEROPAGE | PPU shadow | shared | no | NMI |
| `ppubuf_len` | $000E | 1 | ZEROPAGE | PPU shadow | shared | no | NMI |
| `oam_dirty` | $000F | 1 | ZEROPAGE | PPU shadow | shared | no | NMI |
| `band_on` | $0010 | 1 | ZEROPAGE | PPU shadow | shared | no | NMI |
| `pad1` | $0011 | 1 | ZEROPAGE | controller | shared | no | NMI |
| `pad1_prev` | $0012 | 1 | ZEROPAGE | controller | shared | no | NMI |
| `pad1_new` | $0013 | 1 | ZEROPAGE | controller | shared | no | NMI |
| `pad2` | $0014 | 1 | ZEROPAGE | controller | shared | no | NMI |
| `pad2_prev` | $0015 | 1 | ZEROPAGE | controller | shared | no | NMI |
| `pad2_new` | $0016 | 1 | ZEROPAGE | controller | shared | no | NMI |
| `mmc3_select` | $0017 | 1 | ZEROPAGE | MMC3 shadow | shared | no | main |
| `mmc3_mirror` | $0018 | 1 | ZEROPAGE | MMC3 shadow | shared | no | main |
| `mmc3_ram_prot` | $0019 | 1 | ZEROPAGE | MMC3 shadow | shared | no | main |
| `mmc3_banks` | $001A-$0021 | 8 | ZEROPAGE | MMC3 shadow | shared | no | main |
| `ptr` | $0022-$0023 | 2 | ZEROPAGE | main-thread scratch | shared | no | NMI |
| `tmp0` | $0024 | 1 | ZEROPAGE | main-thread scratch | shared | no | NMI |
| `tmp1` | $0025 | 1 | ZEROPAGE | main-thread scratch | shared | no | NMI |
| `tmp2` | $0026 | 1 | ZEROPAGE | main-thread scratch | shared | no | NMI |
| `tmp3` | $0027 | 1 | ZEROPAGE | main-thread scratch | shared | no | NMI |
| `tmp4` | $0028 | 1 | ZEROPAGE | main-thread scratch | shared | no | NMI |
| `tmp5` | $0029 | 1 | ZEROPAGE | main-thread scratch | shared | no | main |
| `tmp6` | $002A | 1 | ZEROPAGE | main-thread scratch | shared | no | main |
| `tmp7` | $002B | 1 | ZEROPAGE | main-thread scratch | shared | no | main |
| `cnt0` | $002C | 1 | ZEROPAGE | main-thread scratch | shared | no | main |
| `cnt1` | $002D | 1 | ZEROPAGE | main-thread scratch | shared | no | main |
| `nmi_tmp0` | $002E | 1 | ZEROPAGE | NMI scratch | shared | no | NMI |
| `nmi_tmp1` | $002F | 1 | ZEROPAGE | NMI scratch | shared | no | NMI |
| `nmi_tmp2` | $0030 | 1 | ZEROPAGE | NMI scratch | shared | no | NMI |
| `nmi_tmp3` | $0031 | 1 | ZEROPAGE | NMI scratch | shared | no | NMI |
| `map_id` | $0032 | 1 | ZEROPAGE | loaded-map cache | exploration | no | main |
| `map_width` | $0033 | 1 | ZEROPAGE | loaded-map cache | exploration | no | main |
| `map_height` | $0034 | 1 | ZEROPAGE | loaded-map cache | exploration | no | main |
| `map_palette` | $0035 | 1 | ZEROPAGE | loaded-map cache | exploration | no | main |
| `map_rows_ptr` | $0036-$0037 | 2 | ZEROPAGE | loaded-map cache | exploration | no | main |
| `map_trans_ptr` | $0038-$0039 | 2 | ZEROPAGE | loaded-map cache | exploration | no | main |
| `map_trans_count` | $003A | 1 | ZEROPAGE | loaded-map cache | exploration | no | main |
| `map_npc_ptr` | $003B-$003C | 2 | ZEROPAGE | loaded-map NPC list | exploration | no | main |
| `map_npc_count` | $003D | 1 | ZEROPAGE | loaded-map NPC list | exploration | no | main |
| `view_mt_x` | $003E | 1 | ZEROPAGE | viewport origin | exploration | no | main |
| `view_mt_y` | $003F | 1 | ZEROPAGE | viewport origin | exploration | no | main |
| `map_init_mt_x` | $0040 | 1 | ZEROPAGE | authored spawn | exploration | no | main |
| `map_init_mt_y` | $0041 | 1 | ZEROPAGE | authored spawn | exploration | no | main |
| `row_ptr` | $0042-$0043 | 2 | ZEROPAGE | renderer scratch | exploration | no | main |
| `mt_index` | $0044 | 1 | ZEROPAGE | renderer scratch | exploration | no | main |
| `rend_row` | $0045 | 1 | ZEROPAGE | renderer scratch | exploration | no | main |
| `rend_col` | $0046 | 1 | ZEROPAGE | renderer scratch | exploration | no | main |
| `vram_hi` | $0047 | 1 | ZEROPAGE | renderer scratch | exploration | no | main |
| `vram_lo` | $0048 | 1 | ZEROPAGE | renderer scratch | exploration | no | main |
| `demo_map` | $0049 | 1 | ZEROPAGE | demonstration state | persistent | no | main |
| `demo_region` | $004A | 1 | ZEROPAGE | demonstration state | persistent | no | main |
| `demo_redraw` | $004B | 1 | ZEROPAGE | demonstration state | persistent | no | main |
| `demo_errors` | $004C-$004D | 2 | ZEROPAGE | demonstration state | persistent | no | main |
| `player_mt_x` | $004E | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_mt_y` | $004F | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_off_x` | $0050 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_off_y` | $0051 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_dir` | $0052 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_step` | $0053 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_move_dir` | $0054 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_pose` | $0055 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_walk` | $0056 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_buffer` | $0057 | 1 | ZEROPAGE | player entity | persistent | no | main |
| `player_blocked` | $0058-$0059 | 2 | ZEROPAGE | player entity | persistent | no | main |
| `str_cam_col` | $005A-$005B | 2 | ZEROPAGE | row-path coordinate hoist | exploration | no | main |
| `str_cam_row` | $005C-$005D | 2 | ZEROPAGE | row-path coordinate hoist | exploration | no | main |
| `str_cam_valid` | $005E | 1 | ZEROPAGE | row-path coordinate hoist | exploration | no | main |
| `ms_count` | $005F | 1 | ZEROPAGE | metasprite cursor | shared | no | main |
| `ms_prev` | $0060 | 1 | ZEROPAGE | metasprite cursor | shared | no | main |
| `ms_px` | $0061 | 1 | ZEROPAGE | metasprite cursor | shared | no | main |
| `ms_px_hi` | $0062 | 1 | ZEROPAGE | metasprite cursor | shared | no | main |
| `ms_py` | $0063 | 1 | ZEROPAGE | metasprite cursor | shared | no | main |
| `ms_py_hi` | $0064 | 1 | ZEROPAGE | metasprite cursor | shared | no | main |
| `ent_count` | $0065 | 1 | ZEROPAGE | entity counters | exploration | no | main |
| `ent_visible` | $0066 | 1 | ZEROPAGE | entity counters | exploration | no | main |
| `ent_drawn` | $0067 | 1 | ZEROPAGE | entity counters | exploration | no | main |
| `ent_refused` | $0068 | 1 | ZEROPAGE | entity counters | exploration | no | main |
| `ent_state` | $0069 | 1 | ZEROPAGE | entity counters | exploration | no | main |
| `npc_refused` | $006A | 1 | ZEROPAGE | NPC instrumentation | exploration | no | main |
| `npc_tier2` | $006B | 1 | ZEROPAGE | activation tier | exploration | no | main |
| `cam_x` | $006C-$006D | 2 | ZEROPAGE | camera | exploration | no | main |
| `cam_y` | $006E-$006F | 2 | ZEROPAGE | camera | exploration | no | main |
| `cam_shown_x` | $0070-$0071 | 2 | ZEROPAGE | camera | exploration | no | main |
| `cam_shown_y` | $0072-$0073 | 2 | ZEROPAGE | camera | exploration | no | main |
| `cam_max_x` | $0074-$0075 | 2 | ZEROPAGE | camera | exploration | no | main |
| `cam_max_y` | $0076-$0077 | 2 | ZEROPAGE | camera | exploration | no | main |
| `str_col` | $0078-$0079 | 2 | ZEROPAGE | streaming cursors | exploration | no | main |
| `str_row` | $007A-$007B | 2 | ZEROPAGE | streaming cursors | exploration | no | main |
| `str_attr_phase` | $007C | 1 | ZEROPAGE | streaming cursors | exploration | no | main |
| `str_tmp0` | $007D | 1 | ZEROPAGE | streamer scratch | exploration | no | main |
| `str_tmp1` | $007E | 1 | ZEROPAGE | streamer scratch | exploration | no | main |
| `str_tmp2` | $007F | 1 | ZEROPAGE | streamer scratch | exploration | no | main |
| `str_tmp3` | $0080 | 1 | ZEROPAGE | streamer scratch | exploration | no | main |
| `cam_tcol` | $0081-$0082 | 2 | ZEROPAGE | streaming camera tile position | exploration | no | main |
| `cam_trow` | $0083-$0084 | 2 | ZEROPAGE | streaming camera tile position | exploration | no | main |
| `str_i` | $0085 | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_vcol` | $0086 | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_sel` | $0087 | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_dir` | $0088 | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_sel_pal` | $0089 | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_row_phys` | $008A | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_keep` | $008B | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_winbase` | $008C | 1 | ZEROPAGE | streaming loop state | exploration | no | main |
| `str_qbyte` | $008D | 1 | ZEROPAGE | attribute byte grouping | exploration | no | main |
| `str_qnew` | $008E | 1 | ZEROPAGE | attribute byte grouping | exploration | no | main |
| `str_failed` | $008F | 1 | ZEROPAGE | line refusal flag | exploration | no | main |
| `str_partcol` | $0090 | 1 | ZEROPAGE | contested quadrant partner | exploration | no | main |
| `str_stagedali` | $0091 | 1 | ZEROPAGE | contested quadrant partner | exploration | no | main |
| `str_partpal` | $0092 | 1 | ZEROPAGE | contested quadrant partner | exploration | no | main |
| `str_usepart` | $0093 | 1 | ZEROPAGE | quadrant ownership | exploration | no | main |
| `str_ownnow` | $0094 | 1 | ZEROPAGE | quadrant ownership | exploration | no | main |
| `str_staged` | $0095 | 1 | ZEROPAGE | quadrant ownership | exploration | no | main |
| `str_switched` | $0096 | 1 | ZEROPAGE | quadrant ownership | exploration | no | main |
| `str_mtrow` | $0097-$0098 | 2 | ZEROPAGE | column staging cache | exploration | no | main |
| `str_mtidx` | $0099 | 1 | ZEROPAGE | column staging cache | exploration | no | main |
| `str_mtpal` | $009A | 1 | ZEROPAGE | column staging cache | exploration | no | main |
| `str_overflow` | $009B-$009C | 2 | ZEROPAGE | streaming instrumentation | exploration | no | main |
| `str_cols` | $009D-$009E | 2 | ZEROPAGE | streaming instrumentation | exploration | no | main |
| `str_rows` | $009F-$00A0 | 2 | ZEROPAGE | streaming instrumentation | exploration | no | main |
| `str_attrs` | $00A1-$00A2 | 2 | ZEROPAGE | streaming instrumentation | exploration | no | main |
| `str_skipped` | $00A3-$00A4 | 2 | ZEROPAGE | streaming instrumentation | exploration | no | main |
| `str_qpeak` | $00A5 | 1 | ZEROPAGE | streaming instrumentation | exploration | no | main |
| `oam_buffer` | $0200-$02FF | 256 | OAM | OAM shadow | shared | no | NMI |
| `ppu_queue` | $0300-$03FF | 256 | PPUQUEUE | PPU update queue | shared | no | NMI |
| `row_buf_top` | $0400-$041F | 32 | BSS | row decode buffer | exploration | yes | main |
| `row_buf_bot` | $0420-$043F | 32 | BSS | row decode buffer | exploration | yes | main |
| `attr_buf` | $0440-$047F | 64 | BSS | full-scene attribute buffer | exploration | yes | main |
| `scene_tmp` | $0480-$048F | 16 | BSS | scene-load scratch | exploration | yes | main |
| `occ_queries` | $0490-$0491 | 2 | BSS | occupancy instrumentation | exploration | no | main |
| `occ_src_refuse` | $0492-$0493 | 2 | BSS | occupancy instrumentation | exploration | no | main |
| `occ_dst_refuse` | $0494-$0495 | 2 | BSS | occupancy instrumentation | exploration | no | main |
| `occ_mover_seen` | $0496-$0497 | 2 | BSS | occupancy instrumentation | exploration | no | main |
| `occ_player_blk` | $0498-$0499 | 2 | BSS | occupancy instrumentation | exploration | no | main |
| `occ_npc_blk` | $049A-$049B | 2 | BSS | occupancy instrumentation | exploration | no | main |
| `act_result` | $049C | 1 | BSS | interaction dispatch | exploration | no | main |
| `act_def` | $049D | 1 | BSS | interaction dispatch | exploration | no | main |
| `act_id` | $049E | 1 | BSS | interaction dispatch | exploration | no | main |
| `act_map` | $049F | 1 | BSS | interaction dispatch | exploration | no | main |
| `act_flash` | $04A0 | 1 | BSS | interaction dispatch | exploration | no | main |
| `act_pending` | $04A1 | 1 | BSS | interaction dispatch | exploration | no | main |
| `attr_shadow` | $04A2-$0521 | 128 | BSS | attribute shadow | exploration | yes | main |
| `attr_mirror` | $0522-$05A1 | 128 | BSS | attribute mirror | exploration | yes | main |
| `attr_stage` | $05A2-$05B1 | 16 | BSS | attribute staging | exploration | yes | main |
| `attr_stage_part` | $05B2-$05C1 | 16 | BSS | attribute staging, partner | exploration | yes | main |
| `ent_def` | $05C2-$05C9 | 8 | BSS | entity table | exploration | no | main |
| `ent_mt_x` | $05CA-$05D1 | 8 | BSS | entity table | exploration | no | main |
| `ent_mt_y` | $05D2-$05D9 | 8 | BSS | entity table | exploration | no | main |
| `ent_off_x` | $05DA-$05E1 | 8 | BSS | entity table | exploration | no | main |
| `ent_off_y` | $05E2-$05E9 | 8 | BSS | entity table | exploration | no | main |
| `ent_dir` | $05EA-$05F1 | 8 | BSS | entity table | exploration | no | main |
| `ent_step` | $05F2-$05F9 | 8 | BSS | entity table | exploration | no | main |
| `ent_pose` | $05FA-$0601 | 8 | BSS | entity table | exploration | no | main |
| `ent_walk` | $0602-$0609 | 8 | BSS | entity table | exploration | no | main |
| `ent_flags` | $060A-$0611 | 8 | BSS | entity table | exploration | no | main |
| `ent_timer` | $0612-$0619 | 8 | BSS | entity table | exploration | no | main |
| `ent_beh` | $061A-$0621 | 8 | BSS | entity table | exploration | no | main |
| `entry_valid` | $0622 | 1 | BSS | arrival record | persistent | no | main |
| `entry_mt_x` | $0623 | 1 | BSS | arrival record | persistent | no | main |
| `entry_mt_y` | $0624 | 1 | BSS | arrival record | persistent | no | main |
| `entry_dir` | $0625 | 1 | BSS | arrival record | persistent | no | main |
| `trans_sup_valid` | $0626 | 1 | BSS | transition suppression | persistent | no | main |
| `trans_sup_x` | $0627 | 1 | BSS | transition suppression | persistent | no | main |
| `trans_sup_y` | $0628 | 1 | BSS | transition suppression | persistent | no | main |
| `trans_pending` | $0629 | 1 | BSS | transition request | persistent | no | main |
| `player_arrived` | $062A | 1 | BSS | step-completion flag | exploration | no | main |
| `fade_level` | $062B | 1 | BSS | fade state | shared | no | main |
| `fade_buf` | $062C-$062F | 4 | BSS | fade palette staging | shared | no | main |
| `fade_refused` | $0630 | 1 | BSS | fade instrumentation | shared | no | main |
| `trans_was_walk` | $0631 | 1 | BSS | walked-transition flag | persistent | no | main |
| `audio_channel` | $0632 | 1 | BSS | APU driver | shared | no | NMI |
| `audio_playing` | $0633 | 1 | BSS | APU driver | shared | no | NMI |
| `audio_timer` | $0634 | 1 | BSS | APU driver | shared | no | NMI |
| `audio_step` | $0635 | 1 | BSS | APU driver | shared | no | NMI |
| `enabled_mask` | $0636 | 1 | BSS | APU driver | shared | no | NMI |
| `far_bank` | $0637 | 1 | BSS | far-call ABI | shared | no | main |
| `far_addr` | $0638-$0639 | 2 | BSS | far-call ABI | shared | no | main |
| `far_retv` | $063A | 1 | BSS | far-call ABI | shared | no | main |
| `wtext_buf` | $063B-$064A | 16 | BSS | text renderer | shared | no | main |
| `wtext_refused` | $064B | 1 | BSS | text renderer | shared | no | main |
| `wtext_bad` | $064C | 1 | BSS | text renderer | shared | no | main |
| `pty_id` | $064D-$0650 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_level` | $0651-$0654 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_atk` | $0655-$0658 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_def` | $0659-$065C | 4 | BSS | persistent party state | persistent | no | main |
| `pty_agi` | $065D-$0660 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_mag` | $0661-$0664 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_eq_wep` | $0665-$0668 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_eq_arm` | $0669-$066C | 4 | BSS | persistent party state | persistent | no | main |
| `pty_eq_acc` | $066D-$0670 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_status` | $0671-$0674 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_xp_lo` | $0675-$0678 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_xp_hi` | $0679-$067C | 4 | BSS | persistent party state | persistent | no | main |
| `pty_hp_lo` | $067D-$0680 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_hp_hi` | $0681-$0684 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_hpmax_lo` | $0685-$0688 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_hpmax_hi` | $0689-$068C | 4 | BSS | persistent party state | persistent | no | main |
| `pty_mp_lo` | $068D-$0690 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_mp_hi` | $0691-$0694 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_mpmax_lo` | $0695-$0698 | 4 | BSS | persistent party state | persistent | no | main |
| `pty_mpmax_hi` | $0699-$069C | 4 | BSS | persistent party state | persistent | no | main |
| `pty_bad` | $069D | 1 | BSS | persistent party state | persistent | no | main |
| `bt_phase` | $069E | 1 | BSS | battle scene state | battle | no | main |
| `bt_actor` | $069F | 1 | BSS | battle scene state | battle | no | main |
| `bt_cmd` | $06A0 | 1 | BSS | battle scene state | battle | no | main |
| `bt_sub` | $06A1 | 1 | BSS | battle scene state | battle | no | main |
| `bt_target` | $06A2 | 1 | BSS | battle scene state | battle | no | main |
| `bt_flags` | $06A3 | 1 | BSS | battle scene state | battle | no | main |
| `bt_timer` | $06A4 | 1 | BSS | battle scene state | battle | no | main |
| `bt_msg` | $06A5 | 1 | BSS | battle scene state | battle | no | main |
| `bt_sel` | $06A6 | 1 | BSS | battle scene state | battle | no | main |
| `bt_adv` | $06A7 | 1 | BSS | battle scene state | battle | no | main |
| `bt_pose` | $06A8-$06AB | 4 | BSS | battle scene state | battle | no | main |
| `bt_mark` | $06AC | 1 | BSS | battle scene state | battle | no | main |
| `bt_ehit` | $06AD | 1 | BSS | battle scene state | battle | no | main |

### Totals

* ZEROPAGE: 166 bytes
* OAM: 256 bytes
* PPUQUEUE: 256 bytes
* BSS: 686 bytes
* declared total: 1364 bytes
* stack page (reserved, never storage): 256 bytes
* committed: 1620 bytes
* unallocated: 428 bytes

* marked overlay-eligible: 432 bytes

### By class

* exploration: 640 bytes
* shared: 601 bytes
* persistent: 107 bytes
* battle: 16 bytes
