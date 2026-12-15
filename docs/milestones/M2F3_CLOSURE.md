# M2-F.3 — Core Action Resolution: Closure Report

**Assignments:** 023-A, 023-A.1, 023-A.2, 023-C.1, 023-C.1-R1, 023-C.1-R2,
023-C.2, 023-C.2-R1, 023-C · **Stage:** M2-F.3
**Branches:** `m2f3-core-action-resolution` → `gate-fixture-currency`
**Production implementation:** NOT AUTHORIZED · **Not a production candidate**
**For:** Headquarters disposition · **Prepared:** 2026-12-15

The qualification detail is
`M2F3_CORE_ACTION_RESOLUTION_FEASIBILITY.md`; the evidence is
`evidence/m2f3-resolver/`. This report says what is **demonstrated**, what is
**deferred and why that is correct**, and what **needs an explicit
architectural exception**. Nothing is in a fourth category.

---

## 1. Verdict

**A functional core action resolver is assembled, runs on the artifact, is
reachable by authentic controller input, and has now been observed on an
unrelated emulator.** The production ROM is byte-identical to the accepted
artifact `7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b`
after every increment.

| | |
|---|---|
| Gate | **PASS — 1,437/1,437, zero skips**, inventory reconciled (run 5) |
| Independent emulator | **15 checks, 0 failed**, three captures, FIXTURE-AUTHENTIC |
| Negative controls | **12 patches apply, 11 discriminate, 1 masked** with the cause measured |
| Arithmetic | **14 of 14** against independent references |
| Lifecycle scenarios | **10 of 10** on the assembled artifact |
| Determinism | `make validate` PASS — complete second build, byte-compared |
| Permanent RAM | **zero new bytes**; 235 bytes of `=` aliases over the M2-E overlay |
| Missed deadlines | **0** |

**One item needs an exception and one needed one and has it.** Everything else
is demonstrated or correctly deferred.

---

## 2. Demonstrated

| claim | evidence |
|---|---|
| Commit → accuracy → criticality → damage → apply-once → report → playback → retire, frame by frame | `F03`, `F04` |
| The arithmetic matches independent references across fourteen cases | `F05` |
| Ten lifecycle scenarios on the artifact, including the safe hold and formation replacement | `F04` |
| The outcome reaches the **screen**: nametable tiles against a script-computed expectation, then the glyph pixels as more than one colour, on an **unrelated emulator** | `mesen/resolver-fixture.json`, three PNGs |
| A single-target attack draws **exactly two** RNG samples; DEFEND draws **none** | `F07` NC-A08, Mesen `resolver-two-samples-per-attack` |
| Every mapper write comes from `mmc3_set_bank` — 694 writes, 347/347 select/data, **zero** bypassing the module (**EX12**) | `F15` |
| The presentation touches **one nametable row** — 0 attribute, 0 palette, 0 OAM, 0 refusals | `F10` |
| Stack 23 of 256; queue peak 48 of 84 streaming, 66 in a battle frame; far-call depth 1; 0 forced-blank frames | `F08`, `F12` |
| Water-vblank **109 cycles**, 1,308 writes, 0 outside vblank | `F08` |
| Every control patch still applies — 12 of 12, 0 stale | `F13` |

---

## 3. Deferred, and why each deferral is correct

**A deferral is correct when the thing that would exercise the path is outside
the ratified scope — not when it is merely inconvenient.** Each of these names
the missing producer.

