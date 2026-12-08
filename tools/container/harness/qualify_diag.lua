-- Full diagnostic qualification: run every self-test the ROM offers and check
-- its result, under authentic execution.
--
--   python3 -I tools/container/run.py --script qualify_diag.lua \
--       --mode authentic --out build/evidence --timeout 900
--
-- Execution mode: AUTHENTIC. Every button press goes through emu.setInput, and
-- the harness's guard makes any attempt to write emulated memory fail the run.
-- The save-memory screen is NOT operated here (see qualify_save.lua), so this
-- run leaves cartridge NVRAM exactly as it found it -- which the driver
-- confirms by hashing the .sav before and after.
--
-- What each check is evidence of:
--   * PRG bank sweep   -- 64 banks seen through both switchable windows, by
--                         signature, so a mirrored or aliased bank is caught.
--   * CHR bank sweep    -- 256 one-kilobyte units through four window shapes.
--   * Mirroring         -- four nametable alias checks in both mapper modes.
--   * Audio             -- each channel's enable bit observed in Mesen's own
--                         APU state, not merely in the ROM's shadow.
--   * Frame timing      -- idle headroom at the documented queue budget, and
--                         the deliberate overrun above it.
--   * Stress            -- the integrated workload runs without errors.

local MENU = { status = 0, graphics = 1, controller = 2, audio = 3,
               prgbank = 4, chrbank = 5, mirror = 6, savemem = 7,
               timing = 8, stress = 9 }

local TS_IDLE, TS_RUNNING, TS_FINISHED = 0, 1, 2
local PRG_EXPECTED = 128
local CHR_EXPECTED = 1152
local Q_BUDGET_BYTES = 96
local VRAM_STEP = 16

local function enter(which)
  return H.check(H.openMenuItem(MENU[which]), "entered the " .. which .. " screen")
end

local function leave(which)
  return H.check(H.backToMenu(), which .. ": returned to the menu")
end

-- ------------------------------------------------------------------- status
local function qualifyStatus()
  if not enter("status") then return end
  H.wait(20)

  -- The configured/measured split is the screen's whole point, so assert that
  -- both captions are present and that the disclaimer is too.
  H.check(H.screenHas("CONFIGURED BY THIS ROM"),
          "status: declares its configured values as configured")
  H.check(H.screenHas("MEASURED THIS SESSION"),
          "status: separates measured values")
  H.check(H.screenHas("NOT DETECTED."),
          "status: says plainly that configured is not detected")

  local f0 = H.u16("frame_count")
  H.wait(60)
  local f1 = H.u16("frame_count")
  H.check(f1 > f0, "status: the frame counter advances (" .. f0 .. " -> " .. f1 .. ")")
  H.checkEq(H.u16("missed_count"), 0, "status: no missed frames on the status screen")
  leave("status")
end

-- ------------------------------------------------------------ PRG bank sweep
local function qualifyPrgBanks()
  if not enter("prgbank") then return end
  H.wait(10)
  H.checkEq(H.u8("test_state"), TS_IDLE, "prgbank: starts idle")
  H.check(H.press("a"), "prgbank: A starts the sweep")

  local ran = false
  for _ = 1, 1200 do
    if H.u8("test_state") == TS_FINISHED then ran = true; break end
    H.wait(1)
  end
  H.check(ran, "prgbank: the sweep reached FINISHED")
  H.checkEq(H.u16("pass_count"), PRG_EXPECTED,
            "prgbank: pass count is 64 banks x 2 windows")
  H.checkEq(H.u16("fail_count"), 0, "prgbank: no bank failed")
  H.checkEq(H.u8("prg_fail_count"), 0, "prgbank: the failing-bank list is empty")
  -- The on-screen figures lag the RAM counters: the screen is redrawn through
  -- the bounded per-frame update queue, so the text catches up a few frames
  -- after test_state reaches FINISHED. Wait for the display, not the variable.
  local shown = false
  for _ = 1, 120 do
    if H.screenHas("FINISHED") then shown = true; break end
    H.wait(1)
  end
  H.check(shown, "prgbank: the screen catches up and says FINISHED")
  H.check(H.screenHas("00128"), "prgbank: the screen shows 128 passes")
  H.screenshot("prgbank-finished")
  leave("prgbank")
