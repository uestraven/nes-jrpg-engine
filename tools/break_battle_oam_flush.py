"""Negative control: the OAM flush before unblanking is removed.

ASSIGNMENT 020 §11's second control -- "stale OAM publication".

`battle_compose` parks every sprite and performs an immediate OAM DMA before
`ppu_render_on`. Without it the PPU's internal OAM still holds the
EXPLORATION frame's player and NPCs when rendering resumes, and they flash
for one frame over the battlefield.

**THIS IS THE DEFECT THE OWNER FOUND BY PLAYING IN M1-D.1**, on map
transitions, and that an entire round of automated qualification passed over
because the check sampled OAM one DMA too late. So the test that must fail
here is deliberately written to step to the exact instruction where rendering
resumes rather than to sample per frame.

WHAT MUST FAIL: `test_no_stale_sprite_survives_either_transition`.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * every other `EmulatedBattleEntryExit` test -- the scene still enters and
    exits correctly, which is why a per-frame sample missed this class of
    defect in the first place;
  * `EmulatedBattleCharacterRendering` -- by the time a composed frame has
    been published, OAM holds the battle's own sprites and all six cells of
    every member are correct. The flash is ONE frame.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = """        jsr ms_init
        OAM_DMA_NOW"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the park and the flush. The PPU's internal
        ; OAM still holds the exploration frame's sprites when rendering
        ; resumes, so they appear over the battlefield for one frame.
        """
p.write_text(t.replace(a, b, 1))
print("negative control applied: stale OAM is published on battle entry")
