-- M2-F.3 CORE ACTION RESOLUTION, on an unrelated emulator. AUTHENTIC.
--
-- EXECUTION MODE: AUTHENTIC, declared before `H.run`. Everything here is driven
-- through the controller; nothing writes emulated memory, injects state, adds a
-- cheat or loads a save state. The mode guard REPLACES those entry points, so
-- an attempt fails the run rather than quietly producing instrumented evidence
-- in the authentic directory.
--
-- WHY THIS ITEM EXISTS. Assignment 023-C's qualification is entirely the
-- verification emulator's, and 023-A §21 PS08 asks for a RENDERED-PIXEL oracle
-- rather than a variable read. `support.render_background_colours` satisfies
-- that and is honest about being a software rasterisation of PPU state -- no
-- sprites, no scroll, no mid-frame register change. This item is the other
-- evidence class: an unrelated emulator's own framebuffer, plus a capture a
-- human can look at.
--
-- **THIS NOW RUNS ON THE PRODUCTION CANDIDATE.** 023-D adopted the resolver
-- into the ordinary build, so this is no longer evidence about a fixture in a
-- state no authored map can reach -- it is the shipped configuration, driven
-- by the controller, on an emulator that shares no code with the verification
-- one. The item was `resolver-fixture` during 023-C and is renamed with the
-- thing it describes.
--
-- **WHAT IT CANNOT ESTABLISH.** Mesen's rendered output did not distinguish a
-- deliberately mistimed mid-frame CHR bank write from a correct build -- four
-- video methods all passed on the broken build (014-C) -- so a pass here is
-- not a general rendering guarantee. What it does establish is that the glyphs
-- the nametable claims are reaching the screen as distinct colours, on an
-- emulator that shares no code with the verification one.

H.mode("authentic")

local NT = 0x2000
local TILE_BASE = 128
local FIRST_CHAR = 32
local LAST_CHAR = 94
local MSG_ROW = 20            -- BT_MSG_ROW + 1
local MSG_COL = 1
local BT_PHASE_OFF = 0
local BT_PHASE_MENU = 2

-- THE INDEPENDENT EXPECTATION, recomputed here rather than imported, so a
-- change to the renderer cannot change the oracle.
local function tileOf(ch)
  local c = string.byte(ch)
  if c < FIRST_CHAR or c > LAST_CHAR then c = FIRST_CHAR end
  return TILE_BASE + (c - FIRST_CHAR)
end

local function expect(text)
  local out = {}
  for i = 1, #text do out[i] = tileOf(text:sub(i, i)) end
  return out
end

local function ntRow(row, col, len)
  local out = {}
  for i = 0, len - 1 do out[i + 1] = H.ppu8(NT + row * 32 + col + i) end
  return out
end

local function sameList(a, b)
  if #a ~= #b then return false end
  for i = 1, #a do if a[i] ~= b[i] then return false end end
  return true
end

local function listStr(a)
  local p = {}
  for i = 1, #a do p[i] = tostring(a[i]) end
  return table.concat(p, ",")
end

-- One screen row's distinct colours. A text row must hold more than one: a
-- uniform band means the glyph pixels are not reaching the screen even though
-- the nametable says they should. This is the `BT_F_CURSOR` lesson -- a flag
-- that is set and never read is invisible to every test that reads the flag.
local function rowColours(py)
  local buf = emu.getScreenBuffer()
  local seen, n = {}, 0
  for px = 0, 255 do
    local c = buf[py * 256 + px + 1] & 0xFFFFFF
    if not seen[c] then seen[c] = true; n = n + 1 end
  end
  return n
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

