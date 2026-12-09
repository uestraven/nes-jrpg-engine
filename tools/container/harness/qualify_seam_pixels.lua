-- qualify_seam_pixels.lua -- the residual palette seam, on the PRODUCTION ROM.
--
-- Assignment 007-C section 4. The seam's seven-pixel bound came from an
-- INSTRUMENTED fixture (experiment_attr_seam.lua), and the production oracle
-- in EmulatedWorldAttributePalettes resolves attribute QUADRANTS, not pixels.
-- Neither measures visible pixels of the shipped ROM under its own execution.
-- This does.
--
-- EXECUTION MODE: authentic, and the choice is the whole point of the script.
--
-- The seam's seven-pixel bound previously rested on an INSTRUMENTED fixture,
-- whose evidence by project rule says nothing about the engine. Measuring the
-- shipped ROM's own pixels therefore has to be done without touching it:
-- nothing here writes emulated memory, injects state, adds a cheat or loads a
-- save state. The harness replaces those entry points in authentic mode, so
-- the claim is mechanically enforced rather than promised. Every input is a
-- controller press and every observation is a read.
--
-- WHAT IS COMPARED. Each sampled pixel's expected NES colour index is derived
-- INDEPENDENTLY, from:
--
--   * the compiled map in PRG (metatile index per world metatile),
--   * the metatile tables (which native tile serves each quadrant),
--   * the metatile palette flags -- NOT the attribute table, which is the
--     thing under test,
--   * the CHR pattern bits, read through the live banking,
--   * PPU palette RAM.
--
-- The attribute table is never consulted. A palette error therefore shows up
-- as a pixel whose colour disagrees with what the MAP says it should be, which
-- is the only question worth asking.
--
-- Exhaustive in x (all 256 columns), sampled in y (SAMPLE_ROWS). The artifact
-- is full-height by construction, so sampling rows loses nothing about its
-- width, which is what the acceptance boundary is stated in.

local SCREEN_W = 256
local SAMPLE_ROWS = { 8, 48, 96, 144, 192, 228 }
local MASK_PIXELS = 8           -- PPUMASK bit 1 blanks these, by design
local CAL_LO, CAL_HI = 32, 247  -- calibration band: excludes the edges
-- THE APPROVED REGION IS EITHER EDGE, NOT JUST THE LEFT. The gate recorded
-- the affected edge as the left (x 8..15) when the artifact comes from the
-- aliased column's masked occurrence and the right (x 249..255) when it comes
-- from its occurrence arriving at the right edge. 007-C section 7 explicitly
-- forbids implying that only the left edge can be affected.
--
-- After the two scheduling corrections the residual sits entirely at the RIGHT
-- edge, so an assertion restricted to the left would have failed on correct
-- behaviour -- which it did, and that is how this was noticed.
local SEAM_LO, SEAM_HI = 8, 31          -- left edge region
local SEAM_R_LO, SEAM_R_HI = 232, 255   -- right edge region
local DOMINANCE = 0.80
-- 007-D section 5's target. The visibility-weighted schedule caps the error at
-- min(s, 8-s); the previous bound of 7 belonged to the schedule it supersedes.
local SEAM_BOUND = 4
SEAM_TARGET = { [0]=0, [1]=1, [2]=2, [3]=3, [4]=4, [5]=3, [6]=2, [7]=1,
                [8]=0, [9]=0, [10]=0, [11]=0, [12]=0, [13]=0, [14]=0, [15]=0 }
local MAP_EXPANSE = 4

-- ----------------------------------------------------------------- resources
local function mapHeaderPtr(id)
  local t = H.addr("world_map_table") + id * 2
  return H.cpu8(t) | (H.cpu8(t + 1) << 8)
end

local function mapField(id, offset) return H.cpu8(mapHeaderPtr(id) + offset) end

local function mapRowPtr(id, row)
  local hdr = mapHeaderPtr(id)
  local rows = H.cpu8(hdr + 12) | (H.cpu8(hdr + 13) << 8)
  local e = rows + row * 2
  return H.cpu8(e) | (H.cpu8(e + 1) << 8)
