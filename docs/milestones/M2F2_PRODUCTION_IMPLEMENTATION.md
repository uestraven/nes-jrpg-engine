# M2-F.2 — production implementation (022-E.2)

> **ASSIGNMENT 022-E.2, PRODUCTION IMPLEMENTATION AND IMPLEMENTATION-LEVEL
> QUALIFICATION.** It does not authorize 022-E.3 production qualification,
> Executive acceptance, release integration or subsequent combat mechanics.
>
> **NO FEASIBILITY ARTIFACT OR PRODUCTION CANDIDATE INHERITS EXECUTIVE
> ACCEPTANCE.** The prior Executive validation applies exclusively to the
> accepted M2-F.1 ROM `d0f4dab7…`.

## 1. Authorization and accepted baseline

| | |
|---|---|
| branch | `m2f-combatant-state` |
| **accepted feasibility revision** | `83719ebdcfca5226dc4588f0d6e6c139415af957` ✓ verified |
| M2-F.1 administrative closure | `21c4c7113719a65245d8d98846958edfb3e443f3` ✓ present |
| protected `main` | `e1b17584b4de61463b1fab829e3db07bc40af694` ✓ unchanged |
| accepted M2-F.1 ROM | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` ✓ |
| accepted CHR | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` ✓ |
| feasibility review archive | `m2f2-feasibility-review-83719eb.zip`, `fa930f7c…` ✓ verified |
| inherited regression inventory | **1,402**, ratified |
| release packages | seven directories, **0 changed** |
| working tree at audit | **clean** |

**022-D is CLOSED. 022-E.1 is accepted as architectural feasibility.** Both are
recorded here as Headquarters dispositions, not as engineering claims.

## 2. Implementation transfer plan — E.2-A §6.3

| feasibility component | production destination | adaptation required | conditions | qualification |
|---|---|---|---|---|
| `integration/combat_sched.s` | **`src/world/combat_sched.s`**, BANK05 | permanent module; drop the isolated-build header | P05–P07 | E.2-B/C/D |
| `integration/combat_adapt.s` | **`src/world/combat_adapt.s`**, BANK04 | permanent module | P01–P03, P06, P08 | E.2-E |
| `cb_entry` Y-service dispatch | inside `combat_sched.s` | none — Y survives `far_call` | P09 | E.2-G |
| `cb_seed` | inside `combat_sched.s` | **REWRITTEN — coherent 16-bit read, see §3** | **P05** | E.2-B |
| the generator and range mapper | inside `combat_sched.s`, from `rng_candidates.s` | moved out of `evidence/`; the planning file stays as feasibility evidence | P05 | E.2-B |
| `battle_entry.s` trampoline re-point + conditional dispatch | `src/world/battle_entry.s` | direct transfer, **+15 fixed-bank bytes** | P09, P10 | E.2-G |
| `bt_update` adapter call and input gate | `src/world/battle.s` | direct transfer | P02, P03, P06 | E.2-E |
| `bt_anim_tick` completion publication | `src/world/battle.s` | direct transfer | **P07** | E.2-D/F |
| inert LEFT/RIGHT actor cycle | `src/world/battle.s` | direct transfer | P06 | E.2-E |
| `.export bt_names_dirty` | `src/world/battle.s` | direct transfer | P08 | E.2-E |
| `world.inc` globals | `src/world/world.inc` | direct transfer | — | — |
| `WORLD_OWN` additions | `Makefile` | direct transfer | — | — |
| `CB_QUALIFY_SEED` `.ifdef` | inside `combat_sched.s` | retained; **absent from the ordinary ROM** | P05 | E.2-B §7.3 |

### 2.1 Explicitly NOT transferred

| feasibility artifact | why |
|---|---|
| `CB_FAST_PLAYBACK` / `integrate_sched_e1g_fast.py` | **accelerated playback must not appear in the ordinary production ROM** (§10.1). Retired in feasibility; not carried |
| `combat_pres.s` | the rejected parallel presentation controller |
| the five `integrate_*.py` patch scripts | temporary build hooks for the isolated tree; production needs no patch layer |
| `overlay_probe`-style stand-in addresses | the feasibility module already used real aliases; nothing hard-coded transfers |
| the four integrated control builds | they remain control-only, rebuilt against production in E.2-H |

**Nothing in the transfer carries a hard-coded qualification address, a
test-only behaviour or an accelerated constant into a production path.**

## 3. The one substantive rewrite — P05 coherent frame-counter sampling

**The feasibility `cb_seed` is NOT acceptable in production and §7.2 says so
explicitly.** It read `frame_count` then `frame_count + 1` as two independent
instructions and the feasibility report justified it with *"it runs inside
`battle_compose`'s forced-blank maintenance frame; measured, no NMI occurred
inside it"* — which §7.2 rejects on three separate grounds: forced blank
alone, a sampled absence of NMI execution, and independent low/high reads
without a coherence guarantee. It also fell back on *"the consequence would be
a different seed, not an invalid one"*, the weaker requirement Headquarters
explicitly rejected.

**The incoherence is real.** `src/runtime/frame.s:157`:

```asm
counters:
        inc frame_count
        bne :+
        inc frame_count+1
:       inc nmi_count
```

Low byte first, high byte only on wrap. So reading `lo` as `$FF` and then
`hi` after the NMI has wrapped it yields a pair **256 too high**.

**The production procedure is a bounded register-only double-read**, with no
loop, no new storage and no reliance on interrupt state:

```asm
        ldx frame_count + 1     ; hi
        lda frame_count         ; lo
        cpx frame_count + 1     ; did hi change under us?
        beq coherent
        ldx frame_count + 1     ; it did: take the NEW hi
        lda frame_count         ; and the post-wrap lo
coherent:
```

* **Bounded by construction** — two reads of `hi` and at most one re-read.
  There is no retry loop to bound, because `hi` can change at most once per
  256 NMIs and two NMIs cannot occur within the ten cycles the sequence spans.
* **Correct in every interleaving.** An NMI between `ldx` and `lda` without a
  wrap yields an old `hi` with a new `lo` from the same high-byte epoch, which
  is coherent. An NMI that wraps is detected by the `cpx` and the re-read
  takes the new pair.
* **Zero storage.** The pair lives in A and X and is written straight into
  `rng_state`, which is the destination anyway.
* **Independent of forced blank and of whether NMI is enabled.**

This is the only place production deviates from the accepted feasibility code,
and §5 requires such a deviation be explicitly justified and independently
qualified. The qualification is E.2-B §7.5.

### 3.1 Two consequential corrections that travelled with the rewrite

**The five stage values moved into `world.inc`.** `battle_entry.s` is in fixed
bank 63 and must compare `cb_turn` against ACTIVE to decide whether to enter
bank 5 at all, so the value is read by two banks. A literal `$40` in each
would have been a second definition of the one number they must agree on —
the `bench_labels` / `tile_path` / palette-oracle shape, caught before it
could happen rather than after. `CB_STAGE_INIT/ROLL/SORT/SELECT/ACTIVE`,
`CB_STAGE_MASK` and `CB_CURSOR_MASK` are declared once;
`combat_sched.s`'s `ST_*` are short local aliases of them and
`HostSchedulerDiscipline` fails if a literal comes back.

**M2-F.1's seed paragraph is amended, not left contradicting §7.2.**
`world.inc` said of `CB_RNG_SEED_LO16/HI16` that "seeding from `frame_count`
would make a battle's sequence depend on when it started, which is the obvious
choice, is NOT authorised". That was true at M2-F.1 and 022-E.2 §7.2 decided
otherwise. The literal keeps both of its remaining jobs — the deterministic
fallback and the `CB_QUALIFY_SEED` override — and the comment now says which
milestone each statement belongs to.

### 3.2 One strengthening beyond direct transfer — P03

The feasibility consumed the input edge **only when the gate refused**.
§10.2 additionally requires that "a legitimate accepted input edge cannot
execute more than once across multiple logical battle-loop iterations within
the same video frame", so production consumes it on the **common** path, one
`lda #0 / sta pad1_new` immediately after the input decision.

**The premise is not hypothetical and this implementation measured it.**
`tools/measure_production_playback.py` observed `bt_timer` stepping
**32, 31, 29** across consecutive frame boundaries during the inherited
animation — one video frame carried **two** `bt_anim_tick` calls, in every one
of six samples. One logical iteration per NMI is exactly the assumption §10.2
says not to make.

The clear costs no storage: `input_poll` rewrites `pad1_new` from `pad1` and
`pad1_prev` on the next NMI, so it reaches only consumers later in the same
frame. It cannot leak into exploration, because `bt_update` runs only while
`battle_enter` owns the machine and `handle_input` is not called then.

## 4. Production candidate identity

| | |
|---|---|
| production candidate ROM | `53c84c50d6d3860b970a84a95df6b3b3df461f3e59d6b5d2a7439b6982b195cd` |
| CHR image | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` — **byte-identical to the accepted M2-F.1 CHR** |
| accepted M2-F.1 ROM | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` — present, unmodified, not replaced |

The candidate is separately identifiable by SHA-256 and carries no release
designation. No Executive validation is requested.

## 5. The qualification variant

Two builds exist from one source tree, selected by an **assembler symbol**:

| variant | selection | purpose |
|---|---|---|
| ordinary production | no symbol defined | the candidate above |
| deterministic qualification | `CB_QUALIFY_SEED = 1` prepended ahead of the module | exact-byte seed assertions |

**It is a `.ifdef`, not a runtime flag.** No byte anywhere chooses between the
mixed seed and the designated one, so there is nothing a running game could
set; the ordinary ROM excludes the override's instructions entirely rather
than leaving them unreachable. `HostSchedulerDiscipline`
`test_the_qualification_override_is_an_assembler_symbol` asserts the module
never defines the symbol itself and never reads it as storage.

## 6. Implemented functionality

* **Initiative** — Candidate A: `spread = clamp(agility >> 1, 4, 48)`, a
  uniform sample from the inclusive interval `0..spread`, the signed
  intermediate `agility + roll - floor(spread/2)`, saturated to 1..255 at both
  ends. The approved odd-spread half-point mean bias is retained.
* **Draw ordering** — one accepted range sample and one full-byte tie draw per
  scheduled combatant, in deterministic slot order, with the tie draw never
  consumed before the initiative sample completes.
* **The compact order** — eligible indices only, sorted by higher initiative,
  then higher tie key, then lower slot index; unused entries sentinel-filled;
  never published partially constructed.
* **Round progression** — the packed `cb_turn` carries the stage in its high
  nibble and the cursor in its low nibble through ROUND_INIT, ROUND_ROLL,
  ROUND_SORT, TURN_SELECT and ACTIVE, with no independent scheduler-state
  field.
* **Individual turns** — each continuously eligible combatant receives its
  permitted turn once per round; availability is revalidated at publication.
* **Enemy turns** — deterministic no-effect placeholders, self-claimed and
  self-released, which never index a party presentation array.
* **The empty-population hold** — bounded, publishing `$FF`, consuming no
  generator work and not reinitializing the round.
* **The random source** — xorshift32 (8, 9, 23), unbiased rejection range
  mapping, a coherent 16-bit frame-counter seed, a deterministic non-zero
  fallback and a build-time qualification override.

**NO COMBAT MECHANIC EXISTS.** No damage, healing, accuracy, criticals,
functional Defend, resource consumption, enemy AI, status processing, poison,
revival, Resonance, victory, defeat, escape, rewards, inventory, equipment or
progression. Nothing in §18's exclusion list is implemented or pre-implemented.

## 7. The scheduler phase contract

| stored stage | value | conceptual phase(s) | who runs | ordinary input |
|---|---|---|---|---|
| ROUND_INIT | `$0x` | ROUND_INIT, NO_ELIGIBLE_HOLD | bank 5 | refused |
| ROUND_ROLL | `$1x` | ROUND_ROLL | bank 5 | refused |
| ROUND_SORT | `$2x` | ROUND_SORT | bank 5 | refused |
| TURN_SELECT | `$3x` | TURN_SELECT, TURN_COMPLETE, ROUND_COMPLETE | bank 5 | refused |
| ACTIVE | `$4x` | PARTY_INPUT, PLAYBACK, ENEMY_PLACEHOLDER | bank 4 only | permitted **only** for an eligible scheduled party actor in MENU, SUBMENU or TARGET |

**The stored stages are fewer than the conceptual phases, deliberately.**
TURN_COMPLETE and ROUND_COMPLETE are events inside TURN_SELECT rather than
stages of their own — `complete_turn` runs at the top of `do_select` and
`round_done` is its exhaustion arm — and NO_ELIGIBLE_HOLD is ROUND_INIT with
`both_sides_live` refusing. Giving each an encoding would have needed a sixth
and seventh value and changed nothing about what executes. PARTY_INPUT,
PLAYBACK and ENEMY_PLACEHOLDER are all ACTIVE and are distinguished by
`bt_phase` and by whether the actor is a party slot, which is state that
already exists.

