-- Animated water, on an independent emulator, from PPU PATTERN MEMORY and
-- ACTUAL VIDEO.
--
-- Assignment 014 §9. "Do not rely solely on mapper shadow values" -- so
-- nothing here reads mmc3_banks. Two independent kinds of evidence instead:
--
--   * emu.read(addr, PPU) over $0000-$1FFF, which is the CHR the PPU actually
--     sees THROUGH the current banking. That is the mapped pattern table, not
--     a RAM shadow of a write-only register.
--   * emu.getScreenBuffer(), which is what the PPU actually put on screen.
--     The Python emulator cannot produce it at all: it models PPU memory and
--     not video, which is why this half has to live here.
--
-- WHAT §9 ASKS, AND WHERE EACH ANSWER COMES FROM:
--
--   water changes between intended frames      pattern memory + video
--   unrelated background tiles unchanged       pattern memory, all 2 KiB
--   sprite graphics unchanged                  pattern memory, $1000-$17FF
--   no partial-frame animation or tearing      video, step frame vs settled
--   no new camera-streaming artifacts          video, moving camera
--   correct scene-load animation reset         pattern memory after a load
--
-- EXECUTION MODE: AUTHENTIC, and it must be. The subject is what unmodified
-- gameplay puts on screen. Nothing here writes emulated memory, injects
-- state, adds a cheat or loads a save state.

local BG_WINDOW = 0x0800     -- PPU $0000-$07FF: MMC3 R0's 2 KiB window
local SPR_WINDOW = 0x0800    -- PPU $1000-$17FF: R2/R3, the player's tiles
local TILE_BYTES = 16

local function readRange(base, len)
  local out = {}
  for i = 0, len - 1 do out[i] = emu.read(base + i, emu.memType.nesPpuMemory) end
  return out
end

local function digest(t, lo, hi)
  -- A cheap order-sensitive digest; only equality matters here.
  local h = 2166136261
  for i = lo, hi do
    h = (h ~ t[i]) & 0xFFFFFFFF
    h = (h * 16777619) & 0xFFFFFFFF
  end
  return h
end

local function frameDigest()
  local buf = emu.getScreenBuffer()
  local h = 2166136261
  for i = 1, #buf, 4 do
    h = (h ~ (buf[i] & 0xFFFFFF)) & 0xFFFFFFFF
    h = (h * 16777619) & 0xFFFFFFFF
  end
  return h
end

local function screenIsFlat()
  local buf = emu.getScreenBuffer()
  local first = buf[1]
  for i = 1, #buf, 16 do
    if buf[i] ~= first then return false end
  end
  return true
end

