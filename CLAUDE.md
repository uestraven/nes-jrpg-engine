# Working in this repository

Conventions and invariants for anyone — human or agent — changing code here.
These are not style preferences; most of them are the only thing standing between
a change and a bug that is invisible until it runs on real hardware.

## 1. Read these first

| Before touching | Read |
|---|---|
| anything at all | `docs/architecture/HARDWARE_CONTRACT.md` |
| RAM, variables, the save format | `docs/architecture/MEMORY_MAP.md` |
| the mapper, banking, mirroring | `docs/architecture/BANKING_CONTRACT.md` |
| the NMI handler, the update queue, anything per-frame | `docs/architecture/FRAME_TIMING.md` |
| the Makefile, generators, linker config | `docs/architecture/BUILD_SYSTEM.md` |
| the Mesen harness, evidence, execution modes | `docs/architecture/REFERENCE_EMULATOR.md` |
| the production ROM's RAM | `docs/architecture/PRODUCTION_MEMORY_MAP.md` |
| the map renderer, attributes, palettes | `docs/architecture/WORLD_RENDERER.md`, `METATILE_FORMAT.md` |
| the player, movement, collision | `docs/architecture/PLAYER_ENTITY.md`, `MOVEMENT_AND_COLLISION.md` |
| sprites, OAM, animation | `docs/architecture/METASPRITE_RENDERER.md`, `ANIMATION.md`, `SPRITE_PIPELINE.md` |
| the camera, scrolling, coordinate spaces | `docs/architecture/CAMERA_SYSTEM.md` |
| tile streaming, what speeds it sustains | `docs/architecture/MAP_STREAMING.md` |
| the nametable ring, mirroring, the two wrap moduli | `docs/architecture/NAMETABLE_MANAGEMENT.md` |
| background palettes while scrolling, the attribute seam | `docs/architecture/ATTRIBUTE_STREAMING.md`, `docs/decisions/0003` |
| the production ROM's per-frame CPU and VRAM budget | `docs/architecture/PRODUCTION_FRAME_TIMING.md` §4 |
| entities, NPCs, the entity table, OAM budget | `docs/architecture/ENTITY_SYSTEM.md`, `docs/milestones/M1D0_REPORT.md` |
| map transitions, the fade, the OAM flush | `docs/architecture/MAP_TRANSITIONS.md` |
| NPCs, authored populations, activation | `docs/architecture/NPC_MANAGEMENT.md` |
| entity collision, occupancy, solidity | `docs/architecture/ENTITY_COLLISION.md` |
| interaction, the A button, dispatch | `docs/architecture/INTERACTION.md` |

**Before writing any constant that encodes a hardware behaviour — a threshold,
a register value, a limit — open the reference page and quote it.** Two defects
in this project trace to not doing that: the M1-A attribute byte
(`docs/milestones/M1A_ERRATUM.md`) and the M1-B sprite clipping threshold
(`docs/milestones/M1B_REPORT.md` §13). Both were written from memory, both were
wrong, and in both cases the page said so plainly. §3 already requires citing
the page and recording the read date; this is a note about *when* in the work
to do it, which is before rather than after.

## 2. Hard invariants

Breaking any of these is a defect, not a trade-off.

1. **`src/runtime/ram.s` is the only place storage is reserved.** No other module
   may declare a variable. Add it there, declare it in `src/engine.inc` with
   `.global`/`.globalzp`, and update `docs/architecture/MEMORY_MAP.md`.
2. **Never allocate anything in `$0800-$1FFF`.** Those are RAM mirrors. Using
   them aliases four addresses onto one byte.
3. **The NMI handler must not write an MMC3 register** and must not touch
   `tmp0`-`tmp7`, `ptr`, `cnt0` or `cnt1`. It gets `nmi_tmp0`-`nmi_tmp3`. This is
   what makes the bank-select/bank-data write pair safe without masking
   interrupts.
4. **The main thread must not write a PPU register while rendering is enabled.**
   Queue the update instead (`queue_write_bytes` / `queue_write_fill`), or go
   through forced blank.
5. **Queue at most one frame's byte budget, and the two ROM targets have
   different budgets.** The queue's own 256-byte size does **not** protect
   either; it is more than three times what a vertical blank can drain.
   * **Diagnostic ROM: `Q_BUDGET_BYTES`, 96.** The frame timing test is the only
     screen permitted to exceed it, deliberately, to demonstrate the overrun.
     Enforced by `test_every_screen_respects_the_documented_vram_byte_budget`.
   * **Production ROM: `Q_BUDGET_WORLD`, 84.** Re-derived by measurement for
     M1-C, because 96 was derived against a vertical blank with nothing in it
     and the production ROM runs OAM DMA every frame. Enforced at runtime by
     `stream_queue_bytes`, which refuses a command whole rather than truncating
     it, and counts the refusal. The derivation is
     `PRODUCTION_FRAME_TIMING.md` §4; do not change the constant without
     redoing it.

   When you time the vertical-blank cost of a change, **time NMI entry to the
   last PPU register write**, not the whole handler. `input_poll`, `apu_tick`
   and the frame counters run after it and touch no PPU register, so they may
   legitimately continue once rendering has resumed. Timing the whole handler
   overstates the cost by about 610 cycles; it has already produced one false
   overrun report and one reverted change.
6. **No `wait_frame` between `ppu_render_off` and `ppu_render_on`.** NMI is off in
   that window, so nothing will release the wait.
7. **Mapper IRQs, the APU frame IRQ and the DMC IRQ stay disabled.** The PPU NMI
   is the only interrupt source for all of M0.
8. **Reset must never write `$6000-$7FFF`.** A player's save survives power-on and
   reset. There is a test for this. Boot also leaves PRG NVRAM **write-protected**
   (`$A001 = $C0`); only the save paths lift that, and each restores it.
9. **Only documented 6502 instructions.** The verification emulator raises on an
   undocumented opcode, so an emulated test run proves their absence.
10. **Never access `$4018-$401F` or `$4020-$5FFF`.** The emulator records any such
    access and a test asserts the list is empty.
11. **Code in a switchable bank may only execute while that bank is in window A
    (`$8000`).** Every switchable bank is linked at `$8000`. Window B is for data
    reads through computed pointers only.
12. **Every test screen must restore default banking before returning to the
    menu.** `diag_back_check` does this; use it.
13. **Never read `$2007` with the DMC enabled.** A DMC DMA collision causes three
    extra reads on the 2A03, which would silently corrupt a CHR or nametable
    readback and make a good cartridge report false failures. `diag_screen_begin`
    silences the APU, and a test asserts the invariant holds.

## 3. Writing 6502 in this codebase

* **Do not keep a loop counter in X or Y across a `jsr`.** This bit the PRG bank
  test: `verify_sig` uses X, so the caller's per-frame counter was destroyed and
  the test checked an unpredictable number of banks per frame. If a counter must
  survive a call, put it in `cnt0`/`cnt1`.
* **`inc abs,y` does not exist.** Only `abs,x`. If you are indexing a buffer you
  need to increment, X must be the buffer index. (`lda abs,y` *is* legal, so put
  table lookups on Y.)
* **Reload A inside a loop that clobbers it.** The destructive save test filled
  NVRAM with page numbers because the loop's `lda ptr+1` page check overwrote the
  `lda #0` it was storing.
* **Comment the *why*, not the *what*.** `lda #$BF` means nothing; "duty 50%,
  length halt, constant volume 15" means something. Hardware register values must
  always be decoded in a comment.
* **Cite the reference for a hardware fact.** If a comment states a hardware
  behaviour, name the NESdev page, and add it to
  `docs/hardware/REFERENCES.md` with the date you read it.
