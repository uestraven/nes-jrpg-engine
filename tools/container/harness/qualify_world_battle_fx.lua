-- BPI-002 THE ACTION EFFECT, ON THE SCREEN. AUTHENTIC.
--
-- EXECUTION MODE: AUTHENTIC, declared below before `H.run`. Every action is a
-- controller press and nothing writes emulated memory, injects state, adds a
-- cheat or loads a save state; the mode guard REPLACES those entry points, so
-- an attempt would fail the run rather than quietly produce instrumented
-- evidence in the authentic directory.
--
-- WHAT THIS ADDS OVER THE EMULATED ORACLE, AND WHAT IT DELIBERATELY DOES NOT
--
-- `EmulatedActionEffects` owns the table-level exactness: which family an
-- ability resolves to, that the frames are shown in order, that a four-cell
-- family uses all four flips, that the cells sit at their authored offsets and
-- that no effect outlives its action. All of that is OAM arithmetic and a
-- second copy here would be a second definition of the same oracle -- which
-- this project has paid for six times.
--
-- What only an unrelated emulator can establish is that the effect REACHES
-- THE FRAMEBUFFER. An OAM entry is not a pixel: M2-D's command cursor was set
-- in a variable and drawn nowhere, 020-D's enemies had every tile index right
-- and were invisible, and BPI-002's own first build drew fire magic's bloom
-- for every sword swing with every table correct. So the claim here is a
-- PIXEL claim made by DIFFERENCE -- the effect's own OAM box must differ
-- between a frame on which it is drawn and one on which it is not.
--
-- **A $00-$3F PALETTE INDEX IS NOT AN RGB VALUE**, which is why nothing here
-- compares a PPU palette entry against a screen pixel -- the vacuous shape
-- 020-E.1 recorded, where `H.ppu8(0x3F1E)` against the screen buffer reported
-- 0 of 4 cursors drawn on a build where all four plainly were. The difference
-- method needs no mapping and cannot pass on a build that draws nothing.
--
-- SEQUENTIAL CAPTURES. One frame per effect step across an ordinary attack,
-- so the rendered demonstration is the frames this authentic run produced.

local CB_EMPTY, CB_ENEMY_BASE = 0xFF, 4
local PTY_MAX = 4
local BT_PHASE_MENU, BT_PHASE_TARGET, BT_PHASE_ANIM = 2, 4, 5
-- Mirrored from world.inc and pinned by
-- `HostBattleTimingMirror.test_every_harness_timing_literal_matches_world_inc`.
local BT_ANIM_FRAMES = 48

-- The nine effect frames occupy the tile indices AFTER the two indicators and
-- BEFORE the three Resonance sigils.
--
-- **MIRRORED FROM THE GENERATED CONSTANTS, NOT READ FROM THEM.** `BT_TILE_*`
-- are assembler constants rather than addresses, so they are not in the
-- symbol prelude and `H.addr` cannot reach them -- the same reason
-- `BT_ANIM_FRAMES` is a literal in `qualify_world_battle_anim.lua`. They are
-- pinned against `world_battle.inc` by
-- `HostBattleEffects.test_the_harness_tile_bounds_mirror_the_generated_sheet`,
-- so a new indicator that shifts all nine fails the GATE rather than making
-- this item watch the wrong tiles.
local FX_FIRST, FX_LAST = 242, 250
local FX_SHEET_TILES = 9

-- ------------------------------------------------------------------ helpers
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

local function waitBattleVisible(limit)
  for _ = 1, (limit or 600) do
    if H.u8("bt_phase") ~= 0 then return true end
    H.wait(1)
  end
  return false
end

--- Every LIVE OAM entry whose tile is an effect frame.
local function effectSprites()
  local out = {}
  for slot = 0, 63 do
    local at = slot * 4
    local y = H.oam8(at)
    local tile = H.oam8(at + 1)
    if y < 0xEF and tile >= FX_FIRST and tile <= FX_LAST then
      out[#out + 1] = { y = y + 1, tile = tile,
                        attr = H.oam8(at + 2), x = H.oam8(at + 3) }
    end
  end
  return out
