-- Reporting-transport qualification and diagnostic fault injection.
--
--   python3 -I tools/container/run.py --script transport_check.lua \
--       --mode instrumented --out build/evidence --keep-nvram <path>
--
-- Execution mode: INSTRUMENTED, and deliberately so. Everything here either
-- writes emulated memory or injects a fault, which authentic execution
-- forbids. The evidence this run produces is labelled instrumented and is NOT
-- interchangeable with the authentic runs: in particular it must never be
-- cited as evidence about save persistence, because it corrupts save memory on
-- purpose.
--
-- Two things are qualified.
--
-- 1. THE TRANSPORTS. The primary channel is stdout, via print, with a length
--    and a CRC-32 per payload. The supporting channel is cartridge save RAM,
--    which Mesen flushes to an 8,192-byte .sav on clean exit, giving 8,188
--    bytes of payload after the four-byte header. The same payload goes out
--    over both, so the host can compare them byte for byte, and an
--    over-capacity payload is offered to the save-RAM channel to show that it
--    reports the failure instead of silently truncating.
--
-- 2. THE DIAGNOSTICS' ABILITY TO FAIL. A save diagnostic that cannot report a
--    corrupt record is not a save diagnostic. Save memory is corrupted from
--    outside the ROM, in two different ways, and the ROM is required to
--    notice each one.

local MENU_SAVEMEM = 7
local CLASS_VALID, CLASS_CKSUM_BAD, CLASS_NO_RECORD = 0, 1, 2
local CLASS_NAMES = { [0] = "VALID", [1] = "BAD CKSUM", [2] = "NO RECORD",
                      [3] = "INCOMPLETE" }

-- Save record layout, from src/runtime/save.s: slot A starts at $6000 and the
-- four magic bytes come first. Addresses are taken from the symbol prelude so
-- they cannot drift from the build.
local function slotABase() return H.addr("save_slot_a") end

local function className(v) return CLASS_NAMES[v] or ("unknown " .. tostring(v)) end

