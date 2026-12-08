# M1-A erratum — the attribute byte holds four palettes, not one

**Raised:** 2026-12-06, by the project architect (Engineering Assignment 006 §4)
**Severity:** a false hardware claim in shipped documentation, and an
unnecessary restriction imposed on map authoring.
**Status:** **RESOLVED.** Documentation corrected 2026-12-06 (`372c36d`, during
M1-A closure); the code, the pipeline and the tests corrected in M1-B under
Assignment 006 §4. §6 records what the fix was and how it was verified. §4's
"not changed by this erratum" list is kept as written, because it was true of
the documentation-only commit and the distinction between the two steps is the
point.

---

## 1. What M1-A got wrong

`docs/architecture/METATILE_FORMAT.md` stated:

> **One NES attribute byte selects the background palette for a 32 × 32 pixel
> area** — 2 × 2 metatiles. So four metatiles sharing an attribute cell cannot
> have different palettes, however the format stores them.

**The second sentence is false.** The first is half-true: the byte does cover
32 × 32 pixels, but it does not select *one* palette for that area.

From <https://www.nesdev.org/wiki/PPU_attribute_tables>, read 2026-12-06:

> "Each byte controls the palette of a 32×32 pixel or 4×4 tile part of the
> nametable and is divided into **four 2-bit areas**."

Each of those areas is "16×16 pixels or 2×2 tiles" — exactly one metatile. The
encoding is:

```
value = (bottomright << 6) | (bottomleft << 4) | (topright << 2) | (topleft << 0)
```

So **every metatile can have its own palette.** Palettes 0, 1, 2, 3 assigned to
top-left, top-right, bottom-left, bottom-right give `$E4`.

---

## 2. How the error happened, and why the rules did not catch it

This is worth recording precisely, because it was not a simple misreading.

`src/world/renderer.s` line 313 — my own comment:

> "the engine only ever writes a whole cell from its top-left metatile, all
> four fields take the same value"

**I knew the byte had four independent 2-bit fields.** I chose to fill them
identically as a simplification, which was a legitimate implementation choice.
Three further steps turned that choice into a defect:

1. **`tools/gen_world_assets.py` was made to reject** any map whose aligned
   2 × 2 block contained more than one palette — enforcing my simplification on
   the author as if it were a constraint.
2. **The documentation stated it as a hardware law**, not as a project
   decision. `METATILE_FORMAT.md` §4 was titled "The 2 × 2 palette rule" and
   opened "this is the one part of the format that constrains map authoring,
   and **it comes from the hardware**."
3. **The citation was written without reading the page.**
   `WORLD_RENDERER.md` and `renderer.s` both cited
   `PPU_attribute_tables` while describing the opposite of what it says, and
   the page was never added to `docs/hardware/REFERENCES.md`.

`CLAUDE.md` §3 requires that a comment stating a hardware behaviour names the
NESdev page **and** adds it to `REFERENCES.md` with the date it was read. Had
that been followed, the page would have been fetched and the error caught
immediately. The rule exists for precisely this failure and I bypassed it by
citing from memory.

`CLAUDE.md` §9 requires distinguishing documented from assumed. A self-imposed
simplification was promoted to "documented hardware", which is the specific
thing that rule forbids.

---

## 3. Consequences

### For the engine

The renderer produces correct output for the maps that exist — uniform blocks
are legal, and `pal | pal<<2 | pal<<4 | pal<<6` is a valid attribute byte. **No
M1-A map renders wrongly.** The defect is capability lost, not output
corrupted.

What was lost: a map could not put grass beside water without aligning the
boundary to a 32-pixel grid, and could not place a decorative object of a
different palette inside a field at all.

### For the M1-A demonstration maps

All three were authored *under* the false constraint. `village.json` says:

> "The two buildings occupy columns 2-5 and 10-13 on rows 2-5, and the pond
> occupies columns 4-7 on rows 10-13; both are even-aligned, so each sits
> inside whole attribute cells."

That alignment was unnecessary. The maps remain **valid resources** — M1-B §4.1
requires preserving them, and uniform blocks stay legal — but their geometry
reflects a restriction that did not exist.

