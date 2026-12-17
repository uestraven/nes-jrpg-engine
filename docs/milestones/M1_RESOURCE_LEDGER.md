# The definitive M1 resource ledger

> **M2-A HAS SINCE SPENT 4 BYTES OF RAM AND 26 BYTES OF BANK 63.** This page
> remains the **M1 closure** ledger and its figures describe the
> owner-accepted ROM `2e14dbc3…`. The current position is
> `docs/milestones/M2A_REPORT.md` §4: free internal RAM **543** rather than
> 547, the surplus above the 512-byte reservation **31** rather than 35, and
> bank 63 **5,112** free rather than 5,138. Nothing else moved.


**Published for assignment 015-A §11.** Every figure here is reconciled
against `build/jrpg-engine-demo.map` — the linker's own layout — for the
owner-accepted production ROM
`2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb`.

Where a figure is *measured* rather than *laid out*, it says so and names the
sample. **No reservation is relaxed here**, which §11 forbids.

**Test-only fixture builds are excluded from every figure below.** §13
requires their results be reported separately and §11 requires unrelated
fixture measurements not be combined with the production ledger; §8 of this
page is where they live.

---

## 1. Five precision corrections

§11 names these, and they are stated before the tables because each one
changes how a number below should be read.

1. **Twelve bytes is the current allocation PER ENTITY SLOT, not the cost of
   one new byte.** There are twelve parallel per-entity arrays and `ENT_MAX`
   is 8, so a slot costs 12 bytes and the table costs 96. **Adding one new
   per-entity byte adds one array of eight bytes — eight bytes, not twelve.**
   Adding a ninth *slot* costs twelve.
2. **`$0800-$1FFF` is 6,144 bytes of MIRRORED ADDRESS SPACE, not 1,536
   additional physical RAM bytes.** The console has 2 KiB of internal RAM at
   `$0000-$07FF` and the range above it is three further aliases of the same
   chips. Allocating there puts four addresses on one byte. There is no memory
   to recover.
3. **The 512-byte protected RAM reservation exists for future systems. It is
   not permanently unavailable.** It is a commitment not to spend it during M1,
   held so that M2's party, inventory, equipment and progression state has
   somewhere to go. 547 bytes are free, so the reservation is met with a
   35-byte margin — and the 35 is the margin, not the budget.
4. **The 111-cycle vertical-blank margin is a SAMPLED MINIMUM, not an
   allowance.** It is the smallest remaining vblank observed across 1,308
   animation bank writes over the production route and synthetic states 0, 1
   and 9 at sixteen phase offsets each. It is not a quota a future NMI feature
   may draw on, and it is not an exhaustive worst case.
5. **Occupied, reserved and unallocated CHR banks are different things** and
   §5 below distinguishes all three. The configuration file's
   `chr_unit_roles` said "8-255: unallocated" after M1-E had put water
   animation frames in units 8-13; it is corrected.

---

## 2. PRG-ROM: 524,288 bytes, 64 banks of 8,192

**16,225 bytes used, 3.09%.** Reconciled segment by segment against the
linker map.

| Bank | Role | Segments | Used | Free | Free runs |
|---|---|---|--:|--:|---|
| **0** | switchable resources, window A | `RESTILE` `$8000-$8076` (119), `RESSPR` `$8077-$8086` (16) | **135** | 8,057 | `$8087-$9FFF` |
| **1** | switchable resources, window B | `RESMAP` `$A000-$B8CE` (6,351) | **6,351** | 1,841 | `$B8CF-$BFFF` |
| 2-61 | unallocated, `$FF` filled | — | 0 | **491,520** | 60 whole banks |
| **62** | **fixed: the world engine** | `WORLD` `$C000-$D8D4` (6,357), `WORLDRO` `$D8D5-$DA1C` (328) | **6,685 (81.6%)** | **1,507** | `$DA1D-$DFFF` |
| **63** | **fixed: boot, runtime, hardware, vectors** | `CODE` `$E000-$E5D4` (1,493), `RODATA` `$E5D5-$E614` (64), `WORLD2` `$E615-$EBA2` (1,422), `WORLDRO2` `$EBA3-$EBA6` (4), `DMCSAMPLE` `$FF00-$FF40` (65), `VECTORS` `$FFFA-$FFFF` (6) | **3,054 (37.3%)** | 5,138 | `$EBA7-$FEFF` (4,953) and `$FF41-$FFF9` (185) |

