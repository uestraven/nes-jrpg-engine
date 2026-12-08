-- Native save persistence qualification, phase by phase.
--
-- Driven by tools/container/qualify.py, which runs the phases as SEPARATE
-- Mesen processes and carries the .sav file between them:
--
--   phase=write      write a save record through the ROM's own save path
--   phase=verify     a fresh process reads the record back
--   phase=untouched  a fresh process boots, plays, and never opens the save
--                    screen; the host then checks the .sav is byte-identical
--   phase=reset      a fresh process boots, is reset, and exits; the host
--                    checks the .sav is byte-identical (CLAUDE.md invariant 8)
--   phase=protect    the mapper's PRG-RAM write-protect bit and the safe bit
--                    scan
--   phase=destruct   the ROM's own destructive test, which erases everything
--
-- Execution mode: AUTHENTIC, in every phase. This is the one subject where
-- instrumented execution would be worthless: the test is whether the ROM's own
-- code persists data through the emulator's own battery-backed file. So
-- nothing here writes emulated memory -- no seeding of save RAM from Lua, no
-- save states, no injected sequence numbers. The harness's authentic-mode
-- guard enforces that. The save-RAM reporting channel is likewise NOT used:
-- using it here would overwrite the very bytes under test. Everything is
-- reported over stdout.
--
-- emu.reset() IS permitted in authentic mode, and is used by phase=reset: a
-- console reset is something a player can do, and the invariant being tested
-- is precisely that it must not disturb save memory.

local MENU_SAVEMEM = 7
local MENU_STATUS, MENU_GRAPHICS, MENU_STRESS = 0, 1, 9

-- Slot classification: 0 is VALID (see refresh_slots in savemem.s).
local CLASS_VALID = 0
local CLASS_NAMES = { [0] = "VALID", [1] = "BAD CKSUM", [2] = "NO RECORD",
                      [3] = "INCOMPLETE" }

local ACT_WRITE, ACT_SCAN, ACT_ERASE = 1, 2, 4
local SCAN_PASS, SCAN_FAIL = 1, 2

local function className(v)
  return CLASS_NAMES[v] or ("unknown(" .. tostring(v) .. ")")
end

local function seqOf(name)
  return H.u8(name) + H.u8(name, 1) * 256
end

local function reportSlots(tag)
  local a, b = H.u8("sm_a_class"), H.u8("sm_b_class")
  local sa, sb = seqOf("sm_seq_a"), seqOf("sm_seq_b")
  H.log("INFO " .. tag .. ": slot A " .. className(a) .. " seq " .. sa ..
        ", slot B " .. className(b) .. " seq " .. sb ..
        ", wp " .. H.u8("sm_wp") .. ", scan " .. H.u8("sm_scan"))
  H.meta(tag .. "_slot_a_class", a)
  H.meta(tag .. "_slot_b_class", b)
  H.meta(tag .. "_slot_a_seq", sa)
  H.meta(tag .. "_slot_b_seq", sb)
  H.meta(tag .. "_wp", H.u8("sm_wp"))
  return a, b, sa, sb
end

local function openSaveScreen()
  if not H.check(H.openMenuItem(MENU_SAVEMEM), "entered the save memory screen")
  then return false end
  H.wait(40)
  return true
end

-- Leave the screen and the menu in a settled state, so Mesen's clean exit
-- flushes save RAM with nothing in flight.
local function settle()
  H.check(H.backToMenu(), "returned to the menu before exit")
  H.wait(60)
end

