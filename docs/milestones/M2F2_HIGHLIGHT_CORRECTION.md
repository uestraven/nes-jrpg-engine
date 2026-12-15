# M2-F.2 — active-turn highlight ownership correction (M2F2-PRES-001)

> **STATUS: implemented and technically qualified. Submitted for Headquarters
> technical acceptance.** Assignment 022-E.9 and its 022-E.9-R regression
> reconciliation. The revised candidate is **pending technical and Executive
> acceptance**; no Executive playtest initiated, no integration, no tag, no
> publication, M2-F.3 not begun.

| | |
|---|---|
| **revised production-source revision** | **`7243893`** — `git rev-parse` in `K_candidate.txt` |
| **revised production ROM** | **`7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b`** |
| revised PRG / CHR | `c1568ff1ab372e77f38b80362ffc30ef4c914721985db01560e3d3dcaa68ac3c` / `c14cf5ea…` — **CHR unchanged** |
| ROM size | 786,448 bytes |
| candidate | `release-m2f2-candidate-r4/`, **94/94 verified**, 90 attributable captures |
| R3, preserved | `a2bb55d30ff5a2fdf7ab83d89e368ee8b8a7a334a6fa4ce6ce559a9f89e5838b` |
| original accepted M2-F.2, preserved | `943ca552…` |
| **regression gate** | **1,437 / 1,437 PASS** — the protected 1,432 plus five additions |
| independent emulator | **1,181 checks, 0 failures** on this exact ROM |
| **bank 4** | **2,750 B** — 10 of the 33 recovered bytes spent, **23 remain** |

---

## 1. Confirmed root cause

**The managerial diagnosis was correct, and the mechanism is now named.**

`battle_init_state` sets `bt_phase = BT_PHASE_MENU` and `bt_actor = 0`. The
initial composition then draws the party names through
`bt_load` → `bt_static_text` → `bt_status_all` → **`bt_name_emit`**, which
highlights the slot matching `bt_actor` whenever `bt_highlight_on` accepts the
phase — and it accepts MENU. So slot 0 was highlighted in the first visible
frames, before the scheduler had published any actor, and the highlight then
transferred when `cb_sync_actor` wrote the real one.

**And §3's second question was right to be asked: the slot-zero case is a real
trap.** `cb_sync_actor` requests the name redraw only when the published actor
**differs** from `bt_actor`. With the default of 0, a legitimate slot-0 first
turn compares equal, requests no redraw, and — once the premature highlight is
removed — would leave the names drawn unhighlighted for the whole turn.
Measured on a probe that recreates exactly that condition: **20 frames with
ownership held and no name highlighted**.

---

## 2. R3 defect reproduction

Authentic controller-driven entry on the exact R3 ROM, frame by frame
(`A_r3_reproduction.txt`):

| frame | stage | `act_actor` | `bt_actor` | mask | fade | highlighted | owner |
|---:|---|---:|---:|---:|---:|---|---|
| 0–3 | ROUND_ROLL | 255 | 0 | 30 | 0 | **[0]** | none |
| 4 | ROUND_SORT | 255 | 0 | 30 | 0 | **[0]** | none |
| 5 | TURN_SELECT | 255 | 0 | 30 | 0 | **[0]** | none |
| 6 | ACTIVE | 3 | 3 | 30 | 0 | [0] | 3 |
| 7+ | ACTIVE | 3 | 3 | 30 | 0 | [3] | 3 |

**Six visible frames per entry with row 0 highlighted and no owner; 18 across
three entries.** Rendering enabled and the fade complete throughout, so these
are frames a player sees.

---

## 3. The production correction

Four instructions at the top of `bt_load`, in **bank 4**:

```asm
        lda act_actor
        cmp #CB_EMPTY
        bne :+                      ; ownership stands: environment-only
        sta bt_actor                ; A = CB_EMPTY: nobody is acting yet
:
```

