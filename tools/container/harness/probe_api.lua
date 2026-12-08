-- Capability probe for the Mesen 2.1.1 Lua sandbox.
--
--   python3 -I tools/container/run.py --script probe_api.lua \
--       --mode authentic --out build/evidence --keep-log
--
-- Execution mode: AUTHENTIC. The probe only reads: it enumerates tables,
-- queries state and takes one screenshot. It writes nothing to emulated
-- memory, and the harness's guard enforces that.
--
-- Purpose. The reporting transport and the whole instrumentation design depend
-- on exactly what the sandbox exposes. Rather than assume, this script
-- enumerates it and reports the answer over stdout, so the claims in
-- docs/architecture/REFERENCE_EMULATOR.md section 2 are reproducible rather
-- than remembered.
--
-- --keep-log matters here: the marker test below is settled by grepping the
-- captured stdout, so the raw log has to be preserved as evidence.
--
-- It also emits marker strings through every candidate host-side channel
-- (print, emu.log, io.write if it exists). The driver greps the captured
-- stdout for those markers, which is how "emu.log does not reach stdout" is
-- established as an observation rather than a belief.

local function typeOf(v)
  local t = type(v)
  if t == "function" then return "fn" end
  if t == "table" then return "tbl" end
  return t
end

local function keysOf(t)
  local ks = {}
  if type(t) ~= "table" then return ks end
  for k, v in pairs(t) do ks[#ks + 1] = tostring(k) .. ":" .. typeOf(v) end
  table.sort(ks)
  return ks
end

-- Markers for the host-side stdout grep. Emitted before anything else so a
-- later error cannot be mistaken for an absent channel.
local MARK = "MESENPROBE"
pcall(function() print(MARK .. "-PRINT") end)
pcall(function() emu.log(MARK .. "-EMULOG") end)
pcall(function() io.write(MARK .. "-IOWRITE\n") end)
pcall(function() io.stderr:write(MARK .. "-IOSTDERR\n") end)

local function main()
  H.wait(10)

  H.log("-- sandbox globals --")
  -- Deliberately does not spell the marker tokens out, so a grep of the
  -- captured stdout for a marker cannot match this script's own report.
  H.log("note: the print/emu.log/io.write channel markers are checked")
  H.log("      host-side by grepping the captured stdout.")
  H.log("_G: " .. table.concat(keysOf(_G), " "))

  for _, name in ipairs({ "io", "os", "package", "debug", "coroutine" }) do
    local v = rawget(_G, name)
    if v == nil then
      H.log(name .. ": ABSENT")
    else
      H.log(name .. " (" .. typeOf(v) .. "): " .. table.concat(keysOf(v), " "))
    end
  end

  for _, name in ipairs({ "require", "dofile", "loadfile", "load",
                          "loadstring", "print" }) do
    H.log(name .. ": " .. (rawget(_G, name) ~= nil and "present" or "ABSENT"))
  end

  H.log("-- emu --")
  H.log("emu: " .. table.concat(keysOf(emu), " "))

  -- Does any emu function look like it can write a file host-side? Record the
  -- candidates explicitly so the conclusion in the documentation is checkable.
  for _, name in ipairs({ "takeScreenshot", "saveSavestate", "loadSavestate",
                          "saveSavestateAsync", "getScreenBuffer",
                          "setScreenBuffer", "log", "displayMessage",
                          "getLogWindowLog", "getLabelAddress" }) do
    H.log("emu." .. name .. ": " ..
          (emu[name] ~= nil and typeOf(emu[name]) or "ABSENT"))
  end

  -- Screenshot size at the menu, which decides whether the save-RAM channel can
  -- carry one in a single run.
  local ok, png = pcall(emu.takeScreenshot)
  H.log("takeScreenshot: " .. (ok and ("ok, " .. #png .. " bytes, magic=" ..
        string.format("%02X%02X%02X%02X", string.byte(png, 1, 4)))
        or ("raised: " .. tostring(png))))

  -- Save-RAM view writability, which is the transport's only requirement. The
  -- channel write itself happens in H.finish; this records the memType ids so
  -- the host can tell a transport fault from a test failure.
  H.log("memType.nesSaveRam=" .. tostring(emu.memType.nesSaveRam) ..
        " nesMemory=" .. tostring(emu.memType.nesMemory) ..
        " nesPpuMemory=" .. tostring(emu.memType.nesPpuMemory))
  H.log("eventType: " .. table.concat(keysOf(emu.eventType), " "))

  H.check(true, "probe completed")
  H.finish()
end

H.mode("authentic")
H.run(main, 400)
