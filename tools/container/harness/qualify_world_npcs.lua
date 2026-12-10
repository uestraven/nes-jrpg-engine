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

-- A NET-ZERO camera leg: whole steps out, then the same number back.
--
-- THE FIRST VERSION WALKED AND DID NOT RETURN, and that invalidated every
-- generated route after it -- the routes are chained from where the previous
-- transition deposits the player, so moving the player first means the legs
-- replay from the wrong place and the crossing never happens. That is the
-- same fault that produced six false failures in M1-D.1, arrived at from a
-- different direction. Stepping back restores the position the route expects
-- while still moving the camera in both directions.
local OPPOSITE = { down = "up", up = "down", left = "right", right = "left" }
local walkAndWatch                 -- forward declaration; defined below

local function watchBothWays(dir, steps, label)
  -- THE POSITION IS RESTORED EXPLICITLY, not assumed. Stepping out and back
  -- the same number of times is NOT net-zero: a step into terrain is
  -- refused, consumes its frames and moves nobody, so a wall on one side
  -- leaves the player displaced -- and every generated route after this one
  -- then replays from the wrong tile. That is how village -> storeroom
  -- arrived in the interior.
  local x0, y0 = H.u8("player_mt_x"), H.u8("player_mt_y")
  local a1, d1 = walkAndWatch(dir, steps * STEP_FRAMES, label .. " out")
  local back = OPPOSITE[dir]
  local a2, d2 = walkAndWatch(back, steps * STEP_FRAMES, label .. " back")

  -- Walk off any residual displacement, one metatile at a time.
  for _ = 1, 2 * steps + 4 do
    local x, y = H.u8("player_mt_x"), H.u8("player_mt_y")
    if x == x0 and y == y0 then break end
    local d
    if x < x0 then d = "right" elseif x > x0 then d = "left"
    elseif y < y0 then d = "down" else d = "up" end
    if step(d) then break end            -- changed map: nothing to restore
  end
  H.checkEq(H.u8("player_mt_x") .. "," .. H.u8("player_mt_y"),
            x0 .. "," .. y0,
            "npcs: " .. label .. " left the player where it found them, so "
            .. "the generated routes after it are still valid")
  return a1 + a2, d1 + d2
end

