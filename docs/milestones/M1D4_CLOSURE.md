# M1-D.4 closure — interaction dispatch, buffered

**Architecturally and owner-accepted.** Assignment 013 §1 records final
acceptance of M1-D.4 and of Assignment 012-A. This file is the closure record;
the engineering detail is in `M1D4_REPORT.md`, `M1D4A_REPORT.md` and the
handoffs beside them, and the living description is
`docs/architecture/INTERACTION.md`.

| | |
|---|---|
| accepted at | `22d5e2bedf8de99aa5afed0b3ad797aa655d0601` |
| production ROM | `9b64132f06f61c60bf9044ea8dc9afc91b83325f6c645b7e133ab19c26db6036` |
| branch | `m1d-interaction-dispatch` |

---

## 1. Owner validation — all five items PASS

| item | result |
|---|---|
| buffered interaction works upon arrival | **PASS** |
| early and late interaction presses feel responsive | **PASS** |
| continuous movement remains smooth | **PASS** |
| unsuccessful requests expire correctly | **PASS** |
| overall interaction behaviour feels natural | **PASS** |

The Executive's observation, recorded verbatim: *"I am very satisfied with the
current build."*

**Buffered interaction is the accepted production input contract.** The former
discard behaviour is superseded and must not be restored —
`docs/architecture/INTERACTION.md` §11 is the binding description.

**The temporary interaction feedback is accepted for demonstration purposes,
and distinguishing its two durations is NOT an outstanding owner acceptance
requirement.** M1-D.4's report carried it as the one remaining item; §1 closes
it. The flash remains demonstration-only — `M1D5_DEFERRED_ITEMS.md` §3.

---

## 2. Final qualification

| | |
|---|--:|
| tests | **733 / 733 passed** |
| failures, errors, skips | **0 / 0 / 0** |
| inventory | reconciled — 0 missing, 0 duplicated, 0 unexpected |
| authentic Mesen items | **36** |
| authentic Mesen checks | **1,722** |
| internal RAM available | **547 bytes** |
| margin above the protected reservation | **35 bytes** |
| minimum sampled production headroom | **4,770 cycles** |
| missed deadlines reported | **0** |

**4,770 is a sampled minimum, not an exhaustive worst case.** It came from the
buffered-interaction harness, which reaches a worse frame than
`frame_budget.py`'s scripted conditions because those do not hold a direction
through an arrival while pressing A. M1-D.0's fourth acceptance condition
still applies.

---

## 3. What this milestone did not deliver

Nothing interprets an interaction reference. `act_id` is resolved, published
and unused; dialogue, scripts, shops, chests, quests, cutscenes and event
scripting all remain later work. The interface a future consumer reads is four
bytes and a one-frame contract — `INTERACTION.md` §7.

The deferred items are recorded in `M1D5_DEFERRED_ITEMS.md` and are the
subject of Assignment 013, not of this closure.
