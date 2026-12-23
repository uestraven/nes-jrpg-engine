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
| **anything at all, as an orientation** | `docs/architecture/ENGINE_OVERVIEW.md` |
| **authoring a map, or its size limits** | `docs/architecture/MAP_CONTRACT.md` |
| **party state, characters, or the roster** | `docs/architecture/PARTY_STATE.md` |
| **the battle scene, or battle resources** | `docs/architecture/BATTLE_SCENE.md`, `docs/design/BATTLE_SYSTEM_DESIGN.md` |
| **what resource is left** | `docs/milestones/M1_RESOURCE_LEDGER.md` |
| **what is verified and by what evidence** | `docs/milestones/M1_COVERAGE.md` |
| **anything about M2** | `docs/milestones/M2_READINESS.md`, `M2_FEASIBILITY.md`, `M2_MEMORY_LEDGER.md` |
| **calling code in a switchable bank** | `docs/architecture/BANKED_EXECUTION.md` |
| **drawing text, or the font** | `docs/architecture/TEXT_RENDERING.md` |
| **abilities, costs, statuses or enemy behaviour** | `docs/architecture/ABILITIES_AND_STATUS.md` |
| **Resonance marks, reactions or their artwork** | `docs/architecture/RESONANCE.md` |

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

### 6c. Adding a test-only environment

**A fixture is not test-only because it is hard to reach. It is test-only
because the production build cannot compile it.** 015-A §2 is explicit, and
two isolated builds exist:

| Target | Resource tree | Artifact | What it is for |
|---|---|---|---|
| `make axis-fixture` | `tests/fixtures/axis-world` | `build/jrpg-axis-fixture.nes` | single-axis scrolling, clamped arrival |
| `make capacity-fixture` | `tests/fixtures/capacity-world` | `build/jrpg-capacity-fixture.nes` | the 128-row limit, 16-bit coordinates |

Each is a recursive `$(MAKE) world` with **four** overrides —
`WORLD_ROOT`, `WORLD_NAME`, `GEN` and `OBJ`. **All four matter**: missing any
one lets the fixture build overwrite a production artifact (the ROM, the
compiled resources, or the objects the production link consumes).
`HostAxisFixtureIsolation` asserts all four are present.

* **`support.AxisSession` and `support.CapacitySession`** boot them. They
  override `ARTIFACTS` and `REQUIRE` on `WorldSession` rather than its
  constructor, so there is one boot sequence and one readiness definition.
* **The shared tileset, tile sheet and sprite set are SYMLINKS** into
  `assets/world/`, so a fixture cannot drift onto artwork the engine does not
  ship. The production Makefile rule uses `find -L` so the links are tracked.
* **`make all` builds both fixtures**, because a gate run must report zero
  skips and the sessions raise `SkipTest` when the artifact is missing.
* **`tools/isolated_build.sh` takes a fourth argument, the make target**, so
  a negative control can break the source and build the FIXTURE rather than
  the production ROM. `tools/run_fixture_controls.sh` runs all four controls
  and reports the must-fail AND must-pass halves of each.
* **A control worktree needs `make world-assets` too.**
  `tests/test_emulated_world.py` reads `build/generated/world_defs.inc` **at
  import time**, and a fixture-only build never produces it — so every
  control reported `Ran 1 test ... errors=1`, which is a loader failure and
  not a failing assertion.
* **An observation on a fixture ROM is evidence about the ENGINE in a state
  no authored map can reach.** It is not evidence about the shipped game's
  content, and no figure measured on one may be quoted as a production
  measurement. §13 requires fixture results be reported separately.
