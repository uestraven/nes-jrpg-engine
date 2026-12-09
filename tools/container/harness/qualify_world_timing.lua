-- Production frame and timing budget qualification.
--
--   python3 -I tools/container/run.py --script qualify_world_timing.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 900
--
-- Execution mode: AUTHENTIC. A read-only PPU write watcher plus emu.getState().
--
-- Assignment 005 section 14 is explicit that the production runtime must NOT
-- simply inherit the diagnostic application's measured workload as its budget.
-- It does not: the two applications do different work per frame, and this
-- script measures the production one rather than assuming anything.
--
-- THE KEY DISTINCTION this measures is between
--
--   scene loading, which runs with rendering DISABLED and moves about a
--   kilobyte of VRAM -- legitimate at any scanline, and the only way to put a
--   whole scene up; and
--
--   steady state, which is what happens on a frame where nothing is being
--   loaded. With the player idle the camera does not move and nothing is
--   streamed, so steady state is nearly free, and the
--   headroom that leaves is the budget M1-C's scrolling and animation will
--   spend. Reporting that number is the point of this script.
--
-- The classifier, its six classes and its limitations are documented in
-- docs/architecture/REFERENCE_EMULATOR.md section 7. They are unchanged here:
-- reusing the qualified instrumentation is what section 14 asks for.

-- The PRODUCTION per-frame VRAM ceiling, re-derived by measurement for M1-C
-- (PRODUCTION_FRAME_TIMING.md section 4). NOT the diagnostic ROM's 96: that
-- figure was derived against a vertical blank with nothing in it, and this ROM
-- runs OAM DMA every frame.
local Q_BUDGET_BYTES = 84
local NTSC_VBLANK_CYCLES = 2273
local CYCLES_PER_IDLE_ITER = 14  -- wait_frame's spin loop, from FRAME_TIMING.md

local function measure(watch, label, frames)
  watch.reset()
  local m0 = H.u16("missed_count")
  H.wait(frames)
  H.log("PPU " .. label .. ": " .. watch.summary())
  H.log("PPU " .. label .. " by register: " .. watch.regSummary())
  for _, s in ipairs(watch.samples) do
    H.log("PPU " .. label .. " sample: " .. s)
  end
  H.meta("ppu_" .. label, watch.summary())
  H.meta("missed_" .. label, H.u16("missed_count") - m0)
  return watch
end

