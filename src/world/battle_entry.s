; -----------------------------------------------------------------------------
; battle_entry.s -- the battle scene's lifecycle, in a FIXED bank.
;
; M2-D, assignment 020 §4 and §5. This is the only caller of `src/world/
; battle.s`, which lives in a switchable bank; everything here runs from bank
; 63 and is therefore always mapped, which is what lets it change the bank
; under the scene and take it away again.
;
; -----------------------------------------------------------------------------
; WHY THE LIFECYCLE IS HERE AND NOT THERE
;
; §4: the battle scene must not run concurrently with exploration simulation.
; The strongest form of that is a SEPARATE LOOP -- `battle_enter` does not
; return until the battle is over, and while it is running none of
; `player_update`, `ent_update_all`, `camera_update`, `stream_update`,
; `interact_update` or `water_tick` is called at all. Not suspended by a
; flag: not called.
;
; `stream_update` is the one that matters most. The streamer owns
; `$2000-$23BF` and queues terrain from the loaded map; a single column
; crossing would punch exploration tiles through the battlefield. A guard
; could be forgotten, a loop that never calls it cannot be.
;
; -----------------------------------------------------------------------------
; ONE FAR CALL PER FRAME, AND NO NESTING
;
; `battle_frame` makes exactly one `far_call` per frame, at the scene level,
; which is the cadence `BANKED_EXECUTION.md` qualifies. The scene body calls
; fixed-bank services with ordinary `jsr` and **never calls `far_call`
; itself** -- §4 forbids nested far calls and nesting is designed safe but
; NOT QUALIFIED. `HostBattleSceneContract`'s
; `test_the_scene_body_never_makes_a_far_call` asserts battle.s names no
; far-call symbol. (The name here was `HostBattleBankDiscipline`, which has
; never existed; corrected under 021-B §10 after verifying the real class.)
;
; A caller pays 149 cycles for a far call. During a battle that is affordable
; for a reason worth stating: the 4,500-cycle future-system reservation
; exists for work the exploration loop does, and the exploration loop is not
; running. M2D_REPORT.md measures the battle frame rather than assuming it.
;
; -----------------------------------------------------------------------------
; RETURN COSTS NO RAM, AND THAT IS THE DESIGN
;
; The scene writes no exploration variable, so `demo_map`, `player_mt_x`,
; `player_mt_y` and `player_dir` are intact when it exits. Return copies them
; into the EXISTING `entry_*` arrival record and asks for a scene load:
; `player_init` consumes it and places the player exactly there, `camera_init`
; DERIVES the camera from the player, and `player_init` ARMS `trans_sup_*` at
; the arrival tile -- so the camera and the transition suppression §5 asks
; about both come free from reusing the qualified arrival path.
;
; NPC RESTORATION IS THEREFORE A MAP RELOAD, which re-instantiates every NPC
; at its authored tile. That is exactly what a map transition already does,
; it is observable, and BATTLE_SCENE.md §3 records it rather than leaving it
; to be found.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_battle.inc"     ; CONSTANTS ONLY -- the tables belong to battle.s

.import bt_load, bt_update, bt_fade_apply

.segment "WORLD2"

