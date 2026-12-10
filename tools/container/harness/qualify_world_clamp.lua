-- The eastern camera clamp, from ACTUAL RENDERED PIXELS.
--
-- Assignment 014-A §6: "Add authentic Mesen rendered-output verification using
-- actual left-edge water pixels. Control animation-phase differences when
-- comparing screenshots."
--
-- THE PHASE PROBLEM, AND HOW THIS AVOIDS IT. Candidate B changes the water
-- pattern every sixteen frames, so two screenshots of the same correct scene
-- are usually different images. Comparing frames would therefore need the
-- phase pinned. This compares THREE VERTICAL STRIPS OF ONE FRAME instead:
--
--   x  8..15  the strip the defect corrupted -- world tile 33, metatile
--             column 16, the river. Palette 1.
--   x 16..31  metatile column 17, the shoreline. ALSO palette 1.
--   x 32..47  metatile column 18, grass. Palette 0.
--
-- The animation permutes WHICH PIXELS carry the highlight colour; it never
-- introduces a colour that is not in the palette. So the SET of colours in a
-- strip is phase-independent, and the test is:
--
--   colours(8..15) must be a subset of colours(16..31)      -- it is water
--   colours(8..15) must contain nothing unique to the grass strip
--
-- Under the defect the left strip rendered the water PATTERN through the GRASS
-- palette -- green with orange flecks -- so it carried colours that appear
-- only in the grass strip, and the first check failed too.
--
-- Nothing here reads an attribute byte, a mapper shadow or any streamer
-- state: the emulated tests do that. This is the pixels the player sees.
--
-- EXECUTION MODE: AUTHENTIC. The subject is unmodified gameplay at a camera
-- boundary; nothing is injected, written or cheated.

local function visible()
  for _ = 1, 240 do
    if H.u8("demo_redraw") == 0 then return true end
    H.wait(1)
  end
  return false
end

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

--- The set of distinct colours in a vertical strip of the rendered frame.
local function stripColours(x0, x1, y0, y1)
  local buf = emu.getScreenBuffer()
  local set = {}
  for y = y0, y1 do
    for x = x0, x1 do
      set[buf[y * 256 + x + 1] & 0xFFFFFF] = true
    end
  end
  return set
end

local function count(set)
  local n = 0
  for _ in pairs(set) do n = n + 1 end
  return n
end

