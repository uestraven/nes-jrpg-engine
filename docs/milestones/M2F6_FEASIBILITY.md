# M2-F.6 / 026-B — executable Resonance feasibility, and the consolidated resource request

**Assignment:** 026-B, the authorized consolidated executable feasibility work
package. **Branch:** `m2f6-resonance`. **Status:** complete; the request in §8
needs Headquarters authorization before 026-C can begin.

**Everything below was measured on `build/jrpg-resonance-fixture.nes`, an
ISOLATED TEST BUILD.** It is not a production candidate — 026 §4 authorizes
measurement only, and the distinct artifact name is the first line of that. No
figure here may be quoted as a production measurement.

**The accepted production ROM is unchanged and that was verified, not
assumed:** a clean `make world` after all of this work reproduces
`e827681ba8e152675b6f696cee645b215363d83ac9e724f701615243bd620b1d`
byte-identically. The feasibility build gets its own artifact name, generated
directory, object directory, generator flag and assembler define — five
overrides, where CLAUDE.md's existing rule names four.

---

## 1. What was built

| Piece | Where | Gate |
|---|---|---|
| The mechanic | `src/world/combat_reso.s`, bank 5, **392 bytes** | linked only by `make resonance-feasibility` |
| Four call sites | `combat_resolve.s` ×3, `combat_sched.s` ×1, **12 bytes** | `.ifdef ::RESONANCE_FEASIBILITY` |
| The presentation | `src/world/battle.s`, bank 4, **net +77 bytes** | `.ifdef ::RESONANCE_FEASIBILITY` |
| The resources | `tools/gen_world_assets.py` + `assets/world/battle/resonance.marks`, bank 6 **+50 bytes**, CHR **48 bytes** | `--resonance` |
| The measurement | `tools/measure_resonance.py` | — |
| Test support | `support.ResonanceSession`, `support.require_resonance_build` | — |

`make resonance-feasibility` is the target; `resonance-fixture` is its
underlying name and is in `tools/isolated_build.sh`'s allowlist, because
CLAUDE.md requires that in the same change and `HostIsolatedBuildTargets`
caught its absence immediately.

---

## 2. The design, and the three places it differs from the historical proposal

### 2.1 A mark's type is the ability's authored ELEMENT

`bt_abil_elem` has been emitted since 025-C and indexes `battle.json`'s own
`elements` list — none, fire, ice, bolt, wind, earth, light, dark. Making the
mark an element rather than a new enumeration has four consequences, every one
of them measured rather than argued:

* the milestone adds **three** ability tables instead of four — 42 bytes of
  bank 6 rather than 56;
* element 0 is `none`, so **zero can mean "no mark" in both new tables without
  a second sentinel**;
* R18's "visibly identifiable, and types distinguishable" gets a per-type axis
  for free: one sigil per element rather than one generic indicator;
* R20's "combinations are resource-defined" is satisfied by a pair of authored
  element names in an `apply` and a `react` record, with no new concept.

### 2.2 Creator identity is PACKED, at zero new RAM

R05 and R19 need a creator identity that M2-F.5 stores nowhere. Eight more
overlay bytes is the obvious answer and the overlay's 42 spare bytes are
PROTECTED, so they would need authorization like any other draw. `CB_MAX` is 8,
which is three bits; the round needs two; so `cb_mark_meta` carries both:

```
bits 0-2  the creator's combatant slot, 0..7
bits 3-4  the round of application, modulo 4
bits 5-6  unused
bit  7    MARK APPLICATION PENDING
```

`ram_world.s` is **untouched**. There is no `.res` change, no new `=` alias,
no new overlay byte and no new zero-page byte. **`CBV_SIZE` is still 246 and
the 42 spare bytes are still spare.**

**The round is modulo 4 and not a parity bit** because `ram_world.s` has said
"mark expiry reads it modulo 4" since the field was reserved, and two bits are
strictly safer: with one bit the sweep can only ask "is this the other
parity", which an age of 1 and an age of 3 both satisfy, so a mark that
outlived its boundary would live for ever. Two bits let the sweep compute an
AGE and expire anything two rounds old or more, which is self-correcting.
`cb_round` is one byte and `inc` wraps at 256; the age is a **masked**
difference, so the wrap is not a special case — modular subtraction is exact in
any modulus dividing 256. That is the "round-counter wraparound" control's
subject and it is handled by construction rather than by a test.

