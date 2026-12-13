# Persistent party state

**The living description of `src/world/party.s`, the party RAM arrays and the
ROM character-definition format.** Published for assignment 019 §4, §5 and §9.

Minimal and reusable: up to four members, each with identity, HP, MP, level,
experience, base combat statistics, equipment identifiers and status flags.
**No combat mechanics, no equipment effects, no status mechanics, no
progression curves, no inventory and no save/load** — §2, §4 and §10 forbid
all six and none exists.

---

## 1. What it is, and what it is independent of

§2 requires party state to survive scene changes **independently of
exploration entities and future battle working memory**. Three different
things, and keeping them apart is the architecture:

| | Lifetime | Where |
|---|---|---|
| **the entity table** (`ent_*`) | rebuilt on every scene load from the map's authored NPC records | internal RAM, exploration |
| **party state** (`pty_*`) | written once at new-session initialization, then only by whatever changes it | internal RAM, **never overlaid** |
| **battle working memory** | does not exist; scene-specific and overlayable when it does | the overlay region, `M2_MEMORY_LEDGER.md` §5.2 |

**A party member is not an entity.** §4 is explicit, and the separation is
structural rather than a convention: `party.s` names no `ent_*` symbol and
`entity.s`, `npc.s`, `metasprite.s` and `occupancy.s` name no `pty_*` symbol.
`HostPartyEntitySeparation` asserts both directions, over code with comments
stripped — `party.s` discusses the entity table at length on purpose.

**`load_scene` never touches party state.** That is the whole of §5's
persistence requirement, and it is pinned two ways: a host test asserts
`load_scene` names no party routine, and `tools/break_party_persistence.py`
adds the call to prove the emulated tests notice.

---

## 2. The memory layout

**89 bytes, and they were the first deliberate draw on the 512-byte gameplay
reservation.** Every allocation before M2-C came out of the *surplus* above
the reservation; this one does not.

> **THIS SECTION SAID 81 UNTIL M2-F.1's CLOSURE, AND 81 WAS RIGHT WHEN IT WAS
> WRITTEN.** M2-C allocated 81; assignment 022-C §8 then authorised **eight
> further bytes** for RESISTANCE and LUCK, which M2-F.1 drew. The figure of
> record is **89**, and the eight are counted here rather than left as an
> addendum somewhere else.

| | M2-C | **after M2-F.1** |
|---|--:|--:|
| free internal RAM before | 525 | — |
| the party arrays | 81 | **89** |
| free internal RAM after | 444 | **420** |
| remaining protected reservation | 431 | **407** |
| cumulative reservation draw | 81 of 124 | **105 of 124** |
| **unreserved surplus** | 13 — untouched | **13 — untouched** |
| **not taken** | 43 | **19** |

**§3 approved 124 and the cumulative draw is 105.** The remaining 19 are
deliberately *not* taken: there is no inventory buffer, no quest-flag region
and no battle working memory, because §3 forbids allocating them merely
because the ceiling permits it. `resource_report.py` asserts the draw stays
inside its authorisation **and** that the surplus is not consumed.

### 2a. What the 89 bytes are

| group | arrays | bytes |
|---|---|--:|
| identity and progression | `pty_id`, `pty_level`, `pty_xp_lo/hi` | 16 |
| **the six base statistics** | `pty_atk`, `pty_def`, `pty_agi`, `pty_mag`, **`pty_res`**, **`pty_lck`** | **24** |
| equipment identifiers | `pty_eq_wep`, `pty_eq_arm`, `pty_eq_acc` | 12 |
| persistent status | `pty_status` | 4 |
| HP and MP, current and maximum | `pty_hp_lo/hi`, `pty_hpmax_lo/hi`, `pty_mp_lo/hi`, `pty_mpmax_lo/hi` | 32 |
| **the refusal counter** | `pty_bad` | **1** |
| **total** | | **89** |

