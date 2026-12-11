# M2-D implementation report: the battle scene foundation

**Assignment 020**, continued under the architectural decision of
2026-12-11. A dedicated, non-scrolling battle scene establishing the visual,
architectural and interface foundations of the approved battle system.

**§1 DOES NOT AUTHORIZE FUNCTIONAL COMBAT, AND NONE EXISTS.** §14 excludes
turns, initiative, damage, enemy AI, magic, skills, Resonance execution,
status processing, rewards, encounter scheduling, saving and the M2-E
overlay. What is here is a scene the Executive can enter, inspect, navigate
and leave.

**Measured [M], from the linker [L], from the generator [G].**

| | |
|---|---|
| approved design | `docs/design/BATTLE_SYSTEM_DESIGN.md` |
| living description | `docs/architecture/BATTLE_SCENE.md` |
| allocation decision | `docs/decisions/0005-m2d-battle-scene-allocations.md` |

---

## 1. Baseline — §2

**All ten of §2's reference figures were verified against the repository
rather than taken on trust**, which is what §2 asks for.

| §2 states | Verified |
|---|---|
| 1,052 qualification tests | `evidence/m2c-party/gate.log` |
| 43 Mesen items, 1,849 checks | `evidence/m2c-party/qualification-summary.json` |
| 444 bytes available internal RAM | `resource_report.py` |
| 431 bytes remaining reservation | `resource_report.py` |
| 13 bytes unreserved surplus | `resource_report.py` |
| 480 KiB unallocated switchable PRG | banks 2–61 × 8,192 = 491,520 |
| 242 KiB available CHR | units 14–255 × 1,024 = 247,808 |

Baseline `25e256c`, working tree clean, and `make all` reproduced the
production ROM `97384f50…` before any change. Branch `m2d-battle-scene`.

---

## 2. Architecture — §4

### A separate scene, and "separate" means a separate loop

`battle_enter` does not return until the battle is over. While it runs,
**none of** `player_update`, `ent_update_all`, `camera_update`,
`stream_update`, `npc_tick`, `interact_update`, `player_draw`, `ent_draw_all`
or `water_tick` **is called at all** — not suspended by a flag.

**`stream_update` is the one that matters.** The streamer owns
`$2000-$23BF` and queues terrain from the loaded map; a single column
crossing would punch exploration tiles through the battlefield. A guard can
be forgotten; a loop that never names the routine cannot be, and
`HostBattleSceneContract` asserts the loop names none of them.

### The switchable bank, and no nesting

| | |
|---|---|
| scene body + its resources | **`BANK04`, switchable**, 3,642 bytes [L] |
| lifecycle, entry, return, fade | **bank 63, fixed**, 209 bytes [L] |
| far calls per frame | **one**, at the scene level |
| nested far calls | **none** — a host test asserts `battle.s` names no far-call symbol |

The scene body calls fixed-bank services with an ordinary `jsr`; banks 62 and
63 are always mapped. **It must not call `far_call`** because it already runs
inside one, and `BANKED_EXECUTION.md` records that nesting is designed safe
and **not qualified**.

**Window A holds the battle bank for part of every battle frame, by design.**
A test asserts window A is only ever the resource bank or the battle bank, and
is the resource bank once the battle is over. An earlier version of that test
demanded the resource bank at every frame boundary and failed — a frame
boundary can legitimately fall inside the far call.

### CHR, and the R1 font contract

| Register | Battle | Exploration | |
|---|---|---|---|
| R0 | **unit 14–15** (battlefield + enemies) | the water animation bank | restored by `world_configure_banks` → `water_init` |
| **R1** | **untouched** | the production font, units 2–3 | **§4's font contract, preserved** |
| R2–R5 | **units 16–19** (240 pose tiles + 3 icons) | unit 4 + reservation | restored on return |

**R0 cannot be "restored" to a remembered value** — it is the animated water
bank. The post-battle requirement is membership of the set the asset compiler
approved, and a test checks that rather than equality. An earlier version
compared it byte-for-byte and reported a drift of 8 → 10, which was the test
being wrong.

---

## 3. Entry and return — §5

### Entry

**SELECT held + A**, chosen because it is free: A alone is an interaction,
B + A cycles the map, and SELECT's own handler needs a *new* press rather than
a held one. **Entry only at `player_step == 0`** — §5 requires it, and a
partially completed step has a committed source metatile and an uncommitted
destination.