* **Scratch discipline.** `tmp0`-`tmp7`, `ptr`, `cnt0`, `cnt1` are main-thread
  only and callers own them. If a routine clobbers one, say so in its header
  comment. Routines called from the NMI use `nmi_tmp*` only.
* **Anonymous labels** (`:`, `:-`, `:+`) are fine for short local jumps. Use named
  labels for anything a reader has to follow across more than a few lines.

## 4. Constants must precede their use

ca65 is a one-pass assembler for the purposes of immediate operands. A constant
defined in a `.segment "DIAGRO"` block at the bottom of a file and used in a
`cpy #CONST` at the top will not assemble cleanly. **Put screen-layout and size
constants at the top of the file**, above the first `.segment`.

## 5. Tests

Three classes, never conflated. The class prefix in the test class name is load
bearing — someone reading output needs to know what kind of claim they are
looking at.

| Class | Proves | Add to |
|---|---|---|
| `Host*` | the built artifact is well formed | `tests/test_host_*.py` |
| `Tool*` | the verification emulator is correct | `tests/test_tool_cpu.py`, `tests/test_tool_model.py` |
| `Emulated*` | the ROM behaves correctly under a hardware model | `tests/test_emulated.py` (diagnostic ROM), `tests/test_emulated_world.py` (production ROM) |
| *independent emulator* | the ROM behaves correctly under an unrelated emulator | `make mesen-verify`, `make crosscheck`, `make mesen-qualify` |
| *physical* | observed on a real console | **never automated** — `docs/hardware/PHYSICAL_VALIDATION.md` |

Rules:

* **A test must fail when the thing it checks is broken.** Several emulated tests
  deliberately break the hardware model — alias the mapper's bank bits, make it
  ignore the mirroring register, stick an NVRAM byte — and assert the diagnostic
  notices. A bank test that cannot fail is not a bank test.
* **When breaking the model to prove a test works, break only the switchable
  windows.** Aliasing `prg_bank_for` for `$C000-$FFFF` replaces the executing
  code and crashes, which proves nothing.
* **Drive input through `Session.press`.** It waits for the ROM to actually
  observe the press and the release. A fixed frame count is unreliable because a
  forced-blank redraw stops the controller being sampled for a frame or two.
* **Never report a test as passed unless it was executed and its result
  observed.** This applies to documentation too.
* **Keep authentic and instrumented execution apart.** A Mesen harness script
  declares `H.mode("authentic")` or `H.mode("instrumented")` before `H.run`.
  Authentic execution may not write emulated memory, inject state, add a cheat
  or load a save state — the harness enforces this by replacing those entry
  points — and its evidence is written to a separate directory. Instrumented
  evidence must never be cited as describing unmodified gameplay, and no
  save-memory test may use the save-RAM reporting channel, because it would
  overwrite the bytes under test. See
  `docs/architecture/REFERENCE_EMULATOR.md` section 4.

## 6. Adding a diagnostic screen

1. Add a state constant to `src/engine.inc` and bump `ST_COUNT`.
2. Add `<name>_enter` / `<name>_update` to `src/diagnostics/diag.inc`.
3. Create `src/diagnostics/<name>.s`. Use segment `DIAG`/`DIAGRO` (bank 62) or
   `DIAG2`/`DIAGRO2` (bank 63) — bank 62 is nearly full. Both banks are fixed, so
   calls between them are ordinary `jsr`.
4. Add it to the dispatch tables in `src/diagnostics/diag.s` and the menu list in
   `src/diagnostics/menu.s`.
5. Add it to `SOURCES` in the `Makefile`.
6. `<name>_enter` must call `diag_screen_begin` first and `diag_screen_end` last.
   `<name>_update` must end by falling through to `diag_back_check`.
7. Keep every string ≤ 28 characters and within ASCII 32-94. There are tests for
   both; `_` has no glyph.

### 6b. Working on the production ROM instead

The two targets are separate and share only the runtime services. The
production equivalents of the rules above:

* **`src/world/ram_world.s` is the only place the production ROM reserves
  RAM**, declared in `src/world/world.inc`, documented in
  `PRODUCTION_MEMORY_MAP.md`. Invariant 1 reads "one RAM module per ROM
  target"; the two never link together.
* Segments are `WORLD`/`WORLDRO` (bank 62) and `WORLD2`/`WORLDRO2` (bank 63),
  both fixed. Compiled resources go in `RESTILE`/`RESSPR` (bank 0, window A)
  and `RESMAP` (bank 1, window B), and are **read through a window, never
  executed**.
* Add new modules to `WORLD_OWN` in the `Makefile`, not `SOURCES`.
* The production ROM has **no text renderer**, so nothing can be reported on
  screen. New state that a test needs to see must be a named variable the
  symbol profile in `tools/container/gen_lua_symbols.py` exports — a Mesen
  script raises on a symbol that is not in the prelude.
* Anything that writes OAM goes through `src/world/metasprite.s` and the
  existing `oam_dirty` handshake. Do not add a second DMA path.

## 7. Include dependencies are tracked — keep it that way

`ca65 --create-full-dep` emits each module's include graph and the Makefile
`-include`s the `.d` files, so editing `src/engine.inc` rebuilds everything that
includes it. Before M0-B this was not tracked, and a stale object file could
produce a ROM that did not match its sources — which would silently invalidate
every hardware test result. If you change how objects are built, preserve the
dependency generation.

## 8. Determinism

`make validate` performs a complete second build and compares the artifacts byte
for byte. Keep it passing:

* Generators may depend only on committed files, and must enumerate in a fixed
  order.
* **Never put a timestamp, hostname, path or build counter in the ROM or the
  manifest.** The build identifier comes from the git commit.
* **Never post-process build output.** The ROM `ld65` writes is the ROM that
  ships. Determinism comes from the toolchain and the generators, not from a
  fixup pass.

## 9. Honesty rules for documentation

The project's credibility rests on these.

* **Distinguish documented, assumed, host-verified, emulation-verified and
  physically verified.** Never promote a claim to a stronger class than its
  evidence.
* **Never present a configured value as a detected one.** The ROM declares 512
  KiB of PRG; only the PRG bank test on real hardware can say a board has it. The
  system status screen is built around keeping that distinction visible.
* **Record the date you read a reference**, and say so when a page could not be
  reached rather than filling the gap from memory.
* **Label an intentional hardware-limit demonstration as such.** The sprite
  flicker on graphics page 6 is correct behaviour; the screen says so.
* If a measurement comes from the verification emulator, say so, and say what the
  emulator does not model.

## 10. Milestone scope

