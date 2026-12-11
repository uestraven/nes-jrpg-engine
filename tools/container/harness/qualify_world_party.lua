-- M2-C persistent party state, on an independent emulator.
--
-- Assignment 019 §6 and §8. What this item adds over the emulated tests is
-- an UNRELATED emulator and AUTHENTIC execution: the probe scripts itself
-- from `frame_count`, this script drives nothing but the map selector, and
-- every value it checks is read out of RAM.
--
-- THE EXPECTED VALUES ARE COMPUTED HERE, from the contract. Not read from
-- the generated header, not taken from the probe. The authored roster's
-- maxima are the one thing this script cannot derive -- they are content --
-- so it checks them for CONSISTENCY (slot s's HP_MAX equals what it equalled
-- before the transitions) rather than for a particular number, and
-- tests/test_emulated_party.py checks the numbers against the JSON.
--
-- EXECUTION MODE: AUTHENTIC, and it can be. Everything needed is observable
-- from outside: the party arrays, the probe's counters and the refusal count
-- are all in RAM, and the only input is the map selector gesture, which is
-- ordinary gameplay. No emulated memory is written, no state is injected, no
-- cheat is added and no save state is loaded.
--
-- The cases that CANNOT be reached authentically -- an out-of-range member
-- index, an invalid field id, a value too wide for its field -- are covered
-- by the INSTRUMENTED emulated tests and labelled as such there. The probe
-- does make four deliberate out-of-range calls at setup, and this script
-- checks the resulting count.

H.mode("authentic")

local PTY_MAX = 4
local PTY_EMPTY = 0xFF
-- Field ids, from src/world/world.inc.
local PF_ID, PF_LEVEL, PF_XP, PF_HP = 0, 1, 2, 3
-- The probe's known pattern, from src/world/party_probe.s.
local HP_BASE, MP_BASE, XP_BASE, LEVEL_BASE = 100, 200, 1000, 5
local CANARY, CANARY_LEN = 0xA5, 8
local PERIOD = 64
-- ptp_init makes exactly four deliberate out-of-range calls.
local EXPECTED_BAD = 4

-- Read a party field straight out of RAM. DELIBERATELY NOT through
-- party_get: a check that used the routine it is checking could not tell a
-- correct value from a consistently wrong address.
local function field(base, slot)
  return H.u8(base, slot)
end

local function field16(baseLo, slot)
  return H.u8(baseLo, slot) + H.u8(baseLo, slot + PTY_MAX) * 256
end

local function listStr(a)
  local p = {}
  for i = 1, #a do p[i] = tostring(a[i]) end
  return table.concat(p, ",")
end

local function snapshot()
  local s = {}
  for slot = 0, PTY_MAX - 1 do
    s[slot] = {
      id = field("pty_id", slot),
      level = field("pty_level", slot),
      atk = field("pty_atk", slot),
      status = field("pty_status", slot),
      hp = field16("pty_hp_lo", slot),
      mp = field16("pty_mp_lo", slot),
      xp = field16("pty_xp_lo", slot),
      hpmax = field16("pty_hpmax_lo", slot),
      mpmax = field16("pty_mpmax_lo", slot),
    }
  end
  return s
end

local function sameSnapshot(a, b)
  for slot = 0, PTY_MAX - 1 do
    for k, v in pairs(a[slot]) do
      if b[slot][k] ~= v then
        return false, slot, k, v, b[slot][k]
      end
    end
  end
  return true
end

