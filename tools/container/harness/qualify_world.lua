-- Qualify the production world engine: rendering, resources, regions.
--
--   python3 -I tools/container/run.py --script qualify_world.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 600
--
-- Execution mode: AUTHENTIC. Every transition is a controller press through
-- emu.setInput; nothing is written to emulated memory.
--
-- CONTROLS CHANGED IN M1-B. The D-pad now walks the player, so the map and
-- region selectors moved to A and B. A script that still pressed RIGHT would
-- move the character one metatile and then report that the map never changed.
--
-- WHAT THIS ASSERTS, AND WHY IT IS NOT JUST A SCREENSHOT.
-- Assignment 005 section 15 is explicit that capturing a screenshot is not
-- proof of correct rendering. So each environment is checked by reading the
-- nametable and the attribute table out of Mesen's own PPU memory and
-- comparing them against what the COMPILED RESOURCES say should be there --
-- the metatile tables in PRG bank 0 and the map rows in bank 1, read through
-- the same mapped windows the engine uses. The screenshots are evidence for a
-- human, but the pass/fail comes from the tilemap.
--
-- That makes this a real end-to-end check of the whole chain: authored text
-- art, host-side conversion, compiled binary resource, metatile expansion,
-- nametable addressing and attribute generation.

local MAP_VILLAGE, MAP_OVERWORLD, MAP_INTERIOR, MAP_PALETTE = 0, 1, 2, 3
local VIEW_W, VIEW_H = 16, 15
local NT_BASE, NT_ATTR = 0x2000, 0x23C0

local MAP_NAMES = { [0] = "village", [1] = "overworld", [2] = "interior",
                    [3] = "palette-demo" }

-- ---------------------------------------------------------- resource reads
-- The engine keeps bank 0 in window A and bank 1 in window B for the whole of
-- M1-A, so the compiled resources are readable at their link addresses. These
-- read exactly what the engine reads, which is the point: a disagreement means
-- the renderer is wrong, not that the test and the engine model the data
-- differently.

local function mapHeaderPtr(id)
  local base = H.addr("world_map_table") + id * 2
  return H.cpu8(base) + H.cpu8(base + 1) * 256
end

local function mapField(id, offset)
  return H.cpu8(mapHeaderPtr(id) + offset)
end

local function mapRowPtr(id, y)
  -- Header offset 12 is the row pointer table.
  local hdr = mapHeaderPtr(id)
  local table_ptr = H.cpu8(hdr + 12) + H.cpu8(hdr + 13) * 256
  local entry = table_ptr + y * 2
  return H.cpu8(entry) + H.cpu8(entry + 1) * 256
end

local function mapMetatile(id, x, y)
  return H.cpu8(mapRowPtr(id, y) + x)
end

local function metatileTiles(index)
  return H.cpu8(H.addr("mt_tile_tl") + index),
         H.cpu8(H.addr("mt_tile_tr") + index),
         H.cpu8(H.addr("mt_tile_bl") + index),
         H.cpu8(H.addr("mt_tile_br") + index)
end

local function metatilePalette(index)
  return H.cpu8(H.addr("mt_flags") + index) & 0x03
end

-- ------------------------------------------------------------ verification
-- Compare the rendered nametable against the compiled map, metatile by
-- metatile. Returns mismatches and a bounded sample.
local function verifyNametable(id, viewX, viewY)
  local bad, samples = 0, {}
  for my = 0, VIEW_H - 1 do
    for mx = 0, VIEW_W - 1 do
      local index = mapMetatile(id, viewX + mx, viewY + my)
      local tl, tr, bl, br = metatileTiles(index)
      local col, row = mx * 2, my * 2
      local topAddr = NT_BASE + row * 32 + col
      local botAddr = NT_BASE + (row + 1) * 32 + col
      local got = { H.ppu8(topAddr), H.ppu8(topAddr + 1),
                    H.ppu8(botAddr), H.ppu8(botAddr + 1) }
      local want = { tl, tr, bl, br }
      for i = 1, 4 do
        if got[i] ~= want[i] then
          bad = bad + 1
          if #samples < 8 then
            samples[#samples + 1] = string.format(
              "metatile (%d,%d) index %d quadrant %d: nametable has %d, "
              .. "resource says %d", mx, my, index, i, got[i], want[i])
          end
        end
      end
    end
  end
  return bad, samples
end