* **Import the MODULE, not its names.** `from test_emulated_world import ...`
  also binds every `TestCase` defined there into the importing module, so
  unittest discovers each of them twice — and `gate_runner.py` reconciles its
  inventory as set algebra where a duplicate is **fatal**. It ran 27 tests
  instead of 22 before that was corrected.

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
| **M1** | **CLOSED. Architecturally accepted** — assignment 016 §1, `M1_CLOSURE.md`. All documented limitations retained. The merge into main is **prepared and verified, not published**: `M1_CONSOLIDATION.md`, merge tree byte-identical to `e54e4d4`'s and all four ROMs unchanged. Proposed tag `m1-complete`, **not created** |
| **M2-0** | **accepted** — assignment 017 §1. Approach B in stages, separate battle scenes, NVRAM for saves only, a fixed-bank far-call convention, scene-level banked execution, deferred audio, **no stack-page reuse**. Provisional estimates of record: **216 bytes battle working memory, 124 bytes persistent state** — neither an approved allocation |
| **M2-A** | **complete, pending the M2-A architectural review gate** — bank-switched execution. `src/world/farcall.s`, **26 bytes of bank 63 and 4 bytes of BSS**, ABI in `BANKED_EXECUTION.md`, report in `M2A_REPORT.md`. **Production ROM is now `e61305e9…`**; the accepted M1 artifact `2e14dbc3…` is preserved and **M2 changes must not be in the M1 tag**. No combat, no overlays, no audio, no production text rendering |
| **M2-B** | **complete, pending the M2-B architectural review gate** — production text rendering. `src/world/wtext.s`, **287 bytes of bank 63 + 10 of table + 18 of BSS + 1,008 of CHR**, interface in `TEXT_RENDERING.md`, report in `M2B_REPORT.md`. **Production ROM is now `5b4c6ce4…`** and **nothing calls the renderer**, so its appearance is unchanged. **951/951, 42 Mesen items, 1,817 checks, both ROMs deterministic, six controls** — and the water-animation vblank margin is **still 111 cycles**, unmoved by the new CHR and bank-63 code. No dialogue, menus, windows or animated text |
| **M2-B-A** | **complete, pending the M2-B architectural review gate** — assignment 018-A, a targeted correction. **An invalid starting column reached the attribute table**, and `wtext_clear` charged 6 queue bytes for a 5-byte fill. `+9 bytes of bank 63, ZERO new RAM`. 32 new tests, one new control. `M2BA_REPORT.md`, `TEXT_RENDERING.md` §4.1, §5a, §5.1 |
| **M2-C** | **complete, pending the M2-C architectural review gate** — assignment 019, persistent party state. `src/world/party.s`, **396 bytes of bank 63 + 131 of tables + 81 of BSS**, architecture in `PARTY_STATE.md`, report in `M2C_REPORT.md`. **THE FIRST DELIBERATE DRAW ON THE 512-BYTE RESERVATION: 81 of the 124 authorised, 43 NOT taken, surplus still 13.** `party_init` runs once at boot and **nothing else calls the module**. 1,052/1,052, 43 Mesen items, 1,849 checks, **ten** negative controls, both ROMs deterministic, water margin still 111 cycles. Production ROM `97384f50…`. No combat, equipment effects, status mechanics, progression, inventory or save/load |
| **M2-D** | **CLOSED. ARCHITECTURALLY ACCEPTED at `334c5eb`, Executive validation COMPLETE** — assignment 020-G, `M2D_CLOSURE.md`. The battle scene: `src/world/battle.s` in **switchable bank 4 (6,020 of 8,192)** via one far call per frame, **16 bytes of BSS, unmoved since approval**. Two environments, FOUR formations across four size classes (32/48/64/80), **build-time compositing through transparency masks**, a **context-sensitive selection interface** with the acting member shown by a **yellow name highlight from a SECOND GLYPH SET so no attribute byte moves**. **NO MECHANIC EXISTS.** Production ROM `76f9d9fbc13428aab8429fe02108d6c1d23b5d35f2a642efdee10782ce708ba3`. Qualification: **1,211 gate tests zero skips, 44 Mesen items / 2,022 checks / 0 failed, both ROMs deterministic, 0 water writes outside vblank with the margin re-measured at 109, queue 66/84, OAM 28/64, 4 sprites per scanline of 8, 19 controls**. RAM HELD: 97 of 124 drawn, 415 remaining, surplus 13. **TWELVE accepted limitations** and five deferrals, incl. the **visual damage reaction deferred to M2-F** with `bt_ehit` retained. `M2D_QUALIFICATION.md`, `M2DC/D/E_REPORT.md`, `release-m2d/`, `M2E_HANDOFF.md`. **The merge and the `m2d-complete` tag are PREPARED, NOT EXECUTED** — §5 of the closure: local `main` is at `m1c-complete` so a merge publishes M1-D through M2-D at once, zero conflicts against either candidate target, and the merged tree is byte-identical to the branch's |
| **M2-E-A** | **021-A / 021-A.1 complete, all six architectural decisions HEADQUARTERS-APPROVED** — `M2E_ARCHITECTURAL_ASSESSMENT.md`, preserved at `3606e7c`. The scene-overlay assessment: ledger, reconciliation, traces, qualification matrix, nine control objectives |
| **M2-E-B** | **021-B implementation complete.** The 288-byte scene overlay at `$04A2-$05C1` as `=` aliases in `ram_world.s`, the structural scene-return boundary, the alias-visibility correction, a sixth isolated fixture (`make overlay-fixture`) and nine negative controls. **ZERO new permanent RAM**: ZP 166, BSS 686, committed 1,620, unallocated 428, draw 97 of 124, surplus 13 — all unchanged. `M2E_IMPLEMENTATION_REPORT.md`. **NO COMBAT** |
| **M2-E** | **CLOSED. HEADQUARTERS-ACCEPTED at `d1ca441`, Executive validation COMPLETE — ten of ten checks PASS** — assignment 021-F, `M2E_CLOSURE.md`. **Integrated into `main` by FAST-FORWARD** (pre-integration `main` and `origin/main` both `fad70a8`, zero divergence, 20 commits, no merge commit manufactured), annotated tag **`m2e-complete`**. Clean rebuild reproduces `3a78f482…` byte-identically to `release-m2e/jrpg-engine-demo.nes`; resource verdict **HELD**; all five prior release packages verified **unchanged**. One Executive observation — **SELECT cycles the diagnostic NPC benchmark populations** — verified as **expected inherited behaviour**, carried forward as a maintenance obligation: **diagnostic controls must be separated from gameplay controls before a demo release**. **TWELVE recorded limitations**, incl. **no functional production consumer of the overlay** and **the visibility accessor needing hardening before an emulator upgrade**. `M2F_HANDOFF.md` transfers knowledge and **authorises nothing**. **Nothing is published — publication is reserved for the Executive** |
| **M2-E-C** | **formal technical qualification complete** — 021-C, 021-C.1 and 021-C.2. `M2E_QUALIFICATION.md` at `33c1f17`, production ROM `3a78f482…` **byte-identical across every qualification revision**. **1,287 gate tests zero skips, 47 Mesen items / 2,410 checks / 0 failed, 29 negative controls, 614 host tests, three reproducibility passes.** The inherited `world-visibility` item **failed first and that failure is retained, not erased**: 021-C.1 diagnosed it as a frame-granular PROXY, 021-C.2 replaced it with the PHYSICAL-REGISTER criterion — **stricter, not looser** — and the 29th control objective holds the corrected oracle honest. Superseded by the M2-E row above, which records closure |
| **M2-F.0** | **CLOSED** — 022-A, 022-A.1, 022-B, 022-B.1R. The combat architecture assessment and the execution-architecture validation. **Candidate B accepted, Candidate A REJECTED**; the battle resources relocated to bank 6 (window B) at **zero pointer rewrites**; `M2F_ARCHITECTURAL_ASSESSMENT.md`, `M2F_ASSESSMENT_RECONCILIATION.md`, `M2F_SPECIFICATION_ADDENDUM.md`, `M2F_EXECUTION_ARCHITECTURE_QUALIFICATION.md`. **Seven of its nine negative controls and two of its Mesen items are RETIRED with the candidates they test** — retired with a recorded reason, not deleted, and their first-sweep evidence stands |
| **M2-F.1** | **implementation provisionally accepted, final qualification authorised** — assignment 022-C and its interim implementation review. **Executive validation PASS, ten of ten, no observations**, on ROM `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`, reproduced byte-identically by a clean build of `6571598`. Combatant initialization and battle state: **235 bytes of `=` aliases over the M2-E overlay at `$04A2-$058C`**, 53 spare, **ZERO new permanent RAM**; `cb_initialize` in **switchable bank 5, 530 bytes**, reached by one far call per `battle_compose`; **21 bytes of fixed bank, total draw 63 of the 68 authorised, bank 63 at 4,290 of 4,295**. Enemy combat definitions and the per-formation roster compiled into bank 6 (+52). **NO MECHANIC EXISTS.** Living description `BATTLE_SCENE.md` §9, memory `PRODUCTION_MEMORY_MAP.md` §3b, banking `BANKED_EXECUTION.md` §11, qualification `M2F1_COMBATANT_STATE_QUALIFICATION.md`. **Seventeen of seventeen negative controls discriminating**, gate **1,394/1,394 zero skips**, Mesen **48 items / 3,325 checks / 0 failed**, both ROMs deterministic, water margin **112** |
| **M2-F.3** | **CLOSED. Executive playtest APPROVED, integrated into `main`** — locally by fast-forward, then reconciled with the remote by ONE merge commit that changes no file: `origin/main` had reached the same content through pull-request merges (#4, #5) while this clone fast-forwarded through the branches directly, and `git diff main...origin/main` was EMPTY. The candidate report said the ancestry claim was about LOCAL refs and would need re-deriving at integration time; it did — assignments 023-A through 023-D.1. **Core action resolution is PRODUCTION**: `src/world/combat_resolve.s` is in `WORLD_OWN` and every `.ifdef ::RESOLVER_FEASIBILITY` gate is gone. Accepted ROM `9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adcd5119a1aeb7e65`, reproduced byte-identically by a clean build of `e54e071`. **THE R4 ROM `7294e369…` IS PRESERVED AS THE HISTORICAL REFERENCE AND IS DELIBERATELY NO LONGER REPRODUCED.** Gate **1,452/1,452 zero skips**, Mesen **20 checks / 0 failed** on the production candidate, determinism via `world-validate`, water margin **109**, stack 23 of 256, queue 48 of 84, **0** mapper writes bypassing the module, **0** missed deadlines. **EX11 is an APPROVED EXCEPTION**: up to two sequential scene-level far calls per logical iteration, bank 4 then bank 5 — measured 203 of 240 iterations at one, 37 at two, **0 at three**, nesting depth 1. Bank-5 ownership of the outcome message line is an approved deviation under G1–G5. **BANK 63 IS RATIFIED AT 83/83 WITH ZERO AUTHORISED CAPACITY REMAINING** — the former five-byte remainder is NOT available and any further NET growth needs explicit Headquarters authorisation. Resources: bank 4 2,865/2,908, bank 5 2,931/3,412, bank 6 3,408 (**shrank 9**), CHR identical, **ZERO new permanent RAM**. `M2F3_PRODUCTION_CANDIDATE.md`, `M2F3_CLOSURE.md`, `evidence/m2f3-resolver/`, `release-m2f3-candidate/` |
| **025-E-R1** | **GAME-FIRST POLICY IN FORCE. The Celestina game is the primary production target and the SOLE Executive playtesting target**; the placeholder engine demonstration stays as an internal engineering and regression resource. From M2-F.6, **game integration is part of implementation** and a milestone with no playable game build is INCOMPLETE. Production ROM `5ca2870e1512ca9449490e80ad9f444fd23014586f03e8ed4b7041468b70143d`, reproducible byte-identically, built by `game/celestina-demo/build-game.sh`. Game regression **65/65**, Mesen **25 items / 2,484 checks / 0 failed**, approved artwork reproduced byte-for-byte, **zero new allocations of any kind**. `release-celestina-m2f5/`. **THE PRODUCTION TREE IS `resources-ch002c`, NOT THE `resources/` THE DIRECTIVE NAMES** -- the latter is the CH001-D overworld tree, all symlinks into `assets/world/` but for `sprites/`, so it carries ROWAN rather than CELESTINA and no Celestina battle artwork at all |
| **M2-F.5** | **IMPLEMENTED AND TECHNICALLY QUALIFIED, pending Executive playtest.** Accepted ROM candidate `45fd28782bfc5b1c79c9cec7a9d14e56f3470fb381c56bf27b42c91c3ba10863`, reproducible byte-identically. Gate **1,533/1,533 zero skips**, Mesen **54 items / 3,657 checks / 0 failed**, **13 negative controls: 12 discriminating, 1 MASKED, 0 not proven**, water margin **109** with 1,308 writes and 0 outside vblank. `M2F5_QUALIFICATION.md`, `release-m2f5/`. **NINE DEFECTS WERE FOUND AND NOT ONE BY READING THE CODE** -- §8 of the report lists each with what found it, and three are preserved as controls because every legality oracle passed on them. **THREE OF THE FOUR EXPENSIVE GATES FAILED FIRST AND THOSE FAILURES ARE RETAINED** (§8a), not erased. Functional abilities, resource costs, status effects and expanded enemy AI. `src/world/combat_abil.s` is in `WORLD_OWN` and the `ABIL_FEASIBILITY` gate is gone, so `make abil-feasibility` is **RETIRED** -- it would link the module twice. Fourteen authored abilities, four weighted behaviour rule lists and per-character ability lists in bank 6; the resolver gained an ability arm, the authored accuracy base, the magnitude branch and a four-way effect dispatch; the scheduler gained the round-boundary status lifecycle, the effective agility and the turn-blocking predicate. **ZERO NEW PERMANENT RAM**; the eight battle-local MP bytes are 025-B's approved overlay draw. Banks: 4 at **3688/3720**, 5 at **4844/4850**, 6 at **3731/4100** -- bank 5 and bank 6 have CEILING ASSERTIONS for the first time. **TWO SECOND COPIES WERE REMOVED RATHER THAN ADDED** (`abil_heal`/`abil_hp_max` duplicated 023-D's `cb_heal_hp`/`max_hp`; `ai_target` duplicated the count-draw-walk) and **four real defects were found by measurement**: the behaviour lists emitted in the wrong order, the enemy actor cached in a byte `range_reject` destroys, `bt_hp_emit`'s broken fall-through, and `do_entry` negating a revival's target. Twelve negative controls in `tools/run_abil_controls.py`, two of which reintroduce defects that were real. Living description `ABILITIES_AND_STATUS.md` |
| **025-F** | **IMPLEMENTED AND TECHNICALLY QUALIFIED, pending Executive playtest.** The two playtest findings, as one approved package. **F5-PRES-001**: `bt_ehit` is a SET and `do_apply` accumulates it, so all four struck enemies react where one did -- measured 4/1 before, **4/4 with the mask at `0b1111`**; `BT_ENEMY_HOLD` stops the 30 Hz flicker that "NONE meaning both hold and restore" produced. **F5-UI-001**: the ability row is cursor + six-character label + a three-character cost, as ONE queued command at `6 * (10 + Q_CMD_HEADER) = 84` -- **exactly** the budget; LUNGE's `hp`/5 was behaving as authored and was invisible. **A THIRD DEFECT CAME OUT OF MAKING THE COST VISIBLE**: `clear_volatile` zeroes `cb_limit` and nothing ever seeded it, so **every limited-use ability was permanently unusable in every M2-F.5 build** -- the refusal is pre-commit, consumes no turn, and no oracle read a charge count. Banks: 4 at **3916/3916** (+196), 5 at **4959/4959** (+118), 6 and 63 unchanged. **ZERO new permanent RAM, zero-page, overlay, CHR or palette.** Gate **1,536/1,536 zero skips**, Mesen **54 items / 3,658 checks / 0 failed**, water margin **109** with 1,308 writes and 0 outside vblank, determinism byte-identical, game regression **65/65**. Engine ROM `3954e092…`, Celestina ROM `aace7f1c…`. **NINE ORACLES CARRIED PREMISES THAT EXPIRED WITH THE CHANGE AND EVERY ONE FAILED LOOKING LIKE AN ENGINE DEFECT.** Two new controls, both discriminating; two inherited ones re-anchored; **and the resolver control driver was found unable to report anything but BUILD FAILED** -- three stacked defects, none of its eleven controls ever proven, now 10 discriminating / 1 masked / 1 retired. `M2F5_PLAYTEST_CORRECTIONS.md` |
| **025-G** | **The six corrective items, complete. No allocation was required and none was taken.** (1) **THE ONE-DIGIT COST RESTRICTION IS GONE AND LIFTING IT MADE BANK 4 SMALLER**: the suffix is rendered by the ASSET COMPILER to tile indices (`bt_abil_cost`, 42 bytes of bank 6) and `bt_menu_cost` copies three bytes, so a copy replaced a four-way branch with a digit conversion in it -- **bank 4 3,916 -> 3,901**, bank 6 3,731 -> 3,805 of the already-ratified 4,100. Two digits fit the same three characters by collapsing `MP` to `M`; the bound is **99** and the compiler refuses 100. Every authored amount is one digit, so **the shipped game renders identically**. (2) Multi-digit costs are qualified AT THE COMPILER, where the layout lives, because the runtime computes no digit; `HostAbilityCostSuffix` drives amounts the content does not author, and two emulated oracles read the nametable for the authored cost and for the LIVE charge count at 0/1/9/10/15. **`X` is uppercase because the font has no lowercase** -- `x` renders as a space, and the first draft had exactly that defect. (3) `tools/measure_menu_contention.py`: **0 refusals and 0 caller errors over 672 frames**, with the NMI-entry peak exactly 84 on 2 of 123 MENU frames and 2 of 47 ANIM frames -- each producer owns its frame alone. **ITS FIRST VERSION READ THE NMI VECTOR FROM THE END OF THE `.nes` FILE, WHICH IS CHR PIXELS**, and sampled ZERO frames while reporting the refusal counters perfectly: half a measurement that looks whole. Read the `.prg`. (4) `BATTLE_SCENE.md` §10.8 and `PRODUCTION_MEMORY_MAP.md` §4b: **`bt_ehit` is `.res 1` in PERMANENT BSS at `$06AD` and `q_which` is an `=` ALIAS over the overlay at `$0589`** -- different storage classes, different lifetimes, bank 5 writes the first and bank 4 the second, and **neither may be inferred from the other**. (5) **EN001-B "THORN HARE" DOES NOT EXIST IN THIS REPOSITORY** -- no asset, identifier, table entry, assignment reference or commit on any branch; both trees carry GRUB/CRAWLER/WARDEN/COLOSSUS. Not an omission against a stated requirement: content never specified to this stream. (6) Game ROM **`4af3c3ed…`**, engine **`b4e9f568…`**, determinism byte-identical, game regression 65/65, affected engine suites 151/151, host 531/531. `M2F5_CORRECTIVE_025G.md`, `release-celestina-025g/` |
| **EN001-B** | **The approved Thorn Hare, integrated into the Celestina game. AN ASSET CHANGE: bank 4 3,901, bank 5 4,959, bank 6 3,805 and the CHR image are BYTE-FOR-BYTE 025-G's, so no engine behaviour is in scope.** 32x32, 4x4 tiles, palette 2, 2 clear + 2 opaque + 12 partial exactly as delivered; **the staged sheet reconstructs `mask.json` 32 of 32 rows** and a one-pixel perturbation fails it. **`battle.json` CARRIES ONE `tile_sheet` KEY AND THE CELESTINA SHEET WAS A SYMLINK INTO THE ENGINE TREE**, so the game had to own its sheet or the replacement would have reached every generic fixture -- `tools/stage_en001_hare.py` DERIVES it, passing every non-enemy tile through byte for byte and keeping the tile NAMES, so `battle.json` needs no edit and the CHR arithmetic stays comparable; `--check` runs from the game suite. **NO ENEMY NAME IS DISPLAYED ANYWHERE** (ten fixed messages), so the identifier is the full `THORN HARE`; a FORMATION name IS displayed and `BT_NAME_MAX` is 10, so `FOUR THORN HARES` is refused and the line reads `FOUR HARES`. Statistics and behaviour retained unchanged. Composited patterns 353 -> **349**, per-scene VRAM **56 of 64 unchanged**, 14 cells per creature. Game regression **81/81**, Mesen **25 items / 2,484 checks / 0 failed**, reproducible byte-identically, ROM **`0f5ba57d…`**. **THREE INHERITED ORACLES STATED PRE-EN001-B PREMISES** and are now stricter about what is ALLOWED to change -- the isolation test went from 1,809 unexplained bytes to 0 via 4, and those 4 were the formation name, which is how the displayed-name question got answered. **AND "EVERY ONE OF THE SIXTEEN ENEMY TILES DIFFERS" IS FALSE**: `gru00` is all-transparent in both artworks. `EN001B_REPORT.md`, `release-celestina-en001b/` |
| **025-F-R2** | **F5-PRES-002: a damage reaction may only arm once playback has begun, and the correction made bank 4 SMALLER.** `bt_begin_anim` runs on `ACT_STAGE_READY`, published AFTER the whole entry walk -- and a multi-entry action walks ONE ENTRY PER FRAME, raising `AF_APPLIED` on the first. The producer tested `act_stage != 0`, true of every resolution stage, so **the reaction armed eleven frames before the attack animation and `anm_timer` then froze at 9 for its whole duration** -- all four creatures absent through the entire attack. Traced through the real menu: armed at frame 4, blanked at 5, ANIM at 16. **SINGLE-TARGET NEVER SHOWED IT** because apply and READY land in one resolver pass. Requiring `ACT_STAGE_PLAY` -- the stage bank 4 itself sets when it arms playback -- makes the producer "the animation has started" rather than "damage has been computed", and **introduces NO DELAY**: `bt_hurt_tick` runs from the non-ANIM arm, so the earliest it can arm is still the frame after the animation ends, which is exactly where single-target already armed. Corrected: animation 16 / reaction 65 / completion 112 for the group, 4 / 53 / 100 single. **NO ALLOCATION -- bank 4 3,901 -> 3,898**, the `cmp` paid for by folding two reads of `act_flags` into one (`flags & (APPLIED|MISSED) == APPLIED`, five bytes cheaper). Six oracles in `EmulatedActionSequencing` watching the RENDERED nametable against the phase, because **the flags were correct for what they meant and what they meant was wrong** -- a state-only test passes throughout, which `break_seq_premature_reaction.py` demonstrates: its must-pass half, the accumulation oracle, PASSES under the defect. **SEQ05 IS ASSERTED IN THE ONLY FORM THE CONTENT CAN TAKE**: `validate_abilities` refuses a group-target ability in a behaviour list and every authored rule is one_foe/one_ally/random/built-in, so an enemy GROUP attack is unreachable; what is checked is the party side of the same producer. Game 81/81, Mesen 25 items / 2,484 checks / 0 failed, water margin **109** unchanged, reproducible byte-identically, ROM **`4e83f70a…`**. `F5PRES002_REPORT.md`, `release-celestina-025fr2/` |
| **M2-F.5** | **CLOSED. Engineering state recorded at `d309010`; Executive validation governs administrative closure.** `M2F5_CLOSURE.md`. Accepted Celestina ROM **`4e83f70ad0f3feff33c8a1859b39149c124a967ac6eb3fc5f00331b8f247f0bc`** and engine ROM **`e827681b…`**, **both reproduced byte-identically from a clean detached checkout of `d309010`** -- verified, not assumed. Gate **1,551/1,551 zero skips**, game regression **81/81** across four modules, engine Mesen **54 items / 3,658 checks / 0 failed RE-RUN against the current ROM**, game Mesen **25 items / 2,484 checks / 0 failed**, water margin **109** with 0 writes outside vblank, determinism byte-identical. RAM **HELD**: committed 1,628 of 2,048, draw **105 of 124**, surplus **13 intact** -- and the 105 is M2-F.1's authorised `pty_res`/`pty_lck` draw, verified by `git diff 724faa4..HEAD -- src/world/ram_world.s` containing **NO `.res` change at all**, so "zero new permanent RAM" across 025-F/G, EN001-B and 025-F-R2 is accurate. Banks: 4 at **3,898** (shrank TWICE during the corrections, 3,916 -> 3,901 -> 3,898), 5 at 4,959, 6 at 3,805, 62+63 at 11,148 unchanged. Controls: **157 patches, 102 live driver entries, 16 retired**, both mandatory anchor checks passing. **SIXTEEN documented limitations, every one accepted rather than outstanding.** **THREE FINDINGS CAME OUT OF THE CLOSURE ITSELF** and each is recorded rather than smoothed: the first gate run failed at 1,550/1,551 on `anm_kind` becoming engine-owned on more frames (retained, not erased); **the engine ROM's Mesen summary predated the current ROM and its figures were IDENTICAL, so only the timestamp and hash distinguished a current result from a plausible one**; and two historical M2-F.2 candidate packages carry a `PACKAGE.json` that has NEVER matched its own `SHA256SUMS.txt` -- every ROM, manifest and capture verifies, and the metadata discrepancy is reported rather than regenerated, because editing an accepted record to make a check pass is the wrong direction |
| **026-A / 026-B** | **complete, pending the feasibility acceptance gate.** The M2-F.6 Resonance baseline reconciliation and executable feasibility. `M2F6_RECONCILIATION.md`, `M2F6_FEASIBILITY.md`. **The accepted production ROM `e827681b…` is reproduced byte-identically**; everything lives behind `make resonance-feasibility` (five overrides -- artifact name, GEN, OBJ, `--resonance` and `-DRESONANCE_FEASIBILITY`). **A MARK'S TYPE IS THE ABILITY'S AUTHORED `element`**, which already exists, so the milestone adds THREE ability tables not four; **creator identity and the round are PACKED into the already-reserved `cb_mark_meta`** (creator bits 0-2, round mod 4 bits 3-4, application-pending bit 7) at **ZERO new RAM of any kind**. Measured: bank 5 **+404** (392 module + 12 call sites), bank 4 **+77**, bank 6 **+50** (inside its ratified 4,100), bank 62/63 **+0**, CHR 48 bytes inside the existing sprite reservation with 11 tile indices left. **The consolidated request is bank 4 +77 and bank 5 +404 and nothing else.** Four checks PASS -- entry sentinel and application AUTHENTIC, reaction and expiry INSTRUMENTED; the reaction scaled 6 -> 9 (+8/16 exactly), HP fell 9, `AF_REACTION` set, mark and creator consumed, **zero extra RNG draws**. Mechanic **103.4 cycles mean per entry**; presentation **+1,442 cycles/frame and 2 -> 5 sprites per scanline for eight simultaneous marks**, 0 missed deadlines. `reso_bonus` is 93 of the 392 bytes and a **shift-only variant was BUILT and measured at 46** -- 47 bytes is the price of a tunable reaction bonus |
| **M2-F.6** | **026-C through 026-F complete, qualification complete, pending Executive playtest (026-G) and closure (026-H).** Resonance is PRODUCTION: `src/world/combat_reso.s` is in `WORLD_OWN`, every `RESONANCE_FEASIBILITY` gate is gone and `make resonance-feasibility` is RETIRED. **Celestina game ROM `e9ec3411c…`**, engine ROM `f2b870f78…`, both reproducible byte-identically. `M2F6_QUALIFICATION.md`, living description `docs/architecture/RESONANCE.md`, package `release-celestina-026f/`. **A MARK'S TYPE IS THE ABILITY'S AUTHORED `element`** (three tables, not four) and **creator identity plus the round of application are PACKED into the already-reserved `cb_mark_meta`** -- creator bits 0-2, round mod 4 bits 3-4, application-pending bit 7 -- so **ZERO new RAM, CHR, overlay or zero-page**. Banks: 4 at **3,975/3,975**, 5 at **5,361/5,363**, 6 at 3,859/4,100, 62 and 63 unchanged; the bank 4 and 5 draws equal 026-B's measured request exactly (+77, +404). Gate **1,591/1,591 zero skips**, game regression **81/81**, engine Mesen **54 items / 3,658 checks / 0 failed** (attribution verified against the current ROM, not assumed), game Mesen **25 items / 2,484 checks / 0 failed**, water margin **109** with 1,308 writes and 0 outside vblank, determinism byte-identical. Controls: **twelve patches -- 7 discriminating, 3 unreachable with a MEASURED reason, 2 retired with a reason**. **FOUR PRE-EXISTING DEFECTS WERE FOUND BY MEASURING THE ENEMY SIDE AND NONE BY READING THE CODE**; the sigil placement is PROVEN at compile time (peak 5 on scanline 53) and confirmed independently at run time; and the reaction event is the weakest of the three presentation events, with a `RESONANCE` outcome message priced at ~25 bytes of bank 5 and NOT taken |
| **026-F-R1** | **the corrective delegation, complete. Celestina ROM `f10c1786e…`, engine ROM `9db2709a2…`, both reproducible byte-identically; `M2F6R1_REQUALIFICATION.md`, `M2F6R1_ARCHITECTURE_CONFIRMATION.md`, package `release-celestina-026fr1/`. The 026-F candidate `e9ec3411c…` and its package and evidence are PRESERVED.** (A) The reaction announces itself: `cb_outcome_msg` gained a `RESONANCE` arm tested BEFORE criticality, with the damage figure preserved after it. **THE TRIGGER IS `act_react_src`, NOT `AF_REACTION`** -- that flag is in `AF_PER_ENTRY`, so the top of every entry clears it and a MULTI-ENTRY action whose first entry reacted would announce nothing, which is exactly the group case the delegation asked for; `act_react_src` was allocated by M2-F.1 as "whose mark a reaction consumed", write-only until now, and is cleared at RETIREMENT (not commitment -- the reading hold publishes first). `break_reso_announce_per_entry.py` restores the obvious trigger and **fails the multi-entry oracle while passing both single-entry ones**. **IT COST NOTHING NET: `1 << n` WAS COMPUTED BY A `dex`/`asl`/`bne` LOOP IN FOUR PLACES** -- `reso_bit`, `hp_path`, `bt_enemy_bit` and `reso_claim` -- and collapsing them into eight bytes of `bt_bit` in bank 6, tabulating `reso_pack`'s round shift, and dropping the `abil_current` call the old `reso_claim` forced by clobbering Y paid for the whole arm. The message text lives in bank 6 too. (B) The playtest instructions OPEN with THE WARDEN; FOUR HARES is retained unchanged and §1 explains why it cannot demonstrate Resonance. **The in-battle formation gesture is `B` HELD + `SELECT`, not `B` + `A`** -- the first draft had the exploration selector. (C) Five architecture confirmations, each with its sentry test. (D) Gate **1,602/1,602 zero skips**, game **81/81**, engine Mesen **54 items / 3,658 checks / 0 failed**, game Mesen **25 / 2,484 / 0**, water margin **109** with 0 outside vblank, both ROMs deterministic, banks 4 **3,970** / 5 **5,363** / 6 **3,881**, **zero new RAM across all of 026**. Controls: **eleven patches, 8 discriminating, 3 unreachable with a measured reason** -- `M2F6_QUALIFICATION.md`'s "twelve" overstated it by counting two retired objectives that have no patch |
| **026-F-R2** | **the approved WREN substitution, complete. Celestina ROM `408adf25a…`, reproducible byte-identically; engine ROM `9db2709a2…` BYTE-IDENTICAL and therefore not requalified.** Headquarters approved Option 1 -- make the ice combination accessible rather than remove it -- so **WREN's BLAZE becomes FLURRY in the GAME TREE ONLY**; the engine demonstration's roster is untouched and `test_the_engine_demonstration_roster_is_untouched` asserts it, because the six fixture trees symlink the engine's battle set. **ZERO allocation**: party lists are fixed-width. Three combinations now ship -- fire (FLAME/BLAZE -> LUNGE), ice (FROST/SABLE -> FLURRY/WREN), dark (DRAIN -> SPORE, between two hares). **BOTH PARTY COMBINATIONS VERIFIED THROUGH AUTHENTIC CONTROLLER INPUT**, formation reached with the real `B` held + `SELECT` gesture and nothing injected: the ice run consumed the mark and its metadata, dealt 47, and rendered `RESONANCE   14`. Game regression **86/86**, game Mesen **25 items / 2,484 checks / 0 failed**, determinism IDENTICAL, engine battle suite **110/110**, host **759/759**. **THE STANDING CONTENT REQUIREMENT IS NOW A TEST**: every mark-bearing ability in playable content must have a follow-up carried by a DIFFERENT character and AFFORDABLE by them -- listed is not reachable, which is why BRIAR's unaffordable BLAZE does not count. `M2F6R1_REQUALIFICATION.md` §8 |
| **026-F-R2 / F6-UI-001** | **MAGIC and SKILL are distinct filtered menus, and UI06 found a real pre-existing engine defect. Celestina ROM `b47e7f4d…`, engine ROM `b7a06486…`, both reproducible byte-identically; `M2F6R1_REQUALIFICATION.md` §9, package `release-celestina-026fr2/`. The 026-F-R2 candidate `408adf25a…` and its package are PRESERVED.** `bt_sub_ability` indexed `bt_char_abil` with **no reference to `bt_cmd` at all**, so every character's whole list appeared under both commands. **THE CLASSIFICATION IS THE RESOURCE'S AND THE SPLIT HAPPENS AT BUILD TIME**: an ability's category is DERIVED from its authored `kind` -- physical is a SKILL, everything else MAGIC -- so no ability record was edited and no provisional assignment or balance parameter moved, which the delegation forbids doing merely to separate menus. The compiler emits `bt_char_abil_cat` (32 B) and `bt_char_cat_count` (8 B) into bank 6 and the runtime is an INDEX again. **A FILTERED WALK WAS WRITTEN FIRST AND MEASURED 68 BYTES AGAINST THE 25 THE INDEX COSTS**, in a bank at its ratified ceiling; three rounds of tightening left it 26 over, and moving the split into the compiler is what made the correction fit. Banks: 4 **3,968**/3,975 (SMALLER by 2), 5 **5,363** unchanged, 6 **3,921**/4,100; **39 bytes recovered first** from the dead `bt_cursor_pos` (33, no caller since 020-E) and `bt_mark_pos` (6, no caller since 026-C). **ZERO new RAM, zero-page, overlay, CHR or palette.** Gate tiers: game regression **86/86**, game Mesen **25 items / 2,484 checks / 0 failed**, engine Mesen **54 items / 3,658 checks / 0 failed**, engine battle **115/115**, host **767/767**, tool **64/64**, water margin **109** with 1,308 writes and 0 outside vblank, both ROMs deterministic. Three controls swept, **all three discriminating** |
| **026-G-R1** | **context-sensitive command visibility, and the first ceiling raised on a measured figure submitted BEFORE the work shipped. Celestina ROM `c87289d8…`, engine ROM `3177e65c…`, both reproducible byte-identically; `M2F6R1_REQUALIFICATION.md` §10, package `release-celestina-026gr1/`. The Executive-approved `b47e7f4d…` candidate is PRESERVED.** MAGIC is omitted when the acting character knows no magic and SKILL when it has no weapon skills, and the column is COMPACTED with no empty selectable row. **`bt_cmd` REMAINS THE COMMAND IDENTITY AND IS NEVER A FILTERED ROW** -- Headquarters ratified that explicitly, and it is what keeps the nine routines comparing it against `BT_CMD_*` correct without touching one of them; the row-index alternative was byte-neutral at the call sites (`lda abs` and `jsr abs` are both three bytes) and was rejected as nine fragile swaps for a cosmetic feature. The visibility is the RESOURCE's: four 8-byte blocks per character in bank 6, all DERIVED from `bt_char_cat_count`. **THE NEIGHBOUR TABLES ARE WHAT MADE THE CURSOR AFFORDABLE** -- a probe loop measured nine bytes of bank 4 per arm plus a twenty-byte predicate, in a bank that had seven. Banks: 4 **4,056/4,056** (ceiling RAISED from 3,975 by the measured 81), 5 **5,363** unchanged, 6 **4,049**/4,100; **zero new RAM, zero-page, overlay, CHR or palette**, and there was no dead code to fund it -- `bt_next_actor`'s retention is explicitly NOT reversed. **A STALE CHARACTER INDEX WAS FOUND AND CORRECTED**: both of `bt_cmd_block`'s guards reach the exit through a `bcs`, taken with C SET, so a shared `sec`/`rts` returned VALID for exactly the cases it rejects -- and the column is drawn from the DIRTY CHAIN a frame or more after the actor edge, so `act_actor` really is CB_EMPTY at the draw (character 1 rendered ATTACK, ITEM, FLEE, blank, FLEE, ATTACK with the cursor on TWO rows). Qualification: host **777/777**, tool **64/64**, engine battle **120/120**, engine Mesen **54 items / 3,665 checks / 0 failed** (attribution verified against the current ROM), game **88/88**, game Mesen **25 items / 2,491 checks / 0 failed**, water margin **109** with 0 outside vblank, both ROMs deterministic, control `cmdcursorrow` **DISCRIMINATING** |
| **M2-F.6** | **CLOSED. Executive acceptance 10/10 PASS, command-visibility revalidation 3/3 PASS, no outstanding blockers** -- assignment 026-H, `M2F6_CLOSURE.md`. **Integrated into `main` by FAST-FORWARD** (`main` verified an ancestor at integration time, 29 ahead / 0 behind, no merge commit manufactured), annotated local tag **`m2f6-complete`** at `81436ee`. Accepted Celestina ROM **`c87289d8914d1631db6268f9cd64c21c6cd6ffc3d1d2b166ca0051958751fbeb`** and engine ROM **`3177e65c…`**, **both reproduced byte-identically from a clean detached checkout of the TAG** -- verified, not assumed. Gate **1,630/1,630 zero skips, inventory reconciled**, game regression **88/88**, engine Mesen **54 items / 3,665 checks / 0 failed**, game Mesen **25 items / 2,491 checks / 0 failed**, water margin **109** with 0 outside vblank. **THE FIRST GATE RUN FAILED AT 1,628/1,630 AND THAT FAILURE IS RETAINED** (§4a): two DEFEND walks in `test_emulated_resolver` counted three DOWN presses, which lands on ITEM for a character with no skills -- **the complete gate found them and every targeted run was green**, which is why the closure separates the two. **RATIFIED CEILINGS: bank 4 4,056, bank 5 5,363, bank 6 4,100, bank 63 4,269, combat overlay 246 occupied with 42 protected**, bank 62 and permanent RAM unchanged, CHR reservation retained, no palette allocation. RAM **HELD**: committed 1,628 of 2,048, draw 105 of 124, surplus 13 intact, **zero new permanent RAM across the whole of 026**. Controls: **14 live patches, 3 unreachable with a MEASURED reason, 2 retired with a reason**, both mandatory anchor checks passing. **026-H WITHDREW THE UNUSED ACTION-LOCAL OVERLAY BYTE**: `act_mark_roll` at `cbv_base + 197` has one writer and zero readers, because 026-B's feasibility stored the mark roll and the shipped `reso_mark` consumes its draw immediately -- **not reclaimed** (removing it would shift every overlay field above it) and **not available** (the 246/42 ledger stands; reuse needs a fresh authorisation). **SIXTEEN retained limitations, every one accepted rather than outstanding.** `M2F7_HANDOFF.md` transfers knowledge and **authorises nothing** |
| **027-R2** | **The three blocking defects of the Executive's revalidation, corrected together. Celestina ROM `1eba67a9…`, engine ROM `40f8d272…`, both reproducible byte-identically; `M2F7R2_QUALIFICATION.md`, package `release-celestina-027r2/`. The 027 and 027-R1 candidates are PRESERVED.** **F7-UI-001: ONE MESSAGE SAID `NO TARGET` FOR EVERY PRE-COMMIT REFUSAL AND WAS SHOWN FOR EVERY REASON EXCEPT THAT ONE** -- `cb_reject_msg` has a single caller and that label is reached only by a SILENCED caster and an UNAFFORDABLE cost, because the genuine no-legal-target case is POST-commit and goes to READY under the no-refund policy. The reason is the ability's own `CK_*`, read again at the refusal, so MP, HP and limited charges are covered TOGETHER rather than rediscovered one at a time: SILENCED / NOT ENOUGH MP / NOT ENOUGH HP / NO USES LEFT, with the turn, the pool, the round, the RNG cursor and playback all measured unmoved. **F7-PRES-001: THE REACTION IS NOW IDENTICAL FOR LETHAL AND NONLETHAL HITS** -- permanence is suspended for the STRUCK set only (a first draft suspended it for every casualty and restored a creature that had already dissolved), so the creature blanks and RETURNS before anything takes it away. **F7-PRES-002: A ROW-INTERLEAVED DISSOLVE, AND THE PAINTER CHOSE THE SHAPE** -- each horizontal run is ONE queued command, which is what keeps a COLOSSUS affordable, so a per-cell dissolve would break the coalescer; selecting whole rows costs one compare and generalises to any creature height. Four stages of eight frames take rows by residue mod 4 in the order 0, 2, 1, 3; `BT_DEATH_FRAMES` is 32 because the stage is a SHIFT. **No palette is touched, so the neighbour hazard is unreachable by construction.** Measured from the battlefield's own tiles: present through playback, blank at 53, RESTORED at 65, dissolving from 73, absent from 97 -- and the final creature's dissolve ends at 100 with `VICTORY` at **101**. **THREE DEFECTS OF MY OWN ALONG THE WAY**: a scheduler-wide presentation hold stalled the round (a latch the scheduler cannot advance was holding the scheduler that advances it); the dissolve's countdown on the non-ANIM arm froze when the player acted; and **`waiting: rts` inserted before `store:` swallowed EVERY victory**, because `lda #CB_OUT_VICTORY` fell through into it -- the `bt_hp_emit` hazard again. Resources: bank 4 **4,323/4,323** (ceiling RAISED from 4,200 on the measured consolidated request, 5 bytes recovered first), bank 5 5,922/5,950, bank 6 4,102/4,200, **zero RAM, overlay, zero-page, CHR and palette**. Gate **1,664/1,664 zero skips**, host 787/787, engine Mesen **54 items / 3,669 checks / 0 failed**, game regression **91/91**, game Mesen **25 items / 2,489 checks / 0 failed**, water margin **109** with 0 outside vblank, both ROMs deterministic. **FOUR INHERITED ORACLES CARRIED 027-R1's PREMISE THAT A CASUALTY NEVER RETURNS -- THE PREMISE THAT WAS THE DEFECT** -- and are inverted, not relaxed: `assert_death_sequence` requires blank, RETURN, a partially dissolved frame and permanent absence, so an instant disappearance fails it. Nothing integrated, tagged or published |
| **027-R1** | **F7-PRES-001 corrected: a lethally struck enemy no longer vanishes before the attack that killed it. Celestina ROM `5e53fda7…`, engine ROM `8718cc09…`, both reproducible byte-identically; the 027 candidates `340c7a20…` and `f20fda04…` are PRESERVED.** The visible sequence is attack animation -> damage feedback -> disappearance -> next action or victory, **with NO ADDED DELAY**: the want became four terms -- permanence `D & q_which`, the reaction's hide window (which is what blanks a casualty, so removal and feedback are THE SAME EVENT), a catch-up for a death no reaction carries, and the unchanged attack cadence -- and the reaction's expiry narrows `q_which` to the casualties rather than clearing it. **A SECOND ROUTE WAS FOUND BY THE RENDERED-FRAME EVIDENCE**: `anm_timer` freezes when a reaction is RELEASED, so a frozen value in the hide window blanked the struck set during a later action's playback -- fourteen cells replaced at playback frame 3 with `anm_kind` 0 and a party member acting; the term is gated on the latch now. Bank 4 **4,197/4,200**, three bytes recovered to pay for the gate (`D | (D & q_which)` is `D`); **nothing else moved, no pacing or arithmetic constant touched**. Measured on rendered frames: present through playback (`bt_timer` 47 to 36), first absence at frame **50** with the animation ended and `anm_kind` 1. Evidence `EmulatedEnemyRemovalSequence` (four per-frame oracles incl. a group attack that kills some and leaves others) and `world-battle-anim`'s new ordering block with captures. `break_enemy_early_removal.py` is **DISCRIMINATING** and is the sharpest control here: with it applied **all eighteen per-cell oracles PASS** -- every cell holds the right tile in the right place, only the timing is wrong -- while the sequence oracle fails 2 of 13. Engine Mesen **54 items / 3,669 checks / 0 failed**, game regression **91/91**, game Mesen **25 / 2,489 / 0**, water margin **109** with 0 outside vblank, both ROMs deterministic |
| **M2-F.7** | **IMPLEMENTED AND TECHNICALLY QUALIFIED, pending Executive playtest.** Functional battle outcomes -- assignment 027 and the 027-B architectural disposition. **Celestina ROM `340c7a20…`, engine ROM `f20fda04…`, both reproducible byte-identically.** `M2F7_QUALIFICATION.md`, package `release-celestina-027/`. **THE BANK 5 ENTRY HYPOTHESIS WAS DISPROVEN BEFORE ANYTHING MOVED**: `tools/trace_defeat.py` showed bank 5 executing 35-174 instructions EVERY frame throughout, so combat execution never stops -- the defeat was published at trace frame 95 at scheduler stage 5 (ST_ACTIVE), which is why the per-frame `sched_only` hook is the one that fires and why the `do_init`/`do_select` hooks were implemented, measured unreachable and REMOVED. Victory, defeat and escape, with **defeat taking precedence where both sides are exhausted**; the approved escape formula with signed arithmetic and a single RNG draw, read AFTER the resource-defined restriction so a forbidden escape consumes none; defeated-enemy removal where **THE FINAL DAMAGE REACTION IS THE DISAPPEARANCE**, at zero new RAM and no attribute write; resource-defined experience summed exactly once; and persistent HP/MP/Poison/Blind write-back on victory and escape, **nothing at all on defeat**. Resources: bank 4 **4,158**/4,200, bank 5 **5,834**/5,950, bank 6 **4,098**/4,200, overlay **248**/248 with 40 protected, banks 62/63 and permanent RAM UNCHANGED -- **zero new `.res`**, the two overlay bytes being `cb_reward_lo`/`cb_reward_hi`. **Twenty-nine bytes were recovered rather than the request reopened.** Gate **1,649/1,649 zero skips**, host 787/787, tool 64/64, engine Mesen **54 items / 3,664 checks / 0 failed**, game regression **91/91**, game Mesen **25 items / 2,489 checks / 0 failed**, water margin **109** with 1,308 writes and 0 outside vblank, both ROMs deterministic, controls **2 discriminating + 1 unreachable with a measured reason**. **THREE DEFECTS AND SEVEN EXPIRED PREMISES, AND THE COMPLETE GATE FOUND THE WORST OF THEM**: `bt_enemy_want` treated the defeated, struck and attacking sets as ALTERNATIVES, so one casualty suppressed every later attack pulse (0 absences where three are approved) and a struck survivor was never restored -- invisible to every state oracle; the defeat announcement reused `DEFEATED`, which 023-D.1a already emits on that row for a struck target, so the oracle would have passed on a build that never announced; **and renaming it to `PARTY DOWN` exposed that A DEFEAT WAS NEVER ANNOUNCED AT ALL** -- `cb_conclude`'s `beq done` skipped the announcement and the reading hold along with the write-back, leaving the `a_defeat` arm dead code while every other assertion passed |
| **BPI-002** | **IMPLEMENTED AND TECHNICALLY QUALIFIED, pending Executive playtest.** Differentiated combat presentation -- work packages A through E. **Celestina ROM `070b2434…`, engine ROM `3fd098ec…`**, both reproducible byte-identically. `BPI002_REPORT.md`, package `release-celestina-bpi002/`, evidence `evidence/bpi002/`. `src/world/battle_fx.s` is in `WORLD_OWN` and **`make fx-feasibility` is RETIRED** -- it would link the module twice. **THREE SHAPES IN NINE SPRITE TILES serve all TEN presentation families**, selected by an index chain the asset compiler emits from metadata the content already authors: `bt_abil_family` is DERIVED from each ability's `kind`, `element`, `target` and `hits`, so **no ability record was edited and no balance parameter moved**. What makes a family recognisable is mostly free and none of it is pixels -- the cell LAYOUT is bank 6 data, the FLIP is an OAM bit derived from the cell index (so four copies of one QUADRANT tile form a radial burst), and the PALETTE is a per-sprite attribute, which is **BPI05**: fire red, ice blue, dark olive, neutral green, from an eight-byte element table that `bt_draw_marks` reads too. The three Resonance sigils were redrawn with their mass in **colour 1** so the palette can recolour them, with three distinct silhouettes -- teardrop flame, six-point star, **open crescent**. Resources: bank 4 **4,583/4,584**, bank 5 **5,936/5,950**, bank 6 **4,222/4,226**, **zero new RAM, zero-page, overlay, CHR reservation or palette**. Gate: **1,702/1,704 COMPOSED** -- the complete gate found two expired premises and nine targeted suites passed on them, both RETAINED (`BPI002_REPORT.md` §8.2), both ROMs byte-identical after the correction because one is a test and the other a prose field. Host **804/804**, `EmulatedActionEffects` 7/7, `HostBattleEffects` 17/17, new Mesen item `world-battle-fx` **11 checks / 0 failed** on BOTH ROMs, **3 controls all discriminating**, game regression **91/91**, game Mesen **26 items / 2,500 checks / 0 failed**. **FOUR DEFECTS AND A PALETTE LIMIT, AND NOT ONE FOUND BY READING THE CODE** -- see the lessons below. The limit is the SWEEP's contrast over a yellow creature: its mass must be colour 2 because a physical strike has no element, and colour 2 is `$27` in all four palettes, so the alternatives are a bigger slash or a palette spent on physical strikes -- both Executive decisions, stated in the package rather than pre-empted |
| M2-F.8 and later | **not authorised.** Differentiated ability animations, improved Resonance marker artwork, distinct reaction effects and victory presentation are BPI-002; every numerical balance parameter, the Resonance bonus reassessment and the expanded combination library are combat balancing; the historical M2-F.2 control, the enemy group-target restriction and end-to-end combat qualification are M2-F.8. **M2-F.7 is complete; full game-over, checkpoint restoration and defeat penalties remain deferred to M3, as do XP accumulation, levelling and inventory. Do not commence M2-F.8 until its engineering delegation is issued** |
| M2-F.6 and later | **not authorised.** No initiative, RNG algorithm, turn lifecycle, damage, status processing or Resonance mechanics. The visual damage reaction is deferred here with `bt_ehit` retained. `M2F_HANDOFF.md` transfers knowledge and **authorises nothing** — §7.4 lists what still needs Headquarters authorisation, including **every numerical balance parameter**, **Resonance mark storage**, **any further permanent RAM draw against the 19-byte remaining headroom**, **far-call nesting** and **simultaneous text rendering and world streaming**. RES and LCK are no longer on that list: 022-C §8 authorised the eight bytes and M2-F.1 drew them |
| **M1-F** | complete, accepted — assignment 015-A. All six gaps closed with **test-only** work: the production ROM is byte-identical at `2e14dbc3…`. Two isolated test builds (`make axis-fixture`, `make capacity-fixture`) from resource trees under `tests/fixtures/`. `M1F_ASSESSMENT.md`, `M1_COVERAGE.md`, `M1_RESOURCE_LEDGER.md`, `M2_READINESS.md`, `ENGINE_OVERVIEW.md`, `MAP_CONTRACT.md` |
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

