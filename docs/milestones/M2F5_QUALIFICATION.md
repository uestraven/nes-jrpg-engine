# M2-F.5 technical qualification

Assignment 025-E. The integrated technical qualification of functional
abilities, resource costs, status effects and expanded enemy AI, on the
production ROM.

**This document reports what was executed and observed.** Where a claim rests
on a weaker class of evidence than it sounds like, the class is named. Where a
check did not fire, the reason is measured rather than assumed.

---

## 1. The artifact

| | |
|---|---|
| ROM | `build/jrpg-engine-demo.nes` |
| SHA-256 | `45fd28782bfc5b1c79c9cec7a9d14e56f3470fb381c56bf27b42c91c3ba10863` |
| determinism | a complete second build is **byte-identical** — `make world-validate`, nes/prg/chr all identical |
| branch | `m2f5-functional-abilities-status` |

The accepted M2-F.4 artifact `8555df95…` is preserved and unchanged; nothing
here is in the `m2f4-complete` tag.

---

## 2. What was built

`src/world/combat_abil.s` is in `WORLD_OWN` and the `ABIL_FEASIBILITY` gate is
gone, so **`make abil-feasibility` is RETIRED** — it would now link the module
twice. The target survives as a recipe that says so, for the reason the
retired dispatch controls do: a target that quietly vanishes is
indistinguishable from one nobody noticed was stale. Its figures are the 025-B
record in `M2F5_FEASIBILITY.md`.

The living description is `docs/architecture/ABILITIES_AND_STATUS.md`.

| Part | Where |
|---|---|
| the pipeline | `combat_abil.s`, bank 5 |
| the call sites | `combat_resolve.s`, `combat_sched.s`, bank 5 |
| the ownership guard | `combat_adapt.s`, bank 4 |
| the submenu and the panel | `battle.s`, bank 4 |
| the content | `battle.json` → `BTRES`, bank 6 |
| the state | the combat overlay at `$04A2` — **zero new permanent RAM** |

Fourteen authored abilities across five kinds, four cost kinds, eight
statuses, seven target modes, four weighted enemy behaviour rule lists, and
per-character ability lists.

---

## 3. Resources

Every figure is from `tools/resource_report.py` and the `ld65` map, and every
ceiling is 025-B's accepted escalation.

| Bank | Holds | Ceiling | Spare |
|---|---|---|---|
| 4 (BANK04) | **3,720** | 3,720 | **0 — the ceiling and the occupancy are the same number** |
| 5 (BANK05) | **4,841** | 4,850 | 9 |
| 6 (BTRES) | **3,731** | 4,100 | 369 |
| 62 (WORLD + WORLDRO) | 6,879 | — | unchanged |
| 63 (CODE + RODATA + WORLD2 + WORLDRO2) | **4,269** | 4,295 ratified at 83/83 | **unchanged — nothing was drawn** |

**Bank 5 and bank 6 have ceiling ASSERTIONS for the first time.** Bank 5
carried a figure and no ceiling, which is how it silently lagged a change
twice, each time costing a gate run; bank 6 carried neither.
`HostM2f1ResourceMetadata` now fails on growth past either authorisation.

### 3.1 RAM

**Zero new permanent RAM.** `resource_report.py`: free 428, remaining
reservation 415, cumulative draw 97 of the 124 authorised, unreserved surplus
**13 — untouched**. Verdict **HELD**.

The combat overlay is **246 of 288 bytes**, 42 protected spare, unchanged
since 025-C's accepted ledger. The eight battle-local MP bytes are 025-B's
approved draw.

**`q_pending` IS NOT A NEW ALLOCATION.** M2-F.1 declared five bytes for a
queued figure write and nothing ever used them — `cb_initialize` zeroed them
and that was the whole of their traffic. 025-C's MP refresh uses one for
exactly that, inside the authorised 246, so it is a declared byte finally
doing its declared job rather than a draw against the protected spare.

### 3.2 Where the bytes went, and where they came from

Three of 025-C's increments were funded rather than requested:

* **seven** from deleting `status_immune_p`. It answered "no" unconditionally,
  because M2-F.5 authors no immunity at all — BPI-001-R2's "a gate on a
  condition no producer writes is a trigger waiting to be re-enabled by
  accident". `status_apply` carries a comment at the exact line the call
  belongs on.
* **three** from `ai_publish` branching with `bne` instead of `jmp`, which
  works because every command id it loads is non-zero except ATTACK — so
  ATTACK must fall through and the ordering is load bearing rather than
  cosmetic.
