# Map streaming

How one tile line at a time is decoded and pushed into VRAM as the camera
moves, and what movement speeds that can sustain.

**Authority:** Assignment 007 §9, §10, §12, §13. **Source:**
`src/world/stream.s`. Read `NAMETABLE_MANAGEMENT.md` for the ring mapping and
`ATTRIBUTE_STREAMING.md` for the palette half of the job.

---

## 1. The shape of the thing

Crossing a tile boundary makes exactly one line of VRAM stale. The streamer
detects the crossing, decodes that one line from the map in PRG ROM, and queues
it for the NMI to transfer.

**Nothing is decompressed into RAM.** Assignment 005 §9 required that a large
map not be decoded into the 2 KiB of internal RAM, and this is structurally
true rather than true by luck: the working set is **one row or one column**,
exactly as in M1-B. A map ten times larger costs the same RAM.

Resource decoding and queue preparation both happen on the **main thread**.
§10 asks for that, and the NMI only copies bytes it was handed —
`CLAUDE.md` invariant 3 and 4 depend on it.

---

## 2. The cursors are compared, not counted

`str_col` and `str_row` hold the camera's tile position **as of the last
satisfied crossing**. Each frame the current position is compared against them.

This is what makes streaming **idempotent**: a frame that does no work leaves
the cursor behind and the next frame catches up, rather than a line being lost.
A counter would have to be right every frame; a comparison only has to be right
eventually.

It is also what makes a map change safe — resetting the cursors invalidates any
obsolete request, with no queue to drain.

**At most one line per FRAME — not one per axis.** At one pixel per frame a
crossing happens every eighth frame, so there is never more than one line
pending per axis, and §12 forbids unbounded backlogs.

That distinction is not pedantry; it was a defect. The first implementation
tested both axes every frame and serviced both if both had crossed. Measured, a
frame that streamed a column *and* a row needed **84 + 48 = 132 queue bytes**
against an 84-byte budget and about **30,000 cycles** of main-thread work
against the **29,780** a frame has. It overran the frame and had updates
refused — and a refused attribute update is permanent, because `attr_mirror`
has already recorded it as sent.

**It happens without diagonal movement**, which this engine does not have. A
direction change can leave one axis' crossing still pending when the other axis
crosses. It is rare — 2 frames in 3,000 of reversal-heavy travel — which is
precisely why reasoning about it was not good enough. An earlier draft of this
document asserted that the absence of diagonal movement made the combination
impossible and called that "load-bearing". It was wrong.

A column crossing now returns immediately without testing the vertical axis.
Deferring costs one frame of latency and nothing else, for the same reason the
cursors work at all: they are compared, not counted.

---

## 3. A column and a row do not cost the same

| | Column | Row |
|---|---|---|
| Tile bytes | **31** | 32 |
| Why 31 and not 30 | a non-zero fine Y scroll exposes a partial 31st row | — |
| Queue commands for tiles | **1 or 2** — a column straddling the nametable boundary at row 30, or the ring wrap at row 60, is cut in two | **1** — a row never straddles |
| VRAM increment | **+32** (`PPUCTRL` bit 2), so one address setup serves the whole run | +1 |
| Attribute bytes | **8 or 9**, each needing its own command — 5 queue bytes apiece | 8, **contiguous**, so one 12-byte command |
| Worst-case queue occupancy | **84 bytes** | **48 bytes** |
| Map reads | **one row-table lookup per tile row** — the map format is row-indexed | one lookup |

The asymmetry is almost entirely in the attributes, and it is the reason the
production VRAM budget is what it is — `PRODUCTION_FRAME_TIMING.md` §4.3.

Without the `+32` increment a column would need 31 address setups. That bit
matters far more than the byte count does.

### The decode cache

A column of 31 tile rows is only 16 **metatile** rows: each metatile supplies a
top tile and a bottom tile. `str_mtrow`/`str_mtidx`/`str_mtpal` cache the
metatile lookup across the two rows it serves, and capture the palette at the
same time, so the attribute pass that follows performs **no map reads at all**.

---

## 4. The budget, and what happens when it is reached

Every append goes through **`stream_queue_bytes`**, which refuses any command
that would carry `ppubuf_len` past `Q_BUDGET_WORLD` (84).

A refused command is refused **whole**, never truncated, and counted in
`str_overflow`. §12 requires queue exhaustion be deterministic *and*
instrumented; the deterministic handling is that the update is **dropped and
recorded**, never partially applied.

