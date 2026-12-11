# M2-A implementation report: bank-switched execution

> **ACCEPTED** — assignment 018 §1 records architectural acceptance of the
> far-call implementation, which is retained unchanged.
>
> **AND FIVE EVIDENCE CORRECTIONS, which §1 requires and which change figures
> published below.** `BANKED_EXECUTION.md` §10 is the full record:
>
> 1. **what a caller pays is 149 cycles, not 184.** The 184 includes 41 cycles
>    of the probe's own work and excludes the caller's `jsr`; trampoline
>    overhead is **143** and only that generalises;
> 2. **nested calls are designed safe and NOT QUALIFIED.** No nested call has
>    ever executed; production must not nest until it is qualified;
> 3. **stack frames accumulate at 5 bytes per level and the NMI pays 10
>    ONCE** — depth *n* is 5*n* + 10, not 15*n*. "15 bytes per level" below is
>    wrong;
> 4. **an invalid target bank is UNCONTROLLED EXECUTION**, not an inherent CPU
>    jam caused by opcode `$FF`. `$FF` is `ISC abs,X` and executes;
> 5. **the 4,644-cycle idle figure is not unreserved capacity.** The
>    4,500-cycle reservation sits inside it, leaving **144 cycles** — so one
>    far call per frame already exceeds the unreserved margin and is charged
>    to the reservation. The "4.0% of idle slack" framing is withdrawn.
>
> The sections below are the report as submitted, except where a figure is
> annotated. Measurement evidence:
> `evidence/m2a-farcall/farcall.txt`.

**Assignment 017.** The minimum reusable far-call convention, implemented,
measured and qualified. **No combat mechanics, no memory overlays, no audio,
no production text rendering** — §3, §9 and §10 each forbid one of those and
none was done.

**Measured [M], from the linker [L], derived by counting instructions [D],
estimated [E].** The distinction is kept everywhere, and §7 asks for the
measured results to be compared against M2-0's estimates — §7 below does that,
including where the estimate was wrong.

---

## 1. Architectural decisions recorded — §1

Accepted and now in force:

| Decision | Where it binds |
|---|---|
| Approach B, ordinary allocation first and a BSS-only overlay later | `M2_MEMORY_LEDGER.md` §3; M2-C then M2-E |
| incremental, **explicitly approved** allocation of the gameplay reservation | §4 below: M2-A spends **4 bytes** and says so |
| separate battle scenes | `M2_FEASIBILITY.md` §4.1 |
| NVRAM reserved **exclusively** for future save storage | `M2_MEMORY_LEDGER.md` §4.3 |
| a fixed-bank far-call convention | **this milestone** |
| scene-level banked execution | §7 below: the cadence is measured, not assumed |
| deferred audio architecture | `M2_FEASIBILITY.md` §6 |
| **no stack-page memory reuse** | the 128-byte recovery of `M2_MEMORY_LEDGER.md` §1.3 is **withdrawn** |

**The provisional combat estimates are reconciled as §1 directs: 216 bytes of
battle working memory and 124 bytes of persistent state.** `M2_FEASIBILITY.md`
§5.3 said ~216 and ~124; those are now the figures of record. **Neither is an
approved allocation** and neither was allocated.

---

## 2. What was built

| File | Segment → bank | Size | In the production ROM? |
|---|---|--:|---|
| **`src/world/farcall.s`** | `WORLD2` → **63, fixed** | **26 bytes** [L] | **yes** — it is the deliverable |
| `far_bank`, `far_addr`, `far_retv` in `ram_world.s` | `BSS` | **4 bytes** [L] | **yes** |
| `src/world/bank_probe.s`, driver and service | `WORLD2` → 63 | 109 bytes [L] | **no** |
| the same, banked code and data | `BANK02` → **2, switchable** | **27 bytes** [L] | **no** |
| the same, the decoy | `BANK03` → 3 | 4 bytes [L] | **no** |
| the same, counters | `BSS` | 9 bytes [L] | **no** |

**The trampoline is in a fixed bank and that is not a preference.** A
trampoline in a switchable bank could not restore the bank it switched away
from: the instruction doing the restoring would vanish with the bank. §4 asks
for bank 63 "preferably"; this is the stronger reason.

### The ABI

`docs/architecture/BANKED_EXECUTION.md` is the living description. In brief:

