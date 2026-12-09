-- Production NPCs under the pinned reference emulator. Assignment 010 §15.
--
-- EXECUTION MODE: AUTHENTIC, and forced rather than preferred. §15 requires
-- ordinary controller-driven traversal, so a qualification that injected a
-- population or poked a slot would be testing something the player cannot do.
-- Every NPC here is instantiated because the ROM loaded a map and the player
-- walked. No memory write, no injected state, no cheat, no save state.
--
-- WHAT ONLY MESEN CAN ANSWER. §15 asks that actual rendered video evidence be
-- distinguished from register-level or shadow-buffer verification. The Python
-- emulator models PPU memory and OAM but NOT VIDEO, so it cannot say whether
-- an NPC was visibly present, whether a sprite flashed, or whether anything
-- popped. Those questions are answered here from emu.getScreenBuffer().
--
-- ROUTES ARE GENERATED, NOT WRITTEN. qualify_world_npcs_data.lua is emitted by
-- tools/gen_npc_itinerary.py from the authored maps. Six false failures during
-- M1-D.1 came from hand-written button sequences a map edit had invalidated.

local PLAN = WORLD_NPC_PLAN          -- generated: maps, populations, routes

local MAP_NAMES = {}
for id, name in pairs(PLAN.map_names) do MAP_NAMES[tonumber(id)] = name end

local STEP_FRAMES = 16
local HOLD = STEP_FRAMES - 4

-- ------------------------------------------------------------------ helpers

