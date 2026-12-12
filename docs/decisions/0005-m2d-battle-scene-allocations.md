# 0005 — M2-D battle scene: the RAM allocation and two build-system defects

**Status: OPEN.** M2-D is not complete and awaits architectural review and
Executive playtesting.

**Date:** 2026-12-11

Records decision **020-A** as amended, and two defects in the build system
that the battle scene exposed.

---

## 1. Decision 020-A, as AMENDED

### What was approved

**Sixteen bytes of internal RAM for battle scene state.** Assignment 020 §10
caps an unapproved allocation at the 13-byte unreserved surplus and requires
anything beyond it be presented for architectural approval; it was, and 16 was
approved.

### The amendment, and why it was needed

**The proposal's arithmetic was wrong.** It described 16 bytes as "13 from the
surplus and 3 from the reservation". §3 of assignment 019 says the unreserved
surplus is 13 bytes at the baseline **and** 13 bytes at the maximum authorised
allocation — so:

> **The surplus is a FLOOR, not a pool.** Every byte allocated above it is a
> draw on the protected reservation.

So the draw is **16, all of it from the reservation**, not 3.

| | from the linker map |
|---|--:|
| free internal RAM before M2-D | 444 |
| **after** | **428** |
| remaining reservation | 431 → **415** |
| **unreserved surplus floor** | 13 → **13, untouched** |
| **cumulative draw** against the 124-byte ceiling | 81 (M2-C) + 16 = **97** |
| headroom left under the ceiling | **27** |

**The approved outcome is unchanged** — 16 bytes, surplus preserved. Only the
description of where they came from was wrong.

### What enforces it

`tools/resource_report.py` computes the draw from the linker map and asserts
**both** bounds: the draw must not exceed `M2C_DRAW_CEILING` (124) and the
surplus must not fall below `SURPLUS_FLOOR` (13).
`test_internal_ram_still_has_documented_headroom` asserts the same two.
**That is what caught the error** — the report printed 415 where the proposal
had predicted 418.

### Return state is zero bytes, and that is qualified rather than assumed

The battle scene writes no exploration variable, so return replays the live
player position through the existing `entry_*` arrival record.
`player_init` consumes it, `camera_init` **derives** the camera, and
`player_init` **arms** `trans_sup_*` at the arrival tile.

**Verified, not inferred** — across three repeated battle transitions, with
`demo_map`, the player tile, the facing, both camera axes, the suppression
triple, `act_pending`, the render mask and all of party state byte-identical
before and after. `BATTLE_SCENE.md` §3 and `M2D_REPORT.md` carry the evidence.

**No additional RAM is authorised by this decision.**

---

## 2. THE GENERATED-INCLUDE PLACEMENT DEFECT

**Found twice, in two milestones, and the second time cost 86 bytes of the
fixed code segment before it was noticed.**

### What goes wrong

ca65 emits data into **whatever segment is current**. A generated include is
included at the *top* of a module, before its first `.segment` — so a
generated file containing `.byte` tables drops them into the default segment,
which is **`CODE`: the fixed, always-mapped code segment**, the scarcest
space in the project.

| Milestone | File | Measured |
|---|---|--:|
| M2-C | `world_party.inc` | **86 bytes** of character definitions in `CODE` |
| M2-D | `world_battle.inc` | caught before it could land, by applying the same fix |

### The correction

Two parts, and both are needed:

1. **The generator wraps its tables in `.pushseg` / `.segment "<target>"` /
   `.popseg`**, so the data lands where it belongs whatever the including
   module's segment state is.
2. **The CONSTANTS stay outside the push**, because ca65 is one-pass for
   immediate operands: `PTY_CHAR_COUNT` has to be defined before
   `party_add`'s `cmp #PTY_CHAR_COUNT` is assembled (CLAUDE.md §4).

### And a second, related defect it exposed

When a **second** module needed the constants, including the same generated
file twice emitted **two copies of every table** and the link failed on
duplicate labels. So each generated resource is now **two files**:

| File | Holds | Who may include it |
|---|---|---|
| `world_party.inc`, `world_battle.inc` | constants and `.global` declarations | **any** module |
| `world_party_data.inc`, `world_battle_data.inc` | the tables, inside a `.pushseg` | **exactly one** module |

### The preventive regression check

`HostGeneratedIncludePlacement` asserts, for every generated include that
contains `.byte` data:

* it names a `.segment` and wraps it in `.pushseg` / `.popseg`;
* the number of `.pushseg` and `.popseg` directives matches;
* **no module's `CODE` or `RODATA` contribution grows unexpectedly** — the
  data-bearing includes are each included by exactly one `.s` file, asserted
  by counting `.include` sites across `src/`.

That last one is the check that would have caught M2-C's 86 bytes.

---

## 3. A new resource directory needs a symlink in every fixture tree

**Third occurrence of the same shape.** Adding `characters/` to the resource
root broke both isolated fixture builds in M2-C; adding `battle/` broke them
again in M2-D, with `error: tests/fixtures/axis-world/battle: the battle
resource directory is missing`.

The fixture trees carry **symlinks** into `assets/world/` so a fixture cannot
drift onto artwork the engine does not ship. A new resource directory is
therefore a two-place change, and the build fails loudly rather than silently
compiling different content — which is the right failure, but it is now
recorded so the next one is expected.
