"""Negative control 3: the battle claims the overlay before the exploration
fade-out has finished.

`ovp_init` is moved ABOVE `jsr fade_out` in `battle_enter`, so the battle side
writes the overlay while exploration still owns it -- §4.4 phase 2, where the
approved contract says exploration retains ownership through the fade.

§7's MANDATORY CLARIFICATION APPLIES HERE: "Control 3 must detect the
ownership violation directly. The exploration fade may not read the overlay, so
visual corruption alone is insufficient."

That is measured, not assumed. `qualify_overlay_ownership.py` on the correct
build records ZERO accesses of any kind during the exploration fade-out phase,
because `fade_apply` reads the map's palettes and never touches the attribute
machinery. So:

WHAT MUST FAIL: the ownership oracle, which classifies the access by phase and
side and reports PREMATURE ACQUISITION.

WHAT MUST STILL PASS: every visual and memory-isolation check. The fade looks
right, the restored scene is correct, and the party is intact -- the violation
has no observable consequence on this build at all. A control whose only
evidence was corruption would report this defect as absent.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()

hook = """        .ifdef ::OVERLAY_PROBE
        ; IMPORTED HERE, NOT DECLARED IN world.inc. The shared include is
        ; production source and must not name test-only symbols.
        .import ovp_init
        jsr ovp_init
        .endif

"""
assert t.count(hook) == 1, f"hook not found exactly once ({t.count(hook)})"
t = t.replace(hook, "", 1)

fade = """        jsr fade_out

        jsr battle_init_state"""
assert t.count(fade) == 1, f"fade target not found exactly once ({t.count(fade)})"
t = t.replace(fade, """        ; DEFECT: the battle claims the overlay BEFORE the exploration
        ; fade-out, while exploration still owns it.
        .ifdef ::OVERLAY_PROBE
        .import ovp_init
        jsr ovp_init
        .endif
        jsr fade_out

        jsr battle_init_state""", 1)

p.write_text(t)
print("negative control applied: the battle side writes the overlay before "
      "fade_out, while exploration still owns it")