* **twelve** from collapsing the two exclusive-group status ticks into one
  `tick_exclusive`. "Clearing the kind with the duration" had been written
  twice, once per group, differing only in which array it indexed.

---

## 4. Timing

`tools/measure_water_vblank.py`, the operative check for the animated-water
contract.

| | |
|---|---|
| rendering-enabled R0 writes | **1,308** |
| writes **outside** vblank | **0** |
| minimum remaining vblank | **109 cycles of 2,276** |
| writes after a PARTIAL drain | 0 |

Per workload: production route **113**, synthetic state 0 **113**, state 1
**115**, state 9 **109**. The binding write is a 48-byte queue drain in every
case, as it has been since 014-C.

**This is unchanged from M2-F.3's 109 and the escalation threshold is 100**, so
it is inside by nine cycles. It is a SAMPLED MINIMUM and not an allowance, and
it has now moved 112 → 109 → 109 across two milestones. Bank 62 and bank 63
code did not move in M2-F.5, which is the condition under which the figure
would have had to be re-derived rather than merely re-measured.

---

## 5. Regression

| Tier | Result |
|---|---|
| host (`test_host_*.py`) | **715 / 715** |
| canonical gate inventory | **1,533** |
| `make test-parallel` | *see §5.1* |

### 5.1 The gate

`make test-parallel`, on the final artifact:

| | |
|---|---|
| verdict | **PASS** |
| passed | **1,533** |
| failed / errored | **0 / 0** |
| **skipped** | **0** |
| wall clock | 2,403 s, four workers |
| ROM before / after | `45fd2878…` / `45fd2878…`, unchanged |

Inventory reconciled as set algebra — missing, duplicated and unexpected are
each fatal, because a count alone would pass while running one test twice and
omitting another.

**THIS IS THE FOURTH GATE RUN OF 025-E AND THE THIRD WAS NOT CLEAN.** The
first two passed at 1,531 and 1,533 on earlier artifacts; the third reported
**1,532 of 1,533**, with
`EmulatedOverlayBattleSideWrites.test_the_whole_range_holds_the_pattern_the_probe_reports`
failing on `[230] != []`. That failure is retained rather than erased: §8
records what it found, and the figure above is the run that followed the
correction.

### 5.2 What is new in the inventory

Twenty-five tests in `tests/test_emulated_abilities.py` across five classes —
ability damage, costs, restoration, the status lifecycle and enemy behaviour —
and two host tests pinning the Mesen harness's mirrored ability names.

**The magnitude oracle is HP LOST, not `act_dmg`.** `do_acc` stores the
clamped accuracy chance in `act_dmg_lo` and `do_crit` stores the critical
chance over it, so a helper that remembers the last non-zero value is right
exactly when the magnitude is non-zero and wrong in the one case that matters.
Measured: with a control applied that zeroed a physical skill's magnitude, the
helper reported **99** — the accuracy chance — and the control came back NOT
DISCRIMINATING.

---

## 6. Independent emulation

`make mesen-qualify`, Mesen 2.1.1 in its container, on the final artifact:

| | |
|---|---|
| items | **54** |
| checks | **3,657** |
| items failed | **0** |

Per battle item: `world-battle` 183 checks, `world-battle-poses` 35,
`world-battle-anim` 17, `world-combat` 894, **`world-abilities` 91**,
`overlay-fixture` 205 — all 0 failed.

**TWO EARLIER SWEEPS FAILED AND BOTH FAILURES ARE RESULTS.** The first
reported `world-battle` and `world-combat` failing with seven assertions; the
second reported `overlay-fixture` failing with one. §8 records what each
found.

### 6.1 The first Mesen item about a mechanic

`world-abilities` is new. `world-battle` drives the presentation surface and
`world-combat` reads the combatant model; neither could say anything about a
mechanic, because until 025-C none existed — `world-combat`'s own header
records that no gesture could produce a wounded enemy or an applied status.

**ITS MP CLAIM IS RENDERED RATHER THAN STATEFUL, AND THAT IS WHY IT EXISTS.**
It decodes the status panel's MP field out of the NAMETABLE and requires it to
agree with `cb_mp_*`. **It failed on the defect it was written for**: MP fell
from 999 to 995 and the panel rendered 999 — see §8.

What it deliberately does not claim: no magnitude is pinned, because 025-A D4
makes every numerical balance parameter demonstration content; and the refusal
cases need a prepared pool or status and are INSTRUMENTED, so they live in the
emulated suite and the controls and may never be cited as describing
unmodified gameplay.

