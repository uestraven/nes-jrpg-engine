-- PPU access timing qualification, with positive and negative controls.
--
--   python3 -I tools/container/run.py --script qualify_timing.lua \
--       --mode authentic --out build/evidence --timeout 1200
--
-- Execution mode: AUTHENTIC. The instrumentation is a read-only Mesen write
-- callback plus emu.getState(); nothing is written to the emulated machine.
--
-- ---------------------------------------------------------------------------
-- What is measured, and why not the obvious rule
-- ---------------------------------------------------------------------------
-- The naive rule -- "a PPU register write outside vertical blank is a defect"
-- -- is wrong on real hardware in two directions:
--
--   * a write with rendering disabled is safe at any scanline, which is how
--     every forced-blank screen redraw in this ROM works; and
--   * $2000 and $2005 writes during active rendering are a legitimate
--     technique (mid-frame scroll splits), not a fault.
--
-- So every access is classified, and only the classes that actually corrupt
-- state count as violations. See H.classifyPpuAccess in harness.lua for the
-- classes and for Mesen's scanline numbering, which was measured rather than
-- assumed: the pre-render line is scanline -1.
--
-- ---------------------------------------------------------------------------
-- Controls
-- ---------------------------------------------------------------------------
-- The instrumentation is worth nothing unless it can be shown to fire on what
-- it is meant to catch and stay silent on what it is meant to allow.
--
--   Section A  drives the classifier directly with fabricated tuples and
--              asserts every verdict, in both directions.
--   Section B  the menu and the nine screens that must be clean: the positive
--              control on real ROM traffic.
--   Section C  a forced-blank screen redraw, which writes far more than the
--              vblank budget and must be reported as legitimate.
--   Section D  the frame timing screen, which is the project's deliberate
--              over-commit. It is the NEGATIVE control: real in-ROM traffic
--              that the instrumentation must flag. A detector that reports
--              nothing here would not be a detector.
--
-- ---------------------------------------------------------------------------
-- Limitations, stated because they bound what the numbers mean
-- ---------------------------------------------------------------------------
--   * Context attribution is by program counter range, so a routine the NMI
--     calls outside its own address range is attributed to the main thread.
--     Both counts are printed; neither is asserted on.
--   * OAM DMA is classified once per burst from its $4014 trigger, not per
--     $2004 write. A DMA that begins inside vertical blank but runs past its
--     end is therefore recorded by its start, not its finish.
--   * This is one emulator's model. It says nothing about a real PPU's
--     tolerance, and nothing about CPU/PPU alignment, which the reference
--     configuration pins to a fixed value on purpose.

local Q_BUDGET_BYTES = 96
local VRAM_STEP = 16

local MENU = { status = 0, graphics = 1, controller = 2, audio = 3,
               prgbank = 4, chrbank = 5, mirror = 6, savemem = 7,
               timing = 8, stress = 9 }

-- --------------------------------------------------- A. classifier controls
local CONTROLS = {
  -- { address, scanline, renderingOn, expected class, what it stands for }
  { 0x2007, 250, true,  "vblank",     "a VRAM write in vertical blank" },
  { 0x2006, 241, true,  "vblank",     "an address latch at the start of vblank" },
  { 0x2007, 260, true,  "vblank",     "a VRAM write on the last vblank scanline" },
  { 0x2007, 100, false, "blanked",    "a VRAM write during forced blank" },
  { 0x2006, 0,   false, "blanked",    "an address latch during forced blank" },
  { 0x2007, -1,  false, "blanked",    "a VRAM write at pre-render, rendering off" },
  { 0x2007, 240, true,  "postrender", "a VRAM write on the post-render line" },
  { 0x2007, -1,  true,  "prerender",  "a VRAM write on the pre-render line" },
  { 0x2006, -1,  true,  "prerender",  "an address latch on the pre-render line" },
  { 0x2005, 120, true,  "raster-ok",  "a mid-frame scroll split" },
  { 0x2000, 60,  true,  "raster-ok",  "a mid-frame control write" },
  { 0x2007, 120, true,  "raster-bad", "a VRAM write during active rendering" },
  { 0x2006, 1,   true,  "raster-bad", "an address latch during active rendering" },
  { 0x2004, 200, true,  "raster-bad", "an OAM write during active rendering" },
  { 0x2003, 50,  true,  "raster-bad", "an OAM address write during rendering" },
  { 0x2007, 239, true,  "raster-bad", "a VRAM write on the last visible line" },
  -- Mirrors: the PPU decodes $2000-$3FFF with a three-bit register select, so
  -- $3FFF must classify exactly as $2007 does.
  { 0x3FFF, 120, true,  "raster-bad", "a $2007 mirror during active rendering" },
  { 0x2FF5, 120, true,  "raster-ok",  "a $2005 mirror during active rendering" },
  { 0x3FFD, 250, true,  "vblank",     "a $2005 mirror in vertical blank" },
}