-- ------------------------------------------------------------- phase: write
local function phaseWrite()
  if not openSaveScreen() then return end
  local a0, b0, sa0, sb0 = reportSlots("before")

  H.check(H.press("a"), "A requests the ROM to write the next save record")
  H.wait(40)
  local a1, b1, sa1, sb1 = reportSlots("after")

  H.checkEq(H.u8("sm_action"), ACT_WRITE, "the ROM reports it wrote a record")
  H.check(a1 == CLASS_VALID or b1 == CLASS_VALID,
          "at least one slot is VALID after the write (A " .. className(a1) ..
          ", B " .. className(b1) .. ")")
  local newest = math.max(a1 == CLASS_VALID and sa1 or 0,
                          b1 == CLASS_VALID and sb1 or 0)
  local oldest = math.max(a0 == CLASS_VALID and sa0 or 0,
                          b0 == CLASS_VALID and sb0 or 0)
  H.check(newest > oldest,
          "the sequence number advanced (" .. oldest .. " -> " .. newest .. ")")
  H.meta("written_seq", newest)
  H.log("INFO WROTE_SEQ=" .. newest)
  H.screenshot("save-after-write")
  settle()
end

-- ------------------------------------------------------------ phase: verify
local function phaseVerify()
  if not openSaveScreen() then return end
  local a, b, sa, sb = reportSlots("loaded")

  H.check(a == CLASS_VALID or b == CLASS_VALID,
          "a fresh emulator process finds a VALID record (A " .. className(a) ..
          ", B " .. className(b) .. ")")
  local newest = math.max(a == CLASS_VALID and sa or 0,
                          b == CLASS_VALID and sb or 0)
  H.meta("loaded_seq", newest)
  H.log("INFO LOADED_SEQ=" .. newest)
  if ARGS.expect_seq ~= nil then
    H.checkEq(newest, ARGS.expect_seq,
              "the sequence number written by the previous process survived")
  end
  H.check(H.screenHas("VALID"), "the screen shows a VALID slot")
  H.screenshot("save-after-reload")
  settle()
end

-- --------------------------------------------------------- phase: untouched
-- Boot, play, and never go near the save screen. The host compares the .sav
-- before and after: an unrelated screen must not write persistent memory.
local function phaseUntouched()
  H.checkEq(H.u8("app_state"), 0, "booted into the menu")
  for _, index in ipairs({ MENU_STATUS, MENU_GRAPHICS, MENU_STRESS }) do
    H.check(H.openMenuItem(index), "visited menu index " .. index)
    H.wait(150)
    H.check(H.backToMenu(), "left menu index " .. index)
  end
  H.check(not H.screenHas("SAVE MEMORY TEST") or H.u8("app_state") == 0,
          "the save screen was never entered")
  H.meta("untouched_frames", H.frame())
  settle()
end

-- ------------------------------------------------------------- phase: reset
-- CLAUDE.md invariant 8: a player's save survives power-on and reset, and boot
-- must never write $6000-$7FFF. A console reset is an authentic action.
local function phaseReset()
  H.checkEq(H.u8("app_state"), 0, "booted into the menu")
  H.wait(120)
  H.log("INFO issuing a console reset at frame " .. H.frame())
  emu.reset()
  H.wait(180)
  H.checkEq(H.u8("app_state"), 0, "booted back into the menu after the reset")
  H.check(H.screenHas("NES JRPG ENGINE"), "the menu is drawn after the reset")
  -- Read save memory through the CPU view, read-only, to show the record is
  -- still there as far as the ROM can see.
  H.check(openSaveScreen(), "opened the save screen after the reset")
  local a, b, sa, sb = reportSlots("after_reset")
  H.check(a == CLASS_VALID or b == CLASS_VALID,
          "the record is still VALID after a reset")
  if ARGS.expect_seq ~= nil then
    H.checkEq(math.max(a == CLASS_VALID and sa or 0,
                       b == CLASS_VALID and sb or 0),
              ARGS.expect_seq, "the sequence number survived the reset")
  end
  H.screenshot("save-after-reset")
  settle()
end

