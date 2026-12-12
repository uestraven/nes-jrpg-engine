# M2-D context-sensitive battle interface — review

**Assignment 020-E §11.** The Executive interface review gate. The full
milestone qualification is deliberately **not** run and `release-m2d/` is
deliberately **not** regenerated — §13 defers both until this revision is
approved.

| | |
|---|---|
| source revision | `3a607fb0470e88d6dd163ace6415365204e8e000` |
| | **WITH UNCOMMITTED CHANGES** |
| ROM SHA-256 | `76f9d9fbc13428aab8429fe02108d6c1d23b5d35f2a642efdee10782ce708ba3` |
| captures | frames the independent emulator rendered during the authentic `world-battle` item |
| scaling | integer nearest-neighbour — 3x full frames, 4x close-ups |

---

## Controller instructions

### Reaching the battle scene

| Input | Effect |
|---|---|
| **SELECT held + A** in exploration | enter the battle scene |
| **START** | leave it |

### The command menu

| Input | Effect |
|---|---|
| **UP / DOWN** | move the cursor; wraps both ways |
| **LEFT / RIGHT** | **change the acting party member** — the demonstration controller of §7. It steps through OCCUPIED slots only |
| **A** | choose |
| **SELECT** | change the battlefield environment |
| **B held + SELECT** | change the enemy formation |

### Choosing a target

| Input | Effect |
|---|---|
| **LEFT / RIGHT / UP / DOWN** | move between targets |
| **A** | commit — plays the demonstration animation |
| **B** | cancel back to whichever list this came from |

### Which abilities aim where

`ATTACK` targets one enemy. `MAGIC` and `SKILL` open the ability list, and in
it **FLAME and FROST aim at the enemies while MEND and WARD aim at the
party** — that is how ally targeting is reachable by hand. **SELECT** in the
ability list toggles **all-target**. Nothing is executed: §12 excludes every
mechanic.

---

## §4 — one cursor system, and only ever one cursor

| phase | acting member | the only visible cursor |
|---|---|---|
| command selection | ready position | the selected command |
| ability selection | ready position | the selected ability |
| single-enemy targeting | ready position | a pointer at that enemy |
| single-ally targeting | ready position | a pointer at that member |
| all-enemy / all-ally | ready position | a pointer at each eligible target |
| action animation | animation-controlled | **none** |

The menu column **is** whichever list the phase is choosing from: entering the
ability list replaces the command labels in place, and the command cursor is
not merely hidden but absent, because every row is rewritten from `bt_phase`,
`bt_cmd` and `bt_sub` alone. A stale marker is unrepresentable.

The old active-character arrow is **gone** (§4.1) and so is the circular
reticle (§5).

## §5 — the cursor artwork

**One 8 × 8 sprite**, a solid arrowhead, original work. It points **left** by
default — the enemies are on the left — and sits off the enemy's **right**
edge, between it and the party, never behind or underneath the artwork. For an
ally the same tile is drawn **mirrored** (OAM attribute bit 6) off the
member's left edge. One tile serves both directions.

> **On contrast.** The fill is `$27` over a **closed black outline**. The
> first version outlined only the trailing diagonal and was hard to pick out
> beside a grub, because MEADOW's enemy body is `$28` and the fill is `$27` —
> adjacent NES entries that read as one orange at 8 × 8. There is no brighter
> option: all four sprite palettes are `0F <body> 27 0F`, entry 3 is black in
> every one and all four character sheets use it for their outlines, so
> widening the shape and closing the outline was the only lever.

## 020-E.1 §2 — the active character, by NAME HIGHLIGHT

The acting member's name in the status panel is **yellow**; every other name
and every figure stays white. It transfers the moment you press LEFT or RIGHT.

> **It is a second glyph set, not a palette change, and the hardware decided
> that.** An attribute quadrant is **two tile rows** and the member rows are
> 24–27, so quadrant 24–25 covers ROWAN *and* SABLE — recolouring one name by
> palette would recolour the one below it, which §2 forbids. So the highlight
> is the same shapes at a different colour **index**: 63 glyphs at tiles
> 191–253, inside R1's existing window with two tiles spare. **No attribute
> byte moves.** The UI palette's entry 2 was unused — the frame tiles draw in
> indices 0 and 1 only — so nothing that existed changes appearance.

The 8-pixel ready position is kept as a **secondary** cue. If you meant that
cancelled too, it is a two-line change.

## 020-E.1 §3 — single/all switching inside the cursor

**SELECT** toggles between one target and all eligible targets *without
leaving target selection*. Toggling back lands on the same target you were on.
`ATTACK` is always single-target, and `WARD` is declared single-target-only so
SELECT does nothing there.

## 020-E.2 §2 — the brown graphic is gone

