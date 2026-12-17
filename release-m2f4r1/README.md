# M2-F.4-R1 — functional combat and presentation correction

Assignment 024-E-R1. **Submitted for Executive revalidation. Not merged, no
tag, nothing published.**

**Source revision:** `9b8e4f2` on `m2f4-enemy-ai`
**Build id:** `6CD53D37`, all three artifacts, clean tree
**Rejected predecessor:** `9637197fa910b74f11a574c16bc8e9b6f235bf1662ecf56fe3467e671617ed15`

| Artifact | SHA-256 |
|---|---|
| **Candidate A** — reusable engine | `1bfd4c5bdad8a733afe98ce816a612d167079454b9d7ef6a7afe097019fb2999` |
| **Candidate B** — playable combat | `5224d76a97439631df32e43d52a022a7c421ebdc4b7de1bb73ab807b2c7e8d6b` |
| **Qualification encounter** — *not a candidate* | `9e6d0309b6c9308c3aab462679534935645bef1de774a21d444984b6ae284b4f` |

**Read `REVALIDATION.md` first.** It has a route under a minute for each of
the five failed criteria, and it corrects the controls table — the inherited
one is wrong about the battle gestures.

**Start with the qualification encounter.** Weak and KO arrive in about
twenty seconds there against two to four minutes on the candidate. It differs
from Candidate B in **starting HP and nothing else**: its resource root holds
one real file, its roster, and symlinks everything else, so no combat formula
and no enemy statistic is altered.

---

## The finding, and why both accounts were true

The status panel displayed `pty_hp_*` — the **persistent** party HP, which no
battle writes — while the resolver damaged `cb_hp_*`, the battle-scoped copy.
The panel was stale **by construction**, not by a refresh failure.

Measured on the rejected candidate: **six damaging attacks, combatant HP fell
six times, the rendered digits changed zero times.** The engineering report
and the Executive observation were both correct at once.

**The qualification that passed read memory and never the screen.** This
project already records that lesson for `ppu_mask`; it was repeated with HP.

## What changed

| | |
|---|---|
| **HP display** | the panel reads **authoritative combatant HP**, and refreshes when damage applies. Correcting the source alone left the figures trailing by a whole action — measured 34, 31, 28 while the combatant was at 31, 28, 25 |
| **Who is attacking** | the existing targeting cursor, pointed at the acting enemy — measured for 920 frames across all four enemy slots |
| **Who is targeted** | the panel's name highlight marks the **target** rather than the stale actor, on the same row as the falling figure |
| **A miss** | still names attacker and target, still produces no hurt |

**No write-back.** §3 forbids permanent battle-to-party write-back and nothing
writes `pty_hp_*`; the panel displays the authoritative value while a battle
owns it.

## Qualification

| | |
|---|---:|
| Engine regression gate | **1,474 / 1,474, zero skips**, inventory reconciled |
| Independent Mesen qualification | **52 items / 3,555 checks / 0 items failed** |
| Negative controls | **6 discriminating**, 1 retired with cause |
| Water-vblank margin | 109, zero rendering-enabled writes outside vblank |

**CR15 / CR16: Candidate B's CHR is byte-identical to the pre-correction
build.** Celestina's approved artwork is untouched.

### The control §7 required

`break_panel_stale_hp.py` restores the rejected defect. On that build the
damage census and the target-eligibility oracle **both pass** — the resolver
is correct — and **only** the rendered-digit oracle fails. That is the
original qualification's blind spot, reproduced on demand.

## Resources

| Bank | Start | Now | |
|---|---:|---:|---|
| 4 — presentation | 3,125 | **3,143** | +18, of which **15 are explicitly authorised** |
| 5 — combat execution | 3,060 | 3,060 | — |
| 6 — battle resources | 3,408 | 3,408 | — |
| 63 — world code | 4,269 | 4,269 | — |

Zero RAM, zero page, zero CHR, zero sprite palettes.

**27 bytes were recovered by optimisation before anything was escalated** —
`bt_highlight_on`'s four compares became one bounds test over contiguous
phases, the resting-pose refresh set became two range tests, and two
duplicated sequences became one each. The remaining 15 are the attacker
marker's net cost and were escalated rather than taken.

## Known limitations

1. **No victory, defeat or battle conclusion**, and the victory pose does not
   appear — BPI-001-R2 removed the enemy-liveness trigger.
2. **The dead command menu after the last enemy falls** — a documented
   limitation of the incomplete battle lifecycle, **not a soft-lock**. Leave
   with `START`.
3. **No enemy abilities.** Only attack and defend have functional resolution;
   a caster falls back to attacking.
4. **The SUPPORT behaviour class is authored by nothing**, so it is
   unreachable in this content.
5. **Party HP does not persist out of battle** — the battle works on a copy.
6. **A duplicate-turn control is retired**, not merely absent: duplicate
   consumption is prevented at three points and no single-guard removal
   breaches any of them, each measured. The retirement record also states a
   limitation in my own oracle — it counts ACTED transitions, so a second
   consumption of an already-acted actor would be invisible to it.
7. **The three other party members are engineering artwork.** Only slot 0 is
   Celestina.
