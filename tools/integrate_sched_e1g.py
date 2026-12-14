"""022-E.1 -- the ISOLATED NES/MMC3 integration of the M2-F.2 scheduler.

Applied by `tools/isolated_build.sh` with the throwaway worktree as its
working directory. **It modifies a temporary copy, never committed production
source**, which §7 explicitly authorises for this purpose.

CORRECTED FOR THE INDEPENDENT REVIEW'S FIRST FINDING. The earlier version
added `combat_pres.s` -- `cb_input` and `cb_present`, a SECOND presentation
controller running beside the inherited one. It bypassed the ability submenu
and target selection (an A press in the MENU went straight to ANIM), ran a
REPLACEMENT animation timer rather than the inherited `bt_anim_tick`, and gave
`bt_phase` two writers.

The scheduler is now ADAPTED INTO the inherited controller at exactly four
points:

  1. `cb_sync_actor` at the top of `bt_update` -- the scheduled actor drives
     the inherited highlight and ready displacement, and an ENEMY actor
     releases the stage instead of becoming a party-array index.
  2. a completion publication at `bt_anim_tick`'s real completion boundary.
  3. the LEFT/RIGHT manual actor cycle made inert.
  4. `cb_recompose` ahead of `cb_initialize` in bank 5, because the
     initializer CONSUMES `BT_F_NEWFORM`.

Everything else the interface does is inherited and untouched: the command
menu, the submenus, targeting, START's `BT_PHASE_EXIT`, and input isolation
during playback (`bt_input` returns immediately for ENTER, ANIM and EXIT).
"""
import pathlib

SRC = pathlib.Path(__file__).resolve().parent.parent / \
    "evidence/m2f2-feasibility/integration"
MODULE = SRC / "combat_sched.s"
#: **`combat_pres.s` IS GONE.** The adapter hooks the inherited controller.
ADAPTMOD = SRC / "combat_adapt.s"

# ---- 1. the modules ---------------------------------------------------------
assert MODULE.exists(), f"module source missing at {MODULE}"
pathlib.Path("src/world/combat_sched.s").write_text(MODULE.read_text())
assert ADAPTMOD.exists(), f"adapter source missing at {ADAPTMOD}"
pathlib.Path("src/world/combat_adapt.s").write_text(ADAPTMOD.read_text())

# ---- 2. world.inc -----------------------------------------------------------
p = pathlib.Path("src/world/world.inc")
t = p.read_text()
a = ".global cb_initialize\n"
assert t.count(a) == 1, f"cb_initialize global not found once ({t.count(a)})"
t = t.replace(a, a + ".global cb_entry, cb_sync_actor, bt_names_dirty  ; ISOLATED ONLY\n", 1)
p.write_text(t)

# ---- 3. the trampoline re-pointed at cb_entry -------------------------------
p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = """.proc battle_init_combat
        lda #COMBAT_BANK
        sta far_bank
        lda #<cb_initialize
        sta far_addr
        lda #>cb_initialize
        sta far_addr + 1
        jmp far_call
.endproc"""
assert t.count(a) == 1, f"battle_init_combat not found once ({t.count(a)})"
t = t.replace(a, """.proc battle_init_combat
        lda #COMBAT_BANK
        sta far_bank
        lda #<cb_entry
        sta far_addr
        lda #>cb_entry
        sta far_addr + 1
        jmp far_call
.endproc""", 1)

# ---- 4. Y = 0 at the initializer call site ----------------------------------
a = "        jsr battle_init_combat\n"
assert t.count(a) == 1, f"init call site not found once ({t.count(a)})"
t = t.replace(a, "        ldy #0                  ; cb_entry service 0\n"
                 "        jsr battle_init_combat\n", 1)

# ---- 5. the conditional per-frame dispatch ----------------------------------
a = """.proc battle_frame
        lda #BATTLE_BANK
        sta far_bank
        lda #<bt_update
        sta far_addr
        lda #>bt_update
        sta far_addr + 1
        jmp far_call
.endproc"""
assert t.count(a) == 1, f"battle_frame not found once ({t.count(a)})"
t = t.replace(a, """.proc battle_frame
        lda #BATTLE_BANK
        sta far_bank
        lda #<bt_update
        sta far_addr
        lda #>bt_update
        sta far_addr + 1
        jsr far_call            ; was `jmp`: a second call follows
        ; ---- the conditional scheduler dispatch ----
        ; One comparison and no `bt_flags` bit. Stage 4 means the
        ; presentation owns the frame, so bank 5 is not entered at all.
        lda cb_turn
        cmp #$40
        bcs no_sched
        ldy #1                  ; cb_entry service 1: one scheduled frame
        jmp battle_init_combat  ; the SAME trampoline, tail-called
no_sched:
        rts
.endproc""", 1)
p.write_text(t)

# ---- 6. the Makefile --------------------------------------------------------
p = pathlib.Path("Makefile")
t = p.read_text()
a = "  src/world/combat.s \\\n"
assert t.count(a) == 1, f"combat.s not in WORLD_OWN once ({t.count(a)})"
t = t.replace(a, a + "  src/world/combat_sched.s \\\n"
                     "  src/world/combat_adapt.s \\\n", 1)
p.write_text(t)

# ---- 7. the adapter, the publication, and the inert actor cycle -------------
p = pathlib.Path("src/world/battle.s")
t = p.read_text()