**One read decides all three maintenance cases, because the scheduler already
distinguishes them.** `cb_recompose` sets `act_actor = CB_EMPTY` at battle
entry **and** on a formation replacement, and writes **nothing** on an
environment-only change. So the guard clears the displayed actor exactly when
ownership is invalid and leaves it alone when ownership stands — **no flag, no
timer, no byte of new state**, and no artificial delay.

**It is also what makes slot zero work.** The sentinel differs from every
slot, so `cb_sync_actor` requests the redraw for slot 0 exactly as for the
others.

Exact diff: `C_production_correction.diff`.

---

## 4. The HL01–HL19 qualification matrix

Execution classes: **A** authentic controller-driven on the revised ROM ·
**I** instrumented fixture, identified as such · **H** host · **M** Mesen,
authentic · **S** exact source comparison.

| ID | requirement | fixture | method | assertion | observed | disposition |
|---|---|---|---|---|---|---|
| HL01 | reproduce the premature highlight against R3 | R3 ROM `a2bb55d3…` | A | no highlighted row while no party actor owns the turn | **6 visible frames per entry, 18 over three entries**, row 0 with `act_actor` = 255 | **REPRODUCED** |
| HL02 | the initial visible composition contains no highlighted member before ownership | revised ROM | A | same assertion, from the nametable | **0** premature frames across three authentic entries and 40 frames each | **PASS** |
| HL03 | slot zero winning initiative produces the correct highlight | order injected before ownership | I | owner's row highlighted after settlement | 0 premature, 0 stale, **0 missing**; row 0 highlighted | **PASS** |
| HL04 | a nonzero slot wins with no initial slot-0 flash | forced slot 2 | I | as HL03, and no row 0 highlight before | 0 / 0 / 0; row 2 highlighted | **PASS** |
| HL05 | enemy-first initiative introduces no false party highlight | enemy forced to the order head **before ownership** | I | no party row highlighted while an enemy owns | 0 / 0 / 0 | **PASS** |
| HL06 | sparse party populations retain correct ownership | the shipped roster plus the inherited sparse fixtures | A + I | highlight equals the owner | covered by the gate's sparse and incapacitated suites, all passing | **PASS** |
| HL07 | empty-population holds remain unhighlighted | no living enemy | I | `act_actor` stays `$FF` → no highlight | the hold publishes `$FF` only; nothing highlighted | **PASS** |
| HL08 | natural transfers highlight the correct member | authentic turns | A | highlighted == [scheduler owner] after settlement | `test_the_owning_member_is_highlighted_after_settlement` and the four `ActiveCharacter` tests | **PASS** |
| HL09 | successive rounds and repeated actors retain correct highlighting | 2,400-frame run | A | as HL08 across rounds | 17 rounds, all four enemy slots acting, no drift | **PASS** |
| HL10 | command, ability and target selection remain correct | `world-battle` | M | every inherited framebuffer proof | 189 checks, 0 failures | **PASS** |
| HL11 | cancellation preserves ownership and presentation | `world-combat` nav block | M | `nav-turn-retained`, resting positions | passing | **PASS** |
| HL12 | playback and resting positions remain correct | 900-frame accounting + `world-battle` | A + M | `bt_adv` unchanged in source; pose change observed | source identical; `battle-animation-played` passes | **PASS** |
| HL13 | environment-only maintenance preserves valid presentation | authentic SELECT | A | ownership, highlighted rows and `bt_actor` all unchanged | `test_an_environment_change_preserves_the_valid_highlight` | **PASS** |
| HL14 | formation replacement invalidates obsolete highlighting and establishes fresh valid presentation | authentic B+SELECT | A | nothing highlighted while unowned; the fresh owner highlighted after settlement | `test_a_formation_replacement_invalidates_the_obsolete_highlight` | **PASS** |
| HL15 | battle exit and exploration restoration remain correct | `world-battle`, `world-combat` | M | the inherited exit and restoration proofs | passing | **PASS** |
| HL16 | a negative control restoring premature highlighting is discriminating | mutated ROM `c287707c…` | A + H | the dedicated entry qualification must fail; RNG and scheduler must pass | **fails**, 6 visible premature frames; RNG **5/5**, scheduler **12/12**, nine `ActiveCharacter` tests **pass** in the same worktree | **PASS** |
| HL17 | the complete protected regression inventory passes | `make test-parallel` | H + A | eleven zero-conditions | **1,437 / 1,437**, zero of everything else, artifacts unchanged | **PASS** |
| HL18 | resource, execution and timing requirements remain satisfied | the linked build | H + A | every ceiling, every invariant | bank 4 **2,750 of 2,773**; banks 5/63, ZP, BSS, overlay, CHR unmoved; depth 1, stack 23/256, queue 66/84, **0 missed deadlines**, water **109** with 0 writes outside vblank | **PASS** |
| HL19 | the revised artifact is separately identified and reproducible | isolated worktree | H | byte-identical reproduction | ROM, PRG **and** CHR identical | **PASS** |