| Milestone | State |
|---|---|
| **M0** | complete — `docs/milestones/M0_CLOSURE.md`, tag `m0-complete` |
| **M1-A** | complete, fully accepted — `M1A_CLOSURE.md`, tag `m1a-complete` |
| **M1-B** | complete, owner-accepted, merged — `M1B_CLOSURE.md`, tag `m1b-complete` |
| **M1-C** | **complete, owner-accepted, merged** — `M1C_CLOSURE.md`, tag `m1c-complete` at `9161f6c` |
| **M1-D.0** | **complete, architecturally accepted** — `M1D0_CLOSURE.md` at `012b318`, ROM `d2b6612d…`. Runtime engineering is finished |
| **008-A** | complete — Lever 0, the loop-invariant coordinate hoist. `M1D0A_REPORT.md`, `M1D0A_HANDOFF.md` |
| **008-B** | complete — Lever 1, selective OAM parking. `M1D0B_REPORT.md`, `M1D0B_HANDOFF.md` |
| **008-C / 008-C.1** | complete — the coordinate investigation, the benchmark corrections and the corrected moving baseline. **Lever 2 was investigated and not implemented.** `M1D0C_REPORT.md`, `M1D0C_HANDOFF.md` |
| **008-C.2** | complete, accepted under **Outcome B** — Lever 4, behaviour-definition caching. `ent_beh` is copied from the ROM record at spawn and read with `lda ent_beh, x`; `def_byte_beh` is gone. `M1D0C2_REPORT.md`, `M1D0C2_HANDOFF.md` |
| **008-C.3** | complete — the parallel qualification gate. `make test-parallel`, **547 tests in 1,060 s against the serial gate's 3,201 s**. `M1D0C3_REPORT.md`, `M1D0C3_HANDOFF.md` |
| **M1-D.1** | **complete, architecturally accepted** — connected environments and map transitions, owner-approved Candidate B2 presentation. Accepted at `0102d85`, production ROM `97597124…`. `M1D1_REPORT.md`, `M1D1_HANDOFF.md`, `M1D1_TRANSITION_REVIEW.md` (closed). The living description is `docs/architecture/MAP_TRANSITIONS.md` |
| **M1-D.2** | **complete, pending architectural review** — production NPC management. Map format 4, `ENT_MAX = 8`, map-authored NPCs, instantiate-all activation. **The bounded activation tier is implemented and NOT SHIPPED: it misses frame deadlines during row streaming.** `M1D2_REPORT.md` §6, `M1D2_HANDOFF.md` §3, `M1D2_INVESTIGATION.md`. Living description: `docs/architecture/NPC_MANAGEMENT.md` |
| **M1-D.3** | **complete, architecturally AND owner-accepted** — `M1D3_CLOSURE.md` at `f8d7ad1`, ROM `2f493433…`. All eight owner validation items PASS. Entity collision and production NPC movement; `tile_occupied` in `src/world/occupancy.s`, derived entirely from existing state at **zero new per-entity RAM**. The architect **revised the synthetic reservation from 4,500 to 3,750**, allocating 750 cycles/frame to collision; production keeps 4,500 and is well inside it. Authoring safety now derives a pacer's bound from **terrain**, not a radius. `M1D3_INVESTIGATION.md` (approved `38b9eea`), `M1D3_REPORT.md`, `M1D3_HANDOFF.md`. Living description: `docs/architecture/ENTITY_COLLISION.md` |
| **M1-D.4** | **complete, architecturally AND owner-accepted** — `M1D4_CLOSURE.md` at `22d5e2b`, ROM `9b64132f…`. All five owner validation items PASS; the Executive recorded "I am very satisfied with the current build". Interaction dispatch, **buffered** (012-A). `src/world/interact.s`; **A is the production interaction button and the map selector moved to `B held + A`**. Five persistent bytes plus `act_pending`, one-frame publication, colour-emphasis demonstration feedback — **and distinguishing its two durations is NOT an outstanding acceptance requirement**. `M1D4_INVESTIGATION.md` (approved at `8ddfc56`), `M1D4_REPORT.md`, `M1D4A_REPORT.md`, `M1D4_HANDOFF.md`, `M1D4A_HANDOFF.md`. Living description: `docs/architecture/INTERACTION.md` |
| **M1-D.5** | **complete, architecturally AND owner-accepted** — `M1D5_CLOSURE.md` at `8bab1d8`, ROM `e21ebecf…`. **All eight owner validation items PASS, no Executive observations.** The integrated world: **eight metatiles of map data** — `W~~W` → `####` at columns 14–17, rows 14–15 — turned the overworld from **two connected components of 343 and 338** walkable metatiles into **one of 689, 100% reachable**. No runtime change, no new RAM, no NPC moved. 747/747, 37 Mesen items, 1,740 checks. `M1D5_REPORT.md`, `M1D5_HANDOFF.md`, `M1D5_INVESTIGATION.md` |
| **M1-E** | **complete, architecturally AND owner-accepted** — `M1E_CLOSURE.md`, ROM `2e14dbc3…`. Animated water. **Candidate B is artistically approved and the design is LOCKED: 4 frames, period 16, banks 0/8/10/12, phase from `frame_count`, zero new RAM, zero queue bytes.** 769/769, 41 Mesen items, 1,801 checks, both ROMs deterministic. Production minimum **4,644 (+144)** across the measured phase sweeps. **THE RENDERED TEARING CRITERION IS REPLACED BY INSTRUCTION-LEVEL MAPPER TIMING QUALIFICATION UNDER AN EXPLICIT ARCHITECTURAL EXCEPTION** — not a passing tear test, and the reason Mesen's output is indistinguishable remains **unknown**; no emulator limitation is claimed and no further investigation is authorised. `M1E_QUALIFICATION.md`, `M1E_REPORT.md`, `M1E_INVESTIGATION.md` |
| **M1-E-A** | **complete, owner-accepted** — the eastern camera-boundary palette defect. All six owner retest items PASS, no Executive observations. `M1EA_INVESTIGATION.md`, `M1EA_REPORT.md`, evidence in `evidence/m1ea-clamp/`. **One guard in `stream_column`** refuses a crossing whose streamed world column is off the map; it advances `str_col`, clears `str_staged`, queues nothing, costs **284 cycles against an in-map crossing's 15,442 and fires exactly ONCE** in 760 instrumented frames. Zero new RAM. 18 boundary conditions, all 0/0 |
| **M1-F** | **integration assessment complete, pending architectural review** — `M1F_ASSESSMENT.md`. **Six material gaps, none a defect**: no map scrolls on ONE axis only; only the EASTERN clamp has a committed displayed-palette test; no transition arrives at a clamped camera on a scrolling map; the compiler accepts 1×1 to 255×255 metatiles with **no viewport check**; the binding maximum is the **8,000-byte encoded cap (≈7,900 metatiles)**, not the dimension cap; `str_qpeak` is a peak, not a distribution. **Proposed completion work is test-only — four fixtures, five tests, NO production change.** The three resource conflicts that will bind M2, ranked: **35 bytes of RAM**, **111 cycles of vblank**, and fixed PRG bank capacity |
| M2 and later | **not authorised.** No gameplay systems are authorised for implementation |

**Every CPU figure published before 008-C.1 describes stationary entities.**
`can_step` compared the raw `mt_flags` byte against `COLL_OPEN` instead of
masking bits 5–6, so 83 of 84 metatiles were refused and **no benchmark NPC
ever moved** through M1-D.0, 008-A and 008-B. Populations, OAM,
sprites-per-scanline and VRAM figures from that period stand; per-entity costs,
capacities and deficits do not. **The 8-active / 3-rendered deficit was 983
cycles** on the 008-C.1 baseline, from the moving fixture — not the 867
measured when nothing moved, and not 008-B's 841. Both earlier figures are
superseded and must not be reverted to.

**008-C.2's behaviour cache closed it.** The accepted figure was the worst
measured three-rendered frame of the 36,232-frame sustained run: **4,571
cycles**, a margin of **+71**.

**THAT FIGURE IS HISTORICAL AND DESCRIBES A BUILD WITH NO TRANSITION SERVICE,
NO PRODUCTION NPC MANAGEMENT AND NO COLLISION.** The current minimum for the
same workload is **4,081**, and the 490-cycle difference is **cumulative
across all three subsystems** — it must not be described as an isolated
collision cost, because nothing measures the three separately on that frame.

**THE SYNTHETIC RESERVATION FOR THAT WORKLOAD IS NOW 3,750, NOT 4,500.** The
architect revised it in assignment 011's final review §1, allocating a
provisional **750 cycles per frame to collision processing** out of the
original 4,500-cycle future-system allocation. Current margin **+331**, actual
missed deadlines **zero**. **This was a budget revision, not a pass:** the
former 4,500 requirement was missed by 419 cycles, and that is recorded rather
than smoothed over. `EmulatedMovingEntityStability` holds both numbers and a
test pins them.

