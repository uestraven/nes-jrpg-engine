-- Qualify the compiled PLAYER SPRITE SET as the engine actually renders it:
-- the four facings, the three poses, the OAM tile indices, the quadrant
-- geometry, the installed sprite palette and the absence of any runtime
-- mirroring.
--
--   python3 -I tools/container/run.py --script qualify_world_sprites.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 900
--
-- Execution mode: AUTHENTIC, and it has to be. The subject is what reaches
-- OAM and the PPU palette when a human presses a direction, so every facing
-- change here is a controller press through emu.setInput and nothing is
-- written to emulated memory. An instrumented run could poke `player_dir`
-- and read OAM, but it would then be evidence about a state the input path
-- might never produce -- which is precisely the distinction section 4 of
-- REFERENCE_EMULATOR.md draws.
--
-- WHY THIS IS NOT PART OF qualify_world_player.lua. That script qualifies
-- MOVEMENT: the step length, the pixel rate, collision, the viewport. This
-- one qualifies ARTWORK REACHING THE SCREEN, which is a different claim with
-- a different oracle -- the compiled frame table and the compiled palette,
-- read out of the ROM through the window the engine itself reads them
-- through. Keeping them apart means a sprite-set change cannot be reported
-- as a movement regression, or the reverse.
--
-- NOTHING HERE IS SPECIFIC TO ANY PARTICULAR ARTWORK. Every expectation is
-- derived from `player_frame_tile` and `player_sprite_palette` as compiled
-- into the ROM under test, so this script qualifies whichever sprite set the
-- resource root supplied. A game-owned test is what compares those compiled
-- tables against a particular approved asset.

local DIR_DOWN, DIR_UP, DIR_LEFT, DIR_RIGHT = 0, 1, 2, 3
local DIR_NAME = { [DIR_DOWN] = "down", [DIR_UP] = "up",
                   [DIR_LEFT] = "left", [DIR_RIGHT] = "right" }
local BUTTON_FOR = { [DIR_DOWN] = "down", [DIR_UP] = "up",
                     [DIR_LEFT] = "left", [DIR_RIGHT] = "right" }
local OPPOSITE = { [DIR_DOWN] = DIR_UP, [DIR_UP] = DIR_DOWN,
                   [DIR_LEFT] = DIR_RIGHT, [DIR_RIGHT] = DIR_LEFT }

local POSES = 3
local FRAMES = 12
local QUADRANTS = 4
local STEP_FRAMES = ARGS.step_frames or 16
local WALK_FRAMES = ARGS.walk_frames or 8
-- Which map to take the four-direction evidence on. A map whose spawn has an
-- open neighbour in every direction is needed, and the boot map need not be
-- one: the village's eastern neighbour is a building. Passed in rather than
-- discovered, and then CHECKED below, because a wrong value must fail loudly
-- rather than quietly qualify three directions out of four.
local WALK_MAP = ARGS.walk_map or 2
local SCROLL_MAP = ARGS.scroll_map or 4
local NPC_MAP = ARGS.npc_map or 1

local function hold(buttons, frames)
  H.holdMany(buttons, frames or 0)
end

local function release(frames)
  H.holdMany({}, frames or 0)
end

-- --------------------------------------------------------------- the ROM
-- The compiled tables, read through window A exactly as the engine reads
-- them. `player_frame_tile` and `player_sprite_palette` live in PRG bank 0,
-- which `world_configure_banks` maps into window A for the whole scene, so a
-- plain CPU read is the engine's own access path and not a shortcut.
local function frameTile(index)
  return H.cpu8(H.addr("player_frame_tile") + index)
end

