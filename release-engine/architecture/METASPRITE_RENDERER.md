# The metasprite renderer

Composing 16 × 16 metasprites into the OAM shadow buffer. M1-B.

`src/world/metasprite.s`. Engine-owned: nothing in it knows what a sprite
depicts, how many there will be, or that the thing being drawn is a player.

---

## 1. What this adds, and what it reuses

The OAM shadow page at `$0200` and the OAM DMA in the NMI handler are the
accepted M0 foundation, **unchanged**. `src/runtime/frame.s` performs the DMA
when `oam_dirty` is set; `$4014` takes a page number, which is why
`oam_buffer` is page aligned. Assignment 006 asks the metasprite renderer to use
the existing mechanism, and the only new thing here is what fills the buffer.

| | |
|---|---|
| Reused unchanged | the page-aligned shadow, `oam_dirty`, the DMA, its position first in the NMI, `ppu_clear_oam` |
| New | `ms_begin`, `ms_draw_16x16`, `ms_end`, `ms_load_sprite_palette`, and one byte of state (`ms_count`) |

---

## 2. Why 16 × 16 is four sprites and not two

The PPU can draw 8 × 16 sprites, which would make a 16 × 16 character two OAM
entries instead of four. It is not used, because **it is a global mode bit** —
`PPUCTRL` bit 5 makes *every* sprite on screen 8 × 16. Choosing it for the
player would constrain every later sprite in the game to the same shape.

Four 8 × 8 sprites per character is the conventional answer, it keeps the mode
bit free, and the cost is two extra OAM entries out of 64.

---

## 3. The interface

```
ms_begin              park every sprite, reset the write cursor
ms_draw_16x16         place one metasprite:
                        tmp0 = screen X of the left edge
                        tmp1 = TRUE screen Y of the top edge
                        tmp2 = first native tile index of the frame
                        tmp3 = OAM attribute byte
                      returns carry clear if placed
ms_end                set oam_dirty; the NMI does the DMA
ms_load_sprite_palette   write $3F10-$3F13. FORCED BLANK ONLY
```

`ms_begin` parks all 64 Y bytes at `$FF` every frame. That is 64 stores, and it
makes a forgotten sprite impossible. The alternative — tracking how many were
used last frame and clearing the difference — is a bug waiting for the first
frame that draws fewer sprites than the last.

**Draw order is priority.** Sprite 0 has the highest priority and is the last
to be dropped by the per-scanline limit, so `ms_begin` resets the cursor to
slot 0 and the first caller gets it. The player is drawn first on purpose.

A metasprite needing four slots when fewer than four remain is refused whole.
Half a character is harder to diagnose than no character.

---

## 4. The hardware facts this rests on

All from <https://www.nesdev.org/wiki/PPU_OAM>, read 2026-12-06, quoted rather
than paraphrased because getting any of them wrong produces a defect that looks
like an art problem.

### The Y coordinate is off by one

> "Sprite data is delayed by one scanline; you must subtract 1 from the
> sprite's Y coordinate before writing it here."

Every routine here takes a **true** screen Y and subtracts the one in a single
place, so no caller has to remember it.

### Which values hide a sprite

> "Hide a sprite by moving it down offscreen, by writing any values between
> #$EF-#$FF here."

So an OAM Y of 239 or more is invisible, and the first **true** Y that cannot
be shown is 240. That is the threshold the code uses.

**This was wrong in the first version of the file**, which refused any quadrant
whose true Y was 232 or more. A sprite at true Y 232 covers scanlines 233–240,
of which 233–239 are displayed — so the bottom half of a character standing on
the last metatile row of the viewport was silently dropped. It was caught by
the stability run reporting 2 live sprites where 4 were expected, not by
looking at the screen. `test_the_whole_metasprite_survives_on_the_bottom_viewport_row`
now pins it.

### The right edge

> X values of `$F9-$FF` are "past the right edge of the screen, thus
> invisible."

So X ≥ 249 is refused — matching the hardware exactly rather than guessing. The
page **does not describe wrapping in either axis**, and nothing here relies on
any; an earlier comment in this file claimed a wrap and was wrong about it.

### The top edge cannot be reached

> "it is impossible to place a sprite partially off the top of the screen"

and, for the left:

> "It is not possible to have a sprite partially visible on the left edge."

The first has a consequence that bites immediately. A true Y of **0** has no
representation: 0 − 1 is `$FF`, which hides the sprite. A player standing on
the top metatile row of the viewport is at screen Y 0.

