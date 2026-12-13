# M2-F.1 — Combatant Initialization and Battle State: qualification

> **STATUS: technical qualification COMPLETE. Awaiting the M2-F.1 acceptance
> gate.** Assignment 022-C, its interim implementation review, the final
> qualification authorization and the final qualification disposition. The
> implementation is **provisionally accepted**; this document is the
> qualification record and is **not** an acceptance. Nothing is merged,
> tagged or published.

| | |
|---|---|
| **behavioural implementation revision** | **`78ed83b`** — the last revision in which production *behaviour* changed |
| last production-source change | `6571598` — a comment correction only; the ROM is unmoved |
| **packaged source revision** | **`662a273`** — the clean tree the candidate package was built from |
| qualification documentation revision | `2032b92` |
| administrative closure revision | recorded in `M2F1_CLOSURE.md`, which cannot name its own commit |

**A DOCUMENT CANNOT NAME THE COMMIT THAT CONTAINS IT.** An earlier revision of
this table gave a "final documentation revision" of `81c7c2a`, which was the
commit then being written — a self-referential identity that is false the
moment anything else is committed. The five revision kinds are now
distinguished and the closure revision is reported in the closure submission
rather than embedded in the file.
| **production ROM** | **`d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`** |
| production PRG / CHR | `ab86c9fb…` / `c14cf5ea…` |
| diagnostic ROM | `57f26168…` |
| working tree | **clean** at the packaged revision |
| clean-build reproduction | a clean isolated build of `6571598` reproduces the ROM **byte-identically**; `make validate` and `check_determinism --target world` both pass |
| Executive validation | **PASS, ten of ten criteria, no observations or reported defects** |
| regression gate | **1,394 / 1,394, zero failed, zero errored, zero skipped** |
| authentic Mesen | **48 items, 3,325 checks, 0 items failed** |
| negative controls | **17 of 17 discriminating** |
| acceptance criteria | **A01–A30 all PASS** |

**THE EXECUTIVE-VALIDATED ROM AND THE FINAL ROM ARE THE SAME BYTES.** The
validated SHA-256 above was produced by a build from a *dirty* tree at
`3efed2d`+; the final clean build from committed `6571598` produces the same
786,448 bytes. Executive validation therefore carries forward without
resubmission. Every documentation commit since has been verified not to move
the ROM.

---

## 1. What M2-F.1 is, and what it deliberately is not

**It establishes 235 bytes of combatant state and implements no mechanic that
reads them.**

| delivered | not delivered, not authorised |
|---|---|
| eight combatant slots, twenty fields each | damage, healing, any HP change |
| the party half derived from `pty_*` | an equipment formula |
| the enemy half from compiled definitions | enemy behaviour (the AI class is stored; nothing dispatches on it) |
| per-round, status, mark and limit fields, cleared | initiative, turn order, a turn lifecycle |
| the action-resolution singletons and guards, cleared | action resolution |
| a seeded RNG state | an RNG algorithm — `rng_calls` stays 0 |
| the presentation group, cleared | the visual damage reaction (`bt_ehit` retained, still unread) |
| | victory, defeat and outcomes (M2-F.7); rewards and drops (M2-F.6) |

**So a correct build and a build that established nothing look identical on
screen**, which is why the Executive validation asked for a confirmation of
*sameness* against the accepted M2-D presentation rather than a review of a
feature.

The living descriptions are `docs/architecture/BATTLE_SCENE.md` §9,
`PRODUCTION_MEMORY_MAP.md` §3b and `BANKED_EXECUTION.md` §11.

---

## 2. The architecture, as corrected

### 2.1 The rejected design, and why

The first implementation distinguished a formation replacement from an
environment change by comparing the incoming formation's
`(definition id, slot presence)` against the outgoing one's and reinitializing
only what differed. **The 022-C interim implementation review rejected it, and
the reason is not subtle:** two enemy instances may share a definition id
**and** a slot position and still differ in every mutable field. The
comparison therefore carries the outgoing instance's depleted HP, expired mark
and applied statuses forward under the incoming instance's identity — the
player sees a fresh formation of full-health creatures that is in fact the
wounded previous one.

**The accepted design compares nothing.** `cb_initialize` reads two bits of
`bt_flags` and writes unconditionally:

| `BT_F_REDRAW` | `BT_F_NEWFORM` | case | what it writes |
|---|---|---|---|
| clear | — | battle entry | all 235 bytes |
| set | set | formation replacement | all four enemy slots, whatever they held |
| set | clear | environment only | **nothing at all** |

The environment case writing *nothing* is the strongest available form of
"preserve every combatant gameplay field": a version that rewrote the fields
it believed unchanged would preserve them only as well as its belief.

### 2.2 Two bits, at zero fixed-bank cost

`BT_F_NEWFORM` is **bit 7** of `bt_flags`, free since 022-C.1 retired Candidate
A's alternation bit. It is raised in `bt_next_form` — **bank 4** — and consumed
in **bank 5**, both switchable banks with thousands of free bytes, so
distinguishing the two recomposition cases costs **zero** of the 68 authorised
fixed-bank bytes. `bt_next_env` does not raise it.

### 2.3 The ordering that makes it work

**`BT_F_REDRAW` is now cleared AFTER `battle_compose`, not before.**
`battle_init_state` sets `bt_phase` to `BT_PHASE_MENU`, not `ENTER`, so the
phase cannot tell a battle entry from a recomposition. The redraw bit can —
and only while it survives until the recomposition has actually run. Clearing
it first makes **every** recomposition look like an entry and reinitializes the
party mid-battle, with a correct-looking screen throughout. The reorder costs
zero bytes.

### 2.4 It never trusts what was there

At battle entry the overlay holds exploration's attribute-streaming state,
which can easily read as a plausible combatant. **Nothing in `cb_initialize`
reads a model byte before writing it** — not as a flag, not as an identity, not
as provenance.

---

## 3. Resource ledger, measured from the final linked ROM

### 3.1 Internal RAM — ZERO new permanent bytes

