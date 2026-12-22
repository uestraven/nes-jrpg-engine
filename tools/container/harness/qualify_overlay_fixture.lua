-- M2-E's scene overlay, exercised by a REAL CPU WRITER. FIXTURE-AUTHENTIC.
--
-- Assignment 021-C §5.2. The isolated overlay qualification ROM, running
-- unmodified under pinned Mesen: no emulated state is injected, no cheat
-- added, no save state loaded. What differs from `qualify_world_overlay.lua`
-- is the ARTIFACT, not the method.
--
-- WHY A FIXTURE IS NEEDED AT ALL. The production ROM has no battle-side
-- overlay writer, so its overlay simply keeps exploration's values through a
-- battle -- and a restoration claim made there would pass whether or not
-- reconstruction happened. This ROM carries `src/world/overlay_probe.s`,
-- which writes all 288 bytes through the approved aliases with executed 6502
-- instructions, reads all 288 back, and publishes the result. That is what
-- makes reconstruction observable without injecting anything.
--
-- EVIDENCE CLASS: evidence about the ENGINE MECHANISM, not about shipped
-- gameplay. An observation on a fixture ROM describes the engine in a state
-- no authored map can reach. CLAUDE.md §6c.
-- EXECUTION MODE: AUTHENTIC, on a fixture artifact. The ROM runs
-- unmodified and everything is driven through the controller; what differs
-- from the production item is the ARTIFACT, not the method. No emulated
-- memory is written, no state injected, no cheat added, no save state
-- loaded.
--
--
-- THE FIXTURE IS ABSENT FROM THE PRODUCTION ROM, and that is proved where it
-- can be proved: against the production linker map, by
-- `HostOverlayFixtureIsolation`. A script running inside the fixture cannot
-- demonstrate its own absence elsewhere; what it does assert is the converse
-- half -- that the writer IS present and DID run here, so that a build with
-- the hooks compiled out could not pass this item by doing nothing.

H.mode("authentic")

local BT_PHASE_OFF = 0
local BOV_BASE, BOV_END, BOV_SIZE = 0x04A2, 0x05C2, 288
local OVP_RESULT, OVP_MAGIC, OVP_PATTERNS = 284, 0x5A, 5
local ROUNDS = 3

local function settle()
  for _ = 1, 300 do
    if H.u8("player_step") == 0 and H.u8("demo_redraw") == 0 then return end
    H.wait(1)
  end
end

local function enterBattle()
  for _ = 1, 12 do
    if H.u8("bt_phase") ~= BT_PHASE_OFF then break end
    H.holdMany({ "select", "a" }, 4)
    H.holdMany({}, 6)
  end
  if H.u8("bt_phase") == BT_PHASE_OFF then return false end
  for _ = 1, 300 do
    H.wait(1)
    if H.u8("ppu_mask") ~= 0 and H.u8("fade_level") == 0 then
      H.wait(6); return true
    end
  end
  return false
end

local function exitBattle()
  for _ = 1, 12 do
    if H.u8("bt_phase") == BT_PHASE_OFF then break end
    H.press("start", 120)
    H.wait(20)
  end
  for _ = 1, 400 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_OFF and H.u8("demo_redraw") == 0
       and H.u8("ppu_mask") ~= 0 and H.u8("fade_level") == 0 then
      return true
    end
  end
  return false
end

local function frameColours()
  local buf = emu.getScreenBuffer()
  local seen, n = {}, 0
  for i = 1, 256 * 240, 7 do
    local c = buf[i] & 0xFFFFFF
    if not seen[c] then seen[c] = true; n = n + 1 end
  end
  return n
end

local function result()
  local at = BOV_BASE + OVP_RESULT
  return H.cpu8(at), H.cpu8(at + 1), H.cpu8(at + 2), H.cpu8(at + 3)
end

-- THE INDEPENDENT EXPECTATION, recomputed here from the pattern rule rather
-- than read out of the ROM's own table -- so a wrong table and a wrong write
-- cannot agree with each other. The fifth pattern is the address's own low
-- byte, which is why it is computed and not tabulated: a constant pattern
-- cannot distinguish a byte that was WRITTEN from one that already held that
-- value.
local CONSTANTS = { [0] = 0x00, [1] = 0xFF, [2] = 0xAA, [3] = 0x55 }
local function expected(index, offset)
  if index < 4 then return CONSTANTS[index] end
  return (BOV_BASE + offset) & 0xFF
end

