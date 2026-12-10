-- Diagnostic scene visibility, on an independent emulator, from ACTUAL VIDEO.
--
-- Assignment 013 §2 and §7, corrected by Assignment 014 §1.
--
-- SAMPLING BEGINS AT THE GESTURE, AND THE FIRST VERSION OF THIS SCRIPT GOT
-- THAT WRONG. It called H.selectMap() and started looking afterwards -- but
-- that helper waits for demo_redraw to clear and then for pad1 to read clear,
-- and between them those consume most of the twenty-seven-frame forced-blank
-- interval. So the script never observed the blank it exists to characterise,
-- and would have reported a scene that was visible from the first sample.
-- H.selectMapPress performs only the gesture; this script owns every frame
-- after it. H.selectMap keeps its old behaviour for every other consumer.
--
-- TWO EXPLANATIONS OF THE SAME BLACK SCREEN WERE WRONG BEFORE THAT.
--
-- The first was "load_scene writes dark palettes and the real ones have not
-- been applied yet". Palette RAM says otherwise: it holds the real
-- full-brightness values throughout, because a diagnostic selection never
-- calls fade_out and fade_colour at level 0 is the identity.
--
-- The second was "one frame with rendering ENABLED and a black screen",
-- captured as a 258-byte uniformly black PNG with ppu_mask = $1C. That $1C
-- came from the ppu_mask SHADOW. ppu_render_on stores the shadow and
-- tail-calls frame_begin, which waits for vblank and then writes PPUMASK
-- ITSELF, DIRECTLY, on the main thread -- it is not an NMI publication; the
-- NMI publishes ppu_mask on every SUBSEQUENT frame. Either way that write is
-- inside frame_begin, inside load_scene, so the shadow leads the register by
-- one vblank wait and the window is SUB-FRAME.
--
-- WHAT THIS CHECKS, and none of it needs a register accessor:
--
--   * the forced-blank interval is ACTUALLY OBSERVED -- a run of flat frames
--     beginning at the gesture -- and is then followed by a visible
--     destination that stays visible;
--   * `demo_redraw` is ZERO across it, which is the observation defect as a
--     positive claim: demo_redraw indicates a REQUESTED redraw, never a
--     completed scene;
--   * the ppu_mask SHADOW reading $1C coincides with a flat screen for AT
--     MOST ONE sampled frame. More than one would mean the register really
--     lagged the shadow across a frame boundary, which is the renderer
--     defect that was claimed and is not there.
--
-- EXECUTION MODE: AUTHENTIC, and it has to be. The whole subject is what the
-- PPU really put on screen during an unmodified scene load, so a run that
-- injected state or loaded a save state would be measuring something the
-- player never sees. Nothing here writes emulated memory, adds a cheat or
-- loads a save state: it presses buttons and reads video. Its evidence
-- therefore lands in the authentic directory and may be cited as describing
-- unmodified gameplay.

local BLANK_LIMIT = 240      -- generous; the load measures about 27 frames
local HOLD_AFTER = 120       -- frames to watch once the scene is visible
local MIN_BLANK = 8          -- the interval must actually be OBSERVED

local function screenIsFlat()
  local buf = emu.getScreenBuffer()
  local first = buf[1]
  for i = 1, #buf, 16 do
    if buf[i] ~= first then return false end
  end
  return true
end

