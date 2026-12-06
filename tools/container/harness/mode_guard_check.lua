-- Execution-mode isolation evidence.
--
--   python3 -I tools/container/run.py --script mode_guard_check.lua \
--       --mode authentic --expect-exit 95 --out build/evidence
--
-- This script declares AUTHENTIC execution and then deliberately calls a
-- forbidden entry point. It is REQUIRED to fail, with exit code 95
-- (H.E_MODE). A zero exit would mean the authentic-mode guard is decorative,
-- and every "nothing was written to emulated memory" claim in the other
-- scripts would rest on nothing but their own good intentions.
--
-- The driver is told to expect 95, so this item passes when the guard works
-- and fails when it does not -- which is the right way round.
--
-- It also demonstrates, before the violation, that the read-only operations an
-- authentic run depends on are NOT blocked: reading memory, reading state,
-- taking a screenshot and driving the controller all still work. A guard that
-- blocked those would be useless in a different way.

local function main()
  H.wait(24)

  -- 1. The operations authentic execution relies on must still work.
  H.log("-- what authentic execution is still allowed to do --")
  H.checkEq(H.u8("app_state"), 0, "emu.read works: the ROM is at the menu")
  H.check(H.state()["ppu.scanline"] ~= nil, "emu.getState works")
  H.check(#emu.takeScreenshot() > 0, "emu.takeScreenshot works")
  H.check(H.press("down"), "emu.setInput works: the controller reaches the ROM")
  H.check(H.gotoMenuItem(0), "menu navigation works")

  -- 2. Each forbidden entry point must have been replaced by the guard, which
  --    is observable without calling it: the function is no longer the one
  --    Mesen provided.
  H.log("-- the guard is installed --")
  for _, name in ipairs({ "write", "write16", "write32", "writeWord",
                          "setState", "addCheat", "loadSavestate",
                          "setScreenBuffer", "rewind", "step" }) do
    H.check(emu[name] ~= H.REAL[name],
            "emu." .. name .. " has been replaced by the authentic-mode guard")
  end

  -- 3. And emu.setInput must NOT have been replaced: driving the controller is
  --    the authentic path, so guarding it would defeat the purpose.
  H.check(emu.setInput == H.REAL.setInput,
          "emu.setInput is not guarded: controller input is the authentic path")

  -- 4. The save-RAM reporting transport must refuse to run. This matters most
  --    for the persistence tests: using save RAM to carry a report would
  --    overwrite the very bytes under test. H.sramEcho checks the mode itself
  --    rather than relying on the guard, because it holds the real emu.write.
  local echoed, err = pcall(H.sramEcho, H.KIND_TEXT, "should never be written")
  H.check(not echoed,
          "H.sramEcho refuses to use save RAM as a transport in authentic mode")
  H.log("INFO sramEcho refusal: " .. tostring(err))

  -- 5. And save memory is in fact untouched: the first four bytes of slot A
  --    are read back through the save-RAM view. The driver independently
  --    hashes the resulting .sav, which is the stronger check.
  local magic = {}
  for i = 0, 3 do magic[#magic + 1] = string.format("%02X", H.sram(i)) end
  H.log("INFO save RAM $6000-$6003 reads " .. table.concat(magic, " "))
  H.check(H.sram(0) ~= H.CHANNEL_MAGIC,
          "save RAM does not carry the reporting channel's magic byte")

  -- 4. Now break the rule on purpose. The guard logs the violation, finishes
  --    the report and stops the emulator with H.E_MODE (95). Nothing after
  --    this line runs.
  H.log("-- deliberate violation --")
  H.log("INFO about to call emu.write in authentic mode; the run must stop " ..
        "with exit 95 and this report must still reach the host")
  emu.write(0x0300, 0x5A, emu.memType.nesMemory)

  -- Unreachable if the guard works. If the guard were missing, this would
  -- report a failure, and the driver -- which expects 95 -- would fail the
  -- item either way.
  H.log("FAIL the guard did not stop emu.write in authentic mode")
  H.finish(H.E_ASSERT)
end

H.mode("authentic")
H.run(main, 2000)