| | bytes |
|---|--:|
| zero page | **166** |
| BSS | **694** |
| OAM | 256 |
| PPU queue | 256 |
| stack page | 256 |
| committed | **1,628** of 2,048 |
| physically unallocated | **420** |
| reservation draw | **105 of 124** authorised |
| remaining reservation | 407 |
| protected surplus | **13**, untouched |
| verdict | **HELD** |

Every figure is unchanged from M2-C's RES/LCK draw. **M2-F.1 added no
permanent RAM at all**: the eight bytes of `pty_res`/`pty_lck` were drawn in
022-C.2 and the combatant model is 62 `=` aliases over memory M2-E already
made available.

### 3.2 The combat layout inside the M2-E overlay

| | |
|---|---|
| overlay boundary | `$04A2–$05C1`, **288 bytes** |
| combat layout | `$04A2–$058C`, **235 bytes** |
| spare overlay capacity | **53 bytes** |
| symbols | 62, all address-valued `=` aliases, all in the world Lua profile |
| link-time assertions | ~30, on the base, the last byte, the capacity, the 160-byte per-combatant block and every field's adjacency |

### 3.3 PRG, measured from the linker map

| bank | window | used | note |
|---|---|--:|---|
| 0 | A | 135 | compiled world resources |
| 1 | A000 | 6,351 | maps |
| 4 | A | **2,663** | battle scene code (+8 for the formation signal) |
| **5** | A | **530** | `cb_initialize`, the whole module — **the first executable code ever linked into banks 2–61** |
| 6 | A000 | **3,417** | battle resources (+52 for the enemy definitions and the roster) |
| 62 | fixed | 6,879 | world engine |
| **63** | fixed | **4,290** | ceiling **4,295**; draw **63 of 68**, **5 spare** |

### 3.3a Contiguous free runs, measured

The directive requires actual occupancy **and** contiguous free runs, because
a bank with room in two fragments is not a bank with room.

| bank | used | free | largest run | runs |
|---|--:|--:|--:|---|
| 0 | 135 | 8,057 | 8,057 | `$8087` + 8,057 |
| 1 | 6,351 | 1,841 | 1,841 | `$B8CF` + 1,841 |
| 4 | 2,663 | 5,529 | 5,529 | `$8A67` + 5,529 |
| **5** | **530** | **7,662** | **7,662** | `$8212` + 7,662 |
| 6 | 3,417 | 4,775 | 4,775 | `$AD59` + 4,775 |
| 62 | 6,879 | 1,313 | 1,313 | `$DADF` + 1,313 |
| **63** | **4,361** | 3,831 | **3,646** | `$F0C2` + 3,646, `$FF41` + **185** |

**TWO FIGURES FOR BANK 63 AND THEY ARE NOT THE SAME NUMBER.** The 4,361 is
every byte linked into the bank; the **4,290** the authorisation is measured
against is the **world-code occupancy** — `WORLD2` + `WORLDRO2` + `CODE` +
`RODATA` — and excludes `DMCSAMPLE` (65) and `VECTORS` (6), which sit at fixed
addresses near the top of the bank and are what fragment its tail into a
3,646-byte run and a 185-byte one. The directive names world-code occupancy,
so **4,290 of 4,295** is the figure against the ceiling. Quoting 4,361 against
it would report a breach that does not exist.

**Bank 63's 21 bytes** are the 18-byte `battle_init_combat` trampoline plus its
one 3-byte `jsr`. A variant taking a mode in Y needs two call sites, costs 28,
and would have put the milestone at 70 of 68 — the authorisation would have
had to be escalated to buy a design that reads worse.

### 3.4 CHR — no allocation

**The CHR image is byte-identical.** The model is RAM and the definitions are
PRG. `config/engine-demo.json` was corrected in the same assignment for a
different reason: its `chr_unit_roles["2-3"]` entry still read "RESERVED, zero
filled" while its own footnote recorded the 126 allocated production-font
tiles in that very window. A reader who trusted the entry would have placed
artwork over the font and the build would have succeeded.

---

## 4. Timing, measured on the final production ROM

### 4.1 The cost of initialization

`tools/measure_combat_lifecycle.py`, verification emulator, instruction-level,
with rendering read from the **physical `$2001`** rather than the `ppu_mask`
shadow — 021-C.2's correction applies here for the same reason it applied
there.

| case | cycles in `cb_initialize` | instructions |
|---|--:|--:|
| battle entry | **2,156** | — |
| formation replacement | **844** | 231 |
| environment only | **23** | **7** |

Seven instructions is two flag tests and an `rts`: the preserve path is
observably a path that writes nothing. The entry round trip is 2,320, so the
trampoline costs **164** — `far_call`'s 149 plus 15 cycles of
`battle_init_combat`'s own register setup. §9 of `BANKED_EXECUTION.md` keeps
149 as the figure that generalises to another callee.

**None of it is charged against the 4,500-cycle exploration reservation**:
all of it runs inside `battle_compose`'s forced blank, with the exploration
loop not running at all.

### 4.2 Where those cycles land — transition boundaries against maintenance

The directive requires the measured distinction retained, and **requires that
an interactive frame is not relabelled as maintenance**. Measured across the
complete replacement path:

```
frame 0  interactive   the press
frame 1  BOUNDARY      rendering turned off mid-frame;
                       cb_initialize entered with rendering OFF
frame 2  maintenance   rendering off for the whole frame; bt_load
frame 3  BOUNDARY      rendering turned back on
frame 4+ interactive
```

**Initialization and `bt_load` are in DIFFERENT frames.** An earlier version of
the source comment said they shared one; `battle_compose` spans a frame
boundary, so the initializer runs at the end of the boundary frame in which
`ppu_render_off` took effect and `bt_load` runs in the maintenance frame after
it. **The comment was corrected rather than the trace reinterpreted**, which
§3 of the directive required by name.

What the measurement does establish is the thing that matters: rendering was
**off at the instruction `cb_initialize` was entered**, and **no fully
interactive frame carries any part of the replacement**. A frame whose
rendering state changed mid-frame is reported in its own class and is never
counted as either neighbour.

### 4.3 Battle-frame accounting

