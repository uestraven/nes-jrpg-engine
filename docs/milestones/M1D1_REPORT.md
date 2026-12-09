# M1-D.1 — Connected environments and map transitions: report

Assignment 009 and its four amendments, from the initial specification to the
owner's final approval of Candidate B2.

**What was built:** a data-driven map-transition system — ROM-resident
transition records, automatic walk-on triggers evaluated at the logical
movement boundary, a full transition lifecycle, compiler validation of every
way a connection can be wrong, a six-connection demonstration topology across
four maps, and an owner-approved twelve-frame palette fade as the standard
presentation.

---

## 1. What the assignment asked, and where each piece landed

| Deliverable | Where |
|---|---|
| Parallel-gate integrity correction (first) | `tools/gate_runner.py`, §2 below |
| Data-driven ROM-resident transition records | map format 3, `MAP_TRANSITIONS.md` §2 |
| Automatic walk-on triggers at a movement boundary | `trans_check`, §3 below |
| Full transition lifecycle | `MAP_TRANSITIONS.md` §3 |
| Compiler validation | `validate_transitions`, 12 rejections tested |
| Demonstration topology | village, overworld, two interiors, bidirectional |
| Targeted verification | §4 below |
| Performance and memory qualification | §5 below |
| Authentic Mesen qualification | §6 below |
| Presentation review and selection | `M1D1_TRANSITION_REVIEW.md` |

---

## 2. The map format

**Format version 3.** A 20-byte header with the transition count at offset 18,
followed by six-byte records: trigger X, trigger Y, destination map id, entry
X, entry Y, facing. Sixteen records maximum per map.

The header size was briefly declared in **three places with two different
values** — `world.inc` said 16, the validator said 16, the emitter said 18.
That was the sixth duplicated-definition defect in this project's history and
is why the format constants now have a single declaration and a test that the
runtime's view matches the compiler's.

---

## 3. The runtime

`player_arrived` is set by `advance_step` on the frame a metatile step
completes; `player_update` then calls `trans_check`. **Once per completed
step, never mid-step** — the logical movement boundary the assignment asked
for.

Arrival suppression is keyed to the arrival **position**, not a flag. A bare
one-shot flag was tried first and made interiors impossible to leave: the flag
was consumed by the arrival and the adjacent exit was suppressed instead.

`load_scene` rebuilds everything that is a property of the map — banking, the
map resource, the region, palettes, mirroring, the player, the camera and its
clamps, the entity population, the streamer — then composes the destination's
sprites and flushes them to OAM before unblanking.

### 3a. Three harness attempts defeated by the input model

Worth recording because it is a property of the engine, not of the tests.
Movement is one pixel per frame with a held direction starting the next step
in the same frame the current one completes. So: counting frames drifts;
`player_step` never reads 0 while a direction is held; and releasing after the
metatile commits is already too late to stop the next step. The release must
happen **before** the step completes. Routes are now computed by breadth-first
search over the same collision classification the compiler validates with, and
replayed from the player's **live** position.

---

## 4. Verification

| Class | What |
|---|---|
| `HostTransitionCompilerValidation` | 12 tests: every compiler rejection, against the real authored map set |
| `HostApprovedFadeRamp` | 5 tests: the approved ramp locked as a literal, the reverse fade-in, the comparison machinery's absence, the preserved owner ROM |
| `EmulatedTransitionLifecycle` | 7 tests: placement and facing, multiple entrances, suppression, repeated traversal, camera and terrain rebuild, entity cache reinitialization, OAM lifecycle |
| `EmulatedTransitionSpriteComposition` | 3 tests: the sprite flash, released and held input, a population-changing connection |
| `EmulatedMalformedTransitionRecords` | 6 tests: five malformed destinations refused coherently, plus a negative control that walks the unmodified record |
| `EmulatedFadePalettes` | 14 tests: every fade level against independently derived authored values |
| authentic Mesen | **33 items, 1,305 checks, 0 items failed**; `world-transitions` is 97 of them, every connection both ways from actual video in the approved presentation |

