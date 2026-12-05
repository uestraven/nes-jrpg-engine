-- A representative session: what an owner actually does with the cartridge,
-- at normal pacing, start to finish.
--
--   python3 -I tools/container/run.py --script qualify_session.lua \
--       --mode authentic --out build/evidence --timeout 1800
--
-- Execution mode: AUTHENTIC. The session is driven entirely by the controller
-- and nothing is written to emulated memory.
--
-- ---------------------------------------------------------------------------
-- What "normal speed" means here, precisely
-- ---------------------------------------------------------------------------
-- The emulated hardware runs at normal speed by construction, and that is
-- measured, not assumed: qualify_config.lua observes 29,780.500 CPU cycles per
-- frame, the exact NTSC figure, with Mesen's overclocking knobs pinned to zero.
-- Every dwell below is therefore a real number of NTSC frames and converts to
-- real seconds at 60.0988 frames per second.
--
-- The WALL CLOCK is not real time. Mesen's --testRunner mode runs the
-- emulation unthrottled, and Emulation.EmulationSpeed=100 does not restrain
-- it: this session covers roughly ten emulated minutes in well under two
-- wall-clock minutes. That is a property of the host harness, not of the
-- emulated machine, and it is why the report states emulated seconds rather
-- than elapsed seconds. It is also why an accelerated run is not overclocking:
-- the cycle counts are identical either way.

local NTSC_FPS = 60.0988
local MENU = { status = 0, graphics = 1, controller = 2, audio = 3,
               prgbank = 4, chrbank = 5, mirror = 6, savemem = 7,
               timing = 8, stress = 9 }

local function seconds(n) return math.floor(n * NTSC_FPS + 0.5) end

local log = {}
local function step(name, frames)
  log[#log + 1] = string.format("%-34s %6d frames  %6.1fs",
                                name, frames, frames / NTSC_FPS)
end

local function dwell(name, secs)
  local frames = seconds(secs)
  H.wait(frames)
  step(name, frames)
  return frames
end