**PRODUCTION QUALIFICATION KEEPS 4,500 and is a different contract.** Keep
them apart: the overworld and village both measure well inside 4,500 with zero
overruns and zero missed deadlines. The two-NPC synthetic workload also keeps
4,500 and still meets it — **only** the eight-active / three-rendered contract
was revised. Never quote the synthetic figure as a production one.

**M1-D.2's published 4,717-cycle / +217 overworld figure IS NOT REPRODUCED.**
`frame_budget.py` on the M1-D.2 baseline rebuilt from `e2d5acb` — hash-verified
`3785232d…`, and the tool unchanged since before that commit — gives **5,347
(18.0%), twice over**. The gap is unexplained. Cite the measured delta rather
than either absolute, and do not subtract a cost measured on one build from an
absolute measured on another: doing so reports a breach the controlled
comparison does not show. Three representative routes give +346, +346 and
+71; the spread is how much of the map each covers, not measurement noise. The
binding frame also moved: before the cache the worst frame had *no* entity
moving, because an idle entity pays ~250 cycles for a movement decision where
a moving one pays 48 for the advance and skips a class read.

**+71 IS A HISTORICAL M1-D.0 FIGURE AND DESCRIBES A BUILD THAT HAD NO
TRANSITION SYSTEM AND NO FADE.** It has not been re-measured since, and it
must not be cited as the integrated runtime's headroom. What the integrated
runtime measures is **4,829 cycles idle, 16.2%, on its worst measured
condition** — state 9 moving, complete-frame accounting,
`M1D1_REPORT.md` §6a — which is **+329** against the 4,500-cycle reservation,
and about **+180** once the 166-cycle step-completion cost of transition
detection on a three-record map is composed in. Both of those carry smaller
samples than the 36,232-frame figure, and neither is an exhaustive worst case.
**Cite the figure whose build you mean, and say which sample it came from.**

**Four constraints bind any future entity system** — `M1D0_CLOSURE.md` §2,
the architect's acceptance conditions:

1. **Four rendered NPCs can violate the reservation** (−511 to −161 measured,
   all row crossings) and also exceed the four-metasprite scanline limit.
   **Three rendered is binding on both axes**, and the envelope must not be
   generalised to four.
2. **Eight synchronized movement decisions during row streaming violate it**
   by **−567**. The benchmark is safe only because it phases the behaviour
   timers (`ent_timer = slot * 8 + 8`); a production behaviour system
   inherits that constraint.
3. **A behaviour classification change must write `ent_beh` explicitly.** The
   cache has one initialization point, no invalidation point and no runtime
   check, deliberately.
4. **Sampled cycle measurements are not an exhaustive worst case.** 1,200 of
   36,232 frames were measured instruction-level; the binding class 23 times.

**The eight-active / three-rendered envelope is a qualified synthetic
resource envelope, not an unconditional production capacity guarantee.** No
production NPC behaviour, visibility management or activation policy exists;
42.1% of sustained frames rendered more than three NPCs because nothing stops
the fixture's NPCs wandering into view. That is M1-D.2's subject.

**Use `maplib.bench_labels()` for benchmark population labels.** Three
measurement tools each kept their own literal copy and all three were wrong at
once when the moving fixture was added. `HostBenchmarkLabels` now forbids a
second copy.

**Use `world_routes.tile_path()` and `world_routes.parked_tiles()` for
route-finding — there is exactly one of each.** M1-D.3 briefly had three
private copies of `tile_path`, and two routed straight through the tile a
stationary solid NPC stands on: the walk could never complete the step, the
goal behind the NPC was reported unreachable, and one 3,669-frame measurement
became a measurement of the tool. `HostRouteHelperSingleSource` forbids a
second copy. **A route that merely needs to arrive somewhere must exclude
parked tiles and transition triggers**; pass nothing only when the point is to
walk *into* an entity.

**`fresh()` IN `test_host_npc.py` DOES NOT PREPARE NPCs — CALL
`validate_npcs` YOURSELF.** It runs `validate_map` and `validate_transitions`
only, so `m["_npcs"]` is **absent** and `npc["flag_bits"]` does not exist. A
test that loops over `m.get("_npcs") or []` therefore iterates **nothing** and
passes whatever the data says. M1-D.5's accessibility test did exactly that
until the river negative control failed to break it — **the fifth vacuous test
this project has found by disbelieving a passing control.** If a test depends
on a population, assert the population is non-empty before looping over it.

**FOUR CLAIMS ABOUT A PACER, AND CONFLATING THEM IS A DEFECT.** `A PACER IS
NOT MERELY A DELAY` — M1-D.3 measured that `behaviour` commits the reversed
facing *before* `can_step`, so a refusal shifts the oscillation window rather
than cancelling out (excursion grew from 1 to 2 metatiles under sustained
blocking), and a pacer can be **PINNED** against a wall with the player on the
other side, with no legal step either way. A pinned pacer holds its tile
indefinitely and **can** deny a route. Keep these apart:

1. **Static terrain connectivity** — flood fill with no entity in it. Sound
   and absolute.
2. **Candidate route planning** — `route_obstacles`, which excludes only what
   is permanently occupied. The route it yields is *usually* walkable; **a
   step on it may be refused and the route may fail.**
3. **Observed successful traversal** — a run that actually arrived, with
   **bounded retries and verified arrival**. Evidence about that run, not a
   theorem. `EmulatedIntegratedTraversal` is this, and its 12 refusals are
   the reason the retries exist.
4. **Conservative essential-route guarantees** — the compiler's
   `_validate_npc_placement`, using a pacer's **whole terrain segment** and
   stating it **CANNOT BE ASSUMED TO VACATE**. The only guarantee in the
   system; `HostNpcPlacementProtection` asserts the message never says
   "vacates every tile". **Do not weaken it.**

**A pacer's segment is still the wrong obstacle set for CONNECTIVITY**, and
for a reason that is about coverage rather than safety: `o4` is a `pace_h` NPC
at (8,20) whose terrain segment is the maximal open run on row 20 — **the
entire width of the western half** — so treating it as a wall severed
everything below row 20 from both entries and reported `o1` at (3,27)
unapproachable. Use `parked_tiles`' rule for class 1 and 2, and the compiler's
segment rule for class 4.

**`route_obstacles` IS THE ONE DEFINITION OF WHAT A ROUTE MUST NOT STEP ON,
AND TRANSITION TRIGGERS ARE HALF OF IT.** The overworld's trigger back to the
village sits at **(8,14), ON the path row the river crossing uses** — so a
route that avoided only stationary solid NPCs stepped onto it from the arrival
tile (8,15) and the player was returned to the village before reaching the
river. Two test failures in M1-D.5, after CLAUDE.md had already recorded the
rule. **A pacer's segment is deliberately NOT an obstacle**, which makes the result
a CANDIDATE route — so a replayed walk must **retry a refused step within a
bound and verify arrival** rather than call a refusal a stall. The village
merchant paces straight across the shortest way to the west door, and the
integrated traversal records 12 refusals because of it. **This does not mean a
pacer is harmless; see the four claims below.**

**A TRANSITION ENDS A WHOLE ROUTE STEP, NOT JUST ITS CURRENT LEG.** Breaking
only the inner leg loop kept walking the remaining legs in the *destination*
map and reported the stall twenty metatiles from where it began.

**`demo_redraw` INDICATES A REQUESTED REDRAW, NOT A COMPLETED SCENE, AND THE
`ppu_mask` SHADOW IS NOT PROOF THAT A FRAME HAS RENDERED.** `load_scene` takes
**825,256 cycles — 27.7 frames — and the screen is black for 27 of them
because rendering is OFF**, which is what filling both physical nametables
costs. `demo_redraw` is cleared at the *top* of `load_scene`, so it reads zero
throughout. `ppu_render_on` writes the shadow and tail-calls `frame_begin`,
which waits for vblank, writes PPUMASK **directly** and only then returns — so
the register follows the shadow by one vblank wait **inside `load_scene`**, and
the window is **sub-frame**. Three documents said `load_scene` writes dark
palettes (it does not; a diagnostic selection never fades and `fade_colour` at
level 0 is the identity) and a fourth said rendering was enabled. **All four
are corrected and the runtime was NOT changed**: no `wait_frame`, no
`scene_visible` byte. `M1D5_REPORT.md` §2. The mention in `src/world/demo.s`
is correct — it describes the *walked* path.

