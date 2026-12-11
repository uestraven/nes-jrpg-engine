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

## After the correction

| file | what |
|---|---|
| `corrected-at-clamp.png` | the clamp on the corrected ROM `2e14dbc3…` |
| `corrected-at-ne-corner.png` | the north-east corner, both axes clamped |
| `zoom-corrected-6x.png` | x 0–39 of the corrected clamp frame, 6× |

**Before and after, at screen x 8–15:**

| | x 0–7 | **x 8–15** | x 16–31 |
|---|---|---|---|
| `zoom-before-6x.png` (approach) | black (mask) | correct blue | correct blue |
| **`zoom-clamped-6x.png` (defect)** | black | **green with orange flecks** | correct blue |
| **`zoom-corrected-6x.png` (fixed)** | black | **correct blue water** | correct blue |

Full analysis: `docs/milestones/M1EA_INVESTIGATION.md`; the correction and its
measurements are in `M1EA_REPORT.md`.