**THE REFUSAL COUNTER IS PART OF THE 89 AND IS EASY TO FORGET.** `pty_bad`
is a single saturating byte, not an array, and it is the only one of the 89
that is not per-member.

### 2b. Where RES and LCK sit, and why they are not beside the others

**At the END of BSS, after `bt_ehit`** — not adjacent to `pty_mag` where they
belong logically. Declaring them beside the other statistics **relocated
twenty-four `bt_*` addresses by eight bytes** (`bt_phase` `$069E` → `$06A6`),
which `HostBaselineRamAddresses` caught on all twenty-four and which 022-C
§18 makes a stop condition. The accepted inherited addresses are preserved
precisely because the eight bytes went to the end.

`ram_world.s` asserts their placement: `pty_lck` immediately follows
`pty_res`, both lie **past every 16-bit party array** so neither can fall
between a low and a high half, both lie past `bt_ehit`, and both lie outside
the scene overlay.

### 2c. The accessor interface is seventeen fields

`PF_COUNT` is **17**: the fifteen M2-C fields plus `PF_RES` (15) and
`PF_LCK` (16), appended so every inherited field id keeps its value.
`pty_resolve` is still the single validation site and still checks `PF_ID`'s
**value** as well as its index, because the engine dereferences it.

### 2d. Persistent authority against battle-local snapshots

**`pty_hp_*` and `pty_mp_*` are the authority and nothing else is.** The
battle's `cb_hp_lo/hi` is a snapshot taken at initialization and discarded
with the scene; `EmulatedCombatPartyPersistence` asserts that a whole battle
— entry, formation replacement, environment change and exit — writes **no
persistent party byte at all**.

**There is no `cb_mp_*` and that is deliberate**: no mechanic spends MP, so
the model declares HP alone, and the same test asserts the symbol's absence
so a future mirror cannot appear unnoticed.

The six `cb_e*` effective statistics are likewise battle-local. They equal
the base values today because §4 forbids finalizing equipment effects, and a
test pins that identity so that adding a formula cannot silently do nothing.

### Struct of arrays

```
pty_id[4]        pty_level[4]     pty_atk[4]       pty_def[4]
pty_agi[4]       pty_mag[4]       pty_eq_wep[4]    pty_eq_arm[4]
pty_eq_acc[4]    pty_status[4]                                  40 bytes

pty_xp_lo[4]  / pty_xp_hi[4]      pty_hp_lo[4]  / pty_hp_hi[4]
pty_hpmax_lo[4] / _hi[4]          pty_mp_lo[4]  / pty_mp_hi[4]
pty_mpmax_lo[4] / _hi[4]                                        40 bytes

pty_bad                                                          1 byte
```

**Struct of arrays, not array of structs**, for the reason the entity table
is: `lda pty_hp_lo, x` with the member index in X is one instruction, where a
record stride needs a multiply. The cost is that a 16-bit field is two arrays.

**The two halves of a 16-bit field must be adjacent, low first**, because
`party_get` reaches the high byte at `base + PTY_MAX`. That is an invariant of
the accessor, not a convention, so `ram_world.s` **asserts** it — separate a
pair and the build fails rather than the field silently reading another
field's bytes, with every value still looking plausible.

**No zero page.** §3 forbids new zero-page allocation without approval and
nothing here needs it: the accessor reaches every array through a pointer it
builds from a table, so an absolute base costs the same as a zero-page one.

---

## 3. Mutable state, immutable definition, derived value

§4 requires the three be distinguished. They are, and the distinction decides
what is stored:

| Class | Example | Where it lives |
|---|---|---|
| **mutable state** | current HP, level, XP, equipment ids, status | the RAM arrays |
| **immutable definition** | starting HP maximum, the character's name, its sprite | ROM, `chardef_*` |
| **derived** | *effective* attack = base + equipment; a level-up's HP gain | **nowhere — it does not exist yet** |

**Nothing derived is stored, and nothing is stored twice.**

