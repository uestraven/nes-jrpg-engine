# 024-E-R1 — functional combat and presentation correction

The Executive rejected candidate
`9637197fa910b74f11a574c16bc8e9b6f235bf1662ecf56fe3467e671617ed15` on five
criteria. This is the root-cause record and the correction.

---

## 1. The finding, and why both accounts were true

| Executive observation | What the engine was doing |
|---|---|
| Party HP never decreased | **the displayed figure never decreased.** Combatant HP did |
| Attacking enemy was unclear | nothing on the battlefield identified it |
| Targeted party member was unclear | only a 20-frame flinch identified it, and the name highlight marked the **wrong** member |
| Damage messages were unclear | the figure was correct; nothing tied it to a target or an attacker |
| Weak and KO never reached | downstream — see §4 |

**M2F4-FUNC-001.** The status panel sourced HP through `party_get(PF_HP)`,
which is `pty_hp_*` — the **persistent** party HP. No battle writes it. The
resolver damages `cb_hp_*`, the battle-scoped copy `cb_initialize` seeds from
it. The panel was stale **by construction**, not by a refresh failure.

The code stated its own premise: *"HP, from PARTY STATE and nowhere else:
`party_get` is the only source"*. That was correct for as long as **nothing
changed HP during a battle** — true through M2-C and M2-D, where no mechanic
existed. M2-F.4 made combatant HP fall and nothing revisited the panel.

**My qualification read memory and never the screen.** This project already
records the lesson — "`ppu_mask != 0` is not an oracle for the screen shows
something" — and I repeated it with HP.

### CR01 / CR02, measured on the rejected artifact

`tools/measure_hp_display.py` decodes the panel's digits from the nametable
through the production font and compares four things at the same instants:
combatant HP, persistent HP, rendered digits, and the damage message.

| | |
|---|---:|
| damaging attacks observed | 6 |
| where `cb_hp` decreased | **6** |
| where the rendered digits changed | **0** |
| member 1 across the run | `cb_hp` 34 → 22, panel `'  34'` throughout |

The damage message read `HIT 3` and was correct every time, which is why the
figure never looked wrong — only unexplained.

## 2. The correction

### Work package A — the HP path

**Two halves, and the second was found by measuring the first.**

1. The panel reads **authoritative combatant HP**. This is not a write-back:
   §3 forbids permanent battle-to-party write-back and nothing writes
   `pty_hp_*`. `pty_hpmax_*` remains the maximum, because a battle does not
   change it.
2. **The figures refresh when damage applies.** Correcting the source alone
   left them trailing by a whole action — measured, the panel read 34, 31, 28
   while the combatant was at 31, 28, 25, so a player watching a blow land saw
   the previous blow's number. `bt_hurt_tick` is the one place that knows
   damage was applied to a party member and was not a miss, so the request
   lives there rather than in a second predicate that could disagree.

HP joined the existing `BT_F_NAMES` redraw rather than taking a new flag: all
eight `bt_flags` bits are allocated and §6 authorises zero additional RAM. MP
is deliberately excluded — no battle changes it, so it cannot go stale, and
that is what keeps the redraw inside the queue budget at a measured 71 of 84.

**Result:** `34 → 31 → 28 → 25 → 22`, panel and combatant in exact agreement
every action, message figure matching.

### Work package B — the action's three questions

Each answered by **reusing** existing infrastructure. No new artwork,
palette, CHR or RAM.

| Question | Mechanism |
|---|---|
| **who is attacking** | the existing targeting cursor, pointed at the acting enemy during its playback, through a second entry into `bt_point_at`'s own enemy arm — so the geometry keeps one definition |
| **who is targeted** | the status panel's name highlight, marking the **target** instead of the stale actor |
| **what happened** | the existing outcome message and figure, now beside a visibly changing HP figure |

**The highlight was previously misleading, not merely absent.**
`cb_sync_actor` deliberately leaves `bt_actor` naming the last party actor
while an enemy acts, so the highlight marked a member who was doing nothing.
This is a substitution, and the highlighted name sits on the **same row** as
the falling figure — so "who" and "how much" are answered together.

Measured: a cursor sprite beside the acting enemy for **920 frames across all
four enemy slots**.

A missed attack still identifies attacker and target, because both are driven
by `act_actor` and `act_target` rather than by the outcome, and still
produces no hurt, because `bt_hurt_tick` gates on `AF_APPLIED` set and
`AF_MISSED` clear.

**A defect in my own first draft, caught before it shipped:** the new arm used
`jmp` into the cursor routine, which would have skipped the Resonance mark
020-E §8 requires survive every cursor-hiding phase. It is a `jsr` with
fall-through.

### Work package C — a practical route

§5 authorises a separately identified encounter. `resources-m2f4q/` holds
exactly **one real file**, its roster; everything else is a **symlink** to the
candidate's root, for the reason the engine's fixtures symlink their artwork.
**The only difference is starting HP** — 12/10/14/16 against 48/34/60/999. No
combat formula and no enemy statistic is altered, which §5 forbids; §6 also
forbids the bank 6 growth a new enemy or formation would have needed.

| | production route | qualification encounter |
|---|---|---|
| first weak | ~2 min | **18 s** (frame 1080) |
| first KO | ~3–4 min | **20 s** (frame 1183) |
| all four KO | not reached | frames 1183–4590 |

**It upgrades an evidence class.** Party-side final exhaustion was
*instrumented* in 024-D, because the 999-HP member put a full wipe ~200,000
frames away. It is now **authentic**: frame 4543, party wiped, `cb_turn $00`,
`act_actor $FF`, stage 0 — the accepted hold, from controller presses alone.

