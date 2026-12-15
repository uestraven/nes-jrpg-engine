# 023-C.1 — Preflight Stopping Report (superseded by 023-C.1-R1)

**Returned:** 2026-12-15 · **Status:** SUPERSEDED by `023C1R1_FINAL_PREFLIGHT_REPORT.md`

Preserved unaltered as the original stopping record. Eleven of twelve gates
passed; the twelfth — the architecture model — was BLOCKED on ARC-013
conditions 6 and 7, which Headquarters answered with **D21**.

| gate | result |
|---|---|
| Repository identity, ancestry | established |
| Clean R4 rebuild | **exact match**, all three artifacts |
| Regression inventory | 1,437 exported individually |
| Damage order, aggregate RNG bound | reconciled / enforced |
| Row source, scratch, isolation | established |
| Protected resources | preserved |
| **Architecture model** | **BLOCKED — ARC-013 (6) and (7)** |

**The escalation, verbatim from the record:** after the last enemy is knocked
out mid-round, the scheduler published an actionable party turn on **60 of 60**
subsequent frames. Verified in the production source — `both_sides_live` has
exactly one call site, line 165, inside `do_init`; `do_select` calls only
`complete_turn` and `schedulable`. Classified then and now as a **newly
reachable deficiency introduced by functional combat, not a retroactive R4
production defect**: nothing in M2-F.2 could reduce an enemy's HP, so no round
could lose its last enemy.

Three options were offered. **Option A was recommended and Headquarters
rejected it**, approving the bounded scheduler amendment as D21. The branch was
not created and 023-C.2 was not entered.

Full record: `023c-evidence/P11_gate_and_escalation.txt`.
