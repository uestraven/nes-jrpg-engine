-- 024-E-R2 THE ENEMY ANIMATION, ON THE SCREEN. AUTHENTIC.
--
-- EXECUTION MODE: AUTHENTIC, declared below before `H.run`. Every action is a
-- controller press and nothing writes emulated memory, injects state, adds a
-- cheat or loads a save state; the mode guard REPLACES those entry points, so
-- an attempt would fail the run rather than quietly produce instrumented
-- evidence in the authentic directory.
--
-- WHAT THIS ADDS OVER THE EMULATED ORACLE, AND WHAT IT DELIBERATELY DOES NOT
--
-- `EmulatedEnemyArtwork` owns the per-CELL exactness: which cells belong to
-- which enemy, that each holds either its composited tile or the
-- battlefield's, that no cell outside an enemy is ever written, and the
-- cadence counts. All of that is nametable arithmetic and a second copy here
-- would be a second definition of the same oracle -- which this project has
-- paid for four times.
--
-- What only an unrelated emulator can establish is that the animation
-- REACHES THE FRAMEBUFFER. A correct nametable is not a visible change:
-- 020-D's enemies had every tile index right and were invisible, and M2-D's
-- command cursor was set in a variable and drawn nowhere. So the claims here
-- are pixel claims, made by DIFFERENCE -- the enemy's own screen region must
-- differ between a frame on which it is present and one on which it is
-- absent, and the rest of the battlefield must not.
--
-- **A $00-$3F PALETTE INDEX IS NOT AN RGB VALUE**, which is why nothing here
-- compares a PPU palette entry against a screen pixel. The difference method
-- needs no mapping and cannot pass on a build that draws nothing.
--
-- SEQUENTIAL CAPTURES. §9 asks for animated evidence of both reactions, so
-- the run captures a frame per step across one enemy attack and one damage
-- reaction. Each is the frame this authentic run actually rendered.

local CB_EMPTY, CB_ENEMY_BASE, CB_ENEMY_MAX = 0xFF, 4, 4
local CB_F_LIVE, CB_F_ALIVE = 0x01, 0x04
local PTY_MAX = 4
local BT_NO_MARK = 0xFF
local BT_PHASE_OFF, BT_PHASE_MENU = 0, 2
local BT_PHASE_TARGET, BT_PHASE_ANIM = 4, 5
local BT_CMD_DEFEND = 3
-- Mirrored from world.inc and pinned by
-- `HostBattleTimingMirror.test_every_harness_timing_literal_matches_world_inc`.
local BT_ANIM_FRAMES = 48
local BT_HURT_FRAMES = 20
-- F5-PRES-001 needs the reading hold too: the struck set is recorded during
-- playback and the reaction arms after it, so a window of ANIM alone cannot
-- reach the arming frame.
local BT_READ_FRAMES = 48

-- The battlefield region, in tiles. BATTLE_SCENE.md §4.
local FIELD_ROWS, FIELD_COLS = 18, 32

-- ------------------------------------------------------------------ helpers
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

--- 027-C: the DEFEATED enemies, as a mask, read the way the runtime reads it.
local function defeatedMask()
  local m = 0
  for i = 0, CB_ENEMY_MAX - 1 do
    local f = H.u8("cb_flags", CB_ENEMY_BASE + i)
    if (f & CB_F_LIVE) ~= 0 and (f & CB_F_ALIVE) == 0 then
      m = m | (1 << i)
    end
  end
  return m
end

--- B HELD + SELECT: the in-battle formation gesture. Returns the new
--- formation index, or nil if the gesture did not take.
local function nextFormation()
  local was = H.u8("bt_sel") >> 4
  -- **THE GESTURE IS READ IN THE MENU PHASE ONLY.** `cb_diag_request`
  -- returns at its first test unless `bt_phase` is MENU, so a press made
  -- while an action is playing back is simply discarded -- and a draft of
  -- this helper pressed straight after the attack-cadence block, had the
  -- press ignored, and reported "the gesture never recomposed the scene".
  for _ = 1, 300 do
    if H.u8("bt_phase") == BT_PHASE_MENU and H.u8("pad1") == 0 then break end
    H.wait(1)
  end
  H.holdMany({ "b", "select" }, 2)
  H.holdMany({}, 2)
  for _ = 1, 300 do
    H.wait(1)
    if (H.u8("bt_sel") >> 4) ~= was and H.u8("bt_phase") == BT_PHASE_MENU
       and H.u8("ppu_mask") ~= 0 then
      H.wait(6)
      return H.u8("bt_sel") >> 4
    end
  end
  return nil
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

