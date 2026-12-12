# M2-D — closure

**Administrative closure, assignment 020-G.** For Project Headquarters.

| | |
|---|---|
| milestone | **M2-D**, the battle scene foundation |
| **architectural acceptance** | **GRANTED for revision `334c5eb`** |
| **Executive validation** | **COMPLETE** — all items approved, no outstanding observations |
| production ROM | **`76f9d9fbc13428aab8429fe02108d6c1d23b5d35f2a642efdee10782ce708ba3`** |
| qualification | `M2D_QUALIFICATION.md` |
| branch | `m2d-battle-scene` — **not merged, not tagged, not pushed** |
| authorised by this assignment | **nothing further**: no implementation, no merge, no tag creation, no M2-E |

---

## 1. Acceptance of record

**Architectural acceptance is granted for `334c5eb`.** That revision is the
one the final qualification measured, and the ROM it builds is byte-identical
to the one the Executive validated.

### The Executive's validation, completed

| round | outcome |
|---|---|
| assignment 020 playtest | items 1, 3, 4, 5, 7, 9, 10, 11, 12 **PASS**; 2 and 8 **FAIL**, 6 **HOLD** |
| 020-C artistic review | enemy facing accepted; compositing rectangles confirmed a material defect |
| 020-D artistic review | compositing MEADOW **PASS**, CAVERN **PASS**, texture and horizon continuity **PASS**, HP/MP readability **PASS**, overall composition **PASS** |
| 020-E / 020-E.1 interface playtest | command cursor, ability cursor, single-enemy pointer, large-boss targeting and overall direction approved; three corrections raised and made |
| **020-E.2 final validation** | **all three items approved, no additional observations. Presentation and interface frozen** |

Every FAIL and HOLD was closed by correction, not by re-scoping. The two
dispositions the Executive issued at the end — retaining the eight-pixel ready
position, and deferring the damage reaction — changed no code: one confirmed
what was built, the other confirmed that nothing more should be.

---

## 2. Artifact preservation — verified, not asserted

| tree | last touched by | commits since the M2-C baseline | uncommitted |
|---|---|--:|--:|
| `release/` | `52654c6` | **0** | 0 |
| `release-demo/` | `9161f6c` | **0** | 0 |
| `release-engine/` | `4b051c6` | **0** | 0 |
| `evidence/owner-validation/` | `4794715` | **0** | 0 |

**No M2 commit touches any accepted artifact tree.** `make_m2d_package.py`
refuses to write into them by name, and a host test asserts that refusal.

The qualified M2-D package is `release-m2d/`, stamped with its own clean
revision. The interface review captures are `evidence/m2d-art-review/`.

Preserved ROM identities remain recorded and unmodified: the accepted M1
artifact `2e14dbc3…` and the owner-validated M1-D.1 artifact `97597124…`.

---

## 3. The twelve accepted limitations, and the deferrals

Accepted as part of closure. None is an outstanding defect.

| # | limitation |
|--:|---|
| 1 | **No mechanic exists.** Assignment 020 §14 excludes turns, initiative, damage, enemy AI, magic, skills, Resonance resolution, status effects, rewards, encounters and saving. Every command reports what it *would* do |
| 2 | **No visual damage reaction.** `bt_ehit` is allocated, has the correct lifecycle and is never read — **deferred to M2-F** |
| 3 | **The Resonance mark's draw path is unreachable**, deliberately. Nothing in M2-D sets a mark; the capability is preserved and tested by injection |
| 4 | **HP and MP are four digits.** The asset compiler refuses an authored maximum above 9,999, because a wider value renders *wrong* rather than clipping. Five digits need a wider panel; two rows per member reaches row 30, the attribute table |
| 5 | **Only the name is highlighted in the status panel.** An attribute quadrant is two tile rows, so a palette highlight could never affect one member's row alone |
| 6 | **An enemy may not cross a palette boundary** — a build error, not an artifact |
| 7 | **In CAVERN an enemy's transparent margin shows the floor colour.** Correct compositing; a non-flat enemy area would reveal the rectangle again |
| 8 | **The `major` 65–80 px enemy class is *subject to qualification*, not approved.** The 80 × 80 works in both environments |
| 9 | **The artwork is provisional.** It establishes no character, setting, title or style |
| 10 | **NPC positions reset on returning from a battle** — the arrival path working as designed, asserted by a test, and not to be "fixed" by storing per-NPC state |
| 11 | **The water vblank margin is a sampled minimum of 109 cycles, not an allowance.** A cliff for any future NMI workload, an audio driver above all |
| 12 | **Sprite palette entries 1–3 of palettes 1–3 are never written by the ROM** — pre-existing, proved by marking all sixteen bytes and forcing a scene load |