; -----------------------------------------------------------------------------
; battle_enter -- run a whole battle, then restore exploration.
;
; DOES NOT RETURN UNTIL THE BATTLE IS OVER. Called from `handle_input` on the
; demonstration gesture, with `player_step == 0` already established by the
; caller -- §5 requires entry at a completed movement step, and a partially
; completed one has a committed source metatile and an uncommitted
; destination.
;
; Clobbers everything. Sets `demo_redraw` so the exploration loop reloads the
; scene on its next pass.
; -----------------------------------------------------------------------------
.proc battle_enter
        ; ---- the approved B2 fade, out ----
        ; §5 names it as the presentation baseline. The ramp is owner-approved
        ; and locked; this calls it and does not touch it.
        jsr fade_out

        ; ---- MAP THE BATTLE RESOURCE BANK INTO WINDOW B ----
        ; 022-B.2. It must happen HERE, before `battle_init_state`, because
        ; initialization is the FIRST thing that reads a relocated byte -- the
        ; 022-A assessment said "before composition", which is one step too
        ; late. The mapping is held through composition, the fade in, every
        ; interactive frame, every recomposition and the fade out;
        ; `battle_restore` puts WORLD_BANK_MAPS back.
        ;
        ; Window B held WORLD_BANK_MAPS until now and nothing in the battle
        ; reads a map: measured, 0 reads in $A000-$BFFF across entry,
        ; interactive frames and recomposition, against 1,155 in exploration
        ; as the discriminating control.
        lda #BATTLE_BANK_RES
        jsr mmc3_set_prg_b

        jsr battle_init_state       ; a known state, whatever the last battle left

        ; ---- M2-E OVERLAY QUALIFICATION HOOK. ABSENT FROM PRODUCTION ----
        ; `make overlay-fixture` defines OVERLAY_PROBE and links
        ; src/world/overlay_probe.s; every other build assembles this to
        ; nothing and never links the module. 021-B §5 requires the approved
        ; aliases be exercised by executed 6502 instructions from the BATTLE
        ; SIDE, and this is phase 4 of §4.4's lifecycle -- the battle has
        ; acquired the overlay and may initialise its working memory.
        ;
        ; `::` ON THE SYMBOL. ca65 resolves a bare name in a directive against
        ; the current scope, and this is inside `.proc battle_enter`; a bare
        ; `.ifdef OVERLAY_PROBE` would silently never fire. The same trap bit
        ; water.s, renderer.s and demo.s's three existing hooks.
        .ifdef ::OVERLAY_PROBE
        ; IMPORTED HERE, NOT DECLARED IN world.inc. The shared include is
        ; production source and must not name test-only symbols.
        .import ovp_init
        jsr ovp_init
        .endif

        jsr battle_compose          ; forced blank: build the whole scene

        ; ---- fade the BATTLE's palettes up, not the map's ----
        ; **NOT `fade_in`.** It walks the approved ramp calling `fade_apply`,
        ; which reads the loaded MAP's palettes -- so it replaced every
        ; battle palette with the overworld's and the interface text came out
        ; orange instead of white. The ramp is shared, the SOURCE is not.
        jsr battle_fade_in

loop:
        jsr wait_frame
        ; NO water_tick HERE, AND THAT IS DELIBERATE. It writes MMC3 R0, which
        ; is the register holding the battle background bank -- one call would
        ; swap the battlefield's artwork for the overworld's water frame. §4
        ; requires water animation suspended during battle and this is where
        ; that is true.
        ; ---- THE SCENE-LEVEL DISPATCH, ONE FAR CALL PER FRAME ----
        ;
        ; **CANDIDATE B, ADOPTED INTO PRODUCTION** -- assignment 022-C §6,
        ; Headquarters Executive decision of 2026-12-12. State-driven: the
        ; far-call target is DERIVED from what work actually exists, so there
        ; is no dispatcher state to fall out of step with the scene and no
        ; free-running alternation. **Presentation therefore runs on EVERY
        ; interactive frame**, which is what made Candidate A unacceptable:
        ; A dropped a press whenever two different buttons arrived on
        ; consecutive frames, and doubled the playback animation from 26
        ; frames to 58.
        ;
        ; **THE SYNTHETIC FOUR-FRAME RESOLVE WINDOW IS NOT ADOPTED** -- §6.3.
        ; It existed to make bank 5 execute during a qualification run, and
        ; M2-F.1 has no action resolution to put there. Bank 5 performs REAL
        ; work at battle entry (`battle_init_combat`, a non-interactive far
        ; call before composition) and nothing during interactive playback,
        ; so the accepted 26-frame presentation animation duration is restored
        ; exactly. §6.3 requires that change be reported rather than absorbed.
        ;
        ; Consequently this frame's dispatch is `battle_frame` every time
        ; during M2-F.1. That is the state-driven rule evaluating to
        ; "presentation" because no resolution work exists yet -- NOT a
        ; reversion to M2-D's unconditional call. When M2-F.3 introduces
        ; action resolution, the branch it needs is the one place this routine
        ; will change.
        jsr battle_frame
