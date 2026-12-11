-- Production engine stability qualification.
--
--   python3 -I tools/container/run.py --script qualify_world_stress.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --arg frames=18100 --out build/evidence --timeout 900
--
-- Execution mode: AUTHENTIC. Driven entirely by the controller; nothing is
-- written to emulated memory. The harness guard enforces that.
--
-- Assignment 005 section 16 sets 18,100 frames as sufficient for M1-A, which
-- is about five minutes of native operation: 18100 / 60.0988 = 301.2 emulated
-- seconds. The default below is 18,100 and the script reports a SHORTFALL line
-- if asked for less, so a shortened run cannot be mistaken for a pass.
--
-- WHAT IS BEING EXERCISED: continuous rendering, repeated controller-driven
-- map selection, scene initialisation, tileset and palette loading, resource
-- bank changes, repeated viewport selection -- and, from M1-B, CONTINUOUS
-- PLAYER MOVEMENT. The input loop cycles maps and regions throughout, so scene
-- loads (the heaviest thing the engine does, and the only thing that disables
-- NMI) happen continuously rather than once at the start, and it walks the
-- player in all four directions between them.
--
-- THE WORKLOAD IS NOT M1-A'S. Assignment 006 section 14 is explicit that the
-- stability run must not inherit a static workload: an M1-A run exercised a
-- renderer that drew once and then idled, so a long run proved mostly that
-- nothing decayed. Here the player moves every frame, which means OAM DMA
-- every frame, a metasprite recomposed every frame, collision queries at every
-- metatile boundary and an animation counter running continuously. Those are
-- the paths M1-B added, and a run that did not touch them would be a weaker
-- test than M1-A's rather than a stronger one.
--
-- WHAT IS BEING LOOKED FOR is the class of fault that only appears with time
-- and repetition: a bank shadow that drifts, a scroll register left wrong
-- after a load, an attribute cell that decays, a counter that wraps badly, RAM
-- that creeps. Each is checked periodically rather than only at the end, so a
-- failure is located in time instead of merely detected.

local NTSC_FPS = 60.0988
local DEFAULT_FRAMES = 18100
-- The four facings, walked in rotation. Vertical first, because that is the
-- documented direction priority and a run that only ever pressed one axis
-- would never exercise the other.
local WALK_ORDER = { "up", "left", "down", "right" }
local REQUIRED_SECONDS = 300
local SAMPLE_EVERY = 600            -- about 10 emulated seconds
local VIEW_W, VIEW_H = 16, 15
local NT_BASE, NT_ATTR = 0x2000, 0x23C0

-- A cheap fingerprint of the rendered screen. Memory corruption and attribute
-- decay both show up as a changed fingerprint for an unchanged selection,
-- which is a far stronger check than "the screen is not blank".
local function screenFingerprint()
  local acc = 0
  for row = 0, 29, 3 do
    for col = 0, 31, 2 do
      acc = (acc * 31 + H.ppu8(NT_BASE + row * 32 + col)) & 0x7FFFFFFF
    end
  end
  for i = 0, 63, 4 do
    acc = (acc * 31 + H.ppu8(NT_ATTR + i)) & 0x7FFFFFFF
  end
  return acc
end

-- The collision class of the metatile at a map coordinate, read through the
-- same mapped windows the engine uses: the map row table in window B and the
-- metatile flags in window A.
local function playerCollision(col, row)
  local base = H.addr("world_map_table") + H.u8("demo_map") * 2
  local header = H.cpu8(base) + H.cpu8(base + 1) * 256
  local rows = H.cpu8(header + 12) + H.cpu8(header + 13) * 256
  local entry = rows + row * 2
  local rowAddr = H.cpu8(entry) + H.cpu8(entry + 1) * 256
  local index = H.cpu8(rowAddr + col)
  return (H.cpu8(H.addr("mt_flags") + index) >> 5) & 0x03
end

-- Walk in one direction for `frames`, sampling the player's logical position
-- along the way. Sampling only at the end of a walk is not enough: every walk
-- ends against the same obstacle for a given map, region and direction, so a
-- run of thirty intervals would report a handful of distinct positions and say
-- nothing about whether the player moved. What matters is the TRANSITIONS.
local function walkAndSample(direction, frames, positions, seen)
  local slices = 6
  local per = frames // slices
  if per < 1 then per = frames; slices = 1 end
  local changes = 0
  local last = H.u8("player_mt_x") .. "," .. H.u8("player_mt_y")
  for _ = 1, slices do
    H.holdMany({ direction }, per)
    local key = H.u8("player_mt_x") .. "," .. H.u8("player_mt_y")
    positions[key] = true
    if key ~= last then changes = changes + 1; last = key end
    seen.poses[H.u8("player_pose")] = true
    seen.facings[H.u8("player_dir")] = true
  end
  return slices * per, changes
