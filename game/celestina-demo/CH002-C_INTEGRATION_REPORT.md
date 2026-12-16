# CH002-C — Celestina Battle Sprite Engine Integration

**Engineering agent:** Claude Code
**Commission:** CH002-C, milestone G0, asset CH002
**Approved artwork:** CH002-A Revision 2 (locked) / CH002-B (tentatively approved)
**Qualified ROM:** `efe1110be3b2325405c9a795ed75f9d907a9b8c706e412cbb2016d5fb61c3a05`
**Executive playtest:** **APPROVED**
**Status:** **CLOSED**

> The approval was given on ROM `efe1110b…` — the artifact qualified below.
> **No artifact was rebuilt, re-linked or re-qualified after it**, so every
> figure in this report describes the ROM that was actually played. CH002-B's
> tentative artistic approval is thereby confirmed, which §1 made contingent
> on implementation and playtesting inside the battle scene.

---

## 1. Executive summary

Celestina's ten-pose battle sheet is integrated and playable. One ROM —
`CH002-C-celestina-battle-demo.nes` — presents her as the walking overworld
player using the **approved CH001-D artwork** and as party slot 0 in the
battle scene using the **approved CH002-B artwork**, so the two depictions can
be compared in a single session.

The integration needed **no engine architecture change, no new PRG, no new
RAM, no new CHR allocation, no new hardware sprites and no new sprite
palette**. The pose sequence the commission specifies is already exactly the
pose sequence the accepted engine uses, so no pose table was touched.

**Against the CH001-D ROM the demonstration differs in 814 bytes**, and every
one is accounted for: 3 bytes of battle sprite palette 0 and 811 of the 960
bytes of slot 0's pose CHR. The other three character sheets, the indicator
icons, every battlefield, all enemy artwork and the whole of the engine's
code are byte-identical.

Qualification: **15 of 15 artwork checks**, **23 of 23 game-content
regression tests**, the engine's own pre-gate at **858 tests OK**, **24 Mesen
items / 2,414 authentic and instrumented checks** with 22 items passing, and
**3 of 3 negative controls discriminating**. All three ROMs reproduce byte-identically from a clean
build.

**THE CENTRAL FINDING IS A REACHABILITY ONE, AND IT IS NOT A DEFECT OF THE
ARTWORK.** Only **five of the ten poses have any runtime writer** in the
accepted engine. `walk`, `hurt`, `weak`, `ko` and `victory` appear in **no
`sta bt_pose` anywhere in `src/world/`** — nothing sets them, so no gameplay
path can reach them. Their artwork is compiled, correct, and renders properly
when the state is set, which the instrumented pose-review script
demonstrates. §9 forbids calling a pose integrated merely because its
graphics are in CHR, and this report does not.

The pre-existing `world-battle` and `world-combat` failures **remain, at 36
and 24, with an identical set of failing checks on the accepted engine ROM**
and zero CH002-C-attributable failures.

---

## 2. Accepted engine baseline

| Field | Value |
|---|---|
| Accepted milestone | **M2-F.3** — closed, architecturally accepted, Executive playtest approved |
| Acceptance tag | **`m2f3-complete`** at commit `22975ce` |
| Accepted production ROM | **`9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adcd5119a1aeb7e65`** |
| Working revision | `ch001d-celestina-integration` at `39518b5`, whose engine sources are the tagged tree |
| Toolchain | ca65 / ld65 **V2.18** from `$HOME/.local/cc65-2.19` |
| Emulator | **Mesen 2.1.1**, containerised reference configuration |

§6 warns against incorporating unaccepted work from a newer branch. M2-F.3 is
the most recent **formally accepted** production revision: its closure record
exists, its resolver is a production module, and **M2-F.4 and later are
unauthorized and do not exist in this tree**. The engine sources on the
working branch are identical to the tagged tree — the branch adds game content
and test infrastructure only — and `jrpg-engine-demo.nes` was rebuilt to
`9484ba8f…` before and after all CH002-C work.

