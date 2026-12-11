-- GENERATED FILE -- do not edit.
-- Produced by tools/gen_water_plan.py from the authored tileset.
--
-- Carries the animation's frame count, its cadence and the TILE
-- INDICES that are permitted to differ between animation banks.
-- The Mesen water qualification reads the mapped PPU pattern table
-- and requires every byte outside these tiles to be identical, so
-- the index list is what makes that check meaningful.
WATER_PLAN = {
  frames = 4,
  distinct_patterns = 3,
  period = 16,
  animated_tiles = { 8, 9, 10 },
  animated_names = { "water_a", "water_b", "water_edge" },
  banks = { 0, 8, 10, 12 },
}