**The fixed bank reads one bit of this.** `battle_entry.s` compares against
`CB_STAGE_ACTIVE` and skips bank 5 entirely at or above it, so a frame in
which the presentation owns the turn pays one far call rather than two.

## 8. Field ownership and scratch lifetime

### 8.1 Persistent fields

| field | written by | read by | lifetime |
|---|---|---|---|
| `cb_init`, `cb_tie` | **bank 5 only** | bank 5 | one round |
| `cb_order` | **bank 5 only** | bank 5 | one round |
| `cb_round` | **bank 5 only** | bank 5, tests | the battle |
| `cb_turn` stage/cursor | **bank 5**, plus bank 4's two documented stage writes | both banks and the fixed-bank dispatch | the battle |
| `cb_flags` ACTED | **bank 5 only** (`complete_turn`) | bank 5 | one round |
| `act_actor` | **bank 5 only** | both banks | one turn |
| `anm_subject` | bank 4 (the claim), bank 5 (clearing and the enemy self-claim) | bank 5 | one turn |
| `rng_state` | bank 5 only | bank 5 | the battle |
| `bt_actor` | **bank 4 only**, from `act_actor` | the inherited presentation | one turn |

**Bank 4's authority is exactly two writes and they are both at the inherited
animation's real completion boundary**: `anm_subject ← act_actor` (the claim)
and `cb_turn`'s stage nibble back to TURN_SELECT (the release). It does not
set an ACTED bit, advance the cursor or choose the next actor — each of those
is decided in exactly one place, in bank 5.

Measured on the candidate: **105 `act_actor` writes, all from bank 5, 0 from
bank 4**; `anm_subject` 129 from bank 5 and 23 from bank 4;
`bt_phase` writes `{bank 4: 74}`, **0 from bank 5**.
(`evidence/m2f2-production/phase_authority.txt`.)

### 8.2 Invocation-local scratch

| name | address | used by | clobbered by |
|---|---|---|---|
| `sort_n`, `sort_i`, `sort_j`, `sort_key` | `cmb_a + 0..3` | `do_sort`, `sort_order` | nothing between its writes |
| `roll_slot`, `roll_left` | `cmb_a + 4..5` | `roll_one`, `do_roll` | nothing |
| `rng_n`, `rng_thr` | `cmb_a + 6..7` | `range_reject` | nothing |
| `rng_v`, `rng_m`, `rng_nm1` | `cmb_prod + 0..2` | `reduce` | nothing |
| `tmp0`-`tmp3` | zero page | the generator, and `tmp0` in `do_select` | **the generator clobbers all four** |

**NOTHING THE SCHEDULER MUST KEEP LIVES IN `tmp0`-`tmp3`.** The feasibility
kept `do_roll`'s two-combatant budget in `tmp2`; the generator overwrote it
and one invocation sampled every combatant in the table — 2,787 instructions
against about 700 — while producing a perfectly correct order. Only a bound
measured in execution could see it, which is what `qualify_production_
scheduler.py`'s S3 now is. `cmb_a`..`cmb_h` is eight bytes and eleven are
needed, so the last three sit in `cmb_prod`, a declared arithmetic-scratch
group M2-F.1 wrote nothing into. **No new allocation: both groups are already
inside the approved 235 bytes.**

## 9. The complete production resource ledger — P10

### 9.1 PRG, from the linker map

| bank | window | M2-F.1 | candidate | delta |
|---|---|--:|--:|--:|
| 0 | A | 135 | 135 | 0 |
| 1 | B | 6,351 | 6,351 | 0 |
| **4** | A | 2,663 | **2,767** | **+104** |
| **5** | A | 530 | **1,556** | **+1,026** |
| 6 | B | 3,417 | 3,417 | 0 |
| 62 | fixed | 6,879 | **6,879** | **0** |
| **63 world code** | fixed | 4,290 | **4,305** | **+15** |

Bank 63's world-code occupancy is `WORLD2 + WORLDRO2 + CODE + RODATA`, the
definition 022-C §5 established and the one the authorisation is measured
against; the bank's total linked size includes `DMCSAMPLE` and `VECTORS` and
is a different number.

| | |
|---|--:|
| 022-C §5 authorisation | 68 bytes |
| 022-E.2 §4 authorisation | 20 bytes, of which **15 ratified** |
| cumulative ceiling | **83** |
| M2-F.1 draw | 63 |
| **this implementation's draw** | **15** |
| **cumulative draw** | **78 of 83** |
| **five unratified bytes** | **UNSPENT** |

`HostCombatBankDiscipline.test_the_fixed_bank_draw_is_inside_its_authorisation`
asserts the draw as an **equality**, not a bound: a `<=` would let the five
unratified bytes be taken silently.

**The 15 bytes are the dispatch, not the scheduler.** Re-pointing
`battle_init_combat` at `cb_entry` is size-neutral; the cost is
`battle_frame`'s `jsr`-instead-of-`jmp`, the `cb_turn` comparison, the `ldy #1`
and the tail-call, plus `ldy #0` at the composition call site. Y surviving
`far_call` is what keeps a parameterised entry free to the fixed bank — a
second trampoline would have cost 18 more.

### 9.2 RAM, CHR and reservations

| | |
|---|---|
| new permanent RAM | **0** |
| new zero page | **0** |
| new overlay fields | **0** — every address is an existing M2-F.1 `=` alias |
| `.res` in either new module | **none**; `HostSchedulerDiscipline` asserts it |
| CHR | **byte-identical**, `c14cf5ea…` |
| ZP / BSS / committed / unallocated | **166 / 694 / 1,628 / 420** — unchanged by M2-F.2 |
| reservation draw | **105 of 124**, remaining **407**, surplus **13** — **unchanged by M2-F.2** |
| combat overlay | 235 bytes at `$04A2-$058C`, 53 spare — **unchanged** |

### 9.3 Execution occupancy

| | M2-F.1 | candidate |
|---|--:|--:|
| peak stack depth | 19 observed | **23 of 256** |
| VRAM queue high-water at NMI entry | 66 of 84 | **66 of 84** |
| peak far-call nesting depth | 1 | **1** |
| far calls per frame, worst | 1 | **2** (the approved sequential dispatch) |

**The stack high-water moved and it is reported rather than smoothed.** 23
bytes against the 19 M2-F.1 observed: `cb_sync_actor` adds a level inside
`bt_update`, and the bank-5 service entry adds the scheduler's own call chain
under a far call. It is well inside the page, and the 244-bytes-never-touched
figure remains what CLAUDE.md says it is — a sampled figure that future
nesting adds to, not free memory.

## 10. Production execution measurements — §12.3

600 frames of one battle, instruction-level, every cycle charged to exactly
one bucket (`evidence/m2f2-production/frame_accounting.txt`).

| class | frames | worst ACTIVE | margin | mean ACTIVE |
|---|--:|--:|--:|--:|
| presentation playback | 478 | 10,453 | 19,327 | 5,851 |
| noninteractive scheduler | 60 | 11,432 | **18,348** | 7,840 |
| interactive party input | 57 | 10,757 | 19,023 | 9,347 |
| enemy placeholder | 5 | 8,877 | 20,903 | 8,870 |
| **all** | **600** | **11,432** | **18,348** | 6,407 |

| | |
|---|--:|
| buckets summing to the frame | **600 of 600** |
| **missed deadlines (`missed_count` delta)** | **0** |
| bank-5 invocations | 63 — cheapest 61, costliest **2,924**, mean 1,031 |
| bank-4 presentation calls | 599 — cheapest 19, costliest 332 |
| far-call entries | 662; trampoline share 662 × 149 = 98,638 |
| frames charged above 29,781 | 179, largest overshoot **4 cycles** |

**The 179 frames are the straddling instruction, not missed deadlines.**
Charging every cycle of an instruction to the frame it started in pushes a
total a few cycles past the nominal length. `missed_count` is the engine's own
oracle and it read **0**.

**THE SAMPLED MAXIMUM IS NOT A PROVEN BOUND AND IS NOT DESCRIBED AS ONE.** The
calculated worst roll invocation remains **4,062** cycles — the maximum retries
the budget permits on both combatants, by construction — against the sampled
costliest **2,924**. The 1,138-cycle difference is retries that did not occur.

## 11. Water-vblank requalification — §12.4

Production placement changed (bank 63 grew by 15 bytes and bank 62/63 code
relocated), so the sweep was rerun: 16 authentic phase offsets per workload,
instruction level (`evidence/m2f2-production/water_vblank.txt`).

| workload | writes | minimum remaining vblank |
|---|--:|--:|
| production route | 734 | 113 |
| synthetic state 0 | 184 | 113 |
| synthetic state 1 | 191 | 115 |
| **synthetic state 9** | 199 | **109 — binding** |
| **total** | **1,308** | |

| | |
|---|--:|
| rendering-enabled writes **outside** vblank | **0** |
| writes after a partial drain | **0** |
| escalation threshold | 100 |
| **margin above the threshold** | **9 cycles** |

**THE BINDING WORKLOAD MOVED BACK TO STATE 9.** At M2-F.1 it was the
production route and state 0 at 112, with state 9 at 113. The candidate
measures 113 / 113 / 115 / **109**: state 9 lost 4 cycles and the other three
gained one or two. The cause is the understood one — bank 62/63 code and
tables relocated, and on the 6502 an indexed read costs one extra cycle when
the index carries across a page — and **the specific access has not been
isolated**. The isolated feasibility result was also 109; that agreement is
noted and the feasibility figure is still feasibility evidence only, as §12.4
requires.

**This is above the threshold and is therefore not an escalation. It is 9
cycles of margin on a figure that has now moved three times, and the next
change that relocates bank 62 or 63 code must re-measure it.**

## 12. Banked execution — P09, §12.2

**Three independent assertions, none substituting for another.**

| # | assertion | tool | candidate | control |
|---|---|---|--:|---|
| 1 | far-call nesting depth | `measure_sched_frames.py` | **1** | `break_integ_far_nesting.py` → depth **2** |
| 2 | scene-level far calls per **logical iteration** | `qualify_scene_calls.py` | **1x in every class** | `break_integ_double_scene_call.py` → **2x in every class, depth still 1** |
| 3 | phase-sensitive bank-5 entry permission | `qualify_phase_authority.py` | **0 bank-5 entries** in all ordinary interactive and all playback frames | — |

**Assertion 2 exists because 1 and 3 cannot see what it sees.** A second scene
call inside one iteration is sequential, so the depth stays 1, and it is not a
bank-5 entry, so the phase-sensitive check stays satisfied. Only a
per-ITERATION count sees it — measured, and that is exactly what the double
scene-call control demonstrates.

| | |
|---|--:|
| logical iterations over 600 frames | 599 |
| ordinary interactive / outstanding playback / enemy placeholder / scheduler | 64 / 489 / 16 / 30 |
| scene calls per iteration | **1, in every class** |
| frames above the two-far-call bound | **0** |
| mapper window transitions | R6 4→0 ×599, 0→4 ×599, **0→5 ×63** |

Y preservation is qualified through the actual service-entry ABI: `cb_entry`
dispatches on Y set by the fixed bank before `far_call`, and both services are
reached — 63 bank-5 entries at service 1, and service 0 at every composition.
Window B's resource mapping is held throughout the battle and restored before
exploration resumes. **No mapper write and no switchable-bank execution was
introduced into the NMI**; `combat_sched.s` and `combat_adapt.s` name no
far-call symbol and a test asserts it.

## 13. Implementation test results

### 13.1 The qualification harnesses, on the candidate ROM

| harness | checks | result | evidence |
|---|--:|---|---|
| `qualify_integrated_lifecycle.py` | 7 | **7 of 7** | `reconciled_lifecycle.txt` |
| `qualify_diagnostic_transitions.py` | 4 | **4 of 4** | `diagnostic_transitions.txt` |
| `qualify_phase_authority.py` | 3 | **3 of 3** | `phase_authority.txt` |
| `qualify_input_ownership.py` | 8 | **8 of 8** | `input_ownership.txt` |
| `qualify_scene_calls.py` | 1 | **PASS** | `scene_calls.txt` |
| `measure_sched_frames.py` | — | **no problems**, 0 missed deadlines | `frame_accounting.txt` |
| `measure_water_vblank.py` | 1,308 writes | **0 outside vblank** | `water_vblank.txt` |
| `measure_production_playback.py` | 4 figures | **consistent and distinct** | `playback_timing.txt` |
| **`qualify_production_rng.py`** | 5 | **5 of 5** | `production_rng.txt` |
| **`qualify_production_scheduler.py`** | 8 | **8 of 8** | `production_scheduler.txt` |

### 13.2 The two new harnesses, and why they exist

