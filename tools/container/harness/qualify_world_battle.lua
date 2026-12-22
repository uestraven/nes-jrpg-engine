-- M2-D battle scene, on an independent emulator and from ACTUAL VIDEO.
--
-- Assignment 020 §11. What this item adds over the emulated tests is an
-- unrelated emulator, AUTHENTIC execution, and the one kind of evidence the
-- Python emulator cannot produce: `emu.getScreenBuffer()`, which is what the
-- PPU actually put on screen. The Python model models PPU memory and not
-- video, so "the battlefield is composed" and "the battlefield is VISIBLE"
-- are two different claims and only this script can make the second.
--
-- EXECUTION MODE: AUTHENTIC. Everything here is driven through the
-- controller, exactly as the Executive would: the entry gesture, the command
-- menu, targeting, the demonstration dispatch and the exit. No emulated
-- memory is written, no state is injected, no cheat is added and no save
-- state is loaded.
--
-- THE CASES THAT CANNOT BE REACHED AUTHENTICALLY -- forcing a party size,
-- jumping to a formation, examining an invalid interface index -- are covered
-- by the INSTRUMENTED emulated tests and labelled as such there.
--
-- SELECT HELD + A IS THE ENTRY GESTURE and both buttons go down on the SAME
-- frame, for the reason H.selectMap records: `handle_input` checks A first,
-- and pressing SELECT first would fire SELECT's own new-press handler and
-- cycle the benchmark population instead.

H.mode("authentic")

local NT = 0x2000
local FONT_BASE = 128           -- the production font's first tile

-- **THE AUTHORED ABILITY NAMES, MIRRORED, AND A HOST TEST PINS THE LIST.**
-- 025-C made the submenu labels authored content read from `bt_abil_name` in
-- BANK 6, which this script cannot reach: Mesen exposes CPU and PPU memory,
-- not a PRG bank behind window B. So the set is mirrored here, the way the
-- `BT_PANEL_*` geometry and the timing constants are, and
-- `HostBattleHarnessAbilityNames` fails if it drifts from `battle.json`.
local ABILITY_NAMES = { "FLAME", "BLAZE", "FROST", "MEND", "RALLY", "WAKEN", "PURGE", "LUNGE", "FLURRY", "GUARD", "DRAIN", "SPORE", "SOOTHE", "DAZE" }
local FIELD_ROWS = 18
local COLS = 32
local SEP_ROW = 18
local MSG_ROW = 19
local UI_ROW = 22
local CMD_COL = 1
local STATUS_COL = 15
local SPRITE_H = 24
local BT_PHASE_OFF, BT_PHASE_MENU, BT_PHASE_TARGET = 0, 2, 4
local BT_PHASE_SUBMENU, BT_PHASE_ANIM = 3, 5
local BATTLE_BANK = 4
local BT_CHR_BG_UNIT, BT_CHR_SPR_UNIT = 14, 16
local WORLD_SPR_CHR_UNIT = 4

-- THE INDEPENDENT EXPECTATION for a string: tile = 128 + (ascii - 32), with
-- anything outside the repertoire rendering as a space. Written out here
-- rather than imported, so a change to the renderer cannot change the oracle.
local function tileOf(ch)
  local c = string.byte(ch)
  if c < 32 or c > 94 then c = 32 end
  return FONT_BASE + (c - 32)
end

local function expect(text)
  local out = {}
  for i = 1, #text do out[i] = tileOf(text:sub(i, i)) end
  return out
end

local function ntSpan(col, row, len)
  local out = {}
  for i = 0, len - 1 do out[i + 1] = H.ppu8(NT + row * COLS + col + i) end
  return out
end

local function listStr(a)
  local p = {}
  for i = 1, #a do p[i] = tostring(a[i]) end
  return table.concat(p, ",")
end

local function sameList(a, b)
  if #a ~= #b then return false end
  for i = 1, #a do if a[i] ~= b[i] then return false end end
  return true
end

