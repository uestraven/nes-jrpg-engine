-- Entity collision under the pinned reference emulator. Assignment 011 §8.
--
-- EXECUTION MODE: AUTHENTIC, and forced rather than preferred. §8 requires
-- meaningful contention scenarios where entities genuinely attempt to claim
-- the same tile, so a qualification that poked a slot or injected a position
-- would be testing something no player can cause. Every refusal here happens
-- because the ROM loaded a map and the player walked. No memory write, no
-- injected state, no cheat, no save state.
--
-- WHAT ONLY MESEN CAN ANSWER. The Python emulator models PPU memory and OAM
-- but NOT VIDEO. So it cannot say whether a blocked player is still visibly
-- drawn, whether the NPC that blocked it is on screen at the same time, or
-- whether anything flashed while the two were adjacent. Those come from
-- emu.getScreenBuffer() here.
--
-- SOLIDITY'S ORACLE IS THE AUTHORED JSON, carried in the generated plan.
-- Asking the ROM which of its entities are solid and then checking that
-- those were the ones that blocked would pass whatever the ROM did.
--
-- ROUTES ARE GENERATED, NOT WRITTEN. qualify_world_npcs_data.lua is emitted
-- by tools/gen_npc_itinerary.py from the authored maps, and the collision
-- approach routes start at each map's SPAWN -- valid because selecting a map
-- reloads the scene and load_scene calls player_init.

local PLAN = WORLD_NPC_PLAN

local MAP_NAMES = {}
for id, name in pairs(PLAN.map_names) do MAP_NAMES[tonumber(id)] = name end

local STEP_FRAMES = 16
local ENT_F_ACTIVE = 0x80
local ENT_F_SOLID = 0x40
local ENT_FREE = 0xFF

-- ------------------------------------------------------------------ helpers

local function u16(name)
  return H.u16(name)
end