§13.2 forbids qualifying a parallel transcription as a substitute, and an
exhaustive claim needs chosen inputs that the authored party and formations do
not provide. So `qualify_production_rng.py` and
`qualify_production_scheduler.py` **assemble `src/world/combat_sched.s`
itself** against a generated stub of its twenty-two imports and drive its own
routines. Every instruction they execute is an instruction the ROM contains.

**Seven of the twenty-two imports are zero page and the linker proves it.**
`tmp0`-`tmp3`, `demo_map`, `player_mt_x`, `player_mt_y` and `frame_count` are
`.globalzp`, so the module assembles zero-page addressing for them and ld65
reports a **`Range error`** — not a warning — if the stub puts them anywhere
else. The harness therefore cannot link unless the shipping instruction
encodings are the ones being run.

| | the production RNG | |
|---|---|---|
| R1 | the generator reproduces the (8, 9, 23) reference stream | 64 states, **0 mismatches** |
| R2 | the range mapper, exhaustive | **12,032 pairs**, 0 wrong decisions, 0 wrong reductions, 0 out of range, 0 power-of-two rejections, 0 unequal preimages |
| R3 | the non-zero fallback, on the ASSEMBLED state | the designated seed installed for zero, and for **non-zero inputs that assemble to zero** |
| R4 | **the coherent 16-bit read**, NMI injected at every instruction boundary | **14 of 14 boundaries**, injection verified fired, **0** incoherent pairs |
| R5 | the counter wrap reaches both seed bytes | 6 counter values, 6 distinct states, 1 documented fallback |

| | the production scheduler | |
|---|---|---|
| S1 | Candidate A, exhaustive | **65,536 (agility, byte) pairs**, 0 wrong initiatives; 5,880 saturating at 255 and 514 floored at 1 |
| S2 | an exhausted retry budget suspends and resumes | suspended with the cursor unchanged and `cb_init` still 0; resumed to the modelled value |
| S3 | the two-combatant invocation bound | `roll_one` entries per invocation `[2, 2, 2, 2, 0]`, counted at the entry ADDRESS |
| S4 | eligibility, exhaustive | **256 flag values**, 0 wrong `participates`, 0 wrong `schedulable` |
| S5 | the compact order | eligible indices only, strictly ordered, sentinel-filled; the within-round ACTED exclusion skipped its slot |
| S6 | invalid order entries | 37 values across `$08-$FE`, **0 invalid actors published** |
| S7 | one turn per round, by round and by actor | **4 complete rounds × 8 combatants**, 0 duplicates, 0 missing |
| S8 | the empty-population hold | 200 invocations, only `$FF` published, `cb_round` static, `rng_state` unchanged |

**R1's model carries the (8, 9, 23) triple read from the routine.** A model
written from the familiar (13, 17, 5) xorshift32 would disagree on the first
draw; the reference is the module, not the textbook.

**S5's first fixture expected the wrong thing and the scheduler was right.**
It expected a slot carrying a stale ACTED bit to be excluded from the next
round's order. `do_init` clears ACTED and REVIVED at the round boundary, which
is §9.2's contract — so the fixture now records that, and drives the
within-round exclusion separately by marking an entry ACTED mid-round.

### 13.3 The gate's own new coverage

`tests/test_emulated_scheduler.py`, **15 tests**, on the production ROM. The
deep oracles stay in the tools because each drives hundreds of frames of
instruction-level observation; what is in the gate is the subset whose silent
breakage would be invisible to every inherited battle test.

**THE HIGHLIGHT TEST READS THE NAMETABLE, NOT `bt_actor`.** §10.4 forbids
qualifying RAM actor identity alone as proof of visible presentation, so the
status panel is decoded from VRAM: the acting member's name in the alternate
glyph set at `WTEXT_TILE_ALT_BASE`, every other member's in the normal set, no
attribute byte moving between them, and the highlight required to MOVE at
least once so a build that drew it only at composition would fail.

**It follows `bt_actor` by exactly one frame, and that is the queue.**
Measured: `bt_actor` became 3 on frame 6 and the nametable showed row 3
highlighted on frame 7, because `bt_names_draw` goes through
`stream_queue_bytes` and the NMI drains the queue in the next vertical blank.
The verdict is therefore taken on the second of two consecutive samples with
the same actor — the `run_frames(1)` trap this project has already paid for
twice — which still catches a highlight that is permanently wrong.

**Three of these tests failed on their first run and the harness was at
fault, not the engine.** They pressed A only in the MENU; `bt_cmd` defaults to
ATTACK and `bt_command_chosen` sends ATTACK to TARGET rather than straight to
the animation, so target selection waited for ever, no animation completed, no
turn was consumed and `cb_round` never advanced. `confirm_if_waiting()` now
presses in MENU **and** TARGET, and the same correction fixed the enemy-actor
test, which had observed no enemy turn at all because the party actor at the
head of the order was blocking.

## 14. Inherited regression reconciliation — §13.1

| | |
|---|--:|
| inherited inventory | **1,402** |
| retained | **1,402 — all of them** |
| removed | **0** |
| renamed | **0** |
| materially changed | **1** (see below) |
| new | **25** |
| **reconciled inventory** | **1,427** |

The 25 new tests are `tests/test_emulated_scheduler.py` (15),
`HostSchedulerDiscipline` (9) and
`HostPythonDriverControlAnchors.test_the_production_driver_runs_every_production_control`
(1).

**The one materially changed test, submitted as §13.1 requires.**
`HostCombatBankDiscipline.test_the_fixed_bank_draw_is_inside_its_authorisation`
asserted `bank63 <= 4295`, the M2-F.1 ceiling, which the authorised 15-byte
draw exceeds. It now asserts the cumulative ceiling **4,310** *and* the draw as
an exact equality, which is **stricter than what it replaced** in the way that
matters: the five unratified bytes cannot be taken silently. The old ceiling is
retained in the class as `BANK63_CEILING_M2F1`, because replacing it would
erase the fact that M2-F.1 was measured against a tighter one.

**No inherited coverage was removed or weakened.** No demonstration-specific
assertion conflicted with the authorised scheduler behaviour: the inherited
`EmulatedBattleCommandCursor`, `EmulatedBattleComposition`,
`EmulatedBattleTargetMode` and the status-panel tests all pass unchanged,
because the inherited controller keeps every responsibility it had.

## 15. Presentation integration evidence — P08, §10.4

**One inherited controller.** `bt_input` and `bt_anim_tick` keep the command
menu, the ability submenus, single-target and all-target selection,
cancellation, the existing dispatch, the existing animation timer and movement,
the message presentation and the command cursor. The scheduler adds exactly two
things to it: `cb_sync_actor` at the top of `bt_update`, and a completion
publication at `bt_anim_tick`'s real completion boundary.

**The rejected design was a second controller** — 022-E.1 §5 — and it is not
transferred. `combat_pres.s` is deleted; `CB_FAST_PLAYBACK` and its
accelerated-playback patch are feasibility artifacts and do not appear in the
production ROM.

| claim | oracle | result |
|---|---|---|
| highlight identity | **the NAMETABLE**, alternate glyph set at tile 191 | the acting member's row highlighted, every other row plain, highlight observed moving |
| ready displacement | the inherited `bt_pose` path, driven from `bt_actor` | unchanged; `EmulatedBattleComposition` passes |
| command-menu ownership | `qualify_input_ownership.py` G01–G05 | ordinary input reachable **only** for an eligible scheduled party actor |
| targeting behaviour | `qualify_integrated_lifecycle.py` L01, L04 | real ATTACK → TARGET → confirm, and B cancels without consuming a turn |
| animation ownership | L01, L02 | the inherited `bt_anim_tick` runs; the completion is published at its boundary |
| enemy placeholder presentation | L05 | 52 frames with an enemy published, `bt_actor` left the party range **0 times** |
| VRAM queue budget | `measure_sched_frames.py` | **66 of 84** at NMI entry, unchanged from M2-F.1 |
| sprite constraints | inherited | unchanged; the scheduler adds no sprite |

**The manual actor cycle is retired, not repurposed and not deleted.**
LEFT and RIGHT in the menu now request only the names redraw;
`bt_next_actor` remains in the source because deleting inherited presentation
code is a change 022-E.2 does not authorise. Their directional meanings in
targeting are untouched. Measured: LEFT, RIGHT, LEFT tapped in the menu leave
`bt_actor`, `act_actor` and `cb_turn` all unchanged.

## 16. Diagnostic lifecycle evidence — P01, P04, §11

`qualify_diagnostic_transitions.py`, **4 of 4** on the candidate.

| | |
|---|---|
| exit during ordinary interaction | PASS |
| exit during noninteractive scheduler work | PASS |
| exit from the empty-population hold | PASS |
| **no obsolete scheduler work after the invalidating transition** | PASS |
| forced-blank frames across the exit | 25 |
| `bt_phase` returns to | `BT_PHASE_OFF` |
| `bt_phase` writers during the exit | **`{bank 4: 74}`, 0 from bank 5** |

**The exit is observed on the production path, not inferred from a flag.**
§11.5 forbids using an unconsumed request flag as proof, so the oracle follows
the phase to `OFF`, the mapper window back to the resource bank, exploration
restored and the overlay's ownership handed back. `BT_PHASE_EXIT` is preserved
for its restoration lifetime — the structural scene-return boundary from
021-B is untouched.

**Formation replacement and environment-only recomposition keep the accepted
M2-F.1 contract and nothing is compared.** `BT_F_REDRAW` clear is entry, set
with `BT_F_NEWFORM` is formation replacement, set without it is environment
only. `cb_recompose` runs **ahead of** `cb_initialize`, because the
initializer CONSUMES `BT_F_NEWFORM`; reversing them would leave the
recomposition unable to tell the two cases apart.

## 17. Negative-control reconciliation — §13.3

Three sets, kept apart because they test different things and were executed
against different code.

### 17.1 The 022-E.1 feasibility controls — retained as feasibility evidence

Ten prototype controls and the NC01–NC29 sweep were executed against
`scheduler_e1g.s`, `rng_candidates.s` and the isolated integration. **Their
evidence stands and is not re-presented as production evidence.** It is in
`evidence/m2f2-feasibility/scheduler_controls.txt` and `nc_controls.txt`.

### 17.2 NC01–NC29, reconciled against the production module

**19 of the 22 NC patches apply to `src/world/combat_sched.s` verbatim**,
because the scheduler and the range mapper were transferred unchanged, so each
objective's defect is reachable in the shipping routine by the same edit.
`tools/run_nc_production.py` applies each to a copy of the production module
and judges it with the two production harnesses.

The remaining ten objectives are reconciled by a ROM-level oracle instead,
each with a recorded reason in the driver's `NOT_APPLICABLE` table — NC13 and
NC14 patched the **retired** feasibility presentation, NC19 is a ROM-level
far-call claim, and the rest are two-bank or lifecycle claims a module-level
harness cannot see.

**19 + 10 = 29, counted from the tables rather than asserted**, and the two
sets are disjoint — a test in `HostPythonDriverControlAnchors` is not what
checks that; the driver itself prints the reconciliation and a mismatch shows
as a total other than 29.

### 17.3 Six new production controls

`tools/run_production_controls.py`, patching committed production source
directly — no integration patch layer, because 022-E.2 moved the integration
into `src/`.

| control | objective | must fail | must pass |
|---|---|---|---|
| `break_prod_incoherent_seed.py` | **P05** — two independent counter reads | `qualify_production_rng.py` R4; the host structural check | the overlay ledger |
| `break_prod_edge_on_refusal_only.py` | **P03** — the accepted-edge half | the host edge-consumption check | `qualify_input_ownership.py` |
| `break_integ_input_gate.py` | **P02** — the ownership boundary | `qualify_input_ownership.py` | `qualify_integrated_lifecycle.py` |
| `break_integ_double_scene_call.py` | **P09** — scene calls per iteration | `qualify_scene_calls.py` | `qualify_integrated_lifecycle.py` |
| `break_integ_far_nesting.py` | **P09** — prohibited nesting | `measure_sched_frames.py` | `HostSchedulerDiscipline` |
| `break_integ_far_excess.py` | **P09** — excessive far calls | `measure_sched_frames.py` | `HostSchedulerDiscipline` |

**TWO MUST-PASS HALVES CARRY FINDINGS RATHER THAN SANITY.**

* Under `break_prod_incoherent_seed.py`, **R5 still passes**: the counter
  still reaches both bytes of the seed. A qualification built around "the
  counter arrives" would have reported this defect as absent. R4's injection
  is what sees it, and it sees it at **exactly one of fourteen instruction
  boundaries** — which is precisely why the feasibility's "no NMI occurred
  inside it" observation was never a guarantee.
* Under `break_prod_edge_on_refusal_only.py`, **every ownership oracle still
  passes**: the gate still refuses an unowned stage and only the
  accepted-edge half changed. A bypass control cannot say this, which is why
  both controls exist.