---

## 7. Negative controls

Thirteen, in `tools/run_abil_controls.py`. **Three reintroduce defects that
were real.**

`python3 -I tools/run_abil_controls.py`, on the final revision: **13
controls, 12 DISCRIMINATING, 1 MASKED, 0 NOT PROVEN.**

| Control | Defect reintroduced | Verdict |
|---|---|---|
| `abilcostentry` | the cost deducted per ENTRY | **MASKED** — §7.1 |
| `abilunafford` | an unaffordable ability commits | DISCRIMINATING |
| `abilhealrevive` | a heal revives — TWO-SITE | DISCRIMINATING |
| `abilcleansebyte` | a cleanse clears the shared byte whole | DISCRIMINATING |
| `abilmagicrows` | magic takes the melee pipeline | DISCRIMINATING |
| `abilskillrest` | a physical skill resolves as restorative — **was real** | DISCRIMINATING |
| `statuspoislethal` | Poison can kill | DISCRIMINATING |
| `statustickrate` | durations tick twice per round | DISCRIMINATING |
| `statuspoisorder` | Poison charged before the tick | DISCRIMINATING |
| `statussilenceall` | Silence gates every kind | DISCRIMINATING |
| `statusblindfloor` | Blind applied after the floor | DISCRIMINATING |
| `aiorder` | the behaviour lists in the wrong order — **was real** | DISCRIMINATING |
| `aiactor` | the actor cached where `range_reject` writes — **was real** | DISCRIMINATING |

`HostNegativeControlAnchors` and `HostPythonDriverControlAnchors` both pass:
every patch applies to the current sources and every key names a class or
method that exists. The driver's parser now joins implicitly concatenated
string literals, which is what lets a key be a full method name rather than an
abbreviation the existence check would reject.

### 7.1 One control is MASKED, and the summary says so

`abilcostentry` removes `abil_pay`'s `act_cost_paid` test. It changed no
observable behaviour, and the reason is a result: **`commit` tests the latch
before it calls `abil_pay`, and `commit` is called once per action** —
`do_entry` does not call it. Once-per-action payment is therefore STRUCTURAL
and the inner latch is defence in depth.

Its must-fail key moved to the must-pass half, which is the disposition 024-F
applied to `aidupeturn`'s unreachable targets, and the driver now prints
**MASKED** rather than DISCRIMINATING for a control with no must-fail half. A
patch whose defect is masked is a real finding; reporting it beside controls
that actually broke an oracle is the kind of summary 020-G §4 forbids.

### 7.2 Four controls did not fire at first, for four different reasons

Reading the per-control halves — 020-G §4 — found one defect in this
qualification's own oracle, two checks masked by an earlier check, and one
test that could not reach the window it was testing. All four are recorded in
the commit history and in CLAUDE.md; §8 lists the one that was a product
defect.

---

## 8. Defects found, and what found each one

**NINE, AND NOT ONE WAS FOUND BY READING THE CODE.**

| # | Defect | Found by |
|---|---|---|
| 1 | the behaviour rule lists emitted in their own reading order, so every aggressive enemy took the PASSIVE list | an emulated test requiring an enemy to USE an ability, not merely to publish a legal command |
| 2 | the enemy actor cached in `cmb_prod + 2`, which `range_reject` aliases as `rng_nm1` — a LIVELOCK presenting as "the round counter never advanced" | a scheduler test, then instruction-level tracing; `cb_ai` read correctly throughout |
| 3 | `bt_hp_emit`'s fall-through broken by inserting `bt_mp_emit` between it and its tail, so the HP column rendered MP | the panel-rendering tests: ROWAN's 48 shown as 12 |
| 4 | `do_entry` negating a revival's target, making the mechanic unreachable — cost paid, turn consumed, ally left dead | an end-to-end revival test; every unit-level piece was correct |
| 5 | a physical SKILL taking the restorative arm and striking nothing, with AF_APPLIED set and the HP cost deducted | a negative control, after the oracle it named was corrected |
| 6 | the status panel's MP field having no producer at all | the `world-abilities` Mesen item, decoding the field from the nametable |
| 7 | `act_ability` surviving retirement as a per-action latch | `world-combat`'s settled-scene invariant |
| 8 | the targeting cursor agreeing with the authored mode only by accident — a group ability entered all-target and SELECT narrowed the cursor while the resolver still struck every foe | the targeting tests, once they derived the row instead of naming it |
| 9 | the MP refresh's countdown reaching `wtext_cursor` unvalidated, so a corrupted `q_pending` became a text row far outside the nametable | the **corrupted-overlay fixture**: 153 counted caller bugs in `wtext_bad` against a required zero |