local function romPalette()
  local out = {}
  for i = 0, 3 do
    out[#out + 1] = H.cpu8(H.addr("player_sprite_palette") + i)
  end
  return out
end

-- One OAM entry: the hardware's four bytes.
local function oamEntry(slot)
  local at = slot * 4
  return {
    y = H.oam8(at),                 -- TRUE Y minus one; the PPU's convention
    tile = H.oam8(at + 1),
    attr = H.oam8(at + 2),
    x = H.oam8(at + 3),
  }
end

-- The player's four quadrants. draw_player is the FIRST producer of the
-- frame -- world_main runs ms_begin, draw_player, ent_draw_all, ms_end -- so
-- when the player is on screen it owns OAM slots 0 to 3, in the order the
-- quadrant loop emits them: top-left, top-right, bottom-left, bottom-right.
local function playerQuadrants()
  local out = {}
  for q = 0, QUADRANTS - 1 do out[#out + 1] = oamEntry(q) end
  return out
end

local function describe(quads)
  local parts = {}
  for _, q in ipairs(quads) do
    parts[#parts + 1] = string.format("t%d@(%d,%d)a%02X",
                                      q.tile, q.x, q.y, q.attr)
  end
  return table.concat(parts, " ")
end

-- ------------------------------------------------------ the compiled table
local function qualifyFrameTable()
  H.log("-- the compiled frame table --")
  local bases, bad = {}, 0
  for i = 0, FRAMES - 1 do
    bases[i] = frameTile(i)
    if bases[i] ~= i * QUADRANTS then bad = bad + 1 end
  end
  H.checkEq(bad, 0,
            "all " .. FRAMES .. " frames start at 4 * index, so the twelve "
            .. "frames occupy native tiles 0-" .. (FRAMES * QUADRANTS - 1)
            .. " with no gap and no overlap")
  local seen = {}
  for i = 0, FRAMES - 1 do
    for q = 0, QUADRANTS - 1 do
      local t = bases[i] + q
      H.check(seen[t] == nil,
              "native tile " .. t .. " belongs to exactly one frame")
      seen[t] = i
    end
  end
  local list = {}
  for i = 0, FRAMES - 1 do list[#list + 1] = bases[i] end
  H.meta("frame_tile_table", table.concat(list, ","))
  H.log("INFO player_frame_tile = " .. table.concat(list, ","))
  return bases
end

-- --------------------------------------------------------- the palette
-- The installed palette must equal the compiled one. It is read from the PPU
-- rather than from the shadow, because the shadow being right while the
-- register is wrong is the exact failure M2-D shipped past a passing
-- qualification: "the ppu_mask shadow is not proof that a frame has
-- rendered", and the same reasoning applies to a palette byte.
--
-- Entry 0 is compared against the BACKDROP, not against the table: $3F10 is a
-- mirror of $3F00 on the hardware, so what is readable there is whatever the
-- background backdrop holds. The engine writes the same value deliberately so
-- the two cannot disagree, and that is what is checked.
local function qualifyPalette(where)
  local rom = romPalette()
  local got = {}
  for i = 0, 3 do got[#got + 1] = H.ppu8(0x3F10 + i) & 0x3F end
  local backdrop = H.ppu8(0x3F00) & 0x3F

  H.checkEq(got[1], backdrop,
            where .. ": sprite palette entry 0 reads $"
            .. string.format("%02X", got[1])
            .. ", the same as the background backdrop, as $3F10 mirrors "
            .. "$3F00")
  H.checkEq(rom[1], backdrop,
            where .. ": and the compiled entry 0 is that same value, so the "
            .. "mirror can never disagree with the table")
  local bad = 0
  for i = 2, 4 do
    if got[i] ~= (rom[i] & 0x3F) then bad = bad + 1 end
  end
  H.checkEq(bad, 0,
            where .. ": sprite palette 0 entries 1-3 are $"
            .. string.format("%02X $%02X $%02X", got[2], got[3], got[4])
            .. ", byte-for-byte the compiled player_sprite_palette")
  H.meta("sprite_palette_" .. where,
         string.format("%02X,%02X,%02X,%02X", got[1], got[2], got[3], got[4]))
end

-- ------------------------------------------------------ quadrant geometry
-- Four 8x8 sprites forming one 16x16 character. The check is deliberately
-- about PLACEMENT and not merely about presence: a quadrant at the wrong
-- offset still draws the right artwork, in the wrong place, and the nametable
-- oracle that M2-D relied on could not have seen it.
local function qualifyQuadrants(quads, label)
  local ok = true
  local function eq(got, want, what)
    if got ~= want then
      ok = false
      H.log(string.format("GEOM %s: %s is %d, expected %d",
                          label, what, got, want))
    end
  end
  eq(quads[2].x, (quads[1].x + 8) & 0xFF, "top-right X")
  eq(quads[3].x, quads[1].x, "bottom-left X")
  eq(quads[4].x, (quads[1].x + 8) & 0xFF, "bottom-right X")
  eq(quads[2].y, quads[1].y, "top-right Y")
  eq(quads[3].y, (quads[1].y + 8) & 0xFF, "bottom-left Y")
  eq(quads[4].y, (quads[1].y + 8) & 0xFF, "bottom-right Y")
  H.check(ok, label .. ": the four quadrants form one 16x16 block at ("
              .. quads[1].x .. "," .. quads[1].y .. ")")
  return ok
end

-- Palette 0, drawn in front of the background, and NEITHER flip bit set. The
-- left and right artwork is authored explicitly; a mirrored sprite would
-- render a plausible character with its features on the wrong side, which is
-- exactly the kind of defect a tile-index oracle cannot see.
local function qualifyAttributes(quads, label)
  local bad = 0
  for i, q in ipairs(quads) do
    if q.attr ~= 0 then
      bad = bad + 1
      H.log(string.format("ATTR %s: quadrant %d attribute $%02X", label, i,
                          q.attr))
    end
  end
  H.checkEq(bad, 0,
            label .. ": every quadrant uses sprite palette 0, draws in front "
            .. "of the background, and has both flip bits CLEAR -- no runtime "
            .. "mirroring")
end

local function qualifyTiles(quads, base, label)
  local bad = 0
  for i, q in ipairs(quads) do
    if q.tile ~= base + (i - 1) then bad = bad + 1 end
  end
  H.checkEq(bad, 0,
            label .. ": native tiles " .. base .. "-" .. (base + 3)
            .. " in quadrant order TL TR BL BR (" .. describe(quads) .. ")")
end

-- Does OAM carry exactly the frame a given (facing, pose) selects?
local function tilesMatch(quads, base)
  if base == nil then return false end
  for i, q in ipairs(quads) do
    if q.tile ~= base + (i - 1) then return false end
  end
  return true
end

-- THE ONE-FRAME OAM LAG, and why the comparison is written around it rather
-- than against it. `player_pose` is the value the main thread has just
-- computed; OAM holds what the LAST vertical blank's DMA transferred, which
-- is the pose computed on the frame before. H.wait(1) returns at a frame
-- boundary, so a naive same-frame comparison disagrees on exactly the frames
-- where the pose changed -- measured on the ENGINE'S OWN sprite set, 3 frames
-- of every 16-frame step, which is one per pose boundary. That is unchanged
-- engine behaviour, already recorded for the battle party sprites, and not
-- something this script may assert away.
--
-- So each sample is classified against the state held on THIS frame and on
-- the PREVIOUS one, and what is asserted is that nothing matches NEITHER.
-- A frame drawing some third facing's artwork would land in `neither` and
-- fail; widening the check to "any valid frame" would not catch that.
local function classifySample(quads, bases, now, before)
  if tilesMatch(quads, bases[now.dir * POSES + now.pose]) then
    return "current"
  end
  if before and tilesMatch(quads, bases[before.dir * POSES + before.pose]) then
    return "lagged"
  end
  return "neither"
end

-- --------------------------------------------------------------- the maps
local function gotoMap(id, limit)
  for _ = 1, (limit or 8) do
    if H.u8("demo_map") == id then return true end
    H.selectMap()
    H.wait(4)
  end
  return H.u8("demo_map") == id
end

-- ------------------------------------------------- standing, all four ways
-- A refused step still turns the player: player_try_step assigns player_dir
-- before any collision test. So the standing frame can be qualified for every
-- facing whether or not the ground ahead is walkable, and a direction that
-- cannot be walked is reported rather than skipped.
local function qualifyStanding(bases)
  H.log("-- standing pose, all four orientations --")
  for _, dir in ipairs({ DIR_DOWN, DIR_UP, DIR_LEFT, DIR_RIGHT }) do
    local name = DIR_NAME[dir]
    -- Turn without travelling: one frame of input turns the player, and if
    -- the step begins it is allowed to finish so the sample is a settled one.
    for _ = 1, 10 do
      hold({ BUTTON_FOR[dir] }, 1)
      if H.u8("player_dir") == dir then break end
    end
    release()
    H.wait(STEP_FRAMES + 2)

    H.checkEq(H.u8("player_dir"), dir, "facing " .. name)
    H.checkEq(H.u8("player_step"), 0, "facing " .. name .. ": at rest")
    H.checkEq(H.u8("player_pose"), 0,
              "facing " .. name .. ": the STANDING pose is selected when "
              .. "movement stops")

    local quads = playerQuadrants()
    local base = bases[dir * POSES]
    qualifyTiles(quads, base, "standing " .. name)
    qualifyAttributes(quads, "standing " .. name)
    qualifyQuadrants(quads, "standing " .. name)
    H.meta("standing_" .. name .. "_tiles", describe(quads))
    H.screenshot("celestina-standing-" .. name)
  end
end

-- -------------------------------------------------- walking, all four ways
local function qualifyWalking(bases)
  H.log("-- walking poses, all four orientations --")
  local walked = 0
  for _, dir in ipairs({ DIR_DOWN, DIR_UP, DIR_LEFT, DIR_RIGHT }) do
    local name = DIR_NAME[dir]
    release(2)
    local x0, y0 = H.u8("player_mt_x"), H.u8("player_mt_y")

    -- `before` is maintained from HERE, not from the first frame of the
    -- step, because the step's first sample needs a predecessor: OAM on that
    -- frame still holds the standing frame of the facing the player had
    -- before the turn, which is the DMA lag and not a wrong frame. Captured
    -- before each `hold` so it is always the state one frame earlier.
    local started, before = false, nil
    for _ = 1, 10 do
      before = { pose = H.u8("player_pose"), dir = H.u8("player_dir") }
      hold({ BUTTON_FOR[dir] }, 1)
      if H.u8("player_step") ~= 0 then started = true; break end
    end
    release()

    if not started then
      H.check(false, "a step began when " .. name .. " was pressed on map "
                     .. H.u8("demo_map") .. " at (" .. x0 .. "," .. y0 .. ")")
      H.wait(STEP_FRAMES)
    else
      walked = walked + 1
      -- Sample every frame of the step: the poses seen, whether the facing
      -- held, whether the tiles tracked the pose, and whether the geometry
      -- stayed a 16x16 block as the pose changed.
      local poseSeen, dirBad, geomBad = {}, 0, 0
      local tally = { current = 0, lagged = 0, neither = 0 }
      local shotTaken = false
      for frame = 1, STEP_FRAMES do
        local now = { pose = H.u8("player_pose"), dir = H.u8("player_dir") }
        poseSeen[now.pose] = (poseSeen[now.pose] or 0) + 1
        if now.dir ~= dir then dirBad = dirBad + 1 end
        local quads = playerQuadrants()
        local verdict = classifySample(quads, bases, now, before)
        tally[verdict] = tally[verdict] + 1
        if verdict == "neither" then
          H.log(string.format("TILE %s frame %d: %s, facing %d pose %d",
                              name, frame, describe(quads), now.dir, now.pose))
        end
        if quads[2].x ~= ((quads[1].x + 8) & 0xFF)
            or quads[3].y ~= ((quads[1].y + 8) & 0xFF) then
          geomBad = geomBad + 1
        end
        if not shotTaken and now.pose ~= 0 then
          H.screenshot("celestina-walking-" .. name)
          shotTaken = true
        end
        before = now
        if frame < STEP_FRAMES then H.wait(1) end
      end

      H.checkEq(dirBad, 0,
                "walking " .. name .. ": the facing held for the whole step, "
                .. "so no frame drew another direction's artwork")
      H.checkEq(tally.neither, 0,
                "walking " .. name .. ": every frame's four OAM tiles are the "
                .. "compiled frame for the facing and pose the engine held on "
                .. "that frame or the one before -- never any other frame ("
                .. tally.current .. " current, " .. tally.lagged
                .. " lagged by the OAM DMA)")
      H.meta("walking_" .. name .. "_oam_phase",
             tally.current .. "/" .. tally.lagged .. "/" .. tally.neither)
      H.checkEq(geomBad, 0,
                "walking " .. name .. ": the quadrants stayed a 16x16 block "
                .. "across every pose change -- stable alignment")
      H.check((poseSeen[1] or 0) > 0 and (poseSeen[2] or 0) > 0,
              "walking " .. name .. ": BOTH walking poses were drawn during "
              .. "one step (step_a " .. (poseSeen[1] or 0) .. " frames, "
              .. "step_b " .. (poseSeen[2] or 0) .. " frames)")
      H.check(shotTaken, "walking " .. name .. ": a walking frame was captured")
      H.meta("walking_" .. name .. "_pose_frames",
             (poseSeen[0] or 0) .. "/" .. (poseSeen[1] or 0) .. "/"
             .. (poseSeen[2] or 0))

      -- Step back the way we came. The tile behind is walkable BY
      -- CONSTRUCTION -- we were standing on it a step ago -- which is the
      -- only safe way to return without assuming anything about terrain.
      local back = OPPOSITE[dir]
      for _ = 1, 10 do
        hold({ BUTTON_FOR[back] }, 1)
        if H.u8("player_step") ~= 0 then break end
      end
      release()
      H.wait(STEP_FRAMES + 2)
      H.checkEq(H.u8("player_mt_x") .. "," .. H.u8("player_mt_y"),
                x0 .. "," .. y0,
                "walking " .. name .. ": returned to (" .. x0 .. "," .. y0
                .. ") for the next direction")
    end
  end
  H.checkEq(walked, 4, "all four directions were walked, not merely faced")
end

-- ------------------------------------- stand -> walk -> stand transitions
local function qualifyPoseTransitions(bases)
  H.log("-- standing to walking and back --")
  release(STEP_FRAMES + 2)
  H.checkEq(H.u8("player_pose"), 0, "at rest in the standing pose")
  local dir = H.u8("player_dir")
  local standing = bases[dir * POSES]
  H.checkEq(H.oam8(1), standing,
            "the standing frame is on screen before the walk begins")

  -- Hold for four steps: the pose must leave 0 on the first moving frame and
  -- must never return to 0 while a step is in progress.
  local zeroWhileMoving, poseSeen = 0, {}
  hold({ BUTTON_FOR[dir] })
  for _ = 1, STEP_FRAMES * 4 do
    H.wait(1)
    local pose, step = H.u8("player_pose"), H.u8("player_step")
    poseSeen[pose] = (poseSeen[pose] or 0) + 1
    if step ~= 0 and pose == 0 then zeroWhileMoving = zeroWhileMoving + 1 end
  end
  release()
  H.checkEq(zeroWhileMoving, 0,
            "the standing pose was never drawn while a step was in progress, "
            .. "across " .. (STEP_FRAMES * 4) .. " frames of continuous "
            .. "movement")
  H.check((poseSeen[1] or 0) > 0 and (poseSeen[2] or 0) > 0,
          "both walking poses alternated across the continuous walk (step_a "
          .. (poseSeen[1] or 0) .. ", step_b " .. (poseSeen[2] or 0) .. ")")
  -- The cadence is nominal rather than exact: 008-C.1 and M1-D.4-A both
  -- record that a frame boundary can fall inside the main loop's work, so
  -- the run lengths are checked for BALANCE rather than for an exact
  -- WALK_FRAMES, which is the previously accepted asymmetry.
  local a, b = poseSeen[1] or 0, poseSeen[2] or 0
  local skew = (a > b) and (a - b) or (b - a)
  H.check(skew <= WALK_FRAMES,
          "the two walking poses are drawn in comparable measure (skew "
          .. skew .. " frames over " .. (a + b) .. "), the accepted "
          .. "frame-boundary asymmetry and nothing larger")

  H.wait(STEP_FRAMES + 2)
  H.checkEq(H.u8("player_step"), 0, "the walk has come to rest")
  H.checkEq(H.u8("player_pose"), 0,
            "the standing pose is restored when movement stops")
  H.checkEq(H.oam8(1), bases[H.u8("player_dir") * POSES],
            "and the standing frame is what OAM carries")
end

-- --------------------------------------------- NPCs and the sprite budget
-- NPCs draw from the SAME compiled frame table and the SAME sprite palette --
-- there is one sprite set, and entity.s reads player_frame_tile as well. So
-- this is not a check that NPCs are unaffected; it is a check that they are
-- rendered by the same artwork, correctly, and that the player is still
-- distinguishable in OAM beside them.
local function qualifyNpcs(bases)
  H.log("-- NPC coexistence and the sprite budget --")
  H.check(gotoMap(NPC_MAP), "reached map " .. NPC_MAP .. " for NPC evidence")
  H.wait(30)
  release(2)

  local npcs = H.u8("map_npc_count")
  H.check(npcs > 0, "the map authors " .. npcs .. " NPCs")
  H.checkEq(H.u8("ent_count"), npcs,
            "all " .. npcs .. " are instantiated, which is the supported "
            .. "instantiate-all activation policy")

  local live = 0
  for slot = 0, 63 do
    if H.oam8(slot * 4) < 0xEF then live = live + 1 end
  end
  H.check(live >= 8,
          live .. " live OAM entries: the player's four quadrants plus at "
          .. "least one NPC's, so the two coexist")
  H.check(live <= 64, "within the 64-sprite hardware limit")
  H.meta("npc_map_live_sprites", live)

  -- Sprites covering each scanline, from real OAM after the DMA. Eight is the
  -- hardware's per-scanline limit and the ninth is dropped.
  local peak = 0
  for line = 0, 239 do
    local n = 0
    for slot = 0, 63 do
      local y = H.oam8(slot * 4)
      if y < 0xEF and line >= y + 1 and line <= y + 8 then n = n + 1 end
    end
    if n > peak then peak = n end
  end
  H.check(peak <= 8,
          "peak " .. peak .. " sprites on a scanline, within the hardware's "
          .. "eight -- no scanline-limit regression")
  H.meta("npc_map_peak_per_scanline", peak)

  local quads = playerQuadrants()
  qualifyTiles(quads, bases[H.u8("player_dir") * POSES + H.u8("player_pose")],
               "beside NPCs")
  qualifyAttributes(quads, "beside NPCs")
  qualifyPalette("with_npcs")
  H.screenshot("celestina-with-npcs")
end

-- ------------------------------------------- a continuous-movement sequence
-- CH001-D section 9 asks for "a continuous movement recording or captured
-- frame sequence". A still cannot show a walk cycle, and this harness has no
-- video encoder, so what is captured is the frame sequence itself: every
-- frame of two consecutive steps, in order, so the poses can be flipped
-- through. The pose and the facing are logged beside each capture, because a
-- sequence of images with no state beside it cannot be checked against
-- anything.
local function captureSequence(bases, dir, count)
  local name = DIR_NAME[dir]
  release(2)
  local x0, y0 = H.u8("player_mt_x"), H.u8("player_mt_y")
  local n, poseSeen = 0, {}
  hold({ BUTTON_FOR[dir] })
  for i = 1, count do
    H.wait(1)
    local pose, d = H.u8("player_pose"), H.u8("player_dir")
    poseSeen[pose] = (poseSeen[pose] or 0) + 1
    H.screenshot(string.format("celestina-seq-%s-%02d", name, i - 1))
    n = n + 1
    H.log(string.format("SEQ %s frame %02d: facing %d pose %d tile %d",
                        name, i - 1, d, pose,
                        bases[d * POSES + pose] or -1))
  end
  release(STEP_FRAMES + 2)
  local x1, y1 = H.u8("player_mt_x"), H.u8("player_mt_y")
  H.checkEq(n, count,
            "captured a " .. count .. "-frame sequence of continuous "
            .. name .. "ward movement")
  -- A SEQUENCE OF A STATIONARY PLAYER WOULD SATISFY THE COUNT. The point of
  -- the sequence is continuous movement, so the movement is asserted: a
  -- blocked direction must fail here rather than ship 32 identical frames
  -- labelled as a walk cycle.
  H.check(x1 ~= x0 or y1 ~= y0,
          "the player actually travelled during the sequence, from ("
          .. x0 .. "," .. y0 .. ") to (" .. x1 .. "," .. y1 .. ")")
  H.check((poseSeen[1] or 0) > 0 and (poseSeen[2] or 0) > 0,
          "and both walking poses appear in the captured frames (step_a "
          .. (poseSeen[1] or 0) .. ", step_b " .. (poseSeen[2] or 0) .. ")")
  H.meta("sequence_frames", count)
  H.meta("sequence_travel", x0 .. "," .. y0 .. " -> " .. x1 .. "," .. y1)
end

-- ------------------------------------------- representative environments
-- One capture per authored environment, so the artwork can be judged against
-- every background palette the demonstration content actually uses rather
-- than against one.
local function captureEnvironments()
  H.log("-- representative environments --")
  local start = H.u8("demo_map")
  local seen = {}
  for _ = 1, 8 do
    local id = H.u8("demo_map")
    if seen[id] then break end
    seen[id] = true
    release(2)
    H.wait(20)
    H.screenshot(string.format("celestina-environment-%d", id))
    -- Celestina must be on screen and correct in EVERY one of them, not
    -- merely present somewhere in the capture set.
    local quads = playerQuadrants()
    qualifyAttributes(quads, "environment " .. id)
    qualifyQuadrants(quads, "environment " .. id)
    H.selectMap()
    H.wait(4)
  end
  local n = 0
  for _ in pairs(seen) do n = n + 1 end
  H.check(n >= 4,
          n .. " distinct environments captured with the player drawn "
          .. "correctly in each")
  H.meta("environments_captured", n)
  H.meta("environment_tour_start", start)
end

-- ------------------------------------------------------- camera tracking
local function qualifyCamera(bases)
  H.log("-- camera tracking and screen boundaries --")
  H.check(gotoMap(SCROLL_MAP),
          "reached map " .. SCROLL_MAP .. " for camera evidence")
  H.wait(30)
  release(2)

  local cx0, cy0 = H.u16("cam_x"), H.u16("cam_y")
  local offBad = 0
  local tally = { current = 0, lagged = 0, neither = 0 }
  -- Seeded from the settled state before the walk, for the reason the
  -- walking loop seeds its own: the first sample's predecessor is the frame
  -- before the hold, not nothing.
  local before = { pose = H.u8("player_pose"), dir = H.u8("player_dir") }
  hold({ "right" })
  for _ = 1, STEP_FRAMES * 6 do
    H.wait(1)
    local quads = playerQuadrants()
    -- The camera follows the player, so the player's screen position stays
    -- inside the viewport throughout. A quadrant at X >= 249 would be the
    -- clipped-and-dropped case, which must not happen mid-screen.
    if quads[1].x > 248 or quads[1].y > 238 then offBad = offBad + 1 end
    local now = { pose = H.u8("player_pose"), dir = H.u8("player_dir") }
    local verdict = classifySample(quads, bases, now, before)
    tally[verdict] = tally[verdict] + 1
    before = now
  end
  release(STEP_FRAMES + 2)
  local cx1 = H.u16("cam_x")

  H.check(cx1 > cx0,
          "the camera advanced from " .. cx0 .. " to " .. cx1
          .. " while the player walked east")
  H.checkEq(offBad, 0,
            "the player stayed inside the viewport for every frame of the "
            .. "scroll -- no quadrant reached the clipping threshold")
  H.checkEq(tally.neither, 0,
            "and the artwork tracked facing and pose throughout the scroll ("
            .. tally.current .. " current, " .. tally.lagged .. " lagged)")
  H.meta("camera_oam_phase",
         tally.current .. "/" .. tally.lagged .. "/" .. tally.neither)
  H.meta("camera_advance", (cx1 - cx0) .. " px, cam_y " .. cy0)
  H.screenshot("celestina-camera-scroll")

  -- Northward until the camera clamps, so the artwork is seen at a screen
  -- boundary as well as mid-screen.
  hold({ "up" })
  for _ = 1, STEP_FRAMES * 8 do H.wait(1) end
  release(STEP_FRAMES + 2)
  local quads = playerQuadrants()
  qualifyQuadrants(quads, "near the screen boundary")
  qualifyAttributes(quads, "near the screen boundary")
  H.meta("boundary_player_screen_y", quads[1].y)
  H.screenshot("celestina-screen-boundary")
end

-- --------------------------------------------------------- hardware state
local function qualifyHardwareState(banksAtStart)
  H.log("-- hardware state --")
  H.checkEq(banksAtStart.prot, H.u8("mmc3_ram_prot"),
            "PRG RAM protection is unchanged at $"
            .. string.format("%02X", H.u8("mmc3_ram_prot")))
  local st = H.state()
  H.check(st["ppu.mask.backgroundEnabled"], "background rendering still on")
  H.check(st["ppu.mask.spritesEnabled"], "sprite rendering still on")
  H.check(st["ppu.control.nmiOnVerticalBlank"], "vblank NMI still enabled")
  H.checkEq(H.u16("missed_count"), 0, "no missed frame deadline")
  H.checkEq(H.u16("demo_errors"), 0, "no rejected engine operation")
  H.checkEq(H.u8("str_failed"), 0, "no refused VRAM operation")
  H.meta("final_missed_count", H.u16("missed_count"))
  H.meta("final_demo_errors", H.u16("demo_errors"))
end

-- ---------------------------------------------------------------- main
local function main()
  H.wait(40)
  local banksAtStart = { prot = H.u8("mmc3_ram_prot") }

  local bases = qualifyFrameTable()
  qualifyPalette("boot_map")
  H.screenshot("celestina-boot-map")

  H.check(gotoMap(WALK_MAP),
          "reached map " .. WALK_MAP .. ", whose spawn has an open neighbour "
          .. "in every direction")
  H.wait(30)
  -- A scene load reinstalls the palettes through fade_colour, so this is the
  -- palette-restoration check that matters: the same bytes after a transition
  -- as before one.
  qualifyPalette("after_transition")

  qualifyStanding(bases)
  qualifyWalking(bases)
  qualifyPoseTransitions(bases)
  captureSequence(bases, DIR_DOWN, STEP_FRAMES * 2)
  captureEnvironments()
  qualifyNpcs(bases)
  qualifyCamera(bases)
  qualifyPalette("after_scrolling")
  qualifyHardwareState(banksAtStart)

  for _, row in ipairs(H.screenRows()) do H.log("SCREEN " .. row) end
  H.finish()
end

H.mode("authentic")
H.run(main, 9000)
