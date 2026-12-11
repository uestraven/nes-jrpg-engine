"""Negative control: scene initialization resets the party.

ASSIGNMENT 019 §6's second control, against §5's "Scene initialization must
not reset persistent party state."

This adds a `jsr party_init` to `load_scene` -- which is exactly the mistake
the rule exists to prevent, and exactly where a future author would be
tempted to put an initializer. `load_scene` runs on every scene change and
every map transition.

WHAT MUST FAIL: `EmulatedPartyPersistence`. The party reverts to the authored
two-member roster on the first transition, so every field check after it
disagrees -- and the probe's own `ptp_fail` climbs, because `ptp_verify`
expects four members with the known pattern.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `EmulatedPartyBounds` and `EmulatedPartyNumericBounds`. The accessor is
    untouched, so every bound still holds. A control that broke those as
    well would prove only that the suite notices a broken build.
  * `EmulatedPartyInitialization`. A NEW session is still initialized
    correctly -- the defect is that it is initialized again, later.
  * `HostPartyStateContract.test_scene_initialization_does_not_reset_party_state`
    must ALSO fail, and it is the cheap source-level version of the same
    check. Both halves being covered is deliberate: the host test catches it
    in a second, the emulated test proves the consequence.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/demo.s")
t = p.read_text()
a = """.proc load_scene"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """.proc load_scene
        ; DELIBERATELY ADDED: the initializer in the wrong place. Every
        ; scene change and every map transition now rebuilds the party from
        ; the authored roster, discarding the player's progress.
        jsr party_init"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: load_scene now resets persistent party "
      "state")