`tools/measure_battle_frame.py`, complete-frame accounting, NMI entry to NMI
entry:

| condition | frame | NMI side | main side | idle | idle % |
|---|--:|--:|--:|--:|--:|
| steady menu | 29,778 | 1,275 | 4,310 | 24,141 | 81.1% |
| cursor moves | 29,781 | 1,274 | 8,319 | 20,144 | 67.6% |
| **actor change (worst)** | **29,780** | 1,274 | 8,581 | **19,873** | **66.7%** |
| into ability list | 29,781 | 1,274 | 8,579 | 19,887 | 66.8% |
| targeting | 29,780 | 1,274 | 8,567 | 19,895 | 66.8% |
| all-target toggle | 29,781 | 1,275 | 4,310 | 24,152 | 81.1% |
| action playback | 29,781 | 1,275 | 8,581 | 19,884 | 66.8% |
| **environment recomposition** | 29,781 | 1,275 | 4,582 | 23,875 | 80.2% |

**Zero frame-deadline misses and zero overruns.** The worst battle frame
leaves 19,873 cycles idle. This is not comparable with an exploration figure
and must not be quoted as one: a battle frame runs no streamer, no entity
update and no camera.

### 4.4 Stack, queue, OAM and sprites

| | |
|---|---|
| stack, exploration workloads | **12 bytes** of 256 (unchanged) |
| stack, battle measurement | **21 bytes**, peak, including both far calls |
| far-call nesting peak | **1** — sequential, never nested |
| VRAM queue high-water | **48 of 84**, median 0, 0 frames over budget, 0 refusals, agrees with the ROM's own `str_qpeak` |
| OAM occupancy | 28 of 64 (inherited, unchanged) |
| sprites per scanline | 4 of 8 (inherited, unchanged) |

### 4.5 Rendering-enabled PPU writes and the water margin

`tools/measure_water_vblank.py`, swept across the production route and
synthetic states 0, 1 and 9 over sixteen phase offsets:

| | |
|---|--:|
| rendering-enabled R0 animation writes | **1,308** |
| writes OUTSIDE vertical blank | **0** |
| writes whose preceding NMI drained partially | **0** |
| minimum remaining vblank, ALL workloads | **112 cycles** of 2,276 |
| escalation threshold | 100 — **not reached** |

Per workload, and every one non-zero so none was silently skipped:

| workload | writes | inside vblank | minimum remaining |
|---|--:|--:|--:|
| production: overworld, held movement, crossing, clamp | 734 | 734 | **112** |
| synthetic state 0, player only | 184 | 184 | **112** |
| synthetic state 1, +2 NPCs | 191 | 191 | 113 |
| synthetic state 9, 8 active / 3 rendered, moving | 199 | 199 | 113 |

**THE BINDING FIGURE IS 112 AND AN EARLIER DRAFT OF THIS SECTION SAID 113.**
The first run's output was read through `tail`, which cut the first three
workload sections and left only state 9's 113 — the workload that has been
the binding one in every measurement since 014-C, and therefore the one it
was easiest to assume was binding again. It is not: this time the production
route and state 0 are each a cycle lower. The figure of record is **112**.

The binding write still coincides with the 48-byte queue drain.

**THE MARGIN MOVED, AND THAT IS EXPECTED RATHER THAN ALARMING.** It measured
111 at M2-C, **109 at M2-D** and **112 now. It is a sampled minimum, not an
allowance, and it is not a constant**: M2-F.1 adds 21 bytes to `WORLD2`, so
every bank 62/63 label after it relocated, and on the 6502 an indexed read
costs one extra cycle when the index carries across a page. The direction
happens to be favourable this time; the obligation is unchanged —
**re-measure after any change that moves fixed-bank code**, and treat the
figure as a measurement rather than headroom. The specific access has never
been isolated and no claim is made that it has.

### 4.6 The presentation animation is still 26 frames

022-C §6.3 did **not** adopt Candidate B's four-frame synthetic resolve
window: M2-F.1 has no action resolution to put in it, and bank 5 performs its
real work at entry and recomposition rather than during interactive playback.
The accepted duration therefore had to come back exactly.

`tools/qualify_dispatch_ordering.py`, re-run against the final ROM — **the
tool that produced 022-B's figure, with the same sampling**:

| build | ANIM frames | bank-5 frames | presentation frames |
|---|--:|--:|--:|
| 022-B baseline (accepted presentation) | 26 | 0 | 26 |
| 022-B Candidate B as qualified | 30 | 4 | 26 |
| **final M2-F.1 ROM** | **26** | **—** | **26** |

The bank-5 column reads `—` rather than `0` because `cp_frames`, the probe
counter the candidates carried, does not exist in this build at all. That is
the removal being visible rather than asserted.

**AND THE 26 IS THAT TOOL'S SAMPLING, NOT AN ABSOLUTE PHASE DURATION.** It
taps A and runs five frames before it starts counting, against a phase whose
timer `BT_ANIM_FRAMES` is 32. The `world-combat` Mesen item counts from the
first sample after the dispatch and therefore measures a longer interval by
construction; it **records** its figure and bounds it only widely enough to
catch a hang or a doubling — the two failure modes 022-B actually saw. Pinning
26 in both places would have been the same number meaning two different
things.

---

## 4a. The inherited regression gate, reconciled

022-C §15 and the final direction §2 require the historical **1,287-test**
inventory reconciled against the final implementation, with every change
accounted for and **zero unexplained failures and zero unexplained skips**.

| | tests |
|---|--:|
| M2-E-C qualification (`33c1f17`) | **1,287** |
| added by M2-F.1 and 022-C.2, first tranche | **+100** |
| renamed (same test, new name — **not lost coverage**) | −2 |
| added for A13, A15 and A16 after the first gate launch | **+9** |
| **final inventory** | **1,394** |

**1,287 + 100 − 2 + 9 = 1,394.** An earlier revision of this table wrote
"1,287 + 100 − 2 = 1,394", which is arithmetically wrong — that expression is
1,385 — and omitted the nine tests added for the A13/A15/A16 branch coverage
after the first gate launch was abandoned. The total was right and the
arithmetic was not; 022-D §4 required it reconciled.

