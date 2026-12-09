-- Map transitions, under the pinned reference emulator. Assignment 009.
--
-- WHAT ONLY MESEN CAN ANSWER. The Python verification emulator models PPU
-- memory and registers, not video, so it cannot say whether a frame is
-- actually black or whether a colour flashes. Those are §3's questions and
-- they are answered here, from emu.getScreenBuffer().
--
-- EXECUTION MODE: AUTHENTIC, and the choice is forced rather than preferred.
-- Assignment 009 §13 requires that ordinary gameplay traversal need no
-- diagnostic controls, so a qualification that injected a destination or
-- poked a map id would be testing something the player cannot do. Every
-- transition here happens because the player walked onto a trigger: no
-- memory write, no injected state, no cheat, no save state. The
-- presentation figures below would be worthless in instrumented mode, since
-- the thing being measured is what the hardware actually displays.
--
-- ROUTES ARE GENERATED, NOT WRITTEN. world_routes_gen.lua is emitted by
-- tools/world_routes.py from the authored maps, by breadth-first search over
-- the same collision classification the asset compiler validates with. Six
-- false failures during development came from hand-written button sequences
-- that a map edit had invalidated.
--
-- THE OWNER VALIDATES THE PRESENTATION BY PLAY TEST. Animated captures were
-- dropped at the owner's instruction, so this script asserts the things that
-- are objectively checkable -- destination state, absence of a stale-sprite
-- frame, genuine blackness, no coloured flash -- and leaves how it LOOKS to
-- the owner.

-- The generated route table, concatenated ahead of this script by run.py as
-- qualify_world_transitions_data.lua. Mesen's sandbox has no `require`.
local ROUTES = WORLD_ROUTES

local MAP_NAMES = { [0] = "village", [1] = "overworld", [2] = "interior",
                    [3] = "palette_demo", [4] = "expanse", [5] = "storeroom" }
local MAP_IDS = {}
for id, name in pairs(MAP_NAMES) do MAP_IDS[name] = id end

local DIRS = { down = 0, up = 1, left = 2, right = 3 }

-- MOVE_STEP_FRAMES. A step is sixteen frames at one pixel per frame; the
-- press is held for less so that exactly one step happens -- a held
-- direction is continuous movement with no gap, and releasing after the
-- metatile commits is already too late to stop the next step.
local STEP_FRAMES = 16
local HOLD = STEP_FRAMES - 4

-- Three candidates now; the toggle CYCLES A -> B -> B2 -> A rather than
-- flipping two, so setStyle below may need more than one gesture.
local STYLE_ABRUPT, STYLE_FADE, STYLE_FADE_SLOW = 0, 1, 2

-- ------------------------------------------------------------------ helpers

local function pos()
  return H.u8("demo_map"), H.u8("player_mt_x"), H.u8("player_mt_y")
end

-- Is the visible frame entirely one colour, and which? Returns
-- (uniform, colourValue, distinctCount). The screen buffer is 256x240 ARGB
-- integers; sampling every fourth pixel is 15,360 samples, which is ample to
-- catch a coloured flash and a tenth of the cost of every pixel.
local function frameColour()
  local buf = emu.getScreenBuffer()
  local first = buf[1]
  local uniform = true
  local seen = {}
  local distinct = 0
  for i = 1, #buf, 4 do
    local p = buf[i]
    if p ~= first then uniform = false end
    if seen[p] == nil then seen[p] = true; distinct = distinct + 1 end
  end
  return uniform, first, distinct
end

-- The NES renders a blanked screen as the BACKDROP colour, so "black" means
-- the backdrop is black -- which every authored palette makes $0F. Rather
-- than hardcoding an RGB value, the reference is taken from a frame the ROM
-- is known to be blanking, and later frames are compared against it.
local blackRef = nil

-- How many first-visible frames carried at least one rendered NPC. §3 wants
-- the composition compared "including relevant NPCs", so a run where none
-- was ever rendered has not checked that and says so at the end.
local npcFramesSeen = 0

local function isBlack()
  local uniform, colour, distinct = frameColour()
  if not uniform then return false, colour, distinct end
  if blackRef == nil then blackRef = colour end
  return colour == blackRef, colour, distinct
end

