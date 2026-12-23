# BPI-002 — differentiated combat presentation

Work packages A through E, implemented and measured. Nothing is integrated,
tagged or published.

| artifact | SHA-256 |
|---|---|
| Celestina game ROM | `070b2434fa0a6920278195003bb8455fc043b0e00b4b6658c71fba2be356ae54` |
| engine demonstration ROM | `3fd098ec34de9d1a1a9f1abeec768ea0dc4a322305e76b9306a9408996e798f2` |

The accepted M2-F.7 artifacts (`310d7e9c…` and `d4d1c382…`, tag
`m2f7-complete`) are preserved and unchanged.

---

## 1. What was asked and what was built

| work package | state |
|---|---|
| **A** battle graphics scalability assessment | complete — `evidence/bpi002/assessment/` |
| **B** data-driven animation architecture | **production** — `src/world/battle_fx.s` |
| **C** production animation effects | **production** — three shapes, ten families |
| **D** Resonance artwork | **production** — three sigils redrawn, a reaction effect |
| **E** combat completion safeguards | **production** — `sched_only` holds on `cb_outcome` |

The resource request Headquarters approved was **bank 4 to 4,584 and bank 6 to
4,226**, measured in a feasibility build rather than estimated. The shipped
implementation is **bank 4 4,583** and **bank 6 4,222** — inside both, with
one byte and four bytes spare respectively, and **zero new RAM, zero-page,
overlay, CHR reservation or palette allocation**.

---

## 2. The architecture: an index chain, not a branch per ability

§4 asks the engine to select animation behaviour from authored presentation
metadata rather than growing an assembly branch per ability. Every step of the
selection is a table read:

```
bt_abil_family[ability] -> a family, 0..9
bt_fx_tile[family]      -> the family's SHAPE, as its first frame's tile
bt_fx_frames[family]    -> how many frames it plays
bt_fx_cells[family]     -> how many 8x8 sprites a frame draws
bt_fx_off[family]       -> where its cells start in the packed layout
bt_fx_layout[...]       -> (dx, dy) per cell, from the target's anchor
bt_fx_elem_pal[element] -> the sprite palette the element is drawn in
bt_fx_flip[cell]        -> the OAM flip bits for that cell
```

Adding an ability adds a table row. Adding a presentation family adds a row
and nothing else. **`bt_abil_family` is DERIVED** from each ability's authored
`kind`, `element`, `target` and `hits` — so no ability record was edited and no
provisional assignment or balance parameter moved to pay for the feature, which
is the same reasoning F6-UI-001 used to split MAGIC from SKILL at build time.

The ten families are PHYSICAL, SKILL, MAGIC, MAGIC_GROUP, HEAL, STATUS,
REVIVE, DEFEND, ITEM and REACTION.

### 2.1 Three shapes, not ten animations

**The sprite pattern table has ELEVEN spare tiles and work package A's
assessment said nineteen.** The compiler's own budget check corrected it in one
build:

```
error: assets/world/battle/battle.json: 40 frames and 17 icons encode to
4112 bytes, over the 4096-byte sprite pattern table at CHR units 16..19
```

Forty poses at six tiles each is 240, plus two indicators and three Resonance
sigils is 245 of the 256 a tile index can name — and 4 KiB is exactly 256
tiles, because MMC3's R2–R5 map precisely the sprite pattern table and there is
no fifth window to add. An earlier draft still gave each family its own frames
and wanted **102** tiles.

What makes a family recognisable turned out to be mostly free, and none of it
is pixels:

* **the cell LAYOUT is bank 6 data.** A slash that crosses a creature, a burst
  that blooms from its centre and a reaction that converges on it are three
  animations from offsets.
* **the FLIP is an OAM attribute bit, derived from the cell index** — none,
  horizontal, vertical, both — so four copies of one *quadrant* tile meet at a
  corner and form a complete radial burst.
* **the PALETTE is a per-sprite attribute**, which is what carries the element.

So: three shapes of three frames is **nine** tiles, with two spare. Three
frames is also better pacing than four rather than a compromise — `bt_timer`
runs 48 frames, so three steps are sixteen frames each and the effect spans the
whole action, where four eight-frame steps ended two thirds of the way through.

### 2.2 All the cells of a frame share one tile

**That is not a saving; it is what makes an out-of-range tile
unrepresentable.** The feasibility prototype gave each cell its own tile, so
the stride was `frame * cells` — and a family drawing more cells than its
shape's artwork provides reads straight past the end of that shape into the
next one. `BT_FX_SKILL` draws three cells from a shape with no per-cell
artwork at all and would have done exactly that, silently, rendering a
perfectly plausible wrong frame.