**MESEN DOES NOT SHOW A MID-FRAME CHR BANK CHANGE, SO ONLY CYCLE
MEASUREMENT CATCHES A MISTIMED WRITE.** `tools/break_water_timing.py` puts the
MMC3 R0 write at **scanline 33–169** — verified, 0 of 25 writes inside vblank —
and Mesen's rendered output is **indistinguishable** from the correct build's
across a full animation cycle, down to an identical screenshot CRC. **Four
rendered-frame methods were tried and all four passed on the broken build**,
including the full spatial one 014-B §6 specified: settled per-bank references,
independently derived region coordinates, sprites and camera excluded, every
frame compared whole. Whether the exposed frame buffer lacks per-scanline CHR
state or Mesen's MMC3 mapping does not take effect mid-frame for background
fetches **is not determinable from this environment**. So: the operative check
is `tools/measure_water.py`'s "INSIDE vblank" line, `qualify_world_tear.lua` is
retained but **a pass there is not a tear-free guarantee**, and the gap is an
open item in `M1E_QUALIFICATION.md` §6. **Do not claim rendered tearing
verification on cycle evidence.**

**R0 IS NOT A CONSTANT ANY MORE, AND A TEST ASSUMED IT WAS.**
`qualify_world_stress.lua` required the whole eight-register MMC3 shadow to
equal its initial value; animated water switches R0 among 0, 8, 10 and 12, so
it reported 24 drifts and a final R0 of 12 — correct behaviour failing a stale
check. The contract is now split and is **stricter**: **R1–R7 must never drift
at all**, and R0 must be one of the banks the ASSET COMPILER approved, read
from the generated `WATER_PLAN`. When a design change makes a locked value
variable, search the harnesses for checks that pinned it.

**THE DIAGNOSTIC ROM's HASH TRACKS THE COMMIT; THE PRODUCTION ROM's DOES NOT.**
`build_id` appears only in `src/diagnostics/*`, which displays it, so the
diagnostic ROM's SHA-256 changes on every commit **by design** and its
*contract* is what must be preserved, not its hash. The production ROM does not
embed it — which is why `2e14dbc3…` stayed byte-identical across all of
014-B's commits and no further owner playtest was needed.

**`column_metatile`'s BLANK PATH CLEARS `str_partpal` TOO.** An out-of-range
lookup for one column destroys the cached palette of its PARTNER — a column
that may be perfectly valid and on screen. That is why a single off-map column
could blank a visible one's palette, and it is why the fix is a guard that
stops the invalid lookup rather than a change to the lookup. `stream.s:636`.

**A ONE-SCREEN MAP'S EXITS ARE REACHABLE FROM ITS SPAWN, so a blind "push
every edge" probe LEAVES THE MAP** — and then compares the new map's VRAM
against the old map's compiled data. That reported 324 and 930 false
mismatches on the village and the storeroom during M1-E-A. Use a fresh session
per direction, guard on `demo_map`, and report a direction that exits as *not
applicable* rather than skipping it silently.

**`FrameBudget.select_large_map` PUTS THE PLAYER ON THE AUTHORED SPAWN, NOT
THROUGH A TRANSITION.** On the overworld that is (8,8), where row 8 is blocked
by the river — so a measurement that walks east from there stalls at
`cam_x = 88` and never reaches the clamp. A tool that needs the eastern clamp
must route to the path row first, and should ASSERT it got there: the first
version of `measure_clamp_guard.py` reported empty buckets instead of failing.

**THE WINDOW INVARIANT `[c0+1, c0+32]` IS FALSE AT A CLAMPED CAMERA, AND IT
COSTS 8 VISIBLE PIXELS.** `stream_column` streams world column `c0+32` moving
east. At `cam_x == cam_max_x` the rightmost real column is `c0+31`, so the
crossing stages a column **one past the end of the map** — palette 0 — into
the aliased physical column, whose attribute quadrant is **shared with the
leftmost VISIBLE column**. On the overworld that is the river: measured **8 px
at screen x 8–15, 208 px of 240 tall, permanent** while the camera stays
clamped, **tiles correct and palette wrong**. The M1-C seam contract predicts
**zero** error at that phase (`s = 0`), so this is outside it, and the
artifact is entirely **outside** the 8-pixel mask rather than hidden by it.

**THE SAME DEFECT WAS FIXED ONCE, IN ONE OF THE TWO PLACES IT OCCURS.**
`stream.s:896` in `stream_prepare_scene` carries the guard and describes the
symptom in the same words — "8 pixels wide at screen x 8-15, full height".
`stream_column` reaches the identical state at a clamp and has no equivalent.
**When you fix a shared-quadrant ownership bug, check both the preparation and
the scrolling path.**

**THE ATTRIBUTE ORACLE HAS NEVER SEEN A CLAMPED CAMERA.**
`EmulatedWorldAttributePalettes` runs on `MAP = 4 # … where nothing is
clamped`, the stability runs use the same map, and `qualify_world.lua` checks
maps whose camera *cannot* move. The clamp is the one camera state nothing
examined. **And map 4 cannot host the test**: at its own eastern clamp the
defect is present and **invisible**, because the left-edge column there is
palette 0 — the same as the stale value. A test placed there passes
vacuously. `M1EA_INVESTIGATION.md` §3.

**M1-D.5's RIVER CROSSING MADE A LATENT M1-C DEFECT REACHABLE.** The eastern
clamp needs the player at metatile x ≥ 23; before the crossing the eastern half
was unreachable and `cam_x` could not exceed about 96. Opening terrain can
expose streaming states nothing has ever rendered — the defect is identical on
`e21ebecf…` and on the static baseline, so it is **not** caused by animated
water.

**A GLOBAL CONSTANT IS NOT USABLE IN `.if` OR `.repeat` INSIDE A `.proc`.**
`.proc` opens a ca65 scope, and an assembler *directive* resolves a bare name
in the current scope only — then reports **"Constant expression expected"**,
which says nothing about scope and sends you looking for a missing include.
Use the `::` global qualifier. An ordinary *instruction* operand is resolved
later and does not need it. `src/world/water.s` and `src/world/renderer.s`
both carry the note at the site.

**`water_tick` MUST BE CALLED IMMEDIATELY AFTER `jsr wait_frame`, AND ONE LINE
EARLIER IS A WHOLE FRAME EARLIER.** The position above `wait_frame` is the
*end* of the previous iteration's work, i.e. mid-visible-frame: the MMC3 R0
write landed at frame cycle 3,700–19,200 and would tear the screen. Measured,
not reasoned — reading the code did not catch it. `wait_frame` returns **inside
vblank in 104 of 104 samples with 337–984 cycles left**, and the bank-data
write is observed **25 of 25 inside vblank with 883–900 cycles of margin**.
**THE MARGIN IS A CLIFF AND IT IS 111 CYCLES.** Two corrections got it
there. The margin is recorded AT the write, so the tick's cost is already
spent and subtracting it again double-counts (014-B §5). And the 883-cycle
figure was **under-sampled**: it came from an eastward walk that never
produced a write after a **row-streaming** vertical blank, where the NMI
drains 48 of 84 queue bytes and finishes far later. Swept across the
production route and synthetic states 0, 1 and 9 over 16 phase offsets —
**1,308 writes, all inside vblank** — the minimum remaining vblank is **111
cycles**, and every workload's minimum coincides with that 48-byte drain
(014-C §3). **A future NMI workload, a sound driver above all, has about 111
cycles before the write leaves vblank — and that is a measured margin, not an
allowance.** `tools/measure_water_vblank.py` is the operative check: it fails
on any rendering-enabled write outside vblank AND on observing no animation
updates at all.
`tools/break_water_timing.py` is the control and it must keep failing:
measured, **160 of 160 writes outside vblank, exit code 1**, against the
shipped build's 0 and exit code 0. **The Mesen rendered-frame item does NOT
catch a mistimed write** — four video methods all passed on the broken build —
so 014-C §2 replaced the rendered tearing criterion with this timing
qualification as an **explicit architectural exception**, not as a passing
tear test. `M1E_QUALIFICATION.md` §6.

