-- M2-E's scene overlay under DELIBERATE POISONING. **INSTRUMENTED.**
--
-- Assignment 021-C §5.3. Every observation in this script is made on a ROM
-- whose emulated memory this script has WRITTEN. **NOTHING HERE MAY BE
-- DESCRIBED AS UNMODIFIED GAMEPLAY**, and its evidence is written to the
-- instrumented directory for exactly that reason. CLAUDE.md §5.
--
-- WHY IT EXISTS ALONGSIDE THE AUTHENTIC ITEMS. The production ROM has no
-- battle-side overlay writer, so §5.1 forbids presenting its unchanged
-- memory during a battle as evidence that reconstruction survives
-- overwritten contents. The fixture supplies a real writer authentically;
-- this item supplies the patterns the fixture does not produce, ON THE
-- PRODUCTION ARTIFACT, which is the combination neither of the others gives.
-- EXECUTION MODE: INSTRUMENTED. This script WRITES emulated memory, on
-- purpose, to poison the overlay with patterns the production ROM cannot
-- produce for itself. Its evidence is written to the instrumented
-- directory and may never be cited as describing unmodified gameplay.
--
--
-- THE SAVE-RAM TRANSPORT IS NOT USED ANYWHERE IN THIS SCRIPT, and that is a
-- requirement rather than an omission: §5.3 forbids using it in any test
-- claiming NVRAM integrity, because the channel would overwrite the bytes
-- under test. `H.sramEcho` is never called here; save RAM is only READ.

H.mode("instrumented")

local BT_PHASE_OFF = 0
local BOV_BASE, BOV_END, BOV_SIZE = 0x04A2, 0x05C2, 288
local CPU = emu.memType.nesMemory

--: §6.2's prescribed set. `nil` is the address-dependent pattern.
local PATTERNS = { 0x00, 0xFF, 0xAA, 0x55, nil }
local LABELS = { "00", "FF", "AA", "55", "address" }

-- SETTLE MUST ALSO WAIT FOR A PENDING TRANSITION.
--
-- A first version waited only for `player_step` and `demo_redraw`. On a 16x15
-- map the per-round walk can step onto an authored trigger, and `settle`
-- then returned while `trans_pending` was set but `demo_redraw` had not yet
-- been raised -- so the round captured its reference palette on the OLD map
-- and compared it against the NEW one after the battle. Measured: 12 of 16
-- background palette bytes "wrong" on a correct build.
local function settle()
  for _ = 1, 400 do
    if H.u8("player_step") == 0 and H.u8("demo_redraw") == 0
       and H.u8("trans_pending") == 0 and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      return
    end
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

local function valueFor(pattern, offset)
  if pattern == nil then return (BOV_BASE + offset) & 0xFF end
  return pattern
end

--: THE POISON. This is the write that makes the whole script instrumented.
local function poison(pattern)
  for i = 0, BOV_SIZE - 1 do
    emu.write(BOV_BASE + i, valueFor(pattern, i), CPU)
  end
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

local function liveSprites()
  local n = 0
  for i = 0, 63 do if H.oam8(i * 4) < 0xEF then n = n + 1 end end
  return n
end