It was the Resonance demonstration mark, and it had three faults at once: it
never expired, it appeared on an unrelated enemy even for ally actions, and
its colour was a dark olive. **020-E.2 removed it from ordinary playback
entirely** — a mark nothing earns cannot be read. The artwork and the
rendering capability are preserved for the functional implementation; nothing
in M2-D sets it.

## §6 — the acting character

The acting member stands **eight pixels toward the enemies**. It is a
presentation offset: `bt_party_x` is never written, so the front/back row
assignment is untouched and the offset applies equally to either row. The
`closeup-ready-position` capture shows ROWAN and BRIAR, both front row, with
only the acting one displaced.

> **§6.2, the status-panel highlight: NOT DONE, and the reason is the
> hardware.** The four member rows are tile rows 24–27 and an attribute
> quadrant is **two tile rows**, so quadrant 24–25 covers ROWAN *and* SABLE
> and quadrant 26–27 covers BRIAR *and* WREN. Highlighting one member by
> palette would recolour its neighbour — precisely the palette-quadrant
> artifact §6.2 says not to introduce — and §6.2 forbids another arrow beside
> the name. So it is omitted and recorded as a limitation, which is what §6.2
> asks for when clean highlighting is not possible.

---

## The measured figures

```
  battle battle: 241 authored background tiles, 24 shared terrain + interface, 353 composited patterns, in 3 background CHR banks (6144 bytes of CHR)
    bg bank 0: CHR units 14-15, 122 of 128 tiles (95.3%), 1952 of 2048 bytes -- MEADOW/FOUR GRUBS, MEADOW/MIXED, MEADOW/THE WARDEN
    bg bank 1: CHR units 20-21, 109 of 128 tiles (85.2%), 1744 of 2048 bytes -- MEADOW/COLOSSUS, CAVERN/FOUR GRUBS, CAVERN/COLOSSUS
    bg bank 2: CHR units 22-23, 118 of 128 tiles (92.2%), 1888 of 2048 bytes -- CAVERN/MIXED, CAVERN/THE WARDEN
    enemy GRUB: 32x32 px (4x4 tiles), palette 2, cells 16 = 0 opaque + 14 partial + 2 CLEAR, artwork bounds 30x24 px at (1,7), 45% ink, class small
    enemy CRAWLER: 48x48 px (6x6 tiles), palette 2, cells 36 = 2 opaque + 29 partial + 5 CLEAR, artwork bounds 45x40 px at (3,7), 49% ink, class medium
    enemy WARDEN: 64x64 px (8x8 tiles), palette 2, cells 64 = 7 opaque + 49 partial + 8 CLEAR, artwork bounds 64x63 px at (0,0), 62% ink, class large
    enemy COLOSSUS: 80x80 px (10x10 tiles), palette 2, cells 100 = 40 opaque + 50 partial + 10 CLEAR, artwork bounds 80x79 px at (0,0), 72% ink, class major
      COLOSSUS    COLOSSUS  80x80 at tile (2,6) = px (16,48)
    environment MEADOW: palette 1 on tile rows 0-5, palette 2 on tile rows 6-17
    environment CAVERN: palette 1 on tile rows 0-5, palette 2 on tile rows 6-17
```

---

## The captures

### command-rowan

COMMAND SELECTION, ROWAN acting -- the cursor is on the command and ROWAN stands in its READY POSITION, eight pixels toward the enemies. There is no arrow beside it: the displacement IS the cue.

* native — `command-rowan.png`
* 3x — `command-rowan-x3.png`

### command-sable

SABLE acting -- the BACK row, so the ready position is 200 - 8 and the row cue is preserved.

* native — `command-sable.png`
* 3x — `command-sable-x3.png`

### command-briar

BRIAR acting -- front row.

* native — `command-briar.png`
* 3x — `command-briar-x3.png`

### command-wren

WREN acting -- back row.

* native — `command-wren.png`
* 3x — `command-wren-x3.png`

### ability

ABILITY SELECTION. The command list has been REPLACED by the ability list in the same column and the cursor is in it; there is no second cursor anywhere.

* native — `ability.png`
* 3x — `ability-x3.png`

### target-small

SINGLE-ENEMY TARGETING, a 32x32 grub. The menu cursor is GONE and the pointer sits off the enemy's RIGHT edge, pointing left at it -- never behind or underneath the artwork.

* native — `target-small.png`
* 3x — `target-small-x3.png`

### target-warden

the 64x64 WARDEN targeted.

* native — `target-warden.png`
* 3x — `target-warden-x3.png`

### target-colossus

the 80x80 COLOSSUS targeted.

* native — `target-colossus.png`
* 3x — `target-colossus-x3.png`

### target-ally

ALLY TARGETING. The same artwork MIRRORED, sitting off the member's left edge and pointing right at it.