* **The name and the sprite reference are NOT copied into RAM.** They are
  properties of the character, read from the ROM tables through `pty_id`
  whenever needed. A `pty_sprite` array would be a second copy of a value the
  definition already holds, and a host test forbids one.
* **`hp` and `hp_max` are both stored and that is not a duplicate.**
  `party_add` reads the maximum once and writes it to both, because a new
  member starts at full HP — and the two diverge the moment anything changes
  either.
* **The four combat statistics are stored as BASE values.** The *effective*
  statistic, base plus equipment, is derived — and §4 forbids finalizing
  equipment effects, so the derivation does not exist and there is nothing to
  store. A `pty_effective_atk` array would be a cache of a formula nobody has
  written.
* **`hp_max` is mutable rather than derived from level**, because deriving it
  would need a progression curve and §4 forbids finalizing one. Whatever
  progression system arrives writes this field.

---

## 4. The ROM character-definition format

**Content, not engine.** Decision record 0002: the definitions live in the
**resource root** (`assets/world/characters/*.json`, exactly one file, like
the tileset and the sprite set) and a different game supplies its own. The
asset compiler emits `build/generated/world_party.inc`, which only `party.s`
includes.

| Table | Width | Meaning |
|---|---|---|
| `chardef_start_id[]` | 1 | the starting roster, in **slot** order |
| `chardef_level[]` | 1 | starting level |
| `chardef_hpmax_lo/hi[]` | 2 | starting HP maximum |
| `chardef_mpmax_lo/hi[]` | 2 | starting MP maximum |
| `chardef_atk/def/agi/mag[]` | 1 each | starting base statistics |
| `chardef_eq_wep/arm/acc[]` | 1 each | starting equipment **identifiers** |
| `chardef_sprite[]` | 1 | metasprite frame set |
| `chardef_name[]` | 8 per character | space padded, fixed stride |

**A definition carries starting values and nothing a formula would need** —
no growth curve, no equipment effect, no status duration. §4 forbids
finalizing those.

**IN A FIXED BANK.** The tables are in `WORLDRO2`, bank 63, so they are read
with ordinary absolute addressing. **No switchable resource bank is consumed**
and no PRG window can be swapped out from under a read — which is the hazard
that makes a far call unsafe from inside the streamer
(`BANKED_EXECUTION.md`).

**The generated file pushes its own segment.** It is included at the top of
`party.s`, before the first `.segment`, so without `.pushseg` the tables land
in whatever segment is current — which is `CODE`. Measured: **86 bytes of
character definitions in `CODE`** before that was added. The *constants* are
deliberately outside the push, because ca65 is one-pass for immediate
operands and `PTY_CHAR_COUNT` must be defined before `party_add`'s
`cmp #PTY_CHAR_COUNT` is assembled (CLAUDE.md §4).

### What the compiler rejects, and why there rather than at runtime

Every check below is one the runtime **cannot** make. `party_add` bounds the
character id it is handed, but it cannot know whether an authored HP exceeds
the field or whether a name contains a glyph the font lacks — those are
build-time facts, and an author wants them as build errors.

* a name longer than 8 characters, or containing anything outside the
  production font's ASCII 32–94 repertoire (it would render as a space);
* two characters with the same name — the starting roster names them by name;
* `hp_max`, `mp_max` outside 0–65535; `level`, the statistics, the equipment
  ids and the sprite outside 0–255;
* `level` or `hp_max` of zero for a defined character;
* an unknown equipment slot — M2-C defines exactly weapon, armor, accessory;
* a starting party longer than `PTY_MAX`, naming an undefined character, or
  naming one twice;
* more than 255 characters, since an id of 255 could not be told from
  `PTY_EMPTY`.

---

## 5. The interface

```
party_init      new session: clear, then instantiate the authored roster.
                CALLED ONCE, from world_main, before the first scene.
party_clear     every slot empty.
party_count  -> A = occupied slots.
party_slot_ok   X = slot      -> C clear if the INDEX is in range.
party_occupied  X = slot      -> C clear if in range AND occupied.
party_add       A = char id, X = slot -> instantiate from ROM.
party_remove    X = slot      -> wipe the record, slot becomes empty.
party_get       A = field, X = slot -> tmp4/tmp5 = value.
party_put       A = field, X = slot, tmp4/tmp5 = value.
```

