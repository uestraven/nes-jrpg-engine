# M1 closure record

**Status: ACCEPTED.** Assignment 016 §1 records architectural acceptance of
all six M1-F integration dispositions and directs this record be marked
accepted.

**All documented limitations are retained**, §1 naming these explicitly:
the 16 × 15 minimum and 128-metatile maximum map dimensions, the individual
and aggregate map-storage limits, the existing camera seam and background
mask, the **reachable vertical-streaming hazard with no observed displayed
consequence**, the animated-water timing qualification exception, and the
**sampled** 111-cycle vblank margin. §5 below is the full list and none of it
is withdrawn.

**The owner-accepted production ROM is preserved:**
`2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb`.

§1 also records that **no additional owner playtest or full regression
execution is necessary solely for documentation changes.** The acceptance
rests on the qualification of §3, which ran against these bytes.

| | |
|---|---|
| accepted baseline | `e54e4d4` |
| **merged / tagged** | **neither. Consolidation is PREPARED and VERIFIED but not published** — `M1_CONSOLIDATION.md`, and assignment 016 §2 withholds authorization |
| what follows | the **M2 architecture feasibility assessment**, `M2_FEASIBILITY.md`. **No combat implementation is authorised** |

---

## 0. The original proposal

What follows is the record as submitted for the final M1 architectural review
gate, unchanged except for this header and the acceptance above. Assignment
015-A §17's stop condition was honoured: it was submitted, not merged, not
tagged, and no M2 work began before authorization.

| | |
|---|---|
| **production ROM** | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| | **the owner-accepted artifact, byte-identical.** §16's condition for retaining the existing acceptance is met |
| diagnostic ROM | its SHA-256 tracks the commit **by design** — `build_id` appears only in `src/diagnostics/*`, which displays it — so its *contract* is what is preserved, not its hash |
| branch | `m1f-world-engine-completion` |
| **merged / tagged** | **neither. Not authorised** |

---

## 1. What M1 delivers

**A complete, qualified NES world engine, and a demonstration of it.** Not a
JRPG engine; the distinction is the first thing in the release package's
README and it is not a formality.

| Delivered | Milestone |
|---|---|
| the hardware contract, banking, frame scheduler, diagnostics | M0 |
| metatile rendering, palettes, the asset pipeline | M1-A |
| the player, movement, terrain collision, metasprites, animation | M1-B |
| two-axis scrolling, the 32×60 nametable ring, attribute streaming | M1-C |
| the entity system, measured capacity, the behaviour cache | M1-D.0 |
| connected environments, map transitions, the approved fade | M1-D.1 |
| production NPC management, map format 4 | M1-D.2 |
| entity collision at zero new per-entity RAM | M1-D.3 |
| buffered interaction dispatch | M1-D.4 |
| the integrated world — one connected component | M1-D.5 |
| animated background terrain at one mapper write per step | M1-E |
| the eastern camera-boundary correction | M1-E-A |
| **the integration assessment and its six gaps, closed** | **M1-F** |

**What M1 does NOT deliver, stated here so no reader has to infer it:**
dialogue, combat, inventory, equipment, character progression, quest state,
saving the player's position, music, or sound. `interact_update` publishes a
*reference* and flashes the screen. **That is not conversation.**

---

## 2. M1-F's dispositions

| Gap | Disposition | Production change |
|---|---|---|
| G1 no map scrolls on one axis only | closed on two **isolated test builds** | **none** |
| G2 only the eastern clamp was covered | closed: four clamps, four corners, plus the honest statement of which discriminate | **none** |
| G3 no clamped arrival on a scrolling map | closed on the fixtures, one per axis | **none** |
| G4 the compiler accepted 1×1 | closed: minimum 16×15, author-facing error | compiler only |
| G5 the supported maximum and capacity | closed, **and it contained a real limit** | compiler only |
| G6 `str_qpeak` is a peak | closed: host-side distribution | **none** |

**`M1F_REPORT.md` is the full account.** Two findings were not predicted by
the assessment:

1. **The height cap is 128, and the runtime decides it.** Six map-row lookups
   index a two-byte row-pointer table with an 8-bit `asl a` whose carry is
   discarded, so row 128 would alias row 0 — and each site's bounds check
   against `map_height` rejects rows past the end of the map while doing
   nothing about aliasing. A 200-row map would have rendered and collided its
   bottom 72 rows as its top 72. The compiler now refuses 129, the cap is
   pinned to its justification in the source, and **row 127 is qualified on a
   real ROM** rather than inferred.
