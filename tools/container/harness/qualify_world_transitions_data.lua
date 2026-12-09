-- GENERATED FILE -- do not edit.
-- Produced by tools/world_routes.py --lua.
--
-- Shortest walkable routes to every authored transition trigger, computed
-- by breadth-first search over the same collision classification the asset
-- compiler validates with. The Mesen transition qualification replays these
-- rather than carrying button sequences a map edit would silently invalidate.
WORLD_ROUTES = {
  { from_map = "village", to_map = "overworld", start = {8, 7}, trigger = {8, 13}, enter = {8, 15}, facing = "down", legs = {{"down", 6}} },
  { from_map = "overworld", to_map = "village", start = {8, 15}, trigger = {8, 14}, enter = {8, 9}, facing = "up", legs = {{"up", 1}} },
  { from_map = "village", to_map = "interior", start = {8, 9}, trigger = {4, 5}, enter = {6, 12}, facing = "up", legs = {{"up", 4}, {"left", 2}, {"down", 1}, {"left", 2}, {"up", 1}} },
  { from_map = "interior", to_map = "village", start = {6, 12}, trigger = {6, 13}, enter = {4, 6}, facing = "down", legs = {{"down", 1}} },
  { from_map = "village", to_map = "storeroom", start = {4, 6}, trigger = {11, 5}, enter = {7, 12}, facing = "up", legs = {{"right", 2}, {"up", 1}, {"right", 2}, {"down", 1}, {"right", 3}, {"up", 1}} },
  { from_map = "storeroom", to_map = "village", start = {7, 12}, trigger = {7, 13}, enter = {11, 6}, facing = "down", legs = {{"down", 1}} },
}