local function runControls()
  H.log("-- A. classifier controls --")
  local positives, negatives = 0, 0
  for _, c in ipairs(CONTROLS) do
    local address, scanline, on, want, what = c[1], c[2], c[3], c[4], c[5]
    local got, reg = H.classifyPpuAccess(address, scanline, on)
    H.checkEq(got, want, string.format(
      "control: %s ($%04X -> reg $%04X, sl %d, rendering %s)",
      what, address, reg, scanline, tostring(on)))
    if want == "raster-bad" or want == "prerender" then
      positives = positives + 1
    else
      negatives = negatives + 1
    end
  end
  H.check(positives >= 6, "controls: at least six violation cases asserted")
  H.check(negatives >= 8, "controls: at least eight legitimate cases asserted")
  H.meta("control_violations", positives)
  H.meta("control_legitimate", negatives)
end

-- -------------------------------------------------------------- measurement
local watch = nil

local function measure(label, frames)
  watch.reset()
  H.wait(frames)
  H.log("PPU " .. label .. ": " .. watch.summary())
  H.log("PPU " .. label .. " by register: " .. watch.regSummary())
  for _, s in ipairs(watch.samples) do
    H.log("PPU " .. label .. " sample: " .. s)
  end
  H.meta("ppu_" .. label, watch.summary())
  return watch
end

-- A screen is "clean" when nothing it does reaches the PPU at a moment that
-- would corrupt it, and when its steady-state VRAM traffic fits the budget.
local function qualifyCleanScreen(name, frames)
  local index = MENU[name]
  if not H.check(H.openMenuItem(index), "entered the " .. name .. " screen") then
    return
  end
  H.wait(40)   -- let the forced-blank redraw finish before measuring
  local w = measure(name, frames)
  H.checkEq(w["raster-bad"], 0,
            name .. ": no PPU access during active rendering over " ..
            frames .. " frames")
  H.checkEq(w.prerender, 0,
            name .. ": no PPU access on the pre-render line over " ..
            frames .. " frames")
  H.checkEq(w.oamBurstClass["raster-bad"], nil,
            name .. ": no OAM DMA started during active rendering")

  -- Steady-state VRAM bytes per frame, against the documented budget. $2007 is
  -- the data port, so its count is the byte count.
  local vramPerFrame = (w.byReg[0x2007] or 0) / frames
  H.log("INFO " .. name .. ": " .. string.format("%.2f", vramPerFrame) ..
        " VRAM bytes/frame, budget " .. Q_BUDGET_BYTES)
  H.meta("vram_per_frame_" .. name, string.format("%.2f", vramPerFrame))
  H.check(vramPerFrame <= Q_BUDGET_BYTES,
          name .. ": steady-state VRAM traffic of " ..
          string.format("%.2f", vramPerFrame) ..
          " bytes/frame is within the " .. Q_BUDGET_BYTES .. "-byte budget")

  if name == "controller" then
    H.hold("b", 75); H.release(4)
    for _ = 1, 60 do
      if H.u8("app_state") == 0 then break end
      H.wait(1)
    end
    H.check(H.u8("app_state") == 0, name .. ": returned to the menu")
  else
    H.check(H.backToMenu(), name .. ": returned to the menu")
  end
end