| item | why the deferral is correct |
|---|---|
| **AR09, AR10 — healing saturation at max HP** | `cb_heal_hp` has **zero call sites**, and `max_hp` is called only from it, so both are transitively **dead code in the fixture**. The producer is a healing ability or item, which 023-C explicitly excludes. Qualifying them means adding a mechanic. |
| **HP/MP affordability** | The affordability path exists and is now exercised at a **non-zero injected cost** (`cmb_prod+3`), which is what made NC-A12 discriminate. A *refused* unaffordable action still has no producer: every authorized action is zero-cost. |
| **D13 write-back — damage does not survive the battle** | Deliberate. `cb_hp_*` is overlay state reclaimed at `load_scene`; the write-back to `pty_hp_*` is deferred by D13 and would require `party_put` from bank 5. |
| **Enemy decision logic** | None exists. EX04's final party knockout is **instrumented and labelled as such** — evidence about the hold, not about a battle anyone could lose. |
| **LC10 — battle exit mid-action** | **The scenario is unreachable, measured.** The exit gesture is swallowed while an action is in flight: pressed at `bt_phase` TARGET with the action committed it did nothing for 360 frames, the action completed, and the same gesture from MENU exited immediately. So `cb_invalidate` is never called from an exit — which agrees with the source, where its only call site is `cb_recompose`. **Its header claimed an exit-path call that does not exist; that comment is corrected.** A mechanic that lengthens an action, or an exit honoured from more phases, reopens this. `F17` |
| **NC-A06 — presentation invalidation** | **Masked, with the cause measured.** `battle_init_state` writes `bt_phase`, `bt_timer` and `bt_adv` unconditionally after `cb_recompose`, so removing `cb_invalidate`'s presentation half changes nothing observable. Sentinels in all three bytes are restored, and the mutated build ends identically. Defence in depth, not a missing test. `F11` |
| **Simultaneous text rendering and world streaming** | Unqualified project-wide and untouched here: the battle scene does not stream. |
| **Far-call nesting** | Unqualified project-wide; this configuration never nests — depth 1, measured. |
| **`act_res_done`, `act_sec_done`, `cb_outcome`, `cb_limit`** | Written and never read — 3, 4, 1 and 1 writes against 0 reads. Ratified structure whose consumers are later mechanics. |

---

## 4. Requiring an explicit architectural exception

### 4.1 Bank-5 ownership of the message line — **REQUESTED AND APPROVED**

023-C §17 assigns presentation to bank 4. 209 bytes of outcome presentation are
in bank 5. Reconciliation is refused by arithmetic: bank 4 has **67** bytes
free, bank 6 growth is authorized at **0**, and the one close option needs 59
bytes of bank 6 plus roughly 75 of bank 4. **Approved 2026-12-15** under five
measured guarantees — `M2F3_OWNERSHIP_EXCEPTION.md`.

**G5 is a condition, not an observation.** Bank 4's menu column is 66 queue
bytes and the outcome line up to 25: **91 against an 84-byte budget**. They
never shared a frame in this fixture (measured 0), so `stream_queue_bytes`
never had to refuse one whole — but that is this fixture's frame scheduling,
not a structural guarantee. Re-measure if either side's per-frame write policy
changes.

### 4.2 EX11 — a second scene-level far call — **EXCEPTION NEEDED, NOT REQUESTED**

023-A §21 EX11 requires **one scene call per logical iteration**. Measured by
bracketing `wait_frame`'s return rather than the PPU frame: **203 of 240
iterations make one far call and 37 make two** — `bt_update` (bank 4, `$836D`)
then `cb_entry` (bank 5, `$8212`). The resolver's scheduler is a **second
scene-level entry point**, not a second composition.

* Cost **149 cycles** on 15.4% of iterations.
* `missed_count` **0**; worst frame total **29,784**, whose 3-cycle overshoot is
  the straddling instruction and not a missed deadline.
* Nothing is broken. What is unresolved is whether a second scene-level entry
  point is architecturally acceptable, or whether the scheduler must be reached
  from inside the bank-4 call.

**Not fixed, deliberately:** collapsing two entry points into one changes the
far-call convention, which 023-C does not authorize. `F16`

---

## 5. What a reviewer will see, and should not mistake for a defect

The Mesen capture `resolver-outcome-message.png` shows `DEFEATED` on the
message line **with all four grubs still drawn**. That is the deferred visual
damage reaction — M2-D deferred it to M2-F with `bt_ehit` retained, and
`bt_ehit` is still written in three places and read in none, so **no damage
reaction renders at all**. It is the most visible thing in the capture and it
is a known deferral, not a resolver defect.

Two further presentation items, both held rather than fixed:

* **The targeting cursor does not skip defeated enemies**, so a corpse is
  selectable. The resolver refuses the request pre-commit, consumes no turn and
  reports `NO TARGET`. Filtering the cursor is ~30 bytes of bank 4 against 67
  free and changes Executive-validated selection behaviour.
