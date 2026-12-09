-- Visual confirmation that the camera scrolls, and that the approved
-- presentation compromise is actually in force.
--
--   python3 -I tools/container/run.py --script qualify_scroll_visual.lua \
--       --mode authentic --rom-name jrpg-engine-demo --symbols world \
--       --out build/evidence --timeout 600
--
-- Execution mode: AUTHENTIC. Every movement is a controller press through the
-- harness's held-button model; nothing is written to emulated memory, and the
-- guard replaces the mutating entry points. This has to be authentic because
-- its evidence is screenshots of SCROLLING GAMEPLAY, and instrumented
-- evidence may never be cited as describing unmodified play --
-- REFERENCE_EMULATOR.md section 4.
local function main()
  H.wait(40)
  -- map 4 is the 64x60 streaming fixture: 16 screens
  for _ = 1, 4 do
    H.check(H.selectMap(), "advanced the map selector")
    H.wait(40)
  end
  H.checkEq(H.u8("demo_map"), 4, "selected the large streaming map")
  H.log("INFO map is " .. H.u8("map_width") .. "x" .. H.u8("map_height")
        .. " metatiles, cam_max (" .. H.u16("cam_max_x") .. ","
        .. H.u16("cam_max_y") .. ")")
  H.log("INFO mirroring $A000 = $" .. string.format("%02X", H.u8("mmc3_mirror"))
        .. " (01 = stacked, the approved arrangement)")
  H.log("INFO ppu_mask = $" .. string.format("%02X", H.u8("ppu_mask"))
        .. " (bit 1 clear = leftmost 8 background pixels blanked)")
  H.checkEq(H.u8("mmc3_mirror"), 1, "stacked nametables are selected")
  H.checkEq(H.u8("ppu_mask") & 0x02, 0,
            "the leftmost 8 background pixels are blanked")
  H.checkEq(H.u8("ppu_mask") & 0x04, 0x04,
            "sprites are NOT clipped at the left edge, so the player stays "
            .. "visible there")

  H.screenshot("scroll-00-start")
  local x0 = H.u16("cam_x")
  for i = 1, 8 do
    H.holdMany({ "right" }, 40)
    H.screenshot(string.format("scroll-%02d-right", i))
  end
  H.holdMany({}, 4)
  local x1 = H.u16("cam_x")
  H.check(x1 > x0, "the camera moved right: " .. x0 .. " -> " .. x1)

  for i = 1, 10 do
    H.holdMany({ "down" }, 40)
    H.screenshot(string.format("scroll-%02d-down", i))
  end
  -- the adversarial block and the far corner
  H.holdMany({ "right" }, 400)
  H.holdMany({ "down" }, 400)
  H.holdMany({}, 8)
  H.screenshot("scroll-corner-southeast")
  H.log("INFO southeast corner: cam (" .. H.u16("cam_x") .. ","
        .. H.u16("cam_y") .. ") clamped to (" .. H.u16("cam_max_x") .. ","
        .. H.u16("cam_max_y") .. ")")
  -- The Y clamp is reached; the X clamp is NOT, and that is the map rather
  -- than the camera: the river on columns 33-36 is crossable only at the two
  -- bridges, so a blind "hold right" does not get to the far edge. Camera
  -- clamping on both axes is asserted where the route is controlled, in
  -- tests/test_emulated_world.py's EmulatedCameraTracking.
  H.check(H.u16("cam_x") > 200,
          "the camera travelled east (" .. H.u16("cam_x") .. " of "
          .. H.u16("cam_max_x") .. "); the river blocks a blind route")
  H.checkEq(H.u16("cam_y"), H.u16("cam_max_y"), "camera clamped in y")
  H.holdMany({}, 4)
  H.log("INFO cam now (" .. H.u16("cam_x") .. "," .. H.u16("cam_y") ..
        ") scroll (" .. H.u8("scroll_x") .. "," .. H.u8("scroll_y") ..
        ") ctrl $" .. string.format("%02X", H.u8("ppu_ctrl")))
  H.meta("cam_x", H.u16("cam_x"))
  H.meta("cam_y", H.u16("cam_y"))
  H.meta("streamed_cols", H.u16("str_cols"))
  H.meta("streamed_rows", H.u16("str_rows"))
  H.meta("queue_overflows", H.u16("str_overflow"))
  H.checkEq(H.u16("str_overflow"), 0, "no VRAM update was ever refused")
  H.checkEq(H.u16("missed_count"), 0, "no missed frame deadline")
  H.finish()
end
H.mode("authentic")
H.run(main, 3000)
