# Movement and collision

Four-directional grid movement with smooth pixel interpolation, and terrain
collision read from the compiled metatile flags. M1-B.

`src/world/player.s`. The position model it rests on is
`PLAYER_ENTITY.md` §3.

---

## 1. The movement model

| | Value | |
|---|---|---|
| Grid | 16 pixels | one metatile, the unit the map is authored in |
| Speed | 2 pixels per frame | `MOVE_PX_PER_FRAME` |
| Step length | 8 frames | `MOVE_STEP_FRAMES` |
| Time per metatile | 133 ms | 8 / 60.0988 fps |
| Diagonals | none | §3 |

**These three numbers are not independent.**
`MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES` must equal `MT_PIXELS`, or the player
arrives between metatiles and every subsequent collision query is against the
wrong tile. `test_a_step_crosses_exactly_one_metatile` asserts it rather than
trusting the comment.

### Why two pixels a frame

One pixel would be 266 ms per metatile, which feels like wading. Four would be
a 4-frame step, and with two walk poses that is 2 frames per pose — a twitch
rather than a stride. Two is also the only value in between that divides 16
into a step count that the 2-pose walk cycle divides evenly
(`test_the_walk_cycle_divides_the_step`).

### Smooth interpolation, and what makes it smooth

The player is drawn at `(mt - view) * 16 + offset`, recomputed every frame, so
it moves two pixels per frame rather than jumping sixteen. The metatile
coordinate commits at the end of the step; the offset carries the visual
progress. Measured frame by frame in
`test_one_step_takes_eight_frames_and_moves_one_metatile`, which samples the
offset on all eight frames rather than only the endpoint:

```
frame   1    2    3    4    5    6    7    8
off_y  -2   -4   -6   -8  -10  -12  -14    0   (and mt_y -= 1)
step    7    6    5    4    3    2    1    0
```

Upward and leftward travel use a negative offset in 8-bit arithmetic, which is
why the raw values read 254, 252, 250 …

### A step moves on the frame it starts

`player_update` advances a running step *before* it considers starting a new
one, so that a step completing this frame can be followed immediately — that is
what makes holding a direction produce continuous walking rather than a pause
at every boundary.

The cost of that order is that a newly started step would not move until the
*next* frame, making a step nine frames rather than eight. So
`player_try_step` takes its first two pixels immediately, in the frame the step
begins. Without it there is a one-frame hitch at every metatile boundary — small
enough to pass a casual look and large enough to make the measured step length
disagree with `MOVE_STEP_FRAMES`. It was caught by the measurement, not by eye.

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

## 5. The fixed camera, and the confinement it implies

M1-B has **no scrolling** (Assignment 006 §11 specifies fixed-camera
exploration and forbids it). The player is therefore confined to the metatiles
the viewport is showing, and a step whose target is outside the viewport is
refused by the same routine and counted the same way as a collision.

**This is a limitation of the milestone, not of the engine.** The check is two
comparisons against the view origin in `target_metatile`, and M1-C replaces it
with a camera that follows the player.

It is deliberately not disguised as a wall: the demonstration's region selector
moves the viewport, and the player moves with it, so every part of an oversized
map is reachable. `test_the_player_cannot_leave_the_fixed_viewport` uses the
overworld's *second* region, where the viewport edge is not also the map edge,
so it is testing confinement rather than the bounds check.

The attribute-streaming question M1-C must answer before scrolling code is
written is recorded in `docs/decisions/0003-attribute-streaming-for-scrolling.md`.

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