# the adapter needs the inherited redraw request
a = ".proc bt_names_dirty\n"
assert t.count(a) == 1, f"bt_names_dirty not found once ({t.count(a)})"
t = t.replace(a, ".export bt_names_dirty\n" + a, 1)

a = """.proc bt_update

        jsr bt_input"""
assert t.count(a) == 1, f"bt_update head not found once ({t.count(a)})"
t = t.replace(a, """.proc bt_update

        ; ---- the scheduled actor drives the inherited interface ----
        ; `cb_sync_actor` returns C SET only when an eligible scheduled PARTY
        ; actor owns an interactive presentation phase. Ordinary command,
        ; submenu and targeting input is reachable only then.
        ;
        ; **THIS GATE IS THE INPUT-OWNERSHIP CORRECTION.** Without it
        ; `bt_input` stayed reachable during ROUND_INIT, ROUND_ROLL,
        ; ROUND_SORT, TURN_SELECT, an enemy placeholder, the no-eligible hold
        ; and every entry/exit/maintenance transition -- so a confirmation in
        ; any of those could move `bt_cmd`, open a submenu or reach
        ; `bt_command_chosen` and start an animation with no authorized actor.
        ;
        ; **IT IS NOT A SECOND INPUT CONTROLLER.** `bt_input` remains the one
        ; controller and keeps every responsibility it has. What the
        ; unauthorized branch honours is the diagnostic exit ALONE, which the
        ; approved lifecycle contract requires work from any phase -- one
        ; comparison and one store, not a parallel input machine.
        jsr cb_sync_actor
        bcs ordinary_input
        lda pad1_new
        and #PAD_START
        beq no_input
        lda #BT_PHASE_EXIT
        sta bt_phase            ; the approved exit, from any phase
no_input:
        ; **A REFUSAL MUST CONSUME THE EDGE, NOT MERELY IGNORE IT.**
        ; `pad1_new` is recomputed once per NMI and therefore stays set for a
        ; whole video frame, and the battle loop can complete more than one
        ; iteration within one frame. Measured on the gated build: at
        ; TURN_SELECT with no actor, one iteration refused, the conditional
        ; dispatch then published actor 3, and a LATER ITERATION IN THE SAME
        ; FRAME accepted the still-live edge -- `bt_phase` went MENU -> TARGET
        ; on a turn the player pressed A before anyone owned.
        ;
        ; Clearing it adds NO STORAGE: `input_poll` rewrites `pad1_new` from
        ; `pad1` and `pad1_prev` on the next NMI, so the clear affects only
        ; consumers later in the same frame, which is exactly the intent. It
        ; is placed AFTER the START test so the diagnostic exit still works.
        lda #0
        sta pad1_new
        jmp after_input
ordinary_input:
        jsr bt_input
after_input:""", 1)

# **ANCHOR ON WHAT DISTINGUISHES THE SITE.** `lda #BT_PHASE_MENU / sta
# bt_phase / lda #BT_MSG_CHOOSE / jsr bt_message` appears THREE times -- the
# animation's completion and two cancel paths -- and patching the first match
# would have put the completion publication on a cancellation. The mark
# expiry immediately above it occurs only at the real completion.
a = """        lda #BT_NO_MARK
        sta bt_ehit
        sta bt_mark
        lda #BT_PHASE_MENU
        sta bt_phase
        lda #BT_MSG_CHOOSE
        jsr bt_message"""
assert t.count(a) == 1, f"bt_anim_tick completion not found once ({t.count(a)})"
t = t.replace(a, """        lda #BT_NO_MARK
        sta bt_ehit
        sta bt_mark
        lda #BT_PHASE_MENU
        sta bt_phase
        ; ---- THE COMPLETION PUBLICATION, AT THE REAL BOUNDARY ----
        ; This is where the inherited animation ENDS: `bt_timer` reached zero,
        ; the poses are back to idle and the phase returns to the menu. The
        ; publication belongs here and nowhere else -- a parallel timer
        ; reaching zero elsewhere is a different event that merely happens to
        ; take a similar number of frames.
        ;
        ; Bank 4's entire authority is the claim and the stage nibble. It does
        ; not set an ACTED bit, move the cursor or choose the next actor.
        lda act_actor
        sta anm_subject
        lda cb_turn
        and #$0F
        ora #$30                ; TURN_SELECT
        sta cb_turn
        lda #BT_MSG_CHOOSE
        jsr bt_message""", 1)

a = """        lda pad1_new
        and #(PAD_LEFT | PAD_RIGHT)
        beq :+
        jsr bt_next_actor"""
assert t.count(a) == 1, f"the actor-cycle arm not found once ({t.count(a)})"
t = t.replace(a, """        lda pad1_new
        and #(PAD_LEFT | PAD_RIGHT)
        beq :+
        ; **INERT UNDER THE SCHEDULER.** M2-D cycled the acting member by hand
        ; because it had no turn order to derive one from; the scheduler
        ; derives it from initiative, so a manual cycle would contradict the
        ; sole active-combatant authority rather than merely duplicate it.
        ; The redraw is kept so the press is not silently dead.
        jmp bt_names_dirty
        jsr bt_next_actor""", 1)
p.write_text(t)

print("integration applied: scheduler adapted into the INHERITED controller "
      "(actor sync, completion at bt_anim_tick's boundary, manual cycle "
      "inert, recompose before initialize)")
