-- SPATIAL frame-consistency verification for animated water.
--
-- Assignment 014-B §6. This closes the gap M1-E's report recorded openly: the
-- mistimed-write negative control was caught by cycle measurement and by NONE
-- of three rendered-output checks. §6 is right about why -- "a temporal count
-- of water-pattern changes is insufficient to prove spatial frame
-- consistency". A frame that is internally torn is STABLE from one frame to
-- the next, so every temporal test sees a correct cadence.
--
-- THE METHOD IS SPATIAL AND IT IS §6's:
--
--   1. capture fully SETTLED reference images of the water region, one per
--      animation bank, sampled mid-period where no write is near;
--   2. the region has INDEPENDENTLY ESTABLISHED coordinates -- derived below
--      from cam_shown and the authored map, not from what the screen happens
--      to show;
--   3. sprites, camera movement and every other moving thing are excluded by
--      construction: the camera is at both clamps so it cannot move, and the
--      region is chosen away from the player's metasprite;
--   4. every frame of a full animation cycle is compared, WHOLE, against each
--      settled reference;
--   5. a frame that matches NO settled reference while the region is still
--      water is a frame containing a mixture of two animation states -- a
--      TORN frame.
--
-- WHY A TORN FRAME MATCHES NOTHING. With the write in vertical blank, every
-- scanline of a frame is fetched from one bank, so the region equals exactly
-- one reference. With the write part way down the picture, the rows above the
-- write come from the old bank and the rows below from the new one, so the
-- region equals neither.
--
-- THE REGION SPANS THE MISTIMED WRITE. `tools/break_water_timing.py` puts the
-- bank-data write at frame cycle 3,732 to 19,261 -- measured by
-- `tools/measure_water.py` -- which is scanline 33 to 169 at 113.67 cycles
-- per scanline. The region below covers scanlines 40 to 199, so it contains
-- the write position on all but the earliest frames.
--
-- EXECUTION MODE: AUTHENTIC. Buttons and pixels only; nothing injected.

local X0, X1 = 8, 31      -- the two leftmost VISIBLE metatile columns
local Y0, Y1 = 40, 199    -- scanlines spanning the mistimed write position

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

--- The region's pixels, as a flat array. One frame's worth.
local function region()
  local buf = emu.getScreenBuffer()
  local out, n = {}, 0
  for y = Y0, Y1 do
    local row = y * 256
    for x = X0, X1 do
      n = n + 1
      out[n] = buf[row + x + 1] & 0xFFFFFF
    end
  end
  out.n = n
  return out
end

local function same(a, b)
  if a.n ~= b.n then return false end
  for i = 1, a.n do
    if a[i] ~= b[i] then return false end
  end
  return true
end

--- Which rows of `img` disagree with `ref`. Used to describe a tear.
local function rowsDiffering(img, ref)
  local w = X1 - X0 + 1
  local first, last, count = nil, nil, 0
  for r = 0, (Y1 - Y0) do
    local bad = false
    for c = 1, w do
      local i = r * w + c
      if img[i] ~= ref[i] then bad = true; break end
    end
    if bad then
      count = count + 1
      first = first or (Y0 + r)
      last = Y0 + r
    end
  end
  return count, first, last
end