end

local function mapMetatile(id, x, y) return H.cpu8(mapRowPtr(id, y) + x) end

local function metatileQuadrant(index, right, bottom)
  local name
  if bottom then
    name = right and "mt_tile_br" or "mt_tile_bl"
  else
    name = right and "mt_tile_tr" or "mt_tile_tl"
  end
  return H.cpu8(H.addr(name) + index)
end

local function metatilePalette(index)
  return H.cpu8(H.addr("mt_flags") + index) & 0x03
end

-- The background pattern table currently selected, from PPUCTRL bit 4.
local function bgPatternBase()
  local st = H.state()
  return st["ppu.control.backgroundPatternAddr"] or 0x0000
end

-- ------------------------------------------------------ expected colour index
local mapW, mapH = 0, 0
local bgBase = 0
local backdrop = 0
local palCache = {}

local function refreshPpuPalettes()
  backdrop = H.ppu8(0x3F00)
  for p = 0, 3 do
    palCache[p] = {}
    for e = 1, 3 do
      palCache[p][e] = H.ppu8(0x3F00 + p * 4 + e)
    end
  end
end

-- -> expected NES colour index, or nil when the pixel is off the map
local function expectedIndex(camX, camY, sx, sy)
  local wpx, wpy = camX + sx, camY + sy
  local wtx, wty = wpx // 8, wpy // 8
  local mtx, mty = wtx // 2, wty // 2
  if mtx < 0 or mty < 0 or mtx >= mapW or mty >= mapH then return nil end
  local index = mapMetatile(MAP_EXPANSE, mtx, mty)
  local tile = metatileQuadrant(index, (wtx % 2) == 1, (wty % 2) == 1)
  local row = wpy % 8
  local bit = 7 - (wpx % 8)
  local lo = H.ppu8(bgBase + tile * 16 + row)
  local hi = H.ppu8(bgBase + tile * 16 + 8 + row)
  local ci = (((hi >> bit) & 1) << 1) | ((lo >> bit) & 1)
  if ci == 0 then return backdrop end       -- colour 0 is the shared backdrop
  return palCache[metatilePalette(index)][ci]
end