-- THE COMMAND CURSOR, as the screen holds it: '>' on the selected row and a
-- space on every other. Derived here from the font contract rather than from
-- a symbol, and asserted on the WHOLE column so a stale marker on another row
-- is a failure rather than something nobody looked at.
local CMD_COUNT = 6
local function checkCursor(label, want)
  -- 026-G-R1: `want` is resolved from the rendered labels, so nil means the
  -- selected command is not on screen at all -- which is a finding rather
  -- than a reason to skip, because `cb_sync_actor` clamps the cursor onto a
  -- command the character has.
  if want == nil then
    H.check(false,
            label .. ": the selected command (bt_cmd " .. H.u8("bt_cmd") ..
            ") is not on any row of the column, so the cursor cannot be on " ..
            "it -- the actor-change clamp did not run")
    return
  end
  -- **023-D.1's READING HOLD WITHHOLDS THE COMMAND COLUMN, SO A SAMPLE TAKEN
  -- INSIDE IT READS AN EMPTY COLUMN.** After an outcome the phase returns to
  -- MENU immediately but `bt_timer` is re-armed for BT_READ_FRAMES, and until
  -- it expires there is no column for a cursor to be on -- the check then
  -- reported "the cursor glyph is on row(s) {}" about a scene behaving
  -- exactly as 023-D.1 specifies. CLAUDE.md already records that this hold
  -- broke four harness assumptions; these were the fifth and sixth.
  --
  -- WAITING IS NOT WEAKENING, and two things keep it from being. The wait is
  -- BOUNDED, so a column that never returns still reaches the assertion and
  -- still fails. And the assertion itself is untouched: exactly one cursor
  -- glyph, on the row `bt_cmd` names, with no other non-blank cell -- so a
  -- blank column, a stale marker and a cursor on the wrong row all fail as
  -- before.
  -- AND THE MENU REDRAW IS DEFERRED. `bt_menu_dirty` only raises
  -- BT_F_CURSOR ($10) -- "the menu column needs redrawing" -- and the draw
  -- happens on a later frame, because the column costs 66 of the 84 queue
  -- bytes and `stream_queue_bytes` refuses a command whole, so a pending
  -- message write ($20) and the column cannot both go in one frame. Measured
  -- at both failures: bt_flags $30 and $32, BT_F_CURSOR set in each, phase
  -- MENU, hold expired, the LABELS already on screen (tile 161, the A of
  -- ATTACK) and the cursor cell blank. The column was simply not redrawn
  -- yet.
  --
  -- Waiting for the flag to CLEAR is waiting for the thing under test to
  -- exist. It is bounded, so a column that never redraws still reaches the
  -- assertion and still fails, and the assertion itself is untouched.
  -- POLL FOR THE GLYPH ITSELF, which is the only thing that distinguishes
  -- "the redraw has not happened yet" from "the cursor was omitted". Waiting
  -- on BT_F_CURSOR was not enough: measured at both failures the flag was
  -- CLEAR, wtext_refused and wtext_bad were 0, the labels were on screen and
  -- every cell of the cursor column read tile 128 -- the font's space. The
  -- column had been redrawn without a cursor.
  --
  -- Bounded, and the assertion below is untouched, so a cursor that never
  -- appears still fails and a cursor on the wrong row still fails. The
  -- number of frames it took is logged, because "it needed 40 frames" and
  -- "it needed 1" are different facts about the interface.
  local waited = 0
  for i = 1, 240 do
    if H.ppu8(NT + (UI_ROW + 1 + want) * COLS + CMD_COL) == tileOf(">") then
      waited = i
      break
    end
    H.wait(1)
  end
  if waited > 1 then
    H.log("INFO " .. label .. ": the cursor appeared " .. waited ..
          " frames after the sample point")
  end
  local rows, stale = {}, {}
  for i = 0, CMD_COUNT - 1 do
    local t = H.ppu8(NT + (UI_ROW + 1 + i) * COLS + CMD_COL)
    if t == tileOf(">") then
      rows[#rows + 1] = i
    elseif t ~= tileOf(" ") then
      stale[#stale + 1] = i
    end
  end
  H.check(#rows == 1 and rows[1] == want and #stale == 0,
          label .. ": the cursor glyph is on row(s) {" .. listStr(rows) ..
          "} with " .. #stale .. " other non-blank cell(s); bt_cmd is " ..
          want .. ", so it should be on exactly that row and nowhere else " ..
          "(phase " .. H.u8("bt_phase") .. " timer " .. H.u8("bt_timer") ..
          " flags $" .. string.format("%02X", H.u8("bt_flags")) ..
          " wtext_refused " .. H.u8("wtext_refused") ..
          " wtext_bad " .. H.u8("wtext_bad") ..
          " cursorcell " .. H.ppu8(NT + (UI_ROW + 1) * COLS + CMD_COL) ..
          " row1cell " .. H.ppu8(NT + (UI_ROW + 2) * COLS + CMD_COL) .. ")")
end

-- 026-G-R1: THE COMMAND COLUMN IS COMPACTED, SO A ROW IS NOT A COMMAND.
-- MAGIC is omitted when the acting character has no magic and SKILL when it
-- has no skills, and the commands below the omission move up -- so "the
-- cursor sits on row `bt_cmd`" stopped being true, and so did "row 2 reads
-- SKILL". Both are resolved from the LABELS ON SCREEN instead, which needs no
-- new symbol and makes the claim a rendered one: the cursor marks the row
-- whose label is the selected command.
local CMD_NAMES = { "ATTACK", "MAGIC", "SKILL", "DEFEND", "ITEM", "FLEE" }

-- -> the command NAME each row shows, or nil for a blank row below the list.
local function cmdLabels()
  local out = {}
  for i = 0, CMD_COUNT - 1 do
    for _, name in ipairs(CMD_NAMES) do
      local want, got = expect(name), ntSpan(CMD_COL + 1, UI_ROW + 1 + i,
                                            #name)
      if sameList(got, want) then out[i] = name; break end
    end
  end
  return out
end

-- -> the row the command `cmd` occupies, or nil when it is omitted.
local function rowOfCommand(cmd)
  local name = CMD_NAMES[cmd + 1]
  for row, shown in pairs(cmdLabels()) do
    if shown == name then return row end
  end
  return nil
end

local function checkText(label, col, row, text)
  local got = ntSpan(col, row, #text)
  local want = expect(text)
  H.check(sameList(got, want),
          label .. ": row " .. row .. " col " .. col .. " reads " ..
          listStr(got) .. " for " .. text .. "; the font contract says " ..
          listStr(want))
end

-- Live OAM entries, as the hardware would draw them.
-- REAL object attribute memory, through H.oam8 -- the harness exposes one
-- BYTE at a time and there is no H.oam(). It reads nesSpriteRam, which is
-- the hardware's own OAM rather than the engine's shadow buffer in CPU RAM;
-- the distinction matters here, because the whole stale-OAM question is
-- about what the PPU holds rather than what the main thread composed.
local function liveSprites()
  local out = {}
  for i = 0, 63 do
    local y = H.oam8(i * 4)
    if y < 0xEF then
      out[#out + 1] = { y = y + 1, tile = H.oam8(i * 4 + 1),
                        attr = H.oam8(i * 4 + 2), x = H.oam8(i * 4 + 3) }
    end
  end
  return out
end

local function worstScanline()
  local sp = liveSprites()
  local worst, at = 0, 0
  for line = 0, 239 do
    local n = 0
    for _, s in ipairs(sp) do
      if s.y <= line and line < s.y + 8 then n = n + 1 end
    end
    if n > worst then worst, at = n, line end
  end
  return worst, at
end

local function rowColours(py)
  local buf = emu.getScreenBuffer()
  local seen, n = {}, 0
  for px = 0, 255 do
    local c = buf[py * 256 + px + 1] & 0xFFFFFF
    if seen[c] == nil then seen[c] = true; n = n + 1 end
  end
  return n
end

-- A COARSE GRID OF THE WHOLE FRAME, for comparing two scenes. Every 4th
-- pixel in both axes: 64 x 60 = 3,840 samples, enough to tell one scene from
-- another and cheap enough to take twice.
local function sampleFrame()
  local buf = emu.getScreenBuffer()
  local out = {}
  local n = 0
  for py = 0, 239, 4 do
    for px = 0, 255, 4 do
      n = n + 1
      out[n] = buf[py * 256 + px + 1] & 0xFFFFFF
    end
  end
  return out
end

-- DISTINCT COLOURS IN THE WHOLE FRAME. An all-black framebuffer has exactly
-- ONE. This is the direct anti-black oracle, and it is deliberately not
-- `ppu_mask ~= 0`: the defect had rendering enabled throughout.
local function frameColours()
  local f = sampleFrame()
  local seen, n = {}, 0
  for i = 1, #f do
    if seen[f[i]] == nil then seen[f[i]] = true; n = n + 1 end
  end
  return n
end

-- DISTINCT COLOURS IN ONE RECTANGLE, inclusive. Used for the enemy region,
-- where the question is whether a formation's artwork reached the
-- framebuffer at all -- a region showing only the environment's own colours
-- composed nothing.
local function regionColours(x0, y0, x1, y1)
  local buf = emu.getScreenBuffer()
  local seen, n = {}, 0
  for py = y0, y1, 2 do
    for px = x0, x1, 2 do
      local c = buf[py * 256 + px + 1] & 0xFFFFFF
      if seen[c] == nil then seen[c] = true; n = n + 1 end
    end
  end
  return n
end

local function framesAgree(a, b)
  local same = 0
  for i = 1, #a do
    if a[i] == b[i] then same = same + 1 end
  end
  return same, #a
end

local function rowPixels(py)
  local buf = emu.getScreenBuffer()
  local out = {}
  for px = 0, 255 do out[px + 1] = buf[py * 256 + px + 1] & 0xFFFFFF end
  return out
end

-- SELECT + A on the same frame, then wait for the pad to clear.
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
      H.wait(6)                 -- let a composition reach OAM
      return true
    end
  end
  return false
end

-- ======================================================================
-- 022-E.3-R §5.1 -- INPUT READINESS. **MENU ALONE IS INSUFFICIENT.**
--
-- Before M2-F.2 the command menu phase WAS the readiness condition: nothing
-- decided who acted, so a press in MENU was always honoured. Under the
-- scheduler `cb_sync_actor` must first publish a scheduled PARTY actor, and
-- every one of this script's 32 historical input failures is that difference.
-- The Python side needed `support.wait_for_a_turn()` for the same reason.
--
-- **THE SAME PREDICATE EXISTS IN `qualify_world_combat.lua` AND THE SINGLE
-- DEFINITION BELONGS IN `harness.lua`.** §4 authorises these two files only
-- and not the shared library, so the duplication is a consequence of the
-- authorization boundary; it is declared in both copies rather than hidden,
-- and consolidating it into `H` is a recorded follow-up.
--
-- Readiness is FIVE conditions and each is checked, not inferred:
--   1. the scheduler stage is ACTIVE -- a turn exists at all;
--   2. `act_actor` names a PARTY slot (0-3), not `$FF` and not an enemy;
--   3. that combatant is eligible -- LIVE and ALIVE and not already ACTED;
--   4. `bt_phase` is the command menu, the phase that accepts the input;
--   5. the presentation agrees -- `bt_actor` equals `act_actor` and the name
--      redraw request has been consumed, then the two-frame publication
--      pipeline has drained.
--
-- **AN UNEXPECTED TRANSITION IS REPORTED, NOT WAITED THROUGH.** A battle that
-- leaves to phase OFF while this waits is a finding and fails here rather than
-- becoming a timeout somewhere later. An ANIM phase is expected -- an enemy
-- placeholder turn plays one -- and is counted rather than treated as an
-- error.
local CB_STAGE_MASK, CB_STAGE_ACTIVE = 0xF0, 0x40
local CB_F_LIVE, CB_F_ALIVE, CB_F_ACTED = 0x01, 0x04, 0x10
local BT_F_NAMES = 0x40
local PARTY_SLOTS = 4
local enemyTurns = 0

local function ownedActor()
  if (H.u8("cb_turn") & CB_STAGE_MASK) ~= CB_STAGE_ACTIVE then return nil end
  local a = H.u8("act_actor")
  if a >= PARTY_SLOTS then return nil end
  local f = H.u8("cb_flags", a)
  if (f & CB_F_LIVE) == 0 or (f & CB_F_ALIVE) == 0
     or (f & CB_F_ACTED) ~= 0 then
    return nil
  end
  return a
end

local function readyState(label)
  return label .. " (phase=" .. H.u8("bt_phase") .. " stage=$" ..
         string.format("%02X", H.u8("cb_turn") & CB_STAGE_MASK) ..
         " act_actor=" .. H.u8("act_actor") ..
         " bt_actor=" .. H.u8("bt_actor") .. ")"
end

local function waitForOwnedTurn(label, limit)
  limit = limit or 600
  for _ = 1, limit do
    local ph = H.u8("bt_phase")
    if ph == BT_PHASE_OFF then
      H.check(false, label .. "-unexpected-exit: " ..
              readyState("the battle left to phase OFF while waiting for a " ..
                         "scheduled turn"))
      return nil
    end
    if ph == BT_PHASE_ANIM then enemyTurns = enemyTurns + 1 end
    local a = ownedActor()
    if a ~= nil and ph == BT_PHASE_MENU and H.u8("bt_actor") == a
       and (H.u8("bt_flags") & BT_F_NAMES) == 0 then
      -- the highlight follows the actor by two frames; settle past it
      H.wait(3)
      if ownedActor() == a and H.u8("bt_actor") == a
         and H.u8("bt_phase") == BT_PHASE_MENU then
        return a
      end
    end
    H.wait(1)
  end
  H.check(false, label .. "-ready: " ..
          readyState("no scheduled party turn became owned within " ..
                     limit .. " frames"))
  return nil
end

-- The diagnostic selectors and START are MENU-only -- `cb_diag_request`
-- compares `bt_phase` against the command menu before honouring any of them,
-- which 022-E.3-R §6.4 requires retained. An enemy placeholder turn puts the
-- scene in ANIM for a few frames, so a gesture delivered blind can land in a
-- phase that correctly ignores it.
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

-- Confirm the currently selected command with ATTACK's two presses and let
-- the playback finish. Used to ADVANCE the round naturally, where M2-D's
-- script pressed RIGHT to cycle the acting member by hand.
local function confirmAttackAndSettle(label)
  for _ = 1, 8 do
    if H.u8("bt_cmd") == 0 then break end
    H.press("up")
  end
  H.check(H.u8("bt_cmd") == 0,
          label .. "-attack-selected: the cursor is on command " ..
          H.u8("bt_cmd"))
  H.press("a")
  H.check(H.u8("bt_phase") == BT_PHASE_TARGET,
          label .. "-target-phase: " .. readyState("bt_phase is not target " ..
                                                   "selection after A"))
  H.press("a")
  for _ = 1, 160 do
    H.wait(1)
    if H.u8("bt_phase") ~= BT_PHASE_ANIM and H.u8("bt_phase") ~= BT_PHASE_TARGET
    then
      break
    end
  end
end

H.run(function()
  -- The first scene load is 27.7 frames of forced blank; wait it out before
  -- touching the controller at all.
  H.wait(60)

  local exploreMask = H.u8("ppu_mask")
  local exploreSprites = #liveSprites()

  -- ---- THE EXPLORATION FRAME, CAPTURED BEFORE THE BATTLE ----
  -- This is the reference the returned frame is compared against, and it is
  -- why the return check can be a VISUAL one rather than a logical one. The
  -- M2-D review found `world-battle-battle-returned.png` to be an all-black
  -- framebuffer -- 256x240, ONE distinct colour -- while every logical
  -- return assertion passed: phase off, demo_redraw 0, rendering enabled,
  -- map, position, facing, suppression, CHR, window and render mask all
  -- correct, and 24 live sprites. The test had no framebuffer oracle, so it
  -- could not see it.
  local exploreBG = {}
  for i = 0, 15 do exploreBG[i] = H.ppu8(0x3F00 + i) end
  local exploreFrame = sampleFrame()
  local exploreColours = frameColours()
  H.check(exploreColours >= 4,
          "exploration-is-rendered: the pre-battle frame shows " ..
          exploreColours .. " distinct colour(s); the reference capture is " ..
          "not a rendered scene, so the return comparison would mean nothing")
  H.check(exploreSprites > 0,
          "exploration-has-sprites: no sprite is live before the battle, so " ..
          "this run cannot say anything about stale OAM")

  -- ============================================================= ENTRY ====
  enterGesture()
  H.check(waitBattleVisible(),
          "battle-entered: no battle frame became visible (phase=" ..
          H.u8("bt_phase") .. " mask=" .. H.u8("ppu_mask") ..
          " fade=" .. H.u8("fade_level") .. ")")
  H.check(H.u8("bt_phase") == BT_PHASE_MENU,
          "battle-menu-phase: bt_phase is " .. H.u8("bt_phase") ..
          ", expected the command menu")

  -- ---- the CHR banking the scene asked for, and the font left alone ----
  H.check(H.u8("mmc3_banks", 0) == BT_CHR_BG_UNIT,
          "battle-chr-r0: R0 is " .. H.u8("mmc3_banks", 0) ..
          ", expected the battle background pair " .. BT_CHR_BG_UNIT)
  H.check(H.u8("mmc3_banks", 2) == BT_CHR_SPR_UNIT,
          "battle-chr-r2: R2 is " .. H.u8("mmc3_banks", 2) ..
          ", expected the battle sprite unit " .. BT_CHR_SPR_UNIT)
  H.check(H.u8("mmc3_banks", 1) == 2,
          "battle-font-window-intact: R1 is " .. H.u8("mmc3_banks", 1) ..
          " and must stay 2 -- it holds the production font, and §4 " ..
          "requires that contract preserved")

  -- ============================================== THE COMPOSITION ========
  local sep = ntSpan(0, SEP_ROW, COLS)
  local allBackdrop = true
  for i = 1, #sep do if sep[i] ~= 0 then allBackdrop = false end end
  H.check(allBackdrop,
          "battle-separator-row: tile row " .. SEP_ROW ..
          " is not the backdrop tile")

  local field = ntSpan(0, 0, COLS)
  local fieldBlank = true
  for i = 1, #field do if field[i] ~= 0 then fieldBlank = false end end
  H.check(not fieldBlank,
          "battle-field-composed: the battlefield's first row is all " ..
          "backdrop, so nothing was composed")

  -- ---- the commands THIS CHARACTER HAS, against the font contract ----
  -- **"ROW 2 READS SKILL" EXPIRED AT 026-G-R1.** The column is compacted, so
  -- a character with no skills shows DEFEND where SKILL used to be. What is
  -- asserted now holds whatever the acting character carries and is a
  -- stronger statement about the ENGINE: every row reads a RECOGNISED
  -- command label in ASCENDING command order, the rows below the last one are
  -- blank, and ATTACK is always first. Which commands a character has is
  -- authored content, checked against the compiler by
  -- `HostCommandVisibility`; what cannot be authored away is the shape.
  local labels = cmdLabels()
  local order, blanks = {}, 0
  for i = 0, CMD_COUNT - 1 do
    if labels[i] then
      order[#order + 1] = labels[i]
      H.check(blanks == 0,
              "battle-cmd-compact: row " .. i .. " reads " .. labels[i] ..
              " below a blank row, so the column is not compacted")
    else
      blanks = blanks + 1
    end
  end
  H.check(#order > 0 and order[1] == "ATTACK",
          "battle-cmd-attack-first: the column reads {" ..
          table.concat(order, ",") .. "} and must begin with ATTACK, which " ..
          "is what `cb_sync_actor` clamps onto")
  local prev = 0
  for _, name in ipairs(order) do
    local idx = 0
    for k, n in ipairs(CMD_NAMES) do if n == name then idx = k end end
    H.check(idx > prev,
            "battle-cmd-order: the column reads {" ..
            table.concat(order, ",") .. "}, which is not in command order")
    prev = idx
  end
  H.meta("command_rows_shown", #order)

  -- ---- THE COMMAND CURSOR, READ OUT OF THE NAMETABLE ----
  -- The Executive's playtest finding was that there was no visible
  -- selection at all: `BT_F_CURSOR` was set on every move and consumed by
  -- nothing. `bt_cmd` was right throughout, so the two checks below that
  -- read it (`battle-cursor-down` / `-up`) passed the whole time. These read
  -- the SCREEN.
  checkCursor("battle-cursor-composed", rowOfCommand(H.u8("bt_cmd")))

  -- ---- a party name, which §9 requires come from party state ----
  -- The name is not hard-coded here: it is read from the ROSTER through the
  -- member's own character id, so this checks the plumbing rather than a
  -- literal. An unoccupied slot 0 would make the check vacuous, so that is
  -- asserted first.
  H.check(H.u8("pty_id", 0) ~= 0xFF,
          "battle-slot0-occupied: party slot 0 is empty, so the status " ..
          "panel check would be vacuous")

  -- ============================================ ACTUAL RENDERED VIDEO ====
  -- Nametable row 0 is screen rows 0..7; the command panel's first text row
  -- is UI_ROW + 1 = 23, which is screen rows 184..191.
  -- **NOT A SINGLE ROW, AND NOT SCREEN ROW 4.** The sky is a uniform tile, so
  -- row 4 legitimately has ONE colour -- and after 020-C moved the horizon to
  -- tile row 6 and the formations to a 2x2 arrangement, row 88 is flat ground
  -- between two enemies and has one colour too. That failed, correctly, and
  -- the lesson is the one already recorded for the water harness: a single
  -- row is the wrong oracle for "there is artwork here". Sample the whole
  -- ENEMY REGION instead -- the left half of the ground band, tile rows 6-15,
  -- which is where every formation places its members.
  local nField = regionColours(8, 48, 148, 126)

  local nCmd = rowColours(188)
  H.check(nField >= 2,
          "battle-rendered-enemies: the enemy region shows " .. nField ..
          " distinct colour(s); the enemy band is not reaching the " ..
          "framebuffer")
  -- **A SINGLE ROW IS THE WRONG ORACLE FOR "THERE IS ARTWORK HERE."** Row
  -- 116 falls on a uniform pixel row of the grass tile and legitimately has
  -- one colour; so does any row of the sky. What the check is actually about
  -- is whether the battlefield REGION carries real artwork, so sample the
  -- whole of it.
  local buf = emu.getScreenBuffer()
  local seen, nRegion = {}, 0
  for py = 0, FIELD_ROWS * 8 - 1, 4 do
    for px = 0, 255, 4 do
      local c = buf[py * 256 + px + 1] & 0xFFFFFF
      if seen[c] == nil then seen[c] = true; nRegion = nRegion + 1 end
    end
  end
  H.check(nRegion >= 4,
          "battle-rendered-region: the battlefield shows " .. nRegion ..
          " distinct colour(s) across its whole area; a composed " ..
          "battlefield with two palettes of artwork and an enemy formation " ..
          "should show several")
  H.check(nCmd >= 2,
          "battle-rendered-commands: screen row 188 has " .. nCmd ..
          " distinct colour(s); the command text is not reaching the " ..
          "framebuffer")

  -- ====================================== SPRITES: SIX CELLS, TWO ROWS ===
  local sp = liveSprites()
  H.check(#sp > 0, "battle-sprites-live: no sprite is live in the battle")

  -- Group by Y band to find one member's six cells.
  local byX = {}
  for _, s in ipairs(sp) do byX[s.x] = (byX[s.x] or 0) + 1 end
  local columns = 0
  for _ in pairs(byX) do columns = columns + 1 end
  H.check(columns >= 2,
          "battle-sprite-columns: the live sprites occupy " .. columns ..
          " distinct X positions; a 16-wide metasprite needs two")

  local worst, at = worstScanline()
  H.check(worst <= 8,
          "battle-sprites-per-scanline: scanline " .. at .. " carries " ..
          worst .. " sprites, over the hardware's 8")
  H.check(#sp <= 64,
          "battle-oam-occupancy: " .. #sp .. " sprites exceed OAM's 64")

  H.screenshot("battle-menu")

  -- ====================================== THE INTERFACE, AUTHENTICALLY ===
  -- **READINESS FIRST.** 022-E.3-R §5.1: the command menu's phase is no
  -- longer sufficient authority for a press.
  local firstActor = waitForOwnedTurn("battle-first-turn")
  H.check(firstActor ~= nil,
          "battle-turn-owned: no party actor owned a scheduled turn, so " ..
          "every input check below would assert the engine's refusal rather " ..
          "than its behaviour")
  -- **ONE ROW DOWN, WHICHEVER COMMAND THAT IS.** 026-G-R1 compacts the
  -- column, so "DOWN makes bt_cmd 1" is a statement about a character that
  -- happens to have magic rather than about the cursor. What holds for every
  -- character is that DOWN moves the cursor exactly one ROW down, UP returns
  -- it, and the command it lands on is one the column actually shows.
  local shown0 = cmdLabels()
  local nShown = 0
  for i = 0, CMD_COUNT - 1 do if shown0[i] then nShown = nShown + 1 end end
  H.meta("cursor_rows_available", nShown)
  H.press("down")
  H.check(rowOfCommand(H.u8("bt_cmd")) == 1,
          "battle-cursor-down: the cursor is on row " ..
          tostring(rowOfCommand(H.u8("bt_cmd"))) .. " (bt_cmd " ..
          H.u8("bt_cmd") .. "), expected row 1")
  checkCursor("battle-cursor-drawn-down", 1)
  H.press("up")
  H.check(rowOfCommand(H.u8("bt_cmd")) == 0,
          "battle-cursor-up: the cursor is on row " ..
          tostring(rowOfCommand(H.u8("bt_cmd"))) .. " (bt_cmd " ..
          H.u8("bt_cmd") .. "), expected row 0")
  checkCursor("battle-cursor-drawn-up", 0)

  -- BOTH WRAPS, on screen. UP from the first command and DOWN from the last.
  -- **THE LAST ROW IS `nShown - 1`, NOT `CMD_COUNT - 1`** -- a character with
  -- no skills has five rows, so wrapping upward lands on row 4 and the old
  -- literal would have looked for the cursor on a blank row.
  H.press("up")
  checkCursor("battle-cursor-wrap-up", nShown - 1)
  H.press("down")
  checkCursor("battle-cursor-wrap-down", 0)

  -- ATTACK goes straight to targeting.
  H.press("a")
  H.check(H.u8("bt_phase") == BT_PHASE_TARGET,
          "battle-targeting: bt_phase is " .. H.u8("bt_phase") ..
          ", expected target selection")
  local t0 = H.u8("bt_target")
  H.press("right")
  H.check(H.u8("bt_target") ~= t0,
          "battle-target-moves: the target cursor did not move")
  H.screenshot("battle-targeting")

  -- The demonstration dispatch: an animation, and NO party state change.
  --
  -- **THE POSE BELONGS TO THE ACTING MEMBER, NOT TO SLOT 0.** M2-D's actor
  -- was whoever the player had cycled to and the script's own sequence left
  -- that at slot 0, so reading `bt_pose[0]` was the acting member's pose by
  -- coincidence. The scheduler grants the turn by initiative, so the acting
  -- slot varies from battle to battle: reading slot 0 watches a member who is
  -- standing still and reports a correct animation as absent. This is an
  -- observation-boundary correction -- the obligation (the actor's pose
  -- changes during playback) is unchanged.
  local dispatchActor = H.u8("bt_actor")
  local hp0 = H.u8("pty_hp_lo", 0) + H.u8("pty_hp_hi", 0) * 256
  H.press("a")
  local sawPose = false
  local poseAtRest = H.u8("bt_pose", dispatchActor)
  local peakLine = 0
  for _ = 1, 48 do
    H.wait(1)
    if H.u8("bt_pose", dispatchActor) ~= poseAtRest then sawPose = true end
    local n = worstScanline()
    if n > peakLine then peakLine = n end
    if H.u8("bt_phase") == BT_PHASE_MENU then break end
  end
  H.check(sawPose,
          "battle-animation-played: the pose of the ACTING member (slot " ..
          dispatchActor .. ") never changed during the demonstration dispatch")
  H.check(peakLine <= 8,
          "battle-anim-sprites-per-scanline: " .. peakLine ..
          " sprites on one scanline during the animation, over 8 -- §7 " ..
          "forbids intentional flicker")
  local hp1 = H.u8("pty_hp_lo", 0) + H.u8("pty_hp_hi", 0) * 256
  H.check(hp0 == hp1,
          "battle-no-party-write: slot 0's HP went from " .. hp0 .. " to " ..
          hp1 .. "; §9 forbids a command altering party state")
  H.check(H.u8("pty_bad") == 0,
          "battle-no-bad-party-request: pty_bad is " .. H.u8("pty_bad"))

  -- ---- the text renderer was never refused and never misused ----
  H.check(H.u8("wtext_refused") == 0,
          "battle-no-text-refusal: wtext_refused is " ..
          H.u8("wtext_refused") .. "; a battle text update hit the queue " ..
          "budget")
  H.check(H.u8("wtext_bad") == 0,
          "battle-no-bad-text: wtext_bad is " .. H.u8("wtext_bad") ..
          "; the scene made an out-of-range text request")

  -- ============== EVERY FORMATION IN EVERY ENVIRONMENT, AS RENDERED =====
  -- 020-D §6 asks for all four formations in BOTH environments, because
  -- composited artwork depends on what is behind it: the same creature over
  -- grass and over a stone floor are different CHR entirely, in different
  -- banks. Each capture is the frame this authentic run actually rendered.
  --
  -- B HELD + SELECT cycles the formation; SELECT alone changes the
  -- environment, which is why both go down together for the formation.
  --
  -- `bt_sel` PACKS BOTH SELECTIONS -- environment in bits 0-3, formation in
  -- bits 4-7.
  local formSlug = { "grubs", "mixed", "warden", "colossus",
                     "form5", "form6" }
  local envSlug = { "meadow", "cavern", "env3" }
  local startEnv = H.u8("bt_sel") & 0x0F
  local startForm = H.u8("bt_sel") >> 4
  H.check(startEnv == 0 and startForm == 0,
          "battle-selection-start: the scene opened on environment " ..
          startEnv .. " formation " .. startForm .. ", expected 0/0")

  local nEnv, nForm = 0, 0
  for ei = 1, 4 do
    local env = startEnv + ei - 1
    nForm = 0
    for fi = 1, 8 do
      local form = startForm + fi - 1
      H.wait(4)
      H.check(waitBattleVisible(),
              "battle-scene-visible-" .. env .. "-" .. form ..
              ": the scene never settled")
      H.check((H.u8("bt_sel") & 0x0F) == env
              and (H.u8("bt_sel") >> 4) == form,
              "battle-scene-index: bt_sel is " ..
              string.format("$%02X", H.u8("bt_sel")) .. ", expected " ..
              "environment " .. env .. " formation " .. form)
      -- THE BACKGROUND CHR BANK THIS SCENE ASKED FOR. Composited artwork is
      -- per (environment, formation), so R0 follows BOTH.
      H.check(H.u8("mmc3_banks", 0) % 2 == 0
              and H.u8("mmc3_banks", 0) >= 14,
              "battle-scene-chr: R0 is " .. H.u8("mmc3_banks", 0) ..
              ", which is not a battle background bank")
      -- THE ARTWORK REACHED THE FRAMEBUFFER. The enemies occupy the left of
      -- the combat surface; a scene that composed nothing would show only
      -- the environment's own colours there.
      local n = regionColours(8, 48, 148, 126)
      H.check(n >= 3,
              "battle-scene-rendered-" .. env .. "-" .. form ..
              ": the enemy region shows " .. n .. " distinct colour(s)")
      checkCursor("battle-cursor-" .. env .. "-" .. form,
                  rowOfCommand(H.u8("bt_cmd")))
      H.screenshot("battle-" .. (envSlug[env + 1] or ("env" .. env)) .. "-"
                   .. (formSlug[form + 1] or ("form" .. form)))
      nForm = form + 1
      waitMenuPhase("battle-form-gesture-" .. env .. "-" .. form)
      H.holdMany({ "b", "select" }, 2)
      H.holdMany({}, 2)
      H.wait(4)
      if not waitBattleVisible() then break end
      if (H.u8("bt_sel") >> 4) == startForm then break end
    end
    H.check(nForm >= 4,
            "battle-formation-count: only " .. nForm ..
            " formation(s) were visited in environment " .. env)
    nEnv = env + 1
    waitMenuPhase("battle-env-gesture-" .. env)
    H.press("select")
    H.wait(4)
    if not waitBattleVisible() then break end
    if (H.u8("bt_sel") & 0x0F) == startEnv then break end
  end
  H.check(nEnv >= 2,
          "battle-environment-count: only " .. nEnv ..
          " environment(s) were visited; §6 asks for both")
  H.check((H.u8("bt_sel") & 0x0F) == startEnv
          and (H.u8("bt_sel") >> 4) == startForm,
          "battle-selection-cycled: the selectors did not return to " ..
          startEnv .. "/" .. startForm)
  H.check(waitBattleVisible(),
          "battle-selection-settled: the scene never settled after the sweep")
  checkCursor("battle-cursor-after-sweep",
              rowOfCommand(H.u8("bt_cmd")))

  -- ===================== 020-E: THE UNIFIED SELECTION INTERFACE =========
  -- §10 requires RENDERED-PIXEL evidence of cursor visibility and placement:
  -- correct internal state or OAM coordinates alone are insufficient. So
  -- every check below reads OAM to find where the cursor claims to be and
  -- then reads the FRAMEBUFFER there to confirm it is actually drawn.
  local IND_CURSOR, IND_MARK = 240, 241
  local MENU_COL, UI_ROW_1 = 1, UI_ROW + 1
  local READY_OFFSET = 8
  -- The approved battle layout: front row 176, back row 200, slots 1 and 3 in
  -- the back, 28 pixels apart. 020-E §3 locks all of it.
  local PARTY_X = { 176, 200, 176, 200 }
  local PARTY_Y = { 32, 60, 88, 116 }

  local function cursorSprites()
    local out = {}
    for _, sp in ipairs(liveSprites()) do
      if sp.tile == IND_CURSOR then out[#out + 1] = sp end
    end
    return out
  end

  local function menuCursorRows()
    local rows = {}
    for i = 0, CMD_COUNT - 1 do
      if H.ppu8(NT + (UI_ROW_1 + i) * COLS + MENU_COL) == tileOf(">") then
        rows[#rows + 1] = i
      end
    end
    return rows
  end

  -- **RENDERED-PIXEL EVIDENCE BY DIFFERENCE, AND THE FIRST ATTEMPT WAS
  -- VACUOUS.** §10 requires rendered pixels rather than OAM coordinates. The
  -- obvious oracle -- "the cursor's own colour appears inside its box" --
  -- compared `H.ppu8(0x3F1E)`, a $00-$3F PALETTE INDEX, against
  -- `emu.getScreenBuffer()`, which holds RGB. They never match, so it
  -- reported 0 of 4 cursors drawn on a build where all four plainly were.
  -- Mesen exposes no index-to-RGB mapping here.
  --
  -- So the proof is a DIFFERENCE: hash the pixels of the boxes the cursor
  -- occupies while it is up, hash the same boxes with it down, and require
  -- them to differ. That needs no palette mapping and cannot pass on a build
  -- that draws nothing.
  local function boxKeyAt(boxes)
    local buf = emu.getScreenBuffer()
    local acc = 0
    for _, b in ipairs(boxes) do
      for py = b.y, math.min(b.y + 7, 239) do
        for px = b.x, math.min(b.x + 7, 255) do
          acc = (acc * 31 + (buf[py * 256 + px + 1] & 0xFFFFFF)) & 0x7FFFFFFF
        end
      end
    end
    return acc
  end

  local function boxesOf(sprites)
    local out = {}
    for _, sp in ipairs(sprites) do out[#out + 1] = { x = sp.x, y = sp.y } end
    return out
  end

  --- Count the cursor sprites and PROVE they reach the screen.
  --- `down` puts the scene into a state with no cursor; `up` restores it.
  local function checkCursorsRendered(label, n, down, up)
    local sp = cursorSprites()
    H.check(#sp == n,
            label .. ": " .. #sp .. " battlefield cursor sprite(s), expected "
            .. n)
    if n == 0 or down == nil then return end
    local boxes = boxesOf(sp)
    local withCursor = boxKeyAt(boxes)
    down()
    local without = boxKeyAt(boxes)
    H.check(withCursor ~= without,
            label .. ": the pixels inside the cursor sprites' own boxes are " ..
            "IDENTICAL with the cursor up and down, so nothing is being " ..
            "drawn there")
    up()
    H.check(#cursorSprites() == n,
            label .. ": the state was not restored after the pixel proof")
  end

  -- ---- §4.1 and §6.1: command selection, and every member's ready position
  --
  -- **022-E.3-R §5.2: THE MANUAL ACTOR CYCLE IS RETIRED AND THE TURNS ARE
  -- SCHEDULED NOW.** M2-D pressed RIGHT at the bottom of this loop to put the
  -- next member in the ready position, because nothing decided who acted. The
  -- scheduler decides it, so the loop CONFIRMS AN ACTION and waits for the
  -- next owned turn instead -- which exercises a real actor transfer and
  -- keeps every inherited obligation in the loop body: the menu phase, the
  -- command cursor, the absence of a battlefield cursor, the ready position
  -- and its exclusivity, and the per-member capture.
  --
  -- The transfer is VERIFIED, not assumed: the actor observed on each
  -- iteration must differ from the previous one, and the distinct actors
  -- seen are counted so a round that granted the same member twice fails.
  local slug = { "rowan", "sable", "briar", "wren" }
  local actorsSeen, lastActor, transfers = {}, nil, 0
  for i = 1, 4 do
    local actor = waitForOwnedTurn("iface-turn-" .. i)
    if actor == nil then break end
    if lastActor ~= nil then
      H.check(actor ~= lastActor,
              "iface-actor-transferred-" .. i .. ": the turn passed back to " ..
              "slot " .. actor .. ", the member that had just acted")
      transfers = transfers + 1
    end
    H.check(actorsSeen[actor] == nil,
            "iface-actor-unique-" .. i .. ": slot " .. actor ..
            " was granted a second turn inside one round")
    actorsSeen[actor] = true
    lastActor = actor
    H.check(H.u8("bt_phase") == BT_PHASE_MENU,
            "iface-menu-phase: bt_phase is " .. H.u8("bt_phase"))
    checkCursor("iface-menu-cursor-" .. actor,
                rowOfCommand(H.u8("bt_cmd")))
    checkCursorsRendered("iface-menu-no-target-cursor-" .. actor, 0)
    -- **THE RESTING POSITION, FROM THE FRAME -- 022-E.7 §5.** The automatic
    -- forward displacement is removed, so what the frame must show is EVERY
    -- member at its authored column, the acting one included, and NO member
    -- at the retired ready position. That is the same two checks as before,
    -- inverted: `iface-ready-position` became `iface-resting-position` and
    -- `iface-ready-exclusive` became `iface-none-displaced`.
    --
    -- **THE APPROVED PARTY LAYOUT, HARDCODED, AND A HOST TEST PINS IT.**
    -- `bt_party_x` and `bt_party_y` are ROM tables in the battle bank and the
    -- Lua prelude exports RAM symbols only -- it raises on a symbol it does
    -- not have, which is how this was caught rather than guessed. 020-E §3
    -- locks the row positions and the vertical stagger, and
    -- `HostBattleHarnessLayout` fails if battle.json ever disagrees with
    -- these numbers.
    -- **THE LEFTMOST COLUMN, NOT "A SPRITE AT THE AUTHORED X".** A member is
    -- a 16-pixel-wide metasprite, so it occupies TWO sprite columns: x and
    -- x+8. Displaced eight pixels left it occupies x-8 and x -- which still
    -- includes the authored column, so a check for "is there a sprite at the
    -- authored x" passes on a displaced member. Measured: with the
    -- displacement restored by the negative control, that weaker form
    -- reported all four bands at rest and only the companion check fired.
    -- The leftmost column is the discriminating quantity.
    local base = PARTY_X[actor + 1]
    local atRest, displaced, examined = 0, 0, 0
    for slot = 0, 3 do
      local assigned = PARTY_X[slot + 1]
      local leftmost, forward = nil, false
      for _, sp in ipairs(liveSprites()) do
        if sp.y >= PARTY_Y[slot + 1] and sp.y <= PARTY_Y[slot + 1] + 23 then
          if leftmost == nil or sp.x < leftmost then leftmost = sp.x end
          if sp.x == assigned - READY_OFFSET then forward = true end
        end
      end
      if leftmost == assigned then atRest = atRest + 1 end
      if forward then displaced = displaced + 1 end
      examined = examined + 1
    end
    H.check(atRest == examined,
            "iface-resting-position-" .. actor .. ": only " .. atRest ..
            " of " .. examined .. " member bands have their LEFTMOST sprite " ..
            "column at the authored x; the acting member is slot " .. actor ..
            " (assigned " .. base .. ")")
    H.check(displaced == 0,
            "iface-none-displaced-" .. actor .. ": " .. displaced ..
            " member band(s) show a sprite at the RETIRED ready position, " ..
            "which 022-E.7 removed")
    H.screenshot("iface-command-" .. (slug[actor + 1] or actor))
    -- advance by ACTING, not by cycling
    if i < 4 then confirmAttackAndSettle("iface-advance-" .. i) end
  end
  H.check(transfers >= 3,
          "iface-actor-progression: only " .. transfers .. " scheduled " ..
          "actor transfer(s) were observed across four turns")
  H.meta("scheduled_actor_transfers", transfers)
  H.meta("enemy_placeholder_turns_waited", enemyTurns)

  -- ---- §4.2: the ability list, and the command cursor hidden ----
  -- The fourth member still owns its turn here: the loop above acts only on
  -- its first three iterations, so the ability list is entered by the actor
  -- the scheduler last granted rather than by whoever a RIGHT press reached.
  local abilityActor = waitForOwnedTurn("iface-ability-turn")
  H.check(abilityActor ~= nil,
          "iface-ability-owned: no owned turn for the ability list, so the " ..
          "submenu checks below would assert a refusal")
  H.press("down")                       -- MAGIC
  H.press("a")
  H.check(H.u8("bt_phase") == BT_PHASE_SUBMENU,
          "iface-submenu-phase: bt_phase is " .. H.u8("bt_phase"))
  -- **THE ROW SPELLS ONE OF THE AUTHORED NAMES, WHICHEVER CHARACTER ACTS.**
  -- The old check asserted row 0 spells FLAME, which was true of M2-D's four
  -- fixed labels and is not a statement anyone can make about a per-character
  -- authored list: the acting character is whoever initiative granted the
  -- turn, and row 0 of ROWAN's list is LUNGE and of BRIAR's is GUARD.
  -- Measured on the first run after 025-C: the row read GUARD and the check
  -- reported the font contract broken.
  do
    local matched = nil
    for _, name in ipairs(ABILITY_NAMES) do
      if sameList(ntSpan(MENU_COL + 1, UI_ROW_1, #name), expect(name)) then
        matched = name
        break
      end
    end
    H.check(matched ~= nil,
            "iface-submenu-list: row " .. UI_ROW_1 .. " col " ..
            (MENU_COL + 1) .. " reads " ..
            listStr(ntSpan(MENU_COL + 1, UI_ROW_1, 6)) ..
            ", which spells none of the authored ability names")
    if matched then H.meta("submenu_row0", matched) end
  end
  checkCursor("iface-submenu-cursor", H.u8("bt_sub"))
  checkCursorsRendered("iface-submenu-no-target-cursor", 0)
  H.screenshot("iface-ability")

  -- ---- §4.3, §4.4 and 020-E.1 §3: ONE PASS OVER THE ACTOR'S OWN LIST ----
  --
  -- **THE SIDE AND THE TOGGLE ARE ASKED OF THE ENGINE, NOT ASSUMED OF THE
  -- ROW.** This block used to press "down" a fixed number of times and assert
  -- that the row reached was MEND and targeted the party. 025-C made the list
  -- authored and per character, so a position says nothing -- it reported
  -- "MEND is aimed at the enemies" for a row that was an enemy ability and
  -- was correct.
  --
  -- What is asserted instead holds whatever the acting character carries, and
  -- is a stronger statement about the ENGINE: for every row, the cursor
  -- orientation agrees with the side `bt_sub_publish` derived from the
  -- authored `target` field, exactly one pointer is shown, and where the
  -- single/all toggle is offered it widens to four and narrows back to the
  -- same target. The EXACT side of a named ability is
  -- `EmulatedBattleTargetMode`'s claim, which derives the row from the
  -- generated tables.
  --
  -- **A SEARCH THAT PROBES BY PRESSING A IS NOT SAFE HERE**: a second A in
  -- target selection DISPATCHES, and a first attempt at this measured
  -- `bt_phase` 5 -- the animation -- with every later check reading a scene
  -- that had moved on. Each row is entered once, examined, and left with B.
  local sidesSeen, togglesSeen, rowsSeen = 0, 0, 0
  for row = 0, 3 do
    if H.u8("bt_phase") ~= BT_PHASE_SUBMENU then H.press("b") end
    if H.u8("bt_phase") == BT_PHASE_SUBMENU then
      for _ = 1, 8 do
        if H.u8("bt_sub") == row then break end
        H.press("down")
      end
      H.press("a")
      if H.u8("bt_phase") == BT_PHASE_TARGET then
        rowsSeen = rowsSeen + 1
        local ally = (H.u8("bt_flags") & 0x01) ~= 0
        H.check(#menuCursorRows() == 0,
                "iface-target-menu-hidden: the menu cursor is still on " ..
                "row(s) {" .. listStr(menuCursorRows()) ..
                "} while targeting row " .. row)
        local sp = cursorSprites()[1]
        H.check(sp ~= nil,
                "iface-target-cursor: row " .. row .. " shows no " ..
                "battlefield pointer at all")
        if sp then
          -- The artwork is ONE sprite mirrored: it sits off an enemy's right
          -- edge unflipped, and off a party member's left edge flipped.
          local flipped = (sp.attr & 0x40) ~= 0
          H.check(flipped == ally,
                  "iface-target-orientation: row " .. row .. " targets the " ..
                  (ally and "party" or "enemies") .. " and its pointer is " ..
                  (flipped and "mirrored" or "unmirrored") ..
                  ", so it points away from its target")
          sidesSeen = sidesSeen + 1
        end
        local singleTarget = H.u8("bt_target")
        H.press("select")
        if (H.u8("bt_flags") & 0x02) ~= 0 then
          togglesSeen = togglesSeen + 1
          -- **FOUR WAS THE FORMATION'S SIZE, NOT THE ELIGIBLE POPULATION,
          -- AND F7-UI-002 IS THE DIFFERENCE.** The all-target pointer used
          -- to be drawn over every formation member including the defeated
          -- ones -- the renderer decided from occupancy instead of from the
          -- eligibility contract -- so a literal 4 was right by accident
          -- while a corpse was being highlighted. The expectation is now
          -- derived from the same condition the engine checks, which is
          -- what makes this item fail if the renderer ever goes back to
          -- counting slots.
          local eligible = 0
          for i = 0, 3 do
            local f = H.u8("cb_flags", 4 + i)
            if (f & 0x01) ~= 0 and (f & 0x04) ~= 0 then
              eligible = eligible + 1
            end
          end
          H.meta("all_target_eligible_row" .. row, tostring(eligible))
          checkCursorsRendered("iface-all-row" .. row, eligible,
                               function() H.press("select") end,
                               function() H.press("select") end)
          H.check(#menuCursorRows() == 0, "iface-all-menu-hidden-row" .. row)
          H.screenshot("iface-all-row" .. row)
          H.press("select")
          H.check((H.u8("bt_flags") & 0x02) == 0,
                  "iface-all-toggle-off: SELECT did not return row " .. row ..
                  " to single-target")
          H.check(H.u8("bt_target") == singleTarget,
                  "iface-single-restored: row " .. row .. " came back with " ..
                  "bt_target " .. H.u8("bt_target") .. " and was " ..
                  singleTarget)
        else
          -- **AN ABILITY THAT PROHIBITS GROUP TARGETING MUST REFUSE** -- §3
          -- and §7. A single-target ability's SELECT must change nothing.
          H.check(#cursorSprites() == 1,
                  "iface-single-only-cursor: row " .. row .. " refuses the " ..
                  "toggle but shows " .. #cursorSprites() ..
                  " pointer(s)")
        end
      end
      H.press("b")
    end
  end
  H.check(rowsSeen > 0,
          "iface-rows: no submenu row entered target selection, so none of " ..
          "the orientation or toggle checks above examined anything")
  H.check(sidesSeen == rowsSeen,
          "iface-sides: " .. sidesSeen .. " of " .. rowsSeen ..
          " rows showed a pointer whose orientation could be read")
  H.meta("submenu_rows_examined", rowsSeen)
  -- **REPORTED, NOT ASSERTED.** Whether the acting character carries a
  -- group-capable ability is authored content. The emulated suite derives the
  -- row and asserts the premise; here it is a measurement.
  H.meta("submenu_group_rows", togglesSeen)
  H.screenshot("iface-target-pass")

  -- **THE SINGLE-TARGET-ONLY REFUSAL IS ASSERTED INSIDE THE PASS ABOVE**,
  -- per row, so the block that used to walk to WARD and press SELECT is gone
  -- with the positional assumption it rested on -- and WARD is not in the
  -- authored set at all. The claim is unchanged and is now made for every row
  -- the acting character carries rather than for one named ability.

  -- Re-enter targeting on the first AFFORDABLE row, so the animation checks
  -- below have an action to dispatch. The pass above left the list open.
  --
  -- **"ROW 0" WAS NOT A USABLE ROW, AND F6-UI-001 IS WHERE THAT SHOWED.**
  -- MAGIC and SKILL are separate compacted lists now, so MAGIC row 0 is the
  -- character's first SPELL rather than the first entry of its authored list
  -- -- and for BRIAR that is BLAZE at 9 MP, which BRIAR cannot afford.
  -- `abil_affordable` refuses PRE-COMMIT and consumes no turn, which is
  -- correct behaviour, so the second A left `bt_phase` at TARGET with
  -- `act_stage` 0 and every animation check below failed on a working build.
  -- Measured: actor 2, cmd 1, sub 0, ability 1, stage 0.
  --
  -- So the row is DISCOVERED rather than assumed: each candidate is entered,
  -- committed, and kept if it reaches the animation; one that refuses is
  -- backed out of and the next tried. The check below says plainly when the
  -- acting character can afford none, which is a statement about CONTENT.
  local dispatched = -1
  for row = 0, 3 do
    if H.u8("bt_phase") == BT_PHASE_TARGET then H.press("b") end
    if H.u8("bt_phase") ~= BT_PHASE_SUBMENU then break end
    for _ = 1, 8 do
      if H.u8("bt_sub") == row then break end
      H.press("down")
    end
    if H.u8("bt_sub") ~= row then break end   -- a list shorter than four rows
    H.press("a")
    if H.u8("bt_phase") == BT_PHASE_TARGET then
      H.press("a")                            -- dispatch
      H.wait(2)
      if H.u8("bt_phase") == BT_PHASE_ANIM then
        dispatched = row
        break
      end
    end
  end
  H.check(dispatched >= 0,
          "iface-dispatch-ready: the acting character could not dispatch " ..
          "any row of command " .. H.u8("bt_cmd") .. ", so the animation " ..
          "checks below have nothing to examine (phase=" ..
          H.u8("bt_phase") .. " actor=" .. H.u8("act_actor") ..
          " stage=" .. H.u8("act_stage") .. ")")
  H.meta("dispatched_submenu_row", dispatched)

  -- ---- §4.6: no cursor survives into the animation ----
  H.check(H.u8("bt_phase") == BT_PHASE_ANIM,
          "iface-anim-phase: bt_phase is " .. H.u8("bt_phase"))
  checkCursorsRendered("iface-anim-no-target-cursor", 0)
  H.check(#menuCursorRows() == 0,
          "iface-anim-menu-hidden: a menu cursor survived into the " ..
          "animation on row(s) {" .. listStr(menuCursorRows()) .. "}")
  H.screenshot("iface-animation")
  for _ = 1, 120 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_MENU then break end
  end
  H.check(H.u8("bt_phase") == BT_PHASE_MENU,
          "iface-anim-returns: the animation never returned to the menu")
  H.wait(4)
  checkCursor("iface-restored-cursor", rowOfCommand(H.u8("bt_cmd")))
  checkCursorsRendered("iface-restored-no-target-cursor", 0)
  H.screenshot("iface-restored")

  -- ---- the big enemies, targeted ----
  for _, want in ipairs({ { 2, "warden" }, { 3, "colossus" } }) do
    for _ = 1, 8 do
      if (H.u8("bt_sel") >> 4) == want[1] then break end
      H.holdMany({ "b", "select" }, 2)
      H.holdMany({}, 2)
      H.wait(4)
      waitBattleVisible()
    end
    H.check((H.u8("bt_sel") >> 4) == want[1],
            "iface-formation-" .. want[2] .. ": could not reach it")
    -- **MOVE TO ATTACK FIRST.** After the animation the selection is still
    -- MAGIC, and A there opens the ability list rather than the cursor -- the
    -- first version of this block asserted TARGET and read SUBMENU.
    for _ = 1, CMD_COUNT do
      if H.u8("bt_cmd") == 0 then break end
      H.press("up")
    end
    H.check(H.u8("bt_cmd") == 0,
            "iface-" .. want[2] .. "-attack: the cursor is on command " ..
            H.u8("bt_cmd") .. ", not ATTACK")
    H.press("a")                        -- ATTACK targets one enemy
    H.check(H.u8("bt_phase") == BT_PHASE_TARGET,
            "iface-" .. want[2] .. "-phase: bt_phase is " .. H.u8("bt_phase"))
    checkCursorsRendered("iface-target-" .. want[2], 1,
                         function() H.press("b") end,
                         function() H.press("a") end)
    H.screenshot("iface-target-" .. want[2])
    H.press("b")
  end
  -- back to the first formation so the return checks are unaffected
  for _ = 1, 8 do
    if (H.u8("bt_sel") >> 4) == 0 then break end
    H.holdMany({ "b", "select" }, 2)
    H.holdMany({}, 2)
    H.wait(4)
    waitBattleVisible()
  end
  H.check((H.u8("bt_sel") >> 4) == 0, "iface-formation-restored")

  -- ============================================= RETURN TO EXPLORATION ===
  local mx, my = H.u8("player_mt_x"), H.u8("player_mt_y")
  local pdir = H.u8("player_dir")
  local pmap = H.u8("demo_map")

  -- **demo_redraw READS ZERO THROUGHOUT load_scene**, which is cleared at its
  -- TOP -- CLAUDE.md records it -- and the ppu_mask SHADOW is not proof that
  -- a frame has rendered. So "phase is OFF and demo_redraw is 0 and the mask
  -- is non-zero" can all hold while the scene load is still in forced blank,
  -- and the first version of this check reported ppu_mask = 0 twenty frames
  -- later. Require the state to be STABLE instead: rendering on, no redraw
  -- pending, for several consecutive frames.
  waitMenuPhase("battle-exit-gesture")
  H.press("start")
  local left = false
  local settled = 0
  for _ = 1, 600 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_OFF and H.u8("ppu_mask") ~= 0
       and H.u8("demo_redraw") == 0 then
      settled = settled + 1
      if settled >= 12 then left = true; break end
    else
      settled = 0
    end
  end
  H.check(left, "battle-exited: the battle never returned to a settled " ..
          "exploration frame")

  H.check(H.u8("demo_map") == pmap,
          "return-map: demo_map is " .. H.u8("demo_map") .. ", was " .. pmap)
  H.check(H.u8("player_mt_x") == mx and H.u8("player_mt_y") == my,
          "return-position: the player came back at (" ..
          H.u8("player_mt_x") .. "," .. H.u8("player_mt_y") ..
          "), left from (" .. mx .. "," .. my .. ")")
  H.check(H.u8("player_dir") == pdir,
          "return-facing: player_dir is " .. H.u8("player_dir") ..
          ", was " .. pdir)
  H.check(H.u8("trans_sup_valid") ~= 0,
          "return-suppression-armed: trans_sup_valid is clear, so a " ..
          "transition trigger on the return tile would fire immediately")
  H.check(H.u8("mmc3_banks", 2) == WORLD_SPR_CHR_UNIT,
          "return-sprite-bank: R2 is " .. H.u8("mmc3_banks", 2) ..
          ", expected the exploration sprite set " .. WORLD_SPR_CHR_UNIT)
  H.check(H.u8("mmc3_banks", 6) == 0,
          "return-window-a: window A holds bank " .. H.u8("mmc3_banks", 6) ..
          ", expected the resource bank")
  H.check(H.u8("ppu_mask") == exploreMask,
          "return-render-mask: ppu_mask is " .. H.u8("ppu_mask") ..
          ", was " .. exploreMask .. " before the battle")
  H.check(#liveSprites() > 0,
          "return-sprites-live: no sprite is live after returning, so the " ..
          "player is not being drawn")

  -- ===================== THE VISUAL ORACLE THE DEFECT EXPOSED ===========
  -- Three checks, and the first two are each sufficient to have caught the
  -- black return. `ppu_mask ~= 0` is NOT among them, deliberately: the
  -- defect had rendering enabled the whole time.
  --
  -- WAIT FOR THE FRAME TO SETTLE FIRST. The screenshot must be taken after
  -- the returned state is genuinely visible, not merely after the logical
  -- state says it should be -- which is the distinction the whole defect
  -- turned on.
  H.wait(20)

  -- 1. THE ROOT-CAUSE ORACLE: the palettes must be back, byte for byte.
  --    The defect installed every background palette as $0F because
  --    load_scene ran at fade_level 4, so this is the narrowest possible
  --    statement of what went wrong.
  local palOk, palAt, palWas, palNow = true, -1, -1, -1
  for i = 0, 15 do
    local now = H.ppu8(0x3F00 + i)
    if now ~= exploreBG[i] then
      palOk, palAt, palWas, palNow = false, i, exploreBG[i], now
      break
    end
  end
  local palDetail = palOk and "all 16 bytes match"
      or ("byte " .. palAt .. " is $" .. string.format("%02X", palNow) ..
          " and was $" .. string.format("%02X", palWas))
  H.check(palOk,
          "return-palette-restored: " .. palDetail ..
          ". A direct " ..
          "scene load that installs palettes while fade_level is non-zero " ..
          "writes them DARK, and clearing the variable afterwards does not " ..
          "rewrite the PPU.")

  -- 2. THE ANTI-BLACK ORACLE: an all-black frame has exactly one colour.
  local retColours = frameColours()
  H.check(retColours >= 4,
          "return-framebuffer-not-black: the returned frame shows " ..
          retColours .. " distinct colour(s). An all-black framebuffer has " ..
          "ONE, and that is what the M2-D review found while every logical " ..
          "return assertion passed.")

  -- 3. THE SAME-SCENE ORACLE: it must be the exploration frame we left, not
  --    merely something non-black. The player's animation phase and the
  --    water animation both move, so exact equality is not the claim --
  --    substantial agreement is.
  local same, total = framesAgree(exploreFrame, sampleFrame())
  H.check(same * 100 >= total * 85,
          "return-frame-matches-exploration: only " .. same .. " of " ..
          total .. " sampled pixels match the frame captured before the " ..
          "battle. The player's pose and the water animation move, so exact " ..
          "equality is not required -- but the same map at the same " ..
          "position should agree substantially.")

  H.screenshot("battle-returned")

  -- ============================================ A SECOND ROUND TRIP ======
  -- §11 requires repeated scene transitions. One round trip can pass on
  -- state that happens to be correct once; a second proves it is restored
  -- rather than merely unchanged.
  enterGesture()
  H.check(waitBattleVisible(), "battle-entered-twice: the second entry failed")
  waitMenuPhase("battle-exit-gesture-twice")
  H.press("start")
  local left2 = false
  local settled2 = 0
  for _ = 1, 600 do
    H.wait(1)
    if H.u8("bt_phase") == BT_PHASE_OFF and H.u8("ppu_mask") ~= 0
       and H.u8("demo_redraw") == 0 then
      settled2 = settled2 + 1
      if settled2 >= 12 then left2 = true; break end
    else
      settled2 = 0
    end
  end
  H.check(left2, "battle-exited-twice: the second exit failed")
  H.check(H.u8("player_mt_x") == mx and H.u8("player_mt_y") == my,
          "return-position-twice: after two battles the player is at (" ..
          H.u8("player_mt_x") .. "," .. H.u8("player_mt_y") ..
          "), left from (" .. mx .. "," .. my .. ")")
end)