**`maplib.attr_quadrant` IS THE ONE RING-TO-ATTRIBUTE-QUADRANT MAPPING, AND
`displayed_palette_mismatches` IN `test_emulated_world.py` IS THE ONE
DISPLAYED-PALETTE ORACLE.** The oracle body had already been copied once —
`EmulatedWorldAttributePalettes.check_displayed` into
`EmulatedClampedCameraPalettes._bad` — and M1-F wanted a third; the quadrant
arithmetic inside it then got copied a fourth time into a measurement tool,
and `HostPaletteOracleSingleSource` **caught that within an hour**. The oracle
decides whether a palette defect is seen at all, so a second copy is the one
place a wrong answer would be invisible. The quadrant mapping lives in
`tools/maplib.py` because measurement tools need it and `tests/` is not
importable from `tools/`.

**`WR.load()`'s THIRD VALUE IS A SET OF WALKABLE METATILE *NAMES*, NOT A
GRID.** `WR.grid_of(m, walkable)` turns one map into the set of `(x, y)` the
player can stand on. `_navigate` and `_tile_path` want the name set; a
neighbour lookup wants the grid.

**ARRIVE FACING A NON-SOLID NPC; DO NOT BUMP INTO IT.** Bumping works for a
SOLID NPC — `player_try_step` assigns `player_dir` before any check, so a
refused step turns the player — but a non-solid NPC refuses nothing, the step
succeeds, and the player ends up standing ON it and targeting the tile beyond.
Route to the tile one further back and take a single step inward.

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

**AN EXHAUSTIVE ORACLE CAN QUALIFY A TRANSCRIPTION INSTEAD OF THE ROUTINE.**
`sampler_exhaustive.py`'s 12,032-of-12,032 result tested `range_decide` and
`reduce_a` in `sampler_e1e.s` — a parallel implementation of the acceptance
decision and the modulo ladder, written so the raw byte could be controlled,
whose own header says "the same … logic the scheduler would use". **The
scheduler calls `range_reject` and `reduce` in `rng_candidates.s`.** A biased
modulo injected into the REAL mapper passed every oracle: the exhaustive test
examines different code, and the scheduler-level tests check the cursor, the
counts and the order's internal consistency, never the roll VALUE. The fix was
to remove the reason the copy existed — stub the generator so the real routine
can be fed a chosen byte — giving **11,520 pairs, 0 wrong** on the shipping
code. **Fourth second-copy defect here**, after the palette oracle, `tile_path`
and `bench_labels`. When a routine is hard to test because it calls something,
stub the something; do not transcribe the routine.

**A CONTROL THAT DOES NOT FIRE IS A RESULT ABOUT REACHABILITY — BUT ONLY ONCE
THE REASON IS MEASURED.** Three M2-F.2 objectives' defects changed nothing
observable, and "the oracles are weak" would have been the wrong conclusion in
all three: the already-acted check is unreachable because the selection cursor
is monotonic (**200 `schedulable` calls, 0 with ACTED set**), the revived check
because no mechanic sets the bit (**0 frames, and an injected bit is correctly
skipped**), and the duplicate-consumption check because clearing `act_actor`
rejects a duplicate before it is reached. Each is defence in depth or a
deferred producer, not a missing test — and **two other objectives failed to
fire for the opposite reason**: one patch bypassed a check that the next check
masked (an absent slot has LIVE *and* ALIVE clear, so they are not
independent), and one targeted a path **no fixture reached at all**, because
with every slot eligible `do_select`'s skip arm never executes. Before
believing an oracle is at fault, check whether the patch changed behaviour and
whether anything drives the path.

**A FRAME TOTAL ABOVE 29,781 IS THE STRADDLING INSTRUCTION, NOT A MISSED
DEADLINE.** Charging every cycle of an instruction to the frame it STARTED in
pushes 118 of 600 frames a few cycles past the nominal length — largest
overshoot **5 cycles**. Comparing the total against 29,781 reported missed
deadlines on a build that missed none. **`missed_count` is the engine's own
oracle**; use it. And in complete-frame accounting the main-loop bucket
contains `wait_frame`'s idle spin, so a ~29,780 total means only that the frame
happened.

**`pad1_new` ALREADY IS THE EDGE SET, AND `Y` ALREADY SURVIVES `far_call`.**
Two prototype mechanisms evaporated at integration: `input_poll` computes
`pad1 & ~pad1_prev` every frame in the NMI, so a battle input policy needs no
edge arithmetic and no "the discard must consume the edge" rule — a held button
produces exactly one edge frame whatever the phase. And because Y survives the
trampoline, a parameterised bank entry costs the FIXED BANK NOTHING: read the
service selector in the switchable bank. That alone is why M2-F.2's dispatch
measured **+15 against a planning estimate of +20 with zero margin**. Check
what the engine already provides before building it in a prototype.

**A BARE `cpu.pc = <switchable-bank address>` EXECUTES WHATEVER THE WINDOW
HOLDS.** Every switchable bank is linked at `$8000` (invariant 11), so a
measurement tool that jumps straight to a bank-5 routine while window A holds
the resource bank runs resource data — measured, `undocumented opcode $FF at
$8496`. Drive it through `far_call` the way the engine does; the trampoline
maps the bank first, which is the entire point of the convention.

**AN ANONYMOUS LABEL IS FILE-SCOPED, NOT `.proc`-SCOPED, AND A DISPATCHER WITH
ONE MORE `bne :+` THAN `:` LABELS ASSEMBLES CLEANLY AND JUMPS INTO ANOTHER
ROUTINE.** `:+` resolves to the next `:` **anywhere later in the file**, so a
chain of `cmp` / `bne :+` / `jmp` that runs out of labels does not fail to
assemble — it branches into whatever proc defines the next one. Measured in
the M2-F.2 scheduler prototype: the stage-3 arm of a four-way dispatch landed
inside `do_init`, every stage-3 invocation silently restarted the round, no
actor was ever published, and the machine cycled
INIT → ROLL → SORT → SELECT → ROLL forever — **40 invocations, 0 reaching
ACTIVE**, with no diagnostic from ca65. **Engineering convention for scheduler
and dispatch work: a multi-way dispatch uses NAMED labels, one per arm.**
CLAUDE.md §3 already prefers named labels for anything a reader follows across
more than a few lines; this is the case where the *assembler* cannot follow it
either. `tools/break_sched_anonymous_label.py` is the control and it is
discriminating. The companion hazard is in the same prototype: a RAM-linked
test build has **one segment**, so ld65 has no boundary to check and nothing
but arithmetic keeps state stand-ins off the code image — the stand-ins sat at
`$0600`, the image reached `$0615`, and execution ran off the end of a routine
into them.

**`water_tick` MUST BE CALLED IMMEDIATELY AFTER `jsr wait_frame`, AND ONE LINE
EARLIER IS A WHOLE FRAME EARLIER.** The position above `wait_frame` is the
*end* of the previous iteration's work, i.e. mid-visible-frame: the MMC3 R0
write landed at frame cycle 3,700–19,200 and would tear the screen. Measured,
not reasoned — reading the code did not catch it. `wait_frame` returns **inside
vblank in 104 of 104 samples with 337–984 cycles left**, and the bank-data
write is observed **25 of 25 inside vblank with 883–900 cycles of margin**.
**THE MARGIN IS A CLIFF AND IT IS NOW 109 CYCLES, 111 BEFORE M2-D.** Two corrections got it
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

**NO AUTHORED MAP SCROLLS ON ONE AXIS ONLY, AND M1-F QUALIFIED THAT ON TWO
ISOLATED TEST BUILDS RATHER THAN BY CHANGING THE GAME.** All six authored maps
are 16×15 non-scrolling or scroll on both axes, and
`HostProductionMapAxisPremise` fails if one ever becomes single-axis — which
is the signal that the fixtures' coverage has become production coverage.
`tests/fixtures/axis-world` holds **corridor 32×15** (`cam_max` 256,0) and
**shaft 16×30** (`cam_max` 0,240); `make axis-fixture` compiles them with
their own resource root, artifact name, generated directory and object
directory. **Merely making a fixture unreachable through gameplay is not
enough** — 015-A §2 — so nothing a fixture build produces can reach
`build/jrpg-engine-demo.*`. The shared tileset, tile sheet and sprite set are
**symlinks**, so a fixture cannot drift onto artwork the engine does not ship.
Both fixtures' transitions arrive at a clamped camera, one per axis.

**`stream_row` HAS NO OUT-OF-MAP GUARD, THE HAZARD IS REACHABLE, AND THE
CONSEQUENCE IS NOT.** Measured on the shaft fixture: at the vertical clamp
`stream_row` requests world tile row **60 of a 60-row map**, once, for all
sixteen quadrant columns, and stages the answer into **physical row 0** —
which is NOT on screen there (the viewport shows tile rows 30-59) and which
the northward traverse rewrites before it becomes visible. **0 displayed
mismatches at the clamp and at every camera position on the way back.**
`tools/measure_row_clamp_hazard.py`, evidence in `evidence/m1f-row-clamp/`.
015-A §3 forbids a speculative vertical-streaming correction and this is the
evidence for obeying it rather than an assumption; **a map whose geometry put
that physical row on screen at its own vertical clamp would need this
re-measured.**

**A CONTROL WHOSE EFFECT IS INVISIBLE PROVES NOTHING ABOUT AN ORACLE.**
`break_row_clamp.py`'s first version forced the blank palette only at
`cam_y == cam_max_y`, reasoning that it reproduced the clamp case — and the
vertical fixture **passed all eight tests with it applied**, for the reason
above. It is now unconditional on the row-streaming path, where what it
establishes is the axis asymmetry: it fails the shaft and **cannot** affect
the corridor, which is fifteen metatiles tall and never streams a row.

**THE OVERWORLD'S X CLAMPS DISCRIMINATE A STALE BLANK PALETTE AND ITS Y
CLAMPS DO NOT.** At `cam_x = 256` the leftmost visible metatile column is 16,
the river, palette 1; at `cam_x = 0` the rightmost is 15, also the river. But
at `cam_y = 0` the bottom-most visible metatile row is **14** and at
`cam_y = 240` the topmost is **15** — both the bridge, uniform palette 0
across the whole width, which is the same value an out-of-map lookup leaves.
So `EmulatedOverworldClampCoverage`'s vertical states are **coverage of those
camera positions, not a discriminating oracle for them**, and it asserts BOTH
halves so neither can quietly stop being true. **Do not fix this by requiring
production maps to use particular palettes** — 015-A §7; artists may
legitimately author palette-0 terrain. The discriminating vertical case is the
shaft fixture's, which is water off its walkable spine.

**THE SUPPORTED MAP CONTRACT IS SETTLED AND IT IS `MAP_CONTRACT.md`: 16×15
MINIMUM, 255 WIDE AND 128 TALL MAXIMUM, 8,000 ENCODED BYTES BINDING.**
M1-F closed the three things that were wrong about it.

**THE HEIGHT CAP IS 128 AND THE RUNTIME DECIDES IT, NOT THE FORMAT.** Six
map-row lookups — `world_render_row`, `player_terrain_at`, `column_metatile`,
`row_metatile`, `world_palette_at` and `stream_prepare_scene`'s row walk —
compute the row-pointer offset as `lda <row>` / `asl a` / `tay` and then
`lda (ptr), y`. The shift is on the 8-bit accumulator **with the carry
discarded** and `(ptr),y` reaches 256 bytes, so exactly **128 two-byte entries
are addressable and row 128 would alias row 0**. Each site bounds-checks
against `map_height` FIRST, which rejects rows past the end of the map and
does nothing about aliasing — a 200-row map would have rendered and collided
rows 128-199 as rows 0-71. The compiler now refuses 129.
`HostSupportedMapDimensions.test_every_row_lookup_still_uses_an_eight_bit_offset`
pins the cap to that reasoning IN THE SOURCE: widen the lookups and it fails,
which is the signal the cap can be raised. **Do not redesign row addressing to
reach the format maximum** — the encoded budget binds at about 7,900 metatiles
long before the row count does.

**THE MINIMUM IS 16×15 AND SUB-VIEWPORT MAPS ARE REJECTED, NOT SUPPORTED.**
`camera_limits` floors `cam_max` at 0, so a smaller map's viewport extends
past the edge and the renderer fills the remainder from `column_metatile`'s
blank path. **No runtime padding, centering or sub-viewport rendering exists
or is authorised.**

**THE DIMENSION CAPS ARE NOT REACHABLE TOGETHER.** 255×128 is 32,640
metatiles and 32,919 encoded bytes, four times the budget. The largest square
that fits is 88×88 and the largest full-width map is 255×31. The largest
authored and qualified map is 64×60 = 3,976 bytes; the largest qualified at
all is the **test-only** 60×128 capacity fixture at 7,959.

**THERE ARE TWO SIZE LIMITS AND THEY HAVE DIFFERENT DIAGNOSTICS.** Per map,
8,000 bytes. **Aggregate, 8,192 — the PRG bank — and that check did not exist
before M1-F**: maps each inside the per-map budget can overflow the bank
between them, and the failure would have been an `ld65` segment message naming
a segment. `validate_map_bank` names the maps largest-first and says it is the
TOTAL that does not fit. **`map_encoded_bytes` is the ONE definition of a
map's size** and it counts NPC records, which the old budget check did not;
the authored set accounts to 6,351 bytes and `ld65` laid out `RESMAP` at
0x18CF = 6,351, exactly.

**A SCENE LOAD INSTALLS PALETTES THROUGH `fade_colour`, SO THE BRIGHTNESS
STATE AT THE MOMENT OF THE LOAD DECIDES WHAT IS INSTALLED -- AND CLEARING
`fade_level` AFTERWARDS DOES NOT REWRITE THE PPU.** This shipped a black
screen past a passing M2-D qualification. `main_loop`'s DIRECT-load path
cleared `fade_level` AFTER `load_scene`; the battle exit fades out and leaves
it at maximum, so the returned exploration palettes were written **all
`$0F`**. Measured on `8f781b9`: `load_scene` entered at level 4, both palette
loaders ran at 4, and `ppu_mask` was 28 with 24 live sprites over a correct
nametable. **Every logical return assertion passed and the screenshot was
256x240 of ONE colour.**

> **If a scene load takes the no-fade path, the brightness state must already
> be full brightness when the scene's palettes are installed.**

A WALKED transition is the opposite and is unchanged: it fades out, loads
dark deliberately, and fades in. **The fix belongs in the direct-load path,
not in the battle** -- the battle exit is merely the only thing that reaches
it today.

**AND `ppu_mask != 0` IS NOT AN ORACLE FOR "THE SCREEN SHOWS SOMETHING".**
Rendering was enabled throughout. The qualification checked phase,
`demo_redraw`, rendering, map, position, facing, suppression, CHR, mapper
window, render mask and live sprites -- and nothing about the framebuffer.
A visual claim needs a visual oracle: distinct colours in the frame (an
all-black one has exactly ONE), the PPU palette compared byte-for-byte
against a pre-captured reference, and agreement with a frame captured before
the transition so it is the same SCENE and not merely non-black.

**`fade_in` AND `fade_out` BOTH APPLY THE LOADED MAP'S PALETTES, SO NEITHER
CAN FADE ANY OTHER KIND OF SCENE.** `fade_apply` reads `world_palettes` and
`player_sprite_palette`; calling `fade_in` after composing the M2-D battle
scene replaced **every** battle palette with the overworld's — the background
palette came back **byte-identical to exploration's** and the interface text
rendered orange instead of white. The composition was right and the colours
were the previous scene's. **The RAMP is shared and the SOURCE is not:**
`fade_seq` is now `.global` and `battle_fade_in` walks that very table, far
calling `bt_fade_apply`, which re-applies the battle's own palettes through
`fade_colour` and `stream_queue_bytes` (60 of the 84-byte budget per step) and
borrows `fade_buf` — safe, because exploration's fade cannot run while a
battle does. **A second copy of the approved ramp is what
`HostApprovedFadeRamp` exists to prevent.**