local function main()
  H.wait(40)

  local watch = H.watchPpuWrites({ samples = 24 })
  H.log("INFO attribution: " .. watch.attribute)

  -- ---------------------------------------------------------------- steady
  -- A frame on which nothing is loaded. This is the production runtime's
  -- actual per-frame cost, and the number section 14 asks for.
  H.log("-- steady state, player idle, no scene load --")
  local s = measure(watch, "steady", 300)
  H.checkEq(s["raster-bad"], 0,
            "steady state: no PPU access during active rendering over 300 frames")
  H.checkEq(s.prerender, 0,
            "steady state: no PPU access on the pre-render line")
  H.checkEq(H.u16("missed_count"), 0, "steady state: no missed frame deadline")

  local vram_per_frame = (s.byReg[0x2007] or 0) / 300
  local writes_per_frame = s.total / 300
  H.log(string.format(
    "INFO steady state: %.2f VRAM bytes/frame and %.2f PPU register writes/"
    .. "frame, against the %d-byte budget",
    vram_per_frame, writes_per_frame, Q_BUDGET_BYTES))
  H.meta("steady_vram_bytes_per_frame", string.format("%.2f", vram_per_frame))
  H.meta("steady_ppu_writes_per_frame", string.format("%.2f", writes_per_frame))
  H.check(vram_per_frame <= Q_BUDGET_BYTES,
          "steady-state VRAM traffic is within the " .. Q_BUDGET_BYTES ..
          "-byte budget")

  -- Per-frame fixed costs the NMI pays whatever the application does. Counted
  -- by register so the breakdown section 14 asks for is actual rather than
  -- derived from reading the source.
  local by = s.byReg
  H.log(string.format(
    "INFO per-frame NMI register writes: $2000 %.2f, $2001 %.2f, $2005 %.2f, "
    .. "$2006 %.2f, $2007 %.2f, OAM DMA bursts %.2f",
    (by[0x2000] or 0) / 300, (by[0x2001] or 0) / 300, (by[0x2005] or 0) / 300,
    (by[0x2006] or 0) / 300, (by[0x2007] or 0) / 300, s.oamBursts / 300))
  H.meta("steady_oam_dma_per_frame", string.format("%.2f", s.oamBursts / 300))

  -- OAM DMA IS THE M1-B COST, and it is the largest single per-frame charge
  -- the engine makes. $4014 halts the CPU for 513 or 514 cycles of a
  -- 2,273-cycle vertical blank -- about 23 per cent of it -- and the frame
  -- handler performs it FIRST for that reason. M1-A performed none: it drew no
  -- sprites, so the whole vblank was available to queued VRAM writes.
  --
  -- The burst is also why the raw PPU-write count per frame jumps from about 4
  -- to about 261: the watcher sees OAM DMA as 256 writes to $2004. Those are
  -- not VRAM traffic and do not count against the queue budget, which
  -- is why the two figures are reported separately rather than summed.
  local oamPerFrame = s.oamBursts / 300
  H.checkEq(math.floor(oamPerFrame + 0.5), 1,
            "exactly one OAM DMA per frame while the player is on screen")
  H.log(string.format(
    "INFO OAM DMA costs 513 or 514 CPU cycles of the %d-cycle vertical blank, "
    .. "about %.0f%% of it, and happens %.2f times a frame",
    NTSC_VBLANK_CYCLES, 513 / NTSC_VBLANK_CYCLES * 100, oamPerFrame))
  H.meta("oam_dma_cycles", 513)
  H.meta("oam_dma_percent_of_vblank",
         string.format("%.1f", 513 / NTSC_VBLANK_CYCLES * 100))

  local spareSteady = H.u8("spare_lo") + H.u8("spare_hi") * 256
  H.log(string.format(
    "INFO steady state: spare idle count %d, about %d CPU cycles of "
    .. "main-thread slack per frame at %d cycles per spin iteration",
    spareSteady, spareSteady * CYCLES_PER_IDLE_ITER, CYCLES_PER_IDLE_ITER))
  H.meta("steady_spare_idle", spareSteady)
  H.meta("steady_spare_cycles", spareSteady * CYCLES_PER_IDLE_ITER)
  H.check(spareSteady > 0,
          "the main thread has measurable slack in steady state (" ..
          spareSteady .. " spin iterations)")

  -- ------------------------------------------------------------ scene load
  -- A scene load runs in forced blank and moves far more than a vertical
  -- blank could carry. Every access must be classified `blanked`: that is what
  -- makes it legitimate, and a single `raster-bad` here would mean the engine
  -- wrote VRAM with rendering still on.
  H.log("-- scene load, forced blank --")
  watch.reset()
  H.check(H.selectMap(), "selector advanced, triggering a scene load")
  H.wait(30)
  H.log("PPU scene_load: " .. watch.summary())
  H.log("PPU scene_load by register: " .. watch.regSummary())
  H.meta("ppu_scene_load", watch.summary())

  H.check(watch.blanked > Q_BUDGET_BYTES,
          "a scene load legitimately writes " .. watch.blanked ..
          " accesses with rendering off, far beyond the " .. Q_BUDGET_BYTES ..
          "-byte vblank budget -- which is why it runs in forced blank")
  H.checkEq(watch["raster-bad"], 0,
            "scene load: nothing written during active rendering")
  H.checkEq(watch.prerender, 0,
            "scene load: nothing written on the pre-render line")

  local nt_bytes = watch.byReg[0x2007] or 0
  -- The arithmetic, stated so the measurement can disagree with it:
  --  1920  TWO nametables of 30 rows x 32 tiles
  --   128  TWO attribute tables
  --    16  four background palettes of four entries
  --     4  ONE sprite palette, added in M1-B for the player
  --  ----
  --  2068
  --
  -- M1-B's figure was 1044, for ONE nametable. M1-C's scene preparation fills
  -- BOTH, because horizontal mirroring stacks them into a 32x60 virtual map
  -- and the camera can be anywhere in it (NAMETABLE_MANAGEMENT.md section 5).
  -- This assertion caught the change rather than absorbing it, which is what
  -- it is for: the measured 2068 was correct and the expectation was stale.
  local expected = 2 * 960 + 2 * 64 + 16 + 4
  H.log("INFO one scene load writes " .. nt_bytes ..
        " bytes through $2007: 1920 nametable (both) + 128 attribute (both) " ..
        "+ 16 background palette + 4 sprite palette = " .. expected ..
        " expected")
  H.meta("scene_load_vram_bytes", nt_bytes)
  H.checkEq(nt_bytes, expected,
            "a scene load writes exactly the bytes the formats predict")

  -- --------------------------------------------------------- repeated loads
  -- Scene loads are the heaviest thing the engine does. Doing them back to
  -- back is the worst case for the frame scheduler, because each one disables
  -- NMI for its duration.
  H.log("-- repeated scene loads --")
  watch.reset()
  local m0 = H.u16("missed_count")
  for i = 1, 6 do
    H.selectMap()
    H.wait(20)
  end
  H.log("PPU repeated_loads: " .. watch.summary())
  H.meta("ppu_repeated_loads", watch.summary())
  H.checkEq(watch["raster-bad"], 0,
            "six consecutive scene loads: nothing during active rendering")
  H.log("INFO missed frames across six scene loads: " ..
        (H.u16("missed_count") - m0))
  H.meta("missed_repeated_loads", H.u16("missed_count") - m0)

  -- -------------------------------------------------------------- headroom
  -- Steady state here is an IDLE player, so it measures the floor, not the
  -- cost of scrolling. What a crossing frame actually costs was measured
  -- separately and is the binding constraint: PRODUCTION_FRAME_TIMING.md
  -- section 4.4a. Do not read the slack below as headroom for streaming --
  -- streaming is not running in this window.
  H.log("-- steady-state floor, player idle --")
  watch.reset()
  H.wait(200)
  local spareFinal = H.u8("spare_lo") + H.u8("spare_hi") * 256
  local vblankUsed = NTSC_VBLANK_CYCLES
  H.log(string.format(
    "INFO the NTSC vertical blank is %d CPU cycles. With the player IDLE no "
    .. "line is streamed, so none of the %d-byte queue budget is spent -- this "
    .. "is the floor and not a statement about scrolling. Measured separately, "
    .. "a streamed column peaks at 59 queue bytes and 70.7%% of the vertical "
    .. "blank, and the binding constraint is the MAIN THREAD's frame rather "
    .. "than the vertical blank at all.",
    vblankUsed, Q_BUDGET_BYTES))
  H.meta("vblank_cycles", vblankUsed)
  H.meta("queue_budget_bytes", Q_BUDGET_BYTES)
  H.meta("queue_bytes_used_steady", string.format("%.2f", vram_per_frame))
  H.meta("final_spare_idle", spareFinal)

  H.checkEq(H.u16("demo_errors"), 0, "no rejected engine operation")
  H.finish()
end

H.mode("authentic")
H.run(main, 30000)
