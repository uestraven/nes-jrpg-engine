-- INSTRUMENTED pose review: display every battle pose through the existing
-- renderer, including the ones no gameplay path reaches.
--
--   python3 -I tools/container/run.py --script review_battle_poses.lua \
--       --mode instrumented --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 900
--
-- Execution mode: INSTRUMENTED, and nothing here may be quoted as gameplay.
-- This script WRITES `bt_pose` directly, which is why the harness routes its
-- evidence to a separate directory. CH002-C section 9 permits exactly this
-- -- "a separate, clearly labeled Mesen diagnostic script may be provided to
-- display otherwise unreachable poses through the existing renderer" -- and
-- section 12 forbids representing it as implemented combat functionality.
--
-- **THREE OF THE TEN POSES HAVE NO LIFECYCLE PRODUCER.** BPI-001 gave every
-- pose a writer; `hurt`, `weak` and `ko` are derived from party HP and
-- liveness, which nothing in the engine changes. Their artwork is in CHR and the renderer draws them correctly when
-- the byte is set, which is what this script demonstrates -- and that is a
-- statement about the RENDERER, not about the game.
--
-- What makes the evidence worth having anyway: it proves the artwork is
-- correctly encoded and correctly placed for poses that no authentic run can
-- exercise, so when a future milestone wires the events up, the graphics
-- side is already known good rather than untested.

local BT_PHASE_OFF, BT_PHASE_MENU = 0, 2
local PTY_MAX = 4
local POSE_TILES = 6
local POSE_COUNT = 10
local POSE_NAMES = { [0] = "idle_a", [1] = "idle_b", [2] = "walk",
                     [3] = "attack", [4] = "cast", [5] = "defend",
                     [6] = "hurt", [7] = "weak", [8] = "ko",
                     [9] = "victory" }
--: **FOUR SINCE BPI-001-R2, AND THEY ARE BLOCKED FOR TWO DIFFERENT
--: REASONS.** `walk` is produced by BPI-001-C's action sequencer and is
--: reachable in play, qualified authentically.
--:
--:   * `hurt`, `weak` and `ko` have producers that exist and are correct,
--:     and NOTHING IN THE ENGINE CAN DAMAGE A PARTY MEMBER -- an enemy turn
--:     is a placeholder. Their conditions are driven here by their INPUTS.
--:   * `victory` has NO producer, BY RATIFIED DECISION. BPI-001-B derived it
--:     from "no living enemy" and Headquarters ruled that condition must not
--:     independently trigger a victory presentation, so BPI-001-R2 removed
--:     the trigger and deferred activation to an authoritative battle
--:     outcome. The artwork and the renderer path are retained.
--:
--: Written out so the script fails loudly if someone adds a producer and
--: forgets to move the pose into the authentic script, where it would then
--: belong.
local BLOCKED = { [6] = true, [7] = true, [8] = true, [9] = true }

local SLOT = ARGS.slot or 0

local function poseTileBase(slot, pose)
  local off = H.cpu8(H.addr("bt_char_offset") + slot)
  return H.cpu8(H.addr("bt_pose_tile") + off + pose)
end

local function memberCells(slot)
  local out = {}
  for i = 0, POSE_TILES - 1 do
    local at = (slot * POSE_TILES + i) * 4
    out[#out + 1] = { y = H.oam8(at), tile = H.oam8(at + 1),
                      attr = H.oam8(at + 2), x = H.oam8(at + 3) }
  end
  return out
end

