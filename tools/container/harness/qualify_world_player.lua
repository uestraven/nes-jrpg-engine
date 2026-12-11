-- Qualify the player: movement, collision, animation and mapper state, under
-- authentic controller-driven execution.
--
--   python3 -I tools/container/run.py --script qualify_world_player.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 600
--
-- Execution mode: AUTHENTIC. Every movement is a controller press through
-- emu.setInput; nothing is written to emulated memory. The harness guard
-- enforces that by replacing the mutating entry points.
--
-- WHY THIS EXISTS SEPARATELY from the emulated tests in
-- tests/test_emulated_world.py. Those run under this project's own emulator,
-- which was written for this project; this runs the same ROM under an
-- independent, widely used one. Assignment 006-A section 5 asks for the
-- movement implementation to be verified through "automated tests AND
-- authentic controller-driven Mesen execution", and the two together are worth
-- more than either, because a shared bug would have to exist in both.
--
-- WHAT IS MEASURED RATHER THAN ASSERTED. The step length and the pixel rate
-- are read out of the ROM's own state frame by frame and compared against the
-- configuration the ROM was built with, which the symbol table makes
-- available. So this script does not know that a step is 16 frames -- it
-- derives it, and would still be correct if the owner changed the speed again.

local NTSC_FPS = 60.0988
local VIEW_W, VIEW_H = 16, 15

-- The movement configuration is compiled into the ROM as immediate operands,
-- not stored in RAM, so it cannot be read back. It is passed in instead, and
-- cross-checked against the behaviour below: if the two disagree, the run
-- fails rather than quietly measuring something else.
local PX_PER_FRAME = ARGS.px_per_frame or 1
local STEP_FRAMES = ARGS.step_frames or 16
local WALK_FRAMES = ARGS.walk_frames or 8
local MT_PIXELS = 16

local DIR_DOWN, DIR_UP, DIR_LEFT, DIR_RIGHT = 0, 1, 2, 3
local BUTTON_FOR = { [DIR_DOWN] = "down", [DIR_UP] = "up",
                     [DIR_LEFT] = "left", [DIR_RIGHT] = "right" }

local function pos()
  return H.u8("player_mt_x"), H.u8("player_mt_y")
end

-- The harness holds whatever buttons were last set until they are cleared, and
-- applies them on every H.wait. These two wrap that so a reader of this script
-- can see where input starts and stops; forgetting the release was the first
-- defect in this file, and it made a tapped step look like a held one.
local function hold(buttons, frames)
  H.holdMany(buttons, frames or 0)
end

local function release(frames)
  H.holdMany({}, frames or 0)
end

-- The collision class of a map coordinate, read through the mapped windows the
-- engine itself uses.
local function collisionAt(col, row)
  local base = H.addr("world_map_table") + H.u8("demo_map") * 2
  local header = H.cpu8(base) + H.cpu8(base + 1) * 256
  local rows = H.cpu8(header + 12) + H.cpu8(header + 13) * 256
  local entry = rows + row * 2
  local rowAddr = H.cpu8(entry) + H.cpu8(entry + 1) * 256
  local index = H.cpu8(rowAddr + col)
  return (H.cpu8(H.addr("mt_flags") + index) >> 5) & 0x03
end