2. **`stream_row` has no out-of-map boundary guard and the hazard is
   reachable.** At a vertical clamp it requests world tile row 60 of a 60-row
   map, once, for all sixteen quadrant columns. **No displayed consequence**,
   measured: the staged row is not on screen there and the northward traverse
   rewrites it first. §3 forbids a speculative correction and **the runtime
   was not changed.**

---

## 3. Final qualification

### The reconciled regression gate

| | |
|---|--:|
| **tests expected / executed** | **873 / 873** |
| passed | **873** |
| failed / errored / **skipped** | **0 / 0 / 0** |
| missing / duplicated / unexpected | **0 / 0 / 0** |
| expected failures / unexpected successes | 0 / 0 |
| wall clock, 4 workers | 1,811 s |
| production ROM after the run | **unchanged** |

**WHERE THE GATE RAN, PRECISELY.** On the tree at `8ba459f`. Three commits
follow it and they change **only** documentation, the release packager and the
generated package — `git diff --stat 8ba459f..HEAD` is seven files, none of
them engine source, a test fixture or a generator. **All three ROMs are
byte-identical to the ones the gate ran against**
(`2e14dbc3…`, `952fd457…`, `05a6f304…`), so every emulated and Mesen result
stands unchanged, and **the whole host suite was re-run at HEAD** — which is
what covers the tests that read those documents, `HostDocumentedTestsExist`
among them. Said this way rather than as "the gate passed at HEAD", because
those are different claims.

`make test-parallel`, the full inventory. **A gate run reports zero skips**,
and the recipe begins `unset JRPG_QUICK` so an inherited variable cannot skip
the three 36,230-frame stability runs. The runner reconciles its inventory as
set algebra over test identifiers, because a count alone would pass while
running one test twice and omitting another.

**The serial `make test` remains the reference and the fallback**;
`HostGateTargets` asserts it still runs the suite directly rather than
delegating. **Reproduce any parallel failure serially before believing it** —
no real regression has yet travelled the parallel path, so its equivalence is
established against passing runs only.

### Authentic Mesen qualification

| | |
|---|--:|
| items | **41** |
| checks | **1,801** |
| **items failed** | **0** |

Independent emulator, authentic execution mode: no emulated-memory writes, no
injected state, no cheats, no save states — the harness enforces that by
replacing those entry points, and authentic evidence is written to its own
directory.

**`world-stress`'s mapper assertions are the animation-aware ones**: R1-R7
must never drift at all, and R0 must be one of the banks the **asset
compiler** approved, read from the generated `WATER_PLAN`. Its bank
observations are **sampled** — periodic shadow samples plus the end-of-run
state — and are not an exhaustive record of every mapper write.

**`qualify_world_tear.lua` is retained as supplementary regression coverage
and a pass there is NOT a tear-free guarantee.** See §5.5.

### Determinism

| Target | Result |
|---|---|
| `make validate` — diagnostic ROM | **pass**: a complete second build, compared byte for byte |
| `make world-validate` — production ROM | **pass**: the same, and the ROM is still `2e14dbc3…` |

**Determinism comes from the toolchain and the generators, not from a fixup
pass.** Nothing is post-processed: the ROM `ld65` writes is the ROM that
ships, and no timestamp, hostname, path or build counter is in either ROM or
either manifest.

**The diagnostic ROM's SHA-256 tracks the commit by design** — `build_id`
appears only in `src/diagnostics/*`, which displays it — so what is preserved
there is its *contract*, asserted by the suite, not its hash.

### Resource contracts

| Contract | Measured | |
|---|--:|---|
| production CPU, 4,500 cycles | **4,644** | **+144** |
| 8-active / 3-rendered synthetic, 3,750 | 4,602 | +852 |
| two-NPC synthetic, 4,500 | 7,381 | +2,881 |
| 512-byte protected internal RAM | **547 free** | **35-byte margin** |
| 84-byte VRAM queue | **peak 48** | median 0 |
| missed deadlines / overruns / refused VRAM operations | **0 / 0 / 0** | |
| rendering-enabled mapper writes outside vertical blank | **0 of 1,308** | minimum **111 cycles** remaining |

