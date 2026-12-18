-- M2-F.5 FUNCTIONAL ABILITIES, COSTS AND STATUSES, on an unrelated emulator.
-- AUTHENTIC.
--
-- EXECUTION MODE: AUTHENTIC, declared below before `H.run`. Everything here is
-- driven through the controller; nothing writes emulated memory, injects
-- state, adds a cheat or loads a save state. The mode guard REPLACES those
-- entry points, so an attempt would fail the run rather than quietly produce
-- instrumented evidence in the authentic directory.
--
-- WHAT THIS ITEM ADDS OVER `world-battle` AND `world-combat`
--
-- `world-battle` drives the presentation surface and `world-combat` reads the
-- combatant MODEL. Neither could say anything about a MECHANIC, because until
-- 025-C no mechanic existed: `world-combat`'s own header records that no
-- gesture sequence could produce a wounded enemy or an applied status. This
-- item is about what a player can now make happen -- an ability cast, a cost
-- paid, a status carried across a round boundary, and an enemy choosing from
-- its authored behaviour.
--
-- **THE MP CLAIM IS RENDERED, NOT MERELY STATEFUL, AND THAT IS THE POINT.**
-- 024-E-R1 found the status panel displaying the PERSISTENT party HP while
-- the battle damaged the battle-local copy -- six attacks, six decreases in
-- `cb_hp`, and ZERO changes to the rendered digits, past a qualification that
-- read `cb_hp_*` and never the screen. 025-C reached the same door from the
-- other side by giving abilities real MP costs, so this script decodes the MP
-- field out of the NAMETABLE and requires it to agree with `cb_mp_*` and to
-- CHANGE when a cost is paid. A state-only check cannot see that defect.
--
-- WHAT IT DELIBERATELY DOES NOT CLAIM. The exact magnitudes are demonstration
-- content (025-A D4), so nothing here pins a damage or heal figure. The
-- refusal cases -- an unaffordable ability, a silenced caster, Poison's 1 HP
-- floor -- need a prepared pool or a prepared status and are INSTRUMENTED;
-- they live in `test_emulated_abilities.py` and the thirteen negative
-- controls, and their evidence may never be cited as describing unmodified
-- gameplay.

local PTY_MAX, CB_MAX, CB_ENEMY_BASE = 4, 8, 4
local CB_EMPTY = 0xFF
local CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE = 0x01, 0x02, 0x04
local BT_PHASE_OFF, BT_PHASE_MENU = 0, 2
local BT_PHASE_SUBMENU, BT_PHASE_TARGET, BT_PHASE_ANIM = 3, 4, 5
local BT_CMD_ATTACK, BT_CMD_MAGIC, BT_CMD_SKILL, BT_CMD_DEFEND = 0, 1, 2, 3
local ST_ACTIVE = 0x40

-- The status panel's geometry, mirrored from `world.inc` and pinned by
-- `HostBattlePanelMirror`. The member rows are 24-27 and an attribute quadrant
-- is two tile rows, which is why the acting name is highlighted by a SECOND
-- GLYPH SET rather than by a palette -- 020-E.1 §2.
local BT_UI_ROW, BT_PANEL_MP_COL, BT_PANEL_DIGITS = 22, 27, 4
-- The production font's base tile. ASCII 32-94 at tile 128 onwards, in R1's
-- CHR window, which `water_tick` never touches -- so the glyphs are identical
-- under every animation bank by construction.
local WTEXT_TILE_BASE = 128

--- The four MP digits of a party slot, decoded from the NAMETABLE.
-- -> a number, or nil when the field is blank or holds a non-digit.
-- `wtext_decr` blanks leading zeros with the font's SPACE glyph and stops one
-- short of the units place, so zero still shows a single "0".
local function panelMp(slot)
  local row = BT_UI_ROW + 2 + slot
  local base = 0x2000 + row * 32 + BT_PANEL_MP_COL
  local text = ""
  for i = 0, BT_PANEL_DIGITS - 1 do
    local tile = H.ppu8(base + i)
    local ch = tile - WTEXT_TILE_BASE + 32
    if ch == 32 then
      -- a blanked leading zero
    elseif ch >= 48 and ch <= 57 then
      text = text .. string.char(ch)
    else
      return nil, tile
    end
  end
  if text == "" then return nil, -1 end
  return tonumber(text)
end

local function mp(slot)
  return H.u8("cb_mp_lo", slot) + H.u8("cb_mp_hi", slot) * 256
end

local function partyActorOwnsTurn()
  return H.u8("cb_turn") >= ST_ACTIVE
     and H.u8("act_actor") < PTY_MAX
     and H.u8("act_stage") == 0
end

--- Walk the command column to `want`, then press A.
local function chooseCommand(want)
  for _ = 1, 8 do
    if H.u8("bt_cmd") == want then break end
    H.press("down")
  end
  H.check(H.u8("bt_cmd") == want,
          "command-cursor: could not reach command " .. want ..
          " (bt_cmd=" .. H.u8("bt_cmd") .. ")")
  H.press("a")
