-- Reusable Mesen integration test harness.
--
-- Loaded by tools/container/run.py, which concatenates:
--     <symbol prelude>  <ARGS table>  <this file>  <test script>
-- into one Lua file and runs it under `Mesen --testRunner`.
--
-- ---------------------------------------------------------------------------
-- 1. How results leave the process
-- ---------------------------------------------------------------------------
-- Mesen sandboxes Lua in headless mode. Established by experiment with
-- tools/container/harness/probe_api.lua against Mesen 2.1.1 on 2026-12-05:
--
--   * `io`, `os`, `package` and `require` are ABSENT, so a script cannot open a
--     file, spawn a process or read an environment variable.
--   * `print` IS present and its output DOES reach the process's stdout when
--     Mesen is started with --enableStdout. The driver captures that stream.
--   * `emu.log` does NOT reach stdout; it feeds Mesen's own log window, which a
--     headless run never shows. `emu.getLogWindowLog` can read it back, but
--     that is a round trip inside the process, not a way out of it.
--
-- So the primary reporting channel is stdout, via `print`, with a line
-- sentinel so harness output can be separated from Mesen's own chatter. This
-- is a pure host-side channel: it does not touch emulated hardware, it has no
-- size limit, and it cannot contaminate the machine under test.
--
-- Cartridge save RAM also works as a transport -- Mesen flushes it to an
-- 8,192-byte .sav file on clean exit -- and it is retained here as a
-- supporting mechanism (H.sramEcho), used by the transport cross-check so the
-- claim that both channels agree stays tested. Nothing else uses it, because
-- writing save RAM from outside the ROM is a modification of emulated
-- hardware and would have to be classified as instrumented execution.
--
-- ---------------------------------------------------------------------------
-- 2. Execution modes (see the engineering assignment, section 5)
-- ---------------------------------------------------------------------------
-- Every script must declare its mode as its first harness call:
--
--     H.mode("authentic")      or      H.mode("instrumented")
--
-- In AUTHENTIC mode the harness replaces every mutating Mesen entry point with
-- a function that raises. A script cannot write emulated memory, set CPU or
-- PPU state, add a cheat, load a save state or paint the framebuffer even by
-- accident; the attempt fails the run. What remains is reading memory, reading
-- state, registering callbacks, taking screenshots and driving the controller
-- through emu.setInput -- that is, the real input path.
--
-- In INSTRUMENTED mode those entry points are permitted, and every call to one
-- is counted and reported, so the evidence says plainly what was done to the
-- machine. An instrumented run's evidence is never interchangeable with an
-- authentic run's.
--
-- A script may make authentic observations first and then switch once, with
-- H.enterInstrumented(why). The switch is recorded in the report with the
-- frame number it happened on, so a reader can see that the observations
-- preceded it. There is no way back: H.mode cannot be called twice.

H = {}

-- ----------------------------------------------------------------- constants
H.OK = 0
H.E_ASSERT = 1          -- at least one assertion failed; see the report
H.E_NAV = 90            -- menu navigation failed: input was not observed
H.E_LUA = 91            -- the test script raised
H.E_NO_SYMBOLS = 92     -- the symbol prelude was missing
H.E_CHANNEL_FULL = 93   -- a payload did not fit the save-RAM channel
H.E_TIMEOUT = 94        -- the test ran out of its frame budget
H.E_MODE = 95           -- an execution-mode rule was broken

-- Save-RAM channel layout, retained for the supporting transport:
--   [0] magic 'M'  [1] kind  [2..3] length big-endian  [4..] payload
H.CHANNEL_MAGIC = 0x4D
H.KIND_TEXT = 1
H.KIND_PNG = 2
H.CHANNEL_CAPACITY = 8188

local CPU = emu.memType.nesMemory
local PPU = emu.memType.nesPpuMemory
H.CPU, H.PPU = CPU, PPU

-- ------------------------------------------------------------ stdout channel
-- Sentinels. Mesen writes its own unprefixed lines to the same stream.
local S_LINE = "@@L "   -- one report line
local S_META = "@@M "   -- key=value metadata
local S_BLOB = "@@B "   -- blob header: name length crc32
local S_DATA = "@@D "   -- one base64 line of the current blob
local S_EXIT = "@@X "   -- final line: exit code

local lines = {}
local failures = 0
local frameNow = 0

local function emit(s) print(s) end

