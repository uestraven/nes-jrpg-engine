# Movement and collision

Four-directional grid movement with smooth pixel interpolation, and terrain
collision read from the compiled metatile flags. M1-B.

`src/world/player.s`. The position model it rests on is
`PLAYER_ENTITY.md` §3.

**This page is TERRAIN collision only.** Whether another entity is standing
in the way is a separate question, asked separately and answered in
`ENTITY_COLLISION.md` (M1-D.3). `player_try_step` asks terrain first and
occupancy second, so a step into a wall never pays for the entity scan.

**`player_move_dir` is load bearing beyond animation.** It is the direction
the step in progress is *travelling*, latched when the step starts;
`player_dir` is what the player is *facing* and may change mid-step. The
occupancy query derives the player's destination reservation from
`player_move_dir`, so the distinction is now a correctness one.

---

## 1. The movement model

| | Value | |
|---|---|---|
| Grid | 16 pixels | one metatile, the unit the map is authored in |
| Speed | **1 pixel per frame** | `MOVE_PX_PER_FRAME` |
| Step length | **16 frames** | `MOVE_STEP_FRAMES` |
| Time per metatile | **266.2 ms** | 16 / 60.0988 fps |
| Walking speed | **3.756 metatiles/second** | |
| Diagonals | none | §3 |

**These numbers are not independent**, and the relationships are enforced at
**assembly time** by `.assert` directives in `src/world/world.inc`:

```
MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES == MT_PIXELS
MOVE_STEP_FRAMES / WALK_FRAMES       == 2
MOVE_STEP_FRAMES                      > 1
```

A configuration that breaks any of them **fails the build**, which is stronger
than failing a test because it cannot produce a ROM at all. Verified by
building a deliberately bad configuration and observing the assembler refuse
it. The equivalent tests remain, so a reader looking for test coverage finds
the relationship named there too.

### The speed is a configuration, and this is its default

**1 pixel per frame is the owner-approved default for the reusable engine**,
set after playtesting (Engineering Assignment 006-A §1–2). The accepted M1-B
implementation ran at 2 px/frame — 133 ms per metatile, 7.5 metatiles a second
— and the owner's playtest reported it as **too fast**. Everything else about
movement passed.

A game built on this engine changes four constants and nothing else. Supported
configurations, all with a whole number of frames per walk pose:

| px/frame | frames/step | `WALK_FRAMES` | ms/metatile | metatiles/s | |
|---:|---:|---:|---:|---:|---|
| **1** | **16** | **8** | **266.2** | **3.76** | **default** |
| 2 | 8 | 4 | 133.1 | 7.51 | the accepted M1-B speed |
| 4 | 4 | 2 | 66.6 | 15.02 | |
| 8 | 2 | 1 | 33.3 | 30.05 | |

16 px/frame in 1 frame is arithmetically legal and **not supported**: the step
would complete in the frame it began, the walk cycle could not divide it into
two poses, and the character would teleport a metatile at a time. The third
assembly-time assertion refuses it.

`test_every_documented_configuration_satisfies_the_invariants` checks every row
of that table against the same two relationships the assembler enforces, so the
documentation cannot drift into advertising something that would not build.

### Smooth interpolation, and what makes it smooth

The player is drawn at `(mt - view) * 16 + offset`, recomputed every frame, so
it moves one pixel per frame rather than jumping sixteen. The metatile
coordinate commits at the end of the step; the offset carries the visual
progress. Measured frame by frame in
`test_one_step_takes_the_configured_frames_and_moves_one_metatile`, which
samples the offset on **every** frame of the step rather than only the
endpoints, and derives what it expects from the configuration:

```
frame   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16
off_y  -1  -2  -3  -4  -5  -6  -7  -8  -9 -10 -11 -12 -13 -14 -15   0
step   15  14  13  12  11  10   9   8   7   6   5   4   3   2   1   0
pose    1   1   1   1   1   1   1   2   2   2   2   2   2   2   2   -
```