**Carry clear on success, carry set on refusal, every refusal counted in
`pty_bad`, saturating.** One counter, because there is one cause: an
out-of-range member index, field id or field value is a programming error.
Nothing about party state is queued, so there is no equivalent of
`wtext_refused`.

**`party_occupied` returning C set for an empty but valid slot is not a
refusal and is not counted.** Asking whether a slot is occupied and being
told "no" is an answer, not a bug.

### Field ids and widths

| Field | Id | Bytes | Range |
|---|--:|--:|---|
| `PF_ID` | 0 | 1 | a defined character, or `PTY_EMPTY` (`$FF`) |
| `PF_LEVEL` | 1 | 1 | 0–255 |
| `PF_XP` | 2 | **2** | 0–65535 |
| `PF_HP` | 3 | **2** | 0–65535 |
| `PF_HP_MAX` | 4 | **2** | 0–65535 |
| `PF_MP` | 5 | **2** | 0–65535 |
| `PF_MP_MAX` | 6 | **2** | 0–65535 |
| `PF_ATK` … `PF_MAG` | 7–10 | 1 | 0–255 |
| `PF_EQ_WEAPON` … `PF_EQ_ACCESSORY` | 11–13 | 1 | 0–255, **0 = nothing equipped** |
| `PF_STATUS` | 14 | 1 | bit meanings **not defined** — §4 |

**An 8-bit field returns `tmp5` = 0**, so a caller may always read both bytes
and treat every field as 16-bit. That is what makes a generic reader — a
status display, a battle screen — possible without a per-field case.

**`PTY_MAX` = 4** and **`PTY_EMPTY` = `$FF`**, chosen for the reason
`ENT_FREE` is: a power-on RAM fill of `$FF` reads as "empty" rather than as a
plausible member, so a missing initializer cannot look like a valid party.

**`party_count` is a routine and not a variable.** `ent_count` is a stored
population count and CLAUDE.md records what it cost — a prefix bound skips
every occupied slot above a hole, so the NPC freezes and then vanishes.
Deriving the count makes that defect unrepresentable. **Nothing may iterate on
its result either:** a party of two can occupy slots 0 and 3. Iterate the
whole table and skip empty slots.

### Scratch and clobbers

Main thread only, callers own the scratch — the same contract `wtext.s` has.
**Nothing here may be called from the NMI.**

| Routine | Clobbers |
|---|---|
| `party_get` / `party_put` | A, X, Y, `ptr`; **`tmp4`/`tmp5` are the value** |
| `party_add` | A, Y; **preserves X** |
| `party_remove`, `party_clear` | A, X |
| `party_count` | A, X, Y; the count is in A |
| `party_init` | A, X, Y, `cnt0`, `ptr` |

**`party_init` keeps its loop counter in `cnt0`, not X**, because it calls
`party_add` and CLAUDE.md §3's first rule is not to keep a loop counter in X
or Y across a `jsr`. `party_add` does preserve X — and a test says so — but a
caller that depends on that is one edit away from the PRG-bank-test defect.

---

## 6. Integrity: one bounds check, in one place

§5: "Prevent invalid indices from modifying adjacent memory."

**Every field read and write goes through `party_get`/`party_put`, which go
through `pty_resolve`, which is the only place a member index or a field id is
validated.** A bound that exists in nine routines is a bound that is wrong in
one of them.

**The hazard is real and the shape is familiar.** The arrays are 4 bytes each
and consecutive, so `sta pty_hp_lo, x` with X = 4 writes the first byte of
`pty_hp_hi` — **a different field of the same member, with no fault and a
plausible-looking result**. With X = 20 it leaves the party block entirely.
This is the same class as 018-A's folded column: an index that is wrong but in
range of *something*.

