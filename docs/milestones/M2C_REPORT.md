# M2-C implementation report: persistent party state

**Assignment 019.** The minimal persistent party-state architecture a
traditional four-member JRPG party needs. **No combat mechanics, no
equipment effects, no status mechanics, no progression curves, no inventory,
no save/load** — §2, §4 and §10 forbid all six and none exists.

**Measured [M], from the linker [L], from the generator [G].**

Living description: `docs/architecture/PARTY_STATE.md`.

---

## 1. M2-B closure — §1

**Architectural acceptance of assignment 018-A is recorded.** The corrected
production ROM is preserved as the M2-B artifact of record:

```
4e0cc61d71f36b5d35103aa411823a4041125fbdb091d0beece51eec4da12c53
```

**The deferred 018-A regression qualification is included here**, in §8's
consolidated gate — that is what §1 directs and it is the reason this
milestone's gate is the authoritative one for both.

### `stream.s:266`, corrected — and the correction is comment-only

The comment described a single-byte attribute command as costing "six queue
bytes". It costs **five**: `Q_CMD_HEADER` plus the one payload byte, with the
terminator written past `ppubuf_len` and overwritten by the next command. The
same off-by-one 018-A corrected in `wtext_clear`'s fill, in prose this time.

**No executable streaming instruction changed, and that is verified rather
than asserted**: every changed line in `src/world/stream.s` begins with `;`,
and the production ROM rebuilt **byte-identical to `4e0cc61d…`** immediately
after the edit. §1 required exactly that.

---

## 2. What was built

| File | Segment → bank | Size | In the production ROM? |
|---|---|--:|---|
| **`src/world/party.s`** | `WORLD2` → **63, fixed** | **396 bytes** code [L] | **yes** |
| the field tables + character definitions | `WORLDRO2` → 63 | **131 bytes** [L] | **yes** |
| the party arrays | `BSS` | **81 bytes** [L] | **yes** |
| `assets/world/characters/roster.json` | resource root | content | compiled, not linked |
| generated `world_party.inc` | — | the tables above | only `party.s` includes it |
| `src/world/party_probe.s` | `WORLD2`, `BSS` | test-only | **no** |

`party_init` is called **once**, from `world_main`, before the first scene.
Nothing else in the production ROM calls the module.

---

## 3. The data architecture — §4

§4 asked for nine things to be investigated and documented. They are, in
`PARTY_STATE.md` §3 and §5; the architecture in one table:

| §4 asks about | Where it lives | Class |
|---|---|---|
| party count and membership | **derived** — `party_count` iterates occupancy | derived |
| character identity | `pty_id`, 1 byte/slot | mutable |
| current and maximum HP | `pty_hp`, `pty_hpmax`, **16-bit** | mutable |
| current and maximum MP | `pty_mp`, `pty_mpmax`, **16-bit** | mutable |
| level and experience | `pty_level` 1 byte, `pty_xp` 16-bit | mutable |
| combat statistics | `pty_atk/def/agi/mag`, **BASE values** | mutable |
| equipment identifiers | `pty_eq_wep/arm/acc`, **ids only** | mutable |
| persistent status flags | `pty_status`, 1 byte, **bits undefined** | mutable |
| character-definition resources | `chardef_*` in **fixed bank 63** | **immutable ROM** |

### The three classes, and what each decides

* **`party_count` IS A ROUTINE AND NOT A VARIABLE.** `ent_count` is a stored
  population count and CLAUDE.md records what it cost — a prefix bound skips
  every occupied slot above a hole, so the NPC freezes and then vanishes.
  Deriving the count makes that defect unrepresentable, and a test asserts a
  party of two occupying slots 0 and 3 counts as two.
* **Nothing derived is stored.** The *effective* combat statistic — base plus
  equipment — is the obvious thing to cache and it is deliberately absent,
  because §4 forbids finalizing equipment effects: there is no formula to
  cache. A host test forbids a `pty_effective_*` array appearing.
* **The name and the sprite are NOT copied into RAM.** They are properties of
  the character, read from the ROM tables through `pty_id`. §4: "Avoid
  storing duplicate values unnecessarily." A host test forbids `pty_sprite`
  and `pty_name`.
* **`hp` and `hp_max` are both stored and that is not a duplicate.**
  `party_add` reads the maximum once and writes both, because a new member
  starts full — and they diverge the moment anything changes either.
* **`hp_max` is mutable rather than derived from level**, because deriving it
  needs a progression curve §4 forbids finalizing.

