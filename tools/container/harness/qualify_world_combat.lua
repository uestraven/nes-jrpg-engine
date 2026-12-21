-- M2-F.1 COMBATANT STATE, on an unrelated emulator. AUTHENTIC.
--
-- EXECUTION MODE: AUTHENTIC, declared below before `H.run`. Assignment 022-C
-- §4 and §16. Everything here is driven through the controller and nothing
-- writes emulated memory, injects state, adds a cheat or loads a save state:
-- the mode guard REPLACES those entry points, so an attempt would fail the
-- run rather than quietly produce instrumented evidence in the authentic
-- directory. The instrumented half of M2-F.1's qualification -- the poisoned
-- overlay and the injected stale state a replacement must clear -- is
-- deliberately NOT here, because its evidence may never be cited as
-- describing unmodified gameplay.
--
-- WHAT THIS ITEM ADDS OVER `world-battle`, AND WHAT IT DELIBERATELY DOES NOT
--
-- `world-battle` already drives the presentation surface -- entry, command
-- navigation, the ability list, single and all-target selection, the
-- animation, all eight environment/formation combinations, the exit and the
-- restored exploration frame -- and captures each one. Re-running it against
-- the final ROM is what §4 asks for there. This item is about the MODEL:
-- whether the 235 bytes of combatant state an unrelated emulator can read
-- hold what the engine claims, and whether they survive an environment
-- change and are re-established by a formation change.
--
-- **IT CANNOT PROVE THE STALE-STATE CASES, AND SAYING SO IS THE POINT.**
-- M2-F.1 has no mechanic that writes a combatant field after
-- initialization, so no gesture sequence can produce a wounded enemy, a
-- stale mark or an applied status. Proving that a formation replacement
-- CLEARS those requires injecting them, which is instrumented work and lives
-- in `test_emulated_combat.py` and the fourteen negative controls. What an
-- authentic run can establish is that the model is correct at every point a
-- player can reach, and that an environment change leaves all 235 bytes
-- byte-identical -- which is the preservation half of the contract, with no
-- injection needed.
--
-- THE PARTY COMPARISON IS INDEPENDENT. `cb_*` is compared against `pty_*`
-- read from the same RAM on the same frame, so the script needs no authored
-- expectation and cannot be satisfied by both sides being wrong in the same
-- way -- the two live in different places and are written by different code
-- in different banks.

local CB_MAX = 8
local CB_PARTY_BASE, CB_ENEMY_BASE, CB_ENEMY_MAX = 0, 4, 4
local CB_EMPTY, CB_NO_MARK = 0xFF, 0xFF
local CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE = 0x01, 0x02, 0x04
local CB_F_DEFEND, CB_F_ACTED, CB_F_FLED, CB_F_REVIVED = 0x08, 0x10, 0x20, 0x80
local PTY_MAX, PTY_EMPTY = 4, 0xFF
-- **238 SINCE 024-E-R2, NOT 235.** The enemy animation drew three of the
-- overlay's fifty-three spare bytes for its resumable paint cursor, and this
-- snapshot must cover the whole model: reading 235 would compare every byte
-- the environment-change test cares about EXCEPT the three the animation
-- writes, which is the one place a preservation claim could be wrong and
-- unnoticed. `HostCombatOverlayLedger` pins the figure on the host side.
local CBV_SIZE = 246

local BT_PHASE_OFF, BT_PHASE_MENU = 0, 2
local BT_PHASE_TARGET, BT_PHASE_ANIM = 4, 5
local BT_F_REDRAW, BT_F_NEWFORM = 0x08, 0x80
-- BPI-001-R1 §1's action duration, mirrored from world.inc and pinned by
-- `HostBattleTimingMirror.test_every_harness_timing_literal_matches_world_inc`.
-- The `anim-duration` bound below is DERIVED from it rather than written as
-- two more literals, which is why raising it from 32 to 48 moved the window
-- without anyone having to remember this line existed.
local BT_ANIM_FRAMES = 48

-- The approved fixed seed, LOW BYTE FIRST as `rng_state` holds it. A literal
-- here and in `world.inc`; `HostCombatConstantMirror` pins the pair.
--
-- **UNDER M2-F.2 IT IS THE DESIGNATED NON-ZERO FALLBACK, NOT A RESTING
-- STATE.** M2-F.1 required `rng_state` to EQUAL this at every observable
-- point, because no draw existed. The scheduler seeds from the frame counter
-- and consumes the generator, so the surviving obligations are that the state
-- is never the zero fixed point and that the fallback is what an all-zero
-- assembly produces -- the latter is qualified exhaustively by
-- `qualify_production_rng.py` R3, which can drive the assembly inputs; an
-- authentic run cannot.
local RNG_SEED = { 0x7B, 0xA1, 0x9E, 0x2C }

-- The packed turn word and the eligibility bits the scheduler reads.
local CB_STAGE_MASK, CB_CURSOR_MASK = 0xF0, 0x0F
local CB_STAGE_INIT, CB_STAGE_ROLL = 0x00, 0x10
local CB_STAGE_SORT, CB_STAGE_SELECT, CB_STAGE_ACTIVE = 0x20, 0x30, 0x40
local BT_F_NAMES = 0x40

-- The twenty per-combatant arrays, in ledger order.
local CB_ARRAYS = {
  "cb_id", "cb_flags", "cb_hp_lo", "cb_hp_hi", "cb_eatk", "cb_edef",
  "cb_eagi", "cb_emag", "cb_eres", "cb_elck", "cb_init", "cb_tie",
  "cb_st_incap", "cb_st_speed", "cb_st_pois_sil", "cb_st_blind",
  "cb_mark", "cb_mark_meta", "cb_ai", "cb_limit",
}

-- The six effective statistics paired with the persistent array each is
-- derived from.
local STAT_FROM_PARTY = {
  { "cb_eatk", "pty_atk" }, { "cb_edef", "pty_def" },
  { "cb_eagi", "pty_agi" }, { "cb_emag", "pty_mag" },
  { "cb_eres", "pty_res" }, { "cb_elck", "pty_lck" },
}

local function listStr(t)
  local parts = {}
  for i = 1, #t do parts[#parts + 1] = tostring(t[i]) end
  return table.concat(parts, ",")
end

-- The whole 235-byte model, read by ADDRESS. A byte that belongs to no field
-- is captured too, which a field-by-field read would miss.
local function modelBytes()
  local base = H.addr("cbv_base")
  local out = {}
  for i = 0, CBV_SIZE - 1 do out[i + 1] = H.cpu8(base + i) end
  return out
end

