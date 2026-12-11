-- Production text rendering, on an independent emulator, from PPU memory and
-- ACTUAL VIDEO.
--
-- Assignment 018 §6: "Use actual rendered Mesen output and independent
-- expected nametable values." Both halves are here and they are different
-- kinds of evidence:
--
--   * H.ppu8 over the nametable, compared against tile indices computed HERE
--     from the documented font contract -- not read from the ROM, and not
--     taken from the generated header the renderer compiled against;
--   * emu.getScreenBuffer(), which is what the PPU actually put on screen.
--     The Python emulator cannot produce it: it models PPU memory and not
--     video, which is why the rendered half has to live here.
--
-- H.ntChar IS NOT USABLE FOR THIS. It decodes tiles 0..62 back to ASCII,
-- which is the DIAGNOSTIC font's encoding; the production font is at 128 and
-- every glyph would come back as ".". Raw PPU reads instead.
--
-- EXECUTION MODE: AUTHENTIC, and it can be. Everything this script needs is
-- observable from outside: the nametable through PPU reads, the glyph pixels
-- through the framebuffer, and the renderer's counters through RAM. It drives
-- nothing -- not even the controller -- because the demonstration probe
-- scripts itself from `frame_count`. No emulated memory is written, no state
-- is injected, no cheat is added and no save state is loaded.
--
-- The one text case that CANNOT be reached authentically -- queue pressure,
-- which needs several updates in one frame -- is covered by the INSTRUMENTED
-- emulated tests instead, and labelled as such there.

H.mode("authentic")

local NT = 0x2000
local TILE_BASE = 128
local FIRST_CHAR = 32
local LAST_CHAR = 94
local APPROVED = {[0] = true, [8] = true, [10] = true, [12] = true}

-- THE INDEPENDENT EXPECTATION: tile = TILE_BASE + (ascii - FIRST_CHAR), with
-- anything outside the repertoire rendering as a space. Written out rather
-- than imported, so that a change to the renderer cannot change the oracle.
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

local function listStr(a)
  local p = {}
  for i = 1, #a do p[i] = tostring(a[i]) end
  return table.concat(p, ",")
end

local function sameList(a, b)
  if #a ~= #b then return false end
  for i = 1, #a do
    if a[i] ~= b[i] then return false end
  end
  return true
end

-- One screen row's distinct colours. A text row must contain more than one:
-- a uniform band would mean the glyph pixels are not reaching the screen even
-- though the nametable says they should.
local function rowColours(py)
  local buf = emu.getScreenBuffer()
  local seen = {}
  local n = 0
  for px = 0, 255 do
    local c = buf[py * 256 + px + 1] & 0xFFFFFF
    if seen[c] == nil then
      seen[c] = true
      n = n + 1
    end
  end
  return n
end

local function rowPixels(py, width)
  local buf = emu.getScreenBuffer()
  local out = {}
  for px = 0, width - 1 do
    out[px + 1] = buf[py * 256 + px + 1] & 0xFFFFFF
  end
  return out
end

