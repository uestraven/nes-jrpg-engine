-- Authentic capture of the eastern camera-clamp palette defect.
--
-- Assignment 014-A §3 and §8: screenshots immediately before, during and
-- after the camera reaches its eastern clamp, from ACTUAL VIDEO.
--
-- This is an EXPERIMENT, not a qualification: it asserts nothing and exists to
-- produce evidence a human looks at. The defect is a palette error on the
-- leftmost VISIBLE background column -- screen x 8..15 -- so it is 8 pixels
-- wide and easy to miss in a thumbnail. `tools/magnify_png.py` exists for
-- exactly that.
--
-- EXECUTION MODE: AUTHENTIC. The whole point is what unmodified gameplay puts
-- on screen; nothing is injected, no state is written, no cheat is added.

local function visible()
  for _ = 1, 240 do
    if H.u8("demo_redraw") == 0 then return true end
    H.wait(1)
  end
  return false
end

local function main()
  H.meta("subject", "eastern camera clamp: attribute palette on the left edge")
  visible()

  -- INTO THE OVERWORLD THROUGH THE VILLAGE'S SOUTHERN EXIT.
  --
  -- Walked rather than route-generated: the spawn is (8,7) and the exit
  -- trigger is (8,13), straight down the same column, so this needs no
  -- generated route table and cannot be invalidated by one going stale.
  -- Each step is TAPPED and confirmed -- a held direction starts the next
  -- step on the frame the current one completes.
  -- ONE FRAME OF INPUT IS NOT ALWAYS OBSERVED. `input_poll` runs in the NMI,
  -- so a single-frame hold can fall between polls -- `qualify_world_npcs.lua`
  -- holds for several frames for the same reason, and a first version of this
  -- script held for one and never left the village.
  local function step(dir)
    local m = H.u8("demo_map")
    for _ = 1, 3 do
      H.hold(dir, 1)
      if H.u8("demo_map") ~= m then return true end
    end
    H.release(1)
    for _ = 1, 24 do
      H.wait(1)
      if H.u8("demo_map") ~= m then return true end
      if H.u8("player_step") == 0 then break end
    end
    H.wait(2)
    return false
  end

  for _ = 1, 12 do
    if H.u8("demo_map") ~= 0 then break end
    step("down")
  end
  visible()
  H.wait(8)
  H.checkEq(H.u8("demo_map"), 1, "clamp: reached the overworld")
  H.log("clamp: on map " .. H.u8("demo_map") .. " at ("
        .. H.u8("player_mt_x") .. "," .. H.u8("player_mt_y") .. ")")

  -- Walk east with the direction HELD and capture around the clamp.
  local maxx = H.u16("cam_max_x")
  H.log("clamp: cam_max_x = " .. maxx)
  local shots = 0
  local wasClamped = false
  for i = 1, 600 do
    H.hold("right", 1)
    local cx = H.u16("cam_shown_x")
    if not wasClamped and cx >= maxx - 24 and cx < maxx then
      H.screenshot("clamp-before-" .. cx)
      shots = shots + 1
    end
    if not wasClamped and cx >= maxx then
      H.screenshot("clamp-at-" .. cx)
      wasClamped = true
      shots = shots + 1
    end
  end
  H.release(2)
  H.wait(30)
  H.screenshot("clamp-stationary")
  H.log("clamp: stationary at cam_shown_x = " .. H.u16("cam_shown_x")
        .. ", player (" .. H.u8("player_mt_x") .. ","
        .. H.u8("player_mt_y") .. ")")

  -- Reverse far enough to unclamp, then come back.
  for _ = 1, 300 do H.hold("left", 1) end
  H.release(2)
  H.wait(8)
  H.screenshot("clamp-after-reversal")
  H.log("clamp: after reversal cam_shown_x = " .. H.u16("cam_shown_x"))

  for _ = 1, 400 do H.hold("right", 1) end
  H.release(2)
  H.wait(8)
  H.screenshot("clamp-returned")
  H.log("clamp: returned cam_shown_x = " .. H.u16("cam_shown_x"))

  H.check(wasClamped, "clamp: the camera reached its eastern limit")
  H.log("clamp: " .. shots .. " screenshot(s) around the clamp")
end

H.mode("authentic")
H.run(main)
