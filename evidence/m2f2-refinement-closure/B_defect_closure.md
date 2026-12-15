# M2F2-PRES-001 — defect closure record

**CLOSED.** Assignment 022-E.11 §4, on Headquarters' decision following
Executive revalidation of R4.

| field | |
|---|---|
| **defect** | M2F2-PRES-001 — active-turn highlight ownership |
| **original Executive observation** | During initial battle presentation the first party member's name was highlighted before the scheduler established the acting combatant; the highlight then transferred to the correct member. A brief but incorrect indication of turn ownership. Reported against R3 as **EV-R02 FAIL**, in an otherwise **6 of 7 PASS** validation |
| **R3 reproduction** | Authentic controller-driven entry on `a2bb55d3…`: **six visible frames per entry** with row 0 highlighted and `act_actor` = `$FF`, rendering enabled and the fade complete; **18 frames across three entries**. Frame table in `A_r3_reproduction.txt` |
| **confirmed root cause** | `battle_init_state` leaves `bt_actor = 0` and `bt_phase = MENU`; the initial composition draws the names through `bt_load` → `bt_static_text` → `bt_status_all` → `bt_name_emit`, which highlights the slot matching `bt_actor` whenever `bt_highlight_on` accepts the phase — and it accepts MENU. The managerial diagnosis was correct |
| **the correction** | Four instructions at the top of `bt_load`, in bank 4: `lda act_actor` / `cmp #CB_EMPTY` / `bne :+` / `sta bt_actor`. One read decides all three maintenance cases, because `cb_recompose` already clears `act_actor` at entry and on formation replacement and writes nothing on an environment change — **no flag, no timer, no new state, no delay** |
| **the slot-zero redraw correction** | `cb_sync_actor` requests the name redraw only when the published actor **differs** from `bt_actor`. With the old default of 0, a legitimate slot-0 first turn compared equal and requested none — measured on a probe recreating that condition: **20 frames with ownership held and nothing highlighted**. The sentinel differs from every slot, so slot 0 redraws like the others |
| **negative-control evidence** | `break_prod_premature_highlight.py` restores the defect size-neutrally (bank 4 = 2,750 in both). Mutated ROM `c287707cf33871106fe3fdc3a6126d11621e428ab019eaa8b1812e2bd617ce4a`. **Discriminating on both halves**: the dedicated entry qualification fails and the measurement reproduces six visible premature frames, while `qualify_production_rng.py` 5/5, `qualify_production_scheduler.py` 12/12 and the nine `ActiveCharacter` tests pass in the same worktree |
| **technical acceptance** | Granted by Headquarters on the 022-E.9 submission and its 022-E.9-R reconciliation: gate **1,437/1,437**, Mesen **1,181 checks / 0 failures**, HL01–HL19 complete |
| **Executive revalidation** | **7 of 7 PASS — Approved** (EV-H01…EV-H07) on ROM `7294e369…` |
| **Headquarters closure decision** | 022-E.11 §1: defect formally closed, all production engineering complete |

## The accepted highlighting contract, retained as narrowed

**No party member is highlighted before valid party-turn ownership is
established**, and the correct member is highlighted once ownership exists and
the bounded presentation settlement completes.

**That is deliberately NOT a requirement of continuous highlight clearing
during every subsequent unowned scheduler interval.** §4 forbids introducing
one, and nothing here does: between turns, the highlight of the member that
just acted persists until the next publication, and ownership has by then
already been established. The narrower contract is what was qualified and what
is accepted.

## What is not overwritten

The historical R3 record stands: **EV-R02 FAIL within 6 of 7 PASS**, with R3's
own technical acceptance and its artifact `a2bb55d3…` preserved. This record
is additive.