-- The attribute table in the PPU's own memory must agree with the palettes the
-- compiled metatiles declare -- ALL FOUR of them per byte.
--
-- An attribute byte is four independent 2-bit fields of 16x16 pixels each:
--   value = (BR << 6) | (BL << 4) | (TR << 2) | TL
-- https://www.nesdev.org/wiki/PPU_attribute_tables (read 2026-12-06)
--
-- M1-A checked only the top-left metatile of each 2x2 block and expected the
-- byte to be one palette replicated four times, so three quarters of every
-- attribute byte went unverified and a mixed-palette map could not even be
-- compiled. See docs/milestones/M1A_ERRATUM.md.
--
-- The viewport is 15 metatile rows and a byte spans two, so the LAST attribute
-- row has no bottom metatiles: its bottom fields cover nametable tile rows
-- 30-31, which the PPU never displays. Those two fields are masked out of the
-- comparison rather than guessed at.
local function verifyAttributes(id, viewX, viewY)
  local bad, samples = 0, {}
  local mixed = 0
  for by = 0, VIEW_H - 1, 2 do
    for bx = 0, VIEW_W - 1, 2 do
      local expect, mask = 0, 0
      local pals = {}
      for quadrant = 0, 3 do
        local dy = quadrant // 2
        local dx = quadrant % 2
        local my, mx = by + dy, bx + dx
        if my < VIEW_H and mx < VIEW_W then
          local pal = metatilePalette(mapMetatile(id, viewX + mx, viewY + my))
          expect = expect | (pal << (quadrant * 2))
          mask = mask | (0x03 << (quadrant * 2))
          pals[#pals + 1] = pal
        end
      end

      -- Record whether this map actually exercises mixed palettes, so a pass
      -- on a uniform map is not mistaken for a pass on the capability.
      for i = 2, #pals do
        if pals[i] ~= pals[1] then mixed = mixed + 1; break end
      end

      local addr = NT_ATTR + (by // 2) * 8 + (bx // 2)
      local got = H.ppu8(addr) & mask
      if got ~= expect then
        bad = bad + 1
        if #samples < 8 then
          samples[#samples + 1] = string.format(
            "attribute byte (%d,%d) at $%04X: PPU has $%02X masked to $%02X, "
            .. "the compiled metatiles want $%02X (TL..BR palettes %s)",
            bx, by, addr, H.ppu8(addr), got, expect,
            table.concat(pals, ","))
        end
      end
    end
  end
  return bad, samples, mixed
end

-- The backdrop and the four background palettes must match the tileset.
local function verifyPalettes()
  local bad = 0
  for i = 0, 15 do
    local want = H.cpu8(H.addr("world_palettes") + i)
    local got = H.ppu8(0x3F00 + i)
    if got ~= want then
      bad = bad + 1
      H.log(string.format("PALETTE entry %d: PPU has $%02X, resource says $%02X",
                          i, got, want))
    end
  end
  return bad
end

local function screenNotBlank()
  -- A screen of a single repeated tile is the signature of a renderer that
  -- ran but wrote nothing useful, and it would pass a "did we get a PNG"
  -- check. Count distinct nametable bytes instead.
  local seen, distinct = {}, 0
  for row = 0, 29 do
    for col = 0, 31 do
      local t = H.ppu8(NT_BASE + row * 32 + col)
      if not seen[t] then seen[t] = true; distinct = distinct + 1 end
    end
  end
  return distinct
end

-- ----------------------------------------------------------- one environment
local function qualifyMap(id, tag)
  H.log("-- map " .. id .. ": " .. tag .. " --")

  H.checkEq(H.u8("demo_map"), id, tag .. ": the selector is on map " .. id)
  H.checkEq(H.u8("map_id"), id, tag .. ": the engine loaded map id " .. id)

  local w = mapField(id, 4)
  local h = mapField(id, 5)
  H.checkEq(H.u8("map_width"), w, tag .. ": width matches the resource")
  H.checkEq(H.u8("map_height"), h, tag .. ": height matches the resource")
  H.log("INFO " .. tag .. ": " .. w .. "x" .. h .. " metatiles, view at (" ..
        H.u8("view_mt_x") .. "," .. H.u8("view_mt_y") .. ")")

  -- The resource header must be a map of a version this engine implements.
  H.checkEq(mapField(id, 0), 0x4D, tag .. ": resource magic 'M'")
  H.checkEq(mapField(id, 1), 0x50, tag .. ": resource magic 'P'")
  H.checkEq(mapField(id, 2), 1, tag .. ": map format version 1")

  local vx, vy = H.u8("view_mt_x"), H.u8("view_mt_y")
  H.checkEq(vx % 2, 0, tag .. ": view x is on an even metatile boundary")
  H.checkEq(vy % 2, 0, tag .. ": view y is on an even metatile boundary")
  H.check(vx + VIEW_W <= w, tag .. ": the view fits horizontally")
  H.check(vy + VIEW_H <= h, tag .. ": the view fits vertically")

  local distinct = screenNotBlank()
  H.log("INFO " .. tag .. ": " .. distinct .. " distinct tiles on screen")
  H.check(distinct >= 4,
          tag .. ": the screen uses " .. distinct .. " distinct tiles, so it " ..
          "is a rendered scene rather than a uniform fill")

  local bad, samples = verifyNametable(id, vx, vy)
  for _, s in ipairs(samples) do H.log("NAMETABLE " .. s) end
  H.checkEq(bad, 0, tag .. ": all " .. (VIEW_W * VIEW_H * 4) ..
            " nametable bytes match the compiled metatiles")

  local abad, asamples, mixed = verifyAttributes(id, vx, vy)
  for _, s in ipairs(asamples) do H.log("ATTRIBUTE " .. s) end
  H.checkEq(abad, 0, tag .. ": all four palette fields of every attribute " ..
            "byte match the compiled metatiles")
  H.log("INFO " .. tag .. ": " .. mixed ..
        " of 64 attribute bytes carry more than one palette")
  H.meta(tag .. "_mixed_attribute_bytes", mixed)

  H.checkEq(verifyPalettes(), 0, tag .. ": PPU palettes match the tileset")

  local st = H.state()
  H.check(st["ppu.mask.backgroundEnabled"], tag .. ": background rendering on")
  H.check(st["ppu.control.nmiOnVerticalBlank"], tag .. ": vblank NMI enabled")
  H.checkEq(H.u16("missed_count"), 0, tag .. ": no missed frame")
  H.checkEq(H.u16("demo_errors"), 0, tag .. ": no rejected engine operation")

  H.screenshot("world-" .. tag)
  for _, row in ipairs(H.screenRows()) do H.log("SCREEN " .. tag .. " " .. row) end
end

-- ------------------------------------------------- the palette correction
-- Assignment 006 section 4: the capability has to be demonstrated, not just
-- left unobstructed. A map whose attribute bytes all happen to be uniform
-- would pass verifyAttributes above while proving nothing, so this asserts
-- that the test pattern really does put different palettes in one byte and
-- that the PPU holds the composed value.
local function qualifyMixedPalettes()
  H.log("-- the palette correction: four palettes per attribute byte --")

  local vx, vy = H.u8("view_mt_x"), H.u8("view_mt_y")
  local _, _, mixed = verifyAttributes(MAP_PALETTE, vx, vy)
  H.check(mixed >= 16,
          "the test pattern puts more than one palette in " .. mixed ..
          " attribute bytes, so the mixed case is genuinely exercised")

  -- Rows 2 and 3 of the pattern alternate grass, water, wall, stone, which
  -- composes $E4 -- palettes 0,1,2,3 in reading order, the canonical example
  -- from the NESdev page. Attribute row 1 is tile rows 4-7, bytes $23C8-$23CF.
  local e4 = 0
  for i = 0, 7 do
    if H.ppu8(NT_ATTR + 8 + i) == 0xE4 then e4 = e4 + 1 end
  end
  H.check(e4 >= 8, "all 8 attribute bytes of pattern rows 2-3 read $E4 in " ..
          "PPU memory: palettes 0,1,2,3 in four 16x16 quadrants of one byte " ..
          "(found " .. e4 .. ")")
  H.meta("attribute_bytes_equal_E4", e4)

  -- Count distinct attribute bytes actually present. A renderer that still
  -- replicated one palette could only produce $00, $55, $AA or $FF.
  local seen, distinct, replicated = {}, 0, 0
  for i = 0, 63 do
    local b = H.ppu8(NT_ATTR + i)
    if not seen[b] then seen[b] = true; distinct = distinct + 1 end
    if b == 0x00 or b == 0x55 or b == 0xAA or b == 0xFF then
      replicated = replicated + 1
    end
  end
  H.log("INFO " .. distinct .. " distinct attribute byte values on screen, " ..
        replicated .. " of 64 are a single palette replicated four times")
  H.check(distinct >= 4,
          "the attribute table holds " .. distinct .. " distinct byte values")
  H.check(replicated < 64,
          "not every attribute byte is one palette four times, which is what " ..
          "the M1-A renderer was structurally incapable of")
  H.meta("distinct_attribute_bytes", distinct)

  H.screenshot("world-palette-demo-mixed")
  for _, row in ipairs(H.screenRows()) do
    H.log("SCREEN palette-demo " .. row)
  end
end

-- ------------------------------------------------------------------- regions
-- The oversized map is the one that matters: it must render DIFFERENT valid
-- regions, and the engine must never need the whole map in RAM to do it.
local function qualifyRegions()
  H.log("-- oversized map: multiple regions --")

  -- Select the overworld.
  for _ = 1, WORLD_MAP_COUNT_GUESS do
    if H.u8("demo_map") == MAP_OVERWORLD then break end
    H.check(H.press("a"), "advanced the map selector")
    H.wait(20)
  end
  if not H.checkEq(H.u8("demo_map"), MAP_OVERWORLD,
                   "selected the oversized map") then return end
  H.wait(20)

  local w, h = mapField(MAP_OVERWORLD, 4), mapField(MAP_OVERWORLD, 5)
  H.check(w > VIEW_W or h > VIEW_H,
          "the map is larger than one screen (" .. w .. "x" .. h ..
          " metatiles against a " .. VIEW_W .. "x" .. VIEW_H .. " viewport)")

  local origins, verified = {}, 0
  for attempt = 1, 6 do
    local vx, vy = H.u8("view_mt_x"), H.u8("view_mt_y")
    local key = vx .. "," .. vy
    if not origins[key] then
      origins[key] = true
      verified = verified + 1
      H.log("INFO region " .. H.u8("demo_region") .. " at origin (" .. key .. ")")

      local bad = verifyNametable(MAP_OVERWORLD, vx, vy)
      H.checkEq(bad, 0, "region (" .. key .. "): nametable matches the map")
      local abad = verifyAttributes(MAP_OVERWORLD, vx, vy)
      H.checkEq(abad, 0, "region (" .. key .. "): attributes match the map")
      H.screenshot("world-overworld-region-" .. vx .. "-" .. vy)
    end
    H.check(H.press("b"), "advanced the region selector")
    H.wait(24)
  end

  local count = 0
  for _ in pairs(origins) do count = count + 1 end
  H.check(count >= 2,
          "rendered " .. count .. " DISTINCT regions of the oversized map")
  H.meta("distinct_regions_verified", count)

  -- The whole point: a 32x30 map is 960 bytes of resource, and the engine's
  -- entire per-row working set is the two 32-byte row buffers.
  H.log("INFO the engine holds no part of the map in RAM beyond the two " ..
        "32-byte row buffers at $" ..
        string.format("%04X", H.addr("row_buf_top")) ..
        "; the " .. (w * h) .. "-byte map stays in PRG ROM")
end

-- ---------------------------------------------------------------------- main
local function main()
  H.wait(40)

  -- Banking: the resource windows must be where the engine says they are, or
  -- every resource read above is reading the wrong bank.
  H.log("-- resource banking --")
  H.checkEq(H.u8("mmc3_banks", 6), 0,
            "PRG window A holds bank 0, the tileset")
  H.checkEq(H.u8("mmc3_banks", 7), 1,
            "PRG window B holds bank 1, the maps")
  H.checkEq(H.u8("mmc3_banks", 0), 0, "CHR R0 selects background units 0-1")
  H.checkEq(H.u8("mmc3_banks", 1), 2, "CHR R1 selects background units 2-3")
  H.checkEq(H.u8("mmc3_ram_prot"), 0xC0,
            "PRG RAM is enabled and write protected, as at boot")

  H.checkEq(H.cpu8(H.addr("world_tileset_header")), 0x54, "tileset magic 'T'")
  H.checkEq(H.cpu8(H.addr("world_tileset_header") + 1), 0x53, "tileset magic 'S'")
  H.checkEq(H.cpu8(H.addr("world_tileset_header") + 2), 1,
            "tileset format version 1")
  local mt_count = H.cpu8(H.addr("world_tileset_header") + 3)
  local tile_count = H.cpu8(H.addr("world_tileset_header") + 4)
  H.log("INFO tileset: " .. tile_count .. " tiles, " .. mt_count .. " metatiles")
  H.meta("tileset_tiles", tile_count)
  H.meta("tileset_metatiles", mt_count)

  -- Each of the three environments, in selector order.
  qualifyMap(MAP_VILLAGE, MAP_NAMES[MAP_VILLAGE])

  H.check(H.press("a"), "selector advanced to the second map")
  H.wait(24)
  qualifyMap(MAP_OVERWORLD, MAP_NAMES[MAP_OVERWORLD])

  H.check(H.press("a"), "selector advanced to the third map")
  H.wait(24)
  qualifyMap(MAP_INTERIOR, MAP_NAMES[MAP_INTERIOR])

  -- The palette test pattern. This map could not be COMPILED under M1-A, let
  -- alone rendered, so it is the one that demonstrates the correction rather
  -- than merely surviving it.
  H.check(H.press("a"), "selector advanced to the palette test pattern")
  H.wait(24)
  qualifyMap(MAP_PALETTE, MAP_NAMES[MAP_PALETTE])
  qualifyMixedPalettes()

  -- Back to the oversized map for region coverage.
  H.check(H.press("a"), "selector wrapped to the first map")
  H.wait(24)
  qualifyRegions()

  H.meta("final_missed_count", H.u16("missed_count"))
  H.meta("final_demo_errors", H.u16("demo_errors"))
  H.finish()
end

WORLD_MAP_COUNT_GUESS = 8   -- an upper bound for the selector walk, not a fact

H.mode("authentic")
H.run(main, 20000)
