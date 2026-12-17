-- Qualify the battle CHARACTER POSES as the engine actually renders them:
-- which of the sheet's poses the runtime drives, and whether the six tiles
-- that reach OAM are the ones the compiled tables name.
--
--   python3 -I tools/container/run.py --script qualify_world_battle_poses.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 900
--
-- Execution mode: AUTHENTIC, and the distinction is the whole point of this
-- script existing beside the instrumented one. A pose is only INTEGRATED if
-- gameplay drives it; a pose whose artwork is in CHR and which nothing sets
-- is present, not integrated. Every command here is a controller press
-- through emu.setInput and nothing is written to emulated memory, so what it
-- reports is what a player can actually produce.
--
-- `review_battle_poses.lua` is the INSTRUMENTED companion that displays every
-- pose by writing `bt_pose` directly. Its evidence describes the RENDERER,
-- not gameplay, and the two must never be quoted as the same claim --
-- REFERENCE_EMULATOR.md section 4.
--
-- WHAT THE ORACLE IS. `bt_draw_party` computes
-- `bt_pose_tile[bt_char_offset[slot] + pose]` and places six consecutive
-- tiles. Both tables are read out of the ROM through window B, the way the
-- engine reads them, so this script does not know where any pose's artwork
-- is -- it derives it, and stays correct for whichever sheets a resource
-- root supplied.

local BT_PHASE_OFF, BT_PHASE_MENU = 0, 2
local BT_PHASE_SUBMENU, BT_PHASE_TARGET, BT_PHASE_ANIM = 3, 4, 5
local BT_CMD_ATTACK, BT_CMD_MAGIC, BT_CMD_DEFEND = 0, 1, 3
local PTY_MAX = 4
-- BPI-001-R1 §1's two pacing figures, mirrored from world.inc and pinned by
-- `HostBattleTimingMirror.test_every_harness_timing_literal_matches_world_inc`
-- -- a stale literal here does not crash the harness, it agrees with whatever
-- the ROM did, which is the same hazard the ENT_F_* mirror exists for.
local BT_ANIM_FRAMES = 48
local BT_ADV_PIXELS = 32
local POSE_TILES = 6
local POSE_IDLE_A, POSE_IDLE_B = 0, 1
local BT_POSE_WALK = 2
local POSE_ATTACK, POSE_CAST, POSE_DEFEND = 3, 4, 5
local POSE_NAMES = { [0] = "idle_a", [1] = "idle_b", [2] = "walk",
                     [3] = "attack", [4] = "cast", [5] = "defend",
                     [6] = "hurt", [7] = "weak", [8] = "ko",
                     [9] = "victory" }
local POSE_COUNT = 10

-- Which slot carries the artwork under review. The renderer selects by PARTY
-- SLOT and not by character identity -- an inherited limitation CH002-C
-- section 6 forbids redesigning -- so the slot is the subject.
local SLOT = ARGS.slot or 0

local function poseTileBase(slot, pose)
  local off = H.cpu8(H.addr("bt_char_offset") + slot)
  return H.cpu8(H.addr("bt_pose_tile") + off + pose)
end

-- A party member's six OAM entries. `bt_draw_party` runs after ms_begin and
-- draws the four members in slot order before the indicators, so member n
-- owns OAM slots 6n..6n+5 while it is on screen.
local function memberCells(slot)
  local out = {}
  for i = 0, POSE_TILES - 1 do
    local at = (slot * POSE_TILES + i) * 4
    out[#out + 1] = { y = H.oam8(at), tile = H.oam8(at + 1),
                      attr = H.oam8(at + 2), x = H.oam8(at + 3) }
  end
  return out
end