end

H.mode("authentic")

--- The approved battle-entry gesture: SELECT and A on the SAME frame.
-- **PRESSING THEM IN SEQUENCE DOES NOT WORK AND `H.press` IS NOT ENOUGH
-- EITHER.** `input_poll` runs in the NMI, which is OFF through a forced-blank
-- scene load, so `pad1` keeps its stale value across one -- and a press that
-- waits only for `pad1` to be non-zero mistakes the stale value for its own.
-- The wait here is for the pad to go non-zero and then to CLEAR, which is the
-- same sequence `H.selectMap` uses and the reason it exists.
local function enterGesture()
  H.holdMany({ "select", "a" }, 1)
  for _ = 1, 180 do
    H.wait(1)
    if H.u8("pad1") ~= 0 then break end
  end
  H.holdMany({}, 1)
  for _ = 1, 180 do
    H.wait(1)
    if H.u8("pad1") == 0 then break end
  end
end

H.run(function()
  -- ---- reach a battle and a party turn -----------------------------------
  enterGesture()
  local opened = false
  for _ = 1, 300 do
    H.wait(1)
    if H.u8("bt_phase") ~= BT_PHASE_OFF and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      H.wait(6)
      opened = true
      break
    end
  end
  H.check(opened,
          "battle-entered: the battle scene never opened (phase=" ..
          H.u8("bt_phase") .. " mask=" .. H.u8("ppu_mask") ..
          " fade=" .. H.u8("fade_level") .. ")")
  local owned = false
  for _ = 1, 900 do
    if partyActorOwnsTurn() and H.u8("bt_phase") == BT_PHASE_MENU then
      owned = true
      break
    end
    H.wait(1)
  end
  H.check(owned,
          "party-turn: no party member ever owned an interactive turn, so " ..
          "nothing below drives a mechanic")
  H.screenshot("abilities-turn-owned")

  -- ---- the status panel agrees with the battle-local MP pool -------------
  -- **BEFORE ANYTHING IS SPENT, THE TWO ALREADY AGREE**, which is what makes
  -- the comparison after the cast mean something: a later disagreement is the
  -- panel failing to follow, not the two having been unrelated all along.
  local agreed = 0
  for i = 0, PTY_MAX - 1 do
    if H.u8("pty_id", i) ~= 0xFF then
      local shown, tile = panelMp(i)
      H.check(shown ~= nil,
              "panel-mp-readable: slot " .. i .. "'s MP field decodes to " ..
              "nothing (tile " .. tostring(tile) .. ")")
      if shown ~= nil then
        H.check(shown == mp(i),
                "panel-mp-at-entry: slot " .. i .. " renders " .. shown ..
                " for a battle-local " .. mp(i))
        agreed = agreed + 1
      end
    end
  end
  H.check(agreed > 0,
          "panel-mp-at-entry: no occupied slot was compared, so the check " ..
          "above passed over an empty set")

  -- ---- cast an ability, through the menu, and watch the cost ------------
  local actor = H.u8("act_actor")
  local before = mp(actor)
  chooseCommand(BT_CMD_MAGIC)
  H.check(H.u8("bt_phase") == BT_PHASE_SUBMENU,
          "submenu-open: MAGIC did not open the ability list (phase=" ..
          H.u8("bt_phase") .. ")")
  H.screenshot("abilities-submenu")
  H.press("a")
  H.check(H.u8("bt_phase") == BT_PHASE_TARGET,
          "submenu-chosen: selecting an ability did not enter target " ..
          "selection (phase=" .. H.u8("bt_phase") .. ")")
  -- **THE ABILITY IS PUBLISHED AT SELECTION, NOT AT DISPATCH.**
  -- `bt_sub_publish` commits `act_ability` and derives the target side from
  -- the AUTHORED `target` field; a stale index here would aim the resolver at
  -- an ability the menu did not name.
  local chosen = H.u8("act_ability")
  H.check(chosen < 64,
          "ability-published: act_ability is " .. chosen ..
          ", which is not an authored index")
  H.screenshot("abilities-targeting")

  H.press("a")
  local applied, kind = false, -1
  for _ = 1, 260 do
    if H.u8("act_committed") ~= 0 then
      kind = H.u8("act_kind")
      applied = true
    end
    if applied and H.u8("act_stage") == 0 and H.u8("act_committed") == 0 then
      break
    end
    H.wait(1)
  end
  H.check(applied,
          "ability-committed: the chosen ability never committed, so no " ..
          "cost could have been paid")
  H.check(kind == BT_CMD_MAGIC or kind == BT_CMD_SKILL,
          "ability-kind: the committed command was " .. kind ..
          ", which is not MAGIC or SKILL")

  -- ---- the cost was paid, and the SCREEN followed ------------------------
  local after = mp(actor)
  H.check(after <= before,
          "mp-direction: the actor's MP rose from " .. before .. " to " ..
          after)
  H.meta("mp_before", before)
  H.meta("mp_after", after)
  if after ~= before then
    local shown = panelMp(actor)
    H.check(shown == after,
            "panel-mp-follows: MP fell from " .. before .. " to " .. after ..
            " and the panel renders " .. tostring(shown) .. ". This is the " ..
            "024-E-R1 defect's twin: the state changed and the screen did " ..
            "not")
    H.screenshot("abilities-mp-spent")
  else
    -- **A FREE ABILITY IS A LEGITIMATE OUTCOME AND IS REPORTED, NOT HIDDEN.**
    -- Which row the cursor rests on is the acting character's authored list,
    -- and the first row of some lists is free. The claim this item makes is
    -- "the panel agrees with the pool", which the entry comparison already
    -- established for every occupied slot; the spend case is additional
    -- evidence when the draw provides it.
    H.log("the chosen ability cost no MP; the rendered-follow check needs a " ..
          "priced one and is reported as not exercised on this run")
    H.meta("mp_spend_observed", 0)
  end

  -- ---- an enemy chooses from its authored behaviour ----------------------
  -- Every published enemy command must be one the resolver EXECUTES. Whether
  -- it is an ABILITY on any given turn is a weighted draw, so that half is
  -- reported as a count rather than asserted -- the oracle for it is
  -- `test_an_enemy_does_use_an_ability_and_not_only_the_fallback`, which is
  -- what the behaviour-ORDERING control fails.
  local enemyActions, enemyAbilities = 0, 0
  local lastStage = 0
  for _ = 1, 2400 do
    local a = H.u8("act_actor")
    local stage = H.u8("act_stage")
    if a ~= CB_EMPTY and a >= CB_ENEMY_BASE and stage ~= 0
       and lastStage == 0 then
      local k = H.u8("act_kind")
      H.check(k == BT_CMD_ATTACK or k == BT_CMD_DEFEND
              or k == BT_CMD_MAGIC or k == BT_CMD_SKILL,
              "enemy-command: slot " .. a .. " published command " .. k ..
              ", which the resolver does not execute")
      local t = H.u8("act_target")
      H.check(t < PTY_MAX or k == BT_CMD_DEFEND,
              "enemy-target: slot " .. a .. " published target " .. t ..
              " on its own side")
      enemyActions = enemyActions + 1
      if k == BT_CMD_MAGIC or k == BT_CMD_SKILL then
        enemyAbilities = enemyAbilities + 1
      end
    end
    lastStage = stage
    -- Answer an owned party turn with DEFEND, so the enemies survive long
    -- enough to act. ATTACK ends the formation in about six enemy actions.
    if partyActorOwnsTurn() and H.u8("bt_phase") == BT_PHASE_MENU then
      chooseCommand(BT_CMD_DEFEND)
    else
      H.wait(1)
    end
  end
  H.check(enemyActions > 0,
          "enemy-actions: no enemy published an action in 2400 frames")
  H.meta("enemy_actions", enemyActions)
  H.meta("enemy_abilities", enemyAbilities)
  H.screenshot("abilities-enemy-turns")

  -- ---- the packed status bytes stay representable ------------------------
  -- **A KIND WITH NO DURATION IS NOT A REPRESENTABLE STATE**, and the tick
  -- clears the kind with the duration for exactly that reason. This is the
  -- invariant an authentic run CAN check: it needs no prepared status,
  -- because it must hold whether or not one was ever applied.
  -- **ONLY WHILE A BATTLE OWNS THE OVERLAY.** The first run of this item
  -- reported `cb_st_speed[4] = $01` as "a duration with no kind" -- and it is,
  -- but outside a battle those 288 bytes are `attr_shadow` and friends, so the
  -- byte was an ATTRIBUTE and not a status at all. The combat model only means
  -- anything between `cb_initialize` and the scene return.
  H.check(H.u8("bt_phase") ~= BT_PHASE_OFF,
          "status-representable: the battle ended before the status bytes " ..
          "were read, so they are exploration's attribute data and not a " ..
          "combat model")
  for i = 0, CB_MAX - 1 do
    for _, name in ipairs({ "cb_st_incap", "cb_st_speed" }) do
      local b = H.u8(name, i)
      local kindNibble = math.floor(b / 16)
      local duration = b % 16
      H.check(not (kindNibble ~= 0 and duration == 0),
              "status-representable: " .. name .. "[" .. i .. "] is " ..
              string.format("$%02X", b) .. " -- a kind with no duration")
      H.check(not (kindNibble == 0 and duration ~= 0),
              "status-representable: " .. name .. "[" .. i .. "] is " ..
              string.format("$%02X", b) .. " -- a duration with no kind")
    end
  end

  H.check(H.u8("wtext_bad") == 0,
          "text-bounds: wtext_bad is " .. H.u8("wtext_bad") ..
          "; an out-of-range cursor is a caller bug")
  H.meta("rounds", H.u8("cb_round"))
  H.meta("rng_calls", H.u8("rng_calls"))
end)
