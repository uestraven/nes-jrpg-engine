# Nametable management

How 2 KiB of nametable RAM is made to hold a window onto a map of any size,
and the two different wrap moduli that makes necessary.

**Authority:** Assignment 007 §11. **Decision record:** `docs/decisions/0003`.
Read `BANKING_CONTRACT.md` for the mirroring register and
`METATILE_FORMAT.md` for what an attribute byte is.

---

## 1. The arrangement, and why it is not a preference

`$A000 = $01` — **horizontal mirroring**, which stacks the two physical
nametables vertically and gives a **32 × 60 tile** virtual map.

From <https://www.nesdev.org/wiki/Mirroring> (read 2026-12-07):

> "A vertical arrangement of the nametables results in **horizontal
> mirroring**, which makes a **32x60 tilemap**. … This is most commonly used
> for games which only scroll vertically **or in all directions**."

The alternative, vertical mirroring, gives 64 × 30 — horizontal margin and no
vertical. Either way the screen (32 × 30) consumes the whole of one axis, so in
that axis the tile line that must be rewritten for the incoming edge **is the
same memory** as the line still displayed at the outgoing edge.

The choice between them is forced by where the hardware can hide that write.
PPUMASK bit 1 hides the leftmost 8 pixels of the background and **there is no
equivalent for the top, bottom or right edge**. So the seam must be horizontal,
so the nametables must be stacked. `0003` §2 gives the full derivation.

---

## 2. The two wrap moduli

This is the part that catches people, and it is the reason the virtual map is
60 rows and not 64.

| Axis | Wraps at | Toggles | Effect under horizontal mirroring |
|---|--:|---|---|
| Coarse X | **31** | address bit 10 | **ignored** — the wrap stays inside the same physical nametable. *This is the aliasing.* |
| Coarse Y | **29** | address bit 11 | **selects the other physical nametable** — the wrap is seamless |

The `29` is from <https://www.nesdev.org/wiki/PPU_scrolling> (read 2026-12-07):
the Y increment resets coarse Y and toggles the vertical nametable bit **at
29**. At 31 it wraps without toggling, and rows 30–31 address the attribute
table rather than tiles.

**A nametable has 30 usable tile rows, not 32.** Hence 60 rows across two, not
64.

---

## 3. The ring mapping

VRAM is treated as a ring buffer in **both** axes, with different moduli:

```
vcol      = world_tile_x mod 32
vrow      = world_tile_y mod 60
nametable = (vrow < 30) ? $2000 : $2800
address   = nametable + (vrow mod 30) * 32 + vcol
```

`stream_tile_addr` is the only place this conversion happens.

**World, camera, logical nametable address and physical nametable memory are
four different things**, and Assignment 007 §6 warns against conflating them.
`CAMERA_SYSTEM.md` §1 lists all four.

### Attributes follow the same mapping

```
index = (vrow < 30 ? 0 : 64) + (vrow mod 30) / 4 * 8 + vcol / 4
field = ((vrow mod 4) / 2) * 2 + ((vcol mod 4) / 2)
```

`attr_index` computes the index; `attr_shift` the field. Since 60 is even, a
world tile row and its vrow have the same parity, so **metatile boundaries
coincide with attribute quadrant boundaries**. That is what makes the palette
mapping a one-bit question rather than a remapping — and getting the one bit
wrong is the defect `ATTRIBUTE_STREAMING.md` §3a records.

---

## 4. Physical nametable selection, per frame

The virtual map is 480 pixels tall and `PPUSCROLL` expresses only 0–239. The
ninth bit of the Y scroll is **`PPUCTRL` bit 1**:

```
cam_y mod 480 <  240  ->  scroll_y = that,       PPUCTRL bit 1 = 0
cam_y mod 480 >= 240  ->  scroll_y = that - 240, PPUCTRL bit 1 = 1
```

`camera_commit` does this once per frame. Values of 240–255 in `PPUSCROLL` are
not a legal Y scroll — the reference notes they read as negative — and the
subtraction above never produces one.

**The horizontal select is not touched.** Coarse X wrapping toggles address bit
10, which this mirroring ignores, so there is no second nametable to select
horizontally and `cam_x mod 256` is the whole scroll. The high byte of `cam_x`
is expressed by *which columns hold what*, not by a register.

Verified by `test_palettes_stay_correct_across_the_nametable_row_boundary` and
by the stability run, which crosses the boundary and the row-59 wrap repeatedly.

---

## 5. Scene preparation

A scene load fills **both** physical nametables — 60 tile rows and both
attribute tables — in forced blank, because rendering must be off to write that
much. It takes about 15–24 frames.

Two things follow.

**It must use the ring mapping, not a linear fill.** The first version wrote
world row `r0 + i` at physical row `i`, which is only correct when `r0` is a
multiple of 60. It was invisible in testing because terrain shifted by a few
rows still looks like terrain; it was caught by the displayed-region oracle.

**No fixed frame count can wait for it.** `support.WorldSession.wait_ready`
waits on the ROM's own `demo_redraw` and on OAM slot 0 ceasing to be parked.
M1-B's load took about three frames and M1-C's takes five times that; 33
route-based tests silently began pressing buttons before the scene existed and
failed in a way that looked like a movement regression.

---

## 6. What this costs and forbids

| | |
|---|---|
| Permanent cost | **8 pixels of the left edge** show the backdrop colour. Visible playfield 248 × 240 |
| Residual artifact | one attribute quadrant at the left edge during some scroll phases — `ATTRIBUTE_STREAMING.md` |
| Vertical margin | **30 tile rows**, and it is real: vertical scrolling has no seam |
| Horizontal margin | **none**. Anything later wanting horizontal off-screen margin has none to take |
| Forbidden | four-screen mirroring (needs cartridge RAM the hardware contract excludes); switching mirroring with travel direction (reinterprets both nametables' contents, scrambling the picture on every turn) |

A world is at most **255 metatiles per axis**, from the map format's byte-wide
dimensions — unchanged by any of this.
