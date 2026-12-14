-- M2-F.1 COMBATANT STATE, on an unrelated emulator. AUTHENTIC.
--
-- EXECUTION MODE: AUTHENTIC, declared below before `H.run`. Assignment 022-C
-- §4 and §16. Everything here is driven through the controller and nothing
-- writes emulated memory, injects state, adds a cheat or loads a save state:
-- the mode guard REPLACES those entry points, so an attempt would fail the
-- run rather than quietly produce instrumented evidence in the authentic
-- directory. The instrumented half of M2-F.1's qualification -- the poisoned
-- overlay and the injected stale state a replacement must clear -- is
-- deliberately NOT here, because its evidence may never be cited as
-- describing unmodified gameplay.
--
-- WHAT THIS ITEM ADDS OVER `world-battle`, AND WHAT IT DELIBERATELY DOES NOT
--
-- `world-battle` already drives the presentation surface -- entry, command
-- navigation, the ability list, single and all-target selection, the
-- animation, all eight environment/formation combinations, the exit and the
-- restored exploration frame -- and captures each one. Re-running it against
-- the final ROM is what §4 asks for there. This item is about the MODEL:
-- whether the 235 bytes of combatant state an unrelated emulator can read
-- hold what the engine claims, and whether they survive an environment
-- change and are re-established by a formation change.
--
-- **IT CANNOT PROVE THE STALE-STATE CASES, AND SAYING SO IS THE POINT.**
-- M2-F.1 has no mechanic that writes a combatant field after
-- initialization, so no gesture sequence can produce a wounded enemy, a
-- stale mark or an applied status. Proving that a formation replacement
-- CLEARS those requires injecting them, which is instrumented work and lives
-- in `test_emulated_combat.py` and the fourteen negative controls. What an
-- authentic run can establish is that the model is correct at every point a
-- player can reach, and that an environment change leaves all 235 bytes
-- byte-identical -- which is the preservation half of the contract, with no
-- injection needed.
--
-- THE PARTY COMPARISON IS INDEPENDENT. `cb_*` is compared against `pty_*`
-- read from the same RAM on the same frame, so the script needs no authored
-- expectation and cannot be satisfied by both sides being wrong in the same
-- way -- the two live in different places and are written by different code
-- in different banks.

local CB_MAX = 8
local CB_PARTY_BASE, CB_ENEMY_BASE, CB_ENEMY_MAX = 0, 4, 4
local CB_EMPTY, CB_NO_MARK = 0xFF, 0xFF
local CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE = 0x01, 0x02, 0x04
local CB_F_DEFEND, CB_F_ACTED, CB_F_FLED, CB_F_REVIVED = 0x08, 0x10, 0x20, 0x80
local PTY_MAX, PTY_EMPTY = 4, 0xFF
local CBV_SIZE = 235

local BT_PHASE_OFF, BT_PHASE_MENU = 0, 2
local BT_PHASE_TARGET, BT_PHASE_ANIM = 4, 5
local BT_F_REDRAW, BT_F_NEWFORM = 0x08, 0x80

-- The approved fixed seed, LOW BYTE FIRST as `rng_state` holds it. A literal
-- here and in `world.inc`; `HostCombatConstantMirror` pins the pair.
local RNG_SEED = { 0x7B, 0xA1, 0x9E, 0x2C }

-- The twenty per-combatant arrays, in ledger order.
local CB_ARRAYS = {
  "cb_id", "cb_flags", "cb_hp_lo", "cb_hp_hi", "cb_eatk", "cb_edef",
  "cb_eagi", "cb_emag", "cb_eres", "cb_elck", "cb_init", "cb_tie",
  "cb_st_incap", "cb_st_speed", "cb_st_pois_sil", "cb_st_blind",
  "cb_mark", "cb_mark_meta", "cb_ai", "cb_limit",
}

-- The six effective statistics paired with the persistent array each is
-- derived from.
local STAT_FROM_PARTY = {
  { "cb_eatk", "pty_atk" }, { "cb_edef", "pty_def" },
  { "cb_eagi", "pty_agi" }, { "cb_emag", "pty_mag" },
  { "cb_eres", "pty_res" }, { "cb_elck", "pty_lck" },
}