local function main()
  H.meta("subject", "M1-E animated water, pattern memory and rendered video")

  -- THE DISCRIMINATOR IS THE AUTHORED PLAN, NOT A SYMBOL LOOKUP.
  --
  -- A first version asked `H.has("water_tick")`. That is false on an ANIMATED
  -- build too, if the routine is not in the Lua symbol prelude -- which it
  -- was not -- so the script took the static path, asserted the symbol's own
  -- absence, and PASSED with one check while verifying nothing. WATER_PLAN is
  -- generated from the authored tileset by tools/gen_water_plan.py, so it
  -- cannot be fooled that way, and a host test keeps it current.
  local frames = WATER_PLAN.frames
  local period = WATER_PLAN.period
  if frames == 0 then
    H.log("water: the authored tileset declares no animation -- this is the "
          .. "STATIC comparison baseline, so there is nothing to qualify.")
    H.check(not H.has("water_tick"),
            "water: a static build must carry no animation runtime at all")
    return
  end
  -- An animated build MUST export the routines, or a later harness that
  -- reaches for them gets a silent false instead of a failure.
  H.check(H.has("water_tick"),
          "water: water_tick must be in the Lua symbol prelude")
  H.check(H.has("water_init"),
          "water: water_init must be in the Lua symbol prelude")
  local animated = WATER_PLAN.animated_tiles   -- tile indices
  H.log("water: WATER_FRAMES = " .. frames .. ", WATER_PERIOD = " .. period)

  -- Settle, then let the scene be visible.
  for _ = 1, 240 do
    if H.u8("demo_redraw") == 0 and not screenIsFlat() then break end
    H.wait(1)
  end
  H.check(not screenIsFlat(), "water: the scene is on screen")

  -- Byte ranges that belong to the animated tiles, and everything else.
  local animBytes = {}
  for _, idx in ipairs(animated) do
    for j = idx * TILE_BYTES, (idx + 1) * TILE_BYTES - 1 do
      animBytes[j] = true
    end
  end

  ----------------------------------------------------------------- 1. memory
  -- Sample the mapped pattern table once per animation step, for a whole
  -- cycle plus one, so the wrap back to frame 0 is observed too.
  local seenWater, order = {}, {}
  local bgDigests, sprDigests = {}, {}
  local steps = frames + 1
  for s = 1, steps do
    local bg = readRange(0x0000, BG_WINDOW)
    local spr = readRange(0x1000, SPR_WINDOW)

    -- The animated tiles, as a digest of just their bytes.
    local h = 2166136261
    for j = 0, BG_WINDOW - 1 do
      if animBytes[j] then
        h = (h ~ bg[j]) & 0xFFFFFFFF
        h = (h * 16777619) & 0xFFFFFFFF
      end
    end
    if seenWater[h] == nil then
      seenWater[h] = true
      order[#order + 1] = h
    end

    -- EVERYTHING ELSE in R0's window, as one digest. This is §9's
    -- "unrelated background tiles remain unchanged", read from the MAPPED
    -- pattern table rather than inferred from the bank value.
    local g = 2166136261
    for j = 0, BG_WINDOW - 1 do
      if not animBytes[j] then
        g = (g ~ bg[j]) & 0xFFFFFFFF
        g = (g * 16777619) & 0xFFFFFFFF
      end
    end
    bgDigests[s] = g
    sprDigests[s] = digest(spr, 0, SPR_WINDOW - 1)

    H.wait(period)
  end

  -- DISTINCT PATTERNS, NOT THE FRAME COUNT. The four-frame sequence uses
  -- offsets 0, 1, 2, 1 -- a sway rather than a drift -- so frames 1 and 3 are
  -- the SAME artwork in two different banks. Expecting one pattern per frame
  -- failed on a correct ROM; the compiler counts the distinct patterns and
  -- the generated plan carries the number.
  H.checkEq(#order, WATER_PLAN.distinct_patterns,
            "water: the animated tiles took " .. #order .. " distinct "
            .. "pattern(s) over " .. steps .. " steps; the authored artwork "
            .. "has " .. WATER_PLAN.distinct_patterns)
  H.check(#order >= 2,
          "water: the animation must have at least two distinct patterns or "
          .. "nothing moves")

  for s = 2, steps do
    H.checkEq(bgDigests[s], bgDigests[1],
              "water: every background byte OUTSIDE the animated tiles must "
              .. "be identical across animation banks (step " .. s .. ")")
    H.checkEq(sprDigests[s], sprDigests[1],
              "water: the sprite pattern table must not change during "
              .. "background animation (step " .. s .. ")")
  end

  ----------------------------------------------------------------- 2. video
  -- SELF-CALIBRATING, because the screen is never quiet. A first version
  -- digested the WHOLE framebuffer while standing still and required every
  -- change to land on a cadence frame -- but stationary `anim` NPCs cycle
  -- their walking frames every few frames, so 22 of the changes were other
  -- things moving and the test failed on a correct ROM.
  --
  -- So the water pixels are DISCOVERED rather than assumed: they are the
  -- pixels that change across TWO successive step boundaries. A sprite that
  -- happens to move once is excluded by the intersection; water changes at
  -- every step by construction.
  local function snapshot()
    local buf = emu.getScreenBuffer()
    local out = {}
    for i = 1, #buf, 4 do out[i] = buf[i] & 0xFFFFFF end
    return out
  end

  local function changedBetweenSteps()
    -- Align to the frame before a step, then capture across it.
    while (H.u16("frame_count") % period) ~= (period - 1) do H.wait(1) end
    local a1 = snapshot()
    H.wait(1)
    local b1 = snapshot()
    local set = {}
    for i, v in pairs(a1) do
      if b1[i] ~= v then set[i] = true end
    end
    return set
  end

  local first = changedBetweenSteps()
  local second = changedBetweenSteps()
  local water = {}
  local waterN = 0
  for i in pairs(first) do
    if second[i] then water[i] = true; waterN = waterN + 1 end
  end
  H.log("water: " .. waterN .. " sampled pixel(s) changed at BOTH step "
        .. "boundaries -- taken as the water surface")
  H.check(waterN > 0,
          "water: no sampled pixel changed at two successive step boundaries, "
          .. "so the animation is not visible on screen at all")

  -- NO PARTIAL-FRAME ANIMATION. Within a period the water pixels must be
  -- COMPLETELY STILL: the bank write happens in vertical blank, so a frame is
  -- drawn entirely from one bank or entirely from the next. A water pixel
  -- that changed between step frames would mean the pattern changed part way
  -- down the screen.
  while (H.u16("frame_count") % period) ~= 0 do H.wait(1) end
  local settled = snapshot()
  local moved = 0
  for _ = 1, period - 1 do
    H.wait(1)
    local now = snapshot()
    for i in pairs(water) do
      if now[i] ~= settled[i] then moved = moved + 1; break end
    end
  end
  H.checkEq(moved, 0,
            "water: the water surface changed on " .. moved .. " frame(s) "
            .. "BETWEEN step frames, which means a partial-frame pattern "
            .. "change -- the bank write did not land in vertical blank")

  -- SURFACE-CHANGE COUNT -- A TRUE PROPERTY, BUT **NOT** A TEAR TEST.
  --
  -- READ THIS BEFORE TRUSTING THIS SCRIPT FOR §9's "no partial-frame
  -- animation or tearing". THREE VERSIONS OF A TEAR TEST WERE WRITTEN AND
  -- ALL THREE PASSED ON `tools/break_water_timing.py`, which moves the bank
  -- write to before `wait_frame` where it lands in the VISIBLE region --
  -- measured at frame cycle 10,409 to 25,938, so between scanline 33 and
  -- 169, and at a different scanline every frame. The three were: whether
  -- the water changed between step frames; whether a step frame disagreed
  -- with its successor; and this count. The control's rendered output is
  -- indistinguishable from a correct build's by every one of them.
  --
  -- SO THE MISTIMED WRITE IS CAUGHT BY MEASUREMENT, NOT BY VIDEO.
  -- `tools/measure_water.py` reports 0 of 25 writes inside vertical blank on
  -- that build and 25 of 25 on a correct one, which is decisive -- but it is
  -- cycle evidence, and §9 asks for rendered evidence. That gap is recorded
  -- in M1E_REPORT.md rather than papered over, and this comment exists so
  -- nobody reads a pass here as a tear-free guarantee.
  --
  -- What the count below DOES establish: over one full animation cycle the
  -- water surface changes exactly once per bank change, because every
  -- adjacent pair of banks carries a different pattern. That rules out a
  -- missed step, a duplicated step, and a bank that never changes.
  --
  -- A TEAR IS SPATIAL, NOT TEMPORAL. `tools/break_water_timing.py` moves the
  -- bank write to before `wait_frame`, where it lands in the VISIBLE region --
  -- measured at frame cycle 10,409 to 25,938, so somewhere between scanline
  -- 33 and 169, and at a DIFFERENT scanline every frame. Two earlier versions
  -- of this check passed on that build: one asked whether the water changed
  -- between step frames (it does not -- each frame is internally torn but
  -- stable), and one compared the step frame with its successor using a
  -- `frame_count` alignment that the moved call site shifts by a frame.
  --
  -- COUNT THE CHANGES INSTEAD, and do not align to anything. Over one full
  -- animation cycle the water surface must change EXACTLY ONCE PER BANK
  -- CHANGE: every adjacent pair of banks in the sequence carries a different
  -- pattern, so that is `frames` changes in `period * frames` frames. A frame
  -- that is torn disagrees with BOTH its neighbours, so it contributes two
  -- changes instead of one and the count goes up. Nothing else on screen can
  -- contribute, because `water` was discovered as the pixels that change at
  -- two successive step boundaries.
  local prev = snapshot()
  local surfaceChanges = 0
  for _ = 1, period * frames do
    H.wait(1)
    local now = snapshot()
    for i in pairs(water) do
      if now[i] ~= prev[i] then
        surfaceChanges = surfaceChanges + 1
        break
      end
    end
    prev = now
  end
  H.checkEq(surfaceChanges, frames,
            "water: the water surface changed " .. surfaceChanges .. " time(s) "
            .. "over one " .. (period * frames) .. "-frame cycle; a correct "
            .. "build changes exactly once per bank change (" .. frames
            .. "). A different count means a step was missed, duplicated, "
            .. "or never happened. It does NOT prove the absence of a tear -- "
            .. "see the comment above")

  ----------------------------------------------------------- 3. moving camera
  -- §9 asks for a moving-camera workload. The pattern table must still cycle
  -- and the renderer must not produce a flat frame.
  local flat = 0
  local movingWater = {}
  for lap = 1, 2 do
    for _ = 1, period * frames do
      H.hold("right", 1)
      if H.u8("demo_redraw") == 0 and screenIsFlat() then flat = flat + 1 end
      local h = 2166136261
      for _, idx in ipairs(animated) do
        for j = 0, TILE_BYTES - 1 do
          h = (h ~ emu.read(idx * TILE_BYTES + j, emu.memType.nesPpuMemory))
              & 0xFFFFFFFF
          h = (h * 16777619) & 0xFFFFFFFF
        end
      end
      movingWater[h] = true
    end
  end
  H.release(2)
  H.checkEq(flat, 0,
            "water: " .. flat .. " flat frame(s) while the camera was moving")
  local nm = 0
  for _ in pairs(movingWater) do nm = nm + 1 end
  H.checkEq(nm, WATER_PLAN.distinct_patterns,
            "water: the animation took " .. nm .. " distinct pattern(s) with "
            .. "the camera moving, expected "
            .. WATER_PLAN.distinct_patterns)

  ------------------------------------------------------- 4. scene-load reset
  -- §8: no invalid animation bank may survive a scene change. Read the MAPPED
  -- water pattern after a load and require it to be one the animation
  -- actually uses -- not merely non-zero, and not the mapper shadow.
  for pass = 1, 3 do
    H.selectMap()
    for _ = 1, 240 do
      if H.u8("demo_redraw") == 0 and not screenIsFlat() then break end
      H.wait(1)
    end
    local h = 2166136261
    for _, idx in ipairs(animated) do
      for j = 0, TILE_BYTES - 1 do
        h = (h ~ emu.read(idx * TILE_BYTES + j, emu.memType.nesPpuMemory))
            & 0xFFFFFFFF
        h = (h * 16777619) & 0xFFFFFFFF
      end
    end
    H.check(seenWater[h] == true,
            "water: after scene load " .. pass .. " the mapped water pattern "
            .. "is not one of the " .. frames .. " animation frames, so an "
            .. "invalid bank survived the load")
  end

  H.checkEq(H.u16("missed_count"), 0,
            "water: no frame deadline was missed")
end

H.mode("authentic")
H.run(main)