local function diffOffsets(a, b)
  local out = {}
  for i = 1, #a do
    if a[i] ~= b[i] then out[#out + 1] = i - 1 end
  end
  return out
end

local function liveSprites()
  local out = {}
  for i = 0, 63 do
    local y = H.oam8(i * 4)
    if y < 0xEF then out[#out + 1] = i end
  end
  return out
end

local function frameColours()
  local buf = emu.getScreenBuffer()
  local seen, n = {}, 0
  for i = 1, 256 * 240 do
    local c = buf[i] & 0xFFFFFF
    if not seen[c] then seen[c] = true; n = n + 1 end
  end
  return n
end

local function enterGesture()
  H.holdMany({ "select", "a" }, 1)
  for _ = 1, 180 do
    H.wait(1)
    if H.u8("pad1") ~= 0 then break end
  end
  H.holdMany({}, 1)
  for _ = 1, 180 do
    H.wait(1)
    if H.u8("pad1") == 0 then break end
  end
end

local function waitBattleVisible()
  for _ = 1, 300 do
    H.wait(1)
    if H.u8("bt_phase") ~= BT_PHASE_OFF and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      H.wait(6)
      return true
    end
  end
  return false
end

-- **WAIT FOR THE RECOMPOSITION, NOT FOR THE FLAG ALONE.** `BT_F_REDRAW` is
-- now cleared AFTER `battle_compose` -- 022-C interim review §1, because
-- `cb_initialize` reads it to tell a recomposition from a battle entry -- so
-- the flag clearing is a LATER signal than it was in M2-D, and waiting on it
-- is strictly safer. Rendering must also be back on.
local function waitRecomposed()
  for _ = 1, 400 do
    H.wait(1)
    if (H.u8("bt_flags") & BT_F_REDRAW) == 0 and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      H.wait(4)
      return true
    end
  end
  return false
end

local function padClear()
  for _ = 1, 180 do
    H.wait(1)
    if H.u8("pad1") == 0 then break end
  end
end

local function nextFormation()
  padClear()
  H.holdMany({ "b", "select" }, 2)
  H.holdMany({}, 2)
  return waitRecomposed()
end

local function nextEnvironment()
  padClear()
  H.press("select")
  return waitRecomposed()
end

-- ---- the model's invariants, checked wherever a player can stand ---------

-- `roundActive` -- 022-E.3-R §6.1's initialization-boundary / active-round
-- distinction. ACTED is set by `complete_turn` when a combatant's turn ends
-- and cleared at the next round boundary, so it is a DEFECT before a round
-- has run and CORRECT inside one. DEFEND, FLED and REVIVED have no producer
-- in M2-F.2 and stay forbidden either way -- the inherited assertion for them
-- is unchanged.
local function roundBitMask(roundActive)
  if roundActive then
    return CB_F_DEFEND | CB_F_FLED | CB_F_REVIVED
  end
  return CB_F_DEFEND | CB_F_ACTED | CB_F_FLED | CB_F_REVIVED
end

local function checkParty(tag, roundActive)
  local seen = 0
  for i = 0, PTY_MAX - 1 do
    local pid = H.u8("pty_id", i)
    if pid == PTY_EMPTY then
      H.check(H.u8("cb_id", i) == CB_EMPTY,
              tag .. "-party-empty-" .. i .. ": slot " .. i ..
              " holds id " .. H.u8("cb_id", i) ..
              " for an unoccupied party member")
      H.check(H.u8("cb_flags", i) == 0,
              tag .. "-party-empty-flags-" .. i .. ": flags are " ..
              H.u8("cb_flags", i))
    else
      seen = seen + 1
      H.check(H.u8("cb_id", i) == pid,
              tag .. "-party-id-" .. i .. ": cb_id is " .. H.u8("cb_id", i) ..
              " and pty_id is " .. pid)
      H.check(H.u8("cb_hp_lo", i) == H.u8("pty_hp_lo", i)
              and H.u8("cb_hp_hi", i) == H.u8("pty_hp_hi", i),
              tag .. "-party-hp-" .. i .. ": the combatant's HP is not the " ..
              "member's")
      for _, pair in ipairs(STAT_FROM_PARTY) do
        H.check(H.u8(pair[1], i) == H.u8(pair[2], i),
                tag .. "-party-" .. pair[1] .. "-" .. i .. ": " ..
                H.u8(pair[1], i) .. " against " .. pair[2] .. " " ..
                H.u8(pair[2], i))
      end
      local f = H.u8("cb_flags", i)
      H.check((f & CB_F_LIVE) ~= 0,
              tag .. "-party-live-" .. i .. ": flags are " .. f)
      H.check((f & CB_F_ENEMY) == 0,
              tag .. "-party-not-enemy-" .. i .. ": flags are " .. f)
      H.check((f & roundBitMask(roundActive)) == 0,
              tag .. "-party-round-bits-" .. i .. ": flags are " .. f ..
              "; a round bit with no producer in M2-F.2 is set")
      H.check(H.u8("cb_ai", i) == 0,
              tag .. "-party-no-ai-" .. i .. ": cb_ai is " ..
              H.u8("cb_ai", i))
    end
  end
  -- A population of zero would make every loop above vacuous, which is the
  -- `fresh()` lesson.
  H.check(seen > 0,
          tag .. "-party-populated: no party slot was occupied, so the " ..
          "party checks asserted nothing")
end

local function checkEnemies(tag, roundActive)
  local live = 0
  for i = 0, CB_ENEMY_MAX - 1 do
    local s = CB_ENEMY_BASE + i
    local id, f = H.u8("cb_id", s), H.u8("cb_flags", s)
    if id == CB_EMPTY then
      H.check(f == 0,
              tag .. "-enemy-empty-flags-" .. s .. ": flags are " .. f ..
              " for an empty slot")
      H.check(H.u8("cb_hp_lo", s) == 0 and H.u8("cb_hp_hi", s) == 0,
              tag .. "-enemy-empty-hp-" .. s .. ": an empty slot carries HP")
    else
      live = live + 1
      -- **A DEFEATED ENEMY IS NOT AN INVALID ONE, AND THIS CHECK USED TO SAY
      -- IT WAS.** It required LIVE|ENEMY|ALIVE of every instantiated slot,
      -- which held only while nothing could kill an enemy; 023-D adopted the
      -- resolver into production and a defeated enemy keeps LIVE and ENEMY,
      -- CLEARS ALIVE and reaches zero HP. The old assertion reported that
      -- approved contract as a fault.
      --
      -- THE REPLACEMENT IS STRICTER, NOT LOOSER. Instead of demanding ALIVE
      -- it demands the EQUIVALENCE between ALIVE and a non-zero HP, in both
      -- directions -- so it still catches a live enemy with zero HP, which is
      -- what "the definition tables were not read" looks like, AND it now
      -- also catches a defeated enemy that kept its HP, or a living one whose
      -- ALIVE bit was cleared without its HP reaching zero. Neither of those
      -- could be distinguished before.
      H.check((f & CB_F_LIVE) ~= 0 and (f & CB_F_ENEMY) ~= 0,
              tag .. "-enemy-flags-" .. s .. ": flags are " .. f ..
              ", expected at least LIVE|ENEMY for an instantiated slot")
      local alive = (f & CB_F_ALIVE) ~= 0
      local hp = H.u8("cb_hp_lo", s) + H.u8("cb_hp_hi", s) * 256
      -- THE COMPILER REFUSES AN AUTHORED HP BELOW 1, so an instance is always
      -- alive at initialization; HP reaches zero only by being defeated, and
      -- being defeated is exactly when ALIVE clears.
      H.check(alive == (hp > 0),
              tag .. "-enemy-hp-" .. s .. ": ALIVE is " .. tostring(alive) ..
              " and HP is " .. hp .. "; a combatant is alive if and only if " ..
              "its HP is non-zero, so these two disagree")
      H.check((f & roundBitMask(roundActive)) == 0,
              tag .. "-enemy-round-bits-" .. s .. ": flags are " .. f)
    end
    -- Volatile fields are cleared whatever the slot holds.
    H.check(H.u8("cb_mark", s) == CB_NO_MARK,
            tag .. "-enemy-mark-" .. s .. ": cb_mark is " ..
            H.u8("cb_mark", s) .. ", not the no-mark sentinel; zero would " ..
            "name enemy 0")
    -- **`cb_init` AND `cb_tie` LEFT THIS LIST IN 022-E.3-R §6.1.** They were
    -- here because M2-F.1 cleared them and nothing rolled; M2-F.2 rolls an
    -- initiative for every participant, so requiring zero here is the "R0 is
    -- not a constant any more" shape. They are now qualified positively by
    -- `checkInitiative`, against an independently derived expectation, rather
    -- than removed from the script.
    for _, n in ipairs({ "cb_st_incap", "cb_st_speed",
                         "cb_st_pois_sil", "cb_st_blind", "cb_mark_meta",
                         "cb_limit" }) do
      H.check(H.u8(n, s) == 0,
              tag .. "-enemy-" .. n .. "-" .. s .. ": " .. H.u8(n, s))
    end
  end
  H.check(live > 0,
          tag .. "-enemy-populated: no enemy slot is live, so the enemy " ..
          "checks asserted nothing")
  return live
end

-- ======================================================================
-- 022-E.3-R §6.1 -- INITIATIVE, ORDER AND ROUND STATE, derived independently.
--
-- **THE EXPECTED ORDER IS NOT READ OUT OF `cb_order`.** §6.1 forbids that
-- explicitly, and it would be the exhaustive-sampler mistake again: an
-- expectation taken from the thing under test cannot fail. The order is
-- recomputed here from `cb_flags` (who participates) and `cb_init` / `cb_tie`
-- (their rolls), using the comparator written out below from
-- `combat_sched.s`'s `before` -- initiative descending, then the tie key
-- descending, then the slot index ascending. `cb_order` is then compared
-- against that, entry for entry.
local function eligibleSlots()
  local out = {}
  for s = 0, CB_MAX - 1 do
    local f = H.u8("cb_flags", s)
    if (f & CB_F_LIVE) ~= 0 and (f & CB_F_ALIVE) ~= 0
       and (f & CB_F_FLED) == 0 then
      out[#out + 1] = s
    end
  end
  return out
end

local function derivedOrder()
  local slots = eligibleSlots()
  table.sort(slots, function(x, y)
    local ix, iy = H.u8("cb_init", x), H.u8("cb_init", y)
    if ix ~= iy then return ix > iy end
    local tx, ty = H.u8("cb_tie", x), H.u8("cb_tie", y)
    if tx ~= ty then return tx > ty end
    return x < y
  end)
  return slots
end

local function checkInitiative(tag)
  -- Every participant carries a rolled initiative in 1..255. Zero is the
  -- cleared value `cb_initialize` leaves and would mean nothing rolled; the
  -- saturation at both ends is qualified exhaustively in
  -- `qualify_production_scheduler.py` S1.
  local rolled = 0
  for _, s in ipairs(eligibleSlots()) do
    local v = H.u8("cb_init", s)
    H.check(v >= 1,
            tag .. "-initiative-rolled-" .. s .. ": cb_init is " .. v ..
            ", which is the cleared value -- no initiative was rolled for an " ..
            "eligible combatant")
    if v >= 1 then rolled = rolled + 1 end
  end
  H.check(rolled > 0,
          tag .. "-initiative-populated: no eligible combatant carried a " ..
          "rolled initiative, so this check asserted nothing")

  -- **THE ORDER IS BUILT AT SORT AND A COMBATANT DEFEATED AFTERWARDS STAYS
  -- IN IT.** This check re-derived the order from the state as it is NOW and
  -- demanded equality, which held only while nothing could be defeated
  -- mid-round. Since 023-D a kill removes a combatant from `eligibleSlots()`
  -- while `cb_order` -- correctly -- still names it: measured, cb_order
  -- {3,5,6,1,7,4,0,2} against a now-derived {3,5,6,1,7,0,2}, the difference
  -- being exactly the enemy that had just been killed.
  --
  -- THE REPLACEMENT KEEPS EVERY STRUCTURAL PROPERTY AND ADDS ONE. The
  -- now-derived order must be an ORDER-PRESERVING SUBSEQUENCE of cb_order --
  -- so a reordering, a lost entry or a transposition still fails, which is
  -- what the equality was really protecting. On top of that the prefix must
  -- hold no duplicate and name only slots that are LIVE, and the remainder
  -- must be sentinel: a duplicated turn and a corrupt entry are now caught,
  -- and neither was before.
  local want = derivedOrder()
  local got, filled = {}, 0
  for i = 0, CB_MAX - 1 do
    got[i + 1] = H.u8("cb_order", i)
    if got[i + 1] ~= CB_EMPTY then filled = filled + 1 end
  end

  local structural, seen = true, {}
  for i = 1, filled do
    local s = got[i]
    if s >= CB_MAX then structural = false end
    if seen[s] then structural = false end
    seen[s] = true
    if s < CB_MAX and (H.u8("cb_flags", s) & CB_F_LIVE) == 0 then
      structural = false
    end
  end
  for i = filled + 1, CB_MAX do
    if got[i] ~= CB_EMPTY then structural = false end
  end
  H.check(structural,
          tag .. "-order-structure: cb_order is {" .. listStr(got) ..
          "}; its first " .. filled .. " entries must be distinct LIVE slots " ..
          "below " .. CB_MAX .. " and every entry after them the end sentinel")

  -- The subsequence test. `want` is in the same relative order the sort
  -- produced, so walking both once is enough.
  local at, matched = 1, 0
  for i = 1, filled do
    if at <= #want and got[i] == want[at] then
      at = at + 1
      matched = matched + 1
    end
  end
  H.check(matched == #want,
          tag .. "-order-derived: cb_order is {" .. listStr(got) ..
          "} and the order derived from the CURRENT cb_flags, cb_init and " ..
          "cb_tie is {" .. listStr(want) .. "}, which is not an " ..
          "order-preserving subsequence of it -- only combatants defeated " ..
          "since the sort may be missing, and they may not be reordered")
  return want
end

local rngFloor = nil

local function checkScalars(tag)
  local order = {}
  for i = 0, CB_MAX - 1 do order[i + 1] = H.u8("cb_order", i) end
  -- **ROUND STATE UNDER M2-F.2.** M2-F.1 required round, turn and outcome all
  -- zero, because none of the three advanced. The round and the packed turn
  -- word now advance; `cb_outcome` does NOT, because no outcome mechanic
  -- exists and §9.6 forbids one -- so that half of the inherited assertion is
  -- kept exactly as it was.
  local stage = H.u8("cb_turn") & CB_STAGE_MASK
  local cursor = H.u8("cb_turn") & CB_CURSOR_MASK
  local stageOk = (stage == CB_STAGE_INIT or stage == CB_STAGE_ROLL
                   or stage == CB_STAGE_SORT or stage == CB_STAGE_SELECT
                   or stage == CB_STAGE_ACTIVE)
  H.check(stageOk,
          tag .. "-turn-stage: cb_turn is " .. H.u8("cb_turn") ..
          ", whose stage nibble $" .. string.format("%02X", stage) ..
          " is not one of the five defined stages")
  H.check(cursor < CB_MAX,
          tag .. "-turn-cursor: the selection cursor is " .. cursor ..
          ", outside the eight order positions")
  H.check(H.u8("cb_outcome") == 0,
          tag .. "-no-outcome: cb_outcome is " .. H.u8("cb_outcome") ..
          "; no victory or defeat mechanic exists and none is authorised")
  H.check(H.u8("cb_round") >= 1,
          tag .. "-round-begun: cb_round is " .. H.u8("cb_round") ..
          " inside a visible battle, so no round has been constructed")
  -- `act_tseq` IS CHECKED FURTHER DOWN, with the rest of the outcome record:
  -- requiring every entry to be the sentinel assumed no action ever resolved,
  -- and the sequence of the LAST action survives retirement for the same
  -- reason the damage figure does. The shape test replacing it -- no entry
  -- after a sentinel, every entry a real slot -- is what that assertion was
  -- really protecting.
  for i = 0, CB_MAX - 1 do
    H.check(H.u8("cb_vis_pose", i) == 0,
            tag .. "-pose-" .. i .. ": displayed pose is " ..
            H.u8("cb_vis_pose", i) .. ", not IDLE_A")
  end
  -- **`act_actor` IS PUBLISHED NOW, AND THE OBLIGATION BECAME A MEMBERSHIP
  -- TEST.** M2-F.1 required the sentinel, because nothing granted a turn.
  -- M2-F.2 publishes the scheduled actor -- but only ever one the order
  -- itself names, which is the property worth keeping and is strictly
  -- stronger than "is a valid index": an in-range actor absent from the
  -- order is exactly what removing the index bounds produces.
  local actor = H.u8("act_actor")
  local inOrder = (actor == CB_EMPTY)
  for i = 0, CB_MAX - 1 do
    if H.u8("cb_order", i) == actor then inOrder = true end
  end
  H.check(inOrder,
          tag .. "-act_actor-in-order: act_actor is " .. actor ..
          " and cb_order is {" .. listStr(order) ..
          "}, so a combatant the order does not name holds the turn")
  if actor ~= CB_EMPTY then
    local f = H.u8("cb_flags", actor)
    H.check((f & CB_F_LIVE) ~= 0 and (f & CB_F_ALIVE) ~= 0,
            tag .. "-act_actor-eligible: the acting slot " .. actor ..
            " carries flags " .. f)
    if actor < PTY_MAX then
      -- **024-E-R2 A2 GAVE `bt_actor` A SECOND MEANING, AND THE CRITERION IS
      -- NOW STRICTER RATHER THAN LOOSER.** It means "which NAME is
      -- highlighted", and A2 clears it to CB_EMPTY whenever a party actor
      -- does not own an INTERACTIVE turn -- so during playback, entry, exit
      -- and forced-blank maintenance the correct value is CB_EMPTY and a
      -- bare equality reported correct behaviour as a defect. Both halves
      -- are asserted, so neither can quietly stop being true.
      local ph = H.u8("bt_phase")
      local interactive = ph >= BT_PHASE_MENU and ph < BT_PHASE_ANIM
      if interactive then
        H.check(H.u8("bt_actor") == actor,
                tag .. "-presentation-actor: bt_actor is " ..
                H.u8("bt_actor") .. " while the scheduler granted the " ..
                "INTERACTIVE turn to " .. actor)
      else
        H.check(H.u8("bt_actor") == CB_EMPTY,
                tag .. "-presentation-actor-cleared: bt_actor is " ..
                H.u8("bt_actor") .. " at phase " .. ph ..
                ", where no name may be highlighted -- A2")
      end
    end
  end
  -- **"NO MECHANIC RESOLVES AN ACTION" WAS THE PREMISE OF THIS BLOCK, AND
  -- 023-D FALSIFIED IT.** Every one of these bytes was required to be zero or
  -- the sentinel, which was trivially true while the resolver was
  -- feasibility-gated. It now resolves in production, and the measurement on
  -- a settled scene one turn after an attack is: act_hits 1, act_dmg_lo 19,
  -- act_target 4, act_tseq[0] 4 -- with every LATCH correctly back to zero.
  --
  -- THE SPLIT IS THE CORRECTION. The latches are per-action and must clear at
  -- retirement; the OUTCOME RECORD must survive it, because the reading hold
  -- publishes the outcome message from exactly these bytes after the
  -- animation has ended. Requiring the outcome to be zero would require the
  -- message to be unprintable.
  for _, n in ipairs({ "act_ability", "act_kind", "act_stage", "act_hit_idx",
                       "act_flags", "act_mark_roll", "act_cost_paid",
                       "act_committed", "act_entry_done", "act_res_done",
                       "act_sec_done" }) do
    H.check(H.u8(n) == 0,
            tag .. "-latch-" .. n .. ": " .. H.u8(n) ..
            "; every per-action latch must be clear on a settled scene")
  end
  H.check(H.u8("act_react_src") == CB_EMPTY,
          tag .. "-act_react_src: holds slot " .. H.u8("act_react_src") ..
          "; no damage reaction is produced, so it must stay the sentinel")

  -- THE OUTCOME RECORD, CHECKED FOR CONSISTENCY RATHER THAN FOR ZERO. These
  -- three assertions catch things the old "all zero" could not distinguish
  -- from a working resolver at all: damage credited with no hit, a target
  -- outside the combatant table, and a target sequence with a live entry
  -- after its consumed prefix.
  local hits = H.u8("act_hits")
  local dmg = H.u8("act_dmg_lo") + H.u8("act_dmg_hi") * 256
  H.check(hits > 0 or dmg == 0,
          tag .. "-outcome-damage-needs-a-hit: act_hits is " .. hits ..
          " but " .. dmg .. " damage is recorded")
  local target = H.u8("act_target")
  H.check(target == CB_EMPTY or target < CB_MAX,
          tag .. "-act_target: holds " .. target ..
          ", which is neither the sentinel nor a combatant slot")
  if target ~= CB_EMPTY then
    H.check((H.u8("cb_flags", target) & CB_F_LIVE) ~= 0,
            tag .. "-act_target-live: act_target is " .. target ..
            " whose flags are " .. H.u8("cb_flags", target) ..
            "; the last action's target must at least still be an " ..
            "instantiated combatant")
  end
  local tail = false
  for i = 0, CB_MAX - 1 do
    local e = H.u8("act_tseq", i)
    if e == CB_EMPTY then
      tail = true
    else
      H.check(not tail,
              tag .. "-tseq-" .. i .. ": entry " .. e ..
              " follows a sentinel, so the target sequence has a hole")
      H.check(e < CB_MAX,
              tag .. "-tseq-range-" .. i .. ": entry " .. e ..
              " is not a combatant slot")
    end
  end
  -- A ZERO LFSR STATE IS A FIXED POINT: every draw would return zero for
  -- ever. Non-zero AND the approved value.
  local seed = {}
  for i = 0, 3 do seed[i + 1] = H.u8("rng_state", i) end
  local nonZero = false
  for i = 1, 4 do
    if seed[i] ~= 0 then nonZero = true end
  end
  -- **THE ZERO FIXED POINT IS STILL FORBIDDEN; EQUALITY WITH THE SEED IS
  -- NOT THE OBLIGATION ANY MORE.** M2-F.1 required `rng_state` to equal the
  -- approved literal and `rng_calls` to be zero. The scheduler seeds from the
  -- frame counter and draws, so the state legitimately differs from the
  -- literal and from battle to battle -- which is the whole point of seeding
  -- from a counter. What must still hold is that it is never all zero, since
  -- xorshift32 would then return zero for ever, and that draws are actually
  -- being made.
  H.check(nonZero,
          tag .. "-rng-nonzero: rng_state is {" .. listStr(seed) ..
          "}, the zero fixed point -- every subsequent draw would be zero")
  -- **THE DORMANT-COUNTER ASSERTION IS CORRECTED, 022-E.3-R2 §7.** The
  -- inherited expectation was `rng_calls == 0`, and 022-E.3-R RETAINED it
  -- because it was then still true -- nothing in `combat_sched.s` wrote the
  -- byte. Headquarters selected Disposition A: the runtime counter is
  -- maintained rather than retired, so the expectation is now the contract of
  -- `M2F2_ARCHITECTURE_PROPOSAL.md` §4.4 -- **completed logical samples,
  -- modulo 256**: one initiative range sample and one full-byte tie sample per
  -- combatant eligible at round initialization.
  --
  -- **THE EXPECTATION IS DERIVED FROM `cb_flags`, NOT FROM THE COUNTER.** A
  -- round that has reached an owned turn has sampled every eligible
  -- combatant, so the advance is twice the eligible population -- a number
  -- this script computes from the eligibility bits it already reads for the
  -- order. The per-boundary accounting (entry, environment, formation,
  -- navigation) is asserted at those boundaries below; what belongs HERE is
  -- the invariant that holds wherever the scalars are judged: at a settled
  -- round the counter is a whole number of completed PAIRS.
  -- ---- M2-F.4 024-D: A RECONCILED EXPECTATION ----
  --
  -- ORIGINAL OBLIGATION: `rng_calls % 2 == 0` wherever the scalars are
  -- judged. It was derived from initiative -- one range sample and one tie
  -- sample per combatant eligible at round initialization -- and it survived
  -- action resolution because an action drew an EVEN number too: accuracy and
  -- the critical test, two logical samples.
  --
  -- REASON FOR REPLACEMENT: enemy action selection adds a THIRD producer and
  -- it is odd by design. `ai_target` counts the eligible party members, takes
  -- ONE bounded sample to choose among them and counts it -- which is the
  -- whole point of counting before drawing rather than drawing and retrying,
  -- because rejection sampling over slots is the unbounded retry loop §5.4
  -- forbids. Measured: every enemy ATTACK contributes exactly one. So the
  -- counter is 2*eligible + 2*actions + (enemy attacks), and parity now
  -- depends on how many enemies have attacked -- which is not a defect in
  -- either the counter or the AI.
  --
  -- NEW DISCRIMINATING ASSERTION: the parity claim is asserted where it is
  -- still DERIVED -- at a round boundary, before any action has resolved,
  -- which `checkInitiative` covers -- and what is asserted here instead is
  -- that the counter only ever ADVANCES and never resets. 024-D forbids
  -- simply excluding an RNG field from comparison, and this does not: the
  -- per-action accounting moved to an oracle that can see a single sample,
  -- `test_the_target_draw_is_counted_as_one_logical_sample`, which requires
  -- an advance for EVERY enemy action and which `break_ai_rng_accounting.py`
  -- is measured to discriminate. A parity test here would have passed on
  -- that control's build, because removing one increment from an odd total
  -- makes it even.
  if rngFloor == nil or H.u8("rng_calls") >= rngFloor then
    rngFloor = H.u8("rng_calls")
  end
  H.check(H.u8("rng_calls") >= (rngFloor or 0),
          tag .. "-rng-calls-monotonic: rng_calls is " ..
          H.u8("rng_calls") .. " having previously reached " ..
          tostring(rngFloor) .. "; the counter must never reset or go " ..
          "backwards")
  -- **`mark_draw` IS A SET NOW AND ITS EMPTY VALUE IS ZERO -- 026-C.** It
  -- NAMED the one enemy showing a mark, so zero meant enemy 0 and the sentinel
  -- was mandatory; R01 gives every combatant its own mark and R16 puts both
  -- sides in one system, so a single name cannot express what is drawn. It is
  -- a BITMASK, one bit per slot, published by `bt_draw_marks` -- and `$FF`
  -- would now mean all eight combatants carry a sigil before a frame is drawn.
  -- The sentinel rule is about a byte that NAMES something.
  H.check(H.u8("mark_draw") == 0,
          tag .. "-mark-draw: " .. H.u8("mark_draw") ..
          "; the drawn-mark SET must be empty on a settled scene")
end

-- ======================================================================
-- 022-E.3-R §5.1 -- INPUT READINESS. **MENU ALONE IS INSUFFICIENT.**
--
-- The same five conditions `qualify_world_battle.lua` checks: an ACTIVE
-- scheduler stage, a PARTY actor published, that combatant eligible, the
-- command menu as the interaction phase, and the presentation agreeing
-- before the two-frame highlight pipeline has drained.
--
-- **THIS IS A SECOND COPY AND THE SINGLE DEFINITION BELONGS IN
-- `harness.lua`.** 022-E.3-R §4 authorises modifications to this file and to
-- `qualify_world_battle.lua` only, and the shared library is not in that
-- list -- so the duplication is a consequence of the authorization boundary
-- and is recorded here rather than hidden. The project has found four
-- second-copy defects; this one is declared, its two copies are identical in
-- the conditions they test, and consolidating them into `H` is carried as a
-- follow-up for whoever is authorised to touch the library.
local function ownedActor()
  if (H.u8("cb_turn") & CB_STAGE_MASK) ~= CB_STAGE_ACTIVE then return nil end
  local a = H.u8("act_actor")
  if a >= PTY_MAX then return nil end
  local f = H.u8("cb_flags", a)
  if (f & CB_F_LIVE) == 0 or (f & CB_F_ALIVE) == 0
     or (f & CB_F_ACTED) ~= 0 then
    return nil
  end
  return a
end

local function waitForOwnedTurn(label, limit)
  limit = limit or 600
  for _ = 1, limit do
    local ph = H.u8("bt_phase")
    if ph == BT_PHASE_OFF then
      H.check(false, label .. "-unexpected-exit: the battle left to phase " ..
              "OFF while waiting for a scheduled turn")
      return nil
    end
    local a = ownedActor()
    if a ~= nil and ph == BT_PHASE_MENU and H.u8("bt_actor") == a
       and (H.u8("bt_flags") & BT_F_NAMES) == 0 then
      H.wait(3)
      if ownedActor() == a and H.u8("bt_actor") == a
         and H.u8("bt_phase") == BT_PHASE_MENU then
        return a
      end
    end
    H.wait(1)
  end
  H.check(false, label .. "-ready: no scheduled party turn became owned " ..
          "within " .. limit .. " frames (phase=" .. H.u8("bt_phase") ..
          " stage=$" ..
          string.format("%02X", H.u8("cb_turn") & CB_STAGE_MASK) ..
          " act_actor=" .. H.u8("act_actor") .. ")")
  return nil
end

local function waitMenuPhase(label, limit)
  limit = limit or 400
  for _ = 1, limit do
    local ph = H.u8("bt_phase")
    if ph == BT_PHASE_MENU then return true end
    if ph == BT_PHASE_OFF then
      H.check(false, label .. "-unexpected-exit: the battle left to phase " ..
              "OFF while waiting for the command menu")
      return false
    end
    H.wait(1)
  end
  H.check(false, label .. "-menu: the command menu never came back within " ..
          limit .. " frames (phase=" .. H.u8("bt_phase") .. ")")
  return false
end

H.mode("authentic")

H.run(function()
  -- The first scene load is 27.7 frames of forced blank.
  H.wait(60)

  -- ---- EXPLORATION, as the reference ----
  local exploreColours = frameColours()
  H.check(exploreColours >= 4,
          "exploration-is-rendered: the pre-battle frame shows " ..
          exploreColours .. " distinct colour(s)")
  H.check(#liveSprites() > 0,
          "exploration-has-sprites: no sprite is live before the battle")
  H.screenshot("combat-exploration")

  H.check(H.u8("bt_phase") == BT_PHASE_OFF,
          "exploration-no-battle: bt_phase is " .. H.u8("bt_phase"))

  -- ============================================================= ENTRY ====
  enterGesture()
  H.check(waitBattleVisible(),
          "battle-entered: no battle frame became visible (phase=" ..
          H.u8("bt_phase") .. " mask=" .. H.u8("ppu_mask") ..
          " fade=" .. H.u8("fade_level") .. ")")
  H.check(H.u8("bt_phase") == BT_PHASE_MENU,
          "battle-menu-phase: bt_phase is " .. H.u8("bt_phase"))

  checkParty("entry")
  checkEnemies("entry")
  -- **THE ROUND MUST BE OWNED BEFORE THE SCALARS ARE JUDGED.** The scheduler
  -- needs several invocations to seed, roll, sort and publish; sampling
  -- between them would read a half-built round and report it as a defect.
  -- Waiting for an owned turn is the observation boundary §6.1 asks for, and
  -- an unexpected transition is reported rather than waited through.
  local entryActor = waitForOwnedTurn("entry")
  H.check(entryActor ~= nil,
          "entry-turn-owned: no party actor owned a scheduled turn at entry")
  checkScalars("entry")
  checkInitiative("entry")

  -- ---- 022-E.3-R2 §7: RUNTIME ACCOUNTING AT THE ENTRY BOUNDARY ----
  -- Battle entry clears the counter (`init_scalars`), and the first round
  -- then samples every eligible combatant twice. The expectation is computed
  -- from the eligibility bits, so a build that counted raw draws, or counted
  -- per invocation, or did not count at all, each gives a different number.
  local eligibleAtEntry = #eligibleSlots()
  local rngExpected = 2 * eligibleAtEntry
  H.check(H.u8("rng_calls") == rngExpected,
          "entry-rng-accounting: rng_calls is " .. H.u8("rng_calls") ..
          " and the contract gives 2 x " .. eligibleAtEntry ..
          " = " .. rngExpected .. " completed logical samples for the " ..
          "first round after a battle entry")
  H.check(eligibleAtEntry > 0,
          "entry-rng-population: no combatant was eligible, so the " ..
          "accounting expectation above asserted nothing")
  H.meta("rng_calls_at_entry", H.u8("rng_calls"))
  H.screenshot("combat-entry")

  -- The model is established INSIDE the overlay, so the bytes above its end
  -- belong to the entity table and must not have moved.
  H.check(H.addr("cbv_base") == 0x04A2,
          "model-base: cbv_base is " ..
          string.format("$%04X", H.addr("cbv_base")))
  -- **$058F SINCE 024-E-R2, AND THE LITERAL IS DERIVED FROM CBV_SIZE RATHER
  -- THAN WRITTEN A SECOND TIME.** The size literal above already had to move
  -- and nothing pinned it; writing the end address independently is the same
  -- mistake twice, so it is computed from the base and the size and the
  -- three facts cannot disagree.
  H.check(H.addr("cbv_last") == 0x04A2 + CBV_SIZE - 1,
          "model-last: cbv_last is " ..
          string.format("$%04X", H.addr("cbv_last")) .. ", not " ..
          string.format("$%04X", 0x04A2 + CBV_SIZE - 1))
  H.check(H.addr("cbv_last") < H.addr("bov_last") + 1,
          "model-contained: the model ends past the M2-E overlay")

  -- ==================== AN ENVIRONMENT CHANGE PRESERVES EVERYTHING =======
  -- **THE PRESERVATION HALF NEEDS NO INJECTION**, which is what makes it
  -- checkable authentically: all 235 bytes must be byte-identical across a
  -- SELECT, because `cb_initialize` writes nothing at all on that path.
  -- **022-E.3-R §6.2: THE OBLIGATION IS BINDING AND THE OBSERVATION HAD TO
  -- CHANGE, NOT THE OBLIGATION.** A whole-model byte comparison across the
  -- maintenance boundary now spans frames in which the scheduler legitimately
  -- progresses, so "all 235 bytes identical" conflates two different things.
  -- §6.2 forbids exempting scheduler fields merely because they accounted for
  -- the historical 15-byte difference, so nothing is exempted. Instead:
  --
  --   1. every COMBATANT GAMEPLAY field is required byte-identical across the
  --      change -- identity, HP, all six statistics, statuses, mark, AI and
  --      limit, per slot, by name. That is the inherited obligation, intact;
  --   2. the whole-model difference is still taken and CLASSIFIED by address,
  --      so a byte that belongs to no field cannot hide;
  --   3. an AUTONOMOUS CONTROL INTERVAL of the same length, with no gesture at
  --      all, establishes that the scheduler-owned bytes move anyway. Without
  --      that control, "those offsets are allowed to change" would be an
  --      assumption; with it, it is a measurement.
  local GAMEPLAY = {}
  for _, n in ipairs(CB_ARRAYS) do
    if n ~= "cb_init" and n ~= "cb_tie" then GAMEPLAY[#GAMEPLAY + 1] = n end
  end

  local function gameplaySnapshot()
    local out = {}
    for s = 0, CB_MAX - 1 do
      out[s] = {}
      for _, n in ipairs(GAMEPLAY) do out[s][n] = H.u8(n, s) end
    end
    return out
  end

  local function checkGameplayPreserved(tag, before)
    local moved = 0
    for s = 0, CB_MAX - 1 do
      for _, n in ipairs(GAMEPLAY) do
        if H.u8(n, s) ~= before[s][n] then
          moved = moved + 1
          H.check(false,
                  tag .. "-gameplay-" .. n .. "-" .. s .. ": " ..
                  H.u8(n, s) .. " was " .. before[s][n])
        end
      end
    end
    H.check(moved == 0,
            tag .. "-gameplay-preserved: " .. moved ..
            " combatant gameplay field(s) changed")
    return moved
  end

  -- **THE AUTONOMOUS CONTROL HAD TO BE A COMPLETED TURN, NOT IDLE FRAMES,
  -- AND THE FIRST VERSION OF IT MEASURED NOTHING.** Forty frames with no
  -- input changed **zero** model bytes -- measured, and correct: with a party
  -- actor waiting, the scheduler is parked in ACTIVE and has nothing to do
  -- until the turn is consumed. So the control interval now CONSUMES a turn
  -- through the controller and lets the next one be granted, which is the
  -- progression this classification is about. A control that cannot move the
  -- thing it is controlling for proves nothing -- 020-G §4's rule, reached
  -- here by failing first.
  local autoBefore = modelBytes()
  for _ = 1, 8 do
    if H.u8("bt_cmd") == 0 then break end
    H.press("up")
  end
  H.press("a")                           -- ATTACK -> targeting
  H.press("a")                           -- dispatch
  for _ = 1, 160 do
    H.wait(1)
    local ph = H.u8("bt_phase")
    if ph ~= BT_PHASE_ANIM and ph ~= BT_PHASE_TARGET then break end
  end
  local progressed = waitForOwnedTurn("env-autonomous")
  local autoDiff = diffOffsets(autoBefore, modelBytes())
  H.check(progressed ~= nil,
          "env-autonomous-progressed: the round did not grant another turn " ..
          "after a confirmed action, so the control interval is not a " ..
          "progression")
  H.check(#autoDiff > 0,
          "env-autonomous-control: the model did not change at all across a " ..
          "completed turn, so 'the scheduler progresses by itself' is " ..
          "unproven and the classification below would be untested")
  local autonomous = {}
  for _, o in ipairs(autoDiff) do autonomous[o] = true end
  -- **`q_pending` IS A PRESENTATION COUNTDOWN, NOT MODEL STATE, AND IT IS
  -- ADDED TO THE SET BY SYMBOL.** 025-C gave the status panel's MP field its
  -- missing producer: the outcome publication asks for a refresh and one
  -- field is rewritten per frame, counted down here. Whether the byte is zero
  -- at any instant depends on whether an outcome was published recently,
  -- which is TIMING and not preservation -- so an environment change that
  -- passes through an action legitimately leaves it non-zero. The autonomous
  -- interval is measured on a quiet window where no outcome lands, so it
  -- never appears there and the empirical set cannot pick it up.
  --
  -- It is named rather than widened: the other 245 bytes stay strictly
  -- preserved, and `HostCombatOverlayLedger` still owns the ledger.
  autonomous[H.addr("q_pending") - H.addr("cbv_base")] = true
  H.meta("autonomous_offsets", #autoDiff)

  local gameBefore = gameplaySnapshot()
  local rngBeforeEnv = H.u8("rng_calls")
  local beforeEnv = modelBytes()
  local wasEnv = H.u8("bt_sel") & 0x0F
  waitMenuPhase("env-gesture")
  H.check(nextEnvironment(), "env-recomposed: the environment change never "
          .. "settled")
  H.check((H.u8("bt_sel") & 0x0F) ~= wasEnv,
          "env-changed: the environment is still " .. wasEnv ..
          ", so this check asserted nothing")
  local afterEnv = modelBytes()
  local envDiff = diffOffsets(beforeEnv, afterEnv)
  checkGameplayPreserved("env", gameBefore)
  local outside = {}
  for _, o in ipairs(envDiff) do
    if not autonomous[o] then outside[#outside + 1] = o end
  end
  H.check(#outside == 0,
          "env-preserves-model: an environment change wrote " .. #outside ..
          " model byte(s) at offset(s) {" .. listStr(outside) ..
          "} that ordinary play does not touch; the whole difference was {" ..
          listStr(envDiff) .. "} and the autonomous set was {" ..
          listStr(autoDiff) .. "}")
  H.check((H.u8("bt_flags") & BT_F_NEWFORM) == 0,
          "env-no-formation-signal: SELECT raised BT_F_NEWFORM, so the two " ..
          "selectors would be indistinguishable")
  -- **STRICT PRESERVATION INCLUDING `rng_calls`, 022-E.3-R2 §7/§10.** An
  -- environment change writes no model byte at all, so the counter must be
  -- exactly what the autonomous interval left it at -- not merely "even", and
  -- not merely inside the autonomous set.
  H.check(H.u8("rng_calls") == rngBeforeEnv,
          "env-rng-preserved: rng_calls is " .. H.u8("rng_calls") ..
          " and was " .. rngBeforeEnv ..
          " before the environment change; environment-only maintenance " ..
          "consumes no sample and resets nothing")
  H.screenshot("combat-environment-changed")

  -- ==================== REPEATED FORMATION REPLACEMENT ===================
  -- Walk the whole cycle and re-check the model after every change. The
  -- cycle returns to the starting formation, which is the shared-definition
  -- case at its strongest: the incoming formation is one already seen.
  local partyBefore = gameplaySnapshot()

  -- Re-anchor the running expectation on the measured value: the autonomous
  -- control interval above consumed a turn and may have started a new round,
  -- and §7 asks for the FORMATION boundary to be qualified rather than for a
  -- single total to be carried across every preceding gesture. From here the
  -- expectation advances by the contract at each replacement.
  rngExpected = H.u8("rng_calls")
  local seenForms, changes = {}, 0
  local startForm = H.u8("bt_sel") >> 4
  for _ = 1, 5 do
    waitMenuPhase("form-gesture-" .. changes)
    H.check(nextFormation(),
            "form-recomposed-" .. changes .. ": the formation change never " ..
            "settled")
    changes = changes + 1
    local form = H.u8("bt_sel") >> 4
    seenForms[form] = true
    local tag = "form" .. form
    checkEnemies(tag)
    -- **THE RECOMPOSITION BOUNDARY IS NOT THE ROUND BOUNDARY.** A replaced
    -- formation settles its scene several frames before the scheduler has
    -- seeded, rolled, sorted and published a new round; judging the scalars
    -- or the order in between reads a half-built round. §6.3 asks for the
    -- relevant lifecycle boundary and this is it.
    local formActor = waitForOwnedTurn(tag)
    H.check(formActor ~= nil,
            tag .. "-actor-republished: no actor was granted a turn after " ..
            "the formation replacement")
    -- **FORMATION LIFETIME, 022-E.3-R2 §7: THE COUNTER IS NOT RESET.**
    -- `cb_initialize` re-establishes the four enemy slots only and leaves the
    -- scalars alone, so a replacement does not clear `rng_calls`; the new
    -- round then samples its own eligible population. The expectation is
    -- therefore the PREVIOUS value plus twice the NEW eligible count, modulo
    -- 256 -- which distinguishes "preserved and advanced" from both "reset to
    -- zero" and "left untouched".
    local formEligible = #eligibleSlots()
    rngExpected = (rngExpected + 2 * formEligible) % 256
    H.check(H.u8("rng_calls") == rngExpected,
            tag .. "-rng-accounting: rng_calls is " .. H.u8("rng_calls") ..
            ", and the previous value plus 2 x " .. formEligible ..
            " eligible combatant(s), modulo 256, is " .. rngExpected)
    checkScalars(tag)
    -- **THE PARTY'S GAMEPLAY STATE IS PRESERVED, BYTE FOR BYTE.** Nothing
    -- here can prove it was not simply re-derived -- the values would be
    -- identical either way while no mechanic writes a party `cb_*` field --
    -- and `break_combat_party_rederived.py` is the control that distinguishes
    -- them, with an injected value, instrumented. This is the observable
    -- half.
    --
    -- **INITIATIVE AND THE TIE KEY ARE DELIBERATELY NOT IN THIS COMPARISON,
    -- AND NOT BECAUSE THEY MOVED.** 022-E.3-R §6.3 requires the opposite
    -- obligation for them: a formation replacement must INVALIDATE the
    -- obsolete round and construct a fresh one, which is asserted below. A
    -- preservation check over `cb_init` would require the engine to carry a
    -- dead round's rolls forward -- the behaviour §6.3 forbids.
    --
    -- **`cb_flags` IS COMPARED WITH ITS ROUND BITS MASKED, AND ONLY HERE.**
    -- Measured: slot 3 held flags 21 (LIVE|ALIVE|ACTED) before the first
    -- replacement, because the control interval above consumed its turn, and
    -- 5 (LIVE|ALIVE) afterwards. Requiring byte equality would require the
    -- engine to carry a dead round's completion forward -- the exact
    -- behaviour §6.3 requires INVALIDATED, and which
    -- `-completion-invalidated` asserts positively two lines below. The
    -- gameplay bits (LIVE, ENEMY, ALIVE) are still compared exactly, and the
    -- ENVIRONMENT comparison stays strict: there nothing may change at all.
    local ROUND_BITS = CB_F_ACTED | CB_F_REVIVED
    for i = 0, PTY_MAX - 1 do
      for _, n in ipairs(GAMEPLAY) do
        local got, was = H.u8(n, i), partyBefore[i][n]
        if n == "cb_flags" then
          got = got & ~ROUND_BITS
          was = was & ~ROUND_BITS
        end
        -- **A STATUS DURATION MAY ONLY FALL, AND THAT IS THE SAME EXEMPTION
        -- THE ROUND BITS GET.** `status_tick` decrements every duration once
        -- per round and the control interval crosses a round boundary, so
        -- byte equality would require the engine to hold a status still. It
        -- read equal until 026-D because no status was ever applied in this
        -- harness: the aggressive list had no status ability, so every nibble
        -- was zero and the comparison was vacuous. Measured the moment DAZE
        -- joined it: `cb_st_incap` 19 -> 18 on slot 0.
        --
        -- The relaxation is DIRECTIONAL, which is what keeps it strict: a
        -- duration that GROWS, or a status that appears where there was none,
        -- still fails -- and those are what a formation replacement
        -- corrupting party state would look like.
        -- **AND HP MAY FALL FOR A POISONED MEMBER, FOR THE SAME REASON.**
        -- `status_poison` damages once per round and the control interval
        -- crosses a round boundary, so a poisoned member's HP legitimately
        -- drops: measured 47 -> 43 -> 39 -> 35 -> 31 across the four
        -- formations, four points each, which is `POISON_STEP` exactly. It
        -- read equal until 026-D because the aggressive list carried no
        -- status ability, so nothing was ever poisoned and the comparison was
        -- vacuous for that field too.
        --
        -- STILL DIRECTIONAL AND STILL CONDITIONAL: HP may only FALL, and only
        -- while the member's poison nibble is set. An unpoisoned member's HP
        -- changing at all, or any member's HP RISING, still fails -- and those
        -- are what a formation replacement corrupting party state would look
        -- like.
        local poisoned = (H.u8("cb_st_pois_sil", i) & 0x0F) ~= 0
        local hpField = (n == "cb_hp_lo" or n == "cb_hp_hi")
        local statusField = n:sub(1, 6) == "cb_st_"
        if hpField and poisoned and got <= was then
          H.check(true, tag .. "-party-hp-poison-ticked-" .. n .. "-" .. i)
        elseif statusField and got <= was then
          H.check(true, tag .. "-party-status-ticked-" .. n .. "-" .. i)
        else
        H.check(got == was,
                tag .. "-party-preserved-" .. n .. "-" .. i .. ": " ..
                got .. " was " .. was ..
                (n == "cb_flags" and " (round bits masked)" or ""))
        end
      end
    end
    -- ---- §6.3: obsolete round invalidated, fresh round constructed ----
    -- No combatant may carry a completion from the replaced round, and the
    -- published order must be the one derived from the NEW rolls.
    local acted = 0
    for s = 0, CB_MAX - 1 do
      if (H.u8("cb_flags", s) & CB_F_ACTED) ~= 0 then acted = acted + 1 end
    end
    H.check(acted == 0,
            tag .. "-completion-invalidated: " .. acted .. " combatant(s) " ..
            "still carry the ACTED bit from the replaced round")
    checkInitiative(tag)
    H.check((H.u8("bt_flags") & BT_F_NEWFORM) == 0,
            tag .. "-signal-consumed: BT_F_NEWFORM is still set after the " ..
            "replacement, so a later environment change would wipe the " ..
            "enemies")
    H.screenshot("combat-formation-" .. form)
    if form == startForm and changes > 1 then break end
  end
  local nForms = 0
  for _ in pairs(seenForms) do nForms = nForms + 1 end
  H.check(nForms >= 4,
          "form-coverage: only " .. nForms .. " formation(s) were visited")
  H.check(changes >= 4,
          "form-repeats: only " .. changes .. " replacement(s) happened")

  -- ==================== COMMAND NAVIGATION AND THE ANIMATION =============
  -- §4 requires the accepted presentation animation still last 26 frames,
  -- because 022-C §6.3 did NOT adopt Candidate B's four-frame synthetic
  -- resolve window: M2-F.1 has no action resolution to put in it, so the
  -- accepted duration must be restored exactly rather than approximately.
  local animActor = waitForOwnedTurn("anim")
  H.check(animActor ~= nil,
          "anim-turn-owned: no party actor owned a turn before the " ..
          "demonstration dispatch, so every press below would be refused")
  -- ---- 022-E.3-R2 §7 / RC08: navigation and cancellation draw nothing ----
  -- Moving the command cursor, entering the ability list and backing out of
  -- it are not logical samples. Measured across the whole gesture sequence:
  -- the counter must not move at all, and the turn must not pass either.
  local rngBeforeNav = H.u8("rng_calls")
  H.press("down")
  H.press("up")
  H.press("a")                           -- into targeting or the ability list
  H.press("b")                           -- and back out
  H.check(H.u8("rng_calls") == rngBeforeNav,
          "nav-rng-unchanged: rng_calls moved from " .. rngBeforeNav ..
          " to " .. H.u8("rng_calls") ..
          " across cursor movement, a confirmation and a cancellation; none " ..
          "of those is a completed logical sample")
  H.check(ownedActor() == animActor,
          "nav-turn-retained: the turn left slot " .. tostring(animActor) ..
          " after a cancellation, which must not consume it")
  for _ = 1, 8 do
    if H.u8("bt_cmd") == 0 then break end
    H.press("up")
  end
  H.check(H.u8("bt_cmd") == 0,
          "anim-attack-selected: the cursor is on command " .. H.u8("bt_cmd"))
  H.press("a")
  H.check(H.u8("bt_phase") == BT_PHASE_TARGET,
          "anim-target-phase: bt_phase is " .. H.u8("bt_phase"))
  H.screenshot("combat-targeting")
  H.press("a")

  local rngBeforeDispatch = H.u8("rng_calls")
  local roundBeforeDispatch = H.u8("cb_round")
  local started = H.frame()
  -- **PLAYBACK NO LONGER BEGINS ON THE CONFIRM FRAME, AND 023-C.2 IS WHY.**
  -- The confirm publishes a REQUEST; bank 5's resolver walks it through
  -- validation, accuracy, criticality and application, and `bt_begin_anim`
  -- is gated on ACT_STAGE_READY. battle.s carries a poll that starts
  -- playback on the frame readiness arrives -- added because the FIRST
  -- version of that gate had no caller at all and measured "40 frames at
  -- phase TARGET with stage READY, an action resolved and never played
  -- back". So the dispatch is no longer frame-coincident with the playback,
  -- and asserting it was reported approved behaviour as a fault: measured
  -- act_stage $06, READY, with the phase still TARGET on the sampled frame.
  --
  -- THE WAIT IS BOUNDED AND THE ASSERTION IS UNCHANGED, so a dispatch that
  -- never reaches playback still fails here rather than being waited away.
  local reachedAnim = false
  for _ = 1, 120 do
    if H.u8("bt_phase") == BT_PHASE_ANIM then
      reachedAnim = true
      break
    end
    if H.u8("bt_phase") == BT_PHASE_MENU or H.u8("bt_phase") == BT_PHASE_OFF
    then
      break                        -- it resolved without playing back at all
    end
    H.wait(1)
  end
  H.check(reachedAnim,
          "anim-phase: bt_phase is " .. H.u8("bt_phase") ..
          " and playback never began within 120 frames of the dispatch " ..
          "(act_stage $" .. string.format("%02X", H.u8("act_stage")) ..
          " act_committed " .. H.u8("act_committed") .. ")")
  H.screenshot("combat-animation")
  local length = nil
  for n = 1, 120 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_MENU then
      length = H.frame() - started
      break
    end
  end
  H.check(length ~= nil, "anim-returns: the animation never returned to the "
          .. "menu")
  if length ~= nil then
    H.meta("animation_frames", length)
    -- **THE 26-FRAME FIGURE IS THAT TOOL'S SAMPLING, NOT AN ABSOLUTE PHASE
    -- DURATION, AND PINNING IT HERE WOULD MEASURE SOMETHING ELSE.**
    -- 022-B's 26 comes from `qualify_dispatch_ordering.py`, which taps A and
    -- runs five frames before it starts counting, so it observes the tail of
    -- a phase whose timer was `BT_ANIM_FRAMES` = 32 at the time, and is 48
    -- since BPI-001-R1 §1 -- which is a second reason the 26 cannot be
    -- pinned: it describes a measurement of a build that no longer exists.
    -- This script starts
    -- counting on the first sample after the dispatch and therefore measures
    -- a LONGER interval by construction. Asserting 26 here would be the
    -- "cite the figure whose sample it came from" rule broken in the most
    -- ordinary way.
    --
    -- So the duration is RECORDED, and bounded only widely enough to catch a
    -- playback that hung or that halved -- the two failure modes 022-B
    -- actually saw, at 58 frames for Candidate A and a hang for two of its
    -- controls. **The comparable 26-frame claim is made by re-running
    -- `qualify_dispatch_ordering.py` against the final ROM**, which is the
    -- tool that produced the number.
    -- **THE WINDOW IS DERIVED, AND KEPT THE WIDTH IT HAD.** It was 20..40
    -- around a 32-frame constant; at 48 the same proportions are 30..60.
    -- The lower bound stays above a HALVING (24) and the upper below a
    -- DOUBLING, which are the two failure modes named above, so this has not
    -- been loosened to accommodate §1 -- a build still running the old
    -- 32-frame timer fails it, which is exactly what should happen.
    local animLo = math.floor(BT_ANIM_FRAMES * 5 / 8)
    local animHi = math.floor(BT_ANIM_FRAMES * 5 / 4)
    H.checkRange(length, animLo, animHi,
                 "anim-duration: the playback lasted " .. length ..
                 " frames against BPI-001-R1 §1's " .. BT_ANIM_FRAMES ..
                 ", which is neither a hang nor the doubled " ..
                 "duration Candidate A produced; the comparable 26-frame " ..
                 "figure is qualify_dispatch_ordering.py's sampling of a " ..
                 "32-frame build and is checked there")
  end

  -- ---- M2-F.4 024-D: THE WINDOW IS NARROWED TO THE DISPATCH ----
  --
  -- ORIGINAL OBLIGATION: across the playback the counter may advance only if
  -- a NEW ROUND was constructed, and then by exactly twice that round's
  -- eligible population; if `cb_round` did not move, the advance must be
  -- zero -- because **the dispatch itself draws nothing**.
  --
  -- REASON FOR THE MOVE: that obligation is intact and is still asserted
  -- exactly. What changed is the WINDOW. The assertion used to sit after
  -- `waitForOwnedTurn`, and enemy turns now run inside that wait -- each
  -- drawing its own target sample and its resolution's -- so the window had
  -- stopped being "the dispatch" and had become "the dispatch and however
  -- many enemy actions followed it". Measured: an advance of 6 across a
  -- window whose round did not move.
  --
  -- NOTHING IS EXCLUDED AND NO BOUND IS LOOSENED: the equality is unchanged
  -- and is now evaluated where its subject actually ends.
  -- **THE SECOND DORMANT-COUNTER ASSERTION, CORRECTED THE SAME WAY.** It read
  -- `rng_calls == 0` after a dispatch, which was true while nothing
  -- maintained the byte. The obligation it was protecting is that **the
  -- dispatch itself draws nothing** -- and that survives precisely: across
  -- the playback the counter may advance only if a NEW ROUND was constructed,
  -- and then by exactly twice that round's eligible population. If `cb_round`
  -- did not move, the advance must be zero.
  local roundsAdvanced = H.u8("cb_round") - roundBeforeDispatch
  local expectedAdvance = 0
  if roundsAdvanced > 0 then
    expectedAdvance = (roundsAdvanced * 2 * #eligibleSlots()) % 256
  end
  H.check(((H.u8("rng_calls") - rngBeforeDispatch) % 256) == expectedAdvance,
          "after-anim-rng-accounting: rng_calls advanced by " ..
          ((H.u8("rng_calls") - rngBeforeDispatch) % 256) ..
          " across the dispatch while cb_round advanced by " ..
          roundsAdvanced .. ", so the contract gives " .. expectedAdvance ..
          "; the dispatch itself is not a logical sample")

  -- The model must be untouched by a whole dispatch: no mechanic exists.
  checkEnemies("after-anim", true)
  waitForOwnedTurn("after-anim")
  checkScalars("after-anim")
  checkInitiative("after-anim")

  -- ==================== EXIT AND EXPLORATION RESTORATION =================
  -- **START IS MENU-ONLY AND THAT SCOPE IS RETAINED, NOT WIDENED.** §6.4:
  -- `cb_diag_request` compares `bt_phase` against the command menu, exactly
  -- as `bt_input` did at `6571598`. The gesture is delivered in that phase
  -- rather than the harness asserting a wider authority than the engine has
  -- ever had.
  waitMenuPhase("combat-exit-gesture")
  H.press("start")
  local back = false
  for _ = 1, 400 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_OFF and H.u8("ppu_mask") ~= 0
       and H.u8("fade_level") == 0 then
      H.wait(8)
      back = true
      break
    end
  end
  H.check(back, "battle-exited: exploration never came back (phase=" ..
          H.u8("bt_phase") .. " mask=" .. H.u8("ppu_mask") ..
          " fade=" .. H.u8("fade_level") .. ")")
  local returnedColours = frameColours()
  H.check(returnedColours >= 4,
          "exploration-restored: the returned frame shows " ..
          returnedColours .. " distinct colour(s); an all-black frame has " ..
          "exactly one, and M2-D shipped exactly that past a passing " ..
          "qualification")
  H.check(#liveSprites() > 0,
          "exploration-restored-sprites: no sprite is live after the return")
  H.screenshot("combat-exploration-restored")

  H.meta("model_base", string.format("$%04X", H.addr("cbv_base")))
  H.meta("model_bytes", CBV_SIZE)
  H.meta("formations_visited", nForms)
  H.meta("formation_replacements", changes)
end)