Defects 1, 2 and 5 are preserved as negative controls, because each is a case
where every legality oracle passed and only one specific oracle saw the fault.

**DEFECT 9 IS THE SECOND THING IN THIS MILESTONE THAT ONLY AN INDEPENDENT
CHECK COULD SEE**, after defect 6. The production engine only ever stores
`PTY_MAX` in that byte, so the value cannot be out of range in the shipped
build — which is exactly the kind of cannot-happen a corrupted-overlay fixture
exists to disbelieve. It is REFUSED rather than masked: `and #3` would map any
byte into the slot space and accept a corrupt countdown silently.

**AND ONE WASTED RUN IS RECORDED WITH IT.** `make world` does not rebuild
`build/jrpg-overlay-fixture.nes`, so the first re-run after the correction
reported the same 153 against a stale ROM. `make overlay-fixture` builds it
and `make all` builds all six; a fixture result read without rebuilding the
fixture is a measurement of the previous build.

---

## 8a. Three qualification runs failed first, and the failures are retained

025-E did not pass on its first attempt at any of the three expensive gates,
and compressing that into the clean figures above would misrepresent what the
evidence cost.

| Gate | First result | What it found |
|---|---|---|
| `make test-parallel` | 1,531 PASS, then 1,533 PASS, then **1,532 of 1,533** | the overlay probe's independent sample reading a byte the engine now writes every frame |
| `make mesen-qualify` | **2 items failed, 7 assertions** | one real state-hygiene gap (`act_ability`), one classification (`q_pending`), five positional premises in `world-battle` |
| `make mesen-qualify` (second) | **1 item failed, 1 assertion** | defect 9, the unvalidated countdown |
| `run_abil_controls.py` | **8 of 13 discriminating** | one defect in this qualification's own oracle, two masked checks, one test that could not reach its window, one control naming an unreliable consequence |

Every one of those is dispositioned above or in the commit history. None was
removed from the record.

---

## 9. Accepted limitations

1. **No victory or defeat handling.** A wiped party idles forever; leaving and
   re-entering is the authentic remedy, and `init_party` reads the persistent
   state so a fresh battle starts at full HP. Deferred, not a defect.
2. **No per-status presentation.** A slept or paralysed combatant's turn is
   skipped silently, with no message, because bank 4 has four bytes left. The
   state is correct and observable; the player is not told.
3. **Battle-local MP is replenished by re-entry.** `init_party_mp` copies the
   persistent pool on the entry path only, and nothing writes `pty_mp_*`
   during a battle — the one-way copy is what keeps combat and exploration
   separate. Accepted temporary limitation.
4. **No elemental multiplier.** `elem` is authored and compiled and nothing
   reads it.
5. **No status immunity or resistance.** §4.5 of the living description
   records that the check is absent with the content, and where the call
   belongs if it is added.
6. **No Resonance mechanic.** The artwork, the state, the position helper and
   the draw path remain and an injected mark still renders; nothing earns one.
7. **The enemy painter's one-frame margin is unchanged and still accepted for
   the current workload only** — M2-F.4's disposition. 025-C added no
   per-frame VRAM producer to the battle scene *during an action*: the MP
   refresh is four frames of 8 bytes following an OUTCOME, and both the text
   chain and the paint gate on `ppubuf_len == 0`.
8. **A group-target ability may not appear in an enemy behaviour list.**
   `BT_F_ALL` is the player's choice and no enemy writes it, so the asset
   compiler refuses one — unrepresentable beats runtime-checked, and there is
   no spare bank-5 byte for an actor-side test.
9. **A random-target ability may not appear in a character's menu.** The
   player chooses nothing, so the submenu would enter target selection with a
   cursor the resolution ignores. Refused by the asset compiler.

---

## 10. What this qualification does not establish

* **No physical-hardware observation.** Every result here is host, emulated or
  independent-emulator evidence.
* **No Executive playtest.** That is the next gate, not this document.
* **No balance claim.** 025-A D4 makes every numerical parameter
  demonstration content; nothing here asserts that any magnitude, chance or
  duration is right, only that it is the authored one and that the pipeline
  reads the statistics it is supposed to read.
* **The rendered-tearing criterion remains replaced by instruction-level
  mapper timing qualification**, under M1-E's explicit architectural
  exception. Nothing in M2-F.5 revisits it.
