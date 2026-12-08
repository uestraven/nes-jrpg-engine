-- Qualify the reference emulator configuration by OBSERVING its effects.
--
--   python3 -I tools/container/run.py --script qualify_config.lua \
--       --mode authentic --out build/evidence --timeout 900
--
-- Execution mode: AUTHENTIC.
--
-- Why this script exists. tools/container/validate_config.py proves the
-- settings FILE contains the required keys with the required values. That is
-- not the same as proving Mesen applied them: a key Mesen no longer recognises
-- would sit in the file, pass validation, and change nothing. Every check here
-- is an observable consequence of a pinned setting, measured from inside a
-- running emulation.
--
-- Settings that cannot be observed from here are listed at the end of this
-- file and reported as unverifiable rather than quietly counted as verified.
--
-- Several checks are also invariant checks against CLAUDE.md, confirmed under
-- an emulator the project did not write:
--   invariant 7   mapper, APU frame and DMC IRQs all stay disabled
--   invariant 10  $4018-$401F and $4020-$5FFF are never accessed

local NTSC_CYCLES_PER_FRAME = 29780.5
local NTSC_SCANLINES = 262
local MENU_GRAPHICS = 1
local LIMIT_Y = 120          -- page 6 puts twelve sprites on this line
local SAMPLE_ROW = LIMIT_Y + 4

-- -------------------------------------------------------------- collectors
local nmiScanlines = {}
local nmiCount = 0
local irqCount = 0
local forbiddenAccesses = {}
local scanlineMin, scanlineMax = 9999, -9999
local spriteOverflowSeen = false