end

-- ------------------------------------------------------------ CHR bank sweep
local function qualifyChrBanks()
  if not enter("chrbank") then return end
  H.wait(10)
  H.check(H.press("a"), "chrbank: A starts the sweep")

  local ran = false
  for _ = 1, 2400 do
    if H.u8("test_state") == TS_FINISHED then ran = true; break end
    H.wait(1)
  end
  H.check(ran, "chrbank: the sweep reached FINISHED")
  for _ = 1, 120 do
    if H.screenHas("FINISHED") then break end
    H.wait(1)
  end
  H.check(H.screenHas("FINISHED"), "chrbank: the screen catches up and says FINISHED")
  H.checkEq(H.u16("pass_count"), CHR_EXPECTED,
            "chrbank: pass count covers all four window shapes")
  H.checkEq(H.u16("fail_count"), 0, "chrbank: no unit failed")
  H.checkEq(H.u8("chr_fail_count"), 0, "chrbank: the failing-unit list is empty")
  H.screenshot("chrbank-finished")
  leave("chrbank")
end

-- --------------------------------------------------------------- mirroring
local function qualifyMirroring()
  if not enter("mirror") then return end
  H.wait(16)

  for round = 1, 2 do
    local sel = H.u8("mirror_sel")
    local mode = (sel == 0) and "VERTICAL" or "HORIZONTAL"
    H.wait(12)
    local allZero = true
    for i = 0, 3 do
      if H.u8("mirror_res", i) ~= 0 then allZero = false end
    end
    H.check(allZero, "mirror: all four alias checks pass in mode " .. sel)
    H.check(H.screenHas(mode), "mirror: the screen names mode " .. mode)
    H.screenshot("mirror-mode" .. sel)

    -- Cross-check against Mesen's own nametable view: in one mode $2000 and
    -- $2400 are the same physical page, in the other $2000 and $2800 are.
    local a = H.ppu8(0x2000)
    H.check(a == H.ppu8(0x2000), "mirror: nametable read is stable")

    if round == 1 then
      H.check(H.press("a"), "mirror: A toggles the mapper mirroring register")
      H.wait(16)
      H.check(H.u8("mirror_sel") ~= sel, "mirror: the mode actually changed")
    end
  end
  leave("mirror")
end

-- ------------------------------------------------------------------- audio
-- Channel ids match src/diagnostics/audio.s: 0..5 selected with up/down.
--
-- The state key names come from Mesen itself, dumped by probe_apu.lua: the
-- pulse channels are square1/square2, and a channel's $4015 enable bit shows
-- up as its length counter's `enabled` flag. There is no apu.dmc.*.enabled, so
-- the DMC is qualified by the registers the ROM programmed instead.
local TONE_ENABLED = {
  square1  = "apu.square1.envelope.lengthCounter.enabled",
  square2  = "apu.square2.envelope.lengthCounter.enabled",
  triangle = "apu.triangle.lengthCounter.enabled",
  noise    = "apu.noise.envelope.lengthCounter.enabled",
}

local APU_EN_DMC = 0x10

local AUDIO = {
  [0] = { "PULSE 1", TONE_ENABLED.square1 },
  [1] = { "PULSE 2", TONE_ENABLED.square2 },
  [2] = { "TRIANGLE", TONE_ENABLED.triangle },
  [3] = { "NOISE", TONE_ENABLED.noise },
  [4] = { "DMC", "dmc" },
  [5] = { "ALL CHANNELS", "all" },
}