H.run(function()
  H.wait(60)

  H.check(H.has("bov_base"), "fixture-alias-present-bov_base")
  H.checkEq(H.addr("bov_base"), BOV_BASE, "fixture-alias-base")
  H.checkEq(H.addr("bov_last"), BOV_END - 1, "fixture-alias-last")

  local partyBefore = {}
  for i = 0, 80 do partyBefore[i] = H.cpu8(H.addr("pty_id") + i) end
  local sramBefore = {}
  for i = 0, 31 do sramBefore[i] = H.sram(i) end

  local patternsSeen = {}
  local totalMismatch = 0

  for round = 1, ROUNDS do
    settle()
    local before = {
      map = H.u8("demo_map"), mtx = H.u8("player_mt_x"),
      mty = H.u8("player_mt_y"), dir = H.u8("player_dir"),
      cols = H.u16("str_cols"), rows = H.u16("str_rows"),
      lower = H.cpu8(BOV_BASE - 1), upper = H.cpu8(BOV_END),
    }

    H.check(enterBattle(), "fixture-battle-entered-round-" .. round)

    -- Let the writer run through several patterns. One pass per battle frame.
    for _ = 1, 40 do
      H.wait(2)
      local magic, index, mism, frames = result()
      if magic == OVP_MAGIC and frames > 0 then
        patternsSeen[index] = (patternsSeen[index] or 0) + 1
        totalMismatch = totalMismatch + mism
        H.checkEq(mism, 0, "fixture-writer-readback-pattern-" .. index
                  .. "-round-" .. round)
      end
    end

    local magic, index, mism, frames = result()
    H.checkEq(magic, OVP_MAGIC,
              "fixture-writer-ran-round-" .. round
              .. ": the magic in the overlay's result block")
    H.check(frames > 0, "fixture-writer-completed-a-pass-round-" .. round)
    H.check(index < OVP_PATTERNS, "fixture-writer-pattern-index-round-"
            .. round)

    -- ---- ALL 288 BYTES, AND BOTH ENDPOINTS EXPLICITLY ----
    -- The last four carry the result block, which the writer rewrites AFTER
    -- its pass, so the pattern is checked over bytes 0..283 and the endpoints
    -- are asserted individually: $04A2 by its pattern value and $05C1 as the
    -- result block's final byte, which only a pass that REACHED it could
    -- leave consistent.
    -- **ONE BYTE IS RELEASED BY THE WRITER ITSELF, AND 027-B IS WHY.**
    -- `cb_outcome` acquired a consumer: the scene leaves when it is
    -- non-zero, and the pattern writes $AA there -- so the fixture battle
    -- ended after three probe frames and 126 of these 284 bytes held
    -- reclaimed EXPLORATION state. `ovp_tick` clears it AFTER its read
    -- pass, so the byte is still written and still read back inside the
    -- pass, which is all 021-B section 5 requires; what it no longer does
    -- is survive to this frame-boundary sample. Excluded BY SYMBOL --
    -- naming the offset as a literal is how an exclusion comes to cover the
    -- wrong byte.
    local released = H.addr("cb_outcome") - BOV_BASE
    local wrong = 0
    for i = 0, OVP_RESULT - 1 do
      if i ~= released
         and H.cpu8(BOV_BASE + i) ~= expected(index, i) then
        wrong = wrong + 1
      end
    end
    H.checkEq(wrong, 0, "fixture-whole-range-holds-the-pattern-round-"
              .. round .. " (" .. wrong .. " of " .. OVP_RESULT .. " wrong)")
    H.checkEq(H.cpu8(BOV_BASE), expected(index, 0),
              "fixture-endpoint-04A2-written-round-" .. round)
    H.checkEq(H.cpu8(BOV_END - 1), frames,
              "fixture-endpoint-05C1-written-round-" .. round)

    -- Nothing immediately outside the range moved while the battle owned it.
    H.checkEq(H.cpu8(BOV_BASE - 1), before.lower,
              "fixture-lower-boundary-untouched-round-" .. round)
    H.checkEq(H.cpu8(BOV_END), before.upper,
              "fixture-upper-boundary-untouched-round-" .. round)

    H.screenshot("overlay-fixture-battle-round-" .. round)

    -- ---- THE RETURN ----
    H.check(exitBattle(), "fixture-battle-exited-round-" .. round)
    H.checkEq(H.u8("demo_map"), before.map, "fixture-return-map-round-"
              .. round)
    H.checkEq(H.u8("player_mt_x"), before.mtx, "fixture-return-x-round-"
              .. round)
    H.checkEq(H.u8("player_mt_y"), before.mty, "fixture-return-y-round-"
              .. round)
    H.checkEq(H.u8("player_dir"), before.dir, "fixture-return-facing-round-"
              .. round)
    H.checkEq(H.u8("fade_level"), 0, "fixture-return-not-faded-round-"
              .. round)
    H.check(H.u8("ppu_mask") ~= 0, "fixture-return-rendering-on-round-"
            .. round)

    -- RECONSTRUCTION, observed: the 256 shadow and mirror bytes no longer
    -- hold the writer's pattern, and the mirror is a copy of the shadow.
    local still = 0
    for i = 0, 255 do
      if H.cpu8(BOV_BASE + i) == expected(index, i) then still = still + 1 end
    end
    H.check(still < 256,
            "fixture-reconstruction-happened-round-" .. round
            .. " (" .. still .. " of 256 bytes still hold the pattern)")
    local mirrorBad = 0
    for i = 0, 127 do
      if H.cpu8(BOV_BASE + i) ~= H.cpu8(BOV_BASE + 128 + i) then
        mirrorBad = mirrorBad + 1
      end
    end
    H.checkEq(mirrorBad, 0,
              "fixture-mirror-is-a-copy-of-the-shadow-round-" .. round)
    H.checkEq(H.u8("str_staged"), 0,
              "fixture-staging-invalidated-round-" .. round)

    -- THE RESTORED FRAME IS NOT BLANK. A first version omitted this and
    -- round 1's screenshot came back a 258-byte PNG -- a uniform image,
    -- which is a black screen -- while all 199 checks passed. Rendering
    -- being enabled is not the same as a picture being on screen, and that
    -- is the exact defect class M2-D shipped past a passing qualification.
    H.check(frameColours() > 1,
            "fixture-restored-frame-is-not-blank-round-" .. round
            .. " (" .. frameColours() .. " distinct colours)")

    -- ---- SUBSEQUENT STREAMING ----
    -- THE MAP MUST NOT CHANGE UNDER THE WALK. The fixture boots on the
    -- 16x15 village, whose authored trigger is reachable from the spawn, and
    -- a transition mid-walk puts the capture inside a forced-blank scene
    -- load -- which is what produced that uniform frame.
    settle()
    local walkMap = H.u8("demo_map")
    H.hold("right", 120); H.holdMany({}, 1); settle()
    H.hold("down", 120); H.holdMany({}, 1); settle()
    H.checkEq(H.u8("str_failed"), 0, "fixture-no-refused-line-round-"
              .. round)
    H.checkEq(H.u16("str_overflow"), 0, "fixture-no-queue-refusal-round-"
              .. round)
    if H.u8("demo_map") == walkMap then
      H.check(frameColours() > 1,
              "fixture-frame-is-not-blank-after-streaming-round-" .. round)
    else
      -- A transition is a legitimate outcome of walking on a small map; it
      -- is reported rather than asserted against, and the frame check is
      -- skipped because the comparison would be against another map.
      H.log("INFO round " .. round .. ": the walk took an authored "
            .. "transition from map " .. walkMap .. " to "
            .. H.u8("demo_map") .. "; the post-streaming frame check does "
            .. "not apply")
      for _ = 1, 200 do
        H.wait(1)
        if H.u8("demo_redraw") == 0 and H.u8("ppu_mask") ~= 0
           and H.u8("fade_level") == 0 then break end
      end
      H.check(frameColours() > 1,
              "fixture-destination-frame-is-not-blank-round-" .. round)
    end
    H.screenshot("overlay-fixture-restored-round-" .. round)
  end

  -- ---- ALL FIVE PATTERNS ----
  local count = 0
  for i = 0, OVP_PATTERNS - 1 do
    if patternsSeen[i] then count = count + 1 end
    H.check(patternsSeen[i] ~= nil,
            "fixture-pattern-" .. i .. "-exercised")
  end
  H.checkEq(count, OVP_PATTERNS, "fixture-all-five-patterns-exercised")
  H.checkEq(totalMismatch, 0,
            "fixture-no-probe-mismatch-in-any-pass")

  -- ---- PARTY AND SHARED STATE ----
  local drift = 0
  for i = 0, 80 do
    if H.cpu8(H.addr("pty_id") + i) ~= partyBefore[i] then
      drift = drift + 1
    end
  end
  H.checkEq(drift, 0, "fixture-party-intact-all-81-bytes")
  local sramDrift = 0
  for i = 0, 31 do
    if H.sram(i) ~= sramBefore[i] then sramDrift = sramDrift + 1 end
  end
  H.checkEq(sramDrift, 0, "fixture-nvram-untouched")
  H.checkEq(H.u8("pty_bad"), 0, "fixture-no-invalid-party-request")
  H.checkEq(H.u8("wtext_bad"), 0, "fixture-no-invalid-text-request")
  H.checkEq(H.u8("demo_errors"), 0, "fixture-no-rejected-operation")
  H.checkEq(H.modeNow(), "authentic", "fixture-mode-stayed-authentic")
end)
