# Animation

Directional standing and walking animation. M1-B.

`advance_animation` and `draw_player` in `src/world/player.s`; the artwork it
selects from is compiled by `tools/gen_world_assets.py` from
`assets/world/sprites/`.

---

## 1. The model

Twelve frames: **four facings × three poses**.

| | |
|---|---|
| Facings | down, up, left, right — `DIR_DOWN` 0, `DIR_UP` 1, `DIR_LEFT` 2, `DIR_RIGHT` 3 |
| Poses | stand, step A, step B — `POSE_STAND` 0, `POSE_STEP_A` 1, `POSE_STEP_B` 2 |
| Frame index | `facing * 3 + pose` |

The frame index is **arithmetic, not a table lookup**, which is why the order
is load bearing in both directions: the engine computes it, and the asset
pipeline *refuses* a sprite set whose facings are not declared
`["down", "up", "left", "right"]` or whose first pose is not `stand`. A
reordered sheet would otherwise make the character face the wrong way, and that
is a defect that gets attributed to the artwork.

`facing * 3` is computed as `asl` then `adc` — two instructions, no multiply
routine.

The *first tile* of each frame comes from a generated table
(`player_frame_tile`) rather than from `frame * 4`, even though the pipeline
currently emits exactly `frame * 4`. The indirection means a later resource set
can pack frames differently with no engine change, and it costs 12 bytes of
ROM and one indexed load.

---

## 2. The state machine

Two bytes: `player_pose` and `player_walk`.

```
idle  (player_step == 0)        pose = POSE_STAND
walking                          pose alternates STEP_A <-> STEP_B
                                 every WALK_FRAMES (8) frames
```

Three details that are deliberate:

* **A step starts on `POSE_STEP_A`, not on `POSE_STAND`.** Leaving the standing
  pose up for the first frames of a step makes a single step look like a slide,
  because the character is mid-metatile in a resting pose.
* **The walk timer is not reset between steps.** Walking several metatiles in a
  line produces one continuous cycle rather than restarting the same foot at
  every boundary.
* **Toggling is `eor #3`.** `POSE_STEP_A` is 1 and `POSE_STEP_B` is 2, so
  exclusive-or with their difference swaps them. That is why the pose constants
  are 1 and 2 rather than any other pair.

### Why two walk poses

Two is the minimum that reads as walking rather than sliding. `WALK_FRAMES`
must divide `MOVE_STEP_FRAMES` into exactly two, or the cycle drifts against
the steps and the character appears to limp. That is enforced at **assembly
time** in `world.inc`, not just by a test.

A third walk pose would be the conventional four-frame cycle (A, stand, B,
stand). It is not built: three poses is what Assignment 006 specifies, and the
2-pose cycle is visibly a walk.

### The cadence is a DISTANCE, not a duration

This is the part that matters when the speed changes, and it is why the walking
speed could be halved without the animation looking wrong.

`WALK_FRAMES * MOVE_PX_PER_FRAME` is the ground the character covers per
footfall. At **every** supported configuration that product is **8 pixels —
half a metatile**:

| px/frame | `WALK_FRAMES` | frames/pose | pixels/pose |
|---:|---:|---:|---:|
| **1** | **8** | **8** | **8** |
| 2 | 4 | 4 | 8 |
| 4 | 2 | 2 | 8 |
| 8 | 1 | 1 | 8 |

So the stride length never changes. A slower walk takes longer between
footfalls and covers the same ground per footfall, which is what makes it read
as *slower* rather than as *wrong*. Had `WALK_FRAMES` been left at 4 when the
speed halved, the character would have taken twice as many paces to cover the
same distance — a scurry at half speed.

`test_a_footfall_covers_half_a_metatile_at_any_supported_speed` pins the
invariant;
`test_the_walk_cadence_matches_the_configuration` measures the actual runs of
consecutive poses over four metatiles of walking, and the Mesen script
`qualify_world_player.lua` measures them again independently.

### The measured cadence, and a one-frame asymmetry

Measured over 64 held frames at the default configuration, the runs of
consecutive identical poses are:

```
pose 1 for 7 frames, pose 2 for 8, pose 1 for 7, pose 2 for 8, ...
```

Seven and eight rather than eight and eight, because `player_walk` is set to
`WALK_FRAMES` when a step begins and then decremented in that same frame. The
boundary frame starts the next step and its pose, so the cycle over a 16-frame
step is 8 + 8 with the division falling one frame early in the first pose.

It is one frame in sixteen — 17 ms — and it is left alone deliberately: the
accepted M1-B build had the same structure at 3 and 4 frames, where the
asymmetry was proportionally four times larger and nobody saw it. Correcting it
would mean an extra `inc` on the step-start path for no visible gain. The tests
accept either `WALK_FRAMES` or `WALK_FRAMES - 1` and say why.

---

## 3. The facing changes even when movement does not

`player_try_step` sets the facing from the request **before** testing whether
the step is possible, so walking into a wall turns the character. That is how a
four-direction character is expected to behave, it is the only acknowledgement
of a press that cannot move, and it is what lets a player line up with a
doorway before walking into it.

A refused step also forces `POSE_STAND`, so a character pressed against a wall
stands still rather than walking on the spot.

---

## 4. No horizontal flipping

The OAM attribute byte can mirror a sprite, so `left` could be drawn from
`right` and the artwork halved. It is not used.

A mirrored character has its features swapped sides, which is visible on
anything asymmetric — a tool on one hip, a parted fringe — and the whole
twelve-frame set is 768 bytes of a 256 KiB CHR ROM. Flipping is an
optimisation for a problem this project does not have.

`test_every_facing_uses_different_artwork` asserts the four standing frames
encode differently, which is the check that the four facings are doing
something. If two were identical, a flip would have been the cheaper answer and
the artwork would be lying about being four-directional.

---

## 5. Verification

| Claim | Evidence |
|---|---|
| Standing still uses the standing pose | `test_standing_still_uses_the_standing_pose` |
| Walking visits **both** step poses and never the standing one | `test_walking_alternates_the_two_step_poses` — asserts the set of poses seen while a step is in progress is exactly `{1, 2}` |
| The pose returns to standing when movement stops | `test_the_pose_returns_to_standing_when_movement_stops` |
| Each direction selects different artwork, through to the tile in real OAM | `test_each_direction_selects_its_own_artwork` — reads the tile index out of OAM after facing each way and asserts four distinct values |
| The twelve frames are twelve distinct images | `test_every_facing_uses_different_artwork`, `test_the_two_walk_poses_differ_from_standing_and_each_other` |
| Order matches the engine's arithmetic | `test_the_frame_order_is_facing_times_poses_plus_pose`, plus the pipeline's own rejections |
| All four facings and both walk poses are reached over a long run | the stability run's `player_facings_seen` (4) and `player_poses_seen` |

The stability run samples the pose and facing 30 times over 18,210 frames and
reports `player_state_out_of_range_events: 0`, which is the check that the
state machine cannot wander outside its three poses and four facings.