```
In    far_bank, far_addr, tmp0-tmp7, Y
Out   A = the callee's A;  C PRESERVED;  Z/N reflect A;  X, Y clobbered
Owns  far_retv
```

**A and X are not argument registers** because `mmc3_set_prg_a` runs before
the callee and clobbers both; **Y survives**, so Y is the one register
argument. **C is preserved**, which matters because `sec`/`clc` is this
codebase's idiom for a boolean return.

**Nesting is safe because the outgoing bank lives on the stack.** A variable
would be overwritten by an inner call and the outer call would restore the
wrong bank — the obvious implementation, and wrong. `far_retv` *is* a variable
and is safe for the opposite reason: it is written only after the callee
returns.

### Keeping qualification out of the production ROM — §6

§6 asks for this "where practical", and it is: **one Makefile hook and two
`.ifdef` lines.**

* `WORLD_EXTRA` adds `bank_probe.s` in the probe build and is empty otherwise;
* `-DFARCALL_PROBE=1` turns on two conditional call sites in `demo.s`, which
  assemble to nothing without it;
* **PRG bank 2 is `$FF` filler in the production image**, asserted on the
  bytes by `HostBankedProbeIsolation`, with the probe build as the control —
  if bank 2 were filler in both, the check would pass while proving nothing;
* `world.inc` names **no** probe symbol; the call sites `.import` them.

**`::` on the conditional.** ca65 resolves a bare name in a directive against
the current scope and the hooks are inside `.proc main`, so `.ifdef
FARCALL_PROBE` would silently never fire — the same trap that bit `water.s`
and `renderer.s`.

---

## 3. Mapper and interrupt safety — §5

### The NMI's four obligations, all held and all checked on this build

| §5 requires | Status |
|---|---|
| execute only from fixed code banks | the handler is in bank 63 and reaches nothing else |
| read no resources from switchable PRG windows | `queue_flush` reads RAM, `input_poll` reads `$4016`, `apu_tick` the APU |
| **perform no MMC3 register writes** | **asserted on this build**, not assumed: `test_the_nmi_never_writes_a_mapper_register` |
| preserve the banked execution context | it does so **by doing nothing** — it saves A/X/Y and touches no ABI byte or window |

**Invariant 3 is the premise the whole convention rests on.** It is what makes
the `$8000`/`$8001` bank-select/bank-data pair safe without masking
interrupts, so an NMI landing *between* those two writes cannot corrupt the
switch. If the handler wrote a mapper register, no amount of care in
`far_call` would help — which is why it is now asserted rather than inherited.

### Exercised, not argued

§5 requires an NMI during banked execution **and** during the bank-switching
sequence. Over 400 frames:

| | |
|---|--:|
| NMIs during banked execution | **99** |
| **NMIs between the `$8000` and `$8001` writes** | **7** |
| far calls that failed any check | **0** |
| R6 unrestored | **0** |

**Getting this coincidence took two corrections, and both are findings.**

1. **The per-frame hook can never be interrupted.** It runs immediately after
   `wait_frame`, which returns *inside* vertical blank — so the NMI has just
   finished and the 184-cycle round trip is long over. Measured: **0 of 600
   calls interrupted.** A stress burst at the end of the frame's work was
   added for the coincidence.
2. **A fixed-length burst does not work either.** 8 to 39 calls gave
   **14,628 far calls with 0 interrupted**, because the engine's idle slack on
   an ordinary frame is far larger than 39 calls and the burst always finished
   first. The burst now spins until `frame_count` changes, so it *is* the idle
   spin and the NMI necessarily fires inside a call.

**And that correction had a correction.** Spinning on *every* frame halved the
main loop's rate — 100 `water_tick` entries in 200 frames, `missed_count`
100 — and every entry saw an **odd** `frame_count`, so `frame_count & 15 == 0`
was never true and **the water animation silently stopped**. A fixture that
disables a production subsystem is not a fixture of the production engine.
Bursting on one frame in four fixed it; `test_animated_water_still_advances`
pins it so it cannot regress.

### Intentional residency versus mapper drift — §5

Checked at **both** moments, which is the whole distinction:

| | measured over 400 frames |
|---|---|
| R6 on every instruction executed in window A | **bank 2, 100%** — intentional temporary residency |
| R6 after every one of 8,598 calls | **bank 0, the tileset** — no drift |
| R7, window B, the maps | **never left bank 1** |
| R0, animated water | only asset-compiler-approved banks: 0, 8, 10, 12 |
| R1-R5, the CHR mapping | **never moved** |

**The ROM counts drift itself**, not only the host: both `probe_tick` and
`probe_stress` check R6 after every call and increment `probe_r6_bad`.

---

## 4. Resource ledger — §7

### RAM: 4 bytes, explicitly

**§7 forbids spending the gameplay reservation implicitly, so here it is
explicitly.**

| | M1 closure | after M2-A | |
|---|--:|--:|---|
| zero page | 166 | **166** | **unchanged** — `jmp (abs)` takes a 16-bit operand, so `far_addr` gains nothing from page zero, and zero page is the scarcer resource |
| BSS | 567 | **571** | +4 [L] |
| OAM + queue | 512 | 512 | unchanged |
| stack page | 256 | 256 | unchanged — **no stack-page reuse**, §1 |
| **free internal RAM** | **547** | **543** | **−4** |
| **surplus above the 512-byte reservation** | **35** | **31** | **−4** |

`HostBankedExecutionAbi.test_the_abi_ram_cost_is_exactly_four_bytes` asserts
the BSS figure and the 543 that follows, so a fifth byte cannot arrive
unnoticed.

### PRG

| | M1 closure | after M2-A |
|---|--:|--:|
| bank 62, fixed | 1,507 free | **1,507 free** — untouched |
| bank 63, fixed | 5,138 free | **5,112 free** (−26) |
| banks 2-61 | 480 KiB, **no code could execute** | **480 KiB, and now it can.** 0 bytes used by production |
| production ROM total | 16,225 | **16,255** |

**No world-engine module was relocated**, which §4 forbids.

### Test-only, reported separately

§7 and M1-F's precedent both require this kept apart from the production
ledger: the probe build adds **109 bytes** to bank 63, **27** to bank 2, **4**
to bank 3 and **9 bytes of BSS**. None of it is in the production ROM.

---

## 5. Measured costs — §7

`tools/measure_farcall.py`, instruction level, 400 frames.
Evidence: `evidence/m2a-farcall/farcall.txt`.