H.run(function()
  H.wait(60)

  local partyBefore = {}
  for i = 0, 80 do partyBefore[i] = H.cpu8(H.addr("pty_id") + i) end
  local sramBefore = {}
  for i = 0, 63 do sramBefore[i] = H.sram(i) end
  local protBefore = H.u8("mmc3_ram_prot")

  for idx = 1, #LABELS do
    local label = LABELS[idx]
    local pattern = PATTERNS[idx]
    settle()
    local before = {
      map = H.u8("demo_map"), mtx = H.u8("player_mt_x"),
      mty = H.u8("player_mt_y"), dir = H.u8("player_dir"),
      lower = H.cpu8(BOV_BASE - 1), upper = H.cpu8(BOV_END),
      cols = H.u16("str_cols"), rows = H.u16("str_rows"),
    }
    local bgBefore = {}
    for i = 0, 15 do bgBefore[i] = H.ppu8(0x3F00 + i) end

    H.check(enterBattle(), "poison-" .. label .. "-battle-entered")

    -- ---- POISON, and prove the injection took ----
    poison(pattern)
    local took = 0
    for i = 0, BOV_SIZE - 1 do
      if H.cpu8(BOV_BASE + i) == valueFor(pattern, i) then took = took + 1 end
    end
    H.checkEq(took, BOV_SIZE, "poison-" .. label .. "-injection-took")

    -- Nothing immediately outside the overlay was reached by the fill.
    H.checkEq(H.cpu8(BOV_BASE - 1), before.lower,
              "poison-" .. label .. "-lower-boundary-untouched")
    H.checkEq(H.cpu8(BOV_END), before.upper,
              "poison-" .. label .. "-upper-boundary-untouched")

    -- ---- 027-B: RELEASE THE ONE BYTE THAT IS A SCENE-LIFECYCLE INPUT ----
    -- **ALL 288 BYTES WERE POISONED AND THE CHECK ABOVE PROVES IT; THIS
    -- RETURNS ONE OF THEM.** `cb_outcome` acquired a consumer at 027-B --
    -- the battle leaves when it is non-zero -- so every pattern but $00
    -- concluded the battle, and `poison-*-battlefield-still-rendered`
    -- measured a faded, departing scene: one colour in the frame, reported
    -- as a black screen. That is the exit working, not the poison being
    -- survived. The question this item asks is whether the BATTLE survives
    -- arbitrary contents of its own working memory, which needs a battle
    -- still on screen to ask it of.
    emu.write(H.addr("cb_outcome"), 0, CPU)

    H.wait(20)
    H.check(H.u8("bt_phase") ~= BT_PHASE_OFF,
            "poison-" .. label .. "-battle-survived-the-poison")
    H.check(frameColours() > 1,
            "poison-" .. label .. "-battlefield-still-rendered")

    -- ---- THE RETURN ----
    H.check(exitBattle(), "poison-" .. label .. "-battle-exited")

    -- RECONSTRUCTION of the 256, and INVALIDATION of the 32 -- distinguished,
    -- because claiming all 288 are rewritten would be false.
    local still = 0
    for i = 0, 255 do
      if H.cpu8(BOV_BASE + i) == valueFor(pattern, i) then still = still + 1 end
    end
    H.check(still < 256, "poison-" .. label
            .. "-256-reconstructed (" .. still .. " still poisoned)")
    local mirrorBad = 0
    for i = 0, 127 do
      if H.cpu8(BOV_BASE + i) ~= H.cpu8(BOV_BASE + 128 + i) then
        mirrorBad = mirrorBad + 1
      end
    end
    H.checkEq(mirrorBad, 0, "poison-" .. label .. "-mirror-copies-shadow")
    H.checkEq(H.u8("str_staged"), 0,
              "poison-" .. label .. "-32-staging-bytes-invalidated")

    -- ISOLATION and RESTORATION.
    H.checkEq(H.u8("demo_map"), before.map, "poison-" .. label .. "-map")
    H.checkEq(H.u8("player_mt_x"), before.mtx, "poison-" .. label .. "-x")
    H.checkEq(H.u8("player_mt_y"), before.mty, "poison-" .. label .. "-y")
    H.checkEq(H.u8("player_dir"), before.dir, "poison-" .. label .. "-facing")
    H.checkEq(H.cpu8(BOV_BASE - 1), before.lower,
              "poison-" .. label .. "-lower-boundary-after-return")
    H.checkEq(H.cpu8(BOV_END), before.upper,
              "poison-" .. label .. "-upper-boundary-after-return")

    -- SUBSEQUENT RENDERING, from the framebuffer.
    -- THE PALETTE IS A PROPERTY OF THE MAP, so the comparison is only valid
    -- while the map has not changed. The map assertion above already failed
    -- if it did, so this is a guard against comparing two different maps'
    -- palettes and calling the difference a defect.
    local bad = 0
    for i = 0, 15 do
      if H.ppu8(0x3F00 + i) ~= bgBefore[i] then bad = bad + 1 end
    end
    H.checkEq(bad, 0, "poison-" .. label .. "-background-palette-restored")
    H.checkEq(H.u8("demo_map"), before.map,
              "poison-" .. label .. "-palette-compared-on-the-same-map")
    H.check(frameColours() > 1,
            "poison-" .. label .. "-restored-frame-is-not-blank")
    H.check(liveSprites() > 0, "poison-" .. label .. "-oam-composed")
    H.checkEq(H.u8("fade_level"), 0, "poison-" .. label .. "-not-faded")
    H.screenshot("overlay-poison-" .. label .. "-restored")

    -- SUBSEQUENT STREAMING.
    -- SHORT LEGS, AND THERE AND BACK. A long one-way walk on a 16x15 map
    -- reaches an authored trigger, which puts the next capture inside a
    -- forced-blank scene load; the first version produced a uniform frame
    -- that way. A transition is still a legitimate outcome, so it is
    -- reported and the cross-map frame check is skipped rather than failed.
    settle()
    local walkMap = H.u8("demo_map")
    H.hold("right", 48); H.holdMany({}, 1); settle()
    H.hold("left", 48); H.holdMany({}, 1); settle()
    H.checkEq(H.u8("str_failed"), 0, "poison-" .. label .. "-no-refused-line")
    H.checkEq(H.u16("str_overflow"), 0,
              "poison-" .. label .. "-no-queue-refusal")
    if H.u8("demo_map") == walkMap then
      H.check(frameColours() > 1,
              "poison-" .. label .. "-frame-is-not-blank-after-streaming")
    else
      H.log("INFO " .. label .. ": the walk took an authored transition from "
            .. "map " .. walkMap .. " to " .. H.u8("demo_map")
            .. "; the cross-map frame check does not apply")
      settle()
      H.check(frameColours() > 1,
              "poison-" .. label .. "-destination-frame-is-not-blank")
    end
  end

  -- ---- PERSISTENT STATE, ACROSS EVERY ROUND ----
  local drift = 0
  for i = 0, 80 do
    if H.cpu8(H.addr("pty_id") + i) ~= partyBefore[i] then
      drift = drift + 1
    end
  end
  H.checkEq(drift, 0, "poison-party-intact-all-81-bytes")

  -- NVRAM AND ITS PROTECTION REGISTER. Read only; the save-RAM transport is
  -- deliberately never used in this script, so these bytes are untouched by
  -- the reporting mechanism itself.
  local sramDrift = 0
  for i = 0, 63 do
    if H.sram(i) ~= sramBefore[i] then sramDrift = sramDrift + 1 end
  end
  H.checkEq(sramDrift, 0, "poison-nvram-untouched-by-any-battle")
  H.checkEq(H.u8("mmc3_ram_prot"), protBefore,
            "poison-nvram-write-protection-unchanged")
  H.checkEq(H.u8("pty_bad"), 0, "poison-no-invalid-party-request")
  H.checkEq(H.u8("demo_errors"), 0, "poison-no-rejected-operation")
  H.log("INFO INSTRUMENTED EVIDENCE. Every observation above was made after "
        .. "this script wrote emulated memory. It must not be cited as "
        .. "describing unmodified gameplay.")
end)