### Fixed-bank code space is not switchable resource capacity

**This is the distinction §11 asks for and it is the one that will bind M2.**

* **Banks 62 and 63 are the only always-mapped code space**, 16,384 bytes of
  it, and **9,739 are used with 6,645 free** — but the free space is
  fragmented: bank 62 has one run of 1,507 and bank 63 has 4,953 plus a
  185-byte tail below the vectors. A routine must fit one run.
* **Bank 62 is 81.6% full.** It holds the renderer, the metasprite composer,
  the camera, the streamer, the player, the entity table and `demo.s`.
  `stream.o` contributes **2,855 bytes** of `WORLD`'s 6,357 (`$C47B-$CFA1`),
  which makes the streamer the largest single module in the ROM: **29.3% of
  the 9,739 bytes in the two fixed banks.**
* **Banks 2-61 are 491,520 bytes of switchable capacity and no code can
  execute from them today.** Invariant 11: code in a switchable bank may only
  execute while that bank is in window A, every switchable bank is linked at
  `$8000`, and **no bank-switched code or trampoline convention exists.** That
  capacity is available to *resources* now and to *code* only after a
  convention is designed.
* **`DMCSAMPLE` occupies 65 bytes at `$FF00` for a sample nothing plays.**
  `apu.s` asserts its length and references it, so the segment must exist.

---

## 3. Internal RAM: 2,048 bytes

**1,501 used, 547 free, against a 512-byte reservation: a 35-byte margin.**

| Range | Segment | Bytes | What |
|---|---|--:|---|
| `$0000-$00A5` | `ZEROPAGE` | 166 | shared hardware-service state, scratch, the streamer's hot variables |
| `$00A6-$00FF` | — | **90 free** | the rest of page zero |
| `$0100-$01FF` | stack | 256 | hardware |
| `$0200-$02FF` | `OAM` | 256 | the OAM shadow. **Page-aligned because `$4014` takes a page number** |
| `$0300-$03FF` | `PPUQUEUE` | 256 | the VRAM update queue |
| `$0400-$0636` | `BSS` | 567 | world state: the entity table, the streamer, the camera, interaction |
| `$0637-$07FF` | — | **457 free** | |
| `$0800-$1FFF` | — | — | **mirrors. Not memory. 6,144 bytes of aliased address space** |

**The 547 free bytes are in two runs**, 90 in page zero and 457 above the
world state. A single allocation must fit one of them, and zero-page bytes are
not interchangeable with the others: they are the cheap ones, and the
streamer has already taken what it needs of them.

**The entity table is 96 of the 567 BSS bytes** — twelve arrays × eight slots.
See correction 1.

---

## 4. The VRAM update queue

| | |
|---|--:|
| queue size | 256 bytes (`$0300-$03FF`) |
| **per-frame budget, production** | **`Q_BUDGET_WORLD` = 84** |
| per-frame budget, diagnostic ROM | `Q_BUDGET_BYTES` = 96 |
| measured peak occupancy, production | **48** |
| refused required operations | **0** |
| partial drains | **0** |

**The queue's own 256-byte size protects nothing**: it is more than three
times what a vertical blank can drain. The budget is the contract, it is
enforced at runtime by `stream_queue_bytes` — which refuses a command *whole*
rather than truncating it, and counts the refusal in `str_overflow` — and the
two ROM targets have different budgets because 96 was derived against a
vertical blank with nothing in it while the production ROM runs OAM DMA every
frame.

**`str_qpeak` is a peak and not a distribution**, which is what M1-F gap G6
recorded. `tools/measure_queue_distribution.py` measures the distribution
host-side, with no production RAM: it samples `ppubuf_len` at NMI entry,
reports empty-queue frames, percentiles, a histogram, the maximum by streaming
class and the associated NMI duration, and reconciles its measured maximum
against the ROM's own `str_qpeak`.

### The distribution, measured

**1,830 frames across the production route and synthetic states 0, 1 and 9.**
Evidence: `evidence/m1f-queue/queue_distribution.txt`.

| | production route | synthetic 0 / 1 / 9 |
|---|--:|--:|
| frames sampled | 792 | 346 each |
| **maximum** | **48** | **48** |
| median | 0 | 0 |
| p90 / p99 | 0 / 48 | 10 / 48 |
| mean | 4.0 | 4.3 |
| **frames that queued nothing** | **720, 90.9%** | ~88.7% |
| **frames at ≥ 80% of the budget** | **0** | **0** |
| refused required operations | **0** | **0** |
| partial drains | **0** | **0** |
| measured max vs the ROM's `str_qpeak` | **48 = 48** | **48 = 48** |

