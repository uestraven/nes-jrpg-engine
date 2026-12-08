-- Probe: can emu.setInput drive controller port 2?
--
--   python3 -I tools/container/run.py --script probe_pad2.lua \
--       --mode authentic --out build/evidence
--
-- Execution mode: AUTHENTIC. Controller input only.
--
-- Answer, measured against Mesen 2.1.1 on 2026-12-05: NO. For every port value
-- 0, 1, 2 and 3, the input reaches player 1 and emu.getInput(1) stays idle:
--
--   port=0  rom.pad1=$80 rom.pad2=$00  mesen.p0.a=true mesen.p1.a=false
--   port=1  rom.pad1=$80 rom.pad2=$00  mesen.p0.a=true mesen.p1.a=false
--   port=2  rom.pad1=$80 rom.pad2=$00  mesen.p0.a=true mesen.p1.a=false
--   port=3  rom.pad1=$80 rom.pad2=$00  mesen.p0.a=true mesen.p1.a=false
--
-- The second argument is therefore not an effective port selector in this
-- build. Mesen's own player-2 state never changes either, which is what rules
-- out the ROM as the cause.
--
-- Consequence: controller port 2 is not emulation-verified under Mesen. It is
-- verified in the purpose-built emulator and is on the physical checklist.
-- qualify_integration.lua asserts this limitation rather than assuming it, so
-- a Mesen that fixes it will make that check fail and the gap will be closed.

local MENU_CONTROLLER = 2

local port, requested = nil, {}
emu.addEventCallback(function()
  if port ~= nil then emu.setInput(requested, port) end
end, emu.eventType.inputPolled)

local function try(p)
  port = p
  requested = { a = true }
  H.wait(20)
  local p0, p1 = emu.getInput(0), emu.getInput(1)
  H.log(string.format(
    "INFO port=%s  rom.pad1=$%02X rom.pad2=$%02X  mesen.p0.a=%s mesen.p1.a=%s",
    tostring(p), H.u8("pad1"), H.u8("pad2"),
    tostring(p0 and p0.a), tostring(p1 and p1.a)))
  requested = {}
  H.wait(10)
  return (p1 and p1.a) == true
end

local function main()
  H.wait(24)
  -- The controller screen reads and displays both pads, so if port 2 worked
  -- anywhere it would show here.
  H.check(H.openMenuItem(MENU_CONTROLLER), "entered the controller screen")
  H.wait(20)

  local anyReachedPlayerTwo = false
  for _, p in ipairs({ 0, 1, 2, 3 }) do
    if try(p) then anyReachedPlayerTwo = true end
  end
  port = nil
  H.wait(10)

  H.checkEq(anyReachedPlayerTwo, false,
            "no port argument reaches player 2 in this Mesen build")
  H.checkEq(H.u8("pad1"), 0, "both pads are idle once input is released")
  H.checkEq(H.u8("pad2"), 0, "pad 2 was never driven")
  H.meta("pad2_drivable_under_mesen", false)
  H.finish()
end

H.mode("authentic")
H.run(main, 3000)
