# M1-E-A — eastern camera-clamp palette defect: authentic evidence

Assignment 014-A §3 and §8. Captured by
`tools/container/harness/experiment_clamp_attr.lua` in **authentic** mode on
Candidate B (`7c454eb2…`); the defect is identical on all five builds,
including the accepted M1-D.5 ROM `e21ebecf…`.

| file | what |
|---|---|
| `clamp-before-240.png` | the approach, `cam_shown_x = 240` — left edge correct |
| `clamp-at-256.png` | the frame the camera reaches its eastern clamp |
| `clamp-stationary.png` | 30 frames after input stopped — the defect persists |
| `zoom-before-6x.png` | x 0–39 of the approach frame, 6× |
| `zoom-clamped-6x.png` | x 0–39 of the stationary frame, 6× |

**What to look at.** In `zoom-clamped-6x.png` the first 8 screen pixels are
black — that is the permanent background mask and is correct. The next
**8 pixels (screen x 8–15) are bright green with orange flecks**: the water
tile pattern rendered through the **grass** palette. x 16 onward is correct
blue. In `zoom-before-6x.png` the same strip is correct blue.

**The pattern is right and the colours are wrong**, which is why the tile
oracle reports zero mismatches and the attribute oracle reports 26.

Full analysis: `docs/milestones/M1EA_INVESTIGATION.md`.
