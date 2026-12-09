-- GENERATED FILE -- do not edit.
-- Produced by tools/gen_npc_itinerary.py from the authored maps.
--
-- Carries, for every map: its authored NPC count, each NPC's
-- behaviour classification, and a walkable chained route to the
-- next map. The Mesen NPC qualification replays these rather than
-- holding button sequences a map edit would silently invalidate.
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
    ["village"] = { name = "village", count = 4, beh = {["0"] = 0, ["1"] = 1, ["2"] = 2, ["3"] = 0} },
    ["overworld"] = { name = "overworld", count = 10, beh = {["0"] = 0, ["1"] = 2, ["2"] = 1, ["3"] = 0, ["4"] = 2, ["5"] = 1, ["6"] = 0, ["7"] = 2, ["8"] = 1, ["9"] = 0} },
    ["interior"] = { name = "interior", count = 2, beh = {["0"] = 0, ["1"] = 1} },
    ["palette_demo"] = { name = "palette_demo", count = 0, beh = {} },
    ["expanse"] = { name = "expanse", count = 0, beh = {} },
    ["storeroom"] = { name = "storeroom", count = 1, beh = {["0"] = 2} },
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