### A note on the Art Agent's baseline

The CH002-B manifest records its engine contract as
`main (remote snapshot; accepted local tag unavailable)` and its pose order
as taken from `chars_rowan.battlesprites`. **That snapshot and the accepted
local tag agree**: the accepted engine's four character sheets each carry
exactly `idle_a, idle_b, walk, attack, cast, defend, hurt, weak, ko, victory`
in that order, and the compiler **refuses** a sheet that reorders or renames
one. So there is no baseline identity conflict to escalate.

---

## 3. Approved artwork identity

Archive `CH002-B-Celestina-battle-poses-production.zip`, SHA-256
**`60540bfcabf6b9ac945b98a7bf0755f6dccc8da5c1972064d28f3e8281d17d2f`** —
matches the declared identity. Committed unmodified under
`game/celestina-demo/artwork/`.

`tools/verify_ch002_artwork.py` re-derives every claim from the delivered
bytes: **15 of 15 PASS** (`evidence-ch002c/artwork_verification.txt`).

The decisive check:

> **the delivered 960-byte `.chr` is byte-identical to what the ENGINE's own
> `encode_battle_frame` produces from the indexed sheet.**

The encoder and the sheet parser are *imported* from
`tools/gen_world_assets.py`, not transcribed.

Also verified independently: ten poses, each exactly 16 × 24; three visible
indices plus transparency; the mandated pose order with relative tile bases
0, 6, … 54; each pose occupying exactly 96 contiguous CHR bytes in
TL TR ML MR BL BR order; all ten poses distinct; the manifest's `tile_base`,
`chr_offset` and `atlas_xy` for every pose; the 80 × 48 atlas at 5 × 2; all
ten individual **indexed** PNGs; and `frames.json`.

### Two things reported rather than asserted

**The `idle_a` master identity could not be closed from the delivered
bytes.** §5 requires `idle_a` be pixel- and CHR-identical to the CH002-A
Revision 2 master. The manifest asserts it and names the master archive's
digest `52a6dcf5…` — **an object not in this archive**. What *is* checkable
is checked: `idle_a` is pose 0, occupies CHR bytes 0–95, and round-trips
through the engine's own encoder.

**The horizontal mass skew is not a facing oracle, and the first version of
this tool wrongly asserted on it.** Celestina measures 879 opaque pixels left
of centre against 1,223 right, so a "left-facing figures weight the left"
check failed. The measurement that settles it is the **engine's own four
sheets**, which are left-facing by construction — the party stands at x 176
and 200 on a 256-pixel screen and faces the enemies — and which skew **three
right to one left**. The heuristic carries no facing information; asserting
on it would have reported approved artwork as wrong. The check now asserts
only that no pose is horizontally symmetric, so each *has* a facing, and the
facing itself is verified on the rendered frame (§8).

---

## 4. Integration method

The engine's asset compiler takes four battle character sheets, **one per
party slot**, and requires every sheet to carry the same poses in the same
order because `BT_POSE_*` names an index. The game-owned `battle.json` is the
engine's with **exactly two keys changed**:

```
 "character_sheets": [
-    "battle/chars_rowan.battlesprites",
+    "battle/celestina.battlesprites",
     "battle/chars_sable.battlesprites",      (unchanged)
     ...
 "sprite_palettes": [
-    ["0F", "11", "27", "0F"],
+    ["0F", "22", "0C", "37"],
     ...                                      (slots 1-3 unchanged)
```

`icon_palette` stays at 3, so the battle indicators keep their own palette.
A host test asserts the parsed configuration differs from the engine's in
**those two keys and no others**.

**The `.battlesprites` format needed no conversion.** The Art Agent emitted
24 rows of 16 characters with `0` for the transparent index, which is already
the engine's own format. The sheet is copied byte-identically and a test
compares it against the archive member itself.

### A second resource root, not an edit of CH001-D's