dispatched:

        ; ---- M2-E OVERLAY QUALIFICATION HOOK. ABSENT FROM PRODUCTION ----
        ; One write pass and one read pass over all 288 overlay bytes, with
        ; a different pattern each frame. AFTER `battle_frame`, so the scene's
        ; own work is never displaced and the probe cannot be mistaken for
        ; part of it; and inside the loop rather than once, because §5 asks
        ; for repeated exercise and §6.2 prescribes five patterns.
        .ifdef ::OVERLAY_PROBE
        .import ovp_tick
        jsr ovp_tick
        .endif

        lda bt_flags
        and #BT_F_REDRAW
        beq no_reload
        ; An environment or formation change needs a recomposition, which
        ; needs forced blank. Doing it here rather than inside the scene body
        ; is what keeps every direct PPU write in a blanked frame.
        ;
        ; **THE RECOMPOSITION RUNS WITH `BT_F_REDRAW` STILL SET, AND THE
        ; ORDER IS LOAD BEARING.** `battle_compose` calls `cb_initialize`,
        ; which reads that bit to tell a recomposition from a battle ENTRY --
        ; at entry `battle_init_state` has just zeroed `bt_flags`, so the bit
        ; is the discriminator and clearing it first would make every
        ; recomposition look like an entry and reinitialize the party
        ; mid-battle. The clear therefore happens AFTER, and this reordering
        ; costs zero bytes. 022-C interim review §1.
        jsr battle_compose
        lda bt_flags
        and #<~BT_F_REDRAW
        sta bt_flags
no_reload:

        lda bt_phase
        cmp #BT_PHASE_EXIT
        bne loop

        ; ---- leave ----
        ; **NOT `fade_out`, FOR THE SAME REASON ENTRY DOES NOT USE
        ; `fade_in`.** `fade_apply` reads `world_palettes` -- the loaded
        ; MAP's -- so the generic fade_out wrote darkened EXPLORATION
        ; palettes over the still-visible battlefield. Measured on
        ; `8f781b9`: on the first frame of the exit fade, background palette
        ; 1 went from the battle's `0F 21 30 18` to `0F 0F 01 21`, which is
        ; exploration's `0F 01 11 31` darkened one step. The battlefield
        ; visibly changed colour as it began to darken.
        ;
        ; Entry's `fade_out` is correct and stays: exploration is on screen
        ; there, so the map's palettes are the right source.
        jsr battle_fade_out
        jmp battle_restore
.endproc