With the tile shared, the only index into the sheet is the frame, which
`bt_fx_frames` bounds — and the runtime loses a multiply.

---

## 3. BPI05: the element is the colour

Every sprite palette is `0F <body> 27 0F`: colour 2 is `$27` in all four and
colour 3 is black in all four, so **colour 1 is the only entry that differs** —
`$11` blue, `$15` red, `$1A` green, `$18` olive. Where a shape puts its mass
therefore decides whether a palette can recolour it:

| shape | mass | reads as |
|---|---|---|
| SWEEP | colour 2 | the same bright orange in any palette — a physical strike has no element and must not pretend to one |
| BLOOM | colour 1, colour-2 core | the element: fire red, ice blue, dark olive, neutral green |
| SPARK | both | an elemental event that must also read as distinct from the spell that triggered it |

`bt_fx_elem_pal` is eight bytes indexed by the authored element, so it costs
the same whatever the content authors. **This is a selection among the four
palettes that already exist and not a palette allocation**: each belongs to a
character sheet and none of them moves.

Measured on the real PPU, through authentic controller input:

| scenario | shape | cells | palette | flips |
|---|---|---|---|---|
| ordinary ATTACK | sweep | 2 | 2 (neutral) | `$00`, `$40` |
| FLAME (fire, single) | bloom | 4 | **1 (red)** | all four |
| BLAZE (fire, group) | bloom | 4 | **1 (red)** | all four |
| a heal (no element) | bloom | 2 | 2 (neutral) | `$00`, `$40` |
| FLURRY (multi-hit skill) | sweep | 3 | 2 (neutral) | `$00`, `$40`, `$80` |

Frames 0, 1 and 2 were shown in order in every case, at `bt_timer` 47, 31 and
15. `tools/measure_action_effects.py`, evidence in `evidence/bpi002/effects/`.

### 3.1 The anchor is the sigil's, and the layout is what corrects for it

`bt_mark_pos_any` is reused rather than copied — a second copy of the position
arithmetic is the shape this project has paid for six times — but it answers
where a *sigil* goes: eight pixels above a selection cursor that sits **off the
creature's right edge**. An effect drawn at the raw anchor therefore sits
beside its subject rather than on it, and **that is what the rendered frame
showed**: the attack chevron appeared above and to the right of the GRUB it
struck, with every OAM entry correct and every oracle passing.

The correction is a **per-family bias in the emitted layout**, which costs
nothing because the layouts are bank 6 bytes. **The vertical bias is derived
and exact; the horizontal one cannot be.** The compiler places an enemy's
cursor four pixels above the vertical centre, so `+8` centres an 8-pixel cell
for *every* creature size — a host test asserts that against each authored
formation. The horizontal equivalent would need `-w*4 - 4`, which is −20 for a
32-pixel creature and −44 for an 80-pixel one; **−24** centres the 32s, sits
left of centre on the 48s and inside the left third of the 80s, which is the
best a size-independent offset can do and is why the figure is not −20.

A party member is 16×24 at `(x, y)` with its anchor at `(x−8, y−8)`, so the
ally bias is `(+8, +16)`: a two-cell effect spans the member's width exactly
and sits across its middle.

---

## 4. Work package D: the Resonance artwork

The three sigils are redrawn with their mass in **colour 1**, so the same
`bt_fx_elem_pal` recolours them — fire red, ice blue, dark olive — and
`bt_draw_marks` reads that table instead of the icon palette constant. Before
this they were drawn in colour 2 and read as the same orange whichever palette
they were given, which is why 026-C could distinguish them only by silhouette.

**BPI12 asks for shape *and* colour, so the silhouettes were sharpened too**,
and they are three different *kinds* of outline so that each survives being
reduced to one colour:

* **fire** — a teardrop flame: narrow apex, wide rounded base, hot core offset
  to the right so it does not read as a symmetrical gem.
* **ice** — a six-point star: two diagonals and a horizontal bar, hollow
  between the arms.
* **dark** — an **open crescent**, the one silhouette of the three with a hole
  in it. The filled lozenge it replaces read as a gem rather than as a mark,
  and against a creature's body it lost its outline entirely because every
  pixel of it was colour 3.

The reaction effect is the SPARK shape, and it **replaces** the ability's own
effect rather than adding to it: a second simultaneous effect would put eight
effect sprites on the field where four are budgeted, and a reaction that merely
added sparkle to the ordinary burst would not read as a different event.

