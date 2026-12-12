# 020-E, 020-E.1 and 020-E.2 — the context-sensitive battle interface

Three assignments, one subject: a unified selection interface, the three
corrections the Executive's playtest of it produced, and the removal of a
premature Resonance indicator.

**This stops at the Executive approval gate.** The full milestone
qualification is not run and `release-m2d/` is not regenerated — 020-E §13 and
020-E.2 defer both. The review material is `evidence/m2d-art-review/`.

---

## 1. What each assignment asked, and what it got

| | asked | outcome |
|---|---|---|
| **020-E** | one context-sensitive cursor, a new pointer, active-character identification, a demonstration controller | implemented |
| **020-E.1** | name highlight instead of the stance cue, in-target single/all switching, find a stray brown graphic | implemented; the graphic was reproduced and had **three** faults |
| **020-E.2** | remove the Resonance mark from ordinary playback, keep the capability | implemented |

The Executive has already passed the command cursor, the ability cursor, the
single-enemy pointer, large-boss targeting and the overall direction.

---

## 2. One cursor, presented by phase — 020-E §4

| phase | acting member | the only visible cursor |
|---|---|---|
| command selection | ready position | the selected command |
| ability selection | ready position | the selected ability |
| single-enemy targeting | ready position | a pointer at that enemy |
| single-ally targeting | ready position | a pointer at that member |
| all-enemy / all-ally | ready position | a pointer at each **eligible** target |
| action animation | animation-controlled | **none** |

**The menu column IS whichever list the phase is choosing from.**
`bt_menu_draw` writes six rows of `cursor + six-character label`, every one
derived from `bt_phase`, `bt_cmd` and `bt_sub`. Entering the ability list
*replaces* the command labels in place, so the command cursor is not hidden
but absent, and a stale marker is **unrepresentable** at zero RAM.

Measured: command phase → cursor on row 0, zero pointers. Ability phase →
`>FLAME / FROST / MEND / WARD` with two blank rows. Targeting → no menu cursor,
one pointer. Animation → nothing. After the animation → the cursor back on the
command it was left on.

### One queued write per frame, and the budget forced it

| write | queue bytes |
|---|--:|
| the menu column | **66** |
| the four party names | **48** |
| a message line | **30** |

Any two exceed `Q_BUDGET_WORLD` = 84, and `stream_queue_bytes` refuses a
command **whole** — one of them would simply not appear. `bt_update` writes at
most one per frame; `bt_message` only publishes. Three spare bits of
`bt_flags` carry it, so §9's "no additional internal RAM" holds.

### The pointer — 020-E §5

One 8 × 8 sprite, original work: a solid arrowhead with a **closed black
outline**, pointing left by default. Off an enemy's **right** edge unflipped;
off an ally's **left** edge mirrored with OAM bit 6. One tile, two directions.

> **The outline is the contrast, not the colour.** The first version edged
> only the trailing diagonal and was hard to pick out beside a grub: MEADOW's
> enemy body is `$28` and the fill is `$27`, **adjacent NES entries** that read
> as one orange at 8 × 8. There was no brighter option — all four sprite
> palettes are `0F <body> 27 0F`, entry 3 is black in every one and all four
> character sheets use it for their outlines (315–816 pixels each, measured).
> Widening the shape and closing the outline was the only lever.

`ind_active` and `ind_target` are **gone**: §4.1 forbids a second persistent
cursor and §5 rules out circular reticles. Three indicator tiles became two.

---

## 3. Identifying the acting member — 020-E §6, 020-E.1 §2

Two cues. **The name highlight is the primary one** and there is no arrow.

### The ready position

Eight pixels toward the enemies. A presentation offset only: `bt_party_x` is
never written, so the row assignment is untouched and the offset applies
equally to either row. Withdrawn during the animation, which owns the position.

Measured: slot 0 renders at 168 of an assigned 176; back-row slot 1 at 192 of
200; and **no non-acting member is ever displaced**, which is what makes the
cue identify one character.

