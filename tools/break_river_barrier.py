"""Negative control: the overworld river barrier is restored.

Assignment 013 §7 -- "Include a negative control that restores the original
river barrier and demonstrates that the accessibility checks detect the
regression."

This puts back exactly the eight metatiles M1-D.5 changed: `W~~W` at columns
14-17 on rows 14 and 15. That returns the overworld to the state it was in for
four milestones -- TWO connected components of 343 and 338 walkable metatiles,
with both entries in the western one -- and makes `o3` at (29,14) and `o5` at
(28,3) unreachable again.

WHAT MUST FAIL, and why each one is a different claim:

  * `HostWorldAccessibility.test_every_world_map_is_one_connected_component_
    from_its_entries` -- 343 walkable metatiles become unreachable.
  * `...test_every_authored_npc_is_approachable_through_the_connected_world`
    -- `o3` and `o5` lose every reachable approach tile.
  * `...test_the_river_crossing_is_what_connects_the_two_overworld_halves`
    -- the crossing tiles stop being walkable at all.
  * the emulated integrated-traversal and east-overworld interaction tests --
    the routes they walk cease to exist.

WHAT MUST STILL PASS, and this is the discriminating part: every check that
does not depend on the crossing. The attribute-cell test now examines river
tiles, which are uniformly palette 1, so it still passes -- correctly, because
the palette rule was never what the bridge was for. The compiler still accepts
the map, because its own validators only ask whether ESSENTIAL tiles stay
connected to the spawn, and they always did. A control that broke everything
would not show that the new tests are the ones carrying the new claim.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("assets/world/maps/overworld.json")
t = p.read_text()
a = '"################################"'
assert t.count(a) == 2, f"patch target not found exactly twice ({t.count(a)})"
b = '"##############W~~W##############"'
p.write_text(t.replace(a, b))
print("negative control applied: the river barrier is restored, the overworld "
      "is two components of 343 and 338 metatiles again")