**Its trigger is `act_react_src`, not `AF_REACTION`** — the distinction
026-F-R1 established for the outcome message. `AF_REACTION` is in
`AF_PER_ENTRY`, so the top of every entry clears it and a multi-entry action
whose first entry reacted would show nothing from the second entry onward;
FLURRY is three hits, which is exactly that case. Its colour is the element of
the mark it consumed, read from `act_mark_roll`, which `reso_claim` already
records for VP14 — so the reaction's colour costs no new state.

---

## 5. Work package E: a concluded battle schedules nothing

`sched_only` returns while `cb_outcome` is non-zero. The existing `anm_kind`
hold covers a presentation in flight and this covers the interval *after* one,
which is the combat-completion safeguard the delegation asks for. Measured at
**0 RNG draws across 400 held frames**; `EmulatedVictoryWaitIsIdle` is the
committed oracle.

---

## 6. Resources

| bank | before | after | ceiling | spare |
|---|---|---|---|---|
| 4 (BANK04, presentation) | 4,430 | **4,583** | 4,584 | 1 |
| 5 (BANK05, execution) | 5,922 | **5,936** | 5,950 | 14 |
| 6 (BTRES, battle resources) | 4,102 | **4,222** | 4,226 | 4 |
| 62 + 63 (fixed) | — | unchanged | — | — |

**Zero new permanent RAM, zero-page, combat overlay, CHR reservation or
palette.** The sprite pattern table goes from 245 of 256 tiles to **254**, two
spare.

### 6.1 Two recoveries, so the request was not reopened

The first build measured **bank 4 4,594 and bank 6 4,238** — ten and twelve
bytes over. Both were recovered rather than escalated:

* **packing the cell layouts behind an offset table.** Fixed-width rows of four
  cells for ten families is 80 bytes, of which the families use 27 cells: 26
  bytes of padding. Packed plus a ten-byte offset table is 64 — **sixteen
  fewer** — and the runtime reads `bt_fx_off, y` in three bytes where the shift
  it replaces was four. The twelve bytes over in bank 6 were exactly the
  element-palette and flip tables.
* **taking the target's anchor before the family.** `bt_mark_pos_any` clobbers
  `tmp0`–`tmp4`, so a tile computed before it must be parked above `tmp4` and
  copied into `tmp2` for `ms_draw_8x8`. Reordering lets the tile live in
  `tmp2` directly and costs a wasted position call on the frames after a short
  effect has finished, which is cycles rather than bytes.

A further three came from sharing the exits: the two entry guards share one
`rts` and the finished test shares the cell loop's. **ca65 decided where that
split falls** — `Range error (136 not in [-128..127])` — which is recorded at
the site.

### 6.2 The per-scanline sprite bound

A computed bound over **every (formation, target, family) combination** the
content can reach: **7 of 8**, on scanline 53 of FOUR GRUBS. It is pessimistic
by construction, because VP13 suppresses the struck combatant's own sigil while
its action plays, so "every combatant marked *and* an effect drawn on one of
them" is not a state the runtime reaches.

**The marks-only figure is unchanged at 5** and is reported separately, because
`EmulatedResonanceOccupancy` confirms that one independently on the real PPU
and collapsing the two into one number would quietly retire the measured
confirmation. The measured figure while an effect is up is **4**.

---

## 7. Four defects and a palette limit, and not one found by reading the code

### 7.1 The sprite pattern table had eleven spare tiles, not nineteen

§2.1. The assessment's figure was wrong and the compiler's budget check caught
it the first time an effect sheet was compiled against it. Nothing had rebuilt
the artifact between writing the figure and using it.

### 7.2 Every ordinary ATTACK drew fire magic's bloom, in red, for 47 frames

**`act_ability` is zeroed at battle initialization and cleared to ZERO at
retirement — a value that is IN RANGE.** So a dispatch that consults the index
without first asking whether the command kind is MAGIC or SKILL reads ability
0, which on this content is FLAME.

`abil_current` is the project's one definition of "is this an ability" and its
own header predicts this in as many words — *"an ATTACK that consulted it alone
would read ability 0 — FLAME — and pay 4 MP for a sword swing"* — and it was
reproduced anyway. `abil_current` is in bank 5 and invariant 11 forbids the
call, so the pair is read again in bank 4: the `status_confused_p` /
`cb_sync_actor` case, with both sites comparing the same generated constants.