### 2.3 Bit 7 is a deliberate overload, and 026 §9's own ordering forced it

§9 puts the Resonance claim and the reaction **before** the primary HP mutation
— the reaction scales the magnitude, so it has to — and puts mark application
**after** the status rider. So the verdict reached in `reso_evaluate` has to
survive `apply_hp`, the `bt_ehit` accumulation and `status_apply`, across which
no register survives and during which `cmb_a` is not the caller's.

`act_res_done` cannot carry it. Addendum §1.5a sets that bit **on entry to** the
evaluation, so by the time mark application runs it reads "claimed" — which is
equally true of a second entry against the same target, and is therefore no
longer a verdict. One more overlay byte would carry it. Bit 7 of a byte that
belongs to the same combatant carries it for nothing, and it composes correctly
with the two things that clear the field: `clear_volatile`'s zeroing and R19's
KO clear. **A target killed by the very entry that claimed the evaluation
therefore acquires no mark**, which is what R19 wants and which falls out of the
overload rather than needing a check of its own — confirmed by measurement in
§5.1, where it fired on the first attempt and looked like a defect until the
HP was read.

This is reported rather than smoothed over because it is a place the
delegation's ordering and the addendum's wording cannot both be satisfied with
the reserved state alone. **If Headquarters prefers an explicit byte to an
overloaded bit, it costs one of the 42 protected overlay bytes and about six
bytes of bank 5.**

---

## 3. The resource measurement

All four bank figures were re-derived from `ld65`'s map, not estimated.

| Bank | Accepted | Feasibility | **Delta** | Ratified ceiling | After |
|---|---|---|---|---|---|
| 4 — presentation | 3,898 | 3,975 | **+77** | 3,898 | **77 over** |
| 5 — combat execution | 4,959 | 5,363 | **+404** | 4,959 | **404 over** |
| 6 — battle resources (window B) | 3,805 | 3,855 | **+50** | 4,100 | inside, **245 left** |
| 63 — fixed | 4,269 | 4,269 | **0** | 4,269 | unchanged |
| 62 — fixed | 6,879 | 6,879 | **0** | — | unchanged |

**Bank 5's +404 is 392 bytes of module and 12 bytes of call site** — four
`jsr`s at three bytes each. Per routine, from `ld65`'s debug file:

| Routine | Bytes | What it is |
|---|---:|---|
| `reso_mark` | 108 | application: the probability, the cap, the group penalty, the draw, the two stores |
| `reso_bonus` | 93 | the reaction magnitude: a 16×4-bit shift-add and a shift back |
| `reso_evaluate` | 73 | the claim and the reaction qualification |
| `reso_expire` | 48 | the round-boundary sweep over eight slots |
| `reso_pack` | 20 | compose creator + round |
| `reso_claimed` / `reso_claim` / `reso_bit` | 33 | `act_res_done` as a bitmask |
| `reso_clear_mark` | 11 | one definition, three callers |
| `reso_creator` | 6 | extract the creator |
| **total** | **392** | |

**Bank 4's +77 is 60 bytes of `bt_draw_marks` and 36 of `bt_mark_pos_any`,
less the 19 bytes the single-enemy `bt_mark` draw gave back.**

**Bank 6's +50 is `bt_abil_mbase`, `bt_abil_react` and `bt_abil_rbonus` at 14
bytes each, plus `bt_mark_tile` at 8** — one entry per element, not per sigil,
so the runtime indexes it with what `cb_mark` already holds and no second
mapping exists to disagree with the first.

**CHR costs 48 bytes and allocates nothing new.** Three 8×8 sigils at 16 bytes
each land inside the sprite pattern table's existing four-unit reservation, at
tile indices **242, 243, 244** — 240 and 241 are the two existing indicators.
The total CHR image is **byte-identical in size** and **11 tile indices and 176
bytes remain**, which is room for the other four elements at 16 bytes and one
index apiece should 026-D author them.

**RAM: zero.** `git diff` shows `src/world/ram_world.s` untouched. No `.res`,
no new alias, no new zero-page byte. Committed RAM stays 1,628 of 2,048, the
draw stays 105 of 124, and the 13-byte surplus is intact.

---