local function main()
  H.wait(24)
  runControls()

  watch = H.watchPpuWrites({ samples = 24 })
  H.log("INFO attribution: " .. watch.attribute)
  H.log("INFO callback semantics: the write callback runs for the CPU write "
        .. "itself, so emu.getState() reports the scanline and dot it landed "
        .. "on. Lua-originated writes do not fire it, so only ROM traffic is "
        .. "counted. OAM DMA is classified once from its $4014 trigger.")

  -- B. The menu, static.
  H.log("-- B. the menu, static --")
  local m = measure("menu", 180)
  H.checkEq(m["raster-bad"], 0, "menu: no PPU access during active rendering")
  H.checkEq(m.prerender, 0, "menu: no PPU access on the pre-render line")
  H.check(m.total > 0, "menu: the watcher actually saw PPU traffic")
  H.check(m.vblank > 0, "menu: vertical-blank accesses observed")
  H.check(m.maxVblankScanline <= H.VBLANK_LAST,
          "menu: every vblank access is at scanline " .. H.VBLANK_LAST ..
          " or earlier (max " .. m.maxVblankScanline .. ")")

  -- C. A forced-blank screen redraw: the positive control for "blanked" on
  -- real ROM traffic. The redraw writes far more than 96 bytes, legitimately.
  H.log("-- C. a forced-blank screen redraw --")
  watch.reset()
  H.check(H.openMenuItem(MENU.graphics), "entered the graphics screen")
  H.wait(30)
  H.log("PPU redraw: " .. watch.summary())
  H.log("PPU redraw by register: " .. watch.regSummary())
  H.meta("ppu_redraw", watch.summary())
  H.check(watch.blanked > Q_BUDGET_BYTES,
          "redraw: a forced-blank redraw legitimately writes more than the " ..
          "vblank budget (" .. watch.blanked .. " accesses with rendering off)")
  H.checkEq(watch["raster-bad"], 0, "redraw: no access during active rendering")
  H.check(H.backToMenu(), "returned to the menu from graphics")

  -- B continued. Every screen that is NOT the deliberate over-commit must be
  -- clean and within the budget.
  H.log("-- B2. every screen except the frame timing demonstration --")
  for _, name in ipairs({ "status", "graphics", "controller", "audio",
                          "prgbank", "chrbank", "mirror", "savemem",
                          "stress" }) do
    qualifyCleanScreen(name, 180)
  end

  -- D. The frame timing screen: the negative control. CLAUDE.md permits this
  -- one screen to exceed the budget on purpose, so here the instrumentation is
  -- required to NOTICE. A sweep finds the load at which it starts to.
  H.log("-- D. the frame timing screen: deliberate over-commit --")
  H.check(H.openMenuItem(MENU.timing), "entered the frame timing screen")
  H.wait(40)
  while H.u8("test_index") > 0 do
    if not H.press("left") then break end
  end

  local firstViolationBytes = nil
  local cleanAtZero = nil
  for step = 0, 8 do
    if H.u8("test_index") ~= step then break end
    local bytes = step * VRAM_STEP
    H.press("start")
    H.wait(40)
    local w = measure("timing_" .. bytes .. "B", 120)
    local bad = w["raster-bad"] + w.prerender
    H.log("INFO timing " .. bytes .. "B: " ..
          string.format("%.1f", (w.byReg[0x2007] or 0) / 120) ..
          " VRAM bytes/frame, " .. string.format("%.1f", bad / 120) ..
          " out-of-window accesses/frame, idle_min=" .. H.u16("idle_min") ..
          " missed=" .. H.u16("missed_count"))
    H.meta("timing_out_of_window_" .. bytes .. "B",
           string.format("%.2f", bad / 120))
    if step == 0 then cleanAtZero = bad end
    if bad > 0 and firstViolationBytes == nil then
      firstViolationBytes = bytes
    end
    if step < 8 and not H.press("right") then break end
  end

  H.checkEq(cleanAtZero, 0,
            "timing screen with no VRAM load: no out-of-window access")
  H.check(firstViolationBytes ~= nil,
          "the instrumentation detects the deliberate over-commit somewhere " ..
          "in the sweep (negative control)")
  if firstViolationBytes ~= nil then
    H.log("INFO the frame timing screen first overruns vertical blank at " ..
          firstViolationBytes .. " configured VRAM bytes/frame. The screen's " ..
          "own traffic is larger than its VRAM/FR figure, because the figure " ..
          "counts only the operator-selected load and not the sprite canvas, " ..
          "scroll and audio work the screen also performs each frame.")
    H.meta("timing_first_overrun_bytes", firstViolationBytes)
  end
  H.check(H.backToMenu(), "returned to the menu from the timing screen")

  -- F. Application frame deadline: the ROM's own missed-frame counter. Note
  -- that an overrun of the vblank window is NOT the same thing as a missed
  -- frame -- the update still completes, just too late -- which is why both
  -- are reported.
  H.log("-- E. application frame deadline --")
  H.meta("final_missed_count", H.u16("missed_count"))
  H.meta("final_frame_count", H.u16("frame_count"))
  H.log("INFO final frame_count=" .. H.u16("frame_count") ..
        " missed_count=" .. H.u16("missed_count"))

  H.finish()
end

H.mode("authentic")
H.run(main, 40000)