end

--- The pixel bounding box of a set of 8x8 sprites, clipped to the screen.
local function boxOf(sprites)
  if #sprites == 0 then return nil end
  local x0, y0, x1, y1 = 255, 239, 0, 0
  for _, s in ipairs(sprites) do
    if s.x < x0 then x0 = s.x end
    if s.y < y0 then y0 = s.y end
    if s.x + 7 > x1 then x1 = s.x + 7 end
    if s.y + 7 > y1 then y1 = s.y + 7 end
  end
  if x1 > 255 then x1 = 255 end
  if y1 > 239 then y1 = 239 end
  return { x0 = x0, y0 = y0, x1 = x1, y1 = y1 }
end

--- A CRC of the pixels inside a pixel rectangle, from the real framebuffer.
local function regionCrc(box)
  local buf = emu.getScreenBuffer()
  local parts = {}
  for y = box.y0, box.y1 do
    local row = {}
    for x = box.x0, box.x1 do
      row[#row + 1] = string.format("%06X", buf[y * 256 + x + 1] & 0xFFFFFF)
    end
    parts[#parts + 1] = table.concat(row)
  end
  return H.crc32(table.concat(parts, "\n"))
end

--- Press a party turn, walking the command cursor HOME first.
---
--- **`bt_cmd` IS NOT RESET BETWEEN ACTORS AND THE COLUMN IS COMPACTED.**
--- 026-F-R2 paid for assuming the cursor starts on ATTACK -- a second cast
--- navigated the command column and resolved as DEFEND -- and 026-G-R1 made
--- the row count per-character, so "press UP n times" is not a count either.
--- The cursor is walked until `bt_cmd` IS ATTACK, which is what the Python
--- helper `battle_move_to_command` does.
local function pressPartyTurn()
  for _ = 1, 8 do
    if H.u8("bt_cmd") == 0 then break end
    H.press("up")
  end
  H.press("a")
  H.press("a")
end

-- =========================================================================
H.mode("authentic")

H.run(function()
  enterGesture()
  H.check(waitBattleVisible(), "fx-entered: the battle never became visible")
  H.checkEq(FX_LAST - FX_FIRST + 1, FX_SHEET_TILES,
            "fx-sheet-bounds: the mirrored tile range is not the sheet size")

  -- ---- ORDINARY ATTACKS, DRIVEN IN A LOOP ------------------------------
  -- **A SINGLE PRESS AND A FIXED WINDOW DID NOT REACH PLAYBACK, AND THE
  -- TRACE IS WHY THIS IS A LOOP.** Measured on the shipped build: the turn
  -- was consumed (`act_actor` 0 -> 255 across one A press) and `bt_phase`
  -- stayed at MENU for the whole 600-frame window, after which the NEXT
  -- actor owned an interactive turn and nothing pressed anything. A harness
  -- that waits on one action is waiting on a scheduler it is not driving --
  -- the same shape as 026-F-R2's "a refused cast consumes no turn".
  --
  -- So this drives every party turn it is offered and samples the effect on
  -- EVERY frame, which is what `world-battle-anim`'s own loop does.
  local steps, tiles, palettes, flips = 0, {}, {}, {}
  local maxCells, presentCrc, presentBox, absentCrc = 0, nil, nil, nil
  local lastTile, outsidePlayback, animFrames = nil, 0, 0
  local drove = 0
  for _ = 1, 2400 do
    local a = H.u8("act_actor")
    if a ~= CB_EMPTY and a < PTY_MAX
       and (H.u8("bt_phase") == BT_PHASE_MENU
            or H.u8("bt_phase") == BT_PHASE_TARGET)
       and H.u8("bt_timer") == 0 and H.u8("act_stage") == 0 then
      pressPartyTurn()
      drove = drove + 1
    else
      H.wait(1)
    end

    if H.u8("bt_phase") == BT_PHASE_ANIM then animFrames = animFrames + 1 end
    local live = effectSprites()
    if #live > 0 then
      if #live > maxCells then maxCells = #live end
      if H.u8("bt_phase") ~= BT_PHASE_ANIM then
        outsidePlayback = outsidePlayback + 1
      end
      for _, sp in ipairs(live) do
        tiles[sp.tile] = true
        palettes[sp.attr & 3] = true
        flips[sp.attr & 0xC0] = true
      end
      if live[1].tile ~= lastTile then
        lastTile = live[1].tile
        steps = steps + 1
        if steps <= 6 then
          H.screenshot(string.format("fx-attack-step-%02d", steps))
        end
        -- THE REFERENCE FRAME for the pixel claim: the effect's own box,
        -- captured while it is up.
        if presentCrc == nil then
          presentBox = boxOf(live)
          presentCrc = regionCrc(presentBox)
        end
      end
    elseif presentBox ~= nil and absentCrc == nil
           and H.u8("bt_phase") ~= BT_PHASE_ANIM then
      -- The SAME rectangle with the effect gone. `bt_fx_tick` draws nothing
      -- outside playback, so this is the comparison frame.
      absentCrc = regionCrc(presentBox)
      H.screenshot("fx-attack-absent")
    end
    if absentCrc ~= nil and steps >= 3 then break end
  end

  local nTiles, nPal, nFlip = 0, 0, 0
  for _ in pairs(tiles) do nTiles = nTiles + 1 end
  for _ in pairs(palettes) do nPal = nPal + 1 end
  for _ in pairs(flips) do nFlip = nFlip + 1 end

  H.check(drove > 0, "fx-driven: no party turn was ever answered")
  H.check(animFrames > 0,
          "fx-playback: no frame of action playback occurred, so no effect "
          .. "could have been drawn")
  H.check(maxCells > 0,
          "fx-attack-drawn: an ordinary ATTACK put no effect sprite in OAM "
          .. "at all")
  H.check(nTiles > 1,
          string.format("fx-attack-animates: the attack showed %d effect "
                        .. "tile(s); a single tile is a static sprite rather "
                        .. "than an animation", nTiles))
  H.checkEq(nPal, 1,
            "fx-attack-one-palette: a physical strike has no element, so "
            .. "every cell of it must be drawn in one palette")
  H.check(nFlip >= 2,
          string.format("fx-attack-mirrored: the slash drew %d flip value(s); "
                        .. "its two cells are one tile mirrored, so the pair "
                        .. "must differ", nFlip))
  -- **OAM HOLDS THE PREVIOUS FRAME'S COMPOSITION**, so the frame on which
  -- playback ends still shows what the sprite pass built while the phase was
  -- ANIM. ONE trailing frame is that lag -- measured as exactly one here and
  -- the same bound `EmulatedActionEffects` uses -- and two would be an effect
  -- drawn after its action. This is the `ppubuf_len`-at-a-frame-boundary trap
  -- in another costume.
  H.check(outsidePlayback <= 1,
          string.format("fx-attack-bounded: %d frame(s) drew an effect "
                        .. "outside playback; one is OAM's own lag",
                        outsidePlayback))

  -- **THE PIXEL CLAIM, BY DIFFERENCE.** An OAM entry is not a pixel.
  H.check(presentCrc ~= nil and absentCrc ~= nil,
          "fx-attack-frames: the run did not capture both a frame with the "
          .. "effect and one without")
  if presentCrc ~= nil and absentCrc ~= nil then
    H.check(presentCrc ~= absentCrc,
            string.format("fx-attack-pixels: the effect's own box at "
                          .. "(%d,%d)-(%d,%d) rendered identically with the "
                          .. "effect up and with it gone, so nothing reached "
                          .. "the framebuffer",
                          presentBox.x0, presentBox.y0,
                          presentBox.x1, presentBox.y1))
  end

  H.log(string.format("attack effect: %d turn(s) driven, %d playback "
                      .. "frame(s), %d step(s), %d tile(s), %d cell(s) peak, "
                      .. "palettes %d, flips %d",
                      drove, animFrames, steps, nTiles, maxCells, nPal,
                      nFlip))
  H.screenshot("fx-settled")
end)
