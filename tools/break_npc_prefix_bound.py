"""Negative control: the entity loops bound by ent_count again.

Assignment 010 §7 -- "Ensure that active NPCs in higher-numbered slots are not
skipped when lower-numbered slots are freed."

Restores the PRE-M1-D.2 loop bound in both `ent_update_all` and
`ent_draw_all`: `cmp ent_count` instead of `cmp #ENT_MAX`. That was correct
only while spawning filled slots contiguously and nothing ever deactivated.
With the activation policy freeing slots, a population-count bound skips every
occupied slot above a hole -- the NPC stops being updated and stops being
drawn, so it freezes and then vanishes.

THIS CHANGES EFFECTIVE BEHAVIOUR on the bounded map, where holes genuinely
occur: `test_a_freed_slot_is_reused_and_higher_slots_keep_updating` observes
noncontiguous occupancy, and with this patch the entities above the hole lose
their ACTIVE handling.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/entity.s")
t = p.read_text()
a = """        cmp #ENT_MAX                ; the table, not the population
        bcc slot_loop"""
n = t.count(a)
assert n == 2, f"expected both loop bounds, found {n}"
b = """        cmp ent_count               ; DELIBERATELY WRONG: a prefix bound
        bcc slot_loop"""
p.write_text(t.replace(a, b))
print("negative control applied: both entity loops bound by ent_count")