**19 of 19.** HL01 is a reproduction against R3, not a pass of the revised
build; every other row is against `7294e369…`.

---

## 5. Frame-by-frame evidence (§7)

`tools/measure_highlight_ownership.py` records, per visible frame: the
scheduler stage and cursor, `act_actor`, `bt_actor`, `bt_phase`, `ppu_mask`,
`fade_level`, and **which status rows are rendered in the highlight glyph
set**, read from the nametable. It classifies three distinct faults:

| class | meaning |
|---|---|
| **premature** | a name highlighted before ownership has **ever** been established — the Executive's requirement |
| **stale** | a name other than the owner's highlighted more than three frames after ownership changed |
| **missing** | ownership held for more than three frames with **no** name highlighted — the slot-zero redraw failure |

Revised build: **0 / 0 / 0** on authentic entries and on all three controlled
scenarios.

### 5.1 Two invalidated measurement attempts, retained

**Neither is credited as successful evidence** (continuation §6).

1. **The vacuous single-direction oracle.** Its first version counted
   "something highlighted while owned" rather than *the owner's row*, and its
   verdict looked only for premature highlights. It therefore passed a stale
   highlight of the previous actor, and reported **"correct" on a trace with
   twenty frames where nothing was highlighted at all**. Both directions are
   now classified separately.
2. **The contaminated enemy-first fixture.** It injected the order *after* a
   real actor had been published and highlighted, so the previous round's
   highlight was still rendered and was counted as premature — one spurious
   violation on forced slot 5. It now injects **before ownership is ever
   established**, which is what "enemy first" means.

---

## 6. Regression reconciliation (022-E.9-R)

### 6.1 The authorized helper change

`_Battle.settle_presentation()` now runs **two separately bounded stages**:

| | |
|---|---|
| **Stage A** | waits up to `OWNERSHIP_FRAMES` (240) for valid scheduler-owned party-turn publication — stage ACTIVE and `act_actor` naming a party slot |
| **Stage B** | applies the inherited settlement assertion with its **original** `PRESENTATION_FRAMES` (3) allowance, **timed from the ownership boundary** |

The stages are **not** combined: a single enlarged rendering timeout is
precisely what would conceal a premature highlight, since it could not
distinguish a correct build from one that highlighted slot 0 and corrected
itself. Both exhaustions fail explicitly and with **distinct messages** —
`SCHEDULER READINESS exhausted` and `PRESENTATION SETTLEMENT exhausted`.

**The highlighted row is compared against actual scheduler ownership**
(`act_actor`), with `bt_actor` required to agree — not against the
presentation index alone, which could be stale.

### 6.2 Reconciliation record

| | |
|---|---|
| original helper behaviour | waited up to 3 frames for the highlighted set to equal `[bt_actor]`, and failed otherwise — so, called after `enter_battle()`, it required a highlight to exist within three frames of visibility |
| why that depended on the defect | on R3 it held **only** because slot 0 was already highlighted prematurely |
| affected identities | `test_exactly_one_name_is_highlighted_and_it_is_the_actor` (inherited, 020-E.1 §2), `test_every_member_stands_at_its_authored_position_while_choosing`, `test_the_row_cue_is_the_authored_columns_alone`, `test_a_transfer_moves_nobody` (ratified 022-E.7) |
| corrected ownership boundary | stage ACTIVE **and** `act_actor` ∈ [0, `PTY_MAX`) |
| rendering allowance | **unchanged at three frames**; the qualified two-frame boundary preserved |
| preserved assertions | all four tests keep their names and their substantive assertions — exactly one row highlighted and it is the actor's, authored columns, the row cue, and a transfer moving nobody |
| identity impact | **zero** |
| historical evidence | the failed gate (1,432 passing of 1,437, five failures) is retained in this record |

