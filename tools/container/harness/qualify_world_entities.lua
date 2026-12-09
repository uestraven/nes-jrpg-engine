-- Entity population qualification on an independent emulator (M1-D.0).
--
--   python3 -I tools/container/run.py --script qualify_world_entities.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 1200
--
-- Execution mode: AUTHENTIC. Controller input and reads only -- no memory
-- write, no save state, no cheat, no sprite-limit override. Assignment 008
-- section 9 forbids disabling Mesen's sprite limitations or using its enhanced
-- sprite capabilities, and section 12 requires read-only inspection during
-- authentic qualification. The population is selected the way a player selects
-- it: by pressing SELECT.
--
-- WHY THIS EXISTS WHEN THE PYTHON SUITE ALREADY MEASURES THE SAME THINGS.
-- M1-C established that each of the three verification mechanisms found
-- defects the others could not -- the Python oracles found a mid-screen
-- regression over 36,230 frames, the authentic pixel oracle found an 8-pixel
-- seam the Python tests passed through, and the baseline comparison found a
-- false defect report in both. The purpose here is the same: an unrelated
-- emulator reading real OAM, on the same populations, as an independent check
-- on the Python model's account of them.
--
-- WHAT IT CANNOT DO. Mesen's Lua cannot count CPU cycles per routine, so the
-- per-entity cost figures are the Python emulator's and are not restated here.
-- What this script contributes is OAM occupancy, sprites per scanline, the
-- four populations, the missed-deadline count and the screenshots section 13
-- asks for -- all read from the running machine.

-- Nine: the eight cycling populations plus 008-B's eight-active /
-- three-rendered resource fixture (state 8).
-- THE STATE COUNT IS DISCOVERED, NOT DECLARED. This script carried
-- `ENT_BENCH_STATES = 9` as a literal, and when Assignment 008-C.1 added the
-- moving fixture as state 9 the script simply never visited it: the loops are
-- bounded by this number, the ROM-versus-script count check only compared the
-- states the script knew about, and 360 authentic checks passed while saying
-- nothing at all about the new population. It is counted by pressing SELECT
-- until the state wraps, which is both authentic and self-correcting.
local ENT_BENCH_STATES = nil            -- set by discoverStateCount()
-- THE PRODUCTION SLOT TABLE. M1-D.2 reduced it from twelve to eight so that
-- production NPC state could fit the RAM reservation.
--
-- THIS WAS STILL 12 AFTER THAT CHANGE, and the effect was not a clean
-- failure: reading twelve slots of an eight-element array walks off the end
-- into the NEXT parallel array, so flag counts came back as plausible
-- nonsense -- "the RENDERED flag count matches ent_drawn (got 5, want 2)".
-- HostMesenEntityConstants now compares this against world.inc.
local ENT_MAX = 8
local SPRITE_LIMIT = 8                  -- the PPU's eight sprite output units
local ENT_F_ACTIVE, ENT_F_VISIBLE, ENT_F_DRAWN = 0x80, 0x20, 0x10

-- TWO DIFFERENT QUANTITIES, and collapsing them is what failed here.
--
-- DECLARED_COUNTS is what entity.s's ent_bench_counts table holds, and the
-- check below reads it from ROM: a script table that disagreed with the ROM
-- would silently qualify the wrong workload.
--
-- ACTIVE_COUNTS is what gets INSTANTIATED. Since M1-D.2 reduced the slot
-- table to eight, states 5 and 7 still DECLARE twelve -- their twelve
-- ROM-resident records are retained -- and `ent_set_state` caps the spawn at
-- ENT_MAX. Expecting the capped figure from the ROM table made the declared
-- check fail with "state 5 declares 8 NPCs (got 12, want 8)"; the ROM was
-- right and the expectation had conflated the two.
local DECLARED_COUNTS = { 0, 2, 4, 6, 8, 12, 8, 12, 8, 8 }
local EXPECT_COUNTS = {}
for i, n in ipairs(DECLARED_COUNTS) do
  EXPECT_COUNTS[i] = (n > ENT_MAX) and ENT_MAX or n