**THE TWO RENAMES ARE NOT LOST COVERAGE.** Both tests still exist and still
run; only their identifiers changed, because each carried a figure in its name
that the eight authorised bytes invalidated. A rename shows up in a
set-difference as one removal and one addition, which is why the two are
listed separately from the additions rather than netted against them. The authoritative
count is `tools/gate_runner.py --list`, which reconciles the inventory as set
algebra over test identifiers where missing, duplicated and unexpected are
each fatal.

### The result

| | |
|---|--:|
| tests expected / executed | **1,394 / 1,394** |
| passed | **1,394** |
| failed | **0** |
| errored | **0** |
| **skipped** | **0** |
| expected failures / unexpected successes | 0 / 0 |
| wall clock, 4 workers | 1,843.5 s |
| parallel efficiency | 0.87 |
| ROM SHA-256 before and after | `d0f4dab7…`, **unchanged** |
| verdict | **PASS** |

`evidence/m2f1-combatant-state/gate_1394.log`. **Zero skips is the thing that
makes this a gate run**: `make test-quick` exists precisely so a development
loop can skip the three 36,230-frame stability runs and say so, and a run
reporting `OK (skipped=3)` is not a gate.

**THE GATE WAS RESTARTED ONCE, DELIBERATELY.** The first launch began before
the nine A13/A15/A16 tests existed, so its inventory would have been 1,385
against a final tree of 1,394 — and reporting a gate whose inventory predates
the implementation is the thing §2 of the final direction forbids. It was
killed three minutes in and relaunched. No result from the abandoned run is
cited anywhere.

### Authentic Mesen qualification

Pinned Mesen 2.1.1, containerised reference configuration, against the final
production ROM — the hash is recorded in every item's JSON.

| | |
|---|--:|
| items | **48** — 40 authentic, 6 host-side, 2 instrumented |
| checks | **3,325** — the sum of the per-item figures |
| **items failed** | **0** |

**THE TWO WORLD-COMBAT CHECK FIGURES DIFFER BY TEN AND BOTH ARE CORRECT.**
The summary records **915**; the harness's own `meta.checks` records **925**.
`run.py` counts PASS and FAIL report lines, which is the number of
**assertions**; the Lua side's counter also counts the ten `H.screenshot`
INFO lines, which is the number of **recorded events**. 915 + 10 = 925. The
figure to cite for assertions is 915, and 022-D §4 required the difference
explained from the reporting implementation rather than reconciled away.

| item | checks | failed |
|---|--:|--:|
| **`world-combat`** (new) | **925** | 0 |
| `overlay-fixture` | 205 | 0 |
| `world-battle` | 173 | 0 |
| `world-overlay` | 58 | 0 |
| `world-party` | 32 | 0 |

`world-combat` reports `mutating_calls: 0` — the authentic mode guard held, so
nothing wrote emulated memory, injected state, added a cheat or loaded a save
state — across 231 frames, **four formation replacements over four
formations**, with the model re-checked after each. Its captures cover
exploration, entry, the environment change, all four formations, targeting,
the animation and the restored exploration frame.

**THE FIRST RUN FAILED TWO ITEMS AND BOTH ARE RETAINED**, in
`evidence/m2f1-combatant-state/mesen-first-run-failures/`:
`world-combat` raised `symbol not in the prelude: pty_atk`, because the world
Lua profile carried only the party symbols M2-D's status panel reads; and
`overlay-fixture` failed in 1.2 s because its ROM predated `combat.s`, so no
prelude could be generated for it at all. **Both were defects in the
qualification machinery, not in the ROM**, whose hash is identical across both
runs — and the first is `gen_lua_symbols` doing its job rather than letting a
script read address zero.

### Where the 100 came from

| count | class | why |
|--:|---|---|
| 13 | `EmulatedCombatInitialization` | every field of every slot after a battle entry |
| 10 | `HostCombatConstantMirror` | `support.py`'s combat constants against `world.inc`'s |
| 9 | `HostCombatOverlayLedger` | the 235-byte layout from the build's own symbols |
| 9 | `HostBattleCombatValidation` | what the asset compiler refuses, invoked rather than quoted |
| 9 | `HostPythonDriverControlAnchors` | the three Python control drivers, previously outside the gate |
| 8 | `HostM2f1ResourceMetadata` | the §6 record corrections, measured |
| 7 | `EmulatedPartyResLck` | 022-C.2's eight authorised bytes |
| 7 | `HostResourceMetadataTruthful` | 022-C.2's CHR and PRG role records |
| 6 | `EmulatedCombatFormationReplacement` | the seven replacement cases |
| 6 | `HostBattleEnemyCombatStats` | the emitted definitions against the authored JSON |
| 6 | `HostCombatBankDiscipline` | where the initializer lives and what it cost |
| 3 | `EmulatedCombatEnvironmentPreservation` | the preserve path |
| 2 | `EmulatedCombatPoisonedOverlay` | five poison patterns, identical models |
| 2 | `EmulatedCombatRepeatedEntry` | a second battle, and proof it happened |
| 3 | three single additions | the eight-byte draw, the RAM baseline, the overlay declaration |

### The two renames, and why neither is a loss of coverage

| old | new | why |
|---|---|---|
| `HostPartyStateContract.test_the_ram_cost_is_exactly_eighty_one_bytes` | the 89-byte equivalent | 022-C.2 drew the eight authorised RES/LCK bytes; the figure in the NAME was the reason it had to change |
| `HostSceneOverlayDeclaration.test_physical_ram_is_unchanged` | `…_is_the_baseline_plus_the_authorized_eight` | the premise changed from "zero new permanent RAM" to "exactly eight, named individually with their widths" — **stricter**, because a ninth byte, a differently-named array or a width of five all fail where "some new RAM below `$0800`" would have passed all three |

### Changed, not added