**"INSIDE A WINDOW" IS NOT "THE SUBTRACTION IS POSITIVE."** A vblank-margin
check written as `end - cycle > 0` is also true for the entire visible region;
it reported 25 of 25 writes inside vblank while every one was mid-frame. Test
`0 < margin <= window_length`.

**`H.has("<symbol>")` IS FALSE FOR A SYMBOL THAT EXISTS BUT IS NOT IN THE LUA
PRELUDE**, so it cannot distinguish "this build lacks the feature" from "I
forgot to export it". The water harness used it to detect a static build,
took that path on an animated ROM, asserted the symbol's own absence and
**passed with one check while verifying nothing** — the sixth vacuous test
found here. Discriminate on generated authored data instead, and assert the
symbols ARE present on a build that should have them.

**THE WATER BANK SEQUENCE IS 0, 8, 10, 12 AND IS NOT AN ARITHMETIC
PROGRESSION.** Units 2–3 are MMC3 R1's window and 4–7 are the sprite set and
its reservation, so incrementing by two selects unit 2 and swaps 2 KiB of
zeros into the background pattern table. The runtime indexes a table;
`HostWaterAnimation` asserts the sequence is still not a progression, so that
if it ever becomes one the comment explaining why the table exists fails with
it. **A generated TABLE belongs in a file one module includes** — a label in
`world_defs.inc` is emitted into every object, because `world.inc` includes it
everywhere.

**A COVERAGE MATRIX THAT COUNTS CONDITIONS WITHOUT ASKING WHETHER A DEFECT
WOULD BE OBSERVABLE IS HOW M1-E-A HAPPENED.** On map 4 the clamped left-edge
column is palette **0** — the same value the broken streaming path writes — so
the 8-pixel permanent artifact was **present and invisible** there, measured at
0 mismatches on the broken build, through 36,230-frame runs. The test had to
live on the production overworld because its clamped edge is the river at
palette 1. **When you add a boundary fixture, choose terrain whose palette
differs from 0, and prove the fixture discriminating with a negative control.**
`M1F_ASSESSMENT.md` §2.

**NO MAP SCROLLS ON ONE AXIS ONLY, AND SINGLE-AXIS CLAMPING IS THEREFORE
UNQUALIFIED.** All six authored maps are 16×15 non-scrolling or scroll on both
axes (32×30, 64×60). A map that clamps in X but never in Y exercises
`stream_column`'s boundary guard with `stream_row` never crossing, and the
reverse — neither has ever run. Likewise **no transition arrives at a clamped
camera on a scrolling map**: five arrivals are on non-scrolling maps and the
sixth is mid-range at cam (16,136).

**THE ASSET COMPILER ACCEPTS 1×1 TO 255×255 METATILES WITH NO VIEWPORT CHECK**,
so a sub-viewport map compiles and `cam_max` simply floors at 0 — unqualified
rather than known-broken. And **the binding maximum is the 8,000-byte encoded
cap, about 7,900 metatiles (≈88×88), not the 255 dimension cap**; the largest
authored and qualified map is 64×60 = 3,976 bytes.

**THREE RESOURCE CONFLICTS WILL BIND M2 BEFORE ANY GAMEPLAY DESIGN DOES**, in
this order: **internal RAM, 35 bytes** over the 512-byte protected reservation,
against party, inventory, equipment and progression all wanting persistent
state at 12 bytes per entity slot; **NMI duration, 111 cycles** of vblank
before the water bank write leaves it, with an audio driver the obvious next
claimant; and **fixed PRG bank capacity** — banks 62 and 63 hold all engine
code, banks 2–61 are switchable so invariant 11 applies, and **no
bank-switched code or trampoline convention exists.** `M1F_ASSESSMENT.md` §7.

**`demo.s` IS THE REPLACEABLE LAYER.** The engine is already substantially
decoupled from its content — decision record 0002 required it and
`--resource-root` is how a different game's assets compile without an engine
change — and the coupling that remains is concentrated in `demo.s`'s main
loop, input mapping, scene loader and diagnostic selectors. A different game
needs its own main loop and input mapping and the **same** `load_scene`. Do
not extract a framework before a second game exists to generalise against.

**MEASURE A MAP'S CONNECTED COMPONENTS, NOT JUST WHETHER A TILE IS
WALKABLE.** The overworld's river runs `W~~W` down columns 14–17 on **all
thirty rows** with no crossing, so the authored terrain is **two components of
343 and 338 walkable metatiles** and both entries are in the western one.
**Half that map had never been reachable by anything — player, test or
measurement — for four milestones**, and the 338-of-681 figure was recorded in
M1-D.4 as a property of two NPCs rather than of the map. A per-tile
walkability check cannot see this; a flood fill from every entry (spawn plus
every inbound transition arrival) sees it in milliseconds.
`M1D5_INVESTIGATION.md` §2.

**In a Mesen harness, tap a step — never hold until the target appears.** A
held direction starts the next step in the same frame the current one
completes, so the player overshoots by one metatile and every later leg of a
generated route is wrong. It reports as "stuck at (x,y) heading for (x,y)".

## 10a. Project scope, as revised after M1-D.0

The owner has approved a revised NES scope:

* the NES project delivers a **complete reusable native JRPG engine** and a
  **polished 30–60 minute demonstration game**;
* the original 15–25 hour JRPG targets a **separate future SNES engine**;
* **all essential NES engine functionality and every verification standard are
  retained**;
* **no speculative optimization**, and no late-generation graphical ambition
  beyond demonstrated requirements;
* the remaining milestone specifications are reassessed after M1 closes.

**M1-D.0 is a measurement and proposal exercise.** A bounded benchmark
implementation is authorised to measure it. What is *not* authorised: map
transitions, interiors, production NPC implementation, NPC behaviours,
interaction dispatch, a general-purpose entity-component framework, dialogue,
combat, inventory, equipment, character progression, quests, saving the
player's position, production art or music, a desktop editor, story, PAL
support, or custom mapper hardware. Do not create the production game
repository. Assignment 008 §15 sets an architecture review gate: **stop after
qualification**.

**`ENT_MAX` is 8, and RAM decided it.** Twelve parallel entity arrays mean a
slot costs twelve bytes; at twelve slots the build left a ten-byte margin over
the 512-byte reservation, so one new per-slot byte would have breached it. Do
not raise the table without redoing that arithmetic. `ent_def` carries the
authored NPC identity — it was write-only before M1-D.2 — and `ENT_FREE` is
reserved exclusively for an empty slot.

**`ent_count` is a population count and NOTHING may iterate on it.** Both
`ent_update_all` and `ent_draw_all` iterate the whole table and skip
unoccupied slots. A prefix bound skips every occupied slot above a hole, and
the NPC freezes and then vanishes; `break_npc_prefix_bound` is the control.

