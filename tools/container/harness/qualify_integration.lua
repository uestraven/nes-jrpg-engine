-- Controller-driven integration qualification.
--
--   python3 -I tools/container/run.py --script qualify_integration.lua \
--       --mode authentic --out build/evidence --timeout 1200
--
-- Execution mode: AUTHENTIC. Every transition in this script is caused by a
-- controller press delivered through emu.setInput from the inputPolled event,
-- which is the path the ROM reads with $4016. Nothing is written to emulated
-- memory, nothing is forced by setting app_state, and no save state is loaded.
-- The harness's guard makes that enforceable rather than aspirational.
--
-- What it is trying to break, as opposed to what qualify_screens.lua checks:
--   * repeated entry and exit of every screen, twice around, so a screen that
--     corrupts state on its second visit is caught;
--   * default banking restored after every screen, read from the ROM's own
--     MMC3 shadows AND confirmed by the menu still being legible, since the
--     menu lives in the fixed banks;
--   * the cursor wrapping both ways at both ends of the menu;
--   * both controller ports;
--   * rapid input, with presses closer together than a screen's redraw;
--   * sub-page navigation inside the screens that have sub-pages;
--   * a console reset mid-session, after which the ROM must come back up.

local MENU_COUNT = 10
local MENU_CONTROLLER = 2
local MENU_TIMING = 8

local SCREEN_HEADERS = {
  [0] = "SYSTEM STATUS", [1] = "GRAPHICS TEST", [2] = "CONTROLLER TEST",
  [3] = "AUDIO TEST", [4] = "PRG BANK TEST", [5] = "CHR BANK TEST",
  [6] = "MIRRORING TEST", [7] = "SAVE MEMORY TEST", [8] = "FRAME TIMING TEST",
  [9] = "STRESS TEST",
}

