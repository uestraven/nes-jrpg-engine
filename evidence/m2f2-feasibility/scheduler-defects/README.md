# M2-F.2 E.1-G — the four defects found building the scheduler prototype

Retained under 022-E.1 interim disposition §1, which requires the **original
failing experiments and the corrected results** be preserved for each.

Two of the four were defects in the prototype, one was a defect in a fixture,
and one was a defect in the *measurement method*. They are kept together
because the lesson is the same in all four cases: every one of them produced
output that looked like a result.

---

## 1. The state stand-ins overlapped the code image

**Control:** `tools/break_sched_state_overlap.py` — DISCRIMINATING, no
must-pass half (it stops execution).

The prototype links into RAM at `$0200` and its image reaches `$0615`. The
overlay and BSS stand-ins were placed at `$0600`, so `init_one` ran off its own
end into `cb_flags` — which the driver fills with combatant flag bytes.

Original failure, verification CPU:

```
nesemu.cpu.IllegalOpcode: undocumented opcode $07 at $0605
```

with the instruction trace showing the fall-through:

```
$05EA init_one
$05EC  $05EF  $05F1  $05F2  $05F4  $05F8  $05FA  $05FE  $05FF
$0601  $0603  $0605   <- cb_flags + 5
```

**Corrected:** stand-ins moved to `$0A00`+, above the image.

**Why it is retained:** a RAM-linked prototype has **one segment**. There is no
segment boundary for `ld65` to check and no `MEMORY` region to overlap, so
nothing but arithmetic separates a stand-in from the code. The production
engine has the opposite protection and this hazard does not arise there — which
is precisely why it was not anticipated.

---

## 2. The per-invocation budget lived in `tmp2`, which the generator clobbers

**Control:** `tools/break_sched_budget_in_scratch.py` — DISCRIMINATING, with
`scheduler_drive.py` still passing.

`do_roll` counted its two-combatant allowance down in `tmp2`. The RNG owns
`tmp0`–`tmp3` and clobbers all four on its first instruction, so the counter
was reset on every sample and `bne next` never terminated on the budget.

Original observation — the stage advances in **one** invocation where four were
intended, and the instruction count gives it away:

```
  0  $00 -> $10  C=1  instr=243
  1  $10 -> $20  C=1  instr=2787      <- all eight sampled in one crossing
  2  $20 -> $30  C=1  instr=551
```

against the corrected build:

```
  0  $00 -> $10  C=1  instr=243
  1  $10 -> $12  C=1  instr=667       <- two combatants
  2  $12 -> $14  C=1  instr=583
  3  $14 -> $16  C=1  instr=787
  4  $16 -> $18  C=1  instr=783
  5  $18 -> $20  C=1  instr=19
```

**Corrected:** `roll_left = cmb_a + 5`, an overlay byte, not scratch.

**Why it is retained:** **nothing functional broke.** The round still ran, the
order was still correct, every slot still acted exactly once. Only the
per-invocation bound disappeared — the single figure the whole frame budget
rests on — and the control reproduces exactly that asymmetry: it fails
`scheduler_budget.py` and leaves `scheduler_drive.py` passing. This is the
third occurrence of the scratch-across-a-call hazard in this project and the
second inside this prototype.

---

## 3. An anonymous label escaped its `.proc`

**Control:** `tools/break_sched_anonymous_label.py` — DISCRIMINATING, with
`scheduler_budget.py` still passing.

The dispatcher ended with one more `bne :+` than it had `:` labels:

```
:       cmp #ST_SORT
        bne :+          <- no further ':' in this .proc
        jmp do_sort
        ; stage 3
        jmp do_select
```

ca65's anonymous labels are **file-scoped**, so that branch resolved to the
next `:` anywhere later in the file — inside `do_init`. It assembled with no
diagnostic.

Original observation — every stage-3 invocation restarts the round, and
`cb_order` is back to sentinels after an invocation that should only have
consumed and selected:

