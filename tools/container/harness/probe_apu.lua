-- Probe: what Mesen calls the APU channels, and where a channel's $4015
-- enable bit shows up in emu.getState().
--
--   python3 -I tools/container/run.py --script probe_apu.lua \
--       --mode authentic --out build/evidence
--
-- Execution mode: AUTHENTIC. Read-only; it plays a channel through the ROM's
-- own audio screen and then dumps state keys.
--
-- Why it exists. qualify_diag.lua asserts that Mesen's own APU state agrees
-- with the ROM's shadow of $4015, and the first version of that check guessed
-- the key names and failed on all five channels. The answer, measured
-- 2026-12-05 and recorded in docs/architecture/REFERENCE_EMULATOR.md:
--
--   * the pulse channels are square1 and square2, not pulse1 and pulse2;
--   * a channel's enable bit is its length counter's `enabled` flag, at
--     apu.<chan>.envelope.lengthCounter.enabled for the pulse and noise
--     channels and apu.triangle.lengthCounter.enabled for the triangle;
--   * there is no apu.dmc.*.enabled at all, so the DMC has to be qualified
--     from the registers the ROM programmed (sampleLength, sampleAddr).

local MENU_AUDIO = 3

local function main()
  H.wait(24)
  H.check(H.openMenuItem(MENU_AUDIO), "entered the audio screen")
  H.wait(10)
  H.check(H.press("a"), "started the selected channel")
  H.wait(30)

  local st = H.state()
  local keys = {}
  for k, v in pairs(st) do
    local key = tostring(k)
    -- The sprite and palette RAM arrays are hundreds of keys of no interest.
    if key:match("^apu%.") and not key:match("Ram%d") then
      keys[#keys + 1] = key .. "=" .. tostring(v)
    end
  end
  table.sort(keys)
  for _, s in ipairs(keys) do H.log("APU " .. s) end

  H.check(#keys > 0, "APU state keys were dumped")
  H.finish()
end

H.mode("authentic")
H.run(main, 2000)