### Authorized deferrals

| | to | authority |
|---|---|---|
| the visual damage reaction | **M2-F**, with functional damage processing | 020-G §1, Executive disposition |
| Resonance rules | reserved by design | `BATTLE_SYSTEM_DESIGN.md` §3 |
| bounded NPC activation | pre-existing, unchanged | `M1D2_REPORT.md` §6 |
| simultaneous production text rendering and world streaming | unmeasured, **not authorised** | `TEXT_RENDERING.md` §5a |
| far-call nesting | designed safe, **not qualified** | `BANKED_EXECUTION.md` |

---

## 4. Mandatory control validation — 020-G §4

Two checks are now **mandatory for any milestone qualification**, enforced
from the **gate** rather than the control sweep:

1. **every negative control's patch must still apply to the current sources**;
2. **every control key must select a non-zero number of tests.**

`HostNegativeControlAnchors` enforces both, and additionally asserts the
requirement is written into `CLAUDE.md` — a rule that exists only as a test is
a rule the next assignment will not know about.

**A qualification report may not quote a control count without them.** M2-D's
sweep reported "19 controls" while three verified nothing: two could not apply
their patches, and the driver read a `-k` filter matching nothing as *"FAILED
as required"*. The sweep took an hour to surface two of the three; the gate
check catches all of them in milliseconds.

---

## 5. Proposed merge and tag — PREPARED, NOT EXECUTED

> **Nothing below has been executed.** No ref was created or moved. The
> merge trial ran in a throwaway worktree that has been removed.

### Ancestry

| | |
|---|---|
| branch head | **`334c5eb`** (`m2d-battle-scene`) |
| local `main` ref | **`9161f6c`** — which is the **`m1c-complete`** tag |
| merge base with local `main` | **`9161f6c`** — main is a **strict ancestor** |
| branch ahead | **115 commits** |
| local main ahead | **0 commits** |

**Against the local `main` ref this is a fast-forward and no conflict is
possible.**

### A discrepancy Headquarters must resolve first

`M1_CONSOLIDATION.md` recorded main at **`1fa8412`**, two merge commits beyond
the branch's ancestry. That object exists here, but **the local `main` ref does
not point at it and it is not an ancestor of `334c5eb`**.

So there are two candidate targets, and the merge was trialled against the
*more conservative* one:

| target | result |
|---|---|
| local `main` = `9161f6c` | **fast-forward**, zero conflicts |
| `1fa8412`, per `M1_CONSOLIDATION.md` | **merge succeeds, ZERO conflicting files** |

**And both converge on the same content.** The trial merge into `1fa8412`
produced tree **`c728fe85…`**, which is **byte-identical to `334c5eb`'s own
tree**. `git rev-list --no-merges 1fa8412 ^334c5eb` is **empty** — the two
commits main carries are merge records with no content of their own.

> **Whichever target is authoritative, the merged tree is the branch's tree.**
> That is the fact that matters; which ref to merge into is a decision for
> Headquarters, not an engineering choice.

### What the merge would publish — larger than M2-D

**This needs saying plainly.** The local `main` ref is at `m1c-complete`, so a
merge publishes **115 commits spanning M1-D.0 through M2-D at once**:

M1-D.0 and its four optimisation assignments, M1-D.1 through M1-D.5, M1-E,
M1-E-A, M1-F, **M1 closure**, M2-0, M2-A, M2-B, M2-B-A, M2-C and M2-D.

**The M1 merge was prepared and never published** — `M1_CONSOLIDATION.md` §2 —
and its proposed tag **`m1-complete` was never created**. Merging M2-D
therefore publishes M1's closure as a side effect, and would leave the
project's established per-milestone tag pattern with a gap at M1.

### Proposed revisions

| | |
|---|---|
| merge source | **`334c5eb`** |
| proposed M2-D tag | **`m2d-complete`** at the merge result |
| **outstanding** | **`m1-complete`**, proposed in `M1_CONSOLIDATION.md` and never created, at `e54e4d4` — which **is** an ancestor of `334c5eb` |

**Recommendation, for Headquarters to accept or reject:** create
`m1-complete` at `e54e4d4` before or with the merge, so the tag history has no
gap and M1's accepted artifact `2e14dbc3…` stays reachable by name. That is a
recommendation only; §6 of this assignment authorises no tag creation.

### Conflicts

**None.** Zero conflicting files against either candidate target, and the
merged tree is identical to the branch's in both cases.

---

## 6. M2-E handoff

`M2E_HANDOFF.md`.

---

## 7. What closure does not include

* **No merge, no tag, no push.** Prepared and reported only.
* **No M2-E development.**
* **No further implementation or artistic change.** The presentation and
  interface are frozen.