* **Overlay ownership.** `HostSceneOverlayDeclaration`'s "the only new RAM
  symbols are the overlay aliases" test kept its name and changed its
  assertion: the overlay went from 3 names to 62, so an explicit list would
  have been a second copy of the §6 ledger. It now asserts that the set of new
  names **outside** the overlay range is exactly the authorised eight — which
  is strictly stronger for the claim it is actually making.
* **Party state.** `support.party_block()` was replaced by
  `party_addresses()` and `party_core_block()`; two oracles that read it were
  corrected (§6.1).
* **Battle scene.** `set_selection` in `test_emulated_battle.py` now raises
  `BT_F_NEWFORM` when the formation changes, as the production selector does.

---

## 5. Negative controls — seventeen, all discriminating

022-C §14 requires thirteen; **seventeen** exist. Fourteen were written for
§14 (`evidence/m2f1-combatant-state/control_sweep.txt`) and three more for the
final disposition's item 4
(`control_sweep_new_three.txt`, with the first attempt retained as
`control_sweep_new_three_first_attempt.txt`).

| control | what it breaks | must fail | must pass |
|---|---|---|---|
| `init_absent` | the one call site | `EmulatedCombatInitialization` | `HostCombatOverlayLedger` |
| `scalars_absent` | `init_scalars` | the turn-order and RNG tests | the per-combatant tests |
| `party_absent` | `init_party` | the party-derivation test | the enemy-roster test |
| `enemies_absent` | `init_enemies` | the enemy-roster test | the party-derivation test |
| `volatile_not_cleared` | `clear_volatile` | `EmulatedCombatFormationReplacement` | `HostCombatOverlayLedger` |
| `mark_cleared_to_zero` | the mark sentinel → 0 | the sentinel test | the turn-order test |
| `newform_never_raised` | `bt_next_form`'s signal | `EmulatedCombatFormationReplacement` | `EmulatedBattleComposition` |
| `newform_always_raised` | `bt_next_env` raises it too | `EmulatedCombatEnvironmentPreservation` | `EmulatedCombatInitialization` |
| `redraw_cleared_early` | the M2-D flag ordering | the party and scalar preservation tests | `EmulatedCombatInitialization` |
| `newform_not_consumed` | `consume_newform` | the signal-consumed test | `EmulatedCombatInitialization` |
| **`identity_comparison`** | **reintroduces the rejected design** | `EmulatedCombatFormationReplacement` | **`EmulatedBattleComposition`** |
| `party_rederived` | re-derives the party on replacement | the party-preservation test | the enemy-roster test |
| `rng_seed_zero` | seeds the RNG with zero | the RNG test | `EmulatedCombatFormationReplacement` |
| `stats_unvalidated` | the compiler's §10 validation | `HostBattleCombatValidation` | `HostBattleEnemyCombatStats` |
| `alive_unconditional` | sets `LIVE\|ALIVE` regardless of HP | the KO test | **the alive test**, which must still pass |
| `party_writeback` | reverses the HP copy's direction | `EmulatedCombatPartyPersistence` | the base-equals-effective test |
| `empty_slot_skipped` | fills an empty slot instead of clearing it | the empty-slot test | the neighbours test |

**`identity_comparison` is the sharpest control in this milestone.** With the
rejected design applied, **all seven `EmulatedBattleComposition` tests pass**
and all six formation-replacement tests fail. Every composition oracle, every
tile-index check and every rendered frame is blind to a wounded creature
carried forward under a fresh one's identity — only the injected-state tests
see it.

### 5.0 The three added for item 4, and why the obvious reuse was not enough

The disposition asked for the newly added tests to be shown discriminating,
reusing existing controls where applicable. **`party_absent` does break the
A13 and A16 tests — for the wrong reason.** It removes `init_party` entirely,
so the slot is never written at all and the tests fail on an absent
initializer rather than on a wrong decision. A control has to break the thing
the test is about:

| control | what stays correct | what the test must catch |
|---|---|---|
| `alive_unconditional` | identity, HP and all six statistics | a member at zero HP flagged ALIVE. The alive case must still **pass**, which separates "the test reads the bit" from "the test reads nothing" |
| `party_writeback` | **every symmetric `cb_*`-against-`pty_*` comparison**, because the party is overwritten to match the model | the persistent array changing at all |
| `empty_slot_skipped` | every occupied slot | an unoccupied slot holding a non-zero value |

**TWO OF THE THREE FAILED THEIR FIRST SWEEP, AND BOTH FAILURES ARE RETAINED.**

**`init_party`'s closing `bpl slot` sits at EXACTLY −128, the 6502 branch
limit.** A five-byte insert produced `Range error (-133 not in [-128..127])`
and the control reported `BUILD FAILED`. All three patches are now
size-neutral — they replace instructions rather than add them. **This is
recorded as a finding and is NOT fixed**: converting the branch to
`bmi :+ / jmp slot` is a production change and no implementation scope is
authorised. The next change inside that routine will hit it.

**And `empty_slot_skipped` patched the WRONG PROC.** `init_party` and
`init_enemies` each carry an `empty:` label with a near-identical body whose
only textual difference is a trailing comment, so an anchor that omitted the
comment matched the ENEMY path, broke that instead, and the party test passed
exactly as it should have. The control reported NOT PROVEN while the
implementation and the test were both correct. **"The patch target appears
exactly once" was never the protection it looked like** when two procs differ
only in a comment.

### 5.1 One control reported NOT PROVEN first, and the failure is retained

`scalars_absent` reported **NOT PROVEN** on the first sweep. Both must-fail
halves were `OK`; the must-pass key named `EmulatedCombatInitialization`,
which is the class that *defines* both must-fail tests, so it could never pass
and the verdict said nothing about the control. The first-sweep output is
retained in the evidence file and the corrected re-run is appended to it.

This is the same family as 020-G's two findings — a key that cannot say what
it is supposed to say — and
`HostPythonDriverControlAnchors.test_no_must_pass_key_contains_a_must_fail_key`
now forbids the overlap from the gate.

---

## 6. Two inherited defects found by this work

### 6.1 A range standing in for a set