local function listStr(t)
  local parts = {}
  for i = 1, #t do parts[#parts + 1] = tostring(t[i]) end
  return table.concat(parts, ",")
end

-- The whole 235-byte model, read by ADDRESS. A byte that belongs to no field
-- is captured too, which a field-by-field read would miss.
local function modelBytes()
  local base = H.addr("cbv_base")
  local out = {}
  for i = 0, CBV_SIZE - 1 do out[i + 1] = H.cpu8(base + i) end
  return out
end

local function diffOffsets(a, b)
  local out = {}
  for i = 1, #a do
    if a[i] ~= b[i] then out[#out + 1] = i - 1 end
  end
  return out
end

local function liveSprites()
  local out = {}
  for i = 0, 63 do
    local y = H.oam8(i * 4)
    if y < 0xEF then out[#out + 1] = i end
  end
  return out
end

local function frameColours()
  local buf = emu.getScreenBuffer()
  local seen, n = {}, 0
  for i = 1, 256 * 240 do
    local c = buf[i] & 0xFFFFFF
    if not seen[c] then seen[c] = true; n = n + 1 end
  end
  return n
end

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

local function waitBattleVisible()
  for _ = 1, 300 do
    H.wait(1)
    if H.u8("bt_phase") ~= BT_PHASE_OFF and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      H.wait(6)
      return true
    end
  end
  return false
end

-- **WAIT FOR THE RECOMPOSITION, NOT FOR THE FLAG ALONE.** `BT_F_REDRAW` is
-- now cleared AFTER `battle_compose` -- 022-C interim review §1, because
-- `cb_initialize` reads it to tell a recomposition from a battle entry -- so
-- the flag clearing is a LATER signal than it was in M2-D, and waiting on it
-- is strictly safer. Rendering must also be back on.
local function waitRecomposed()
  for _ = 1, 400 do
    H.wait(1)
    if (H.u8("bt_flags") & BT_F_REDRAW) == 0 and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      H.wait(4)
      return true
    end
  end
  return false
end

local function padClear()
  for _ = 1, 180 do
    H.wait(1)
    if H.u8("pad1") == 0 then break end
  end
end

local function nextFormation()
  padClear()
  H.holdMany({ "b", "select" }, 2)
  H.holdMany({}, 2)
  return waitRecomposed()
end

local function nextEnvironment()
  padClear()
  H.press("select")
  return waitRecomposed()
end

-- ---- the model's invariants, checked wherever a player can stand ---------

local function checkParty(tag)
  local seen = 0
  for i = 0, PTY_MAX - 1 do
    local pid = H.u8("pty_id", i)
    if pid == PTY_EMPTY then
      H.check(H.u8("cb_id", i) == CB_EMPTY,
              tag .. "-party-empty-" .. i .. ": slot " .. i ..
              " holds id " .. H.u8("cb_id", i) ..
              " for an unoccupied party member")
      H.check(H.u8("cb_flags", i) == 0,
              tag .. "-party-empty-flags-" .. i .. ": flags are " ..
              H.u8("cb_flags", i))
    else
      seen = seen + 1
      H.check(H.u8("cb_id", i) == pid,
              tag .. "-party-id-" .. i .. ": cb_id is " .. H.u8("cb_id", i) ..
              " and pty_id is " .. pid)
      H.check(H.u8("cb_hp_lo", i) == H.u8("pty_hp_lo", i)
              and H.u8("cb_hp_hi", i) == H.u8("pty_hp_hi", i),
              tag .. "-party-hp-" .. i .. ": the combatant's HP is not the " ..
              "member's")
      for _, pair in ipairs(STAT_FROM_PARTY) do
        H.check(H.u8(pair[1], i) == H.u8(pair[2], i),
                tag .. "-party-" .. pair[1] .. "-" .. i .. ": " ..
                H.u8(pair[1], i) .. " against " .. pair[2] .. " " ..
                H.u8(pair[2], i))
      end
      local f = H.u8("cb_flags", i)
      H.check((f & CB_F_LIVE) ~= 0,
              tag .. "-party-live-" .. i .. ": flags are " .. f)
      H.check((f & CB_F_ENEMY) == 0,
              tag .. "-party-not-enemy-" .. i .. ": flags are " .. f)
      H.check((f & (CB_F_DEFEND | CB_F_ACTED | CB_F_FLED | CB_F_REVIVED)) == 0,
              tag .. "-party-round-bits-" .. i .. ": flags are " .. f ..
              "; a round bit is set at a point no round has begun")
      H.check(H.u8("cb_ai", i) == 0,
              tag .. "-party-no-ai-" .. i .. ": cb_ai is " ..
              H.u8("cb_ai", i))
    end
  end
  -- A population of zero would make every loop above vacuous, which is the
  -- `fresh()` lesson.
  H.check(seen > 0,
          tag .. "-party-populated: no party slot was occupied, so the " ..
          "party checks asserted nothing")
end

local function checkEnemies(tag)
  local live = 0
  for i = 0, CB_ENEMY_MAX - 1 do
    local s = CB_ENEMY_BASE + i
    local id, f = H.u8("cb_id", s), H.u8("cb_flags", s)
    if id == CB_EMPTY then
      H.check(f == 0,
              tag .. "-enemy-empty-flags-" .. s .. ": flags are " .. f ..
              " for an empty slot")
      H.check(H.u8("cb_hp_lo", s) == 0 and H.u8("cb_hp_hi", s) == 0,
              tag .. "-enemy-empty-hp-" .. s .. ": an empty slot carries HP")
    else
      live = live + 1
      H.check((f & CB_F_LIVE) ~= 0 and (f & CB_F_ENEMY) ~= 0
              and (f & CB_F_ALIVE) ~= 0,
              tag .. "-enemy-flags-" .. s .. ": flags are " .. f ..
              ", expected LIVE|ENEMY|ALIVE")
      -- THE COMPILER REFUSES AN AUTHORED HP BELOW 1, so a live instance is
      -- always alive at initialization and a zero here means the definition
      -- tables were not read at all.
      H.check(H.u8("cb_hp_lo", s) ~= 0 or H.u8("cb_hp_hi", s) ~= 0,
              tag .. "-enemy-hp-" .. s .. ": a live enemy has zero HP, so " ..
              "the combat definition was not read")
      H.check((f & (CB_F_DEFEND | CB_F_ACTED | CB_F_FLED | CB_F_REVIVED)) == 0,
              tag .. "-enemy-round-bits-" .. s .. ": flags are " .. f)
    end
    -- Volatile fields are cleared whatever the slot holds.
    H.check(H.u8("cb_mark", s) == CB_NO_MARK,
            tag .. "-enemy-mark-" .. s .. ": cb_mark is " ..
            H.u8("cb_mark", s) .. ", not the no-mark sentinel; zero would " ..
            "name enemy 0")
    for _, n in ipairs({ "cb_init", "cb_tie", "cb_st_incap", "cb_st_speed",
                         "cb_st_pois_sil", "cb_st_blind", "cb_mark_meta",
                         "cb_limit" }) do
      H.check(H.u8(n, s) == 0,
              tag .. "-enemy-" .. n .. "-" .. s .. ": " .. H.u8(n, s))
    end
  end
  H.check(live > 0,
          tag .. "-enemy-populated: no enemy slot is live, so the enemy " ..
          "checks asserted nothing")
  return live
end

local function checkScalars(tag)
  local order = {}
  for i = 0, CB_MAX - 1 do order[i + 1] = H.u8("cb_order", i) end
  local identity = true
  for i = 1, CB_MAX do
    if order[i] ~= i - 1 then identity = false end
  end
  -- A DEFINED PERMUTATION, AND NOT A TURN ORDER. M2-F.1 has no initiative,
  -- so there is nothing to sort; the day one lands, this fails and says so.
  H.check(identity,
          tag .. "-order-identity: cb_order is {" .. listStr(order) ..
          "}, not the identity permutation")
  H.check(H.u8("cb_turn") == 0 and H.u8("cb_round") == 0
          and H.u8("cb_outcome") == 0,
          tag .. "-round-state: round=" .. H.u8("cb_round") .. " turn=" ..
          H.u8("cb_turn") .. " outcome=" .. H.u8("cb_outcome"))
  for i = 0, CB_MAX - 1 do
    H.check(H.u8("act_tseq", i) == CB_EMPTY,
            tag .. "-tseq-" .. i .. ": a target-sequence entry is " ..
            H.u8("act_tseq", i) .. ", not consumed")
    H.check(H.u8("cb_vis_pose", i) == 0,
            tag .. "-pose-" .. i .. ": displayed pose is " ..
            H.u8("cb_vis_pose", i) .. ", not IDLE_A")
  end
  for _, n in ipairs({ "act_actor", "act_target", "act_react_src" }) do
    H.check(H.u8(n) == CB_EMPTY,
            tag .. "-" .. n .. ": holds slot " .. H.u8(n) ..
            "; zero or any live index would name a real combatant")
  end
  for _, n in ipairs({ "act_ability", "act_kind", "act_stage", "act_hit_idx",
                       "act_hits", "act_dmg_lo", "act_dmg_hi", "act_flags",
                       "act_mark_roll", "act_cost_paid", "act_committed",
                       "act_entry_done", "act_res_done", "act_sec_done" }) do
    H.check(H.u8(n) == 0, tag .. "-" .. n .. ": " .. H.u8(n))
  end
  -- A ZERO LFSR STATE IS A FIXED POINT: every draw would return zero for
  -- ever. Non-zero AND the approved value.
  local seed = {}
  for i = 0, 3 do seed[i + 1] = H.u8("rng_state", i) end
  local seedOk = true
  for i = 1, 4 do
    if seed[i] ~= RNG_SEED[i] then seedOk = false end
  end
  H.check(seedOk,
          tag .. "-rng-seed: rng_state is {" .. listStr(seed) ..
          "}, not the approved fixed seed")
  H.check(H.u8("rng_calls") == 0,
          tag .. "-rng-unused: rng_calls is " .. H.u8("rng_calls") ..
          "; a draw has been made, so a mechanic exists")
  H.check(H.u8("mark_draw") == CB_NO_MARK,
          tag .. "-mark-draw: " .. H.u8("mark_draw") ..
          "; zero would draw a mark over enemy 0")
end

H.mode("authentic")

H.run(function()
  -- The first scene load is 27.7 frames of forced blank.
  H.wait(60)

  -- ---- EXPLORATION, as the reference ----
  local exploreColours = frameColours()
  H.check(exploreColours >= 4,
          "exploration-is-rendered: the pre-battle frame shows " ..
          exploreColours .. " distinct colour(s)")
  H.check(#liveSprites() > 0,
          "exploration-has-sprites: no sprite is live before the battle")
  H.screenshot("combat-exploration")

  H.check(H.u8("bt_phase") == BT_PHASE_OFF,
          "exploration-no-battle: bt_phase is " .. H.u8("bt_phase"))

  -- ============================================================= ENTRY ====
  enterGesture()
  H.check(waitBattleVisible(),
          "battle-entered: no battle frame became visible (phase=" ..
          H.u8("bt_phase") .. " mask=" .. H.u8("ppu_mask") ..
          " fade=" .. H.u8("fade_level") .. ")")
  H.check(H.u8("bt_phase") == BT_PHASE_MENU,
          "battle-menu-phase: bt_phase is " .. H.u8("bt_phase"))

  checkParty("entry")
  checkEnemies("entry")
  checkScalars("entry")
  H.screenshot("combat-entry")

  -- The model is established INSIDE the overlay, so the bytes above its end
  -- belong to the entity table and must not have moved.
  H.check(H.addr("cbv_base") == 0x04A2,
          "model-base: cbv_base is " ..
          string.format("$%04X", H.addr("cbv_base")))
  H.check(H.addr("cbv_last") == 0x058C,
          "model-last: cbv_last is " ..
          string.format("$%04X", H.addr("cbv_last")))
  H.check(H.addr("cbv_last") < H.addr("bov_last") + 1,
          "model-contained: the model ends past the M2-E overlay")

  -- ==================== AN ENVIRONMENT CHANGE PRESERVES EVERYTHING =======
  -- **THE PRESERVATION HALF NEEDS NO INJECTION**, which is what makes it
  -- checkable authentically: all 235 bytes must be byte-identical across a
  -- SELECT, because `cb_initialize` writes nothing at all on that path.
  local beforeEnv = modelBytes()
  local wasEnv = H.u8("bt_sel") & 0x0F
  H.check(nextEnvironment(), "env-recomposed: the environment change never "
          .. "settled")
  H.check((H.u8("bt_sel") & 0x0F) ~= wasEnv,
          "env-changed: the environment is still " .. wasEnv ..
          ", so this check asserted nothing")
  local afterEnv = modelBytes()
  local envDiff = diffOffsets(beforeEnv, afterEnv)
  H.check(#envDiff == 0,
          "env-preserves-model: an environment change wrote " .. #envDiff ..
          " model byte(s) at offset(s) {" .. listStr(envDiff) .. "}")
  H.check((H.u8("bt_flags") & BT_F_NEWFORM) == 0,
          "env-no-formation-signal: SELECT raised BT_F_NEWFORM, so the two " ..
          "selectors would be indistinguishable")
  H.screenshot("combat-environment-changed")

  -- ==================== REPEATED FORMATION REPLACEMENT ===================
  -- Walk the whole cycle and re-check the model after every change. The
  -- cycle returns to the starting formation, which is the shared-definition
  -- case at its strongest: the incoming formation is one already seen.
  local partyBefore = {}
  for i = 0, PTY_MAX - 1 do
    partyBefore[i] = {}
    for _, n in ipairs(CB_ARRAYS) do
      partyBefore[i][n] = H.u8(n, i)
    end
  end

  local seenForms, changes = {}, 0
  local startForm = H.u8("bt_sel") >> 4
  for _ = 1, 5 do
    H.check(nextFormation(),
            "form-recomposed-" .. changes .. ": the formation change never " ..
            "settled")
    changes = changes + 1
    local form = H.u8("bt_sel") >> 4
    seenForms[form] = true
    local tag = "form" .. form
    checkEnemies(tag)
    checkScalars(tag)
    -- **THE PARTY IS PRESERVED, BYTE FOR BYTE.** Nothing here can prove it
    -- was not simply re-derived -- the values would be identical either way
    -- while no mechanic writes a party `cb_*` field -- and
    -- `break_combat_party_rederived.py` is the control that distinguishes
    -- them, with an injected value, instrumented. This is the observable
    -- half.
    for i = 0, PTY_MAX - 1 do
      for _, n in ipairs(CB_ARRAYS) do
        H.check(H.u8(n, i) == partyBefore[i][n],
                tag .. "-party-preserved-" .. n .. "-" .. i .. ": " ..
                H.u8(n, i) .. " was " .. partyBefore[i][n])
      end
    end
    H.check((H.u8("bt_flags") & BT_F_NEWFORM) == 0,
            tag .. "-signal-consumed: BT_F_NEWFORM is still set after the " ..
            "replacement, so a later environment change would wipe the " ..
            "enemies")
    H.screenshot("combat-formation-" .. form)
    if form == startForm and changes > 1 then break end
  end
  local nForms = 0
  for _ in pairs(seenForms) do nForms = nForms + 1 end
  H.check(nForms >= 4,
          "form-coverage: only " .. nForms .. " formation(s) were visited")
  H.check(changes >= 4,
          "form-repeats: only " .. changes .. " replacement(s) happened")

  -- ==================== COMMAND NAVIGATION AND THE ANIMATION =============
  -- §4 requires the accepted presentation animation still last 26 frames,
  -- because 022-C §6.3 did NOT adopt Candidate B's four-frame synthetic
  -- resolve window: M2-F.1 has no action resolution to put in it, so the
  -- accepted duration must be restored exactly rather than approximately.
  for _ = 1, 8 do
    if H.u8("bt_cmd") == 0 then break end
    H.press("up")
  end
  H.check(H.u8("bt_cmd") == 0,
          "anim-attack-selected: the cursor is on command " .. H.u8("bt_cmd"))
  H.press("a")
  H.check(H.u8("bt_phase") == BT_PHASE_TARGET,
          "anim-target-phase: bt_phase is " .. H.u8("bt_phase"))
  H.screenshot("combat-targeting")
  H.press("a")

  local started = H.frame()
  H.check(H.u8("bt_phase") == BT_PHASE_ANIM,
          "anim-phase: bt_phase is " .. H.u8("bt_phase") ..
          " immediately after the dispatch")
  H.screenshot("combat-animation")
  local length = nil
  for n = 1, 120 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_MENU then
      length = H.frame() - started
      break
    end
  end
  H.check(length ~= nil, "anim-returns: the animation never returned to the "
          .. "menu")
  if length ~= nil then
    H.meta("animation_frames", length)
    -- **THE 26-FRAME FIGURE IS THAT TOOL'S SAMPLING, NOT AN ABSOLUTE PHASE
    -- DURATION, AND PINNING IT HERE WOULD MEASURE SOMETHING ELSE.**
    -- 022-B's 26 comes from `qualify_dispatch_ordering.py`, which taps A and
    -- runs five frames before it starts counting, so it observes the tail of
    -- a phase whose timer is `BT_ANIM_FRAMES` = 32. This script starts
    -- counting on the first sample after the dispatch and therefore measures
    -- a LONGER interval by construction. Asserting 26 here would be the
    -- "cite the figure whose sample it came from" rule broken in the most
    -- ordinary way.
    --
    -- So the duration is RECORDED, and bounded only widely enough to catch a
    -- playback that hung or that halved -- the two failure modes 022-B
    -- actually saw, at 58 frames for Candidate A and a hang for two of its
    -- controls. **The comparable 26-frame claim is made by re-running
    -- `qualify_dispatch_ordering.py` against the final ROM**, which is the
    -- tool that produced the number.
    H.checkRange(length, 20, 40,
                 "anim-duration: the playback lasted " .. length ..
                 " frames, which is neither a hang nor the doubled " ..
                 "duration Candidate A produced; the comparable 26-frame " ..
                 "figure is qualify_dispatch_ordering.py's sampling and is " ..
                 "checked there")
  end

  -- The model must be untouched by a whole dispatch: no mechanic exists.
  checkEnemies("after-anim")
  checkScalars("after-anim")
  H.check(H.u8("rng_calls") == 0,
          "after-anim-rng-unused: rng_calls is " .. H.u8("rng_calls") ..
          " after a dispatch; nothing may draw yet")

  -- ==================== EXIT AND EXPLORATION RESTORATION =================
  H.press("start")
  local back = false
  for _ = 1, 400 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_OFF and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      H.wait(8)
      back = true
      break
    end
  end
  H.check(back, "battle-exited: exploration never came back (phase=" ..
          H.u8("bt_phase") .. " mask=" .. H.u8("ppu_mask") ..
          " fade=" .. H.u8("fade_level") .. ")")
  local returnedColours = frameColours()
  H.check(returnedColours >= 4,
          "exploration-restored: the returned frame shows " ..
          returnedColours .. " distinct colour(s); an all-black frame has " ..
          "exactly one, and M2-D shipped exactly that past a passing " ..
          "qualification")
  H.check(#liveSprites() > 0,
          "exploration-restored-sprites: no sprite is live after the return")
  H.screenshot("combat-exploration-restored")

  H.meta("model_base", string.format("$%04X", H.addr("cbv_base")))
  H.meta("model_bytes", CBV_SIZE)
  H.meta("formations_visited", nForms)
  H.meta("formation_replacements", changes)
end)