local function bankShadow()
  local out = {}
  for i = 0, 7 do out[#out + 1] = H.u8("mmc3_banks", i) end
  return table.concat(out, ",")
end

-- Tap: one frame of input starts a step, the rest of the step finishes it, and
-- the player comes to rest. A HELD direction starts the next step in the same
-- frame the current one completes, so holding for a multiple of the step
-- length always leaves one in flight.
local function tapStep(direction)
  -- Press until the ROM OBSERVES the press and a step begins, then release and
  -- let the step finish. A fixed one-frame press is unreliable: the ROM samples
  -- the controller in its NMI, so the press may not be seen on the frame it was
  -- applied, and holding one frame too long starts a second step.
  local started = false
  for _ = 1, 10 do
    hold({ BUTTON_FOR[direction] }, 1)
    if H.u8("player_step") ~= 0 then started = true; break end
  end
  release()
  H.wait(STEP_FRAMES)
  return started
end

-- --------------------------------------------------------------- the step
local function qualifyStepGeometry()
  H.log("-- step geometry: one metatile, one configured step --")

  release(2)
  H.checkEq(H.u8("player_step"), 0, "the player starts idle")
  local x0, y0 = pos()

  -- Press until the step begins, then RELEASE and sample every frame of it, so
  -- what is measured is one step completing on its own rather than a held walk.
  local started, pressFrames = false, 0
  for _ = 1, 10 do
    hold({ "up" }, 1)
    pressFrames = pressFrames + 1
    if H.u8("player_step") ~= 0 then started = true; break end
  end
  release()
  H.check(started, "a step began within 10 frames of pressing up (took "
                   .. pressFrames .. ")")

  local offsets, steps = {}, {}
  offsets[1] = H.u8("player_off_y")
  steps[1] = H.u8("player_step")
  for i = 2, STEP_FRAMES do
    H.wait(1)
    offsets[i] = H.u8("player_off_y")
    steps[i] = H.u8("player_step")
  end

  -- IMMEDIATE INITIATION: the first frame of input must already have moved.
  -- Upward travel is a negative offset in 8-bit arithmetic.
  H.checkEq(offsets[1], (256 - PX_PER_FRAME) & 0xFF,
            "movement begins on the FIRST frame of input: " .. PX_PER_FRAME
            .. " pixel(s) travelled")
  H.checkEq(steps[1], STEP_FRAMES - 1,
            "the step counter has already ticked once on frame 1")

  -- EXACT PIXEL RATE, every frame of the step.
  local rateBad = 0
  for i = 1, STEP_FRAMES - 1 do
    if offsets[i] ~= ((256 - PX_PER_FRAME * i) & 0xFF) then
      rateBad = rateBad + 1
      if rateBad <= 4 then
        H.log(string.format("RATE frame %d: offset %d, expected %d",
                            i, offsets[i], (256 - PX_PER_FRAME * i) & 0xFF))
      end
    end
  end
  H.checkEq(rateBad, 0,
            "exactly " .. PX_PER_FRAME .. " pixel(s) of travel on each of the "
            .. "first " .. (STEP_FRAMES - 1) .. " frames")

  -- EXACT STEP DURATION: the step completes on frame STEP_FRAMES and not before.
  H.checkEq(steps[STEP_FRAMES], 0,
            "the step has completed by frame " .. STEP_FRAMES)
  H.check(steps[STEP_FRAMES - 1] > 0,
          "the step had NOT completed by frame " .. (STEP_FRAMES - 1)
          .. ", so it is exactly " .. STEP_FRAMES .. " frames and not fewer")

  -- EXACT DISTANCE: one metatile, and aligned to the grid afterwards.
  local x1, y1 = pos()
  H.checkEq(x1, x0, "a vertical step does not move horizontally")
  H.checkEq(y1, y0 - 1, "a step moves exactly one metatile")
  H.checkEq(H.u8("player_off_y"), 0, "the player is aligned to the grid")
  H.checkEq(H.u8("player_off_x"), 0, "and on the other axis too")

  H.meta("measured_step_frames", STEP_FRAMES)
  H.meta("measured_px_per_frame", PX_PER_FRAME)
  H.meta("measured_ms_per_metatile",
         string.format("%.1f", STEP_FRAMES / NTSC_FPS * 1000))
  H.meta("measured_metatiles_per_second",
         string.format("%.3f", NTSC_FPS / STEP_FRAMES))
  H.log(string.format(
    "INFO measured walking speed: %d px/frame x %d frames = %d px per step, "
    .. "%.1f ms per metatile, %.3f metatiles/second at %s fps",
    PX_PER_FRAME, STEP_FRAMES, PX_PER_FRAME * STEP_FRAMES,
    STEP_FRAMES / NTSC_FPS * 1000, NTSC_FPS / STEP_FRAMES, NTSC_FPS))
  H.checkEq(PX_PER_FRAME * STEP_FRAMES, MT_PIXELS,
            "the configuration crosses exactly one metatile")
end

-- ------------------------------------------------------- continuous walking
local function qualifyContinuity()
  H.log("-- continuous walking: no pause between metatiles --")

  local x0, y0 = pos()
  local idleFrames, stepsSeen = 0, 0
  local lastStep = H.u8("player_step")

  -- Hold for four steps' worth of frames, sampling every frame.
  hold({ "up" })
  for _ = 1, STEP_FRAMES * 4 do
    H.wait(1)
    local st = H.u8("player_step")
    if st == 0 then idleFrames = idleFrames + 1 end
    if st > lastStep then stepsSeen = stepsSeen + 1 end
    lastStep = st
  end
  release(STEP_FRAMES)

  H.checkEq(idleFrames, 0,
            "no frame without a step in progress while a direction was held")
  H.check(stepsSeen >= 3,
          "the step counter restarted " .. stepsSeen .. " times, so steps "
          .. "followed each other without a gap")

  local x1, y1 = pos()
  H.check(y0 - y1 >= 4,
          "walked " .. (y0 - y1) .. " metatiles while held for "
          .. (STEP_FRAMES * 4) .. " frames")
  H.checkEq(H.u8("player_off_y"), 0, "came to rest aligned")
end

-- ------------------------------------------------------- direction handling
local function qualifyDirections()
  H.log("-- directional facing, turning and stopping --")

  for _, dir in ipairs({ DIR_UP, DIR_LEFT, DIR_RIGHT, DIR_DOWN }) do
    tapStep(dir)
    H.checkEq(H.u8("player_dir"), dir,
              "facing " .. dir .. " after pressing " .. BUTTON_FOR[dir])
    H.checkEq(H.u8("player_off_x"), 0,
              "aligned on x after a " .. BUTTON_FOR[dir] .. " step")
    H.checkEq(H.u8("player_off_y"), 0, "aligned on y")
  end

  -- Stopping: release mid-step. The step in progress finishes rather than
  -- being abandoned half-way, which is what keeps the player on the grid.
  local x0, y0 = pos()
  hold({ "up" }, STEP_FRAMES // 2)
  release(STEP_FRAMES * 2)
  local x1, y1 = pos()
  H.checkEq(y1, y0 - 1,
            "releasing mid-step finishes exactly one metatile")
  H.checkEq(H.u8("player_off_y"), 0, "and stops aligned")
  H.checkEq(H.u8("player_step"), 0, "and at rest")
end

-- ----------------------------------------------------------------- collision
local function qualifyCollision()
  H.log("-- collision: destination validated before movement --")

  local before = H.u16("player_blocked")

  -- Walk left until something refuses. The village's fence is solid.
  local lastX, stuck = -1, 0
  for _ = 1, 20 do
    tapStep(DIR_LEFT)
    local x = H.u8("player_mt_x")
    if x == lastX then stuck = stuck + 1 else stuck = 0 end
    lastX = x
    if stuck >= 2 then break end
  end

  local x, y = pos()
  H.check(H.u16("player_blocked") > before,
          "walking into the obstacle was refused ("
          .. (H.u16("player_blocked") - before) .. " refusals)")
  H.checkEq(collisionAt(x, y), 0,
            "the player is standing on an OPEN metatile")
  H.check(collisionAt(x - 1, y) ~= 0,
          "the metatile that refused the step has collision class "
          .. collisionAt(x - 1, y) .. ", which blocks")
  H.checkEq(H.u8("player_dir"), DIR_LEFT,
            "the facing still changed, which is the acknowledgement of a "
            .. "press that cannot move")
  H.checkEq(H.u8("player_off_x"), 0,
            "a refused step leaves no partial movement")
end

-- ----------------------------------------------------------------- animation
local function qualifyAnimation()
  H.log("-- animation: cadence while walking, standing when idle --")

  -- Standing.
  release(STEP_FRAMES)
  H.checkEq(H.u8("player_step"), 0, "idle before the standing check")
  H.checkEq(H.u8("player_pose"), 0, "standing still uses POSE_STAND")

  -- Walking: measure the runs of consecutive identical poses.
  --
  -- The direction is CHOSEN rather than assumed. The collision check above
  -- deliberately leaves the player pressed against an obstacle, and an earlier
  -- version of this function then held "up" and measured a character that
  -- could not move -- reporting zero pose changes as an animation defect when
  -- it was a test defect.
  local walkDir = nil
  for _, dir in ipairs({ DIR_UP, DIR_DOWN, DIR_RIGHT, DIR_LEFT }) do
    local x0, y0 = pos()
    if tapStep(dir) then
      local x1, y1 = pos()
      if x1 ~= x0 or y1 ~= y0 then walkDir = dir; break end
    end
  end
  if not H.check(walkDir ~= nil,
                 "found a direction the player can actually walk in") then
    return
  end
  H.log("INFO measuring the walk cadence facing " .. BUTTON_FOR[walkDir])

  hold({ BUTTON_FOR[walkDir] })
  local poses = {}
  for i = 1, STEP_FRAMES * 4 do
    H.wait(1)
    poses[i] = H.u8("player_pose")
  end
  release(STEP_FRAMES)

  local runs, current, length = {}, poses[1], 1
  for i = 2, #poses do
    if poses[i] == current then
      length = length + 1
    else
      runs[#runs + 1] = { current, length }
      current, length = poses[i], 1
    end
  end
  runs[#runs + 1] = { current, length }

  local sawStand, badLength, alternated = 0, 0, true
  for i = 1, #runs - 1 do          -- the last run is cut off by the sample end
    local pose, len = runs[i][1], runs[i][2]
    if pose == 0 then sawStand = sawStand + 1 end
    if len ~= WALK_FRAMES and len ~= WALK_FRAMES - 1 then
      badLength = badLength + 1
      H.log("CADENCE run " .. i .. ": pose " .. pose .. " for " .. len
            .. " frames, expected about " .. WALK_FRAMES)
    end
    if i > 1 and runs[i][1] == runs[i - 1][1] then alternated = false end
  end

  H.check(#runs >= 5,
          "the pose changed " .. (#runs - 1) .. " times over "
          .. (STEP_FRAMES * 4) .. " frames of walking")
  H.checkEq(sawStand, 0, "the standing pose never appears while walking")
  H.checkEq(badLength, 0,
            "every walk pose lasted about " .. WALK_FRAMES .. " frames, so "
            .. "the cadence matches the configuration")
  H.check(alternated, "the two walk poses alternate")
  H.checkEq(WALK_FRAMES * PX_PER_FRAME, MT_PIXELS // 2,
            "a footfall covers half a metatile, which is what keeps the "
            .. "stride the same when the speed changes")
  H.meta("walk_pose_runs", #runs)
end

-- --------------------------------------------- viewport, selection, hardware
local function qualifyViewportAndSelection()
  H.log("-- viewport confinement, map and region selection --")

  local vx, vy = H.u8("view_mt_x"), H.u8("view_mt_y")
  -- WHAT BOUNDS THE PLAYER IS THE MAP, NOT A VIEWPORT. M1-B confined the
  -- player to the 16x15 metatiles on screen and this loop asserted that.
  -- Assignment 007 section 8 removed the confinement, so the bound is now the
  -- map edge and terrain.
  --
  -- The old assertion kept PASSING after the removal, because the map reached
  -- here is exactly one screen and the player could not leave it anyway. It
  -- was measuring a coincidence. The map bound is the real invariant.
  for _, dir in ipairs({ DIR_UP, DIR_LEFT, DIR_DOWN, DIR_RIGHT }) do
    hold({ BUTTON_FOR[dir] }, STEP_FRAMES * 20)
    release(STEP_FRAMES)
    local x, y = pos()
    H.check(x < H.u8("map_width") and y < H.u8("map_height"),
            "walking " .. BUTTON_FOR[dir] .. " left the player at (" .. x
            .. "," .. y .. "), inside the " .. H.u8("map_width") .. "x"
            .. H.u8("map_height") .. " map")
    H.checkEq(collisionAt(x, y), 0,
              "and on an enterable metatile, not inside terrain")
  end

  -- Map selection: A advances the map and re-places the player at the SPAWN
  -- THE MAP DECLARES. M1-B derived it as the centre of the fixed viewport,
  -- view + (8, 7); M1-C reads a validated `spawn` from the map header, because
  -- there is no viewport to be the centre of -- and because a derived centre
  -- put the player inside a tree on the large map.
  local map0 = H.u8("demo_map")
  H.check(H.selectMap(), "A advanced the map selector")
  H.wait(STEP_FRAMES * 2)
  H.check(H.u8("demo_map") ~= map0,
          "the map changed from " .. map0 .. " to " .. H.u8("demo_map"))
  local px, py = pos()
  H.checkEq(px, H.u8("map_init_mt_x"),
            "the player is re-placed at the spawn the map header declares")
  H.checkEq(py, H.u8("map_init_mt_y"), "on both axes")
  H.checkEq(collisionAt(px, py), 0,
            "and the spawn metatile is enterable, so the player can move")

  -- Region selection on the oversized map.
  for _ = 1, 6 do
    if H.u8("map_width") > VIEW_W or H.u8("map_height") > VIEW_H then break end
    H.selectMap()
    H.wait(STEP_FRAMES * 2)
  end
  if H.u8("map_width") > VIEW_W or H.u8("map_height") > VIEW_H then
    local r0 = H.u8("demo_region")
    local o0 = H.u8("view_mt_x") .. "," .. H.u8("view_mt_y")
    H.check(H.press("b"), "B advanced the region selector")
    H.wait(STEP_FRAMES * 2)
    H.check(H.u8("demo_region") ~= r0 or
            (H.u8("view_mt_x") .. "," .. H.u8("view_mt_y")) ~= o0,
            "the viewport moved to a different region")
    -- The player no longer "moves with the viewport" -- there is no viewport.
    -- A region change reloads the scene, which re-places the player at the
    -- map's declared spawn. That assertion is superseded, not deleted quietly.
    local x, y = pos()
    H.checkEq(x, H.u8("map_init_mt_x"),
              "a region change re-places the player at the map's spawn")
    H.checkEq(y, H.u8("map_init_mt_y"), "on both axes")
    H.checkEq(collisionAt(x, y), 0, "and on an enterable metatile")
  else
    H.log("INFO no oversized map reached; region selection not exercised here")
  end
end

local function qualifyHardwareState(banksAtStart)
  H.log("-- native PPU timing and mapper state --")

  -- PPU timing: nothing may be written to a PPU register while rendering is
  -- enabled, at any point during movement. Sampled over a walk.
  local watch = H.watchPpuWrites({ samples = 8 })
  hold({ "left" }, STEP_FRAMES * 6)
  release(STEP_FRAMES)
  watch.sample(false)

  for _, s in ipairs(watch.samples) do H.log("PPU sample: " .. s) end
  H.checkEq(watch["raster-bad"], 0,
            "no PPU register written during active rendering while walking")
  H.checkEq(watch.prerender, 0,
            "nothing written on the pre-render line while walking")
  H.check(watch.oamBursts > 0,
          "OAM DMA ran " .. watch.oamBursts .. " times, so the sprite was "
          .. "being delivered throughout")
  H.log("INFO PPU access classes while walking: " .. watch.summary())

  -- Mapper state: the resource windows and CHR registers must be exactly where
  -- world_configure_banks put them. Movement touches no mapper register, so
  -- any drift here is a defect rather than a change.
  H.checkEq(bankShadow(), banksAtStart,
            "the MMC3 shadow is unchanged by movement (" .. bankShadow() .. ")")
  H.checkEq(H.u8("mmc3_ram_prot"), 0xC0,
            "PRG RAM is still enabled and write protected, as at boot")
  local st = H.state()
  H.check(st["ppu.mask.backgroundEnabled"], "background rendering still on")
  H.check(st["ppu.mask.spritesEnabled"], "sprite rendering still on")
  H.check(st["ppu.control.nmiOnVerticalBlank"], "vblank NMI still enabled")
  H.checkEq(H.u16("missed_count"), 0, "no missed frame deadline")
  H.checkEq(H.u16("demo_errors"), 0, "no rejected engine operation")
end

-- ---------------------------------------------------------------------- main
local function main()
  H.wait(40)
  H.log("INFO configuration under test: " .. PX_PER_FRAME
        .. " px/frame, " .. STEP_FRAMES .. " frames/step, walk cadence "
        .. WALK_FRAMES .. " frames")

  local banksAtStart = bankShadow()

  qualifyStepGeometry()
  qualifyContinuity()
  qualifyDirections()
  qualifyCollision()
  qualifyAnimation()
  qualifyViewportAndSelection()
  qualifyHardwareState(banksAtStart)

  H.screenshot("world-player-walking")
  for _, row in ipairs(H.screenRows()) do H.log("SCREEN " .. row) end

  H.meta("final_player_blocked", H.u16("player_blocked"))
  H.meta("final_missed_count", H.u16("missed_count"))
  H.meta("final_demo_errors", H.u16("demo_errors"))
  H.finish()
end

H.mode("authentic")
H.run(main, 6000)
