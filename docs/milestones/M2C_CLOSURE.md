# M2-C closure record — PROPOSED

**Assignment 019 §9 asks for a proposed closure record. This is a proposal:
nothing here is accepted, and no tag has been created.**

The M2-C architectural review gate is where this is decided. §10 forbids
beginning M2-D, battle presentation, combat mechanics, inventory
functionality, progression mechanics, save/load, memory overlays or audio
development, and none has begun.

---

## 1. What M2-C delivers

**Persistent party state: storage and integrity, with no interpretation.**

| | |
|---|---|
| up to **four** members, each with identity, HP, MP, level, XP, four base statistics, three equipment identifiers and a status byte | `src/world/party.s` |
| **ROM-backed character definitions**, compiled from the resource root | `assets/world/characters/roster.json` → `world_party.inc` |
| a bounded accessor pair with **one validation site** | `party_get` / `party_put` → `pty_resolve` |
| **persistence across every scene change and map transition** | `load_scene` names no party routine |
| an isolated test-only qualification subsystem | `make party-fixture` |

**What it deliberately does not deliver**: combat mechanics, combat formulas,
equipment effects, status mechanics, progression curves, inventory, save/load,
memory overlays, audio, and any per-frame party processing. §2, §4, §7 and §10
forbid each, and `PARTY_STATE.md` §8 lists them as the honest status rather
than as future work that was started.

---

## 1a. Qualification of record

| | |
|---|---|
| **authoritative gate** | **1,052 / 1,052**, zero failed, errored, **skipped**, missing, duplicated or unexpected |
| the three sustained stability runs | in the inventory, passed |
| **authentic Mesen** | **43 items, 1,849 checks, 0 failed**; `world-party` 32 checks, 0 mutating calls |
| mapper-write timing | **1,308 writes, 0 outside vblank, minimum margin 111 cycles — unmoved** |
| determinism | `make validate` and `make world-validate` both exit 0 |
| **negative controls** | **ten, each discriminating on both halves** |
| historical artifacts | `release*/` and `evidence/owner-validation/` verified unmodified |
| **production ROM** | **`97384f50d1063c4c78aaa5c2b2c4062353aacfae82321f5c851b83d179561a17`** |

---

## 2. Resource position at closure

| | |
|---|--:|
| free internal RAM | **444** |
| **remaining protected reservation** | **431** |
| **unreserved surplus** | **13 — untouched** |
| drawn from the reservation by M2-C | **81 of the 124 authorised** |
| zero page | 166, **unchanged** |
| bank 62 free | 1,507, **unchanged** |
| bank 63 free | **4,410** |
| switchable resource banks consumed | **0** |
| CHR | 4,272 bytes in 6 units, **unchanged** |
| per-frame CPU cost in the production ROM | **zero** |

**M2-C is the first milestone to spend the gameplay reservation**, and the
check that guards it changed shape accordingly — see `M2C_REPORT.md` §5 and
`PRODUCTION_MEMORY_MAP.md` §4a.

---

## 3. Evidence of record

| | |
|---|---|
| implementation report | `docs/milestones/M2C_REPORT.md` |
| living description | `docs/architecture/PARTY_STATE.md` |
| memory map | `docs/architecture/PRODUCTION_MEMORY_MAP.md` §4a |
| measured resource figures | `evidence/m2c-party/party_cost.txt` |
| linked allocation | `evidence/m2c-party/resource_report.txt` |
| mapper-write timing | `evidence/m2c-party/prod_water_vblank.txt` |
| authentic Mesen item | `evidence/m2c-party/world-party.txt`, screenshot `party-screen` |
| negative controls | `evidence/m2c-party/controls.txt` (M2-C's three; the other seven in `evidence/m2b-text/`) |
| the authoritative gate | `evidence/m2c-party/gate.log` — **1,052 / 1,052** |

---

## 4. Retained limitations

Carried forward unchanged, and none is a defect:

1. **Nothing reads party state in the production ROM.** The capability is
   shipped and qualified on a test-only build — as the far-call trampoline
   and the text renderer are.
2. **Status flag bits, equipment effects and progression are storage without
   semantics.**
3. **Nested far calls remain unqualified** (018 §1.2).
4. **Simultaneous production text rendering and world streaming is not
   qualified and not authorised** (`TEXT_RENDERING.md` §5a).
5. **`stream_row` has no out-of-map guard**; the hazard is reachable and the
   consequence is not, measured (015-A §3).
6. **The 111-cycle vblank margin before the water bank write leaves vblank**
   is a sampled minimum, not an allowance.
7. **A pre-existing `ld65` address-size warning** for `npc_refused` and
   `npc_tier2`, present at `5316382` and not M2-C's.
8. **Every figure is sampled.** M1-D.0's fourth acceptance condition applies.

---

## 5. What should be decided before a battle scene

`M2C_REPORT.md` §11 is the list, and the first item is the one that matters:
**the effective-statistic derivation** — base plus equipment — is what a
battle needs first and what §4 forbade finalizing. If it is cached it becomes
the first derived value in RAM and needs an invalidation rule, which is
precisely the shape of M1-D.0's third acceptance condition.

---

## 6. Proposed tag

**`m2c-complete`, NOT CREATED.** Proposed only, at the commit the architect
accepts. The M1 tag `m1-complete` also remains **proposed and not created**
(assignment 016 §2), and the accepted M1 artifact `2e14dbc3…` must not carry
M2 changes.