| | measured |
|---|--:|
| **what a caller pays** | **149 cycles** [corrected by §1: 143 trampoline + 6 for the caller's `jsr`] |
| probe round trip, uninterrupted | **184 cycles** — min = median = max; **includes 41 cycles of probe work** |
| round trip with an NMI inside | up to 871 |
| **stack per nesting level** | **5 bytes** |
| **stack: the NMI's contribution, ONCE** | **10 bytes** — depth *n* is 5*n* + 10 [corrected by §1] |
| **MMC3 writes per call** | **4** |
| fixed-bank code | 26 bytes |
| persistent RAM | 4 bytes |

**184 is flat**, which is what a convention with no data-dependent branches
should be: a far call's cost does not depend on what it calls.

**The two stack figures must not be conflated**, for the same reason as the
cycle figures: an interrupted call's depth includes the handler's own frame.
The 5 bytes are the saved bank (1), the `jsr` to the thunk (2) and the
callee's `jsr` to a fixed-bank service (2); the extra 10 are the handler's
interrupt frame, its A/X/Y pushes and its own nesting.

**§7: do not treat M1's sampled 12-byte stack figure as an exhaustive bound.**
It is not treated as one. That figure came from a build with no banked
execution; the deepest point observed on this build is **19 bytes**, and the
figure to budget against is **15 per nesting level**, because an NMI can
arrive at any depth.

### Against M2-0's estimates — §7

| | estimated [E] | measured [M] | |
|---|--:|--:|---|
| round trip | ~130 | **184** | **the estimate was 41% low** |
| stack per level | ~5 | **5** | correct |
| MMC3 writes per call | 4 (2 switches) | **4** | correct |
| trampoline code | "tens of bytes" | **26** | correct |
| one call per frame, share of idle slack | 2.8% | **4.0%** | **restated: the estimate's 2.8% came from its own 130-cycle figure** |

**Two corrections to my own earlier arithmetic.**

The 130-cycle estimate counted two bank switches at 52 and "the stub's own
work"; it omitted the callee's own `jsr`/`rts` pair, the thunk's `jmp (abs)`
and the restore's `sta`/`lda`. 184 is the measured figure and
`M2_FEASIBILITY.md` is corrected.

And the share of idle slack: **184 of 4,644 is 4.0%, not 2.8%.** The 2.8%
came from the 130-cycle estimate. One call per frame is still negligible; ten
would be **40%** of the production idle slack, which strengthens rather than
weakens the recommendation below.

### The cadence that follows

| Calls per frame | Cycles | Share of 4,644 |
|--:|--:|--:|
| **1** | 184 | **4.0%** |
| 5 | 920 | 20% |
| 10 | 1,840 | **40% — not qualified** |

**One far call per frame, at the scene level.** A banked subsystem gets
control once per frame and runs to completion inside its bank. **And a far
call is not safe from inside the streamer**: `column_metatile`,
`row_metatile`, `world_palette_at` and `player_terrain_at` are mid-way through
reading the tileset through window A, and swapping it under them returns
garbage.

---

## 6. Positive and negative controls — §8

### Positive: 15 emulated tests, all passing

`tests/test_emulated_banked.py`, on the probe build. §6's six demonstrations
plus the ABI's flag contract, interrupt safety, and that the exploration
engine still works.

**The oracle is the PRG image, not the ROM's opinion.** `probe_entry` returns
`probe_table[tmp0 & 7] EOR (Y EOR $5A)` with its table in bank 2; the
expectation is recomputed from that table read out of the PRG image. Reading
it through the mapper would change what the running ROM sees; asking the ROM
to check its own arithmetic would pass whatever it did. **16,794 calls checked
with 0 mismatches.**

### Negative: three controls, each discriminating on both halves

| Control | Must fail | Result | Must still pass | Result |
|---|---|---|---|---|
| `break_farcall_no_restore.py` | the bank is restored | **failed** | the return value survives | **passed** |
| `break_farcall_wrong_bank.py` | the banked routine reads its own bank's data | **failed** | the bank is restored | **passed** |
| `break_farcall_return_context.py` | the return value survives | **failed** | the bank is restored | **passed** |

**Each fails a different thing**, which is what makes them separable: a
control that failed everything would prove only that the suite notices a
broken build.

**The wrong-bank control needed a decoy before it discriminated anything, and
that is a finding about the convention.** Bank 3 was `$FF` filler; `$FF` is
an undocumented opcode, the verification emulator raises on one, and the
control failed *everything* by crashing the ROM before it booted — including
the restore test it was supposed to leave passing. **A wrong target bank is
not a wrong answer, it is a jammed CPU**, because the valid range is not
checked at run time. `bank_probe.s` now puts a decoy at the same address in
bank 3 so the control produces a wrong *answer*.

**And one claim of mine was simply wrong.** The control driver first asserted
that the production ROM's hash was unchanged by each patch. It is not and
should not be: **the trampoline is production code.** What is unaffected is
the production ROM's *behaviour*, because it contains no caller and makes no
far call — which the production regression suite checks, not a hash
comparison.

---

## 6a. Regression and qualification — §8

§8 requires the world renderer, camera, terrain collision, NPC behaviour,
interaction dispatch and animated water to be verified still correct, the
mapper timing qualification retained, and host, emulator and authentic Mesen
tests run. All of it, on the **new** production ROM:

| | |
|---|---|
| **reconciled gate** | **909 / 909**, zero failures, errors, **skips**, missing, duplicated or unexpected |
| the 36 new tests | **873** at M1 closure, **+6** `HostStackDepthTool` (assignment 016, never gated until now), **+8** `HostBankedExecutionAbi`, **+7** `HostBankedProbeIsolation`, **+15** `test_emulated_banked.py` = **909** |
| **authentic Mesen** | **41 items, 1,801 checks, 0 items failed** |
| **mapper-write timing, RETAINED** | **1,308 rendering-enabled R0 writes, 0 outside vertical blank** |
| minimum remaining vblank | **111 cycles** — unchanged from M1 closure |
| per-workload rendering-enabled counts | 734 / 184 / 191 / 199, all non-zero |
| determinism, both targets | **pass** — complete second builds, byte for byte |

**The 111-cycle margin is unchanged**, which is the figure §9 of assignment
016 made a binding integration concern: the trampoline adds no NMI work and
the production ROM makes no far call, so the vertical blank is untouched.

### The other artifacts' hashes moved, and here is why

| | M1 closure | after M2-A | why |
|---|---|---|---|
| `jrpg-engine-demo.nes` | `2e14dbc3…` | **`e61305e9…`** | the 26-byte trampoline and 4 BSS bytes |
| `jrpg-axis-fixture.nes` | `952fd457…` | `2a520187…` | same: they are world builds |
| `jrpg-capacity-fixture.nes` | `05a6f304…` | `4ee59cca…` | same |
| `m0-diagnostics.nes` | `3964603a…` | `00be03a8…` | **by design** — `build_id` tracks the commit and only the diagnostic ROM displays it |

**The diagnostic ROM's CONTRACT is what is preserved, not its hash**, and the
909-test gate is what preserves it.

---

## 7. Updated mapper invariants — §10

**No existing invariant changed.** Two are extended, and the extensions are
constraints on future work rather than new behaviour:

> **Invariant 3 (unchanged, and now load-bearing for banking).** The NMI
> handler must not write an MMC3 register. **This is what makes the
> bank-select/bank-data pair of a far call safe without masking interrupts.**
> It was already required for `water_tick`; it is now also the premise of
> every banked call.

> **Invariant 11 (unchanged, now with a mechanism).** Code in a switchable
> bank may only execute while that bank is in window A. **`far_call` is the
> only sanctioned way to arrange that**, and `far_thunk` must stay in a fixed
> bank.

> **NEW, and it must be written down before an audio driver makes it
> tempting:** *no code in a switchable bank may be called from the NMI, and
> the NMI must never read through PRG window A or window B.* Both hold today.
> An audio driver reading sequence data through a window would break the
> convention for everything that uses it.

**Mapper ownership is otherwise preserved exactly:** R0 is the water
animation's, R1-R5 are the CHR mapping and never move, **R6 is the far call's
for the duration of a call and the tileset's otherwise**, and **R7 is
untouched** — §5 requires R7 be preserved unless separately authorized, and it
was not touched.

---

## 8. Production ROM identity — §10

| | |
|---|---|
| **M1 closure, accepted** | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| **after M2-A** | `e61305e9098373ad13742e47198bb0a2343ee5b46c130b97f76328cd88ca8954` |
| what changed | **the 26-byte trampoline and 4 bytes of BSS. Nothing else** |

**The production ROM changed, and §2 anticipates it: "Do not make M2
implementation changes part of the M1 release tag."** The M1 tag must point at
`e54e4d4` or the consolidation merge of it — **not** at any M2-A commit. The
owner-accepted `2e14dbc3…` remains the M1 artifact and is preserved in
`release-engine/` and `evidence/owner-validation/`.

**No owner playtest is implied.** The added code is unreachable in the
production ROM: there is no caller.

---

## 9. Known limitations — §10

1. **The shipped `far_call` has never executed in a shipped build.** The
   production ROM contains the trampoline and no caller, so the convention is
   qualified **on a test-only build**. That is deliberate — M2-A implements
   the convention and M2-D is the first thing that will call it — and it is
   the honest status.
2. **No runtime validation of `far_bank` or `far_addr`**, and a wrong bank is
   a jammed CPU rather than a wrong answer. §6 above.
3. **No nesting-depth limit.** The bound is the stack page; budget 15 bytes
   per level.
4. **X and Y do not survive a call.** Preserving them would cost ~35 cycles
   and 3 stack bytes; nothing needs it yet.
5. **One call per frame is the qualified cadence.** Ten per frame is 40% of
   the production idle slack and is not qualified.
6. **The probe build is not a faithful timing environment.** Its stress burst
   consumes the idle slack and it misses a deadline on one frame in four by
   design. Its spare-cycle and water-margin figures are **not** the production
   ROM's.
7. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here.
8. **M2-B inherits a text-renderer constraint**, recorded by §9 of the
   assignment and written into `M2_FEASIBILITY.md` §2: the diagnostic renderer
   assumes font tile indices from zero, and production placement in R1's
   window needs explicit index adaptation for glyphs, numeric rendering and
   text-buffer accounting. **The diagnostic implementation contract is
   preserved and no production text rendering was implemented.**