**The authoritative gate passed: 630 tests, 630 executed, zero failures,
zero errors, zero skips**, inventory reconciled, ROM and symbol artifacts
unchanged across the run (`make test-parallel`, 1,122 s). `make validate` and
`make world-validate` both rebuilt completely and compared byte-identical.

### 4a. Eight defects that passed verification before being found

These are the useful part of this report.

1. **`fade_colour` counted its level down in X**, and every caller indexes a
   palette with X or Y. `fade_apply` had its ROM offset destroyed, so entries
   2 and 3 of every background palette were staged from the wrong address.
   The fade still *looked* like a fade; the checks were about blackness and
   sprite positions. **Found by the architect reading the code.** Palettes are
   now derived independently from the authored data, with a negative control.
2. **The one-frame stale-OAM sprite flash.** `ppu_render_on` re-armed
   `oam_dirty`, but the NMI's DMA is gated on `nmi_ready` too, which
   `ppu_render_off` zeroes and only `wait_frame` restores — a frame after
   rendering resumes. Every scene load showed one frame drawn from the
   previous map's OAM. **Found by the owner playing the game.** The reason the
   suite could not: it read real sprite RAM at the *frame boundary*, after
   that frame's DMA, and compared it against the frame already *rendered* from
   pre-DMA OAM — one frame apart, so a one-frame staleness agreed with itself.
3. **A measurably-correct fade that was imperceptible.** Candidate B's six
   frames were right in every assertion and invisible in play, because levels
   3 and 4 measure 4.5 and 0.0 against an unfaded 61.5 and are
   indistinguishable from the forced blank. Only ~4 frames did visible work:
   66 ms. **Found by the owner playing the game.**
4. **Two of my own tests passing vacuously.** A second traversal lap replayed
   a precomputed itinerary from the wrong starting tile, so no transition
   fired and every leg reported "clean"; and a population sweep pressed SELECT
   five times for ten states, so asking for state 8 or 9 silently measured
   state 5 twice. **Found by reading output that said it had passed.**

5. **A walked transition did not reset `demo_region`.** The diagnostic A
   button resets the region index when it changes map — "a new map starts at
   its first region" — and a walked transition did not. Arriving in a map with
   fewer regions than the inherited index made `apply_region` compute an
   origin outside the destination, so `world_set_view` rejected it: one engine
   error and a blank middle row. **Found by the 18,100-frame authentic Mesen
   stress run**, 4,200 frames in, after every targeted transition test had
   passed — because none of them pressed B before crossing a door. The two
   features are independent right up to the moment a transition inherits a
   stale index. Fixed in `trans_check`;
   `test_a_transition_resets_the_region_index` covers it, and it fails
   against the unfixed ROM.
6. **The Mesen harness asserted map format version 2** after M1-D.1 moved it
   to 3, so the authentic qualification failed on four maps for a reason
   unrelated to the ROM. Mesen's sandbox cannot read the build config, so the
   literal has to live in the harness; `HostHarnessFormatVersion` now compares
   it against `config/engine-demo.json` so the next bump cannot be silent.

7. **The stress run's "screen is not blank" check had been reading
   off-screen nametable space since M1-C.** It sampled a fixed address,
   `$2000 + 15*32`, as "the middle row" — true in M1-B, where the view
   stepped by whole regions. M1-C made the view scroll through a
   two-nametable ring, and from then on that address held whatever the ring
   happened to contain. Measured: **660 of 825 fully rendered samples read a
   uniform row of tile 0** while the screen displayed a perfectly good scene.
   It only ever passed because the sampling caught the camera near the top of
   a map, and M1-D.1's region reset changed which positions were sampled.
   Reconstructing the ring address was tried and **was also wrong** — the
   vertical wrap modulus depends on the map's mirroring — so the check now
   asks `emu.getScreenBuffer()`, the pixels the PPU actually produced. No
   ring arithmetic, and closer to the stated intent.