`resources-ch002c/` symlinks **CH001-D's approved overworld sprite set** and
the engine's `maps`, `tiles`, `tilesets` and `characters`, and carries its own
`battle/` with Celestina's sheet, the modified `battle.json`, and symlinks to
the other three sheets, both battlefields, the field tiles and the icons.

CH001-D's root is untouched because its ROM is an accepted artifact that must
keep reproducing byte-identically — which it cannot if its root is edited.
Both still do: `d4f8e403…` and `9484ba8f…`.

### Build

```sh
game/celestina-demo/build-ch002c.sh            # build
game/celestina-demo/build-ch002c.sh qualify    # build, then every check
```

the engine's own target with the four isolating overrides `WORLD_ROOT`,
`WORLD_NAME`, `GEN` and `OBJ`.

---

## 5. Pose reachability matrix

**This is §9's deliverable and the most important table in the report.**
Derived from the engine sources, confirmed by authentic execution, and pinned
by a host test so it cannot go stale.

| # | Pose | Tiles | Status | Evidence |
|---:|---|---|---|---|
| 0 | `idle_a` | 0–5 | **Gameplay-reachable** | `bt_anim_tick`'s breather, `frame_count & $10` clear; and the reset at animation end. Observed **60 frames of 120** |
| 1 | `idle_b` | 6–11 | **Gameplay-reachable** | the same breather, bit set. Observed **60 frames of 120** |
| 2 | `walk` | 12–17 | **Currently unsupported by the runtime** | **no `sta bt_pose` writer exists.** Rendered correctly under instrumentation |
| 3 | `attack` | 18–23 | **Gameplay-reachable** | set on ATTACK target confirmation. Observed over **30 animation frames**, 32 px advance |
| 4 | `cast` | 24–29 | **Gameplay-reachable** | set for MAGIC, SKILL and ITEM. Observed over **30 animation frames**, 32 px advance |
| 5 | `defend` | 30–35 | **Gameplay-reachable** | set on DEFEND confirmation. Observed over **30 animation frames**, **0 px** |
| 6 | `hurt` | 36–41 | **Currently unsupported by the runtime** | no writer. `bt_ehit` is written in three places and never read; the visual damage reaction is deferred to M2-F |
| 7 | `weak` | 42–47 | **Currently unsupported by the runtime** | no writer. No status mechanic exists |
| 8 | `ko` | 48–53 | **Currently unsupported by the runtime** | no writer. No knockout presentation exists |
| 9 | `victory` | 54–59 | **Currently unsupported by the runtime** | no writer. No round-outcome presentation exists |

**Five reachable through gameplay, five reachable only through
instrumentation. None is reachable through a diagnostic control**: the battle
scene's diagnostic gestures select formations and environments, not poses.

`GameHostPoseReachability` asserts **both halves** — that the five have no
`BT_POSE_*` reference in `src/world/` and that the other five do — so the day
a milestone wires one up, the test fails and this matrix must be revised
rather than silently going stale. Without the second half the first would
pass on a build whose renderer had been deleted.

### The behaviours §9 asks to be examined

| §9 item | Finding |
|---|---|
| Idle breathing cadence | `frame_count` bit 4: **16 frames per pose, a 32-frame period**, ≈ 0.53 s. Measured 60/60 over 120 frames |
| Sword continuity between poses | the sword is inside the six-tile metasprite in every pose, as §4 requires; no separate weapon sprite exists or was added |
| Foot placement during advance and return | the advance is a **triangle over the 30-frame timer**, peak 32 px, and the pose does not change during it — so the feet do not re-plant |
| Readability and timing of the sword strike | the strike is **one pose held for the whole advance**; the sword moves from its vertical rest to a forward presentation. An artistic judgement for the Executive |
| Authentic playback vs static pose displacement | **it is static pose displacement.** The pose is set once at confirmation; `bt_anim_tick` contains no pose advance. §9 directs this be documented and not replaced, and it is not |
| Defensive stance in formation | **0 px displacement**, measured — 023-D.1 P02's accepted behaviour |
| Casting and item presentation | both use `cast`; the dispatch sets `BT_POSE_CAST` for every non-ATTACK command |
| Damage reaction | **no runtime writer.** `hurt` is unreachable |
| Weak, knockout, victory | **no runtime writer.** All three unreachable |
| Return to the correct idle state | the animation end writes `BT_POSE_IDLE_A` to **all four slots**, then the breather resumes. Verified: the pose returns to idle every time |