* native — `target-ally.png`
* 3x — `target-ally-x3.png`

### all-enemy

ALL-ENEMY targeting -- one pointer per eligible enemy, no menu cursor.

* native — `all-enemy.png`
* 3x — `all-enemy-x3.png`

### all-ally

ALL-ALLY targeting, reached with SELECT from INSIDE target selection -- 020-E.1 §3. One pointer per occupied party slot.

* native — `all-ally.png`
* 3x — `all-ally-x3.png`

### single-again

SELECT again returns to single-target, on the SAME enemy the cursor was on before the toggle -- §3's restoration, at zero extra RAM.

* native — `single-again.png`
* 3x — `single-again-x3.png`

### single-only

WARD, an ability declared SINGLE-TARGET ONLY. SELECT does nothing and one pointer remains -- §3's "only allow toggling for abilities that support it".

* native — `single-only.png`
* 3x — `single-only-x3.png`

### animation

ACTION ANIMATION. NO selection cursor of any kind: the menu column carries none and no pointer is on the battlefield.

* native — `animation.png`
* 3x — `animation-x3.png`

### restored

CURSOR RESTORED after the animation, on the command it was left on.

* native — `restored.png`
* 3x — `restored-x3.png`

### meadow-grubs

FOUR GRUBS in MEADOW -- 020-D's compositing, unchanged.

* native — `meadow-grubs.png`
* 3x — `meadow-grubs-x3.png`

### meadow-mixed

MIXED in MEADOW.

* native — `meadow-mixed.png`
* 3x — `meadow-mixed-x3.png`

### meadow-warden

THE WARDEN in MEADOW.

* native — `meadow-warden.png`
* 3x — `meadow-warden-x3.png`

### meadow-colossus

COLOSSUS in MEADOW.

* native — `meadow-colossus.png`
* 3x — `meadow-colossus-x3.png`

### cavern-grubs

FOUR GRUBS in CAVERN.

* native — `cavern-grubs.png`
* 3x — `cavern-grubs-x3.png`

### cavern-mixed

MIXED in CAVERN.

* native — `cavern-mixed.png`
* 3x — `cavern-mixed-x3.png`

### cavern-warden

THE WARDEN in CAVERN.

* native — `cavern-warden.png`
* 3x — `cavern-warden-x3.png`

### cavern-colossus

COLOSSUS in CAVERN.

* native — `cavern-colossus.png`
* 3x — `cavern-colossus-x3.png`

### menu

the command menu, HP and MP right-aligned.

* native — `menu.png`
* 3x — `menu-x3.png`

### returned

the exploration frame after returning.

* native — `returned.png`
* 3x — `returned-x3.png`


## Close-ups

### cursor-enemy

the pointer at a grub's right edge. A closed black outline separates it from the grass AND from the enemy -- MEADOW's enemy body is $28 and the pointer's fill is $27, adjacent NES entries that read as one orange without it.

* 4x — `closeup-cursor-enemy.png`

### cursor-ally

the same tile MIRRORED beside a party member, pointing right.

* 4x — `closeup-cursor-ally.png`

### name-highlight

020-E.1 §2's ACTIVE-CHARACTER NAME HIGHLIGHT. SABLE is acting and its name is yellow; ROWAN directly above it is unaffected, which is the point -- an attribute quadrant is TWO tile rows, so a palette change could never highlight one name alone. This is a different colour INDEX in the same palette, so no attribute byte moves. HP and MP stay in their standard colour.

* 4x — `closeup-name-highlight.png`

### ready-position

the acting member's READY POSITION. ROWAN and BRIAR are both FRONT row, assigned the same column -- and ROWAN, which is acting, stands eight pixels left of it while BRIAR does not. That displacement is the whole of the active-character cue; §4.1 removed the arrow.

* 4x — `closeup-ready-position.png`

### texture-meadow

020-D's compositing, unchanged: the grass stipple runs through the creature's bounding box.

* 4x — `closeup-texture-meadow.png`

### texture-cavern

the same over stone.

* 4x — `closeup-texture-cavern.png`


---

## Known limitations

1. **No status-panel highlight** — the attribute-quadrant reason above.
2. **No turn order.** The acting member is chosen with LEFT/RIGHT because
   M2-D has nothing to derive one from; §12 excludes initiative and turns.
3. **Nothing is executed.** Every command reports what it would do.
4. **Four-digit HP and MP**, with the compiler refusing an authored maximum
   over 9999 — carried over from 020-D.
5. **The `major` 65–80 px enemy class is `subject to qualification`**, not
   approved.
6. **The artwork is provisional.**
7. **The full qualification suite has not been run and `release-m2d/` has not
   been regenerated** — §13 defers both.
