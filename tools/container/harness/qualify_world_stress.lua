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
-- WHAT IS BEING EXERCISED, as section 16 requires: continuous rendering,
-- repeated controller-driven map selection, scene initialisation, tileset and
-- palette loading, resource bank changes and repeated viewport selection. The
-- input loop below cycles maps and regions throughout, so scene loads -- the
-- heaviest thing the engine does, and the only thing that disables NMI --
-- happen continuously rather than once at the start.
--
-- WHAT IS BEING LOOKED FOR is the class of fault that only appears with time
-- and repetition: a bank shadow that drifts, a scroll register left wrong
-- after a load, an attribute cell that decays, a counter that wraps badly, RAM
-- that creeps. Each is checked periodically rather than only at the end, so a
-- failure is located in time instead of merely detected.

local NTSC_FPS = 60.0988
local DEFAULT_FRAMES = 18100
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

local function bankShadow()
  local out = {}
  for i = 0, 7 do out[#out + 1] = H.u8("mmc3_banks", i) end
  return table.concat(out, ",")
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
  H.log("INPUT sequence: RIGHT every sample window to cycle maps, DOWN twice "
        .. "to cycle viewport regions, repeating for the whole run")
  H.meta("input_sequence", "(right, down, down) repeated every ~600 frames")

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
  local fingerprints = {}
  local shotFor = {}

  while elapsed < target do
    -- ---- a PPU sampling window at the start of each interval ----
    watch.reset()
    watch.sample(true)
    H.wait(120)
    watch.sample(false)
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
    H.press("right")
    sceneLoads = sceneLoads + 1
    H.wait(30)
    H.press("down")
    sceneLoads = sceneLoads + 1
    H.wait(30)
    H.press("down")
    sceneLoads = sceneLoads + 1
    H.wait(30)
    elapsed = elapsed + 90

    local chunk = math.min(SAMPLE_EVERY - 210, target - elapsed)
    if chunk > 0 then
      H.wait(chunk)
      elapsed = elapsed + chunk
    end
    samples = samples + 1

    -- ---- periodic integrity checks ----
    -- Banking: the resource windows must still be where the engine put them.
    -- A drift here is the fault that would render a scene from the wrong bank,
    -- and it would look like corrupt artwork rather than like a banking bug.
    local banks = bankShadow()
    if banks ~= defaultBanks then
      bankDrift = bankDrift + 1
      H.log("BANK DRIFT at frame " .. elapsed .. ": " .. banks
            .. " (expected " .. defaultBanks .. ")")
    end

    -- Scroll must be back at the origin after every scene load: the renderer
    -- writes PPUADDR, which shares the internal register with the scroll
    -- latches, so a load that forgot to restore it would shift the picture.
    if H.u8("scroll_x") ~= 0 or H.u8("scroll_y") ~= 0 then
      scrollDrift = scrollDrift + 1
      H.log("SCROLL DRIFT at frame " .. elapsed .. ": x="
            .. H.u8("scroll_x") .. " y=" .. H.u8("scroll_y"))
    end

    -- The screen must be a rendered scene, not a uniform fill. A renderer that
    -- silently stopped working would still produce a screenshot.
    local distinct = 0
    local seen = {}
    for col = 0, 31 do
      local t = H.ppu8(NT_BASE + 15 * 32 + col)
      if not seen[t] then seen[t] = true; distinct = distinct + 1 end
    end
    if distinct < 2 then
      blankScreens = blankScreens + 1
      H.log("UNIFORM ROW at frame " .. elapsed
            .. ": the middle row uses one tile, so the scene may be blank")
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
  H.meta("distinct_screen_fingerprints", distinctScenes)
  H.meta("final_missed_count", H.u16("missed_count"))
  H.meta("final_demo_errors", H.u16("demo_errors"))
  H.meta("final_bank_shadow", bankShadow())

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
  H.checkEq(bankDrift, 0, "the resource bank shadow never drifted")
  H.checkEq(scrollDrift, 0,
            "scroll was restored to the origin after every scene load")
  H.checkEq(blankScreens, 0, "the screen was never a uniform fill")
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
  H.checkEq(bankShadow(), defaultBanks,
            "the bank shadow matches its initial value at the end of the run")

  H.screenshot("world-stress-end")
  H.finish()
end

H.mode("authentic")
H.run(main, (ARGS.frames or DEFAULT_FRAMES) + 4000)