---

## 6. Technical qualification

### 6.1 Artwork — 15 / 15 PASS

`evidence-ch002c/artwork_verification.txt`. §3.

### 6.2 Difference accounting — every byte explained, twice

`evidence-ch002c/rom_comparison.txt`. Two comparisons, because they answer
different questions.

**Against CH001-D** (same overworld artwork, engine battle artwork) — this
isolates the battle change alone:

```
814 differing bytes in total
PASS     3 of 4 bytes differ in battle sprite palette 0 [0x00C048-0x00C04B]
PASS   811 of 960 bytes differ in CHR unit 16, slot 0's ten poses [0x084010-0x0843CF]
PASS no differing byte lies outside those regions -- so the three other party
     sheets, the battle indicators, every battlefield, all enemy artwork, the
     overworld sprite set and the whole of the engine's code are byte-identical
```

**Against the accepted engine baseline** — the whole of what the game content
changes:

```
1547 differing bytes in total
PASS     3 of 4 bytes differ in battle sprite palette 0
PASS   811 of 960 bytes differ in CHR unit 16, slot 0's ten poses
PASS     3 of 4 bytes differ in overworld sprite palette 0        (CH001-D)
PASS   730 of 768 bytes differ in CHR unit 4, the overworld player (CH001-D)
PASS no differing byte lies outside those regions
```

Battle sprite palette entry 0 is **unchanged** at `$0F`: `$3F10` mirrors the
backdrop at `$3F00` on real hardware, so only three bytes move.

```
PASS  slot 0's 960 bytes of CHR are byte-identical to the approved artwork
PASS  RAM allocation identical to the accepted engine baseline
PASS  PRG bank occupancy identical to the accepted engine baseline
PASS  RAM allocation identical to CH001-D
PASS  PRG bank occupancy identical to CH001-D
```

**No unauthorized growth of any kind.** The pose count is unchanged, so the
battle CHR budget is unchanged: four sheets × ten poses × six tiles is the
same 240 tiles it was. No hardware sprite was added — the party still costs
24 of 64 — and no sprite palette was added, because slot 0 already had one.

### 6.3 Game-content regression — 23 / 23 PASS

`evidence-ch002c/game_regression.txt`. Covers provenance, the two-key
configuration diff, the preserved sheets and palettes, slot 0's CHR against
the approved bytes, each pose's tile base, the compiled `bt_pose_tile` and
`bt_char_offset` tables, the reference ROMs' hashes, the other three sheets
byte-identical, no RAM or PRG growth, the pose reachability claim against the
sources, and — emulated — slot 0's tiles and palette, the 16 × 24 block
geometry, the other members' own designs, the party's two-sprites-per-scanline
stagger, and zero faults.

### 6.4 Mesen qualification — 24 items, 2,414 checks

`evidence-ch002c/mesen_sweep.txt`.