; -----------------------------------------------------------------------------
; battle_compose -- forced blank, then let the scene build itself.
;
; INVARIANT 6 IS RESPECTED: there is no `wait_frame` between
; `ppu_render_off` and `ppu_render_on`. NMI is disabled in that window and
; nothing would ever release the wait.
;
; THE OAM FLUSH BEFORE UNBLANKING IS NOT OPTIONAL. `load_scene` learned this
; the hard way: without it the previous scene's sprites flash for one frame
; on every transition -- a defect the owner found by playing and that a whole
; round of automated qualification passed over, because the check sampled OAM
; one DMA too late. `OAM_DMA_NOW` is the one definition of the sequence and
; the NMI handler shares it.
; -----------------------------------------------------------------------------
.proc battle_compose
        jsr ppu_render_off

        ; Park every sprite BEFORE the DMA, so the flush publishes an empty
        ; OAM rather than the exploration frame's player and NPCs.
        jsr ms_init
        OAM_DMA_NOW

        ; ---- M2-F.1: ESTABLISH THE COMBATANT MODEL ----
        ; 022-C §11, §12.1 and the interim review §1 and §4. **ONE CALL SITE
        ; FOR BOTH CASES**, which is what keeps the fixed-bank cost at 21
        ; bytes: `battle_compose` is called from exactly two places -- once
        ; from `battle_enter` at entry and once from the loop on a requested
        ; recomposition -- and `cb_initialize` reads `bt_flags` to tell which
        ; it is. A second call site with a mode argument was costed at 28
        ; bytes and would have breached §5's 68-byte ceiling.
        ;
        ; **INSIDE FORCED BLANK, AFTER `ppu_render_off`, BEFORE THE SCENE IS
        ; BUILT.** Interim review §4 requires the replacement path's frames
        ; be classified rather than relabelled, and the MEASUREMENT is
        ; `tools/measure_combat_lifecycle.py` --
        ; `evidence/m2f1-combatant-state/lifecycle.txt`:
        ;
        ;   frame 0  interactive   the press
        ;   frame 1  BOUNDARY      rendering turned off mid-frame;
        ;                          `cb_initialize` entered with rendering OFF
        ;   frame 2  maintenance   rendering off for the whole frame; bt_load
        ;   frame 3  BOUNDARY      rendering turned back on
        ;   frame 4+ interactive
        ;
        ; **SO INITIALIZATION AND `bt_load` ARE IN DIFFERENT FRAMES**, and an
        ; earlier version of this comment said they shared one. They do not:
        ; `battle_compose` spans a frame boundary, so the initializer runs at
        ; the end of the boundary frame in which `ppu_render_off` took effect
        ; and `bt_load` runs in the maintenance frame after it. What the
        ; measurement does establish is the thing that matters -- rendering
        ; was OFF at the instruction `cb_initialize` was entered, and **no
        ; fully interactive frame carries any of the replacement**. 022-C §3
        ; required this comment be corrected rather than the trace
        ; reinterpreted.
        ;
        ; §12.1's ordering -- acquire the overlay, map the resource bank,
        ; establish state, THEN compose -- holds on both paths, because this
        ; precedes the `bt_load` call below.
        ;
        ; TWO SEQUENTIAL FAR CALLS, NEVER NESTED -- measured nesting peak 1
        ; across the whole trace, and a stack peak of 21 bytes of 256. This
        ; one returns before the `bt_load` one is set up; `far_bank` and
        ; `far_addr` are written again below, which is why the order of these
        ; two blocks is not interchangeable.
        ldy #0                  ; cb_entry service 0: recompose + initialize
        jsr battle_init_combat

        lda #BATTLE_BANK
        sta far_bank
        lda #<bt_load
        sta far_addr
        lda #>bt_load
        sta far_addr + 1
        jsr far_call

        ; The scene left scroll_x/scroll_y at zero; publish them, then unblank.
        lda #0
        sta scroll_x
        sta scroll_y

        ; **ppu_render_on TAKES THE MASK IN A**, and falling into it with A = 0
        ; is forced blank by another name. That is exactly what happened on
        ; the first run: the scene composed correctly -- the right tiles, the
        ; right text, the right sprites -- and the screen stayed black at fade
        ; level 0, which reads as a fade bug rather than a missing argument.
        ;
        ; PPUMASK_BG_LEFT IS SET HERE AND IS NOT IN THE EXPLORATION MASK, and
        ; the difference is deliberate. Exploration masks the leftmost eight
        ; background pixels because that is where the M1-C scrolling seam
        ; lives; the battle scene does not scroll, has no seam, and composes
        ; all thirty-two columns -- so masking the first one would hide
        ; authored battlefield.
        lda #(PPUMASK_BG_ON | PPUMASK_SPR_ON | PPUMASK_SPR_LEFT | PPUMASK_BG_LEFT)
        jmp ppu_render_on
.endproc

; -----------------------------------------------------------------------------
; battle_init_combat -- far call into bank 5 to establish the combatant model.
;
; M2-F.1, 022-C §11. **EIGHTEEN BYTES OF BANK 63 PLUS THE ONE THREE-BYTE
; `jsr` THAT REACHES IT = 21**, against §5's 68-byte ceiling for the whole
; milestone. Everything the initializer actually does is in bank 5, which has
; 8,192 free bytes and from which no code could execute at all before 022-A.
;
; NO ARGUMENTS, AND THAT IS THE CHEAP PART. The far-call ABI clobbers A and X
; before the callee runs, so a mode would have to travel in Y or in RAM;
; `cb_initialize` reads `bt_flags` instead, which the selector that caused the
; change has already written. A Y-mode variant was costed at 28 bytes --
; 18 here plus `ldy #mode` and `jsr` at each of two call sites -- which would
; have put the milestone at 70 of 68. Reading the flag that already exists is
; both cheaper and has one fewer place for two facts to disagree.
;
; `jmp far_call` AND NOT `jsr far_call` + `rts`: the trampoline's return
; value and flags are the caller's, and tail-calling saves three bytes and
; five bytes of stack.
; -----------------------------------------------------------------------------
.proc battle_init_combat
        lda #COMBAT_BANK
        sta far_bank
        ; **THE TRAMPOLINE NOW TARGETS `cb_entry`, NOT `cb_initialize`.**
        ; `cb_entry` dispatches on Y and reaches the initializer as its
        ; service 0, so ONE trampoline serves both the composition call and
        ; the per-frame scheduled call. A second trampoline would have cost
        ; 18 more fixed-bank bytes for nothing: Y survives `far_call`, so a
        ; service selector is free to the fixed bank.
        lda #<cb_entry
        sta far_addr
        lda #>cb_entry
        sta far_addr + 1
        jmp far_call