**By streaming class** — which a byte count alone does not reveal, since 48
bytes could be one row crossing or two column crossings:

| Class | Max | Mean | Frames | Longest NMI |
|---|--:|--:|--:|--:|
| **row crossing** | **48** | 48.0 | 38 | 2,049 |
| column crossing | 39 | 39.0 | 31 | 1,913 |
| no crossing | 40 | 0.2 | 723 | 1,903 |

**The shape of this distribution is the answer to G6.** The queue is empty on
about nine frames in ten and reaches 57% of its budget on the tenth; nothing
is anywhere near 84, and **the binding case is a row crossing, every time, at
exactly 48 bytes.** A reservation argued from the 48-byte peak alone would
have been correct here, but it would have been correct by luck: the peak says
nothing about whether 48 is an outlier or the common case, and it is the
common case *for its class*.

**The "no crossing" class reaching 40 is not a contradiction.** A crossing's
attribute work can be queued on the frame after the tile work, so a frame with
no crossing of its own can still carry the tail of the previous one.

**NMI duration: median 1,275 cycles, maximum 2,049**, the longest always on a
48-byte row crossing. **That is the WHOLE HANDLER and it overstates the
vertical-blank cost by about 610 cycles** — `input_poll`, `apu_tick` and the
frame counters run after the last PPU register write and may legitimately
continue once rendering has resumed (invariant 5). The vertical-blank window
itself is measured by `tools/measure_water_vblank.py`; see §6.

---

## 5. CHR-ROM: 262,144 bytes, 256 units of 1,024

**Occupied, reserved and unallocated are three different states** and
conflating them is how the configuration file came to describe units 8-13 as
unallocated after M1-E put water in them.

| Units | State | Bytes of data | What |
|---|---|--:|---|
| **0** | **occupied** | 624 | the background tileset, 39 tiles. PPU `$0000-$03FF` |
| 1 | **reserved** | 0 | the rest of MMC3 R0's 2 KiB window. R0 ignores bit 0 of its value, so unit 1 is addressed whenever unit 0 is |
| 2-3 | **reserved** | 0 | MMC3 R1's 2 KiB window, PPU `$0800-$0FFF` |
| **4** | **occupied** | 768 | the player sprite set, 12 frames of 16×16. PPU `$1000-$13FF` |
| 5-7 | **reserved** | 0 | the sprite reservation, R2-R5's remaining windows |
| **8** | **occupied** | 624 | water animation frame 1 |
| 9 | **reserved** | 0 | the rest of that 2 KiB bank |
| **10** | **occupied** | 624 | water animation frame 2 |
| 11 | **reserved** | 0 | the rest of that 2 KiB bank |
| **12** | **occupied** | 624 | water animation frame 3 |
| 13 | **reserved** | 0 | the rest of that 2 KiB bank |
| **14-255** | **unallocated** | 0 | **247,808 bytes**, zero filled |

* **Five units hold data: 0, 4, 8, 10, 12. 3,264 bytes in total.** Verified by
  reading the built CHR image, not by trusting the roles table.
* **Nine further units are reserved**, zero-filled but addressed as part of a
  window the engine selects. They are not free: writing something else into
  unit 2 would appear in the background pattern table.
* **The water bank sequence is 0, 8, 10, 12.** It is deliberately not an
  arithmetic progression, because incrementing by two would select unit 2 —
  R1's window — and swap 2 KiB of zeros into the background pattern table.
* Animated water cost **6 KiB of what was unallocated** and **zero bytes of
  RAM and zero queue bytes**.

---

## 6. Per-frame CPU

The reservations and the measurements against them. **Every figure is a
sampled measurement from `tools/frame_budget.py`'s complete-frame accounting,
which charges every cycle including the NMI.** The spare-loop counter is
advisory and has produced three false violations; it is not used here.

| Workload | Reservation | Measured idle | Margin |
|---|--:|--:|--:|
| production, overworld and village | 4,500 | **4,644** | **+144** |
| synthetic, 8 active / 3 rendered, moving | **3,750** | 4,602 | +852 |
| synthetic, two NPCs | 4,500 | 7,381 | +2,881 |
| synthetic, player only | 4,500 | 8,638 | +4,138 |
| missed deadlines / queue overruns / refusals | — | — | **0 / 0 / 0** |

