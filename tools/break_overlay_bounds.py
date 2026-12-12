"""Negative control 1: an overlay alias extends one byte past $05C1.

A STATIC CONTROL. Assignment 021-B §7 is explicit that these are a different
kind of evidence from a runtime control: "An expected named assertion failure
may be valid evidence for a static guard, but a generic build failure is not
evidence of runtime discrimination." So what must be observed is not a non-zero
exit from `make` -- it is ld65 or ca65 reporting THE NAMED ASSERTION:

    "bov_last is above the approved overlay range"

WHY A STATIC GUARD IS THE RIGHT ONE HERE. An alias one byte too long reaches
`ent_def[0]`, the entity table's first slot. At run time that is a plausible
entity definition index, not a crash, and the 021-A assessment recorded exactly
this class: a coordinate folded into an address cannot be validated afterwards.
Catching it at link time is the only place the answer is unambiguous.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/ram_world.s")
t = p.read_text()

a = "bov_last      = attr_stage_part + 16 - 1"
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, "bov_last      = attr_stage_part + 16", 1)

p.write_text(t)
print("negative control applied: bov_last now names $05C2, one byte past the "
      "approved range, which is ent_def[0]")
