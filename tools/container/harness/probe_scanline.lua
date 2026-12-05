-- Probe: Mesen's NES scanline numbering, and where the ROM's PPU writes
-- actually land.
--
--   python3 -I tools/container/run.py --script probe_scanline.lua \
--       --mode authentic --out build/evidence --arg steps=6 --arg frames=120
--
-- Execution mode: AUTHENTIC. A read-only write watcher plus emu.getState().
--
-- Why it exists. The PPU access classifier in harness.lua needs to know which
-- scanline numbers mean what, and the first version of it assumed the NESdev
-- convention in which the pre-render line is 261. Mesen does not use that
-- convention. Measured 2026-12-05:
--
--   -1        pre-render. There is no scanline 261.
--   0..239    visible
--   240       post-render; the endFrame event always fires here
--   241..260  vertical blank; the nmi event fires at 241, dot ~25-33
--
-- The register histogram also established that Mesen reports an OAM DMA as 256
-- individual writes to $2004, which is why H.watchPpuWrites classifies the
-- burst once from its $4014 trigger instead.
--
-- ARGS.steps sets the frame timing screen's VRAM load in 16-byte units;
-- ARGS.frames sets the measurement window.

local MENU_TIMING = 8
local VRAM_STEP = 16

local scanlineHist = {}
local registerHist = {}
local nmiSamples = {}

local function bump(t, k) t[k] = (t[k] or 0) + 1 end

local function main()
  H.wait(24)

  for _ = 1, 3 do
    local st = H.state()
    H.log("INFO endFrame scanline=" .. st["ppu.scanline"] ..
          " dot=" .. st["ppu.cycle"] .. " frame=" .. st["ppu.frameCount"])
    H.wait(1)
  end

  emu.addEventCallback(function()
    if #nmiSamples < 6 then
      local st = emu.getState()
      nmiSamples[#nmiSamples + 1] = st["ppu.scanline"] .. "/" .. st["ppu.cycle"]
    end
  end, emu.eventType.nmi)

  emu.addMemoryCallback(function(address, value)
    bump(scanlineHist, emu.getState()["ppu.scanline"])
    bump(registerHist, 0x2000 + (address & 7))
  end, emu.callbackType.write, 0x2000, 0x3FFF, emu.cpuType.nes, H.CPU)

  -- The frame timing screen is used because its VRAM load is adjustable, so
  -- the histogram can be taken at a load that overruns vertical blank and the
  -- scanlines past the end of it become visible.
  H.check(H.openMenuItem(MENU_TIMING), "entered the frame timing screen")
  H.wait(30)
  while H.u8("test_index") > 0 do
    if not H.press("left") then break end
  end
  for _ = 1, (ARGS.steps or 6) do
    if not H.press("right") then break end
  end
  H.log("INFO configured VRAM load = " .. (H.u8("test_index") * VRAM_STEP) ..
        " bytes per frame")

  scanlineHist, registerHist = {}, {}
  local frames = ARGS.frames or 120
  H.wait(frames)

  local scanlines = {}
  for k in pairs(scanlineHist) do scanlines[#scanlines + 1] = k end
  table.sort(scanlines)
  local total = 0
  for _, k in ipairs(scanlines) do total = total + scanlineHist[k] end
  H.log("INFO " .. total .. " PPU writes over " .. frames .. " frames")
  for _, k in ipairs(scanlines) do
    H.log(string.format("SL %4d : %d", k, scanlineHist[k]))
  end

  local registers = {}
  for k in pairs(registerHist) do registers[#registers + 1] = k end
  table.sort(registers)
  for _, k in ipairs(registers) do
    H.log(string.format("REG $%04X : %d  (%.1f per frame)", k,
                        registerHist[k], registerHist[k] / frames))
  end
  H.log("INFO nmi event scanline/dot: " .. table.concat(nmiSamples, " "))

  H.check(total > 0, "PPU writes were observed")
  H.check(#nmiSamples > 0, "NMI events were observed")
  H.finish()
end

H.mode("authentic")
H.run(main, 4000)