> **On 020-E.1's cancellation.** §2 cancels "the previously proposed 16-pixel
> displacement, additional ready stance and acting-character message". I
> implemented an **8**-pixel offset and neither an extra stance nor a message,
> so nothing was withdrawn — and §5 refers to "the necessary ready-stance
> presentation" while §7 asks that ready-position restoration be tested, so
> the 8-pixel offset is retained as a secondary cue. **If the 8 pixels were
> also meant to go, say so and it is a two-line change.**

### The name highlight, and why it is a glyph set

**An attribute quadrant is two tile rows and the member rows are 24–27**, so
quadrant 24–25 covers ROWAN *and* SABLE. A palette highlight could never
affect one name alone — precisely the artifact §2 forbids. So the highlight is
the **same shapes at a different colour index**, which §2 named as the
preferred implementation.

The costs §2 asked for **before** committing:

| | |
|---|--:|
| CHR | 1,008 bytes, 63 glyphs at tiles **191–253** |
| R1's window, free before | 65 tiles → **2 spare** after |
| palette | UI palette 3 entry **2 was unused** → `$28` |
| VRAM per update | **48 of 84** |
| attribute bytes changed | **zero** |
| internal RAM | **zero** |

Entry 2 being free is measured, not assumed: the interface frame tiles draw in
colour indices **0 and 1 only**, so nothing that existed changes appearance.
A host test asserts that, so a future frame tile using colour 2 fails loudly
rather than turning grey.

A 1-bit glyph has its pixels in plane 0 and colour 2 is plane 1, so the
alternate tile is the normal one **plane-swapped** — the two sets are one
artwork and cannot drift.

Measured: exactly one name highlighted, always the acting slot, through
command, ability and target selection; every figure plain; and **every
attribute byte over the status panel identical whichever member is acting**.

> **An actor change redraws only the names.** Asking for the menu column too
> cost the highlight a frame — 48 + 66 is over budget — for nothing, since the
> column's content does not depend on the actor. 020-E.2 §1 is confirmed: the
> highlight follows **manual** selection via LEFT/RIGHT, and there is no
> initiative anywhere in the scene.

---

## 4. Single and all targets — 020-E.1 §3

`SELECT` toggles **inside** target selection. The player never backs out of
the cursor to change mode.

**The previous single target is restored at zero RAM.** Directional input is
ignored while all-target is set, and `bt_target` is unused in that mode — so
not writing it leaves exactly the target the player chose. A remembered copy
would have cost a byte §6 does not authorise *and* could disagree with
`bt_target`.

`bt_group_ok` decides whether the toggle exists: ATTACK and the direct
commands never; of the illustrative abilities, `WARD` is declared
single-target only so §7's prohibited case is real.

> **A defect this surfaced.** `BT_F_ALL` is scene state, so choosing WARD
> after casting FLAME at every enemy entered targeting with **four pointers up
> and SELECT unable to clear them** — measured, 4 where 1 was expected. The
> flag is now cleared on entry unless the ability permits the mode.

Also measured: no pointer is ever drawn on an unoccupied party slot.

---

## 5. The "strange brown graphic" — 020-E.1 §4, 020-E.2 §2

§4 said not to assume the source. Reproduced first:

```
after ENEMY action: phase 2  sprites [(80, 60, tile 241)]  bt_mark 0  bt_ehit 0
after ALLY  action: phase 2  sprites [(80, 60, tile 241)]  bt_mark 0  bt_ehit 0
```

The producer is **tile 241, `ind_mark`** — the Resonance demonstration mark —
and it had **three** faults at once:

1. **It never expired.** Nothing cleared `bt_mark`, and `bt_ehit` was
   "cleared" to **0**, which is *enemy 0* rather than none: `BT_NO_MARK` is
   `$FF`.
2. **It appeared for ally actions**, on an unrelated enemy. `bt_mark` took
   `bt_target` whatever side was chosen and `bt_mark_pos` resolves through the
   **enemy** table, so healing party slot 0 marked enemy 0 — which is why the
   Executive saw it "against either an enemy or ally".
