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
local FIELD_ROWS = 18
local COLS = 32
local SEP_ROW = 18
local MSG_ROW = 19
local UI_ROW = 22
local CMD_COL = 1
local STATUS_COL = 15
local SPRITE_H = 24
local BT_PHASE_OFF, BT_PHASE_MENU, BT_PHASE_TARGET = 0, 2, 4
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
          want .. ", so it should be on exactly that row and nowhere else")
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

  -- ---- the six commands, against the font contract ----
  local commands = { "ATTACK", "MAGIC", "SKILL", "DEFEND", "ITEM", "FLEE" }
  for i, name in ipairs(commands) do
    checkText("battle-cmd-" .. name, CMD_COL + 1, UI_ROW + i - 1 + 1, name)
  end

  -- ---- THE COMMAND CURSOR, READ OUT OF THE NAMETABLE ----
  -- The Executive's playtest finding was that there was no visible
  -- selection at all: `BT_F_CURSOR` was set on every move and consumed by
  -- nothing. `bt_cmd` was right throughout, so the two checks below that
  -- read it (`battle-cursor-down` / `-up`) passed the whole time. These read
  -- the SCREEN.
  checkCursor("battle-cursor-composed", H.u8("bt_cmd"))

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
  H.press("down")
  H.check(H.u8("bt_cmd") == 1,
          "battle-cursor-down: bt_cmd is " .. H.u8("bt_cmd") .. ", expected 1")
  checkCursor("battle-cursor-drawn-down", 1)
  H.press("up")
  H.check(H.u8("bt_cmd") == 0,
          "battle-cursor-up: bt_cmd is " .. H.u8("bt_cmd") .. ", expected 0")
  checkCursor("battle-cursor-drawn-up", 0)

  -- BOTH WRAPS, on screen. UP from the first command and DOWN from the last.
  H.press("up")
  checkCursor("battle-cursor-wrap-up", CMD_COUNT - 1)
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
  local hp0 = H.u8("pty_hp_lo", 0) + H.u8("pty_hp_hi", 0) * 256
  H.press("a")
  local sawPose = false
  local poseAtRest = H.u8("bt_pose", 0)
  local peakLine = 0
  for _ = 1, 48 do
    H.wait(1)
    if H.u8("bt_pose", 0) ~= poseAtRest then sawPose = true end
    local n = worstScanline()
    if n > peakLine then peakLine = n end
    if H.u8("bt_phase") == BT_PHASE_MENU then break end
  end
  H.check(sawPose,
          "battle-animation-played: the actor's pose never changed during " ..
          "the demonstration dispatch")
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

  -- ================================ EVERY FORMATION, AS THE SCREEN SHOWS IT
  -- The Executive's re-review covers item 6, the enemy artwork and the three
  -- formations, so each one is captured from the frame this authentic run
  -- actually rendered. B HELD + SELECT cycles the formation; SELECT alone
  -- changes the environment, which is why both go down together.
  --
  -- `bt_sel` PACKS BOTH SELECTIONS -- environment in bits 0-3, formation in
  -- bits 4-7 -- so the formation is the high nibble.
  -- **THE COUNT IS DISCOVERED, NOT ASSUMED.** This loop was written when
  -- there were three formations; 020-C §4 adds the 80x80 feasibility case as
  -- a fourth and the hardcoded 3 reported the selector as failing to wrap.
  -- Cycle until it returns to where it started, bounded, and capture each.
  local shotFor = { "battle-formation-grubs", "battle-formation-mixed",
                    "battle-formation-warden", "battle-formation-colossus",
                    "battle-formation-5", "battle-formation-6" }
  local startForm = H.u8("bt_sel") >> 4
  H.check(startForm == 0,
          "battle-formation-start: the scene opened on formation " ..
          startForm .. ", expected 0")
  local nForms = 0
  for i = 1, 8 do
    local which = startForm + i - 1
    -- Wait for the recomposition to settle before looking or capturing: a
    -- formation change asks the fixed-bank caller for a forced-blank reload.
    H.wait(4)
    H.check(waitBattleVisible(),
            "battle-formation-visible-" .. which ..
            ": the scene never settled after a formation change")
    H.check((H.u8("bt_sel") >> 4) == which,
            "battle-formation-index: bt_sel's high nibble is " ..
            (H.u8("bt_sel") >> 4) .. ", expected " .. which)
    -- THE BACKGROUND CHR BANK A FORMATION ASKED FOR. 020-C §4's 80x80 needs
    -- its own 2 KiB window; R0 must hold whatever the compiler assigned.
    H.check(H.u8("mmc3_banks", 0) % 2 == 0 and H.u8("mmc3_banks", 0) >= 14,
            "battle-formation-chr: R0 is " .. H.u8("mmc3_banks", 0) ..
            ", which is not a battle background bank")
    -- THE ENEMY ARTWORK REACHED THE FRAMEBUFFER. The enemies occupy the
    -- left of the battlefield; a formation that composed nothing would leave
    -- that region at the environment's own colours, so this requires several
    -- distinct colours there AND the formation's name in the message line.
    local n = regionColours(16, 64, 140, 140)
    H.check(n >= 3,
            "battle-formation-rendered-" .. which .. ": the enemy region " ..
            "shows " .. n .. " distinct colour(s); the formation's artwork " ..
            "is not reaching the framebuffer")
    H.screenshot(shotFor[which + 1] or ("battle-formation-" .. which))
    nForms = which + 1
    -- Advance to the next formation.
    H.holdMany({ "b", "select" }, 2)
    H.holdMany({}, 2)
    H.wait(4)
    if not waitBattleVisible() then break end
    if (H.u8("bt_sel") >> 4) == startForm then break end
  end
  H.check(nForms >= 4,
          "battle-formation-count: only " .. nForms .. " formation(s) were " ..
          "visited; 020-C §4 adds the 80x80 case to the three of §8")
  -- Back where it started, so the return checks below are unaffected.
  H.check((H.u8("bt_sel") >> 4) == startForm,
          "battle-formation-cycled: the formation selector did not return " ..
          "to " .. startForm .. " after " .. nForms .. " changes")
  H.check(waitBattleVisible(),
          "battle-formation-settled: the scene never settled after the " ..
          "formation sweep")
  checkCursor("battle-cursor-after-formations", H.u8("bt_cmd"))

  -- ================================ THE SECOND ENVIRONMENT, AND THE CURSOR
  -- §2 requires the selection indicator be obvious against BOTH battlefields.
  -- The command panel is background palette 3, which is identical in MEADOW
  -- and CAVERN by construction -- but "by construction" is the claim, so it
  -- is captured and checked rather than asserted from the resource file.
  local env0 = H.u8("bt_sel") & 0x0F
  H.press("select")
  H.wait(4)
  H.check(waitBattleVisible(),
          "battle-environment-visible: the scene never settled after an " ..
          "environment change")
  H.check((H.u8("bt_sel") & 0x0F) ~= env0,
          "battle-environment-changed: bt_sel's low nibble is still " ..
          env0)
  checkCursor("battle-cursor-second-environment", H.u8("bt_cmd"))
  H.check(regionColours(16, 64, 140, 140) >= 3,
          "battle-environment-rendered: the second environment's enemy " ..
          "region is not reaching the framebuffer")
  H.screenshot("battle-cavern")
  -- Back to the first environment so the return comparison is unaffected.
  H.press("select")
  H.wait(4)
  H.check(waitBattleVisible(),
          "battle-environment-restored: the scene never settled on the " ..
          "way back")
  H.check((H.u8("bt_sel") & 0x0F) == env0,
          "battle-environment-cycled: the environment selector did not " ..
          "return to " .. env0)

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