-- ----------------------------------------------------------- phase: protect
local function phaseProtect()
  if not openSaveScreen() then return end
  reportSlots("protect_before")

  -- The write-protect probe runs on screen entry. 0 means the mapper blocked
  -- the write; 1 means it did not. Either is a legitimate observation -- MMC3
  -- boards differ and many emulators ignore the bits -- so this records the
  -- answer rather than demanding one.
  local wp = H.u8("sm_wp")
  H.check(wp == 0 or wp == 1, "the write-protect probe produced a verdict")
  H.log("INFO WRITE_PROTECT=" .. wp .. " (" ..
        (wp == 0 and "the mapper blocked the protected write"
                 or "the mapper did NOT block the protected write") .. ")")
  H.meta("write_protect_honoured", wp == 0)

  -- Independent cross-check from outside the ROM, read-only: the ROM's own
  -- mapper shadow must say PRG RAM is enabled and write-protected ($A001 =
  -- $C0) whenever a save path is not running.
  local prot = H.u8("mmc3_ram_prot")
  H.log("INFO mmc3_ram_prot shadow = $" .. string.format("%02X", prot))
  H.meta("mmc3_ram_prot", string.format("%02X", prot))
  H.checkEq(prot, 0xC0,
            "the ROM leaves PRG RAM enabled and write-protected ($A001 = $C0)")

  H.check(H.press("select"), "SELECT runs the safe bit scan")
  H.wait(240)
  local scan = H.u8("sm_scan")
  H.checkEq(H.u8("sm_action"), ACT_SCAN, "the ROM reports it ran a bit scan")
  H.checkEq(scan, SCAN_PASS, "every byte of $6040-$7FFF held both test patterns")
  H.meta("bit_scan", scan == SCAN_PASS and "pass" or "fail")

  -- The scan restores every byte, so the record it scanned past must still be
  -- intact afterwards.
  local a, b = H.u8("sm_a_class"), H.u8("sm_b_class")
  H.check(a == CLASS_VALID or b == CLASS_VALID,
          "the bit scan left the existing record intact")
  H.screenshot("save-bit-scan")
  settle()
end

-- ---------------------------------------------------------- phase: destruct
-- The ROM's own destructive test, behind its SELECT+START confirmation gate.
-- Run last, against a throwaway .sav.
local function phaseDestruct()
  if not openSaveScreen() then return end
  reportSlots("destruct_before")

  -- SELECT and START must be held together to reach the confirmation page:
  -- the ROM reads that combination from pad1, not from pad1_new.
  H.holdMany({ "select", "start" }, 20)
  H.release(20)
  H.check(H.u8("sub_page") ~= 0,
          "SELECT+START opened the destructive-test confirmation")
  H.screenshot("save-confirm-page")

  H.check(H.press("a"), "A confirmed the destructive test")
  H.wait(600)
  H.log("INFO after the destructive test: action=" .. H.u8("sm_action") ..
        " scan=" .. H.u8("sm_scan"))
  H.meta("destruct_action", H.u8("sm_action"))
  H.meta("destruct_scan", H.u8("sm_scan"))
  H.checkEq(H.u8("sm_action"), ACT_ERASE,
            "the ROM reports it erased all of save memory")
  local a, b = H.u8("sm_a_class"), H.u8("sm_b_class")
  H.check(a ~= CLASS_VALID and b ~= CLASS_VALID,
          "both slots are gone after the erase (A " .. className(a) ..
          ", B " .. className(b) .. ")")
  H.screenshot("save-after-destruct")
  settle()
end

local PHASES = {
  write = phaseWrite, verify = phaseVerify, untouched = phaseUntouched,
  reset = phaseReset, protect = phaseProtect, destruct = phaseDestruct,
}

local function main()
  H.wait(30)
  local phase = ARGS.phase or "write"
  H.meta("phase", phase)
  local fn = PHASES[phase]
  if fn == nil then
    H.log("FAIL unknown phase: " .. tostring(phase))
    H.finish(H.E_ASSERT)
    return
  end
  H.log("-- save phase: " .. phase .. " --")
  fn()
  H.finish()
end

H.mode("authentic")
H.run(main, 30000)