**Two mandatory checks run in the GATE, not only in the sweep** — 020-G §4.
`HostPythonDriverControlAnchors` applies every driver's patch to a copy of the
sources and requires every test key to name something that exists; it covers
the new driver and found nothing on the day it was extended, which is the only
acceptable outcome for a check like that.

## 18. P01–P11 dispositions

Each condition reports its implementation location, the executed qualification
path, the evidence classification and the remaining E.3 obligation. **A
partially implemented condition is not declared satisfied.**

### P01 — exit and maintenance precedence

* **Location** — `battle.s`'s gate honours START from any phase;
  `battle_entry.s`'s loop tests `bt_phase` for EXIT after `battle_frame`
  returns; the structural scene-return boundary from 021-B is unchanged.
* **Path** — `qualify_diagnostic_transitions.py` (4/4),
  `qualify_phase_authority.py` A01–A03 (3/3),
  `EmulatedSchedulerInputOwnership.test_the_diagnostic_exit_still_works_from_an_unowned_stage`.
* **Classification** — emulation-verified on the production ROM.
* **Result** — **SATISFIED.** `bt_phase` writes during the exit are
  `{bank 4: 74}`, **0 from bank 5**; no bank-5 entry follows the invalidating
  request.
* **E.3 obligation** — exercise the exit under the Mesen harness as well, so
  the claim has an independent emulator behind it.

### P02 — accepted and rejected input-edge lifetime (the gate)

* **Location** — `combat_adapt.s`'s `cb_sync_actor` returns the verdict in C;
  `battle.s`'s `bcs ordinary_input` consumes it.
* **Path** — `qualify_input_ownership.py` **8/8**, observing the stage, the
  actor and the live edge **at the decision instruction**; control
  `break_integ_input_gate.py` → **3 of 8**, with G01–G05 failing
  ("`bt_input` REACHED while unowned").
* **Classification** — emulation-verified, with a discriminating control.
* **Result** — **SATISFIED.**
* **E.3 obligation** — none identified.

### P03 — actual decision-boundary fixture validity

* **Location** — the common-path `lda #0 / sta pad1_new` at `after_input`.
* **Path** — `qualify_input_ownership.py`'s fixtures each demonstrably reach
  their intended phase with the intended live edge (the vacuity guard fails a
  fixture that does not); `HostSchedulerDiscipline.test_one_logical_iteration_
  consumes_at_most_one_input_edge`; control
  `break_prod_edge_on_refusal_only.py`.
* **Classification** — emulation-verified plus a structural source check.
* **Result** — **SATISFIED, and the premise is measured rather than assumed:**
  `bt_timer` stepped 32, 31, **29** across consecutive frame boundaries, so one
  video frame carried two logical iterations, in all six samples.
* **E.3 obligation** — none identified.

### P04 — empty-population hold and diagnostic exit

* **Location** — `do_init`'s `both_sides_live` arm.
* **Path** — `qualify_production_scheduler.py` **S8** (200 invocations, only
  `$FF` published, `cb_round` static, `rng_state` unchanged);
  `qualify_diagnostic_transitions.py`.
* **Classification** — host-driven execution of the production module, plus
  emulation-verified exit.
* **Result** — **SATISFIED.** Normal exhaustion of a completed round is a
  different state: it returns to ROUND_INIT and proceeds when an opponent
  lives.
* **E.3 obligation** — the hold has no authored population that reaches it,
  so the ROM-level case is reached only by injection; E.3 should state that
  plainly rather than imply a gameplay route exists.

### P05 — coherent frame-counter sampling

* **Location** — `cb_seed`'s bounded register-only double-read.
* **Path** — `qualify_production_rng.py` **R4**, an NMI injected at **every**
  instruction boundary with the engine's own increment order, injection
  verified fired at all 14; control `break_prod_incoherent_seed.py` restores
  the rejected procedure and R4 fails with the 256-too-high pair.
* **Classification** — host-driven execution of the shipping routine.
* **Result** — **SATISFIED**, and it is the one substantive deviation from
  accepted feasibility code, justified in §3.
* **E.3 obligation** — none identified. The procedure does not depend on
  forced blank or on interrupt state, so no ROM-level condition remains.

### P06 — exclusive actor and presentation authority

* **Location** — bank 5 owns `act_actor`, the cursor, ACTED and round
  progression; bank 4 adapts `bt_actor` and publishes the completion claim.
* **Path** — `qualify_phase_authority.py` A01 (**105 `act_actor` writes, all
  bank 5, 0 bank 4**), `qualify_integrated_lifecycle.py` L06 (the manual cycle
  inert), `EmulatedSchedulerActorAuthority`.
* **Classification** — emulation-verified with writer attribution by address.
* **Result** — **SATISFIED.**
* **E.3 obligation** — none identified.

### P07 — completion-event freshness

* **Location** — `complete_turn`'s witness comparison; the publication at
  `bt_anim_tick`'s completion.
* **Path** — `qualify_integrated_lifecycle.py` L01–L04,
  `qualify_production_scheduler.py` S7;
  `EmulatedSchedulerRecomposition`.
* **Classification** — emulation-verified plus host-driven module execution.
* **Result** — **SATISFIED for the seven demonstrations §9.4 names.** No
  premature completion, no duplicate, none after cancellation, none from
  another actor, none from the same actor in a later round, none surviving
  formation replacement, none surviving exit. **The architecture PREVENTS a
  stale event through producer ownership and lifecycle invalidation**; it does
  not detect a forged claim, and §9.4 draws that distinction deliberately. No
  generation counter and no new persistent state was introduced.
* **E.3 obligation** — none identified.

### P08 — actual visible presentation and inherited behaviour

* **Location** — `cb_sync_actor`'s `bt_actor` write and `bt_names_dirty` call.
* **Path** — the **nametable** oracle in
  `EmulatedSchedulerActorAuthority.test_the_highlight_in_the_nametable_follows_the_scheduled_actor`,
  plus the inherited status-panel tests.
* **Classification** — emulation-verified from VRAM, not from RAM identity.
* **Result** — **SATISFIED**, with the measured one-frame queue lag recorded
  (§13.3) rather than asserted away.
* **E.3 obligation** — a Mesen item that captures the highlighted frame, so
  the visual claim has a second emulator behind it.

### P09 — independent execution invariants

* **Location** — `battle_entry.s`'s conditional dispatch; the two modules name
  no far-call symbol.
* **Path** — three independent assertions (§12), each with its own control.
* **Classification** — emulation-verified, instruction level.
* **Result** — **SATISFIED.** Depth 1, one scene call per iteration in every
  class, 0 bank-5 entries during ordinary interaction and playback.
* **E.3 obligation** — none identified.

### P10 — production resource and timing measurements

* **Location** — the final linked ordinary build.
* **Path** — the linker map, `measure_sched_frames.py`,
  `measure_water_vblank.py`, `resource_report.py`'s invariants via the gate.
* **Classification** — host-verified (occupancy) and emulation-measured
  (timing).
* **Result** — **SATISFIED, with one figure that moved and is reported:** the
  water margin is **109** on synthetic state 9, 9 cycles above the escalation
  threshold, and **the binding workload changed** from M2-F.1's production
  route. Fixed-bank occupancy changes are distinguished from placement
  changes: **+15 bytes of occupancy**, and a placement change that moved the
  water margin without adding a byte to bank 62.
* **E.3 obligation** — re-measure the water margin if anything further
  relocates bank 62 or 63 code, and isolate the specific page-crossing access
  if the margin falls further.

### P11 — historical and production evidence reconciliation

* **Location** — this document and `evidence/m2f2-production/`.
* **Path** — §17's three control sets kept apart; §14's inventory
  reconciliation; the feasibility evidence preserved unmodified.
* **Classification** — documentary.
* **Result** — **SATISFIED.** No feasibility figure is restated as a
  production figure: the isolated 109-cycle water result, the 4,062-cycle
  calculated bound, the 26-frame comparative playback figure and the prototype
  control sweep are each labelled with the build they describe.
* **E.3 obligation** — none identified.

## 19. Known defects and limitations

**None of these is a defect introduced by this implementation unless it says
so.**

1. **No combat mechanic exists.** Initiative decides who acts; nothing decides
   what acting does. Every §18 exclusion is absent.
2. **Enemy turns are deterministic no-effect placeholders.** They consume a
   scheduler turn and produce no visible action at all — not even a message —
   so a player sees a pause where an enemy's move will be.
3. **The visible highlight follows `bt_actor` by one frame.** The redraw goes
   through the VRAM queue and the NMI drains it in the next vertical blank.
   Correct behaviour; recorded because a per-frame oracle fails on it.
4. **The empty-population hold is reachable only by injection.** No authored
   formation can empty a side, because nothing removes a combatant.
5. **The water margin is 109 cycles on synthetic state 9**, 9 above the
   escalation threshold, and the binding workload has now moved twice. The
   specific page-crossing access has not been isolated.
6. **The sampled 2,924-cycle worst bank-5 invocation is not a bound.** The
   calculated worst is 4,062, and no run has produced it.
7. **`cb_flags`'s REVIVED bit has no producer.** The guard is correct and an
   injected bit is skipped; what is missing is a revival mechanic. NC10's
   condition cannot arise for that reason.
8. **NC09 and NC12 are defence in depth** whose necessity cannot be
   demonstrated while the cursor is monotonic and `act_actor` is cleared on
   consumption. They become load-bearing the moment anything re-enters an
   order.
9. **The 15-byte fixed-bank draw leaves five authorised bytes unspent**, and
   the gate asserts the draw as an equality so they cannot be taken quietly.
   Bank 63 has **5 bytes** between the current draw and the cumulative
   ceiling.
10. **Two logical battle-loop iterations can occur in one video frame.**
    Measured. It is accommodated, not eliminated.
11. **The two new qualification harnesses are host-driven.** They execute the
    shipping module under a host CPU model with a stubbed generator where a
    chosen byte is required; they are evidence about the routines, not about a
    frame.
12. **No Mesen item covers the scheduler.** Every production claim here rests
    on the verification emulator and host execution; an independent emulator
    has not seen a scheduled turn.

## 20. Remaining formal qualification obligations

Carried into the separately authorised 022-E.3:

| # | obligation |
|---|---|
| 1 | Mesen qualification items for a scheduled round, the input gate, the highlight and the diagnostic exit — limitation 12 |
| 2 | a capture of the highlighted acting member, attributed by `rom_sha256` |
| 3 | determinism (`make validate`) and a reproducibility pass on the candidate |
| 4 | the full negative-control sweep executed end to end as a single recorded run |
| 5 | the empty-population hold stated as injection-reachable rather than implied to be reachable in play |
| 6 | the water margin re-measured if anything relocates bank 62 or 63 code |
| 7 | OAM and sprites-per-scanline reconfirmed for a battle frame with the scheduler running |
| 8 | the five unratified fixed-bank bytes dispositioned or released |

**An implementation regression gate is not a formal production qualification**
and this report does not treat it as one.

## 21. Accepted artifact and release-package preservation

| artifact | state |
|---|---|
| accepted M2-F.1 ROM `d0f4dab7…` | **present and unmodified** at `release-m2f1-candidate/jrpg-engine-demo.nes`, verified by hash |
| accepted CHR `c14cf5ea…` | unchanged, and the candidate's CHR is byte-identical to it |
| `release`, `release-demo`, `release-engine`, `release-m2d`, `release-m2e`, `release-m2f1-candidate`, `release-m2f-candidates` | **0 changed files** across all seven |
| `evidence/owner-validation/` | **0 changed files** |
| the feasibility review archive `fa930f7c…` | unchanged |
| the committed feasibility evidence | unmodified; no failed experiment was overwritten with a corrected result |

No release designation was created and no Executive validation is requested.

## 22. Branch, revision and working-tree status

| | |
|---|---|
| branch | `m2f-combatant-state` |
| starting revision (verified) | `83719ebdcfca5226dc4588f0d6e6c139415af957` |
| protected `main` | `e1b17584b4de61463b1fab829e3db07bc40af694` — **unchanged** |
| main integration | **none** |
| milestone tags | **none created** |
| history rewriting | **none** |
| repository publication | **none** |

**The exact final source revision is recorded in §22.1 below, which is written
after the implementation commit** — a commit cannot contain its own identity,
and §16 forbids manufacturing a self-referential one.

## 23. Proposed 022-E.3 production qualification matrix

Offered for Headquarters review. **It is a proposal, not a claim that any of
it has been executed.**