**Three cautions, all of which this project has needed:**

* **The 3,750 figure was a budget revision, not a pass.** The architect
  reallocated 750 cycles of the original 4,500-cycle future-system reservation
  to collision processing in assignment 011. The former 4,500 requirement was
  missed by 419 cycles on that workload and that is recorded rather than
  smoothed over.
* **Never quote a synthetic figure as a production one.** Only the
  eight-active / three-rendered contract was revised; production keeps 4,500.
* **4,644 is a minimum across measured workloads, not an exhaustive worst
  case and not an animation delta.**

### The vertical blank

| | |
|---|--:|
| vblank window | cycles 27,394-29,670, **2,276 cycles** |
| OAM DMA | 513 or 514 |
| queue drain, worst measured | 48 bytes |
| **remaining vblank at the water bank write, minimum** | **111 cycles** |
| rendering-enabled writes observed outside vblank | **0 of 1,308** |

**111 cycles is a cliff and a sampled minimum.** It coincides, in every
workload measured, with the 48-byte queue drain of a row-streaming frame. An
audio driver is the obvious next claimant on it. See correction 4.

---

## 7. Compiled resource occupancy

`RESMAP` holds `world_map_table` and every compiled map and nothing else, so
the asset compiler's accounting and the linker must agree exactly. **They do.**

| Map | Dimensions | Header | Row table | Tile data | Transitions | NPC records | Total |
|---|---|--:|--:|--:|--:|--:|--:|
| village | 16×15 | 23 | 30 | 240 | 18 | 35 | **346** |
| overworld | 32×30 | 23 | 60 | 960 | 6 | 42 | **1,091** |
| interior | 16×15 | 23 | 30 | 240 | 6 | 21 | **320** |
| palette_demo | 16×15 | 23 | 30 | 240 | 0 | 0 | **293** |
| expanse | 64×60 | 23 | 120 | 3,840 | 0 | 0 | **3,983** |
| storeroom | 16×15 | 23 | 30 | 240 | 6 | 7 | **306** |
| map table | 6 entries × 2 | | | | | | **12** |
| | | | | | | **total** | **6,351** |

**`ld65` laid out `RESMAP` at 0x18CF = 6,351 bytes.** The reconciliation is
exact and `HostEncodedSizeReconciliation` holds the two together.

Three reporting defects were corrected to get here, and none of them broke
anything — the engine reaches the row table through the pointer at header
offset 12, not by header size — but a budget check that understates a size can
pass a map the bank cannot hold:

* the budget check counted no NPC records;
* the console report used a literal 16 for a 23-byte header;
* the generated file's own comment said 16 too, three map formats later.

`map_encoded_bytes` is now the one definition, and `validate_map_bank` adds
the **aggregate** check that did not exist: maps each inside the 8,000-byte
per-map budget can still overflow the 8,192-byte bank between them, and the
failure would have been an `ld65` segment message naming a segment.

---

## 8. Test-only fixture builds, reported separately

**These are not part of the production ledger.** They are separate ROMs built
by `make axis-fixture` and `make capacity-fixture` from resource trees under
`tests/fixtures/`, with their own generated-asset and object directories. The
production ROM is byte-identical across their entire existence.

| Fixture | ROM | Maps | `RESMAP` | What it qualifies |
|---|---|---|--:|---|
| axis | `jrpg-axis-fixture.nes` | corridor 32×15, shaft 16×30 | 1,112 | single-axis scrolling (G1), clamped arrival (G3) |
| capacity | `jrpg-capacity-fixture.nes` | capacity 60×128 | 7,961 | the 128-row addressing limit and 16-bit coordinates (G5) |

**The capacity fixture uses 97.2% of its map bank**, which is why it is a
one-map set: a second map would not fit beside it.

**An observation on a fixture ROM is evidence about the ENGINE in a state no
authored map can reach. It is not evidence about the shipped game's content,
and no figure measured on one may be quoted as a production measurement.**

---

## 9. What binds M2, in order

`M2_READINESS.md` is the full record. The three resource conflicts, ranked:

1. **Internal RAM — 35 bytes** over the 512-byte reservation, against party,
   inventory, equipment and progression all wanting persistent state, at
   twelve bytes per entity slot today.