**A refused request writes nothing anywhere** except its own counter, and an
emulated test asserts that over **all of internal RAM** — not just the party
block. A refused `party_get` also leaves `tmp4`/`tmp5` alone, so a caller that
pre-set them cannot mistake a refusal for a value of zero.

**A value that does not fit its field is refused, not truncated.** Writing 300
to a one-byte field would silently store 44.

### `PF_ID` is the one field whose VALUE is validated

Because the engine **dereferences** it — `chardef_name`, `chardef_sprite` — so
an id past `PTY_CHAR_COUNT` would read past the ROM tables. That is exactly
the hazard CLAUDE.md records for `ent_def`: a resolver must bound the index it
was handed.

Every other field is an uninterpreted number whose meaning belongs to a system
that does not exist yet, so this module has no business having an opinion about
its range.

**`party_add` is the sanctioned way to populate a slot.** Writing `PF_ID`
directly is legal and bounded, but it leaves the rest of the record as it
was — a half-built member.

### The empty slot has one definition

`pty_wipe_slot` zeroes every field and writes `pty_id` **last**, and both
`party_clear` and `party_remove` use it, so the two cannot drift. Every field
is zeroed rather than just the id: a removed member's HP left lying in the
array is a value a future reader could find and believe.

`party_clear` does **not** clear `pty_bad` — a diagnostic count survives the
party being rebuilt, and only reset clears it.

---

## 7. Lifecycle

| | |
|---|---|
| **new-session initialization** | `party_init`, once, from `world_main`, **before the first `load_scene`** |
| **valid member indices** | 0 … `PTY_MAX` − 1, i.e. 0–3 |
| **empty-slot representation** | `pty_id` = `PTY_EMPTY` (`$FF`), rest zeroed |
| **valid character identifiers** | 0 … `PTY_CHAR_COUNT` − 1, from the compiled roster |
| **persistence across map transitions** | total: `load_scene` names no party routine |
| **reset** | `reset_handler` clears RAM; `party_init` then rebuilds from the roster |

**`party_init` is not a load.** There is no save system and §5 forbids
implementing one; a new session always begins from the authored roster, which
is exactly what a save system would later replace. Calling it again returns
the party to a new session's state, which is what makes it a *new-session*
initializer.

**A starting roster shorter than `PTY_MAX` is legal** and leaves the remaining
slots `PTY_EMPTY`. The authored demo roster is **two** members precisely so
that the empty-slot representation is exercised on a genuinely initialized
party and not only on a cleared one.

### What a battle scene will need from this

Recorded now because §9 asks which decisions should precede battle
implementation:

* **read access to every field of every member**, which `party_get` already
  provides and which needs no bank switch — `party.s` and the definitions are
  both in fixed bank 63;
* **party state must not be in the overlay region**, and it is not;
* **the effective-statistic derivation** — base plus equipment — is the first
  thing a battle needs and the first thing M2-C deliberately does not define;
* **a battle writes HP, MP and status back**, through `party_put`, which is
  why the accessor validates rather than trusting its caller.

---

## 8. Known limitations

1. **Nothing reads party state in the production ROM.** `party_init` runs at
   boot and no other caller exists. Like the far-call trampoline and the text
   renderer, the capability is shipped and qualified on a test-only build.
2. **Status flag bits are undefined.** The field is one byte of storage; §4
   forbids finalizing status mechanics.
3. **Equipment is identifiers only.** No effect table, no stat modification,
   no slot-compatibility rule.
4. **No inventory, no progression, no save/load.** §10.
5. **`party_count`'s result is not an iteration bound**, and nothing enforces
   that beyond the documentation and the test that a hole is counted
   correctly.
6. **Four members is a compiled constant, not a parameter.** `PTY_MAX` is used
   as the stride between the halves of a 16-bit field, so raising it is a
   change to the accessor and to the RAM ledger, not a constant edit.
7. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here.