3. **It did not read as a mark.** Icon colour 1 is sprite palette 3's `$18`, a
   dark olive — the "brown".

Of the other producers §4 listed: OAM composition and parking, sprite tile
indices, palette assignments, cursor publication and animation state were all
examined and are correct. **One separate finding: `bt_ehit` is written in
three places and never read** — the "visual damage reaction" assignment 020 §8
described does not render anything. Reported rather than quietly implemented.

### What was done

020-E.1 fixed all three (enemy-side only, cleared to `BT_NO_MARK` when the
animation ends, redrawn as an orange sparkle over a black outline). **020-E.2
then removed it from ordinary playback entirely**, which is the right answer:
a mark nothing earns cannot be read.

**The capability is preserved, which §3 requires.** The artwork, `bt_mark`,
`bt_ehit`, `bt_mark_pos` and the draw path all remain, and
`bt_draw_indicators` still draws a mark whenever `bt_mark` is not
`BT_NO_MARK`. Nothing in M2-D sets it, so that path is unreachable today — it
is the rendering half of an approved mechanic whose rules are reserved, not
dead code. A test injects a mark and requires it to render, because an
unreachable path with no test rots unnoticed.

Verified after the removal, on all three action kinds — ATTACK, MAGIC at an
enemy, MEND at an ally: **zero mark sprites during playback, zero after,
`bt_mark` and `bt_ehit` both `$FF`**, and no indicator sprite of any kind
surviving an action.

---

## 6. The demonstration controller — 020-E §7

| input | effect |
|---|---|
| **SELECT held + A** in exploration | enter the battle scene |
| **UP / DOWN** | move the cursor; wraps |
| **LEFT / RIGHT** | **change the acting party member** — occupied slots only |
| **A** | choose |
| **SELECT** in target selection | toggle single / all, where the ability allows |
| **B** | cancel to whichever list this came from |
| **SELECT** in the menu | change environment |
| **B held + SELECT** in the menu | change formation |
| **START** | leave |

`ATTACK` targets one enemy. In the ability list **FLAME and FROST aim at the
enemies, MEND and WARD at the party** — that is how ally targeting is
reachable, and `WARD` is the single-target-only case.

---

## 7. Verification

| | |
|---|--:|
| host tests | **574**, all passing |
| emulated battle tests | **85**, all passing |
| Mesen `world-battle`, authentic | **173 checks, 0 failed**, 26 captures |
| negative controls | **19**, two new |

New emulated coverage: `EmulatedBattleActiveCharacter` (9),
`EmulatedBattleTargetMode` (7), `EmulatedBattleResonanceMark` (3). New host
coverage: `HostBattleCommandCursor` rewritten (12),
`HostBattleActiveCharacter` (6), `HostBattleResonanceMark` (3).

### Rendered-pixel evidence, and a vacuous oracle caught on the way

020-E §10 requires rendered pixels rather than OAM coordinates. The obvious
Mesen oracle — "the cursor's own colour appears inside its box" — compared
`H.ppu8(0x3F1E)`, a `$00`–`$3F` **palette index**, against
`emu.getScreenBuffer()`, which holds **RGB**. They never match, so it reported
**0 of 4 cursors drawn on a build where all four plainly were**. Mesen exposes
no index-to-RGB mapping here.

The proof is now a **difference**: hash the pixels of the boxes the cursor
occupies with it up, hash the same boxes with it down, require them to differ.
No palette mapping, and it cannot pass on a build that draws nothing.

### The two new controls, and why their must-pass halves matter

Both are **drawing** defects that leave every variable correct.

* `break_battle_name_highlight.py` — the acting name is never highlighted.
  Must still pass: the **ready position** tests and all of
  `EmulatedBattleInterface`. A suite that only checked the displacement would
  see nothing wrong.
* `break_battle_stale_cursor.py` — the menu cursor is drawn in every phase, so
  two cursors appear at once and one survives the animation. Must still pass:
  every navigation assertion, because `bt_cmd`, `bt_sub` and `bt_phase` are
  all still right.