**A non-zero `str_overflow` is a defect, not a slow frame.** A dropped tile or
attribute byte leaves stale content that the next crossing in the same
direction will not repair — and for attributes `attr_mirror` has already
recorded the value as sent, so skip-if-unchanged actively declines to repair it.
The stability run asserts the count stays zero.

Full derivation, measurement and enforcement tests:
`PRODUCTION_FRAME_TIMING.md` §4.

### Two ways a refusal used to become permanent

Both found by the stability run, and both now prevented rather than merely
counted.

1. **A frame that serviced both axes** needed 132 bytes against 84. §2.
2. **A frame that followed a missed deadline.** The NMI gates `queue_flush` on
   `nmi_ready`, so a frame whose main-thread work overran leaves its line
   sitting in the queue. The next crossing appended on top of it and was
   refused. `stream_update` now returns immediately if `ppubuf_len` is
   non-zero, which turns a one-frame timing hiccup into a one-frame streaming
   delay instead of permanent corruption.

The pattern worth keeping: **the budget gate counting a refusal is not the same
as handling it.** Counting told us it happened; it took the stability run to
show that what happened was unrecoverable.

Both are regression-tested by **`EmulatedStreamingScheduler`**, which forces
each condition deliberately rather than waiting for it, and each occurs only a
couple of times in a thousand frames. They were found by
**`EmulatedWorldStability`** — ten emulated minutes of reversal-heavy travel,
which is the only test long enough to reach them.

---

## 5. What movement speeds this sustains

**One tile line per 8 pixels of travel** is the architecture's rate. What that
demands per frame depends entirely on the speed:

| px/frame | A line every | Lines/frame | Qualified? |
|--:|--:|--:|---|
| **1** | 8 frames | 0.125 | **yes — the default, and the only one measured** |
| 2 | 4 frames | 0.25 | not qualified |
| 4 | 2 frames | 0.5 | not qualified |
| 8 | 1 frame | 1.0 | not qualified |

`world.inc` documents all four as supported *movement* configurations, and
Assignment 006-A set the default to 1 px/frame after playtesting. **Only
1 px/frame has been streaming-qualified.** §5 forbids silently claiming
compatibility with configurations the streaming cannot sustain, so this table
says so plainly.

The faster configurations are not obviously unaffordable — one column is 84
queue bytes against a 100-byte ceiling, so even 8 px/frame is arithmetically
within one vertical blank. But **arithmetic is not a measurement**, and at
8 px/frame every frame would carry a worst-case line with no frame left over to
absorb a scene load or a future animation. Qualifying them is work that has not
been done.

Diagonal movement does not exist — the player moves on one axis at a time — but
that alone does **not** stop a column and a row streaming in the same frame; see
§2. The streamer enforces one line per frame explicitly.

---

## 6. Instrumentation

| Counter | Meaning |
|---|---|
| `str_cols`, `str_rows` | tile columns and rows streamed |
| `str_attrs` | attribute bytes queued |
| `str_skipped` | attribute writes dropped as already correct |
| `str_overflow` | updates the budget refused. **Must be zero** |
| `str_qpeak` | queue high-water mark, recorded by the main thread |

`str_qpeak` exists because `ppubuf_len` cannot be sampled from outside: a frame
boundary is exactly where the NMI has just flushed the queue, so it always reads
zero.

---

## 7. Defects found here, and what they have in common

* **The crossing detector kept the camera's tile position in `tmp6`/`tmp7`**,
  which `stream_attr_quadrants` clobbers — so every column crossing also looked
  like a row crossing and a spurious row was streamed. Scratch is caller-owned
  (`CLAUDE.md` §3); state that must survive a call is not scratch. Hence the
  dedicated `cam_tcol`/`cam_trow`.
* **`str_vcol` was never set on the column path** (only `cnt1` was), so every
  attribute write targeted whatever column a previous *row* stream had left
  behind. Skip-if-unchanged then reported them as redundant, which made the bug
  look like an optimisation working.
* **Scene prep wrote world row `r0 + i` at physical row `i`** instead of
  `(r0 + i) mod 60` — correct only when `r0` is a multiple of 60. Invisible,
  because terrain shifted by a few rows still looks like terrain.
* **`stream_row_attrs` shared a borrow** with a preceding subtraction instead of
  doing its own `sec`.

Every one of these was found by **measurement against the compiled map**, not
by reading the code, and three of the four were actively disguised by a
correctness mechanism — the skip-if-unchanged check, or the plausibility of
shifted terrain. That is the argument for the displayed-region oracle in
`EmulatedWorldAttributePalettes` existing at all.