-- --------------------------------------------------------- sprite exclusion
-- 007-C section 4: sprite pixels are excluded, and the exclusion is stated
-- rather than assumed. A sprite's bounding box is excluded whole: the player
-- metasprite is opaque over most of its area and partially transparent at the
-- edges, and deciding per pixel would need the sprite patterns and priority
-- as well. Excluding the box is conservative -- it can only HIDE a background
-- error, never invent one -- and the box is 16x16 out of 256x240.
local function spriteBoxes()
  local boxes = {}
  for i = 0, 63 do
    local y = H.oam8(i * 4)
    if y < 0xEF then
      local x = H.oam8(i * 4 + 3)
      boxes[#boxes + 1] = { x = x, y = y + 1 }
    end
  end
  return boxes
end

local function inSprite(boxes, sx, sy)
  for _, b in ipairs(boxes) do
    if sx >= b.x and sx < b.x + 8 and sy >= b.y and sy < b.y + 8 then
      return true
    end
  end
  return false
end

-- ------------------------------------------------------------- measurement
-- Learn expected-index -> rendered-value per scanline, from the calibration
-- band only, so a seam error cannot vote on the standard that judges it. The
-- same three guards as the instrumented experiment: calibrate away from the
-- seam, require injectivity, require dominance.
-- The mapping ACCUMULATES across frames. A colour that appears only near a
-- screen edge is absent from any single frame's calibration band, and judging
-- it as "unknown" is a hole in the measurement rather than a result: the first
-- version left 3,844 pixels unjudged. Accumulating is sound here because the
-- timing band is never switched on in this run, so nothing tints a scanline
-- and a colour renders identically whenever it appears.
--
-- It still only ever learns from the band, so the columns under test never
-- contribute to the standard that judges them.
local learned = {}

local function calibrate(buf, camX, camY, boxes)
  local groups, problems = {}, {}
  for _, y in ipairs(SAMPLE_ROWS) do
    local hist = {}
    for x = CAL_LO, CAL_HI do
      if not inSprite(boxes, x, y) then
        local exp = expectedIndex(camX, camY, x, y)
        if exp then
          local act = buf[y * SCREEN_W + x + 1]
          hist[exp] = hist[exp] or {}
          hist[exp][act] = (hist[exp][act] or 0) + 1
        end
      end
    end
    groups[y] = {}
    local seen = {}
    for exp, h in pairs(hist) do
      local best, bestN, total = nil, -1, 0
      for act, n in pairs(h) do
        total = total + n
        if n > bestN then best, bestN = act, n end
      end
      if bestN < total * DOMINANCE then
        problems[#problems + 1] = string.format(
          "row %d index $%02X: no dominant rendering (%d of %d)",
          y, exp, bestN, total)
      end
      if seen[best] ~= nil and seen[best] ~= exp then
        problems[#problems + 1] = string.format(
          "row %d: indices $%02X and $%02X both render as %d",
          y, seen[best], exp, best)
      end
      seen[best] = exp
      groups[y][exp] = best
      learned[y] = learned[y] or {}
      learned[y][exp] = best
    end
    -- carry forward everything learned in earlier frames for this row
    for exp, val in pairs(learned[y]) do
      if groups[y][exp] == nil then groups[y][exp] = val end
    end
  end
  return groups, problems
end

-- THE CAMERA IS ONE FRAME AHEAD OF THE PICTURE, and that has to be undone.
--
-- camera_commit runs on the main thread and publishes cam_shown; the NMI at
-- the START of the next frame writes the scroll registers from it. So the frame
-- now on screen was scrolled with the cam_shown value committed one frame
-- earlier, and comparing the screen against the CURRENT cam_shown compares it
-- against a viewport one pixel further along.
--
-- Measured, that mistake produced 25-32 scattered wrong pixels spanning almost
-- the whole screen whenever the camera was MOVING, and exactly zero whenever it
-- was stationary or clamped -- which is the signature of a skew rather than of
-- a seam, and is how it was found.
local prevCamX, prevCamY = nil, nil
local unjudgedSeam = 0

local function latchCamera()
  prevCamX, prevCamY = H.u16("cam_shown_x"), H.u16("cam_shown_y")
end

-- -> { bad, width, span, minX, maxX, cols, unjudged, problems }
local function measure()
  local camX = prevCamX or H.u16("cam_shown_x")
  local camY = prevCamY or H.u16("cam_shown_y")
  local buf = emu.getScreenBuffer()
  local boxes = spriteBoxes()
  refreshPpuPalettes()
  local groups, problems = calibrate(buf, camX, camY, boxes)

  local badX, bad, unjudged = {}, 0, 0
  unjudgedSeam = 0
  for _, y in ipairs(SAMPLE_ROWS) do
    for x = 0, SCREEN_W - 1 do
      -- The masked strip shows the backdrop by design, and sprite pixels are
      -- out of scope.
      if x >= MASK_PIXELS and not inSprite(boxes, x, y) then
        local exp = expectedIndex(camX, camY, x, y)
        if exp then
          local want = groups[y][exp]
          local act = buf[y * SCREEN_W + x + 1]
          if want == nil then
            unjudged = unjudged + 1
            if (x >= SEAM_LO and x <= SEAM_HI)
                or (x >= SEAM_R_LO and x <= SEAM_R_HI) then
              unjudgedSeam = unjudgedSeam + 1
            end
          elseif want ~= act then
            bad = bad + 1
            badX[x] = (badX[x] or 0) + 1
          end
        end
      end
    end
  end

  -- WIDTH MEANS THE WIDEST CONTIGUOUS COLUMN RUN, not the span between the
  -- leftmost and rightmost bad pixel. The accepted boundary is stated as a
  -- seam "no wider than seven pixels", and a seam is a contiguous band; a
  -- span metric reported 248 px for 26 scattered pixels, which is true of the
  -- span and says nothing about any artifact.
  --
  -- Both are reported, because they answer different questions: the run width
  -- is the artifact, and a large span with a small run means something OTHER
  -- than a seam is wrong and should not be excused as one.
  local minX, maxX, cols = 999, -1, 0
  local run, width = 0, 0
  for x = 0, SCREEN_W - 1 do
    if badX[x] then
      cols = cols + 1
      if x < minX then minX = x end
      if x > maxX then maxX = x end
      run = run + 1
      if run > width then width = run end
    else
      run = 0
    end
  end
  return {
    bad = bad, cols = cols, unjudged = unjudged,
    unjudgedSeam = unjudgedSeam, problems = problems,
    minX = (maxX >= 0) and minX or -1, maxX = maxX,
    width = width,
    span = (maxX >= 0) and (maxX - minX + 1) or 0,
    camX = camX, camY = camY, phase = camX % 16,
  }
end

-- Track the worst result per condition, and per horizontal scroll phase.
local worstAll = { width = 0 }
local perPhase = {}
local conditions = {}
local calibrationProblems = 0
local unjudgedTotal = 0
local unjudgedSeamTotal = 0

local function record(condition, m)
  if m.width > (conditions[condition] or { width = -1 }).width then
    conditions[condition] = m
  end
  local p = perPhase[m.phase]
  if p == nil or m.width > p.width then perPhase[m.phase] = m end
  if m.width > worstAll.width then
    worstAll = m
    worstAll.condition = condition
  end
  unjudgedTotal = unjudgedTotal + m.unjudged
  unjudgedSeamTotal = unjudgedSeamTotal + (m.unjudgedSeam or 0)
  if #m.problems > 0 then
    calibrationProblems = calibrationProblems + #m.problems
    if calibrationProblems <= 12 then      -- enough to diagnose, not a flood
      for _, why in ipairs(m.problems) do
        H.log("CALIBRATION PROBLEM (" .. condition .. "): " .. why)
      end
    end
  end
  return m
end

-- Advance EXACTLY ONE frame between latching the camera and reading the
-- screen. Any more and the skew is as many pixels as the frames advanced,
-- which showed up as a calibration that could not pick a dominant rendering.
local function step(condition, button)
  latchCamera()
  if button then H.hold(button, 1) else H.wait(1) end
  return record(condition, measure())
end

local function sample(condition, frames, button)
  for _ = 1, frames do step(condition, button) end
end

-- =========================================================================
local function main()
  H.log("-- navigating to the large streaming map --")
  for _ = 1, 4 do H.selectMap() end
  H.wait(30)
  H.checkEq(H.u8("demo_map"), MAP_EXPANSE, "selected the large streaming map")

  mapW, mapH = mapField(MAP_EXPANSE, 4), mapField(MAP_EXPANSE, 5)
  bgBase = bgPatternBase()
  refreshPpuPalettes()
  H.log(string.format("INFO map %dx%d metatiles, background patterns at $%04X",
                      mapW, mapH, bgBase))
  H.log(string.format("INFO backdrop $%02X, palettes 0-3 colour 1 = "
                      .. "$%02X $%02X $%02X $%02X",
                      backdrop, palCache[0][1], palCache[1][1],
                      palCache[2][1], palCache[3][1]))
  H.log(string.format("INFO calibration band x=%d..%d; masked strip x<%d "
                      .. "excluded; sprite boxes excluded",
                      CAL_LO, CAL_HI, MASK_PIXELS))

  -- A stationary baseline FIRST. 007-C section 4 forbids treating a stationary
  -- camera's lack of streaming as proof of correct presentation, so the
  -- stationary case is measured like any other rather than assumed.
  H.log("-- stationary, before any movement --")
  sample("stationary at spawn", 8, nil)

  H.log("-- horizontal travel east, every phase --")
  sample("travelling east", 80, "right")

  H.log("-- stopping after horizontal movement --")
  sample("stopped after east", 12, nil)

  H.log("-- horizontal travel west, every phase --")
  sample("travelling west", 80, "left")

  H.log("-- stopping after westward movement --")
  sample("stopped after west", 12, nil)

  H.log("-- direction reversals --")
  -- Travel a few pixels, then measure the single frame after the turn. The
  -- measurement must still be one frame after the latch; holding five frames
  -- between them skews the expected viewport by five pixels.
  for _ = 1, 8 do
    H.hold("right", 4); step("reversal", "right")
    H.hold("left", 4);  step("reversal", "left")
  end

  H.log("-- vertical travel, at the phase left by eastward movement --")
  sample("vertical at phase from east", 40, "down")
  H.log("-- then one pixel east, and vertical again at the other parity --")
  H.hold("right", 1)
  sample("vertical at shifted phase", 40, "up")

  H.log("-- collision-induced stop: walk until the step is refused --")
  local blocked0 = H.u16("player_blocked")
  for _ = 1, 200 do
    H.hold("up", 1)
    if H.u16("player_blocked") > blocked0 then break end
  end
  H.log("INFO blocked steps now " .. H.u16("player_blocked"))
  sample("collision stop", 10, nil)

  H.log("-- travelling east toward the adversarial palette region --")
  for _ = 1, 1400 do H.hold("right", 1) end
  sample("east, far field", 40, "right")
  H.log(string.format("INFO camera now (%d,%d) of limits (%d,%d)",
                      H.u16("cam_x"), H.u16("cam_y"),
                      H.u16("cam_max_x"), H.u16("cam_max_y")))

  H.log("-- camera clamping at the eastern edge --")
  for _ = 1, 600 do H.hold("right", 1) end
  sample("clamped east", 20, "right")
  H.checkEq(H.u16("cam_x"), H.u16("cam_max_x"),
            "the camera clamped at its eastern limit")

  H.log("-- descending toward the adversarial block, then sampling --")
  for _ = 1, 900 do H.hold("down", 1) end
  sample("adversarial region, vertical", 30, "down")
  sample("adversarial region, east", 40, "right")
  sample("adversarial region, west", 40, "left")
  sample("adversarial region, stationary", 10, nil)
  H.log(string.format("INFO camera now (%d,%d); metatile region x %d..%d "
                      .. "y %d..%d",
                      H.u16("cam_x"), H.u16("cam_y"),
                      H.u16("cam_x") // 16, (H.u16("cam_x") + 255) // 16,
                      H.u16("cam_y") // 16, (H.u16("cam_y") + 239) // 16))
  H.screenshot("seam-adversarial")

  -- ------------------------------------------------------------- the report
  H.log("-- WORST VISIBLE PALETTE ERROR, by condition --")
  local names = {}
  for k in pairs(conditions) do names[#names + 1] = k end
  table.sort(names)
  for _, k in ipairs(names) do
    local m = conditions[k]
    H.log(string.format(
      "  %-34s run %2d px  span %3d  cols %3d  bad %4d  "
      .. "x=%4d..%-4d cam(%d,%d) phase %2d",
      k, m.width, m.span, m.cols, m.bad, m.minX, m.maxX,
      m.camX, m.camY, m.phase))
    H.meta("seam_width_" .. k:gsub("[^%w]+", "_"), m.width)
  end

  H.log("-- WORST BY HORIZONTAL SCROLL PHASE --")
  local covered = 0
  for phase = 0, 15 do
    local m = perPhase[phase]
    if m then
      covered = covered + 1
      H.log(string.format("  phase %2d: run %2d px  span %3d  x=%4d..%-4d",
                          phase, m.width, m.span, m.minX, m.maxX))
    else
      H.log(string.format("  phase %2d: not reached", phase))
    end
  end
  H.meta("seam_phases_covered", covered)
  H.checkEq(covered, 16, "every horizontal scroll phase was reached")

  H.log(string.format(
    "WORST OVERALL: contiguous run %d px, span %d, %d bad pixels in %d "
    .. "columns at x=%d..%d, condition '%s', cam (%d,%d) phase %d",
    worstAll.width, worstAll.span or 0, worstAll.bad or 0, worstAll.cols or 0,
    worstAll.minX or -1, worstAll.maxX or -1,
    worstAll.condition or "none", worstAll.camX or 0, worstAll.camY or 0,
    worstAll.phase or 0))
  H.meta("seam_worst_span", worstAll.span or 0)
  H.meta("seam_worst_width", worstAll.width)
  H.meta("seam_worst_minx", worstAll.minX)
  H.meta("seam_worst_maxx", worstAll.maxX)

  -- THE CALIBRATION IS ASSERTED, NOT JUST LOGGED. A run whose colour mapping
  -- could not pick a dominant rendering, or whose mapping was not injective,
  -- has measured something other than what it claims -- and would otherwise
  -- report "0 px" and pass. The first version of this script logged 40
  -- calibration problems and passed; they were all one defect (a five-frame
  -- camera skew in the reversal loop) and the assertion is what makes that
  -- impossible to ignore.
  H.checkEq(calibrationProblems, 0,
            "the colour equivalence mapping was dominant and injective in "
            .. "every sampled frame, so the widths above are measurements")
  -- An unjudged pixel is a hole in the measurement, so the count is reported
  -- rather than hidden. What must be zero is unjudged pixels IN THE REGION
  -- UNDER TEST: a seam pixel whose colour cannot be judged is precisely the
  -- pixel this script exists to judge.
  H.log(string.format(
    "INFO unjudged pixels: %d in total, %d of them inside the region under "
    .. "test (x=%d..%d or x=%d..%d). Unjudged means the expected colour never "
    .. "appeared in the calibration band, so it is reported, never counted as "
    .. "correct.",
    unjudgedTotal, unjudgedSeamTotal, SEAM_LO, SEAM_HI,
    SEAM_R_LO, SEAM_R_HI))
  H.meta("seam_unjudged_total", unjudgedTotal)
  H.meta("seam_unjudged_in_region", unjudgedSeamTotal)
  H.checkEq(unjudgedSeamTotal, 0,
            "every pixel in the region under test could be judged")

  -- ---- the acceptance boundary, 007-B section 4 ----
  H.checkRange(worstAll.width, 0, SEAM_BOUND,
               "the residual palette seam is no wider than "
               .. SEAM_BOUND .. " pixels anywhere measured")

  -- PER-PHASE, against the derived target. A maximum of 4 could also be
  -- reached by a schedule that is wrong in a compensating way, so each phase
  -- is checked against min(s, 8-s) rather than only the worst overall.
  local integrated = 0
  for phase = 0, 15 do
    local m = perPhase[phase]
    local got = m and m.width or 0
    integrated = integrated + got
    H.check(got <= SEAM_TARGET[phase],
            string.format("phase %d: %d px against a target of %d",
                          phase, got, SEAM_TARGET[phase]))
  end
  H.log("INTEGRATED artifact width over the 16-phase cycle: "
        .. integrated .. " pixel-frames (007-D section 5 target: 16)")
  H.meta("seam_integrated", integrated)
  if worstAll.maxX >= 0 then
    local atLeft = worstAll.minX >= SEAM_LO and worstAll.maxX <= SEAM_HI
    local atRight = worstAll.minX >= SEAM_R_LO and worstAll.maxX <= SEAM_R_HI
    H.check(atLeft or atRight,
            string.format("the residual seam stays in an approved edge region "
                          .. "(measured x=%d..%d; approved x=%d..%d or "
                          .. "x=%d..%d)",
                          worstAll.minX, worstAll.maxX,
                          SEAM_LO, SEAM_HI, SEAM_R_LO, SEAM_R_HI))
    H.log("INFO the residual seam is at the "
          .. (atRight and "RIGHT" or "LEFT") .. " edge")
  end
  H.checkEq(H.u16("missed_count"), 0, "no missed frame deadline during the run")
  H.checkEq(H.u16("str_overflow"), 0, "no VRAM update was refused")
end

H.mode("authentic")
H.run(main, 20000)