| Item | Mode | Checks | Result |
|---|---|---:|---|
| **world-battle-poses** | authentic | **26** | **PASS** |
| **battle-pose-review** | **instrumented** | **23** | **PASS** |
| world-render | authentic | 104 | PASS |
| world-player | authentic | 72 | PASS |
| world-sprites | authentic | 156 | PASS |
| world-scroll / world-seam | authentic | 13 / 25 | PASS |
| world-entities | authentic | 144 | PASS |
| world-transitions | authentic | 97 | PASS |
| world-npcs | authentic | 262 | PASS |
| world-collision / world-interact | authentic | 78 / 67 | PASS |
| world-text / world-party | *fixtures* | 16 / 32 | PASS |
| world-overlay / world-resolver | authentic | 58 / 20 | PASS |
| world-water / world-visibility / world-tear | authentic | 22 / 24 / 9 | PASS |
| world-clamp / world-timing | authentic | 21 / 13 | PASS |
| world-stress | authentic | 24 | PASS |
| **world-battle** | authentic | 175 | **FAIL (36)** — inherited, §7 |
| **world-combat** | authentic | 933 | **FAIL (24)** — inherited, §7 |

`world-text` and `world-party` run against the engine's own fixture ROMs and
**do not exercise this build**.

Selected `world-battle-poses` measurements:

```
slot0_pose_tile_bases        0,6,12,18,24,30,36,42,48,54
idle_frames_a_b              60/60
defend_anim_frames  30       defend_adv_max  0     <- stays in formation
attack_anim_frames  30       attack_adv_max  32
cast_anim_frames    30       cast_adv_max    32
battle_live_sprites 24       battle_peak_per_scanline 2   <- of the hardware's 8
final missed_count  0        demo_errors 0
```

Every pose's six OAM tiles were the compiled frame for the live pose, in
**sprite palette 0**, with **both flip bits clear** — the left-facing artwork
is authored explicitly and nothing mirrors it at runtime — as one 16 × 24
block. The other three members drew their own designs in their own palettes.

### 6.5 Two harness findings, both of which first looked like artwork defects

Worth recording because each would have been reported as a CH002-C regression
by a less careful run.

**`bt_actor` lingers at the actor whose turn just finished, so it alone is
not ownership.** Measured: immediately after slot 0's DEFEND resolved,
`bt_actor` still read 0 at phase MENU with the reading hold expired. The
script confirmed a command there, and the animation that followed belonged to
**another member** — slot 0 showed `idle_b` for all 30 of its frames while
`bt_cmd` and `act_kind` both correctly read ATTACK. That reads exactly like a
pose defect and is a harness defect. The fix is to require **`CB_F_ACTED`
clear**, which is the scheduler's own record of whether the turn is still to
be taken.

**023-D.1's reading hold withholds the command column, so cursor taps during
it are lost.** After an outcome the phase returns to MENU immediately but
`bt_timer` is re-armed for `BT_READ_FRAMES`, and the command column is absent
until it expires. The symptom was "could not move the cursor to command 0" on
a scene working correctly. The fix is to wait the hold out, not press through
it. CLAUDE.md already records that this hold "broke four harness
assumptions"; this is a fifth.

### 6.6 Negative controls — 3 / 3 discriminating, 0 problems

`evidence-ch002c/negative_controls.txt`. §10 asks for controls establishing
that incorrect pose ordering, palette assignments or altered artwork would be
detected. All three are resource controls built with the four isolating
overrides, so no engine source is touched.

| Control | must-fail | must-pass | What it establishes |
|---|---|---|---|
| `poseorder` — attack and defend exchanged | **as required** (2 tests) | **as required** (4 tests) | the sheet still has ten correctly-named poses in order, 16 × 24, tile bases 6 × index, all distinct, palette untouched — **every structural, tile-table and palette oracle passes.** Only the approved-bytes comparison sees it |
| `palette` — slot 0's palette reverted to the fixture's | **as required** (2) | **as required** (3) | a legal palette the compiler accepts without complaint; every artwork oracle passes and she renders in the wrong colours |
| `artwork` — **one pixel** of `idle_a` altered | **as required** (3) | **as required** (3) | the thinnest possible change to the locked master is caught, with no structural property altered |

The `poseorder` control is the sharpest: exchanged artwork is invisible to
everything except the comparison against the approved bytes, and in play the
character would guard when she should swing. That is why §5 and §10 ask for
byte-for-byte correspondence rather than a structural check.