-- A deterministic, incompressible-ish pattern, so a truncation or a dropped
-- line cannot accidentally still match.
local function pattern(n)
  local out = {}
  for i = 1, n do
    out[i] = string.char((i * 37 + (i // 251) * 11) % 256)
  end
  return table.concat(out)
end

local function reopenSaveScreen()
  H.check(H.recoverToMenu(), "back at the menu")
  H.check(H.openMenuItem(MENU_SAVEMEM), "opened the save memory screen")
  H.wait(40)
end

local function main()
  H.wait(30)
  H.checkEq(H.u8("app_state"), 0, "booted into the menu")

  -- ------------------------------------------------------------------------
  -- Part 1: the diagnostic must be able to fail.
  -- ------------------------------------------------------------------------
  H.log("-- fault injection: the save diagnostic must detect corruption --")

  -- Establish a good record first, through the ROM's own save path.
  H.check(H.openMenuItem(MENU_SAVEMEM), "opened the save memory screen")
  H.wait(40)
  H.check(H.press("a"), "wrote a save record through the ROM")
  H.wait(40)
  H.checkEq(H.u8("sm_a_class"), CLASS_VALID,
            "slot A is VALID before any fault is injected")
  local seqBefore = H.u8("sm_seq_a") + H.u8("sm_seq_a", 1) * 256
  H.meta("seq_before_fault", seqBefore)

  -- Fault 1: flip a payload byte so the checksum no longer matches, leaving
  -- the magic intact. The ROM must report BAD CKSUM, not NO RECORD, because
  -- distinguishing the two is the point of its classification.
  local base = slotABase()
  local victim = base + 16
  local original = emu.read(victim, emu.memType.nesMemory)
  H.log("INFO injecting a payload corruption at $" ..
        string.format("%04X", victim) .. " (was $" ..
        string.format("%02X", original) .. ")")
  -- PRG RAM is left write-protected by the ROM; the save-RAM memory view
  -- writes the battery-backed buffer directly and so is not subject to the
  -- mapper's protect bits. The offset within that view is the CPU address
  -- minus $6000.
  emu.write(victim - 0x6000, original ~ 0xFF, emu.memType.nesSaveRam)
  reopenSaveScreen()
  H.checkEq(H.u8("sm_a_class"), CLASS_CKSUM_BAD,
            "the ROM reports BAD CKSUM after a payload byte was flipped " ..
            "(got " .. className(H.u8("sm_a_class")) .. ")")
  H.check(H.screenHas("BAD CKSUM"), "the screen shows BAD CKSUM")
  H.screenshot("fault-bad-checksum")

  -- Fault 2: destroy the magic. The ROM must now report NO RECORD rather than
  -- a checksum failure.
  H.log("INFO injecting a magic-word corruption at $" ..
        string.format("%04X", base))
  for i = 0, 3 do
    emu.write(base - 0x6000 + i, 0x00, emu.memType.nesSaveRam)
  end
  reopenSaveScreen()
  H.checkEq(H.u8("sm_a_class"), CLASS_NO_RECORD,
            "the ROM reports NO RECORD after the magic word was destroyed " ..
            "(got " .. className(H.u8("sm_a_class")) .. ")")
  H.check(H.screenHas("NO RECORD"), "the screen shows NO RECORD")
  H.screenshot("fault-no-record")

  -- Fault 3: the positive control for the fault injector itself. Restore a
  -- fresh record through the ROM and confirm the diagnostic says VALID again,
  -- so "it reported a failure" cannot be because it always reports failures.
  H.check(H.press("a"), "wrote a fresh record after the faults")
  H.wait(40)
  H.check(H.u8("sm_a_class") == CLASS_VALID or H.u8("sm_b_class") == CLASS_VALID,
          "the diagnostic reports VALID again once a good record is written " ..
          "(A " .. className(H.u8("sm_a_class")) ..
          ", B " .. className(H.u8("sm_b_class")) .. ")")
  H.screenshot("fault-recovered")
  H.check(H.recoverToMenu(), "returned to the menu after fault injection")

  -- ------------------------------------------------------------------------
  -- Part 2: Cheats.DisableAllCheats, which authentic execution cannot test.
  -- ------------------------------------------------------------------------
  H.log("-- cheat engine --")
  --
  -- FINDING, measured 2026-12-06: Cheats.DisableAllCheats=true does NOT stop
  -- a cheat applied through emu.addCheat. The call is accepted and the patched
  -- byte changes. The setting evidently governs Mesen's cheat files and cheat
  -- database, not the scripting interface.
  --
  -- This is recorded as an assertion of what actually happens rather than
  -- quietly dropped, because the contract pins the setting and a reader is
  -- entitled to know what it does and does not buy. The real protections
  -- against a cheat perturbing a qualification run are:
  --
  --   1. no cheat file is shipped or mounted into the container, and
  --   2. authentic execution REPLACES emu.addCheat with a guard that fails the
  --      run -- see mode_guard_check.lua, which asserts exactly that.
  --
  -- So the project is protected, but not by this setting, and the contract now
  -- says so.
  local romAddr = 0xFFFC            -- the reset vector low byte, in a fixed bank
  local romBefore = emu.read(romAddr, emu.memType.nesMemory)
  local attempts = {
    function() return emu.addCheat(emu.cheatType.nesCustom, "FFFC:AA") end,
    function() return emu.addCheat("FFFC:AA") end,
    function() return emu.addCheat(0, "FFFC:AA") end,
  }
  local accepted = false
  for i, fn in ipairs(attempts) do
    local ok, err = pcall(fn)
    H.log("INFO addCheat attempt " .. i .. ": " ..
          (ok and "accepted" or ("rejected: " .. tostring(err))))
    if ok then accepted = true end
  end
  H.wait(20)
  local romAfter = emu.read(romAddr, emu.memType.nesMemory)
  H.meta("cheat_api_accepted", accepted)
  H.meta("cheat_changed_rom_byte", romAfter ~= romBefore)
  H.log(string.format(
    "INFO $%04X read $%02X before the cheat and $%02X after",
    romAddr, romBefore, romAfter))

  H.check(accepted,
          "emu.addCheat accepts a cheat even with Cheats.DisableAllCheats=true")
  H.check(romAfter ~= romBefore,
          "FINDING: the cheat TOOK EFFECT despite DisableAllCheats=true, so " ..
          "that setting does not protect against the scripting interface; " ..
          "shipping no cheat files and the authentic-mode guard on " ..
          "emu.addCheat are what do")

  -- Remove it again. A cheat left in place patches the reset vector for the
  -- rest of the process, and leaving instrumentation active past the point it
  -- was needed is how instrumented runs come to contaminate their own later
  -- observations.
  local cleared = pcall(emu.clearCheats)
  H.wait(20)
  local romCleared = emu.read(romAddr, emu.memType.nesMemory)
  H.check(cleared, "emu.clearCheats is available to undo the cheat")
  H.checkEq(romCleared, romBefore,
            "the cheat was removed and the ROM byte is back to $" ..
            string.format("%02X", romBefore))

  -- ------------------------------------------------------------------------
  -- Part 3: the transports.
  -- ------------------------------------------------------------------------
  H.log("-- reporting transports --")

  -- 3a. A full-capacity payload over both channels. The host compares the
  --     stdout blob with the bytes it reads out of the .sav.
  local full = pattern(H.CHANNEL_CAPACITY)
  H.meta("sram_capacity", H.CHANNEL_CAPACITY)
  H.blob("sram-payload", full)
  H.log("INFO stdout blob 'sram-payload' declares " .. #full ..
        " bytes, crc32 " .. string.format("%08X", H.crc32(full)))

  -- 3b. Failure detection: offer the channel more than it can hold and check
  --     it says so. Nothing is silently truncated -- the return value is
  --     false and the host sees the capacity in the metadata.
  local oversize = pattern(H.CHANNEL_CAPACITY + 812)
  local fitted = H.sramEcho(H.KIND_TEXT, oversize)
  H.checkEq(fitted, false,
            "the save-RAM channel reports failure for a payload of " ..
            #oversize .. " bytes against a capacity of " ..
            H.CHANNEL_CAPACITY)
  H.meta("oversize_offered", #oversize)

  -- 3c. Now write the payload that does fit, which is what the host will
  --     compare. This is the last write to save RAM in the run, so it is what
  --     Mesen flushes.
  local fitted2 = H.sramEcho(H.KIND_TEXT, full)
  H.checkEq(fitted2, true,
            "the save-RAM channel accepts a payload of exactly " ..
            H.CHANNEL_CAPACITY .. " bytes")

  -- 3d. Read the channel back through the emulator, so the agreement is
  --     checked inside the run as well as on the host.
  H.checkEq(H.sram(0), H.CHANNEL_MAGIC, "the channel header magic reads back")
  H.checkEq(H.sram(1), H.KIND_TEXT, "the channel header kind reads back")
  local declared = H.sram(2) * 256 + H.sram(3)
  H.checkEq(declared, H.CHANNEL_CAPACITY,
            "the channel header declares its payload length")
  local mismatches = 0
  for i = 1, #full do
    if H.sram(3 + i) ~= string.byte(full, i) then mismatches = mismatches + 1 end
  end
  H.checkEq(mismatches, 0,
            "every byte of the payload reads back from save RAM unchanged")

  -- 3e. A screenshot over stdout, for the size comparison that decides whether
  --     the save-RAM channel could ever carry one.
  local png = emu.takeScreenshot()
  H.log("INFO a menu screenshot is " .. #png .. " bytes; the save-RAM " ..
        "channel holds " .. H.CHANNEL_CAPACITY .. ". Screenshots of the " ..
        "diagnostic screens measured 987 to 6,499 bytes, so they fit, but " ..
        "there is no guarantee for an arbitrary frame -- which is why the " ..
        "primary channel is stdout, where there is no limit.")
  H.meta("menu_png_bytes", #png)
  H.check(#png > 0, "a screenshot was captured for the size comparison")

  H.meta("mutating_calls_note",
         "every mutating call in this run is counted and reported")
  H.finish()
end

H.mode("instrumented")
H.run(main, 20000)