local function selectLargeMapOff()
  -- Nothing to do: the ROM boots into the village, which is where the
  -- itinerary starts.
  return true
end

local function setStyle(want)
  -- START HELD + B. `H.holdMany` is the multi-button API; `H.hold` takes one
  -- button and an earlier version passed it the string "start,b", which set
  -- a key of that literal name and pressed nothing.
  -- Bounded by more than the cycle length, so reaching B2 (two gestures) and
  -- wrapping back to A (one more) both fit.
  for _ = 1, 6 do
    if H.u8("trans_style") == want then return true end
    H.hold("start", 4)
    H.holdMany({ "start", "b" }, 4)
    H.hold("start", 4)
    H.release(4)
  end
  return H.u8("trans_style") == want
end

-- One metatile step. Returns true if the map changed during it.
local function step(dir)
  local mapBefore = H.u8("demo_map")
  for _ = 1, HOLD do
    H.hold(dir, 1)
    if H.u8("demo_map") ~= mapBefore then return true end
  end
  H.release(1)
  for _ = 1, STEP_FRAMES + 8 do
    H.wait(1)
    if H.u8("demo_map") ~= mapBefore then return true end
    if H.u8("player_step") == 0 then break end
  end
  H.wait(3)
  return H.u8("demo_map") ~= mapBefore
end