## 4. The one resource lever that was measured rather than argued

`reso_bonus` is **93 bytes — 24% of the module** — for a 16-bit × four-bit
multiply. The alternative was built and measured, not estimated: expressing the
bonus as a **shift count** instead of sixteenths makes it **46 bytes**, and
bank 5 finishes at 5,316 instead of 5,363.

| Variant | `reso_bonus` | Bank 5 total | Bonuses it can express |
|---|---:|---:|---|
| sixteenths (built) | 93 | 5,363 (**+404**) | any of 1/16 … 15/16, i.e. 6.25% to 93.75% in 6.25% steps |
| shift count | 46 | 5,316 (**+357**) | 50%, 25%, 12.5%, 6.25% only |

026 §9's provisional offensive reaction bonus is 25–50%. The shift variant
reaches **both endpoints exactly and nothing between them**; the sixteenths
variant reaches 25%, 31.25%, 37.5%, 43.75% and 50%. **47 bytes of bank 5 is the
price of a tunable reaction bonus**, and since final balance tuning is out of
this milestone's scope while the parameters are provisional, the choice is
Headquarters'. The built variant is the sixteenths one, because a balance pass
that can only pick two values is a balance pass with no room in it.

---

## 5. The functional demonstration

`tools/measure_resonance.py` runs four checks, each labelled authentic or
instrumented, because they are different kinds of claim. All four **PASS** on
the fixture.

### 5.1 A — battle entry leaves every mark at the sentinel. AUTHENTIC

`cb_mark` reads **`$FF` in all eight slots** after `clear_volatile`. This is
the first time anything has read the byte: it has been write-only since
M2-F.1, and "a write-only byte's lifecycle is an assumption until something
reads it" has been true here four times. The existing initialization is
**correct**, and `cb_mark_meta`'s zeroing is correct too.

### 5.2 B — an applier marks its target. AUTHENTIC

Driven through the real menu, with the ability chosen from the acting
character's **authored list** rather than by menu row. WREN (slot 3) cast FLAME
at THE WARDEN:

```
cb_mark[4] = 1 (fire)   cb_mark_meta[4] = $13
  creator 3  = the actor            (R05)
  round   2  = cb_round & 3 = 2     (R02's clock)
  pending    clear                  (consumed by the application itself)
```

### 5.3 C — the reaction. INSTRUMENTED, and said so

The mark is **planted**: reaching a reactor's turn with a compatible mark
standing depends on initiative, and 026-B is about cost and correctness rather
than about the scheduler. The plant is exactly what `reso_mark` writes — the
element, and a creator that is not the actor.

ROWAN (slot 0) then cast LUNGE, which reacts to fire at 8/16:

| | |
|---|---|
| magnitude at `ACT_STAGE_APPLY` | **6** |
| magnitude at `ACT_STAGE_PLAY` | **9** — exactly `6 + 6×8/16` |
| enemy HP | fell by **9**, so the SCALED figure is what `apply_hp` wrote |
| `act_flags` | `$98` = `AF_MSG_PENDING │ AF_APPLIED │ **AF_REACTION**` |
| `cb_mark[4]` | **`$FF`** — consumed (R08) |
| `cb_mark_meta[4]` | **`$00`** — the creator metadata went with it |
| RNG draws across the action | **+2**, the accuracy and critical rolls the action would have taken anyway — **the reaction itself drew nothing** (R12) |

### 5.4 D — expiry at the round boundary. INSTRUMENTED

A mark planted **two rounds old** is removed by the very next boundary: round 2
→ 3, mark `$01` → `$FF`. Planting it at the current round would need two
boundaries and the check would be measuring the scheduler's pace rather than
the sweep.

---

## 6. The cycle cost

Instruction-level, attributed by PC **and by the mapped PRG bank** — every
switchable bank is linked at `$8000`, so an address alone cannot tell bank 4's
presentation from bank 5's mechanic.

### 6.1 The mechanic is cheap

**931 cycles over 9 entries, mean 103.4**, across a run containing an
application, a reaction and an expiry sweep. It runs once or twice per resolved
entry and once per round, never per frame. Against a battle frame it does not
register.

### 6.2 The presentation is not, and it is the finding

Complete bank-4 cost per frame, including `ms_draw_8x8` and
`bt_enemy_cursor`, on formation 0:

| Marks standing | Bank 4 cycles/frame | Sprites live | Peak sprites per scanline |
|---:|---:|---:|---:|
| 0 | **1,496** | 24 | 2 of 8 |
| 4 (enemies only) | — | 28 | **4 of 8** |
| 8 (every slot) | **2,938** | 32 | **5 of 8** |

**Eight simultaneous marks cost +1,442 cycles per frame and raise the
per-scanline sprite peak from 2 to 5 of the hardware's 8.** Missed deadlines
were **zero** throughout, and `wtext_refused` and `wtext_bad` were both zero.

Three things about that figure:

* **It is a bound, not an expectation.** Eight marks means every party member
  and every enemy carrying one at once. With the authored content only party
  abilities apply marks today, so four is the realistic maximum and the cost
  scales roughly with the count.
* **It costs sprites, not queue bytes.** A mark is OAM, so it does not compete
  with the menu column's 84 bytes and it does not add a per-frame VRAM
  producer — which matters, because `M2F4_ACCEPTANCE_MATRIX.md` §5 requires the
  enemy painter's one-frame margin re-measured by anything that does. **A
  sprite-drawn mark does not trigger that obligation; a mark drawn by
  repainting enemy cells would.**
* **The occupancy figure is from a FIXTURE in a state the content cannot
  reach**, forced by injection. 026-E and 026-F owe a measurement on authored
  content and a compile-time placement validation, neither of which exists yet.

### 6.3 The water-animation vblank margin

**Banks 62 and 63 are byte-identical to the accepted build** — 6,879 and 4,269,
unchanged — so nothing that decides the margin has moved. The margin is a
sampled minimum that shifts when bank 62 or 63 code relocates, and no bank 62
or 63 code relocated. It will be re-measured on the production candidate in
026-F, where the escalation threshold of 100 applies; the current accepted
figure is **109**.

---

## 7. Findings that are not about resources

Four, each recorded because each would otherwise read as something it is not.

### 7.1 With the shipped content a mark is UNREACHABLE on formation 0

A GRUB has **18 HP** and FLAME does **56**. The enemy that would carry the mark
**dies to the applying hit**, R19's KO clear correctly removes it, and nothing
is ever marked. The first measurement run reported zero applications over ten
turns and read as a broken application path; the cause was the enemy's HP.

**This is a content finding, not a runtime one**, and it is exactly 026 §11's
requirement for "an accessible encounter for deliberate Resonance attempts". The
remedies are authoring: a formation whose enemies survive an applier, or an
applier with a lower magnitude. All measurement above therefore ran on
formation 2, THE WARDEN, at 120 HP.

### 7.2 A reachable party combination exists and is already authored

**WREN and SABLE carry FLAME (applies fire); ROWAN and BRIAR carry LUNGE
(reacts to fire at +50%).** Two different characters, which R06 requires — a
combatant cannot react to its own mark. No roster change is needed to make a
deliberate attempt possible; only an encounter that survives one.

### 7.3 `support.confirm_owned_turn` only works while the cursor is on ATTACK

`bt_cmd` is **not reset between actors**, so after a harness has selected MAGIC
the next actor's A press opens the **ability list** — phase SUBMENU, which
`confirm_owned_turn` refuses. Measured: actor 1 owning **twelve consecutive
turns** at `bt_phase=3`, `cb_turn=$42`, `bt_cmd=1`, with the whole party alive
and the round frozen. **It reads as a scheduler stall and it is a harness
premise that the cast expired** — the same shape as the MAGIC-is-inert premise
025-C broke. `measure_resonance.py` backs out of the list and walks the cursor
home before answering; 026-C should consider whether that belongs in `support`,
which would touch a helper 1,551 tests depend on and is therefore not a change
to make casually.

### 7.4 The compiler refusal gate's message was inaccurate, and is corrected

It claimed an authored `mark` field was "emitted inert". Nothing was emitted, in
any form — 026-A's finding. The refusal is **retained and is now permanent
rather than milestone-scoped**, because a mark's type belongs to the ability's
`element` and its probability to `resonance.marks`; a per-ability `mark` key
would be a second place for the same fact to live.

---

## 8. THE CONSOLIDATED RESOURCE REQUEST