and at frame 16 `mt_y` decrements. Upward and leftward travel use a negative
offset in 8-bit arithmetic, which is why the raw values read 255, 254, 253 …

The same sequence is measured independently under Mesen by
`qualify_world_player.lua`, which reports **16 px per step, 266.2 ms per
metatile, 3.756 metatiles/second**.

### A step moves on the frame it starts

`player_update` advances a running step *before* it considers starting a new
one, so that a step completing this frame can be followed immediately — that is
what makes holding a direction produce continuous walking rather than a pause
at every boundary. `test_there_is_no_pause_between_steps` samples every frame
of a four-metatile walk and asserts there is no frame without a step in
progress; the Mesen script counts the step-counter restarts and checks the same
thing independently.

The cost of that order is that a newly started step would not move until the
*next* frame, making a step 17 frames rather than 16. So `player_try_step`
takes its first pixel immediately, in the frame the step begins — which is also
what §3 of Assignment 006-A requires as "immediate movement initiation".
`test_movement_begins_on_the_first_frame_of_input` asserts both that the step
counter has already ticked and that a pixel of travel has happened after one
frame of input.

Without it there is a one-frame hitch at every metatile boundary. At 2 px/frame
that was small enough to pass a casual look; at 1 px/frame it would be a
seventeenth of every step. It was caught by the measurement, not by eye.

---

## 2. Input

### Held, not just pressed

`player.s` reads `pad1` (held) to start steps, so holding a direction walks
continuously. It reads `pad1_new` (newly pressed) only for the buffer below.
The demonstration's `handle_input` does **not** read the D-pad at all — the
player state machine reads it directly, because it needs the held state and it
needs to see a new press in the frame it arrives.

### Direction priority

A D-pad can report two directions at once; a real controller does it constantly
as a thumb rolls between directions, and both are electrically valid. Diagonals
are out of scope, so one must win.

**The order is up, down, left, right.** Vertical first.

Any fixed order is arguable. What matters is that it is fixed, documented and
tested, because an unspecified order shows up as a character that occasionally
goes the wrong way on a diagonal press, and that is very hard to attribute
afterwards. It lives in exactly one routine, `direction_from_bits`, and
`test_vertical_wins_a_diagonal_press` and
`test_up_beats_down_and_left_beats_right` pin it.

### Input buffering

A direction pressed **during** a step is remembered in `player_buffer` and
applied the moment the step completes.

Without it, a player holding a direction through a corner has to release and
re-press within the right frame, which feels broken. With it, a tap during a
step is honoured.

Rules, all of them deliberate:

* **One direction deep.** A later press overwrites an earlier one, so the last
  thing asked for is what happens.
* **A held direction beats the buffer.** The buffer covers the gap between a
  press and the end of a step; it must not override what the player is asking
  for right now.
* **Consumed whether or not the step succeeds.** A buffered direction that
  survived a refusal would retry against the same wall every frame, which looks
  like a stuck controller.
* **`$FF` is the empty value**, which is also `DIR_NONE`, so there is one
  sentinel rather than two.

`test_a_direction_pressed_mid_step_is_remembered` presses up, taps right three
frames into the step, releases everything, and asserts the player ends one
metatile up and one right.

---

## 3. No diagonals

A step is one axis. Pressing two directions produces one step in the
higher-priority direction, and `test_the_player_does_not_move_diagonally`
asserts that exactly one axis changes.

This is a design decision, not a limitation of the grid: diagonal movement on a
16-pixel grid needs either a 2-axis step (which breaks the 8-frame/16-pixel
relationship, because the diagonal is 22.6 pixels) or sub-metatile freedom
(which breaks the collision model). Classic four-direction movement is what the
metatile grid is for.

---

## 4. Collision

### Where it comes from

`mt_flags` bits 6–5, compiled from the authored tileset:

| Class | Value | M1-B behaviour |
|---|---|---|
| `open` | 0 | enterable |
| `solid` | 1 | blocks |
| `water` | 2 | **blocks** |

Terrain class (bits 4–2) is **not** consulted for collision. `doorway` is
enterable because its *collision* class is open, not because the engine knows
what a door is. That separation is the point: a game can make a bridge passable
water or an impassable doorway without an engine change.