### Return costs ZERO bytes of RAM, and it is qualified

The scene writes no exploration variable, so return replays the **live**
player position through the **existing** `entry_*` arrival record.

| §5 requires preserved | How | Verified |
|---|---|---|
| map identity | `demo_map` never written | ✓ |
| player tile | `entry_mt_x` / `entry_mt_y` | ✓ |
| player facing | `entry_dir` | ✓ |
| **camera position** | **derived** by `camera_init` | ✓ |
| persistent party state | the scene never calls `party_put` | ✓ |
| transition suppression | **armed by `player_init`** at the arrival tile | ✓ |
| interaction state | `interact_clear` + `act_pending` = 0 | ✓ |

**Not assumed from the architecture.** The architectural decision was
explicit that avoiding exploration variables is not evidence, so
`EmulatedBattleReturnLifecycle` compares a full snapshot — map, tile, facing,
both camera axes, the suppression triple, `act_pending`, the render mask, all
of party state, `pty_bad`, every entity identity and five mapper registers —
before and after, **over four repeated battles**.

### NPC restoration semantics, investigated and NOT silently changed

> **Returning from battle re-instantiates every NPC at its authored tile.**

That is exactly what a map transition already does (`load_scene` →
`world_load_map` → `npc_spawn_all`), so it introduces no behaviour the engine
did not have. It is nonetheless **observable**, so it is asserted by a test
rather than left to be found, and recorded in `BATTLE_SCENE.md` §3.

* **no NPC is duplicated** — the table is rebuilt, not appended to; the
  identities are compared;
* **no interaction fires twice** — `act_pending` and `act_result` are both
  zero after a return;
* **a pacer's position is not preserved**, and preserving it would mean
  per-NPC state across a battle: new RAM, and a behaviour change rather than
  a restoration.

**A PACER OSCILLATES**, which the test had to account for: the first version
sampled its position once after 240 frames, found it back on its authored
tile, and reported that no NPC had moved. It now samples until a difference
is observed.

### Transition measurements — §5

`tools/measure_battle.py`. Evidence: `evidence/m2d-battle/battle_cost.txt`.

| | exploration → battle | battle → exploration |
|---|--:|--:|
| total duration | **28 frames** | **39 frames** |
| of which forced blank | **2** | **25** |
| first correctly rendered frame | 27 | 38 |
| controllable again | 27 | 38 |
| **scene load** | **68,413 cycles, 2.3 frames** | — |

**The asymmetry is the right way round.** Battle entry composes one screen
from compiled tables; the return runs the full `load_scene`, which fills both
physical nametables and takes 825,256 cycles — 27.7 frames — by itself.
Battle composition is **twelve times cheaper**.

---

## 4. Presentation — §6

256 × 240, tile-aligned, nametable 0 only.

```
 rows  0..17   BATTLEFIELD          enemies left, party right
 row  18       separator
 rows 19..21   MESSAGE AREA
 rows 22..29   COMMAND (cols 0..13) | PARTY STATUS (cols 14..31)
```

### The palette bands, and why they exist

An NES attribute byte gives one palette per **2 × 2 tiles**, so a palette
boundary anywhere but an even row is unrepresentable. The layout is therefore
banded, with both boundaries even:

| tile rows | palette |
|---|---|
| 0–11 | 1 — sky, foliage, stone, **and every enemy** |
| 12–17 | 2 — ground |
| 18–29 | 3 — the interface frame |

**The compiler enforces it and the ROM is checked against it separately.**
`validate_battle` refuses artwork whose tile palette disagrees with its band,
refuses an odd-positioned or odd-sized enemy, and refuses an enemy that
straddles two bands — so a composited formation needs **no attribute patch at
all**. An emulated test then reads the attribute table the ROM actually wrote
and compares all 64 bytes against the band rule, which is a different claim:
the compiler could be right and the emitter wrong.

The first versions of both battlefield grids were **rejected** by that check,
which is the check doing its job.

### Status panel: one row per member, and two does not fit

The panel interior is rows 23–28. Four members at two rows each needs 23–**30**,
and **row 30 is the attribute table** — `wtext_check` refused slot 3's second
line as a caller bug, correctly, and the symptom was `wtext_bad` = 2 with the
last member's figures missing.