H.run(function()
  H.check(enterBattle(), "resolver-battle-entered")

  -- The resolver's own symbols must be in the prelude, or every read below
  -- would raise rather than report. Asserting their PRESENCE is the other half
  -- of the `H.has` lesson: `H.has` is false for a symbol that exists but is
  -- not in the prelude, so it cannot tell "this build lacks the feature" from
  -- "I forgot to export it".
  H.check(H.has("act_stage"), "resolver-symbol-act_stage")
  H.check(H.has("act_committed"), "resolver-symbol-act_committed")
  H.check(H.has("act_dmg_lo"), "resolver-symbol-act_dmg_lo")

  -- Wait for a turn to be published, then ATTACK and confirm.
  local published = false
  for _ = 1, 300 do
    H.wait(1)
    if H.u8("act_actor") ~= 0xFF then published = true; break end
  end
  H.check(published, "resolver-actor-published")

  local rng0 = H.u8("rng_calls")
  H.press("a", 120)        -- ATTACK
  H.press("a", 120)        -- confirm the target

  local committed = false
  for _ = 1, 120 do
    H.wait(1)
    if H.u8("act_committed") ~= 0 then committed = true; break end
  end
  H.check(committed, "resolver-action-committed")

  -- Let it resolve, capturing the message line at the first frame the
  -- pipeline reports an outcome. READY is not observable at a frame boundary
  -- -- bank 5 publishes it and `bt_update` converts it to PLAY in the same
  -- main-loop pass -- so the flags are what to wait on.
  local applied, flags = false, 0
  for _ = 1, 240 do
    H.wait(1)
    flags = H.u8("act_flags")
    if (flags & 0x10) ~= 0 then applied = true; break end   -- AF_APPLIED
  end
  H.check(applied, "resolver-outcome-applied")

  local dmg = H.u8("act_dmg_lo") | (H.u8("act_dmg_hi") << 8)
  H.check(dmg > 0, "resolver-magnitude-nonzero")

  -- **023-D.1 MOVED THE OUTCOME TO AFTER THE ANIMATION**, so reading the line
  -- at AF_APPLIED now finds it BLANK -- measured, eight space glyphs (tile
  -- 128). The line is published when `bt_phase` leaves ANIM and held for
  -- BT_READ_FRAMES; wait for the publication rather than sampling where it
  -- used to be.
  local published = false
  for _ = 1, 240 do
    H.wait(1)
    local r = ntRow(MSG_ROW, MSG_COL, 1)
    if r[1] ~= TILE_BASE and r[1] ~= 0 then published = true; break end
  end
  H.check(published, "resolver-outcome-line-published-after-the-animation")

  -- THE MESSAGE LINE, from the nametable, against an expectation computed
  -- here. One of the three labels the pipeline can publish for a landed hit.
  local row = ntRow(MSG_ROW, MSG_COL, 8)
  local hit = sameList({ row[1], row[2], row[3] }, expect("HIT"))
  local crit = sameList(row, expect("CRITICAL"))
  local ko = sameList(row, expect("DEFEATED"))
  H.check(hit or crit or ko,
          "resolver-message-is-an-outcome-label  got tiles " .. listStr(row))

  -- AND THE GLYPHS MUST REACH THE SCREEN. A correct nametable with the
  -- pattern table unmapped renders a uniform band, and every tile-index
  -- oracle passes on it.
  local colours = 0
  for py = MSG_ROW * 8, MSG_ROW * 8 + 7 do
    local n = rowColours(py)
    if n > colours then colours = n end
  end
  H.check(colours > 1,
          "resolver-message-pixels-reach-the-screen  distinct colours "
          .. colours)
  H.screenshot("resolver-outcome-message")

  -- The RNG accounting a single-target attack is contracted to: accuracy once
  -- and criticality once. Derived from the design, not from this build.
  local drew = (H.u8("rng_calls") - rng0) & 0xFF
  H.checkEq(drew, 2, "resolver-two-samples-per-attack")

  -- Retirement, and the prompt restored.
  local retired = false
  for _ = 1, 400 do
    H.wait(1)
    if H.u8("act_stage") == 0 and H.u8("act_committed") == 0 then
      retired = true; break
    end
  end
  H.check(retired, "resolver-action-retired")
  H.screenshot("resolver-after-retirement")

  -- DEFEND consumes no combat RNG.
  --
  -- **A FIXED NUMBER OF PRESSES IS NOT A MENU POSITION, AND THE FIRST VERSION
  -- OF THIS CHECK WAS VACUOUS.** Three blind DOWN presses left `bt_cmd` at
  -- MAGIC, the A press opened the ability list, and the capture shows
  -- `CHOOSE ABILITY` -- yet the check PASSED, because opening an ability list
  -- draws no RNG either. It would have passed whether or not DEFEND was ever
  -- reached. So the cursor is driven until `bt_cmd` actually reads DEFEND,
  -- that is asserted BEFORE the press, and the published message is asserted
  -- after it.
  local BT_CMD_DEFEND = 3
  -- ---- M2-F.4 024-D: WAIT FOR A PARTY ACTOR TO OWN THE TURN ----
  --
  -- ORIGINAL OBLIGATION: drive the cursor to DEFEND and assert it arrived.
  -- That is unchanged and still asserted below.
  --
  -- REASON FOR THE ADDITION: enemies now take real turns. `cb_sync_actor`
  -- refuses ordinary command input while an ENEMY owns the turn -- correctly,
  -- and it always did -- but before M2-F.4 the enemy placeholder released the
  -- stage on the very next frame, so input came back almost immediately and
  -- the presses landed. Now an enemy turn runs a full action: measured here
  -- as `bt_cmd` reading 0 after ten DOWN presses, because not one of them was
  -- accepted. The cursor was never the subject of that failure.
  --
  -- So the ownership is established FIRST, and it is asserted rather than
  -- waited for silently -- a wait that times out and proceeds would put the
  -- original vacuity back, with the presses landing nowhere again.
  local PTY_MAX = 4
  local owned = false
  for _ = 1, 900 do
    local a = H.u8("act_actor")
    if a ~= 0xFF and a < PTY_MAX and H.u8("act_stage") == 0
       and H.u8("bt_timer") == 0 then
      owned = true
      break
    end
    H.wait(1)
  end
  H.check(owned,
          "resolver-defend-party-owns-turn: no party actor owned an "
          .. "interactive turn within 900 frames, so the DEFEND presses "
          .. "below could not be accepted (act_actor is "
          .. H.u8("act_actor") .. ", bt_timer " .. H.u8("bt_timer") .. ")")
  for _ = 1, 10 do
    if H.u8("bt_cmd") == BT_CMD_DEFEND then break end
    H.press("down", 120)
  end
  H.checkEq(H.u8("bt_cmd"), BT_CMD_DEFEND, "resolver-cursor-reached-defend")

  local before = H.u8("rng_calls")
  H.press("a", 120)
  local defending = false
  for _ = 1, 120 do
    H.wait(1)
    if sameList(ntRow(MSG_ROW, MSG_COL, 9), expect("DEFENDING")) then
      defending = true; break
    end
  end
  H.check(defending,
          "resolver-defend-publishes-its-label  got tiles "
          .. listStr(ntRow(MSG_ROW, MSG_COL, 9)))
  H.checkEq((H.u8("rng_calls") - before) & 0xFF, 0,
            "resolver-defend-draws-no-rng")
  H.screenshot("resolver-defend-message")

  -- THE EXHAUSTION HOLD, REACHED AUTHENTICALLY. 023-D section 8 asks for it
  -- captured, and no injection is needed: the authored formation is four
  -- grubs at 18 HP and an ordinary hit calculates 18-19, so four ATTACK
  -- actions exhaust the enemy side through the controller alone. The
  -- feasibility evidence for this case was INSTRUMENTED; this is not.
  local acted = 0
  for _ = 1, 24 do
    -- **A PRESS DURING PLAYBACK IS SWALLOWED**, which is the same phase gate
    -- that swallows the battle-exit gesture mid-action (F17). The first
    -- version of this loop pressed A immediately after the DEFEND animation
    -- and committed nothing: `resolver-further-actions-resolved count 0`,
    -- with the capture plainly showing CHOOSE A COMMAND and a live cursor.
    -- Wait for the menu phase before each attempt.
    -- **MENU IS NOT THE SAME AS "YOUR TURN AGAIN" SINCE 023-D.1.** The phase
    -- returns to MENU when the animation ends, but the reading hold still has
    -- BT_READ_FRAMES to run and the command column is not back yet; presses in
    -- that window are swallowed, and the loop reported `bt_cmd` stuck at 3.
    -- The prompt returning -- `bt_timer` reaching zero -- is the boundary a
    -- player acts on, so it is the one this waits for.
    local ready = false
    for _ = 1, 400 do
      if H.u8("bt_phase") == BT_PHASE_MENU and H.u8("bt_timer") == 0 then
        ready = true; break
      end
      H.wait(1)
    end
    if not ready then break end
    -- back to ATTACK from wherever the cursor sits
    for _ = 1, 8 do
      if H.u8("bt_cmd") == 0 then break end
      H.press("up", 120)
    end
    if H.u8("bt_cmd") ~= 0 then
      H.check(false, "resolver-cursor-stuck  bt_cmd " .. H.u8("bt_cmd")
              .. " phase " .. H.u8("bt_phase"))
      break
    end
    -- **DRIVEN ON OBSERVED STATE, NOT A FIXED NUMBER OF PRESSES.** Two blind A
    -- presses left the scene in TARGET with nothing published (phase 4, stage
    -- 0): one press was lost to the MENU->TARGET transition, which takes a
    -- frame. Press until targeting is actually open, then confirm.
    local BT_PHASE_TARGET = 4
    for _ = 1, 6 do
      if H.u8("bt_phase") == BT_PHASE_TARGET then break end
      H.press("a", 120)
    end
    -- **THE TARGET CURSOR DOES NOT SKIP DEFEATED ENEMIES**, which is a
    -- recorded limitation and is why this loop stalled: after the first
    -- attack the cursor still pointed at the grub it had killed, every
    -- confirm was refused PRE-COMMIT -- correctly, with NO TARGET on the
    -- message line -- and `act_committed` never set. The player's remedy is
    -- the player's remedy: move the cursor. This walks it to a live enemy
    -- before confirming, which also demonstrates that the refusal costs no
    -- turn.
    local committed = false
    for _ = 1, 12 do
      if H.u8("act_committed") ~= 0 then committed = true; break end
      local t = H.u8("bt_target")
      local f = H.cpu8(H.addr("cb_flags") + 4 + t)
      if (f & 0x01) == 0 or (f & 0x04) == 0 then
        H.press("right", 120)          -- that one is gone; try the next
      else
        H.press("a", 120)
        for _ = 1, 30 do
          H.wait(1)
          if H.u8("act_committed") ~= 0 then committed = true; break end
        end
      end
    end
    if not committed then
      -- **AN EXHAUSTED SIDE IS NOT A FAILURE TO COMMIT.** Once the last enemy
      -- is down the hold publishes `CB_EMPTY` and no action CAN commit --
      -- which is the invariant this item exists to show. The diagnostic below
      -- was right while debugging a stalled cursor and wrong as a permanent
      -- assertion: it fired on `actor 255 turn 0`, the hold working.
      local live = 0
      for i = 4, 7 do
        local fl = H.cpu8(H.addr("cb_flags") + i)
        if (fl & 0x01) ~= 0 and (fl & 0x04) ~= 0 then live = live + 1 end
      end
      if live == 0 then break end
      H.check(false, "resolver-no-commit  phase " .. H.u8("bt_phase")
              .. " stage " .. H.u8("act_stage")
              .. " cmd " .. H.u8("bt_cmd")
              .. " actor " .. H.u8("act_actor")
              .. " turn " .. H.u8("cb_turn"))
      break
    end
    acted = acted + 1
    -- 023-D.1's reading hold delays retirement by BT_READ_FRAMES, so every
    -- per-turn budget here needed widening.
    for _ = 1, 400 do
      H.wait(1)
      if H.u8("act_stage") == 0 and H.u8("act_committed") == 0 then break end
    end
  end
  H.check(acted > 0, "resolver-further-actions-resolved  count " .. acted)

  -- Count the enemy slots still alive, from the model the emulator can read.
  -- **THE PHASE IS READ FIRST, BECAUSE `cb_flags` MAY NOT BE THERE.** A
  -- concluded battle returns to exploration and `load_scene` reclaims the
  -- combat overlay, so counting living enemies after the scene has gone reads
  -- attribute data. The old form branched on that count and then asserted an
  -- EXHAUSTION HOLD -- no actor published for 180 frames -- which is the
  -- diagnostic behaviour 027-B replaces. Measured on the corrected build:
  -- `published` came back 180 of 180 because the overlay had changed hands.
  local phase = H.u8("bt_phase")
  H.screenshot("resolver-after-further-actions")

  if phase == 0 then
    -- **THE BATTLE CONCLUDED AND RELEASED THE SCENE, WHICH IS THE CLAIM.**
    -- Reaching exploration without a gesture is only possible through a
    -- published outcome: the exit in `cb_diag_request` tests `cb_outcome`.
    -- The outcome itself cannot be re-read here -- the overlay is gone -- and
    -- `EmulatedBattleOutcomes` reads it INSIDE the reading hold, which is the
    -- only place it is valid.
    H.check(true, "resolver-exhaustion-released-the-scene")
  else
    -- Still in the battle: then enemies must remain. The old HOLD state --
    -- in the scene with every enemy dead -- is what must be unrepresentable.
    local alive = 0
    for i = 4, 7 do
      local f = H.cpu8(H.addr("cb_flags") + i)
      if (f & 0x01) ~= 0 and (f & 0x04) ~= 0 then alive = alive + 1 end
    end
    -- **A CONCLUDED BATTLE NO LONGER RELEASES BY ITSELF, AND F7-PRES-004 IS
    -- WHY.** 027-R3 makes the victory results persist until the player
    -- acknowledges them, so "every enemy defeated and the scene still open"
    -- is now a legitimate state -- measured, phase 2 with outcome 1 and the
    -- line reading VICTORY. What must still be unrepresentable is the old
    -- HOLD: open, exhausted and with NO outcome published. So the published
    -- outcome is accepted here, and the release is then driven with the A
    -- press the player would make, which keeps the original claim intact
    -- rather than dropping it.
    local outcome = H.u8("cb_outcome")
    if alive == 0 and outcome ~= 0 then
      H.check(true, "resolver-victory-awaiting-acknowledgement  outcome " ..
              outcome)
      H.press("a")
      local released = false
      for _ = 1, 600 do
        H.wait(1)
        if H.u8("bt_phase") == 0 then released = true; break end
      end
      H.check(released,
              "resolver-acknowledged-victory-releases  A was pressed on a " ..
              "published victory and the scene did not return to exploration")
      return
    end
    H.check(alive > 0,
            "resolver-no-exhaustion-hold  every enemy is defeated, the " ..
            "scene is still open at phase " .. phase ..
            " and NO outcome is published -- 027-B requires a concluded " ..
            "battle to conclude")
    -- Reported rather than skipped: a check that cannot run must say so.
    H.check(true, "resolver-hold-NOT-REACHED-this-run  alive " .. alive)
  end
end)