| ID | proposed production qualification criterion | how it would differ from E.2 |
|---|---|---|
| Q01 | candidate revision and ROM identity reproduced by a clean build | E.2 built once; E.3 rebuilds and compares |
| Q02 | `make validate` determinism, two complete builds byte-identical | not run in E.2 |
| Q03 | three reproducibility passes of the gate | E.2 ran it once |
| Q04 | Mesen: a scheduled round completes, every combatant acting once | **no independent emulator has seen a scheduled turn** |
| Q05 | Mesen: ordinary input refused in a non-owning stage | the gate's oracle is the verification emulator only |
| Q06 | Mesen: the highlighted acting member captured, attributed by `rom_sha256` | E.2 reads the nametable; E.3 would capture the frame |
| Q07 | Mesen: the diagnostic exit restores exploration | |
| Q08 | the full negative-control sweep as one recorded end-to-end run | E.2 ran the sets separately |
| Q09 | every control's patch applies and every key selects tests, in the gate | already enforced; E.3 re-states it with the sweep |
| Q10 | NC01–NC29 dispositioned against the final qualified build | E.2 reconciled against the candidate |
| Q11 | the water sweep on the final build, binding workload named | |
| Q12 | complete-frame accounting on the final build, `missed_count` 0 | |
| Q13 | far-call depth, per-iteration scene calls and phase permission, three assertions | |
| Q14 | the resource ledger re-derived from the final map, draw as an equality | |
| Q15 | CHR byte-identity to `c14cf5ea…` | |
| Q16 | the 512-byte reservation and the 13-byte surplus untouched | |
| Q17 | OAM and sprites-per-scanline for a battle frame with the scheduler running | **not measured in E.2** |
| Q18 | the exhaustive module harnesses re-run against the qualified source | |
| Q19 | the accepted M2-F.1 artifact and all seven release packages unchanged | |
| Q20 | P01–P11 re-dispositioned with their E.3 obligations closed or carried | |

## 24. Outstanding decisions requiring Headquarters disposition

1. **The five unratified fixed-bank bytes.** 022-E.2 §4 authorised 20 and
   ratified 15. The implementation drew exactly 15 and the gate pins it as an
   equality. **Disposition requested:** release the five, or record them as
   reserved against a named future need.
2. **NC10's deferral.** Its condition cannot arise because no revival mechanic
   exists. **Disposition requested:** confirm it stays deferred to the
   authorised path that introduces revival, rather than being closed here.
3. **NC09 and NC12 as retained defence in depth.** Neither condition is
   reachable. **Disposition requested:** confirm the guards are retained
   deliberately, as 022-E.1 recorded, rather than being removed as dead code.
4. **The enemy placeholder's silence.** An enemy turn produces no visible
   action, not even a message. Making it legible would be a presentation
   change §18 does not authorise. **Disposition requested:** whether a
   placeholder message is wanted before any demonstration.
5. **Whether the empty-population hold should remain injection-only.**
   Reaching it in play needs a mechanic that removes a combatant, which is
   excluded. No change is proposed; the disposition is whether E.3 should
   state it as a limitation or as a deferred case.
6. **The water margin's trajectory.** 112 at M2-F.1, 109 now, threshold 100,
   and the binding workload has moved twice. **Disposition requested:**
   whether isolating the specific page-crossing access should be authorised
   before it matters, or left until the margin falls further.

## 25. THE IMPLEMENTATION REGRESSION GATE FAILED, AND THE CONFLICT IS SUBMITTED RATHER THAN PATCHED

**`make test-parallel` on the candidate: 1,427 discovered, 1,383 passing, 37
failures and 7 tests with no terminal outcome.** The inventory reconciled
exactly — missing 0, duplicated 0, unexpected 0, expected failures 0 — and
every artifact was unchanged. The gate's log is
`evidence/m2f2-production/gate_1427.log`.

**022-E.2 §13.1 is explicit: "Where a previous demonstration-specific
assertion conflicts with newly authorized behavior, submit the exact conflict
and proposed equivalent regression coverage before retiring or materially
changing it."** So this section is the submission. **No inherited assertion has
been edited.**

### 25.1 The measurement, and why it is two runs

Both inherited suites were run twice on the same candidate ROM, differing
**only** in the session's battle-readiness definition and in no assertion at
all. `evidence/m2f2-production/inherited_conflicts.txt` holds the full lists.

| | battle (86) | combat (35) | distinct |
|---|--:|--:|--:|
| **A** — `enter_battle` unchanged: the first composed, visible frame | **25 failing** | **16 failing** | **41** |
| **B** — `enter_battle` additionally waits for a scheduled party actor to own a turn | **11 failing** | **12 failing** | **23** |

| | |
|---|--:|
| fixed by the readiness wait | **25** |
| **broken** by the readiness wait | **7** |
| failing either way | **16** |
| **the conflict set, as a union** | **48 subtests across 41 distinct tests** |

**THE TWO SETS ARE NOT NESTED, AND THAT IS THE FINDING.** One readiness
definition cannot serve both populations: the interface tests need a turn to be
owned before a press can act, and the M2-F.1 initialization tests need the model
exactly as the initializer left it. By the time a turn is owned the scheduler
has drawn initiative, built the order and advanced the stage — which is what
§9.2 requires it to do. **Both populations are right about their own subject**,
which is why the wait is implemented in `support.BattleSession.wait_for_a_turn`
and is **deliberately not called from `enter_battle`**.

### 25.2 Class A — the input gate, 25 tests

**Mechanism.** Measured: `act_actor` is `$FF` for **six frames** after the
scene becomes visible and becomes 3 on the seventh. `cb_sync_actor` refuses
ordinary input throughout, exactly as P02 requires. Every one of these tests
presses inside that window, so the interface does not move and the assertion
reads an unchanged value.

**This is authorised behaviour, not a defect.** §10.2 requires ordinary input
rejected during entry, initiative construction, sorting and actor selection,
and the round is constructed at one dispatch per frame with at most two
combatants rolled per invocation — so several frames must pass before a turn
can be owned.

**Proposed equivalent coverage.** The same tests, unchanged, preceded by
`self.s.wait_for_a_turn()`. Every press and every assertion survives; only the
starting state changes, to the state M2-D's battle was in on its first frame.
The refusal itself does not lose coverage: it is qualified by
`qualify_input_ownership.py` (8/8, observed at the decision instruction) and by
`EmulatedSchedulerInputOwnership`, which press **deliberately** inside the
window.

### 25.3 Class B — the entry state, 7 tests

**Mechanism.** These read the combatant model or the composed scene at
`enter_battle`'s return and compare it against what `cb_initialize` writes.
They pass as things stand and **fail under the class-A remedy**, because the
scheduler legitimately moves `cb_init`, `cb_tie`, `cb_order`, `cb_turn`,
`act_actor` and `rng_state` within the first frames.

**Proposed equivalent coverage.** None of them needs changing if the class-A
remedy is applied **per test** rather than to `enter_battle`. That is the
recommendation: `wait_for_a_turn()` in the 25 input tests, nothing at all in
these 7.

### 25.4 Failing either way — 16 tests, individually diagnosed

Four distinct causes, and they are not interchangeable.

**(a) Fields M2-F.1 left at a placeholder that the scheduler now owns — a
genuine conflict with authorised behaviour.**

| test | asserts | authorised behaviour |
|---|---|---|
| `test_the_turn_order_is_the_identity_permutation` | `cb_order` is `[0..7]` | `do_init` sentinel-fills it and the sort builds a compact order; measured `[255]*8` at the sampled instant |
| `test_the_rng_is_seeded_non_zero` | `rng_state` **equals** `CB_RNG_SEED` | §7.2 authorised seeding from the frame counter; the literal is now only the fallback. Measured `(241, 249, 191, 107)` |
| `test_every_volatile_field_starts_cleared_and_the_mark_is_the_sentinel` | `cb_init`/`cb_tie` are 0 | the round draws them |
| `test_a_second_battle_initializes_as_the_first_did` | two entries produce identical models | **two battles are deliberately seeded differently** — P05 |

**Proposed equivalent coverage:** assert the fields the *initializer* owns at
entry and the fields the *scheduler* owns after a round is constructed, which
is what `qualify_production_scheduler.py` S5 and S7 and
`EmulatedSchedulerRound` already do. For the seed, the surviving claim is the
one the test's own docstring states — a zero LFSR state is a fixed point — and
`EmulatedSchedulerSeed.test_the_generator_state_is_non_zero_once_a_battle_has_started`
asserts exactly that.

**(b) The gated diagnostic selectors — AN OWNERSHIP QUESTION, AND THE ONE ITEM
THAT NEEDS A HEADQUARTERS DECISION BEFORE ANY REMEDY.**

`test_a_whole_battle_writes_no_persistent_party_byte` and
`test_mp_is_untouched_and_the_model_has_no_mp_field` fail in their **setup**,
with "the formation selector never completed". SELECT and B + SELECT are
handled inside `bt_input`, so the gate refuses them unless a scheduled party
actor owns the turn.

§10.2's list of states where ordinary input must be rejected includes actor
selection and enemy placeholder processing and **carves out only the
diagnostic START exit** (§11.5). The implementation follows that letter. But
the formation and environment selectors are **diagnostic controls, not
gameplay actions** — and the M2-E closure already carries the maintenance
obligation that diagnostic controls be separated from gameplay controls before
a demo release.

> **Disposition requested: should the diagnostic formation and environment
> selectors join START in the always-honoured set, or remain subject to the
> input gate?** The implementation does not presume either answer. Honouring
> them costs the same one comparison the START arm costs and changes no
> gameplay path; refusing them is what §10.2 says literally.

**(c) A one-frame queue lag sampled once — a latent defect in the inherited
test, not caused by the scheduler semantics.**
`test_exactly_one_name_is_highlighted_and_it_is_the_actor` reports highlighted
row `[0]` against `bt_actor` 3. The names redraw goes through
`stream_queue_bytes` and the NMI drains it in the next vertical blank, so the
nametable follows `bt_actor` by one frame — measured, frame 6 to frame 7. Under
M2-D `bt_actor` never changed during a battle unless the player pressed
LEFT/RIGHT, so a single sample was always taken outside the window.
`test_the_acting_member_stands_forward_and_no_other_does` and
`test_the_ready_position_never_writes_the_formation` are the same shape.
**Proposed equivalent coverage:** judge the second of two consecutive samples
with the same actor, which is what
`EmulatedSchedulerActorAuthority.test_the_highlight_in_the_nametable_follows_the_scheduled_actor`
does, and which still catches a permanently wrong highlight.

**(d) Two inherited tests that were passing by luck, of shapes this project has
already diagnosed once each.**

| test | the defect | where it was already recorded |
|---|---|---|
| `test_a_steady_battle_frame_queues_nothing` | asserts the peak is **exactly 0** while sampling at a frame boundary, where `ppubuf_len` is always zero. Measured peak **48** now the names redraw on an actor change | CLAUDE.md records this exact test as **the eighth vacuous shape found in this project** |
| `test_every_preserved_field_is_identical_after_one_battle` | compares **`chr_r0`** before and after a battle. R0 is the animated water bank; equality held only because one battle's frame count happened to leave it on the same animation frame. Measured 12 against 10 | **the same file already removed `chr_r0` from `test_repeated_transitions_are_stable`'s list for this exact reason**, with a comment saying so |

**Proposed equivalent coverage:** for the first, assert the arithmetic — the
names redraw's peak is **48** and a steady frame with no redraw is **0** — as
020-G required for the command cursor's 30. For the second, drop `chr_r0` from
the equality list exactly as the sibling test already does, and keep
`test_the_water_bank_is_restored_to_an_approved_value`, which is the correct
criterion and still passes.

### 25.5 What was changed, and what was not

**Changed** — three `HostM2f1ResourceMetadata` failures, which were correct to
fail: `config/engine-demo.json` must state the measured occupancies and banks
4, 5 and 63 moved. The records are updated and the bank-63 test is **stricter**
than before: it now requires both ceilings and the word "unratified", so the
five unspent bytes cannot read as spendable.

**Not changed** — every one of the 41 inherited tests above. No assertion was
weakened, no coverage removed, no test renamed or deleted.

**I01–I42 is therefore not presented in this revision.** I38 (inherited
inventory preserved) and I39 (implementation regression gate passed) cannot be
answered PASS until this submission is dispositioned, and a matrix in which two
entries are provisional would invite the rest to be read as settled. The matrix
and its programmatic totals (`tools/count_acceptance_matrix.py`) follow the
disposition.

---

# PART II — 022-E.2-R, THE CORRECTIVE ENGINEERING

> Assignment 022-E.2-R and the D01–D06 dispositions. **Part I above is
> preserved unchanged, including §25's record of the FAILED gate**, because
> 022-E.2-R §2 requires the historical result retained.

## 26. The D01–D06 dispositions as implemented

| | disposition | implementation |
|---|---|---|
| **D01** | per-test readiness, not global | **20** per-test waits, measured as (failures without readiness) − (failures with readiness) on the candidate they were applied to. No wait on an already-passing test |
| **D02** | diagnostic authority separated from gameplay input | `cb_diag_request` in `combat_adapt.s`, bank 4, the ONE definition of all three approved transitions |
| **D03** | ROUND_SORT qualified by instrumented execution | **11 of 11**, classified on every line as instrumented, with the authentic TURN_SELECT evidence retained as corroboration |
| **D04** | resource metadata verified against the final build | §6.2's rebuild: ROM, PRG, CHR **and manifest** byte-identical |
| **D05** | the seven nonterminal outcomes explained | `RecordingResult.addSubTest` — all seven were subtest-only failures; 37 + 7 = 44 reconciles |
| **D06** | production negative controls executed | NC01–NC29 against the production module, plus seven production controls |