H.run(function()
  -- SIXTY FRAMES. `load_scene` is 825,256 cycles -- 27.7 frames of forced
  -- blank -- and `ptp_init` runs BEFORE it, so the party is already set up;
  -- but the first verification pass needs a frame counter multiple of 64.
  H.wait(PERIOD + 32)

  H.check(H.u8("ptp_setup_done") == 1,
          "party-setup-ran: ptp_setup_done is " ..
          H.u8("ptp_setup_done") .. "; the probe's setup never completed")

  -- ---- four-member capacity, from the authored roster plus two ----
  local ids = {}
  for slot = 0, PTY_MAX - 1 do ids[slot + 1] = field("pty_id", slot) end
  local full = true
  for slot = 0, PTY_MAX - 1 do
    if ids[slot + 1] ~= slot then full = false end
  end
  H.check(full,
          "party-four-members: the slots hold character ids " ..
          listStr(ids) .. "; the probe fills every slot, so 0,1,2,3 is " ..
          "what a party of four looks like")

  -- ---- the known pattern, computed here ----
  for slot = 0, PTY_MAX - 1 do
    local hp = field16("pty_hp_lo", slot)
    H.check(hp == HP_BASE + slot,
            "party-hp-slot" .. slot .. ": HP is " .. hp .. ", the pattern " ..
            "says " .. (HP_BASE + slot))
    local mp = field16("pty_mp_lo", slot)
    H.check(mp == MP_BASE + slot,
            "party-mp-slot" .. slot .. ": MP is " .. mp .. ", the pattern " ..
            "says " .. (MP_BASE + slot))
    local xp = field16("pty_xp_lo", slot)
    H.check(xp == XP_BASE + slot,
            "party-xp-slot" .. slot .. ": XP is " .. xp .. ", the pattern " ..
            "says " .. (XP_BASE + slot) .. " -- a 16-bit field whose high " ..
            "byte is 3")
    local lv = field("pty_level", slot)
    H.check(lv == LEVEL_BASE + slot,
            "party-level-slot" .. slot .. ": level is " .. lv ..
            ", the pattern says " .. (LEVEL_BASE + slot))
  end

  -- ---- the 16-bit width is exercised by CONTENT ----
  -- One authored character carries 999, which needs ten bits. The value is
  -- content so this script does not assert the number; it asserts that some
  -- slot exceeds what one byte can hold, which is the property that matters.
  local biggest = 0
  for slot = 0, PTY_MAX - 1 do
    local v = field16("pty_hpmax_lo", slot)
    if v > biggest then biggest = v end
  end
  H.check(biggest > 255,
          "party-sixteen-bit-content: the largest authored HP maximum is " ..
          biggest .. "; nothing exceeds one byte, so the 16-bit fields are " ..
          "not exercised by content")

  -- ---- PERSISTENCE ACROSS REPEATED MAP TRANSITIONS ----
  -- THE CENTRAL M2-C PROPERTY. `cycle_map` is the one definition of the
  -- selector gesture (B held + A, M1-D.4); every use of it runs load_scene.
  --
  -- AND THE TRANSITIONS MUST ACTUALLY HAPPEN. "The party survived six
  -- transitions" passes just as well if `selectMap` did nothing at all --
  -- that is the vacuous shape this project has found six times. `demo_map`
  -- is collected on every round and the distinct count is asserted at the
  -- end, so a selector that stopped working fails this item instead of
  -- silently making it meaningless.
  local before = snapshot()
  local transitions = 0
  local mapsSeen = {}
  local mapCount = 0
  mapsSeen[H.u8("demo_map")] = true
  mapCount = 1
  for _ = 1, 6 do
    H.selectMap()
    H.wait(40)
    local m = H.u8("demo_map")
    if mapsSeen[m] == nil then
      mapsSeen[m] = true
      mapCount = mapCount + 1
    end
    transitions = transitions + 1
    local ok, slot, k, was, now = sameSnapshot(before, snapshot())
    H.check(ok,
            "party-persists-" .. transitions .. ": after " .. transitions ..
            " transition(s) slot " .. tostring(slot) .. " field " ..
            tostring(k) .. " changed from " .. tostring(was) .. " to " ..
            tostring(now) .. "; load_scene must not touch party state")
    if not ok then break end
  end

  H.check(mapCount >= 2,
          "party-transitions-really-happened: only " .. mapCount ..
          " distinct map(s) were visited across " .. transitions ..
          " selector presses; the persistence checks above would pass " ..
          "whether or not a scene ever loaded")

  -- ---- the probe kept verifying, and never failed ----
  H.wait(PERIOD * 2)
  local passes = H.u8("ptp_passes")
  local okCount = H.u16("ptp_ok")
  local failCount = H.u16("ptp_fail")
  H.check(passes >= 4,
          "party-passes-ran: only " .. passes .. " verification pass(es); " ..
          "the item cannot say anything about persistence")
  H.check(failCount == 0,
          "party-no-failed-checks: the probe recorded " .. failCount ..
          " failed check(s) across " .. passes .. " passes")
  H.check(okCount > 200,
          "party-checks-accumulated: ptp_ok is " .. okCount ..
          "; too few checks ran to mean anything")

  -- ---- the refusal count is EXACTLY the probe's four ----
  -- Not zero, and not more. More would mean something in the engine is
  -- making an out-of-range request of its own.
  local bad = H.u8("pty_bad")
  H.check(bad == EXPECTED_BAD,
          "party-refusals-are-the-probes-own: pty_bad is " .. bad ..
          ", and ptp_init makes exactly " .. EXPECTED_BAD ..
          " deliberate out-of-range calls")

  -- ---- the canary ----
  local intact = true
  for i = 0, CANARY_LEN - 1 do
    if H.u8("ptp_canary", i) ~= CANARY then intact = false end
  end
  H.check(intact,
          "party-canary-intact: the probe's canary bytes above the party " ..
          "arrays were overwritten, so a party index ran off the end")

  -- ---- ZERO CARTRIDGE NVRAM WRITES ----
  -- §6's last item. Party state is internal RAM; §3 forbids NVRAM writes and
  -- invariant 8 forbids reset writing $6000-$7FFF at all.
  H.check(H.u8("mmc3_ram_prot") == 0xC0,
          "party-nvram-write-protected: mmc3_ram_prot is " ..
          H.u8("mmc3_ram_prot") .. ", not $C0; write protection was lifted")

  H.screenshot("party-screen")
end)