**`ppu_render_on` TAKES THE MASK IN A, AND FALLING INTO IT IS FORCED BLANK BY
ANOTHER NAME.** The M2-D scene composed perfectly — right tiles, right text,
right sprites — and stayed black at fade level 0, which reads as a fade bug
rather than a missing argument. The battle scene passes
`BG_ON | SPR_ON | SPR_LEFT | BG_LEFT`, and the `BG_LEFT` difference from
exploration is deliberate: exploration masks the leftmost eight background
pixels for the M1-C seam and the battle scene has no seam.

**`wtext_cursor` STORES ITS ROW IN `cnt0` AND `wtext_dec` ITS DIGIT COUNT IN
`cnt1`, SO NEITHER CAN HOLD A LOOP COUNTER ACROSS A TEXT CALL.** A battle
text loop that kept its index in `cnt0` never reached its terminating compare
and `bt_load` hung — black screen, no sprites, and nothing in the code
reading wrong. **`tmp7` is the one scratch byte `wtext` does not touch**;
`tmp0`/`tmp1` are the LIVE CURSOR between `wtext_cursor` and `wtext_write`,
and borrowing them wrote a party member's name nowhere at all.

**`WTEXT_MAX` = 16 BOUNDS A FILL TOO, AND ROW 30 IS THE ATTRIBUTE TABLE.**
`wtext_clear` goes through the same `wtext_check`, so a 30-tile clear is
REFUSED and the line never clears — clear in spans of ≤ 16. Nine of M2-D's
ten first-draft messages were over 16 and silently refused; the only symptom
is `wtext_bad`. And a panel of four members at two rows each from row 22
needs row 30, which `wtext_check` refuses as a caller bug: the nametable has
**30 tile rows, 0–29**.

**AN NPC's POSITION IS NOT PRESERVED ACROSS A BATTLE, AND THAT IS THE
ARRIVAL PATH WORKING.** M2-D's return replays the live player position
through the EXISTING `entry_*` record, so `player_init` places the player,
`camera_init` DERIVES the camera and `player_init` ARMS `trans_sup_*` — all
at **zero new RAM**. The cost is that the returning `load_scene` reloads the
map and re-instantiates every NPC at its authored tile, exactly as a
transition does. Documented, asserted by a test, and **not** to be "fixed"
by storing per-NPC state.

**A PACER OSCILLATES, SO ONE SAMPLE CANNOT TELL "IT MOVED" FROM "IT IS
BACK".** A test that sampled an NPC's tile once after 240 frames found it
home again and reported that nothing had moved. Sample until a difference is
observed.

**A FRAME BOUNDARY CAN FALL INSIDE A PER-FRAME FAR CALL.** Window A
legitimately reads the battle bank at an arbitrary sample during a battle;
what must hold is that it is only ever the resource bank or the battle bank,
and the resource bank once the scene is over. A test asserting the resource
bank at every frame boundary read 4 and blamed `far_call`.

**R0 IS THE ANIMATED WATER BANK AND CANNOT BE "RESTORED" TO A REMEMBERED
VALUE.** After a battle it must be one of the banks the ASSET COMPILER
approved, not equal to whatever it held before — a byte-for-byte comparison
reported a drift of 8 → 10 that was correct behaviour.

**AN ATTRIBUTE BYTE COVERS 32×32 PIXELS AND SELECTS A PALETTE INDEPENDENTLY
FOR EACH OF ITS FOUR 16×16 QUADRANTS, SO A BOUNDARY MAY BE ANY EVEN TILE ROW
OR COLUMN.** The two are different-sized regions and conflating them is the
M1-A erratum again. **THE FIXED BANDS ARE GONE** — 020-C §5: the asset
compiler used to say "palette 1 below tile row 12, else 2", which is stricter
than the hardware and is what pinned the battlefield's horizon under the
party's feet. The palette layout now comes from the authored grid, quadrant by
quadrant, with `bt_quadrants` the one definition the validator and the
attribute emitter share; `validate_battle` names the offending quadrant, and
refuses an odd-positioned or odd-sized enemy, or one whose palette disagrees
with any quadrant it covers in ANY environment. A composited formation then
needs **no attribute patch at all**, and `EmulatedBattleComposition`
re-derives all 64 attribute bytes **from the `.battlefield` text** because the
compiler could be right and the emitter wrong. The horizon is at tile row 6.

**ENEMIES ARE BACKGROUND TILES, AND THE SPRITE BUDGET IS WHY.** Four 16×24
party members cost 24 of the 64 hardware sprites; four enemies as sprites
would cost 24 more before a single indicator. A background enemy also has no
size limit, which is what makes a four-tile-square boss possible. **The party's vertical
stagger is load-bearing**: 28 pixels apart against a 24-pixel sprite means no
two members share a scanline, so the party contributes at most 2 sprites to
any line of the hardware's 8 — `validate_battle` enforces the stagger at
compile time.

**THE 512-BYTE RESERVATION IS NOW BEING SPENT, AND "AT LEAST 512 BYTES STAY
UNALLOCATED" IS NO LONGER THE INVARIANT.** Every allocation through M2-B came
out of the **surplus above** the reservation — M2-A took 4 of 35, M2-B took 18
of the remaining 31, and the reservation itself stayed whole. **M2-C is the
first authorised draw on the reservation: 81 bytes of the 124 assignment 019
§3 approved**, and M2-D drew **16 more** — leaving free RAM **428**,
remaining reservation **415**, cumulative draw **97 of 124** with **27 left**,
and the unreserved surplus **13, untouched**. **THE SURPLUS IS A FLOOR, NOT A
POOL**: §3 states it is 13 bytes at the baseline AND at the maximum
authorised allocation, so every byte above it is a reservation draw. M2-D's
proposal described 16 as "13 from the surplus and 3 from the reservation" and
that was wrong — decision record 0005 §1 carries the amendment, and
`resource_report.py` caught it by printing 415 where the proposal predicted
418. So `resource_report.py` and
`test_internal_ram_still_has_documented_headroom` now assert **two** things,
both stricter than the old one: **the draw must stay inside its
authorisation** and **the surplus must not be touched at all**. A flat
`free >= 512` would report an authorised allocation as VIOLATED, and a reader
who sees that once stops believing the line. **43 of the 124 are deliberately
NOT taken** — §3 forbids allocating speculative inventory buffers, quest flags
or battle working memory merely because the ceiling permits it.

**`party_count` IS A ROUTINE, NOT A VARIABLE, AND THAT IS THE `ent_count`
LESSON APPLIED.** A stored population count lets a prefix bound skip every
occupied slot above a hole; deriving it makes that unrepresentable. **Nothing
may iterate on its result either** — a party of two can occupy slots 0 and 3.
And **nothing derived is stored**: the *effective* combat statistic (base plus
equipment) is the obvious cache and is deliberately absent because §4 forbids
finalizing equipment effects, so there is no formula to cache; the name and
sprite are read from the ROM tables through `pty_id` rather than copied. Host
tests forbid `pty_sprite`, `pty_name`, `pty_count` and `pty_effective*`.

**PARTY FIELD ACCESS HAS ONE VALIDATION SITE AND THE ADJACENT-FIELD HAZARD IS
WHY.** The arrays are `PTY_MAX` bytes each and consecutive, so
`sta pty_hp_lo, x` with X = 4 writes the first byte of `pty_hp_hi` — a
different field of the same member, **no fault, plausible result**. Same class
as 018-A's folded column. `pty_resolve` is the only place a member index or
field id is checked, `PF_ID`'s **value** is checked too because the engine
dereferences it (`chardef_name`, `chardef_sprite` — the `ent_def` hazard
again), and **the two halves of a 16-bit field must be adjacent, low first**,
because `party_get` reaches the high byte at `base + PTY_MAX`. `ram_world.s`
**asserts** that adjacency; separate a pair and every value still looks
plausible.

**A GENERATED INCLUDE WITH NO `.segment` LANDS IN `CODE`.** `world_party.inc`
is included at the top of `party.s`, before its first `.segment`, so its
`.byte` tables went into the **fixed code segment** — measured, **86 bytes**.
It now wraps them in `.pushseg` / `.segment "WORLDRO2"` / `.popseg`, with the
**constants deliberately outside the push** because ca65 is one-pass for
immediate operands and `PTY_CHAR_COUNT` must exist before `party_add`'s
`cmp #PTY_CHAR_COUNT` is assembled.

**A NEW RESOURCE DIRECTORY NEEDS A SYMLINK IN EVERY FIXTURE TREE.** Adding
`characters/` to the resource root broke `make axis-fixture` and
`make capacity-fixture` immediately — "found 0 rosters". Both fixture trees
now symlink the shipped roster, for the reason their tilesets do: a fixture
must not drift onto content the engine does not ship.

**THE STACK PAGE IS NOT "UNRELATED MEMORY".** A memory-isolation oracle over
`$0000-$07FF` reported a *refused* `party_put` as writing five bytes at
`$01F9-$01FD` — the test's own call mechanism and the routine's own `jsr`.
`$0100-$01FF` is scratch by definition; exclude it and measure depth
separately.

**"IT SURVIVED SIX TRANSITIONS" PASSES JUST AS WELL IF NO TRANSITION
HAPPENED.** The seventh vacuous shape found here. Both the emulated
persistence test and the `world-party` Mesen item collect `demo_map` on every
round and assert at least two distinct maps were visited — measured, 6
distinct maps across 6 selector presses.

**A COORDINATE FOLDED INTO AN ADDRESS CANNOT BE VALIDATED AFTERWARDS, AND
`and #31` IS NOT A BOUNDS CHECK.** `wtext_cursor` computes
`$2000 + row * 32 + column`; after that addition the row and column are one
number. M2-B recovered the column in `wtext_check` with `tmp1 & 31`, which is
only correct for a column already in range — **column 32 IS column 0 of
row + 1**, and at row 29 that is **`$23C0`, the attribute table**. Measured on
`b8e8ece`: accepted, uncounted, **8 attribute bytes changed by one
`wtext_clear` and 15 by a 16-character write**. The bound now lives in
`wtext_cursor`, **before its first `sta tmp1`**, with an invalid-cursor
sentinel of `$FF` in **`cnt0`** — the byte `wtext_check` already range-checks —
so all five emitters refuse through the existing path at **zero new RAM**.
`tmp0`/`tmp1` are deliberately NOT poisoned, so a bad cursor cannot break a
later good one. **A 951-test gate missed this**: the row and wrap bounds were
correct and every bounds test exercised those, and the consequence is only
reachable at one row in thirty. **And column 255 at length 8 was refused for
the WRONG reason** — `$9F & 31` is 31 and 31 + 8 passes 32, so the wrap check
caught it incidentally; a test at length 8 would have reported the bound as
working. Use length 1. `M2BA_REPORT.md`, `TEXT_RENDERING.md` §5.1.

**A QUEUED FILL COSTS FIVE, NOT SIX, FOR THE SAME REASON A BYTE RUN COSTS
PAYLOAD PLUS FOUR.** `queue_write_fill` writes count, flags, address high,
address low and value and advances `ppubuf_len` by **5**; its sixth byte is
the terminator, past `ppubuf_len` and overwritten by the next command.
`wtext_clear` charged 6 and so refused a clear at `ppubuf_len` = 79 that the
84-byte budget takes exactly. `Q_FILL_BYTES = Q_CMD_HEADER + 1` is now the one
definition and **both sides of the boundary are pinned** — accepted at 79,
refused at 80 — because pinning only the accepting side is satisfied by a
check with no budget at all. **`queue_write_fill`'s own `adc #6` is a
different test**: a 256-byte overflow guard that trips at 250, shared with the
diagnostic ROM, deliberately untouched. **`src/world/stream.s:266` still says
"six queue bytes" of a byte-run command**; it is prose, nothing computes from
it, and correcting it would mean editing production streaming code.

**THE PRODUCTION TEXT RENDERER IS QUALIFIED FOR NON-STREAMING INTERFACE
SCENES, AND QUEUE CAPACITY IS NOT TIMING SAFETY.** 018-A §4. The
20-plus-48-of-84 arithmetic is about **VRAM bytes only**: the binding
constraint is the **main thread's frame**, the worst row-streaming frame
already uses ~87% of the measured idle slack, a 16-character write costs
**1,220 cycles**, and **nothing has measured the two in one frame**. The
4,500-cycle reservation inside the 4,644-cycle idle leaves **144 cycles**
unreserved, far less than one update. **Simultaneous production text rendering
and world streaming is NOT authorised** until that combined workload is
measured with complete-frame accounting — and what is missing is a
measurement, not an optimization. `TEXT_RENDERING.md` §5a.

**THE PRODUCTION TEXT RENDERER IS `wtext.s`, NOT `text.s`, AND THE QUEUE IS
WHY.** `src/runtime/text.s` calls `queue_write_bytes` directly — enforcing
only the 256-byte queue size, not `Q_BUDGET_WORLD` — and `text_emit`
**discards the carry**, so a full queue silently drops the text. `wtext.s`
goes through `stream_queue_bytes` and **returns the refusal to the caller**,
counting it in `wtext_refused` (queue pressure, retry) or `wtext_bad`
(out of range, a caller bug). **`src/runtime/text.s` is unmodified and must
stay that way**: the diagnostic ROM's contract is frozen. What IS reused is
the **font artwork**, by importing `assets/diagnostics/font5x7.py` so the two
ROMs cannot drift.

**THE FONT IS AT TILE 128 IN R1's WINDOW (CHR UNITS 2-3), AND THAT IS WHAT
MAKES IT STABLE UNDER ANIMATED WATER.** `build_chr` copies only the 2 KiB R0
window — units 0-1 — into each animation bank, and R1 never changes, so the
glyphs are identical under banks 0, 8, 10 and 12 **by construction**. Tile
128 is byte 2,048 of the background pattern table, which is exactly unit 2's
first byte. Repertoire **ASCII 32-94**; an unsupported character renders as a
**space**, not dropped, because dropping it would shift everything after it.
**`H.ntChar` cannot read production text** — it decodes tiles 0-62 as the
diagnostic encoding and every glyph reads as ".".

**A QUEUED BYTE RUN COSTS ITS PAYLOAD PLUS FOUR, NOT PLUS FIVE.** The
terminator is written past `ppubuf_len` and overwritten by the next command,
so it is never charged; `stream_queue_bytes` tests
`ppubuf_len + payload + Q_CMD_HEADER` with `Q_CMD_HEADER` = 4. Measured: a
16-character write advances `ppubuf_len` by exactly **20**. So **48 + 20 = 68
of 84 — ONE text update coexists with the worst streaming frame and two (88)
do not**, and `WTEXT_MAX = 16` is what that arithmetic affords. A non-streaming
scene fits four. **Clearing is the cheapest operation**: a fill is 5 queue
bytes whatever the count, and 293 cycles against a 16-character write's 1,220.

**TEXT GOES TO NAMETABLE 0, WHICH THE STREAMER OWNS.** `stream_column` and
`stream_row` overwrite `$2000-$23BF` while the world scrolls, so **text over a
scrolling world does not persist** — the demonstration runs on the village
because it is 16×15 and cannot scroll. Not a renderer defect and not
authorised to fix.

**THE FAR-CALL CONVENTION IS THE ONLY SANCTIONED WAY TO RUN CODE FROM A
SWITCHABLE BANK, AND A CALLER PAYS 149 CYCLES FOR IT.** `far_call` in
`src/world/farcall.s`, fixed bank 63, 26 bytes. Set `far_bank` and `far_addr`
and `jsr far_call`; **A and X are NOT argument registers** because
`mmc3_set_prg_a` runs before the callee and clobbers both, **Y survives**, and
**C is preserved** through the restore while **X and Y are clobbered** and Z/N
reflect the returned A. Measured: **trampoline overhead 143 cycles** (prologue
73 + epilogue 70) **plus the caller's 6-cycle `jsr` = 149**; the **184** figure
is the probe's complete round trip and includes **41 cycles of the probe's own
work**, so only 149 generalises to another callee. **5 bytes of stack per
nesting level, accumulating, plus 10 ONCE for an NMI** — depth *n* is 5*n* + 10,
not 15*n*. **4 MMC3 writes per call.** `BANKED_EXECUTION.md` is the ABI and §10
records all five of assignment 018 §1's corrections.

**NESTING IS DESIGNED SAFE AND IS NOT QUALIFIED. PRODUCTION CODE MUST NOT
NEST A FAR CALL** until nesting is explicitly qualified — no nested call has
ever executed, 6,374 calls all at depth 1. The design argument is that the
outgoing bank is on the stack: a variable would be overwritten by an inner
call and the outer call would restore the wrong bank, which is the obvious
implementation and is wrong. `far_retv` IS a variable and is safe for the
opposite reason: it is written only after the callee returns.

**ONE FAR CALL PER FRAME, AT THE SCENE LEVEL — AND IT IS NOT FREE. The
4,644-cycle measured idle is NOT unreserved capacity**: the 4,500-cycle
future-system reservation sits inside it, leaving **144 cycles unreserved**, so
**one 149-cycle far call per frame already exceeds the unreserved margin** and
must be charged to the reservation explicitly. Ten per frame is ten times that
and is NOT qualified. And **a far call is not safe
from inside the streamer**: `column_metatile`, `row_metatile`,
`world_palette_at` and `player_terrain_at` are mid-way through reading the
tileset through window A, and swapping it under them returns garbage.

**A WRONG TARGET BANK IS UNCONTROLLED EXECUTION.** Not a wrong answer, and
**not** an inherent CPU jam from opcode `$FF` — that earlier claim was wrong:
`$FF` is `ISC abs,X`, an undocumented instruction that executes rather than
halting. What is true is that the CPU runs whatever bytes are there with no
defined behaviour and no diagnostic, because the valid range (banks 2-61,
`$8000-$9FFF`) is deliberately **not** checked at run time. The verification
emulator raises on the first undocumented opcode, which is why
`tools/break_farcall_wrong_bank.py` needed a decoy routine in bank 3 before it
could discriminate anything.

**NO CODE IN A SWITCHABLE BANK MAY BE CALLED FROM THE NMI, AND THE NMI MUST
NEVER READ THROUGH A PRG WINDOW.** Both hold today — the handler is in fixed
bank 63, `queue_flush` reads RAM, `input_poll` reads `$4016` — and that is
what makes an NMI during a far call harmless, including **between the `$8000`
and `$8001` writes**, which invariant 3 covers by forbidding the handler any
mapper write at all. Exercised: 99 NMIs during banked execution and **7 inside
the switch sequence**, 0 failures. **An audio driver reading sequence data
through window A would break the convention for everything.**

**A PROBE HOOK THAT RUNS RIGHT AFTER `wait_frame` CAN NEVER BE INTERRUPTED,
AND A FIXED-LENGTH BURST IS NOT ENOUGH EITHER.** Measured: the per-frame hook
gave **0 of 600** calls interrupted because `wait_frame` returns inside vblank
and the NMI has just finished; a burst of 8-39 calls gave **0 of 14,628**
because the idle slack is far larger than 39 calls. Only a burst that spins
until `frame_count` changes creates the coincidence. **And spinning on every
frame halved the main loop's rate**, so `water_tick` only ever saw odd frame
counts, `frame_count & 15 == 0` was never true, and **the water animation
silently stopped** — 100 entries in 200 frames, `missed_count` 100. Burst on
one frame in four. `EmulatedBankedWorldUnaffected` pins it.

**THE STACK PAGE IS 256 BYTES AND THE ENGINE USES AT MOST 12 OF THEM.**
Measured instruction-level over 364,302 instructions across the production
route, synthetic states 0, 1 and 9 and boot: **12 bytes at the deepest point**
(10 outside the NMI, in `attr_shift`; 12 inside it, in `input_poll`'s
`read_raw`), **identical in all four workloads**, with 98.7% of instructions
at ≤7 bytes. `tools/measure_stack_depth.py`,
`evidence/m2-feasibility/stack_depth.txt`. **244 bytes are never touched — and
that is NOT free memory**: the figure is sampled, any future system's nesting
adds to it rather than fitting inside it, and 6502 stack overflow wraps within
the page and silently overwrites the oldest return address with no fault.
Recovering any of it needs a canary guard first. **Assignment 017 §1 DECIDED
AGAINST IT: no stack-page memory reuse.** And the 12-byte figure came from a
build with no banked execution — **do not treat it as an exhaustive bound**;
M2-A observed 19 bytes and budgets 15 per nesting level.

**533 BYTES OF INTERNAL RAM HOLD EXPLORATION WORKING MEMORY THAT MEANS NOTHING
DURING A BATTLE** — 399 streamer (of which 352 is attribute machinery:
`attr_shadow` 128, `attr_mirror` 128, `attr_buf` 64, `attr_stage` 16,
`attr_stage_part` 16), 64 row buffers, 18 camera, 16 scene scratch, 14
loaded-map cache, 11 transitions, 7 renderer scratch, 4 arrival state.
**That is more than the 547 free**, so a scene overlay roughly doubles what a
battle can work with. `M2_MEMORY_LEDGER.md` §2.

**`text.s` AND `save.s` EXIST, ARE PROVEN, AND ARE NOT LINKED INTO THE
PRODUCTION TARGET.** "The production ROM has no text renderer" is true and is
a **linking** decision, not a missing capability: `text.o` is 326 bytes and
bank 63 has a 4,953-byte free run. Its font belongs in **R1's window (CHR
units 2-3)**, not R0's — `water_tick` switches R0 among banks 0, 8, 10 and 12,
so a font there would need duplicating into every animation bank. Background
tile indices 39-255 are unused.

**WINDOW A HOLDS THE TILESET FOR A WHOLE SCENE, WHICH IS WHAT A BANKED-CALL
CONVENTION MUST BE BUILT AROUND.** `world_configure_banks` maps bank 0 into
window A and bank 1 into window B once per scene load and nothing changes them
after; `column_metatile`, `row_metatile`, `world_palette_at` and
`player_terrain_at` all read through them. So a banked call is safe **at the
scene or mode level and NOT from inside the streamer**, and it must restore
window A from `mmc3_banks + 6`. **The NMI is window-agnostic** — it runs
entirely from fixed bank 63 and reads no resource through either window — so
an NMI during a banked call is harmless, which is necessary because invariant
3 forbids the handler writing a mapper register. **Keep it that way: no
switchable-bank code may be called from the NMI and the NMI must not read
through a window.**

**THREE RESOURCE CONFLICTS WILL BIND M2 BEFORE ANY GAMEPLAY DESIGN DOES**, in
this order: **internal RAM, 35 bytes** over the 512-byte protected reservation,
against party, inventory, equipment and progression all wanting persistent
state; **NMI duration, 109 cycles** of vblank before the water bank write
leaves it, with an audio driver the obvious next claimant; and **fixed PRG
bank capacity, 6,645 FRAGMENTED bytes** across banks 62 (81.6% full, one run
of 1,507) and 63 (two runs of 4,953 and 185), with banks 2–61 holding 491,520
bytes that **no code can execute from today** because invariant 11 applies and
**no bank-switched code or trampoline convention exists.**
`M1_RESOURCE_LEDGER.md` and `M2_READINESS.md`.

