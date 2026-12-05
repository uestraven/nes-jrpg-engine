-- Independent verification of the M0 diagnostic ROM under Mesen 2.
--
-- Run by tools/container/mesen.sh inside the pinned container:
--   Mesen --testRunner mesen_verify.lua rom.nes
--
-- Mesen's headless --testRunner mode sandboxes Lua: there is no `io` library, and
-- emu.log() does not reach stdout. The ONLY channel out of the process is its
-- exit code, so every check reports through emu.stop(). Codes are listed in
-- CODES below and are decoded by mesen.sh.
--
-- Symbol addresses are not hard-coded. tools/container/gen_lua_symbols.py emits a
-- prelude defining SYM from the build's own map and debug files, and mesen.sh
-- concatenates it in front of this file, so the script cannot drift from the ROM.
-- A prelude rather than a require/dofile because the sandbox blocks file reads.
--
-- Facts about the Mesen API established by experiment on 2.1.1 (2026-12-05),
-- because they are not in the shipped documentation:
--   * emu.memType.nesMemory    addresses NES CPU memory, using CPU addresses
--   * emu.memType.nesPpuMemory addresses PPU memory, using PPU addresses
--   * emu.eventType.endFrame and emu.eventType.inputPolled both fire
--   * emu.setInput(table, 0) sets player 1 and must be called from inputPolled

local OK                 = 0
local E_NO_SYMBOLS       = 70
local E_LUA_ERROR        = 71
local E_MENU_TEXT        = 10
local E_RENDER_OFF       = 11
local E_NMI_OFF          = 12
local E_NAV_FAILED       = 90
local E_PRG_UNFINISHED   = 20
local E_PRG_PASS         = 21
local E_PRG_FAIL         = 22
local E_CHR_UNFINISHED   = 30
local E_CHR_PASS         = 31
local E_CHR_FAIL         = 32
local E_MIRROR           = 40
local E_PPU_STATE        = 50
local E_CPU_EXEC         = 51

if type(SYM) ~= "table" or SYM.pad1 == nil then
  emu.stop(E_NO_SYMBOLS)
end

local CPU = emu.memType.nesMemory
local PPU = emu.memType.nesPpuMemory

-- Expected totals. 64 PRG banks swept through both switchable windows; the CHR
-- sweep performs 256 + 256 + 384 + 256 checks across its four phases.
local PRG_EXPECTED = 128
local CHR_EXPECTED = 1152

-- Menu entry indices (see src/engine.inc).
local MENU_PRGBANK, MENU_CHRBANK, MENU_MIRROR = 4, 5, 6

local held = {}
emu.addEventCallback(function()
  emu.setInput(held, 0)
end, emu.eventType.inputPolled)

-- Exec breakpoint on the NMI handler entry. Mesen's memory callbacks take CPU
-- addresses, and the handler lives in the hardwired $E000-$FFFF bank, so one
-- address is enough.
local nmiExecuted = false
do
  local execType = nil
  for _, n in ipairs({"exec", "cpuExec", "execute"}) do
    if emu.callbackType[n] ~= nil then execType = emu.callbackType[n]; break end
  end
  if execType ~= nil then
    local function arm(withTypes)
      if withTypes then
        emu.addMemoryCallback(function() nmiExecuted = true end, execType,
                              SYM.nmi_handler, SYM.nmi_handler,
                              emu.cpuType.nes, emu.memType.nesMemory)
      else
        emu.addMemoryCallback(function() nmiExecuted = true end, execType,
                              SYM.nmi_handler, SYM.nmi_handler)
      end
    end
    if not pcall(arm, true) then pcall(arm, false) end
  end
end

local function u8(name, offset)
  return emu.read(SYM[name] + (offset or 0), CPU)
end

local function u16(name)
  return emu.read(SYM[name], CPU) + emu.read(SYM[name] + 1, CPU) * 256
end

local function ntByte(col, row)
  return emu.read(0x2000 + row * 32 + col, PPU)
end

