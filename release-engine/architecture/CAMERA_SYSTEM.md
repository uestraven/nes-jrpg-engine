# The camera

**Authority:** Assignment 007 §7, §8, §12. **Source:** `src/world/camera.s`.

Engine-owned and reusable: nothing in `camera.s` names a map, a tile or a
character.

---

## 1. Four coordinate spaces, kept distinct

Assignment 007 §6 warns against conflating these, and most of the defects found
during M1-C were a conflation of two of them.

| Space | Unit | Origin | Lives in |
|---|---|---|---|
| **WORLD** | pixels | the map's top-left | `cam_x`/`cam_y`, and the player's position × 16 + offset |
| **CAMERA** | pixels | the screen's top-left | `cam_shown_x`/`cam_shown_y` define it |
| **SCREEN** | pixels | the visible picture | what OAM and `PPUSCROLL` take |
| **PHYSICAL** | VRAM bytes | `$2000` / `$2800` | `NAMETABLE_MANAGEMENT.md` §3 owns this conversion |

`camera.s` converts WORLD → CAMERA. `stream.s` converts to PHYSICAL.
`player.s` derives SCREEN. No module does two of these.

---

## 2. Tracking

```
target = player_world_pixel - CAM_CENTRE
cam    = clamp(target, 0, cam_max)
```

`CAM_CENTRE_X` is **120**, not 128, because the player metasprite is 16 pixels
wide and its centre is 8 pixels from its top-left. Same correction vertically
(`CAM_CENTRE_Y` = 112).

**The camera is assigned, not eased.** §7 forbids inertia, cinematic easing,
shake and dead zones unless the basic contract needs them, and it does not: the
player moves one pixel per frame, so an assigned camera already moves one pixel
per frame. A filter would make it move *less* than that and introduce exactly
the drift it was meant to avoid.

Consequences, all of them the required behaviour:

* **stable when idle** — the target does not change;
* **stable when movement is blocked** — a refused step does not move the player,
  so the target does not move either;
* **reverses cleanly** — there is no stored velocity to unwind;
* **near a map edge it stops while the player keeps going**, so the player
  naturally leaves the centre of the screen rather than the view sliding past
  the map boundary.

Each of those has a test in `EmulatedCameraTracking`.

---

## 3. Clamping, and maps smaller than the screen

```
cam_max_x = max(0, map_width  * 16 - 256)
cam_max_y = max(0, map_height * 16 - 240)
```

`camera_limits` recomputes these once per scene load. `map_width` is a byte, so
`map_width * 16` needs 12 bits and is computed as a 16-bit shift — 8-bit
arithmetic would wrap at metatile 16.

**A map narrower or shorter than the screen** makes that subtraction negative,
and the answer is that the camera does not move on that axis at all: `cam_max`
is zero and the camera sits at zero. §7 asks for maps smaller than, equal to
and larger than the playfield; **equal gives `cam_max = 0` by the same
arithmetic, with no special case.**

The map's own terrain still bounds the player, so a map smaller than the screen
shows its edge against whatever the nametable holds beyond it. That is a content
decision, not an engine one — a game that wants a border draws one.

**The clamp is signed.** A negative target means the player is nearer the left
or top edge than half a screen; testing the borrow is what keeps the clamp from
wrapping to 65,41x and scrolling to the far side of the map.

---

## 4. The committed camera

`cam_shown_x`/`cam_shown_y` are what the NMI last gave the PPU. **Sprite
positions are derived from the committed camera, not the live one** — §8 and
§12.

Without it, a frame in which the camera advanced after the sprite was composed
would show the player one pixel out of place, which reads as jitter. So
`camera_commit` is the single point at which a frame's camera becomes final,
and the main loop runs:

```
player_update  ->  camera_update  ->  camera_commit  ->  player_draw
                                           |
                                           +-> stream_update
```

`player_draw` deliberately runs *after* `camera_commit`, which is why
`player_update` is split in two.

---

## 5. The defect worth knowing about

`player_off_x` is a **signed** byte: travelling left or up it holds −1 to −15,
stored as `$FF` down to `$F1`. Adding it to the 16-bit world position as an
*unsigned* byte adds 241–255 instead of subtracting 1–15 — wrong by exactly
256.

**M1-B could not see this.** Its screen position was 8-bit, so
`(mt - view) * 16 + 252` wrapped modulo 256 to the same value as `- 4` and the
sprite landed in the right place by accident. The camera is 16-bit, so the
moment the player walked left `cam_x` jumped 256 pixels and the streamer
fetched terrain from a screen away.

Both `camera_update` and `player_screen_pos` sign-extend explicitly now. The
lesson generalises: **widening an arithmetic path exposes sign bugs that the
narrower path silently absorbed.**

---

## 6. Cost

| | |
|---|---|
| RAM | **16 bytes** of zero page — `PRODUCTION_MEMORY_MAP.md` §2d |
| Per frame | `camera_update` + `camera_commit`, main thread, no PPU access |
| The modulo-480 reduction | a loop of at most nine subtractions, once per frame |
| VRAM | none. The camera itself queues nothing; `stream.s` does |

The camera does **not** scale with map size: `cam_max` is two 16-bit values
whatever the map.