`support.party_block()` returned `(min, max + PTY_MAX)` over `PTY_ARRAYS`.
That was the party block until 022-C §8 put `pty_res` and `pty_lck` at the
**end of BSS** — after which the span covered **every `bt_*` battle variable**,
25 bytes of unrelated state. Two oracles read it and both became wrong, in
opposite directions:

* `test_a_party_write_changes_nothing_outside_the_party_block` **excluded**
  those 25 bytes from "outside the party", so a `party_put` that corrupted
  `bt_flags` would have passed;
* `test_a_dispatch_changes_no_party_state` **compared** them and failed on
  `bt_pose` advancing during the dispatch animation, which is correct
  behaviour.

`party_addresses()` is now the set; `party_core_block()` is the contiguous run
of the twenty M2-C arrays only, with contiguity **asserted** rather than
assumed.

### 6.2 Three of four control drivers were outside the gate

`HostNegativeControlAnchors` parses `run_farcall_controls.sh` only. The
dispatch (022-B), overlay (021-B) and combat (022-C) control sets live in
Python drivers with a `CONTROLS` table, and nothing anchor-checked them —
through three milestones. `HostPythonDriverControlAnchors` now does, and found
two things within a second of being written:

* **`break_overlay_early_claim.py` has been stale since 022-B.2.** It required
  `jsr fade_out` to be immediately followed by `jsr battle_init_state`, and the
  window-B mapping went between them. It is re-anchored.
* **Seven of 022-B's nine dispatch controls can no longer apply at all**,
  because 022-C.1 retired both dispatcher candidates along with `cp_resolve`,
  the Candidate A latch and the `candidate-a`/`candidate-b` make targets.

---

## 7. Retired qualification machinery, and its disposition

The directive requires that for every retired negative control it be
established whether the defect is **structurally impossible**, **no longer
applicable**, or **covered by another discriminating oracle**.

| retired control | patched | disposition |
|---|---|---|
| `dispatch_every_frame` | Candidate B's `cp_resolve` resolve window | **No longer applicable.** 022-C §6.3 did not adopt the window; the code does not exist. The hang it produced is structurally impossible without it |
| `publication_stale` | the same window | **No longer applicable**, same reason |
| `animation_cadence` | the same window | **No longer applicable.** The animation duration it protected is now checked directly by the `world-combat` Mesen item |
| `dispatch_two_far_calls` | the two-candidate dispatch branch | **Covered by another oracle.** `HostBattleSceneContract.test_no_single_path_makes_two_far_calls` and `HostCombatBankDiscipline.test_the_two_fixed_bank_far_calls_are_sequential_not_nested` both still run |
| `latch_absent` | Candidate A's input latch | **No longer applicable.** Candidate A was rejected and its make target is gone |
| `latch_not_cleared` | the same latch | **No longer applicable**, same reason |
| `playback_input_deferred` | Candidate A's deferred-input path | **No longer applicable**, same reason |

**They are retired, not deleted.** `run_dispatch_controls.py` carries a
`RETIRED` table naming each patch and its reason, because a control that
quietly vanishes from a driver is indistinguishable from one nobody noticed
was stale — and because their first-sweep evidence **is** the 022-B
qualification record, nine of nine discriminating, in
`evidence/m2f-execution/`. A report citing 022-B's nine must cite that table
with them. `HostPythonDriverControlAnchors` asserts the live and retired
tables still account for all nine and that every retired patch file survives.

Two **Mesen items** are retired on the same basis: `world-battle-candb` and
`world-battle-accepted` render ROMs whose make targets no longer exist, so a
default run on a clean clone would fail on a missing ROM for a reason that
says nothing about this milestone. They are now **opt-in only** and still work
when the ROM is present.

---

## 8. Accepted limitations

1. **No combat mechanic exists.** Nothing reads the model.
2. **The enemy statistics are provisional and unbalanced placeholders.** Every
   balance parameter needs Headquarters authorisation and none has been given.
3. **`cb_order` is the identity permutation, not a turn order**, because
   nothing sorts it. A test pins the identity so the day initiative lands it
   fails and says so.
4. **The RNG is seeded and never drawn from.** The seed is fixed; M2-F.2 must
   decide the entropy source when the first mechanic draws.
5. **The AI class is recorded and nothing dispatches on it.** A host test
   asserts no production module names a `BT_AI_*` constant.
6. **`bt_ehit` is still written in three places and never read.** No damage
   reaction renders; it remains deferred.
7. **The authentic Mesen run cannot prove the stale-state cases.** No gesture
   can produce a wounded enemy, a stale mark or an applied status, because no
   mechanic writes one. That those are *cleared* by a replacement is proven by
   injection — instrumented, in `test_emulated_combat.py` and the controls —
   and instrumented evidence may never be cited as describing unmodified
   gameplay.
8. **The party preservation observable authentically is byte-identity, which
   re-derivation would also satisfy** while no mechanic writes a party `cb_*`
   field. `break_combat_party_rederived.py` is the control that distinguishes
   them, with an injected value.
9. **An NPC's position is still not preserved across a battle**, inherited and
   unchanged.
10. **SELECT in exploration still cycles the diagnostic benchmark
    populations**, inherited from M2-E and carried forward as a maintenance
    obligation: diagnostic controls must be separated from gameplay controls
    before a demo release.
11. **Simultaneous production text rendering and world streaming remains
    unqualified**, inherited and untouched.
12. **Far-call nesting remains designed-safe and unqualified.** M2-F.1 adds a
    second far call per `battle_compose` and both are sequential; the measured
    nesting peak is 1.

---

## 8a. Reproducibility and artifact identity

`make validate` performs a complete second build and compares byte for byte.
Both targets pass:

| artifact | SHA-256 | second build |
|---|---|---|
| production ROM | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` | **identical** |
| production PRG | `ab86c9fb79ab04726dc63a72ad055c497f847127a3fe2e6af57127826e81db1d` | identical |
| production CHR | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` | identical |
| diagnostic ROM | `57f26168983c9f01ffc6ebd7047cef63f079acc0d75bad1418750faebe1c21bd` | identical |

**THE CHR HASH IS THE A28 EVIDENCE.** `c14cf5ea…` is the value from before
M2-F.1, so "no CHR allocation" is established byte-for-byte rather than by
inspecting a table.

