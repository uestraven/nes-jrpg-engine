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
5. **Queue at most `Q_BUDGET_BYTES` (96) bytes per frame.** That is the measured
   vertical-blank ceiling with OAM DMA also running. The frame timing test is the
   only screen permitted to exceed it, deliberately, to demonstrate the overrun.
   Enforced by `test_every_screen_respects_the_documented_vram_byte_budget` —
   the queue's own 256-byte size does **not** protect the budget.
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
| `Emulated*` | the ROM behaves correctly under a hardware model | `tests/test_emulated.py` |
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

M0-A is complete. **M0 is not complete, and M0-B is not authorised.** Do not
implement map engines, party management, combat, inventory, equipment, character
progression, dialogue, quests, production art or music, a desktop editor, story,
PAL support, or custom mapper hardware. Do not add speculative abstractions for
features that belong to later milestones.

If a change seems to need one of those, it belongs in a decision record and a
conversation with the project owner, not in the code.
