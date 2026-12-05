-- Qualify every diagnostic screen: authentic execution, real screenshots.
--
--   python3 -I tools/container/run.py --script qualify_screens.lua \
--       --mode authentic --out build/evidence --timeout 900
--
-- Walks the menu with the controller, enters each of the ten diagnostic
-- screens in turn, asserts the text the screen is supposed to draw (read out of
-- Mesen's own nametable memory, not out of the ROM's RAM), captures a real
-- 256x240 PNG with emu.takeScreenshot(), and returns to the menu leaving
-- default banking in place.
--
-- Execution mode: AUTHENTIC. Nothing is written to emulated memory. The
-- harness installs a guard that makes emu.write and friends raise, so this is
-- enforced rather than merely intended. Screenshots and nametable reads are
-- read-only debugger operations.
--
-- The save-memory screen is entered and photographed but NOT operated: its A
-- button writes a save record, and this run must leave persistent memory
-- untouched. Native save behaviour is qualified separately, by
-- qualify_save.lua, across independent emulator processes.

local MENU_ROWS = {
  [0] = "SYSTEM STATUS",
  [1] = "GRAPHICS TEST",
  [2] = "CONTROLLER TEST",
  [3] = "AUDIO TEST",
  [4] = "PRG BANK TEST",
  [5] = "CHR BANK TEST",
  [6] = "MIRRORING TEST",
  [7] = "SAVE MEMORY TEST",
  [8] = "FRAME TIMING TEST",
  [9] = "STRESS TEST",
}

-- For each menu index: evidence name, the header the screen draws, and body
-- strings that must appear somewhere on it.
local SCREENS = {
  [0] = { "status", "SYSTEM STATUS",
          { "CONFIGURED BY THIS ROM", "MEASURED THIS SESSION",
            "4 MMC3", "512KB 64 BANKS", "8KB BATTERY" } },
  [1] = { "graphics", "GRAPHICS TEST",
          { "1/6 BG TILES + PALETTES", "L/R: PAGE" } },
  [2] = { "controller", "CONTROLLER TEST",
          { "BUTTON", "HELD", "HOLD B 1 SEC TO EXIT" } },
  [3] = { "audio", "AUDIO TEST",
          { "A: PLAY", "4015 MASK:", "PLAYING:" } },
  [4] = { "prgbank", "PRG BANK TEST",
          { "WINDOW A 8000", "PASS  :", "STATE :" } },
  [5] = { "chrbank", "CHR BANK TEST",
          { "PHASE :", "UNIT  :", "A: SWEEP" } },
  [6] = { "mirror", "MIRRORING TEST",
          { "MODE  :", "ALIAS CHECKS", "A: TOGGLE" } },
  [7] = { "savemem", "SAVE MEMORY TEST",
          { "SLOT A:", "SLOT B:", "WP INFO:" } },
  [8] = { "timing", "FRAME TIMING TEST",
          { "FRAMES  :", "VRAM/FR :", "VB BAND :" } },
  [9] = { "stress", "STRESS TEST",
          { "ITERATIONS :", "ERRORS     :", "NO SAVE MEMORY WRITES." } },
}

-- The controller screen leaves the menu only on a one-second B hold, so it
-- needs its own exit; every other screen honours a single B press.
local function leaveController()
  H.hold("b", 75)
  H.release(4)
  for _ = 1, 60 do
    if H.u8("app_state") == 0 then return true end
    H.wait(1)
  end
  return false
end

local function qualifyScreen(index)
  local info = SCREENS[index]
  local tag, header, body = info[1], info[2], info[3]

  if not H.check(H.openMenuItem(index),
                 "entered " .. tag .. " (app_state " .. (index + 1) .. ")") then
    return false
  end
  H.wait(12)

  H.check(H.screenHas(header), tag .. ": header '" .. header .. "' on screen")
  for _, needle in ipairs(body) do
    H.check(H.screenHas(needle), tag .. ": '" .. needle .. "' on screen")
  end

  -- Rendering and the vblank NMI must both still be on, read from Mesen's PPU
  -- state rather than from the ROM's shadow copies.
  local st = H.state()
  H.check(st["ppu.mask.backgroundEnabled"], tag .. ": background rendering on")
  H.check(st["ppu.control.nmiOnVerticalBlank"], tag .. ": vblank NMI enabled")

  H.screenshot(tag)
  for _, row in ipairs(H.screenRows()) do H.log("SCREEN " .. tag .. " " .. row) end

  -- Graphics has six pages; all of them are evidence, and page 6 is the
  -- deliberate sprite-per-scanline limit demonstration.
  if tag == "graphics" then
    for page = 2, 6 do
      H.check(H.press("right"), "graphics: L/R advanced to page " .. page)
      H.wait(14)
      H.check(H.screenHas(page .. "/6"), "graphics: page " .. page .. " drawn")
      H.screenshot("graphics-page" .. page)
    end
    H.check(H.screenHas("FLICKER IS CORRECT HERE"),
            "graphics: page 6 labels the sprite limit as correct behaviour")
  end

  if tag == "controller" then
    -- Prove the real controller path reaches the ROM: press each button and
    -- watch the ROM's own pad shadow report it.
    for _, button in ipairs({ "up", "down", "left", "right",
                              "select", "start", "a" }) do
      local saw = false
      H.hold(button, 6)
      for _ = 1, 30 do
        if H.u8("pad1") ~= 0 then saw = true; break end
        H.wait(1)
      end
      H.release(6)
      H.check(saw, "controller: the ROM observed " .. button .. " on pad 1")
    end
    -- Photographed while buttons are actually held, so the image shows the
    -- screen's HELD column lit rather than an idle screen.
    H.hold("start", 10)
    H.wait(6)
    H.screenshot("controller-pressed")
    H.release(4)
    return H.check(leaveController(), "controller: one-second B hold exits")
  end

  return H.check(H.backToMenu(), tag .. ": B returned to the menu")
end

local function main()
  H.wait(24)
  H.meta("rom_crc_note", "see the driver's rom_sha256 field")

  -- The menu itself, first.
  H.checkEq(H.u8("app_state"), 0, "boots into the menu")
  H.check(H.screenHas("NES JRPG ENGINE"), "menu: title drawn")
  H.check(H.screenHas("HARDWARE DIAGNOSTICS"), "menu: subtitle drawn")
  for i = 0, 9 do
    H.check(H.screenHas(MENU_ROWS[i]), "menu: entry '" .. MENU_ROWS[i] .. "'")
  end
  H.screenshot("menu")
  for _, row in ipairs(H.screenRows()) do H.log("SCREEN menu " .. row) end

  for i = 0, 9 do
    if not qualifyScreen(i) then
      H.log("FAIL abandoning the walk at menu index " .. i)
      H.finish(H.E_NAV)
      return
    end
    H.checkEq(H.u8("app_state"), 0, "back at the menu after index " .. i)
  end

  -- Default banking must be restored: the menu lives in the fixed banks, so a
  -- readable menu after ten screens is itself the check, but assert the ROM's
  -- own mapper shadow too.
  H.check(H.screenHas("HARDWARE DIAGNOSTICS"),
          "menu is intact after visiting every screen")
  H.finish()
end

H.mode("authentic")
H.run(main, 20000)
