-- GENERATED FILE -- do not edit.
-- Produced by tools/gen_npc_itinerary.py from the authored maps.
--
-- Carries, for every map: its authored NPC count, each NPC's
-- behaviour classification, SOLIDITY and authored metatile, and a
-- walkable chained route to the next map. The Mesen NPC and
-- collision qualifications replay these rather than holding button
-- sequences a map edit would silently invalidate.
--
-- SOLIDITY IS CARRIED FROM THE AUTHORED JSON because the collision
-- qualification's whole subject is which NPCs obstruct. Asking the
-- ROM which of its entities are solid and then checking that those
-- were the ones that blocked would pass whatever the ROM did.
WORLD_NPC_PLAN = {
  ent_max = 8,
  bounded_map = "overworld",
  map_names = {
    ["0"] = "village",
    ["1"] = "overworld",
    ["2"] = "interior",
    ["3"] = "palette_demo",
    ["4"] = "expanse",
    ["5"] = "storeroom",
  },
  maps = {
    ["village"] = { name = "village", count = 5, solid_count = 4, beh = {["0"] = 0, ["1"] = 1, ["2"] = 2, ["3"] = 0, ["4"] = 1}, solid = {["0"] = true, ["1"] = true, ["2"] = true, ["3"] = true, ["4"] = false}, at = {["0"] = {3, 1}, ["1"] = {14, 5}, ["2"] = {7, 2}, ["3"] = {13, 13}, ["4"] = {9, 11}}, interact = {["0"] = 1, ["1"] = 2, ["2"] = 3, ["3"] = 4, ["4"] = 5} },
    ["overworld"] = { name = "overworld", count = 6, solid_count = 6, beh = {["0"] = 0, ["1"] = 2, ["2"] = 1, ["3"] = 0, ["4"] = 2, ["5"] = 1}, solid = {["0"] = true, ["1"] = true, ["2"] = true, ["3"] = true, ["4"] = true, ["5"] = true}, at = {["0"] = {2, 2}, ["1"] = {3, 27}, ["2"] = {13, 2}, ["3"] = {29, 14}, ["4"] = {8, 20}, ["5"] = {28, 3}}, interact = {["0"] = 30, ["1"] = 31, ["2"] = 0, ["3"] = 33, ["4"] = 34, ["5"] = 35} },
    ["interior"] = { name = "interior", count = 3, solid_count = 3, beh = {["0"] = 0, ["1"] = 1, ["2"] = 3}, solid = {["0"] = true, ["1"] = true, ["2"] = true}, at = {["0"] = {2, 2}, ["1"] = {9, 8}, ["2"] = {14, 3}}, interact = {["0"] = 5, ["1"] = 6, ["2"] = 6} },
    ["palette_demo"] = { name = "palette_demo", count = 0, solid_count = 0, beh = {}, solid = {}, at = {}, interact = {} },
    ["expanse"] = { name = "expanse", count = 0, solid_count = 0, beh = {}, solid = {}, at = {}, interact = {} },
    ["storeroom"] = { name = "storeroom", count = 1, solid_count = 1, beh = {["0"] = 2}, solid = {["0"] = true}, at = {["0"] = {3, 5}}, interact = {["0"] = 7} },
  },
  collision = {
    ["village"] = { solid = { npc = 0, at = {3, 1}, stand = {3, 0}, push = "down", path = {{8, 6}, {8, 5}, {8, 4}, {8, 3}, {8, 2}, {8, 1}, {8, 0}, {7, 0}, {6, 0}, {5, 0}, {4, 0}, {3, 0}}, escape = "left", escape_to = {2, 0} }, nonsolid = { npc = 4, at = {9, 11}, path = {{8, 8}, {8, 9}, {8, 10}, {8, 11}, {9, 11}} } },
    ["overworld"] = { solid = { npc = 0, at = {2, 2}, stand = {2, 3}, push = "up", path = {{8, 7}, {8, 6}, {8, 5}, {8, 4}, {8, 3}, {7, 3}, {6, 3}, {5, 3}, {4, 3}, {3, 3}, {2, 3}}, escape = "down", escape_to = {2, 4} } },
    ["interior"] = { solid = { npc = 0, at = {2, 2}, stand = {2, 1}, push = "down", path = {{4, 3}, {4, 2}, {4, 1}, {3, 1}, {2, 1}}, escape = "left", escape_to = {1, 1} } },
  },
  itinerary = {
    { from_map = "village", to_map = "overworld", watch_dir = "up", legs = {{"down", 6}} },
    { from_map = "overworld", to_map = "village", watch_dir = "down", legs = {{"up", 1}} },
    { from_map = "village", to_map = "interior", watch_dir = "down", legs = {{"up", 4}, {"left", 2}, {"down", 1}, {"left", 2}, {"up", 1}} },
    { from_map = "interior", to_map = "village", watch_dir = "up", legs = {{"down", 1}} },
    { from_map = "village", to_map = "storeroom", watch_dir = "down", legs = {{"right", 2}, {"up", 1}, {"right", 2}, {"down", 1}, {"right", 3}, {"up", 1}} },
    { from_map = "storeroom", to_map = "village", watch_dir = "up", legs = {{"down", 1}} },
  },
}