### Party members are not entities, and the separation is structural

§4: "Party members must not be represented as overworld movement entities."

`party.s` names **no** `ent_*` symbol and `entity.s`, `npc.s`,
`metasprite.s` and `occupancy.s` name **no** `pty_*` symbol.
`HostPartyEntitySeparation` asserts both directions **over code with comments
stripped** — `party.s` discusses the entity table at length on purpose, and
the first version of that test failed on the very comment that documents the
separation.

---

## 4. The ROM character-definition format — §9

**Content, not engine.** Decision record 0002: the roster lives in the
**resource root** (`assets/world/characters/*.json`, exactly one file, like
the tileset and the sprite set), the asset compiler emits
`world_party.inc`, and a different game supplies its own. The axis and
capacity fixture trees carry a **symlink** to the shipped roster, for the
reason their tilesets do: a fixture must not drift onto content the engine
does not ship.

**Struct of arrays in ROM too**, matching RAM, so `party_add` reads
`lda chardef_hpmax_lo, y` with the id in Y and writes `sta pty_hpmax_lo, x`
with the slot in X — no stride arithmetic on either side.

**In a FIXED bank**, `WORLDRO2`, so the tables are read with ordinary
absolute addressing: **no switchable resource bank is consumed** and no PRG
window can be swapped out from under a read, which is the hazard that makes a
far call unsafe from inside the streamer.

**The generated file pushes its own segment**, and it has to. It is included
at the top of `party.s`, before the first `.segment`, so without `.pushseg`
the data lands in whatever segment is current — which is `CODE`, the fixed
code segment. **Measured: 86 bytes of character definitions in `CODE`** before
that was added. The *constants* stay outside the push, because ca65 is
one-pass for immediate operands and `PTY_CHAR_COUNT` must exist before
`party_add`'s `cmp #PTY_CHAR_COUNT` is assembled (CLAUDE.md §4).

### What the compiler rejects — and why there rather than at runtime

Every check is one the runtime **cannot** make: a name longer than the
8-character field or containing a glyph the production font lacks; a
duplicate name; a value outside its field; a level or HP maximum of zero; an
unknown equipment slot; a starting party that is too long, names an undefined
character, or names one twice; more than 255 characters, since an id of 255
could not be told from `PTY_EMPTY`.

**The authored roster is four characters and the starting party is two.** Two
on purpose: it is the only way the empty-slot representation is exercised on a
genuinely initialized party rather than only on a cleared one. And one
character carries **999** HP and MP, so the 16-bit fields are exercised by
**content** and not only by a test that writes them.

---

## 5. Resource ledger — §3 and §7

### THE FIRST DELIBERATE DRAW ON THE 512-BYTE RESERVATION

Every allocation up to and including M2-B came out of the **surplus above**
the reservation. M2-C is the first draw on the reservation itself, which §3
authorises and requires be charged explicitly.

| | M2-B | after M2-C | Δ |
|---|--:|--:|--:|
| zero page | 166 | **166** | **0** — §3 forbids new zero page, and none is needed |
| BSS | 589 | **670** | **+81** |
| **free internal RAM** | 525 | **444** | **−81** |
| of which the protected reservation | 512 | **431** | **−81** |
| **unreserved surplus** | 13 | **13** | **0 — untouched** |
| drawn against §3's ceiling of **124** | — | **81** | **43 not taken** |
| bank 63 code | 4,806 free | **4,410 free** | **−396** |
| bank 63 tables | — | **−131** | |
| **switchable resource banks** | — | **0** | the definitions are in a fixed bank |
| CHR | 4,272 in 6 units | **4,272 in 6 units** | **0** |

**81, not 124.** §3 forbids allocating speculative inventory buffers, quest
flags or battle working memory merely because the ceiling permits it, so
there are none. The 43 unspent bytes stay in the reservation.

**This changes what the reservation check asserts.** "At least 512 bytes stay
unallocated" would now report an authorised allocation as a violation, and a
reader who sees that once stops believing the line. `resource_report.py` and
`test_internal_ram_still_has_documented_headroom` now assert **two** things,
both stricter: the draw must stay within its authorisation, **and the
unreserved surplus must not be touched at all**.

### Measured cost

`tools/measure_party.py`, instruction level.
Evidence: `evidence/m2c-party/party_cost.txt`.