### 6.7 Reproducibility

| Artifact | Result |
|---|---|
| `CH002-C-celestina-battle-demo.nes` | **byte-identical** across a clean rebuild with `build/generated-ch002c` and `build/obj-ch002c` deleted |
| `CH001-D-celestina-demo.nes` | **`d4f8e403…`**, unchanged |
| `jrpg-engine-demo.nes` | **`9484ba8f…`**, the accepted hash, unchanged |

---

## 7. Inherited regression handling

§11 requires the actual baseline be established before CH002-C is evaluated,
and identical inherited failures distinguished from integration-attributable
ones.

**The failures are still present and are not resolved by any accepted
milestone.** Both items were re-run against the accepted engine ROM
`9484ba8f…` itself:

| Item | Failing checks on the accepted engine ROM | On CH002-C | Identical set? |
|---|---:|---:|---|
| `world-battle` | **36** | **36** | **yes** |
| `world-combat` | **24** | **24** | **yes** |

**CH002-C-attributable failures: zero.** `evidence-ch002c/baseline_battle_combat_comparison.txt`
carries the per-check comparison.

The failures concern the battle interface and the combat scheduler — the
command-cursor glyph row, turn ownership, the ability submenu's text row, the
battlefield targeting cursor and target-sequence consumption. None concerns
character artwork, and the only bytes that differ between the two ROMs are
slot 0's battle palette and pose CHR.

The cause is visible in the failure text and is consistent with 023-D.1's
reading hold, the same mechanism §6.5 records. **No corrective engine
modification was made**: §7 forbids it and §11 forbids weakening the tests.
Referred to Engine Headquarters per §14.

---

## 8. Visual evidence

`evidence-ch002c/mesen/authentic/` and `.../instrumented/`.

| Capture | Mode | Shows |
|---|---|---|
| `world-battle-poses-celestina-battle-entry.png` | authentic | the composed scene |
| `…-battle-idle.png` | authentic | Celestina at rest beside the three unchanged members |
| `…-battle-defend.png` | authentic | the guard, in formation |
| `…-battle-attack.png` | authentic | mid-advance, sword forward |
| `…-battle-cast.png` | authentic | the casting pose, mid-advance |
| `battle-pose-review-pose-0…9-*.png` | **instrumented** | **all ten poses**, including the five gameplay cannot reach |

`evidence-ch002c/magnified/` holds 3× to 9× crops.

**The rendered frames were inspected, not only the authored grids** — the rule
this project records because M2-D shipped enemy artwork that was a good
creature in the grid and a black box on the NES. Celestina renders as a
recognisable figure in periwinkle, navy and peach, with the sword inside the
metasprite, at the top of the party column, beside three companions in their
own unchanged palettes. The attack pose shows her advanced 32 px with the
sword brought forward from its vertical rest.

**One correction, recorded because it nearly became a false artistic defect
report.** In the first magnified crops, `ko` and `victory` appeared swapped —
pose 9 looked prone. The crops were misaligned over neighbouring members. The
authored matrices are unambiguous: **`ko` occupies rows 12–23 only**, a fallen
figure, and **`victory` spans rows 0–23** with the sword raised — the same
profile as the reference character's `ko` (rows 14–20) and `victory`
(rows 0–21). The assignment is correct.

---

## 9. Deviations and limitations

### Formally ratified accepted limitations

The Game Project Manager has **ratified all three as accepted limitations of
the qualified demonstration ROM, not resolved deficiencies**, and carried
them forward to the appropriate engine milestones **without reopening the
artistic commission**. Their prior disclosure in `CONTROLS-CH002C.md`
establishes that Executive approval was **informed**.

| ID | Accepted limitation | Future disposition |
|---|---|---|
| **CH002-L01** | Five poses lack runtime writers | Engine presentation development |
| **CH002-L02** | Attack pose held throughout advance and return | Battle animation development |
| **CH002-L03** | Slot 0 displays ROWAN instead of CELESTINA | Character data and interface development |

