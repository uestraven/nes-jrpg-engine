# CH001-D — Celestina Engine Integration and Qualification

**Engineering agent:** Claude Code
**Assignment:** CH001-D, Game milestone G0, asset CH001
**Approved artwork:** CH001-C Revision 3
**Executive playtest:** **APPROVED**
**Disposition recommended:** **accept CH001-D**; CH001 closure is the Game
Project Manager's to declare, pending final evidence review

> The Executive approved the playtest on ROM `d4f8e403…`. No artifact was
> rebuilt or re-qualified afterwards, so every figure below describes the ROM
> that was played. §13 records which completion conditions that satisfies and
> which remain the Game Project Manager's.

---

## 1. Executive summary

The approved Celestina artwork is integrated and playable. A separately
identified demonstration ROM —
`CH001-D-celestina-demo.nes`, SHA-256
`d4f8e40354a23397c4460a8d611b37332b3f0aa1ba461a4762624a8a4a7b2c68` — renders
Celestina as the controllable overworld player across all six existing
demonstration environments, with every accepted engine behaviour preserved.

The integration needed **no engine architecture change, no new PRG, no new
RAM and no artwork modification**. The artwork was delivered in a format the
engine's asset pipeline already accepts, and the compiled player patterns are
**byte-identical to the approved 768-byte CHR**.

**The demonstration ROM differs from the accepted engine ROM in exactly 733
bytes**, and every one of them is accounted for: three bytes of sprite
palette 0 and 730 bytes inside CHR unit 4. Every other byte of PRG and CHR —
the whole of the engine's executable code, every map, every tileset, the
font, the character roster and all battle resources — is byte-identical.

Qualification: **12 of 12 artwork checks**, **23 of 23 game-content
regression tests**, the engine's own pre-gate at **858 tests OK**, **22 Mesen
items / 2,365 authentic checks** with **20 items passing and 2 failing
identically on the accepted baseline ROM**, and **4 of 4 negative controls
discriminating**. The demonstration ROM is byte-reproducible across a clean
rebuild, and the accepted engine ROM still reproduces its accepted hash.

**One material finding is escalated, and it is not a CH001-D defect:** two
Mesen items — `world-battle` and `world-combat` — fail on the accepted engine
production ROM `9484ba8f…` today, with an **identical set of failing checks**
on the Celestina build. See §7.

---

## 2. Accepted engine baseline

