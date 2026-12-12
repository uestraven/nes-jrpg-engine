-- 021-C.1: is the extra `world-visibility` sample a rendered black frame, or
-- stale video paired with newer CPU state?
--
-- AN EXPERIMENT, NOT A QUALIFICATION ITEM. It answers one question for
-- assignment 021-C.1 §2 and §4 and is not registered in `qualify.py`.
--
-- EXECUTION MODE: AUTHENTIC. The selector gesture is pressed through the
-- controller and nothing is injected: no emulated memory is written, no cheat
-- added, no save state loaded. `emu.getState()` is a READ of emulator state,
-- which is what makes the central measurement possible at all.
--
-- WHY THE INHERITED ORACLE CANNOT SETTLE THIS. It pairs
-- `emu.getScreenBuffer()` -- the LAST COMPLETED frame -- with
-- `H.u8("ppu_mask")`, which is CPU state NOW. That pairing carries a built-in
-- one-frame skew, so "the shadow said rendering while the picture was flat"
-- can be true with nothing wrong at all. Its own header says the
-- shadow-to-register window is SUB-FRAME and that it "needs no register
-- accessor"; the failing check then infers from a count of two that "the
-- register really lagged a whole frame", which is a different claim.
--
-- `emu.getState()` exposes `ppu.mask.backgroundEnabled` and
-- `ppu.mask.spritesEnabled`, so the REGISTER is readable. This script records,
-- per sampled frame: the frame number Mesen reports, whether the completed
-- picture is flat, the `ppu_mask` SHADOW, and the ACTUAL register bits -- and
-- additionally samples the register at the START of each frame, which is what
-- decides whether the frame just completed was rendered or blanked.
--
-- THE DISCRIMINATION. A genuinely rendered black frame means the register had
-- rendering ENABLED for that frame's visible region and the result was still
-- flat. Stale video means the register was DISABLED while that frame was
-- drawn, and the shadow merely turned on afterwards.

H.mode("authentic")

local BLANK_LIMIT = 240
local RENDER_BITS = 0x18
local PASSES = 3

local function screenIsFlat()
  local buf = emu.getScreenBuffer()
  local first = buf[1]
  for i = 1, #buf, 16 do
    if buf[i] ~= first then return false end
  end
  return true
end

--: The PHYSICAL PPUMASK rendering bits, from the emulator's own PPU state.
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

local function frameNo()
  local st = emu.getState()
  return st["ppu.frameCount"] or st["ppu.frame"] or -1
end

H.run(function()
  H.meta("subject", "world-visibility: rendered black frame vs stale video")

  -- Prove the accessor exists before relying on it. `H.has` cannot be used
  -- for an emulator state key, so this is the equivalent guard.
  local probe = registerBits()
  H.check(probe ~= nil,
          "phase: the PPUMASK register is readable through emu.getState() "
          .. "(ppu.mask.backgroundEnabled / spritesEnabled)")
  H.log("INFO register bits at start: " .. tostring(probe)
        .. "; shadow " .. H.u8("ppu_mask") .. "; mesen frame "
        .. tostring(frameNo()))

  for _ = 1, BLANK_LIMIT do
    if H.u8("demo_redraw") == 0 and not screenIsFlat() then break end
    H.wait(1)
  end

  for pass = 1, PASSES do
    local before = H.u8("demo_map")
    H.selectMapPress()

    local rows = {}
    local sawBlank, became = false, false
    local shadowOnWhileFlat, regOnWhileFlat = 0, 0
    local flatIndices = {}
    local firstRenderedFrame = nil

    for i = 1, BLANK_LIMIT do
      -- THE REGISTER AS THE FRAME JUST COMPLETED. Sampled before anything
      -- else, so it describes the state the picture below was drawn under as
      -- closely as a frame-granular harness can.
      local regNow = registerBits()
      local flat = screenIsFlat()
      local shadow = H.u8("ppu_mask")
      local fno = frameNo()

      if flat then
        sawBlank = true
        if (shadow & RENDER_BITS) == RENDER_BITS then
          shadowOnWhileFlat = shadowOnWhileFlat + 1
          flatIndices[#flatIndices + 1] = i
          -- THE DECISIVE PAIR: register bits while the completed picture is
          -- flat. Rendering enabled AND flat is a real black frame.
          if regNow ~= nil and (regNow & RENDER_BITS) == RENDER_BITS then
            regOnWhileFlat = regOnWhileFlat + 1
          end
        end
        rows[#rows + 1] = string.format(
          "    sample %3d  mesen_frame %s  FLAT   shadow $%02X  register %s",
          i, tostring(fno), shadow,
          regNow == nil and "?" or string.format("$%02X", regNow))
      else
        if sawBlank then
          became = true
          firstRenderedFrame = fno
          rows[#rows + 1] = string.format(
            "    sample %3d  mesen_frame %s  PICTURE  shadow $%02X  "
            .. "register %s   <- first completed destination frame",
            i, tostring(fno), shadow,
            regNow == nil and "?" or string.format("$%02X", regNow))
          break
        end
        rows[#rows + 1] = string.format(
          "    sample %3d  mesen_frame %s  picture (pre-blank)  shadow $%02X",
          i, tostring(fno), shadow)
      end
      H.wait(1)
    end

    H.log("--- pass " .. pass .. " (map " .. before .. " -> "
          .. H.u8("demo_map") .. ")")
    for _, r in ipairs(rows) do H.log(r) end
    H.log("  shadow-on-while-flat samples: " .. shadowOnWhileFlat
          .. "  at sample indices " .. table.concat(flatIndices, ","))
    H.log("  REGISTER-on-while-flat samples: " .. regOnWhileFlat
          .. "   <- a non-zero value here would be a REAL rendered black "
          .. "frame")
    H.log("  first completed destination frame: "
          .. tostring(firstRenderedFrame))
    if #flatIndices == 2 then
      H.log("  the two observations are "
            .. ((flatIndices[2] - flatIndices[1]) == 1
                and "CONSECUTIVE samples" or "SEPARATE events, "
                    .. (flatIndices[2] - flatIndices[1]) .. " samples apart"))
    end

    -- MATCH THE INHERITED ORACLE'S PHASE EXACTLY. It watches HOLD_AFTER =
    -- 120 further frames after each pass before clearing the pad, and that
    -- hold is part of what decides where the next pass's samples fall. An
    -- experiment that skipped it measured a different phase and reported 1
    -- where the oracle reports 2 -- which would have answered a different
    -- question.
    local lateFlat = 0
    for _ = 1, 120 do
      H.wait(1)
      if H.u8("demo_redraw") == 0 and screenIsFlat() then
        lateFlat = lateFlat + 1
      end
    end
    H.log("  flat frames AFTER the scene was visible: " .. lateFlat)

    -- RELEASE THE PAD AND WAIT FOR IT TO READ CLEAR BEFORE THE NEXT PASS.
    -- `H.selectMapPress` performs only the gesture, and the sample loop
    -- breaks the instant the picture returns -- so without this the next
    -- press finds a stale `pad1` and the ROM never sees an edge. Observed:
    -- pass 2 reported "map 1 -> 1" and never became visible.
    H.selectMapPadClear()

    H.checkEq(became, true, "phase: pass " .. pass
              .. " the destination became visible")

    -- THE CLAIM THIS EXPERIMENT EXISTS TO TEST, on both builds.
    H.checkEq(regOnWhileFlat, 0,
              "phase: pass " .. pass .. " NO completed frame was flat while "
              .. "the PPUMASK REGISTER had rendering enabled -- i.e. no real "
              .. "rendered black frame")
  end
end)