---

## 8. Resources

No additional internal RAM. BSS unchanged; the three new flags are spare bits
of `bt_flags`, `bt_menu_emit` assembles its field in `wtext_buf`, and the
single/all restoration reuses `bt_target`.

CHR: +1,008 bytes for the highlight glyph set, inside R1's existing window
with 2 tiles spare. The indicator allocation went from three tiles to **two**.

PRG: `BANK04` is **6,020 of 8,192** bytes — 2,172 free. Internal RAM is
unchanged at BSS **686**, free 428, reservation drawn **97 of 124**, remaining
**415**, surplus **13**, `resource_report.py` verdict **HELD**.

VRAM: no single frame exceeds 66 of the 84-byte budget.

---

## 8a. Stale assertions this work exposed

The emulated battle suite flagged **fourteen** failures across two runs, and
every one was a test pinning the behaviour these assignments deliberately
changed. They are listed because the pattern matters: each had been *correct*
and became wrong the moment the contract moved.

| what it asserted | why it was stale |
|---|---|
| `len(live) == members * 6 + 1` | the `+ 1` was the active-character arrow, which §4.1 removed |
| a member's cells lie at its assigned column | the acting member stands in its **ready position**, so a column-pinned filter found three of six cells |
| slot 0's x equals `party_front_x` | same, in the row test |
| a cursor move queues **30** bytes | the column now carries its labels too: **66** |
| the submenu cursor marks `bt_cmd` | §4.2 made the column the ability list, so it marks `bt_sub` |
| the menu cursor **persists** through targeting | §4.3 reversed exactly that — it was 020-C's contract |
| SELECT in the ability list toggles all-target | §3 moved it into target selection |
| slot 0's name is in the plain glyph set | the acting member's name is now highlighted |
| `bt_message` issues the message clear | 020-E split publication from the write |
| nothing follows the font in CHR units 2-3 | the highlight glyph set does |

Two were **not** stale and are recorded as real findings in §4 and §5: the
inherited `BT_F_ALL`, and the Resonance mark.

**One sampling correction.** `assert_exactly_on` read the menu column
immediately after a press, and with at most one queued text write per frame a
phase change that also publishes a message lands the column one frame and the
message the next — so it occasionally read an empty column and reported the
cursor as lost. It now polls with a bound, which still fails if the cursor
never arrives. That is the same discipline CLAUDE.md records for per-slot
entity invariants: require the settled state, do not widen the assertion.

---

## 8b. Executive validation — COMPLETE, and two dispositions

The Executive approved all three final validation items for the review ROM
**`76f9d9fbc13428aab8429fe02108d6c1d23b5d35f2a642efdee10782ce708ba3`** with no
additional observations, and froze the presentation and interface
implementation.

| item | disposition |
|---|---|
| **the eight-pixel ready position** | **RETAINED and approved** as the secondary cue. The yellow name highlight remains the primary active-character indicator. My reading in §3 was correct: the 16-pixel displacement, extra stance and acting-character message 020-E.1 §2 withdrew were never built |
| **the missing visual damage reaction** | **DEFERRED TO M2-F.** An authorized scope deferral, **not** an outstanding M2-D blocker. `bt_ehit` is retained for the future implementation and the requirement is documented in `BATTLE_SCENE.md` §4 and `BATTLE_SYSTEM_DESIGN.md` §3 |

Neither disposition changed any code: the first confirmed what was built and
the second confirmed that nothing more should be.

---

## 9. What is NOT claimed

* **No full milestone qualification was run** and no release package
  regenerated — deferred by 020-E §13 and 020-E.2.
* **`bt_ehit` is allocated and never read.** No damage reaction renders.
* **The Resonance mark's draw path is unreachable in M2-D**, deliberately.
* **The artwork is provisional.**
* **The ready position's retention was my reading of 020-E.1 §2** and the
  Executive has since confirmed it — §8b.
* **No damage reaction renders**, by decision rather than oversight — §8b.
