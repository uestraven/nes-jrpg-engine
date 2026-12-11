"""Negative control: the callee's return context is corrupted.

ASSIGNMENT 017 §8, third control. The ABI promises that A comes back from the
callee and that **C is preserved** through the restore sequence. `far_call`
achieves the first by stashing A in `far_retv` before the `pla` and the second
by using only carry-transparent instructions after the callee returns.

This removes the stash, so A is whatever `pla` left -- the outgoing bank
number -- and the callee's return value is lost. It is the "corrupted return
context" case: the call completes, the bank is restored correctly, and the
*answer* is wrong.

WHAT MUST FAIL:
  * `tools/measure_farcall.py`, on the independent oracle: every returned
    value becomes the outgoing bank number, 0;
  * `EmulatedBankedExecution.test_the_returned_value_survives_the_restore`.

WHAT MUST STILL PASS:
  * `R6 after every far call returned`, and the ROM's `probe_r6_bad` -- the
    restore itself is correct;
  * the ROM's carry check. `pla` and `lda` do not touch the carry, so C still
    survives. **That is deliberate**: this control corrupts the VALUE and not
    the FLAGS, so a test that conflated the two would pass it and be shown to
    be testing only one of the ABI's two promises.
  * every test of the PRODUCTION ROM, which makes no far calls.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/farcall.s")
t = p.read_text()
a = """        sta far_retv
        pla
        jsr mmc3_set_prg_a
        lda far_retv            ; Z and N now reflect the return value"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: `sta far_retv`. A is now whatever the
        ; restore sequence leaves, which is the outgoing bank number.
        pla
        jsr mmc3_set_prg_a"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: the callee's return value is no longer "
      "preserved across the restore")