| | |
|---|--:|
| name, 8 characters | column 16 |
| HP, five digits | column 25 → **30 of 32** |

Every displayed name and figure comes from **party state** through
`party_get`; the authored 999-HP character exercises the 16-bit width in the
shipped demo rather than only in a test.

### Two environments, three formations

| | |
|---|---|
| **MEADOW** | outdoor: sky, clouds, trees, hills, grass — §6's outdoor requirement |
| **CAVERN** | enclosed roof, stone walls, stalagmites, floor |
| **FOUR GRUBS** | four 2×2 enemies in a line — §8's four-small formation |
| **MIXED** | one 4×2 HOWLER and two GRUBs at different depths |
| **THE WARDEN** | one **4×4 tile, 32 × 32 pixel** boss |

**Enemies are background tiles**, which is the whole §8 architecture: four
16×24 party members already cost 24 of the 64 hardware sprites, and a
background enemy has no sprite-size limit — which is what makes a four-tile-square
boss possible at all.

`d` in the cavern grid is **the backdrop tile in palette 1**, and it exists
for the quadrant rule: the backdrop tile is entirely colour 0, which is the
shared `$3F00` colour whatever palette it is drawn in, so `d` is visually
identical to `.` and can share a quadrant with palette-1 stone.

---

## 5. Character rendering — §7

| | |
|---|---|
| overworld | **16 × 16**, four sprites — **unchanged**, asserted |
| battle | **16 × 24**, **six** sprites, 2 × 3 |
| designs | **four distinct silhouettes**, one authored sheet per party **slot** |
| poses | **ten**, identical names and order in every sheet |

### Six sprites, not eight

The obvious implementation is two `ms_draw_16x16_at` calls — eight sprites and
two wasted tiles per frame, **32 of 64 for the party instead of 24**. So
`ms_draw_16x24_at` reuses the **qualified** clipper for the top 16 × 16 and
places only the bottom 16 × 8 row itself.

**`ms_draw_16x16_at` was deliberately not refactored into a shared cell
loop.** It would be tidier and it would put a multiply in the per-frame
exploration path that M1-B and M1-C qualified, inside a reservation whose
margin is 144 cycles. What the three sizes **must** share is the clipping
rule, and they do: `MS_CLIP_X` and `MS_CLIP_Y` are named in `world.inc` and a
host test forbids either proc spelling the number out again. **The ROM was
byte-identical after that extraction**, which proves it was a pure refactor.

### Four designs, not four palettes

| Slot | Design | Distinguishing silhouette |
|---|---|---|
| 0 | ROWAN | rounded hood, cloak widening at the hem |
| 1 | SABLE | conical hat, staff line down the left edge |
| 2 | BRIAR | crested helmet, wide pauldrons, heavy boots |
| 3 | WREN | ponytail streaming right, bow on the left |

The first version shared one silhouette and distinguished the four by
**palette alone**; the architectural decision required genuine designs before
the owner package. **240 pose tiles is the whole 4 KiB sprite pattern
table**, which is why the scene maps four CHR units through R2–R5.

**The design follows the SLOT, not `pty_id`** — the sheets are authored in
slot order. And **every sheet must carry the same ten poses in the same
order**, because `BT_POSE_*` names an index; the compiler refuses a sheet that
renames or reorders one.

**The demo roster grew from two members to four** so the Executive can
evaluate all four designs and the front/back pairing by playing. The
empty-slot cases it used to cover from authored data are covered by
instrumented tests that force holes, including a party occupying slots 0 and 3
— the case a count-bounded loop would get wrong.

### The sprite budget, and the stagger

| | sprites |
|---|--:|
| four members at 16 × 24 | **24** |
| the active-character indicator | 1 |
| **measured maximum** | **25 of 64** [M] |
| **measured sprites per scanline** | **3 of 8** [M] |

**The vertical stagger is what keeps the party inside the scanline limit.**
Members are 28 pixels apart, more than the 24-pixel sprite height, so **no
two share a scanline** — `validate_battle` enforces that at compile time
against the authored positions, and a test observes the consequence.

**No intentional flicker**, and the animation was measured too: the worst
scanline during a demonstration dispatch is also within 8.

---

## 6. Interface — §9