local function main()
  H.meta("subject", "eastern camera clamp: rendered left-edge pixels")
  visible()

  -- Into the overworld down column 8, which needs no generated route.
  for _ = 1, 12 do
    if H.u8("demo_map") ~= 0 then break end
    step("down")
  end
  visible()
  H.wait(8)
  H.checkEq(H.u8("demo_map"), 1, "clamp: reached the overworld")

  local maxx = H.u16("cam_max_x")
  H.check(maxx > 0, "clamp: the overworld camera can scroll")

  -- THE STRIP TEST, as a function of the row band, because the band depends
  -- on where the vertical camera is and this runs at two different places.
  --
  -- `grassOnly` is the discriminating half: if the grass strip shared every
  -- colour with the water strip the test could not tell them apart, so that
  -- is asserted rather than assumed.
  local function strips(label, y0, y1)
    local left  = stripColours(8, 15, y0, y1)
    local water = stripColours(16, 31, y0, y1)
    local grass = stripColours(32, 47, y0, y1)
    H.check(count(left) >= 2,
            "clamp: " .. label .. " the left strip has " .. count(left)
            .. " colour(s); it should carry water and its highlights")

    local strays, firstStray = 0, nil
    for c in pairs(left) do
      if not water[c] then
        strays = strays + 1
        firstStray = firstStray or c
      end
    end
    H.checkEq(strays, 0,
              "clamp: " .. label .. " " .. strays .. " colour(s) in the "
              .. "left-edge strip do not appear in the shoreline strip beside "
              .. "it (first $" .. string.format("%06X", firstStray or 0)
              .. "). Both are the river and both are palette 1, so a stray "
              .. "colour means the left strip is drawn through another palette")

    local grassOnly = {}
    for c in pairs(grass) do
      if not water[c] then grassOnly[c] = true end
    end
    H.check(count(grassOnly) >= 1,
            "clamp: " .. label .. " the grass strip shares every colour with "
            .. "the water strip, so this check could not discriminate -- the "
            .. "camera is probably not where this test thinks it is")
    local greens = 0
    for c in pairs(left) do
      if grassOnly[c] then greens = greens + 1 end
    end
    H.checkEq(greens, 0,
              "clamp: " .. label .. " the left-edge strip carries " .. greens
              .. " colour(s) belonging only to the GRASS palette -- the "
              .. "defect this correction exists for")
    return grassOnly
  end

  -- ---- 1. east to the clamp, along the path row ----
  for _ = 1, 600 do H.hold("right", 1) end
  H.release(2)
  H.wait(10)
  H.checkEq(H.u16("cam_shown_x"), maxx,
            "clamp: the route must reach the eastern camera maximum")
  H.log("clamp: at the clamp, cam_shown = (" .. H.u16("cam_shown_x") .. ","
        .. H.u16("cam_shown_y") .. "), player (" .. H.u8("player_mt_x")
        .. "," .. H.u8("player_mt_y") .. ")")
  -- cam_y is 128 here: screen y 0..95 is metatile rows 8..13, river at
  -- columns 16-17 and grass at 18, clear of the path row at 14-15.
  local grassOnly = strips("at the clamp,", 0, 95)
  H.screenshot("clamp-corrected")

  -- ---- 2. standing still ----
  H.wait(90)
  local still = stripColours(8, 15, 0, 95)
  local s2 = 0
  for c in pairs(still) do if grassOnly[c] then s2 = s2 + 1 end end
  H.checkEq(s2, 0, "clamp: grass colours appeared after 90 stationary frames")

  -- ---- 3. WESTWARD RECOVERY, ON THE PATH ROW -----------------------------
  -- Done here, BEFORE any vertical travel, and that is deliberate. The path
  -- row is open all the way across the map; two earlier versions of this
  -- script walked north first and then west, from (31,0) where column 30 is
  -- the tree line and from (28,18) where column 27 is a tree -- both times the
  -- camera never unclamped and the script reported a failure that was its own
  -- navigation. The same trap CLAUDE.md records: do not assume the opposite
  -- direction is walkable.
  for _ = 1, 400 do H.hold("left", 1) end
  H.release(2)
  H.wait(8)
  H.check(H.u16("cam_shown_x") < maxx,
          "clamp: the camera left the clamp westward (cam_shown_x = "
          .. H.u16("cam_shown_x") .. " of " .. maxx .. ", player "
          .. H.u8("player_mt_x") .. "," .. H.u8("player_mt_y") .. ")")

  -- ---- 4. eastward re-entry ----
  for _ = 1, 600 do H.hold("right", 1) end
  H.release(2)
  H.wait(10)
  H.checkEq(H.u16("cam_shown_x"), maxx, "clamp: re-reached the clamp")
  strips("after re-entry,", 0, 95)

  -- ---- 5. VERTICAL TRAVEL WHILE HORIZONTALLY CLAMPED ---------------------
  for _ = 1, 500 do H.hold("up", 1) end
  H.release(2)
  H.wait(10)
  H.checkEq(H.u16("cam_shown_x"), maxx,
            "clamp: vertical travel must not unclamp the horizontal camera")
  H.checkEq(H.u16("cam_shown_y"), 0, "clamp: reached the northern limit")
  -- At cam_y 0 the band moves: screen y 32..199 is metatile rows 2..12, clear
  -- of the tree line at rows 0-1 and the path at 14-15.
  strips("at the north-east corner,", 32, 199)
  H.screenshot("clamp-corrected-ne")

  H.checkEq(H.u16("missed_count"), 0, "clamp: no frame deadline was missed")
end

H.mode("authentic")
H.run(main)