## 27. The diagnostic transition authority

**Diagnostic authority is not gameplay authority.** `cb_diag_request` grants no
command selection, opens no submenu, moves no cursor and publishes no
combatant. It requests one of exactly three transitions that already existed
and were already approved.

### 27.1 The activation matrix, enforced by one comparison

`bt_phase == BT_PHASE_MENU` is the whole gate, and it is not a shortcut: every
scheduler stage runs with the phase at MENU, because `battle_init_state` sets
MENU and `do_select` never writes `bt_phase`.

| state | START | SELECT | B+SELECT | qualified by |
|---|---|---|---|---|
| ROUND_INIT (incl. the empty-population hold) | permitted | permitted | permitted | D06 |
| ROUND_ROLL | permitted | permitted | permitted | D01, D02 |
| ROUND_SORT | permitted | permitted | permitted | **D03, instrumented** |
| TURN_SELECT | permitted | permitted | permitted | D04 |
| enemy placeholder | permitted | permitted | permitted | D05 |
| authorized party command menu | permitted | inherited | inherited | D07 |
| ability submenu | inherited | inherited | inherited | D11 |
| legitimate target selection | inherited | **the group toggle** | inherited | D10 |
| unfinished playback | **no new activation** | rejected | rejected | D12 |
| battle entry / exit / forced-blank maintenance | **no new activation** | rejected | rejected | D12, D16 |

**THE FIRST GATE HONOURED START DURING UNFINISHED PLAYBACK**, which extends it
into a phase M2-D did not authorise it in — `bt_input` returns immediately for
ANIM. §4.2 forbids that by name, and the comparison is what prevents it.

### 27.2 Button and chord interpretation

| input | read from | meaning |
|---|---|---|
| START | `pad1_new`, the EDGE | the diagnostic exit; **tested first** |
| SELECT | `pad1_new`, the EDGE | environment recomposition |
| B | `pad1`, the HELD state | with a SELECT edge, formation replacement |

* **An accepted exit outranks every other diagnostic request.** §4.3 requires
  it and **the inherited order was the opposite**: `bt_input` tested SELECT
  first and returned from the recomposition arm, so a simultaneous edge never
  reached START. The inversion is deliberate, and D07 measures it — phase
  EXIT with REDRAW and NEWFORM unchanged.
* **B+SELECT resolves to formation replacement and cannot also read as
  environment selection** (D08: the formation nibble of `bt_sel` moved, the
  environment nibble did not).
* **An accepted chord cancels nothing** (D09): cancellation is the B EDGE in
  the submenu and target arms, which this routine never reaches.
* **An accepted edge is consumed exactly once per video frame** (D13, D14),
  by the common-path clear in `bt_update`.
* **SELECT keeps its group-targeting meaning** (D10): zero entries to
  `cb_diag_request` were observed with the phase at TARGET.

### 27.3 Transition precedence — P01

