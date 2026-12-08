-- BOUNDED ENGINEERING EXPERIMENT -- not a qualification item.
--
--   python3 -I tools/container/run.py --script experiment_attr_seam.lua \
--       --mode instrumented --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 600
--
-- Execution mode: INSTRUMENTED, necessarily. This script writes CHR ROM, PPU
-- memory, palette RAM and PPU registers directly to build a fixture the M1-B
-- ROM cannot produce, and performs the streaming writes a renderer WOULD
-- perform. No production renderer exists yet and none is being built here.
--
-- ** NOTHING THIS SCRIPT PRODUCES IS EVIDENCE ABOUT THE ENGINE. **
-- Evidence lands in the instrumented directory and may not be cited as
-- describing unmodified gameplay.
--
-- ---------------------------------------------------------------------------
-- THE QUESTION (Assignment 007-A §3)
--
-- The approved architecture hides the horizontal tile seam in the 8 pixels
-- PPUMASK can blank. The previous experiment established that for TILES.
--
-- It does not follow for ATTRIBUTES, and the architect is right to say so:
--
--   a native background tile      is  8 x 8 pixels
--   a native palette region       is 16 x 16 pixels  -- one attribute quadrant
--   the PPUMASK clipping window   is  8      pixels
--
-- So the attribute quadrant that owns the masked column ALSO owns its
-- neighbour, and that neighbour is outside the mask. Writing the quadrant to
-- suit the masked column necessarily repaints a visible one.
--
-- WHAT THIS MEASURES. For every horizontal scroll phase modulo 16, both
-- coarse-X parities, both directions, reversals, several vertical positions
-- and both physical nametables: which screen pixels differ from an
-- INDEPENDENTLY COMPUTED expectation, how wide the affected region is, which
-- edge it is on, and whether PPUMASK conceals it.
--
-- THE EXPECTATION IS NOT ANOTHER PPU RENDERING (§5). It is computed from the
-- fixture's own world model, the CHR pattern bits and the palette RAM. The PPU
-- is used only as memory for those reads, never as a renderer, and the
-- comparison is by colour-equivalence so no emulator palette table is needed.

local SCREEN_W, SCREEN_H = 256, 240
local NT_A, NT_B = 0x2000, 0x2800
local ATTR_A, ATTR_B = 0x23C0, 0x2BC0
local WORLD_TILES_W = 64            -- 512 world pixels: wraps the 32-column
                                    -- nametable twice
local WORLD_TILES_H = 30

-- Synthetic tiles installed into CHR. Flat colours make a palette error a
-- colour change with an IDENTICAL pattern, which is the only way to tell a
-- palette fault from a tile fault by looking.
local T_BLANK, T_SOLID1, T_SOLID2, T_SOLID3, T_CHECK = 0, 1, 2, 3, 4

-- Four background palettes whose colour-1 entries are all different and none
-- of which is the backdrop, so every (tile, palette) pair is distinguishable
-- and nothing can be mistaken for the masked strip (§5).
local PALETTES = {
  { 0x0F, 0x16, 0x2A, 0x30 },   -- 0  red / green / white
  { 0x0F, 0x11, 0x21, 0x31 },   -- 1  blues
  { 0x0F, 0x17, 0x27, 0x37 },   -- 2  browns
  { 0x0F, 0x14, 0x24, 0x34 },   -- 3  purples
}
local BACKDROP = 0x0F

-- Rows sampled for pixel comparison. Full-frame comparison of every pixel at
-- every scroll phase is far too slow in Lua; five rows spanning the screen
-- catch a full-height vertical artifact, which is the only shape the seam can
-- take.
local SAMPLE_ROWS = { 4, 60, 116, 172, 236 }

-- ---------------------------------------------------------------- the world
-- Deliberately adversarial (§4).
--   tile pattern changes every 4 tile columns -> a TILE error shows as a
--     pattern discontinuity, independently of colour
--   palette changes every metatile with period 7 metatiles -> 14 tile
--     columns, which does not divide the 32-column nametable, so the two
--     horizontal screen edges demand DIFFERENT palettes
local function worldTile(wx, wy)
  if wy == 0 or wy == WORLD_TILES_H - 1 then return T_SOLID3 end
  if (wx % 8) < 4 then return T_CHECK end
  return T_SOLID1
end