026 §6 authorizes **0 bytes** in banks 4, 5 and 63 and **295** in bank 6, and
asks for one consolidated request if production implementation needs more. It
does. Nothing here is speculative headroom: every figure is the measured size of
code that assembles, links and runs.

| # | Resource | Requested | Basis |
|---|---|---:|---|
| **R1** | **Bank 5** switchable, combat execution | **+404** | 392 bytes of `combat_reso.s` + 12 of call site, measured from `ld65`'s map. **+357 if Headquarters chooses the shift-only reaction bonus of §4**, accepting 25% and 50% with nothing between |
| **R2** | **Bank 4** switchable, battle presentation | **+77** | `bt_draw_marks` 60 + `bt_mark_pos_any` 36, less 19 given back by removing the single-enemy `bt_mark` draw |
| **R3** | **Bank 6** battle resources | **+50** | three 14-byte ability tables + an 8-byte per-element tile table. **Inside the ratified 4,100 ceiling; no new authorization needed, recorded for completeness** |
| **R4** | Bank 63 fixed | **0** | the trampoline convention already exists; nothing new is reached from the fixed bank |
| **R5** | Internal RAM, overlay, zero page | **0** | `ram_world.s` untouched; creator identity and the round are packed into the already-reserved `cb_mark_meta` |
| **R6** | CHR | **0 new allocation**, 48 bytes used | three sigils inside the existing four-unit sprite reservation; 11 tile indices and 176 bytes remain |

So the request is **R1 and R2 only: 404 bytes of bank 4/5 growth in total — 77
in bank 4 and 404 in bank 5 — against two ceilings that currently equal their
occupancy.**

### 8.1 Two things Headquarters may wish to decide with it

* **§4's reaction-bonus variant.** 47 bytes of bank 5 for a tunable bonus
  against a two-valued one. The built variant is the tunable one.
* **§2.3's overloaded bit.** If an explicit pending byte is preferred to bit 7
  of `cb_mark_meta`, it costs **one of the 42 protected overlay bytes** and
  about six bytes of bank 5, and it would be the first draw on that reserve.

### 8.2 And one thing 026-A found that may make R1 cheaper to grant

**Bank 63 holds 41 bytes of RETURNED capacity below its historic
83-byte authorization ceiling** — BPI-001-D gave back 28 and 024-C1 gave back
13, leaving the draw at 42 of 83. It is explicitly not an allowance and
spending it needs authorization. It is named here only because nothing in this
milestone needs the fixed bank, so **it is not an alternative to R1 or R2** —
bank 4 and bank 5 code cannot be moved into bank 63 without breaking invariant
11's window discipline. Recorded so the request is not mistaken for an
exhaustive search of existing headroom.

---

## 9. What 026-B did NOT establish

Stated plainly, because the delegation's later packages depend on knowing it.

* **No enemy applies or reacts to a mark.** The four appliers and three
  reactors authored are all party abilities. Enemy participation (R16) is
  026-D's, and the behaviour rule lists are where it goes.
* **Nothing checks sprite placement at compile time**, which 026-E requires.
  The 5-of-8 occupancy figure is a runtime observation on a forced state.
* **The sigil artwork is placeholder** and 026-E owns its approval. What 026-B
  establishes is that each costs exactly 16 bytes and one tile index, and that
  three fit with 11 indices to spare.
* **No negative control exists yet.** 026-F's ten named controls are its own
  work package; the one thing done here is keeping the existing inventory
  honest — `break_resolve_double_apply.py` was re-anchored because the
  Resonance hook moved the text it anchored on, which
  `HostPythonDriverControlAnchors` caught within a second.
* **No gate run.** The host and tool tiers pass — **723 of 723 and 64 of 64** —
  and the emulated tiers are 026-F's, on a production candidate rather than on
  a fixture.
* **The reaction and expiry demonstrations are instrumented.** Only the entry
  sentinel and the application were driven authentically. An end-to-end
  authentic reaction needs §7.1's encounter, which is content 026-D authors.

---

## 10. Reproducing this

```
make resonance-feasibility          # the fixture: five overrides, own artifact
python3 -I tools/measure_resonance.py            # the four checks and the cost
make world && sha256sum build/jrpg-engine-demo.nes   # still e827681b...
python3 -I -m unittest discover -s tests -t tests -q -p "test_host_*.py"
```
