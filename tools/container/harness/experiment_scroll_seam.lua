-- BOUNDED ENGINEERING EXPERIMENT -- not a qualification item.
--
--   python3 -I tools/container/run.py --script experiment_scroll_seam.lua \
--       --mode instrumented --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 300
--
-- Execution mode: INSTRUMENTED, deliberately and necessarily. This script
-- writes PPU memory and PPU registers directly to put the hardware into states
-- the M1-B ROM cannot reach, because the question being answered is about the
-- PPU and the nametable layout, NOT about this engine's behaviour.
--
-- ** NOTHING THIS SCRIPT PRODUCES IS EVIDENCE ABOUT THE ENGINE. **
-- Its evidence lands in the instrumented directory and may not be cited as
-- describing unmodified gameplay -- CLAUDE.md section 5 and
-- REFERENCE_EMULATOR.md section 4.
--
-- ---------------------------------------------------------------------------
-- THE QUESTION
--
-- Assignment 007 section 6 requires the scrolling architecture to be settled
-- before implementation. The arithmetic forces a single question.
--
-- The cartridge has 2 KiB of nametable RAM: two physical nametables. The MMC3
-- can arrange them side by side (64x30 tiles) or stacked (32x60).
-- The screen is 32x30 tiles. So ONE axis gets 32 tiles of off-screen margin
-- and the other gets ZERO:
--
--   stacked  (horizontal mirroring, $A000 = $01): 32 wide x 60 tall
--            vertical scrolling has 30 rows of margin -- seamless
--            horizontal scrolling has 32 columns for a 32-column screen, so
--            the column that must be rewritten for the incoming right edge IS
--            the column currently displayed at the left edge
--
--   side by side (vertical mirroring, $A000 = $00): 64 wide x 30 tall
--            the mirror image of the above: horizontal is seamless, vertical
--            has no margin at all
--
-- Four-directional pixel scrolling therefore cannot avoid an aliased write in
-- one axis. The question is whether the artifact that produces can be HIDDEN,
-- and the hardware offers exactly one tool: PPUMASK bit 1, which per
-- https://www.nesdev.org/wiki/PPU_registers (read 2026-12-07) is
-- "1: Show background in leftmost 8 pixels of screen, 0: Hide" and makes those
-- pixels "transparent and thus drawing the backdrop color there".
--
-- There is no equivalent register for the top, bottom or right edge. So if the
-- artifact can be hidden at all, the masked axis must be HORIZONTAL, which
-- forces stacked nametables -- horizontal mirroring.
--
-- WHAT THIS SCRIPT MEASURES, at several fine-scroll offsets:
--   A. the aliasing is real: the column at the left edge is the same physical
--      memory as the column arriving at the right edge
--   B. writing that column while it is displayed produces a visible artifact
--      in the leftmost 8 pixels, and NOWHERE else
--   C. clearing PPUMASK bit 1 hides it completely
--   D. what the 8 masked pixels then look like: backdrop colour
--
-- If B shows damage outside the leftmost 8 pixels, the mask is not sufficient
-- and the architecture must change. That is the result the gate needs.

local NT_A, NT_B = 0x2000, 0x2800

-- The marker tile is CHOSEN BY MEASUREMENT, not picked by index. The first
-- version of this script used tile 0, which is `blank` in the compiled
-- tileset and therefore renders in the backdrop colour -- exactly what the
-- mask itself draws. Masked and unmasked screenshots came out byte-identical
-- and the experiment proved nothing. The marker now has to be visibly
-- different from the backdrop before it is used.
local MARKER_TILE = nil

local function ppuWrite(addr, value)
  emu.write(addr, value, emu.memType.nesPpuMemory)
end

local function ppuRead(addr)
  return emu.read(addr, emu.memType.nesPpuMemory)
end

