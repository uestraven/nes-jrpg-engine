"""Negative control: the duplicate-instance guard is removed.

Assignment 010 §9 -- "Prevent duplicate active instances of one NPC."

`npc_activate` asks `npc_slot_of` whether the identity is already
instantiated and does nothing if it is. This removes that question, so every
pass of `npc_tick`'s acquire phase instantiates every eligible NPC again --
into a second slot, then a third, until the table is full. The same NPC then
has several sets of sprites, several movement decisions and several costs.

THIS CHANGES EFFECTIVE BEHAVIOUR: `test_no_identity_is_ever_instantiated_twice`
walks the bounded map for 1,400 frames and compares the identity list against
its own set, and the Mesen qualification makes the same check from the ROM.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/npc.s")
t = p.read_text()
a = """        jsr npc_slot_of
        bcc not_present
        clc                         ; present counts as success
        rts
not_present:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: no check for an existing instance, so an
        ; eligible NPC is instantiated again on every acquire pass.
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: duplicate instances are no longer prevented")