### Water is impassable, and stays a separate class

M1-B treats water as blocking. The class is kept distinct from `solid` because
a later milestone will want to tell them apart — a boat, a bridge, a swimming
state — and the map data already records which is which. Aliasing water onto
solid in the pipeline would have been simpler and would have thrown away
information the maps carry.

`test_water_stops_the_player` walks a route into the village pond and asserts
the blocking metatile's class is exactly 2, so a change that made water behave
like solid by accident would still pass but a change that *merged* the classes
would not.

### Tested before the step, not corrected after

A step is tested against its target metatile **before** it starts and refused
whole. There is no partial movement and nothing to back out of. The
consequences:

* the player is never inside a blocking metatile, at any point, not merely at
  rest — `test_the_player_never_ends_inside_a_blocking_metatile` walks eight
  legs of a route and checks after each;
* a refusal is a single counted event rather than a position correction;
* the facing still changes, which is the only acknowledgement of the press and
  is how a player lines up with a doorway before entering it
  (`test_facing_changes_even_when_the_step_is_refused`).

### The map edge blocks, and is checked first

A metatile coordinate outside the map would read whatever follows the map in
ROM — which is other map data — and the player would walk through a wall into
terrain from a different scene. `target_metatile` checks the bounds before
anything reads the map, and the decrement cases check for coordinate 0 first,
because `dec` on 0 wraps to 255 and 255 is inside a large map.

---

## 5. Viewport confinement — removed in M1-C

**Historical, and recorded because two tests were legitimately superseded by
its removal.**

M1-B had **no scrolling** (Assignment 006 §11 specified fixed-camera
exploration and forbade it). The player was confined to the metatiles the
viewport was showing, and a step whose target lay outside it was refused by the
same routine, and counted the same way, as a collision. That was a limitation
of the milestone, not of the engine — two comparisons against the view origin
in `target_metatile`.

**M1-C removed those two comparisons.** Assignment 007 §8 requires it. What
bounds the player now is terrain and the map edge; what bounds the *view* is
the camera clamp, which is a separate thing with separate limits —
`CAMERA_SYSTEM.md` §3.

The consequence worth stating plainly: **near a map edge the camera stops while
the player keeps going**, so the player leaves the centre of the screen rather
than the view sliding past the map boundary. That is the required behaviour, not
a side effect.

Two M1-B tests asserted the confinement and are superseded rather than deleted
quietly: `test_the_player_cannot_leave_the_fixed_viewport` and
`test_changing_region_moves_the_player_with_the_viewport`. What replaced them is
`EmulatedCameraTracking`, whose first test — `test_the_player_crosses_the_old_
viewport_boundary` — asserts the opposite of the first of those, deliberately.

The attribute-streaming question that had to be answered before any scrolling
code was written is `docs/decisions/0003-attribute-streaming-for-scrolling.md`;
it was answered, and the answer is implemented in
`ATTRIBUTE_STREAMING.md`.

---

## 6. Cost

Measured, not estimated. See `PRODUCTION_FRAME_TIMING.md` §5.

| | |
|---|---|
| Main-thread slack, steady state | **1,900** idle spin iterations ≈ 26,600 CPU cycles a frame, down from 2,065 ≈ 28,910 in M1-A |
| Per-frame VRAM traffic | **0 bytes**, unchanged, against the 96-byte budget |
| Per-frame OAM DMA | **1**, 513–514 cycles, about 23% of the vertical blank |
| Missed frame deadlines over 18,210 frames with the player walking | **0** |

The player costs about 2,300 CPU cycles a frame of main-thread time out of
29,780 — under 8% — and nothing of the vertical-blank budget except the OAM DMA
the sprite requires.

**Halving the speed did not change any of these.** The per-frame work is
identical; there are simply more frames in a step. The only figures that moved
are the step duration and the walk cadence, both of which are counts of frames
rather than work per frame. Confirmed by re-measuring after the change rather
than by reasoning about it.