.endproc

; -----------------------------------------------------------------------------
; battle_frame -- one battle frame: the single far call, and nothing else.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; battle_fade_out -- walk the APPROVED B2 ramp DOWN with the BATTLE's
;                    palettes, so the battlefield darkens as itself.
;
; The exact mirror of `fade_out`: the same `fade_seq` table read in the same
; direction, one frame per entry, leaving `fade_level` at its darkest. What
; differs is only the palette SOURCE -- `bt_fade_apply` reads the battle's.
;
; IT LEAVES fade_level AT MAXIMUM, like `fade_out`, and the direct-load path
; in `demo.s` now clears it BEFORE installing the destination's palettes.
; That ordering is what makes the returned exploration frame visible.
; -----------------------------------------------------------------------------
.proc battle_fade_out
        lda #0
        sta cnt0
loop:
        ldx cnt0
        lda fade_seq, x
        sta fade_level
        jsr battle_apply_palettes
        jsr wait_frame
        inc cnt0
        lda cnt0
        cmp #FADE_FRAMES
        bcc loop
        lda #FADE_MAX_LEVEL
        sta fade_level
        rts
.endproc

; -----------------------------------------------------------------------------
; battle_fade_in -- walk the APPROVED B2 ramp with the BATTLE's palettes.
;
; The same `fade_seq` table `fade_in` walks, read in the same direction, one
; frame per entry -- so the battle fades up exactly as a map transition does.
; What differs is only which palettes get re-applied, and that is the whole
; point: `bt_fade_apply` lives in the battle bank and reads the battle's own.
;
; ONE FAR CALL PER RAMP STEP, twelve in all, sequential and never nested.
; -----------------------------------------------------------------------------
.proc battle_fade_in
        lda #FADE_FRAMES
        sta cnt0
loop:
        dec cnt0
        ldx cnt0
        lda fade_seq, x
        sta fade_level
        jsr battle_apply_palettes
        jsr wait_frame
        lda cnt0
        bne loop
        ; Full brightness, applied through the same path so the last frame of
        ; the fade is not a special case.
        lda #0
        sta fade_level
        jsr battle_apply_palettes
        jmp wait_frame
.endproc

; -----------------------------------------------------------------------------
; battle_apply_palettes -- one far call to the scene's palette re-apply.
; -----------------------------------------------------------------------------
.proc battle_apply_palettes
        lda #BATTLE_BANK
        sta far_bank
        lda #<bt_fade_apply
        sta far_addr
        lda #>bt_fade_apply
        sta far_addr + 1
        jmp far_call
.endproc