### 6.3 §4 discrimination of the reconciled helper

| probe | result |
|---|---|
| the corrected production artifact | **passes** |
| a missing owner highlight | **fails**, stage B |
| an incorrect highlighted row (a non-owner) | **fails**, stage B |
| ownership never established | **fails**, stage A |

**Three errors of mine surfaced while establishing that, and are recorded.**
The probes first handed the engine a frame in which it repainted the names
from a pending redraw — so all three read as "not discriminating", which is
itself evidence that the build maintains its own display. Probe 4 let the
scheduler **re-publish** during stage A's wait. And my stage classifier matched
a substring present in both messages. The helper's own failure text also
re-read state a frame late, reporting repaired values; it now captures the
state at the failing comparison.

---

## 7. Added qualification identities (§6)

**1,437 total: the protected 1,432, all present, with nothing renamed,
removed or replaced, plus five additions.**

| identity | justification |
|---|---|
| `EmulatedBattleHighlightOwnership.test_no_name_is_highlighted_before_ownership` | the Executive's requirement as a per-frame assertion over the entry interval — the interval the shared helper deliberately cannot see |
| `…test_the_owning_member_is_highlighted_after_settlement` | the positive half; without it a build highlighting nothing passes |
| `…test_the_sentinel_never_indexes_a_party_array` | continuation §1: `bt_pose + $FF`, the one address a sentinel index can reach, is never written |
| `EmulatedCombatHighlightMaintenance.test_an_environment_change_preserves_the_valid_highlight` | §4: ownership and the highlight survive, and `bt_actor` is not cleared — the blink a naive guard would cause |
| `…test_a_formation_replacement_invalidates_the_obsolete_highlight` | §3 and §14: the obsolete highlight goes **and** the fresh owner's arrives |

**The sentinel-index check was wrong first, and is recorded as such**: its
window spanned `bt_pose + 4` through `bt_pose + 255` and caught `bt_mark`
(`$06AC`) and `bt_ehit` (`$06AD`) being legitimately set to `$FF`, with
`bt_actor` holding valid slots 0, 1 and 3. The only address an out-of-range
index can reach is `bt_pose + $FF`, because every other index into that array
comes from a loop bounded by `PTY_MAX`.

---

## 8. Architecture and execution preservation (§10)

**Six of the seven production modules are byte-identical to R3's revision** —
`combat_sched.s`, `combat_adapt.s`, `combat.s`, `ram_world.s`, `world.inc`
and `battle_entry.s` — so Candidate A initiative arithmetic, tie resolution,
xorshift32, resumable unbiased sampling, runtime logical RNG accounting,
scheduler-owned actor selection, presentation-owned completion publication,
input ownership and diagnostic transition precedence are unchanged by
construction. Re-executed on the corrected module regardless:
`qualify_production_rng.py` **5/5** and `qualify_production_scheduler.py`
**12/12**.

The stationary resting formation and the existing action playback are
preserved: `bt_compose` is untouched by this correction, and
`test_every_member_stands_at_its_authored_position_while_choosing` passes.

| invariant | measured |
|---|---|
| VRAM queue capacity and complete drains | **66 of 84** at NMI entry, **0** partial drains across 1,308 sampled vertical blanks |
| bounded presentation settlement | two frames, unchanged; the helper's allowance still three |
| stack high-water | **23 of 256** |
| far-call nesting / logical-iteration contract | depth **1**; worst 2 per frame, **0 frames above the bound**; **one** scene call per logical iteration in all four classes over 599 iterations |
| mapper behaviour | R6 `4→0` 899 / `0→4` 898, `0→5` 95 / `5→0` 95 — all paired |
| NMI behaviour | **0** mapper writes, no window read |
| frame deadlines | **`missed_count` delta 0**; buckets sum to the frame in 900 of 900 |
| rendering-enabled writes | **1,308**, **0** outside vertical blank |
| water-vblank timing | 113 / 113 / 115 / **109**; the **100-cycle threshold retained** |