local function main()
  H.meta("subject", "diagnostic scene visibility, rendered-frame evidence")

  -- Let the boot scene settle, so the first thing measured is a SELECTION
  -- rather than power-on.
  for _ = 1, BLANK_LIMIT do
    if H.u8("demo_redraw") == 0 and not screenIsFlat() then break end
    H.wait(1)
  end
  H.check(not screenIsFlat(), "visibility: the boot scene is on screen")

  local RENDER_BITS = 0x18   -- PPUMASK background + sprite enables

  for pass = 1, 3 do
    local before = H.u8("demo_map")

    -- THE GESTURE, AND NOTHING AFTER IT.
    local pressed = H.selectMapPress()
    H.check(pressed,
            "visibility: pass " .. pass .. " the selector press was sampled")

    -- SAMPLE EVERY FRAME FROM HERE, pairing the rendered frame with the
    -- runtime state. The load does not begin until main_loop reaches it, so
    -- the first frame or two can still show the SOURCE scene; `blank` counts
    -- only frames that were actually flat.
    local blank, shadowOnWhileFlat, redrawSetWhileFlat = 0, 0, 0
    local sawBlank, became = false, false
    local mapChanged = false
    for _ = 1, BLANK_LIMIT do
      local flat = screenIsFlat()
      local shadow = H.u8("ppu_mask")
      local redraw = H.u8("demo_redraw")
      if H.u8("demo_map") ~= before then mapChanged = true end
      if flat then
        sawBlank = true
        blank = blank + 1
        if (shadow & RENDER_BITS) == RENDER_BITS then
          shadowOnWhileFlat = shadowOnWhileFlat + 1
        end
        if redraw ~= 0 then redrawSetWhileFlat = redrawSetWhileFlat + 1 end
      elseif sawBlank then
        became = true
        break
      end
      H.wait(1)
    end

    H.checkEq(mapChanged, true,
              "visibility: pass " .. pass .. " changed the map")

    -- THE FORCED-BLANK INTERVAL MUST BE OBSERVED, not merely assumed. A
    -- harness that sampled too late would see zero flat frames and report a
    -- scene that was visible all along -- which is what the previous version
    -- did.
    H.check(blank >= MIN_BLANK,
            "visibility: pass " .. pass .. " observed only " .. blank ..
            " flat frames; the forced-blank interval is about 27 frames, so " ..
            "fewer than " .. MIN_BLANK .. " means sampling started too late")

    H.check(became,
            "visibility: pass " .. pass .. " the destination became visible " ..
            "after the forced-blank interval")

    H.log("visibility: pass " .. pass .. " blank for " .. blank ..
          " observed frames; shadow claimed rendering on " ..
          shadowOnWhileFlat .. " of them; demo_redraw was set on " ..
          redrawSetWhileFlat)

    -- THE CLAIM, AS A BOUND. The shadow leads the register by one vblank
    -- wait, so at frame granularity it can coincide with a flat screen at
    -- most once. Two or more would mean the register lagged across a frame
    -- boundary -- a real post-load black frame.
    H.check(shadowOnWhileFlat <= 1,
            "visibility: pass " .. pass .. " the ppu_mask SHADOW claimed " ..
            "rendering on " .. shadowOnWhileFlat .. " flat frames; more " ..
            "than one would mean the register really lagged a whole frame")

    -- `demo_redraw` IS A REQUEST FLAG. It is cleared at the top of
    -- load_scene, so it must read zero across the blank. A nonzero reading
    -- would mean a SECOND redraw was queued, which is what the sequential
    -- B-then-A gesture used to cause.
    H.checkEq(redrawSetWhileFlat, 0,
              "visibility: pass " .. pass .. " demo_redraw was set during " ..
              "the blank, which means a second scene load was queued")

    -- AND IT STAYS VISIBLE. A guard that only waited for the first non-flat
    -- frame could pass while the renderer dropped out again.
    local lateFlat = 0
    for _ = 1, HOLD_AFTER do
      H.wait(1)
      if H.u8("demo_redraw") == 0 and screenIsFlat() then
        lateFlat = lateFlat + 1
      end
    end
    H.checkEq(lateFlat, 0,
              "visibility: pass " .. pass .. " showed " .. lateFlat ..
              " flat frames AFTER the scene was visible")

    -- Leave the pad clear for the next pass, exactly as H.selectMap does.
    H.selectMapPadClear()
  end

  H.checkEq(H.u16("missed_count"), 0,
            "visibility: no frame deadline was missed")
  H.checkEq(H.u8("fade_level"), 0,
            "visibility: a diagnostic selection must not leave a fade part "
            .. "way through")
end

H.mode("authentic")
H.run(main)