**All preserved. No reservation was relaxed.**

### Final mapper-write timing qualification

Re-run on this build **under §9's stricter verdict**, which counts only
**rendering-enabled** writes per workload rather than letting a forced-blank
`water_init` write satisfy the requirement. Evidence:
`evidence/m1f-timing/water_vblank.txt`.

| Workload | Rendering-enabled R0 writes | Inside vblank | Minimum remaining |
|---|--:|--:|--:|
| production: overworld, crossing, clamp | **734** | 734 of 734 | 113 |
| synthetic state 0, player only | **184** | 184 of 184 | 115 |
| synthetic state 1, +2 NPCs | **191** | 191 of 191 | 113 |
| synthetic state 9, 8 active / 3 rendered | **199** | 199 of 199 | **111** |
| **all workloads** | **1,308** | **1,308** | **111 of 2,276** |

Writes during forced blank: **0** in every workload — so no workload passed on
an initialization write. Partial drains: **0**. **In every workload the
minimum coincides with the 48-byte queue drain of a row-streaming frame.**

**111 cycles is a sampled minimum and a cliff, not an allowance.** This is
the measurement that stands in for rendered-frame tearing verification under
the explicit architectural exception of §5.5 — **it is not a passing tear
test.**

### Test-only build results, reported separately

§13 requires this and §11 forbids combining fixture measurements with the
production ledger.

| Build | Tests | Result |
|---|--:|---|
| `jrpg-axis-fixture.nes` + `jrpg-capacity-fixture.nes` | **34** | all pass, inside the 873 |
| production overworld clamp coverage | 11 | all pass |
| the continuous gameplay session | 1, **16 checkpoints** | all reached |

**An observation on a fixture ROM is evidence about the ENGINE in a state no
authored map can reach**, not about the shipped game's content.

### Negative controls

| Control | Target | Must fail | Result | Must still pass | Result |
|---|---|---|---|---|---|
| `break_clamp_guard.py` | axis fixture | `EmulatedSingleAxisHorizontalScroll` | **4 of 10 failed** | `EmulatedSingleAxisVerticalScroll` | **10 of 10 passed** |
| `break_row_clamp.py` | axis fixture | `EmulatedSingleAxisVerticalScroll` | **5 of 10 failed** | `EmulatedSingleAxisHorizontalScroll` | **10 of 10 passed** |
| `break_row_alias.py` | capacity fixture | the row-127 test | **failed** | the row-0 test | **passed** |
| **`break_clamp_guard.py`** | **production ROM** | `EmulatedClampedCameraPalettes` | **5 of 7 failed** | `EmulatedWorldAttributePalettes` | **4 of 4 passed** |

**§7's requirement is met: the existing `break_clamp_guard` control still
reproduces the known eastern-boundary artifact.** It is re-run rather than
trusted, because M1-F moved the oracle it fails against into
`displayed_palette_mismatches` — and a refactor that quietly stopped the
oracle discriminating would have left every clamped test passing.

**Both halves of every control are reported.** A control that broke
everything would prove only that the suite notices a broken build;
`tools/run_fixture_controls.sh` fails loudly on a must-pass class that
regressed, which is how `break_row_clamp.py`'s first version was caught
proving nothing.

`break_water_timing.py` is unchanged and still gives **160 of 160 writes
outside vertical blank, exit code 1** against the shipped build's 0 and exit
0, as §9 requires.

### Historical artifact integrity

| | |
|---|---|
| the accepted M1-D.1 production ROM `97597124…` at `0102d85` | preserved |
| `evidence/owner-validation/` | unmodified |
| `release/` and `release-demo/` | **unmodified** |
| committed `evidence/` | unmodified, with `m1f-queue/` and `m1f-row-clamp/` added |


---

## 4. The resource position

`M1_RESOURCE_LEDGER.md` is the reconciliation; these are the figures a
reviewer needs.

| | | |
|---|--:|---|
| PRG used | **16,225 of 524,288** | 3.09% |
| **fixed-bank code space** | **9,739 of 16,384** | banks 62 at 81.6% and 63 at 37.3%; **6,645 free but FRAGMENTED** |
| switchable capacity | 491,520 | **no code can execute from it**: invariant 11, and no trampoline convention exists |
| internal RAM | **1,501 of 2,048** | 547 free in two runs, against a 512-byte reservation: **35-byte margin** |
| CHR | 3,264 bytes in **5 occupied units**, 9 reserved, 242 unallocated | |
| VRAM queue | **peak 48 of the 84-byte budget** | median 0; 0 refusals |
| production CPU | **4,644 idle against a 4,500 reservation** | **+144** |
| vertical blank at the water write | **111 cycles remaining** | **a sampled minimum, not an allowance** |