local function worldPalette(wx)
  return ((wx // 2) % 7) % 4
end

-- ------------------------------------------------------------- PPU helpers
local function ppuWrite(addr, v) emu.write(addr, v, emu.memType.nesPpuMemory) end
local function ppuRead(addr) return emu.read(addr, emu.memType.nesPpuMemory) end

local function installTile(index, plane0, plane1)
  local base = index * 16
  for i = 0, 7 do
    emu.write(base + i, plane0[i + 1], emu.memType.nesChrRom)
    emu.write(base + 8 + i, plane1[i + 1], emu.memType.nesChrRom)
  end
end

local function rep(v) local t = {} for i = 1, 8 do t[i] = v end return t end

local function installFixtureChr()
  installTile(T_BLANK, rep(0x00), rep(0x00))
  installTile(T_SOLID1, rep(0xFF), rep(0x00))
  installTile(T_SOLID2, rep(0x00), rep(0xFF))
  installTile(T_SOLID3, rep(0xFF), rep(0xFF))
  installTile(T_CHECK, rep(0xAA), rep(0x55))   -- colour 1 / colour 2 columns
end

local function installFixturePalettes()
  ppuWrite(0x3F00, BACKDROP)
  for p = 0, 3 do
    for e = 1, 3 do
      ppuWrite(0x3F00 + p * 4 + e, PALETTES[p + 1][e + 1])
    end
    if p > 0 then ppuWrite(0x3F00 + p * 4, BACKDROP) end
  end
end

-- Physical VRAM address of a nametable tile position, under the approved
-- stacked arrangement. vram_row is modulo 60 across two physical nametables.
local function tileAddr(vcol, vrow)
  if vrow < 30 then return NT_A + vrow * 32 + vcol end
  return NT_B + (vrow - 30) * 32 + vcol
end

local function attrAddr(vcol, vrow)
  local base = (vrow < 30) and ATTR_A or ATTR_B
  local r = (vrow < 30) and vrow or (vrow - 30)
  return base + (r // 4) * 8 + (vcol // 4)
end

local function attrShift(vcol, vrow)
  local r = (vrow < 30) and vrow or (vrow - 30)
  return (((r % 4) // 2) * 2 + ((vcol % 4) // 2)) * 2
end

-- --------------------------------------------------- the attribute shadow
-- 64 bytes per physical nametable, as the architecture proposes. The shadow is
-- the read source so $2007 is never read back.
local shadow = {}
local function shadowReset()
  shadow = {}
  for i = 0, 127 do shadow[i] = 0 end
end

local function shadowIndex(vcol, vrow)
  local half = (vrow < 30) and 0 or 64
  local r = (vrow < 30) and vrow or (vrow - 30)
  return half + (r // 4) * 8 + (vcol // 4)
end

-- Write one metatile's palette into its 2-bit field and queue the whole byte.
local function writeAttr(vcol, vrow, palette)
  local idx = shadowIndex(vcol, vrow)
  local sh = attrShift(vcol, vrow)
  local keep = 0xFF ~ (0x03 << sh)
  shadow[idx] = (shadow[idx] & keep) | ((palette & 0x03) << sh)
  ppuWrite(attrAddr(vcol, vrow), shadow[idx])
end

-- ------------------------------------------------- building the whole scene
-- The invariant the streaming renderer maintains: nametable column
-- (W mod 32) holds world column W, for the 32 consecutive world columns
-- currently needed. The aliased column holds the LAST partially visible one,
-- because the first one is behind the mask and never displayed.
-- `aliased = false` stores world columns w0..w0+31: the 32 columns visible
-- when fine X is 0. Every attribute quadrant then holds two ADJACENT world
-- columns, so the screen is exactly right and the expectation model can be
-- validated against it.
--
-- `aliased = true` stores w0+1..w0+32, which is what a scrolling renderer must
-- hold: the 33rd partially visible column needs the same nametable column as
-- the first, and the first is behind the mask. That is the architecture, and
-- it is also where the attribute conflict lives.
local function renderFixture(camX, camY, aliased)
  local w0 = camX // 8
  local r0 = camY // 8
  local first = aliased and 1 or 0
  for i = first, first + 31 do
    local wx = w0 + i
    local vcol = wx % 32
    for j = 0, 30 do
      local wy = (r0 + j) % WORLD_TILES_H
      local vrow = (r0 + j) % 60
      ppuWrite(tileAddr(vcol, vrow), worldTile(wx, wy))
    end
  end
  -- Attributes after the tiles, from the same world data. Note that a quadrant
  -- is written twice -- once per column of its pair -- and both writes target
  -- the SAME two bits, because a quadrant is two tile columns wide. When the
  -- two columns hold non-adjacent world columns, the second write wins and the
  -- first column's palette is lost. That is the conflict, and it appears here
  -- in the fixture builder exactly as it would in a renderer.
  for i = first, first + 31 do
    local wx = w0 + i
    local vcol = wx % 32
    for j = 0, 30, 2 do
      local vrow = (r0 + j) % 60
      writeAttr(vcol, vrow, worldPalette(wx))
    end
  end
end

-- --------------------------------------------- the independent expectation
-- Computed from the world model, the CHR patterns and the palette RAM. The
-- result is an expected NES COLOUR INDEX per sampled pixel.
local chrCache = {}
local function patternBit(tile, px, py)
  local key = tile * 64 + py * 8 + px
  local v = chrCache[key]
  if v ~= nil then return v end
  local lo = emu.read(tile * 16 + py, emu.memType.nesChrRom)
  local hi = emu.read(tile * 16 + 8 + py, emu.memType.nesChrRom)
  local bit = 7 - px
  v = ((lo >> bit) & 1) | (((hi >> bit) & 1) << 1)
  chrCache[key] = v
  return v
end

local function expectedColour(camX, camY, x, y)
  local wpx = camX + x
  local wpy = camY + y
  local wx = wpx // 8
  local wy = (wpy // 8) % WORLD_TILES_H
  local tile = worldTile(wx, wy)
  local c = patternBit(tile, wpx % 8, wpy % 8)
  if c == 0 then return BACKDROP end
  return PALETTES[worldPalette(wx) + 1][c + 1]
end

-- ------------------------------------------------------------- measurement
-- Compare rendered pixels against the independently computed expectation BY
-- EQUIVALENCE: learn which rendered value stands for each expected NES colour
-- index, then count any pixel that disagrees. This needs no emulator palette
-- table and never treats another PPU rendering as the reference (007-A section
-- 5 forbids that).
--
-- THE MAPPING IS BUILT PER SAMPLE ROW. The ROM's vertical-blank timing band
-- applies PPUMASK colour emphasis for the duration of the NMI, which tints the
-- upper scanlines: palette 0's white renders as one RGB value at the top of
-- the screen and a different one lower down. A frame-wide mapping reported 88
-- of those tinted pixels as streaming errors. A per-row mapping absorbs any
-- effect that is constant along a scanline, which every emphasis and tint
-- effect is, while still catching a wrong palette -- because a wrong palette
-- changes the colour of some pixels in a row and not others.
--
-- THREE GUARDS AGAINST THE MAPPING ABSORBING THE VERY ERROR IT JUDGES.
-- Assignment 007-B's review addendum, item 3, asked for exactly this: a
-- learned equivalence can launder a systematic palette error into a consistent
-- "correct" answer. The original version had two ways to do so and this has
-- none:
--
--   1. CALIBRATE AWAY FROM THE SEAM. The mapping is learned only from the
--      columns in [CAL_LO, CAL_HI], a band that excludes both the left seam
--      (x 0-15) and the right edge (x 248-255), and is then APPLIED to the
--      whole range under test. A seam error can no longer vote on the standard
--      it is measured against. Previously the mapping was learned from the same
--      pixels it judged, so an error wide enough to be the majority of its
--      colour group in a row defined itself as correct.
--
--   2. REQUIRE INJECTIVITY. Distinct expected NES colour indices must render
--      to distinct values. The fixture's four palettes are chosen so their
--      colour-1 entries all differ, so a collision is not possible unless the
--      rendering is faulty -- and if two indices collided, a palette SWAP
--      between them would have been completely invisible. A collision is now
--      a reported failure, not a silent pass.
--
--   3. REQUIRE DOMINANCE. The winning rendered value must account for at least
--      DOMINANCE of its group. A group where no value is clearly dominant
--      means the calibration band itself is inconsistent, which is a result
--      worth failing on rather than resolving by majority vote.
--
-- An expected index that never appears in the calibration band cannot be
-- judged. Those pixels are counted as UNJUDGED and reported separately; they
-- are never counted as correct.

local CAL_LO, CAL_HI = 32, 223      -- the clean band: no seam at either end
local DOMINANCE = 0.80

-- Learn exp -> rendered, per row, from the calibration band only.
-- Returns groups, plus a list of problems found in the calibration itself.
local function calibrate(camX, camY, buf)
  local groups, problems = {}, {}
  for _, y in ipairs(SAMPLE_ROWS) do
    local hist = {}
    for x = CAL_LO, CAL_HI do
      local exp = expectedColour(camX, camY, x, y)
      local act = buf[y * SCREEN_W + x + 1]
      hist[exp] = hist[exp] or {}
      hist[exp][act] = (hist[exp][act] or 0) + 1
    end
    groups[y] = {}
    local seen = {}
    for exp, h in pairs(hist) do
      local best, bestN, total = nil, -1, 0
      for act, n in pairs(h) do
        total = total + n
        if n > bestN then best, bestN = act, n end
      end
      -- guard 3: dominance
      if bestN < total * DOMINANCE then
        problems[#problems + 1] = string.format(
          "row %d, expected colour $%02X: no dominant rendering (%d of %d)",
          y, exp, bestN, total)
      end
      -- guard 2: injectivity
      if seen[best] ~= nil and seen[best] ~= exp then
        problems[#problems + 1] = string.format(
          "row %d: expected colours $%02X and $%02X both render as %d, so a "
          .. "swap between them would be invisible", y, seen[best], exp, best)
      end
      seen[best] = exp
      groups[y][exp] = best
    end
  end
  return groups, problems
end

local function measure(camX, camY, maskedLeft, xLo, xHi)
  local buf = emu.getScreenBuffer()
  local samples = {}

  xLo = xLo or 0
  xHi = xHi or (SCREEN_W - 1)

  -- The standard is learned away from the seam, then applied to it.
  local groups, calProblems = calibrate(camX, camY, buf)

  for _, y in ipairs(SAMPLE_ROWS) do
    for x = xLo, xHi do
      samples[#samples + 1] = {
        x = x, y = y,
        exp = expectedColour(camX, camY, x, y),
        act = buf[y * SCREEN_W + x + 1],
      }
    end
  end

  local badX, bad, unjudged = {}, 0, 0
  local offenders = {}
  for _, s in ipairs(samples) do
    -- A pixel inside the masked strip is not an error when the mask is on:
    -- it is SUPPOSED to be the backdrop there.
    local exempt = maskedLeft and s.x < 8
    local want = groups[s.y][s.exp]
    if want == nil then
      if not exempt then unjudged = unjudged + 1 end
    elseif want ~= s.act and not exempt then
      bad = bad + 1
      badX[s.x] = (badX[s.x] or 0) + 1
      if #offenders < 16 then offenders[#offenders + 1] = s end
    end
  end

  local minX, maxX, cols = 999, -1, 0
  for x in pairs(badX) do
    if x < minX then minX = x end
    if x > maxX then maxX = x end
    cols = cols + 1
  end
  return {
    bad = bad, cols = cols,
    minX = (maxX >= 0) and minX or -1, maxX = maxX,
    width = (maxX >= 0) and (maxX - minX + 1) or 0,
    offenders = offenders, groups = groups,
    -- Reported so a weak measurement cannot be mistaken for a clean one.
    unjudged = unjudged,
    calProblems = calProblems,
  }
end

-- ------------------------------------------------------------- the renderer
-- The streaming writes a production renderer would perform, with the
-- attribute SCHEDULE as a parameter so §7's options can be compared.
--
--   "early"      write the quadrant when the masked column is replaced
--   "late"       write it when the quadrant's second column is replaced
--   "visible"    write whichever of the two columns has more visible pixels
-- DIRECTION MATTERS, and the first version of this function ignored it --
-- which produced leftward "errors" 152 to 247 pixels wide. Those were the
-- fixture never being streamed, not the architecture failing.
--
--   scrolling RIGHT: the newly needed world column is w0+32, arriving at the
--     right edge. Its nametable column is the aliased one, whose other
--     occurrence is behind the mask.
--   scrolling LEFT: the newly needed world column is w0+1, the first FULLY
--     visible column, at screen x 8-s..15-s. That is outside the mask, but
--     the content written there is correct for that position, so a complete
--     write before display is invisible.
local function streamColumn(camX, camY, schedule, dir)
  local w0 = camX // 8
  local s = camX % 8
  local lastWx = (dir >= 0) and (w0 + 32) or (w0 + 1)
  local vcol = lastWx % 32
  local r0 = camY // 8

  for j = 0, 30 do
    local wy = (r0 + j) % WORLD_TILES_H
    local vrow = (r0 + j) % 60
    ppuWrite(tileAddr(vcol, vrow), worldTile(lastWx, wy))
  end

  -- The quadrant owning vcol also owns its pair partner.
  local pairEven = (vcol // 2) * 2
  local partner = (vcol == pairEven) and (pairEven + 1) or pairEven
  -- Which world column does the partner hold? The 32 consecutive world
  -- columns [w0+1, w0+32] map one-to-one onto the 32 nametable columns.
  local partnerWx = nil
  for wx = w0 + 1, w0 + 32 do
    if wx % 32 == partner then partnerWx = wx break end
  end

  local chosen
  if schedule == "early" then
    chosen = worldPalette(lastWx)
  elseif schedule == "late" then
    chosen = worldPalette(partnerWx)
  else
    -- visibility-weighted: the aliased column shows s pixels at the right
    -- edge; its partner shows 8-s pixels outside the mask. Favour the wider.
    if s >= 4 then chosen = worldPalette(lastWx)
    else chosen = worldPalette(partnerWx) end
  end

  for j = 0, 30, 2 do
    local vrow = (r0 + j) % 60
    writeAttr(vcol, vrow, chosen)
  end
end

local function setScroll(camX, camY)
  emu.write(H.addr("scroll_x"), camX % 256, emu.memType.nesMemory)
  emu.write(H.addr("scroll_y"), camY % 240, emu.memType.nesMemory)
end

-- Sprites are switched OFF for this experiment. It measures the BACKGROUND
-- seam, and the player's metasprite sits in the middle of the screen across a
-- sample row, where it would be counted as a streaming error. Sprite
-- interaction with the mask is a separate question, handled in §8 of the
-- decision record rather than here.
local function setMask(maskedLeft)
  local m = H.u8("ppu_mask") & 0xEF          -- clear "show sprites"
  if maskedLeft then m = m & 0xFD else m = m | 0x02 end
  emu.write(H.addr("ppu_mask"), m, emu.memType.nesMemory)
end

-- ------------------------------------------------------------------- sweeps
local function sweep(label, schedule, camY, startX, steps, dir, maskedLeft)
  shadowReset()
  local camX = startX
  renderFixture(camX, camY, true)
  setScroll(camX, camY)
  setMask(maskedLeft)
  H.wait(3)

  local worst = { bad = 0, width = 0, minX = -1, maxX = -1, phase = -1 }
  local perPhase = {}
  local lastCoarse = camX // 8

  for n = 1, steps do
    camX = camX + dir
    if camX < 0 then break end
    local coarse = camX // 8
    if coarse ~= lastCoarse then
      streamColumn(camX, camY, schedule, dir)
      lastCoarse = coarse
    end
    setScroll(camX, camY)
    H.wait(1)

    local m = measure(camX, camY, maskedLeft)
    local phase = camX % 16
    perPhase[phase] = math.max(perPhase[phase] or 0, m.width)
    if m.width > worst.width then
      worst = { bad = m.bad, width = m.width, minX = m.minX, maxX = m.maxX,
                phase = phase, camX = camX }
    end
  end

  local phaseList = {}
  for p = 0, 15 do phaseList[#phaseList + 1] = (perPhase[p] or 0) end
  H.log(string.format(
    "SWEEP %-28s schedule=%-8s masked=%-5s worst_width=%d at x=%d..%d "
    .. "phase=%d", label, schedule, tostring(maskedLeft), worst.width,
    worst.minX, worst.maxX, worst.phase))
  H.log("PHASES " .. label .. " " .. schedule .. " widths by camX%16: "
        .. table.concat(phaseList, ","))
  H.meta("worst_" .. label .. "_" .. schedule .. "_masked" ..
         tostring(maskedLeft), worst.width)
  return worst
end

-- ---------------------------------------------------------------------- main
local function main()
  H.wait(40)

  -- Stack the nametables: the approved arrangement.
  emu.write(0xA000, 0x01, emu.memType.nesMemory)
  H.wait(2)
  installFixtureChr()
  installFixturePalettes()

  -- Switch the ROM's vertical-blank timing band OFF. It applies PPUMASK
  -- colour emphasis for the duration of the NMI, and the NMI outlasts the
  -- start of rendering, so the emphasis is cleared PART WAY ALONG a scanline:
  -- some pixels of one row are tinted and some are not. That defeated both a
  -- frame-wide and a per-row equivalence mapping and was reported as 80-88
  -- streaming errors before the cause was found. The band is a diagnostic
  -- instrument, not part of the scrolling architecture.
  H.log("INFO band_on was " .. H.u8("band_on") .. ", ppu_mask was $"
        .. string.format("%02X", H.u8("ppu_mask")) .. "; disabling the band")
  emu.write(H.addr("band_on"), 0, emu.memType.nesMemory)
  H.wait(2)
  H.log("INFO fixture installed: 5 synthetic tiles, 4 palettes with distinct "
        .. "colour-1 entries, world " .. WORLD_TILES_W .. "x" ..
        WORLD_TILES_H .. " tiles, palette period 7 metatiles")

  -- Sanity: the fixture must itself be correct when NOT scrolling, or every
  -- later measurement is measuring the fixture rather than the seam.
  shadowReset()
  renderFixture(0, 0, false)
  setScroll(0, 0)
  setMask(false)
  H.wait(3)
  local base = measure(0, 0, false)
  if base.bad > 0 then
    for _, s in ipairs(base.offenders) do
      H.log(string.format(
        "DUMP x=%3d y=%3d expected_nes=$%02X rendered=%d but index $%02X "
        .. "renders as %d elsewhere; tile=%d pal=%d",
        s.x, s.y, s.exp, s.act, s.exp, base.groups[s.y][s.exp] or -1,
        worldTile(s.x // 8, s.y // 8), worldPalette(s.x // 8)))
    end
  end
  H.checkEq(base.bad, 0,
            "MODEL VALIDATION: with no aliasing (world columns w0..w0+31) the "
            .. "screen matches the independent expectation on every sampled "
            .. "pixel, so later differences are the seam and not the model")

  -- THE CALIBRATION MUST ITSELF BE SOUND, or every "0 bad pixels" below is
  -- worthless. Addendum item 3: a learned colour equivalence can launder a
  -- systematic palette error, so the three guards in calibrate() are asserted
  -- rather than merely computed.
  for _, why in ipairs(base.calProblems) do
    H.log("CALIBRATION PROBLEM: " .. why)
  end
  H.checkEq(#base.calProblems, 0,
            "the colour equivalence mapping is injective and dominant in "
            .. "every sampled row, so no palette swap can hide inside it")
  H.checkEq(base.unjudged, 0,
            "every sampled pixel's expected colour also occurs in the "
            .. "calibration band, so none is unjudged and silently counted "
            .. "as correct")
  H.log(string.format(
    "CALIBRATION: learned from x=%d..%d only, which excludes the left seam "
    .. "(x 0-15) and the right edge (x 248-255), so a seam error cannot vote "
    .. "on the standard that judges it", 32, 223))

  -- ---------------------------------------------------------------------
  -- NEGATIVE CONTROL. Section 16 asks for these, and CLAUDE.md section 5
  -- puts it bluntly: a test that cannot fail is not a test. The baseline
  -- above reports "0 bad pixels", which is the same number a blind oracle
  -- reports, so the oracle is now shown to produce a different answer when
  -- the picture is wrong.
  --
  -- A SINGLE ATTRIBUTE BYTE is corrupted, which is a LOCALISED systematic
  -- palette error -- the class the architecture can actually produce, and
  -- the class the seam belongs to.
  local probeVcol, probeVrow = 12, 12
  local probeAddr = attrAddr(probeVcol, probeVrow)
  local probeKeep = emu.read(probeAddr, emu.memType.nesPpuMemory)
  ppuWrite(probeAddr, (~probeKeep) & 0xFF)
  H.wait(3)
  local control = measure(0, 0, false)
  ppuWrite(probeAddr, probeKeep)
  H.wait(3)
  H.log(string.format(
    "NEGATIVE CONTROL: attribute byte $%04X forced from $%02X to $%02X gives "
    .. "%d bad pixels across %d columns, x=%d..%d",
    probeAddr, probeKeep, (~probeKeep) & 0xFF,
    control.bad, control.cols, control.minX, control.maxX))
  H.check(control.bad > 0,
          "the oracle reports a corrupted attribute byte, so its zeroes above "
          .. "are a measurement and not a blind spot")

  -- And the baseline must come back, or the control left damage behind and
  -- every later measurement is against a dirty fixture.
  local restored = measure(0, 0, false)
  H.checkEq(restored.bad, 0,
            "the fixture is clean again after the negative control, so later "
            .. "measurements are not reading its damage")

  -- WHAT THIS ORACLE CANNOT CATCH, stated so the guarantee is not overread.
  -- A palette permutation applied UNIFORMLY to the whole frame is invisible
  -- to colour-equivalence by construction: the learned mapping simply learns
  -- the permuted colours, stays injective, and reports nothing. That is a
  -- deliberate trade -- it is what lets the comparison work with no emulator
  -- palette table, and it is why the mapping is calibrated away from the
  -- seam rather than trusted blindly. A uniform permutation is also not a
  -- failure mode of streaming: it would be a palette-upload defect, and
  -- qualify_world.lua checks palette RAM contents against the tileset
  -- directly.
  H.log("NEGATIVE CONTROL LIMIT: a palette permutation applied uniformly to "
        .. "the whole frame is invisible to colour-equivalence by "
        .. "construction; palette RAM contents are checked separately by "
        .. "qualify_world.lua")

  H.screenshot("attr-fixture-stationary")

  -- Now the aliased layout -- the one a scrolling renderer must use -- at the
  -- SAME camera position and still stationary. Any error here is the
  -- architecture, not movement.
  shadowReset()
  renderFixture(0, 0, true)
  setScroll(0, 0)
  setMask(true)
  H.wait(3)
  local aliasedStill = measure(0, 0, true)
  H.log(string.format(
    "ALIASED STATIONARY camX=0 masked: %d bad pixels across %d columns, "
    .. "x=%d..%d, width %d",
    aliasedStill.bad, aliasedStill.cols, aliasedStill.minX,
    aliasedStill.maxX, aliasedStill.width))
  H.meta("aliased_stationary_bad", aliasedStill.bad)
  H.meta("aliased_stationary_width", aliasedStill.width)
  H.meta("aliased_stationary_minX", aliasedStill.minX)
  H.meta("aliased_stationary_maxX", aliasedStill.maxX)
  H.screenshot("attr-aliased-stationary-masked")

  -- ---- the three schedules, rightward, unmasked and masked -------------
  local results = {}
  for _, schedule in ipairs({ "early", "late", "visible" }) do
    results[schedule] = {
      right_unmasked = sweep("right", schedule, 0, 0, 48, 1, false),
      right_masked = sweep("right", schedule, 0, 0, 48, 1, true),
      left_masked = sweep("left", schedule, 0, 64, 48, -1, true),
    }
  end

  -- ---- direction reversal ------------------------------------------------
  shadowReset()
  local camX, camY = 24, 0
  renderFixture(camX, camY, true)
  setScroll(camX, camY); setMask(true); H.wait(3)
  local revWorst = 0
  local lastCoarse = camX // 8
  for _, dir in ipairs({ 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
                         -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
                         1, 1, 1, 1, 1 }) do
    camX = camX + dir
    local coarse = camX // 8
    if coarse ~= lastCoarse then
      streamColumn(camX, camY, "visible", dir)
      lastCoarse = coarse
    end
    setScroll(camX, camY); H.wait(1)
    local m = measure(camX, camY, true)
    if m.width > revWorst then revWorst = m.width end
  end
  H.log("SWEEP reversal                 schedule=visible masked=true  "
        .. "worst_width=" .. revWorst)
  H.meta("worst_reversal", revWorst)

  -- ---- vertical positions, both nametables, and the row-30 boundary ------
  local vertWorst = 0
  for _, cy in ipairs({ 0, 56, 232, 240, 248, 352, 464 }) do
    local w = sweep("vert_camY" .. cy, "visible", cy, 0, 20, 1, true)
    if w.width > vertWorst then vertWorst = w.width end
  end
  H.meta("worst_vertical", vertWorst)

  -- ---- genuine VERTICAL scrolling, including the row-30 boundary ---------
  -- The architecture claims vertical scrolling is seamless because the stacked
  -- arrangement gives 30 rows of off-screen margin. That claim is tested here
  -- rather than assumed: the camera walks down through the physical nametable
  -- boundary and past it, streaming rows, and every sampled pixel is compared.
  local function vsweep(label, startY, steps, dir)
    shadowReset()
    local cx = 16                     -- an even coarse X, no horizontal seam
    local cy = startY
    renderFixture(cx, cy, true)
    setScroll(cx, cy)
    setMask(true)
    H.wait(3)
    local worst, lastRow = 0, cy // 8
    for _ = 1, steps do
      cy = cy + dir
      local row = cy // 8
      if row ~= lastRow then
        -- stream the incoming tile row: 32 tiles plus its attribute row
        local w0 = cx // 8
        local incoming = (dir >= 0) and (cy // 8 + 30) or (cy // 8)
        local vrow = incoming % 60
        for i = 1, 32 do
          local wx = w0 + i
          local wy = incoming % WORLD_TILES_H
          ppuWrite(tileAddr(wx % 32, vrow), worldTile(wx, wy))
          writeAttr(wx % 32, vrow, worldPalette(wx))
        end
        lastRow = row
      end
      setScroll(cx, cy)
      H.wait(1)
      -- Measure only x 24..231: the horizontal seam lives at the screen
      -- edges and is present whatever the vertical motion, so including it
      -- would report the horizontal artifact as a vertical one. An earlier
      -- run did exactly that and reported 8 pixels for all three vertical
      -- sweeps.
      local m = measure(cx, cy, true, 24, 231)
      if m.width > worst then worst = m.width end
    end
    H.log(string.format(
      "VSWEEP %-22s dir=%+d startY=%3d worst_width=%d (x 24..231 only)",
      label, dir, startY, worst))
    H.meta("vsweep_" .. label, worst)
    return worst
  end

  local vdown = vsweep("down_through_NT_boundary", 216, 48, 1)
  local vup = vsweep("up_through_NT_boundary", 264, 48, -1)
  local vwrap = vsweep("down_across_row59_wrap", 448, 40, 1)

  -- ---- screenshots of the worst case, masked and unmasked ----------------
  shadowReset()
  renderFixture(0, 0, true)
  local worstPhase = 4
  local cx = 0
  local lc = 0
  setScroll(cx, 0); setMask(true); H.wait(2)
  while cx % 16 ~= worstPhase do
    cx = cx + 1
    if cx // 8 ~= lc then streamColumn(cx, 0, "visible", 1); lc = cx // 8 end
    setScroll(cx, 0); H.wait(1)
  end
  -- MEASURE WHILE THE MASK IS STILL ON. The first version of this block
  -- captured the masked screenshot, then disabled the mask, and only then
  -- measured -- so the figure labelled "worst masked measurement" was taken
  -- from an unmasked frame. Found by the project architect reading this file.
  -- The number happened to be unaffected, because the artifact it measures
  -- lives at x >= 8 where the mask has no effect, but the measurement was
  -- still wrong and is corrected here.
  H.screenshot("attr-seam-worst-masked")
  local wm = measure(cx, 0, true)
  setMask(false); H.wait(2)
  H.screenshot("attr-seam-worst-unmasked")
  local wu = measure(cx, 0, false)
  H.log(string.format(
    "WORST unmasked at the same camX=%d: %d bad pixels, x=%d..%d, width %d",
    cx, wu.bad, wu.minX, wu.maxX, wu.width))
  H.meta("worst_case_unmasked_width", wu.width)
  H.log(string.format(
    "WORST masked measurement at camX=%d phase=%d: %d bad pixels across %d "
    .. "columns, x=%d..%d, width %d",
    cx, cx % 16, wm.bad, wm.cols, wm.minX, wm.maxX, wm.width))
  H.meta("worst_case_camX", cx)
  H.meta("worst_case_width", wm.width)
  H.meta("worst_case_minX", wm.minX)
  H.meta("worst_case_maxX", wm.maxX)

  H.finish()
end

H.mode("instrumented")
H.run(main, 4000)