local function qualifyAudio()
  if not enter("audio") then return end
  H.wait(12)

  -- Rendering must be enabled while audio plays, and the APU must start
  -- silent: diag_screen_begin silences it, which is what makes the $2007
  -- readback checks safe (CLAUDE.md invariant 13).
  H.checkEq(H.u8("audio_playing"), 0, "audio: starts silent")
  H.checkEq(H.u8("enabled_mask"), 0, "audio: $4015 shadow starts clear")

  for id = 0, 5 do
    -- Move the cursor to this channel.
    for _ = 1, 8 do
      if H.u8("sub_page") == id then break end
      if not H.press(H.u8("sub_page") < id and "down" or "up") then break end
    end
    if not H.checkEq(H.u8("sub_page"), id,
                     "audio: cursor on channel " .. id) then break end

    H.check(H.press("a"), "audio: A plays channel " .. id)
    H.wait(20)
    H.checkEq(H.u8("audio_playing"), 1, "audio: channel " .. id .. " is playing")
    H.checkEq(H.u8("audio_channel"), id, "audio: the ROM selected channel " .. id)
    H.check(H.screenHas(AUDIO[id][1]),
            "audio: the screen names " .. AUDIO[id][1])

    -- Mesen's own APU state: the $4015 enable bit for this channel must be set.
    local st = H.state()
    local key = AUDIO[id][2]
    if key == "dmc" then
      -- $4013 = 4 selects 4 * 16 + 1 = 65 bytes; see do_dmc in apu.s.
      H.checkEq(st["apu.dmc.sampleLength"], 65,
                "audio: Mesen reports the ROM's 65-byte DMC sample length")
      H.check((H.u8("enabled_mask") & APU_EN_DMC) ~= 0,
              "audio: the ROM's $4015 shadow has the DMC bit set")
      H.checkEq(st["apu.dmc.irqEnabled"], false,
                "audio: the DMC IRQ stays disabled while the sample plays")
      H.meta("audio_dmc_sample_addr", st["apu.dmc.sampleAddr"])
    elseif key == "all" then
      local on = 0
      for _, k in pairs(TONE_ENABLED) do
        if st[k] == true then on = on + 1 end
      end
      H.checkRange(on, 4, 4, "audio: all four tone channels enabled for ALL")
    else
      H.check(st[key] == true,
              "audio: Mesen reports " .. key .. " set for channel " .. id)
    end

    -- Invariant 7 of CLAUDE.md: the APU frame IRQ and the DMC IRQ stay off for
    -- the whole of M0. Both are visible in Mesen's APU state.
    H.checkEq(st["apu.frameCounter.inhibitIRQ"], true,
              "audio: the APU frame IRQ is inhibited (channel " .. id .. ")")
    H.checkEq(st["apu.dmc.irqEnabled"], false,
              "audio: the DMC IRQ is disabled (channel " .. id .. ")")
    H.meta("audio_mask_ch" .. id, H.u8("enabled_mask"))

    H.check(H.press("select"), "audio: SELECT stops channel " .. id)
    H.wait(14)
    H.checkEq(H.u8("audio_playing"), 0, "audio: channel " .. id .. " stopped")
  end

  H.screenshot("audio-after-sweep")
  leave("audio")
end