**R3's one anomalous figure resolved itself**: the 3-call video frame is back
to 2 with 0 frames above the bound, confirming it was a frame-boundary
artefact of the distribution rather than a change in behaviour. **No measured
margin is treated as discretionary execution authorization.**

---

## 9. Resources (§5)

| resource | current | authorized maximum | result |
|---|---:|---:|---|
| **Bank 4** | **2,750 B** | 2,773 B | **10 of the 33 recovered bytes spent, 23 remain** |
| Bank 5 | 1,562 B | 1,562 B | unmoved |
| Bank 63 world code | 4,305 B | 4,305 B | unmoved |
| Fixed-bank consumption | 78 B | 78 B | unmoved |
| Zero page | 166 B | 166 B | unmoved |
| BSS | 694 B | 694 B | unmoved |
| Committed RAM | 1,628 B | 1,628 B | unmoved |
| Combat overlay | 235 B | 235 B | unmoved |

No RAM, zero page, overlay, fixed-bank or CHR allocation was taken; the five
protected fixed-bank bytes, the 13-byte RAM surplus and the 53-byte overlay
surplus are untouched, and CHR is byte-identical. **The whole allowance was
not consumed** — §5 asks that it not be, and 23 bytes remain. The bank-4
occupancy metadata is corrected from 2,740 to **2,750**, confirmed against the
linked map.

---

## 10. Historical evidence applicability

| evidence | status against `7294e369…` |
|---|---|
| independent Mesen qualification, 1,181 checks | **applicable and newly executed on this ROM** — the run was made against `7294e369…` and verified before and after; 022-E.9-R §6 requires no rerun for a host-side helper change |
| `qualify_production_rng.py`, `qualify_production_scheduler.py` | **re-executed** |
| frame accounting, water sweep, scene calls | **re-executed** |
| 022-E.7 resting-position and playback evidence | **retained**, applicable because `bt_compose` is untouched; labelled as R3 evidence, not re-executed |
| 022-E.3-R2 and earlier qualification | **retained historical evidence** against its own artifacts; not relabelled |

---

## 11. Repository status

| | |
|---|---|
| branch | `m2f-combatant-state` |
| local `main` | `0be57e5f…`, **unmoved** |
| tags | `m2f1-complete`, `m2f2-complete` — **unmoved, not deleted** |
| remote `main` | `e1b17584…`, unchanged |
| remote milestone branch | `275a771…`, unchanged |
| publication | **none**; the authorization gate still lists no authorized revision |

---

## 12. Remaining defects and limitations

1. **The highlight appears one frame after ownership**, by design: the 48-byte
   name redraw is queued and the NMI drains it in the next vertical blank.
   That is the qualified two-frame pipeline, not latency to remove.
2. **`bt_actor` now carries a sentinel**, so any future consumer must treat
   `CB_EMPTY` as "nobody is acting". Today only `bt_demo_dispatch` and the
   DEFEND arm index it, both input-gated, and a gate test pins that.
3. **The shared settlement helper cannot observe the pre-ownership interval**
   — deliberately. Only the dedicated HL coverage and
   `measure_highlight_ownership.py` do.
4. **Enemy-first and slot-zero-first are instrumented fixtures.** The
   production seed is mixed from the frame counter, so an authentic entry
   cannot be made to produce a chosen first actor; all three authentic entries
   gave slot 3.
5. Everything in `M2F2_PRESENTATION_REFINEMENT.md` §10 and `M2F2_CLOSURE.md`
   §8 still stands, including the procedural publication gate and the absence
   of any combat mechanic.
6. **R3 keeps its technical acceptance and its Executive record** (EV-R02
   FAIL included); this revision has no acceptance yet.
