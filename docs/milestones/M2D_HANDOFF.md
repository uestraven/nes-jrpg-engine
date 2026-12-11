# M2-D handoff

**What the next assignment needs to know about the battle scene, and what it
must not assume.** Assignment 020 §13.

`M2D_REPORT.md` is the implementation record; `BATTLE_SCENE.md` is the living
description; `BATTLE_SYSTEM_DESIGN.md` is the approved design.

---

## 1. State of play

| | |
|---|---|
| **M2-D** | complete, **pending architectural review AND Executive playtesting** |
| what runs | enter from exploration, inspect the battlefield, navigate the interface, preview animations, return |
| what does not exist | **every mechanic** — §14 |
| M2-E | **not begun**, and the overlay is explicitly out of scope |

---

## 2. The five things most likely to bite the next assignment

### 2.1 `fade_in` cannot fade a non-exploration scene

`fade_apply` reads `world_palettes` and `player_sprite_palette` — the loaded
**map's** palettes. Calling `fade_in` after composing a battle replaced every
battle palette with the overworld's; the composition was right and the colours
were the previous scene's.

**Any future scene that is not an exploration map needs its own
`*_fade_apply`** reading its own palettes, walking **`fade_seq` itself** (now
exported) rather than a copy. `HostApprovedFadeRamp` exists to stop a second
copy of an owner-approved presentation constant.

### 2.2 The main-thread scratch bytes are nearly all spoken for

A battle frame has very little free scratch, and two of M2-D's defects came
from not knowing which:

| Byte | Owner during text output |
|---|---|
| `tmp0`/`tmp1` | **the live cursor** `wtext_cursor` computed |
| `tmp2`/`tmp3` | `wtext_write`'s flags and length — safe *between* cursor and write |
| `tmp4`/`tmp5` | the numeric value for `wtext_dec*` |
| `tmp6` | `wtext` internal |
| **`tmp7`** | **free — the only one `wtext` does not touch** |
| `cnt0` | **the cursor's ROW**, written by `wtext_cursor` |
| `cnt1` | the digit count, written by `wtext_dec` |

**A loop counter across a `wtext` call belongs in `tmp7`.** `cnt0` hung
`bt_load` in an infinite loop; `tmp0`/`tmp1` silently wrote a name nowhere.

### 2.3 `WTEXT_MAX` is 16 and it bounds FILLS too

A clear is not exempt: `wtext_clear` goes through the same `wtext_check`, so a
30-tile clear is **refused**. M2-D clears the message line in two spans of 15.
And nine of ten first-draft messages were over 16 and silently refused —
`wtext_bad` is the only symptom.

### 2.4 Row 30 is the attribute table

The nametable has **30 tile rows, 0–29**. A panel laid out from row 22 has six
interior rows, and four members at two rows each does not fit. `wtext_check`
refuses row 30 as a caller bug, which is correct and silent.

### 2.5 `ppu_render_on` takes the mask in A

Falling into it is forced blank by another name. The battle scene passes
`BG_ON | SPR_ON | SPR_LEFT | **BG_LEFT**` — and the `BG_LEFT` difference from
exploration is deliberate: exploration masks the leftmost eight background
pixels for the M1-C seam, and the battle scene has no seam and composes all
32 columns.

---

## 3. What a future battle implementation inherits

### Decisions already made and qualified

* **the scene is a separate loop**, not a mode flag — and the streamer is why;
* **one far call per frame**, at the scene level, **never nested**;
* **enemies are background tiles**, which is what makes four party members and
  a four-tile-square boss fit the sprite budget at all;
* **return costs zero RAM** and reuses the qualified arrival path;
* **the vertical stagger** is load-bearing for the sprites-per-scanline
  budget, enforced at compile time.

### Decisions deliberately NOT made

`BATTLE_SYSTEM_DESIGN.md` §5 and `M2C_REPORT.md` §11 are the lists. The ones
that will bind first:

1. **The effective-statistic derivation** — base plus equipment. The first
   thing a battle needs and the first thing §4 forbade finalizing. If cached
   it becomes the first *derived* value in RAM and needs an invalidation
   rule, which is the shape of M1-D.0's third acceptance condition.
2. **RES and LCK do not exist.** Adding them costs **8 bytes** — one per slot
   per attribute — against 27 bytes of headroom under the 124-byte ceiling.
3. **Resonance mark storage** needs an identity *and* a deadline per
   combatant, because rule 3 refreshes and rule 4 replaces: ~2 bytes each,
   also unallocated.
4. **Row assignment** has no interface. M2-D renders the rows; nothing
   changes them.
5. **Turn order is not displayed and must not be** — an approved design
   decision, not an omission.

### The resource position a battle implementation starts from

