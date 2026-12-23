# BPI-002 work package A -- battle graphics scalability

Measured on the built artifact. 4 enemy designs, 4 formations, 2 environments -> 8 scenes.

## 1. What a scene costs today

| scene (env, form) | cells | list bytes | distinct patterns | CHR bank |
|---|---|---|---|---|
| (0, 0) | 56 | 168 | 8 | 14 |
| (0, 1) | 59 | 177 | 10 | 14 |
| (0, 2) | 56 | 168 | 8 | 14 |
| (0, 3) | 90 | 270 | 10 | 20 |
| (1, 0) | 56 | 168 | 8 | 20 |
| (1, 1) | 59 | 177 | 10 | 22 |
| (1, 2) | 56 | 168 | 8 | 22 |
| (1, 3) | 90 | 270 | 10 | 20 |
| **total** | **522** | **1566** | **72** | |

Mean **65.2** cells a scene (worst 90) against **9.0** distinct patterns (worst 10). The dedup factor is about 7.2x: four identical creatures and every transparent cell over uniform ground collapse to one pattern each.

## 2. The per-scene window is a HARD limit and does not scale with inventory

A scene maps ONE 2 KiB background bank into R0, so its battlefield tiles and every composited enemy pattern together must fit **128 patterns** (122 with the packing reserve). That bound is per SCENE and is unaffected by how many designs the game contains: adding the 100th creature does not make an existing formation larger.

Worst scene today: **10 enemy patterns**. What consumes this window is enemies PER FORMATION and enemy SIZE, not the inventory -- which is why the two single-enemy formations are the large creatures.

## 3. Projection: 25, 50 and 100 designs

Applying the compiler's arithmetic. A design appears in formations; each (environment, formation) pair is a scene; each scene costs its cells in bank 6 and its patterns in a background bank, packed first-fit.

| designs | formations | scenes | bank 6 list bytes | CHR patterns | CHR units | % of unallocated |
|---|---|---|---|---|---|---|
| 4 | 4 | 8 | 1566 | 72 | 2 | 0.9% |
| 25 | 25 | 50 | 9788 | 450 | 8 | 3.4% |
| 50 | 50 | 100 | 19575 | 900 | 15 | 6.4% |
| 100 | 100 | 200 | 39150 | 1800 | 29 | 12.4% |

## 4. What binds first

| Resource | Today | Headroom | Binds at |
|---|---|---|---|
| Bank 6 scene tile lists | 1566 B of 4,102 occupied | 98 B to the ratified ceiling, 4,090 B to the physical bank | **first** |
| Background CHR | 3 banks | 234 unallocated units | not credibly |
| Per-scene pattern window | 10 of 122 | per scene, not per inventory | a larger FORMATION, not more designs |
| Sprite budget | 24 of 64 for the party | 40 | effects, see §5 |

## 5. Sprite and scanline budget for effects

Enemies are BACKGROUND tiles, which is what leaves the sprite budget almost untouched: four 16x24 party members cost **24 of the 64 hardware sprites**, and the party's 28-pixel vertical stagger against a 24-pixel sprite means no two members share a scanline -- so the party contributes at most **2 sprites to any line of the hardware's 8**.

That is the headroom BPI-002's effects spend: **40 sprites** and 6 of 8 per scanline, plus whatever the indicators use. Resonance marks measured 2 -> 5 per scanline for eight simultaneous marks at 026-B, so an effect that overlaps a marked creature must be counted against that peak rather than against the idle figure.

## 6. Verdict on A, B and C

| | Verdict |
|---|---|
| **A** existing per-(environment, formation) compositing | **RETAIN.** Adequate for this game and for several times its content. Its ceiling is measured and named below rather than assumed away |
| **B** reusable patterns with runtime formation assembly | **NOT REQUIRED.** It solves CHR duplication, and CHR is the resource with the most headroom -- 12.4% of the unallocated units at 100 designs. It would add a per-formation VRAM upload and runtime assembly code to relieve a constraint that does not bind |
| **C** background enemies with hardware-sprite effects | **ADOPT for effects.** It is what the sprite headroom in §5 is for, and it needs no change to the compositing model: an effect drawn as sprites over a background creature composes with any size, cannot disturb a neighbour's tiles, and costs no CHR window |

### The one measured ceiling, and why it is not a blocker

**The scene tile lists outgrow ONE resource bank at roughly twenty designs.** At 25 they need 9,788 bytes against bank 6's physical 8,192 -- the first figure in this assessment to exceed a real limit rather than a ratified one.

It is not a blocker and not a rewrite: banks 7 to 61 are unallocated, window B maps one at a time, and a scene already knows which bank its patterns live in. Splitting the lists across resource banks is the same mechanism the compiler already uses for CHR, applied to a second dimension. **It is recorded here so that the milestone which first authors the twentieth creature finds the figure waiting rather than discovering it in an `ld65` message.**

