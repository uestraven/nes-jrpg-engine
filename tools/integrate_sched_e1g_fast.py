"""022-E.1 §3 -- the ACCELERATED three-frame playback STRESS build.

Same integration, plus `CB_FAST_PLAYBACK`, which shortens the presentation's
playback from the accepted `BT_ANIM_FRAMES` (32) to three frames.

**RETIRED BY THE CORRECTIVE SUPPLEMENT.** The accelerated playback existed
only because `combat_pres.s` ran its own replacement timer. With the scheduler
adapted into the inherited `bt_anim_tick`, the playback length is
`BT_ANIM_FRAMES` and there is no second timer to shorten -- shortening the
inherited constant would change the approved animation itself, which is not
authorised.

The earlier accelerated measurements are RETAINED as historical stress
evidence under their own ROM identity; this script is kept so that record
remains reproducible and is NOT part of the corrected integration.

Runs with the throwaway worktree as its working directory.
"""
import pathlib
import runpy

HERE = pathlib.Path(__file__).resolve().parent
runpy.run_path(str(HERE / "integrate_sched_e1g.py"), run_name="__main__")

p = pathlib.Path("src/world/combat_adapt.s")
t = p.read_text()
a = '        .include "world.inc"\n'
assert t.count(a) == 1, f"include not found exactly once ({t.count(a)})"
t = t.replace(a, "CB_FAST_PLAYBACK = 1    ; STRESS BUILD: three-frame playback\n" + a, 1)
assert ".ifdef CB_FAST_PLAYBACK" in t, "the accelerated block is absent"
p.write_text(t)
print("stress build: CB_FAST_PLAYBACK defined; playback shortened to 3 frames")