| | |
|---|--:|
| free internal RAM | **428** |
| remaining reservation | **415** |
| **headroom under the 124-byte ceiling** | **27** |
| unreserved surplus floor | **13, untouchable** |
| switchable bank 4 free | **4,550** of 8,192 |
| other switchable banks unused | banks 5–61, **456 KiB** |
| bank 63 free | **4,201** |
| CHR unallocated | units 20–255, **236 KiB** |

**27 bytes is the binding constraint on the next battle assignment**, and
`resource_report.py` enforces both the ceiling and the floor. Anything beyond
it needs architectural approval, as M2-D's 16 did.

---

## 3a. What the Executive playtest found, and what it cost to fix

Items 1, 3, 4, 5, 7, 9, 10, 11 and 12 PASS. Items 2 and 8 came back **FAIL**
and item 6 a **HOLD**. Two presentation defects, no architecture change, no
new RAM.

### The enemies were invisible, not merely mis-oriented

The report was "the enemies are forward-facing". The silhouettes *were*
front-facing, and that was the lesser half. The body colour was background
palette 1's **colour 1, which in MEADOW is the sky**, and the space around it
was colour 0 — the shared backdrop at `$3F00`, which is **black**. So the
creature was invisible and its negative space was what the eye read: a black
rectangle with two white eye dots in it, which looks exactly like something
facing you.

**A background enemy has no transparency.** The contract is now colour 1 =
filler, 3 = body, 2 = accent, and colour 0 forbidden inside an enemy.
`BATTLE_SCENE.md` §5 carries it and `HostBattleEnemyFacing` asserts it.

> **Judge artwork from the rendered frame.** The authored grid was a
> perfectly legible creature and the screen was a black box. Nothing short of
> looking at the framebuffer would have caught it.

### The boss is 32 × 32 pixels and six documents said 64 × 64

A `tiles` entry is one 8 × 8 tile. Nothing computed from the wrong figure, so
nothing misbehaved — but it made "the boss actually feels small" read as a
judgement when it was an accurate observation. **Item 6 stays a HOLD and no
dimensional change is authorised**; the mass was redistributed inside the same
box. The next assignment has the real number to decide against.

### `BT_F_CURSOR` was set and read by nothing

The battle menu navigated correctly and drew no cursor. `bt_cmd` was always
right, so every test that read it passed — including the one named
`test_the_command_cursor_moves_and_wraps`. **A visible-indicator test must
read the nametable.** `bt_cursor_draw` rewrites the whole six-row column from
`bt_cmd` alone, at **zero RAM** and 30 of the 84 queue bytes, which makes a
stale marker unrepresentable.

### Two things found and deliberately NOT changed

1. **Cancelling target selection returns to the submenu phase even for
   ATTACK**, so a second B press is needed. Pre-existing, outside the
   correction's scope, and now asserted as-is so a future change to it is
   deliberate.
2. **The CAVERN filler shows as a faint dark box** around each enemy, because
   there palette 1's colour 1 is a dark brown against black. A palette-layout
   decision, not a redraw.

---

## 4. Things that are true and easy to get wrong

* **A frame boundary can fall inside the per-frame far call**, so window A
  legitimately reads the battle bank at an arbitrary sample.
* **R0 is the animated water bank in exploration** and cannot be restored to a
  remembered value — only to one the asset compiler approved.
* **A pacer oscillates**, so one sample cannot tell "it moved" from "it is
  back".
* **`enter_battle` must settle** before OAM holds a composition: rendering
  being on is not the same as a composed frame being published.
* **`demo_redraw` reads zero throughout `load_scene`** and the `ppu_mask`
  shadow is not proof a frame rendered — wait for a *stable* state.
* **A generated include that carries data must name its segment**, or the
  tables land in `CODE`. `HostGeneratedIncludePlacement` now enforces it, and
  each generated resource is split into a constants half anyone may include
  and a data half exactly one module may.
* **A new resource directory needs a symlink in every fixture tree** — the
  third time this has broken the isolated builds.
* **A set-only flag is invisible to a test that reads the variable.** See
  §3a; the shape recurs wherever a dirty flag publishes something.
* **An enemy's colour 0 is black, not transparent**, and its colour 1 may be
  the battlefield's own background.

---

## 5. What the Executive still has to say

§15: M2-D is complete only when the architectural review accepts it **and the
Executive approves the presentation through direct playtesting**. The
validation package is `release-m2d/`, and `M2D_PLAYTEST.md` is the checklist.

**The artwork is provisional and the Executive is being asked about
composition, legibility and identity — not about final art.** Nothing in
M2-D establishes a character, a setting or a style, and §7 forbids
commissioning final artwork at this milestone.