The request is recognised at the approved safe boundary: `battle_enter`'s loop
tests `bt_phase` after `battle_frame` returns, and the recomposition runs
through the existing transition machinery in forced blank. Measured: **0**
bank-5 invocations after an accepted START while the phase is EXIT (D16), and
**0** in the same logical iteration after an accepted maintenance request
(D03's S07).

### 27.4 What it cost

**Zero fixed bank.** `cb_diag_request` is 6 bytes of BANK 4. Bank 63 is
unchanged at **4,305**; the cumulative draw is **78 of 83** and the five
unratified bytes are unspent.

## 28. ROUND_SORT — D03, instrumented

**EVIDENCE CLASSIFICATION: instrumented execution of the actual production
routines. NOT unmodified authentic controller-driven execution.**

The harness controls exactly one thing: it returns early from bank-5
invocations while the stage is ROUND_SORT, by executing `cb_entry`'s own RTS
at the emulator level, so `far_call`'s epilogue still restores the outgoing
bank. It writes no scheduler field and patches no instruction.

| | |
|---|---|
| why instrumentation is needed | ROUND_SORT is observed at the diagnostic boundary about **three times in 400 frames**; across 589 authentic entries, 4 landed there and **every one recorded `pad1_new` $00** |
| the §2 precondition, proven | `cb_order` still **unbuilt** (all `$FF`) and initiative drawn for every participant — a pre-sort state, not a stage nibble restored over post-sort state |
| result | **11 of 11**, all ten required assertions plus the validity precondition |
| corroboration retained | the authentic **TURN_SELECT** qualification (D04), equally transient, and the shared `cb_diag_request` both stages reach |

**Six harness investigations are retained**, four of them wrong: acceptance
judged one instruction in; the belief that the edge arrives a frame late
(disproved by a single-frame probe); alternation across the preceding stage,
which released the button on the one frame that mattered; answering owned
turns with `tap()`, which runs frames **outside** the observer; the S08
comparison taken across free-running frames; and its replacement looking for
the service-0 call after the press loop had already stepped past it.

## 29. The presentation pipeline — §4

Every stage of one scheduled actor change, timed at the instruction that
performs it. **No stage was missing.**

| frame | stage |
|--:|---|
| 6 | bank 5 publishes `act_actor` `$FF → $03`; `cb_sync_actor` writes `bt_actor` 0 → 3; names-dirty raised — all in one frame |
| 7 | the queue accepts the redraw as **four 12-byte writes, 48 of 84**; the NMI drains all 48 |
| 8 | the highlight transfers in the nametable **and** the ready displacement reaches OAM |

A **2-frame rendering-pipeline boundary**, not a presentation defect. The
highlight and the ready displacement arrive on the same frame, so the
"stands forward" failure was the same boundary rather than a second fault.
`bt_ready_offset` reads only `bt_phase`, which is MENU throughout the
scheduler's stages, so the displacement does follow the scheduled actor.

**The idle animation is real and is retained**: `bt_pose` of the acting member
cycles 0 → 1 → 0 during the command menu, three frames on one pose and sixteen
on the other.

## 30. The queue question — resolved as residual occupancy

A battle frame in which `bt_actor`, `bt_phase`, `bt_sel` and the scheduler
stage all held still showed a 30-byte instruction-level peak.
`tools/investigate_queue_producer.py` instrumented the lowest shared enqueue
routines — `stream_queue_bytes`, `queue_write_bytes`, `queue_write_fill` — over
90 quiescent frames and observed **0 accepted commands**.

**It was residual occupancy, not a new enqueue.** `peak_at_nmi_entry` samples
at the NMI vector instruction, which is exactly where the queue still holds
what the *previous* frame enqueued. §2 required that distinction; one idle
frame before the window opens makes it, and the inherited requirement holds
unchanged — **a quiescent battle frame queues nothing, asserted as 0**.

The two REQUIRED updates are **48** (four 12-byte `wtext` name writes) and
**66** (the menu column). A completed turn raises both and `bt_update` writes
at most one per frame, so pinning the figure to 48 alone was wrong.

## 31. The seven nonterminal outcomes — D05

**All seven were subtest-only failures, and the harness could not record
them.** `TestCase.subTest` reports each failing block through `addSubTest`,
and when any block fails the test method's own outcome is never fed to
`addSuccess` — so `outcomes[test.id()]` stayed unwritten and the
reconciliation reported "reached NO terminal outcome". `RecordingResult` did
not override `addSubTest`.

| test | final executed outcome |
|---|---|
| `EmulatedBattleActiveCharacter.test_exactly_one_name_is_highlighted_and_it_is_the_actor` | **PASS** — §2's bounded settlement |
| `EmulatedBattleActiveCharacter.test_the_acting_member_stands_forward_and_no_other_does` | **PASS** — same boundary |
| `EmulatedBattleActiveCharacter.test_the_highlight_survives_every_selection_phase` | **PASS** — D01 readiness |
| `EmulatedBattleTargetMode.test_both_sides_support_the_toggle` | **PASS** — D01 readiness |
| `EmulatedBattleTargetMode.test_no_cursor_marks_an_unoccupied_party_slot` | **PASS** — D01 readiness |
| `EmulatedCombatInitialization.test_every_volatile_field_starts_cleared_and_the_mark_is_the_sentinel` | **PASS** — §3's initializer boundary |
| `HostM2f1ResourceMetadata.test_bank_four_and_six_occupancy_is_measured` | **PASS** — the records updated |

**None is classified as an ordinary assertion failure and none is counted as
passed by a later aggregate**: each has its own executed outcome above.
`HostGateSubTestOutcomes` pins the hook with a synthetic probe, and the
arithmetic reconciles — **37 recorded failures + 7 nonterminal = 44 = 41
affected emulated tests + 3 resource-metadata tests.**

## 32. The complete implementation regression gate — R6

| | |
|---|--:|
| invocation | `make test-parallel`, 4 workers, `JRPG_QUICK` unset |
| source revision | the final implementation commit, §36 |
| candidate ROM | `4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85` |
| expected = executed | **1,430 = 1,430** |
| **PASSING** | **1,430** |
| failures / errors / skips | **0 / 0 / 0** |
| missing / duplicated / unexpected | **0 / 0 / 0** |
| **nonterminal outcomes** | **0** |
| expected failures / unexpected successes | 0 / 0 |
| parallel efficiency | 0.84 |
| artifacts before and after | all six **unchanged** |

**VERDICT: PASS.** The earlier failed gate is retained in §25 as historical
evidence.

### 32.1 Inventory reconciliation, by identity

**BY SET DIFFERENCE OVER ACTUAL IDENTITY LISTS, not by arithmetic.** The
baseline list is discovered from the M2-F.1 administrative closure
(`21c4c711`) and the final list from the submitted revision; both are
committed in full, with their difference:

| file | contents |
|---|---|
| `evidence/m2f2-production/identities_baseline.txt` | **1,402** identities at `21c4c711` |
| `evidence/m2f2-production/identities_final.txt` | **1,430** identities, final |
| `evidence/m2f2-production/identity_set_difference.txt` | the difference, enumerated |

| | |
|---|--:|
| **added** | **29**, every one listed |
| **removed** | **1**, listed |
| net | **+28** |

**The 29 added and the 1 removed, accounted for individually:**

* **28 genuinely new** — `test_emulated_scheduler` (15: `EmulatedSchedulerRound` 4, `EmulatedSchedulerActorAuthority` 4, `EmulatedSchedulerInputOwnership` 2, `EmulatedSchedulerSeed` 3, `EmulatedSchedulerRecomposition` 2), `HostSchedulerDiscipline` (9), `HostGateSubTestOutcomes` (3, the D05 correction) and `HostPythonDriverControlAnchors.test_the_production_driver_runs_every_production_control` (1).
* **1 is the authorized B1 replacement** —
  `EmulatedBattleActiveCharacter.test_the_retired_actor_cycle_cannot_alter_ownership`
  added, and
  `EmulatedBattleActiveCharacter.test_the_actor_cycles_only_through_occupied_slots`
  is the single removal. **This supersedes the earlier framing of "28 new and
  a rename netting zero"**: the set difference is 29 added and 1 removed, and
  that is the authoritative statement.

**35 tests changed their observation boundary or readiness WITHOUT changing
identity**, so they appear in neither list's difference: 20 readiness waits, 6
scheduler-owned-field boundaries, 3 presentation boundaries, 1 queue boundary,
1 `chr_r0` expectation, 1 naturally scheduled transfer and 3 seed/order
reconciliations. Each carries a seven-field record in
`evidence/m2f2-production/assertion_change_record.md`.

## 33. Production requalification — R7

All measured against the final candidate; none transferred from an earlier one.

| | result |
|---|---|
| PRG: bank 4 / 5 / 62 / 63 world code | 2,773 / 1,556 / 6,879 / **4,305** |
| fixed-bank draw | **78 of 83**, five unratified bytes **unspent** |
| internal RAM, overlay, protected reservations | **unchanged by M2-F.2** — ZP **166**, BSS **694**, committed **1,628** of 2,048, unallocated **420**, reservation draw **105 of 124**, remaining **407**, surplus **13**; `resource_report.py` verdict **HELD** |
| CHR | **`c14cf5ea…`, byte-identical to the accepted M2-F.1 image** |
| missed deadlines, 600 frames | **0** |
| worst ACTIVE / margin | 11,469 / **18,311** |
| far-call nesting depth | **1** |
| far calls per frame, worst / frames above the bound | **2 / 0** |
| scene calls per logical iteration | **1 in every class** |
| peak stack | 23 of 256 |
| VRAM queue at NMI entry | 66 of 84 |
| mapper / NMI invariants | no mapper write and no switchable-bank execution in the NMI; neither new module names a far-call symbol |
| **water, 1,308 writes** | **0 outside vblank**, 0 partial drains |
| water margin per workload | production 113, state 0 113, state 1 115, **state 9 109 — binding** |
| escalation threshold | 100 — **margin 9 cycles, NOT an escalation** |

**The water figure is unchanged from the pre-correction candidate**, which is
the expected result and is now measured rather than assumed: the diagnostic
authority added 6 bytes to bank 4 alone and moved no fixed-bank code. §6.3
required it re-measured regardless, because placement and timing are distinct
from occupancy.

### 33.1 Negative controls

| set | result |
|---|---|
| NC01–NC29 against the **production module** | **16 discriminating, 2 conditions cannot arise, 11 reconciled by a ROM-level oracle, 0 not proven — 29 of 29** |
| the seven production controls | **6 discriminating, 1 condition prevented, 0 not proven** |
| mandatory anchor checks (020-G §4) | every control's patch applies to the current sources; every key selects a non-zero number of tests — **enforced from the GATE** |

**Three stale anchors and one lost class declaration were caught by the gate's
own checks**, each within a second: `break_combat_newform_always_raised.py`
and `break_combat_newform_never_raised.py` stopped matching `battle.s` when
the diagnostic transitions moved; `break_prod_edge_on_refusal_only.py`
likewise; and `EmulatedBattleTargetMode`'s class header was consumed by B1's
method replacement, silently making nine tests methods of another class.

## 34. P01–P11, final dispositions

Part I §18 carries the full reasoning; this is the final state after the
corrective work, with the evidence that closed each.

| ID | location | executed qualification | classification | result | remaining E.3 obligation |
|---|---|---|---|---|---|
| **P01** | `cb_diag_request`'s START arm; `battle_entry.s`'s loop | `qualify_diagnostic_transitions.py` 4/4, `qualify_diag_authority.py` D07/D16, `qualify_phase_authority.py` 3/3 | emulation-verified | **SATISFIED** | a Mesen item for the exit |
| **P02** | `cb_sync_actor`'s carry; `battle.s`'s `bcs ordinary_input` | `qualify_input_ownership.py` **8/8** at the decision instruction; control `break_integ_input_gate.py` | emulation-verified + control | **SATISFIED** | none |
| **P03** | the common-path `pad1_new` clear | **§40's G01–G06, each requiring its named stage AND a live edge**; D13, D14; control `break_prod_edge_on_refusal_only.py` | emulation-verified (3 of 6 stages instrumented and labelled) + structural | **SATISFIED** — premise measured (`bt_timer` 32, 31, **29**) | none |
| **P04** | `do_init`'s `both_sides_live` arm | S8; D06 (both maintenance requests in the hold) | host-driven + emulation | **SATISFIED** | state the hold as injection-reachable |
| **P05** | `cb_seed`'s bounded double-read | R4 (NMI injected at **all 14** instruction boundaries); control `break_prod_incoherent_seed.py` | host-driven on the shipping routine | **SATISFIED** | none |
| **P06** | bank 5 owns the actor; bank 4 adapts | A01 (**105 `act_actor` writes, all bank 5**), L06, B1's replacement, **§41's instruction-level observer in both builds** | emulation-verified | **SATISFIED** — no transient unauthorized actor on the candidate | none |
| **P07** | `complete_turn`'s witness; the publication at `bt_anim_tick` | L01–L04, S7, `EmulatedSchedulerRecomposition` | emulation + host-driven | **SATISFIED** for all seven §9.4 demonstrations | none |
| **P08** | `cb_sync_actor`'s `bt_actor` write | the **nametable** oracle; `qualify_presentation_pipeline.py` | emulation-verified from VRAM | **SATISFIED** | a Mesen capture of the highlight |
| **P09** | `battle_entry.s`'s conditional dispatch | three independent assertions, each with a control | emulation, instruction level | **SATISFIED** | none |
| **P10** | the final linked build | the linker map, frame accounting, the water sweep | host-verified + emulation-measured | **SATISFIED** | re-measure water after any bank 62/63 relocation |
| **P11** | this document and `evidence/m2f2-production/` | the four control dispositions kept apart (§42.1); the actual identity lists (§44); §44.1's stale-reference resolution | documentary | **SATISFIED** | the seven outstanding control obligations in §42.1 |

## 35. I01–I42 — the implementation acceptance matrix

**Totals are derived programmatically** by
`tools/count_acceptance_matrix.py`, which parses this table, requires the
identifier set to be exactly I01–I42 with no duplicate and no gap, and refuses
a verdict that is not one of PASS, FAIL or BLOCKED.

| ID | implementation criterion | verdict | evidence |
|---|---|---|---|
| I01 | Accepted starting revision verified | **PASS** | §1, `starting_position_R.txt` — `83719eb` |
| I02 | Accepted production artifact preserved | **PASS** | `d0f4dab7…` present and unmodified; CHR byte-identical |
| I03 | 022-D and feasibility acceptance recorded | **PASS** | §1 |
| I04 | Actual production RNG matches reference | **PASS** | R1 — 64 states, 0 mismatches, (8,9,23) read from the routine |
| I05 | Coherent seed sampling established | **PASS** | R4 — 14 of 14 boundaries, injection verified fired |
| I06 | Nonzero fallback and qualification override established | **PASS** | R3; `HostSchedulerDiscipline`; `qualify_seed_override.py` |
| I07 | Actual mapper exhaustive qualification | **PASS** | R2 — **12,032** pairs, 0 wrong |
| I08 | Rejection exhaustion and resumption | **PASS** | S2 — suspended with the cursor unmoved, resumed to the modelled value |
| I09 | Logical RNG accounting and wrap | **PASS** | **CORRECTED BY 022-E.3-R2.** Previously reported PASS on *R5; S8 (no RNG consumed in the hold)* -- and neither establishes it: R5 is the FRAME counter's wrap into the seed and S8 is the empty hold, while `rng_calls` itself was dormant. Now RC01-RC07 (16 per eight-combatant round, sparse populations, rejections free, suspension, resumption, modulo-256 wrap, the empty hold), RC09/RC10 (lifetime) and RC14. `M2F2_RNG_ACCOUNTING_CORRECTION.md` §8 |
| I10 | Candidate A signed arithmetic and saturation | **PASS** | S1 — **65,536** pairs, 5,880 saturating high, 514 floored |
| I11 | Eligibility and sparse population handling | **PASS** | S4 (all 256 flag values), S10 (holes, KO) |
| I12 | Compact order and strict comparator | **PASS** | S5, S9 (exact ties broken by tie key then slot) |
| I13 | Invalid-index and partial-order protection | **PASS** | S6 — 37 invalid values, 0 published, sentinel ends the round |
| I14 | Maximum two-combatant invocation bound | **PASS** | S3 — counted at `roll_one`'s entry address |
| I15 | Correct round and cursor progression | **PASS** | S7, `EmulatedSchedulerRound` |
| I16 | At most one permitted turn per round | **PASS** | S7 — 4 complete rounds, 0 duplicates, 0 missing |
| I17 | Exclusive scheduler actor authority | **PASS** | A01 — 105 writes, all bank 5, 0 bank 4 |
| I18 | Deterministic no-effect enemy turns | **PASS** | L05 — 52 frames, `bt_actor` left the party range 0 times |
| I19 | Empty-population hold | **PASS** | S8, D06 |
| I20 | Completion freshness and lifecycle invalidation | **PASS** | L01–L04; `assert_round_invalidated` |
| I21 | Inherited command and targeting integration | **PASS** | D10, D11; `EmulatedBattleTargetMode` |
| I22 | Accepted and rejected input-edge lifetime | **PASS** | D13, D14; the gated/bypass control pair |
| I23 | Actual decision-boundary fixture coverage | **PASS** | §40 — G01–G06 require the NAMED stage **and** a live intended edge, both recorded; the bypass build scores 3 of 9 |
| I24 | Manual actor-cycle retirement | **PASS** | §41 — `bt_next_actor` entered **0 / 60**, unauthorized `bt_actor` values **0 / 60** clean against control; `manual_cycle` DISCRIMINATING |
| I25 | Visible highlight and ready displacement | **PASS** | the nametable oracle; the frame 6–8 pipeline |
| I26 | Inherited animation behavior | **PASS** | the four playback figures, consistent and distinct |
| I27 | Formation replacement | **PASS** | `EmulatedCombatFormationReplacement` at the maintenance boundary |
| I28 | Environment-only preservation | **PASS** | all 235 bytes across service 0; D03's nine-field comparison |
| I29 | Exit precedence and exploration restoration | **PASS** | D07, D16; `EmulatedBattleReturnLifecycle` |
| I30 | Field ownership and scratch lifetime | **PASS** | Part I §8; `HostCombatOverlayLedger` |
| I31 | Fixed-bank authorization compliance | **PASS** | 4,305 of 4,310; draw asserted as an EQUALITY |
| I32 | RAM, CHR and protected reservations preserved | **PASS** | §33.2 — re-derived: ZP 166, BSS 694, committed 1,628, unallocated 420, draw **105 of 124**, surplus 13, verdict HELD; 0 new RAM; CHR `c14cf5ea…` identical |
| I33 | Mapper and NMI invariants | **PASS** | §33; neither module names a far-call symbol |
| I34 | Independent far-call and phase assertions | **PASS** | three assertions, three controls |
| I35 | Complete-frame and invocation measurements | **PASS** | 600 frames, buckets summing, 0 missed deadlines |
| I36 | Water-vblank qualification | **PASS** | 1,308 writes, 0 outside vblank, binding 109 against the 100 threshold |
| I37 | Negative-control applicability reconciled | **PASS** | §42.1 — 16 executed discriminating, 2 prevented, 1 reused, 10 positively qualified of which **7 carry an outstanding control obligation named in the table**; **7 of 7** production controls discriminating |
| I38 | Inherited regression inventory preserved | **PASS** | §32.1, §44 — actual identity lists and their set difference: **29 added, 1 removed**, each accounted for |
| I39 | Implementation regression gate passed | **PASS** | §32 — 1,430/1,430, zero of everything else |
| I40 | P01–P11 fully dispositioned | **PASS** | §34 |
| I41 | Evidence identities and documentation reconciled | **PASS** | §25 retained; §44.1 resolves every stale reference, including this report's own RAM figures |
| I42 | No unauthorized mechanics or repository actions | **PASS** | no §18 exclusion implemented; local commits only on `m2f-combatant-state`; `main` unchanged; no tag, no publication |

**Derived totals** (`evidence/m2f2-production/acceptance_matrix_totals.txt`):
42 identifier rows, 42 classifiable verdicts, 0 missing, 0 duplicated, 0
outside I01–I42 — **PASS 42, FAIL 0, BLOCKED 0.** No total in this document is
stated by hand.

**Implementation acceptance is not formal production qualification.** 022-E.3
remains separately gated and is not begun.

### 33.2 A CORRECTION TO THIS REPORT'S OWN RAM FIGURES

**Sections 9.2 and 33 first reproduced the M2-E ledger — BSS 686, committed
1,620, draw 97 of 124, unallocated 428 — and those figures are superseded.**
They were carried forward from the project's standing notes instead of being
re-derived from the final linked build, which is precisely the failure
CLAUDE.md §9 names: a configured value presented as a detected one. The
independent review caught it.

Re-derived by `tools/resource_report.py` against the final link
(`evidence/m2f2-production/resource_ledger_R5.txt`):

| | superseded figure | **actual linked** |
|---|--:|--:|
| zero page | 166 | **166** |
| BSS | 686 | **694** |
| committed | 1,620 | **1,628** of 2,048 |
| unallocated | 428 | **420** |
| reservation draw | 97 of 124 | **105 of 124** |
| remaining reservation | 415 | **407** |
| unreserved surplus | 13 | **13** |

The eight-byte difference is **M2-F.1's**, not M2-F.2's: 022-C §8 authorised
`pty_res` and `pty_lck` and M2-F.1 drew them. **M2-F.2 allocates none of it** —
every address it uses is an existing `=` alias over the M2-E overlay, so the
figures above are identical before and after this implementation. The
`resource_report.py` verdict is **HELD**: the draw is inside its authorisation
and the surplus is intact at exactly 13.

The +15-byte fixed-bank design and all five protected unused authorization
bytes are preserved unchanged.

## 36. Known defects and limitations

Part I §19's twelve stand, with these changes and additions:

1. **Resolved** — the 30-byte quiescent-frame queue write was residual
   occupancy, not a redundant enqueue (§30).
2. **Resolved** — the four presentation failures were a 2-frame rendering
   boundary, not a defect (§29).
3. **`manual_cycle` has no discriminating control**, because `cb_sync_actor`
   restores `bt_actor` on the next frame and the retirement keeps the names
   redraw deliberately. Recorded as a prevented condition, with NC12 and NC29.
4. **ROUND_SORT's diagnostic authority is instrumented evidence**, not
   authentic. TURN_SELECT is the authentic corroboration.
5. **The acting member's pose animates in the command menu** (`bt_pose`
   0 → 1 → 0), so any OAM comparison across an input needs matched runs.