-- The font maps ASCII 32..94 onto background tiles 0..62, so a nametable byte
-- converts back to a character by adding 32.
local function ntText(col, row, len)
  local s = {}
  for i = 0, len - 1 do
    local t = ntByte(col + i, row)
    s[#s + 1] = (t >= 0 and t <= 62) and string.char(t + 32) or "."
  end
  return table.concat(s)
end

local function rowHas(row, needle)
  return ntText(0, row, 32):find(needle, 1, true) ~= nil
end

-- ---------------------------------------------------------------- scheduling
local function wait(n)
  for _ = 1, (n or 1) do coroutine.yield() end
end

-- Press and release a button, waiting for the ROM to actually observe both.
-- A fixed frame count is unreliable: a forced-blank screen redraw runs with NMI
-- disabled, so the ROM does not sample the controller for a frame or two around
-- a transition.
local function press(button)
  held = { [button] = true }
  local seen = false
  for _ = 1, 90 do
    wait(1)
    if u8("pad1") ~= 0 then seen = true; break end
  end
  if not seen then held = {}; return false end
  wait(3)
  held = {}
  for _ = 1, 90 do
    wait(1)
    if u8("pad1") == 0 then return true end
  end
  return false
end

local function openMenuItem(index)
  for _ = 1, 24 do
    if u8("menu_index") == index then break end
    if not press(u8("menu_index") < index and "down" or "up") then return false end
  end
  if u8("menu_index") ~= index then return false end
  if not press("a") then return false end
  wait(6)
  return true
end

local function backToMenu()
  if not press("b") then return false end
  wait(8)
  return u8("app_state") == 0
end

-- ------------------------------------------------------------------- checks
local function main()
  wait(20)

  -- 1. The ROM booted and drew its menu.
  if not (rowHas(2, "NES JRPG ENGINE") and rowHas(3, "HARDWARE DIAGNOSTICS")
          and rowHas(12, "PRG BANK TEST") and rowHas(13, "CHR BANK TEST")
          and rowHas(17, "STRESS TEST")) then
    emu.stop(E_MENU_TEXT)
  end

  -- 2. Rendering and NMI are enabled, read from the ROM's own PPU shadows.
  local mask = u8("ppu_mask")
  if (mask & 0x08) == 0 or (mask & 0x10) == 0 then emu.stop(E_RENDER_OFF) end
  if (u8("ppu_ctrl") & 0x80) == 0 then emu.stop(E_NMI_OFF) end

  -- 3. PPU state, read out of Mesen's own PPU memory view: background palette 0
  --    must be the ROM's default (black, white, grey, blue). This is a real
  --    assertion about PPU state rather than about the ROM's RAM shadows.
  local PALETTE = { 0x0F, 0x30, 0x10, 0x12 }
  for i, want in ipairs(PALETTE) do
    if emu.read(0x3F00 + i - 1, PPU) ~= want then emu.stop(E_PPU_STATE) end
  end

  -- 4. CPU execution: an exec breakpoint on the NMI handler's entry address must
  --    fire. That is direct evidence from Mesen that the vertical-blank handler
  --    is being executed, not merely that a counter in RAM moved.
  if not nmiExecuted then emu.stop(E_CPU_EXEC) end

  -- 5. PRG bank test: all 64 banks through both switchable windows.
  if not openMenuItem(MENU_PRGBANK) then emu.stop(E_NAV_FAILED) end
  if not press("a") then emu.stop(E_NAV_FAILED) end
  for _ = 1, 240 do
    if u8("test_state") == 2 then break end
    wait(1)
  end
  if u8("test_state") ~= 2 then emu.stop(E_PRG_UNFINISHED) end
  if u16("pass_count") ~= PRG_EXPECTED then emu.stop(E_PRG_PASS) end
  if u16("fail_count") ~= 0 then emu.stop(E_PRG_FAIL) end
  if not backToMenu() then emu.stop(E_NAV_FAILED) end

  -- 6. CHR bank test: all 256 units, 1 KiB and 2 KiB windows, alignment rule.
  if not openMenuItem(MENU_CHRBANK) then emu.stop(E_NAV_FAILED) end
  if not press("a") then emu.stop(E_NAV_FAILED) end
  for _ = 1, 400 do
    if u8("test_state") == 2 then break end
    wait(1)
  end
  if u8("test_state") ~= 2 then emu.stop(E_CHR_UNFINISHED) end
  if u16("pass_count") ~= CHR_EXPECTED then emu.stop(E_CHR_PASS) end
  if u16("fail_count") ~= 0 then emu.stop(E_CHR_FAIL) end
  if not backToMenu() then emu.stop(E_NAV_FAILED) end

  -- 7. Mirroring: four marker-based alias checks, 0 means pass.
  if not openMenuItem(MENU_MIRROR) then emu.stop(E_NAV_FAILED) end
  wait(10)
  for i = 0, 3 do
    if u8("mirror_res", i) ~= 0 then emu.stop(E_MIRROR) end
  end

  emu.stop(OK)
end

local co = coroutine.create(main)
emu.addEventCallback(function()
  if coroutine.status(co) == "dead" then return end
  local good, e = coroutine.resume(co)
  if not good then emu.stop(E_LUA_ERROR) end
end, emu.eventType.endFrame)
