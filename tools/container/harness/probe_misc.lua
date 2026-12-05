-- Probe: the output surface size, the sprite and status state keys, and the
-- CPU cycles-per-frame figure.
--
--   python3 -I tools/container/run.py --script probe_misc.lua \
--       --mode authentic --out build/evidence
--
-- Execution mode: AUTHENTIC. Read-only.
--
-- Why it exists. qualify_config.lua verifies pinned settings by their
-- observable consequences, and three of those observables had to be found
-- first. Measured 2026-12-05:
--
--   * emu.getScreenSize() returns {width = 256, height = 240}, which is the
--     observable for Nes.EnableHdPacks=false -- an applied HD pack replaces
--     tiles and scales the surface.
--   * ppu.statusFlags.spriteOverflow exists, which is the observable for the
--     sprite evaluation still running.
--   * 29780.500 CPU cycles per frame, the exact NTSC figure, which pins
--     Nes.Region and both PpuExtraScanlines knobs in one measurement. A PAL
--     frame is 33247.5 and each extra scanline would add about 113.7.

local function main()
  H.wait(30)

  local size = emu.getScreenSize()
  H.log("INFO getScreenSize: width=" .. tostring(size.width) ..
        " height=" .. tostring(size.height))

  local st = H.state()
  local keys = {}
  for k, v in pairs(st) do
    local key = tostring(k)
    local interesting = key:match("[Ss]prite") or key:match("status")
                        or key:match("^cpu") or key:match("masterClock")
                        or key:match("frameCount")
    -- The sprite RAM arrays are 256 keys of byte values, of no interest here.
    if interesting and not key:match("SpriteRam%d") then
      keys[#keys + 1] = key .. "=" .. tostring(v)
    end
  end
  table.sort(keys)
  for _, s in ipairs(keys) do H.log("K " .. s) end

  local c0 = H.cpuCycle()
  local f0 = H.ppuFrame()
  H.wait(60)
  local cycles = H.cpuCycle() - c0
  local frames = H.ppuFrame() - f0
  H.log("INFO " .. cycles .. " CPU cycles over " .. frames ..
        " frames = " .. string.format("%.3f", cycles / frames) ..
        " cycles/frame")

  H.checkEq(size.width, 256, "the output surface is 256 pixels wide")
  H.checkEq(size.height, 240, "the output surface is 240 pixels high")
  H.check(st["ppu.statusFlags.spriteOverflow"] ~= nil,
          "ppu.statusFlags.spriteOverflow is exposed")
  H.finish()
end

H.mode("authentic")
H.run(main, 2000)
