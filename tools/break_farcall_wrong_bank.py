"""Negative control: the far call switches to the wrong bank.

ASSIGNMENT 017 §8, second control. `far_call` takes its target from
`far_bank`; this adds one to it, so the call lands in bank 3 where the probe
expects bank 2. Bank 3 is unallocated and `$FF`-filled.

WHY THIS IS THE RIGHT SHAPE. §4 records that the valid bank range is **not**
checked at run time, deliberately -- a check would cost cycles on every call
to catch a programming error. This control is what stands in for that check:
it demonstrates that a wrong bank produces a wrong answer rather than silent
plausibility, and it is why the probe's bank-local table is a distinctive
pattern rather than zeroes.

WHAT MUST FAIL:
  * `tools/measure_farcall.py`, on the independent oracle: `probe_entry`
    would execute `$FF` filler rather than the probe, so the returned value
    cannot match `probe_table[...] EOR (Y EOR $5A)`;
  * `EmulatedBankedExecution.test_the_banked_routine_reads_its_own_banks_data`.

WHAT MUST STILL PASS:
  * `R6 after every far call returned` -- the restore is untouched, so the
    bank still comes back. **The two controls are independent and must fail
    different things**; a control that broke both would not distinguish a
    missing restore from a wrong target.
  * every test of the PRODUCTION ROM, which makes no far calls.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/farcall.s")
t = p.read_text()
a = """        lda far_bank
        jsr mmc3_set_prg_a"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        lda far_bank
        clc
        adc #1                  ; DELIBERATELY WRONG: one bank past the target
        jsr mmc3_set_prg_a"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: far_call switches to far_bank + 1")