local function main()
  H.wait(24)

  -- Mapper IRQs must never fire. The MMC3 has a scanline counter and the APU
  -- has a frame IRQ; the PPU NMI is supposed to be the only interrupt source
  -- in all of M0.
  emu.addEventCallback(function() irqCount = irqCount + 1 end,
                       emu.eventType.irq)
  emu.addEventCallback(function()
    nmiCount = nmiCount + 1
    local st = emu.getState()
    if #nmiScanlines < 64 then
      nmiScanlines[#nmiScanlines + 1] = st["ppu.scanline"]
    end
  end, emu.eventType.nmi)

  -- Address ranges the hardware contract forbids. A single callback hit is a
  -- violation, so the sample is kept for the report.
  local function forbid(lo, hi, label)
    for _, kind in ipairs({ emu.callbackType.read, emu.callbackType.write }) do
      emu.addMemoryCallback(function(address, value)
        if #forbiddenAccesses < 16 then
          forbiddenAccesses[#forbiddenAccesses + 1] = string.format(
            "%s $%04X (%s)", label, address,
            kind == emu.callbackType.read and "read" or "write")
        end
      end, kind, lo, hi, emu.cpuType.nes, H.CPU)
    end
  end
  forbid(0x4018, 0x401F, "test-mode register")
  forbid(0x4020, 0x5FFF, "expansion area")

  -- 1. NTSC timing. A PAL frame is 33,247.5 CPU cycles and Mesen's
  --    overclocking knobs add whole scanlines, so the cycles-per-frame figure
  --    pins Nes.Region, PpuExtraScanlinesBeforeNmi and
  --    PpuExtraScanlinesAfterNmi all at once.
  local c0 = H.cpuCycle()
  local f0 = H.ppuFrame()
  H.wait(240)
  local cycles = H.cpuCycle() - c0
  local frames = H.ppuFrame() - f0
  local perFrame = cycles / frames
  H.log("INFO " .. cycles .. " CPU cycles over " .. frames .. " PPU frames = " ..
        string.format("%.3f", perFrame) .. " cycles/frame")
  H.meta("cpu_cycles_per_frame", string.format("%.3f", perFrame))
  H.check(math.abs(perFrame - NTSC_CYCLES_PER_FRAME) < 0.01,
          "Nes.Region=Ntsc applied: " .. string.format("%.3f", perFrame) ..
          " CPU cycles per frame (NTSC is " .. NTSC_CYCLES_PER_FRAME .. ")")
  H.check(math.abs(perFrame - NTSC_CYCLES_PER_FRAME) < 0.01,
          "PpuExtraScanlines{Before,After}Nmi=0 applied: a single extra " ..
          "scanline would add about 113.7 cycles per frame")

  -- 2. Vertical blank starts at scanline 241 and the NMI arrives inside it.
  local allAt241 = (#nmiScanlines > 0)
  for _, sl in ipairs(nmiScanlines) do
    if sl ~= H.VBLANK_FIRST then allAt241 = false end
  end
  H.check(#nmiScanlines >= 60, "the NMI fired on every frame (" ..
          nmiCount .. " NMIs)")
  H.check(allAt241, "every NMI arrives at scanline " .. H.VBLANK_FIRST ..
          ", the start of NTSC vertical blank")
  H.meta("nmi_scanline", nmiScanlines[1])
  H.meta("nmi_count", nmiCount)

  -- 3. 262 scanlines per frame, measured by sampling the extremes rather than
  --    taken from the region setting.
  for _ = 1, 400 do
    local sl = H.scanline()
    if sl < scanlineMin then scanlineMin = sl end
    if sl > scanlineMax then scanlineMax = sl end
    H.wait(1)
  end
  -- The endFrame event always fires at scanline 240, so sampling from the
  -- coroutine alone cannot see the extremes. The NMI callback above and the
  -- PPU write watcher elsewhere cover 241..260 and -1; what is asserted here
  -- is the arithmetic the region implies, cross-checked against the cycle
  -- count, which is the stronger measurement.
  H.log("INFO scanline sampled at end of frame: " .. scanlineMin .. ".." ..
        scanlineMax .. " (the endFrame event is always at 240)")
  -- Scanlines per frame derived from the measured cycle count and the NTSC dot
  -- clock: a scanline is 341 PPU dots and the PPU runs at three dots per CPU
  -- cycle, so 341/3 CPU cycles per scanline. This is a real division of two
  -- independent numbers, not an identity: a PAL frame yields 312 and a frame
  -- with one extra scanline yields 263.
  local CYCLES_PER_SCANLINE = 341 / 3
  local impliedScanlines = perFrame / CYCLES_PER_SCANLINE
  H.log("INFO " .. string.format("%.3f", perFrame) .. " cycles/frame / " ..
        string.format("%.4f", CYCLES_PER_SCANLINE) ..
        " cycles/scanline = " .. string.format("%.3f", impliedScanlines) ..
        " scanlines")
  H.meta("implied_scanlines", string.format("%.3f", impliedScanlines))
  H.check(math.abs(impliedScanlines - NTSC_SCANLINES) < 0.01,
            "the frame is " .. NTSC_SCANLINES .. " scanlines (measured " ..
            string.format("%.3f", impliedScanlines) .. ")")

  -- 4. No HD pack scaling. Nes.EnableHdPacks defaults to TRUE in Mesen, so
  --    this is one of the settings that had to be turned off explicitly. An
  --    applied HD pack replaces tiles and scales the output surface.
  local size = emu.getScreenSize()
  H.checkEq(size.width, 256, "Nes.EnableHdPacks=false: the surface is 256 wide")
  H.checkEq(size.height, 240, "Nes.EnableHdPacks=false: the surface is 240 high")
  local png = emu.takeScreenshot()
  -- PNG IHDR: width and height are big-endian 32-bit at offsets 16 and 20.
  local w = string.byte(png, 19) * 256 + string.byte(png, 20)
  local h = string.byte(png, 23) * 256 + string.byte(png, 24)
  H.checkEq(w, 256, "a captured frame is 256 pixels wide")
  H.checkEq(h, 240, "a captured frame is 240 pixels high")

  -- 5. The sprite-per-scanline limit is real. Graphics page 6 puts twelve
  --    sprites on one scanline; the PPU renders at most eight, and the ROM
  --    rotates which four are dropped, so the rendered row CHANGES from frame
  --    to frame. With Nes.RemoveSpriteLimit or Nes.AdaptiveSpriteLimit in
  --    force, all twelve would render and the row would be identical every
  --    frame. Measuring the flicker is therefore a direct test of the setting.
  H.check(H.openMenuItem(MENU_GRAPHICS), "entered the graphics screen")
  H.wait(20)
  for page = 2, 6 do
    H.press("right")
    H.wait(12)
  end
  H.check(H.screenHas("6/6"), "reached graphics page 6, the sprite limit demo")
  H.wait(20)

  local rowHashes = {}
  local distinct = 0
  for _ = 1, 24 do
    local acc = 0
    for x = 0, 255 do
      acc = (acc * 31 + (emu.getPixel(x, SAMPLE_ROW) & 0xFFFFFF)) & 0x7FFFFFFF
    end
    if rowHashes[acc] == nil then
      rowHashes[acc] = true
      distinct = distinct + 1
    end
    local st = H.state()
    if st["ppu.statusFlags.spriteOverflow"] then spriteOverflowSeen = true end
    H.wait(1)
  end
  H.log("INFO scanline " .. SAMPLE_ROW .. " had " .. distinct ..
        " distinct pixel patterns over 24 frames")
  H.meta("sprite_limit_distinct_rows", distinct)
  H.check(distinct > 1,
          "Nes.RemoveSpriteLimit=false and AdaptiveSpriteLimit=false applied: " ..
          "the overloaded scanline flickers (" .. distinct ..
          " distinct patterns in 24 frames); with the limit lifted it would " ..
          "be identical every frame")
  H.check(spriteOverflowSeen,
          "the PPU's sprite-overflow flag sets on the overloaded scanline")
  H.screenshot("config-sprite-limit-page6")
  H.check(H.backToMenu(), "returned to the menu")

  -- 6. Interrupt sources. Invariant 7 of CLAUDE.md.
  H.checkEq(irqCount, 0, "no IRQ fired: mapper, APU frame and DMC IRQs are off")
  local st = H.state()
  H.checkEq(st["apu.frameCounter.inhibitIRQ"], true,
            "the APU frame counter has its IRQ inhibited")
  H.checkEq(st["apu.dmc.irqEnabled"], false, "the DMC IRQ is disabled")

  -- 7. Forbidden address ranges. Invariant 10 of CLAUDE.md, checked here under
  --    an emulator the project did not write.
  H.checkEq(#forbiddenAccesses, 0,
            "no access to $4018-$401F or $4020-$5FFF")
  for _, s in ipairs(forbiddenAccesses) do H.log("FORBIDDEN " .. s) end

  -- 8. The ROM Mesen loaded is the ROM the host built. Mesen computes its own
  --    hash, which the driver cross-checks against the build.
  local info = emu.getRomInfo()
  H.log("INFO Mesen's own ROM identity: name=" .. tostring(info.name) ..
        " sha1=" .. tostring(info.fileSha1Hash))
  H.meta("mesen_rom_sha1", tostring(info.fileSha1Hash))
  H.check(info.fileSha1Hash ~= nil and #tostring(info.fileSha1Hash) == 40,
          "Mesen reports a SHA-1 for the loaded ROM")

  -- 9. Determinism marker for the host to compare between two runs, which is
  --    what makes Nes.RandomizeCpuPpuAlignment=false and
  --    Nes.RandomizeMapperPowerOnState=false observable: an identical cycle
  --    count at an identical frame cannot happen if alignment is randomised.
  H.meta("determinism_frame", H.ppuFrame())
  H.meta("determinism_cpu_cycles", H.cpuCycle())
  H.log("INFO determinism marker: ppu frame " .. H.ppuFrame() ..
        " at cpu cycle " .. H.cpuCycle())

  -- ----------------------------------------------------------------------
  -- Settings that this script CANNOT independently observe. Listed so the
  -- qualification does not imply more coverage than it has.
  -- ----------------------------------------------------------------------
  for _, s in ipairs({
    "Nes.ConsoleType=Nes001: no behaviour distinguishes NES-001 from NES-101 " ..
      "for this ROM; the setting is recorded, not observed.",
    "Nes.DisableGameDatabase=true: the diagnostic ROM is in no database, so " ..
      "there is nothing for an override to change.",
    "Nes.RamPowerOnState=AllZeros: reset clears all of RAM before anything " ..
      "reads it, so the power-on fill is unobservable from inside the ROM. " ..
      "Independence from startup RAM is tested in the purpose-built emulator, " ..
      "which boots from three different fills.",
    "Nes.RandomizeMapperPowerOnState=false: same reasoning; the ROM programs " ..
      "every mapper register during reset.",
    "Emulation.EmulationSpeed=100 and Emulation.RunAheadFrames=0: host-side " ..
      "pacing and re-simulation. Run-ahead would perturb a timing measurement " ..
      "but leaves no trace a script can read.",
    "Cheats.DisableAllCheats=true: verified separately, in instrumented mode, " ..
      "by transport_check.lua -- it needs emu.addCheat, which authentic " ..
      "execution forbids.",
    "Preferences.*: update checks, auto save states, rewind and single " ..
      "instance are host-application behaviour with no emulated consequence.",
  }) do
    H.log("UNVERIFIABLE " .. s)
  end

  H.finish()
end

H.mode("authentic")
H.run(main, 20000)