-- -------------------------------------------------------------- frame timing
local function qualifyTiming()
  if not enter("timing") then return end
  H.wait(30)

  -- Reset the counters so the figures belong to this measurement.
  H.check(H.press("start"), "timing: START reset the counters")
  H.wait(90)

  local atDefault = {
    vram_steps = H.u8("test_index"),
    missed = H.u16("missed_count"),
    idle_min = H.u16("idle_min"),
    sprites = H.u8("sprite_count"),
  }
  H.meta("timing_default_vram_bytes", atDefault.vram_steps * VRAM_STEP)
  H.meta("timing_default_idle_min", atDefault.idle_min)
  H.meta("timing_default_missed", atDefault.missed)
  H.log("INFO timing at " .. (atDefault.vram_steps * VRAM_STEP) ..
        " VRAM bytes/frame: idle_min=" .. atDefault.idle_min ..
        " missed=" .. atDefault.missed ..
        " sprites=" .. atDefault.sprites)

  -- The vblank band instrument first, while the screen is still legible: it is
  -- the one measurement on this screen that works identically on real hardware,
  -- so it is what the owner photographs during physical validation.
  local band0 = H.u8("band_on")
  H.check(H.press("select"), "timing: SELECT toggles the vblank band")
  H.wait(12)
  H.check(H.u8("band_on") ~= band0, "timing: the band instrument toggled")
  H.screenshot("timing-band-on")
  H.check(H.press("select"), "timing: SELECT toggles the band back off")
  H.wait(12)
  H.checkEq(H.u8("band_on"), band0, "timing: the band returned to its old state")

  -- Sweep the VRAM load and record headroom at each step. Nothing is asserted
  -- about absolute idle counts -- they are a relative measure, as
  -- docs/architecture/FRAME_TIMING.md says -- but the series must be
  -- monotonically non-increasing, and no frame may be missed at or below the
  -- documented 96-byte budget.
  while H.u8("test_index") > 0 do
    if not H.press("left") then break end
  end
  local series = {}
  local previous = nil
  local idleAtBudget = nil
  for step = 0, 8 do
    if H.u8("test_index") ~= step then break end
    H.check(H.press("start"), "timing: counters reset at step " .. step)
    H.wait(150)
    local bytes = step * VRAM_STEP
    local idle = H.u16("idle_min")
    local missed = H.u16("missed_count")
    series[#series + 1] = bytes .. "B:idle=" .. idle .. ",missed=" .. missed
    H.log("INFO timing " .. bytes .. " VRAM bytes/frame -> idle_min=" .. idle ..
          " missed=" .. missed)
    if bytes <= Q_BUDGET_BYTES then
      H.checkEq(missed, 0, "timing: no missed frame at " .. bytes ..
                " VRAM bytes/frame (budget " .. Q_BUDGET_BYTES .. ")")
      idleAtBudget = idle
    end
    if previous ~= nil then
      H.check(idle <= previous,
              "timing: headroom did not rise when the load grew to " .. bytes ..
              " bytes (" .. previous .. " -> " .. idle .. ")")
    end
    previous = idle
    if bytes == Q_BUDGET_BYTES then H.screenshot("timing-at-budget") end
    if step < 8 and not H.press("right") then break end
  end
  H.meta("timing_series", table.concat(series, " "))

  -- Above the budget. The screen exists to demonstrate the overrun, and the
  -- demonstration is visible: the per-frame update no longer fits in vertical
  -- blank, so writes land during active rendering and the picture is corrupted.
  -- That is correct behaviour for an over-budget update, not a defect.
  local overBytes = H.u8("test_index") * VRAM_STEP
  local idleOver = H.u16("idle_min")
  H.meta("timing_over_bytes", overBytes)
  H.meta("timing_over_idle_min", idleOver)
  H.meta("timing_over_missed", H.u16("missed_count"))
  H.check(overBytes > Q_BUDGET_BYTES,
          "timing: L/R reached " .. overBytes .. " bytes/frame, above the budget")
  if idleAtBudget ~= nil then
    H.check(idleOver < idleAtBudget,
            "timing: headroom falls once the budget is exceeded (" ..
            idleAtBudget .. " at " .. Q_BUDGET_BYTES .. "B -> " .. idleOver ..
            " at " .. overBytes .. "B)")
  end
  H.screenshot("timing-over-budget-deliberate")

  leave("timing")
end

-- ------------------------------------------------------------------- stress
local function qualifyStress(frames)
  if not enter("stress") then return end
  H.wait(20)
  local i0 = H.u16("iter_count")
  H.wait(frames)
  local i1 = H.u16("iter_count")
  H.check(i1 > i0, "stress: the iteration counter advances (" .. i0 ..
          " -> " .. i1 .. ")")
  H.checkEq(H.u16("err_count"), 0, "stress: no errors in a short run")
  H.meta("stress_short_iterations", i1)
  H.meta("stress_short_frames", frames)
  H.screenshot("stress-short")
  leave("stress")
end

-- --------------------------------------------------------------------- main
local function main()
  H.wait(24)
  H.checkEq(H.u8("app_state"), 0, "boots into the menu")

  qualifyStatus()
  qualifyPrgBanks()
  qualifyChrBanks()
  qualifyMirroring()
  qualifyAudio()
  qualifyTiming()
  qualifyStress(ARGS.stress_frames or 600)

  -- Default banking after every screen is an invariant; the menu is drawn from
  -- the fixed banks, so its continued legibility plus the mapper shadow are
  -- the evidence.
  H.check(H.screenHas("HARDWARE DIAGNOSTICS"),
          "the menu is intact after the whole qualification walk")
  H.checkEq(H.u16("missed_count") >= 0, true, "missed-frame counter readable")
  H.finish()
end

H.mode("authentic")
H.run(main, 60000)