## 3. Why weak and KO failed validation

**Downstream of the HP discrepancy, as the delegation anticipated — and not
an independent pose defect.** `bt_pose_rest` derives weak from `cb_hp_*`
against `pty_hpmax_*`, which is authoritative and was always correct; 024-D
measured both poses reached authentically over 51 rounds.

What the Executive could not do was *see it coming*. With the panel frozen at
full HP there was no reason to keep playing for the two minutes a weakened
member took, and no visible evidence that anything was being worn down. The
poses were reachable and the route to them was invisible.

## 4. Resources

| Bank | Start | Now | Change |
|---|---:|---:|---|
| 4 — presentation | 3,125 | **3,143** | **+18, of which 15 are EXPLICITLY AUTHORISED** |
| 5 — combat execution | 3,060 | 3,060 | 0 |
| 6 — battle resources | 3,408 | 3,408 | 0 |
| 63 — world code | 4,269 | 4,269 | 0 |

**Zero RAM, zero page, zero CHR, zero sprite palettes.**

**27 bytes were recovered by optimisation before anything was escalated**,
each a strict simplification rather than a behaviour change:

| | |
|---|---|
| `bt_highlight_on` | four compares → one bounds test over the **contiguous** phases MENU 2 .. ANIM 5 |
| the resting-pose refresh set | `{0,1,7,8}` by four compares → two range tests, with VICTORY still excluded as BPI-001-R2 left it |
| `bt_name_and_hp` | the name-and-HP sequence was written twice |
| `bt_figure_emit` | so was the four-digit figure tail |

The remaining 15 bytes are the attacker marker's net cost. §6 forbids
consuming protected capacity without authorisation, so they were
**escalated, not taken**, and Headquarters authorised them. Bank 4 is 3,143
of 8,192 physical, and the authorisation is recorded in the bank-4 role.

## 5. Corrective acceptance matrix

| ID | Requirement | Evidence |
|---|---|---|
| CR01 | Reproduce and establish the discrepancy | `evidence/m2f4r1/hp_display_corrected.txt`; 6 attacks, 6 HP decreases, **0 digit changes** on the rejected artifact |
| CR02 | Root cause | §1 — the panel sourced the persistent copy |
| CR03 | Damage matches independent expectations | the census over 60 actions |
| CR04 | Displayed HP matches authoritative HP | `EmulatedPanelHpRendering`, rendered digits |
| CR05 | Displayed damage agrees with the result | message figure against the HP delta |
| CR06 | Attacking enemy unmistakable | the cursor, 920 frames, all four slots |
| CR07 | Targeted member unmistakable | the name highlight, on the HP row |
| CR08 | Missed attacks understandable | attacker and target still marked; no hurt |
| CR09 | Genuine hurt reactions correct | `anm_kind` latch, one reaction per action |
| CR10 | Weak through authentic combat | 18 s on the qualification encounter |
| CR11 | KO through authentic combat | 20 s; all four |
| CR12 | KO'd combatants get no turns | `schedulable` tests ALIVE; measured across 3,000 frames |
| CR13 | Accepted pacing preserved | 48/32/20/48 unchanged; §7 constants pinned |
| CR14 | Consecutive turns functional | 8 rounds on the encounter, 51 on production |
| CR15 | Artwork and resources intact | CHR byte-identical; §4 above |
| CR16 | Protected regression gate | **1,474 / 1,474, zero skips**, inventory reconciled |
| CR17 | Corrected ROM reproducible | clean-tree rebuild, build id `6CD53D37`, identities in `release-m2f4r1/` |
| CR18 | Independent emulator verifies visible presentation | **52 items / 3,555 checks / 0 failed**; the rendered-digit oracles are in the gate inventory and `panelstalehp` discriminates them |

## 6. What has not changed

Every one of §4's preserved behaviours: approved Celestina artwork,
48-frame playback, 32-pixel displacement, 20-frame hurt, 48-frame reading
hold, stationary DEFEND, resting positions during command selection, and
command responsiveness. No additional animation frames, sprite palettes or
weapon artwork. No general presentation redesign.


## 7. Submission

| Artifact | SHA-256 |
|---|---|
| Candidate A — reusable engine | `1bfd4c5bdad8a733afe98ce816a612d167079454b9d7ef6a7afe097019fb2999` |
| Candidate B — playable combat | `5224d76a97439631df32e43d52a022a7c421ebdc4b7de1bb73ab807b2c7e8d6b` |
| Qualification encounter | `9e6d0309b6c9308c3aab462679534935645bef1de774a21d444984b6ae284b4f` |

All three at build id `6CD53D37` from a clean tree.
**Candidate B's CHR is byte-identical to the pre-correction build**, which is
CR15 and CR16.

### Negative control dispositions

| Control | Disposition |
|---|---|
| `panelstalehp` | **discriminating** — §7's required stale-HP control |
| `aitarget` | discriminating |
| `aikotarget` | discriminating, after its key was corrected to the test that supplies the precondition |
| `aiplaceholder` | discriminating, after retargeting at bank 4's stage release |
| `airngcount` | discriminating |
| `aistalepose` | discriminating |
| `aidupeturn` | **RETIRED with cause** — three targets tried, each unreachable by construction, and a limitation in the oracle recorded with it |

**Five reported NOT PROVEN at some point and every reason was measured before
anything was changed.** Two were my own oracles sampling a single enemy
action; one was unreachable without an injected precondition; one guarded
defence in depth at zero measured frames; one was masked by an ordering
guarantee. None was a defect in the engine, and none was resolved by
weakening an assertion.