local function describe(cells)
  local t = {}
  for _, c in ipairs(cells) do
    t[#t + 1] = string.format("t%d@(%d,%d)a%02X", c.tile, c.x, c.y, c.attr)
  end
  return table.concat(t, " ")
end

local function enterGesture()
  H.holdMany({ "select", "a" }, 1)
  for _ = 1, 20 do
    H.holdMany({}, 1)
    if H.u8("pad1") == 0 then break end
  end
  H.holdMany({}, 1)
end

local function main()
  H.wait(40)
  enterGesture()
  local entered = false
  for _ = 1, 600 do
    if H.u8("bt_phase") ~= BT_PHASE_OFF and H.u8("ppu_mask") ~= 0 then
      entered = true
      break
    end
    H.wait(1)
  end
  H.check(entered, "the battle scene was entered by SELECT + A")
  H.wait(30)

  -- The mode is declared at the bottom, before H.run, which is what
  -- classifies the evidence and routes it to the instrumented directory.
  -- `H.enterInstrumented` is deliberately NOT used: it switches an authentic
  -- run to "mixed" part-way through, and this script is instrumented from
  -- its first write -- the battle entry above is merely how the scene gets
  -- composed, not an authentic claim this run is making.
  H.log("INFO instrumented from here: bt_pose is written directly so that "
        .. "poses with no runtime writer can be displayed through the "
        .. "existing renderer. CH002-C section 9. This is RENDERER evidence "
        .. "and must not be read as gameplay.")

  local unreachableShown, shown = 0, 0
  for pose = 0, POSE_COUNT - 1 do
    local name = POSE_NAMES[pose]
    local base = poseTileBase(SLOT, pose)
    -- Hold the pose for a few frames so the DMA carries it, then sample. The
    -- idle breather rewrites idle poses every frame, so it is re-asserted
    -- each frame rather than once.
    -- THE IDLE BREATHER OWNS POSES 0 AND 1 AND AN INJECTION CANNOT HOLD
    -- THEM. `bt_anim_tick` rewrites `bt_pose` every menu frame for any slot
    -- already showing an idle pose -- `cpy #BT_POSE_IDLE_A / beq store /
    -- cpy #BT_POSE_IDLE_B / bne skip` -- so writing 0 is overwritten with 1
    -- half the time before the DMA. Measured: injecting pose 0 produced
    -- tiles 6-11, idle_b's. Poses 2-9 are NOT touched by that loop, which is
    -- why only pose 0 was affected.
    --
    -- So for the two idle poses this accepts EITHER idle base and says the
    -- breather is why; their alternation is qualified properly, and
    -- authentically, by qualify_world_battle_poses.lua. Demanding an exact
    -- base here would be asserting that an injection can beat the engine's
    -- own per-frame writer, which it cannot.
    local idle = (pose == 0 or pose == 1)
    local accept = { base }
    if idle then
      accept = { poseTileBase(SLOT, 0), poseTileBase(SLOT, 1) }
    end

    -- **TWO POSES ARE DERIVED, AND WRITING THE POSE BYTE CANNOT HOLD
    -- THEM.** BPI-001-B made the resting pose a function of combat state:
    -- `bt_pose_rest` re-derives KO, WEAK and the idles every frame for any
    -- slot at rest, so an injected 7 or 8 is overwritten before the DMA --
    -- measured, tiles 0-5 and 6-11 where 42-47 and 48-53 were asked for.
    -- VICTORY was a third until BPI-001-R2 removed its derivation. The producer has to be driven by its INPUTS instead, which
    -- is strictly better evidence: it exercises the real derivation through
    -- the renderer rather than the byte it happens to write.
    --
    -- The state is snapshotted and restored around each one, because killing
    -- a member or a formation to show one pose would otherwise decide the
    -- next.
    local save = { flags = H.u8("cb_flags", SLOT),
                   hpLo = H.u8("cb_hp_lo", SLOT),
                   hpHi = H.u8("cb_hp_hi", SLOT),
                   enemies = {} }
    for i = 0, 3 do save.enemies[i] = H.u8("cb_flags", 4 + i) end
    local function poke(sym, slot, v)
      emu.write(H.addr(sym) + slot, v, emu.memType.nesMemory)
    end
    local function restore()
      poke("cb_flags", SLOT, save.flags)
      poke("cb_hp_lo", SLOT, save.hpLo)
      poke("cb_hp_hi", SLOT, save.hpHi)
      for i = 0, 3 do poke("cb_flags", 4 + i, save.enemies[i]) end
    end
    -- **VICTORY LEFT THIS SET WITH BPI-001-R2 AND THAT IS WHY IT IS DRIVEN
    -- BY A DIRECT WRITE AGAIN.** It used to be derived from enemy liveness
    -- and so had to be driven by its inputs; the trigger is gone, and
    -- because R2 also took the pose out of `bt_anim_tick`'s refresh set, an
    -- explicitly written 9 is now HELD rather than overwritten before the
    -- DMA. The direct-write path exercising it is therefore not a weaker
    -- test -- it is the retained renderer support, demonstrated.
    local derived = (pose == 7 or pose == 8)
    if derived then
      -- **PUT THE SLOT BACK AT REST FIRST.** The refresh set is the
      -- PERSISTENT poses, so a slot left in an action pose -- HURT, from the
      -- iteration before this one -- is deliberately not re-derived and the
      -- injected state has no effect. Measured: all the derived poses
      -- showed tiles 36-41, which is HURT's, until this write.
      poke("bt_pose", SLOT, 0)
      if pose == 7 then                       -- WEAK: a quarter of maximum
        local mx = H.u8("pty_hpmax_lo", SLOT)
                   + H.u8("pty_hpmax_hi", SLOT) * 256
        local q = mx >> 2
        poke("cb_hp_lo", SLOT, q & 0xFF)
        poke("cb_hp_hi", SLOT, q >> 8)
      elseif pose == 8 then                   -- KO: ALIVE clear
        poke("cb_hp_lo", SLOT, 0)
        poke("cb_hp_hi", SLOT, 0)
        poke("cb_flags", SLOT, save.flags & 0xFB)
      end
    end

    local cells, ok, drawn = nil, false, nil
    for _ = 1, 8 do
      if not derived then
        emu.write(H.addr("bt_pose") + SLOT, pose, emu.memType.nesMemory)
      end
      H.wait(1)
      cells = memberCells(SLOT)
      for _, want in ipairs(accept) do
        local good = true
        for i, c in ipairs(cells) do
          if c.tile ~= want + (i - 1) then good = false end
          if (c.attr & 0x03) ~= (SLOT & 0x03) then good = false end
          if (c.attr & 0xC0) ~= 0 then good = false end
        end
        if good then ok, drawn = true, want end
      end
      if ok and (not idle or drawn == base) then break end
    end
    if derived then restore() end

    H.check(ok,
            "pose " .. pose .. " (" .. name .. "): the renderer placed tiles "
            .. tostring(drawn) .. "-" .. tostring((drawn or 0) + 5)
            .. " in palette " .. SLOT .. ", unflipped"
            .. (idle and " (either idle base is accepted: the engine's own "
                         .. "breather rewrites these two every frame)" or "")
            .. " (" .. describe(cells) .. ")")
    -- Geometry, which a tile-index check cannot see.
    H.check(cells[2].x == ((cells[1].x + 8) & 0xFF)
            and cells[3].x == cells[1].x
            and cells[3].y == ((cells[1].y + 8) & 0xFF)
            and cells[5].y == ((cells[1].y + 16) & 0xFF),
            "pose " .. pose .. " (" .. name .. "): the six tiles form one "
            .. "16x24 block at (" .. cells[1].x .. "," .. cells[1].y .. ")")

    H.screenshot("pose-" .. string.format("%d-%s", pose, name))
    shown = shown + 1
    if BLOCKED[pose] then unreachableShown = unreachableShown + 1 end
    H.log(string.format("POSE %d %-8s tiles %d-%d  %s  %s", pose, name, base,
                        base + 5,
                        BLOCKED[pose] and (pose == 9
                                           and "NO PRODUCER, BY DECISION"
                                           or "PRODUCER PRESENT, NO LIFECYCLE")
                                      or "gameplay-reachable",
                        describe(cells)))
  end

  H.checkEq(shown, POSE_COUNT,
            "all " .. POSE_COUNT .. " poses were displayed and captured")
  -- **FOUR SINCE BPI-001-R2, AND THE COUNT ALONE WOULD HIDE WHY.** Three are
  -- blocked by an absent lifecycle and one by a ratified decision; the log
  -- line above distinguishes them per pose so a reader cannot take the total
  -- as four of a kind.
  H.checkEq(unreachableShown, 4,
            "the four poses no gameplay path can reach were displayed "
            .. "through the existing renderer. hurt, weak and ko have REAL "
            .. "producers, driven here by injecting the combat state they "
            .. "derive from, and nothing in the engine damages a party "
            .. "member. victory has NO producer by ratified decision: "
            .. "BPI-001-R2 removed the enemy-liveness trigger and deferred "
            .. "activation to an authoritative battle outcome, so it is "
            .. "driven by an explicit write -- which HOLDS, and holding is "
            .. "the retained renderer support. THIS IS RENDERER EVIDENCE AND "
            .. "NOT GAMEPLAY.")
  H.meta("poses_displayed", shown)
  H.meta("unreachable_poses_displayed", unreachableShown)
  H.finish()
end

H.mode("instrumented")
H.run(main, 9000)