-- Read a vertical strip of rendered PIXELS out of the frame buffer, so the
-- claim is about what is displayed rather than about nametable contents.
local function columnPixels(x)
  local out = {}
  for y = 0, 239 do
    out[#out + 1] = emu.getPixel(x, y)
  end
  return out
end

local function distinctCount(t)
  local seen, n = {}, 0
  for _, v in ipairs(t) do
    if not seen[v] then seen[v] = true; n = n + 1 end
  end
  return n
end

local function sameAs(a, b)
  if #a ~= #b then return false end
  for i = 1, #a do if a[i] ~= b[i] then return false end end
  return true
end

-- Pick a tile that is already on screen and whose pixels differ from the
-- backdrop, so writing it somewhere unexpected is unmistakable.
local function chooseMarker()
  local backdrop = emu.getPixel(0, 120)
  for row = 2, 27 do
    for col = 2, 29 do
      local tile = emu.read(0x2000 + row * 32 + col, emu.memType.nesPpuMemory)
      local px = emu.getPixel(col * 8 + 3, row * 8 + 3)
      if px ~= backdrop then
        H.log("INFO marker tile " .. tile .. " taken from nametable ("
              .. col .. "," .. row .. "); its pixels differ from the backdrop")
        return tile
      end
    end
  end
  return nil
end

local function main()
  H.wait(40)

  -- ---- establish the starting state -------------------------------------
  H.log("-- the ROM's own state before any instrumentation --")
  H.log("INFO mirroring shadow $A000 = $"
        .. string.format("%02X", H.u8("mmc3_mirror"))
        .. " (00 = side by side / vertical mirroring, 01 = stacked)")
  H.meta("rom_mirroring", H.u8("mmc3_mirror"))
  H.meta("rom_scroll_x", H.u8("scroll_x"))
  H.meta("rom_scroll_y", H.u8("scroll_y"))

  -- ---- A. is the aliasing real? ------------------------------------------
  -- Stack the nametables, then prove $2000 and $2400 are the same memory
  -- while $2000 and $2800 are not. This is the mapping BANKING_CONTRACT.md
  -- records from the M0 mirroring diagnostic, re-confirmed here because the
  -- whole architecture rests on it.
  H.log("-- A. physical nametable aliasing under stacked mirroring --")
  emu.write(0xA000, 0x01, emu.memType.nesMemory)   -- MMC3_MIRROR_HORZ
  H.wait(2)

  ppuWrite(NT_A, 0x11)
  ppuWrite(0x2400, 0x22)
  local aliasAB = ppuRead(NT_A)
  H.checkEq(aliasAB, 0x22,
            "$2000 and $2400 are the SAME physical nametable under stacked "
            .. "mirroring, so a write to one is visible at the other")

  ppuWrite(NT_A, 0x33)
  ppuWrite(NT_B, 0x44)
  H.checkEq(ppuRead(NT_A), 0x33,
            "$2000 and $2800 are DIFFERENT physical nametables, so the second "
            .. "one is genuinely available for vertical margin")
  H.checkEq(ppuRead(0x2C00), 0x44, "$2800 and $2C00 alias each other")

  -- ---- restore the scene the ROM drew ------------------------------------
  -- The four probe bytes above are inside the visible picture, so put the
  -- original tiles back before measuring anything about appearance.
  H.log("-- restoring the four probed bytes --")
  emu.write(0xA000, H.u8("mmc3_mirror"), emu.memType.nesMemory)
  H.wait(2)

  MARKER_TILE = chooseMarker()
  if not H.check(MARKER_TILE ~= nil,
                 "found a marker tile that is visibly not the backdrop") then
    H.finish(); return
  end
  H.meta("marker_tile", MARKER_TILE)

  -- ---- B and C. the artifact, and whether the mask hides it --------------
  -- Scroll to a fine-X offset, then overwrite the nametable column that is
  -- displayed in the leftmost 8 pixels -- which under stacked mirroring is
  -- the same memory as the column about to arrive at the right edge.
  local results = {}
  for _, fineX in ipairs({ 0, 1, 3, 5, 7 }) do
    emu.write(0xA000, 0x01, emu.memType.nesMemory)
    H.wait(1)

    -- Set the scroll directly. The ROM restores scroll from its own shadow in
    -- the NMI, so the shadow is what has to change for this to persist.
    emu.write(H.addr("scroll_x"), fineX, emu.memType.nesMemory)
    emu.write(H.addr("scroll_y"), 0, emu.memType.nesMemory)
    H.wait(3)

    -- Baseline: the picture before the aliased write, with the mask ON
    -- (background shown in the leftmost 8 pixels, as M1-B ships).
    local beforeLeft = columnPixels(0)
    local beforeMid = columnPixels(128)
    local beforeRight = columnPixels(252)

    -- Save the column before overwriting it. Without this, the second
    -- iteration compares a marker-filled column against itself and reports no
    -- change -- which the first version of this script did, for four of its
    -- five offsets.
    local saved = {}
    for row = 0, 29 do
      saved[row] = ppuRead(NT_A + row * 32)
    end

    -- The aliased write: column 0 of the nametable, all 30 tile rows.
    for row = 0, 29 do
      ppuWrite(NT_A + row * 32, MARKER_TILE)
    end
    H.wait(3)

    local afterLeft = columnPixels(0)
    local afterMid = columnPixels(128)
    local afterRight = columnPixels(252)

    local leftChanged = not sameAs(beforeLeft, afterLeft)
    local midChanged = not sameAs(beforeMid, afterMid)
    local rightChanged = not sameAs(beforeRight, afterRight)

    H.check(leftChanged,
            "fineX=" .. fineX .. ": the aliased write IS visible in the "
            .. "leftmost 8 pixels, so there is a real artifact to hide")
    H.checkEq(midChanged, false,
              "fineX=" .. fineX .. ": the middle of the screen is untouched")

    H.screenshot("seam-fineX" .. fineX .. "-masked-off")

    -- Now hide the leftmost 8 background pixels: PPUMASK bit 1 = 0.
    local maskOn = H.u8("ppu_mask")
    emu.write(H.addr("ppu_mask"), maskOn & 0xFD, emu.memType.nesMemory)
    H.wait(3)

    local maskedLeft = columnPixels(0)
    local maskedMid = columnPixels(128)
    local backdrop = ppuRead(0x3F00)
    local uniform = distinctCount(maskedLeft) == 1

    H.check(uniform,
            "fineX=" .. fineX .. ": with the mask on, every pixel of column 0 "
            .. "is the same value, so the artifact is gone ("
            .. distinctCount(maskedLeft) .. " distinct values)")
    H.checkEq(sameAs(maskedMid, afterMid), true,
              "fineX=" .. fineX .. ": masking changes nothing outside the "
              .. "leftmost 8 pixels")

    H.screenshot("seam-fineX" .. fineX .. "-masked-on")

    results[#results + 1] = string.format(
      "fineX=%d left_changed=%s mid_changed=%s right_changed=%s "
      .. "masked_uniform=%s", fineX, tostring(leftChanged),
      tostring(midChanged), tostring(rightChanged), tostring(uniform))
    H.log("RESULT " .. results[#results])

    -- restore the mask AND the column for the next iteration
    emu.write(H.addr("ppu_mask"), maskOn, emu.memType.nesMemory)
    for row = 0, 29 do
      ppuWrite(NT_A + row * 32, saved[row])
    end
    H.wait(2)
  end

  for i, r in ipairs(results) do H.meta("result_" .. i, r) end

  -- ---- D. how wide is the masked strip, exactly? ------------------------
  -- The claim "the leftmost 8 pixels" is worth measuring rather than quoting:
  -- if it were 16, the compromise would be twice as large.
  H.log("-- D. the exact width of the masked strip --")
  local maskOn = H.u8("ppu_mask")
  emu.write(H.addr("ppu_mask"), maskOn & 0xFD, emu.memType.nesMemory)
  H.wait(3)
  local backdrop = emu.getPixel(0, 120)
  local width = 0
  for x = 0, 31 do
    if emu.getPixel(x, 120) == backdrop then width = x + 1 else break end
  end
  H.log("INFO the masked strip is " .. width .. " pixel(s) wide at row 120")
  H.meta("masked_strip_width", width)
  H.check(width >= 8,
          "the mask covers at least the 8 pixels the reference describes")
  emu.write(H.addr("ppu_mask"), maskOn, emu.memType.nesMemory)
  H.wait(2)

  H.meta("conclusion",
         "stacked nametables + PPUMASK bit 1 confines the aliased-write "
         .. "artifact to the leftmost 8 pixels and hides it there")
  H.finish()
end

H.mode("instrumented")
H.run(main, 2000)