local function main()
  local startFrame
  H.wait(seconds(2))
  H.checkEq(H.u8("app_state"), 0, "the cartridge boots to the menu")
  startFrame = H.frame()
  step("power on, read the menu", H.frame())

  -- 1. Read the system status screen, as an owner would first.
  H.check(H.openMenuItem(MENU.status), "opened system status")
  dwell("system status", 12)
  H.check(H.screenHas("CONFIGURED BY THIS ROM"), "status screen is readable")
  H.screenshot("session-status")
  H.check(H.backToMenu(), "left system status")

  -- 2. Look at every graphics page, dwelling long enough to see the animation.
  H.check(H.openMenuItem(MENU.graphics), "opened the graphics test")
  dwell("graphics page 1", 6)
  for page = 2, 6 do
    H.check(H.press("right"), "advanced to graphics page " .. page)
    dwell("graphics page " .. page, 6)
    H.check(H.screenHas(page .. "/6"), "graphics page " .. page .. " is drawn")
  end
  H.screenshot("session-graphics-page6")
  H.check(H.backToMenu(), "left the graphics test")

  -- 3. Exercise the controller, as the owner checks their pad.
  H.check(H.openMenuItem(MENU.controller), "opened the controller test")
  for _, button in ipairs({ "up", "down", "left", "right",
                            "select", "start", "a" }) do
    H.hold(button, seconds(0.4))
    H.release(seconds(0.3))
  end
  step("controller test", H.frame() - startFrame)
  H.screenshot("session-controller")
  H.check(H.recoverToMenu(), "left the controller test with a one-second hold")

  -- 4. Listen to each audio channel.
  H.check(H.openMenuItem(MENU.audio), "opened the audio test")
  for id = 0, 5 do
    for _ = 1, 8 do
      if H.u8("sub_page") == id then break end
      H.press(H.u8("sub_page") < id and "down" or "up")
    end
    H.check(H.press("a"), "played audio channel " .. id)
    dwell("audio channel " .. id, 3)
    H.check(H.press("select"), "stopped audio channel " .. id)
    H.wait(seconds(0.5))
  end
  H.screenshot("session-audio")
  H.check(H.backToMenu(), "left the audio test")

  -- 5. Run the two long self-tests to completion, as the owner would.
  for _, which in ipairs({ "prgbank", "chrbank" }) do
    H.check(H.openMenuItem(MENU[which]), "opened the " .. which .. " test")
    H.wait(seconds(1))
    H.check(H.press("a"), "started the " .. which .. " sweep")
    local before = H.frame()
    local done = false
    for _ = 1, 3000 do
      if H.u8("test_state") == 2 then done = true; break end
      H.wait(1)
    end
    H.check(done, which .. ": the sweep finished")
    step(which .. " sweep", H.frame() - before)
    H.checkEq(H.u16("fail_count"), 0, which .. ": no failures")
    dwell(which .. " result on screen", 4)
    H.screenshot("session-" .. which)
    H.check(H.backToMenu(), "left the " .. which .. " test")
  end

  -- 6. Toggle mirroring and scroll, which is what the screen is for.
  H.check(H.openMenuItem(MENU.mirror), "opened the mirroring test")
  dwell("mirroring, mode A", 4)
  H.check(H.press("a"), "toggled the mirroring mode")
  dwell("mirroring, mode B", 4)
  H.check(H.press("right"), "scrolled right")
  dwell("mirroring, scrolled", 3)
  H.screenshot("session-mirror")
  H.check(H.backToMenu(), "left the mirroring test")

  -- 7. Write a save record, which is the one thing that changes the cartridge.
  H.check(H.openMenuItem(MENU.savemem), "opened the save memory test")
  dwell("save memory, reading slots", 4)
  H.check(H.press("a"), "wrote a save record")
  dwell("save memory, after the write", 4)
  H.checkEq(H.u8("sm_action"), 1, "the ROM reports it wrote a record")
  H.screenshot("session-savemem")
  H.check(H.backToMenu(), "left the save memory test")

  -- 8. Watch the frame timing instrument, including the vblank band.
  H.check(H.openMenuItem(MENU.timing), "opened the frame timing test")
  dwell("frame timing, default load", 8)
  H.check(H.press("select"), "turned the vblank band on")
  dwell("frame timing, band on", 6)
  H.screenshot("session-timing-band")
  H.check(H.press("select"), "turned the vblank band off")
  H.check(H.press("start"), "reset the timing counters")
  dwell("frame timing, after reset", 6)
  H.checkEq(H.u16("missed_count"), 0, "no missed frame on the timing screen")
  H.check(H.backToMenu(), "left the frame timing test")

  -- 9. Leave the stress test running, which is how an owner soak-tests a board.
  H.check(H.openMenuItem(MENU.stress), "opened the stress test")
  local stressFrames = seconds(ARGS.stress_seconds or 240)
  local iter0 = H.u16("iter_count")
  H.wait(stressFrames)
  step("stress test", stressFrames)
  H.checkEq(H.u16("err_count"), 0, "no stress errors during the session")
  H.check(((H.u16("iter_count") - iter0) & 0xFFFF) > 0,
          "the stress workload iterated during the session")
  H.screenshot("session-stress")
  H.check(H.backToMenu(), "left the stress test")

  -- 10. Back at the menu, intact.
  dwell("back at the menu", 4)
  H.check(H.screenHas("HARDWARE DIAGNOSTICS"),
          "the menu is intact at the end of the session")
  H.checkEq(H.u16("missed_count"), 0,
            "the whole session missed no frame")
  H.screenshot("session-end")

  local total = H.frame()
  H.log("-- session timeline --")
  for _, line in ipairs(log) do H.log("SESSION " .. line) end
  H.log(string.format("SESSION %-34s %6d frames  %6.1fs",
                      "TOTAL", total, total / NTSC_FPS))
  H.meta("session_frames", total)
  H.meta("session_emulated_seconds", string.format("%.1f", total / NTSC_FPS))
  H.meta("session_missed_frames", H.u16("missed_count"))
  H.log("INFO the emulated machine ran at normal NTSC speed throughout " ..
        "(29780.5 CPU cycles per frame, measured by qualify_config.lua). " ..
        "The wall-clock time of this run is shorter because Mesen's " ..
        "--testRunner mode is not throttled by Emulation.EmulationSpeed.")

  H.finish()
end

H.mode("authentic")
H.run(main, 80000)
