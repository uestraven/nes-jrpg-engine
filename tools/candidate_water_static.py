"""Candidate build: the STATIC baseline. Assignment 014 §10.

Removes the tileset's `animation` block entirely, which makes
`load_water_animation` return None, `WATER_FRAMES` 0, `water_tick` and
`water_init` plain `rts`, and the CHR image byte-for-byte what it was before
M1-E. §4 requires this build preserved as a comparison and rollback baseline,
and it is produced by DELETION rather than by a switch so that "static" cannot
drift into "animation that happens to be disabled".

    tools/isolated_build.sh <rev> <worktree> tools/candidate_water_static.py
"""
import collections
import json
import pathlib

p = pathlib.Path("assets/world/tilesets/village.json")
ts = json.loads(p.read_text(), object_pairs_hook=collections.OrderedDict)
assert "animation" in ts, "the tileset has no animation block to remove"
del ts["animation"]
p.write_text(json.dumps(ts, indent=2) + "\n")
print("candidate: STATIC -- animation removed, original water graphics")