| Routine | Cycles [M] | Own stack [M] |
|---|--:|--:|
| `party_init` — **once, at boot, rendering off** | **912** | 4 |
| `party_clear` | 497 | 2 |
| `party_add` — one member, from ROM | 174 | 0 |
| `party_remove` | 150 | 2 |
| `party_count` — derives the count | 81 | 0 |
| **`party_get` 8-bit** | **87** | 3 |
| **`party_get` 16-bit** | **102** | 3 |
| **`party_put` 8-bit** | **92** | 3 |
| **`party_put` 16-bit** | **105** | 3 |
| `party_get` **refused** | 51 | 2 |

**Stack depth: 4 bytes at the deepest point**, which is `party_init`'s
`jsr party_clear` → `jsr pty_wipe_slot`. The engine's measured baseline is 12
bytes of the 256-byte page and M2-A observed 19 with banked execution; these
4 bytes **add to a caller's depth rather than fitting inside it**.

### PER-FRAME COST IN THE PRODUCTION ROM: ZERO

§7 forbids introducing per-frame party processing without a demonstrated
requirement, and there is none. `party_init` runs once at boot; nothing else
calls the module. **The exploration CPU and VRAM contracts are therefore
unchanged** — and that is re-measured rather than argued, in §8.

---

## 6. Integrity — §5

**One bounds check, in one place.** Every field read and write goes through
`party_get`/`party_put` → `pty_resolve`, the only site that validates a
member index or a field id. A bound that exists in nine routines is a bound
that is wrong in one of them.

**The hazard is real and the shape is familiar.** The arrays are 4 bytes each
and consecutive, so `sta pty_hp_lo, x` with X = 4 writes the first byte of
`pty_hp_hi` — a different field of the same member, with no fault and a
plausible-looking result. With X = 20 it leaves the party block entirely.
**Same class as 018-A's folded column: an index that is wrong but in range of
something.**

| Property | How it is held |
|---|---|
| an invalid index writes nothing | asserted over **all 2 KiB of internal RAM**, not just the party block |
| a refused `party_get` leaves `tmp4`/`tmp5` alone | poisoned to `$5A5A` first, so a refusal cannot read as a value of zero |
| a value too wide for its field is **refused, not truncated** | 300 into a one-byte field would silently store 44 |
| `PF_ID`'s **value** is validated | the engine **dereferences** it — `chardef_name`, `chardef_sprite`; the `ent_def` hazard, in a new place |
| scene load does not reset the party | `load_scene` names no party routine; host test **and** a negative control |
| the empty slot has one definition | `pty_wipe_slot`, shared by `party_clear` and `party_remove`, writing `pty_id` **last** |
| `pty_bad` saturates | a count that wrapped to zero would read as "no failures" |

**`PF_ID` is the only field whose value is checked, and that is deliberate.**
Every other field is an uninterpreted number whose meaning belongs to a
system that does not exist yet, so this module has no business having an
opinion about its range.

---

## 7. Qualification — §6

### The isolated subsystem

`make party-fixture` → `jrpg-party-fixture.nes`: the production engine plus
`src/world/party_probe.s` and **two** conditional `.ifdef ::PARTY_PROBE`
hooks in `demo.s`. `HostPartyProbeIsolation` asserts the probe is absent from
`WORLD_OWN`, that `world.inc` names none of its symbols, that all four path
overrides are present, that the fixture is built by `make all`, and that
`party_probe.o` is not in the production map.

**The probe exercises the API authentically** — real ROM code, scheduled from
`frame_count`, no input at all — and **re-verifies the whole party every 64
frames**, recomputing its expectations from the slot index and the ROM
definition tables. A probe that stashed a private copy of the expected state
would agree with itself if `party_add` and the copy were wrong in the same
way, because the same code would have written both.

**64 frames and not every frame**: a probe that dominated the frame would
make its own timing measurements useless.

### Three independent derivations of the same expected values

| | Derived from |
|---|---|
| the runtime | copies the ROM definition tables |
| `ptp_verify` | the slot index **and** the ROM tables |
| `support.party_expected_after_probe_setup` | **the authored JSON**, which is the input |

Where they disagree the JSON is right. The emulated test checks all **15
fields × 4 members** against it.

### Counts

| | |
|---|---|
| **emulated** (`tests/test_emulated_party.py`) | **39 tests** |
| **host** (3 classes in `test_host_world.py`) | **28 tests** |
| **Mesen `world-party`** | **32 checks, 0 failed**, authentic, 0 mutating calls |

### §6's checklist, and where each item is covered