```
  2  $20 -> $30  C=1  order=[4, 0, 1, 2, 5, 6, 3, 7]
  3  $30 -> $10  C=1  order=[255, 255, 255, 255, 255, 255, 255, 255]
  4  $10 -> $20  C=1  order=[255, 255, 255, 255, 255, 255, 255, 255]
```

**40 invocations, 0 reaching ACTIVE.**

**Corrected:** named labels, one per arm, with the reason at the site.

**Why it is retained:** recorded as an engineering convention in `CLAUDE.md`.
The assembler cannot follow the control flow either, so this is not a
readability preference.

---

## 4. The unclaimed-completion fixture sampled a self-claimed enemy

**Control:** `tools/break_sched_enemy_claim_fixture.py` — DISCRIMINATING, with
`scheduler_budget.py` still passing.

**This one was a defect in a test, and it reported a correct implementation as
broken.** The first entry of the acting order is slot 4, an enemy, and the
scheduler self-claims an enemy placeholder by design — so `anm_subject`
already equalled `act_actor` and "no claim" was unreachable at that actor.

Original output:

```
     completion before the claim rejected: False
  RESULTS
    !! an unclaimed completion consumed a turn
```

**Corrected:** the fixture drives to a **party** actor and asserts
`anm_subject == $FF` before testing, so the precondition it depends on cannot
be silently absent.

**Why it is retained:** a false failure is only easier to notice than a false
pass because somebody then goes looking for a bug that is not there. The
control reproduces the false failure.

---

## 5. Not a defect in the prototype — a defect in the measurement

Recorded here because it would otherwise be invisible: the **first calculated
bound in `scheduler_budget.py` was measured on a stubbed generator.**

The programmable stub is 20 cycles; the real `xorshift32_c` is 288. So the
engineered maximum-retry invocation measured **1,382 cycles against the
functional sweep's sampled 2,853** — an "upper bound" *below* the thing it was
meant to bound. The script's own guard caught it:

```
    !! the engineered maximum 1382 is BELOW the sampled 2,853
       -- the engineering does not cover the sample
```

**Corrected:** the stub and the generator differ in cost only and the draw
count is known exactly, so a stubbed invocation converts exactly —
`real = stubbed + draws × (generator − stub)` — giving **4,062 cycles**. The
conversion is labelled a composition, because it is one.

---

## 6. And one control that reported DISCRIMINATING while verifying nothing

The first sweep copied the prototype tree without `tools/nesemu`, so every
script died with `ModuleNotFoundError` — and the driver read four non-zero
exits as four working controls. Three of them reported `FAILED FOR THE WRONG
REASON` because they had an expected-text check; **`overlap` reported
`DISCRIMINATING` because its expectation was empty.**

Two corrections, both now permanent in the driver: a control may not be
constructed with an empty expectation (`assert expect`), and the sweep runs an
**unpatched baseline** first, because without one no failure can be attributed
to a patch.


---

## 7. Two pieces of committed planning evidence disagreed with their own scripts

Found while checking whether adding `.export rng_state` had perturbed a
measurement. It had not — the figure differed with the export *and* without
it — and checking which of the two numbers was the artifact, rather than
assuming the new change caused the difference, turned a false alarm into two
real findings:

* **`rng_cycles.txt` said `range_reject` is 45 bytes; `HEAD`'s own source
  produces 46.** Never regenerated after `3105d7e` rewrote the range mapper
  with the unconditional-acceptance path, which added the byte. **Regenerated**
  — the one-line figure is the complete diff, and `rng_period.txt` and
  `rng_quality.txt` reproduce byte-identically.
* **`range_verify.txt` preserves a wrong sentence plus an appended correction
  block, while its script now prints the corrected text inline.** **Deliberately
  NOT regenerated**: the committed file is the §1 preservation and regenerating
  it would silently delete the preserved error. It is therefore **not
  byte-reproducible from its script, by intent**, and that is recorded in
  `M2F2_IMPLEMENTATION_FEASIBILITY.md` §14a so a later reproducibility sweep
  does not read it as rot.

The general lesson: **a reproducibility sweep cannot distinguish stale evidence
from deliberately preserved evidence.** Any output that is intentionally not
reproducible has to say so somewhere a sweep's reader will find it.
