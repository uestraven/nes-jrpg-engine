-- Integrated stress run: a long, uninterrupted session on the ROM's heaviest
-- workload.
--
--   python3 -I tools/container/run.py --script qualify_stress.lua \
--       --mode authentic --arg frames=109000 --out build/evidence \
--       --timeout 3600
--
-- Execution mode: AUTHENTIC. The stress screen is entered with the controller
-- and then simply left to run. Nothing is written to emulated memory, no PPU
-- write watcher is installed (its emu.getState() call per access would make a
-- run this long take hours without telling us anything the shorter
-- qualify_timing.lua run does not), and the screen itself performs no save
-- memory writes -- it says so on screen.
--
-- Why the target is 109,000 frames and not 108,000. The requirement is 30
-- minutes of emulated NTSC gameplay. NTSC does not run at exactly 60 frames
-- per second, it runs at 60.0988, so:
--
--     108,000 / 60.0988 = 1,797.0 s = 29 min 57 s   -- three seconds SHORT
--     109,000 / 60.0988 = 1,813.7 s = 30 min 14 s   -- clears it
--
-- The round number 108,000 only works if 60 fps is assumed, and it is not 60.
-- DEFAULT_FRAMES below is therefore 109,000.
--
-- The stress screen's own workload, from src/diagnostics/stress.s: background
-- and sprites with OAM DMA, controller polling, audio, and PRG and CHR bank
-- switching every iteration, with a bounded VRAM update.

local MENU_STRESS = 9
local SAMPLE_EVERY = 1800          -- about 30 emulated seconds
local NTSC_FPS = 60.0988
local DEFAULT_FRAMES = 109000      -- 30 min 14 s emulated; see the header
local REQUIRED_EMULATED_SECONDS = 1800

-- 16-bit counters wrap, which is normal over a run this long; a delta has to
-- be taken modulo 65,536 rather than assumed to be positive.
local function delta16(now, before)
  return (now - before) & 0xFFFF
end

