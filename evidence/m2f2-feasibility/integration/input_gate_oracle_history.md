# The input-ownership oracle — the failed version and its correction

Retained under the input-ownership reconciliation's instruction to preserve
both the original failed oracle and its corrected interpretation.

Three successive oracles were written for one invariant. **The first was
vacuous, the second was mis-sampled, and only the third measures the
invariant.** The engine's gate was correct from the moment it was written; two
of the three oracles said otherwise or said nothing.

---

## Oracle 1 — vacuous. Passed identically with and without the gate.

```python
diff = moved(pre, post, ignore=("turn", "act", "actor", "subject",
                               "acted", "rnd", "phase"))
started = post["phase"] == ANIM and pre["phase"] != ANIM
```

**Result: 8 of 8 on the gated build AND 8 of 8 on the bypass control.**

Two independent faults, either of which alone made it blind:

1. **`phase` was in the ignore list** — the one field an unauthorized
   confirmation actually moves.
2. **`started` tested for ANIM.** `ATTACK` opens `BT_PHASE_TARGET`, not ANIM;
   only `DEFEND`, `ITEM` and `FLEE` reach ANIM directly from the menu. A
   confirmation that opened target selection with no owner registered as
   nothing happening.

**This is the only oracle fault in the work package that a negative control
caught.** Without the direction's requirement for a bypass control, an input
gate would have been reported as qualified on an oracle that could not see the
defect it was written for.

Measured side by side at ROUND_ROLL, which is what exposed it:

| build | `bt_phase` | fields changed |
|---|---|---|
| gated | 2 → 2 | `turn` only — the scheduler's own progress |
| bypassed | **2 → 4 (MENU → TARGET)** | `phase`, `turn` |

---

## Oracle 2 — discriminating but mis-sampled. Reported a defect that did not exist.

`phase` restored to the comparison, `started` widened to any phase movement.

**Result: bypass 3 of 8 (G01–G05 fail — correct), gated 7 of 8 — G04 failed.**

I reported that G04 failure as "a real residual gap in my gate, not another
oracle artifact". **That was wrong.** The instruction-level trace:

```
  start: turn=$30 act=255 phase=2
   frame 0: phase now 4  turn=$41
     ('sync',           'turn=$41', 'new=$80')
     ('bt_input',       'turn=$41', 'new=$80', 'ph=2')
     ('command_chosen', 'turn=$41')
```

`cb_sync_actor` ran with the stage **already `$41`**. Between the harness
observing TURN_SELECT and `bt_update` executing, the conditional dispatch
published actor 3 — so the gate authorized input on a **legitimately owned
turn** and `bt_command_chosen` opened target selection correctly.

**A stage sampled between frames is not the stage the gate sees.** Same
frame-attribution class as the far-call-count metric, and the same lesson in a
new place: a failing check deserves the same scepticism as a passing one.

---

## Oracle 3 — judged at the instruction where the gate runs.

Walks each frame, records the stage and `act_actor` **at the `cb_sync_actor`
call site**, and fails only if `bt_input` is reached on an iteration where the
gate observed an unowned stage. The verdict no longer depends on when the
harness looked.

---

## What the diagnosis did establish, independently

Frame 2 of the same trace shows **two `cb_sync_actor` / `bt_input` pairs in one
video frame**:

```
   frame 2: phase now 4  turn=$41
     ('sync', 'turn=$41', 'new=$00')  ('bt_input', ..., 'ph=4')
     ('sync', 'turn=$41', 'new=$00')  ('bt_input', ..., 'ph=4')
```

**The battle loop can complete two iterations per video frame.** `pad1_new` is
recomputed once per NMI, so it stays live across both. If iteration one
refuses an unowned stage and a publication lands before iteration two, the
edge would carry into an authorized iteration.

So the refusal path's `lda #0 / sta pad1_new` is **retained**, and its
justification is this observation rather than the mis-sampled G04 failure that
originally prompted it. It adds no storage: `input_poll` rewrites `pad1_new`
from `pad1` and `pad1_prev` on the next NMI, so the clear reaches only
consumers later in the same frame. It is placed after the START test, so the
diagnostic exit is unaffected.

**The earlier conclusion that `pad1_new`'s existence made a discard mechanism
unnecessary was true per FRAME and false per ITERATION.**

---

## Anchor rot, caught by its own assertion

Adding the clear changed the text the bypass control patches, and the control
refused to apply:

```
AssertionError: the input gate was not found exactly once (0)
FATAL: patch script failed; not building
```

It did not silently patch something else. The control is now anchored on the
two lines that define the gate — the verdict branch and the authorized call —
rather than on the whole block.