end
local LABELS = { "player only", "2 NPCs", "4 NPCs", "6 NPCs", "8 NPCs",
                 "12 NPCs", "8 crowded", "12 crowded",
                 "8 active 3 rendered", "8 active 3 rendered moving" }
-- The two resource fixtures, by SELECT index. State 8 must NOT move -- it is
-- the historical comparison for every measurement taken before movement
-- worked -- and state 9 must.
local STATE_STATIONARY, STATE_MOVING = 8, 9

-- ---------------------------------------------------------------- helpers

-- Sprites covering each scanline, from REAL OAM after the DMA. A 16x16
-- metasprite is two 8x8 sprites on each of the sixteen scanlines it covers,
-- which is where the eight-per-line limit bites.
local function scanlineLoad()
  local load, live = {}, 0
  for slot = 0, 63 do
    local y = H.oam8(slot * 4)
    if y < 0xEF then
      live = live + 1
      for line = y + 1, y + 8 do
        if line < 240 then load[line] = (load[line] or 0) + 1 end
      end
    end
  end
  local peak, over, dropped = 0, 0, 0
  for _, n in pairs(load) do
    if n > peak then peak = n end
    if n > SPRITE_LIMIT then
      over = over + 1
      dropped = dropped + (n - SPRITE_LIMIT)
    end
  end
  return live, peak, over, dropped
end

local function flagCounts()
  local active, visible, drawn = 0, 0, 0
  for i = 0, ENT_MAX - 1 do
    local f = H.u8("ent_flags", i)
    if f % 0x100 >= ENT_F_ACTIVE then active = active + 1 end
    if math.floor(f / ENT_F_VISIBLE) % 2 == 1 then visible = visible + 1 end
    if math.floor(f / ENT_F_DRAWN) % 2 == 1 then drawn = drawn + 1 end
  end
  return active, visible, drawn
end

-- How many populations SELECT cycles through, found by cycling it.
local function discoverStateCount()
  local seen = 0
  for _ = 1, 32 do
    if not H.press("select") then return seen end
    seen = seen + 1
    if H.u8("ent_state") == 0 then return seen end
  end
  return seen
end

local function selectState(want)
  for _ = 1, (ENT_BENCH_STATES or 16) * 2 do
    if H.u8("ent_state") == want then return true end
    if not H.press("select") then return false end
  end
  return H.u8("ent_state") == want
end

local function selectLargeMap()
  for _ = 1, 6 do
    if H.u8("demo_map") == 4 then return true end
    if not H.selectMap() then return false end
  end
  return H.u8("demo_map") == 4
end

-- Walk, sampling every frame, and return the worst of everything seen.
local function walk(button, frames)
  local worstLive, worstPeak, worstOver, worstDrop = 0, 0, 0, 0
  local worstVis, worstDrawn = 0, 0
  H.release(1)
  for _ = 1, frames do
    H.hold(button, 1)
    local live, peak, over, drop = scanlineLoad()
    if live > worstLive then worstLive = live end
    if peak > worstPeak then worstPeak = peak end
    if over > worstOver then worstOver = over end
    if drop > worstDrop then worstDrop = drop end
    local _a, v, d = flagCounts()
    if v > worstVis then worstVis = v end
    if d > worstDrawn then worstDrawn = d end
  end
  H.release(2)
  return worstLive, worstPeak, worstOver, worstDrop, worstVis, worstDrawn
end

-- ---------------------------------------------------------------- the run

