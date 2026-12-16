# CH001-D — controls and quick start

## The ROM

`CH001-D-celestina-demo.nes` — a standard NES 2.0 cartridge image, mapper 4
(MMC3). It runs in any accurate NES emulator and on real TKROM hardware.

Press nothing to begin: the game boots straight into the village with
Celestina standing on the spawn tile.

## Controls

| Input | Effect |
|---|---|
| **D-pad** | Walk. Hold a direction for continuous movement; Celestina returns to her standing pose the moment you let go |
| **A** | Interact with whatever she is facing |
| **B held + A** | **Change environment** — advances to the next of the six demonstration areas |
| **B** alone | Advances the viewport region of the current area (a renderer demonstration; a one-screen area has only one region) |
| **SELECT** | Cycles the diagnostic NPC benchmark populations — see the note below |
| **SELECT held + A** | Enters the battle scene (only at a completed step) — **out of scope for CH001**, see the last section |
| **B held + SELECT** | Toggles the vertical-blank timing band, an engineer's instrument |
| **START** | Resets the frame, error and blocked-move counters |

Taken from `handle_input` in `src/world/demo.s`; the comment block at the top
of that file still describes the M1-B assignment and is out of date.

### The environment selector is the control you want

`B held + A` is how you reach every area. **Both buttons must go down on the
same frame** — hold B, then press A while still holding it. The screen goes
black for about half a second while the next area loads; that is the engine
filling both nametables in forced blank and is expected.

The six areas cycle in this order:

| # | Area | Size | NPCs | What it is good for |
|---:|---|---|---:|---|
| 0 | **Village** | 16 × 15, fixed screen | 5 | Settlement exterior. Celestina beside five NPCs, no scrolling — the cleanest look at the artwork |
| 1 | **Overworld** | 32 × 30, scrolls both axes | 6 | Outdoor terrain, animated water, camera scrolling, NPCs on open ground |
| 2 | **Interior** | 16 × 15, fixed screen | 3 | Interior. Stone floor and walls — a different palette behind the same artwork |
| 3 | **Palette demo** | 16 × 15, fixed screen | 0 | A deliberate checkerboard of unrelated materials. Useful for judging Celestina against every background palette at once |
| 4 | **Expanse** | 64 × 60, scrolls both axes | 0 | **Sustained walking.** The largest area — hold a direction for several seconds and watch the walk cycle and the camera over distance |
| 5 | **Storeroom** | 16 × 15, fixed screen | 1 | Interior, dim palette |

Walking off certain edges moves between the village, the overworld and the
interiors through authored doorways, with a twelve-frame palette fade. The
selector is the quick way around; the doorways are the way the finished game
will work.

### Suggested five-minute review

1. **Village (boot).** Face all four directions with single taps. Then walk a
   few tiles each way and watch the two walk poses alternate.
2. **`B held + A` to the overworld.** Walk east for several seconds — this is
   the camera following her over scrolling terrain with water animating.
3. **`B held + A` twice more to the palette demo.** The background changes
   colour under her every two metatiles; it is the harshest test of whether
   the three-colour silhouette holds up.
4. **`B held + A` to the expanse.** Hold a direction for ten seconds. This is
   the walk cycle at length, which is what a player actually sees.
5. **Two more `B held + A` presses** (through the storeroom) returns to the
   village. Walk up to an NPC and press **A**.

## Two things that are expected, not defects

**NPCs look like Celestina.** The engine compiles **one** sprite set per
resource root and both the player and every NPC draw from it — `entity.s`
reads the same `player_frame_tile` table. This is inherited engine behaviour,
not a consequence of this integration: before CH001-D every NPC looked like
the temporary engineering player. Per-NPC artwork needs a second sprite set,
which is an engine capability that does not exist and that CH001-D does not
authorize.

**SELECT changes the NPC population.** It cycles the diagnostic benchmark
populations the engine uses for its own measurements, which can place extra
characters on screen or remove the authored ones. It is inherited diagnostic
behaviour, already recorded as a maintenance obligation at M2-E closure —
diagnostic controls must be separated from gameplay controls before a demo
release. Avoid SELECT during artistic review, or press it again to cycle
back.

## What this ROM is not

A battle **can** be entered — `SELECT` held with `A`, at a completed step —
and the four party members shown there are drawn from **temporary
engineering artwork** in the engine's battle resources. That artwork is
**not** Celestina, is not an approved battle design for her, and must not be
reviewed as one. CH001-D §8 puts it out of scope; the overworld sprite set is
what this assignment delivers.

Celestina's twelve frames are **overworld artwork only**. Nothing in this
build makes her appear in a battle.