**Every table in the package was correct.** The bloom animated perfectly, drew
its four cells at the authored offsets, showed its three frames in order and
used all four flips. `break_fx_ability_without_kind.py` restores it and is the
sharpest control here: with it applied, the flip oracle, the cell-position
oracle and the whole combat-initialization suite **pass**.

### 7.3 Two composition defects, found by rendering the artwork

Both were invisible in the authored grid and obvious in the composition:

* **the sweep's mirrored halves met four pixels apart.** The stroke ran corner
  to corner but petered out at column 5, so the pair composed as `\ /` — two
  diverging scratches rather than one strike.
* **the reaction's four chevrons converged on nothing.** At the corners of a
  24×24 box their convergence points are sixteen pixels apart, so the third
  frame's flash appeared *twice*. Four quadrant cells of a 16×16 box have
  their inner corners adjacent, which is where a converging effect must be.

This is 020-D's lesson again — verify artwork by what is *rendered*, not by
what is drawn.

---

## 8. Qualification

| tier | result |
|---|---|
| host | **804 / 804**, zero skips |
| engine gate | **1,702 / 1,704, composed — see §8.2** |
| `EmulatedActionEffects` | **7 / 7** |
| `HostBattleEffects` | **17 / 17** |
| engine Mesen | **55 items / 3,680 checks / 0 failed** |
| game Mesen | **26 items / 2,500 checks / 0 failed** |
| game regression | **91 / 91** |
| `world-battle-fx` (Mesen, AUTHENTIC) | **11 checks, 0 failed** on BOTH ROMs |
| negative controls | **3 patches, 3 discriminating, 0 not proven** |
| effect measurement | 5 families, 0 failures, exit 0 |
| determinism | **byte-identical**, a complete second build of both targets |

### 8.0 The rendered demonstration

`world-battle-fx` is a new Mesen item, AUTHENTIC, driving ordinary attacks
through the controller. **The claim is a PIXEL claim made by DIFFERENCE** —
the effect's own OAM box must render differently with the effect up and with it
gone — because an OAM entry is not a pixel: M2-D's command cursor was set in a
variable and drawn nowhere, 020-D's enemies had every tile index right and were
invisible, and this module's own first build drew fire magic's bloom for every
sword swing with every table correct. **No palette index is compared against a
screen pixel**, which is the vacuous shape 020-E.1 recorded.

Measured: 2 turns driven, 47 playback frames, **3 effect steps, 3 tiles, 2
cells peak, 1 palette, 2 flips**, and sequential captures of each step written
as the frames the run rendered.

**It needed three attempts and each failure is worth recording.** A single
press with a fixed window measured *zero* effect sprites on a build where five
families plainly draw: the turn was consumed (`act_actor` 0 → 255 across one A
press) and `bt_phase` stayed at MENU for the whole 600-frame window, after
which the next actor owned an interactive turn and nothing pressed anything.
**A harness that waits on one action is waiting on a scheduler it is not
driving** — the same shape as 026-F-R2's "a refused cast consumes no turn". The
item drives every turn it is offered now, as `world-battle-anim`'s own loop
does. The third attempt failed on exactly one frame outside playback, which is
OAM's own lag and the bound the emulated oracle already uses.

### 8.1 The controls, and what each leaves standing

| control | must fail | must pass |
|---|---|---|
| `fxabilkind` | the ATTACK-draws-a-slash oracle | the flips, the cell positions, `EmulatedCombatInitialization` (13) |
| `fxanchor` | the cell-position oracle | the frame order, the ATTACK oracle, the flips |
| `fxpalette` | the fire/neutral palette oracle, the ATTACK oracle | the frame order, the cell positions, `HostBattleEffects` (14) |

**All three break something no tile-reading oracle can see**, which is the
whole reason they exist: under each the effect still appears, still animates
through all of its frames, still draws the authored number of cells and still
uses the authored flips.

**One of them failed to build first and that failure is retained.**
`break_fx_flat_palette.py` pinned the palette to `BT_ICON_PALETTE`, which is
emitted to the *data* include that only `battle.s` may include — `Symbol
'BT_ICON_PALETTE' is undefined`, reported as `BUILD FAILED`, which says nothing
about the oracle. A literal 3 is a real sprite palette no applied element maps
to, so both halves of the claim see it.

### 8.2 TWO GATE FAILURES, BOTH EXPIRED PREMISES, AND BOTH RETAINED

**The complete gate found both and nine targeted suites passed on them.** The
first run came in at **1,702 of 1,704** with the inventory otherwise reconciled
— 0 missing, 0 duplicated, 0 unexpected, 0 errored, 0 skipped — and neither
failure is a defect in the engine.