8. **A malformed runtime transition destination was partially applied.**
   Found by the architect reading the code at `4794715`. `trans_check` wrote
   `demo_map` and `entry_valid` straight out of the record; `world_load_map`
   then correctly refused an unknown id and `load_scene` correctly redrew the
   still-loaded map — but `entry_valid` was already set, so `player_init`
   placed the player at the record's **unvalidated** entry coordinates in the
   map that was still loaded, and the fade ran, presenting a transition that
   had not happened. `trans_validate` now checks map identity, format, entry
   bounds, facing and entry walkability **before** anything is committed,
   reusing the existing table, header constants, `mt_flags` and
   `mt_collision`. No new persistent RAM.

The pattern across 1, 2 and 3: **an assertion about the right quantity
sampled at the wrong moment, or about a quantity that was not the one that
mattered.** 4 and 6 were plain staleness. **5 is the only genuine engine defect** — and
it lived in a *combination* of two independent features that no targeted test
reached, found by a long authentic run in seventy seconds of emulated play.
That is the argument for keeping the stress run.

**7 is the uncomfortable one.** A check that had been structurally incapable
of detecting what it claimed to detect for an entire milestone, passing the
whole time, and found only because an unrelated change shifted its sampling.
Its replacement asks the PPU's output rather than reconstructing engine state,
which is the general lesson: **a verification that re-derives what the engine
already computed can be wrong in the same way the engine is, or in a way the
engine is not.**

---

## 5. Resources and cost

### 5a. Linked RAM — from the linker map, never hand-summed

| segment | bytes |
|---|--:|
| `ZEROPAGE` | 161 |
| `BSS` | 597 |
| `OAM` | 256 |
| `PPUQUEUE` | 256 |
| stack page | 256 |
| **committed** | **1,526 of 2,048** |
| **unallocated** | **522 (25.5%)** |

**The M1-D.0 reservation holds by 10 bytes** — 522 against the 512 that the
quarter-of-RAM promise requires. That is the tightest this project has been.

M1-D.1's share is **19 bytes**: 3 zero page (`map_trans_ptr`,
`map_trans_count`), 4 destination entry, 3 suppression, 3 lifecycle, 6 fade.
`fade_buf` is **four** bytes, not sixteen: a sixteen-byte staging buffer put
the total at 1,539 and broke the reservation, so the fade stages one palette
at a time and pays four queue commands instead of one.

The review document described the fade as costing **19 bytes** for some time
after the code changed to 7, because that figure had been added up by hand.
`tools/resource_report.py` now reads the linker map and refuses to run if a
new segment is unclassified.

### 5b. Linked ROM

| | bytes |
|---|--:|
| PRG used | **14,638** of 512 KiB declared |
| CHR | **262,144** |
| ROM file | 786,448 |

### 5c. Transition cost, on the frames where it runs

`trans_check` runs once per completed metatile step — one frame in sixteen —
so a per-frame average describes no actual frame. On a step-completion frame:

| | cycles |
|---|--:|
| 1 record | **101** |
| 3 records (village), worst measured | **166** |
| per additional record | ~32 |
| 16-record format maximum, computed | ~580 |

**166 cycles is 0.56% of a frame and 3.7% of the 4,500-cycle reservation.**
29 step-completion frames measured across all six connections. The 10.4
cycles-per-frame average is reported last because it is the figure that
describes nothing.

### 5d. The presentation's cost

| interval | frames | ms |
|---|--:|--:|
| final movement step (ordinary walking, not transition cost) | 16 | 266 |
| activation → first visible destination | 39 | 649 |
| **fully black interval — the loader** | **26** | **433** |
| activation → palettes fully restored | 51 | 849 |

**The black interval is identical with and without the fade.** The fade
brackets the loader; it does not extend it. The ~430 ms is a property of
**this loader**, not a hardware-imposed minimum; no loader optimization was
attempted and its duration is owner-accepted.

Per fade frame: **44 of the 84-byte VRAM budget** in five queue commands, with
the streamer idle. Zero steady-state cost outside a transition.

---

## 6. Preserved constraints

* **`Q_BUDGET_WORLD` stays at 84**, and the queue-refusal contract is
  unchanged. Zero refusals and zero missed deadlines across every transition
  measured.
* **The accepted four-pixel seam boundary is untouched**; no presentation work
  reopened it.