**This matters for the owner's visual review:** if the demonstration looks
colour-uniform or blocky, that is this defect, not the hardware and not a
rendering fault.

### For the 2 × 2 palette rejection tests

Three tests in `tests/test_host_world.py` assert the restricted behaviour:

| Test | Why it must change |
|---|---|
| `test_an_attribute_byte_is_one_palette_four_times` (line 134) | asserts the defect as the specification |
| `test_a_palette_conflict_in_one_attribute_cell_is_rejected` (line 229) | asserts the rejection fires |
| `test_every_demonstration_map_satisfies_the_2x2_palette_rule` (line 139) | asserts the maps obey the withdrawn rule |

These expectations are **legitimately superseded** by the correction and are
replaced in M1-B, which is what Assignment 006 §14 permits ("updating only
expectations legitimately superseded by the palette correction"). Nothing else
in the 56 world tests is affected — in particular the CHR-encoding, metatile
round-trip, determinism and memory-allocation tests stand.

Worth noting for the M1-B author: the first of those three is the clearest
illustration of how the defect survived review. It is a well-written test with a
hand-computed expectation. It passes. It simply encodes the wrong rule, so the
suite could never have caught this.

---

## 4. What this erratum changes, and what it does not

**Changed now** — documentation only, so the Assignment 006 §2 gate on
implementation is respected:

| File | Change |
|---|---|
| `docs/hardware/REFERENCES.md` | `PPU_attribute_tables` and `PPU_nametables` added, both genuinely fetched and read on 2026-12-06, with the verbatim quotations |
| `docs/architecture/METATILE_FORMAT.md` | §4 rewritten: the hardware permits a palette per metatile; the uniform rule is labelled a known M1-A defect |
| `docs/architecture/WORLD_RENDERER.md` | attribute section corrected; the false citation removed |
| `docs/architecture/ASSET_PIPELINE.md` | the rejection described as a project restriction being withdrawn, not a hardware requirement; the *odd view origin* rejection explicitly kept |
| `docs/architecture/MAP_FORMAT.md` | §6 no longer justifies the ASCII format by a rule that should not exist |
| `docs/milestones/M1A_REPORT.md` | §4 subsection banner-annotated and left as the delivery record; §15 now lists this as one open known defect; §18 recommendation re-credits the no-RMW property and makes the correction M1-B's first task |
| `docs/hardware/DEMO_QUICK_START.md` | the owner is told the blocky colour layout is this known defect, not the hardware and not a rendering fault |

**Not changed by this erratum** — all of it is M1-B §4 work:

* `src/world/renderer.s` still writes a uniform attribute byte.
* `tools/gen_world_assets.py` still rejects mixed-palette blocks.
* The demonstration maps still satisfy the withdrawn rule.
* The superseded tests still assert the old behaviour.
* **`release-demo/` is deliberately left frozen.** It holds the demonstration
  package the owner actually validated, including its own copy of
  `DEMO_QUICK_START.md`, which therefore still contains the pre-erratum wording.
  Re-running `make world-package` would rebuild the ROM, and the build
  identifier is derived from the git commit — so repackaging to fix a sentence
  would change the ROM's SHA-256 away from the `32905c80…` the owner reviewed
  and silently invalidate that validation evidence. The packaged doc is a
  snapshot of what was handed over; `docs/hardware/DEMO_QUICK_START.md` is the
  live one and is corrected. The next package built for M1-B picks the
  correction up.

So **as of this erratum the engine's capability is unchanged and still
restricted.** The documentation now says so honestly instead of claiming the
hardware requires it.

---

## 5. One thing the correction makes newly relevant

A nametable is 30 tile rows, and an attribute byte covers 4 tile rows, so
8 attribute rows cover 32 — two more than exist. The last attribute row
(`$23F8-$23FF`) therefore has its **top** quadrants over tile rows 28–29 and
its **bottom** quadrants over rows that are never displayed.

This is **derived arithmetic, not a quoted statement**: the NESdev page gives
the 64-byte table, the 32 × 32 coverage and the four quadrants, but does not
discuss the last row's overhang. 30 is not divisible by 4, and that is the whole
of it. While every field held the same value the overhang was invisible. With independent palettes, the bottom two fields of the last
attribute row are don't-care, and writing them from map data one row past the
viewport would be a read past the map.

M1-B §4.2 lists "the bottom nametable attribute row" and "partial attribute
regions" as cases to handle. This is why.

In the implemented fix the viewport's 15th metatile row (row 14, even) writes
the **top** fields of attribute row 7 and no row 15 exists, so the bottom pair
is simply never written and stays at whatever `attr_buf` was cleared to. No map
data is read for it, which is the correct answer: reading one row past the
viewport to fill a field the PPU never displays would be a genuine bug.
Verification masks those two fields out of the comparison rather than guessing.

---

## 6. The fix, and how it was verified

**The engine.** `src/world/renderer.s` now has every metatile write its own
2-bit field. The quadrant is derived from the metatile's position in the
**destination nametable** — `quadrant = (row & 1) * 2 + (col & 1)` — not from
the source map, which is what makes one code path right for any map size, any
legal viewport origin and the partial last attribute row. Two 20-byte ROM
tables (`attr_keep`, `attr_field`) replace a variable-length shift. The merge is
a read-modify-write of RAM; the byte still reaches `$23C0` as one complete
write, so **there is still no PPU read-modify-write** — that property came from
writing whole bytes, not from the fields being equal.

**The pipeline.** The rejection is removed from `tools/gen_world_assets.py`,
with a comment where it was rather than a blank line, so re-adding it has to be
deliberate.

**The evidence**, all executed and observed:

| Check | Result |
|---|---|
| Host tests, exhaustive over the encoding | all **256** combinations of four palettes compose the documented byte, driven by the two tables **read out of the built ROM** rather than reimplemented |
| Host, isolation | a metatile never disturbs the other three fields, tested from dirty bytes `$00/$FF/$A5/$5A/$E4` |
| Host, idempotence | writing the same metatile twice is a no-op, which is what lets M1-C re-decode one row |
| Mesen, authentic mode | **110 assertions, 0 failed**, all four fields of every attribute byte compared against the compiled resources in the PPU's own memory. M1-A compared only the top-left metatile, so three quarters of the attribute table had never been verified |
| Independent second emulator | `tests/test_emulated_world.py` repeats the comparison under this project's own emulator — 64 bytes, 256 palette selections |
| Mixed case genuinely exercised | the new test pattern map has **44 of 64** attribute bytes carrying more than one palette, **13** distinct byte values on screen, and **8** bytes reading exactly `$E4` |
| The M1-A maps | **0 of 64** mixed bytes in all three, unchanged — they were authored under the restriction, which is exactly why they look blocky |
| Negative control | rebuilding with the M1-A attribute path makes **3** of the new tests fail; corrupting one byte of `attr_field` makes **4** host tests fail |
| Suite | **298 tests, OK** (286 before) |

**What it cost**, measured instruction by instruction rather than estimated:

| | Forced blank per scene load | Instructions |
|---|---|---|
| M1-A, uniform byte | 59,571 cycles — 2.00 NTSC frames | 18,095 |
| Corrected | 89,354 cycles — 3.00 NTSC frames | 27,569 |

One extra frame of black screen on a scene change, paid in forced blank.
Per-frame VRAM traffic is unchanged at zero against the 96-byte budget and no
frame deadline is missed.

### The new map

`assets/world/maps/palette_demo.json` is a test pattern, not a place. It
alternates all four palettes at single-metatile granularity in both axes, so
every attribute byte of one row reads `$E4` — palettes 0, 1, 2, 3 in reading
order, the canonical example from the NESdev page. **M1-A could not compile this
map, let alone render it**, which is why demonstrating the correction needed a
new map rather than an edit to an existing one. The three M1-A maps are
preserved exactly as the owner reviewed them.

### What is still owed

The restriction shaped the demonstration content, and that is not undone by
removing it. The three M1-A maps still have no mixed-palette geometry. Giving
them any would be a content change to maps under owner review, so it belongs in
M1-B §13's map update alongside the movement test geometry, not here.