### The full list

1. **CH002-L01 — Five of ten poses have no runtime writer.** §5. Not an
   artwork defect and not fixable within this commission: wiring them up is
   engine presentation work.
2. **CH002-L02 — The attack and cast poses are held for the entire advance
   and return.** Static pose displacement, not animated playback. §9 directs
   this be documented, and a host test pins that `bt_anim_tick` still
   contains no pose advance, so the ratified limitation cannot quietly stop
   being the thing that was ratified.
3. **CH002-L03 — Slot 0 is still named ROWAN in the status panel.** The renderer selects
   artwork by party slot, not character identity — the inherited limitation
   §6 forbids redesigning — and the party name is separate game data.
   `PTY_NAME_MAX` is **8** and "CELESTINA" is **9 characters**, so it cannot
   simply be substituted. **Not changed**, because §6 directs only the artwork
   to slot 0 and a truncated name is an Executive-visible choice rather than
   an engineering one. Flagged for the Game Project Manager.
4. **The other three party members are unchanged provisional engineering
   artwork.** Required by §6 and verified byte-identical.
5. **`world-battle` and `world-combat` fail on the accepted engine ROM.** §7.
6. **The `idle_a` master identity claim could not be closed** from the
   delivered bytes. §3.
7. **`SELECT` alone cycles the diagnostic NPC populations** — inherited, a
   recorded maintenance obligation at M2-E closure.
8. **Two of the 24 Mesen items do not exercise this ROM** — `world-text` and
   `world-party` run against engine fixtures.
9. **The full engine gate was not re-run.** `make test-pregate` was: **858
   tests, OK** in 558.8 s, recorded in `evidence-ch002c/pregate.txt` with all
   three ROM hashes taken *after* that run's own rebuild. No engine source
   changed and the accepted ROM is byte-identical proof; the engine-tree
   additions are qualification machinery, covered by `HostHarnessHygiene`
   (20/20), including the registration and instrumented-documentation checks
   the two new scripts were added to satisfy rather than to avoid.

## 10. Known issues

None attributable to CH002-C. No defect was found in the approved artwork, in
its integration, or in the demonstration ROM.

---

## 11. Files

### Game-owned, new

```
game/celestina-demo/
  build-ch002c.sh                       the build, four overrides
  CONTROLS-CH002C.md                    Executive quick start
  CH002-C_INTEGRATION_REPORT.md         this report
  artwork/CH002-B-...-production.zip    the APPROVED ARCHIVE, committed unmodified
  resources-ch002c/
    sprites -> ../resources/sprites     CH001-D's approved overworld artwork
    maps,tiles,tilesets,characters      -> engine demonstration content
    battle/
      battle.json                       the engine's, two keys changed
      celestina.battlesprites           the approved sheet, copied byte-identically
      chars_sable/briar/wren, field*, icons  -> engine, preserved
  tests/test_game_celestina_battle.py   23 tests
  tools/verify_ch002_artwork.py         independent artwork verification
  tools/compare_battle_rom.py           difference accounting, both references
  tools/run_battle_controls.py          the control driver
  tools/break_battle_{pose_order,palette,artwork}.py
  evidence-ch002c/                      all CH002-C evidence
```

### Engine tree — test infrastructure only

**No engine source, Makefile, linker configuration or resource was changed**,
and the accepted ROM is byte-identical proof.

| File | Change |
|---|---|
| `tools/container/harness/qualify_world_battle_poses.lua` | **new**, authentic. The engine had no item qualifying battle character artwork reaching OAM |
| `tools/container/harness/review_battle_poses.lua` | **new**, instrumented. Displays all ten poses; the only way to see the five with no writer |
| `tools/container/qualify.py` | registered both items |
| `tools/container/gen_lua_symbols.py` | exported `bt_pose_tile` and `bt_char_offset` — without them a script could only compare OAM against a number written into itself, which is a second copy of the layout |
| `docs/architecture/REFERENCE_EMULATOR.md` | listed the new instrumented script, which `HostHarnessHygiene` requires |