**Bounded NPC activation is DEFERRED from the current NES project scope**, and
the asset compiler enforces it: a map authoring more than `NPC_MAX_ACTIVE`
NPCs fails the build with an author-facing error. The supported production
policy is instantiate-all, at most eight authored NPCs per map. **The
coordinate hoist is not authorised and no further activation optimization is
to be investigated.** `NPC_MAX_ACTIVE` (8, production) and
`MAX_NPCS_PER_MAP` (32, the format) are deliberately different numbers; do
not collapse them. `validate_npcs(..., allow_bounded=True)` is the isolated
development path for the experimental validation and nothing in the build uses
it.

**The experimental tier is preserved, not shipped.** It misses frame deadlines during row streaming — measured, 124
cycles of idle on the only kind of map that can need it — and it cannot avoid
a scrolling map, because a map inside the viewport has every NPC permanently
eligible. A scan cadence is not a fix: it cuts the mean and leaves the worst
frame unchanged. Do not enable it on authored data without re-measuring, and
do not treat the loop-invariant hoist as authorised. `M1D2_REPORT.md` §6.

**The accepted M1-D.1 artifacts must be preserved.** The production ROM
`97597124923ca473f0d6d23f2c1df355e70b7a7a44a2b6630d2d2eb9ecd8238c` at
`0102d85`, the owner-validated ROMs in `evidence/owner-validation/`, the
release packages in `release/` and `release-demo/`, and the committed
qualification evidence in `evidence/` are all accepted records. Do not
overwrite or regenerate them.

**The map-transition presentation is owner-approved and locked.** The owner
selected Candidate B2, the twelve-frame palette fade, by hands-on validation.
The ramp `1,1,1,1,2,2,2,2,3,3,4,4` must not be refined, shortened or
lengthened; `HostApprovedFadeRamp` holds it as a literal and the ROM the owner
actually played is preserved at `evidence/owner-validation/`. The candidate
comparison machinery — `trans_style`, the START + B gesture, the six-frame
Candidate B ramp — is deliberately **removed** from the runtime, and
reintroducing a configurable transition-effects framework is out of scope.

**`load_scene` must flush OAM before unblanking.** `OAM_DMA_NOW` in
`src/oamdma.inc` is the one definition of that sequence and the NMI handler
shares it. Removing the forced-blank flush reintroduces a one-frame flash of
the previous map's sprites on every transition — a defect the owner found by
playing and that an entire round of automated qualification passed over,
because the check sampled OAM one DMA too late.

**Entity collision rests on commit-at-step-completion, and that is not an
implementation detail.** Both `advance_step` and `step_advance` move the
metatile only when the step finishes, so a mover occupies its source for all
sixteen frames and its destination is `metatile + delta(facing)`. The facing
is stable across a step — `ent_dir` is written only at spawn, at activation
and in `behaviour`'s `set_dir`, and `behaviour` runs only when `ent_step` is
zero. The player's equivalent is **`player_move_dir`**, latched when the step
starts; **`player_dir` is what the player faces and may change mid-step, so
reading it in the query would be a defect.** Changing when a metatile is
committed breaks collision, not just animation.

**Alternation does not bound a pacer's displacement once steps can be
refused, and `PACE_ENVELOPE_METATILES` IS NOT A DISPLACEMENT BOUND.**
`behaviour` commits the reversed facing *before* `can_step`, so the attempted
direction alternates whether or not the step succeeds — a refusal shifts the
oscillation window by one metatile instead of cancelling out. Measured: a
pacer's excursion grew from 1 to 2 under sustained blocking, and a pacer can
be **pinned** against a wall with the player on the other side, with no legal
step either way.

**A PACER'S BOUND COMES FROM TERRAIN.** `can_step` tests terrain first, so a
pacer can never cross a metatile whose collision class is not open: its
reachable set along its axis is the maximal contiguous open run containing its
authored tile. `_npc_envelope` derives exactly that and **requires the map and
tileset** — it raises rather than fall back to a radius, because a silent
fallback is how the unsound bound would return.

**A PACER IS NOT ASSUMED TO VACATE ANYTHING.** Every tile of a solid pacer's
terrain segment counts as possibly occupied, for essential-tile protection and
for route connectivity alike. An earlier version of the validator said the
opposite and the village merchant was authored on the full-width path row,
whose segment covered the arrival tile the player lands on from the overworld,
**six metatiles away — twice the old radius, so the old check accepted it.**
Do not restore a radius-based check of either kind.

**`ENT_BEH_ANIM` ANIMATES A STATIONARY NPC ON PURPOSE, using the existing
WALKING frames**, because no idle artwork exists. `anim_advance` forces
`POSE_STAND` when `ent_step` is zero *unless* the behaviour is
`ENT_BEH_ANIM`, which keeps cycling in place — that is the whole difference
between `anim` and `still`, and `EmulatedBlockedNpcAnimation` asserts both
halves. The owner noticed it during M1-D.3 validation and it is recorded as a
**known presentation limitation, not a defect** (`M1D3_CLOSURE.md` §2). It
reads as walking on the spot; the cause is missing idle frames, not the
animation logic. **Dedicated idle animation is deferred to later artwork
work and is explicitly excluded from Assignment 012.**

**A IS THE INTERACTION BUTTON; THE MAP SELECTOR IS `B HELD + A`.** M1-D.4
moved it, and there were about seventy call sites. **Use the one definition
in each language** — `support.WorldSession.cycle_map()`,
`maplib.world_map_select_mask()`, `H.selectMap()` — and never spell the
gesture out again. **The M0 diagnostic ROM's contract is untouched:** its A is
still the menu button, so `tools/measure_timing.py` and the `qualify_diag` /
`qualify_save` / `qualify_session` harnesses keep pressing A alone.

**`H.selectMap()` MUST STAY AS CHEAP AS THE SINGLE PRESS IT REPLACED, AND
MUST LEAVE `pad1` READING CLEAR.** M1-D.4's first version pressed B, waited
for the region reload, then pulsed A — and broke three Mesen items that had
passed for milestones: `world-timing` saw exactly double the scene-load bytes,
`world-stress` ran out of frames, and `world-entities` discovered one
benchmark population instead of ten. That last one is the trap worth
remembering: **`input_poll` runs in the NMI, which is OFF during a
forced-blank scene load, so `pad1` keeps its stale value across it** — and
`H.press` waits only for `pad1` to be non-zero, so the next press mistakes the
stale value for its own and releases before the ROM sees an edge. Press both
buttons on the same frame, and wait for the pad to clear before returning.

**DO NOT ASSUME THE OPPOSITE DIRECTION IS WALKABLE.** Three separate
measurement and test defects in this project came from stepping "away" from
something by taking the reverse of the approach direction: an emulated test
put the player at (3,0) pressing UP off the top of the village, the Mesen
interaction harness did the same, and the buffered-cost probe did it a third
time — turning a mid-step press into a stationary one and making the defect
look like a classifier bug. **Choose a neighbour that is in the walkable
grid.**

**A PER-SLOT INVARIANT HOLDS AT THE END OF THAT SLOT'S UPDATE, AND
`run_frames(1)` DOES NOT LAND THERE.** A PPU frame boundary is not the end of
the main loop's work, so a frame-boundary read can fall *inside*
`ent_update_all` — between `step_advance` clearing `ent_step` and
`anim_advance` running, for instance, where `ent_pose` is still the previous
frame's step pose. `EmulatedBlockedNpcAnimation` sampled exactly there and
passed for two milestones until M1-D.4-A shifted the main loop's phase by a
few hundred cycles; **the engine behaviour never changed.** Require **two
consecutive samples of the condition and judge the second** — that excludes
the one-frame transition window and still catches a persistent violation,
which is what such a test is actually about. Do not widen the assertion
instead, and do not conclude from one frame-boundary read that an invariant is
broken.