| §6 requires | Covered by |
|---|---|
| party initialization | `EmulatedPartyInitialization` (4), and the probe's first check is `party_count == PTY_START_COUNT` — the only moment the authored roster is observable |
| four-member capacity | `EmulatedPartyCapacity`, `party-four-members` |
| valid and invalid member access | `EmulatedPartyBounds` (6) — **instrumented**, plus the probe's four authentic refusals |
| independent character state | `test_character_state_is_independent` — writes slot 1, asserts 0, 2, 3 unchanged |
| numeric boundary values | `EmulatedPartyNumericBounds` (6): 0, 1, 255, 256, 999, 65534, 65535 |
| persistence across repeated map transitions | `EmulatedPartyPersistence`, and `world-party` over 6 transitions |
| preservation of unrelated runtime memory | `EmulatedPartyMemoryIsolation` (5) — all of internal RAM outside the party block |
| reset behaviour | `EmulatedPartyLifecycle` — `party_clear`, and `party_init` returning the party to a new session's state |
| **zero cartridge NVRAM writes** | `EmulatedPartyNoNvram` (2), and `party-nvram-write-protected` |

### Two things I had to get right for these to mean anything

**THE STACK PAGE IS NOT "UNRELATED MEMORY".** The memory-isolation oracle
first reported a refused `party_put` as writing five bytes at
`$01F9-$01FD` — which was the test's own call mechanism and the routine's own
`jsr`. `$0100-$01FF` is scratch by definition and is excluded; the depth is
measured separately.

**"THE PARTY SURVIVED SIX TRANSITIONS" PASSES JUST AS WELL IF NO TRANSITION
HAPPENED.** That is the vacuous shape this project has found six times, so
both the emulated test and the Mesen item now collect `demo_map` on every
round and assert at least two distinct maps were visited. Measured: **6
distinct maps across 6 selector presses.**

---

## 8. The authoritative regression gate — §8

Every item below was executed and its result observed.
**This gate is authoritative for 018-A as well**, which §1 requires: its 32
tests were deferred from that assignment and are included here.

### The reconciled regression inventory

| | |
|---|---|
| command | `make test-parallel`, four workers |
| **tests expected / executed** | **1,052 / 1,052** |
| passed | **1,052** |
| failed / errored / **skipped** | **0 / 0 / 0** |
| missing / duplicated / unexpected | **0 / 0 / 0** |
| unexpected successes | 0 |
| wall clock | **1,535 s** on the slowest worker |
| **verdict** | **PASS** |

**THIS GATE WAS RUN TWICE, AND THE SECOND RUN IS THE AUTHORITATIVE ONE.**
The first reported 1,050 / 1,050 and was authoritative for the commit it ran
on — but fixing the isolated-build allowlist (§9) added two host tests
afterwards, so the tree then held 1,052. A gate that omits two tests present
in the tree is not the "full reconciled regression inventory" §8 asks for, so
it was re-run rather than reported with a footnote. Evidence:
`evidence/m2c-party/gate.log` is the 1,052-test run.

**The count accounts exactly, and that is the check that matters** — the
runner reconciles test identifiers as set algebra, where a count alone would
pass while running one test twice and omitting another:

| | |
|---|--:|
| M2-B's gate | 951 |
| **+ 018-A, deferred into this gate** | **+32** |
| + M2-C | **+67** (39 emulated, 28 host) |
| + the allowlist test, §9 | **+2** (host) |
| | **1,052** |

**Zero skips.** The party fixture is built by `make all`, so
`PartySession`'s `SkipTest` path is never taken — that is why the fixture had
to be added to `test-fixtures` and a host test asserts it.

### Sustained stability runs

The three 36,230-frame runs — player-only, two-NPC and the moving
eight-active workload — are in this inventory and passed. `HostRunTiers` pins
the count at three and names all three, and the gate recipe begins
`unset JRPG_QUICK`, so they cannot be silently skipped.

### Authentic Mesen qualification

| | |
|---|---|
| command | `make mesen-qualify` |
| **items / checks / failed** | **43 / 1,849 / 0** |
| M2-C's new item | **`world-party`**, 32 checks, **authentic**, **0 mutating calls** |
| previously | 42 items / 1,817 checks |

`world-party` reads every field straight out of RAM rather than through
`party_get` — a check that used the routine it is checking could not tell a
correct value from a consistently wrong address — and computes its expected
values in the script from the documented pattern.

### Mapper-write timing qualification