6. **`chr_r0`'s equality held by luck of frame count** and is replaced by
   membership of the approved water-bank set plus "not the battle unit".
7. **The empty-population hold is reachable only by injection.**
8. **No Mesen item covers the scheduler or the diagnostic authority.** Every
   production claim rests on the verification emulator and host execution.
9. **The five unratified fixed-bank bytes remain unspent** and are protected.

## 37. Remaining formal qualification obligations

Carried into 022-E.3: Mesen items for a scheduled round, the input gate, the
diagnostic activation matrix, the highlight capture and the exit;
`make validate` determinism and reproducibility passes; the control sweeps as
single recorded end-to-end runs; OAM and sprites-per-scanline for a battle
frame with the scheduler running; the water margin re-measured after any
bank 62/63 relocation; and a disposition for the five protected bytes.

## 38. Artifact and repository status

| | |
|---|---|
| branch | `m2f-combatant-state` |
| protected `main` | `e1b17584…` — **unchanged** |
| accepted M2-F.1 ROM | `d0f4dab7…` — present, unmodified, not replaced |
| production candidate | `4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85` |
| CHR | `c14cf5ea…` — byte-identical to the accepted image |
| release packages | seven directories, **0 changed** |
| `evidence/owner-validation/` | **0 changed** |
| main integration / tags / history rewriting / publication | **none** |

The exact final source revision is recorded in the submission accompanying
this report rather than inside it, because a commit cannot contain its own
identity.

## 39. Outstanding Headquarters decisions

Part I §24's six stand. The diagnostic-selector question it raised as item 4
is **closed by D02**: the selectors are authorized in the scheduler's own
phases and rejected during playback, entry, exit and maintenance.

---

# PART III — the 022-E.2 independent-review evidence supplement

> Five targeted reconciliations. **No production source changed**, so §6's
> condition applies: the complete 1,430/1,430 gate result stands and the
> corrected qualification tools are qualified separately below.

## 40. Input-stage qualification — §1

G01–G05 asked only whether the gate had ever seen an unowned stage, so a case
could pass on an edge delivered into a **different** unowned stage from the one
it names. Each now requires an entry whose own `cb_turn` stage is the named one
**and** whose `pad1_new` carries the intended edge at that instant, and
**records both**.

| | stage | classification | result |
|---|---|---|---|
| G01 | ROUND_INIT | **INSTRUMENTED** | PASS |
| G02 | ROUND_ROLL | AUTHENTIC | PASS |
| G03 | ROUND_SORT | **INSTRUMENTED** | PASS |
| G04 | TURN_SELECT | **INSTRUMENTED** | PASS |
| G05 | enemy placeholder | AUTHENTIC | PASS |
| **G06** | **empty-population hold** | **INSTRUMENTED** | **PASS** |
| G07–G09 | the inherited boundary, exit and legitimate-edge cases | AUTHENTIC | PASS |

**9 of 9 clean; the bypass build scores 3 of 9, failing G01–G06** — every
stage case *and* the hold — which is what makes the qualification mean
something (`input_ownership_control.txt`). The three that still pass are
G07–G09, the inherited boundary, exit and legitimate-edge cases, which the
bypass does not touch.

**ROUND_INIT had to join the instrumented set, and the measurement is why.**
An authentic edge met it **0 times in 400 frames** while **35** entries landed
in other unowned stages — exactly the case §1 refuses to accept. It lasts one
frame per round, like ROUND_SORT and TURN_SELECT, so it takes the approved
method: bank-5 invocations returned from early while the stage is the target,
writing no scheduler field and patching no instruction.

**G06 is the instructive contrast.** The empty-population hold is *also*
ROUND_INIT, but there the stage persists indefinitely because
`both_sides_live` refuses — so the edge lands with no instrumentation of the
stage at all, and the hold is qualified under the same ordinary-input
rejection contract: an entry in ROUND_INIT with a live A edge, **no** interface
field moved, and `bt_input` reached **0** times.

The general unowned-stage count is retained on every case as supplementary
coverage. **P03 and I23 are reconciled**: every fixture now demonstrably
reaches its intended phase with the intended live input, and one that does not
FAILS.

## 41. The manual-cycle control — §2

**Next-update restoration is not prevention, and the review was right to
reject that classification.** `tools/qualify_manual_cycle.py` observes
`bt_actor` writes at the instruction boundary in both builds:

| | clean | control |
|---|--:|--:|
| `bt_next_actor` entered | **0** | **60** |
| writes to `bt_actor` | **0** | **120** |
| writes to a value the scheduler had not published **at that instant** | **0** | **60** |
| frames where the presentation actor disagreed with the published actor | **0** | **60** |
| `cb_turn` moved / ACTED changed | no / no | no / no |

The trace is explicit: `(0, 3, 0, 4, 3)` — `bt_actor` driven from 3 to 0 while
`act_actor` is 3, restored on the next frame, sixty times. **A transient
unauthorized presentation actor is an unauthorized actor selection.**

`manual_cycle` is now **DISCRIMINATING**, with `HostSchedulerDiscipline` added
to its must-fail selection as directed and the composition coverage retained
as must-pass. **Retired inputs are NOT required to enqueue zero bytes** — the
retirement keeps the names-dirty request deliberately. **P06, I24 and the
control disposition are reconciled.**

## 42. Negative-control attribution — §3

**An arbitrary exception can no longer satisfy a must-fail selection**, in
either driver. Exactly one exception is accepted, and only as the specific
bounded-execution assertion it is — `Sched.call`'s instruction budget, raised
as `"<routine> did not return"` — with the routine and the workload that
reached it recorded. Any other traceback is printed as an unexpected exception
that **does not** satisfy the selection.

**NC05, precisely.** `break_sched_nc.py NC05` replaces `build_order`'s
`skip: inx` with `nop`, so X never advances, `cpx #CB_MAX / bcc scan` never
exits, and the scan loops for ever. The assertion reached is
**`cb_schedule did not return`**, during the first drive that constructs an
order — recorded as "during the drive after S4", the check whose header had
last printed, because each header prints only after its own drive completes.
**No subsequent unexecuted check is credited.** The must-pass half is **S4**,
which drives `participates` and `schedulable` directly, constructs no order,
and is therefore independently applicable: it executed to completion.

**Duplicate-order protection is reconciled separately**, as §3 requires: S5
asserts the order holds eligible indices only and S7 that no combatant is
consumed twice in a round. Neither can be reached on an NC05 build, which is
why NC05's disposition is bounded execution and **not** duplicate insertion.

**And the production driver had the same defect.** `qualify_manual_cycle.py`
existed in the repository but not in the control worktree; `can't open file`
exited non-zero and the driver read it as "failed as required" — a false
DISCRIMINATING, caught in this supplement. It now reports **zero selected
checks**, the way a stale key already is.

### 42.1 NC01–NC29, with the four dispositions kept apart

§3 forbids calling positive qualification a discriminating control, so the
eleven ROM-reconciled objectives are listed with what actually covers them and
whether a negative-control obligation remains outstanding.

| | objectives | n |
|---|---|--:|
| **executed discriminating controls** on the production module | NC02–NC11, NC15, NC21–NC23, NC27, NC28 | **16** |
| **genuinely prevented conditions**, with a measured reason | NC12 (`act_actor` cleared before a duplicate is reached), NC29 (`do_select`'s own `cpy #CB_MAX` bound) | **2** |
| **positive ROM-level qualification, NO discriminating control** | NC01, NC13, NC14, NC16, NC17, NC18, NC20, NC24, NC25, NC26 | **10** |
| **reused feasibility evidence** | NC19 — `break_integ_far_nesting.py` and `break_integ_far_excess.py`, both re-executed on the production candidate in R5 | **1** |

**The ten in the third row carry an OUTSTANDING NEGATIVE-CONTROL
OBLIGATION**, and naming it is the point of this table:

| objective | what covers it now | obligation |
|---|---|---|
| NC01 zero RNG state | R3 — the fallback tested on the ASSEMBLED state, including non-zero inputs that assemble to zero | a control that removes the fallback |
| NC13 cancelled command consumes a turn | L04 — ATTACK into TARGET, then B: no flag byte changed | a control that consumes on cancel |
| NC14 enemy index reaches the party path | L05 — 52 frames, `bt_actor` left the party range 0 times | a control that lets it through |
| NC16 formation replacement retains the order | `assert_round_invalidated` — sentinel order, ROUND_INIT, no actor, no ACTED | a control that skips invalidation |
| NC17 environment change resets the order | all 235 bytes identical across service 0 | **covered** by `break_combat_newform_always_raised.py` |
| NC18 eligible input lost or replayed | G07, G09, D13, D14 | **covered** by `break_prod_edge_on_refusal_only.py` |
| NC20 presentation consumes RNG or advances the scheduler | A01 — 105 `act_actor` writes, all bank 5 | **covered** by `break_prod_manual_cycle.py` (§41) |
| NC24 incorrect sort accepted because it terminates | S5, S9 | a control that splits construction from sorting |
| NC25 out-of-range order access | S6 — 37 invalid values, 0 published | a control that removes the index guard |
| NC26 stale completion migrates | L02, `complete_turn`'s witness | a control that collapses the witness |

**Seven obligations remain outstanding** (NC01, NC13, NC14, NC16, NC24, NC25,
NC26) and are carried into 022-E.3 rather than described as discriminated.

### 42.2 The corrected production retry summary

The first sweep reported **4 of 7 discriminating**. After the corrections the
seven stand as: **6 discriminating** (`incoherent_seed`,
`edge_on_refusal_only`, `input_gate`, `manual_cycle`, `double_scene_call`,
`far_nesting`) **plus `far_excess`** — **7 of 7**, with no condition left in
the "prevented" column, because `manual_cycle` moved out of it on the
instruction-level evidence in §41.

**I37 is reconciled** on that basis: 16 executed discriminating module
controls, 2 prevented conditions, 1 reused (NC19, re-executed), 10 positively
qualified of which **7 carry an outstanding control obligation**, and 7 of 7
production controls discriminating.

## 43. The resource ledger — §4

See **§33.2**, which records the error, its cause and the re-derived figures:
ZP **166**, BSS **694**, committed **1,628** of 2,048, unallocated **420**,
reservation draw **105 of 124**, remaining **407**, protected surplus **13**,
`resource_report.py` verdict **HELD**. The eight-byte difference from the
figures first published is **M2-F.1's** `pty_res`/`pty_lck`; M2-F.2 allocates
none of it. The +15-byte fixed-bank design and all five protected unused
authorization bytes are preserved. **I32 is reconciled.**

## 44. Identity and archive supplement — §5

**§32.1 is rewritten on actual identity lists**, not arithmetic:
`identities_baseline.txt` (1,402 at `21c4c711`), `identities_final.txt`
(1,430) and `identity_set_difference.txt` — **29 added, 1 removed**, every one
enumerated. The 28 genuinely new identities and the single authorized B1
replacement are accounted for individually, and the earlier "28 new and a
rename netting zero" framing is superseded by the set difference itself.

The archive carries the final modified production sources
(`combat_sched.s`, `combat_adapt.s`), the reconciled test files including
`test_host_gate_runner.py` for the D05 gate-runner change, the configuration,
the linker map and symbol evidence, every control log and script, and the
exact revision identities. **I38, I41 and P11 are reconciled.**

### 44.1 Stale references resolved

| was | now |
|---|---|
| §9.2 and §33's RAM ledger | corrected in §33.2, with the superseded figures shown beside the actual ones |
| §32.1's "28 new, net zero rename" | the set difference: 29 added, 1 removed |
| Part I §24 item 4, the diagnostic-selector question | **settled by D02** |
| `manual_cycle` as a prevented condition | **DISCRIMINATING** on instruction-level evidence (§41) |
| NC09/NC10 as conditions that cannot arise | **predicate-level qualification** by S4's exhaustive 256-value drive |
| "4 of 7 discriminating" | **7 of 7** (§42.2) |

The five protected bytes remain protected. No new enemy presentation and no
later combat mechanic is implemented or authorized.

## 45. Production defects revealed by the corrected qualification

**None.** Every correction in this supplement was to a qualification tool, a
test's observation boundary, a control's attribution or this report's own
figures. The production sources `combat_sched.s`, `combat_adapt.s`,
`battle.s`, `battle_entry.s` and `world.inc` are **unchanged since the gate**,
and the candidate remains `4e186eeb…`.

**§6's condition therefore holds**: no production code and no gate-resident
test behaviour changed, so the complete **1,430/1,430** gate result stands and
the corrected tools are qualified separately above.

> The one behavioural finding, `bt_actor` transiently holding an unpublished
> value, exists **only on the control build**. On the production candidate it
> is 0 writes, 0 unauthorized values and 0 frames of disagreement.