The engine **clamps to OAM Y 0**, drawing the quadrant on scanlines 1–8: one
pixel low, and visible. Dropping it was the first behaviour, and the
character's head vanished at the top of the screen. A one-pixel error at the
screen edge is the better of the two, and the hardware leaves no third option.
`test_the_top_viewport_row_is_drawn_one_pixel_low_not_dropped` asserts the
clamp, including the exact OAM Y values `[0, 0, 7, 7]`.

### The per-scanline limit

The page describes "32 bytes (enough for 8 sprites) of secondary OAM" feeding
"eight internal sprite output units", which is where the limit comes from. It
does **not** itself state the drop behaviour — it links to a separate
sprite-overflow article, which was not read, so no claim is made here about
exactly what the PPU does with the ninth sprite beyond that it is not drawn.
The M0 graphics diagnostic demonstrates the resulting flicker deliberately.

A 16 × 16 metasprite is **two** sprites on any scanline it covers, so M1-B's
single player uses 2 of the 8. `test_the_player_stays_within_two_sprites_per_scanline`
counts it from real OAM.

**Nothing here flickers, rotates or reorders sprites to evade the limit.** With
one entity there is nothing to evade, and a mechanism built now for a crowd
that does not exist is the speculative work the project's rules forbid. §6 of
`PLAYER_ENTITY.md` says when it becomes necessary: four entities on one row.

---

## 5. Clipping, quadrant by quadrant

Each of the four quadrants is tested independently and dropped if it cannot be
shown. The PPU does no clipping and the 6502 does no bounds checking, so
without this a metasprite near an edge would place a sprite at a wrapped
coordinate.

The result is that a character can stand on any metatile of the viewport,
including all four edges, and look right. `test_the_whole_metasprite_survives_on_the_other_three_edges`
walks into each edge and asserts all four quadrants survive;
`test_no_sprite_is_ever_placed_at_a_hidden_y_while_on_screen` asserts the
inverse — a quadrant that is written must be visible, never written at a Y the
hardware hides while still consuming a slot.

---

## 6. The sprite palette

`ms_load_sprite_palette` writes `$3F10-$3F13`: sprite palette 0, four entries.

**Forced blank only**, like `world_load_palettes`. Sixteen bytes would fit a
vertical blank easily, but a palette write during rendering shows as a coloured
stripe, and the engine's rule is that the main thread never writes a PPU
register while rendering is enabled (invariant 4).

The other three sprite palettes are deliberately left alone. M1-B draws one
entity with one palette; writing palettes nothing uses would be speculative.

Entry 0 is written as `$0F` to match the background backdrop. It is never
*drawn* — sprite colour 0 is transparency, not a colour — but the PPU reads the
byte, and `$3F10` mirrors the backdrop at `$3F00` on real hardware, so the two
can never disagree.

---

## 7. The sprite pattern table

Sprites come from PPU `$1000-$1FFF`, selected by `PPUCTRL` bit 3
(`PPUCTRL_SPRTBL_1000`), which the demonstration sets in `load_scene`. The
background stays at `$0000` and is unaffected — the bit selects the sprite
table only. Without it the player would be drawn from background tiles and
appear as fragments of scenery.

`$1000-$1FFF` is filled from MMC3 registers R2–R5, 1 KiB each.
`world_configure_banks` sets R2 to `SPR_CHR_UNIT` (CHR unit 4, generated by the
asset pipeline) and R3–R5 to the following units.

R3–R5 are written even though no M1-B sprite uses them: the mapper is
write-only and powers up indeterminate, so leaving them unwritten means the
shadow in `mmc3_banks` does not describe the hardware — and a later sprite set
that spilled past 1 KiB would read from wherever the console happened to start.

---

## 8. Cost

| | |
|---|---|
| OAM DMA | 1 per frame, 513 or 514 CPU cycles, **about 23% of the 2,273-cycle vertical blank** |
| Position in the vertical blank | first, before any queued VRAM write — the M0 frame handler's ordering, unchanged |
| VRAM bytes per frame | 0. OAM DMA is `$4014`, not `$2007`, and does not count against the 96-byte queue budget |
| Sprite palette, per scene load | 4 bytes, in forced blank |

The jump in the raw per-frame PPU write count from about 4 to about 261 is the
instrumentation seeing OAM DMA as 256 writes to `$2004`. It is reported
separately from VRAM traffic in `PRODUCTION_FRAME_TIMING.md` rather than summed,
because the two compete for the vertical blank in completely different ways.
