# M2-F.5 Executive playtest corrections — F5-PRES-001 and F5-UI-001

Assignment series 025-F. Consolidated feasibility and implementation record
for the two findings the Executive raised against the M2-F.5 playtest
candidate, delivered as one package under the approval of record:

> Option A is approved. Visible ability costs are approved. Existing
> animation cadence remains protected. Neither correction should be deferred
> to BPI-002.

**Both corrections are implemented. A third defect was found en route and is
reported in §4 rather than absorbed.**

---

## 1. F5-PRES-001 — incomplete multi-target damage reactions

### 1.1 What was reported, and what was measured

The Executive reported that an all-target offensive ability visibly animates
damage on only one enemy. Measured on the accepted candidate, formation 0
(FOUR GRUBS), with an all-foes ability published directly:

| | |
|---|---|
| enemies damaged | **4** — slots 4, 5, 6, 7 |
| enemies that visibly reacted | **1** |
| `bt_ehit` mask observed | a single index, not a set |

The finding is confirmed and it is not a missed case. Three structural
causes, all of which had to move:

1. **`bt_ehit` was a single byte holding an INDEX.** One byte cannot name
   four victims however many entries land.
2. **The producer read `act_target`**, which for a multi-entry action is the
   last entry's target and says nothing about which entries landed.
3. **`AF_PER_ENTRY` is cleared at the top of each entry.** `bt_hurt_tick`
   runs from `bt_anim_tick`'s non-ANIM arm — during the reading hold, after
   every entry has resolved — so by then only the last entry's missed and
   negated flags survive. Presentation can read all of `act_tseq` but cannot
   tell which entries actually landed.

### 1.2 What changed

`bt_ehit` is a **set**, one bit per enemy slot, and the producer moved into
the resolver at `do_apply`'s HP arm, where an entry's landing is known. That
is resolution writing a presentation byte and it is the **approved Option A
exception**: `bt_ehit` is battle-scene BSS rather than a `cb_*` field, so
nothing in the combat model is written from there. It sits on the damage arm
alone, so a heal, a revival and a cleanse cannot produce a damage-receiving
animation (§5.3).

The painter walks the set. `BT_ENEMY_HOLD` (`$FE`) was added as a third want
value because `BT_ENEMY_NONE` previously meant *both* "hold what is hidden"
and "restore it", which produced 30 Hz flicker once more than one enemy could
be hidden at a time.

**Damage calculation is untouched.** The finding forbids changing it and
nothing in this correction reads, writes or reorders a magnitude, an accuracy
roll, a critical test or a cost.

### 1.3 The animation cadence is protected

The enemy attack pulse falls out of the painter's same two rules: its want
alternates between the acting enemy and `BT_ENEMY_NONE`, so it blanks,
restores, blanks, restores — the approved three pulses, driven by `anm_timer`,
which this correction does not move. `BT_ANIM_FRAMES`, `BT_READ_FRAMES`,
`BT_HURT_FRAMES` and `BT_HURT_HIDE` are all unchanged.

### 1.4 Measured after the correction

| | |
|---|---|
| enemies damaged | **4** |
| enemies that visibly reacted | **4** |
| `bt_ehit` mask | `0b1111` |
| damaged without reacting | **none** |
| enemies outside the struck set that changed | **none** |

Single-target, instruction-level timeline: mask at playback frame 1, reaction
armed at frame 49, artwork blanked frames 49–60, restored at 61, set released
at 68.

### 1.5 Simultaneity

The finding asked for simultaneous reactions *preferably*. Reactions are
**sequential** — one paint pass paints one enemy — and all four are visibly
absent inside the 20-frame reaction window. The queue arithmetic is what
decides whether simultaneity is even available:

| formation | cells per enemy | blank all | repaint all | against 84 |
|---|---|---|---|---|
| 0 FOUR GRUBS | 14 × 4 | 72 | 72 | fits |
| 1 MIXED | — | 71 | 71 | fits |
| 2 THE WARDEN | — | 60 | 60 | fits (single enemy) |
| 3 COLOSSUS | — | 94 | 94 | **exceeds**; already resumes across frames |

A simultaneous painter would therefore have to be per-formation, and the
COLOSSUS could not have one at all. Sequential painting is one mechanism for
every formation.

---

## 2. F5-UI-001 — unclear ability resource costs

### 2.1 LUNGE is behaving exactly as authored

| | |
|---|---|
| authored cost kind | `hp` |
| authored amount | **5** |
| defect? | **no** — the balance parameter is correct and unchanged |

The finding is about presentation: nothing told the player the cost before
they committed. The row was cursor + label and no more.

Authored cost kinds across the fourteen abilities: **7 MP, 4 free, 2 limited,
1 HP**.

### 2.2 What changed

A submenu row is now `cursor + six-character label + three-character cost`:

| authored cost | renders | source |
|---|---|---|
| `mp`, amount *n* | `nMP` | `bt_abil_camt` |
| `hp`, amount *n* | `nHP` | `bt_abil_camt` |
| `limited` | `x<remaining>` | `cb_limit`'s nibble — what is LEFT |
| `free` | three spaces | — |