| | |
|---|---|
| commands | **ATTACK, MAGIC, SKILL, DEFEND, ITEM, FLEE** |
| navigation | up/down, wrapping both ways |
| selection | A — ATTACK goes to targeting, MAGIC/SKILL open a submenu |
| **cancellation** | B, from a submenu and from targeting |
| target selection | left/right/up/down, bounded by the formation's own count |
| single/all toggle | SELECT in a submenu, for an illustrative spell |
| submenus | four illustrative abilities — a real list is resource-defined and **[RESERVED]** |
| exit | **START** |
| environment / formation | SELECT / B + SELECT in the menu |

**No command alters party state.** §9 forbids it and two things enforce it: a
host test asserts `battle.s` never names `party_put`, `party_add`,
`party_remove`, `party_init` or `party_clear`; and an emulated test compares
**the whole 81-byte party block** byte-for-byte across a dispatch.

**Every message says what WOULD happen** — "ATTACK: NO DMG", "ITEM: NOT YET"
— which is §9's "clearly documented demonstration feedback for actions that
are not yet implemented". None claims anything was resolved.

### The per-frame VRAM cost is zero on a steady frame

By design. The battlefield, the panels, the names and the figures are written
**once in forced blank**; the three indicators are **sprites**, so moving a
cursor costs no VRAM at all.

| | [M] |
|---|--:|
| a steady battle frame | **0 bytes** |
| **queue high-water mark** | **30 of 84** |
| refusals / bad requests | **0 / 0** |

30 is two 5-byte fills plus one 20-byte write — a message change, exactly as
designed.

---

## 7. Resources — §10

| | M2-C | after M2-D | Δ |
|---|--:|--:|--:|
| zero page | 166 | **166** | **0** — §10 forbids overlaying it |
| BSS | 670 | **686** | **+16** |
| **free internal RAM** | 444 | **428** | **−16** |
| remaining reservation | 431 | **415** | **−16** |
| **unreserved surplus** | 13 | **13** | **0 — untouched** |
| cumulative draw vs the 124 ceiling | 81 | **97** | 27 left |
| bank 63 | 4,410 free | **4,201 free** | −209 |
| **switchable bank 4** | unused | **3,642 used** of 8,192 | |
| CHR occupied | 4,272 | **9,168** | +4,896 in units 14–19 |

**All sixteen bytes come from the reservation, not thirteen from the surplus
and three from the reservation** — decision 0005 §1 records the amendment and
why: §3 of assignment 019 makes the surplus a **floor**, not a pool.

**No second VRAM queue and no second OAM buffer.** The scene composes through
`metasprite.s` and publishes through the existing `oam_dirty` handshake; a
host test asserts it never touches `oam_buffer` directly.

| | [M] |
|---|--:|
| **sampled stack depth** | **19 bytes of 256** — the same as M2-A's |
| NMI entry to last PPU register write | **1,364 cycles** of vblank's 2,276 |

**That NMI figure is entry to the LAST PPU WRITE, not the whole handler** —
invariant 5. The whole handler overstates the vblank cost by about 610
cycles.

---

## 7a. THE VBLANK MARGIN MOVED, AND IT IS A DOCUMENTED FIGURE

**111 → 109 cycles**, on **one** of four workloads. This is reported rather
than smoothed over because CLAUDE.md names it as one of three resource
conflicts that will bind M2, and calls it "a measured margin, not an
allowance".

| Workload | M2-C | M2-D |
|---|--:|--:|
| production route | 113 | **113** |
| synthetic state 0, player only | 115 | **115** |
| synthetic state 1, +2 NPCs | 113 | **113** |
| **synthetic state 9, 8 active / 3 rendered, moving** | **111** | **109** |
| rendering-enabled writes outside vblank | 0 | **0** |
| total writes measured | 1,308 | **1,308** |

**M2-D adds no work to the steady exploration frame.** Its gesture check sits
inside `handle_input`'s A-press branch, so a frame with no input executes
none of it — verified by reading the steady path's call list, which is
unchanged.

**What did change is where the code sits.** `metasprite.s` gained
`ms_draw_8x8` and `ms_draw_16x24_at`, and `battle_entry.s` added 209 bytes to
`WORLD2`, so bank 62 and 63 code and tables **relocated**. On the 6502 an
indexed read costs **+1 cycle when the index carries across a page
boundary**, which is the understood cause of a two-cycle shift and explains
why only one workload of four moved.

**The specific access has not been isolated**, and claiming otherwise would
be a guess. What follows from it is a practice rather than a fix:

> **This figure is not a constant. Re-measure it after any change that moves
> bank 62 or 63 code.**

A sound driver remains the obvious next claimant on that margin, and it now
has **109** cycles rather than 111.

---

## 8. Qualification — §11

Every item was executed and its result observed. Evidence lives in
`evidence/m2d-battle/`.

### The reconciled regression gate

| | |
|---|---|
| command | `make test-parallel`, four workers |
| **tests expected / executed** | **1,126 / 1,126** |
| passed | **1,126** |
| failed / errored / **skipped** | **0 / 0 / 0** |
| missing / duplicated / unexpected | **0 / 0 / 0** |
| wall clock | ~26 min, slowest worker |
| **verdict** | **PASS** |

**+74 on M2-C's 1,052**: 42 emulated battle tests, 16
`HostBattleSceneContract`, 7 `HostBattleCharacterDesigns`, 4
`HostM2dValidationPackage`, 3 `HostGeneratedIncludePlacement`, 2
`HostFixtureResourceTrees`.

**THE GATE FAILED TWICE BEFORE IT PASSED, AND BOTH FAILURES WERE STALE
ASSERTIONS OF MINE** — §10 records all three corrections. The third was an
**unexpected skip**, which the gate treats as a failure condition and which I
had seen locally as `OK (skipped=1)` without chasing it. A gate run must
report zero skips; that skip was a defect in the test, not a tolerable
outcome.

### Sustained stability runs

The three 36,230-frame runs are in this inventory and passed. They are also
most of the gate's duration: a worker carrying one takes ~1,490 s against
~831 s for a worker carrying none.

### Authentic Mesen qualification

| | |
|---|---|
| command | `make mesen-qualify` |
| **items / checks / failed** | **44 / 1,893 / 0** |
| M2-D's new item | **`world-battle`**, 44 checks, **authentic**, **0 mutating calls** |
| previously | 43 items / 1,849 checks |
| screenshots | `battle-menu`, `battle-targeting`, `battle-returned` |

`world-battle` drives the **entry gesture, the command menu, targeting, the
demonstration dispatch and the exit through the controller** and reads
`emu.getScreenBuffer()` — which is the one kind of evidence the Python
emulator cannot give, because it models PPU memory and not video. Every
expected tile index is computed in the script from the documented font
contract.

**Four of its checks were wrong before the engine was**, and each is recorded
at its site: `H.oam()` does not exist (the harness exposes `H.oam8`); screen
row 4 of the meadow is a **uniform sky** and legitimately has one colour;
`demo_redraw` reads zero throughout `load_scene` so the exit wait needed a
*settled* state; and a single screen row is the wrong oracle for "there is
artwork here" — it now samples the whole battlefield region.

### Mapper-write timing, determinism, artifacts

| | |
|---|---|
| water sweep | **1,308 writes, 0 outside vblank**; margins 113 / 115 / 113 / **109** — see §7a |
| `make validate` | **exit 0**, complete second build, byte for byte |
| `make world-validate` | **exit 0** |
| `release/`, `release-demo/`, `release-engine/`, `evidence/owner-validation/` | **untouched**, verified with `git status` |

### What this qualification is not

**Every figure is sampled.** §11 forbids describing a sampled maximum as an
exhaustive worst case, and M1-D.0's fourth acceptance condition applies: the
timing, OAM, scanline, queue and stack figures are maxima over the frames
these tools actually executed.

---

## 9. Negative controls — §11

**Thirteen in all**; `tools/run_farcall_controls.sh` runs them and reports
**both halves** of each. Evidence: `evidence/m2d-battle/controls.log`. M2-D
adds three, and §11 names exactly what they must demonstrate.

| Control | Must fail | Result | Must still pass | Result |
|---|---|---|---|---|
| **`break_battle_restore.py`** — broken scene restoration | `EmulatedBattleReturnLifecycle` | **FAILED as required** | `EmulatedBattleEntryExit` **and** `EmulatedBattleComposition` | **both passed** |
| **`break_battle_oam_flush.py`** — stale OAM publication | the stale-sprite test | **FAILED as required** | entry **and** `EmulatedBattleCharacterRendering` | **both passed** |
| **`break_battle_bounds.py`** — invalid interface boundary | the target-cursor bound | **FAILED as required** | the command cursor **and** the no-party-write test | **both passed** |