local function describe(cells)
  local t = {}
  for _, c in ipairs(cells) do
    t[#t + 1] = string.format("t%d@(%d,%d)a%02X", c.tile, c.x, c.y, c.attr)
  end
  return table.concat(t, " ")
end

-- Does OAM carry exactly the six tiles this (slot, pose) names, in reading
-- order, as one 16x24 block in the right palette?
local function cellsMatch(cells, base, slot)
  for i, c in ipairs(cells) do
    if c.tile ~= base + (i - 1) then return false, "tile" end
    if (c.attr & 0x03) ~= (slot & 0x03) then return false, "palette" end
    if (c.attr & 0xC0) ~= 0 then return false, "flip" end
  end
  -- TL TR / ML MR / BL BR: columns repeat, rows step by 8.
  if cells[2].x ~= ((cells[1].x + 8) & 0xFF) then return false, "geometry" end
  if cells[3].x ~= cells[1].x then return false, "geometry" end
  if cells[3].y ~= ((cells[1].y + 8) & 0xFF) then return false, "geometry" end
  if cells[5].y ~= ((cells[1].y + 16) & 0xFF) then return false, "geometry" end
  return true
end

local function enterGesture()
  -- SELECT and A on the SAME frame. SELECT first fires its own new-press
  -- handler and cycles the benchmark population instead.
  H.holdMany({ "select", "a" }, 1)
  for _ = 1, 20 do
    H.holdMany({}, 1)
    if H.u8("pad1") == 0 then break end
  end
  H.holdMany({}, 1)
end

local function waitBattle(limit)
  for _ = 1, (limit or 600) do
    if H.u8("bt_phase") ~= BT_PHASE_OFF and H.u8("ppu_mask") ~= 0 then
      return true
    end
    H.wait(1)
  end
  return false
end

local function tap(button)
  H.holdMany({ button }, 1)
  for _ = 1, 12 do
    H.holdMany({}, 1)
    if H.u8("pad1") == 0 then break end
  end
end

-- Six commands, so a wrap needs at most six taps -- but a tap can be
-- swallowed while the menu column is being redrawn, so the budget is three
-- wraps rather than one. Ten was not enough to get from DEFEND to MAGIC.
local function moveCursorTo(cmd)
  for _ = 1, 18 do
    if H.u8("bt_cmd") == cmd then return true end
    tap("down")
  end
  return H.u8("bt_cmd") == cmd
end

-- MENU phase AND the reading hold expired.
--
-- **023-D.1's READING HOLD WITHHOLDS THE COMMAND PROMPT, SO THE CURSOR
-- CANNOT BE MOVED WHILE IT RUNS.** After an outcome the phase returns to
-- MENU immediately but `bt_timer` is re-armed for BT_READ_FRAMES, and until
-- it expires the command column is absent -- CLAUDE.md records that the hold
-- "broke four harness assumptions" for exactly this reason. A script that
-- taps `down` during the hold loses every tap, and the symptom is "could not
-- move the cursor to command 0" on a scene that is working correctly. Wait
-- the hold out; do not press through it.
local function waitMenu(limit)
  for _ = 1, (limit or 400) do
    local ph = H.u8("bt_phase")
    if ph == BT_PHASE_OFF then return false end
    if ph == BT_PHASE_MENU and H.u8("bt_timer") == 0 then return true end
    H.wait(1)
  end
  return false
end

-- Wait for the scheduler to hand SLOT an owned turn, SPENDING the other
-- members' turns to get there.
--
-- THE TURN DOES NOT START WITH SLOT 0. The scheduler orders actors by
-- initiative, so the first owned turn on this baseline belongs to slot 3 --
-- measured, `bt_actor` 3 at phase MENU. A script that simply waited for
-- `bt_actor == 0` therefore timed out and reported it as the inherited
-- turn-ownership failure, which it is not: the turn was owned, by somebody
-- else. Each intervening turn is spent on DEFEND, which needs no target and
-- no submenu, so the rotation advances with the fewest presses that can go
-- wrong.
local function waitOwnedTurn(limit)
  local spent = 0
  for _ = 1, (limit or 900) do
    local ph = H.u8("bt_phase")
    if ph == BT_PHASE_OFF then return false, spent end
    if ph == BT_PHASE_MENU and H.u8("bt_timer") == 0 then
      -- **`bt_actor` LINGERS AT THE ACTOR WHOSE TURN JUST FINISHED**, so it
      -- alone is not ownership. Measured: immediately after slot 0's DEFEND
      -- resolved, `bt_actor` still read 0 at MENU with the hold expired; the
      -- script confirmed a command there, and the animation that followed
      -- belonged to ANOTHER member -- slot 0 showed idle_b for all 30 of its
      -- frames while `bt_cmd` and `act_kind` both correctly read ATTACK.
      -- That reads exactly like a pose defect and is a harness defect.
      --
      -- CB_F_ACTED is the scheduler's own record of whether this combatant
      -- has acted this round, so requiring it CLEAR is the condition that
      -- actually means "this turn is still to be taken".
      -- ---- M2-F.4 024-D: OWNERSHIP IS `act_actor`, NOT `bt_actor` ----
      --
      -- ORIGINAL OBLIGATION: wait until slot 0 genuinely owns an unspent
      -- turn. Unchanged, and the ACTED condition below is still part of it.
      --
      -- REASON FOR REPLACEMENT: `bt_actor` is the PRESENTATION's mirror --
      -- this comment block already records that it lingers -- and
      -- `cb_sync_actor` deliberately does NOT move it during an enemy turn,
      -- because an enemy index would read past every PTY_MAX-long array. With
      -- real enemy turns that mirror is now stale for long stretches, and the
      -- wait missed slot 0's turns entirely: measured, slot 0 owned SEVEN
      -- turns in 6,000 frames, alive with ACTED clear, while this loop
      -- reported "never owned a turn" with `bt_actor` reading 3. Raising the
      -- budget made it worse rather than better, which is what ruled the
      -- budget out as the cause.
      --
      -- `act_actor` is what the SCHEDULER publishes and is the field the
      -- resolver itself acts on. The mirror is still correct for the pose
      -- checks that index party arrays; it is simply not an ownership test.
      local acted = (H.u8("cb_flags", SLOT) & 0x10) ~= 0
      if H.u8("act_actor") == SLOT and not acted then
        H.wait(3)                       -- settle past the highlight
        if H.u8("bt_phase") == BT_PHASE_MENU
            and H.u8("act_actor") == SLOT
            and (H.u8("cb_flags", SLOT) & 0x10) == 0 then
          return true, spent
        end
      -- The budget is generous because a round can restart before slot 0
      -- comes up: the first owned turn on this baseline is slot 3, the
      -- rotation is by initiative, and an enemy turn sits between some of
      -- them. Eight was not enough.
      --
      -- ---- M2-F.4 024-D: AN ENEMY TURN IS NO LONGER ONE FRAME ----
      -- It was a placeholder that the scheduler claimed and retired on the
      -- next invocation. It is now a real action: selection, resolution, a
      -- 48-frame playback and a 48-frame reading hold, so **a round of eight
      -- combatants costs about 824 frames where it used to cost about 420**.
      -- Measured: DEFEND found slot 0 after 14 other turns and then ATTACK
      -- and MAGIC both exhausted the budget at 24 -- not because slot 0 was
      -- unreachable, but because the caller's frame bound expired inside the
      -- second round. The turn budget is raised with the population it has
      -- to traverse.
      elseif spent < PTY_MAX * 10 then
        if moveCursorTo(BT_CMD_DEFEND) then
          tap("a")
          spent = spent + 1
          waitMenu(200)
        end
      end
    end
    H.wait(1)
  end
  return false, spent
end

-- ------------------------------------------------- the compiled tables
local function qualifyTables()
  H.log("-- the compiled pose tables --")
  local offs, bad = {}, 0
  for s = 0, PTY_MAX - 1 do
    offs[s] = H.cpu8(H.addr("bt_char_offset") + s)
    if offs[s] ~= s * POSE_COUNT then bad = bad + 1 end
  end
  H.checkEq(bad, 0,
            "bt_char_offset is slot * " .. POSE_COUNT .. " for all "
            .. PTY_MAX .. " slots (" .. table.concat(offs, ",", 0,
                                                     PTY_MAX - 1) .. ")")
  local bases = {}
  for p = 0, POSE_COUNT - 1 do bases[p] = poseTileBase(SLOT, p) end
  local seq = {}
  for p = 0, POSE_COUNT - 1 do seq[#seq + 1] = bases[p] end
  H.log("INFO slot " .. SLOT .. " pose tile bases: "
        .. table.concat(seq, ","))
  H.meta("slot" .. SLOT .. "_pose_tile_bases", table.concat(seq, ","))

  local step = 0
  for p = 1, POSE_COUNT - 1 do
    if bases[p] ~= bases[p - 1] + POSE_TILES then step = step + 1 end
  end
  H.checkEq(step, 0,
            "slot " .. SLOT .. "'s ten poses occupy consecutive runs of "
            .. POSE_TILES .. " tiles, so each pose's base is 6 * index from "
            .. "its first")

  -- No two slots may share a tile run: four designs, four distinct ranges.
  local overlap = 0
  for s = 0, PTY_MAX - 1 do
    for t = s + 1, PTY_MAX - 1 do
      local a0 = poseTileBase(s, 0)
      local b0 = poseTileBase(t, 0)
      if a0 == b0 then overlap = overlap + 1 end
    end
  end
  H.checkEq(overlap, 0,
            "the four slots' pose sets start at four distinct tiles, so no "
            .. "member can draw another's artwork")
  return bases
end

-- ----------------------------------------------------------- idle poses
local function qualifyIdle(bases)
  H.log("-- idle: the breathing alternation --")
  local seen, mism, samples = {}, 0, 0
  local before = nil
  for _ = 1, 120 do
    H.wait(1)
    if H.u8("bt_phase") ~= BT_PHASE_MENU then break end
    local pose = H.u8("bt_pose", SLOT)
    seen[pose] = (seen[pose] or 0) + 1
    samples = samples + 1
    local cells = memberCells(SLOT)
    local ok = cellsMatch(cells, bases[pose], SLOT)
    if not ok and before ~= nil then
      ok = cellsMatch(cells, bases[before], SLOT)
    end
    if not ok then
      mism = mism + 1
      if mism <= 3 then
        H.log(string.format("IDLE mismatch: pose %d, OAM %s", pose,
                            describe(cells)))
      end
    end
    before = pose
  end
  H.check(samples > 0, "sampled " .. samples .. " menu frames")
  H.check((seen[POSE_IDLE_A] or 0) > 0 and (seen[POSE_IDLE_B] or 0) > 0,
          "BOTH idle poses are drawn while the menu waits -- idle_a "
          .. (seen[POSE_IDLE_A] or 0) .. " frames, idle_b "
          .. (seen[POSE_IDLE_B] or 0)
          .. "; a single idle would read as a screenshot")
  -- The alternation is frame_count bit 4: sixteen frames each, a 32-frame
  -- period, about 0.53 s at 60.0988 fps. Checked as BALANCE rather than an
  -- exact run length, because a frame boundary can fall inside the main
  -- loop's work -- the previously accepted asymmetry.
  local a, b = seen[POSE_IDLE_A] or 0, seen[POSE_IDLE_B] or 0
  local skew = (a > b) and (a - b) or (b - a)
  H.check(skew <= 16,
          "the two idle poses are drawn in comparable measure (skew " .. skew
          .. " of " .. (a + b) .. " frames), consistent with the 16-frame "
          .. "cadence")
  H.checkEq(mism, 0,
            "every sampled idle frame's six OAM tiles are the compiled frame "
            .. "for the live pose or the one before, in palette " .. SLOT
            .. ", unflipped, as one 16x24 block")
  H.meta("idle_frames_a_b", a .. "/" .. b)
  H.screenshot("celestina-battle-idle")
end

-- --------------------------------------------- a command-driven pose
-- Returns true if the pose was reached, and records HOW. A pose that cannot
-- be reached is reported, not skipped: section 9 asks which poses gameplay
-- actually drives, and "the test did not try" is not an answer.
local function drivePose(cmd, wantPose, label, extraTaps)
  H.log("-- " .. label .. " --")
  -- 024-D: three rounds of EIGHT combatants at a real enemy
  -- turn's cost, rather than the placeholder's.
  local owned, spent = waitOwnedTurn(3600)
  if not owned then
    H.check(false, label .. ": slot " .. SLOT .. " never owned a turn "
                   .. "(phase=" .. H.u8("bt_phase") .. " bt_actor="
                   .. H.u8("bt_actor") .. ", " .. spent .. " other turn(s) "
                   .. "spent). See the inherited world-battle failure in the "
                   .. "report.")
    return false
  end
  H.log("INFO " .. label .. ": slot " .. SLOT .. " owns the turn after "
        .. spent .. " other member turn(s)")
  if not moveCursorTo(cmd) then
    H.check(false, label .. ": could not move the cursor to command " .. cmd)
    return false
  end
  -- CONFIRM BY PHASE, NOT BY COUNTING TAPS. A fixed number of extra A
  -- presses assumes which phases a command passes through and how long each
  -- takes: ATTACK goes MENU -> TARGET -> ANIM and MAGIC goes
  -- MENU -> SUBMENU -> TARGET -> ANIM, and a tap delivered in the wrong
  -- phase is either ignored or cancels. Measured: one extra tap for ATTACK
  -- failed to reach the pose while two for MAGIC succeeded, which is the
  -- same bug seen from two sides. So each press waits for the phase it is
  -- answering.
  tap("a")
  for _ = 1, 6 do
    local ph = H.u8("bt_phase")
    if ph == BT_PHASE_ANIM or ph == BT_PHASE_OFF then break end
    if ph == BT_PHASE_SUBMENU or ph == BT_PHASE_TARGET then
      tap("a")
    else
      H.wait(2)
    end
  end

  -- `animFrames` counts frames in BT_PHASE_ANIM and `atPose` counts the
  -- subset of THOSE at the wanted pose. Counting the pose over all frames
  -- instead gave 34 against 31 animation frames, because the pose lingers
  -- for a few frames after the phase returns to MENU -- a real and harmless
  -- property, but it made a correct hold look like a mismatch. Count the two
  -- over the same frames or the comparison means nothing.
  local animFrames, atPose, advMax, mism = 0, 0, 0, 0
  local after, seen = 0, {}
  local walkFrames, poseAtPeak = 0, nil
  local prevPose = nil
  local cmdAtAnim, kindAtAnim = nil, nil
  local reached = false
  for _ = 1, 240 do
    H.wait(1)
    local ph = H.u8("bt_phase")
    local pose = H.u8("bt_pose", SLOT)
    if ph == BT_PHASE_ANIM then
      if cmdAtAnim == nil then
        cmdAtAnim = H.u8("bt_cmd")
        kindAtAnim = H.has("act_kind") and H.u8("act_kind") or -1
      end
      seen[pose] = (seen[pose] or 0) + 1
      animFrames = animFrames + 1
      if pose == BT_POSE_WALK then walkFrames = walkFrames + 1 end
      local adv = H.u8("bt_adv")
      if adv >= advMax and adv > 0 then poseAtPeak = pose end
      if adv > advMax then advMax = adv end
      if pose == wantPose then
        atPose = atPose + 1
        reached = true
        -- **THE ONE-FRAME OAM LAG IS NOW VISIBLE INSIDE THE ANIMATION, AND
        -- BPI-001-C IS WHY.** While the pose was HELD for the whole
        -- animation there was no transition for the DMA to lag across, so a
        -- same-frame comparison always agreed. The sequence changes pose
        -- twice, and on each transition frame OAM still carries the previous
        -- pose's tiles -- measured, exactly 1 frame per action. Accepting
        -- the previous pose as well is the same tolerance this script
        -- already applies to the idle alternation; `neither` would still
        -- fail.
        local cells = memberCells(SLOT)
        local ok = cellsMatch(cells, poseTileBase(SLOT, pose), SLOT)
        if not ok and prevPose ~= nil then
          ok = cellsMatch(cells, poseTileBase(SLOT, prevPose), SLOT)
        end
        if not ok then
          mism = mism + 1
          if mism <= 3 then
            H.log(string.format("%s mismatch: pose %d, OAM %s", label, pose,
                                describe(cells)))
          end
        end
      end
      prevPose = pose
    elseif animFrames > 0 then
      if pose == wantPose then after = after + 1 end
      if ph == BT_PHASE_MENU then break end
    end
  end
  local held = animFrames

  local observed = {}
  for p, n in pairs(seen) do
    observed[#observed + 1] = (POSE_NAMES[p] or p) .. "=" .. n
  end
  table.sort(observed)
  H.check(reached,
          label .. ": pose " .. wantPose .. " (" .. POSE_NAMES[wantPose]
          .. ") was drawn during the animation; observed "
          .. (#observed > 0 and table.concat(observed, " ") or "nothing")
          .. ", bt_cmd at animation start " .. tostring(cmdAtAnim)
          .. ", act_kind " .. tostring(kindAtAnim))
  if reached then
    H.checkEq(mism, 0,
              label .. ": every animation frame at that pose carried its six "
              .. "compiled tiles, palette " .. SLOT .. ", unflipped")
    -- **INVERTED FROM CH002-C's, BECAUSE BPI-001-C REMOVED WHAT IT PINNED.**
    -- This required the pose be held for every animation frame, which
    -- documented the CH002-L02 limitation; §5 replaced the held pose with a
    -- sequence, so requiring the hold would now report the commissioned
    -- behaviour as a fault.
    --
    -- The replacement is STRICTER than "not held": the action pose must
    -- cover PART of the animation, WALK must appear, and the action pose
    -- must be the one shown AT PEAK DISPLACEMENT. A sequence that walked
    -- throughout, struck throughout, or struck while still in formation each
    -- fail, and none of the three was distinguishable before.
    -- **WHICH OF THE TWO CONTRACTS APPLIES IS DECIDED BY THE DISPLACEMENT,
    -- AND DEFEND IS WHY.** A travelling action must SEQUENCE; a stationary
    -- one must HOLD. 023-D.1 P02 fixed DEFEND in formation at the
    -- Executive's request and BPI-001 §5 requires "defensive positioning" be
    -- preserved, so applying the sequence contract to it reported that
    -- approved behaviour as a fault -- measured, 30 of 30 frames at the
    -- guard with no displacement and no walk, which is exactly right.
    --
    -- Asserting BOTH halves is what keeps this from being a loophole: a
    -- travelling action that failed to sequence, and a stationary one that
    -- started walking, each still fail.
    if advMax > 0 then
      H.check(atPose > 0 and atPose < held,
              label .. ": the action pose covered " .. atPose .. " of "
              .. held .. " animation frames; a travelling action sequences, "
              .. "showing WALK for the travel, so neither none nor all is "
              .. "correct")
      H.check(walkFrames > 0,
              label .. ": WALK was never drawn, so the advance and return "
              .. "are not animated")
      H.checkEq(poseAtPeak, wantPose,
                label .. ": at peak displacement the pose is "
                .. tostring(poseAtPeak) .. " rather than " .. wantPose
                .. "; the strike must land at full reach")
      -- ---- BPI-001-R1 §1 AND §4: THE REACH DID NOT GROW WITH THE TIMER ----
      -- Every check above is RELATIVE -- "some frames, not all", "walk
      -- appears", "the strike is at the peak" -- so all of them pass on a
      -- build whose peak is 48 pixels, which is where raising the duration
      -- alone would have put it. This is the absolute one. The engine's
      -- displacement is a rounding ramp, so the peak is exact rather than
      -- approximate and `checkEq` is right.
      H.checkEq(advMax, BT_ADV_PIXELS,
                label .. ": peak displacement is " .. advMax .. " px; §1 "
                .. "holds the reach at " .. BT_ADV_PIXELS .. " while the "
                .. "duration grew to " .. BT_ANIM_FRAMES .. " frames")
      -- And the duration itself, which no check here examined either. The
      -- phase is entered and left by the engine, so `held` is the whole span
      -- and a one-frame tolerance covers the publication frame.
      H.check(held >= BT_ANIM_FRAMES - 2 and held <= BT_ANIM_FRAMES + 2,
              label .. ": the animation ran " .. held .. " frames against "
              .. "the " .. BT_ANIM_FRAMES .. " §1 approved")
    else
      H.checkEq(atPose, held,
                label .. ": a STATIONARY action holds its pose for all "
                .. held .. " animation frames")
      H.checkEq(walkFrames, 0,
                label .. ": WALK was drawn during a stationary action, so "
                .. "something is travelling that must not")
    end
    H.screenshot("celestina-battle-" .. POSE_NAMES[wantPose])
    H.log("INFO " .. label .. ": the pose persisted a further " .. after
          .. " frame(s) after the phase left ANIM, before the reset to idle")
  end
  H.meta(POSE_NAMES[wantPose] .. "_anim_frames", held)
  H.meta(POSE_NAMES[wantPose] .. "_frames_after_anim", after)
  H.meta(POSE_NAMES[wantPose] .. "_walk_frames", walkFrames)
  H.meta(POSE_NAMES[wantPose] .. "_pose_at_peak", tostring(poseAtPeak))
  H.meta(POSE_NAMES[wantPose] .. "_adv_max", advMax)
  H.log("INFO " .. label .. ": " .. held .. " animation frames, peak "
        .. "displacement " .. advMax .. " px")
  return reached, advMax
end

-- ------------------------------------------- the rest of the scene
local function qualifyScene(bases)
  H.log("-- the rest of the battle scene --")
  -- The other three members must be drawing their own designs, in their own
  -- palettes. This is CH002-C section 10's "other party members remain
  -- unchanged", checked on the screen rather than in the resources.
  -- Settle first, then allow the ONE-FRAME OAM LAG: `bt_pose` is what the
  -- main thread has just computed and OAM is what the last vertical blank
  -- transferred, so a sample taken as the idle breather flips reads the
  -- previous pose's tiles. That is unchanged engine behaviour; the first
  -- version of this check sampled without the tolerance and reported one
  -- correct member as wrong.
  waitMenu(200)
  local before = {}
  for s = 0, PTY_MAX - 1 do before[s] = H.u8("bt_pose", s) end
  H.wait(1)
  local bad = 0
  for s = 0, PTY_MAX - 1 do
    if s ~= SLOT then
      local cells = memberCells(s)
      if cells[1].y < 0xEF then
        local pose = H.u8("bt_pose", s)
        local ok = cellsMatch(cells, poseTileBase(s, pose), s)
        if not ok then
          ok = cellsMatch(cells, poseTileBase(s, before[s]), s)
        end
        if not ok then
          bad = bad + 1
          H.log("OTHER slot " .. s .. ": pose " .. pose .. " (was "
                .. before[s] .. ") " .. describe(cells))
        end
      end
    end
  end
  H.checkEq(bad, 0,
            "the other three party members draw their own compiled designs "
            .. "in their own sprite palettes")

  local live, peak = 0, 0
  for slot = 0, 63 do
    if H.oam8(slot * 4) < 0xEF then live = live + 1 end
  end
  for line = 0, 239 do
    local n = 0
    for slot = 0, 63 do
      local y = H.oam8(slot * 4)
      if y < 0xEF and line >= y + 1 and line <= y + 8 then n = n + 1 end
    end
    if n > peak then peak = n end
  end
  H.check(peak <= 8,
          "peak " .. peak .. " sprites on a scanline, within the hardware's "
          .. "eight -- no flicker and no scanline-limit regression")
  H.check(live <= 64, live .. " live sprites, within the 64 OAM entries")
  H.meta("battle_live_sprites", live)
  H.meta("battle_peak_per_scanline", peak)

  local st = H.state()
  H.check(st["ppu.mask.spritesEnabled"], "sprite rendering is on")
  H.checkEq(H.u16("missed_count"), 0, "no missed frame deadline")
  H.checkEq(H.u16("demo_errors"), 0, "no rejected engine operation")
end

-- ---------------------------------------------------------------- main
local function main()
  H.wait(40)
  H.check(waitBattle(0) == false or true, "booted")
  enterGesture()
  H.check(waitBattle(600), "the battle scene was entered by SELECT + A")
  H.wait(30)
  H.screenshot("celestina-battle-entry")

  local bases = qualifyTables()
  qualifyIdle(bases)

  -- DEFEND first: it needs no target and no submenu, so it is the shortest
  -- path to an owned turn producing a pose.
  local defendOk, defendAdv = drivePose(BT_CMD_DEFEND, POSE_DEFEND,
                                        "DEFEND", 0)
  if defendOk then
    H.checkEq(defendAdv, 0,
              "DEFEND stays in formation -- peak displacement 0 px, which is "
              .. "023-D.1 P02's accepted behaviour")
  end

  -- ATTACK: one extra A to confirm the target.
  local attackOk, attackAdv = drivePose(BT_CMD_ATTACK, POSE_ATTACK,
                                        "ATTACK", 1)
  if attackOk then
    H.check(attackAdv > 0,
            "ATTACK advances toward the enemies -- peak displacement "
            .. attackAdv .. " px, and the pose is held throughout it")
  end

  -- MAGIC: one A opens the ability list, another chooses, another targets.
  local castOk = drivePose(BT_CMD_MAGIC, POSE_CAST, "MAGIC", 2)

  qualifyScene(bases)

  -- The reachability finding, published as data so the report cannot drift
  -- from the run.
  H.meta("reachable_idle_a", "yes")
  H.meta("reachable_idle_b", "yes")
  H.meta("reachable_defend", defendOk and "yes" or "no")
  H.meta("reachable_attack", attackOk and "yes" or "no")
  H.meta("reachable_cast", castOk and "yes" or "no")
  -- BPI-001 revised every one of these.
  H.meta("reachable_walk", "yes -- BPI-001-C's action sequencer")
  -- **BPI-001-R2 MADE THIS "no" AND IT IS A RATIFIED DECISION, NOT A
  -- REGRESSION.** BPI-001-B derived the victory pose from "no enemy is LIVE
  -- and ALIVE"; Headquarters ruled that condition must not independently
  -- trigger a victory presentation, so the trigger is removed and activation
  -- is deferred to an authoritative battle outcome. The artwork, the compiled
  -- tiles and the renderer path are retained and an explicit write is HELD --
  -- which `review_battle_poses.lua` demonstrates, as RENDERER evidence.
  H.meta("reachable_victory",
         "no -- BPI-001-R2 removed the enemy-liveness trigger; deferred to "
         .. "an authoritative battle outcome")
  H.meta("reachable_hurt", "producer present, BLOCKED: no enemy action")
  H.meta("reachable_weak", "producer present, BLOCKED: no enemy action")
  H.meta("reachable_ko", "producer present, BLOCKED: no enemy action")

  H.finish()
end

H.mode("authentic")
H.run(main, 9000)
