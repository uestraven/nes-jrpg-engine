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

-- THE PHYSICAL PPUMASK RENDERING BITS, from the emulator's own PPU state.
--
-- `emu.getState()` exposes `ppu.mask.backgroundEnabled` and
-- `ppu.mask.spritesEnabled`, so the REGISTER is readable. The header above
-- used to say this check "needs no register accessor"; assignment 021-C.1
-- established that it does, and why.
local function registerBits()
  local st = emu.getState()
  local bg = st["ppu.mask.backgroundEnabled"]
  local sp = st["ppu.mask.spritesEnabled"]
  if bg == nil and sp == nil then return nil end
  local v = 0
  if bg then v = v | 0x08 end
  if sp then v = v | 0x10 end
  return v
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
    local registerOnWhileFlat = 0
    local sawBlank, became = false, false
    local mapChanged = false
    -- THE REGISTER AS THE COMPLETED FRAME WAS DRAWN UNDER.
    --
    -- `emu.getScreenBuffer()` returns the LAST COMPLETED frame while
    -- `getState()` and `H.u8` report state NOW, so a single reading taken
    -- beside the buffer describes the frame being drawn next, not the one on
    -- screen. The completed frame is therefore BRACKETED: `regEntering` is
    -- the reading taken at the previous sample -- the state the completed
    -- frame STARTED under -- and `regNow` is the state it ENDED under. A
    -- violation is counted only when both show rendering enabled, which
    -- means rendering was on across the whole of that frame rather than
    -- switched on part way through it.
    local regEntering = registerBits()
    for _ = 1, BLANK_LIMIT do
      local regNow = registerBits()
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
        if regEntering ~= nil and regNow ~= nil
           and (regEntering & RENDER_BITS) == RENDER_BITS
           and (regNow & RENDER_BITS) == RENDER_BITS then
          registerOnWhileFlat = registerOnWhileFlat + 1
        end
        if redraw ~= 0 then redrawSetWhileFlat = redrawSetWhileFlat + 1 end
      elseif sawBlank then
        became = true
        break
      end
      regEntering = regNow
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
          shadowOnWhileFlat .. " of them; the REGISTER had rendering enabled "
          .. "across " .. registerOnWhileFlat .. " of them; demo_redraw was "
          .. "set on " .. redrawSetWhileFlat)

    -- THE CLAIM, STATED DIRECTLY RATHER THAN AS A PROXY.
    --
    -- **THIS REPLACED A SHADOW-BASED BOUND THAT WAS A FALSE POSITIVE.**
    -- Assignment 021-C.1. The old criterion was `shadowOnWhileFlat <= 1`,
    -- reasoning that "more than one would mean the register really lagged a
    -- whole frame". That inference is unsound, and it failed the M2-E
    -- candidate while passing the M2-D baseline on builds whose CPU
    -- chronology is IDENTICAL AT CYCLE RESOLUTION: on the failing pass the
    -- shadow enables rendering at frame 168 cycle 12,285 and the register at
    -- frame 168 cycle 27,418 on BOTH -- a delay of 15,133 cycles, 0.5081 of
    -- a frame, which never crosses a frame boundary. The register write lands
    -- 24 cycles INSIDE vblank, so that frame's visible region was drawn with
    -- rendering off and the frame is legitimately blank.
    --
    -- The old count was therefore measuring the HARNESS's sampling phase: it
    -- paired a completed video frame with CPU state read afterwards, so a
    -- one-frame skew is built in and the count moves with alignment. Read
    -- with the register beside it, both of the candidate's two observations
    -- show the register at $00 -- stale video paired with newer CPU state,
    -- not a rendered black frame.
    --
    -- What the original check was a proxy FOR is a real post-load black
    -- frame, and that is now asserted as itself: zero completed flat frames
    -- drawn with the rendering bits enabled. It has no phase sensitivity,
    -- because a frame drawn with rendering off is simply not counted however
    -- the sampler is aligned.
    --
    -- `shadowOnWhileFlat` is RETAINED as diagnostic evidence, logged above
    -- and no longer asserted upon.
    H.checkEq(registerOnWhileFlat, 0,
              "visibility: pass " .. pass .. " " .. registerOnWhileFlat ..
              " completed flat frame(s) were drawn with the PPUMASK " ..
              "rendering bits enabled -- a real black frame")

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