The ten earlier controls (three far-call, four text, three party) all still
discriminate on both halves — the full table is in `evidence/m2d-battle/`.

### Each names ONE decision, and the must-pass halves prove it

* **`break_battle_restore`** removes the `entry_*` copy, so `player_init`
  falls through to the map's authored spawn. Entry and composition still
  work: it breaks *where the player returns to*, not whether a battle runs.
* **`break_battle_oam_flush`** removes `ms_init` + `OAM_DMA_NOW` before
  unblanking. **This is the defect the owner found by playing in M1-D.1** and
  that a whole round of automated qualification passed over, because the
  check sampled OAM one DMA too late — which is why the test that must fail
  here steps to the exact instruction where rendering resumes rather than
  sampling per frame. Character rendering still passes, because the flash is
  **one frame**.
* **`break_battle_bounds`** removes the formation bound on the target cursor.
  The command cursor's bound is a separate decision and survives; so does the
  no-party-write guarantee, because nothing in the scene ever writes party
  state.

**The index is still checked at the point of use**, deliberately, so this
control demonstrates a *boundary* defect rather than uncontrolled execution:
`bt_enemy_cursor` draws the indicator off screen for an out-of-range target
instead of reading past the table.

---

## 10. Defects in my own work

**Ten, and none was visible by reading the code.** Recorded because the
project's practice is to record them, and because eight of them were found
only by executing the scene.

| | What |
|---|---|
| 1 | **`wtext_cursor` stores its row in `cnt0`** — where my text loops kept their index. `bt_load` never returned; the screen stayed black at fade level 0 with a perfectly composed scene behind it, which reads as a fade bug |
| 2 | **`ppu_render_on` takes the mask in A** and I fell into it with A = 0. Forced blank by another name |
| 3 | **Nine of ten messages exceeded `WTEXT_MAX`**, refused as caller bugs — `wtext_bad` = 9 and a blank message line, not a clipped message |
| 4 | **`wtext_clear` is bounded by the same check**, so a 30-tile clear was refused and the line never cleared |
| 5 | **`bt_member_name` used `tmp0`/`tmp1`** — the live cursor `wtext_cursor` had just computed. The name was written nowhere |
| 6 | **The target cursor threaded through `tmp0` and stored it unconditionally**, so a frame with no press wrote whatever was there. It reached 248 in a four-enemy formation |
| 7 | **Environment and formation names were not NUL-terminated**, so `wtext_write` ran past them and was refused |
| 8 | **`fade_in` applies the MAP's palettes.** Calling it after composing a battle replaced every battle palette with the overworld's: the background palette came back byte-identical to exploration's and the interface text rendered orange |
| 9 | **The indicators were drawn in colour 3** — near-black against the sky, barely findable |
| 10 | **Four members at two status rows each needs row 30**, the attribute table |

### And two defects in the measurement tool, which would have been false claims

* it reported a **VRAM queue high-water mark of 0 of 84**, because it sampled
  at frame boundaries — where the NMI has already drained the queue. The
  documented trap; it now samples at NMI entry;
* it reported a **scene load of 0 cycles**, because it began stepping after
  the compose was already over.

### Six of my tests were wrong before the engine was

Worth separating, because a failing test is not evidence of a defect:

* **`enter_battle` returned before any composition reached OAM**, so six
  tests read zero sprites;
* a **Y-band filter caught the active indicator** as a seventh cell of
  member 0;
* **window A at a frame boundary** can legitimately be the battle bank;
* the **stale-OAM check sampled per frame** across a 2.3-frame blank and
  stepped past it;
* the **authored NPC positions** were captured 40 frames after boot, by which
  time a pacer had moved;
* **R0 was compared byte-for-byte** when it is the animated water bank.

---

## 11. Known limitations

1. **No mechanic is implemented** — §14. No turn, initiative, damage, AI,
   magic, skill, Resonance resolution, status, reward or encounter scheduler.
2. **Artwork is provisional** — §6 permits it. The four silhouettes are
   engineering fixtures, not final designs, and establish no character.
3. **Returning from battle resets NPC positions** to their authored tiles.
4. **The row a character occupies is authored and cannot be changed in
   play** — §6 requires the rows be *rendered*, and nothing assigns them.
5. **The M2-E overlay does not exist**, so exploration's 533 bytes of idle
   working memory stay idle during a battle rather than being reused.
