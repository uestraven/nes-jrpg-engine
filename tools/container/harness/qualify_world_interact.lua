-- Interaction dispatch under the pinned reference emulator. Assignment 012
-- §14.
--
-- EXECUTION MODE: AUTHENTIC, and forced rather than preferred. §14 requires
-- the system to be exercised "through ordinary controller input", so every
-- dispatch here happens because the ROM loaded a map and the player walked up
-- to an NPC and pressed A. No memory write, no injected state, no cheat, no
-- save state.
--
-- WHAT ONLY MESEN CAN ANSWER. The approved demonstration feedback is a colour
-- emphasis flash, and the Python emulator models PPU memory but NOT VIDEO --
-- it cannot say whether the screen actually changed, nor whether the original
-- presentation came back exactly. Both are taken here from
-- emu.getScreenBuffer().
--
-- THE ORACLE IS THE AUTHORED JSON, carried in the generated plan. Asking the
-- ROM which NPC it picked and then checking its reference against the same
-- ROM would pass whatever the ROM did.
--
-- ROUTES ARE GENERATED, NOT WRITTEN. qualify_world_interact_data.lua is
-- emitted by tools/gen_npc_itinerary.py from the authored maps.

local PLAN = WORLD_NPC_PLAN

local MAP_NAMES = {}
for id, name in pairs(PLAN.map_names) do MAP_NAMES[tonumber(id)] = name end

local STEP_FRAMES = 16
local ACT_NONE, ACT_NO_REF, ACT_RESOLVED = 0, 1, 2
local FLASH_NO_REF, FLASH_RESOLVED = 6, 18
local EMPH_G = 0x40

-- ------------------------------------------------------------------ helpers

local function at()
  return H.u8("player_mt_x"), H.u8("player_mt_y")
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
  for _ = 1, 12 do
    if MAP_NAMES[H.u8("demo_map")] == name then return true end
    H.selectMap()
    settle()
  end
  return MAP_NAMES[H.u8("demo_map")] == name
end

-- ONE METATILE, TAPPED. A held direction chains the next step before the
-- release, so the player overshoots and every later leg of a route is wrong.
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
  for _ = 1, 5 do
    tapStep(dir)
    local nx, ny = at()
    if nx == tx and ny == ty then return true end
    if nx ~= x or ny ~= y then return false end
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
  end
  return true
end

-- Press A for one frame and return the frame it published, sampling every
-- frame because act_result is a ONE-FRAME publication: interact_update
-- clears it at the top of every frame and sets it only on the frame a press
-- resolves. A harness that pressed and then looked would see nothing.
local function tapA(watch)
  watch = watch or 12
  -- def STARTS AT 0xFF, the empty marker, so a frame that published nothing
  -- cannot coincidentally match authored identity 0 -- which is exactly what
  -- the first version of this harness did on the overworld.
  local result, def, id, map, published = ACT_NONE, 0xFF, 0, 0, 0

  local function sample()
    if H.u8("act_result") ~= ACT_NONE then
      published = published + 1
      if result == ACT_NONE then
        result = H.u8("act_result")
        def = H.u8("act_def")
        id = H.u8("act_id")
        map = H.u8("act_map")
      end
    end
  end

  -- THE FRAME IMMEDIATELY AFTER THE PRESS IS THE ONE THAT PUBLISHES, and it
  -- must be sampled before another frame elapses.
  --
  -- The harness resumes on endFrame, and the main loop runs interact_update
  -- well before that -- so at the end of the frame whose NMI first saw A,
  -- act_result is already set. One frame later it has been cleared again,
  -- because the publication is deliberately one frame wide.
  --
  -- An earlier version of this function called H.hold("a", 1) and only began
  -- reading on the NEXT wait. That burned the publishing frame and reported
  -- every dispatch as nothing at all -- while the Python emulated tests,
  -- which read after each single-frame step, passed. The disagreement was
  -- the harness, not the ROM.
  H.hold("a", 1)
  sample()
  H.release(1)
  sample()
  for _ = 1, watch do
    H.wait(1)
    sample()
  end
  return result, def, id, map, published
end

local function screenIsFlat()
  local buf = emu.getScreenBuffer()
  local first = buf[1]
  for i = 1, #buf, 16 do
    if buf[i] ~= first then return false end
  end
  return true
end

-- A fingerprint of the visible frame, so "the presentation came back
-- exactly" is answered from VIDEO rather than from the mask shadow.
local function screenHash()
  local buf = emu.getScreenBuffer()
  local h = 0
  for i = 1, #buf, 7 do
    h = (h * 31 + (buf[i] % 0x1000000)) % 0x7FFFFFFF
  end
  return h
end