### The Executive candidate package

`release-m2f1-candidate/` — ROM, manifest, `PACKAGE.json`, `SHA256SUMS.txt`,
README with the playtest guide and reproducible build instructions, and
**38 captures**.

**A CAPTURE IS ATTRIBUTED BY THE ROM HASH ITS OWN RUN RECORDED.** The first
version of the packager took every PNG in the evidence directory, and 78 were
from the 022-B dispatcher-candidate runs against ROMs that no longer exist,
while the README called them frames the emulator rendered as the item passed.
The mtime guard that replaced it was better and still wrong: `make validate`
rebuilds, so the ROM becomes *newer* than captures that are perfectly valid
for it and every one would have been dropped silently. Each Mesen item records
its own `rom_sha256`, which answers the attribution question exactly — were
these frames rendered from **these** bytes. This run: **38 accepted, 60
excluded as another build's**, and the count of exclusions is printed and
recorded in `PACKAGE.json` rather than hidden.

Two statements in the playtest guide were corrected per item 7: the battle's
actor selector is a **demonstration of the name highlight, not a turn-order
system**, and victory, defeat and battle outcomes belong to **M2-F.7** rather
than M2-F.6, which is rewards and drops.

---

## 9. Acceptance matrix — A01–A30

Assignment 022-C §17. **A partially completed criterion is not reported as
passed**: three criteria were partial when the matrix was first drafted and
are recorded in §9.1 with what was added to close them.

**A20, A22 AND A23 WERE BLOCKED AND ARE NOW RESOLVED.** An earlier draft of
this matrix marked all three PASS from the inventory reconciliation and from
partial evidence; per the final disposition item 5 they were demoted to
**BLOCKED** until their runs existed, and the runs have now landed:

| | result |
|---|---|
| complete regression gate | **1,394 / 1,394, 0 failed, 0 errored, 0 skipped**, inventory reconciled, artifacts unchanged, 1,843.5 s |
| authentic Mesen qualification | **48 items, 3,325 checks, 0 items failed** |

Both ran against ROM `d0f4dab7…`, recorded in the gate report and in every
Mesen item's JSON.