**`test_every_party_size_composes_the_right_sprite_count`.** It excluded the
two *indicator* tiles by index, and **its own comment said a future test must
not reintroduce that conflation for the Resonance mark**. BPI-002 added nine
more sprite tiles, so a party of three composed **20 "party" sprites where 18
were expected** — two of them the attack slash. The boundary is **derived** now
rather than enumerated: the asset compiler lays the sheet out as poses,
indicators, effects, sigils, so every party pose tile is below the *first*
indicator and a tenth sprite kind cannot break it.

**`test_bank_four_and_six_occupancy_is_measured`.** The bank 4 record said
4,580, which was the occupancy *before* the command-kind test of §7.2 was
added. The record is a resource record and lagging it by three bytes is exactly
what that test exists to catch.

**Both ROMs are byte-identical after the corrections** — one is a test and the
other a prose field — which is why the package and every figure above still
stand. Re-verified standalone: `EmulatedBattlePartySizes` **2 / 2** and the
host tier **804 / 804**.

**This evidence is COMPOSED and may not be reported as a single figure.** That
is M2-F.4's disposition and 027-H's §4a precedent: a first gate run that failed
is retained, the affected classes are re-verified standalone, and the two
results are quoted as two results. A clean 1,704 / 1,704 run has **not** been
performed.

### 8.3 One stale control anchor, repointed

`break_reso_invisible_mark.py` anchored on `lda #BT_ICON_PALETTE` in
`bt_draw_marks`, which the per-element palette replaced.
`HostPythonDriverControlAnchors` caught it in the gate's host tier, which is
what that class exists for.

### 8.4 `make fx-feasibility` is RETIRED

`battle_fx.s` is in `WORLD_OWN` and the `BPI002_FEASIBILITY` gate is gone, so
the target would link the module twice and fail at the link rather than measure
anything. It is kept as a recipe that says so, with the figures it produced
cited here — a target that quietly vanishes is indistinguishable from one
nobody noticed was stale.

### 7.4 The slash's contrast over a yellow creature is a palette limit

Found the same way as §7.3, by looking at the **game's** rendered frame rather
than the engine demonstration's. The SWEEP's mass is colour 2 because a
physical strike has no element and must not pretend to one — and colour 2 is
`$27` in all four sprite palettes, by the same arithmetic that gave 020-E.1 its
"there is no brighter option": entry 2 is `$27` in every palette and entry 3 is
black in every one.

Over MEADOW's grass the chevron reads clearly. Over the **Thorn Hare's own
yellow body** it is modest — the `$27`/`$28` adjacency `ind_cursor` already
records, in a new place. The stroke was re-authored with a **closed black edge
on both sides**, which is what made the cursor findable beside a grub and does
the same here; the first version edged only the upper-left of the band and was
measurably worse.

**The residual is not fixable without a decision.** Moving the sweep's mass to
colour 1 would let a palette recolour it, but with four palettes and four
elements the content uses, `none` must then take green or olive — both of
which are worse over grass — and it would collide with ice, which a host test
forbids precisely so that fire and ice cannot read alike. The alternatives are
a larger slash (more sprites) or spending a palette on physical strikes
(a reservation). **Both are Executive decisions and the playtest is where they
belong**, so the limitation is stated in the package rather than pre-empted.

---

## 9. What this does not do

* **No mechanic moves.** The module reads `act_ability`, `act_target`,
  `act_react_src`, `act_mark_roll` and `bt_timer`, and writes OAM. Damage, RNG,
  costs, initiative, status probabilities and Resonance mechanics are not
  reachable from it, which is §4's separation of resolution from presentation
  timing stated as a property of the module rather than as a promise.
* **No balance parameter is touched.** `bt_abil_family` is derived from
  metadata the content already authors.
* **The horizontal placement bias is a compromise, not a fit.** −24 overlaps
  every authored creature size and centres only the 32-pixel ones. A per-size
  anchor would need the creature's width at run time, which bank 4 has one byte
  of room for.
* **Elemental distinction is palette and layout, not separate artwork.**
  Distinct per-element *shapes* would need sprite capacity that does not exist
  without displacing approved character artwork. Headquarters approved the
  request with that caveat stated.
* **ITEM's family is unreachable**, because no item mechanic exists. Its row is
  present so the table is a dense range; nothing drives it.
* **DEFEND, STATUS and REVIVE are reachable but unmeasured here.** The five
  families §3 tabulates are the ones the shipped party can reach with an
  affordable ability inside the measurement budget; the others are exercised
  only by the table-level checks.