function H.log(s)
  local t = tostring(s)
  lines[#lines + 1] = t
  emit(S_LINE .. t)
end

function H.meta(key, value)
  emit(S_META .. tostring(key) .. "=" .. tostring(value))
end

function H.check(ok, label)
  if ok then
    H.log("PASS " .. label)
  else
    failures = failures + 1
    H.log("FAIL " .. label)
  end
  return ok and true or false
end

function H.checkEq(got, want, label)
  return H.check(got == want,
                 label .. " (got " .. tostring(got) ..
                 ", want " .. tostring(want) .. ")")
end

function H.checkRange(got, lo, hi, label)
  return H.check(type(got) == "number" and got >= lo and got <= hi,
                 label .. " (got " .. tostring(got) ..
                 ", want " .. tostring(lo) .. ".." .. tostring(hi) .. ")")
end

function H.failures() return failures end
function H.frame() return frameNow end

-- --------------------------------------------------------------------- crc32
-- Table-driven CRC-32 (IEEE 802.3, reflected, polynomial 0xEDB88320), so the
-- host can verify that a base64 payload survived the stdout round trip. Not a
-- security measure: it catches truncation and interleaving, which are the two
-- ways this channel can realistically fail.
local crcTable = nil
local function crcInit()
  crcTable = {}
  for i = 0, 255 do
    local c = i
    for _ = 1, 8 do
      if (c & 1) ~= 0 then c = 0xEDB88320 ~ (c >> 1) else c = c >> 1 end
    end
    crcTable[i] = c
  end
end

function H.crc32(s)
  if crcTable == nil then crcInit() end
  local crc = 0xFFFFFFFF
  for i = 1, #s do
    crc = crcTable[(crc ~ string.byte(s, i)) & 0xFF] ~ (crc >> 8)
  end
  return (crc ~ 0xFFFFFFFF) & 0xFFFFFFFF
end

-- -------------------------------------------------------------------- base64
local B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

local function b64encode(data)
  local out = {}
  local n = #data
  local i = 1
  while i + 2 <= n do
    local a, b, c = string.byte(data, i, i + 2)
    local v = a << 16 | b << 8 | c
    out[#out + 1] = B64:sub((v >> 18 & 63) + 1, (v >> 18 & 63) + 1)
                 .. B64:sub((v >> 12 & 63) + 1, (v >> 12 & 63) + 1)
                 .. B64:sub((v >> 6 & 63) + 1, (v >> 6 & 63) + 1)
                 .. B64:sub((v & 63) + 1, (v & 63) + 1)
    i = i + 3
  end
  local rem = n - i + 1
  if rem == 1 then
    local a = string.byte(data, i)
    local v = a << 16
    out[#out + 1] = B64:sub((v >> 18 & 63) + 1, (v >> 18 & 63) + 1)
                 .. B64:sub((v >> 12 & 63) + 1, (v >> 12 & 63) + 1) .. "=="
  elseif rem == 2 then
    local a, b = string.byte(data, i, i + 1)
    local v = a << 16 | b << 8
    out[#out + 1] = B64:sub((v >> 18 & 63) + 1, (v >> 18 & 63) + 1)
                 .. B64:sub((v >> 12 & 63) + 1, (v >> 12 & 63) + 1)
                 .. B64:sub((v >> 6 & 63) + 1, (v >> 6 & 63) + 1) .. "="
  end
  return table.concat(out)
end

-- Send a binary payload out over stdout. Length and CRC-32 are declared in the
-- header, so the host detects truncation instead of writing a corrupt file.
-- There is no capacity limit on this channel.
function H.blob(name, data)
  emit(S_BLOB .. name .. " " .. #data .. " " .. string.format("%08X", H.crc32(data)))
  local enc = b64encode(data)
  local LINE = 76
  for i = 1, #enc, LINE do
    emit(S_DATA .. enc:sub(i, i + LINE - 1))
  end
  return #data
end

-- A real Mesen screenshot of the current frame, as a PNG, over stdout.
function H.screenshot(name)
  local png = emu.takeScreenshot()
  local n = H.blob(name, png)
  H.log("INFO screenshot " .. name .. ": " .. n .. " bytes PNG")
  return n
end

-- ----------------------------------------------------------- execution modes
local mode = nil
local mutations = 0
local switchFrame = nil

-- Captured before any guard is installed, so the instrumented path and the
-- supporting save-RAM transport still have the real entry points.
local REAL = {
  write = emu.write, write16 = emu.write16, write32 = emu.write32,
  writeWord = emu.writeWord, setState = emu.setState,
  addCheat = emu.addCheat, loadSavestate = emu.loadSavestate,
  setScreenBuffer = emu.setScreenBuffer, reset = emu.reset,
  rewind = emu.rewind, step = emu.step, setInput = emu.setInput,
}
H.REAL = REAL

-- Names a script in authentic mode may not call. emu.setInput is deliberately
-- absent: driving the controller IS the authentic path. emu.reset is absent
-- too -- a normal console reset is something a player can do.
local MUTATORS = { "write", "write16", "write32", "writeWord", "setState",
                   "addCheat", "loadSavestate", "setScreenBuffer", "rewind",
                   "step" }

local function installGuard()
  for _, name in ipairs(MUTATORS) do
    emu[name] = function()
      H.log("FAIL authentic-mode violation: emu." .. name .. " was called")
      failures = failures + 1
      H.finish(H.E_MODE)
      error("authentic-mode violation: emu." .. name)
    end
  end
end

local function installCounter()
  for _, name in ipairs(MUTATORS) do
    local real = REAL[name]
    emu[name] = function(...)
      mutations = mutations + 1
      return real(...)
    end
  end
end

function H.mode(which)
  if mode ~= nil then error("H.mode called twice") end
  if which ~= "authentic" and which ~= "instrumented" then
    error("unknown execution mode: " .. tostring(which))
  end
  mode = which
  H.meta("mode", which)
  if which == "authentic" then installGuard() else installCounter() end
end

-- Leave authentic mode once, on purpose, after the authentic observations are
-- complete. The reason and the frame are recorded.
function H.enterInstrumented(why)
  if mode ~= "authentic" then error("not in authentic mode") end
  mode = "instrumented"
  switchFrame = frameNow
  installCounter()
  H.meta("mode", "mixed")
  H.meta("instrumented_from_frame", frameNow)
  H.log("INFO entering instrumented execution at frame " .. frameNow ..
        ": " .. tostring(why))
end

function H.modeNow() return mode end

-- --------------------------------------------- supporting save-RAM transport
-- Writes a payload into cartridge save RAM, which Mesen flushes to disk. Only
-- legal in instrumented mode: it modifies emulated hardware.
function H.sramEcho(kind, payload)
  if mode ~= "instrumented" then
    error("sramEcho requires instrumented execution")
  end
  local n = #payload
  local capped = math.min(n, H.CHANNEL_CAPACITY)
  mutations = mutations + 4 + capped
  REAL.write(0, H.CHANNEL_MAGIC, emu.memType.nesSaveRam)
  REAL.write(1, kind, emu.memType.nesSaveRam)
  REAL.write(2, capped // 256, emu.memType.nesSaveRam)
  REAL.write(3, capped % 256, emu.memType.nesSaveRam)
  for i = 1, capped do
    REAL.write(3 + i, string.byte(payload, i), emu.memType.nesSaveRam)
  end
  H.log("INFO sram channel: " .. capped .. " of " .. n ..
        " bytes written (capacity " .. H.CHANNEL_CAPACITY .. ")")
  return n <= H.CHANNEL_CAPACITY
end

-- ------------------------------------------------------------------- finish
local finished = false

function H.finish(code)
  if finished then return end
  finished = true
  if code == nil then code = (failures > 0) and H.E_ASSERT or H.OK end
  H.meta("mode_final", tostring(mode))
  H.meta("mutating_calls", mutations)
  if switchFrame then H.meta("instrumented_from_frame", switchFrame) end
  H.meta("frames", frameNow)
  H.meta("checks", #lines)
  H.meta("failures", failures)
  emit(S_EXIT .. tostring(code))
  emu.stop(code)
end

-- --------------------------------------------------------------- memory reads
function H.addr(name)
  local a = SYM[name]
  if a == nil then error("symbol not in the prelude: " .. tostring(name)) end
  return a
end

-- IS a symbol in the prelude at all? H.addr raises on an unknown name, which
-- is the right default -- a typo should stop the test rather than silently
-- read address zero -- but it makes "this symbol should NOT exist" impossible
-- to assert. A test that a variable was REMOVED from the runtime needs this.
function H.has(name)
  return SYM[name] ~= nil
end

function H.u8(name, offset)
  return emu.read(H.addr(name) + (offset or 0), CPU)
end

function H.u16(name)
  local a = H.addr(name)
  return emu.read(a, CPU) + emu.read(a + 1, CPU) * 256
end

function H.cpu8(address) return emu.read(address, CPU) end
function H.ppu8(address) return emu.read(address, PPU) end
function H.sram(offset) return emu.read(offset, emu.memType.nesSaveRam) end

-- REAL object attribute memory, not the engine's shadow buffer in CPU RAM.
-- The distinction matters: the shadow is what the main thread composed, OAM is
-- what the DMA actually delivered, and a test that read the shadow would pass
-- even if the DMA never ran. Mesen exposes it as memType nesSpriteRam, which
-- was confirmed by enumerating emu.memType in this container on 2026-12-06
-- rather than assumed from the documentation.
function H.oam8(offset) return emu.read(offset, emu.memType.nesSpriteRam) end

-- The font maps ASCII 32..94 onto background tiles 0..62, so a nametable byte
-- converts back to a character by adding 32.
function H.ntChar(col, row, page)
  local t = emu.read(0x2000 + (page or 0) * 0x400 + row * 32 + col, PPU)
  if t >= 0 and t <= 62 then return string.char(t + 32) end
  return "."
end

function H.ntText(col, row, len, page)
  local out = {}
  for i = 0, len - 1 do out[#out + 1] = H.ntChar(col + i, row, page) end
  return table.concat(out)
end

function H.rowHas(row, needle, page)
  return H.ntText(0, row, 32, page):find(needle, 1, true) ~= nil
end

function H.screenHas(needle, page)
  for r = 0, 29 do
    if H.rowHas(r, needle, page) then return true end
  end
  return false
end

-- Every non-blank row of the active nametable, for the evidence record.
function H.screenRows(page)
  local out = {}
  for r = 0, 29 do
    local s = H.ntText(0, r, 32, page):gsub("%s+$", "")
    if s ~= "" then out[#out + 1] = string.format("%02d|%s", r, s) end
  end
  return out
end

-- -------------------------------------------------------------------- input
-- All input goes through emu.setInput from the inputPolled event, i.e. the
-- controller path the ROM reads with $4016. Mesen's keyboard bindings are
-- opaque auto-assigned key codes, so GUI key automation is not used.
local held1, held2 = {}, {}
emu.addEventCallback(function()
  REAL.setInput(held1, 0)
  REAL.setInput(held2, 1)
end, emu.eventType.inputPolled)

function H.wait(n)
  for _ = 1, (n or 1) do coroutine.yield() end
end

-- Press and release a button, waiting for the ROM to actually observe both.
-- A fixed frame count is unreliable: a forced-blank screen redraw runs with NMI
-- disabled, so the ROM does not sample the controller for a frame or two around
-- a transition.
function H.press(button, limit, port)
  limit = limit or 180
  local pad = (port == 1) and "pad2" or "pad1"
  local slot = (port == 1) and held2 or held1
  local function set(t) if port == 1 then held2 = t else held1 = t end end
  set({ [button] = true })
  local seen = false
  for _ = 1, limit do
    H.wait(1)
    if H.u8(pad) ~= 0 then seen = true; break end
  end
  if not seen then set({}); return false end
  H.wait(3)
  set({})
  for _ = 1, limit do
    H.wait(1)
    if H.u8(pad) == 0 then return true end
  end
  return false
end

function H.hold(button, frames, port)
  if port == 1 then held2 = { [button] = true } else held1 = { [button] = true } end
  H.wait(frames)
end

-- Hold several buttons at once, for combinations the ROM reads from pad1 (not
-- pad1_new) -- the save screen's SELECT+START confirmation gate, for instance.
function H.holdMany(buttons, frames, port)
  local t = {}
  for _, b in ipairs(buttons) do t[b] = true end
  if port == 1 then held2 = t else held1 = t end
  H.wait(frames)
end

-- THE WORLD ROM'S DIAGNOSTIC MAP SELECTOR, in one place.
--
-- M1-D.4 gave A to the production interaction button, so cycling demo_map is
-- now `B held + A`. Assignment 012 section 1 requires this centralised; it
-- was spelled out in nine world harnesses.
--
-- BOTH BUTTONS GO DOWN TOGETHER. handle_input tests A first and returns, so a
-- simultaneous press cycles the map and never reaches B's region handler --
-- one scene reload, and no region advance for the map change to undo.
--
-- THE M0 DIAGNOSTIC ROM IS UNAFFECTED: its A is still the menu button, and
-- qualify_diag / qualify_save / qualify_session keep using H.press("a").
-- H.selectMapPress -- JUST the gesture, with no waiting afterwards.
--
-- Factored out of H.selectMap for the scene-visibility qualification, which
-- has to begin sampling AT the gesture. H.selectMap waits for demo_redraw to
-- clear and then for pad1 to read clear, and between them those consume most
-- of the twenty-seven-frame forced-blank interval -- so a harness that called
-- it and then started looking never observed the blank at all. That is
-- exactly what the first version of qualify_world_visibility.lua did.
--
-- BOTH BUTTONS ON THE SAME FRAME, for the reason H.selectMap documents
-- below: handle_input tests A first and returns, so a simultaneous press
-- cycles the map in exactly one scene load and never reaches B's region
-- handler.
--
-- -> true if pad1 was observed non-zero, i.e. the ROM sampled the press.
-- The CALLER owns everything after that: confirming demo_map changed, letting
-- the load finish, and waiting for the pad to read clear. H.selectMap still
-- does all of it, so no existing consumer changes.
function H.selectMapPress(limit)
  limit = limit or 180
  held1 = { b = true, a = true }
  local seen = false
  for _ = 1, limit do
    H.wait(1)
    if H.u8("pad1") ~= 0 then seen = true; break end
  end
  held1 = {}
  return seen
end

-- H.selectMapPadClear -- wait for pad1 to read clear after a selection.
--
-- input_poll runs in the NMI, which is OFF during the forced-blank scene
-- load, so pad1 keeps the stale A|B value across it. H.press waits only for
-- pad1 to be NON-ZERO, so the next press mistakes the stale value for its own
-- and releases before the ROM sees an edge -- which reported one benchmark
-- population instead of ten in world-entities.
function H.selectMapPadClear(limit)
  limit = limit or 180
  for _ = 1, limit do
    if H.u8("pad1") == 0 then return true end
    H.wait(1)
  end
  return false
end

function H.selectMap(limit)
  limit = limit or 180
  local tracking = H.has("demo_map")

  -- BOTH BUTTONS GO DOWN ON THE SAME FRAME, and that is not a convenience.
  --
  -- handle_input tests A first and returns, so a simultaneous press cycles
  -- the map and NEVER reaches B's region handler: exactly ONE scene load,
  -- and no region advance for the map change to undo.
  --
  -- Pressing B first and then A also works, but costs a SECOND scene load.
  -- An earlier version of this helper did that, and it broke two harnesses
  -- that had passed for milestones: world-timing measures the bytes a scene
  -- load writes and saw exactly double, and world-stress ran out of its
  -- frame budget. H.selectMap must be as cheap as the single press it
  -- replaced.
  --
  -- THE ADVANCE IS VERIFIED against demo_map rather than inferred from the
  -- press being seen. A press that lands while a forced-blank scene load is
  -- in progress is not sampled at all -- pad1 goes non-zero from a stale
  -- read and the map never changes. Measured: about half of them.
  for _ = 1, 4 do
    local before = tracking and H.u8("demo_map") or nil
    local seen = H.selectMapPress(limit)
    H.wait(2)
    if seen then
      if not tracking then return true end
      for _ = 1, limit do
        if H.u8("demo_map") ~= before then
          if H.has("demo_redraw") then
            for _ = 1, limit do
              if H.u8("demo_redraw") == 0 then break end
              H.wait(1)
            end
          end
          -- WAIT FOR THE PAD TO READ CLEAR BEFORE HANDING BACK -- see
          -- H.selectMapPadClear for the defect that requires it.
          H.selectMapPadClear(limit)
          return true
        end
        H.wait(1)
      end
    end
  end
  return false
end

function H.release(frames, port)
  if port == 1 then held2 = {} else held1 = {} end
  H.wait(frames or 2)
end

-- Navigate to a menu entry by watching the ROM's own cursor variable, because
-- the cursor stays where the last screen left it.
function H.gotoMenuItem(index)
  for _ = 1, 30 do
    local at = H.u8("menu_index")
    if at == index then return true end
    if not H.press(at < index and "down" or "up") then return false end
  end
  return H.u8("menu_index") == index
end

function H.openMenuItem(index)
  if not H.gotoMenuItem(index) then return false end
  if not H.press("a") then return false end
  H.wait(10)
  return H.u8("app_state") == index + 1
end

function H.backToMenu()
  for _ = 1, 3 do
    if H.u8("app_state") == 0 then return true end
    if not H.press("b") then return false end
    H.wait(12)
  end
  return H.u8("app_state") == 0
end

-- ST_CONTROLLER from src/engine.inc. The controller screen deliberately does
-- NOT exit on a single B press -- B is one of the buttons it is there to
-- display -- so it needs a one-second hold instead.
H.ST_MENU = 0
H.ST_CONTROLLER = 3
H.CONTROLLER_EXIT_HOLD = 75     -- EXIT_HOLD_FRAMES is 60; allow margin

-- Get back to the menu from wherever the ROM happens to be, including the
-- controller screen and the save screen's confirmation sub-page. Use this
-- rather than H.backToMenu when the current state is not known for certain,
-- for instance after deliberately rapid input.
function H.recoverToMenu()
  for _ = 1, 8 do
    if H.u8("app_state") == H.ST_MENU then return true end
    if H.u8("app_state") == H.ST_CONTROLLER then
      H.hold("b", H.CONTROLLER_EXIT_HOLD)
      H.release(4)
      H.wait(20)
    else
      if not H.press("b") then return false end
      H.wait(14)
    end
  end
  return H.u8("app_state") == H.ST_MENU
end

function H.waitFor(name, value, frames)
  for _ = 1, (frames or 900) do
    if H.u8(name) == value then return true end
    H.wait(1)
  end
  return false
end

-- -------------------------------------------------------- PPU and CPU state
function H.state() return emu.getState() end
function H.scanline() return emu.getState()["ppu.scanline"] end
function H.ppuCycle() return emu.getState()["ppu.cycle"] end
function H.cpuCycle() return emu.getState()["cpu.cycleCount"] end
function H.ppuFrame() return emu.getState()["ppu.frameCount"] end

function H.renderingEnabled()
  local st = emu.getState()
  return st["ppu.mask.backgroundEnabled"] or st["ppu.mask.spritesEnabled"]
end

-- ------------------------------------------------------------- PPU timing
-- Classify a PPU register access by when it happened. See section 9 of the
-- engineering assignment: a blanket "any write outside vertical blank is
-- invalid" rule is wrong, because writes with rendering disabled are safe and
-- $2000/$2005 writes during rendering are a legitimate technique.
--
-- NTSC frame structure (NESdev wiki, PPU rendering; read 2026-12-05):
--   scanlines 0..239   visible
--   scanline  240      post-render idle
--   scanlines 241..260 vertical blank; the vblank flag is set at 241
--   scanline  261      pre-render
--
-- Returns one of:
--   "vblank"      inside vertical blank: any access is permitted
--   "blanked"     rendering disabled: any access is permitted
--   "postrender"  scanline 240 with rendering enabled: no fetches occur, so
--                 $2007 is safe here, but the window is one scanline long
--   "raster-ok"   active rendering, and the register is one that is legitimate
--                 to write mid-frame ($2000 control, $2005 scroll)
--   "raster-bad"  active rendering, and the register corrupts state or the
--                 address latch ($2003, $2004, $2006, $2007)
H.PPU_RASTER_SAFE = { [0x2000] = true, [0x2005] = true }

-- Mesen's NES scanline numbering, established by experiment with
-- tools/container/harness/probe_scanline.lua rather than assumed:
--
--   -1        pre-render line   (NOT 261; there is no scanline 261)
--   0..239    visible
--   240       post-render idle; this is also where the endFrame event fires
--   241..260  vertical blank, and the NMI event fires at 241 dot ~27
--
-- Getting this wrong is not a cosmetic error: the pre-render line is where an
-- overrunning vertical-blank update lands first, so a classifier that looks
-- for scanline 261 silently sees nothing there.
H.VBLANK_FIRST, H.VBLANK_LAST = 241, 260
H.PRERENDER = -1
H.POSTRENDER = 240

function H.classifyPpuAccess(address, scanline, renderingOn)
  local reg = 0x2000 + (address & 7)
  if scanline >= H.VBLANK_FIRST and scanline <= H.VBLANK_LAST then
    return "vblank", reg
  end
  if not renderingOn then return "blanked", reg end
  if scanline == H.POSTRENDER then return "postrender", reg end
  if scanline == H.PRERENDER then return "prerender", reg end
  if H.PPU_RASTER_SAFE[reg] then return "raster-ok", reg end
  return "raster-bad", reg
end

H.PPU_CLASSES = { "vblank", "blanked", "postrender", "prerender",
                  "raster-ok", "raster-bad" }

-- Install a write watcher over $2000-$3FFF, plus the OAM DMA trigger at $4014.
--
-- Callback timing semantics, and what the measurement does not cover, are
-- documented in docs/architecture/REFERENCE_EMULATOR.md. In short: Mesen
-- invokes the callback for the CPU write as it happens, so emu.getState()
-- inside the callback reports the scanline and dot the write landed on. The
-- callback does not fire for Lua-originated emu.write calls, so the watcher
-- sees ROM behaviour only. Context attribution is by program counter range and
-- is therefore approximate -- see w.attribute.
--
-- OAM DMA. Mesen implements a $4014 write as 256 individual writes to $2004,
-- and the debugger's write callback sees every one of them. Classifying each
-- separately would mean 256 emu.getState() calls per frame, which is both
-- wasteful and misleading -- the DMA is one indivisible 513-cycle event, not
-- 256 independent accesses. So the watcher classifies the DMA once, from the
-- $4014 write that starts it, and counts the $2004 traffic into that burst.
-- The spans field records how many scanlines a burst covered, which is how a
-- DMA that starts inside vertical blank but runs past it becomes visible.
function H.watchPpuWrites(opts)
  opts = opts or {}
  local sampleLimit = opts.samples or 24
  local nmiLo = opts.nmiLo or SYM.nmi_handler
  local nmiHi = opts.nmiHi or (nmiLo + (opts.nmiSpan or 0x200))

  local w = { samples = {}, byReg = {}, nmiWrites = 0, mainWrites = 0,
              total = 0, maxVblankScanline = -1, minVblankScanline = 999,
              lastScanline = -1, oamBursts = 0, oamWrites = 0,
              oamBurstClass = {}, oamStartScanline = nil,
              -- Gate. When false, the callbacks count accesses and return
              -- without calling emu.getState(), which is the expensive part.
              -- This is what makes a watcher affordable across a run of a
              -- hundred thousand frames: classification happens only inside
              -- sampling windows, and the ungated total still shows that PPU
              -- traffic continued throughout. Set with w.sample(true/false).
              sampling = (opts.sampling ~= false),
              ungatedTotal = 0, sampledFrames = 0 }
  for _, c in ipairs(H.PPU_CLASSES) do w[c] = 0 end

  function w.sample(on) w.sampling = on and true or false end

  function w.reset()
    for _, c in ipairs(H.PPU_CLASSES) do w[c] = 0 end
    w.samples, w.byReg, w.oamBurstClass = {}, {}, {}
    w.total, w.nmiWrites, w.mainWrites = 0, 0, 0
    w.oamBursts, w.oamWrites = 0, 0
    w.maxVblankScanline, w.minVblankScanline = -1, 999
  end

  function w.summary()
    local parts = {}
    for _, c in ipairs(H.PPU_CLASSES) do
      parts[#parts + 1] = c .. "=" .. w[c]
    end
    parts[#parts + 1] = "total=" .. w.total
    -- Lifetime count, never reset, and counted even when the gate is closed.
    -- Non-zero with every class at zero means traffic continued outside the
    -- sampling windows -- which is the point of reporting both.
    parts[#parts + 1] = "ungated_total=" .. w.ungatedTotal
    parts[#parts + 1] = "nmi_pc=" .. w.nmiWrites
    parts[#parts + 1] = "main_pc=" .. w.mainWrites
    parts[#parts + 1] = "vblank_sl=" ..
      (w.minVblankScanline > w.maxVblankScanline and "none"
       or (w.minVblankScanline .. ".." .. w.maxVblankScanline))
    parts[#parts + 1] = "oam_dma=" .. w.oamBursts
    parts[#parts + 1] = "oam_writes=" .. w.oamWrites
    local oam = {}
    for class, n in pairs(w.oamBurstClass) do
      oam[#oam + 1] = class .. ":" .. n
    end
    table.sort(oam)
    if #oam > 0 then
      parts[#parts + 1] = "oam_dma_when=" .. table.concat(oam, ",")
    end
    return table.concat(parts, " ")
  end

  function w.regSummary()
    local keys = {}
    for reg in pairs(w.byReg) do keys[#keys + 1] = reg end
    table.sort(keys)
    local parts = {}
    for _, reg in ipairs(keys) do
      parts[#parts + 1] = string.format("$%04X=%d", reg, w.byReg[reg])
    end
    return table.concat(parts, " ")
  end

  -- Attribution: a write whose PC lies in the NMI handler's address range is
  -- NMI context, anything else is main thread. This is approximate -- it
  -- assumes the handler does not jsr out of its own range -- and it is why the
  -- report prints both numbers rather than asserting on them.
  w.attribute = "program counter in [" .. string.format("$%04X,$%04X", nmiLo, nmiHi) .. ")"

  -- The OAM DMA trigger, classified once per burst.
  emu.addMemoryCallback(function(address, value)
    if not w.sampling then
      w.oamBursts = w.oamBursts + 1
      return
    end
    local st = emu.getState()
    local sl = st["ppu.scanline"]
    local on = st["ppu.mask.backgroundEnabled"] or st["ppu.mask.spritesEnabled"]
    -- A DMA is a block transfer into OAM, so judge it as if it were a $2004
    -- access: legal in vertical blank or with rendering off, destructive during
    -- active rendering.
    local class = H.classifyPpuAccess(0x2004, sl, on)
    w.oamBursts = w.oamBursts + 1
    w.oamBurstClass[class] = (w.oamBurstClass[class] or 0) + 1
    w.oamStartScanline = sl
    if (class == "raster-bad" or class == "prerender")
       and #w.samples < sampleLimit then
      w.samples[#w.samples + 1] = string.format(
        "%s OAM-DMA page $%02X sl=%d dot=%d pc=$%04X", class, value, sl,
        st["ppu.cycle"], st["cpu.pc"])
    end
  end, emu.callbackType.write, 0x4014, 0x4014, emu.cpuType.nes, CPU)

  emu.addMemoryCallback(function(address, value)
    w.ungatedTotal = w.ungatedTotal + 1
    if not w.sampling then return end
    -- $2004 traffic is almost always the OAM DMA (see the note above), which
    -- has already been classified from its $4014 trigger. Counting it here
    -- without a state read keeps the watcher affordable: at 60 frames per
    -- second this is 256 fewer emu.getState() calls per frame.
    if (address & 7) == 4 then
      w.oamWrites = w.oamWrites + 1
      w.total = w.total + 1
      w.byReg[0x2004] = (w.byReg[0x2004] or 0) + 1
      return
    end
    local st = emu.getState()
    local sl = st["ppu.scanline"]
    local on = st["ppu.mask.backgroundEnabled"] or st["ppu.mask.spritesEnabled"]
    local class, reg = H.classifyPpuAccess(address, sl, on)
    w[class] = w[class] + 1
    w.total = w.total + 1
    w.lastScanline = sl
    w.byReg[reg] = (w.byReg[reg] or 0) + 1
    local pc = st["cpu.pc"]
    if pc >= nmiLo and pc < nmiHi then
      w.nmiWrites = w.nmiWrites + 1
    else
      w.mainWrites = w.mainWrites + 1
    end
    if class == "vblank" then
      if sl > w.maxVblankScanline then w.maxVblankScanline = sl end
      if sl < w.minVblankScanline then w.minVblankScanline = sl end
    end
    if (class == "raster-bad" or class == "prerender")
       and #w.samples < sampleLimit then
      w.samples[#w.samples + 1] = string.format(
        "%s $%04X=%02X sl=%d dot=%d pc=$%04X", class, address, value, sl,
        st["ppu.cycle"], pc)
    end
  end, emu.callbackType.write, 0x2000, 0x3FFF, emu.cpuType.nes, CPU)
  return w
end

-- ----------------------------------------------------------------- scheduling
-- Test scripts define `main()`; the harness drives it from the end-of-frame
-- event as a coroutine, so tests read as straight-line code.
function H.run(main, frameBudget)
  if type(SYM) ~= "table" or SYM.pad1 == nil then
    emit(S_LINE .. "FAIL the symbol prelude was missing")
    emit(S_EXIT .. tostring(H.E_NO_SYMBOLS))
    emu.stop(H.E_NO_SYMBOLS)
    return
  end
  if mode == nil then error("the script must call H.mode() before H.run()") end
  local co = coroutine.create(main)
  local budget = frameBudget or 200000
  H.meta("frame_budget", budget)
  emu.addEventCallback(function()
    if finished or coroutine.status(co) == "dead" then return end
    frameNow = frameNow + 1
    if frameNow > budget then
      H.log("FAIL frame budget of " .. budget .. " exhausted")
      failures = failures + 1
      H.finish(H.E_TIMEOUT)
      return
    end
    local ok, err = coroutine.resume(co)
    if not ok then
      H.log("FAIL lua error: " .. tostring(err))
      failures = failures + 1
      H.finish(H.E_LUA)
    elseif coroutine.status(co) == "dead" and not finished then
      H.finish(nil)
    end
  end, emu.eventType.endFrame)
end