2. **NMI duration — 111 sampled cycles** of vertical blank before the water
   bank write leaves it, with an audio driver the obvious next claimant.
3. **Fixed PRG bank capacity — 6,645 fragmented bytes** across banks 62 and
   63, with banks 2-61 holding 491,520 bytes that **no code can execute from
   today** because no bank-switched code or trampoline convention exists.

---

## 10. M2-F.1: what the combatant model cost, measured

Assignment 022-C. Every figure here is measured from the final linked ROM's
linker map and the built CHR image, not declared.

| resource | before M2-F.1 | after | change |
|---|--:|--:|---|
| zero page | 166 | **166** | — |
| BSS | 694 | **694** | — |
| physically unallocated RAM | 420 | **420** | — |
| reservation draw | 105 of 124 | **105 of 124** | — |
| protected surplus | 13 | **13** | untouched |
| bank 63 (fixed) | 4,269 | **4,290** | **+21** |
| bank 62 (fixed) | 6,879 | 6,879 | — |
| bank 4 (battle code) | 2,655 | **2,663** | +8 |
| bank 5 (combat) | 0 | **530** | **+530** |
| bank 6 (battle resources) | 3,365 | **3,417** | +52 |
| CHR | 262,144 | 262,144 | **byte-identical** |

### M2-F.3, the accepted production candidate `9484ba8f…`

Core action resolution is production code, not a fixture. Measured from the
integrated `main` at `e54e071`.

| resource | at M2-F.1 | **M2-F.3 accepted** | delta | ceiling |
|---|--:|--:|--:|---|
| ZEROPAGE | 166 | **166** | — | — |
| BSS | 694 | **694** | — | — |
| reservation draw | 105 of 124 | **105 of 124** | — | 124 |
| protected surplus | 13 | **13** | untouched | must stay 13 |
| **bank 63 (fixed)** | 4,290 | **4,310** | **+20** | **RATIFIED AT 83/83, ZERO REMAINING** |
| bank 4 (battle code) | 2,663 | **2,865** | +202 | 2,908 — 43 free |
| bank 5 (combat) | 530 | **2,931** | **+2,401** | 3,412 — 481 free |
| bank 6 (battle resources) | 3,417 | **3,408** | **−9** | 0 growth authorised |
| CHR | 262,144 | 262,144 | **byte-identical** | 0 growth |
| combat overlay | 235 of 288 | **235 of 288** | — | 235 |
| new permanent RAM | — | **0** | — | 0 |

> **BANK 63 IS THE BINDING CONSTRAINT NOW, AND IT IS CLOSED.** Headquarters
> ratified 83/83 consumed with **zero authorised capacity remaining**: the
> five-byte remainder 022-E.2 left unratified was authorised by 023-D §5,
> spent on the resolution-priority dispatch, and is **not available for
> engineering use**. Any further NET growth in bank 63 requires explicit
> Headquarters authorisation; additional functionality must otherwise fit
> inside the existing allocation by optimisation or authorised relocation.
>
> Bank 5 is where the resolver lives and has 481 bytes left. Bank 4 has 43 --
> small enough that 023-D.1 put a six-byte message clear in bank 5 rather than
> bank 4, since `wtext` is in the fixed bank and reachable from either.

**ZERO NEW PERMANENT RAM.** The 235-byte combatant model is 62 `=` aliases
over the M2-E scene overlay; the only permanent bytes M2-F.1 uses are the
eight `pty_res`/`pty_lck` bytes drawn in 022-C.2 under the §8 authorisation.

**BANK 63's CEILING IS 4,295 AND THE DRAW IS 63 OF 68.** 022-C §5 authorised
68 bytes of new fixed bank for the whole milestone, measured from the accepted
M2-E baseline of 4,227. Five bytes remain, and §18 makes exceeding the ceiling
a stop condition rather than a judgement call.

### The three resource conflicts, re-ranked

§9's ordering is unchanged in kind and two of the three figures moved:

1. **Internal RAM.** 420 bytes physically unallocated, 407 of the reservation
   remaining, **19 of the authorised 124-byte draw left**, and the 13-byte
   surplus is a floor rather than a pool. M2-F.1 took none of it.
