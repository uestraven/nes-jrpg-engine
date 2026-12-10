"""Candidate C: the same four frames as B, thirty-two game frames apart.

Assignment 014 §10. Identical artwork and identical CHR banks to candidate B;
only the cadence differs, which halves how often the water moves.

THE WORST-CASE PER-FRAME COST IS UNCHANGED. The period changes how OFTEN the
animation path runs, never what it costs when it does -- so C is the cheapest
candidate on average and exactly as expensive as B at its worst.

    tools/isolated_build.sh <rev> <worktree> tools/candidate_water_c.py
"""
import collections
import json
import pathlib

p = pathlib.Path("assets/world/tilesets/village.json")
ts = json.loads(p.read_text(), object_pairs_hook=collections.OrderedDict)
anim = ts["animation"]
assert anim["period"] == 16, f"expected period 16, got {anim['period']}"
assert len(anim["frames"]) == 4, f"expected 4 frames, got {len(anim['frames'])}"
anim["period"] = 32
p.write_text(json.dumps(ts, indent=2) + "\n")
print("candidate: C -- 4 frames, period 32")