.proc battle_frame
        lda #BATTLE_BANK
        sta far_bank
        lda #<bt_update
        sta far_addr
        lda #>bt_update
        sta far_addr + 1
        jsr far_call            ; was `jmp`: a second call may follow

        ; ---- THE CONDITIONAL SCHEDULER DISPATCH ----
        ; One comparison and no new flag. Stage ACTIVE ($4x) means the
        ; inherited presentation owns the frame, so bank 5 is not entered at
        ; all and the frame pays one far call rather than two.
        ;
        ; **THE TWO CALLS ARE SEQUENTIAL AND NEVER NESTED** -- `far_call`
        ; returns before the second is set up, which is what keeps 022-B §4's
        ; prohibition on nesting intact with two callees per frame.
        ; ---- 023-C.2 INCREMENT A: THE COLLAPSED DISPATCHER ----
        ; **BANK 5 IS NOT ENTERED WHILE THE STAGE IS ACTIVE, AND THAT IS
        ; PRECISELY WHEN A RESOLVER HAS WORK.** The hazard is not theoretical:
        ; `combat_sched.s` records 022-E measuring 200 battle frames stuck at
        ; stage $41 because a service placed here could never run. A resolver
        ; cannot take 022-E's escape of moving to bank 4, because the addendum
        ; §1.9 forbids the presentation writing any `cb_*` field.
        ;
        ; So the condition gains ONE test: enter bank 5 while ACTIVE when an
        ; action is pending. `act_stage` is the existing overlay byte and
        ; ACT_STAGE_IDLE is zero, so the test is `lda` + `beq`.
        ;
        ; **Y STAYS #1.** The collapsed form adds no service selector --
        ; `cb_schedule` routes on `act_stage` itself, in the switchable bank
        ; where a byte is abundant, which is what gives resolution priority
        ; over ordinary scheduling by ORDERING rather than by a flag.
        ;
        ; FIXED-BANK COST: five bytes, the whole authorization of D18.
        ;
        ; ---- M2-F.4 024-B: THE `act_stage` TEST IS GONE, AND IT RETURNS
        ; ---- THOSE FIVE BYTES RATHER THAN SPENDING MORE
        ;
        ; **IT MADE ENEMY ACTION SELECTION UNREACHABLE.** While the stage was
        ; ACTIVE and no action was pending, bank 5 was not entered at all --
        ; which is correct for a PARTY actor, whose turn is waiting on the
        ; controller, and is exactly the state an ENEMY actor must act from.
        ; Measured before the correction: three enemy turns owned across two
        ; rounds, `act_stage` 0 throughout, nothing published, because
        ; `cb_enemy_turn` was never called.
        ;
        ; The obvious repair is a fixed-bank actor test -- `lda act_actor /
        ; cmp #CB_ENEMY_BASE / bcs enter5`, about six bytes. **024 §9
        ; authorises ZERO net growth in bank 63**, so that is not available,
        ; and it is also the wrong shape: this module's own comment above
        ; says the routing belongs in the switchable bank "where a byte is
        ; abundant". Deleting the test puts the whole decision in
        ; `cb_schedule`, which already dispatches stage ACTIVE to
        ; `cb_enemy_turn`, and that returns immediately for a party actor.
        ;
        ; **THE COST MOVES FROM THE FIXED BANK TO THE FRAME.** Bank 5 is now
        ; entered on every ACTIVE frame, including every frame a player spends
        ; in the menu, which previously cost nothing and now costs one far
        ; call. That is charged and measured in the 024-B report rather than
        ; assumed affordable -- §9 is explicit that a historical sampled
        ; margin is not a spending allowance. EX11 is unaffected: bank 4 then
        ; bank 5, still two SEQUENTIAL calls per iteration and still never
        ; nested.
        ; With the `act_stage` test gone, the stage test has nothing left to
        ; choose between -- both arms entered bank 5 -- so it goes too. The
        ; whole gate is now the tail call, and `cb_schedule` decides.
        ldy #1                  ; cb_entry service 1: one scheduled frame
        jmp battle_init_combat  ; the SAME trampoline, tail-called
.endproc

; -----------------------------------------------------------------------------
; battle_init_state -- the scene state, before the first composition.
;
; Called by `battle_enter`'s composer rather than by the exploration loop, so
; a battle always begins from a known state whatever the previous one left.
; -----------------------------------------------------------------------------
.proc battle_init_state
        lda #BT_PHASE_MENU
        sta bt_phase
        lda #0
        sta bt_actor
        sta bt_cmd
        sta bt_sub
        sta bt_target
        sta bt_flags
        sta bt_timer
        sta bt_msg
        ; ---- F5-PRES-001: `bt_ehit` IS A SET NOW, AND ZERO IS EMPTY ----
        ; **IT LEFT THE `BT_NO_MARK` GROUP, WHICH INVERTS THIS PROJECT'S OWN
        ; RULE FOR A GOOD REASON.** "Any byte that names a combatant leaves
        ; the zeroed group" is right for a NAME -- zero is enemy 0 -- and
        ; wrong for a SET, where $FF means all four are struck plus four bits
        ; that are not enemies at all. Measured before this: the mask read
        ; `0b11111111` before the first commit, and `bt_enemy_want` selected
        ; indices 4..7, which `bt_enemy_cells` refuses one frame at a time.
        ; `bt_mark` is still a NAME and keeps the sentinel.
        sta bt_ehit                 ; the empty set
        sta bt_adv
        lda #BT_NO_MARK
        sta bt_mark
        ldx #0