2. **NMI duration.** The water-animation vblank margin is a **sampled
   minimum**, not an allowance, and it is **not a constant**: 111 at M2-C, 109
   at M2-D, **112 at M2-F.1**. It moves because bank 62/63 code and tables
   relocate and an indexed read costs one extra cycle when the index carries
   across a page. Re-measure after any change that moves fixed-bank code. The
   escalation threshold is 100.
3. **Fixed PRG bank capacity.** Banks 62 and 63 are the constraint and bank 63
   has five authorised bytes left. **What changed in kind is that banks 2–61
   are no longer unreachable**: M2-F.1 linked the first executable code into
   bank 5 and it runs through the qualified far-call convention. 491,520 bytes
   that no code could execute from now have a sanctioned way in — one that
   costs 149 cycles a call and may not nest.


---

## 024-E-R2, the combat presentation correction

Measured on the candidate at `49eb0aa`, production ROM
`9867931e27a3558026186adfd346fcabaccb67cbeafc9ec5f36a31399b9aecf0`.

| resource | at M2-F.3 | **024-E-R2** | delta (cumulative) | ceiling |
|---|--:|--:|--:|---|
| ZEROPAGE | 166 | **166** | — | — |
| BSS | 694 | **694** | — | — |
| reservation draw | 105 of 124 | **105 of 124** | — | 124 |
| protected surplus | 13 | **13** | untouched | must stay 13 |
| bank 63 (fixed) | 4,310 | **4,269** | **−41** | ratified 83/83, zero remaining |
| bank 62 (fixed) | 6,879 | **6,879** | — | — |
| **bank 4 (battle code)** | 2,865 | **3,567** | **+702 since M2-F.3** | **RATIFIED AT 3,567 — ceiling equals occupancy** |
| bank 5 (combat) | 2,931 | **3,069** | +138 | 3,412 — 343 free |
| bank 6 (battle resources) | 3,408 | **3,435** | **+27** | +32 granted, 5 unspent |
| CHR | 262,144 | 262,144 | **byte-identical** | 0 growth |
| combat overlay | 235 of 288 | **238 of 288** | **+3** | 238, 50 spare |
| new permanent RAM | 0 | **0** | — | 0 |

> **BANK 4'S CEILING NOW EQUALS ITS OCCUPANCY, AND THAT IS DELIBERATE.** The
> bank was recorded for three milestones as "growth against the window rather
> than against a fixed-bank ceiling" — true of the *hardware* and read as
> though it were true of the *authorisation*, so 024-E-R2's 147-byte overage
> against its own estimate was invisible to every automated check and was
> caught only because the report stated it. Headquarters ratified **3,567**,
> and `HostM2f1ResourceMetadata.test_bank_four_is_within_its_ratified_ceiling`
> now fails on any further growth. The bank is switchable and physically holds
> 8,192, so **4,625 bytes remain unused**: the constraint is authorisation,
> not capacity.

### Where bank 4's 424 bytes since R1's 3,143 went

| | bytes |
|---|--:|
| `bt_enemy_run` — the resumable row-run painter, both source paths | 156 |
| `bt_enemy_cells` — the per-enemy range lookup and its bounds check | 64 |
| `bt_enemy_tick` — the pass driver and the empty-frame gate | 60 |
| `bt_enemy_want` — both cadences and the DEFEND suppression | 55 |
| `bt_cell_offset` + `bt_cell_addr` — shared with `bt_formation` | 16 |
| **new procs, total** | **351** |
| A1, A2 and C1 (prompt, highlight ownership, impact flicker) | 74 |
| call sites, the `bt_ehit` lifecycle and the `bt_menu_dirty` request | ~30 |
| **recovered first** — the duplicated shift chain (19) and a redundant range test (4), less `bt_formation`'s inlined arithmetic | **−31** |

**THE DELTA COLUMN SPANS EVERY REVISION SINCE M2-F.3, NOT JUST THIS ONE.**
Between that accepted candidate and this one lie assignment 024, BPI-001 and
its R1 and R2 refinements, 024-E and 024-E-R1 — so bank 4's +702 and bank 5's
+138 are cumulative, and only the 424 broken down above belong to 024-E-R2.

**Bank 63's −41 is likewise cumulative and is NOT a saving to spend.**
024-E-R2 adds no fixed-bank code at all; 024-C1 alone returned 13 by deleting
`battle_frame`'s stage gate, and the rest is earlier returns and relocation.
The ratified 83/83 position is unchanged and the remainder is not available
for engineering use.