**FOUR PRECISION CORRECTIONS TO THE RESOURCE FIGURES**, from 015-A §11, and
each changes how a number should be read. **Twelve bytes is the current
allocation PER ENTITY SLOT; adding one new per-entity BYTE costs EIGHT** —
one per slot — and adding a ninth slot costs twelve. **`$0800-$1FFF` is 6,144
bytes of MIRRORED ADDRESS SPACE, not 1,536 extra RAM bytes**; there is no
memory to recover there. **The 512-byte reservation exists for future systems
and is not permanently unavailable** — 547 bytes are free, so it is met with
a 35-byte margin, and the 35 is the margin rather than the budget. **The
vblank margin is a SAMPLED MINIMUM, not an allowance** for future NMI work --
**and it is not a constant.** It measured 111 at M2-C and **109 at M2-D**,
on one of four workloads only (synthetic state 9; the production route, state
0 and state 1 were unchanged at 113, 115 and 113). M2-D adds NO work to the
steady exploration frame -- its gesture check sits inside `handle_input`'s
A-press branch -- but `metasprite.s` gained two procs and `battle_entry.s`
209 bytes of WORLD2, so bank 62/63 code and tables RELOCATED, and on the 6502
an indexed read costs **+1 cycle when the index carries across a page**. That
is the understood cause of a two-cycle shift and why only one workload moved;
**the specific access has not been isolated.** Re-measure this figure after
any change that moves bank 62 or 63 code.

**AT M2-F.3 IT IS 109, MEASURED ON THE ACCEPTED PRODUCTION CANDIDATE** --
1,308 rendering-enabled writes, **0 outside vblank**, per workload 113 / 113 /
115 / **109**. The escalation threshold is 100, so this is inside it by nine
cycles; it has now moved 112 → 109 across one milestone and the figure is a
SAMPLED MINIMUM rather than an allowance. Re-measure after any change that
moves bank 62 or 63 code. The M2-F.1 note that follows is retained because it
records how the binding workload shifts between measurements.

**AT M2-F.1 IT IS 112, AND THE BINDING WORKLOAD CHANGED.** 1,308
rendering-enabled writes, **0 outside vblank**, 0 after a partial drain. Per
workload: production **112**, state 0 **112**, state 1 113, state 9 113 --
so the binding figure is the PRODUCTION route and state 0, not state 9, which
has been binding in every measurement since 014-C. **An earlier draft of the
M2-F.1 record said 113** because the first run's output was read through
`tail`, which cut the first three workload sections and left only state 9's.
Read the whole sweep: the workload that was binding last time is the one you
will assume is binding again. The escalation threshold is **100**.

**A BACKGROUND ENEMY HAS NO TRANSPARENCY, AND ITS BODY COLOUR MUST NOT BE THE
BATTLEFIELD'S.** M2-D's enemies drew their bodies in background palette 1's
colour 1 — which in MEADOW **IS THE SKY** — and their surroundings in colour
0, which is the shared backdrop at `$3F00` and is **black**. So the creatures
were invisible against the sky and what showed was their NEGATIVE SPACE: a
black rectangle with two white eye dots in it. The Executive reported the
enemies as "forward-facing"; they were reading the hole, not the creature, and
reorienting the silhouettes alone changed nothing. The contract is now
**colour 1 is the filler, 3 is the body, 2 is the accent, and colour 0 is
forbidden inside an enemy**, with `HostBattleEnemyFacing` asserting all four.
**Verify artwork by looking at the rendered frame, not the authored grid** —
the grid was a perfectly good creature and the screen was a black box.

**THE BOSS IS 32 × 32 PIXELS AND SIX DOCUMENTS SAID 64 × 64.** A `tiles`
entry in `battle.json` is ONE 8×8 tile, so a 4×4-tile enemy is 32×32 — a
QUARTER of the claimed area. Nothing computed from the figure, so nothing
behaved wrongly; what it did was make the Executive's "the boss actually feels
small" look like a judgement call when it was an accurate observation about a
wrong number. Item 6 is a HOLD and **no dimensional change is authorised**;
the mass was redistributed inside the same box and
`HostBattleEnemyFacing.test_the_boss_is_four_by_four_tiles_which_is_thirty_two_pixels`
pins both the pixel dimensions and the absence of the old figure from the
assets and the packager.

**A FLAG THAT IS SET AND NEVER READ IS INVISIBLE TO EVERY TEST THAT READS THE
VARIABLE.** `BT_F_CURSOR` was defined, set on every cursor move, and consumed
by nothing — so the battle menu navigated correctly and drew no cursor at all.
`bt_cmd` was always right, so `test_the_command_cursor_moves_and_wraps` and
two Mesen checks passed throughout, and the Executive found it in thirty
seconds of play. **A test for a visible indicator must read the NAMETABLE**;
`EmulatedBattleCommandCursor` does, over the WHOLE command column so a stale
marker on another row fails too, and `break_battle_cursor.py` is the control
with the variable-reading test deliberately in its MUST-PASS half.
`bt_cursor_draw` rewrites all six rows from `bt_cmd` alone, which makes a
stale cursor unrepresentable at **zero RAM** and 30 of the 84 queue bytes.

**`ppubuf_len` AT A FRAME BOUNDARY IS ALWAYS ZERO, AND TWO BATTLE TESTS
MEASURED IT THERE.** The trap is already recorded for measurement tools; it
had also reached the test suite. `test_a_steady_battle_frame_queues_nothing`
asserted the peak was **exactly 0** while sampling at a frame boundary, so it
would have passed on a build that queued 84 bytes every frame — vacuous
outright, the **eighth** of this shape found here. Sample at the instruction
the NMI vector points at, and **assert the arithmetic rather than the
ceiling**: the command cursor's peak is pinned at **30**, not at `<= 84`, and
the interface test asserts the peak is **> 0** so a measurement that observes
nothing fails.

**THE THREE BATTLE INDICATORS ARE SPRITES AND THE COMMAND CURSOR IS NOT, AND
THAT IS THE DISTINCTION.** The acting-character arrow, the targeting indicator
and the Resonance mark are all sprites; a background glyph is therefore
unmistakably a different kind of thing from every one of them, costs no
sprite, and cannot flicker. The command panel is background palette 3, which
is identical in MEADOW and CAVERN — and the Mesen item reads the glyph out of
the nametable in both rather than taking that on trust.

**AN ENEMY IS COMPOSITED OVER THE BATTLEFIELD AT BUILD TIME, AND MATCHING A
FILLER COLOUR IS NOT TRANSPARENCY.** 020-C set each enemy's filler to the
ground's flat colour; the Executive confirmed the visible rectangles as a
material artistic defect and 020-D §3 named why: a matched colour hides the
box only where the ground is uniformly that colour and **erases every texture,
scenery edge and horizon rim inside it**. `.` in a `.battletiles` row is now
`BT_TRANSPARENT`, and `bt_composite` takes the battlefield's own pixel there.
**Only enemy tiles may be transparent** — nothing is behind a terrain tile, so
a `.` there would encode as colour 0, the opaque shared backdrop.

**A SCENE IS AN (ENVIRONMENT, FORMATION) PAIR, AND THAT IS WHAT MADE THE
ALLOCATION TWO-DIMENSIONAL.** The same creature over grass and over stone are
different patterns in possibly different CHR banks, so the tile list and the
CHR unit are both per pair: `bt_scene_tiles_<env>_<form>` and `bt_scene_chr`,
indexed `env * BT_FORM_COUNT + form`. **A CLEAR cell is absent from the triple
list entirely** — no tile and no VRAM write — which is what makes compositing
affordable, and why a scene's list is shorter than its enemies' cell count.
**No palette conflict is possible**: `validate_battle` already refuses an
enemy unless every quadrant it covers is its own palette in every
environment, so both sides of a composite index the same four entries. An
enemy crossing a palette boundary is a BUILD ERROR, not an artifact.

**A TILE-INDEX ORACLE CANNOT SEE A COMPOSITING DEFECT, AND THAT IS THE
SHARPEST CONTROL IN THIS PROJECT.** With `break_battle_flat_filler.py`
applied, **every tile index is still correct and in the right place**:
`test_no_formation_writes_a_tile_outside_its_enemies` and
`test_every_formation_composites_its_authored_tiles` both pass completely.
Only RENDERED PIXELS see it. `support.render_background_colours` rasterises
the PPU background from the nametable, the attribute table and the pattern
table **through the live mapper banking**, and returns `$3F00` palette VALUES
so two entries holding the same colour are the same pixel. **It is a software
rasterisation of PPU state, not an emulator's video output** — no sprites, no
scroll, no mid-frame register change — and for the battle scene those are not
approximations. Say which it is. Measured: 15,770 transparent and 22,118
opaque pixels across eight scenes, **2,315 of the transparent ones over
textured terrain**, every one wrong under a flat filler.

**THE DEDUP INVARIANT IS ABOUT THE COMPOSITE, NOT THE ENEMY CELL.** Two cells
with the same enemy pattern over different terrain are different tiles, AND
two different (enemy, terrain) pairs can legitimately produce the SAME tile --
measured: where a creature's opaque pixels cover a tuft completely, the
composite over grass and over the tuft are identical. Keying a test on the
pair reports correct dedup as a defect; key it on the resulting pattern.

**REGENERATING ASSETS IS A BUILD.** `make world-assets` rewrites the
generated tables; `make world` links them. Running the suite after only the
first compares the new tables against the old ROM, and the symptom is
arithmetic that cannot be wrong — the table said CHR unit 20, the listing
showed `adc #04`, and the ROM behaved as though the multiplier were 3.
CLAUDE.md's "serialise builds against verification runs" covers it; this is
the corollary.

**`support.battle_tile_patterns()` MUST ACCEPT `.`, AND `support`'s
`BT_PANEL_*` CONSTANTS MIRROR `world.inc`.** Both drifted inside one
assignment. The row filter dropped every transparent row of an enemy tile and
shifted the rest up, so a mask lookup returned the wrong pixel and blamed the
ROM; the panel constants kept 020-C's columns after the ROM moved, so a
numeric test read one column left of the field and reported leading-zero
suppression as broken. `HostBattlePanelMirror` pins the second.

**THE BATTLE PANEL'S FIGURES ARE RIGHT-ALIGNED AND THAT IS WHAT RESTORED THE
EIGHT-CHARACTER NAME.** `wtext_decr` blanks leading zeros with the font's
space glyph and **stops one short of the units place**, so zero still shows a
single `0`. The field is written WHOLE, which is what clears a stale digit
when a value shrinks. `wtext_dec`, `wtext_dec8` and `wtext_dec16` are
UNCHANGED — the conversion was factored into `wtext_digits`. 020-C spent two
of the panel's sixteen interior columns on separators and could afford only
six characters of name; right-aligned figures put the whitespace inside the
number, so the layout is exactly **8 + 4 + 4** and `BT_PANEL_NAME_MAX` equals
`PTY_NAME_MAX` again. **The figures are four digits** and the asset compiler
refuses an authored maximum over 9999 — a value too wide renders WRONG rather
than clipping. Two rows per member does not fit: four members from row 23
reaches row 30, the attribute table.


**ONE SELECTION CURSOR, PRESENTED BY PHASE, AND THE MENU COLUMN *IS* THE
LIST.** `bt_menu_draw` writes six rows of `cursor + six-character label`
derived from `bt_phase`, `bt_cmd` and `bt_sub` alone, so entering the ability
list REPLACES the command labels and the command cursor is absent rather than
hidden — a stale marker is unrepresentable at zero RAM. **The active-character
arrow and the circular reticle are GONE** (020-E §4.1 and §5); three indicator
tiles became two.

**ANY TWO QUEUED TEXT WRITES IN ONE BATTLE FRAME EXCEED THE 84-BYTE BUDGET.**
The menu column is 66, the four party names 48, a message line 30, and
`stream_queue_bytes` refuses a command WHOLE — so one would simply not appear.
`bt_update` writes at most one per frame and `bt_message` only PUBLISHES
(`bt_msg` + `BT_F_MSG`); `bt_message_write` does the work. Three spare bits of
`bt_flags`, no new RAM. **An actor change must redraw only the NAMES**: asking
for the column too cost the highlight a frame for nothing, because the
column's content does not depend on the actor.

**THE NAME HIGHLIGHT IS A SECOND GLYPH SET, NOT A PALETTE CHANGE, AND THE
QUADRANT DECIDED IT.** An attribute quadrant is TWO tile rows and the status
panel's member rows are 24–27, so quadrant 24–25 covers ROWAN *and* SABLE —
recolouring one name by palette recolours the one below it. So
`WTEXT_TILE_ALT_BASE` = 191 holds the same 63 glyphs at a different colour
INDEX, written by `wtext_write_alt`, and **no attribute byte moves**. A 1-bit
glyph has its pixels in plane 0 and colour 2 is plane 1, so the alternate tile
is the normal one PLANE-SWAPPED — one artwork, cannot drift. UI palette entry
2 was free because the interface frame tiles draw in indices 0 and 1 only;
that is measured and a host test pins it, so a future frame tile using colour
2 fails loudly instead of turning grey.

**$27 AND $28 ARE ADJACENT NES ENTRIES AND READ AS ONE ORANGE AT 8×8.** The
battlefield pointer's fill is $27 and MEADOW's enemy body is $28, so the
pointer was hard to see beside a grub until it got a CLOSED BLACK OUTLINE.
There was no brighter option: all four sprite palettes are `0F <body> 27 0F`,
entry 3 is black in every one and all four character sheets use it for their
outlines. **Check the rendered frame against the thing the cursor sits next
to, not against the background alone.**

**A $00-$3F PALETTE INDEX IS NOT AN RGB VALUE, AND COMPARING THEM MAKES A
RENDERED-PIXEL ORACLE VACUOUS.** `H.ppu8(0x3F1E)` against
`emu.getScreenBuffer()` reported **0 of 4 cursors drawn** on a build where all
four plainly were; Mesen exposes no index-to-RGB mapping here. Prove a sprite
reaches the screen by DIFFERENCE instead: hash the pixels of its own OAM box
with it up and with it down and require them to differ. That needs no mapping
and cannot pass on a build that draws nothing.

**`BT_F_ALL` IS SCENE STATE AND AN ABILITY CAN INHERIT IT.** Choosing a
single-target-only ability after casting an all-target one entered targeting
with four pointers up and SELECT unable to clear them — measured, 4 where 1
was expected. Clear the flag on entry unless the ability permits the mode.
**And the previous single target is restored at ZERO RAM** by ignoring
directional input while all-target is set: `bt_target` is unused in that mode,
so not writing it leaves exactly what the player chose. A remembered copy
would cost a byte and could disagree with `bt_target`.

**THE RESONANCE MARK WAS THE "STRANGE BROWN GRAPHIC", AND IT HAD THREE FAULTS
AT ONCE.** Reproduced: tile 241 at (80,60) with `bt_phase` back at MENU.
(1) It never expired — nothing cleared `bt_mark`, and `bt_ehit` was "cleared"
to **0**, which is ENEMY 0 rather than none (`BT_NO_MARK` is `$FF`).
(2) An ALLY action marked an unrelated enemy, because `bt_mark` took
`bt_target` whatever side was chosen while `bt_mark_pos` resolves through the
ENEMY table. (3) Icon colour 1 is sprite palette 3's `$18`, a dark olive.
**020-E.2 removed it from ordinary playback entirely** — a mark nothing earns
cannot be read — and the CAPABILITY is deliberately kept: the artwork, the
state, the position helper and the draw path all remain and an injected mark
still renders. **Nothing in M2-D sets it, so a test must inject one**, or an
unreachable path rots unnoticed. **`bt_ehit` is written in three places and
never read: no damage reaction renders at all.**


**`HostNegativeControlAnchors` ONLY READ ONE OF THE FOUR DRIVERS, AND THE
OTHER THREE WERE OUTSIDE THE GATE FOR THREE MILESTONES.** It parses
`run_farcall_controls.sh`; the dispatch (022-B), overlay (021-B) and combat
(022-C) sets live in Python drivers with a `CONTROLS` dict, and nothing
anchor-checked them. `HostPythonDriverControlAnchors` now does, and found two
things in about a second: **`break_overlay_early_claim.py` has been stale
since 022-B.2** — it required `jsr fade_out` be immediately followed by
`jsr battle_init_state` and the window-B mapping went between them — and
**seven of 022-B's nine dispatch controls can no longer apply at all**,
because 022-C.1 retired both dispatcher candidates along with `cp_resolve`,
the Candidate A latch and the `candidate-a`/`candidate-b` make targets. The
seven are **RETIRED, NOT DELETED**: `run_dispatch_controls.py` carries a
`RETIRED` table naming each patch and why, because a control that quietly
vanishes from a driver is indistinguishable from one nobody noticed was
stale, and their first-sweep evidence IS the 022-B record. A qualification
citing 022-B's nine must cite that table with them. **The three drivers also
spell their checks three ways** — `Unit`/`Tool`, lower-case
`unit`/`tool`/`static`, and the combat driver's `E`/`B` shorthands — and a
parser that knew only one reported **zero keys** for the overlay driver,
which would have passed silently had the test not also required the count be
non-zero.

**A RANGE STOOD IN FOR A SET AND TWO ORACLES WENT QUIET.**
`support.party_block()` returned `(min, max + PTY_MAX)` over `PTY_ARRAYS`,
which was the party block until 022-C §8 put `pty_res` and `pty_lck` at the
**end of BSS** — after which the span covered **every `bt_*` battle
variable**, 25 bytes of unrelated state. Two oracles read it and both became
wrong in opposite directions: `test_a_party_write_changes_nothing_outside_
the_party_block` **excluded** those bytes, so a `party_put` that corrupted
`bt_flags` would have passed; and `test_a_dispatch_changes_no_party_state`
**compared** them and failed on `bt_pose` advancing during the dispatch
animation, which is correct behaviour. `party_addresses()` is now the SET and
`party_core_block()` is the contiguous run of the **twenty M2-C arrays only**,
with contiguity **asserted** rather than assumed. When a declaration moves out
of a run, search for every oracle that derived an extent from it.

**TWO CONTROL CHECKS ARE MANDATORY FOR ANY MILESTONE QUALIFICATION** —
020-G §4, and `HostNegativeControlAnchors` enforces both from the GATE:
**every negative control's patch must still apply to the current sources**,
and **every control key must select a non-zero number of tests**. A
qualification report may not quote a control count without them. The control
sweep is the expensive place to learn a control verified nothing — M2-D paid
an hour to find two of three.

**A MUST-FAIL KEY THAT SELECTS NO TESTS PASSED THE CONTROL.** `unittest -k`
with a name nothing matches exits NON-ZERO under discovery, and
`run_farcall_controls.sh` read that as "FAILED as required" — so a key naming
a RENAMED test reported a control as discriminating while **Ran 0 tests**.
Measured on TWO controls during M2-D's final qualification: `btstalecur` and
`btformcursor`. **The ninth vacuous shape found in this project.** The driver
now prints `SELECTED NO TESTS -- STALE KEY` for must-pass keys as well.

**AND TWO CONTROLS COULD NOT APPLY THEIR PATCHES AT ALL**, for the reason
`break_wtext_range.py` already records: they anchored on code a later
assignment rewrote. They printed `BUILD FAILED` an HOUR into the sweep.
`HostNegativeControlAnchors` now applies every control's patch to a COPY of
the sources, checks every driver key names a class or method that EXISTS, and
asserts the zero-test guard is present — it caught the third stale key within
a second of being written. **Run the controls' patches in the gate, not only
in the control sweep.**

**AND ONE MUST-FAIL KEY NAMED A TEST THE DEFECT COULD NOT REACH.**
`btstalecur` listed `EmulatedBattleTargetMode`, which tests the single/all
toggle and the BATTLEFIELD pointer — neither touched by a stale MENU cursor —
so it legitimately passed and was reported as non-discriminating. A must-fail
key must name something the defect actually breaks; otherwise move it to the
must-pass half, where it says something.

**"19 CONTROLS" WAS TRUE AND THREE OF THEM VERIFIED NOTHING.** A passing
summary line is not a result: read the per-control halves.


**THE COMBATANT MODEL IS 235 BYTES OF `=` ALIASES AND NO NEW RAM, AND THE
LEDGER IS PINNED IN TWO PLACES.** M2-F.1 lays `cb_*`, `act_*`, `cmb_*`,
`rng_*`, `anm_*`, `dmg_show`, `mark_draw` and `q_*` over the M2-E overlay at
`$04A2-$058C`, 53 bytes spare of the 288. There is **no `.res`**, so there is
no segment for ld65 to size and no overlap for it to catch: the only thing
between a mistyped offset and two fields sharing a byte is arithmetic, so
`ram_world.s` carries **30-odd link-time assertions** on per-field adjacency
and `HostCombatOverlayLedger` re-derives the same ledger from the MAP, asserts
no two fields share a byte **and** that the 235 bytes are covered with **no
gap** — a gap being a byte no initializer establishes that a containment check
still calls inside the model. **Every one of these symbols is an `=` alias**,
the exact `REA` / `type=equ` shape `maplib.parse_exports` could not see until
021-B, and all 66 are in the world Lua profile because a script raises on a
symbol the profile lacks.

**THE FORMATION-REPLACEMENT CONTRACT COMPARES NOTHING, AND THE REJECTED
DESIGN IS THE SHARPEST CONTROL IN M2-F.1.** 022-C's interim review rejected
comparing the incoming formation's `(definition id, slot presence)` against
the outgoing one's: two instances may share **both** and differ in every
mutable field, so the comparison carries a wounded creature forward under a
fresh one's identity. `cb_initialize` therefore reads two bits and writes
unconditionally — `BT_F_REDRAW` clear means **battle entry** (establish all
235 bytes), set with `BT_F_NEWFORM` means **formation replacement**
(re-establish all four enemy slots, leave the party and the scene scalars
alone), set without it means **environment only** (write nothing at all).
Bit 7 is free because it was Candidate A's retired alternation bit; it is
raised in `bt_next_form` (bank 4) and consumed in bank 5, so distinguishing
the two cases costs **zero fixed-bank bytes**. `break_combat_identity_
comparison.py` reintroduces the rejected design and **every composition
oracle still passes** — only the injected-state tests see it.

**`BT_F_REDRAW` IS NOW CLEARED *AFTER* `battle_compose`, AND THE ORDER IS THE
DISCRIMINATOR.** `battle_init_state` sets `bt_phase` to MENU, not ENTER, so
the phase cannot tell an entry from a recomposition; the redraw bit can, and
only if it survives until the recomposition has run. Clearing it first makes
**every** recomposition look like an entry and reinitializes the party
mid-battle with a correct-looking screen. The reorder costs zero bytes and
`break_combat_redraw_cleared_early.py` restores the old order as a control.
**`set_selection` in `test_emulated_battle.py` must raise `BT_F_NEWFORM` when
the formation changes**, as `bt_next_form` does — an instrumented helper that
wrote `bt_sel` alone drove a formation change the engine read as an
environment change, and every composition test would still have passed.

**THE INITIALIZER IS 530 BYTES IN BANK 5 AND THE FIXED BANKS PAY 21.** One
call site inside `battle_compose` (after `ppu_render_off`, before the
`bt_load` far call, so both recomposition paths run it in the same forced-blank
maintenance frame) plus an 18-byte trampoline. A Y-argument variant with two
call sites costs **28** and would have put M2-F.1 at **70 of the 68** bytes
022-C §5 authorises; reading a flag that already exists is cheaper and has one
fewer place for two facts to disagree. Bank 63 finished at **4,290 of the
4,295 ceiling — 63 drawn, 5 spare.** Two far calls per compose, **sequential
and never nested**; `combat.s` may not name `far_call`, `far_bank` or
`far_addr` and a test asserts it does not.