---

## 12. Final ROM identity

| Field | Value |
|---|---|
| File | `CH002-C-celestina-battle-demo.nes` |
| **SHA-256** | **`efe1110be3b2325405c9a795ed75f9d907a9b8c706e412cbb2016d5fb61c3a05`** |
| Size | 786,448 bytes |
| Format | NES 2.0, mapper 4 (MMC3), 512 KiB PRG, 256 KiB CHR, 8 KiB battery-backed save RAM |
| Reproducible | yes, byte-identically from a clean build |
| Slot 0 battle CHR | unit 16, bytes 0–959, **byte-identical to the approved artwork** |
| Slot 0 battle palette | `$0F $22 $0C $37` |
| Overworld artwork | the approved CH001-D set, unchanged |

**Executive approval applies to this artifact.** Nothing was rebuilt or
re-qualified after the figures above were measured.

---

## 13. Repository and publication status

| Action | Status |
|---|---|
| Merged into the engine's main branch | **no** |
| Tags created or modified | **no** |
| Accepted engine or CH001-D ROMs overwritten | **no** — both verified byte-identical |
| Remote repositories created | **no** |
| Pushed or published | **no** |
| Permanent game repository created | **no** |
| Engine architecture modified | **no** |
| New PRG, RAM, CHR, OAM or sprite palette | **none** |

---

## 14. Disposition — APPROVED AND CLOSED

**The Executive has played the ROM and approved it. CH002-C is CLOSED.**

That was the condition §14 placed on closure: final artistic acceptance of
CH002-B and closure of CH002-C were subject to Executive playtesting and Game
Project Manager evidence review, and the playtest is approved.

§14's six technical acceptance conditions, all met:

| Condition | Status |
|---|---|
| Celestina's battle artwork is integrated correctly | met |
| The authorized graphics and palette are preserved exactly | met — byte-identical, and three controls prove an alteration would be caught |
| No new integration-attributable regressions | met — the two failures are identical on the accepted engine ROM |
| All resource and architectural restrictions respected | met — zero growth of any kind |
| Every pose inspected or its runtime limitation documented | met — §5 |
| A qualified playable ROM and complete review package delivered | met |

**CH002-B's artwork is confirmed and CH002-C is closed.** The three
limitations visible in play are ratified as **CH002-L01, CH002-L02 and
CH002-L03** (§9) and carried forward to the appropriate engine milestones.
All three were documented in `CONTROLS-CH002C.md` **before** the playtest, so
the approval was informed; none is a deficiency resolved by it, and none
reopens the artistic commission.

Three items referred onward, none of them closed by the approval:

1. **CH002-L01, to engine presentation development —** each unwired pose
   needs a producer: `hurt` a damage reaction (M2-F already retains
   `bt_ehit` for it), `weak` a status mechanic, `ko` a knockout
   presentation, `victory` a round outcome, and `walk` an animated approach
   rather than a held pose.
2. **CH002-L02, to battle animation development —** a windup, strike and
   recovery sequence would also need artwork the ten-pose contract does not
   provide; the CH002-B notes record that expanding the pose table requires
   authorization.
3. **CH002-L03, to character data and interface development —** `PTY_NAME_MAX`
   is 8 and "CELESTINA" is 9, so either the field widens or the displayed
   name is chosen deliberately.
4. **Separately, to Engine Headquarters —** `world-battle` and `world-combat`
   fail on the accepted engine ROM itself. §7. **Not a CH002 limitation**: it
   predates this commission and is identical on the baseline.

The artwork questions only play could settle — whether the stance and
proportions read at native size against both battlefields, whether the sword
reads as a sword, whether the 16-frame idle alternation reads as breathing,
whether a single held attack pose reads as a strike, and whether the battle
and overworld depictions look like the same character — are settled by the
approval.