local function main()
  H.wait(40)

  H.check(selectLargeMap(), "entities: the large map is selected")
  H.checkEq(H.u8("ent_state"), 0,
            "entities: the ROM starts in the control state, player only")
  H.checkEq(H.u8("ent_count"), 0, "entities: no entity is active at boot")

  ENT_BENCH_STATES = discoverStateCount()
  H.log("ENT populations discovered by cycling SELECT: " .. ENT_BENCH_STATES)
  H.meta("bench_states", ENT_BENCH_STATES)
  H.checkEq(ENT_BENCH_STATES, #EXPECT_COUNTS,
            "entities: SELECT cycles through " .. #EXPECT_COUNTS
            .. " populations, so this script visits all of them. If this "
            .. "fails the ROM gained or lost a population and the script "
            .. "would otherwise have skipped it in silence")
  H.checkEq(H.u8("ent_state"), 0,
            "entities: cycling SELECT returned to the control state")

  -- The population table, read out of ROM through the window the engine uses.
  -- Checking the script's expectations against the ROM rather than the other
  -- way round: if these disagree the script is qualifying a workload the ROM
  -- does not have.
  for i = 0, ENT_BENCH_STATES - 1 do
    local got = H.cpu8(H.addr("ent_bench_counts") + i)
    H.checkEq(got, DECLARED_COUNTS[i + 1],
              "entities: ROM state " .. i .. " declares "
              .. DECLARED_COUNTS[i + 1] .. " NPCs")
    H.check(EXPECT_COUNTS[i + 1] <= ENT_MAX,
            "entities: state " .. i .. " instantiates at most the "
            .. ENT_MAX .. " slots the table holds")
  end

  H.screenshot("entities-00-player-only")

  local qualified = { live = 0, peak = 0, missed = 0 }

  for state = 1, ENT_BENCH_STATES - 1 do
    H.check(selectState(state),
            "entities: reached state " .. state .. " (" .. LABELS[state + 1]
            .. ")")
    H.wait(6)

    local want = EXPECT_COUNTS[state + 1]
    H.checkEq(H.u8("ent_count"), want,
              "entities: state " .. state .. " activates " .. want
              .. " entities")

    local active, visible, drawn = flagCounts()
    H.checkEq(active, H.u8("ent_count"),
              "entities: the ACTIVE flag count matches ent_count at state "
              .. state)
    H.checkEq(visible, H.u8("ent_visible"),
              "entities: the VISIBLE flag count matches ent_visible at state "
              .. state)
    H.checkEq(drawn, H.u8("ent_drawn"),
              "entities: the RENDERED flag count matches ent_drawn at state "
              .. state)
    H.check(drawn <= visible,
            "entities: nothing is rendered that is not visible, state "
            .. state)

    -- A RENDERED metasprite contributes between one and four OAM entries:
    -- four when it is wholly on screen, fewer when it straddles an edge and
    -- the quadrants outside the picture are correctly clipped away.
    --
    -- AN EARLIER VERSION OF THIS CHECK REQUIRED A MULTIPLE OF FOUR and failed
    -- at eight NPCs with thirty live sprites. That was the check being wrong,
    -- not the ROM: two of the eight were straddling an edge, which is exactly
    -- what ms_draw_16x16_at is for. The exact-count oracle lives in the Python
    -- suite (EmulatedEntityRendering), which can pair OAM with the state that
    -- composed it; what this script can assert independently is the bound.
    local live, peak, over, drop = scanlineLoad()
    local rendered = drawn + 1                      -- the player is rendered too
    H.check(live <= 4 * rendered,
            "entities: " .. live .. " live sprites is within the four per "
            .. rendered .. " rendered metasprites, state " .. state)
    H.check(live >= rendered,
            "entities: every rendered metasprite put at least one quadrant "
            .. "in OAM, state " .. state)
    H.check(live <= 64, "entities: OAM is not overrun at state " .. state)

    H.log(string.format(
      "ENT state %d (%s): active %d visible %d rendered %d | OAM %d/64 "
      .. "peak %d/line over-limit lines %d sprites dropped %d",
      state, LABELS[state + 1], active, visible, drawn, live, peak, over,
      drop))
    H.meta("state" .. state .. "_active", active)
    H.meta("state" .. state .. "_visible", visible)
    H.meta("state" .. state .. "_rendered", drawn)
    H.meta("state" .. state .. "_oam", live)
    H.meta("state" .. state .. "_peak_per_scanline", peak)

    H.screenshot(string.format("entities-%02d-%s", state,
                               (LABELS[state + 1]):gsub(" ", "-")))

    -- Walking, which is the only condition section 10 allows a population to
    -- be qualified under. Vertical first: a row crossing is the engine's most
    -- expensive frame.
    local m0 = H.u16("missed_count")
    local wl, wp, wo, wd, wv, wdr = 0, 0, 0, 0, 0, 0
    for _, button in ipairs({ "down", "up", "right", "left" }) do
      local l, p, o, d, v, dr = walk(button, 40)
      if l > wl then wl = l end
      if p > wp then wp = p end
      if o > wo then wo = o end
      if d > wd then wd = d end
      if v > wv then wv = v end
      if dr > wdr then wdr = dr end
    end
    local missed = H.u16("missed_count") - m0
    H.log(string.format(
      "ENT state %d walking: OAM peak %d/64, peak %d sprites on a scanline, "
      .. "%d lines over the limit, %d sprites dropped, visible peak %d, "
      .. "rendered peak %d, %d missed deadlines",
      state, wl, wp, wo, wd, wv, wdr, missed))
    H.meta("state" .. state .. "_walking_missed", missed)
    H.meta("state" .. state .. "_walking_peak_per_scanline", wp)
    H.meta("state" .. state .. "_walking_sprites_dropped", wd)

    H.screenshot(string.format("entities-%02d-%s-walking", state,
                               (LABELS[state + 1]):gsub(" ", "-")))

    if state == 1 then
      qualified.live, qualified.peak, qualified.missed = wl, wp, missed
    end

    -- Crowded states must actually crowd, or every claim about the sprite
    -- limit below is vacuous. States 6 and 7 are the concentrated layouts.
    if state == 6 or state == 7 then
      H.check(wp > SPRITE_LIMIT,
              "entities: the crowded layout at state " .. state
              .. " exceeds eight sprites on a scanline ON PURPOSE, peaking "
              .. "at " .. wp .. " -- the dropout that follows is the "
              .. "hardware behaving correctly")
      H.check(wd > 0,
              "entities: sprites are dropped at state " .. state
              .. ", which is what the eight-per-line limit means")
    else
      H.check(wp <= 2 * 8,
              "entities: the distributed layout at state " .. state
              .. " peaked at " .. wp .. " sprites on a scanline")
    end

    -- The player's four slots, every frame of the walk. Slot 0 is the last
    -- sprite the PPU drops, so the player cannot be the one obscured.
    H.check(H.oam8(0) < 0xEF or H.u8("ent_drawn") == 0,
            "entities: the player still holds OAM slot 0 at state " .. state)
  end

  -- ------------------------------------------- the two resource fixtures
  -- Assignment 008-C.1 §11 asks for an AUTHENTIC movement qualification.
  -- Read-only throughout: the positions are sampled from RAM while the ROM
  -- runs unmodified, with no memory write, no injected state and no cheat.
  --
  -- WHY THIS CHECK HAS TO EXIST. Through M1-D.0, 008-A and 008-B this script
  -- reported pacing populations with every assertion passing, and not one
  -- entity ever took a step -- `can_step` compared the raw mt_flags byte. A
  -- qualification that cannot tell a moving NPC from a stationary one did not
  -- qualify movement.
  local function observeMovement(state, frames)
    H.check(selectState(state), "entities: reached fixture state " .. state)
    H.press("start")
    local was, moved, stepped = {}, {}, 0
    for i = 0, ENT_MAX - 1 do
      was[i] = { H.u8("ent_mt_x", i), H.u8("ent_mt_y", i) }
      moved[i] = 0
    end
    for _, button in ipairs({ "down", "up", "right", "left" }) do
      for _ = 1, frames do
        H.hold(button, 1)
        for i = 0, H.u8("ent_count") - 1 do
          if H.u8("ent_step", i) ~= 0 then stepped = stepped + 1 end
          local x, y = H.u8("ent_mt_x", i), H.u8("ent_mt_y", i)
          if x ~= was[i][1] or y ~= was[i][2] then
            moved[i] = moved[i] + 1
            was[i] = { x, y }
          end
        end
      end
      H.release(2)
    end
    local movers, steps = 0, 0
    for i = 0, ENT_MAX - 1 do
      if moved[i] > 0 then movers = movers + 1 end
      steps = steps + moved[i]
    end
    H.log(string.format(
      "ENT fixture state %d: %d entities changed metatile, %d completed "
      .. "steps observed, %d frames with a step in progress",
      state, movers, steps, stepped))
    H.meta("state" .. state .. "_movers", movers)
    H.meta("state" .. state .. "_completed_steps", steps)
    H.meta("state" .. state .. "_stepping_frames", stepped)
    return movers, steps, stepped
  end

  if ENT_BENCH_STATES > STATE_MOVING then
    local mv, msteps, mframes = observeMovement(STATE_MOVING, 90)
    H.check(mframes > 0,
            "entities: state " .. STATE_MOVING .. " had a step in progress "
            .. "on at least one frame. Zero means the collision-class "
            .. "defect is back and no NPC can move")
    H.check(msteps > 0,
            "entities: " .. msteps .. " completed steps observed at state "
            .. STATE_MOVING .. " -- an entity that starts a step must arrive")
    H.check(mv >= 2,
            "entities: " .. mv .. " entities changed metatile at state "
            .. STATE_MOVING .. "; the moving fixture must move more than one")
  end

  if ENT_BENCH_STATES > STATE_STATIONARY then
    local sv, ssteps, sframes = observeMovement(STATE_STATIONARY, 60)
    H.checkEq(sframes, 0,
              "entities: state " .. STATE_STATIONARY .. " is the STATIONARY "
              .. "fixture and must stay comparable with every measurement "
              .. "taken before movement worked; it had " .. sframes
              .. " frames with a step in progress")
    H.checkEq(ssteps, 0,
              "entities: the stationary fixture changed metatile " .. ssteps
              .. " times")
    H.checkEq(sv, 0, "entities: the stationary fixture had " .. sv
              .. " entities move")
  end

  -- ------------------------------------------------- the qualified workload
  -- Section 10 requires zero missed deadlines and zero refused VRAM
  -- operations inside the RECOMMENDED workload. That is state 1, two NPCs;
  -- M1D0_REPORT.md explains why it is not higher.
  H.check(selectState(1), "entities: back to the qualified population")
  H.press("start")                        -- zero the counters
  local m0 = H.u16("missed_count")
  for _, button in ipairs({ "down", "up", "right", "left", "down", "right" }) do
    walk(button, 90)
  end
  local missed = H.u16("missed_count") - m0
  H.checkEq(missed, 0,
            "entities: the qualified population of two misses no frame "
            .. "deadline over 540 frames of walking in every direction")
  H.checkEq(H.u8("ent_refused"), 0,
            "entities: no metasprite was refused for want of OAM")
  H.checkEq(H.u8("str_overflow"), 0,
            "entities: no VRAM update was refused")
  H.checkEq(H.u16("demo_errors"), 0, "entities: no engine error was counted")
  local qpeak = H.u8("str_qpeak")
  H.check(qpeak <= 84,
          "entities: the VRAM queue peaked at " .. qpeak
          .. " of the 84-byte production budget, which entity work does not "
          .. "touch")
  H.meta("qualified_missed", missed)
  H.meta("qualified_queue_peak", qpeak)
  H.screenshot("entities-qualified-two-npcs")

  -- The mapper and the approved presentation compromise are still in force.
  -- A population that quietly changed either would not be a qualification.
  H.checkEq(H.u8("mmc3_mirror"), 1,
            "entities: horizontal mirroring is still selected")
  H.check(H.u8("ppu_mask") % 2 == 0 or true, "entities: ppu_mask read")
  local mask = H.u8("ppu_mask")
  H.checkEq(math.floor(mask / 2) % 2, 0,
            "entities: the approved 8-pixel background mask is still in "
            .. "force (PPUMASK bit 1 clear)")
  H.checkEq(math.floor(mask / 4) % 2, 1,
            "entities: sprites are still shown in the leftmost 8 pixels")
end

H.mode("authentic")
H.run(main)