`tools/measure_water_vblank.py` on the M2-C production ROM, across the
production route and synthetic states 0, 1 and 9 over 16 phase offsets.
Evidence: `evidence/m2c-party/prod_water_vblank.txt`.

| | [M] |
|---|--:|
| rendering-enabled R0 animation writes | **1,308** |
| **writes outside vertical blank** | **0** |
| writes after a partial NMI drain | **0** |
| **minimum remaining vblank** | **111 cycles** (state 9) |
| per workload | route 113, state 0 115, state 1 113, state 9 **111** |

**Identical to M2-B, 018-A, M1-E.** M2-C adds nothing to the NMI's path and
nothing per frame, so the 111-cycle cliff is unmoved — which is the form
"preserve existing exploration CPU and VRAM contracts" takes as evidence
rather than as an assertion.

### Diagnostic and production validation, and deterministic rebuilds

| | |
|---|---|
| `make validate` | **exit 0** — complete second build, byte for byte |
| `make world-validate` | **exit 0** |

### Historical artifact integrity

Verified with `git status`, not asserted: **`release/`, `release-demo/`,
`release-engine/` and `evidence/owner-validation/` report no modification.**

| | |
|---|---|
| `release/`, `release-demo/`, `release-engine/` | **untouched** |
| `evidence/owner-validation/` — the two ROMs the owner played | **untouched**, `d1a05292…` and `529f0d26…` |
| the accepted M1 ROM `2e14dbc3…` | **recorded by hash** in `M1E_CLOSURE.md`; it is not stored as a file, so what is preserved is the record of it |
| committed M1 qualification evidence | **untouched** |

M2 changes are on `m2c-party-state` and are not in the M1 tag, which remains
**proposed and not created**.

---

## 9. Negative controls — §6

Ten in all; `tools/run_farcall_controls.sh` runs them and reports **both
halves** of each. M2-C adds three, and the must-pass halves are chosen so
that **no control can stand in for another** — the index bound, the `PF_ID`
value check and the persistence rule are three decisions in two files.

| Control | Must fail | Result | Must still pass | Result |
|---|---|---|---|---|
| **`break_party_bounds.py`** | `EmulatedPartyBounds` | **6 of 6 failed** | the valid-access control **and** the field-id refusal | **both passed** |
| **`break_party_persistence.py`** | `EmulatedPartyPersistence` | **2 failed** | `EmulatedPartyBounds` **and** `EmulatedPartyInitialization` | **both passed** |
| **`break_party_id_validation.py`** | the undefined-id refusal | **failed** | the defined-id control **and** the width refusal | **both passed** |
| `break_wtext_column.py` | column 32 at row 29 | failed | the row cases **and** the legal edge | both passed |
| `break_wtext_range.py` | the row-30 refusal | failed | the legal edge | passed |
| `break_wtext_base.py` | `EmulatedProductionText` | failed | `…TextLimits` | passed |
| `break_wtext_no_refusal.py` | `…TextQueuePressure` | failed | `…TextLimits` | passed |
| `break_farcall_no_restore.py` | the bank is restored | failed | the return value survives | passed |
| `break_farcall_wrong_bank.py` | the banked data read | failed | the bank is restored | passed |
| `break_farcall_return_context.py` | the return value survives | failed | the bank is restored | passed |

**Each M2-C control has TWO must-pass halves, and that is what separates
them.** The index bound lives in `pty_resolve`, the `PF_ID` value check in
`party_put`, and the persistence rule in `demo.s` — three decisions in two
files. Removing the index bound must leave the **field-id** refusal passing;
removing the id check must leave the **width** refusal passing; adding the
initializer to `load_scene` must leave **every bound** passing. A control
that failed all three would prove only that the suite notices a broken build.

### `break_party_persistence.py` is the one that matters most

It makes exactly the mistake §5 exists to prevent — a `jsr party_init` in
`load_scene` — and **`EmulatedPartyInitialization` still passes under it**,
because a *new* session is still initialized correctly. The defect is that it
is initialized again, later, discarding everything. That is why the
persistence test has to walk through transitions rather than check the party
once at boot.

### The controls failed to BUILD first, and that is recorded

`tools/isolated_build.sh` maps a make target to the ROM name it produces and
**refuses an unknown one** — correctly and loudly. `party-fixture` was not in
its allowlist, so all three M2-C controls reported `BUILD FAILED` rather than
a verdict. **A control that cannot build reports nothing useful**, so
`HostIsolatedBuildTargets` now requires every `*-fixture` target in the
Makefile to be in that allowlist, and the ROM names to agree. The driver also
gained a name filter, so re-checking three controls no longer means
rebuilding ten.