**`init_party`'s CLOSING `bpl slot` SITS AT EXACTLY −128, THE BRANCH LIMIT.**
A five-byte insert in a negative control produced
`Range error (-133 not in [-128..127])` and the control reported BUILD FAILED
rather than discriminating. **Any patch inside that routine must replace
instructions rather than add them**, and the three M2-F.1 controls that touch
it are size-neutral for that reason. It is deliberately NOT fixed — converting
it to `bmi :+ / jmp slot` is a production change and 022-C authorises no
implementation scope — so the next change inside `init_party` will hit it.

**TWO `.proc`s THAT DIFFER ONLY IN A COMMENT MAKE "THE TARGET APPEARS EXACTLY
ONCE" USELESS.** `init_party` and `init_enemies` each carry an `empty:` label
with a near-identical body; the only textual difference is a trailing
comment. `break_combat_empty_slot_skipped.py`'s first anchor omitted the
comment, matched the ENEMY path, broke that instead — and the PARTY test it
was meant to discriminate passed exactly as it should have, so the control
reported NOT PROVEN while both the implementation and the test were correct.
The count assertion fired, found one match, and was satisfied. **Anchor on the
text that distinguishes the two, and when a control reports NOT PROVEN, check
which site it actually patched before believing anything about the oracle.**

**A CAPTURE IS ATTRIBUTED BY THE ROM HASH ITS RUN RECORDED, NOT BY ITS
MTIME.** The first packager took every PNG in the evidence directory — 78 of
them from the 022-B candidate runs against ROMs that no longer exist — while
the README called them frames the emulator rendered as the item passed. The
mtime guard that replaced it was better and still wrong: `make validate`
performs a complete second build, so the ROM becomes NEWER than captures that
are perfectly valid for it and every one is dropped silently. Every Mesen item
writes its own `rom_sha256`; compare that. Print the number excluded rather
than hiding it.

**A CAPTURE OLDER THAN THE ROM IS ANOTHER BUILD's FRAME.** The first run of
`make_m2f1_package.py` collected **78 PNGs**, every one from the 022-B
dispatcher-candidate runs against ROMs that no longer exist — while the README
claimed they were frames the emulator rendered while the item was passing. The
packager now skips a capture whose mtime predates the ROM **and says how many
it skipped**, so an empty capture table is visibly "the run has not happened"
rather than invisibly "these belong to something else".

**OCCUPIED, RESERVED AND UNALLOCATED CHR UNITS ARE THREE DIFFERENT STATES.**
Five units hold data — **0, 4, 8, 10, 12**, 3,264 bytes, verified by reading
the built CHR image. Nine more are **reserved**: unit 1 (the rest of R0's 2
KiB window, which R0 addresses whenever it addresses unit 0), units 2-3 (R1's
window), 5-7 (the sprite reservation) and 9, 11, 13 (the second KiB of each
water bank). Units **14-255 are unallocated**, 247,808 bytes.
`config/engine-demo.json`'s `chr_unit_roles` said "8-255: unallocated" after
M1-E had put water in 8-13; it is corrected.

**THE PER-FRAME QUEUE DISTRIBUTION IS MEASURED HOST-SIDE AND NO PRODUCTION RAM
WAS ADDED FOR IT.** `tools/measure_queue_distribution.py` samples
`ppubuf_len` **at NMI entry** — a frame boundary always reads zero, because
the flush has happened — and reconciles its measured maximum against the
ROM's own `str_qpeak`. 1,830 frames: **maximum 48 of 84, median 0, 90.9% of
production frames queued nothing, 0 frames at ≥80% of the budget, 0
refusals, 0 partial drains.** The binding case is a **row crossing, every
time, at exactly 48 bytes**. Reported NMI duration is the **whole handler**
and overstates the vblank cost by about 610 cycles.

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

**THE M2-E OVERLAY IS TWO NAMES FOR 288 BYTES AT `$04A2-$05C1`, AND THE
DISJOINTNESS IS STRUCTURAL RATHER THAN CONVENTIONAL.** `bov_base` and
`bov_last` are `=` ALIASES in `ram_world.s` over `attr_shadow`, `attr_mirror`,
`attr_stage` and `attr_stage_part` — no `.res`, no new segment, **no new
`MEMORY` region, and that last one is a decision**: two regions covering one
range are invisible to ld65's overlap checking by construction, so the one
tool that would catch a 289th byte stops working. Thirteen link-time
assertions take its place, pinning the base, exclusive end and capacity as
**literals**. Nothing is suspended by a flag: `battle_enter` does not return
until the battle is over, so `stream_update`, `stream_column`, `stream_row`
and `attr_track_owner` are **not called** while the battle owns the bytes.
`PRODUCTION_MEMORY_MAP.md` §3a, `BATTLE_SCENE.md` §8.

**THE RECONSTRUCTION CONTRACT IS 256 RECONSTRUCTED PLUS 32 SAFELY
INVALIDATED, AND SAYING "ALL 288 ARE REWRITTEN" IS FALSE.** `attr_shadow` and
`attr_mirror` are rebuilt in full by `stream_prepare_scene` and its
`copy_mirror` pass; `attr_stage` and `attr_stage_part` are **invalidated** by
clearing `str_staged`, and `stream_column` fills all sixteen entries before
setting it again. Measured per byte: 128 of 128 and 128 of 128 written inside
`load_scene`, zero reads of a staging byte not written since that load. **Do
not add a redundant clear to make a test simpler** — 021-B §4.5 forbids it and
the existing reconstruction is already paid for by the return's map reload.

**`bt_phase` NOW MEANS "A BATTLE SCENE EXISTS *OR* THE OVERLAY HAS NO VALID
OWNER", AND THAT IS THE SCENE-RETURN BOUNDARY.** `battle_restore` leaves it at
`BT_PHASE_EXIT`; one guard between `handle_input` and `player_update` branches
back to `main_loop` while it is set; the reload branch clears it **after**
`load_scene` and the fade. On the accepted baseline **eleven steady-state
routines ran after battle release and before reconstruction** —
`player_update`, `interact_update`, `npc_tick`, `ent_update_all`,
`camera_update`, `stream_update`, `camera_commit`, `ms_begin`, `player_draw`,
`ent_draw_all`, `ms_end`. **Clearing the phase BEFORE `load_scene` is wrong
and was tried**: it then reads OFF through the 27 frames the load spends in
forced blank, and `support.leave_battle` polls exactly that byte — three M2-D
tests failed on a correct boundary. **And `demo_redraw` is the wrong flag for
this**: the map and region selectors set it too, so testing it would change
their accepted behaviour.

**A CORRUPTION ORACLE CANNOT SEE THE MISSING RETURN BOUNDARY, AND THAT IS
MEASURED.** The continuation frame reads **none** of the 288 bytes: entry at a
completed step leaves `cam_x` a multiple of 8, so one pixel of movement
crosses neither a tile boundary nor an attribute-ownership boundary, and
`attr_track_owner` returns at its no-change test. So **three claims need three
oracles and none may substitute for another**:
`tools/qualify_scene_lifecycle.py` asserts prohibited code did not *run* (11
entries on `fad70a8`, 0 now); `qualify_overlay_ownership.py` asserts every
access was made by the owning side, classifying by phase and by **address**
from ld65's module extents; `qualify_overlay_reconstruction.py` asserts the
256+32 contract per byte. The `no_boundary` control fails the first while all
ten `EmulatedBattleReturnLifecycle` tests **pass**, which is the whole point.

**`maplib.parse_exports` COULD NOT SEE AN ADDRESS-VALUED ALIAS, AND HAD NOT
SINCE M1-B.** An `=` alias exports with ld65 map type **`REA`**, which
`EXPORT_RE`'s `R?L?[AZ]` does not match, and it is `type=equ` in the debug
file, which `DBG_SYM_RE`'s `type=lab` did not match either — so
`chr_readback` was absent from `maplib.symbols()` entirely and nothing noticed
because only the diagnostic ROM uses it. **`gen_lua_symbols.py` builds the
Mesen prelude from the same table and a script RAISES on a missing symbol**,
so every overlay alias would have been silently unreadable. The discriminator
is the debug file's **`seg=` field** and it is narrow by measurement: of 8,313
`type=equ` records exactly **five** carry `seg=`, all genuinely addresses,
while `BOV_SIZE`, `PTY_MAX`, `ENT_MAX` and `Q_BUDGET_BYTES` carry none —
which is what stops `PTY_MAX` being published as address `$0004`.

**`attr_buf`, `scene_tmp`'s upper 15 BYTES AND `str_sel` ARE DEAD ALLOCATION,
RETAINED BY DECISION D3 — DO NOT "FIX" THEM.** `attr_buf`'s 64 bytes are
reachable only from `world_render_row` and `world_render_view`, **neither of
which has a caller**; `world_render_view` is nonetheless `.global` and in the
Lua prelude. Only 1 of `scene_tmp`'s 16 bytes is used in production. `str_sel`
($0087) has **no reader or writer at all**, which is why ld65 omits it from
the map and why the debug record is the only place its address appears.
Headquarters retains all three and defers reclamation.

**A FIXTURE-ONLY CONSUMER MAY NOT ALLOCATE RAM EITHER, AND THE OVERLAY ITSELF
IS WHERE ITS BOOKKEEPING GOES.** `overlay_probe.s` keeps its pattern index,
mismatch count and frame count in the overlay's **last four bytes**, which
works because the overlay persists frame to frame **within** a battle —
exploration reclaims it only at `load_scene`. Its write pass covers all 288
including those four, so the result is written afterwards. **Five patterns, one
per battle frame**: `$00`, `$FF`, `$AA`, `$55` and the address's own low byte,
and the fifth is COMPUTED rather than tabulated because a constant pattern
cannot distinguish a byte that was written from one that already held that
value.

**ADD A NEW FIXTURE TARGET TO `tools/isolated_build.sh`'s ALLOWLIST IN THE
SAME CHANGE.** `HostIsolatedBuildTargets` exists because `party-fixture` was
missing from it and three M2-C controls failed to **build** rather than
failing to discriminate. It caught `overlay-fixture` immediately.

