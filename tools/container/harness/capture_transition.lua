-- A per-frame capture of one transition, for the owner's artistic review.
--
-- EXECUTION MODE: AUTHENTIC. A capture of a presentation must be a capture of
-- what the hardware presents, so nothing is written to emulated memory, no
-- state is injected and no cheat is used: the transition happens because the
-- player walks onto a trigger. An instrumented capture would be evidence
-- about a modified machine, which is exactly what the mode rules exist to
-- keep apart.
--
-- Mesen's Lua API has NO VIDEO RECORDING FUNCTION -- the API probe's full
-- listing of `emu` confirms it -- so a frame-by-frame PNG sequence is the
-- animated evidence available, and tools/make_transition_capture.py
-- assembles it at the NTSC frame rate.
--
-- ARGS.style selects the candidate; ARGS.frames how many to capture.

local STEP_FRAMES = 16
local HOLD = STEP_FRAMES - 4

local function selectStyle(want)  -- cycles A -> B -> B2 -> A
  for _ = 1, 6 do        -- more than the cycle length
    if H.u8("trans_style") == want then return true end
    H.hold("start", 4)
    H.holdMany({ "start", "b" }, 4)
    H.hold("start", 4)
    H.release(4)
  end
  return H.u8("trans_style") == want
end

local function step(dir)
  local m = H.u8("demo_map")
  for _ = 1, HOLD do
    H.hold(dir, 1)
    if H.u8("demo_map") ~= m then return true end
  end
  H.release(1)
  for _ = 1, STEP_FRAMES + 8 do
    H.wait(1)
    if H.u8("demo_map") ~= m then return true end
    if H.u8("player_step") == 0 then break end
  end
  H.wait(3)
  return false
end

local function main()
  H.wait(40)
  local style = tonumber(ARGS.style or "0")
  local want = tonumber(ARGS.frames or "48")
  H.check(selectStyle(style), "capture: selected style " .. style)
  H.checkEq(H.u8("demo_map"), 0, "capture: starting in the village")

  -- Walk to one step short of the village's exit at (8,13).
  for _ = 1, 5 do
    if step("down") then
      H.check(false, "capture: transitioned early")
      return
    end
  end
  H.checkEq(H.u8("player_mt_y"), 12, "capture: one step from the trigger")

  -- THE LAST STEP, ONE SCREENSHOT PER FRAME. The button is released the
  -- moment the map changes, so the capture shows the transition and not the
  -- player walking on afterwards.
  local m0 = H.u8("demo_map")
  local crossed = false
  for f = 1, want do
    if not crossed then H.hold("down", 1) else H.wait(1) end
    if H.u8("demo_map") ~= m0 and not crossed then
      crossed = true
      H.release(0)
    end
    H.screenshot(string.format("cap-style%d-f%03d", style, f))
  end
  H.check(crossed, "capture: the transition happened")
  H.log("CAPTURE style " .. style .. ": " .. want .. " frames")
end

H.mode("authentic")
H.run(main)