Rendered, read back from the nametable, ROWAN's list:

```
>LUNGE 5HP
 FLURRY5MP
 GUARD
 MEND  3MP
```

and WREN's: `>FLAME 4MP`, ` BLAZE 9MP`, ` RALLY 8MP`, ` WAKEN X1`.

A six-character name abuts its cost. That is the consequence of fitting ten
characters into the panel's existing column, not a defect.

**No balance parameter was changed.**

### 2.3 Why the field widened instead of a cost column being added

One queued command per row: `6 * (10 + Q_CMD_HEADER) = 84`, which is
**exactly** `Q_BUDGET_WORLD`. A separate cost column would be a second
command in the same frame — the menu column plus a four-row cost column is
66 + 28 = 94 — and `stream_queue_bytes` refuses a command WHOLE, so one of
the two would simply not appear.

**There is no margin left for another producer in that frame.** This is the
binding constraint the correction consumes and it is recorded as such in §5.

### 2.4 The one-digit bound is enforced at build time

`cost_digit` adds the authored amount to the `'0'` glyph, so an amount of 10
would render as the glyph after `'9'` — wrong rather than clipped. The asset
compiler now refuses an authored amount over 9, with the reason in the error.
The nibble's own 1–15 bound is kept alongside it: 16 charges cannot be
*stored* and 10 cannot be *displayed*, and relaxing the display bound must not
quietly relax the storage one.

---

## 3. Resource cost — measured on the linked artifact

| segment | before | after | delta | new ceiling |
|---|---|---|---|---|
| BANK04 (bank 4, battle presentation) | 3,720 | **3,916** | **+196** | 3,916 |
| BANK05 (bank 5, combat execution) | 4,841 | **4,959** | **+118** | 4,959 |
| BTRES (bank 6, battle resources) | 3,731 | **3,731** | 0 | 4,100 (unchanged) |
| bank 63 (CODE + RODATA + WORLD2 + WORLDRO2) | 4,269 | **4,269** | **0** | unchanged |

Bank 4's +196 splits as **+71** for F5-PRES-001 (the struck set, the two bit
helpers, the `BT_ENEMY_HOLD` state) and **+125** for F5-UI-001
(`bt_menu_cost`, `cost_digit`, the widened field writes).

Bank 5's +118 splits as **+36** for the resolver's accumulate-and-release and
**+82** for `init_limits` and `init_party`'s branch repair.

**The feasibility package estimated ~3,420 of bank 4 for the reaction work
alone. The figure above is the whole approved scope, measured, and supersedes
it.**

### What was NOT drawn

| resource | drawn |
|---|---|
| permanent internal RAM | **zero** |
| zero page | **zero** |
| overlay bytes | **zero** — `bt_ehit` and `q_which` are existing declarations |
| CHR | **zero** |
| palette entries | **zero** |
| new resource directories or authored assets | **none** |

`q_pending` and `q_which` were M2-F.1 declarations that nothing used; both
are now used. The overlay stands at 246 of 288 with 42 protected spare,
unchanged.

---

## 4. A third defect, found by making the cost visible

The first render of the cost suffix said `WAKEN X0`.

**`clear_volatile` zeroes `cb_limit` and nothing ever seeded it**, so
`abil_affordable`'s CK_LIMITED arm refused every limited-use cast for the
whole battle. WAKEN and SOOTHE could not be used by any character in any
formation, in any build of M2-F.5.

Nothing failed. The refusal is pre-commit and consumes no turn, so the menu
simply did not respond, and no oracle read a charge count. A write-only byte's
lifecycle is an assumption until something reads it — the third instance of
that shape in this project after `bt_ehit` itself and `BT_F_CURSOR` — and this
is the variant where the byte was *read* and never *written*.

`init_limits` loads the authored allowance into the nibble `bt_abil_cslot`
selects, once per battle, resolved through `pty_id` rather than the slot.

This was fixed rather than reported alone because the approved display would
otherwise have advertised a mechanic that cannot be used.

---

## 5. Remaining implementation constraints

1. **The menu column is at exactly the queue budget.** 84 of 84. Any further
   per-frame VRAM producer in a menu frame will refuse a row whole. A wider
   cost suffix, a fifth submenu row or a second column is not available
   without re-deriving the budget.
2. **An authored cost amount may not exceed 9**, enforced at build time.
3. **Reactions are sequential, not simultaneous.** Simultaneity is affordable
   for formations 0, 1 and 2 and not for the COLOSSUS; a per-formation
   painter is not authorised and is not proposed.
4. **The painter's one-frame margin is unchanged and still accepted for the
   current workload only.** These corrections add no per-frame VRAM producer
   to the battle scene — the cost suffix is part of a producer that already
   existed — so the 024-F measurement stands. Any future presentation work
   that adds one must re-measure it.
5. **`bt_ehit`'s three lifecycle points are load bearing.** `commit` clears,
   `do_apply` accumulates, `do_retire` releases, and the animation completion
   must NOT clear. Host tests pin all four.

---

## 6. Qualification evidence

See §7. Figures are filled in from executed runs only.