6. **Nested far calls remain unqualified**; the scene body may not make one.
7. **Status flag bits, equipment effects and progression remain storage
   without semantics** — M2-C's limitation, unchanged.
8. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here, and §11 forbids describing a sampled maximum as a
   worst case.

---

## 11a. THE EXECUTIVE PLAYTEST, AND THE TWO PRESENTATION CORRECTIONS

Items 1, 3, 4, 5, 7, 9, 10, 11 and 12 **PASS**, with the black-return defect
confirmed fixed by direct play. Items **2** and **8** came back **FAIL** and
item **6** a **HOLD**. The correction is presentation only: no architecture
change, no mechanic, no layout change, **no new RAM**, and the accepted
decisions listed in the re-review assignment are untouched.

### Defect 1 — the enemies did not confront the party, and that was the lesser half

The report: "the enemies are forward-facing, which doesn't feel right when the
party is left-facing."

The silhouettes were indeed front-facing. **Investigating it found a second,
larger problem that the first would have masked:** the enemy bodies were drawn
in background palette 1's **colour 1**, and in MEADOW that palette is
`0F 21 30 18` — **colour 1 is the sky**. The space around the creature was
colour 0, which is the shared backdrop at `$3F00` and is **black**. So:

| | |
|---|---|
| what was authored | a legible creature |
| what MEADOW rendered | a **black rectangle** with two white eye dots, the creature invisible inside it |
| what the Executive saw | something facing them |

Measured, by magnifying the authentic Mesen frame: the WARDEN's body pixels
and the sky pixels were the **same colour value**. Reorienting the
silhouettes alone would have changed nothing visible.

**All three designs were redrawn**, as single pixel grids sliced into tiles
rather than tile by tile — the previous boss shared one solid `l_fill` across
its interior, which is why its outline read as a rectangle. The colour
contract is now stated at the site in `field.battletiles`:

| index | role | MEADOW | CAVERN |
|--:|---|---|---|
| 0 | **forbidden inside an enemy** | black | black |
| 1 | filler | `$21`, the sky | `$07`, dark brown |
| 3 | body | `$18` olive | `$27` light orange |
| 2 | accent — eyes and teeth | `$30` white | `$17` mid brown |

`HostBattleEnemyFacing` asserts it, plus two **asset-level** invariants for
facing, because "facing" is a subjective judgement a screenshot test would
express brittly and the assignment reserves it to the Executive:

1. **the accents lead** — their mean x is in the right half of the figure and
   clearly right of the body's own centre of mass. A front-facing creature
   puts its eyes either side of centre, so their mean lands *on* it;
2. **the silhouette is not its own mirror** — more than 20% of the set pixels
   differ from the horizontal flip. A portrait pose is very nearly symmetric.

### The boss is 32 × 32 pixels and six places said 64 × 64

Item 6's note was "the boss actually feels small but it could be the
forward-facing defect throwing me off." Both halves turned out to be right,
and the first half is a **documentation defect**: a `tiles` entry is one
**8 × 8** tile, so the four-by-four WARDEN is **32 × 32 pixels** — a *quarter*
of the claimed area. The figure was wrong in `battle.json`,
`field.battletiles`, `M2D_REPORT.md`, `M2D_HANDOFF.md`, `CLAUDE.md` and the
validation package. Nothing computed from it, so no behaviour was wrong.

**No dimensional change has been made.** Item 6 is a HOLD, the assignment
authorises none, and the mass was redistributed inside the same box instead —
from 100% fill (a rectangle) to 71%, with horns swept back left, the head and
eyes upper right, teeth at the leading edge, an arm reaching right to a claw
and a planted stance along the bottom. The test now pins both the pixel
dimensions and the absence of the old figure from the assets and the packager.

### Defect 2 — `BT_F_CURSOR` was set and read by nothing

"There is no cursor telling me my current selection."

The flag was **defined** in `world.inc` and **set** by `bt_input`'s
`redraw_cursor` on every move. Nothing consumed it. The menu navigated
perfectly and drew nothing, and because `bt_cmd` was always correct **every
test that read it passed** — including the one called
`test_the_command_cursor_moves_and_wraps`, and the Mesen checks
`battle-cursor-down` and `battle-cursor-up`. The Executive found it in
seconds of play.