* **Only 1 px/frame scrolling is qualified.**
* **Four 16×16 metasprites per scanline including the player** stands.
* **The synthetic entity resource envelope and its limitations stand**
  unchanged: eight active / three rendered is a *qualified synthetic resource
  envelope*, not a production capacity guarantee.

### 6a. The historical margin and the current headroom are different numbers

**The +71-cycle margin is HISTORICAL and has not been re-measured.** It comes
from 008-C.2: the worst three-rendered frame of a 36,232-frame sustained run,
4,571 cycles against a 4,642-cycle allowance, with 1,200 frames sampled at
instruction level. That was measured on a build with **no transition system
and no fade**. It remains the record of what M1-D.0 achieved and **must not be
cited as describing the integrated runtime.**

**What the integrated runtime measures today**, from `tools/frame_budget.py`
— complete-frame accounting, every cycle charged:

| state 9, 8 active / 3 rendered, moving | frame | NMI | main | idle | idle % |
|---|--:|--:|--:|--:|--:|
| stationary | 29,781 | 1,274 | 6,618 | 21,789 | 73.2% |
| walk east | 29,780 | 1,275 | 22,125 | 6,277 | 21.1% |
| walk west | 29,779 | 1,275 | 22,256 | 6,156 | 20.7% |
| **walk south — the worst** | 29,779 | 1,275 | **23,580** | **4,829** | **16.2%** |
| walk north | 29,781 | 1,279 | 23,181 | 5,221 | 17.5% |
| reversing | 29,781 | 1,274 | 22,138 | 6,274 | 21.1% |
| mixed route | 29,784 | 1,275 | 23,003 | 5,414 | 18.2% |

Zero overruns and zero unaccounted cycles in every condition.

**Against the 4,500-cycle future-system reservation: 4,829 idle leaves +329**
on the worst measured condition.

**Two qualifications on that figure, both load-bearing:**

1. **It is a smaller sample than the historical one** — seven routed
   conditions, not a 36,232-frame sustained run with 1,200 instruction-level
   samples. It is a complete-frame measurement of each condition, not an
   exhaustive worst case, and M1-D.0's fourth acceptance condition applies
   here too.
2. **It does not include transition detection.** These routes run on the
   benchmark map, which carries **zero** transition records, so `trans_check`
   takes its early exit. On a map with three records a step-completion frame
   costs **166 cycles** (§5c), so composing the two leaves roughly **+180**
   against the reservation rather than +329. That composition is arithmetic
   over two separate measurements and is labelled as such — it is not a single
   measured frame.

**Transition detection is charged against the future-system allocation**, not
taken from it silently: 166 of 4,500 cycles, 3.7%.

No optimization work was undertaken and none is proposed.
* **The 4,500-cycle future-system reservation is unchanged**, and the
  transition system's 166 worst-case cycles are accounted against it rather
  than taken from it silently.
* **The diagnostic ROM is byte-identical** apart from its build identifier.
  The sprite-flash fix was deliberately placed in the production ROM for this
  reason: an earlier placement in the shared `ppu_render_on` changed 4,093
  bytes of an accepted release artifact, and `HostDiagnosticRomUnchanged`
  caught it.

---

## 7. Limitations

* **522 bytes of internal RAM free, a 10-byte margin** over the reservation.
  Three more bytes of per-entity state across twelve slots would breach it.
  This is the binding resource constraint on M1-D.2.
* **The ~430 ms load is unoptimized.** Owner-accepted, not minimal.
* **Arrival suppression is not load-bearing in this topology.** No arrival
  tile is also a trigger, so the mechanism is verified directly rather than
  through observed behaviour, and the test says so.
* **No production NPC behaviour, visibility management or activation
  policy exists.** 42.1% of sustained frames render more than three NPCs
  because nothing stops the fixture's NPCs wandering into view. M1-D.2's
  subject.
* **One tileset, one sprite set, benchmark populations.** No production art.
* **Six connections across four maps.** A demonstration topology, not a game.
* **No interaction, dialogue, conditional connection or locked door.** Not
  authorised.
