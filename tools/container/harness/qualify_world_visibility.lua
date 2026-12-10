-- Diagnostic scene visibility, on an independent emulator, from ACTUAL VIDEO.
--
-- Assignment 013 §2 and §7. §7 asks for scene visibility to be qualified
-- "using synchronized runtime and rendered-frame evidence", and this is the
-- rendered-frame half: `emu.getScreenBuffer()` is what the PPU really put on
-- screen, which the Python emulator cannot see at all because it models PPU
-- memory and not video.
--
-- TWO EXPLANATIONS OF THE SAME BLACK SCREEN WERE WRONG, AND THIS HARNESS
-- EXISTS BECAUSE OF THE SECOND ONE.
--
-- The first was "load_scene writes dark palettes and the real ones have not
-- been applied yet". Palette RAM says otherwise: it holds the real
-- full-brightness values throughout, because a diagnostic selection never
-- calls fade_out and fade_colour at level 0 is the identity.
--
-- The second was "one frame with rendering ENABLED and a black screen",
-- captured as a 258-byte uniformly black PNG with ppu_mask = $1C. That $1C
-- came from the ppu_mask SHADOW. ppu_render_on tail-calls frame_begin, which
-- waits for vblank, writes PPUMASK directly from the shadow and only then
-- returns -- so the register follows the shadow by one vblank wait, and that
-- wait is INSIDE frame_begin, INSIDE load_scene. The window is sub-frame.
--
-- WHAT THIS CHECKS, and none of it needs a register accessor:
--
--   * the scene becomes visibly non-flat after a selection, and stays so;
--   * `demo_redraw` is ZERO while the screen is still flat -- which is the
--     observation defect stated as a positive claim rather than a caveat:
--     demo_redraw indicates a REQUESTED redraw, not a completed scene;
--   * the ppu_mask SHADOW reading $1C coincides with a flat screen for AT
--     MOST ONE sampled frame. More than one would mean the register really
--     did lag behind the shadow across a frame boundary, which is the
--     renderer defect that was claimed and is not there.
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
    H.selectMap()
    H.checkEq(H.u8("demo_map") ~= before, true,
              "visibility: pass " .. pass .. " changed the map")

    -- SAMPLE EVERY FRAME, pairing the runtime state with the rendered frame.
    -- A sample taken only at the end would miss the whole window, which is
    -- how this went unnoticed for four milestones.
    local flatFrames, shadowOnWhileFlat, redrawSetWhileFlat = 0, 0, 0
    local became = false
    for _ = 1, BLANK_LIMIT do
      local flat = screenIsFlat()
      local shadow = H.u8("ppu_mask")
      local redraw = H.u8("demo_redraw")
      if flat then
        flatFrames = flatFrames + 1
        if (shadow & RENDER_BITS) == RENDER_BITS then
          shadowOnWhileFlat = shadowOnWhileFlat + 1
        end
        if redraw ~= 0 then redrawSetWhileFlat = redrawSetWhileFlat + 1 end
      else
        became = true
        break
      end
      H.wait(1)
    end

    H.check(became, "visibility: pass " .. pass ..
                    " the scene became visible within " .. BLANK_LIMIT ..
                    " frames")
    H.log("visibility: pass " .. pass .. " blank for " .. flatFrames ..
          " frames; shadow claimed rendering on " .. shadowOnWhileFlat ..
          " of them; demo_redraw was set on " .. redrawSetWhileFlat)

    -- THE CLAIM, AS A BOUND. The shadow precedes the register by one vblank
    -- wait, so at frame granularity it can coincide with a flat screen at
    -- most once. Two or more would mean the register lagged across a frame
    -- boundary -- a real post-load black frame.
    H.check(shadowOnWhileFlat <= 1,
            "visibility: pass " .. pass .. " the ppu_mask SHADOW claimed " ..
            "rendering on " .. shadowOnWhileFlat .. " flat frames; more " ..
            "than one would mean the register really lagged a whole frame")

    -- `demo_redraw` IS A REQUEST FLAG. It is cleared at the top of
    -- load_scene, so it must read zero for essentially the whole blank. A
    -- nonzero reading here would mean a SECOND redraw was queued, which is
    -- what the sequential B-then-A gesture used to cause.
    H.checkEq(redrawSetWhileFlat, 0,
              "visibility: pass " .. pass .. " demo_redraw was set during " ..
              "the blank, which means a second scene load was queued")

    -- AND IT STAYS VISIBLE. A guard that only waited for the first
    -- non-flat frame could pass while the renderer dropped out again.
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
  end

  H.checkEq(H.u16("missed_count"), 0,
            "visibility: no frame deadline was missed")
  H.checkEq(H.u8("fade_level"), 0,
            "visibility: a diagnostic selection must not leave a fade part "
            .. "way through")
end

H.mode("authentic")
H.run(main)