local function main()
  H.meta("subject", "animated water: spatial frame consistency (tearing)")

  local frames = WATER_PLAN.frames
  local period = WATER_PLAN.period
  if frames == 0 then
    H.log("tear: static build -- no animation, so no tearing to look for")
    H.check(not H.has("water_tick"), "tear: static build has no animation")
    return
  end

  visible()
  for _ = 1, 12 do
    if H.u8("demo_map") ~= 0 then break end
    step("down")
  end
  visible()
  H.wait(8)
  H.checkEq(H.u8("demo_map"), 1, "tear: reached the overworld")

  -- BOTH CLAMPS, so the camera cannot move and nothing but the water and the
  -- player's own sprite changes.
  local maxx = H.u16("cam_max_x")
  for _ = 1, 600 do H.hold("right", 1) end
  H.release(2)
  for _ = 1, 500 do H.hold("up", 1) end
  H.release(2)
  H.wait(30)
  H.checkEq(H.u16("cam_shown_x"), maxx, "tear: horizontal camera clamped")
  H.checkEq(H.u16("cam_shown_y"), 0, "tear: vertical camera clamped")

  -- INDEPENDENTLY ESTABLISHED COORDINATES. At cam_shown (maxx, 0) screen x 8
  -- is world tile cam_x/8 + 1 and screen y 40 is world tile row 5, so the
  -- region covers world metatile columns 16-17 and rows 2-12 -- the river,
  -- clear of the tree line at rows 0-1 and the path at rows 14-15. This is
  -- asserted against the ROM's own camera rather than assumed.
  local wtx = (H.u16("cam_shown_x") + X0) // 8
  H.checkEq(wtx // 2, 16,
            "tear: the region's left column should be world metatile column "
            .. "16, the river")
  H.checkEq((H.u16("cam_shown_y") + Y0) // 8 // 2, 2,
            "tear: the region should start at world metatile row 2")

  -- SPRITES EXCLUDED BY CONSTRUCTION: the player is in the top-right corner,
  -- and this asserts it rather than trusting the route.
  local py, px = H.oam8(0), H.oam8(3)
  H.check(px > X1 or py > Y1,
          "tear: the player sprite is at (" .. px .. "," .. py .. "), inside "
          .. "the water region -- the region or the route must move")

  -- ---- 1. settled references, one per bank ----
  -- Sampled at mid-period, as far from a bank write as the cadence allows.
  local refs = {}
  for _ = 1, frames do
    while (H.u16("frame_count") % period) ~= (period // 2) do H.wait(1) end
    local img = region()
    local seen = false
    for _, r in ipairs(refs) do
      if same(img, r) then seen = true; break end
    end
    if not seen then refs[#refs + 1] = img end
    H.wait(period)
  end
  H.checkEq(#refs, WATER_PLAN.distinct_patterns,
            "tear: captured " .. #refs .. " distinct settled pattern(s); the "
            .. "authored artwork has " .. WATER_PLAN.distinct_patterns)

  -- ---- 2. every frame of a full cycle must match EXACTLY ONE reference ----
  local torn, firstTorn = 0, nil
  local matched = 0
  for i = 1, period * frames do
    H.wait(1)
    local img = region()
    local hits = 0
    for _, r in ipairs(refs) do
      if same(img, r) then hits = hits + 1 end
    end
    if hits == 1 then
      matched = matched + 1
    else
      torn = torn + 1
      if firstTorn == nil then
        -- Describe it: against each reference, how many rows disagree.
        local best, bestN = nil, nil
        for k, r in ipairs(refs) do
          local n, f, l = rowsDiffering(img, r)
          if bestN == nil or n < bestN then best, bestN = {k, n, f, l}, n end
        end
        firstTorn = "frame " .. i .. " (frame_count "
                    .. H.u16("frame_count") .. ") matched " .. hits
                    .. " reference(s); closest is reference " .. best[1]
                    .. " with " .. best[2] .. " differing row(s), rows "
                    .. tostring(best[3]) .. ".." .. tostring(best[4])
        H.log("tear: " .. firstTorn)
      end
    end
  end

  H.log("tear: " .. matched .. " of " .. (period * frames) .. " frames matched "
        .. "exactly one settled pattern")
  H.checkEq(torn, 0,
            "tear: " .. torn .. " frame(s) of a full animation cycle did NOT "
            .. "match exactly one settled pattern. Such a frame contains a "
            .. "MIXTURE of two animation states -- the bank-data write landed "
            .. "part way down the picture instead of in vertical blank. "
            .. (firstTorn or ""))

  H.screenshot("tear-settled")
  H.checkEq(H.u16("missed_count"), 0, "tear: no frame deadline was missed")
end

H.mode("authentic")
H.run(main)