**THE `ppu_mask` SHADOW IS ON FOR HALF A FRAME INSIDE FORCED BLANK BY DESIGN,
SO A FRAME-GRANULAR SHADOW COUNT IS A PROXY AND NOT AN ORACLE.** Measured
identically on both builds: the shadow is written at frame 168 **cycle
12,285** and the physical `$2001` at frame 168 **cycle 27,418** — a
**15,133-cycle, 0.5081-frame** delay that **crosses no frame boundary**,
because `ppu_render_on` tail-calls `frame_begin`, which waits for vblank and
writes PPUMASK directly (the write lands **24 cycles** past vblank's start).
Read twice inside that window and a sampler counts 2; read once and it counts
1. `qualify_world_visibility.lua`'s `shadowOnWhileFlat <= 1` therefore failed
M2-E on a **one-cycle** change — the scene load moved 799,969 → 799,970 and
the blank sits **436 cycles short of a 26-frame boundary**. The criterion is
now the **PHYSICAL register** from `emu.getState()`, and because
`emu.getScreenBuffer()` returns the last **COMPLETED** frame it must be
**bracketed**: a violation counts only when the register showed rendering
enabled **entering** the frame *and* at the sample. `shadowOnWhileFlat` is
retained as logged diagnostic evidence and asserts nothing. **The bound was
not raised — the proxy was replaced, and the result is stricter**: a
**one-frame** black destination is now detected (control 29b, exactly 1 per
pass) where the old criterion saw nothing.

**`shutil.rmtree(..., ignore_errors=True)` IN A CONTROL DRIVER HIDES THE ONE
FAILURE THAT MAKES EVERY LATER RUN LIE.** An aborted Mesen run leaves
`build/mesen/*/.mesen-home/.config/Mesen2/Debugger` without owner write
permission, so `git worktree remove --force` reports "is not a working tree"
(already deregistered) and the rmtree raises `PermissionError` **silently** —
then `isolated_build.sh` correctly refuses the surviving directory with
`FATAL: ... already exists; remove it first` and the control reports
`BUILD FAILED` / `NOT PROVEN` for a reason that has nothing to do with the
control. **Use a unique worktree path per run and report a cleanup you could
not perform.** The summary line said nothing about rendering, which is why
020-G §4's rule — read the per-control halves, not the summary — is what
caught it.

**OAM HOLDS THE PREVIOUS FRAME'S COMPOSITION, SO A SAMPLE TAKEN THE INSTANT A
CONDITION BECOMES TRUE READS THE FRAME BEFORE IT.** 024-E-R2's impact flicker
withholds a struck member's six sprites on alternate pairs of frames; a sprite
count that tested the flicker's phase and read OAM immediately saw **6 where
12 were expected, with the condition satisfied at the sample**. Wait for the
reaction to be over outright and then advance two frames. Same class as the
`ppubuf_len`-at-a-frame-boundary trap and the per-slot invariant that holds at
the end of that slot's update.

**A PER-ENEMY-CELL ORACLE IS BLIND TO A PAINTER THAT WRITES TO THE WRONG
PLACE, AND A NEGATIVE CONTROL IS WHAT FOUND THAT.**
`break_enemy_walker_scratch.py` clobbers the paint walker's offset; measured on
the patched build, **0 cells changed inside the enemies and 8 changed outside
them**, on a +33-stride diagonal — so every enemy's own cells were untouched
and therefore perfectly correct, and both per-cell oracles passed completely.
`test_nothing_outside_the_enemies_own_cells_is_ever_written` is the
complement, over the whole 32×18 battlefield, **and it asserts the inside
count is non-zero** so it cannot pass on a build whose animation does nothing.
When an oracle checks "the thing I expect to change changed correctly", ask
what a write somewhere else would look like.

**A CONTROL CAN GO STALE AGAINST A LATER FIX IN ITS OWN REVISION.**
`break_enemy_no_restore.py` removed `bt_enemy_want`'s reaction-tail test, and
the same revision then made the reaction's expiry release `bt_ehit` — after
which the want falls through to the attack arm, returns NONE anyway, and
nothing is broken. Re-run the controls after every later change in the same
assignment, not only at the end.

**`bt_actor` MEANS "WHICH NAME IS HIGHLIGHTED" AND `act_actor` MEANS "WHO IS
ACTING", AND THEY ARE DELIBERATELY DIFFERENT NOW.** 024-E-R2 §A2 clears
`bt_actor` to `CB_EMPTY` whenever a party actor does not own an INTERACTIVE
turn, because §4.6 requires every selection indicator to disappear during
playback. Three consumers were still reading it as "who is acting" — the pose
sequencer, the compositor's displacement and a Mesen ownership check — and the
acting member consequently **held one pose for a whole animation and never
advanced**. Anything about the ARTWORK reads `act_actor`; only the highlight
reads `bt_actor`. `CB_EMPTY` is not "a different actor" either: three test
helpers waited for `bt_actor` to change and were satisfied the instant the
animation began.

**AND TESTING THE ACTOR EDGE BEFORE THE PHASE MAKES `bt_actor` OSCILLATE EVERY
FRAME OF EVERY PLAYBACK.** With the edge first, a party actor owning the turn
during ANIM wrote `bt_actor` and dirtied the names, then fell through to the
refusal arm, where the clear wrote `CB_EMPTY` and dirtied them again:
**84 queue bytes requested on 47 consecutive frames, and four of the status
panel's eight fields refused WHOLE at the outcome publication — 19 refusals in
900 frames.** Test the phase first. I initially attributed those refusals to a
pre-existing defect because disabling the enemy paint alone did not change the
count, which left the real cause in place; **disable the thing you suspect AND
the thing you just changed.**

**ONE QUEUE PRODUCER PER FRAME, AND "AT MOST ONE PER FRAME" IS TRUE OF A CHAIN
AND NOT OF A FRAME.** `battle_frame` may complete more than one logical
iteration inside one video frame (EX11 measured 37 of 240 at two), so a second
pass through `bt_update`'s text chain would add its command to the first's
`ppubuf_len`. Both the text chain and the enemy paint gate on
`ppubuf_len == 0`. **The paint's gate is defence in depth and its necessity is
NOT demonstrated**: with it removed and the paint moved ahead of every text
writer, `wtext_refused` stayed **0 across 10 enemy-animation events**, because
a dirty bit raised by `bt_hurt_tick` or `cb_sync_actor` — both of which run
after the chain — is serviced on the following frame.

**AN ENEMY EFFECT CANNOT BE AN ATTRIBUTE TINT OR A CHR SWAP, AND BOTH WERE
REJECTED ON MEASUREMENT.** A composited enemy's TRANSPARENT pixels are the
battlefield's own and index the same four palette entries, so tinting the
enemy's quadrants recolours the terrain inside its bounding box — 020-D's
visible rectangle, which the Executive rejected once already. And composited
patterns are deduped BY RESULTING PATTERN, so the four GRUBs of formation 0
share theirs and a flashed CHR bank flashes all four. What is left is writing
the enemy's own cells, and the measured cost against the 84-byte budget is
GRUB 23–26 to blank and 30 to repaint, CRAWLER 48 and 55, **WARDEN 68 and 92,
COLOSSUS 111 and 134** — so the two large creatures need more than one frame
and the paint RESUMES. Both are single-enemy formations, so a partially
painted frame cannot disturb a neighbour by construction.

**`anm_shake` IS A COMBATANT NAME AND MUST BE `CB_NO_MARK`, NOT ZERO — THE
FOURTH TIME.** After `bt_mark` (020-E.2), `bt_ehit` (M2-D) and `mark_draw`,
024-E-R2 gave `anm_shake` a reader: it names the one enemy whose composited
tiles are BLANKED, so zero means "enemy 0 is hidden" and the first frame of a
battle repaints a creature nothing had erased. **Any byte that names a
combatant leaves `cb_initialize`'s zeroed group.**

**`bt_ehit`'s LIFECYCLE WAS WRONG IN A WAY ONLY A CONSUMER COULD REVEAL.**
M2-D recorded it as "a byte that already has the right lifecycle and needs
only a consumer". It did not: `bt_hurt_tick` runs from `bt_anim_tick`'s
NON-ANIM arm, so a reaction armed while damage applies expires during the
READING HOLD — after the animation completion has already cleared the byte
once — and it then kept naming the struck enemy until the end of the NEXT
animation, which is the enemy's own turn. Measured: an enemy attack with
`bt_ehit` reading 0 for all 48 frames of its playback and **zero** absences.
A write-only byte's lifecycle is an assumption until something reads it.

**AN EARLY RETURN THAT SKIPS ONE RESPONSIBILITY SKIPS EVERY LATER ONE, AND
"A DEFEAT IS NOT WRITTEN BACK" SILENTLY BECAME "A DEFEAT IS NOT ANNOUNCED".**
`cb_conclude` opened with `cmp #CB_OUT_DEFEAT / beq done` -- right about the
write-back, 027-D retains a wiped party's state rather than persisting it --
and the same branch jumped past `clear_msg_line`, `put_label` AND the reading
hold. The `a_defeat` arm was present and **unreachable**, a defeat left the
scene with no line on the screen, and **every other assertion passed**: the
outcome was published, nothing was written back, the reward was zero, the
scene returned and the player walked. One branch target (`beq announce`),
zero bytes. **When a terminal path opts out of a step, make it opt out of
THAT step** -- and the companion lesson is that the defect was only visible
once the announcement had a word nothing else emits.

**A NEW MESSAGE MUST NOT REUSE A WORD THE LINE ALREADY MEANS SOMETHING ELSE
BY, AND THE ORACLE THAT CHECKS IT GOES VACUOUS FIRST.** 023-D.1a emits
`DEFEATED` on the battle message line whenever the struck TARGET is dead;
027-E's first draft announced a PARTY WIPE with the same word, on the same
row, inside the same reading hold. The defeat oracle asserted `DEFEATED` was
among the lines seen -- and **a party wipe is reached by enemy attacks that
each kill a member**, so every one of them puts that word on the line on the
way past and the assertion would have passed on a build that never announced
the outcome at all. The authored line is `PARTY DOWN`, which only
`cb_conclude` emits. **Before adding a message, grep the line's existing
vocabulary**; and when two events can produce the same text, the test for the
new one is satisfied by the old one.

**THE DAY A BYTE ACQUIRES ITS FIRST CONSUMER, EVERY FIXTURE THAT WRITES
ARBITRARY VALUES OVER IT BECOMES A DRIVER OF THAT CONSUMER.** 027-B gave
`cb_outcome` a reader -- `cb_diag_request` leaves the scene when it is
non-zero -- and two long-standing fixtures write patterns across the whole
combat overlay on purpose. `overlay_probe.s` writes `$00`, `$FF`, `$AA`, `$55`
and the address's low byte over all 288 bytes **every battle frame**, so the
fixture battle ended after three frames and **126 of 284 bytes held reclaimed
EXPLORATION state** rather than the pattern: five oracles reported the overlay
as never written when what had happened was that the battle was over. And
`test_an_environment_change_preserves_the_whole_model` seeds all 248 model
bytes with `(i * 7 + 3)`, non-zero at that offset, so it compared a reclaimed
overlay against a battle-owned one and reported most of the model as altered.
Both are corrected where the pattern is written, not where it is read: the
probe RELEASES the byte after its read pass (so "all 288 written and read
back" stays literally true) and the seeder seeds it to the value every entry
establishes. **A fixture-only conditional inside the production scene
lifecycle was the alternative and is a worse thing to own.**

**LOGICAL DEATH IS NOT VISUAL REMOVAL, AND DERIVING THE REMOVAL FROM
`cb_flags` PUTS IT ELEVEN FRAMES BEFORE THE ANIMATION THAT CAUSED IT.**
F7-PRES-001. `cb_flags` loses ALIVE inside `do_apply`, which precedes
playback, so a want derived from it alone blanked a lethally struck creature
at the instant its damage was computed -- and the attack animation, the damage
figure and the outcome line then played out against empty ground. **The
mechanism was recorded in one of this project's own harness comments during
027 and read as an expired premise rather than as a defect.** The required
visible sequence is attack animation -> damage feedback -> disappearance ->
next action or victory, and it is produced with NO ADDED DELAY by making the
damage reaction the thing that blanks a casualty: permanence is `D & q_which`,
which contributes nothing while the creature is on screen; the reaction's hide
window does the blanking, so the removal and the feedback are THE SAME EVENT;
a catch-up term gated on `bt_ehit` being clear covers a death no reaction
carries (a poisoned enemy at a round boundary); and the reaction's expiry
narrows `q_which` to the casualties instead of clearing it, because the
permanence term reads that byte. **A per-cell oracle cannot see any of this**
-- under the negative control all eighteen of them pass, because every cell
holds the right tile in the right place and only the TIMING is wrong.

**AND `anm_timer` FREEZES WHEN A REACTION IS RELEASED, SO THE LATCH IS THE
SIGNAL AND THE TIMER IS NOT.** `bt_hurt_tick` decrements it only while
`anm_kind` is 1, so a released reaction leaves the countdown standing -- and a
frozen value inside the hide window satisfied a timer-only test on a LATER
action, blanking the struck set during playback. Measured on the rendered
battlefield: fourteen cells replaced at playback frame 3 with `anm_kind` 0,
`bt_timer` 45 and a party member acting. **Only the independent emulator's run
reached it**, because it arrives through a formation recomposition that no
fresh-battle fixture performs -- the third time here that `anm_timer` has
needed its latch (F5-PRES-002, `bt_hurt_tick`'s own expiry, and now this).

**THE DEFEATED, STRUCK AND ATTACKING SETS ARE INDEPENDENT, AND TREATING THEM
AS ALTERNATIVES SILENTLY DELETES AN APPROVED ANIMATION CADENCE.** 027-C's
first `bt_enemy_want` ORed the defeated mask into `bt_ehit` and branched to
the attack cadence only when the result was EMPTY -- the plausible reading of
the inherited code, one branch, and wrong in two directions at once: one
defeated creature suppressed **every** later attack pulse, because the wanted
set is never empty again; and a struck SURVIVOR in the reaction's visible tail
was never restored, because "nothing to hide" and "restore now" had become one
answer. Measured: **0 absences during an attack** where three are approved,
and a struck enemy's cells reading blank where composited was required.
**NEITHER SYMPTOM IS VISIBLE TO A STATE ORACLE** -- the flags, timers, phase
and queue were correct throughout. The want is a SET with three contributors
ORed, `bt_attack_absent` carries the cadence so it is reached every frame, and
the painter's restore arm takes the complement **against the wanted set**
rather than against emptiness -- repainting `q_which`'s lowest member, which
the inherited code did, puts the battle's FIRST CASUALTY back on screen the
instant a pulse ends. **The complete gate found this and nine targeted suites
passed on it.**

**A WIPED PARTY IDLES FOREVER, BECAUSE VICTORY AND DEFEAT ARE DEFERRED.**
Nothing heals the party and no defeat handling exists, so once every member is
incapacitated the scheduler has no eligible party actor and a measurement loop
presses nothing — one tool spent an hour of frame budget on an empty battle.
Leaving and re-entering is the AUTHENTIC remedy: `init_party` reads the
PERSISTENT `pty_*` state, which no battle writes back, so a fresh battle
starts at full HP. **Report the re-entry count** — a run that spent itself
restarting is a different result from one that did not.

**THE WEAK POSE IS THE IDLE POSE TRANSLATED DOWN THREE ROWS, AND THAT IS AN
ARTWORK FINDING RATHER THAN A RUNTIME ONE.** `bt_pose_rest` selects it
correctly — six of six checks, including that HP at exactly `floor(max/4)`
counts as weak and that KO takes precedence — but at native resolution WEAK
differs from the nearer idle by 83 of 384 pixels against the breathing
change's 42, and **shifting IDLE_A down three rows brings it to 57**. A
translated sprite in a party that stands still looks like the character
sitting lower, not like a character in trouble. Compare a pose against the
BREATHING CHANGE as the yardstick, and test whether the difference is a
translation before calling it a posture.

**A PASS OPEN ACROSS A CADENCE FLIP IS A ONE-FRAME MARGIN, NOT A COMFORTABLE
GAP, AND I CALLED IT THE LATTER.** 024-E-R2 §12a said the enemy painter's
re-read of its own subject was safe "at the measured rates" and described it
as a case nothing reaches. Measured properly in 024-F: the longest pass stays
open across **1 frame boundary** for a GRUB or a CRAWLER and **2 for the
WARDEN and the COLOSSUS**, against a shortest observed interval between
screen-state changes of **3 frames** — so the margin is ONE frame — and
deferral is **routine rather than rare**, 30 of 42 in-pass frames on formation
0 having a busy queue. 0 occurrences in 184 passes and the consequence is
bounded and self-correcting within one cadence cycle, but "never observed" is
not "cannot happen": the gap is closed by an ORACLE on the thin-margin
formation, not by the argument. **Quantify a margin before calling it
comfortable.**

**AN ORACLE THAT COUNTS TRANSITIONS CANNOT SEE A REPEAT OF A STATE THAT IS
ALREADY SET.** `test_an_enemy_turn_retires_exactly_once` counts ACTED 0 → 1
transitions, so a second consumption of an already-ACTED actor was invisible to
it — and M2-F.4 retired `aidupeturn` after measuring three candidate targets
unreachable, which was true and was not the whole story. The event to watch is
the **publication**: the 0 → non-zero transition of `act_stage`, with the
actor's eligibility checked at that moment. With the oracle corrected the
control came back from retirement and discriminates against `schedulable`'s
ACTED test. **When a control cannot be made to fire, ask whether the oracle
could see it if it did.**

**A CONTROL DRIVER BUILDS THE REVISION YOU NAME, SO AN UNCOMMITTED TEST IS A
STALE KEY.** `run_*_controls.py` builds HEAD in a throwaway worktree, and a
must-fail key naming a test that exists only in the working tree reports
`SELECTED NO TESTS -- STALE KEY`. Twice in 024-E-R2 and again in 024-F.
Commit the oracle before running the control that needs it.

**M2-F.4's REGRESSION RESULT IS COMPOSITIONAL AND A SINGLE-RUN 1,504 OF 1,504
MAY NOT BE REPORTED.** Headquarters accepted the evidence as composed — 1,503
passing in the final full run on ROM `8555df95…`, the one unexpected skip's
cause removed, the affected class re-verified standalone at 8 of 8, the host
tier at 711 of 711 and the canonical inventory at 1,504 — and explicitly
prohibited compressing it into one figure. `M2F4_CLOSURE.md` §8 is the
disposition.

**BRANCHING ON ONE KIND AND TREATING THE REST AS THE OTHER IS HOW A SKILL CAME
TO STRIKE NOTHING.** `damage`'s ability arm tested `AK_MAGICAL` and sent
everything else down the restorative path, which stores `abil_magnitude`'s
result -- and for a kind that is neither magical nor a heal that result is
ZERO. **Every stage of the pipeline reported success**: the HP cost was
deducted exactly once (actor 999 -> 994), the turn committed and retired,
`act_flags` reached AF_APPLIED and the outcome message appeared -- with
`act_dmg` 0 and the target's HP unmoved at 9999. A five-kind dispatch needs
every kind named.

**AND THE TEST WRITTEN FOR IT PASSED, BECAUSE AN INEQUALITY IS NOT A
MAGNITUDE.** It asserted only that a physical skill's damage DIFFERED from an
ordinary attack's, and **zero differs from everything**. Assert the value is
non-zero BEFORE asserting it differs; the ordering is the whole test. Same
shape as `ppubuf_len == 0` sampled at a frame boundary and
`end - cycle > 0` for a vblank window: a predicate that is also satisfied by
"nothing happened".

**A POST-COMMIT RE-VALIDATION CAN MAKE A WHOLE MECHANIC UNREACHABLE WHILE
EVERY UNIT-LEVEL PIECE IS CORRECT.** `do_entry` re-validates the entry's
target as LIVE *and* ALIVE after commitment, which is right for damage and
wrong for the one eligibility exception the design grants: a REVIVAL targets a
combatant ordinary eligibility refuses. `tseq_build`'s `ko_ally` mode admitted
it, `abil_revive`'s own present-and-not-alive test admitted it, and `do_entry`
negated the entry before `do_apply` could dispatch -- so the cost was paid,
the turn consumed and the ally left dead, with `AF_NEGATED` zeroing the
magnitude. **The exception belongs where the NEGATION happens, two stages
before the effect**, and only an end-to-end revival test could see it.

**A HARNESS THAT DEPENDS ON A COMMAND DOING NOTHING IS A PREMISE WITH AN
EXPIRY DATE.** `test_emulated_enemy_ai`'s census set `PARTY_COMMAND = MAGIC`
because MAGIC reached `k_inert` and consumed a turn with no effect, which let
the enemies survive a 20-action census. 025-C gave MAGIC an execution path and
the census silently shortened again -- two tests then failed for seeing no
miss across twenty actions, which **reads as an accuracy defect and is a
harness premise that expired**. When a milestone makes a previously inert
command live, search the harnesses for the ones that relied on it.

**AND ITEM IS THE OBVIOUS REPLACEMENT AND IT IS WRONG**: it is still inert,
but `press_party_turn` cannot ANSWER a turn with it. Measured over 700 frames
-- MAGIC 303 enemy-active frames and one dead enemy, **DEFEND 404 with every
enemy at full HP, ITEM ZERO**. With ITEM the turn is never consumed, so no
enemy ever acts and every census is empty, which fails in a way that looks
like broken enemy behaviour rather than like a harness that pressed the wrong
button. **DEFEND is the inert-for-the-enemies command that still retires a
turn**; its `CB_F_DEFEND` halving is harmless to a damage oracle because the
minimum of 1 is applied LAST, after the halving. Measure the three before
picking one.

**A BEHAVIOUR CLASS CANNOT BE OBSERVED IF ITS ENEMY DIES FIRST.** WREN is the
roster's test character -- agility 35 against the next highest 8, attack 40 --
so it acts first every round, and the MIXED formation's CRAWLER (46 HP,
agility 5) was dead before its first turn. Measured: the two GRUBs published
101 actions each and the only caster in any formation published **none**, with
all three enemies ending ALIVE-clear. The test reported "formation 1's roster
should carry one", which names the roster rather than the cause. `observe`
takes a `min_hp` now and says why.

**A BATTLE DOES NOT PROGRESS ON ITS OWN, AND A NEW TEST MODULE WILL ASSUME IT
DOES.** The scheduler hands the first party actor an interactive turn and
waits; with nothing pressed, `cb_round` never leaves 1 and no enemy ever acts.
Nine tests in one new module reported "no round boundary occurred" and "no
enemy action was published in 900 frames" -- statements about the harness, not
the engine. `support.confirm_owned_turn` is the one definition of answering a
turn, **and the release frame after it is what gives `input_poll` an edge to
see**: without it the button is held for ever and nothing is pressed at all.

**A TEST THAT NAMES A MENU ROW BY POSITION BREAKS THE DAY THE LIST BECOMES
AUTHORED.** Six battle tests encoded "row 0 targets the enemies, row 2 the
party, row 3 is single-target only", which was true of M2-D's four fixed
labels and is not a statement anyone can make about a per-character authored
list. They derive the row from the generated tables now, and fail with "the
acting character's list carries no ability targeting in ..." when the content
stops carrying the case -- which names the real cause instead of looking like
an engine defect.

**A UNIQUE `GEN` AND `OBJ` IS NOT ENOUGH -- THEY MUST BE UNIQUE ACROSS EVERY
SCRIPT THAT BUILDS INTO `build/`.** `game/celestina-demo/build-game.sh` was
given `GEN=build/generated-celestina` and `OBJ=build/obj-celestina`, which are
the names `build.sh` has used for CH001-D since it was written. Two builds
then shared one generated directory and one object directory, and **all three
Celestina ROMs came out BYTE-IDENTICAL** -- `celestina-jrpg`,
`CH002-C-celestina-battle-demo` and `CH001-D-celestina-demo` all
`5ca2870e...`, which is impossible, because CH001-D's tree carries ROWAN's
battle sprites and not Celestina's. Three comparison tests reported "nothing
was integrated" and "no battle-bank PRG byte differs", both true of the bytes
they were handed and both about a collision rather than about content. The
four-override rule is in CLAUDE.md already; **this is the corollary, and I
walked into it while writing the comment that warns about it.**

**A TEST THAT PROMISES TO FAIL WHEN A PREMISE EXPIRES WILL KEEP THAT PROMISE,
AND THE FAILURE IS THE FEATURE.**
`test_the_three_blocked_poses_still_have_no_enemy_action_to_drive_them` said
in its own docstring that "the day a combat milestone adds enemy actions, this
fails and the reachability matrix must be revised rather than silently going
stale". That day arrived: M2-F.5's `ai_rules_ptr` added `lda cb_ai`. The
assertions are INVERTED now -- the producers must EXIST -- and HURT, WEAK and
KO left `NO_LIFECYCLE_PRODUCER`, leaving VICTORY as the only pose without one,
absent by ratified decision rather than by a missing mechanic.

**AND ONE GAME TEST HAD BEEN FAILING SINCE 024-E-R1 WITHOUT ANYONE NOTICING.**
`test_the_victory_trigger_is_gone_and_the_artwork_is_not` searched the resting-
pose refresh block for the literal `BT_POSE_KO`; 024-E-R1 recovered bytes by
replacing the set {0, 1, 7, 8} with two range tests, so the literal stopped
appearing. **Verified at the M2-F.5 branch point `724faa4`: zero occurrences,
before any 025-E-R1 work.** It now asserts the BOUNDARIES -- which is stricter,
because it also catches a bound moved by one. The game suites are outside the
engine's gate inventory by design, so nothing ran them between milestones.

**`range_reject` ALIASES `cmb_a + 6`, `cmb_a + 7` AND `cmb_prod + 2`, AND
NOTHING AT THE CALL SITE SAYS SO.** `combat_sched.s` declares
`rng_n = cmb_a + 6`, `rng_thr = cmb_a + 7` and `rng_nm1 = cmb_prod + 2`, so the
one call the enemy's weighted selection cannot avoid destroys three of the
twelve scratch bytes. `ai_choose` kept the actor slot in `cmb_prod + 2`;
after the draw that byte held **55**, which is `n - 1` for `n = 56`, so
`ai_rules_ptr` did `ldx #55`, read `cb_ai + 55` as a behaviour class and
handed every aggressive GRUB the PASSIVE list -- whose only rule is DEFEND.
**The failure presented as "the round counter never advanced"**: the published
ability was 4, which on this content is an MP-cost group heal, an enemy has no
MP, the resolver refused it pre-commit and `cb_enemy_turn` published again the
next frame. Measured: `act_stage` alternating 1, 0 for 300 frames. **`cb_ai`
itself was correct throughout, so reading it proved nothing**, and reading the
scratch at a frame boundary proved nothing either because the resolver had
reused it by then. The fix is that `ai_choose` reads `act_actor` -- which IS
the acting combatant rather than a cache of it. **Any routine that calls
`range_reject` must treat those three bytes as destroyed**, and
`tseq_side_base` additionally writes `cmb_a + 3`, `+5`, `+6` and `+7`, which
is why `ai_rule_ok` holds the ability id on the stack across
`ai_eligible_count`. The identical hazard was documented at `ai_rule_ok` and
then committed four routines later in `ai_choose`.

**A GENERATED RULE LIST INDEXED BY A RUNTIME CONSTANT MUST BE EMITTED IN THAT
CONSTANT'S ORDER.** `cb_ai` holds the index `BT_AI_*` names, where **PASSIVE
is 0 and AGGRESSIVE is 1**; the first draft of the behaviour emitter listed
the classes `(aggressive, passive, caster, support)` -- a perfectly reasonable
reading order -- which gave every aggressive enemy the passive list and vice
versa. **Nothing would have crashed and every legality oracle would have
passed**: GRUBs would simply have stood and guarded. Derive the order from the
one tuple that defines it (`BT_ENEMY_AI`), and make a test require that an
enemy actually USES an ability rather than only that it publishes a legal
command.

**A FALL-THROUGH IS A DEPENDENCY ON TEXTUAL ADJACENCY AND NOTHING ENFORCES
IT.** `bt_hp_emit` fell through to `bt_figure_emit`; inserting `bt_mp_emit`
between them made the HP path fall into the MP path, which overwrote the
value pair and emitted MP in the HP column -- **ROWAN's 48 rendered as 12,
SABLE's 34 as 30, BRIAR's 60 as 4**. Every figure was a real figure belonging
to a real field, which is why it read as a plausible panel rather than as
corruption, and it cost a 19-minute suite run to find. Three bytes of `jmp`
buy the guarantee.

**WHEN A BATTLE-LOCAL COPY OF A PERSISTENT FIELD APPEARS, EVERY DISPLAY OF
THAT FIELD IS A CANDIDATE DEFECT.** The status panel's MP field read
`party_get(PF_MP)` with a comment saying "which a battle does not change" --
true until 025-C gave abilities real MP costs, after which it would have shown
the pre-battle figure for the whole fight. That is **exactly** the defect
024-E-R1 found in the HP field, where the panel displayed an unchanged figure
through six damaging attacks. It was found by looking for it rather than by
playing, which is the only reason it did not ship twice.

**`cb_heal_hp` AND `max_hp` ALREADY EXIST, IN `combat_resolve.s`.** An early
draft of `combat_abil.s` carried its own `abil_heal` and `abil_hp_max` --
saturation at maximum, the never-silently-revive refusal, the party and enemy
maximum sources -- every one of which 023-D had implemented. Sixth instance of
the second-copy shape here, and the copy would have been the one deciding
whether a heal saturates. **And the ORDER around the existing routine is load
bearing**: `cb_heal_hp` refuses a combatant that is not ALIVE, so a revival
must raise the bit first and heal second, which is precisely why that guard
cannot also live in the revival.

**`sty abs, x` DOES NOT EXIST.** Only `sta`, `lda`, `ldy` and `dec` index
absolute with X -- the `inc abs,y` note's companion. A routine that computes a
value and must store it into a per-slot array therefore cannot park it in Y;
`abil_pay`'s MP arm holds it on the stack, because `cmb_a` belongs to the
resolver across the cost step.

**A CONSTANT BANK 5 READS MUST BE EMITTED TO THE CONSTANTS INCLUDE, NOT THE
DATA ONE.** `world_battle.inc` is included by bank 5; `world_battle_data.inc`
is included by `battle.s` alone, because a label in it is emitted into every
object that sees it. A constant in the wrong file fails with "Symbol is
undefined", which says nothing about which file it belongs in. The `.global`
declarations go with the LABELS, in the data file.

**A WEIGHT-BUCKET TEST IS `residual < weight`, NOT `weight >= residual`.** The
two differ at equality, and at equality the residual belongs to the NEXT
bucket: a weight of 10 covers residuals 0 to 9. Written the other way, bucket
0 took eleven of fourteen values instead of ten -- a bias no legality oracle
can see, and the exhaustive-sampler lesson says to get it right at the
comparison rather than to discover it in a distribution.

**A SECOND READING OF ONE PREDICATE IS SOMETIMES FORCED BY THE BANK
BOUNDARY.** `status_confused_p` is in bank 5 and `cb_sync_actor` is in bank 4;
invariant 11 forbids the call, the state is RAM, so bank 4 reads
`cb_st_incap` directly. Both sites compare the same GENERATED constant and a
host test holds them together. **If a third reader appears, publish the
verdict rather than copying the test again** -- and note that publishing a
flag was wrong *here*, because bank 4 runs before bank 5 in `battle_frame` and
the player would own a confused member for the one frame before the
publication.

**`bt_ehit` IS A SET, NOT AN INDEX, AND THAT SINGLE BYTE IS WHY ONLY ONE
ENEMY OF FOUR EVER ANIMATED DAMAGE.** F5-PRES-001. A one-byte subject cannot
name more than one victim however many entries land, so an all-target ability
damaged four and reacted on one -- measured on the accepted candidate. The
producer MOVED to the resolver, because `do_apply` is the only thing that
knows which entries landed: `AF_PER_ENTRY` is cleared at the top of each
entry, so by the time `bt_hurt_tick` runs -- from `bt_anim_tick`'s NON-ANIM
arm, during the reading hold, after every entry has resolved -- only the LAST
entry's flags survive. **THE LIFECYCLE IS NOW THREE POINTS AND ALL THREE ARE
LOAD BEARING**: `commit` CLEARS it so a previous action's set cannot reach
this one, `do_apply` ACCUMULATES a bit per landed hit, and `do_retire`
RELEASES it. Dropping the third left the set standing for 30 consecutive
frames with `anm_kind` and `anm_timer` both zero, because the reaction's own
expiry only runs if a reaction ARMED. **AND THE ANIMATION COMPLETION MUST NOT
CLEAR IT** -- it used to, harmlessly, because `bt_hurt_tick` then rewrote the
subject from `act_target`; with the resolver owning the set the order is
fatal, and the countdown armed over an EMPTY set and blanked nothing.

**"NONE" MEANT BOTH *HOLD* AND *RESTORE*, AND THE RESULT WAS 30 Hz FLICKER.**
`bt_enemy_tick` compared the want against `anm_shake` -- the single hidden
enemy -- and repainted the moment they differed, so a SET could never be held:
enemy 0 was blanked, the want moved to enemy 1, and enemy 0 was restored on
the next frame. The decision is between the two MASKS now (`bt_ehit` wanted,
`q_which` hidden) with a third want value, `BT_ENEMY_HOLD = $FE`, meaning
"every struck enemy is already hidden, do nothing". **The protected attack
cadence falls out of the same two rules** -- its want alternates between the
acting enemy and NONE, so it blanks and restores on `anm_timer`'s schedule,
which this does not move.

**THE STRUCK MASK NOW PRECEDES ITS REACTION BY 48 FRAMES, AND A FIXED WINDOW
FROM THE MASK IS THE WRONG SHAPE.** The two events used to coincide, because
`bt_hurt_tick` wrote the byte itself at arming time. Measured on the
single-target case: mask at playback frame 1, armed at frame 49, blanked 49
to 60, restored at 61, released at 68 -- so a 28-frame window from the mask
closed **21 frames before the artwork ever left**, and a correct engine
reported "its artwork never left the screen: states ['C']". Watch until the
set is RELEASED, bound the loop, and return whether the reaction armed at all
so a build that never arms fails saying THAT instead of looking like a painter
defect.

**`cb_limit` WAS ZEROED AND NEVER SEEDED, SO EVERY LIMITED-USE ABILITY WAS
PERMANENTLY UNUSABLE -- AND MAKING THE COST VISIBLE IS WHAT FOUND IT.**
`clear_volatile` clears the charge nibbles and nothing loaded the authored
allowance, so `abil_affordable`'s CK_LIMITED arm refused every cast for the
whole battle. **Nothing failed**: the refusal is pre-commit and consumes no
turn, so the menu simply did not respond, and no oracle read a charge count.
It surfaced the instant F5-UI-001's row rendered `WAKEN X0`. `init_limits`
seeds it from `bt_char_abil` through `pty_id` -- not the slot, because a party
of two may occupy slots 0 and 3. **A write-only byte's lifecycle is an
assumption until something reads it**, for the third time here after `bt_ehit`
and `BT_F_CURSOR`; this is the variant where the byte was read and never
WRITTEN.

**`init_party`'s `bpl slot` HIT THE -128 LIMIT, EXACTLY AS PREDICTED.** It is
`bmi exit` / `jmp slot` now, two bytes, so nothing inside that routine is
constrained by the backward branch limit again. The three M2-F.1 controls that
were kept size-neutral for it no longer need to be.

**THE MENU ROW IS TEN CHARACTERS AND THAT IS EXACTLY THE QUEUE BUDGET.**
F5-UI-001: cursor + six-character label + a three-character cost suffix, as
ONE queued command per row, `6 * (10 + Q_CMD_HEADER) = 84`. A separate cost
column would be a second command in the same frame -- 66 + 28 = 94, over the
budget -- and `stream_queue_bytes` refuses a command WHOLE, so one of the two
would simply not appear. **There is no margin left for another producer in
that frame**, and the asset compiler now refuses an authored amount over 9
because `cost_digit` adds it to the `'0'` glyph: 10 renders as the glyph after
`'9'` rather than clipping. LUNGE's `hp`/5 was behaving exactly as authored;
what was missing was any way to see it before committing.

**`act_actor` IS `CB_EMPTY` AT A BATTLE FIXTURE'S SETUP, AND EVERY POKE
INDEXED BY IT IS THEN POISONED.** A composed battle is not yet a battle with
an actor. A group-reaction test wrote `cb_emag + 255`, published an action
with no actor, the resolver correctly refused it, and the failure read as
"the group ability damaged []" -- a damage defect. Call `wait_for_a_turn` and
assert the actor is not `CB_EMPTY` before indexing by it.

**A SENTINEL TEST ON A BYTE THAT BECAME A MASK IS TRUE ON THE FIRST FRAME.**
`test_no_other_enemy_changes_while_one_reacts` tested `bt_ehit != 0xFF`,
which was the sentinel index check and is now satisfied by the EMPTY set --
so it read "enemy 0 was struck", broke immediately, and compared the other
three across frames in which nothing had happened yet. It passes whatever the
painter does. Test a set for being NON-EMPTY; the same distinction `anm_shake`
needed.

**AND THE PAINTER'S ONE-FRAME MARGIN IS ACCEPTED FOR THE CURRENT WORKLOAD
ONLY.** Any presentation work that adds a per-frame VRAM producer to the
battle scene must re-measure the longest paint pass per formation and the
shortest interval between screen-state changes, because a new producer makes
paint frames scarcer and narrows the margin from both ends at once. The
five-byte fix is specified in `M2F4_ACCEPTANCE_MATRIX.md` §5 and is authorized
for implementation only when bank 4 growth is.

**AN AUTHENTIC CONTROLLER DRIVE EXPOSES HARNESS DEFECTS A STATE ORACLE NEVER
WILL, AND 026-F-R2 FOUND FOUR -- EVERY ONE MINE, EVERY ONE READING AS A BROKEN
REACTION.** (1) **A MISSED FOLLOW-UP IS NOT A FAILED REACTION**: R07 makes a
miss unable to reach the evaluation, so the mark is STILL STANDING and a later
turn can retry -- measured, `act_flags` 129, message `MISS`, HP unmoved,
`cb_mark` still 1. (2) **`battle_cast_row` ASSUMED THE COMMAND CURSOR STARTED
AT ATTACK.** `bt_cmd` is not reset between actors, so a second cast navigated
the COMMAND column and resolved as DEFEND -- `act_flags` 128, message
`DEFENDING`, mark untouched. The helper walks the cursor home itself now, in
`support`, so both suites get it. (3) **A REFUSED CAST CONSUMES NO TURN**:
`abil_affordable` refuses pre-commit, so once the caster's MP is spent the same
actor owns the turn for ever -- measured, **7 FROST casts then 91 consecutive
refusals** and the whole 120-turn budget drained with no mark. Leaving and
re-entering refreshes MP (`init_party` reads the persistent `pty_*`, which no
battle writes back) and the re-entry count must be REPORTED. (4) **`AF_REACTION`
IS NOT THE SIGNAL FOR A MULTI-ENTRY FOLLOW-UP**: FLURRY is three hits, so
entries 2 and 3 clear the flag entry 1 raised -- `act_flags` 144 at playback
while the line read `RESONANCE   14` and the mark was gone. Read
`act_react_src`, the action-scoped record. **Drive it with the controller
before believing a mechanic works.**

**`HostPythonDriverControlAnchors` HAD A HARD-CODED DRIVER LIST AND A DRIVER
IT OMITS IS UNCHECKED.** That is the exact defect the class was written to fix
-- "a control that no driver lists was outside every check" -- reproduced one
level up. `run_resonance_controls.py` was absent for three work packages, and
026-F-R1 paid for it: **two of its controls went stale against an edit made in
the same revision that edited the code they anchored on**, and a passing
757-test host tier said nothing. Both anchored on a `jsr abil_current` that the
edit removed; they were found by applying the patches by hand.

The tuple is now checked against the directory, which immediately found **three
more drivers that had never been anchor-checked**. Two are EXEMPT for a sound
reason -- `run_nc_controls.py` patches a 022-E.1 prototype tree that no longer
exists and `run_scheduler_controls.py` patches the preserved M2-F.2 prototype
under `evidence/`, and the class copies PRODUCTION files so a patch aimed
outside that set reads as a stale anchor it must not raise. **The third is a
finding: `run_reconciliation_controls.py` has one STALE control
(`break_prod_ready_displacement.py`, composition anchor 0 of 1) and ZERO
parseable test keys**, both pre-existing, reported rather than fixed under a
delegation that did not ask for it. `test_the_exempt_table_is_reported_in_the_record`
stops an exemption living only in a source comment. **A new control driver goes
into `DRIVERS` in the same change that creates it, and a new patchable
production module goes into `PATCHABLE`.**

**AND A BUILD SCRIPT'S EVIDENCE DIRECTORY MUST BE DEFINED ONCE.**
`build-game.sh` spelled it inline at the `qualify.py` call site, so it lagged
the revision TWICE -- three 026-F runs overwrote 025-F-R2's ACCEPTED evidence
and then an 026-F-R1 run overwrote 026-F's. Both restores came out of a commit
rather than a backup. It is `EVIDENCE_DIR` at the top of the script now.

**`range_reject` CLOBBERS X AS WELL AS Y AND ITS THREE SCRATCH BYTES, AND
THREE PRODUCTION SITES DEPENDED ON X SURVIVING IT.** `xorshift32_c` ends with
`ldx #7` and a `dex`/`bne` loop, so it returns **X = 0**; `reduce` uses X as a
shift counter and leaves it at **$FF**. The scratch bytes -- `cmb_a + 6`,
`cmb_a + 7`, `cmb_prod + 2` -- have been documented since the `ai_choose`
defect; the REGISTER clobber was not, and 026-D measured what it cost:

1. **`tseq_build`'s `random` arm** called `ai_nth_eligible` with X = 0, which
   `tseq_side_base` reads as a PARTY actor, so the foe range came back as
   slots 4..7 and **an ENEMY's `random` ability struck another ENEMY**.
   Measured: a GRUB's DRAIN resolved `act_tseq` to 4, 7, 6 and 4 over four
   publications, enemy HP falling 18 -> 17, 18 -> 17 and 18 -> 7, the party
   untouched.
2. **`status_apply`** stashed Y across the roll and not X, and every write at
   `have_dur` is `sta cb_st_*, x` -- so **every PROBABILISTIC status landed on
   combatant 0**. Three of the four authored statuses are probabilistic
   (FROST's slow 40, SPORE's poison 60, DAZE's sleep 45), so an enemy's poison
   and sleep always afflicted party slot 0 and a party FROST slowed its own
   slot 0 rather than the enemy it struck. **The `certain:` path takes no draw
   and was always correct**, which is why a 100%-chance status looked like
   proof the whole path worked.
3. **`ai_fallback`**, reached from `ai_choose`'s budget-exhaustion branch with
   X already zero, so on exactly that path an enemy's fallback ATTACK targeted
   another enemy.

**EVERY ONE WAS INVISIBLE TO EVERY STATE ORACLE AND THAT IS THE LESSON.** The
entries resolved, applied, retired and reported exactly as they should; what
was wrong was WHO they reached. `ai_choose` had already been corrected with an
`ldx act_actor` and `do_crit` is safe because `damage` reloads X itself, so two
of five call sites were right by accident rather than by contract. The clobber
is now in both routine headers, the fixes cost **nine bytes paid for by
recovering nine from `combat_reso.s`**, and
`EmulatedRngClobberCorrections` plus `break_random_target_side.py` and
`break_status_target_slot.py` hold them. **When a routine's header lists the
scratch it destroys, ask what it does to the REGISTERS too.**

**WITH THE SHIPPED CONTENT A RESONANCE MARK IS UNREACHABLE ON FORMATION 0, AND
THAT IS A CONTENT FINDING RATHER THAN A RUNTIME ONE.** A GRUB has **18 HP** and
FLAME does **56**, so the enemy that would carry the mark dies to the applying
hit and R19's KO clear correctly removes it -- the first 026-B run reported zero
applications over ten turns and read as a broken application path. Measure on
formation 2, THE WARDEN, at 120 HP. The party combination is already authored:
**WREN and SABLE carry FLAME (applies fire), ROWAN and BRIAR carry LUNGE (reacts
to fire)**, two different characters, which R06 requires.

**`support.confirm_owned_turn` ONLY WORKS WHILE THE COMMAND CURSOR IS ON
ATTACK, AND `bt_cmd` IS NOT RESET BETWEEN ACTORS.** After a harness has selected
MAGIC the next actor's A press opens the ABILITY LIST -- phase SUBMENU, which
the helper refuses -- so the turn is never consumed. Measured: actor 1 owning
**twelve consecutive turns** at `bt_phase=3`, `cb_turn=$42`, `bt_cmd=1`, whole
party alive, round frozen. **It reads as a scheduler stall.** Back out of the
list and walk the cursor home before answering.

**GAME-FIRST DEVELOPMENT IS BINDING FROM M2-F.6 ONWARD, AND M2-F.5's
CLOSURE RATIFIES IT.** The Celestina game is the primary production target and
the **sole Executive playtesting target**; game integration is part of
implementation rather than a follow-on step; **a milestone with no playable
game build is INCOMPLETE**; the placeholder engine demonstration remains an
internal engineering and regression resource; and no Celestina-specific
dependency may enter reusable engine code. 025-E-R1, recorded as binding in
`M2F5_CLOSURE.md` §9.

**TWO GUARDS THAT SHARE AN EXIT THROUGH A `bcs` BOTH RETURN THE CARRY SET, SO
A SHARED `sec` / `rts` ANSWERS "VALID" FOR EXACTLY THE CASES IT REJECTS.**
`bt_cmd_block`'s range checks are `cpx #PTY_MAX / bcs out` and
`cmp #BT_CHAR_COUNT / bcs out`, and the branch is TAKEN with C already set --
so falling into the success path's `sec` was invisible and the failure arm
needed an explicit `clc`. The caller then indexed a per-character table with
whatever `Y` held. **The consequence was reachable and not theoretical**: the
battle command column is redrawn from the DIRTY CHAIN, a frame or more after
`cb_sync_actor` asks for it, so `act_actor` is genuinely `CB_EMPTY` at many
draws -- measured, character 1's menu rendered `ATTACK, ITEM, FLEE, blank,
FLEE, ATTACK` with the cursor glyph on TWO rows at once. **Give a predicate's
failure arm its own `clc`, and never infer the carry from the branch that
reached the label.**

**A REDRAW REQUESTED IS NOT A REDRAW PERFORMED, AND `wait_for_a_turn` RETURNS
ON OWNERSHIP RATHER THAN ON THE PHASE.** `bt_update` services at most one
queued text producer per frame and an actor edge requests three -- the names,
the message and the command column -- so a sample taken the instant a turn is
owned reads the PREVIOUS character's menu. And `bt_begin_anim` draws the column
WITHOUT a cursor for §4.6, so a nudge during playback moves nothing and the
cursor-less form stays on screen. Both produced false failures in one hour:
SKILL "present" for a character with none, and the cursor on no row while
`bt_cmd` was perfectly correct. **Settle the phase AND request the draw before
reading a column.**

**COUNTING BUTTON PRESSES TO REACH A MENU ENTRY EXPIRES THE DAY THE MENU IS
FILTERED, AND IT EXPIRED TWICE IN TWO WORK PACKAGES.** F6-UI-001 made
`battle_open_category`'s "press DOWN cat+1 times" wrong for the ABILITY lists;
026-G-R1 made it wrong for the COMMAND column. The helpers walk until `bt_cmd`
IS the wanted command now (`support.battle_move_to_command`), and
`battle_open_category` RETURNS whether the character has the category rather
than walking somewhere else and opening it. Ten oracles failed before this was
done, every one looking like an engine defect. **In the Lua harness the row is
resolved from the RENDERED LABELS** -- no new symbol, and the claim becomes the
stronger "the cursor marks the row whose label is the selected command". The
companion trap is the WRAP: a five-row column wraps upward to row 4, so
`CMD_COUNT - 1` looks for the cursor on a blank row.

**A MUST-PASS KEY THE DEFECT LEGITIMATELY BREAKS IS A MISCLASSIFICATION, NOT A
WEAK ORACLE.** `cmdcursorrow` listed the whole `HostCommandVisibility` class as
must-pass while the patch removes the very `cmp bt_cmd` that class pins, and
the sweep reported NOT PROVEN. The class contains BOTH compiler-side tests
(which the control must not affect) and a source-level detector (which it
must). Name the detectors in the must-fail half and the compiler-side tests
individually in the must-pass half -- the inverse of the `btstalecur` lesson,
where a must-FAIL key named something the defect could not reach.

**AND A HARNESS CAPTURE NAMED AFTER THE WRONG ROSTER IS A PACKAGING PROBLEM,
NOT A HARNESS ONE.** `qualify_world_battle.lua` slugs its per-actor screenshots
`rowan/sable/briar/wren`, hard-coded, so a Celestina run writes
`iface-command-rowan.png` for CELESTINA. The harness is deliberately LEFT ALONE
-- `M2F_EXECUTION_ARCHITECTURE_QUALIFICATION.md` cites those CRCs by name and
editing an accepted record to tidy a label is the wrong direction -- and the
playtest package renames them by party slot instead.

**A ROUTINE THAT RESTORES A CLOBBERED REGISTER WHERE IT USES IT HAS NOT
RESTORED IT FOR ITS CALLER, AND 026-D's OWN FIX WAS HALF A FIX.**
`status_apply` stashed the target across `range_reject` -- which leaves X at
zero -- and reloaded it at **`have_dur`, where the status is WRITTEN**. That
protects every `sta cb_st_*, x` in the routine and leaves the two post-roll
refusals, a spent retry budget and the far more common "the roll missed",
returning **X = 0** to the caller. `do_apply`'s very next line is
`jsr reso_mark`, on the strength of a comment saying nothing between the two
touches X. So **a probabilistic status that MISSED sent the mark application
to combatant 0**: it read a party member's `cb_mark_meta`, found no pending
bit and returned, leaving the real target's bit raised and **no mark rolled
for at all** -- and had combatant 0's bit been raised it would have MARKED a
party member. Measured on the Celestina ice line: FROST's slow is 40%, so
**9 of 13 landed hits never reached the mark roll** and one application in
thirteen, where ~7 is expected, read as a broken application path. **FLAME
carries no status, so the fire line always worked and FROST is the only
mark-applier with a probabilistic one** -- which is why only the ice
walkthrough could find it. The reload is now immediately after the draw:
`ldx` leaves C and A alone so neither refusal test moves, `certain:` reaches
`have_dur` with X already valid, and the change is **size-neutral**. The
oracle is the PENDING BIT's lifecycle -- raised by `reso_evaluate`, it must be
consumed by `reso_mark` in the same entry -- because every status, damage,
message and retirement oracle passed throughout. **Ask what a routine does to
the REGISTERS at EVERY exit, not at the exit you were thinking about.**

**A HARNESS PREMISE THAT A MENU ROW IS USABLE EXPIRES THE DAY THE LIST IS
FILTERED.** `qualify_world_battle.lua` dispatched "row 0" of MAGIC; after
F6-UI-001 that is the character's first SPELL rather than the first entry of
its authored list, and for BRIAR it is **BLAZE at 9 MP, which BRIAR cannot
afford**. `abil_affordable` refuses PRE-COMMIT and consumes no turn -- correct
behaviour -- so `bt_phase` stayed at TARGET with `act_stage` 0 and **seven
checks failed on a working build**. The harness DISCOVERS an affordable row
now and says plainly when the acting character can afford none, which is a
statement about content. Same shape as 026-F-R2's "a refused cast consumes no
turn".

**A MENU ROW NUMBER IS NOT AN ADDRESS ANY MORE: IT IS `(category, row)`.**
`support.ability_menu_position` and `ability_at_menu_position` are the two
definitions, read from the GENERATED split so no test carries a copy of the
classification rule, and `submenu_row_matching` returns the pair. A relative
walk between two abilities is also gone -- they need not share a command, so
`abs(single - group)` DOWN presses inside one list reach whatever happens to
be there.

**THE COUNT SENTINEL MUST NOT BE A NUMBER A ROW CAN TAKE.** `BT_SUB_COUNT` was
`bt_sub_ability`'s "give me the count" sentinel first, and `bt_menu_draw`
iterates **six** rows -- so row 4 asked for the count and got it back as an
ability id, rendered as MAGIC's fifth and sixth rows reading `RALLY 8MP` and
`MEND  3MP`. `AB_EMPTY` cannot collide, because a row indexes four slots. And
the row BOUND belongs inside the resolver after the sentinel test: removing it
let rows 4 and 5 read the next (character, category) block, so a character
with no skills rendered a SKILL list of `BLAZE 9MP` and `MEND  3MP`.

**EN001-B IS ACCEPTED AND INTEGRATED.** The approved Thorn Hare replaces the
placeholder GRUB's artwork **in the Celestina game only** -- the engine
demonstration and every isolated fixture keep the placeholder, and that is
asserted rather than assumed. `tools/stage_en001_hare.py` DERIVES the
game-owned sheet from the engine's plus `mask.json`, and `--check` runs from
the game suite on every gate.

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

**EMPTY TERRAIN PUBLISHES NOTHING, AND `ACT_NO_REF` IS NOT "NO TARGET".**
`ACT_NO_REF` means *an NPC whose authored reference is zero*; a press facing
open ground publishes **no event at all** — `act_result` stays `ACT_NONE` and
`act_flash` stays 0, which
`test_a_press_facing_empty_space_publishes_no_target` asserts. So a BUFFERED
press made while walking across open ground is buffered correctly, held for
the whole step, consumed at the movement-completion boundary, and publishes
nothing — which looks exactly like broken buffering. Measured: `act_pending`
read 1 for ten consecutive frames and cleared at `player_step == 0` with
`act_result` zero throughout. **A buffered-interaction test needs a real
target**: arrive facing an NPC, step away onto the tile the route came from,
then walk back in and press A while that inbound step is in flight.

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

**"IS THIS AN ABILITY" ASKS TWO QUESTIONS AND `abil_current` IS THE ONE PLACE
THAT ASKS BOTH.** `act_ability` is zeroed at battle initialization and cleared
to **ZERO** at retirement -- a value that is **IN RANGE** -- so any dispatch
that consults the index without first testing whether `act_kind` is MAGIC or
SKILL reads ability 0, which on this content is FLAME. BPI-002's first build
did exactly that and **every ordinary ATTACK drew fire magic's bloom, in red,
for 47 frames**, on a build where every table in the package was correct.
`abil_current`'s own header predicts it in as many words -- "would read ability
0 -- FLAME -- and pay 4 MP for a sword swing" -- and it was reproduced anyway.
**It is in bank 5 and invariant 11 forbids the call from bank 4**, so the pair
is read again there: the `status_confused_p` / `cb_sync_actor` case, with both
sites comparing the same generated constants and a host test holding them
together.

**THE SPRITE PATTERN TABLE HAS ELEVEN SPARE TILES, NOT NINETEEN, AND THE
BUDGET CHECK IS WHAT SAYS SO.** Forty poses at six tiles each is 240, plus two
indicators and three Resonance sigils is 245 of the 256 a tile index can name
-- and 4,096 bytes is **exactly** 256 tiles, because MMC3's R2-R5 map precisely
the sprite pattern table and **there is no fifth window to add**. BPI-002's
work package A assessment said nineteen and the compiler corrected it in one
build: `"40 frames and 17 icons encode to 4112 bytes, over the 4096-byte sprite
pattern table at CHR units 16..19"`. Nothing had rebuilt the artifact between
writing the figure and sizing a sheet against it. With the nine effect frames
it is now **254 of 256, two spare**.

**ALL THE CELLS OF AN EFFECT FRAME SHARE ONE TILE, AND THAT IS WHAT MAKES AN
OUT-OF-RANGE TILE UNREPRESENTABLE.** The feasibility prototype gave each cell
its own tile, so the stride was `frame * cells` -- and a family drawing more
cells than its shape's artwork provides reads straight past the end of that
shape into the next one. `BT_FX_SKILL` draws three cells from a shape with no
per-cell artwork at all and would have done precisely that, silently,
rendering a perfectly plausible wrong frame. With the tile shared the only
index is the frame, which `bt_fx_frames` bounds -- and the runtime loses a
multiply.

**`bt_mark_pos_any` IS THE RIGHT ANCHOR TO REUSE AND IT IS NOT THE SUBJECT'S
POSITION.** It answers where a SIGIL goes: eight pixels above a selection
cursor that sits **off the creature's right edge**. An effect drawn at the raw
anchor therefore sits beside its subject, and the RENDERED FRAME is what showed
it -- the attack chevron appeared above and to the right of the GRUB it struck,
with every OAM entry correct and every oracle passing. The correction is a
per-family bias in the emitted layout, which costs nothing because the layouts
are bank 6 bytes. **THE VERTICAL BIAS IS DERIVED AND EXACT AND THE HORIZONTAL
ONE CANNOT BE**: the compiler puts the cursor four pixels above the vertical
centre, so `+8` centres an 8-pixel cell for every creature size, while the
horizontal equivalent would need `-w*4 - 4` -- -20 for a 32-pixel creature and
-44 for an 80-pixel one. **-24 is a compromise, not a fit**, and it is recorded
as one.

**A HARNESS THAT WAITS ON ONE ACTION IS WAITING ON A SCHEDULER IT IS NOT
DRIVING.** `qualify_world_battle_fx.lua`'s first version pressed one party turn
and watched a fixed 600-frame window; it measured **zero effect sprites on a
build where five families plainly draw**. The trace said why: the turn was
consumed (`act_actor` 0 -> 255 across one A press) and `bt_phase` stayed at
MENU for the whole window, after which the NEXT actor owned an interactive turn
and nothing pressed anything. Drive every turn the scheduler offers, as
`world-battle-anim`'s own loop does. Same family as 026-F-R2's "a refused cast
consumes no turn".

**AN EFFECT'S OAM ENTRIES ARE NOT PIXELS, AND THE ONE-FRAME OAM LAG IS NOT A
DEFECT.** OAM holds the PREVIOUS frame's composition, so the frame on which
playback ends still shows what the sprite pass built while the phase was ANIM.
**One** trailing frame is that lag -- the `ppubuf_len`-at-a-frame-boundary trap
in another costume -- and two would be an effect outliving its action. Both
`EmulatedActionEffects` and `world-battle-fx` use that bound and say so.

**A `BT_TILE_*` CONSTANT IS NOT IN THE LUA PRELUDE, BECAUSE IT IS NOT AN
ADDRESS.** A Mesen harness that needs one must MIRROR it as a literal, the way
`qualify_world_battle_anim.lua` mirrors `BT_ANIM_FRAMES` -- and the mirror must
be pinned by a host test, because a new indicator shifts every effect frame and
the item would then watch the Resonance sigils instead and report "an ordinary
ATTACK put no effect sprite in OAM at all", which reads as an engine defect.

**A CONTROL MAY NOT USE A CONSTANT ITS TARGET BANK CANNOT SEE.**
`break_fx_flat_palette.py` pinned the palette to `BT_ICON_PALETTE`, which is
emitted to `world_battle_data.inc` -- the DATA include that only `battle.s` may
include. `Symbol 'BT_ICON_PALETTE' is undefined`, reported as `BUILD FAILED`,
which says nothing about the oracle. Use a literal and say which real value it
is and why.

**AND `nohup <cmd> &` INSIDE A BACKGROUNDED TOOL CALL DETACHES THE WORK FROM
THE NOTIFICATION.** The wrapper exits immediately, the completion notice
describes the wrapper, and the script is still running -- which looks exactly
like a run that finished with a truncated log. Let the harness background the
command itself.

**A FIXED LIST OF "NOT A PARTY SPRITE" TILES EXPIRES THE DAY ANOTHER SPRITE
KIND IS ADDED, AND THE TEST THAT HAD ONE SAID SO ITSELF.**
`test_every_party_size_composes_the_right_sprite_count` excluded
`BT_TILE_IND_CURSOR` and `BT_TILE_IND_MARK` by index and its own comment
warned that "a future test should not reintroduce this conflation" for the
Resonance mark. BPI-002 added **nine** more sprite tiles and a party of three
then composed **20 "party" sprites where 18 were expected**, two of them the
attack slash. **The complete gate found it and nine targeted suites passed on
it.** The boundary is DERIVED now: the asset compiler lays the sprite sheet out
as poses, then indicators, then effect frames, then sigils, so every party pose
tile is below the FIRST indicator and `tile < BT_TILE_IND_CURSOR` cannot be
broken by a tenth sprite kind.