**Four precision corrections** §11 required, each of which changes how a
figure should be read: twelve bytes is the allocation *per entity slot* and
one new per-entity byte costs *eight*; `$0800-$1FFF` is 6,144 bytes of
mirrored address space and not memory; the 512-byte reservation is held *for
future systems* and is not permanently unavailable; and 111 cycles is a
sampled minimum.

**No reservation was relaxed during M1-F**, which §11 forbids.

---

## 5. Known limitations, carried forward

These are the engine's and they are stated rather than discovered later. The
release package carries the same list.

1. **Only 1 px/frame scrolling is qualified.**
2. **Four 16×16 metasprites is the scanline limit, the player included.**
   Three NPCs plus the player sits exactly at it. **No population is
   inherently flicker-free.**
3. **At most eight authored NPCs per map, instantiate-all.** The bounded
   activation tier is implemented and **not shipped**: it misses frame
   deadlines during row streaming, and a scan cadence cuts the mean while
   leaving the worst frame unchanged.
4. **The four-pixel seam boundary and the eight-pixel background mask** are
   accepted M1-C presentation limitations and closed subjects.
5. **Rendered-frame tearing verification has not passed** for animated water.
   It is covered by an **explicit architectural exception** replacing it with
   instruction-level mapper timing qualification. **This is not a passing tear
   test**, and **the reason Mesen's output is indistinguishable from a
   deliberately mistimed build remains unknown.** No emulator limitation is
   claimed.
6. **The vertical-blank margin is 111 sampled cycles.**
7. **`stream_row`'s out-of-map hazard is reachable with no observed
   consequence** — §2.2, and the condition under which it would become a
   defect is stated.
8. **Sub-viewport maps are rejected, not supported.**
9. **The height cap is qualified at 128 and nowhere between 61 and 127.**
10. **An `ENT_BEH_ANIM` NPC appears to walk on the spot**, because no idle
    artwork exists. Known presentation limitation, not a defect; dedicated
    idle animation is deferred.
11. **Nothing is physically verified.** No figure in M1 describes behaviour
    observed on a real console.
12. **Sampled cycle measurements are not an exhaustive worst case.**
13. **The eight-active / three-rendered envelope is a qualified synthetic
    resource envelope, not a production capacity guarantee.**

---

## 6. Deliverables

| | |
|---|---|
| dispositions W1-W5 and G1-G6 | `M1F_REPORT.md` §1 and `M1F_ASSESSMENT.md` |
| architecture documentation | `docs/architecture/ENGINE_OVERVIEW.md` plus the twenty subsystem pages |
| the final supported map contract | `docs/architecture/MAP_CONTRACT.md` |
| the definitive resource ledger | `docs/milestones/M1_RESOURCE_LEDGER.md` |
| integration and regression results | §3 above, `M1_COVERAGE.md` |
| the release-engine package | `release-engine/`, via `make engine-package` |
| the M2 readiness record | `docs/milestones/M2_READINESS.md` |
| this proposed closure record | here |

**`release/` and `release-demo/` are unmodified**, as §14 requires. So are the
accepted M1-D.1 artifacts, the owner-validated ROMs in
`evidence/owner-validation/` and the committed qualification evidence.

---

## 7. What the gate is being asked to decide

Three things, and nothing else:

1. **Whether M1-F's six dispositions are accepted** — in particular whether
   the two compiler restrictions (the 16×15 minimum and the 128-row cap) are
   the right response to G4 and G5, and whether leaving `stream_row` alone is
   the right response to the hazard §2.2 records.
2. **Whether M1 closes**, with the limitations of §5 on the record.
3. **What M2 is authorised to begin with.** `M2_READINESS.md` §5 proposes a
   six-item feasibility checkpoint agenda; §15 requires M2 begin with one.

**Not being asked for, and not to be inferred from this record:** a merge, a
tag, a GitHub release, an external publication, or any gameplay
implementation.