local function checkRow(label, row, col, text)
  local got = ntRow(row, col, #text)
  local want = expect(text)
  H.check(sameList(got, want),
          label .. ": nametable row " .. row .. " col " .. col .. " reads " ..
          listStr(got) .. " for " .. text .. "; the font contract says " ..
          listStr(want))
end

H.run(function()
  -- SIXTY FRAMES, NOT TEN. `load_scene` is 825,256 cycles -- 27.7 frames of
  -- forced blank -- and `wtp_init` runs at the END of it, after
  -- stream_prepare_scene. Sampling at frame 10 read the tileset tiles
  -- stream_prepare_scene had just written and reported the forced-blank text
  -- as missing. `demo_redraw` is no help: it is cleared at the TOP of
  -- load_scene and reads zero throughout.
  H.wait(60)

  -- ---- the forced-blank row, from the scene load ----
  -- Checked FIRST, before any queued step could have redrawn it. It is the
  -- only text the production queue never sees: wtext_emit takes its
  -- ppu_write_vram path while ppu_mask is zero.
  checkRow("text-forced-blank", 5, 0, "FORCED BLANK")

  -- Let every one of the eight script steps run several times.
  H.wait(90)

  -- ---- alphabetic, digits and punctuation, against the contract ----
  checkRow("text-alphabetic", 0, 0, "ABCDEFGHIJKLMNOP")
  checkRow("text-digits-punctuation", 1, 0, "0123456789 ,.:-")

  -- ---- placement: two independent writes on one row ----
  checkRow("text-placement-left", 4, 0, "QUEUED")
  checkRow("text-placement-right", 4, 16, "UPDATE")

  -- ---- clearing: BOTH states must be observed ----
  -- A run that only ever saw the cleared row could not tell clearing from
  -- never having drawn.
  local sawText = false
  local sawBlank = false
  local want = expect("CLEAR ME")
  local spaces = expect("        ")
  for _ = 1, 80 do
    H.wait(1)
    local r = ntRow(3, 0, 8)
    if sameList(r, want) then
      sawText = true
    elseif sameList(r, spaces) then
      sawBlank = true
    end
    if sawText and sawBlank then break end
  end
  H.check(sawText and sawBlank,
          "text-clear-both-states: row 3 showed text=" .. tostring(sawText) ..
          " blank=" .. tostring(sawBlank) .. "; both are needed")

  -- ---- decimal output: three digit glyphs ----
  local dec = ntRow(2, 0, 3)
  local inRange = true
  for i = 1, 3 do
    if dec[i] < tileOf("0") or dec[i] > tileOf("9") then inRange = false end
  end
  H.check(inRange,
          "text-decimal-digits: row 2 col 0 reads " .. listStr(dec) ..
          ", which is not three digit glyphs")

  -- ---- queued updates: the rendered field changes over time ----
  local before = ntRow(2, 8, 5)
  H.wait(40)
  local after = ntRow(2, 8, 5)
  H.check(not sameList(before, after),
          "text-updates-are-live: the dec16 field did not change over 40 " ..
          "frames, so nothing is being queued")

  -- ---- ACTUAL RENDERED OUTPUT ----
  -- Nametable row 0 is screen rows 0..7; row 5 is 40..47.
  local nAlpha = rowColours(3)
  local nBlank = rowColours(43)
  H.check(nAlpha >= 2,
          "text-rendered-alphabetic: screen row 3 has " .. nAlpha ..
          " distinct colours; the glyph pixels are not reaching the " ..
          "framebuffer")
  H.check(nBlank >= 2,
          "text-rendered-forced-blank: screen row 43 has " .. nBlank ..
          " distinct colours")

  -- ---- stability across every approved water bank, FROM VIDEO ----
  -- The font is in R1's window and the animation switches R0, so the glyph
  -- pixels cannot change. Sampled on each bank R0 is observed holding.
  local shots = {}
  local nbanks = 0
  local unapproved = {}
  for _ = 1, 200 do
    H.wait(1)
    local bank = H.u8("mmc3_banks")
    if shots[bank] == nil then
      if not APPROVED[bank] then table.insert(unapproved, bank) end
      -- The forced-blank row is the stable one: no queued step rewrites it,
      -- so a change there would be the font moving.
      -- THE TEXT'S OWN WIDTH, 12 glyphs of 8 pixels. Sampling 128 px
      -- reached four tiles past the text, and on this map some of them are
      -- animated water -- so the row changed with R0 for a reason that has
      -- nothing to do with the font.
      shots[bank] = rowPixels(43, 96)
      nbanks = nbanks + 1
    end
  end

  H.check(#unapproved == 0,
          "text-water-banks-approved: R0 took unapproved banks " ..
          listStr(unapproved))
  H.check(nbanks == 4,
          "text-water-banks-all-seen: R0 was observed on " .. nbanks ..
          " bank(s); all four approved banks must be seen or the stability " ..
          "check means nothing")

  local reference = nil
  local stable = true
  local differing = -1
  for bank, line in pairs(shots) do
    if reference == nil then
      reference = line
    elseif not sameList(line, reference) then
      stable = false
      differing = bank
    end
  end
  H.check(stable,
          "text-glyphs-stable-across-water-banks: the rendered text row " ..
          "differs on bank " .. differing .. "; the font is not in R1's " ..
          "window")

  -- ---- and nothing was refused ----
  local refused = H.u8("wtext_refused")
  local bad = H.u8("wtext_bad")
  H.check(refused == 0,
          "text-no-refusals: wtext_refused is " .. refused)
  H.check(bad == 0, "text-no-caller-bugs: wtext_bad is " .. bad)
  H.check(H.u16("wtp_writes") > 0,
          "text-emitters-ran: wtp_writes is " .. H.u16("wtp_writes"))

  H.screenshot("text-screen")
end)