end

local function bankShadow()
  local out = {}
  for i = 0, 7 do out[#out + 1] = H.u8("mmc3_banks", i) end
  return table.concat(out, ",")
end

-- R0 IS NO LONGER A CONSTANT, AND THIS CHECK USED TO ASSUME IT WAS.
--
-- M1-E animates background water by switching MMC3 R0 between the approved
-- banks 0, 8, 10 and 12 -- one write per animation step, nothing else. So a
-- test that required the WHOLE bank shadow to equal its initial value failed
-- the moment animation shipped: it reported 24 drifts and a final R0 of 12,
-- which is correct behaviour, not a fault.
--
-- The replacement is STRICTER, not weaker. R1 through R7 must still never
-- drift at all -- those are the resource and sprite banks, and a change in
-- any of them is the fault this check was built to catch. R0 is required to
-- be one of the banks the ASSET COMPILER approved, taken from the generated
-- WATER_PLAN rather than written here, so an unapproved value still fails.
-- On a static build WATER_PLAN.banks is empty and the only permitted value is
-- the initial one, which is exactly the original check.
local approvedR0 = {}
local function initApprovedR0(initial)
  approvedR0 = { [initial] = true }
  if WATER_PLAN ~= nil then
    for _, b in ipairs(WATER_PLAN.banks or {}) do approvedR0[b] = true end
  end
end

--- Split the shadow into R0 and "the rest", which have different contracts.
local function bankParts()
  local r0 = H.u8("mmc3_banks", 0)
  local rest = {}
  for i = 1, 7 do rest[#rest + 1] = H.u8("mmc3_banks", i) end
  return r0, table.concat(rest, ",")
end

local function main()
  local target = ARGS.frames or DEFAULT_FRAMES
  local seconds = target / NTSC_FPS
  H.meta("target_frames", target)
  H.meta("target_emulated_seconds", string.format("%.1f", seconds))
  H.log(string.format(
    "INFO target: %d frames = %.1f emulated seconds (%.2f minutes) at %s fps",
    target, seconds, seconds / 60, NTSC_FPS))
  if seconds < REQUIRED_SECONDS then
    H.log(string.format(
      "INFO SHORTFALL: %.1f emulated seconds is short of the %d required, so "
      .. "this run CANNOT satisfy the M1-A stability requirement",
      seconds, REQUIRED_SECONDS))
    H.meta("satisfies_requirement", false)
  else
    H.meta("satisfies_requirement", true)
  end

  -- Count resets: one mid-run would restart every counter and make the
  -- continuity claim false.
  local resets = 0
  emu.addEventCallback(function() resets = resets + 1 end, emu.eventType.reset)

  -- Invalid PPU accesses, gated so the watcher is affordable over a long run:
  -- it classifies inside a 120-frame window per sample interval and counts
  -- without classifying the rest of the time.
  local watch = H.watchPpuWrites({ samples = 16, sampling = false })

  H.wait(40)
  local defaultBanks = bankShadow()
  H.meta("default_bank_shadow", defaultBanks)
  H.log("INFO initial MMC3 bank shadow: " .. defaultBanks)
  local initialR0, defaultRest = bankParts()
  initApprovedR0(initialR0)
  H.meta("approved_r0_banks",
         WATER_PLAN ~= nil and table.concat(WATER_PLAN.banks or {}, ",") or "")
  H.log("INFO R0 may be any approved animation bank; R1-R7 must not drift")
  H.log("INPUT sequence: per ~600-frame interval -- a 120-frame PPU sampling "
        .. "window with the player walking, then A to cycle the map, B twice "
        .. "to cycle the viewport region, then the remainder of the interval "
        .. "walking in a rotating direction")
  H.meta("input_sequence",
         "walk + (a, b, b) + walk, repeated every ~600 frames")

  local initial = {
    frame_count = H.u16("frame_count"),
    missed_count = H.u16("missed_count"),
    demo_errors = H.u16("demo_errors"),
    demo_map = H.u8("demo_map"),
    demo_region = H.u8("demo_region"),
  }
  for k, v in pairs(initial) do H.meta("initial_" .. k, v) end

  local elapsed = 0
  local samples, sceneLoads = 0, 0
  local ppuWindows, ppuViolations = 0, 0
  local bankDrift, scrollDrift, blankScreens = 0, 0, 0
  local uniformChecks, uniformSkipped = 0, 0
  local walkFrames = 0
  local positionChanges = 0
  local playerOutside, playerStuck, oamWrong, poseWrong = 0, 0, 0, 0
  local positions, poses, facings = {}, {}, {}
  local lastBlocked = H.u16("player_blocked")
  local fingerprints = {}
  local shotFor = {}

  while elapsed < target do
    -- ---- a PPU sampling window at the start of each interval ----
    watch.reset()
    watch.sample(true)
    -- Walk while sampling, so the PPU classification covers frames with OAM
    -- DMA in them. OAM DMA is 513 or 514 cycles of a 2,273-cycle vertical
    -- blank, which is the single largest per-frame cost the engine has.
    local sampledFrames, moved = walkAndSample(
        WALK_ORDER[(samples % 4) + 1], 120, positions,
        { poses = poses, facings = facings })
    positionChanges = positionChanges + moved
    walkFrames = walkFrames + sampledFrames
    ppuWindows = ppuWindows + 1
    local bad = watch["raster-bad"] + watch.prerender
    ppuViolations = ppuViolations + bad
    if bad > 0 then
      H.log("PPU violation in the window at frame " .. elapsed .. ": "
            .. watch.summary())
      for _, s in ipairs(watch.samples) do H.log("PPU sample: " .. s) end
    end
    elapsed = elapsed + 120

    -- ---- exercise the engine: map selection, then region selection ----
    -- Each press triggers a scene load, which reconfigures the resource
    -- banks, reloads the palettes and rebuilds the whole nametable in forced
    -- blank. That is the heaviest path in the engine and it runs continuously
    -- here rather than once.
    H.selectMap()
    sceneLoads = sceneLoads + 1
    H.wait(30)
    H.press("b")
    sceneLoads = sceneLoads + 1
    H.wait(30)
    H.press("b")
    sceneLoads = sceneLoads + 1
    H.wait(30)
    elapsed = elapsed + 90

    local chunk = math.min(SAMPLE_EVERY - 210, target - elapsed)
    if chunk > 0 then
      -- Walk for the rest of the interval, rotating direction so that all
      -- four facings, all three poses and collision against every kind of
      -- obstacle are exercised over the run rather than one of each.
      local walked, moved = walkAndSample(
          WALK_ORDER[((samples * 3) % 4) + 1], chunk, positions,
          { poses = poses, facings = facings })
      positionChanges = positionChanges + moved
      walkFrames = walkFrames + walked
      elapsed = elapsed + chunk
    end
    samples = samples + 1

    -- ---- periodic integrity checks ----
    -- Banking: the resource windows must still be where the engine put them.
    -- A drift here is the fault that would render a scene from the wrong bank,
    -- and it would look like corrupt artwork rather than like a banking bug.
    local banks = bankShadow()
    local sampleR0, sampleRest = bankParts()
    if sampleRest ~= defaultRest or not approvedR0[sampleR0] then
      bankDrift = bankDrift + 1
      H.log("BANK DRIFT at frame " .. elapsed .. ": " .. banks
            .. " (expected " .. defaultBanks .. ")")
    end

    -- THE SCROLL MUST AGREE WITH THE CAMERA, not sit at the origin.
    -- M1-B had no scrolling, so the only correct scroll was (0,0) and this
    -- check asserted it -- a load that forgot to restore PPUADDR, which shares
    -- the internal register with the scroll latches, would shift the picture.
    -- M1-C scrolls, so the invariant is that the shadow registers the NMI
    -- writes are exactly what the committed camera implies:
    --
    --   scroll_x = cam_shown_x mod 256
    --   scroll_y = cam_shown_y mod 480, less 240 in the second nametable
    --
    -- That still catches the original defect -- a load that clobbered the
    -- latches would disagree with the camera -- while no longer asserting a
    -- value that is now wrong by design.
    local csx = H.u16("cam_shown_x") % 256
    local csy = H.u16("cam_shown_y") % 480
    local wantY = (csy >= 240) and (csy - 240) or csy
    if H.u8("scroll_x") ~= csx or H.u8("scroll_y") ~= wantY then
      scrollDrift = scrollDrift + 1
      H.log(string.format(
        "SCROLL DISAGREES WITH THE CAMERA at frame %d: scroll (%d,%d), "
        .. "camera implies (%d,%d)", elapsed,
        H.u8("scroll_x"), H.u8("scroll_y"), csx, wantY))
    end

    -- THE SCREEN MUST BE A RENDERED SCENE, NOT A UNIFORM FILL -- and this
    -- asks the PPU's output, not the nametable.
    --
    -- THIS CHECK USED TO READ A FIXED NAMETABLE ADDRESS, $2000 + 15*32, as
    -- "the middle row". That was true in M1-B, where the view stepped by
    -- whole regions and a fixed address really was the screen's centre.
    -- M1-C made the view SCROLL through a two-nametable ring, and ever since
    -- that address has been whatever the ring happens to hold -- off-screen
    -- space, blank, tile 0. Measured: on the overworld, 660 of 825 fully
    -- rendered samples read a uniform row of tile 0 while the screen was
    -- displaying a perfectly good scene. The check only ever passed because
    -- the sampling happened to catch the camera near the top of a map.
    --
    -- Reconstructing the ring address instead was tried and is also wrong:
    -- the vertical wrap modulus depends on the map's mirroring, so the
    -- harness would have to reimplement M1-C's ring arithmetic and could be
    -- wrong about it in exactly the way this check was.
    --
    -- emu.getScreenBuffer() is what the PPU actually put on screen. A
    -- renderer that silently stopped working produces a uniform SCREEN, and
    -- that is the thing worth asserting -- no ring arithmetic, no assumption
    -- about which nametable holds what.
    local rendering = (H.u8("ppu_mask") & 0x18) ~= 0
    if (H.u8("demo_redraw") ~= 0) or (not rendering) then
      -- Forced blank is legitimately uniform: it IS the backdrop colour.
      uniformSkipped = uniformSkipped + 1
    else
      local buf = emu.getScreenBuffer()
      local seen, distinct = {}, 0
      -- Every 16th pixel is 3,840 samples across the whole frame, which is
      -- ample to tell a scene from a flat fill at a fraction of the cost.
      for i = 1, #buf, 16 do
        local px = buf[i]
        if not seen[px] then seen[px] = true; distinct = distinct + 1 end
      end
      uniformChecks = uniformChecks + 1
      if distinct < 2 then
        blankScreens = blankScreens + 1
        H.log("UNIFORM SCREEN at frame " .. elapsed
              .. ": every sampled pixel is one colour with rendering "
              .. "enabled, so the renderer may have stopped")
      end
    end

    -- ---- player integrity, checked every interval ----
    -- These are the invariants that a long run can break and a short one
    -- cannot: a position that creeps outside the MAP, a pose that leaves its
    -- range, an OAM buffer that accumulates sprites, a player that ends up
    -- inside a wall after thousands of collision queries.
    --
    -- M1-B bounded the player by the 16x15 viewport and this counted
    -- departures from it. Assignment 007 section 8 removed that confinement,
    -- so the bound is the MAP -- which is the invariant that actually matters,
    -- because a position outside the map indexes resources that do not exist.
    local px, py = H.u8("player_mt_x"), H.u8("player_mt_y")
    if px >= H.u8("map_width") or py >= H.u8("map_height") then
      playerOutside = playerOutside + 1
      H.log(string.format("PLAYER OUTSIDE THE MAP at frame %d: player (%d,%d), "
                          .. "map %dx%d", elapsed, px, py,
                          H.u8("map_width"), H.u8("map_height")))
    end
    if playerCollision(px, py) ~= 0 then
      playerStuck = playerStuck + 1
      H.log(string.format("PLAYER IN A BLOCKING METATILE at frame %d: (%d,%d) "
                          .. "collision class %d",
                          elapsed, px, py, playerCollision(px, py)))
    end
    local pose, facing = H.u8("player_pose"), H.u8("player_dir")
    if pose > 2 or facing > 3 then
      poseWrong = poseWrong + 1
      H.log("PLAYER STATE OUT OF RANGE at frame " .. elapsed
            .. ": pose " .. pose .. " facing " .. facing)
    end
    poses[pose] = true
    facings[facing] = true
    positions[px .. "," .. py] = true

    -- OAM: the player's four native sprites PLUS four for each NPC the
    -- engine says it rendered, and everything else parked. An accumulating
    -- buffer would show as stray tiles.
    --
    -- THIS USED TO EXPECT EXACTLY FOUR. That was right while the production
    -- ROM's default population was the player alone; M1-D.2 gives every map
    -- an authored NPC population, so four is now only correct on a map with
    -- no NPCs and the check failed on 19 samples. `ent_drawn` is the
    -- engine's own count of rendered NPCs, and a clipped metasprite places
    -- fewer than four sprites, so the live total is bounded rather than
    -- exact.
    local live = 0
    for slot = 0, 63 do
      if H.oam8(slot * 4) < 239 then live = live + 1 end
    end
    local drawn = H.has("ent_drawn") and H.u8("ent_drawn") or 0
    if live > 4 * (1 + drawn) then
      oamWrong = oamWrong + 1
      H.log("OAM has " .. live .. " live sprites at frame " .. elapsed
            .. ", expected 4")
    end

    local fp = screenFingerprint()
    fingerprints[fp] = (fingerprints[fp] or 0) + 1

    H.log(string.format(
      "STRESS frame %d/%d (%.1fs emulated): map %d region %d, %d scene loads, "
      .. "missed %d, engine errors %d, screen fingerprint %08X",
      elapsed, target, elapsed / NTSC_FPS, H.u8("demo_map"),
      H.u8("demo_region"), sceneLoads, H.u16("missed_count"),
      H.u16("demo_errors"), fp))

    if H.u16("demo_errors") ~= 0 then
      H.checkEq(H.u16("demo_errors"), 0,
                "engine error count at frame " .. elapsed)
      break
    end

    -- Capture the first time each map is seen, so the evidence covers
    -- every environment. Three captures at fixed frame numbers would be
    -- at the mercy of where the selector happened to be -- the first
    -- version of this took three screenshots of the same scene.
    local current = H.u8("demo_map")
    if not shotFor[current] then
      shotFor[current] = true
      H.screenshot("world-stress-map" .. current)
    end
  end

  -- ------------------------------------------------------------- the report
  local distinctScenes = 0
  for _ in pairs(fingerprints) do distinctScenes = distinctScenes + 1 end

  H.meta("frames_run", elapsed)
  H.meta("emulated_seconds", string.format("%.1f", elapsed / NTSC_FPS))
  H.meta("emulated_minutes", string.format("%.2f", elapsed / NTSC_FPS / 60))
  H.meta("scene_loads", sceneLoads)
  H.meta("samples", samples)
  H.meta("unexpected_resets", resets)
  H.meta("ppu_sample_windows", ppuWindows)
  H.meta("ppu_frames_sampled", ppuWindows * 120)
  H.meta("ppu_invalid_accesses", ppuViolations)
  H.meta("ppu_accesses_total_ungated", watch.ungatedTotal)
  H.meta("bank_drift_events", bankDrift)
  H.meta("scroll_drift_events", scrollDrift)
  H.meta("uniform_screen_events", blankScreens)
  H.meta("uniform_checks_taken", uniformChecks)
  H.meta("uniform_checks_skipped_mid_load", uniformSkipped)
  H.meta("distinct_screen_fingerprints", distinctScenes)
  H.meta("final_missed_count", H.u16("missed_count"))
  H.meta("final_demo_errors", H.u16("demo_errors"))
  H.meta("final_bank_shadow", bankShadow())

  local distinctPositions = 0
  for _ in pairs(positions) do distinctPositions = distinctPositions + 1 end
  local poseCount, facingCount = 0, 0
  for _ in pairs(poses) do poseCount = poseCount + 1 end
  for _ in pairs(facings) do facingCount = facingCount + 1 end
  H.meta("walk_frames", walkFrames)
  H.meta("player_blocked_total", H.u16("player_blocked"))
  H.meta("player_sampled_positions", distinctPositions)
  H.meta("player_position_changes", positionChanges)
  H.meta("player_poses_seen", poseCount)
  H.meta("player_facings_seen", facingCount)
  H.meta("player_outside_map_events", playerOutside)
  H.meta("player_in_wall_events", playerStuck)
  H.meta("player_state_out_of_range_events", poseWrong)
  H.meta("oam_wrong_sprite_count_events", oamWrong)

  H.log(string.format(
    "INFO summary: %d frames, %.1f emulated seconds, %d scene loads, "
    .. "%d distinct screens, %d invalid PPU accesses in %d sampled frames, "
    .. "%d PPU accesses counted in total",
    elapsed, elapsed / NTSC_FPS, sceneLoads, distinctScenes, ppuViolations,
    ppuWindows * 120, watch.ungatedTotal))

  -- The loop advances in fixed chunks (a sampling window, three scene
  -- loads, then the remainder), so it lands ON or just past the target
  -- rather than exactly on it. Overshooting is harmless; stopping short
  -- is not, which is what this asserts.
  H.check(elapsed >= target,
          "the run reached its target of " .. target .. " frames (ran "
          .. elapsed .. ")")
  H.check(elapsed / NTSC_FPS >= REQUIRED_SECONDS,
          "the run covered at least " .. REQUIRED_SECONDS
          .. " emulated seconds (" .. string.format("%.1f", elapsed / NTSC_FPS)
          .. ")")
  H.checkEq(H.u16("demo_errors"), 0, "no rejected engine operation")
  H.checkEq(H.u16("missed_count"), 0, "no missed frame deadline")
  H.checkEq(resets, 0, "no unexpected reset")
  H.checkEq(ppuViolations, 0,
            "no invalid PPU access in " .. (ppuWindows * 120)
            .. " sampled frames")
  H.checkEq(bankDrift, 0,
            "R1-R7 never drifted and R0 was always an approved animation "
            .. "bank")
  H.checkEq(scrollDrift, 0,
            "the scroll registers agreed with the committed camera at every "
            .. "sample, including after every scene load")
  H.checkEq(blankScreens, 0,
            "the screen was never a uniform fill while fully rendered")
  -- THE GUARD MUST NOT HAVE SWALLOWED THE CHECK. If almost every sample
  -- landed mid-load there would be nothing left asserting the renderer
  -- works, and the check above would pass by never looking.
  H.check(uniformChecks >= 10,
          "only " .. uniformChecks .. " of " ..
          (uniformChecks + uniformSkipped) .. " screen samples were taken "
          .. "with the scene fully rendered; the mid-load guard has "
          .. "swallowed this check")
  H.log("SCREEN SAMPLES: " .. uniformChecks .. " taken, " .. uniformSkipped
        .. " skipped because a scene load was in progress")
  H.check(sceneLoads > 30,
          "the run performed " .. sceneLoads .. " scene loads, so scene "
          .. "initialisation and resource bank changes were exercised "
          .. "repeatedly rather than once")
  H.check(distinctScenes > 1,
          "the selector actually changed what was rendered (" .. distinctScenes
          .. " distinct screen fingerprints)")
  H.check(watch.ungatedTotal > 0,
          "PPU traffic was counted throughout, including outside the sampling "
          .. "windows")
  local endR0, endRest = bankParts()
  H.checkEq(endRest, defaultRest,
            "R1-R7 match their initial values at the end of the run")
  H.check(approvedR0[endR0],
          "R0 ended at " .. endR0 .. ", which is not one of the approved "
          .. "animation banks")

  -- ---- the M1-B workload, and the player invariants ----
  H.check(walkFrames > target / 2,
          "the player was walking for " .. walkFrames .. " of " .. elapsed
          .. " frames, so this is not M1-A's static workload")
  H.checkEq(playerOutside, 0,
            "the player never left the map")
  H.checkEq(playerStuck, 0,
            "the player was never inside a blocking metatile when sampled")
  H.checkEq(poseWrong, 0,
            "the player's pose and facing stayed in range")
  H.checkEq(oamWrong, 0,
            "OAM never held more sprites than the player and the rendered NPCs admit")
  H.check(positionChanges > 50,
          "the player's logical position changed " .. positionChanges
          .. " times between samples, so it walked continuously rather than "
          .. "moving once")
  H.check(distinctPositions > 4,
          "the player was sampled at " .. distinctPositions
          .. " distinct map positions")
  H.check(facingCount >= 2,
          "the player was sampled facing " .. facingCount
          .. " different directions")
  H.check(H.u16("player_blocked") > 0,
          "the player met at least one obstacle over the run ("
          .. H.u16("player_blocked") .. " refused steps), so collision was "
          .. "exercised rather than merely present")

  H.screenshot("world-stress-end")
  H.finish()
end

H.mode("authentic")
H.run(main, (ARGS.frames or DEFAULT_FRAMES) + 4000)