`bt_cursor_draw` writes a `>` at **column 1** of the command panel — the
border is column 0 and the labels start at column 2, so the column was free by
construction:

| | |
|---|---|
| derived from | `bt_cmd` alone |
| rows written | **all six, every time** |
| queue cost | 6 × (1 + `Q_CMD_HEADER`) = **30 of 84**, only on a frame where the selection moved |
| sprites | **none** |
| RAM | **none** |
| measured queue peak over a full cursor cycle, **sampled at NMI entry** | **30** |

Rewriting the whole column makes a **stale marker unrepresentable**: erasing
only the previous row needs the previous row remembered, and a remembered row
can disagree with `bt_cmd`. A background glyph is also unmistakably a
different kind of thing from the acting-character arrow, the targeting
indicator and the Resonance mark, **all three of which are sprites** — and it
costs no sprite, so §5's budget and the eight-per-scanline limit are
untouched.

### What this cost

| | |
|---|--:|
| `src/world/battle.s` | **+81 bytes** of bank 4 — 3,787 → 3,868 of 8,192 |
| RAM | **0** |
| sprites | **0** |
| queue bytes on a steady frame | **0** |
| production ROM | rebuilt; the enemy CHR and one proc changed |

### A VACUOUS QUEUE MEASUREMENT, FOUND BY THE CURSOR

The cursor's own budget test read **0 of 84 on every sample**, and the reason
is the trap CLAUDE.md already records: `ppubuf_len` sampled at a **frame
boundary** always reads zero, because the handler has flushed by then. The
assertion `peak <= 84` was therefore satisfied by a cursor that queued
nothing.

Two existing tests in `EmulatedBattleVramBudget` were measuring the same way,
and one of them — `test_a_steady_battle_frame_queues_nothing` — asserted
**exactly zero**, so it was vacuous outright: it would have passed on a build
that queued 84 bytes every frame. Both now sample at the instruction the NMI
vector points at, and both say what they measured:

| | at a frame boundary | at NMI entry |
|---|--:|--:|
| a steady battle frame | 0 | **0** (the claim is now supported) |
| the interface workload | 0 | **30 of 84** |
| a cursor move alone | 0 | **30 of 84**, exactly the predicted arithmetic |

The cursor test asserts the peak **equals** 30 rather than merely being under
84, and the interface test asserts the peak is **greater than zero** — a
ceiling test that never approaches its ceiling cannot be told from one that is
not looking.

**That is the eighth vacuous-test shape this project has found by disbelieving
a passing check.**

### Two things found and deliberately not changed

1. **B from target selection returns to `BT_PHASE_SUBMENU` even for ATTACK**,
   which never opened a submenu, so a second B is needed to reach the command
   list. Pre-existing, outside this correction's scope, and now asserted
   as-is in `EmulatedBattleCommandCursor` so that changing it is deliberate.
2. **The CAVERN filler is a faint dark box** around each enemy, because there
   palette 1's colour 1 is a dark brown against a black field. Removing it
   needs a different palette layout, not a redraw.

---

## 12. ROM identity

| | |
|---|---|
| M1 closure, owner-accepted | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| after M2-A | `e61305e9…` |
| after M2-B | `5b4c6ce4…` |
| after 018-A | `4e0cc61d…` |
| after M2-C | `97384f50d1063c4c78aaa5c2b2c4062353aacfae82321f5c851b83d179561a17` |
| **after M2-D** | **`52a3019ae9934855aae9da3156cd9cc063bf0afb0e51bc9569f717a2254d1b61`** |

Test-only builds: party `254890b4…`, text `0c4c7911…`, probe `fb2773f6…`,
axis `1c359e8c…`, capacity `e13217e5…`. All four changed because they are
recursive `$(MAKE) world` builds and so contain the battle scene, and because
their resource trees gained the `battle/` symlink.

### An owner evaluation IS warranted, and that is the difference from M2-A to M2-C

The far-call trampoline, the text renderer and party state were all shipped
**with no caller**, so the production ROM's appearance was unchanged and no
playtest was needed. **M2-D changes what the player sees**: a reachable
battle scene with authored artwork, an interface and animation.

§15 is explicit that M2-D is complete only when the Executive approves the
presentation **through direct playtesting**, and `release-m2d/` is the
package for it. `M2D_PLAYTEST.md` carries the twelve-item checklist §12
specifies.