-- Walk a generated route and cross the transition at its end, watching the
-- video the whole way across.
local function cross(route, style)
  local label = route.from_map .. " -> " .. route.to_map
  local mapBefore = H.u8("demo_map")

  -- Walk to the tile before the trigger, then take the last step under
  -- observation.
  local legs = route.legs
  for i, leg in ipairs(legs) do
    local dir, n = leg[1], leg[2]
    local last = (i == #legs)
    for s = 1, n do
      if last and s == n then break end
      if step(dir) then
        H.check(false, "transitions: " .. label ..
                " fired before its last step, which means the route is stale")
        return nil
      end
    end
    if last then
      -- THE LAST STEP, FRAME BY FRAME. This is where the blank, any colour
      -- flash, and the first visible destination frame all happen.
      local dir2 = leg[1]
      local blackFrames, nonBlackWhileBlank, frames = 0, 0, 0
      local crossed = false
      -- THE MAP ID CHANGES BEFORE THE LOAD RUNS. `trans_check` sets
      -- `demo_map` inside `player_update`, and `load_scene` only happens at
      -- the top of the NEXT main-loop iteration -- so for a frame or two the
      -- destination id is set while the SOURCE map is still on screen. An
      -- earlier version accepted the first such frame as "the first visible
      -- destination frame", broke out after sixteen frames and reported zero
      -- black frames for a transition that blanks for twenty-five.
      local sawBlank = false
      -- Hold until the map changes, counting what the video actually shows.
      for f = 1, 200 do
        if not crossed then H.hold(dir2, 1) else H.wait(1) end
        frames = frames + 1
        local rendering = (H.u8("ppu_mask") & 0x18) ~= 0
        local black, colour, distinct = isBlack()
        if not rendering then
          sawBlank = true
          if black then blackFrames = blackFrames + 1
          else nonBlackWhileBlank = nonBlackWhileBlank + 1 end
        end
        if H.u8("demo_map") ~= mapBefore and not crossed then
          -- RELEASE THE MOMENT THE MAP CHANGES. Holding on means the player
          -- keeps walking in the destination, and the "first visible frame"
          -- then shows wherever they have got to -- which made an earlier
          -- version of this check read a perfectly correct OAM position as a
          -- stale one.
          crossed = true
          H.release(0)
        end
        if crossed and sawBlank and rendering and not black then break end
      end
      H.release(2)

      -- §4 and §3: THE FIRST PRESENTED DESTINATION FRAME, SAMPLED BEFORE
      -- ANYTHING ELSE ADVANCES. The loop above breaks ON that frame, so
      -- everything below is read from it -- an earlier version advanced
      -- three frames first and compared the player's sprite position for
      -- stability, which §3 correctly objects to: a stale frame followed by
      -- a stale frame would have agreed with itself.
      --
      -- WHAT THIS CHECK CANNOT SEE, AND IT MISSED A REAL DEFECT THIS WAY.
      -- H.oam8 reads real sprite RAM, which is right, but this loop reads it
      -- at a FRAME BOUNDARY -- after that frame's NMI has already run its OAM
      -- DMA -- while emu.getScreenBuffer() returns the frame just RENDERED,
      -- drawn from OAM as it stood BEFORE that DMA. So video and sprite state
      -- here are one frame apart, and a composition that is stale for exactly
      -- one frame agrees with itself across the gap.
      --
      -- That is how the owner-reported sprite flash passed this file: every
      -- scene load displayed one frame drawn from the PREVIOUS map's OAM and
      -- these assertions all held. The defect is fixed (an OAM DMA before the
      -- unblank, see ppu_render_on) and the check that CAN see it is
      -- EmulatedTransitionSpriteComposition in tests/test_emulated_world.py,
      -- which samples at VBLANK_END under the Python emulator -- the instant
      -- that determines what the frame is drawn from. Mesen's Lua API offers
      -- no mid-frame sampling point here, so the assertions below are kept
      -- for what they DO prove -- arrival state, population size, no partial
      -- step -- and the one-frame question is answered by the other emulator
      -- rather than claimed here.
      --
      -- The comparison is against the WHOLE EXPECTED COMPOSITION, not just
      -- slot 0. `ms_prev` is the occupancy the engine published and
      -- `ent_drawn` is how many NPCs it placed, so the destination's
      -- composition is four entries for the player plus four per rendered
      -- NPC, occupying a contiguous prefix -- Lever 1's invariant.
      local occ = H.u8("ms_prev")
      local drawn = H.u8("ent_drawn")
      local live, hole = 0, false
      for slot = 0, 63 do
        local y = H.oam8(slot * 4)
        if y < 0xEF then
          live = live + 1
          if slot >= occ then hole = true end      -- live beyond the prefix
        elseif slot < occ then
          hole = true                              -- hidden inside it
        end
      end
      H.meta(label .. "_first_frame_oam",
             H.oam8(0) .. "," .. H.oam8(3))
      H.meta(label .. "_first_frame_live", live)
      H.meta(label .. "_first_frame_drawn", drawn)
      H.log("TRANS " .. label .. " FIRST VISIBLE FRAME: player slot 0 at ("
            .. H.oam8(3) .. "," .. H.oam8(0) .. "), " .. live
            .. " live entries, ms_prev " .. occ .. ", " .. drawn
            .. " NPCs rendered")

      H.checkEq(live, 4 * (1 + drawn),
                "transitions: " .. label .. " first visible frame holds "
                .. live .. " live OAM entries for the player plus " .. drawn
                .. " rendered NPCs, which should be " .. (4 * (1 + drawn))
                .. " -- a stale source-map composition would carry a "
                .. "different population")
      H.check(not hole,
              "transitions: " .. label .. " first visible frame's live "
              .. "entries are exactly the prefix 0.." .. (occ - 1)
              .. " -- a stale tail or a hole means the composition is not "
              .. "the destination's")
      H.checkEq(H.u8("player_step"), 0,
                "transitions: " .. label .. " first visible frame has the "
                .. "player at rest, so its sprite position is the arrival "
                .. "position and not a frame of movement")
      npcFramesSeen = npcFramesSeen + (drawn > 0 and 1 or 0)

      H.check(crossed, "transitions: " .. label .. " crossed")
      H.checkEq(nonBlackWhileBlank, 0,
                "transitions: " .. label .. " showed " ..
                nonBlackWhileBlank .. " NON-BLACK frames while rendering " ..
                "was disabled -- §3's colored-flash check, from actual " ..
                "video and not from the PPUMASK shadow")
      H.meta(label .. "_black_frames", blackFrames)
      H.meta(label .. "_total_frames", frames)
      H.log("TRANS " .. label .. " style " .. style ..
            ": " .. blackFrames .. " genuinely black frames, " ..
            frames .. " frames from the last step to the first visible " ..
            "destination frame")
    end
  end

  local m, x, y = pos()
  H.checkEq(m, MAP_IDS[route.to_map],
            "transitions: " .. label .. " arrived on the right map")
  H.checkEq(x, route.enter[1],
            "transitions: " .. label .. " arrived at the right x")
  H.checkEq(y, route.enter[2],
            "transitions: " .. label .. " arrived at the right y")
  H.checkEq(H.u8("player_dir"), DIRS[route.facing],
            "transitions: " .. label .. " faces the authored direction")
  H.checkEq(H.u8("player_step"), 0,
            "transitions: " .. label .. " arrived with no partial step")
  H.checkEq(H.u8("player_buffer"), 0xFF,
            "transitions: " .. label .. " arrived with no buffered direction")
  H.checkEq(H.u8("demo_errors"), 0,
            "transitions: " .. label .. " counted no engine error")
  H.checkEq(H.u8("str_overflow"), 0,
            "transitions: " .. label .. " refused no VRAM update")
  H.checkEq(H.u8("fade_refused"), 0,
            "transitions: " .. label .. " refused no fade palette write")
  return true
end

-- A route whose source map is the one we are standing in.
local function routeFrom(mapName, toName)
  for _, r in ipairs(ROUTES) do
    if r.from_map == mapName and (toName == nil or r.to_map == toName) then
      return r
    end
  end
  return nil
end

-- ---------------------------------------------------------------- the run

local function runStyle(style)
  H.log("==== transition style " .. style ..
        (style == STYLE_FADE and " (Candidate B, palette fade)"
                              or " (Candidate A, abrupt)") .. " ====")
  H.check(setStyle(style), "transitions: selected style " .. style)

  -- The §13 itinerary, both directions of every connection.
  -- A POPULATION WITH NPCs IN IT, so §3's "including relevant NPCs" is
  -- actually exercised. At boot the benchmark population is zero and every
  -- first-visible-frame check would compare a composition of the player
  -- alone -- which is the easy case and not the one that could carry a
  -- stale NPC from the source map. SELECT cycles the population; state 1 is
  -- two NPCs.
  for _ = 1, 4 do
    if H.u8("ent_state") == 1 then break end
    H.press("select")
  end
  H.checkEq(H.u8("ent_state"), 1,
            "transitions: selected the two-NPC population, so the "
            .. "first-visible-frame composition check covers NPCs")
  H.log("TRANS population: ent_state " .. H.u8("ent_state") .. ", "
        .. H.u8("ent_count") .. " active, " .. H.u8("ent_drawn")
        .. " rendered")

  -- THE ROUTES ARE ALREADY IN ITINERARY ORDER AND ALREADY CHAINED: each
  -- one's legs start from where the previous transition deposits the player,
  -- computed by the generator. So they are replayed in order, with no
  -- run-time routing and no assumption about where the player is.
  for _, r in ipairs(ROUTES) do
    local here = MAP_NAMES[H.u8("demo_map")]
    H.checkEq(here, r.from_map,
              "transitions: standing in " .. r.from_map ..
              " before its leg (itinerary order)")
    cross(r, style)
    H.screenshot(string.format("trans-style%d-%s-to-%s", style,
                               r.from_map, r.to_map))
  end
end

local function main()
  H.wait(40)
  H.check(selectLargeMapOff(), "transitions: at the starting map")
  H.checkEq(H.u8("demo_map"), MAP_IDS["village"],
            "transitions: the ROM boots into the village")
  H.checkEq(H.u8("trans_style"), STYLE_ABRUPT,
            "transitions: the abrupt style is the default at boot")

  -- ONE STYLE PER RUN, from a fresh boot. The generated routes are CHAINED
  -- -- each leg starts where the previous transition deposits the player --
  -- so a second itinerary in the same run would begin from wherever the
  -- first ended. `emu.reset` is absent in authentic mode, which is correct:
  -- driving the controller IS the authentic path. So the style comes in as
  -- an argument and the host runs the script twice.
  local style = tonumber(ARGS.style or "0")
  runStyle(style)

  H.check(npcFramesSeen > 0,
          "transitions: " .. npcFramesSeen .. " first-visible frames carried "
          .. "a rendered NPC. With none, the composition check only ever "
          .. "compared the player and §3's 'including relevant NPCs' was "
          .. "not exercised")
  H.meta("npc_first_frames", npcFramesSeen)

  H.checkEq(H.u16("missed_count"), 0,
            "transitions: no frame deadline was missed across the whole run")
  H.log("blackness reference colour: " .. tostring(blackRef))
end

H.mode("authentic")
H.run(main)