| ID | Criterion | Verdict | Evidence |
|---|---|---|---|
| A01 | Candidate B architecture adopted in ordinary production builds | **PASS** | `src/world/battle_entry.s` — the state-driven rule is the production dispatch, adopted at `0248031`; `HostBattleSceneContract`; §2 above |
| A02 | Synthetic execution probe absent from production execution | **PASS** | `src/world/combat_probe.s` deleted at `0248031`; **zero** `cp_resolve` / `cp_frames` / `combat_probe` symbols in `build/jrpg-engine-demo.map`, measured; `qualify_dispatch_ordering.py` reports the bank-5 column as ABSENT rather than zero |
| A03 | Corrected resource metadata applied and verified | **PASS** | `config/engine-demo.json`; `HostResourceMetadataTruthful` (7 tests), `HostM2f1ResourceMetadata` (8) — measured against the linker map and the built CHR, never against another document |
| A04 | Bank-6 resource relocation preserved | **PASS** | `BTRES` 3,417 bytes in bank 6 linked at `$A000`; the lifecycle trace observes **window B holding bank 6 for every frame of the battle**; `evidence/m2f1-combatant-state/lifecycle.txt` |
| A05 | Exactly eight additional permanent RAM bytes allocated | **PASS** | BSS 686 → **694**; `HostBaselineRamAddresses.test_the_eight_authorized_bytes_are_exactly_eight_and_at_the_end`; `tools/resource_report.py` |
| A06 | RES/LCK initialized, validated and persistent | **PASS** | `EmulatedPartyResLck` (7 tests); persistence across a whole battle by `EmulatedCombatPartyPersistence` |
| A07 | Existing RAM addresses preserved | **PASS** | `HostBaselineRamAddresses` — the eight bytes are at the END of BSS **because** declaring them beside the other party arrays relocated 24 `bt_*` addresses, which §18 makes a stop condition |
| A08 | Overlay boundary remains exactly 288 bytes | **PASS** | `ram_world.s` link-time assertions on `$04A2`, `$05C2` and `$0120`; `HostCombatOverlayLedger.test_the_model_is_entirely_inside_the_m2e_overlay` |
| A09 | Combat layout occupies exactly 235 bytes | **PASS** | `.assert CBV_SIZE = 235` and `cbv_last = $058C`; `HostCombatOverlayLedger` — 9 tests including no-two-fields-share-a-byte and no-gap |
| A10 | Remaining 53 overlay bytes preserved | **PASS** | `.assert CBV_SIZE + CBV_SPARE = BOV_SIZE`; the ledger test asserts `bov_last − cbv_last == 53` |
| A11 | Protected 13-byte unreserved surplus preserved | **PASS** | `tools/resource_report.py` — surplus **13**, VERDICT **HELD**; `test_internal_ram_still_has_documented_headroom` |
| A12 | All eight combatant slots correctly initialized | **PASS** | `EmulatedCombatInitialization` (13 tests) in the gate, including the whole-model completeness check by poison difference; corroborated on an unrelated emulator by **`world-combat`, 925 checks, 0 failed**, which compares the party half against `pty_*` read from the same RAM on the same frame |
| A13 | Sparse and empty slots handled correctly | **PASS** | enemy half reachable (WARDEN, COLOSSUS leave three slots empty) — `test_an_enemy_slot_beyond_the_formation_is_empty`; party half **injected**, because the shipped roster fills all four slots — `test_an_unoccupied_party_slot_becomes_an_empty_combatant`, `test_the_occupied_slots_either_side_are_unaffected`. See §9.1 |
| A14 | Independent enemy-instance state established | **PASS** | `test_a_formation_that_repeats_a_definition_gets_independent_instances` — FOUR GRUBS is four instances of one definition, and the test refuses to pass if no authored formation repeats one |
| A15 | Persistent party HP and MP preserved | **PASS** | `EmulatedCombatPartyPersistence` (4 tests) — entry, replacement and a whole battle, plus the absence of any `cb_mp_*` symbol. See §9.1 |
| A16 | Initial alive/KO state correct | **PASS** | `test_a_member_at_zero_hp_enters_incapacitated` (LIVE and not ALIVE) with `test_a_member_above_zero_hp_enters_alive` as the discriminating other side; **injected**, because nobody in the roster is at zero HP. See §9.1 |
| A17 | Status, mark, action and round state initialized safely | **PASS** | `test_every_volatile_field_starts_cleared_and_the_mark_is_the_sentinel`, `test_no_action_is_in_flight_and_the_slot_fields_are_the_sentinel`, `test_the_turn_order_is_the_identity_permutation` — and every slot-valued field is `$FF`, not 0, because 0 names a real combatant |
| A18 | Real bank-5 initialization execution demonstrated | **PASS** | `evidence/m2f1-combatant-state/lifecycle.txt` — window A observed holding **bank 5**, `cb_initialize` executed, **2,156 cycles** at entry and **844** at a replacement; `HostCombatBankDiscipline` |
| A19 | Existing far-call and NMI constraints preserved | **PASS** | nesting peak **1** across the whole trace; `test_the_initializer_makes_no_far_call` forbids `combat.s` naming `far_call`/`far_bank`/`far_addr` at all; the NMI's call tree is untouched and reads no PRG window |
| A20 | Overlay acquisition and reconstruction qualified | **PASS** | gate: `EmulatedBattleReturnLifecycle` and `EmulatedOverlay*` inside 1,394/1,394. Mesen: **`overlay-fixture` 205 checks, 0 failed** and `world-overlay` 58/0 — the fixture item **failed on the first run** because its ROM predated `combat.s`, and that failure is retained in `evidence/m2f1-combatant-state/mesen-first-run-failures/` |
| A21 | Diagnostic formation replacement correctly synchronized | **PASS** | the frame classification in §4.2 and `EmulatedCombatFormationReplacement` (6), both run and observed; `break_combat_redraw_cleared_early` and `break_combat_newform_never_raised` as discriminating controls; `world-combat` drove **four replacements across four formations** with the model re-checked after each |
| A22 | Existing battle interface preserved | **PASS** | gate: `test_emulated_battle`'s 86 tests inside 1,394/1,394. Mesen: **`world-battle` 173 checks, 0 failed**, with rendered captures of all eight environment/formation scenes. Playback still **26 ANIM frames** (§4.6) |
| A23 | Complete inherited regression obligations satisfied | **PASS** | **1,394 / 1,394, zero failed, zero errored, ZERO SKIPPED**, inventory reconciled as set algebra with duplicates fatal, artifacts verified unchanged before and after. `evidence/m2f1-combatant-state/gate_1394.log`. §4a reconciles 1,287 + 100 − 2 = 1,394 |
| A24 | Required negative controls discriminating | **PASS** | §5 — **seventeen of seventeen**: fourteen for §14 (which requires thirteen) and three more for the final disposition's item 4, covering the A13, A15 and A16 paths no existing control reached |
| A25 | No observed rendering-enabled writes outside vblank | **PASS** | **0 of 1,308**, and 0 after a partial drain; `evidence/m2f1-combatant-state/water_vblank_full.txt` |
| A26 | Water-vblank margin at least 100 cycles | **PASS** | **112 cycles**, the minimum across all four workloads, against a threshold of 100 (§4.5) |
| A27 | No material timing regression | **PASS** | worst battle frame 19,873 idle with zero deadline misses; queue high-water **48 of 84** unchanged; water margin **improved** 109 → 112; playback duration unchanged at 26 |
| A28 | No unauthorized fixed-bank or CHR consumption | **PASS** | bank 63 **4,290 of 4,295** — draw **63 of 68**; CHR **byte-identical**; `HostCombatBankDiscipline.test_the_fixed_bank_draw_is_inside_its_authorisation` |
| A29 | Reproducible production ROM and verified artifact identities | **PASS** | clean isolated build of `6571598` → `d0f4dab7…`, byte-identical to the Executive-validated artifact; `make all` reproduces it again; **`make validate` passes and `check_determinism --target world` reports `nes/prg/chr` all identical across a complete second build**; all prior release packages verified unchanged |
| A30 | No implementation of M2-F.2 or later gameplay mechanics | **PASS** | `rng_calls` **0** after a full dispatch; no production module names a `BT_AI_*` constant (host test); `cb_order` is the identity permutation; `bt_ehit` still written and never read; §8 limitations 1–6 |

### 9.1 The three criteria that were partial, and what closed them

**None of these was a defect in the implementation.** All three were gaps in
the *evidence*, and each was found by working the matrix rather than by a
failing test — which is the matrix doing its job.

| ID | why it was partial | what closed it |
|---|---|---|
| **A13** | `init_party`'s `empty:` branch is **unreachable through gameplay**: the shipped roster occupies all four party slots. Tests that looped over occupied slots would have reported A13 passed while never entering the branch | `EmulatedCombatSparseAndIncapacitated` vacates slot 2 by injection, **poisons its twenty model bytes with `$5A` first** so that "written" is distinguishable from "already zero", and separately asserts slots 0, 1 and 3 are unaffected — a hole must not skip the slots above it |
| **A16** | `init_party`'s `down:` branch is likewise unreachable: nobody in the roster is at zero HP, so `CB_F_ALIVE` was always set and a test asserting the HP/ALIVE correspondence never exercised the false case | an injected zero-HP member, asserted **LIVE and not ALIVE**, with `test_a_member_above_zero_hp_enters_alive` as the discriminating other side so the pair cannot both pass on a build that never sets the bit |
| **A15** | every existing test compared `cb_*` against `pty_*`, which is **symmetric**: it would pass equally if the initializer had written the party arrays to match the model. Nothing asserted the direction | `EmulatedCombatPartyPersistence` snapshots every party byte across an entry, a replacement and a whole battle. **MP is the sharpest case**: the model has no MP field, so the test also asserts the absence of `cb_mp_*` — without that, "unchanged" would only mean "not changed this run" |