local function slots()
  local out = {}
  for i = 0, PLAN.ent_max - 1 do
    if H.u8("ent_def", i) ~= ENT_FREE then out[#out + 1] = i end
  end
  return out
end

-- Every ACTIVE SOLID slot -> its metatile, plus the player, which is always
-- solid and deliberately not in the table.
local function solidTiles()
  local out = {}
  for i = 0, PLAN.ent_max - 1 do
    local f = H.u8("ent_flags", i)
    if (f & ENT_F_ACTIVE) ~= 0 and (f & ENT_F_SOLID) ~= 0 then
      out[#out + 1] = { who = i,
                        x = H.u8("ent_mt_x", i), y = H.u8("ent_mt_y", i) }
    end
  end
  out[#out + 1] = { who = "player",
                    x = H.u8("player_mt_x"), y = H.u8("player_mt_y") }
  return out
end

local function sharedTile()
  local live = solidTiles()
  for a = 1, #live do
    for b = a + 1, #live do
      if live[a].x == live[b].x and live[a].y == live[b].y then
        return live[a], live[b]
      end
    end
  end
  return nil
end

local function liveOam()
  local n = 0
  for s = 0, 63 do
    if H.oam8(s * 4) < 0xEF then n = n + 1 end
  end
  return n
end

-- A flat fill means the renderer stopped. Only asked while rendering is on
-- and no scene load is in progress, because a load is legitimately uniform.
local function screenIsFlat()
  local buf = emu.getScreenBuffer()
  local first = buf[1]
  for i = 1, #buf, 16 do
    if buf[i] ~= first then return false end
  end
  return true
end

local function settle()
  for _ = 1, 240 do
    H.wait(1)
    if H.u8("demo_redraw") == 0 and H.u8("fade_level") == 0
       and H.u8("player_step") == 0 then
      return true
    end
  end
  return false
end

local function reachMap(name)
  local trail = {}
  for _ = 1, 12 do
    if MAP_NAMES[H.u8("demo_map")] == name then return true end
    local ok = H.selectMap()
    settle()
    trail[#trail + 1] = tostring(ok) .. ":" .. tostring(H.u8("demo_map"))
  end
  H.check(false, "reachMap(" .. name .. ") trail "
          .. table.concat(trail, " "))
  return MAP_NAMES[H.u8("demo_map")] == name
end

local function at()
  return H.u8("player_mt_x"), H.u8("player_mt_y")
end

-- ONE METATILE, TAPPED, then confirmed against the player's own position.
--
-- A HELD direction starts the next step in the same frame the current one
-- completes -- that is what makes walking continuous -- so holding until the
-- target metatile appears lets a SECOND step into flight before the release,
-- and the player ends one tile past the target. The first version of this
-- harness did exactly that and desynchronised every route after the first
-- leg: it reported "stuck at (8,5) heading for (8,5)", which is the player
-- standing on a tile it had already overshot.
--
-- Tapping for STEP_FRAMES - 4 and then waiting for player_step to clear is
-- the pattern qualify_world_npcs.lua already uses, for the same reason.
local function tapStep(dir)
  for _ = 1, STEP_FRAMES - 4 do H.hold(dir, 1) end
  H.release(1)
  for _ = 1, STEP_FRAMES + 8 do
    H.wait(1)
    if H.u8("player_step") == 0 then break end
  end
  H.wait(2)
end

local function stepTo(tx, ty)
  local x, y = at()
  if x == tx and y == ty then return true end
  local dir
  if tx == x + 1 and ty == y then dir = "right"
  elseif tx == x - 1 and ty == y then dir = "left"
  elseif ty == y + 1 and tx == x then dir = "down"
  elseif ty == y - 1 and tx == x then dir = "up"
  else return false end
  -- A few attempts, because a pacer may be standing in the way this frame
  -- and will have moved on by the next.
  for _ = 1, 5 do
    tapStep(dir)
    local nx, ny = at()
    if nx == tx and ny == ty then return true end
    if nx ~= x or ny ~= y then return false end   -- went somewhere else
  end
  return false
end

local function walkPath(path, label)
  for _, tile in ipairs(path) do
    if not stepTo(tile[1], tile[2]) then
      local x, y = at()
      H.check(false, label .. ": stuck at (" .. x .. "," .. y ..
              ") heading for (" .. tile[1] .. "," .. tile[2] .. ")")
      return false
    end
    if sharedTile() then
      H.check(false, label .. ": two solid entities shared a metatile "
              .. "while walking")
      return false
    end
  end
  return true
end

-- ------------------------------------------------------- the per-map checks

-- Solidity, checked against the AUTHORED plan rather than against the ROM's
-- own flags interpreted twice.
local function checkSolidity(name, entry)
  local want = entry.solid_count
  local got = 0
  for _, i in ipairs(slots()) do
    if (H.u8("ent_flags", i) & ENT_F_SOLID) ~= 0 then got = got + 1 end
  end
  H.checkEq(got, want,
            "collision: " .. name .. " has " .. want ..
            " solid NPCs resident, as authored")

  -- And each individual slot's solidity must match its authored record.
  for _, i in ipairs(slots()) do
    local d = H.u8("ent_def", i)
    local authored = entry.solid[tostring(d)]
    if authored ~= nil then
      local isSolid = (H.u8("ent_flags", i) & ENT_F_SOLID) ~= 0
      H.checkEq(isSolid, authored,
                "collision: " .. name .. " slot " .. i .. " (NPC " .. d
                .. ") solidity matches its authored flag")
    end
  end
end

-- The player walks into a SOLID stationary NPC and must be refused.
local function checkSolidRefusal(name, plan)
  if plan == nil or plan.solid == nil then return end
  local t = plan.solid
  H.check(walkPath(t.path, "collision: " .. name .. " approach"),
          "collision: " .. name .. " reached the tile beside NPC " .. t.npc)
  local sx, sy = at()
  H.checkEq(sx, t.stand[1], "collision: " .. name .. " standing x")
  H.checkEq(sy, t.stand[2], "collision: " .. name .. " standing y")

  local beforeBlk = u16("occ_player_blk")
  local beforeAll = u16("player_blocked")

  -- HOLD into the NPC. While blocked the step never starts, so
  -- start_step_if_idle re-queries every frame -- the sustained case §3 asks
  -- to be qualified explicitly.
  local flat, partial = 0, 0
  local oamSeen = {}
  for _ = 1, 120 do
    H.hold(t.push, 1)
    local x, y = at()
    if x ~= sx or y ~= sy then
      H.check(false, "collision: " .. name ..
              " ENTERED the solid NPC's tile at (" .. x .. "," .. y .. ")")
      break
    end
    if H.u8("player_step") ~= 0 or H.u8("player_off_x") ~= 0
       or H.u8("player_off_y") ~= 0 then
      partial = partial + 1
    end
    if H.u8("demo_redraw") == 0 and screenIsFlat() then flat = flat + 1 end
    oamSeen[#oamSeen + 1] = liveOam()
  end
  H.release(2)

  local x, y = at()
  H.checkEq(x, t.stand[1],
            "collision: " .. name .. " did not move into the solid NPC (x)")
  H.checkEq(y, t.stand[2],
            "collision: " .. name .. " did not move into the solid NPC (y)")
  H.checkEq(partial, 0,
            "collision: " .. name .. " a refused step left no partial "
            .. "movement in 120 frames")
  H.checkEq(flat, 0,
            "collision: " .. name .. " no flat-fill frame while blocked "
            .. "(ACTUAL VIDEO, not a shadow buffer)")
  H.check(u16("occ_player_blk") > beforeBlk,
          "collision: " .. name .. " the refusal was counted as OCCUPANCY, "
          .. "not terrain")
  H.check(u16("player_blocked") > beforeAll,
          "collision: " .. name .. " the refusal was counted as a block")

  -- THE PLAYER AND THE NPC ARE BOTH DRAWN while adjacent. A blocked player
  -- that stopped being composed would look identical in the counters.
  local minOam = 64
  for _, n in ipairs(oamSeen) do if n < minOam then minOam = n end end
  H.check(minOam >= 8,
          "collision: " .. name .. " at least two metasprites stayed live "
          .. "in OAM while the player was blocked (worst frame " .. minOam
          .. " sprites)")

  -- MOVEMENT RESUMES WITH NO RE-PRESS. The button is still held; only the
  -- direction changes.
  --
  -- THE ESCAPE DIRECTION IS GENERATED, NOT THE OPPOSITE OF `push`. Taking
  -- the opposite fails on the village, where the player stands at (3,0) and
  -- "up" is off the top of the map -- a TERRAIN refusal, reported as the
  -- input path being stuck. Two checks failed that way before the plan
  -- started carrying a walkable neighbour.
  local away = t.escape
  if away == nil then
    H.check(false, "collision: " .. name .. " the plan carries no walkable "
            .. "escape direction, so resumption cannot be tested")
  else
    local moved = false
    for _ = 1, STEP_FRAMES * 3 do
      H.hold(away, 1)
      local nx, ny = at()
      if nx ~= sx or ny ~= sy then moved = true break end
    end
    H.release(2)
    H.check(moved,
            "collision: " .. name .. " movement resumed under a HELD button "
            .. "after the refusal, with no release and re-press (escaped "
            .. away .. ")")
  end
  H.screenshot("collision-" .. name .. "-solid-refused")
end

-- The player walks ONTO a non-solid NPC and must not be refused at all.
local function checkNonSolidPassThrough(name, plan)
  if plan == nil or plan.nonsolid == nil then return end
  local t = plan.nonsolid
  local before = u16("occ_player_blk")
  H.check(walkPath(t.path, "collision: " .. name .. " non-solid approach"),
          "collision: " .. name .. " walked onto the non-solid NPC")
  local x, y = at()
  H.checkEq(x, t.at[1],
            "collision: " .. name .. " stands on the non-solid NPC (x)")
  H.checkEq(y, t.at[2],
            "collision: " .. name .. " stands on the non-solid NPC (y)")
  H.checkEq(u16("occ_player_blk"), before,
            "collision: " .. name .. " a non-solid NPC produced NO "
            .. "occupancy refusal -- it is not treated as an obstacle")
  H.check(not screenIsFlat(),
          "collision: " .. name .. " the frame is still being rendered "
          .. "with the player on top of the NPC")
  H.screenshot("collision-" .. name .. "-nonsolid-passthrough")
end

-- ------------------------------------------------------------------- main

local function main()
  H.check(settle(), "collision: the first scene became ready")

  local visited = {}
  for _, name in pairs(MAP_NAMES) do
    local entry = PLAN.maps[name]
    if entry ~= nil and entry.count > 0 then
      H.check(reachMap(name), "collision: reached " .. name)
      if MAP_NAMES[H.u8("demo_map")] == name then
        visited[#visited + 1] = name
        checkSolidity(name, entry)

        -- No two solid entities may share a tile the moment the scene loads.
        H.check(sharedTile() == nil,
                "collision: " .. name .. " loads with no two solid "
                .. "entities on one metatile")

        local plan = PLAN.collision and PLAN.collision[name] or nil
        checkSolidRefusal(name, plan)

        -- Reload the scene so the non-solid route starts from the spawn
        -- again, since the solid approach moved the player.
        if plan ~= nil and plan.nonsolid ~= nil then
          for _ = 1, 12 do
            H.selectMap()
            settle()
            if MAP_NAMES[H.u8("demo_map")] == name then break end
          end
          if MAP_NAMES[H.u8("demo_map")] == name then
            checkNonSolidPassThrough(name, plan)
          end
        end
      end
    end
  end

  H.check(#visited >= 3,
          "collision: at least three populated maps were exercised, got "
          .. #visited)

  -- A long traversal with contention sampled every frame.
  local gotBusy = reachMap(PLAN.bounded_map)
  H.check(gotBusy,
          "collision: reached the busiest map for the traversal (wanted "
          .. PLAN.bounded_map .. ", on "
          .. tostring(MAP_NAMES[H.u8("demo_map")]) .. ", redraw "
          .. H.u8("demo_redraw") .. ", step " .. H.u8("player_step") .. ")")
  local frames, worstOam = 0, 64
  for _, dir in ipairs({ "right", "down", "left", "up" }) do
    for _ = 1, 200 do
      H.hold(dir, 1)
      frames = frames + 1
      if sharedTile() then
        local a, b = sharedTile()
        H.check(false, "collision: " .. tostring(a.who) .. " and "
                .. tostring(b.who) .. " shared (" .. a.x .. "," .. a.y
                .. ") during the traversal")
        break
      end
      local n = liveOam()
      if n < worstOam then worstOam = n end
    end
    H.release(2)
  end
  H.check(frames >= 700,
          "collision: the traversal ran " .. frames .. " frames")
  H.check(worstOam >= 4,
          "collision: the player stayed composed throughout the traversal "
          .. "(worst frame " .. worstOam .. " sprites)")

  -- The counters must be internally consistent: every refusal belongs to
  -- exactly one asker.
  local src, dst = u16("occ_src_refuse"), u16("occ_dst_refuse")
  local pblk, nblk = u16("occ_player_blk"), u16("occ_npc_blk")
  H.check(u16("occ_queries") > 0, "collision: the occupancy query ran")
  H.check(src + dst <= u16("occ_queries"),
          "collision: refusals (" .. (src + dst) .. ") cannot exceed "
          .. "queries (" .. u16("occ_queries") .. ")")
  H.checkEq(src + dst, pblk + nblk,
            "collision: every refusal belongs to exactly one asker ("
            .. src .. "+" .. dst .. " = " .. pblk .. "+" .. nblk .. ")")
  H.check(pblk > 0,
          "collision: the player was refused by occupancy at least once")

  H.checkEq(u16("missed_count"), 0,
            "collision: no frame deadline was missed across the whole run")
  H.checkEq(H.u8("demo_errors"), 0,
            "collision: no engine error was counted")
  H.checkEq(H.u8("str_overflow"), 0,
            "collision: no required VRAM update was refused")
  H.checkEq(H.u8("npc_refused"), 0,
            "collision: no eligible NPC was refused a slot")
  H.screenshot("collision-traversal-end")
end

H.mode("authentic")
H.run(main)