-- ------------------------------------------------- stand facing an NPC

-- BUMPS INTO IT, WHICH IS CORRECT HERE. `plan.solid` is by construction a
-- SOLID stationary NPC, so the step toward it is refused -- and
-- `player_try_step` assigns `player_dir` BEFORE any check, so a refused step
-- still turns the player. That is exactly how a real player ends up facing an
-- NPC they walked into.
--
-- AN EARLIER VERSION TRIED TO ARRIVE FACING THE NPC by stepping one tile
-- past the standing tile and back in. That is the right technique for a
-- NON-SOLID NPC, which does not refuse anything -- but the tile beyond is
-- not always walkable, and on the interior it is solid stone: the step out
-- was refused, which turned the player AWAY from the NPC, and the harness
-- then pressed A facing a wall.
local function standFacing(plan, label)
  if plan == nil or plan.solid == nil then return nil end
  local t = plan.solid
  if not walkPath(t.path, label) then return nil end
  local px, py = at()
  if px ~= t.stand[1] or py ~= t.stand[2] then return nil end
  tapStep(t.push)                   -- refused by the solid NPC; turns us
  return t
end

-- ------------------------------------------------------------------- main

local function main()
  H.check(settle(), "interact: the first scene became ready")

  local tested = 0

  for _, name in pairs(MAP_NAMES) do
    local entry = PLAN.maps[name]
    local plan = PLAN.collision and PLAN.collision[name] or nil
    if entry ~= nil and entry.count > 0 and plan ~= nil
       and plan.solid ~= nil then
      H.check(reachMap(name), "interact: reached " .. name)
      if MAP_NAMES[H.u8("demo_map")] == name then
        local t = standFacing(plan, "interact: " .. name)
        if t ~= nil then
          local dx = t.at[1] - t.stand[1]
          local dy = t.at[2] - t.stand[2]
          local px, py = at()
          H.checkEq(px, t.stand[1], "interact: " .. name .. " standing x")
          H.checkEq(py, t.stand[2], "interact: " .. name .. " standing y")

          -- THE AUTHORED REFERENCE, from the plan.
          local wantRef = entry.interact[tostring(t.npc)]
          local baseMask = H.u8("ppu_mask")
          H.checkEq(baseMask & EMPH_G, 0,
                    "interact: " .. name .. " green emphasis starts clear")
          local before = screenHash()

          -- FACING IS CHECKED, because standing on the right tile facing
          -- the wrong way looks identical in act_result.
          local wantDir
          if dy == 1 then wantDir = 0 elseif dy == -1 then wantDir = 1
          elseif dx == -1 then wantDir = 2 else wantDir = 3 end
          H.checkEq(H.u8("player_dir"), wantDir,
                    "interact: " .. name .. " faces the NPC")
          H.checkEq(H.u8("player_step"), 0,
                    "interact: " .. name .. " is standing, not mid-step")

          local result, def, id, map, published = tapA(12)
          H.checkEq(published, 1,
                    "interact: " .. name .. " one press published once")
          H.checkEq(def, t.npc,
                    "interact: " .. name .. " published authored identity "
                    .. t.npc)
          H.checkEq(map, H.u8("demo_map"),
                    "interact: " .. name .. " published this map's id")
          H.checkEq(id, wantRef,
                    "interact: " .. name .. " published the AUTHORED "
                    .. "reference " .. tostring(wantRef))
          if wantRef == 0 then
            H.checkEq(result, ACT_NO_REF,
                      "interact: " .. name .. " reference 0 is a target "
                      .. "WITHOUT an interaction, not an absent target")
          else
            H.checkEq(result, ACT_RESOLVED,
                      "interact: " .. name .. " a non-zero reference "
                      .. "resolves")
          end

          -- ---- THE FLASH, FROM ACTUAL VIDEO ----
          local lit, changed = 0, false
          for _ = 1, FLASH_RESOLVED + 10 do
            if H.u8("ppu_mask") & EMPH_G ~= 0 then
              lit = lit + 1
              if screenHash() ~= before then changed = true end
            end
            H.wait(1)
          end
          H.check(lit > 0,
                  "interact: " .. name .. " the feedback flash ran")
          H.check(changed,
                  "interact: " .. name .. " the flash CHANGED THE VISIBLE "
                  .. "FRAMEBUFFER, not merely the mask shadow")
          H.checkEq(H.u8("ppu_mask"), baseMask,
                    "interact: " .. name .. " the mask was restored EXACTLY")
          H.checkEq(H.u8("act_flash"), 0,
                    "interact: " .. name .. " the countdown finished")
          H.check(not screenIsFlat(),
                  "interact: " .. name .. " the scene is still rendering "
                  .. "after the flash")
          tested = tested + 1
          H.screenshot("interact-" .. name .. "-after-dispatch")
        end
      end
    end
  end

  H.check(tested >= 2,
          "interact: at least two maps exercised a dispatch, got " .. tested)

  -- ---- BUFFERED: A PRESSED MID-STEP RESOLVES ON ARRIVAL ----
  --
  -- M1-D.4-A. Ordinary play: hold a direction, press A part-way through the
  -- step, keep the direction held. The request is attempted at the arrival
  -- boundary -- the same frame the camera moves and the terrain streams.
  if reachMap(PLAN.bounded_map) then
    local plan = PLAN.collision and PLAN.collision[PLAN.bounded_map] or nil
    if plan ~= nil and plan.solid ~= nil then
      local t = plan.solid
      -- Stand two tiles out on the approach line, then walk in.
      local sx, sy = t.stand[1], t.stand[2]
      local nx, ny = t.at[1], t.at[2]
      local dx, dy = nx - sx, ny - sy
      if walkPath(t.path, "interact: buffered approach") then
        if stepTo(sx - dx, sy - dy) then
          -- One step inward, with A pressed mid-step.
          local entry = PLAN.maps[PLAN.bounded_map]
          local wantRef = entry.interact[tostring(t.npc)]
          local result, def, id, published = ACT_NONE, 0xFF, 0, 0
          H.hold(t.push, 4)             -- the step is now in flight
          H.checkEq(H.u8("player_step") ~= 0, true,
                    "interact: buffered -- a step is in flight")
          held1 = { [t.push] = true, a = true }
          H.wait(1)
          held1 = { [t.push] = true }
          local pendingSeen = 0
          for _ = 1, STEP_FRAMES + 10 do
            if H.u8("act_pending") ~= 0 then
              pendingSeen = pendingSeen + 1
            end
            H.wait(1)
            if H.u8("act_result") ~= ACT_NONE then
              published = published + 1
              if result == ACT_NONE then
                result = H.u8("act_result")
                def = H.u8("act_def")
                id = H.u8("act_id")
              end
            end
          end
          H.release(2)
          H.check(pendingSeen > 0,
                  "interact: buffered -- a pending request was held while "
                  .. "the step ran")
          H.checkEq(published, 1,
                    "interact: buffered -- one mid-step press resolved "
                    .. "exactly once, on arrival")
          H.checkEq(def, t.npc,
                    "interact: buffered -- resolved the authored identity "
                    .. "the player arrived facing")
          H.checkEq(id, wantRef,
                    "interact: buffered -- resolved the AUTHORED reference")
          H.checkEq(H.u8("act_pending"), 0,
                    "interact: buffered -- the request expired on the "
                    .. "attempt")
          H.screenshot("interact-buffered-on-arrival")
        end
      end
    end
  end

  -- ---- HELD A DISPATCHES ONCE ----
  local held = 0
  H.hold("a", 1)
  if H.u8("act_result") ~= ACT_NONE then held = held + 1 end
  for _ = 1, 50 do
    H.wait(1)                       -- A stays down for all of these
    if H.u8("act_result") ~= ACT_NONE then held = held + 1 end
  end
  H.release(2)
  H.check(held == 1,
          "interact: A held for 50 frames published " .. held
          .. " times; pad1_new is edge-triggered so it must be at most once")

  -- ---- THE DIAGNOSTIC GESTURE DISPATCHES NOTHING ----
  local beforeMap = H.u8("demo_map")
  local gestureOk = H.selectMap()
  H.check(gestureOk, "interact: B held + A selected a map")
  H.check(H.u8("demo_map") ~= beforeMap,
          "interact: the gesture actually changed the map")
  H.checkEq(H.u8("act_result"), ACT_NONE,
            "interact: the map-selector gesture published no interaction")
  H.checkEq(H.u8("act_flash"), 0,
            "interact: the map-selector gesture started no feedback flash")

  -- ---- A SCENE LOAD CLEARS EVERYTHING ----
  H.checkEq(H.u8("act_def"), 0xFF,
            "interact: no authored identity survived the scene load")
  H.checkEq(H.u8("act_id"), 0,
            "interact: no reference survived the scene load")
  H.checkEq(H.u8("act_map"), 0,
            "interact: no map id survived the scene load")

  H.checkEq(H.u16("missed_count"), 0,
            "interact: no frame deadline was missed across the whole run")
  H.checkEq(H.u8("demo_errors"), 0, "interact: no engine error was counted")
  H.checkEq(H.u8("str_overflow"), 0,
            "interact: no required VRAM update was refused")
  H.screenshot("interact-end")
end

H.mode("authentic")
H.run(main)