--- The battlefield's tiles, so a CHANGED REGION can be located without
--- carrying a second copy of the per-enemy range table.
local function fieldTiles()
  local out = {}
  for i = 0, FIELD_ROWS * FIELD_COLS - 1 do
    out[i + 1] = H.ppu8(0x2000 + i)
  end
  return out
end

--- Which battlefield cells differ between two tile snapshots.
local function changedCells(a, b)
  local out = {}
  for i = 1, FIELD_ROWS * FIELD_COLS do
    if a[i] ~= b[i] then
      out[#out + 1] = { col = (i - 1) % FIELD_COLS, row = (i - 1) // FIELD_COLS }
    end
  end
  return out
end

local function boundingBox(cells)
  if #cells == 0 then return nil end
  local c0, c1, r0, r1 = 99, -1, 99, -1
  for _, c in ipairs(cells) do
    if c.col < c0 then c0 = c.col end
    if c.col > c1 then c1 = c.col end
    if c.row < r0 then r0 = c.row end
    if c.row > r1 then r1 = c.row end
  end
  return { c0 = c0, c1 = c1, r0 = r0, r1 = r1,
           w = c1 - c0 + 1, h = r1 - r0 + 1 }
end

--- A CRC of the pixels inside a tile rectangle, from the real framebuffer.
local function regionCrc(box)
  local buf = emu.getScreenBuffer()
  local parts = {}
  for y = box.r0 * 8, box.r1 * 8 + 7 do
    local row = {}
    for x = box.c0 * 8, box.c1 * 8 + 7 do
      row[#row + 1] = string.format("%06X", buf[y * 256 + x + 1] & 0xFFFFFF)
    end
    parts[#parts + 1] = table.concat(row)
  end
  return H.crc32(table.concat(parts, "\n"))
end

--- A CRC of the whole battlefield EXCEPT a rectangle, so "nothing else moved"
--- is a pixel claim rather than a tile claim.
local function outsideCrc(box)
  local buf = emu.getScreenBuffer()
  local parts = {}
  for y = 0, FIELD_ROWS * 8 - 1 do
    local row = {}
    for x = 0, 255 do
      local inBox = box ~= nil
                    and x >= box.c0 * 8 and x <= box.c1 * 8 + 7
                    and y >= box.r0 * 8 and y <= box.r1 * 8 + 7
      -- SPRITES ARE EXCLUDED BY EXCLUDING THEIR ROWS? No -- the party stands
      -- in the battlefield region too, and its own flicker is C1's business.
      -- Columns 0..15 hold no party member (they are on the RIGHT), so the
      -- claim is made over the ENEMY HALF only and says so.
      if not inBox and x < 128 then
        row[#row + 1] = string.format("%06X", buf[y * 256 + x + 1] & 0xFFFFFF)
      end
    end
    parts[#parts + 1] = table.concat(row)
  end
  return H.crc32(table.concat(parts, "\n"))
end

--- Press a party turn: the command, then confirm. ATTACK is cursor row 0 and
--- the scene opens on it, so no navigation is needed.
local function pressPartyTurn()
  H.press("a")
  H.press("a")
end

--- Advance until an enemy owns a published action, driving party turns.
local function runToEnemyAction(limit)
  for _ = 1, (limit or 2400) do
    local a = H.u8("act_actor")
    if a ~= CB_EMPTY and a >= CB_ENEMY_BASE and H.u8("act_stage") ~= 0 then
      return a - CB_ENEMY_BASE
    end
    if a ~= CB_EMPTY and a < PTY_MAX
       and (H.u8("bt_phase") == BT_PHASE_MENU
            or H.u8("bt_phase") == BT_PHASE_TARGET)
       and H.u8("bt_timer") == 0 and H.u8("act_stage") == 0 then
      pressPartyTurn()
    else
      H.wait(1)
    end
  end
  return nil
end

-- =========================================================================
H.mode("authentic")

H.run(function()
  H.wait(60)
  enterGesture()
  H.check(waitBattleVisible(), "anim-entered: the battle never became visible")
  H.check(H.u8("anm_shake") == BT_NO_MARK,
          "anim-nothing-hidden-at-entry: anm_shake is " ..
          H.u8("anm_shake") .. ", so an enemy is recorded as blanked before " ..
          "anything has been erased -- zero would name enemy 0")
  H.check(H.u8("anm_eleft") == 0,
          "anim-no-pass-at-entry: anm_eleft is " .. H.u8("anm_eleft"))

  -- ================= THE STRUCK ENEMY'S DAMAGE REACTION ==================
  -- A party ATTACK that applies damage records the struck enemy in `bt_ehit`.
  --
  -- **`bt_ehit` IS A SET SINCE F5-PRES-001, NOT A SENTINEL INDEX, AND BOTH
  -- OF THIS BLOCK'S PREMISES EXPIRED WITH THAT.** `e ~= BT_NO_MARK` was the
  -- sentinel test and is now satisfied by the EMPTY set, so it broke on the
  -- first frame of every attack and reported enemy 0 as struck. And the mask
  -- is written by `do_apply` during PLAYBACK, 48 frames before
  -- `bt_hurt_tick` arms the reaction from the non-ANIM arm -- the two used to
  -- coincide, because the reaction wrote the byte itself. Measured
  -- single-target: mask at playback frame 1, armed at 49, blanked 49-60,
  -- restored at 61, released at 68. So the watch below must start when the
  -- reaction ARMS, not when the mask appears, or it closes 21 frames early
  -- and reports a correct engine as never changing a tile.
  -- **AND THE THIRD PREMISE EXPIRED AT 027-C: THE CREATURE MUST SURVIVE.**
  -- A defeated enemy's artwork is removed PERMANENTLY -- the final damage
  -- reaction IS the disappearance -- and it is removed on the frame
  -- `cb_flags` loses ALIVE, during the apply, which is before
  -- `bt_hurt_tick` arms anything. So on formation 0 the creature was
  -- already gone by the time `atRest` was re-sampled at the arming frame,
  -- nothing changed afterwards, and a correct engine reported "the struck
  -- enemy's artwork never changed a single battlefield tile".
  --
  -- A GRUB has 18 HP and a party ATTACK lands 19, so formation 0 cannot
  -- produce a survivor at all. MIXED can: its CRAWLER has 46 and takes
  -- several hits, AND it has neighbours, which is what the
  -- `anim-reaction-neighbours-still` claim needs. Same reasoning as 026-B's
  -- "measure on the WARDEN": an enemy that dies to the hit under
  -- observation cannot demonstrate a transient.
  local form = nextFormation()
  H.check(form ~= nil,
          "anim-formation-gesture: B held + SELECT never recomposed the " ..
          "scene, so the survivor formation was never reached")
  H.meta("formation", tostring(form))

  local struck, atRest = nil, nil
  for _ = 1, 10 do
    atRest = fieldTiles()
    pressPartyTurn()
    for _ = 1, BT_ANIM_FRAMES + BT_READ_FRAMES do
      H.wait(1)
      local e = H.u8("bt_ehit")
      if e ~= 0 then
        -- Only a SURVIVOR demonstrates the transient. A casualty is a
        -- different claim and `EmulatedBattleOutcomes` owns it.
        if (e & defeatedMask()) == 0 then struck = e end
        break
      end
    end
    if struck ~= nil then break end
  end
  H.check(struck ~= nil,
          "anim-reaction-reached: no party attack ever struck an enemy " ..
          "that survived it")

  -- Advance to the frame the countdown is actually armed on, and re-sample
  -- the resting field there: the playback in between moves the acting
  -- member's sprites, which is not what this region oracle is about.
  local armed = false
  if struck ~= nil then
    for _ = 1, BT_ANIM_FRAMES + BT_READ_FRAMES do
      if H.u8("anm_kind") == 1 and H.u8("anm_timer") ~= 0 then
        armed = true; break
      end
      H.wait(1)
    end
    atRest = fieldTiles()
  end
  H.check(armed,
          "anim-reaction-armed: the struck set was " .. tostring(struck) ..
          " and `bt_hurt_tick` never armed a countdown, so no reaction " ..
          "could be drawn at all")

  local reactionBox, presentCrc, absentCrc, outsidePresent, outsideAbsent
  local reactionSteps, reactionAbsentFrames = 0, 0
  if struck ~= nil then
    -- Locate the creature by what CHANGES, then watch that region's pixels.
    for step = 1, BT_HURT_FRAMES + 10 do
      H.wait(1)
      local now = fieldTiles()
      local cells = changedCells(atRest, now)
      local box = boundingBox(cells)
      if box ~= nil and reactionBox == nil then
        reactionBox = box
        absentCrc = regionCrc(box)
        outsideAbsent = outsideCrc(box)
        reactionAbsentFrames = 1
        H.screenshot("anim-reaction-absent")
      elseif box ~= nil then
        reactionAbsentFrames = reactionAbsentFrames + 1
      elseif reactionBox ~= nil and presentCrc == nil then
        presentCrc = regionCrc(reactionBox)
        outsidePresent = outsideCrc(reactionBox)
        H.screenshot("anim-reaction-present")
      end
      if step <= 8 then
        H.screenshot(string.format("anim-reaction-step-%02d", step))
        reactionSteps = reactionSteps + 1
      end
      if presentCrc ~= nil then break end
    end

    H.check(reactionBox ~= nil,
            "anim-reaction-region: the struck enemy's artwork never changed " ..
            "a single battlefield tile")
    if reactionBox ~= nil then
      H.check(reactionBox.w <= 10 and reactionBox.h <= 10,
              "anim-reaction-localised: the changed region is " ..
              reactionBox.w .. "x" .. reactionBox.h ..
              " tiles, which is larger than the largest authored creature " ..
              "(10x10) -- more than one enemy moved")
      H.check(reactionBox.c1 < 16,
              "anim-reaction-enemy-half: the changed region reaches column " ..
              reactionBox.c1 .. ", which is the party's half of the field")
      H.meta("reaction_box", reactionBox.w .. "x" .. reactionBox.h ..
                             " at (" .. reactionBox.c0 .. "," ..
                             reactionBox.r0 .. ")")
      H.meta("reaction_absent_frames", reactionAbsentFrames)
    end
    -- **THE PIXEL CLAIM, BY DIFFERENCE.** No palette-index-to-RGB mapping is
    -- needed and none exists here.
    H.check(presentCrc ~= nil and absentCrc ~= nil
            and presentCrc ~= absentCrc,
            "anim-reaction-on-screen: the struck enemy's own screen region " ..
            "is pixel-identical with its artwork present and absent, so the " ..
            "reaction did not reach the framebuffer")
    H.check(outsidePresent ~= nil and outsideAbsent ~= nil
            and outsidePresent == outsideAbsent,
            "anim-reaction-neighbours-still: the rest of the enemy half of " ..
            "the battlefield changed on screen while one creature reacted")
  end

  -- ======================= THE ACTING ENEMY'S ATTACK =====================
  local actor = runToEnemyAction()
  H.check(actor ~= nil, "anim-attack-reached: no enemy ever acted")
  local attackSteps, attackAbsences = 0, 0
  if actor ~= nil then
    local defending = H.u8("act_kind") == BT_CMD_DEFEND
    H.meta("attack_actor", actor)
    H.meta("attack_was_defend", defending and 1 or 0)
    local rest = fieldTiles()
    local seen, wasAbsent = {}, false
    local attackBox, aPresent, aAbsent = nil, nil, nil
    for step = 1, BT_ANIM_FRAMES do
      H.wait(1)
      local now = fieldTiles()
      local box = boundingBox(changedCells(rest, now))
      if box ~= nil then
        if not wasAbsent then attackAbsences = attackAbsences + 1 end
        wasAbsent = true
        if attackBox == nil then
          attackBox = box
          aAbsent = regionCrc(box)
        end
      else
        wasAbsent = false
        if attackBox ~= nil and aPresent == nil then
          aPresent = regionCrc(attackBox)
        end
      end
      if step % 6 == 0 and attackSteps < 8 then
        H.screenshot(string.format("anim-attack-step-%02d", step))
        attackSteps = attackSteps + 1
      end
      seen[#seen + 1] = (box ~= nil) and 1 or 0
    end

    if defending then
      -- §4: an enemy's DEFEND must be distinguishable, and the distinction
      -- is that nothing strikes.
      H.check(attackAbsences == 0,
              "anim-defend-still: a DEFENDING enemy's artwork left the " ..
              "screen " .. attackAbsences .. " time(s); §4 requires it be " ..
              "distinguishable from an offensive action")
    else
      H.check(attackAbsences > 1,
              "anim-attack-pulses: the acting enemy's artwork left the " ..
              "screen " .. attackAbsences .. " time(s); the attack cadence " ..
              "is a repeated pulse and the reaction's single absence must " ..
              "stay distinguishable from it")
      H.check(aPresent ~= nil and aAbsent ~= nil and aPresent ~= aAbsent,
              "anim-attack-on-screen: the acting enemy's own screen region " ..
              "is pixel-identical with its artwork present and absent")
      if attackBox ~= nil then
        H.check(attackBox.w <= 10 and attackBox.h <= 10,
                "anim-attack-localised: the changed region is " ..
                attackBox.w .. "x" .. attackBox.h .. " tiles")
        H.meta("attack_box", attackBox.w .. "x" .. attackBox.h)
      end
    end
    H.meta("attack_absences", attackAbsences)
  end

  -- ============ F7-PRES-001: WHEN A CASUALTY LEAVES THE SCREEN ===========
  -- **THE ORDER, ON RENDERED FRAMES, FROM AN UNRELATED EMULATOR.** The
  -- 027-C defect put a lethally struck creature's removal at the instant
  -- `cb_flags` lost ALIVE -- inside `do_apply`, before playback -- so the
  -- attack animation played against empty ground. Every per-cell oracle
  -- passed on it, because every cell was correct and only the TIMING was
  -- wrong.
  --
  -- The claim is made from the battlefield's own tiles, sampled every frame
  -- against the presentation state the engine publishes, and the frames are
  -- captured so the sequence can be read rather than taken on trust. NO
  -- DURATION IS ASSERTED: a minimum gap would pass on a build that reached
  -- the events in the wrong order with a long enough pause between them.
  --
  -- Formation 0 is deliberate here, the opposite of the survivor the
  -- reaction block above needs: its creatures have 18 HP against a party
  -- hit's 19, so the first landed ATTACK is always lethal.
  -- The gesture CYCLES, so returning to formation 0 means pressing until it
  -- comes round again -- not pressing once. A draft called it unconditionally
  -- first and then looped, which left the scene one formation past the one it
  -- wanted and reported "the gesture never returned".
  for _ = 1, 6 do
    if (H.u8("bt_sel") >> 4) == 0 then break end
    if nextFormation() == nil then break end
  end
  H.checkEq(H.u8("bt_sel") >> 4, 0,
            "removal-formation: the gesture never returned to the lethal " ..
            "formation, so no lethal hit can be driven")

  -- **AN OWNED TURN, WITH THE CURSOR ON ATTACK.** `pressPartyTurn` above
  -- presses A twice and relies on the scene opening on ATTACK, which is true
  -- at entry and not after a formation gesture -- `bt_cmd` is not reset
  -- between actors. A draft pressed blind here, nothing was committed, and
  -- all eight captured frames came back with the same CRC: a run that
  -- observed nothing while reporting a missing removal.
  local function settled()
    -- **THE PREVIOUS ACTION'S REACTION IS STILL IN FLIGHT, AND IT PAINTS.**
    -- A draft sampled the reference field once an owned turn appeared, and
    -- the earlier block's reaction then completed its blank four frames into
    -- the recorded window -- reported as a removal during playback with
    -- `anm_kind` 0, which is indistinguishable from the defect under test.
    -- Settle on every producer: the resolver, the reading hold, the
    -- reaction latch, the struck set and the paint pass.
    for _ = 1, 600 do
      if H.u8("act_stage") == 0 and H.u8("bt_timer") == 0
         and H.u8("anm_kind") == 0 and H.u8("bt_ehit") == 0
         and H.u8("anm_eleft") == 0 then
        return true
      end
      H.wait(1)
    end
    return false
  end

  local function attackNow()
    if not settled() then return false end
    for _ = 1, 600 do
      local a = H.u8("act_actor")
      if a ~= CB_EMPTY and a < PTY_MAX
         and (H.u8("bt_phase") == BT_PHASE_MENU)
         and H.u8("bt_timer") == 0 and H.u8("act_stage") == 0 then
        for _ = 1, 8 do
          if H.u8("bt_cmd") == 0 then break end
          H.press("up")
        end
        if H.u8("bt_cmd") == 0 then
          H.press("a")
          H.press("a")
          return true
        end
      end
      H.wait(1)
    end
    return false
  end

  local victim, animFrames, firstGone, goneKind = nil, 0, nil, nil
  local goneAfterAnim = false
  local trace = ""
  local sawAnim, animEnded = false, false
  local before, rest = {}, nil
  for attempt = 1, 8 do
    for i = 0, CB_ENEMY_MAX - 1 do
      before[i] = H.u8("cb_flags", CB_ENEMY_BASE + i) & CB_F_ALIVE
    end
    -- **THE REFERENCE FIELD IS SAMPLED AFTER THE PRESSES, NOT BEFORE
    -- THEM.** `attackNow` waits for an owned turn, and an ENEMY can act
    -- inside that wait -- its attack cadence blanks and restores its own
    -- cells, which a reference taken earlier counts as this action's
    -- change. Measured: a first absence reported on frame 4 with the phase
    -- still ANIM and `anm_kind` 0, which reads exactly like the defect
    -- under test and was the harness looking at the wrong creature.
    if not attackNow() then break end
    rest = fieldTiles()
    trace = ""
    sawAnim, animEnded = false, false
    animFrames = 0
    for step = 1, BT_ANIM_FRAMES + BT_READ_FRAMES + 40 do
      H.wait(1)
      local inAnim = H.u8("bt_phase") == BT_PHASE_ANIM
      if step <= 12 then
        trace = trace .. step .. ":p" .. H.u8("bt_phase") ..
                "s" .. H.u8("act_stage") .. "e" .. H.u8("bt_ehit") ..
                "q" .. H.u8("q_which") .. "l" .. H.u8("anm_eleft") ..
                "f" .. H.u8("cb_flags", CB_ENEMY_BASE) ..
                "a" .. H.u8("act_actor") .. "k" .. H.u8("act_kind") ..
                "t" .. H.u8("bt_timer") .. " "
      end
      if inAnim then sawAnim = true; animFrames = animFrames + 1
      elseif sawAnim then animEnded = true end
      -- The victim is whichever creature lost ALIVE during this action.
      if victim == nil then
        for i = 0, CB_ENEMY_MAX - 1 do
          if before[i] ~= 0
             and (H.u8("cb_flags", CB_ENEMY_BASE + i) & CB_F_ALIVE) == 0 then
            victim = i
            H.meta("removal_victim", tostring(i))
            H.meta("removal_died_in_anim", tostring(inAnim))
          end
        end
      end
      -- Absence is read from the SCREEN's own tiles: any cell of the
      -- battlefield that changed inside the victim's region.
      if victim ~= nil and firstGone == nil then
        local cells = changedCells(rest, fieldTiles())
        if #cells > 0 then
          firstGone = step
          goneKind = H.u8("anm_kind")
          -- CAPTURED AT THE CHANGE. A draft read `animEnded` after the
          -- loop, by which time it is true of every run, so the DP01 check
          -- passed while the recorded metadata said the animation had not
          -- ended.
          goneAfterAnim = animEnded
          H.meta("removal_first_absent_frame", tostring(step))
          H.meta("removal_anm_kind_then", tostring(goneKind))
          H.meta("removal_anim_had_ended", tostring(animEnded))
          H.meta("removal_changed_cells", tostring(#cells))
          H.meta("removal_first_cell", cells[1].col .. "," .. cells[1].row)
          H.meta("removal_state", "phase=" .. H.u8("bt_phase") ..
                 " stage=" .. H.u8("act_stage") ..
                 " ehit=" .. H.u8("bt_ehit") ..
                 " qwhich=" .. H.u8("q_which") ..
                 " eleft=" .. H.u8("anm_eleft") ..
                 " alive=" .. H.u8("cb_flags", CB_ENEMY_BASE) .. "," ..
                 H.u8("cb_flags", CB_ENEMY_BASE + 1) .. "," ..
                 H.u8("cb_flags", CB_ENEMY_BASE + 2) .. "," ..
                 H.u8("cb_flags", CB_ENEMY_BASE + 3))
          H.screenshot("removal-first-absent")
        end
      end
      if step <= 8 then
        H.screenshot(string.format("removal-step-%02d", step))
      end
      if firstGone ~= nil and animEnded then break end
    end
    if victim ~= nil then break end
  end

  H.meta("removal_trace", trace)
  H.check(victim ~= nil,
          "removal-lethal-hit: no party attack killed a creature, so the " ..
          "order could not be observed")
  H.check(firstGone ~= nil,
          "removal-happened: the defeated creature's artwork never left " ..
          "the battlefield")
  if victim ~= nil and firstGone ~= nil then
    -- DP01: the animation COMPLETED before anything was removed.
    H.check(goneAfterAnim,
            "removal-after-playback: the battlefield changed on frame " ..
            firstGone .. " while the attack was still being played back, " ..
            "so the disappearance preceded the animation")
    -- DP02: and what removed it is the damage reaction.
    H.checkEq(goneKind, 1,
              "removal-carried-by-the-reaction: anm_kind was " ..
              tostring(goneKind) .. " on the frame the creature left, so " ..
              "the removal is not the damage feedback")
  end

  -- ================= NOTHING IS LEFT BEHIND AFTER THE ACTION =============
  for _ = 1, BT_ANIM_FRAMES * 3 do
    H.wait(1)
    if H.u8("act_stage") == 0 and H.u8("bt_timer") == 0 then break end
  end
  -- **"NOTHING IS HIDDEN" BECAME "ONLY THE DEFEATED ARE HIDDEN", AND THAT
  -- IS STRICTER RATHER THAN LOOSER.** 020-E.1 §4 forbids an UNEXPLAINED
  -- graphic remaining; 027-C gives exactly one explanation for an absent
  -- creature -- it was defeated -- and a defeated enemy is never repainted,
  -- so `anm_shake` keeps naming the last blank pass's subject. Comparing
  -- the hidden SET against the DEFEATED set says both halves at once: no
  -- survivor may be hidden, and every casualty must be.
  H.checkEq(H.u8("q_which"), defeatedMask(),
            "anim-nothing-hidden-after: the hidden set is " ..
            H.u8("q_which") .. " and the defeated set is " ..
            defeatedMask() .. " -- a survivor is erased, or a casualty is " ..
            "still drawn")
  H.check(H.u8("anm_eleft") == 0,
          "anim-no-pass-after: a paint pass is still in progress")
  H.screenshot("anim-settled")

  -- The queue contract: the paint takes only frames nothing else queued, so
  -- a text update can never lose a WHOLE-command refusal to it.
  H.check(H.u8("wtext_refused") == 0,
          "anim-no-text-refusal: wtext_refused is " ..
          H.u8("wtext_refused") .. "; the enemy paint cost a text update " ..
          "its place in the frame budget")
  H.check(H.u8("str_overflow") == 0,
          "anim-no-queue-overflow: str_overflow is " .. H.u8("str_overflow"))

  H.meta("reaction_steps_captured", reactionSteps)
  H.meta("attack_steps_captured", attackSteps)
end)