**A STANDING PLAYER IS NOT A STILL WORLD, and do not infer otherwise from
`player_step`.** A step can COMPLETE inside `player_update`; with the d-pad
released `start_step_if_idle` starts no new one, so `player_step` is zero when
`interact_update` runs — and `camera_update` and `stream_update` run
**afterwards**, following the metatile the step just committed. **So an
interaction dispatch can share a frame with camera movement and terrain
streaming**, and M1-D.4's report claimed the opposite until the architect
rejected it. Measured: dispatch + camera + column streaming leaves **8,319**
cycles idle (+3,819), and the worst frame in that harness is a row crossing
with **no** dispatch at **5,386** (+886) — row streaming costs far more than
a dispatch does. `M1D4_REPORT.md` §3.

**`interact_update` RUNS INSIDE `player_update`, NOT FROM `main_loop`, and
the placement is load bearing.** It sits between the `trans_pending`
early-out and `start_step_if_idle` — after `advance_step` has committed the
arrival metatile and before continuous movement can begin another step. **From
`main_loop` buffering is impossible:** a held direction has already started
the next step by then, so `player_step` is non-zero and a buffered request can
never be attempted. Moving it back would silently delete buffered
interaction.

**`act_pending` IS ONE FLAG AND THAT IS DELIBERATE.** At the insertion point
`player_step == 0` means *either* stationary *or* just-arrived, so one
condition serves both cases and no arrival flag is needed. It is consumed
BEFORE the attempt, so it expires whatever the outcome; it is a flag rather
than a count, so presses coalesce; and nothing about the target is captured at
press time.

**`interact_update` RUNS INSIDE `player_update`, NOT FROM `main_loop`, and
the placement is load bearing.** It sits between the `trans_pending`
early-out and `start_step_if_idle` — after `advance_step` has committed the
arrival metatile and before continuous movement can begin another step. **From
`main_loop` buffering is impossible:** a held direction has already started
the next step by then, so `player_step` is non-zero and a buffered request
can never be attempted. Moving it back would silently delete buffered
interaction.

**`act_pending` IS ONE FLAG AND THAT IS DELIBERATE.** At the insertion point
`player_step == 0` means *either* stationary *or* just-arrived, so one
condition serves both cases and no arrival flag is needed. It is consumed
BEFORE the attempt, so it expires whatever the outcome; it is a flag rather
than a count, so presses coalesce; and nothing about the target is captured
at press time.

**`act_result` IS A ONE-FRAME PUBLICATION AND A READER MUST SAMPLE EVERY
FRAME.** `interact_update` clears all four `act_*` bytes at the top of every
frame and sets them only on the frame a press resolves — so a non-zero result
always means "an event happened *this* frame" and can never be misread as a
standing request. A test that presses A and then looks sees zero. **The Mesen
harness got this wrong first**: `H.hold("a", 1)` burned the publishing frame
before sampling, and reported every dispatch as nothing while the emulated
tests passed. When the two disagree about a dispatch, suspect the sampling.

**Interaction reads `player_dir`; collision reads `player_move_dir`.** That
is not an inconsistency. Collision needs the direction a step is *travelling*
(latched for its duration); interaction needs the direction the player is
*facing*. Swapping either one is a defect.

**A synthetic benchmark entity's `ent_def` is its SLOT INDEX, not an authored
identity.** Anything that resolves an authored record from `ent_def` must gate
on `ent_state == 0` and bound the index against `map_npc_count` — both, and
for different reasons. Without the gate a fixture in slot 3 resolves authored
record 3 of whatever map is loaded.

**Four things are settled and must not be reopened** (Assignment 008's revised
architecture response): the accepted M1-C presentation architecture and its
**four-pixel seam boundary**, **camera synchronisation**, the **movement
parameters**, and the **queue integrity contract**.

**Distributed row preparation is DEFERRED and no multi-frame streaming redesign
is authorised.** Do not modify production streaming code until the loop-invariant
hoist is separately assigned. `M1D0_STREAMING_ANALYSIS.md` §4 records why
frame-splitting is the last resort: five invalidation conditions, and all four
of M1-C's scheduling defects were of that shape.

**Iterate with `make test-quick`; gate with `make test`, once.** The **three**
36,230-frame stability runs — player-only, two-NPC, and the moving
eight-active workload 008-C.2 added — are most of the gate's running time for
3 of its ~530 tests. `test-quick` skips them and says so in its output, so it
can never be mistaken for a gate run — a gate run reports zero skips.
`HostRunTiers` pins the count at three and names all three, and **the gate
recipe begins `unset JRPG_QUICK`**: before 008-C.2 it merely did not *set* the
variable, so `JRPG_QUICK=1 make test` ran the gate with both stability runs
skipped and reported `OK (skipped=3)`.

**`make test-parallel` runs the same complete inventory in about a third of
the time** — 547 tests in 1,060 s against the serial 3,201 s — and is suitable
as the ordinary qualification path. **The serial `make test` is preserved
permanently as the reference and fallback**; it does not delegate to the
runner, and `HostGateTargets` asserts that. **Reproduce any parallel failure
serially before believing it**: no real regression has yet travelled the
parallel path, so its equivalence is established against passing runs only.
The runner reconciles the inventory as set algebra over test identifiers —
missing, duplicated and unexpected are each fatal — because a count alone
would pass while running one test twice and omitting another. During M1-D.0 the full
suite was run five times to find stale assertions that a quick run would have
caught just as well; that cost most of a day. The gate's long runs are
mandatory for a milestone qualification and wasteful as a development loop.

**Serialise builds against verification runs.** Never rebuild the ROM while a
regression suite, a Mesen qualification or a long measurement is reading it —
doing so invalidated two full suite runs during M1-D.0. For a comparison build,
use `tools/isolated_build.sh`, which builds a named revision in its own
detached worktree and aborts if anything is not as expected; never chain
worktree steps with `;`, which is how a patch meant for a throwaway tree landed
in the real one.

**Never present raw CPU capacity as production rendering capacity.** The seven
capacities of `M1D0_REPORT.md` §11e are different numbers with different
binding constraints. The production figure retains the 4,500-cycle
future-system reservation; today that figure is **zero**, and the raw CPU
figure of 2-3 is not a substitute for it.

Carry these constraints into any M1-D measurement:

* **`Q_BUDGET_WORLD` stays at 84** and the queue-refusal contract is unchanged.
  Zero missed deadlines and zero refused required VRAM operations are required
  inside any recommended workload.
* **The main thread's frame is the binding constraint, not the vertical
  blank.** The worst row-streaming frame already uses about 87% of the measured
  idle slack. Do not equate a spare-loop percentage with total frame
  utilisation.
* **Native sprite limits stand.** Do not disable Mesen's sprite limitations or
  use its enhanced sprite capabilities, and do not add emulator-specific
  runtime extensions.
* **The accepted M1-C presentation limitations are closed subjects** —
  `M1C_CLOSURE.md` §6. Do not reopen the seam optimization.
* **Only 1 px/frame scrolling is qualified.** Nothing may claim otherwise.
* **Four 16×16 metasprites is the scanline limit, the player included.** Three
  NPCs plus the player sits exactly at it; four NPCs plus the player exceeds
  it. No population is "inherently flicker-free" — `M1D0A_REPORT.md` §6.3.
* **The spare-loop counter is advisory.** It is latched for the previous
  interval and produced three false reservation violations during 008-A. Any
  capacity or headroom claim must come from the complete-frame accounting in
  `tools/frame_budget.py`, which charges every cycle including the NMI.

M1-C's six architecture prerequisites (`docs/decisions/0004`) are all resolved;
that record is closed. Note that **leaving `Q_BUDGET_BYTES` at 96 for the
diagnostic ROM is itself a decision**, and one taken by silence: it was derived
against a vertical blank with nothing in it.

If a change seems to need something outside the authorised scope, it belongs in
a decision record and a conversation with the project owner, not in the code.
