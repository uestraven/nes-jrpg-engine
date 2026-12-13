# M2-F.1 — Combatant Initialization and Battle State: qualification

> **STATUS: qualification in progress.** Assignment 022-C, its interim
> implementation review, and the final qualification authorization. The
> implementation is **provisionally accepted**; this document is the
> qualification record and is not an acceptance.

| | |
|---|---|
| implementation revision | **`78ed83b`** — the last revision in which production source changed |
| documentation revision | `6571598` and later — comment and record corrections only |
| production ROM | **`d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`** |
| clean-build reproduction | a clean isolated build of `6571598` reproduces the ROM **byte-identically** |
| Executive validation | **PASS, ten of ten criteria, no observations or reported defects** |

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
| added by M2-F.1 and 022-C.2 | **+100** |
| renamed (same test, new name — not a net change) | 2 |
| **final inventory** | **1,385** |

1,287 + 100 − 2 = 1,385, and the arithmetic closes exactly. The authoritative
count is `tools/gate_runner.py --list`, which reconciles the inventory as set
algebra over test identifiers where missing, duplicated and unexpected are
each fatal.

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

## 5. Negative controls — fourteen, all discriminating

022-C §14 requires thirteen; fourteen were written and the sweep is recorded
in `evidence/m2f1-combatant-state/control_sweep.txt`.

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

**`identity_comparison` is the sharpest control in this milestone.** With the
rejected design applied, **all seven `EmulatedBattleComposition` tests pass**
and all six formation-replacement tests fail. Every composition oracle, every
tile-index check and every rendered frame is blind to a wounded creature
carried forward under a fresh one's identity — only the injected-state tests
see it.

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