| Field | Value |
|---|---|
| Repository | `https://github.com/uestraven/nes-jrpg-engine` (local clone `/local/home/paulcoh/workplace/jrpg-engine`) |
| Accepted milestone | **M2-F.3**, closed, architecturally accepted, Executive playtest approved |
| Acceptance record | `docs/milestones/M2F3_CLOSURE.md`, `CLAUDE.md` §10 |
| Acceptance tag | **`m2f3-complete`**, at commit `22975ce` |
| Accepted production ROM | **`9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adcd5119a1aeb7e65`** |
| Working revision | `739d472` — two commits past the tag, **both documentation-only**; `git diff HEAD 22975ce` is empty, so the source tree is the tagged tree |
| Working tree | clean apart from the artwork archive and the new, untracked `game/` tree |
| Toolchain | ca65 / ld65 **V2.18** from `$HOME/.local/cc65-2.19` (pinned by the engine's Makefile) |
| Emulator | **Mesen 2.1.1**, containerised reference configuration, image `nes-jrpg-mesen:2.1.1` |

### Why M2-F.3 is the accepted baseline and not something earlier

CH001-D §2 warns against assuming the latest branch is accepted, and against
integrating "unfinished M2-F.3 combat development". The acceptance records
resolve this plainly: **M2-F.3 is closed, architecturally accepted and
Executive-playtest approved**, and its core action resolver is a *production*
module — `src/world/combat_resolve.s` is in `WORLD_OWN` and every
`.ifdef ::RESOLVER_FEASIBILITY` gate has been removed. What is unfinished is
**M2-F.4 and later**, which is explicitly unauthorized and **does not exist
in this tree**. So the most recent formally accepted production revision is
`m2f3-complete`, and no unfinished combat development was integrated because
there is none to integrate.

### Baseline reproduction

`make all` on the working revision produced
`build/jrpg-engine-demo.nes` = **`9484ba8f…`**, matching the accepted hash
exactly. Reproduced again at the end of the assignment, after every change
below. Evidence: `evidence/rom_comparison.txt`.

### External resource-root capability

The engine's `world` target is already parameterised — decision record 0002
required engine/content separation and `--resource-root` is how it is
delivered. Four overrides isolate a build completely: `WORLD_ROOT`,
`WORLD_NAME`, `GEN` and `OBJ`. All four matter; missing any one lets a build
overwrite a production artifact, which `HostAxisFixtureIsolation` asserts for
the engine's own fixtures. **CH001-D uses exactly this mechanism and adds no
Makefile target**, so the engine's build files are untouched.

---

## 3. Approved artwork identity

Archive `CH001-C-R3-production.zip`, SHA-256
**`38a4da3cca22d325d5112a508f12a28e133b7d0646dea29f159edad8feeb396a`** —
matches the declared identity. Per-file digests and the full provenance
record are in `PROVENANCE.md`.

Engineering verified the artwork independently rather than relying on the Art
Agent's report. `tools/verify_ch001_artwork.py` re-derives every claim from
the delivered bytes: **12 of 12 PASS** (`evidence/artwork_verification.txt`).

The decisive one:

> **the delivered 768-byte `.chr` is byte-identical to what the ENGINE's own
> `encode_sprite_frame` produces from the indexed source.**

The encoder is *imported* from `tools/gen_world_assets.py`, not transcribed.
This project has four recorded defects in which a parallel implementation
qualified itself while the shipping code went unexamined; a transcribed
encoder would have been a fifth.

One manifest field, `approved_reference_sha256`, matches no file in the
archive and is **reported as unverifiable from the delivered bytes** rather
than assumed correct. Nothing depends on it.

---

## 4. Integration method

The engine's asset compiler takes **exactly one sprite set per resource
root** and the player is whichever one it finds. The game resource root
therefore contains `celestina.json` and **not** `player.json`. There is no
configuration key, no runtime selector and no engine change: the binding is
which file is in the root.

**The `.sprites` format needed no conversion.** The Art Agent emitted
`frame <name>` lines followed by sixteen rows of sixteen characters using `0`
for the transparent index, and `PIXEL_CHARS` in `tools/gen_world_assets.py`
already accepts `0` and `.` interchangeably for index 0. The two primary
inputs are copied **byte-identically**; §7 of the assignment asked that any
adaptation be documented, and the documented adaptation is *a file copy and
the absence of `player.json`*.

Everything else in the game resource root — `maps`, `tiles`, `tilesets`,
`characters`, `battle` — is a **symlink** into `assets/world/`, so the game
build cannot drift onto content the engine does not ship and the existing
demonstration maps are preserved exactly. That is the discipline the engine's
own isolated fixture trees use.

### Build

```sh
game/celestina-demo/build.sh
```

which is the engine's own target with the four mandatory overrides:

```
make world WORLD_ROOT=game/celestina-demo/resources \
           WORLD_NAME=CH001-D-celestina-demo \
           GEN=build/generated-celestina \
           OBJ=build/obj-celestina
```

---

## 5. Shared resource ownership — examined, and one inherited property found

CH001-D §7 asks whether replacing the player sprite set silently changes
anything else. It was checked against the engine sources, not assumed:

| Concern | Finding |
|---|---|
| NPC graphics | **CHANGED — inherited engine property, not introduced here.** See below |
| Unrelated characters recoloured | **No.** `ms_load_sprite_palette` writes `$3F10-$3F13` only; the other three sprite palettes are deliberately left alone |
| NPC appearance assignments | **No.** No authored map declares `appearance`, so every NPC defaults to the single sprite set, exactly as before |
| Other CHR resources overwritten | **No.** Only CHR unit 4 differs. Units 0, 2–3, 8, 10, 12 — tileset, font, animated water — are byte-identical |
| Battle character artwork | **No.** The battle composes from `assets/world/battle` and its own `sprite_palettes`; byte-identical |
| Background palettes | **No.** Byte-identical |
| Scene restoration | **No.** `sprite_palette_after_transition` and `sprite_palette_after_scrolling` both read `0F,22,0C,37` — the compiled values, re-installed correctly after a scene load and after scrolling |

### The NPC finding, stated plainly

**Every NPC now looks like Celestina**, because the engine compiles one
sprite set and `src/world/entity.s:822` reads the same `player_frame_tile`
table the player does. This is **not** caused by CH001-D: before this
assignment every NPC looked like the temporary engineering player. The
*property* is inherited; only *which* artwork it propagates has changed.

Per §7, this is **reported rather than silently scoped around**. It is not a
blocker: the assignment's own objective is Celestina as the controllable
overworld player, and that is delivered. Per-NPC artwork would need a second
sprite set and a runtime selector — **an engine capability that does not
exist and that CH001-D does not authorize**. It is recorded in §9 as a
limitation and flagged for the Game Project Manager as the natural next
engine requirement if distinct NPC appearance is wanted.

---

## 6. Files created or changed

### Game-owned, new (transferable to a separate repository)

```
game/celestina-demo/
  build.sh                           the build, four overrides, no engine change
  artwork/CH001-C-R3-production.zip  the APPROVED ARCHIVE, committed unmodified
  CONTROLS.md                        Executive quick start
  PROVENANCE.md                      asset provenance and verification record
  CH001-D_INTEGRATION_REPORT.md      this report
  resources/sprites/celestina.json      verified copy of the approved file
  resources/sprites/celestina.sprites   verified copy of the approved file
  resources/{maps,tiles,tilesets,characters,battle}   symlinks into assets/world/
  tests/test_game_celestina.py       21 game-content regression tests
  tools/verify_ch001_artwork.py      independent artwork verification
  tools/compare_rom.py               baseline-vs-demo difference accounting
  tools/run_celestina_controls.py    negative-control driver
  tools/break_celestina_palette.py   control: wrong palette index
  tools/break_celestina_frame_swap.py control: left/right artwork swapped
  tools/break_player_mirroring.py    control: OAM flip bit forced on
  tools/break_player_quadrant.py     control: bottom quadrant displaced
  evidence/                          all qualification evidence
```

### Engine tree — test infrastructure only, no architecture, no ROM byte

Two files, both qualification machinery. **No engine source, no Makefile, no
linker configuration and no resource was changed**, and the accepted ROM is
byte-identical proof of it.

| File | Change | Why |
|---|---|---|
| `tools/container/harness/qualify_world_sprites.lua` | **new** | The engine had **no Mesen item that qualified sprite artwork reaching the screen**. `world-player` qualifies movement. This one qualifies OAM tile indices against the compiled frame table, quadrant geometry, palette installation and restoration, and both OAM flip bits clear. It derives every expectation from the ROM under test, so it carries no Celestina-specific assumption and qualifies whichever sprite set a resource root supplied |
| `tools/container/qualify.py` | registered the item as `world-sprites` against the engine's own ROM; added `--world-rom-name` | Registration is **required**: `HostHarnessHygiene.test_the_orchestrator_runs_every_qualification_script` fails on a script nothing invokes, and that invariant was not weakened to accommodate this work. `--world-rom-name` substitutes a different build of the same engine for every `world-*` item, so the Celestina ROM is qualified by the **same item table** rather than by a second copy that could disagree with it |

`world-sprites` runs **156 checks, 0 failed** on the engine's own sprite set
and **156 checks, 0 failed** on Celestina's. Running it on both is what makes
it a qualification of the item as well as of the asset: an oracle that only
ever saw the build under review could be wrong in the asset's favour.

---

## 7. Qualification results

### 7.1 Artwork verification — 12 / 12 PASS

`evidence/artwork_verification.txt`. See §3.

### 7.2 ROM comparison — every binary difference explained

`evidence/rom_comparison.txt`.

```
PASS  ROM capacity unchanged: 786448 bytes, 524288 PRG + 262144 CHR + 16 header
PASS  NES 2.0 header byte-identical (mapper 4, MMC3)
      player_sprite_palette at $8077 -> file offset 0x000087
      733 differing bytes in total
PASS  3 of 4 bytes differ in sprite palette 0 [0x000087-0x00008A]
PASS  730 of 768 bytes differ in CHR unit 4 (player patterns) [0x081010-0x08130F]
PASS  no differing byte lies outside those regions
PASS  the demonstration ROM's CHR unit 4 is byte-identical to the approved 768-byte artwork
PASS  the remaining 256 bytes of CHR unit 4 are zero -- 12 frames fill 768 of 1024
PASS  sprite palette 0 is $0F $22 $0C $37 (was $0F $12 $27 $07)
```

Sprite palette entry 0 is **unchanged** at `$0F`: `$3F10` mirrors the
backdrop at `$3F00` on real hardware, and the engine writes the same value
deliberately so the two cannot disagree. Celestina's palette keeps that
convention, so only three bytes move.

Engine RAM allocation and PRG bank occupancy were compared through the
engine's own ledger (`maplib.ram_usage`, `maplib.bank_usage`) and are
**identical**. **No PRG and no RAM was allocated.**

### 7.3 Game-content regression — 23 / 23 PASS

`cd game/celestina-demo/tests && python3 -m unittest test_game_celestina`
— 23 tests, 12.7 s. They are **deliberately not in the engine's gate
inventory**: `tools/gate_runner.py` reconciles that inventory as set algebra
in which an unexpected identifier is fatal, so game tests in `tests/` would
make every gate run report a discrepancy. They import the engine's own
`tests/support.py`, so the emulator, the boot sequence and the readiness
definition are the engine's and not a second copy.

### 7.4 Mesen qualification — 22 items, 2,365 authentic checks

All authentic: every movement is a controller press through `emu.setInput`
and nothing is written to emulated memory.
`evidence/mesen/qualification-summary.json`.

| Item | ROM | Checks | Result |
|---|---|---:|---|
| world-render | Celestina | 104 | PASS |
| world-player | Celestina | 72 | PASS |
| **world-sprites** | Celestina | **156** | **PASS** |
| world-scroll | Celestina | 13 | PASS |
| world-seam | Celestina | 25 | PASS |
| world-entities | Celestina | 144 | PASS |
| world-transitions | Celestina | 97 | PASS |
| world-npcs | Celestina | 262 | PASS |
| world-collision | Celestina | 78 | PASS |
| world-interact | Celestina | 67 | PASS |
| world-overlay | Celestina | 58 | PASS |
| world-resolver | Celestina | 20 | PASS |
| world-water | Celestina | 22 | PASS |
| world-visibility | Celestina | 24 | PASS |
| world-tear | Celestina | 9 | PASS |
| world-clamp | Celestina | 21 | PASS |
| world-timing | Celestina | 13 | PASS |
| world-stress | Celestina | 24 | PASS |
| world-text | *text fixture* | 16 | PASS |
| world-party | *party fixture* | 32 | PASS |
| **world-battle** | Celestina | 175 | **FAIL (36)** — see below |
| **world-combat** | Celestina | 933 | **FAIL (24)** — see below |

`world-text` and `world-party` run against the engine's own isolated fixture
ROMs and therefore **do not exercise the Celestina build at all**; they are
reported for completeness, not as Celestina evidence.

`world-sprites` runs **156 checks, 0 failed** on both ROMs. Selected
measurements on the Celestina ROM:

```
frame_tile_table                 0,4,8,12,16,20,24,28,32,36,40,44
standing_down_tiles              t0@(64,79)  t1@(72,79)  t2@(64,87)  t3@(72,87)  attr 00
standing_up_tiles                t12@(64,63) t13@(72,63) t14@(64,71) t15@(72,71) attr 00
standing_left_tiles              t24@(48,63) t25@(56,63) t26@(48,71) t27@(56,71) attr 00
standing_right_tiles             t36@(64,63) t37@(72,63) t38@(64,71) t39@(72,71) attr 00
sprite_palette_boot_map          0F,22,0C,37
sprite_palette_after_transition  0F,22,0C,37
sprite_palette_after_scrolling   0F,22,0C,37
sprite_palette_with_npcs         0F,22,0C,37
walking_*_pose_frames            1/7/8   (stand/step_a/step_b per 16-frame step)
npc_map_live_sprites             12      (three characters x four quadrants)
npc_map_peak_per_scanline        4       of the hardware's 8
camera_advance                   112 px
sequence_frames                  32      two full steps, frame by frame
sequence_travel                  1,4 -> 1,7   three metatiles, so genuinely moving
environments_captured            6       every authored environment
final_missed_count               0
final_demo_errors                0
```

Each facing selects exactly the frame the mandatory table names, every OAM
attribute byte is `$00` — palette 0, in front of the background, **both flip
bits clear** — and the palette survives a scene load and scrolling unchanged.

### 7.4a Where each of §10's required verifications was performed

| §10 requirement | Evidence |
|---|---|
| Correct NES ROM header and mapper | `compare_rom.py`; `GameHostDemonstrationRom.test_the_header_and_mapper_are_the_engine_contract`; Mesen's own header parse, asserted by `qualify.py` |
| Unchanged ROM capacity | `compare_rom.py` — 786,448 bytes both |
| Correct player CHR allocation | CHR unit 4 at file offset `0x081010`, 768 of 1,024 bytes, tail zero |
| Byte-for-byte compiled CHR vs approved artwork | `GameHostDemonstrationRom.test_the_compiled_player_chr_is_the_approved_artwork`; `compare_rom.py` |
| Correct palette data | `world-sprites` palette checks in four conditions; `test_the_compiled_sprite_palette_is_the_approved_one` |
| Correct frame lookup | `world-sprites` `frame_tile_table`; `test_the_frame_table_covers_all_twelve_frames_without_overlap` |
| Valid OAM tile indices and attributes | `world-sprites` — every facing, every pose, every quadrant; `GameEmulatedCelestinaRendering` |
| Unchanged engine executable code | `compare_rom.py` — no differing byte outside the palette and CHR unit 4 |
| Unchanged engine RAM allocation | `test_the_engine_ram_allocation_is_unchanged` via `maplib.ram_usage` |
| Preservation of unrelated resource data | the same byte comparison, plus `test_the_engine_prg_bank_occupancy_is_unchanged` |
| No introduced timing regressions | `world-timing`, `world-stress`, `world-water` — all PASS |
| No introduced missed frame deadlines | `missed_count` = 0 in `world-sprites`, `world-player`, `world-stress`; `demo_errors` = 0 |
| No introduced PPU access violations | `world-player`, `world-timing` and `world-stress` all install `H.watchPpuWrites` and classify every access — all three PASS |
| Reproducible demonstration ROM builds | §7.7 |

### 7.5 The two failing items are PRE-EXISTING ON THE ACCEPTED BASELINE

Both items were re-run against the **accepted engine ROM `9484ba8f…`**
itself:

| Item | Failing checks on baseline | Failing checks on Celestina | Identical set? |
|---|---:|---:|---|
| `world-battle` | 36 | 36 | **yes** |
| `world-combat` | 24 | 24 | **yes** |

**Celestina-attributable failures: zero.** The failures are in the battle
interface and the combat scheduler — the command-cursor glyph row, turn
ownership, the ability submenu text row, the battlefield targeting cursor and
target-sequence consumption. None of them concerns the overworld sprite set,
and the Celestina build's palette, CHR and frame table are the *only* things
that differ between the two ROMs.

The probable cause is visible in the failure text —
`iface-submenu-list: row 23 col 2 reads ... the font contract says ...` and
`iface-submenu-cursor: the cursor glyph is on row(s) {}` — and is consistent
with assignment **023-D.1's reading hold**, which withholds the command
prompt after an outcome so that the menu column is absent for part of a turn.
`CLAUDE.md` already records that 023-D.1 "broke four harness assumptions …
and the Mesen item read the line where it is now blank". The M2-F.3 closure's
Mesen evidence is **20 checks on the production candidate** — the
`world-resolver` item — so these two items appear not to have been re-run
across the full suite after that change.

**This is outside CH001-D's authority to fix**: §4 forbids engine
modification, and §10 forbids weakening a test to make an asset pass. It is
**escalated to the Game Project Manager** as an engine-team item, with the
baseline comparison above as the evidence that it is not game content.

**Headquarters has ruled on this.** On being shown the finding, Headquarters
directed: *"No corrective engine modifications are authorized within this
commission. Complete the integration qualification and submit the playable
NES ROM for Executive validation."* So the two items are **carried forward
unfixed, with their failures recorded rather than suppressed**, and CH001-D
remains eligible for acceptance pending evidence review and Executive
playtesting. Neither item was skipped from the sweep, excluded from the
counts, or reported as anything other than a failure.

### 7.6 Negative controls — 4 / 4 discriminating, 0 problems

`python3 -I game/celestina-demo/tools/run_celestina_controls.py`.
Each control declares and reports **both halves**: the oracles the defect
must break, and the oracles it must **not** break.

| Control | Kind | Result |
|---|---|---|
| `palette` — approved `$22` → fixture `$12` | resource | must-fail **as required**; must-pass **as required**; Mesen **passed as required** |
| `frameswap` — left/right artwork exchanged | resource | must-fail **as required** (1 test); must-pass **as required** (9 tests); Mesen **passed as required** |
| `mirroring` — OAM horizontal flip forced on | engine, isolated worktree | Mesen **failed as required**, 12 checks, **every one an attribute check** |
| `quadrant` — bottom quadrant offset 8 → 9 | engine, isolated worktree | Mesen **failed as required**, 15 checks, **every one a geometry check** |

Two results are worth stating explicitly, because a summary line would hide
them.

**The Mesen oracle passing on two controls is the correct result, and it is
measured rather than excused.** `qualify_world_sprites.lua` compares the
installed palette against **the ROM's own compiled table** and the OAM tiles
against **the ROM's own frame table**. It is an oracle of *installation
fidelity*, not of *approval* — so a palette that is wrong but consistently
wrong, and artwork that is swapped but consistently swapped, are invisible to
it **by construction**. That division of labour is now a checked claim: the
controls declare `mesen="pass"` and the driver fails if it does not.

**`frameswap` is the sharpest control here.** With left and right artwork
exchanged, every frame is still 16 × 16, every index is still 0–3, the frame
table is still `4 × index`, all twelve frames are still distinct, the
quadrant geometry is unchanged, the palette is unchanged, and the engine
still selects `facing * 3 + pose` correctly. **Nine structural, geometric and
behavioural tests and every one of the item's Mesen checks pass
completely.** Only the approved-bytes comparison sees it. The character simply faces the wrong way —
which the Executive would notice in three seconds. That is why CH001-D §10
asks for byte-for-byte correspondence with the approved artwork rather than
for a structural check, and it is now demonstrated rather than argued.

Each engine control's failures are **confined to the kind of check its defect
belongs to**, which is what makes them evidence about the oracles rather than
about the build: the forced flip bit fails twelve attribute checks and **no
tile-index or geometry check**, and the displaced quadrant fails fifteen
geometry checks and **no tile-index or attribute check**. A control that
broke the build, or that failed everything, would prove neither.

The two engine controls were built by `tools/isolated_build.sh` in throwaway
worktrees, each removed afterwards and the removal reported. Both patch
scripts assert their anchor appears **exactly once** before patching:
`break_player_mirroring.py` targets `player.s` specifically, because
`entity.s` carries a near-identical line for NPCs and a control that patched
that one instead would leave the player unmirrored while reporting itself
applied — the `init_party` / `init_enemies` mistake this project has already
paid an hour for. `break_player_quadrant.py` anchors on the trailing comment,
the only text distinguishing the bottom-quadrant add from the
right-quadrant one eight lines above it.

Full output: `evidence/negative_controls.txt`.

### 7.7 Reproducibility

| Artifact | Result |
|---|---|
| `CH001-D-celestina-demo.nes` | **byte-identical** across a clean rebuild with `build/generated-celestina` and `build/obj-celestina` deleted: `d4f8e403…` both times |
| `jrpg-engine-demo.nes` | **`9484ba8f…`**, the accepted hash, before and after all CH001-D work |

The demonstration ROM embeds no build identifier: `build_id` appears only in
`src/diagnostics/*`, so a production-profile ROM's hash tracks its content
rather than its commit.

### 7.8 Engine regression

`make test-pregate` — the engine's eight host suites plus the resolver,
battle, combat, closure and scheduler emulated suites — **Ran 858 tests in
582.4 s, OK**. Observed and recorded in `evidence/pregate.txt`, which also
records both ROM hashes *after* that run's own rebuild: the accepted engine
ROM is still `9484ba8f…` and the demonstration ROM is still `d4f8e403…`.

That tier is what matters for the two engine-tree edits: both are
qualification machinery, and the invariants governing them —
`HostHarnessHygiene` (every harness script declares a mode, explains it,
shadows no harness local, and **is invoked by the orchestrator**) and
`HostNegativeControlAnchors` — are host tests inside it.
`HostHarnessHygiene` passes **20 / 20**, including the registration check
that the new item was added to satisfy rather than weakened to avoid.

The full gate (`make test`, ~35 minutes) was **not** re-run: no engine source
changed, the accepted production ROM is byte-identical proof of it, and no
test was added to, removed from or altered in the engine's gate inventory.

---

## 8. Visual evidence

`evidence/mesen/authentic/` holds the authentic captures from every item in
the sweep. Fifty of them come from `world-sprites`:

| Capture | What it shows |
|---|---|
| `celestina-standing-{down,up,left,right}.png` | all four standing orientations |
| `celestina-walking-{down,up,left,right}.png` | a walking pose in each direction |
| `celestina-boot-map.png` | the village, the boot environment |
| `celestina-with-npcs.png` | the overworld with Celestina and two NPCs on screen |
| `celestina-camera-scroll.png` | mid-scroll on the 64 × 60 expanse |
| `celestina-screen-boundary.png` | at the vertical camera clamp |
| `celestina-seq-down-00…31.png` | **32 consecutive frames** of continuous movement — two full steps, the walk cycle frame by frame |
| `celestina-environment-0…5.png` | **all six authored environments**, each with the player's OAM attributes and quadrant geometry asserted correct in that scene |

The 32-frame sequence is CH001-D §9's "continuous movement recording or
captured frame sequence". There is no video encoder in this harness, so the
sequence itself is the artifact, with the facing, pose and selected tile
logged beside each frame — a run of images with no state beside them could
not be checked against anything. **The sequence asserts that the player
actually travelled** (1,4) → (1,7), three metatiles: a blocked direction
would otherwise have shipped 32 identical frames labelled as a walk cycle.

`evidence/magnified/` holds 4× to 10× crops of the four standing frames, a
walking frame, six frames of the movement sequence and the NPC scene, because
a 16 × 16 character in a 256 × 240 frame cannot be judged at native size.

**The rendered frames were inspected, not just the authored grid.** That
distinction is recorded in this project because M2-D shipped enemy artwork
that was a perfectly good creature in the grid and a black box on the screen.
The four standing crops show: facing the viewer, the back of the head,
a left three-quarter profile and a right three-quarter profile — periwinkle
hair and ponytail, a skin-toned face, dark clothing, and background visible
around the silhouette. **Left and right are visibly different artwork**, with
the ponytail on opposite sides and different facial angles, which is the
visual confirmation that nothing is being mirrored at runtime.

---

## 9. Deviations and limitations

1. **Every NPC is drawn with Celestina's artwork.** Inherited engine
   property — one sprite set per resource root, shared by `player.s` and
   `entity.s`. Not introduced by this assignment and not fixable within its
   scope. §5.
2. **`SELECT` cycles the diagnostic NPC benchmark populations.** Inherited
   diagnostic behaviour, already a recorded maintenance obligation at M2-E
   closure: diagnostic controls must be separated from gameplay controls
   before a demo release. It can place extra characters on screen or remove
   the authored ones during artistic review. `CONTROLS.md` warns about it.
3. **The battle party artwork is temporary engineering artwork and is not
   Celestina.** A battle is reachable with `SELECT` held + `A`. Out of scope
   per §8 and must not be reviewed as her battle design.
4. **`world-battle` and `world-combat` fail on the accepted engine
   baseline.** §7.5. Escalated, not a CH001-D defect.
5. **`approved_reference_sha256` in the artwork manifest names an object not
   in the archive** and could not be verified from the delivered bytes. §3.
6. **Two of the 22 Mesen items do not exercise this ROM** — `world-text` and
   `world-party` run against the engine's own fixture builds. §7.4.
7. **The full engine gate was not re-run.** §7.8 states the reasoning.
8. **`src/world/demo.s`'s header comment block is out of date** — it still
   describes the M1-B control scheme and says there is "no scrolling, no NPC
   and no combat". `CONTROLS.md` is derived from `handle_input` itself. Not
   corrected here: it is engine source, and §4 forbids touching it.

## 10. Known issues

None attributable to CH001-D. No defect was found in the approved artwork,
in its integration, or in the demonstration ROM.

---

## 11. Final ROM identity

| Field | Value |
|---|---|
| File | `CH001-D-celestina-demo.nes` |
| SHA-256 | `d4f8e40354a23397c4460a8d611b37332b3f0aa1ba461a4762624a8a4a7b2c68` |
| Size | 786,448 bytes |
| Format | NES 2.0, mapper 4 (MMC3), 512 KiB PRG, 256 KiB CHR, 8 KiB battery-backed save RAM |
| Reproducible | yes, byte-identically from a clean build |
| Player CHR | unit 4, 768 bytes, **byte-identical to the approved artwork** |
| Player palette | sprite palette 0 = `$0F $22 $0C $37` |

---

## 11a. The review package

`CH001-D-integration-review.zip`, 318 entries:

| Section | Contents |
|---|---|
| root | the playable ROM, `CONTROLS.md`, this report, `PROVENANCE.md`, `PACKAGE_MANIFEST.json` |
| `approved-artwork/` | all 23 files of the approved archive, verified |
| `game-source/` | the build script, the sprite set, the tests, all nine tools, and the one new engine harness script |
| | the approved archive is **committed** under `game/celestina-demo/artwork/`, so the package and the verification rebuild from a clone with no manual extraction |
| `evidence/` | 276 files: the text evidence, the Mesen summary, every item's JSON report, 228 authentic captures and the magnified crops |

**Captures are attributed by the ROM hash their own run recorded, not by file
time.** The packager excluded **2** captures and said so: they belong to
`world-text` and `world-party`, which run against the engine's own text and
party fixture ROMs and therefore are not frames of this build. The M2-F.1
packager shipped 78 frames from runs against ROMs that no longer existed
while its README called them frames of the item under test; the mtime guard
that replaced it was also wrong, because a second build makes the ROM newer
than captures that are perfectly valid for it. Comparing the recorded
`rom_sha256` is the only attribution that holds, and the number excluded is
printed rather than hidden.

## 12. Repository and publication status

| Action | Status |
|---|---|
| Engine `main` merged into | **no** |
| Engine tags modified | **no** |
| Accepted engine ROMs or release packages overwritten | **no** — verified byte-identical |
| Remote repositories created | **no** |
| Anything pushed or published | **no** |
| Permanent game repository created | **no** — the game-owned files are organized under `game/celestina-demo/` so they can be transferred into one later |
| Engine architecture modified | **no** — two test-infrastructure files, no engine source, no Makefile, no resource, no ROM byte |
| New PRG or RAM allocated | **no** — verified through the engine's own ledgers |

The working tree carries the new, **untracked** `game/` directory and the two
engine test-infrastructure edits. Nothing is committed.

---

## 13. Recommended disposition

**Accept CH001-D.**

**The Executive has played the ROM and approved the playtest.** That was the
condition §13 placed on CH001: technical qualification does not substitute
for artistic acceptance, and the acceptance has now been given. It was given
on ROM
`d4f8e40354a23397c4460a8d611b37332b3f0aa1ba461a4762624a8a4a7b2c68` — the
artifact in this package, unchanged since qualification. **No artifact was
rebuilt, re-linked or re-qualified after the approval**, so every figure in
this report describes the ROM that was actually played.

**CH001 closure is the Game Project Manager's to declare, not Engineering's**,
and CH001-D §13 conditions it on final evidence review as well as the
playtest. What Engineering asserts is only this: the completion boundary's
six conditions are met —

| §13 condition | Status |
|---|---|
| The approved Celestina artwork is rendered by the existing engine | met |
| All twelve frames are correctly integrated | met |
| Technical qualification passes | met |
| Applicable regressions pass | met, with the two pre-existing engine failures recorded unfixed under the Headquarters directive |
| The demonstration ROM is reproducible | met, byte-identically |
| The Executive receives the playable ROM and review package | met, and the playtest is approved |

Two items carried forward for the Game Project Manager, neither blocking
review and neither actioned here:

1. **`world-battle` and `world-combat` fail on the accepted engine production
   ROM `9484ba8f…`.** §7.5 carries the comparison showing it is pre-existing
   and not game content. **Headquarters has directed that no corrective
   engine modification is authorized within this commission**, so the
   failures are carried forward recorded and unfixed. An engine-team item.
2. **Engine requirement, if distinct NPC appearance is wanted —** a second
   sprite set and a runtime selector. The exact requirement is in §5. Not
   needed for CH001 and not authorized here.

### What Executive validation covered — APPROVED

`CONTROLS.md` carried the five-minute route. These are the questions
technical qualification cannot answer and only play can, and they are the
ones the approval settles:

* does Celestina read clearly as a character at 16 × 16, against grass,
  stone, sand and the palette-demonstration checkerboard;
* does the two-frame walk cycle read as walking rather than sliding, over
  sustained movement on the expanse rather than in a still;
* do the three-quarter side profiles sit convincingly beside the front and
  back views, given that the asymmetry is a stated stylization tradeoff in
  the Art Agent's own notes;
* is the periwinkle / dark-clothing / skin palette right in the **emulator's
  actual colours**, which CH001-D §6 warns may differ from the Art Agent's
  RGB preview — the ROM carries NES indices `$0F $22 $0C $37`, not the
  preview's RGB;
* does she hold up beside the NPCs, which currently share her artwork (§5).

**The Executive played the ROM and approved it, with no observations
recorded.** The two limitations in §9 that are visible in play — NPCs sharing
Celestina's artwork, and `SELECT` cycling the diagnostic populations — were
documented in `CONTROLS.md` before the playtest and are **carried forward as
accepted limitations, not as defects closed by the approval**.