---

## 10. Production ROM identity — §9

| | |
|---|---|
| M1 closure, owner-accepted | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| after M2-A | `e61305e9098373ad13742e47198bb0a2343ee5b46c130b97f76328cd88ca8954` |
| after M2-B | `5b4c6ce44feeb86d695a8e581d9055c8367884115fc72870e1e186a798e8a779` |
| after 018-A | `4e0cc61d71f36b5d35103aa411823a4041125fbdb091d0beece51eec4da12c53` |
| **after M2-C** | **`97384f50d1063c4c78aaa5c2b2c4062353aacfae82321f5c851b83d179561a17`** |

Test-only builds: party fixture `8a512427…`, text `dcbe441f…`, probe
`c8b8df8f…`, axis `218b6ce5…`, capacity `d996dc46…`.

**The axis and capacity fixtures changed and that is correct**: they are
recursive `$(MAKE) world` builds, so they contain `party.o`, and their
resource trees gained the roster symlink.

### Appearance, and whether an owner evaluation is warranted

**Unchanged, and no owner evaluation is warranted.** Nothing in the
production ROM reads party state: `party_init` runs once at boot and no other
caller exists. The additions are 527 bytes of bank 63, 81 bytes of RAM and a
boot-time initializer — none of which draws a pixel. There is no party
interface to look at, which is exactly what an owner evaluation would be
for.

---

## 11. Decisions that should precede battle-scene implementation — §9

Recorded because §9 asks, and each is a thing M2-C deliberately did not
decide.

1. **The effective-statistic derivation.** Base plus equipment is the first
   thing a battle needs and the first thing §4 forbids finalizing. It
   determines whether an effective value is computed per use or cached — and
   if cached, it is the first *derived* value in RAM and needs an
   invalidation rule. M1-D.0's third acceptance condition is the precedent:
   `ent_beh`'s cache has one initialization point, no invalidation point and
   no runtime check, **deliberately**.
2. **Whether battle working memory overlays exploration state.**
   `M2_MEMORY_LEDGER.md` §5.2 sizes the battle region at ~210 bytes against
   exploration's 533, but **assignment 017 §1 decided against stack-page
   reuse** and no overlay mechanism exists. Party state is deliberately
   outside any overlay, which is what lets a battle read it; the *rest* of a
   battle's memory is undecided.
3. **The remaining reservation is 431 bytes and the surplus is still 13.** A
   battle scene drawing on the reservation needs the same explicit
   authorisation M2-C needed. The 43 bytes M2-C did not take are not reserved
   for anything.
4. **One far call per frame already exceeds the unreserved margin.** The
   144-cycle figure in `BANKED_EXECUTION.md` has not changed, and a battle
   scene is the first plausible user of scene-level banked execution.
   **Nesting remains unqualified.**
5. **Text over a battle scene is the renderer's qualified case and the
   combined text-and-streaming workload is not.** `TEXT_RENDERING.md` §5a: a
   battle does not stream, so the renderer is qualified there — which makes a
   battle interface the right first caller, and makes the unqualified
   combination avoidable rather than a blocker.
6. **Status flag bit meanings.** One byte per member of storage exists with
   no semantics. Whatever assigns them should also decide whether a status
   survives a battle, because that is what makes the field persistent rather
   than battle-local.

---

## 12. Known limitations

1. **Nothing reads party state in the production ROM.** `party_init` runs at
   boot and no other caller exists. Like the far-call trampoline and the text
   renderer, the capability is shipped and qualified on a test-only build.
   That is deliberate and it is the honest status.
2. **Status flag bits, equipment effects and progression are undefined** —
   storage without semantics, per §4.
3. **No inventory, no save/load** — §10.
4. **`party_count`'s result is not an iteration bound**, and nothing enforces
   that beyond the documentation and a test that a hole is counted correctly.
5. **Four members is a compiled constant, not a parameter.** `PTY_MAX` is the
   stride between the halves of a 16-bit field, so raising it changes the
   accessor and the RAM ledger.
6. **A pre-existing linker warning is untouched.** `ld65` reports an address
   size mismatch for `npc_refused` and `npc_tier2` — exported `zeropage`,
   imported `absolute`. **Present at `5316382` too**, verified by building
   the baseline, so it is not M2-C's; it is reported rather than fixed
   because it is NPC code outside this assignment's scope.
7. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here.