:       lda #BT_POSE_IDLE_A
        sta bt_pose, x
        inx
        cpx #PTY_MAX
        bne :-
        rts
.endproc

; -----------------------------------------------------------------------------
; battle_restore -- put exploration back exactly as it was.
;
; §5's whole list, and all of it through the QUALIFIED arrival path rather
; than a restoration mechanism of its own.
; -----------------------------------------------------------------------------
.proc battle_restore
        ; ---- the arrival record, from the live player variables ----
        ; They are still intact: the battle scene never wrote one of them.
        lda player_mt_x
        sta entry_mt_x
        lda player_mt_y
        sta entry_mt_y
        lda player_dir
        sta entry_dir
        lda #1
        sta entry_valid

        ; ---- EXPLORATION BANKING, BEFORE ANY MAP ACCESS RESUMES ----
        ; 022-B.2. `load_scene` calls `world_configure_banks` before
        ; `world_load_map`, so the restore would happen anyway -- but it would
        ; happen inside a routine this one merely leads to, and anything added
        ; between here and there that touched a map would read the battle
        ; resource bank and get battlefield tiles. Restoring it explicitly
        ; makes that unrepresentable for a handful of cycles in a path that
        ; already costs 1.1 million.
        lda #WORLD_BANK_MAPS
        jsr mmc3_set_prg_b

        ; ---- no buffered interaction may survive a battle ----
        ; §5: do not silently introduce duplicate interactions. A press made
        ; before the battle would otherwise resolve on the frame after it.
        jsr interact_clear
        lda #0
        sta act_pending

        ; ---- THE SCENE IS NOT A BATTLE ANY MORE, AND IT IS NOT EXPLORATION
        ; ---- EITHER: THE OVERLAY HAS NO VALID OWNER UNTIL load_scene RUNS ----
        ;
        ; `bt_phase` IS DELIBERATELY LEFT AT BT_PHASE_EXIT here. It used to be
        ; cleared to BT_PHASE_OFF on this line, and that was the whole of the
        ; M2-E ownership hole: `battle_restore` returns through `handle_input`
        ; into `world_main`'s steady path, which then ran a COMPLETE frame of
        ; exploration simulation -- `player_update`, `interact_update`,
        ; `npc_tick`, `ent_update_all`, `camera_update`, `stream_update`,
        ; `camera_commit` and the whole OAM composition -- BEFORE `load_scene`
        ; reconstructed anything. Measured instruction-level: twelve to
        ; thirteen prohibited routine entries, 1,917 to 2,124 instructions
        ; after this routine. M2E_ARCHITECTURAL_ASSESSMENT.md §7.
        ;
        ; Leaving the phase non-zero makes that window VISIBLE to the one
        ; guard in `world_main`, which branches straight back to `main_loop`.
        ; `load_scene`'s caller clears it, so exploration resumes at
        ; BT_PHASE_OFF exactly as before.
        ;
        ; WHY NOT A NEW FLAG. Assignment 021-B §4.1 forbids a new permanent
        ; ownership variable, and none is needed: `bt_phase` already means
        ; "a battle scene exists" and the only thing that changes is WHEN it
        ; stops meaning that -- at reconstruction rather than at this `rts`.
        ;
        ; WHY NOT `demo_redraw`. The assessment proposed testing that instead,
        ; and it would also fire for the diagnostic map and region selectors,
        ; which set it too. Those paths are accepted behaviour and must keep
        ; running their frame out; `bt_phase` is battle-specific by
        ; construction.

        ; ---- ask the exploration loop to reload ----
        ; `trans_was_walk` is left ZERO on purpose, so `main_loop` takes its
        ; direct-load branch: the fade out has already happened here and a
        ; second one would darken a screen that is already dark.
        lda #0
        sta trans_was_walk
        lda #1
        sta demo_redraw
        rts
.endproc