-- Default banking after reset, from src/hardware/mapper/mmc3.s. The ROM keeps
-- a shadow of the four CHR/PRG bank registers it programmed; after every screen
-- it must be back to the default set.
local function bankShadow()
  local out = {}
  for i = 0, 7 do out[#out + 1] = H.u8("mmc3_banks", i) end
  return table.concat(out, ",")
end

local function leaveScreen(index)
  if index == MENU_CONTROLLER then return H.recoverToMenu() end
  return H.backToMenu()
end

local function main()
  H.wait(24)
  H.checkEq(H.u8("app_state"), 0, "booted into the menu")

  local defaultBanks = bankShadow()
  H.log("INFO default MMC3 bank shadow: " .. defaultBanks)
  H.meta("default_bank_shadow", defaultBanks)
  local defaultMirror = H.u8("mmc3_mirror")
  local defaultProt = H.u8("mmc3_ram_prot")
  H.meta("default_mmc3_mirror", defaultMirror)
  H.meta("default_mmc3_ram_prot", string.format("%02X", defaultProt))

  -- 1. Cursor wrap in both directions, driven only by the d-pad.
  H.log("-- menu cursor --")
  for _ = 1, MENU_COUNT do
    if not H.press("down") then break end
  end
  H.checkEq(H.u8("menu_index"), 0,
            "the cursor wraps from the last entry back to the first")
  H.check(H.press("up"), "up from the first entry")
  H.checkEq(H.u8("menu_index"), MENU_COUNT - 1,
            "the cursor wraps from the first entry to the last")
  H.check(H.gotoMenuItem(0), "the cursor returns to the first entry")

  -- 2. Two full passes over every screen.
  for pass = 1, 2 do
    H.log("-- pass " .. pass .. " over every screen --")
    for index = 0, MENU_COUNT - 1 do
      if not H.check(H.openMenuItem(index),
                     "pass " .. pass .. ": entered index " .. index) then
        H.finish(H.E_NAV)
        return
      end
      H.wait(20)
      H.check(H.screenHas(SCREEN_HEADERS[index]),
              "pass " .. pass .. ": index " .. index .. " drew '" ..
              SCREEN_HEADERS[index] .. "'")
      if not H.check(leaveScreen(index),
                     "pass " .. pass .. ": left index " .. index) then
        H.finish(H.E_NAV)
        return
      end
      H.checkEq(H.u8("app_state"), 0,
                "pass " .. pass .. ": back at the menu after index " .. index)
      H.checkEq(bankShadow(), defaultBanks,
                "pass " .. pass .. ": index " .. index ..
                " restored default banking")
      H.checkEq(H.u8("mmc3_mirror"), defaultMirror,
                "pass " .. pass .. ": index " .. index ..
                " restored the mirroring register")
      H.checkEq(H.u8("mmc3_ram_prot"), defaultProt,
                "pass " .. pass .. ": index " .. index ..
                " restored PRG RAM write protection")
      H.check(H.screenHas("HARDWARE DIAGNOSTICS"),
              "pass " .. pass .. ": the menu is legible after index " .. index)
    end
  end

  -- 3. Controller port 1 button coverage, and the port-2 limitation.
  --
  -- Mesen 2.1.1 IGNORES the port argument of emu.setInput: measured with
  -- tools/container/harness/probe_pad2.lua, every port value 0..3 drives
  -- player 1 and emu.getInput(1) stays idle. Player 2 therefore cannot be
  -- driven from Lua in this build, and pad 2 is NOT emulation-verified under
  -- Mesen. It IS verified under the project's own emulator (see
  -- test_the_controller_screen_reports_pad_two in tests/test_emulated.py) and
  -- it is on the physical validation checklist.
  --
  -- The limitation is asserted rather than assumed, so that a future Mesen
  -- which fixes it makes this test fail and the coverage gap gets closed.
  H.log("-- controller port 1, and the port-2 limitation --")
  H.check(H.openMenuItem(MENU_CONTROLLER), "entered the controller screen")
  H.wait(20)
  for _, button in ipairs({ "a", "b", "start", "select",
                            "up", "down", "left", "right" }) do
    H.hold(button, 8)
    local sawPad1 = false
    for _ = 1, 30 do
      if H.u8("pad1") ~= 0 then sawPad1 = true; break end
      H.wait(1)
    end
    H.release(6)
    H.check(sawPad1, "port 1: the ROM observed " .. button .. " on pad 1")
  end

  H.hold("a", 10, 1)          -- asks the harness for player 2
  H.wait(12)
  local pad2Seen = H.u8("pad2")
  local mesenP1 = emu.getInput(1)
  H.release(6, 1)
  H.checkEq(pad2Seen, 0,
            "KNOWN LIMITATION: Mesen 2.1.1 cannot drive player 2 from Lua, " ..
            "so pad 2 stays idle; if this check ever fails, the emulator has " ..
            "gained the capability and the pad-2 coverage gap can be closed")
  H.checkEq(mesenP1 and mesenP1.a, false,
            "Mesen's own player-2 state also stays idle, confirming the " ..
            "limitation is in emu.setInput and not in the ROM")
  H.meta("pad2_drivable_under_mesen", false)
  H.screenshot("integration-pad1-buttons")
  H.check(leaveScreen(MENU_CONTROLLER), "left the controller screen")

  -- 4. Rapid input: presses delivered faster than a screen redraw settles.
  --
  -- A press arriving while a screen is in forced blank is LOST, by design --
  -- the ROM does not sample the controller for a frame or two around a
  -- redraw, which CLAUDE.md states explicitly. So the requirement here is not
  -- that every press is honoured; it is that the ROM never ends up in an
  -- inconsistent state, and that it recovers on the next unhurried press.
  H.log("-- rapid input --")
  for round = 1, 8 do
    H.hold("a", 4)
    H.release(2)
    H.wait(10)
    H.hold("b", 4)
    H.release(2)
    H.wait(10)
    local state = H.u8("app_state")
    H.check(state >= 0 and state < MENU_COUNT + 1,
            "rapid round " .. round .. ": app_state " .. state ..
            " is a defined state")
    H.check(H.u8("menu_index") < MENU_COUNT,
            "rapid round " .. round .. ": menu_index " .. H.u8("menu_index") ..
            " is in range")
  end
  -- Recovery must allow for the controller screen, which rapid A/B cycling can
  -- easily land in and which needs a one-second B hold rather than a press.
  H.check(H.recoverToMenu(),
          "the ROM recovers to the menu after rapid input")
  H.check(H.screenHas("HARDWARE DIAGNOSTICS"),
          "the menu is legible after rapid input")
  H.checkEq(bankShadow(), defaultBanks,
            "rapid input left default banking in place")
  H.checkEq(H.u16("missed_count"), 0,
            "rapid input caused no missed frame")

  -- 5. Sub-page navigation inside a screen that has sub-pages, then out.
  H.log("-- sub-page navigation --")
  H.check(H.openMenuItem(MENU_TIMING), "entered the frame timing screen")
  H.wait(20)
  for _ = 1, 4 do H.press("up") end
  for _ = 1, 4 do H.press("down") end
  for _ = 1, 3 do H.press("right") end
  for _ = 1, 3 do H.press("left") end
  H.press("start")
  H.wait(60)
  H.checkEq(H.u16("missed_count"), 0,
            "the frame timing screen missed no frame after its controls were " ..
            "exercised and the counters reset")
  H.check(leaveScreen(MENU_TIMING), "left the frame timing screen")

  -- 6. A console reset mid-session. A player can do this at any moment; the
  --    ROM must come back up and the menu must be redrawn.
  H.log("-- console reset --")
  local framesBefore = H.u16("frame_count")
  emu.reset()
  H.wait(240)
  H.checkEq(H.u8("app_state"), 0, "the ROM booted back into the menu")
  H.check(H.screenHas("NES JRPG ENGINE"), "the menu is redrawn after a reset")
  H.checkEq(bankShadow(), defaultBanks, "reset restored default banking")
  H.check(H.u16("frame_count") < framesBefore or framesBefore == 0,
          "the frame counter restarted after the reset (" .. framesBefore ..
          " -> " .. H.u16("frame_count") .. ")")
  H.screenshot("integration-after-reset")

  -- 7. One more full pass after the reset, to show the ROM is not in a
  --    degraded state.
  H.log("-- post-reset pass --")
  for index = 0, MENU_COUNT - 1 do
    H.check(H.openMenuItem(index), "post-reset: entered index " .. index)
    H.wait(18)
    H.check(H.screenHas(SCREEN_HEADERS[index]),
            "post-reset: index " .. index .. " drew its header")
    H.check(leaveScreen(index), "post-reset: left index " .. index)
  end

  H.meta("integration_frames", H.frame())
  H.log("INFO integration session length: " .. H.frame() .. " frames")
  H.finish()
end

H.mode("authentic")
H.run(main, 60000)
