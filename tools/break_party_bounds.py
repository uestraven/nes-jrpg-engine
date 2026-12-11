"""Negative control: the member-index bound is removed.

ASSIGNMENT 019 §6's first control, against §5's "Prevent invalid indices from
modifying adjacent memory."

`pty_resolve` is the ONE validation site for every field read and write.
This removes its slot bound and leaves the field bound in place, so exactly
one decision changes.

WHAT MUST FAIL: `EmulatedPartyBounds`'s out-of-range cases, and
`EmulatedPartyMemoryIsolation.test_an_out_of_range_write_changes_nothing_at_all`.
With the bound gone, slot 4 of `pty_hp_lo` IS slot 0 of `pty_hp_hi` -- a
different field of the same member, with no fault and a value that looks
entirely plausible. A slot of 20 leaves the party block altogether.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `test_every_valid_slot_and_field_is_accepted` and
    `test_the_last_slot_and_the_last_field_are_accepted`. Every legal access
    was legal before and after, so this control cannot be mistaken for one
    that merely broke the accessor.
  * `test_an_invalid_field_id_is_refused`. The FIELD bound lives in the same
    routine and is untouched -- which is the point: each control names one
    decision.
  * every authentic test, because the probe's four deliberate out-of-range
    calls are the only invalid requests the ROM makes, and three of those
    four are field-id and value cases.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/party.s")
t = p.read_text()
a = """.proc pty_resolve
        cpx #PTY_MAX
        bcs bad                     ; the member index
        cmp #PF_COUNT"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """.proc pty_resolve
        ; DELIBERATELY REMOVED: the member-index bound. An out-of-range slot
        ; now indexes past its array into the next field's -- the 019 §5
        ; hazard, uncovered.
        cmp #PF_COUNT"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: pty_resolve no longer bounds the member "
      "index")