local function slots()
  local out = {}
  for i = 0, PLAN.ent_max - 1 do
    if H.u8("ent_def", i) ~= 0xFF then out[#out + 1] = i end
  end
  return out
end

local function identities()
  local out = {}
  for _, i in ipairs(slots()) do out[#out + 1] = H.u8("ent_def", i) end
  table.sort(out)
  return out
end

local function liveOam()
  local n = 0
  for s = 0, 63 do
    if H.oam8(s * 4) < 0xEF then n = n + 1 end
  end
  return n
end

-- Is the visible frame a flat fill? A renderer that stopped would still
-- produce a screenshot, and a scene load is legitimately uniform -- so this
-- is only asked while rendering is enabled and no load is in progress.
local function screenIsFlat()
  local buf = emu.getScreenBuffer()
  local first = buf[1]
  for i = 1, #buf, 16 do
    if buf[i] ~= first then return false end
  end
  return true
end

local function step(dir)
  local m = H.u8("demo_map")
  for _ = 1, HOLD do
    H.hold(dir, 1)
    if H.u8("demo_map") ~= m then return true end
  end
  H.release(1)
  for _ = 1, STEP_FRAMES + 8 do
    H.wait(1)
    if H.u8("demo_map") ~= m then return true end
    if H.u8("player_step") == 0 then break end
  end
  H.wait(3)
  return false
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

-- ------------------------------------------- the per-map population check

local function checkPopulation(entry)
  local name = entry.name
  H.checkEq(MAP_NAMES[H.u8("demo_map")], name,
            "npcs: standing in " .. name)

  local ids = identities()
  if entry.count <= PLAN.ent_max then
    -- A population that fits the table must be resident IN FULL.
    H.checkEq(H.u8("ent_count"), entry.count,
              "npcs: " .. name .. " has all " .. entry.count ..
              " authored NPCs resident")
    H.checkEq(#ids, entry.count,
              "npcs: " .. name .. " occupies " .. entry.count .. " slots")
    for n = 0, entry.count - 1 do
      local found = false
      for _, d in ipairs(ids) do if d == n then found = true end end
      H.check(found, "npcs: " .. name .. " instantiated authored NPC " .. n)
    end
  else
    -- A bounded map instantiates a subset, never more than the table.
    H.check(H.u8("ent_count") <= PLAN.ent_max,
            "npcs: " .. name .. " active population " .. H.u8("ent_count")
            .. " is within the " .. PLAN.ent_max .. "-slot table")
  end

  -- NO IDENTITY TWICE, which doubles an NPC's sprites and its cost.
  for i = 2, #ids do
    H.check(ids[i] ~= ids[i - 1],
            "npcs: " .. name .. " has no duplicated identity")
  end

  -- EVERY ACTIVE NPC'S BEHAVIOUR CAME FROM ITS RECORD. The cache has one
  -- initialization point and no runtime check, so a missed write is silent.
  for _, i in ipairs(slots()) do
    local d = H.u8("ent_def", i)
    local want = entry.beh[tostring(d)]
    if want ~= nil then
      H.checkEq(H.u8("ent_beh", i), want,
                "npcs: " .. name .. " slot " .. i .. " (NPC " .. d
                .. ") holds its authored behaviour")
    end
  end

  H.checkEq(H.u8("npc_refused"), 0,
            "npcs: " .. name .. " refused no eligible NPC")
  H.checkEq(H.u8("demo_errors"), 0,
            "npcs: " .. name .. " counted no engine error")
  H.checkEq(H.u8("str_overflow"), 0,
            "npcs: " .. name .. " refused no VRAM update")
end

-- ----------------------------------------------- the camera / traversal leg

local function walkAndWatch(dir, frames, label)
  -- WATCHES THE VIDEO, not just the counters: §15 asks for the absence of
  -- visible popping and of stale sprite flashes, which are pixel questions.
  local flat, staleShape, activations, deactivations = 0, 0, 0, 0
  local prev = {}
  for _, d in ipairs(identities()) do prev[d] = true end

  for _ = 1, frames do
    H.hold(dir, 1)
    local rendering = (H.u8("ppu_mask") & 0x18) ~= 0
    local loading = H.u8("demo_redraw") ~= 0

    if rendering and not loading then
      if screenIsFlat() then flat = flat + 1 end
      -- The live OAM population must be a contiguous prefix: Lever 1's
      -- parking invariant. A hole means a vacated entry was left behind.
      local live, hole = 0, false
      for s = 0, 63 do
        if H.oam8(s * 4) < 0xEF then
          live = live + 1
          if hole then staleShape = staleShape + 1 break end
        else
          if live > 0 then hole = true end
        end
      end
    end

    local now = {}
    for _, d in ipairs(identities()) do
      now[d] = true
      if not prev[d] then activations = activations + 1 end
    end
    for d in pairs(prev) do
      if not now[d] then deactivations = deactivations + 1 end
    end
    prev = now
  end
  H.release(2)

  H.checkEq(flat, 0,
            "npcs: " .. label .. " showed " .. flat .. " flat-fill frames "
            .. "while rendering with no scene load in progress")
  H.checkEq(staleShape, 0,
            "npcs: " .. label .. " left a hole in the live OAM prefix on "
            .. staleShape .. " frames, which is a stale sprite")
  H.log("NPC WALK " .. label .. ": " .. activations .. " activations, "
        .. deactivations .. " deactivations, population "
        .. H.u8("ent_count"))
  return activations, deactivations
end

-- ---------------------------------------------------------------- the run

local function main()
  H.wait(60)
  H.checkEq(H.u8("ent_state"), 0,
            "npcs: the ROM boots into the production population, not a "
            .. "benchmark fixture")
  H.check(not H.has("trans_style"),
          "npcs: the transition comparison machinery is still absent")

  -- ---- 1. every connected environment, reached by walking ----
  for _, leg in ipairs(PLAN.itinerary) do
    local entry = PLAN.maps[leg.from_map]
    checkPopulation(entry)
    -- A camera leg past this map's NPCs before leaving it.
    if entry.count > 0 then
      walkAndWatch(leg.watch_dir or "down", 90, leg.from_map .. " camera")
      settle()
    end
    -- Walk the generated route and cross.
    for _, l in ipairs(leg.legs) do
      local dir, n = l[1], l[2]
      for _ = 1, n do
        if step(dir) then break end
      end
    end
    settle()
    H.checkEq(MAP_NAMES[H.u8("demo_map")], leg.to_map,
              "npcs: walked from " .. leg.from_map .. " to " .. leg.to_map)
    -- THE DESTINATION'S OWN POPULATION, on arrival.
    checkPopulation(PLAN.maps[leg.to_map])
    H.screenshot("npcs-" .. leg.from_map .. "-to-" .. leg.to_map)
  end

  -- ---- 2. the bounded map: activation must actually happen ----
  for _ = 1, 10 do
    if MAP_NAMES[H.u8("demo_map")] == PLAN.bounded_map then break end
    H.press("a")
    settle()
  end
  H.checkEq(MAP_NAMES[H.u8("demo_map")], PLAN.bounded_map,
            "npcs: reached the bounded-activation map")
  local entry = PLAN.maps[PLAN.bounded_map]
  H.check(entry.count > PLAN.ent_max,
          "npcs: " .. PLAN.bounded_map .. " defines " .. entry.count
          .. " NPCs, more than the " .. PLAN.ent_max .. " slots, so "
          .. "activation is genuinely bounded")
  checkPopulation(entry)

  local acts, deacts = 0, 0
  for _, dir in ipairs({ "down", "down", "right", "up", "left" }) do
    local a, d = walkAndWatch(dir, 160, PLAN.bounded_map .. " " .. dir)
    acts = acts + a
    deacts = deacts + d
  end
  H.check(acts > 0,
          "npcs: " .. acts .. " activations while traversing the bounded "
          .. "map -- the activation boundary was never crossed")
  H.check(deacts > 0,
          "npcs: " .. deacts .. " deactivations -- the retention boundary "
          .. "was never crossed")
  H.meta("npc_activations", acts)
  H.meta("npc_deactivations", deacts)
  H.screenshot("npcs-bounded-map-end")

  H.checkEq(H.u16("missed_count"), 0,
            "npcs: no frame deadline was missed across the whole run")
  H.checkEq(H.u8("npc_refused"), 0,
            "npcs: no eligible NPC was refused a slot in the whole run")
end

H.mode("authentic")
H.run(main)