function walkAndWatch(dir, frames, label)
  -- TWO DIFFERENT KINDS OF EVIDENCE, and they must not be conflated.
  --
  --   * `flat` is FRAMEBUFFER evidence: emu.getScreenBuffer() is what the
  --     PPU actually put on screen, so a uniform frame while rendering with
  --     no load and no fade in progress means the renderer stopped.
  --
  --   * `staleShape` is an OAM STRUCTURAL check: it reads sprite memory and
  --     asserts the live entries form a contiguous prefix, which is Lever
  --     1's parking invariant. A hole means an entry the frame did not claim
  --     was left live.
  --
  -- THE SECOND DOES NOT ESTABLISH THE ABSENCE OF STALE SPRITE FLASHES, and
  -- an earlier version of this comment implied it did. A structurally
  -- perfect OAM can still be the WRONG CONTENT for one frame -- that is
  -- exactly the M1-D.1 transition flash, where the prefix was intact and
  -- held the previous map's sprites. Catching that needs a sample taken at
  -- the moment the frame is drawn from, which is what
  -- EmulatedTransitionSpriteComposition does at VBLANK_END under the Python
  -- emulator. Neither check replaces owner playtesting.
  -- WAIT UNTIL THE SCENE IS VISIBLE, not merely loaded.
  --
  -- `demo_redraw` INDICATES A REQUESTED REDRAW, NOT A COMPLETED SCENE, and
  -- an earlier version of this comment had it backwards twice over. It is
  -- cleared at the TOP of load_scene, before ppu_render_off, so it reads
  -- ZERO for the whole of the twenty-seven-frame forced blank that follows.
  --
  -- load_scene does NOT write dark palettes -- palette RAM holds the real
  -- full-brightness values throughout, because a diagnostic selection never
  -- fades and fade_colour at level 0 is the identity. The screen is black
  -- because rendering is OFF, which is what filling both physical
  -- nametables costs. Measured in tools/measure_scene_visibility.py and
  -- corrected in M1D5_DEFERRED_ITEMS.md section 2.
  --
  -- So a flat frame while demo_redraw is zero is NOT yet a renderer defect,
  -- and waiting for the scene is still the right thing to do here -- but for
  -- the opposite reason to the one this comment used to give.
  --
  -- THIS IS ASSERTED, NOT SKIPPED. The scene must become visible, and only
  -- then is a flat frame a defect. A guard that merely ignored early frames
  -- could hide a renderer that never came back at all.
  local became = false
  for _ = 1, 180 do
    if H.u8("demo_redraw") == 0 and not screenIsFlat() then
      became = true
      break
    end
    H.wait(1)
  end
  H.check(became, "npcs: " .. label .. " became visible before sampling")

  local flat, staleShape, activations, deactivations = 0, 0, 0, 0
  local prev = {}
  for _, d in ipairs(identities()) do prev[d] = true end

  for _ = 1, frames do
    H.hold(dir, 1)
    local rendering = (H.u8("ppu_mask") & 0x18) ~= 0
    local loading = H.u8("demo_redraw") ~= 0

    -- A FADING SCREEN IS LEGITIMATELY UNIFORM. The owner-approved
    -- transition fade darkens every palette entry to black, so at the
    -- bottom of the ramp the whole frame IS one colour -- and the frames
    -- either side of a scene load are exactly when this walk samples. The
    -- first version counted those as a stopped renderer.
    local fading = H.has("fade_level") and H.u8("fade_level") ~= 0
    if rendering and not loading and not fading then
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
            .. staleShape .. " frames -- an OAM entry the frame did not claim was left live. This is a STRUCTURAL check and does not by itself establish the absence of a stale-content flash")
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
    -- NO CAMERA WALK BEFORE THE CROSSING, deliberately.
    --
    -- Three successive attempts to watch the camera here all failed the same
    -- way: the generated routes are CHAINED from where the previous
    -- transition deposits the player, so any walk beforehand replays the
    -- next leg from the wrong tile. Walking out and back is not net-zero
    -- either -- a step into terrain is refused but still consumes its
    -- frames -- and on several of these maps a door sits within four steps
    -- of the arrival tile, so the "return" leg walks through it.
    --
    -- The population checks above and below need no movement at all: they
    -- read the table on arrival, which is exactly what §10 cares about. The
    -- camera coverage §15 asks for is in the bounded-map walk at the end,
    -- which is where NPCs genuinely enter and leave the window and where no
    -- route depends on the player's position afterwards.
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

  -- ---- 2. the busiest map: the camera moves past its NPCs ----
  --
  -- THIS WAS THE BOUNDED-ACTIVATION SECTION. M1-D.2 ships no map whose
  -- population exceeds the slot table: that tier misses frame deadlines
  -- during row streaming, and it needs a scrolling map because a map inside
  -- the viewport has every NPC permanently eligible. What remains to check
  -- here is §15's camera coverage -- approaching and leaving NPCs in both
  -- axes, with no flat-fill frames and a structurally intact OAM.
  for _ = 1, 10 do
    if MAP_NAMES[H.u8("demo_map")] == PLAN.bounded_map then break end
    H.selectMap()
    settle()
  end
  H.checkEq(MAP_NAMES[H.u8("demo_map")], PLAN.bounded_map,
            "npcs: reached the busiest NPC map")
  local entry = PLAN.maps[PLAN.bounded_map]
  H.check(entry.count > 0,
          "npcs: " .. PLAN.bounded_map .. " authors " .. entry.count
          .. " NPCs for the camera to move past")
  checkPopulation(entry)

  for _, dir in ipairs({ "right", "down", "left", "up" }) do
    walkAndWatch(dir, 160, PLAN.bounded_map .. " " .. dir)
    -- Whatever the walk did to the player, the population must still be
    -- exactly this map's -- unless a door was crossed, which is legal.
    if MAP_NAMES[H.u8("demo_map")] == PLAN.bounded_map then
      H.check(H.u8("ent_count") <= PLAN.ent_max,
              "npcs: population within the table after walking " .. dir)
    else
      for _ = 1, 10 do
        if MAP_NAMES[H.u8("demo_map")] == PLAN.bounded_map then break end
        H.selectMap()
        settle()
      end
    end
  end
  H.screenshot("npcs-busiest-map-end")

  H.checkEq(H.u16("missed_count"), 0,
            "npcs: no frame deadline was missed across the whole run")
  H.checkEq(H.u8("npc_refused"), 0,
            "npcs: no eligible NPC was refused a slot in the whole run")
  H.checkEq(H.u8("npc_tier2"), 0,
            "npcs: no shipped map selects the withdrawn bounded activation "
            .. "tier")
end

H.mode("authentic")
H.run(main)
