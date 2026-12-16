# BPI-001-R1 — action pacing, for pacing approval

**ROM:** `BPI-001-R1-celestina-presentation-demo.nes`
**SHA-256:** `3c5638e696af5667a9cd181eb5d9a390d787358677944da657be44c1e2aca2c1`
**Source revision:** `5a7e6af` on `ch001d-celestina-integration`
**Built by:** `game/celestina-demo/build-bpi001-r1.sh`, clean tree,
manifest `working_tree_dirty: false`, build id `5A7E6AFC`

**The original is here too, for direct comparison**, as §5 requires:
`BPI-001-original-for-comparison.nes`,
`f9554283ee66aa0575222ba5dc65195bf587e5d3780396e0b0cac75c8cf89012` — the ROM
whose playtest passed 10/10. Both build the same resource root from the same
tree, so **the pacing is the only difference between them**.

**NOT ACCEPTED.** Submitted for pacing approval. Not merged, no tag, nothing
published.

---

## The change

| Parameter | Was | Now |
|---|---:|---:|
| Total action animation | 32 frames | **48 frames** |
| Duration | 0.53 s | **0.80 s** |
| Maximum forward displacement | 32 px | **32 px — held** |
| Outcome message hold | 48 frames | unchanged |
| Idle pose cadence | 16 frames | unchanged |
| Damage reaction | 20 frames | unchanged |

**The two were one number.** The displacement was the animation timer shifted
left once, so the reach was *defined* as twice the half-duration — raising the
duration alone would have carried the acting member **48 pixels**, half again
as far, into the ranks of a composition you have already approved. §2's
"decouple animation duration from travel distance" is that fix, not the
constant.

The reach is now its own constant and the movement is a rounding ramp both
halves of the triangle read, so **the advance and the return are symmetrical
by construction** rather than by two expressions that happen to agree:
`0, 1, 3, 4, 5, 7 … 31, 32` — monotonic, steps of one and two pixels, peak
exactly 32. Read back out of the built ROM, not asserted from the source.

**The pose sequence needed no re-timing.** Its stages are fractions of the
duration, so READY → ADVANCE → STRIKE → RECOVERY → RETURN rescaled in
proportion. DEFEND still holds formation with zero displacement.

## What to look at — about two minutes

Enter a battle with `SELECT` + `A` on the **same frame**, wait for
Celestina's turn (her name highlights), choose `ATTACK` and confirm a target.

| | |
|---|---|
| **Pacing** | The walk out, the strike at full reach, the follow-through and the walk back should now read as deliberate rather than hurried — half again as long |
| **Reach** | She should stop in **the same place** she did before. If she now stands noticeably further forward, that is the defect this revision exists to avoid |
| **Symmetry** | The return should take as long as the advance |
| **Restoration** | She should end exactly in formation, not a pixel forward |
| **`MAGIC`** | Same travel, casting pose at the apex |
| **`DEFEND`** | Still no step forward at all |

Play the original from this directory alongside it if the difference is hard
to judge in isolation. Everything else — the full `CELESTINA` name, the idle
breathing, the victory pose, the target pointer skipping defeated enemies — is
exactly as you passed it.

## Resource comparison, against the original candidate

| | |
|---|---|
| Differing bytes | **611** of 786,448 |
| Where | PRG bank 4 (**610**) and bank 63 (**1**) |
| CHR | **byte-identical** — no artwork change, as §3 requires |
| Bank 4 | 3,122 → **3,158 (+36)**: 25 bytes of ramp, 11 of lookup and bound. Bank 4 is **switchable** and holds 8,192, so this is growth against the window, not a fixed-bank ceiling |
| Bank 63 | **4,282, unchanged in size.** Its one differing byte is the low byte of `bt_fade_apply`'s address in `battle_apply_palettes` — the callee moved by exactly the 36 bytes bank 4 grew. Nothing in the fixed bank changed in substance |
| Permanent RAM | **none added** — ZP 166, BSS 694, `ram_world.s` untouched |
| Sprite palette, OAM | unchanged |
| Combat resolution, turn consumption, reading hold | unchanged |

## Qualification

Results are in `docs/milestones/BPI001_REPORT.md`. The protections added with
this change, which the previous build did not have:

- the four timing constants and §1's figures **pinned against `world.inc`**,
  including the harness literals — `support.BT_ANIM_FRAMES` was 32 with
  nothing holding it to the ROM;
- the ramp bytes **re-derived and compared against what the assembler
  emitted**, because a reach of 31 or 33 pixels would pass every behavioural
  check;
- the peak, both monotonicities, the duration and the span asserted in the
  emulated battle test, where it previously asserted only "it advanced, then
  it returned" — which passes on a 32-frame animation and on a 48-pixel reach
  alike;
- a negative control that **recouples** the reach to the duration, so those
  assertions are shown to discriminate rather than assumed to.
