"""Candidate A: two animation frames, sixteen game frames between changes.

Assignment 014 §10. Keeps frames 0 and 1 -- the original artwork and the
one-pixel drift -- and drops the two-pixel offset, so the water alternates
between two states. The gentlest of the three candidates.

    tools/isolated_build.sh <rev> <worktree> tools/candidate_water_a.py
"""
import collections
import json
import pathlib

p = pathlib.Path("assets/world/tilesets/village.json")
ts = json.loads(p.read_text(), object_pairs_hook=collections.OrderedDict)
anim = ts["animation"]
assert len(anim["frames"]) == 4, f"expected 4 frames, got {len(anim['frames'])}"
anim["frames"] = anim["frames"][:2]
anim["period"] = 16
p.write_text(json.dumps(ts, indent=2) + "\n")
print("candidate: A -- 2 frames, period 16")