* **`bt_m_attack` still reads `ATTACK: NO DMG`**, which was true when nothing
  resolved and is now false. Bank 4 publishes it at dispatch and bank 5
  overwrites the line a few frames later, so the inherited text is briefly
  visible. Correcting it is bank-6 work.

---

## 6. Two corrections to the project's test infrastructure, approved and made

Found by this assignment, fixed on `gate-fixture-currency`, and **not** part of
the feasibility result:

1. **No gate target depended on `test-fixtures`.** All seven test-only fixtures
   are built only by that target, which only `all` invoked. A session raises
   `SkipTest` when a fixture is **missing** and a gate reports zero skips — so
   the project was protected against an absent fixture and **not at all against
   a stale one**. `build/jrpg-overlay-fixture.nes` had not been rebuilt since
   before this branch point, and `EmulatedOverlayOwnershipWindow` had been
   passing against an artifact from an unknown commit. **A stale artifact is
   not a passing test.** All three tiers now depend on it; `HostRunTiers`
   asserts it.
2. **An address window cannot attribute a write.** That oracle bounded every
   writing PC to 512 bytes below `ovp_tick`, which was true when 021-B wrote it
   and the probe was the only battle-side consumer. M2-F.1 laid the combatant
   model over the same bytes, so the bank-5 scheduler writes `act_actor` and
   `anm_subject` every round — **by the owning side**. Every switchable bank is
   linked at `$8000`, so an address names no bank. The criterion is now the
   mapped bank. **Stricter, measured:** the control's foreign writer lands at
   `$EEDA`, *inside* the old window, so the original oracle would have passed
   it.

---

## 7. What this work got wrong, because the pattern outlasts the fixes

Every defect here was found by a measurement; none by reading code. The kinds
recur, and three of them are mine from this assignment alone.

| kind | instances |
|---|---|
| **a register not reloaded** | `do_acc`, `do_crit` and `damage` all read `cb_*[garbage]`; damage was always 1, indistinguishable from a plausible result. Found by F05's independent reference |
| **an ABI guessed instead of read** | `wtext_dec` takes its value in `tmp4`/`tmp5`; the line read `HIT 0128` for a magnitude of 1 |
| **a test measuring the wrong thing** | The F01 rendered-pixel oracle iterated a dict's `(x,y)` keys and reported **225 "palette values"** — impossible for `$00-$3F`. The nine F07 probes, **six distinct causes**. EX01's luck-dependent lethality. **And a fresh one in the new Mesen item: three blind DOWN presses left the cursor on MAGIC, the capture showed `CHOOSE ABILITY`, and the DEFEND check passed anyway because an ability list draws no RNG either** |
| **a shared diagnosis applied to nine symptoms** | It made the control sweep *worse* — 3 discriminating, then 2 |
| **a report describing a limitation the toolkit did not have** | EX12 was reported partial because "the emulator does not expose an effective address". `nes.cpu_write` is hookable and was already used that way elsewhere in the suite |
| **a document naming a test that does not exist** | **Four** in 023-A, two with file-and-line citations that were themselves correct — so the lines were read and the class names invented around them. `HostDocumentedTestsExist` found all four the moment the documents entered the repository, **and an archive never would have** |
| **a measurement tool measuring itself** | F10 enumerating the queue instead of attributing it; F11 losing `s.enter_battle()` in a rewrite and measuring exploration three times |

**Four of five gate runs did not earn their time** — one invalid on its face,
one on a dirty-tree build identifier, one on three tests I broke and did not
sweep for. Only run 3 found something another method would not have found
faster. The project's rule — iterate with `test-quick`, gate once — is right,
and the two-minute serial sweep of the eight host modules is what makes it
work.

---

## 8. Boundary compliance

No production implementation. No accepted artifact replaced. No main
integration, no publication, no tag, no history rewriting. No regression
weakened — the inventory is 1,437, every identity executed, and the one
correction made to a protected oracle is stricter with a discriminating control
to prove it. No subsequent combat mechanics: no initiative algorithm beyond the
inherited scheduler, no turn lifecycle beyond the ratified one, no status
processing, no Resonance mechanics, no healing, no write-back. No unauthorized
resource expansion and **zero new permanent RAM**. No protected capacity
consumed. **023-D is not begun.**

**Headquarters disposition is requested on §4.2 (EX11) only.** Everything else
is demonstrated or deferred with its missing producer named.
