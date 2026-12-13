# §5.4 fixed-bank feasibility check — reported before implementation

**Assignment 022-C §5.4.** Establishes how the authorized RES/LCK changes and
combatant initialization fit inside the existing fixed-bank authorization,
projected **by segment and routine**, before the dependent work is written.

> **VERDICT: IT FITS, WITH 11 BYTES TO SPARE — AND THE REASON IS NOT THE ONE
> THE ASSIGNMENT ANTICIPATED.** The +68-byte authorization is **not** already
> consumed. Adopting Candidate B costs **zero** bank-63 bytes in production,
> because §6.3 retires the synthetic four-frame resolve window — and the
> resolve-window machinery *was* the +58. **58 of the 68 authorized bytes are
> unspent**, and the projected work needs **47**.
>
> **No additional fixed-bank authorization is requested.**

---

## 1. The authorization, and what is actually spent [MEASURED]

| | bank 63 world code | vs accepted M2-E |
|---|--:|--:|
| accepted M2-E (`3a78f482…`) | **4,227** | — |
| qualified Candidate B (`1e8b39d8…`) | **4,295** | **+68** — the full authorization |
| **production after §6 adoption** | **4,237** | **+10** |

[MEASURED from each build's own linker map.]

**Why adoption costs 10 rather than 68.** Candidate B's +58 was the
resolve-window machinery: the `cp_prev_phase` comparison, the countdown, the
arming on the phase edge, and the second far-call target with its
`far_bank`/`far_addr` setup. **§6.3 forbids adopting the synthetic four-frame
delay**, and M2-F.1 has no action resolution to put in bank 5 during playback —
so the state-driven rule currently evaluates to "presentation" on every
interactive frame and compiles to a single `jsr battle_frame`.

**This is adoption of the rule, not a reversion to M2-D's unconditional call.**
The distinction is recorded at the site: the branch M2-F.3 will need is the one
place that routine will change.

| | bytes |
|---|--:|
| authorized cumulative increase | **+68** |
| spent by the relocation | 10 |
| spent by the adopted dispatcher | **0** |
| **remaining authorization** | **58** |

---

## 2. Projected RES/LCK cost, by segment and routine [CALCULATED]

Every figure below is counted from the **actual instruction sequences** in
`src/world/party.s`, not estimated.

| segment | bank | routine / table | change | bytes |
|---|---|---|---|--:|
| `WORLDRO2` | **63 fixed** | `pf_base_lo` | +2 entries | **+2** |
| `WORLDRO2` | **63 fixed** | `pf_base_hi` | +2 entries | **+2** |
| `WORLDRO2` | **63 fixed** | `pf_width` | +2 entries | **+2** |
| `WORLDRO2` | **63 fixed** | `chardef_res` | 4 characters × 1 byte | **+4** |
| `WORLDRO2` | **63 fixed** | `chardef_lck` | 4 characters × 1 byte | **+4** |
| `WORLD2` | **63 fixed** | `party_add` | 2 × (`lda chardef_X, y` + `sta pty_X, x`) = 2 × 6 | **+12** |
| `WORLD2` | **63 fixed** | `pty_wipe_slot` | 2 × `sta pty_X, x` (it is straight-line, not a loop) | **+6** |
| | | **bank-63 subtotal** | | **+32** |
| `BSS` | — | `pty_res[4]`, `pty_lck[4]` | the **authorized** eight bytes | +8 |

**`pty_resolve` itself does not grow.** Its bound is `cmp #PF_COUNT`, and
`PF_COUNT` changing from 15 to 17 is an immediate operand — the three
`.assert`s that pin each table to `PF_COUNT` entries keep the tables and the
bound in step, and they fail loudly if one is extended without the others.

**`party_clear` and `party_remove` do not grow**: both delegate to
`pty_wipe_slot`, which is counted above once.

---

## 3. Projected combatant-initialization cost [CALCULATED]

| segment | bank | item | bytes |
|---|---|---|--:|
| `BANK05` | **5, switchable** | the initializer itself — eight slots, party and enemy paths, effective statistics, status/mark/action/round/RNG clearing | **est. 300–500** |
| `WORLD2` | **63 fixed** | **one far-call site** at battle entry: set `far_bank`, set `far_addr`, `jsr far_call` | **+15** |
| `BTRES` | **6, switchable** | enemy definition records, 4 demonstration enemies | est. 96–120 |
| `RESTILE`/`RESSPR` | 0, switchable | unchanged | 0 |

**The initializer goes in bank 5, which is its authorized role** (§5.3), so the
bulk of the work costs **no fixed bank at all**. The only fixed-bank cost is
the call site, and it is **one** site: §12.1 puts initialization before
composition, so it is **not** in an interactive frame and does not disturb "one
scene-level far call per interactive frame".

**No nested far call is introduced**: `battle_init_combat` is reached from
fixed bank 63 while no other far call is in flight, exactly as
`battle_compose` already is.

---

## 4. Total, against the authorization [CALCULATED]

| | bytes |
|---|--:|
| remaining authorization after §6 adoption | **58** |
| RES/LCK, bank 63 | −32 |
| initialization call site, bank 63 | −15 |
| **projected remaining** | **+11** |

**Bank 63 is projected to finish at 4,237 + 47 = 4,284**, which is **11 bytes
below** Candidate B's authorized 4,295 and **+57 against accepted M2-E**.

| escalation threshold (§18) | projected | status |
|---|---|---|
| fixed-bank increase ≤ **+68** cumulative | **+57** | **inside** |
| bank 4 free ≥ **4,000** | **5,537** — unchanged; the initializer goes to bank 5, not bank 4 | **inside** |
| permanent RAM: exactly 8 new bytes | 8 | **inside** |

---

## 5. Switchable-bank preference, as §5.4 directs

| work | placed in | why not fixed |
|---|---|---|
| the combatant initializer | **bank 5** | its authorized role; it is the one piece large enough to matter |
| enemy definition records | **bank 6** | immutable authored resources, read through window B, never executed |
| the `pf_*` field tables | **bank 63 — unavoidable** | `pty_resolve` is a fixed-bank routine callable at any time, including from bank 4. A switchable table would need a window mapped to a particular bank at every call site, which is precisely the unsafe resource-bank dependency §5.4 forbids trading for bytes |
| `chardef_res` / `chardef_lck` | **bank 63** | read by `party_add`, a fixed-bank routine. **They could go to bank 0**, which is in window A during exploration — but 8 bytes is not worth making a persistent-state accessor depend on a window mapping, and the authorization covers it |

**No nested far call and no new resource-bank dependency is introduced to save
fixed-bank bytes**, which §5.4 prohibits explicitly.

---

## 6. What this check does not cover

* The **400–500-byte** initializer estimate is **calculated from comparable
  routines**, not measured — nothing is written yet. It lands in bank 5, which
  has 8,192 bytes free, so an estimate being wrong by a factor of two changes
  nothing about the fixed-bank question.
* The **15-byte call site** is exact in form (`lda`/`sta` ×3 plus `jsr`) and
  could grow by a few bytes if initialization needs an argument.
* **If the measured total exceeds +68 at any point, §18 requires a stop**, and
  this document is the baseline the measurement will be compared against.
