# Celestina JRPG — the two Executive playtest corrections

Assignment 025-F. **This is the game, and it is the only artifact submitted
for playtesting.** `release-celestina-m2f5/` is unchanged and remains the
accepted record of the build these findings were raised against.

| | |
|---|---|
| game ROM | `celestina-jrpg.nes` |
| SHA-256 | `aace7f1c18a47a396a8c0f0073e1e59bb4a9ee49366545d6f029d7f95d341712` |
| engine ROM (internal regression resource) | `3954e0921a997cf80c8727e199e0c47549a30aef9a4caf4cfb1aedfc87d18686` |
| reproducible | a complete second build is **byte-identical** |
| gate | **1,536 / 1,536, zero skips** |
| independent emulator | **54 Mesen items, 3,658 checks, 0 failed** |
| game regression | **65 / 65** |
| water vblank margin | **109 cycles**, 1,308 writes, **0 outside vblank** |
| new RAM / zero-page / overlay / CHR / palette allocation | **none** |

Build it with `game/celestina-demo/build-game.sh`.

Controls are unchanged from `release-celestina-m2f5/README.md`; read that
file for the gesture notes and for everything M2-F.5 added.

---

## What to look for

Two corrections, and one defect that came out of the second.

### 1. Every enemy a group ability damages now reacts — F5-PRES-001

Enter a battle on the **FOUR GRUBS** formation (the default) and cast an
all-target offensive ability — **BLAZE**, which SABLE, BRIAR and WREN each
carry. Press **SELECT** in target selection to widen the pointer to all four.

All four creatures should visibly leave the screen and come back. Before this
correction four took damage and **one** animated.

They do **not** blank on the same frame — one paint pass paints one enemy, and
every struck creature is absent somewhere inside the reaction window. For the
COLOSSUS a simultaneous blank could not be afforded at all: it needs 94 queue
bytes against a budget of 84.

### 2. An ability's cost is visible before you commit — F5-UI-001

Open MAGIC or SKILL. Each row now reads `cursor + name + cost`:

```
>LUNGE 5HP
 MEND  3MP
 GUARD
 FLAME 4MP
```

* `nMP` and `nHP` are the authored amount.
* `xN` on a limited-use ability is **what is left**, not what was authored —
  cast WAKEN and watch it count down.
* A free ability shows nothing.

**LUNGE was never a defect.** Its authored cost is `hp`, amount 5, and it was
behaving exactly as written; nothing on screen said so. No balance parameter
changed.

A six-character name abuts its cost (`FLURRY5MP`). That is the cost of fitting
ten characters into the panel's existing column, not a defect.

### 3. WAKEN and SOOTHE can actually be used now

Making the cost visible rendered `WAKEN X0` on the first try. **Nothing ever
seeded the limited-use charge counters**, so every limited-use ability was
refused for the whole battle — in every M2-F.5 build. The refusal happens
before commitment and consumes no turn, so the menu simply did not respond and
no automated oracle read a charge count.

---

## What did not change

* **No damage calculation.** The finding forbids it and nothing in either
  correction reads, writes or reorders a magnitude, an accuracy roll, a
  critical test or a cost amount.
* **No animation cadence.** `BT_ANIM_FRAMES`, `BT_READ_FRAMES`,
  `BT_HURT_FRAMES` and `BT_HURT_HIDE` are all unchanged, and the enemy attack
  pulse is still the approved three.
* **No balance parameter**, no authored artwork, no new resource.
* **No allocation of any kind.** Bank 4 grew 196 bytes and bank 5 118, both
  inside switchable banks and both now at their re-derived ceilings; banks 6
  and 63 are unchanged, and there is **zero** new permanent RAM, zero-page,
  overlay, CHR or palette.

## What is still absent, and why

Everything `release-celestina-m2f5/README.md` lists under "what you will not
see" remains true — no victory or defeat, no skipped-turn message, no
elemental effect, no Resonance mark, and MP returning on re-entry.

One new constraint joins them: **the ability menu column now costs the whole
84-byte frame budget.** A future per-frame VRAM producer in a menu frame would
have a row refused whole, because a queued command is refused whole rather
than truncated.

---

The full engineering record, including the resource arithmetic and the
negative-control dispositions, is `docs/milestones/M2F5_PLAYTEST_CORRECTIONS.md`.