local function main()
  local target = ARGS.frames or DEFAULT_FRAMES
  local targetSeconds = target / NTSC_FPS
  H.meta("target_frames", target)
  H.meta("target_emulated_seconds", string.format("%.1f", targetSeconds))
  H.meta("ntsc_fps", NTSC_FPS)
  H.log("INFO target: " .. target .. " frames = " ..
        string.format("%.1f", targetSeconds) .. " emulated seconds (" ..
        string.format("%.1f", targetSeconds / 60) .. " minutes) at " ..
        NTSC_FPS .. " fps")
  -- Stated up front, so a shortened run cannot be mistaken for a passing one
  -- by a reader who only sees the end of the report.
  if targetSeconds < REQUIRED_EMULATED_SECONDS then
    H.log("INFO SHORTFALL: this target is " ..
          string.format("%.1f", REQUIRED_EMULATED_SECONDS - targetSeconds) ..
          " emulated seconds short of the required " ..
          REQUIRED_EMULATED_SECONDS .. ". This run CANNOT satisfy the " ..
          "sustained stress requirement, because continuity over 30 emulated " ..
          "minutes is the property under test.")
    H.meta("satisfies_sustained_requirement", false)
  else
    H.meta("satisfies_sustained_requirement", true)
  end

  -- Unexpected resets. A reset mid-run would silently restart every counter
  -- and make the continuity claim false, so it is counted rather than assumed
  -- not to happen.
  local resets = 0
  emu.addEventCallback(function() resets = resets + 1 end, emu.eventType.reset)

  -- Invalid PPU accesses. The watcher is installed GATED: outside the sampling
  -- windows it only counts, so the run stays affordable, and inside them it
  -- classifies. Without this the sustained run would report nothing at all
  -- about PPU access validity, which Assignment 004-F section 4 requires.
  local watch = H.watchPpuWrites({ samples = 16, sampling = false })

  H.wait(30)
  H.checkEq(H.u8("app_state"), 0, "booted into the menu")

  local defaultBanks = {}
  for i = 0, 7 do defaultBanks[#defaultBanks + 1] = H.u8("mmc3_banks", i) end
  local defaultBankStr = table.concat(defaultBanks, ",")
  H.meta("default_bank_shadow", defaultBankStr)

  -- The input sequence, recorded explicitly so the run is reproducible. It is
  -- deliberately minimal: navigate to the stress screen, then touch nothing
  -- for the rest of the run. A sustained soak must not be perturbed by input.
  H.log("INPUT sequence: d-pad down x" .. MENU_STRESS ..
        " to reach menu index " .. MENU_STRESS .. ", then A to enter, then " ..
        "NO further input until B at the end of the run")
  H.meta("input_sequence",
         "down*" .. MENU_STRESS .. ",a,<idle for the whole run>,b")

  H.check(H.openMenuItem(MENU_STRESS), "entered the stress screen")
  H.wait(60)

  -- Initial counters, captured after the screen has settled.
  local initial = {
    frame_count = H.u16("frame_count"),
    iter_count = H.u16("iter_count"),
    err_count = H.u16("err_count"),
    missed_count = H.u16("missed_count"),
    stress_bank = H.u8("stress_bank"),
    stress_chr = H.u8("stress_chr"),
    sprite_count = H.u8("sprite_count"),
  }
  for key, value in pairs(initial) do
    H.meta("initial_" .. key, value)
  end
  H.log("INFO initial counters: frame=" .. initial.frame_count ..
        " iter=" .. initial.iter_count .. " err=" .. initial.err_count ..
        " missed=" .. initial.missed_count ..
        " prg_bank=" .. initial.stress_bank ..
        " chr_unit=" .. initial.stress_chr ..
        " sprites=" .. initial.sprite_count)
  H.check(H.screenHas("STRESS TEST"), "the stress screen is drawn")
  H.check(H.screenHas("NO SAVE MEMORY WRITES."),
          "the screen states it performs no save memory writes")
  H.screenshot("stress-start")

  local iterBefore = H.u16("iter_count")
  local samples = 0
  local stalls = 0
  local worstIterRate = nil
  local elapsed = 0
  local midpointTaken = false

  local ppuSampleWindows = 0
  local ppuViolations = 0
  local bankDrift = 0
  local lastBankPair = nil

  while elapsed < target do
    local chunk = math.min(SAMPLE_EVERY, target - elapsed)
    local iter0 = H.u16("iter_count")

    -- Open the PPU gate for a short window at the start of each interval, so
    -- access validity is sampled right across the run instead of only at the
    -- ends. 120 frames in every 1,800 is a 6.7% duty cycle.
    watch.reset()
    watch.sample(true)
    H.wait(120)
    watch.sample(false)
    ppuSampleWindows = ppuSampleWindows + 1
    local windowBad = watch["raster-bad"] + watch.prerender
    ppuViolations = ppuViolations + windowBad
    if windowBad > 0 then
      H.log("PPU violation in the window at frame " .. elapsed .. ": " ..
            watch.summary())
      for _, s in ipairs(watch.samples) do H.log("PPU sample: " .. s) end
    end

    H.wait(chunk - 120)
    elapsed = elapsed + chunk
    samples = samples + 1

    local iterated = delta16(H.u16("iter_count"), iter0)
    local errors = H.u16("err_count")
    local missed = H.u16("missed_count")
    local rate = iterated / chunk

    -- Mapper liveness, not integrity. The stress screen switches PRG and CHR
    -- banks every iteration, so its bank variables are EXPECTED to differ from
    -- the default set while it runs -- comparing them against the default
    -- mid-run would flag a fault on every sample. What is meaningful is that
    -- they keep moving: a bank index frozen across a whole sample window means
    -- the banking workload has stalled even if the frame counter has not.
    -- Integrity is checked where it is meaningful, after the return to the
    -- menu, where default banking must be restored.
    local bankNow = H.u8("stress_bank") .. "/" .. H.u8("stress_chr")
    if bankNow == lastBankPair then
      bankDrift = bankDrift + 1
      H.log("STRESS bank indices frozen at " .. bankNow ..
            " across the window ending at frame " .. elapsed)
    end
    lastBankPair = bankNow

    if iterated == 0 then stalls = stalls + 1 end
    if worstIterRate == nil or rate < worstIterRate then worstIterRate = rate end

    H.log(string.format(
      "STRESS frame %d/%d (%.1fs emulated): +%d iterations (%.3f/frame), " ..
      "errors %d, missed %d, state %d",
      elapsed, target, elapsed / NTSC_FPS, iterated, rate, errors, missed,
      H.u8("app_state")))

    -- Checked every sample rather than only at the end, so a failure is
    -- located in time instead of merely detected.
    if errors ~= 0 then
      H.checkEq(errors, 0, "stress: error count at frame " .. elapsed)
      break
    end
    if missed ~= 0 then
      H.checkEq(missed, 0, "stress: missed-frame count at frame " .. elapsed)
      break
    end
    if H.u8("app_state") ~= MENU_STRESS + 1 then
      H.checkEq(H.u8("app_state"), MENU_STRESS + 1,
                "stress: still on the stress screen at frame " .. elapsed)
      break
    end

    if not midpointTaken and elapsed >= target // 2 then
      midpointTaken = true
      H.screenshot("stress-midpoint")
      H.check(H.screenHas("STRESS TEST"),
              "stress: the screen is still legible at the midpoint")
    end
  end

  local totalIterations = delta16(H.u16("iter_count"), iterBefore)
  local emulatedSeconds = elapsed / NTSC_FPS

  -- Final counters, alongside the initial ones captured before the run.
  local final = {
    frame_count = H.u16("frame_count"),
    iter_count = H.u16("iter_count"),
    err_count = H.u16("err_count"),
    missed_count = H.u16("missed_count"),
    stress_bank = H.u8("stress_bank"),
    stress_chr = H.u8("stress_chr"),
    sprite_count = H.u8("sprite_count"),
  }
  for key, value in pairs(final) do H.meta("final_" .. key, value) end
  H.log("INFO final counters: frame=" .. final.frame_count ..
        " iter=" .. final.iter_count .. " err=" .. final.err_count ..
        " missed=" .. final.missed_count ..
        " prg_bank=" .. final.stress_bank ..
        " chr_unit=" .. final.stress_chr ..
        " sprites=" .. final.sprite_count)

  H.meta("frames_run", elapsed)
  H.meta("emulated_seconds", string.format("%.1f", emulatedSeconds))
  H.meta("emulated_minutes", string.format("%.2f", emulatedSeconds / 60))
  H.meta("iterations", totalIterations)
  H.meta("samples", samples)
  H.meta("worst_iterations_per_frame", string.format("%.3f", worstIterRate or 0))
  H.meta("err_count", final.err_count)
  H.meta("missed_count", final.missed_count)
  H.meta("unexpected_resets", resets)
  H.meta("ppu_sample_windows", ppuSampleWindows)
  H.meta("ppu_frames_sampled", ppuSampleWindows * 120)
  H.meta("ppu_invalid_accesses", ppuViolations)
  H.meta("ppu_accesses_total_ungated", watch.ungatedTotal)
  H.meta("bank_index_frozen_windows", bankDrift)

  H.log("INFO sustained run summary: " .. elapsed .. " frames, " ..
        string.format("%.1f", emulatedSeconds) .. " emulated seconds (" ..
        string.format("%.2f", emulatedSeconds / 60) .. " minutes), " ..
        totalIterations .. " iterations, " .. resets .. " resets, " ..
        ppuViolations .. " invalid PPU accesses in " ..
        (ppuSampleWindows * 120) .. " sampled frames, " ..
        watch.ungatedTotal .. " PPU accesses counted in total")

  H.checkEq(elapsed, target, "the run reached its target frame count")
  H.check(emulatedSeconds >= REQUIRED_EMULATED_SECONDS,
          "the run covered at least " .. REQUIRED_EMULATED_SECONDS ..
          " emulated seconds (" .. string.format("%.1f", emulatedSeconds) ..
          " at " .. NTSC_FPS .. " fps)")
  H.checkEq(final.err_count, 0, "no execution error over the whole run")
  H.checkEq(final.missed_count, 0, "no missed frame deadline over the whole run")
  H.checkEq(resets, 0, "no unexpected reset over the whole run")
  H.checkEq(ppuViolations, 0,
            "no invalid PPU access in " .. (ppuSampleWindows * 120) ..
            " sampled frames across " .. ppuSampleWindows .. " windows")
  H.checkEq(bankDrift, 0,
            "the bank indices kept moving in every sample window, so the " ..
            "banking workload never stalled")
  H.check(watch.ungatedTotal > 0,
          "PPU traffic was counted throughout the run, including outside the " ..
          "sampling windows (" .. watch.ungatedTotal .. " accesses)")
  H.checkEq(stalls, 0, "the workload never stalled for a whole sample window")
  H.check(totalIterations > 0,
          "the workload iterated " .. totalIterations ..
          " times (modulo 65536) over " .. elapsed .. " frames")
  H.check(H.screenHas("STRESS TEST"),
          "the stress screen is still legible at the end of the run")
  H.screenshot("stress-end")

  -- The run must leave the machine in the same state a short run does.
  H.check(H.backToMenu(), "returned to the menu after the stress run")
  H.check(H.screenHas("HARDWARE DIAGNOSTICS"),
          "the menu is intact after the stress run")
  local after = {}
  for i = 0, 7 do after[#after + 1] = H.u8("mmc3_banks", i) end
  H.checkEq(table.concat(after, ","), defaultBankStr,
            "the stress run restored default banking")
  H.checkEq(H.u16("missed_count"), 0,
            "no missed frame survives to the menu")
  H.screenshot("stress-back-at-menu")

  H.finish()
end

H.mode("authentic")
H.run(main, (ARGS.frames or DEFAULT_FRAMES) + 5000)
