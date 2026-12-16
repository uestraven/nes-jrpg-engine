# Bank-switched execution: the far-call ABI and its ownership rules

**The living description of `src/world/farcall.s`.** Published for assignment
017 §4 and §10.

It is the **minimum** convention, deliberately. There is one entry point, one
calling convention, and no relocation, overlaying or paging of anything that
already exists. §4 asks for a simple bounded convention rather than a
general-purpose banking framework, and this is the smaller of the two.

---

## 1. Why it exists

| | |
|---|--:|
| fixed-bank code space, banks 62 and 63 | 16,384 bytes, **9,765 used** |
| free in bank 62 | 1,507, one run |
| free in bank 63 | 5,112, two runs |
| **switchable banks 2-61** | **480 KiB, and no code could execute from them** |

Invariant 11 requires code in a switchable bank to run only while that bank is
in window A (`$8000-$9FFF`). Every switchable bank is linked at `$8000`, so
the code exists and is addressable — what did not exist was a safe way to put
a bank there and take it away again. This is that.

**It does not relocate any world-engine module**, which §4 forbids and which
would be the wrong trade anyway: `stream.o` is 2,855 bytes and the most
timing-critical code in the project.

---

## 2. The ABI

```
In      far_bank    the target PRG bank, 2..61
        far_addr    the target address, $8000..$9FFF, little endian
        tmp0-tmp7   arguments, by the ordinary main-thread scratch contract
        Y           an argument, if one register is enough

Out     A           whatever the callee returned in A
        C           whatever the callee returned in C -- PRESERVED
        Z, N        reflect the returned A, NOT the callee's own Z and N
        X, Y        CLOBBERED

Owns    far_retv    one byte, far_call's alone
```

Call it with an ordinary `jsr far_call` after setting the three bytes.

### A and X are not argument registers

**That is a consequence, not a preference.** `mmc3_set_prg_a` runs *before*
the callee and clobbers both. **Y survives the switch**, so Y is the one
register argument available; anything more goes in `tmp0`-`tmp7`, which is how
the rest of this codebase passes arguments anyway.

### C is preserved, and that is useful

`sec`/`clc` is this codebase's idiom for a boolean return —
`stream_queue_bytes` already works that way. Nothing between the callee's
`rts` and `far_call`'s `rts` touches the carry: `sta`, `pla`, `jsr`, `lda` and
`mmc3_set_bank`'s whole body are carry-transparent.

**Z and N are not preserved**, because the final `lda far_retv` sets them from
the return value. That is usually what a caller wants — `jsr far_call / beq`
tests the result — but a callee that signals in Z must use C instead.

---

## 3. Ownership and clobber rules

### What the callee may do

* **read its own bank's data at `$8000-$9FFF`.** Code and the data it reads in
  the same bank is the simplest arrangement and the one to prefer: no window
  juggling at all;
* **call fixed-bank services in banks 62 and 63 with an ordinary `jsr`.** Both
  are always mapped;
* **use `tmp0`-`tmp7` as its own scratch**, by the existing contract that
  callers own them;
* **make further far calls.** §4's nesting policy is §4 below.

### What the callee may not do

| Forbidden | Why |
|---|---|
| read the tileset through window A | the tileset is what the call switched **out**; it is not resident |
| write any MMC3 register | mapper ownership is unchanged — §6 |
| rely on A or X on entry | `mmc3_set_prg_a` clobbers both before it runs |
| be called from the NMI | §5. This is the condition the whole convention rests on |

### Scratch ownership

| | |
|---|---|
| `far_bank`, `far_addr` | the **caller's**, set immediately before the call, not live across it |
| `far_retv` | **`far_call`'s own.** No caller or callee may use it |
| `tmp0`-`tmp7`, `cnt0`, `cnt1` | unchanged: callers own them, callees may clobber them. **`far_call` itself touches none of them** |
| the outgoing bank | **on the stack.** Not a variable — §4 |

---

## 4. Nesting

**Safe, and the reason is that the outgoing bank lives on the stack.** A
variable would be overwritten by an inner call and the outer call would restore
the wrong bank — which is the obvious way to write this and is wrong.

`far_retv` *is* a variable and is nesting-safe for the opposite reason: it is
written only **after** the callee has returned, so an inner call has finished
with it before an outer call touches it.

| | measured |
|---|--:|
| **stack per nesting level** | **5 bytes** |
| with an NMI in flight | **15 bytes** |
| the extra 10 | the handler's: 3 interrupt frame, 3 A/X/Y pushes, and its own internal nesting |

The 5 bytes are the saved bank (1), the `jsr` to the thunk (2) and the
callee's own `jsr` to a fixed-bank service (2).

**There is no nesting-depth limit in the code.** The bound is the stack page,
and the figure to budget against is **15 bytes per level**, not 5: an NMI can
arrive at any depth. `evidence/m2a-farcall/farcall.txt` is the measurement.

**Do not treat M1's 12-byte historical stack figure as an exhaustive bound**
(§7). It was sampled on a build with no banked execution at all.

---

## 5. Interrupt safety

**An NMI during a far call is harmless, including during the bank-switching
sequence itself.** That rests on three properties of the handler, all of them
already invariants:

1. **it executes only from fixed banks** — it is linked into bank 63 and
   reaches nothing else;
2. **it reads no resource through window A or window B** — `queue_flush` reads
   RAM, `input_poll` reads `$4016`, `apu_tick` touches the APU;
3. **invariant 3: it writes no MMC3 register.** This is what makes the
   `$8000`/`$8001` bank-select/bank-data pair safe without masking interrupts,
   and it is why an NMI landing **between** those two writes cannot corrupt
   the switch.

It follows that the handler **preserves the banked execution context by doing
nothing**: it saves A, X and Y, touches none of `far_bank`, `far_addr` or
`far_retv`, and leaves window A alone.

**Exercised, not argued** — §5 requires it. Measured over 400 frames:

| | |
|---|--:|
| NMIs during banked execution | **99** |
| **NMIs inside the bank-switching sequence** | **7** |
| far calls that failed any check | **0** |
| R6 unrestored after a call | **0** |

### This is a constraint on future work

**No code in a switchable bank may ever be called from the NMI, and the NMI
must never read through a PRG window.** Both hold today. An audio driver
reading sequence data through window A would break the convention for
everything that uses it — and an audio driver in the NMI is the obvious next
claimant on that handler.

---

## 6. Mapper ownership — unchanged

| Register | Owner | A far call |
|---|---|---|
| R0 | the water animation, `water_tick` | must not touch |
| R1 | the background CHR window | must not touch |
| R2-R5 | the sprite CHR windows | must not touch |
| **R6** | window A: the tileset, normally | **switches it and restores it** |
| R7 | window B: the maps | **must not touch** |
| `$A000` mirroring, `$A001` NVRAM protect | as before | must not touch |

**Intentional temporary residency versus mapper drift** — §5 asks for the
distinction and it is checked at both moments:

* **during** the call, R6 holds the target bank. That is the point;
* **after** it, R6 holds the tileset bank again. R6 still holding the target
  would be drift, and both `probe_tick` and `probe_stress` count it as a
  failure in the ROM itself, not only in the host.

Measured over 400 frames: R6 was the probe bank on **every** instruction
executed in window A and the tileset bank after **every** one of 8,598 calls;
R7 never left the map bank; R0 took only asset-compiler-approved banks; R1-R5
never moved.

---

## 7. Valid ranges, and why they are not checked

| | |
|---|---|
| `far_bank` | **2..61.** Bank 0 is the tileset and bank 1 the maps — resource banks, not code. 62 and 63 are fixed and already reachable with an ordinary `jsr` |
| `far_addr` | **`$8000`..`$9FFF`.** Every switchable bank is linked at `$8000` and window A is 8 KiB |

**Neither is checked at run time, deliberately.** A check would cost cycles on
every call to catch a programming error, and the range is a property of the
call site rather than of the data. What stands in for it:

* **`HostBankedExecutionAbi`** checks the documented constants against the ROM
  configuration — that `FAR_BANK_LAST` really is `prg_bank_count - 3`, that
  the address range really is one bank;
* **`tools/break_farcall_wrong_bank.py`** demonstrates what an out-of-range
  bank does: it executes `$FF` filler and the independent oracle rejects the
  answer;
* **a build-time assertion** excludes the one *hardware* hazard, which a
  runtime check could not: the NMOS 6502 reads `jmp ($xxFF)`'s high byte from
  `$xx00`, so `farcall.s` asserts `far_addr` does not straddle a page.

**Known limitation, recorded in §8.**

---

## 8. Known limitations

1. **No runtime validation of `far_bank` or `far_addr`, and a wrong bank is
   worse than wrong data.** §7 gives the reasoning and the three things that
   stand in for it. **A wrong target bank is UNCONTROLLED EXECUTION**: the CPU
   runs whatever bytes are there with no defined behaviour and no diagnostic.
   §10.4 — and note the earlier claim that `$FF` *jams* the CPU was wrong.
2. **NESTED CALLS ARE NOT QUALIFIED.** The design is safe — §4 — but no
   nested call has ever executed, so production code must not nest until
   nesting is explicitly qualified. §10.2. The stack budget is 5 bytes per
   level plus 10 once for an NMI, not 15 per level. §10.3.
3. **X and Y do not survive the call.** A convention that preserved them would
   cost about 35 more cycles and three more stack bytes; nothing needs it yet.
4. **One far call per frame is the qualified cadence.** 184 cycles is about
   **4.0%** of the production idle slack; ten per frame would be 40% and is
   not qualified. §9.
5. **The convention is qualified on a test-only build.** The production ROM
   contains the trampoline and no caller, so the *shipped* `far_call` has
   never executed in a shipped build. That is the honest status and it is
   deliberate: M2-A implements the convention, and M2-D is the first thing
   that will call it.
6. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here.

---

## 9. Cost, and the cadence that follows from it

| | measured |
|---|--:|
| **what a caller pays for the convention** | **149 cycles** — 143 of trampoline plus the caller's 6-cycle `jsr`. §10.1 |
| probe round trip, for comparison | 184 — includes 41 cycles of the probe's own work |
| round trip with an NMI inside | up to 871, of which the handler is most |
| MMC3 register writes per call | **4** — two switches, each a `$8000` and an `$8001` |
| stack: per nesting level | **5 bytes, accumulating** |
| stack: the NMI, **once** | **10 bytes**, so depth *n* is 5*n* + 10. §10.3 |
| **fixed-bank code** | **26 bytes** |
| **persistent RAM** | **4 bytes** |

**184 cycles is flat**, which is what a convention with no data-dependent
branches should be, and is itself a useful property: a far call's cost does
not depend on what it calls.

### The cadence

| Calls per frame | Cycles a caller pays | Against the **144-cycle unreserved margin** |
|--:|--:|---|
| **1** | **149** | **already over it** — must be charged to the 4,500-cycle reservation |
| 5 | 745 | 5.2× the unreserved margin |
| 10 | 1,490 | **10× — not qualified** |

**THE PERCENTAGE-OF-IDLE FRAMING IS WITHDRAWN.** §10.5: the 4,644-cycle
measured idle is **not** unreserved capacity — the 4,500-cycle future-system
reservation sits inside it, leaving **144 cycles** unreserved. Both the 2.8%
estimate and the 4.0% correction measured against the wrong denominator.

**SUPERSEDED BY 023-D §4 (EX11): UP TO TWO SEQUENTIAL SCENE-LEVEL FAR CALLS
PER LOGICAL ITERATION ARE APPROVED** -- bank 4 for the battle presentation,
then bank 5 for conditional scheduler and resolver servicing. Measured on the
M2-F.3 production candidate: 203 of 240 iterations make one call and 37 make
two (`bt_update` at bank 4 `$836D`, then `cb_entry` at bank 5 `$8212`), costing
149 cycles on 15.4% of iterations with zero missed deadlines. **The mandatory
limits are unchanged and all hold: nesting depth 1, no third scene-level call,
no unauthorized mapper write, no missed deadline.**

The original recommendation, which the above replaces, read:

**Recommendation: one far call per frame, at the scene level.** A banked
subsystem gets control once per frame and runs to completion inside its bank;
it does not call back out per entity. **It is not free** — 149 cycles exceeds
the unreserved margin and is charged to the reservation — but it is a single
known cost rather than a per-entity one.

**And a far call is NOT safe from inside the streamer.** `column_metatile`,
`row_metatile`, `world_palette_at` and `player_terrain_at` are mid-way through
reading the tileset through window A; swapping it under them would return
garbage. Scene level means scene level.

---

## 10. Corrections recorded by assignment 018 §1

**Five distinctions the M2-A evidence did not draw.** The implementation is
retained unchanged — §1 directs that unless a material defect is established,
and none was.

### 10.1 Trampoline overhead is not the probe round trip

| | measured |
|---|--:|
| prologue: `far_call` entry → the callee's first instruction | **73 cycles** |
| **the probe callee's own execution** | **41** |
| epilogue: the callee's `rts` → `far_call`'s `rts` completing | **70** |
| **trampoline overhead** (prologue + epilogue) | **143** |
| the caller's own `jsr far_call`, which the 184 excluded | **6** |
| **WHAT A CALLER PAYS FOR THE CONVENTION** | **149 cycles** |
| complete probe round trip, for comparison | **184** |

**Only 149 generalises.** The 184-cycle figure includes 41 cycles of this
probe's arithmetic and excludes the caller's `jsr`; a different callee gives a
different round trip and the same overhead. **Every published use of 184 as
"the cost of a far call" is corrected to 149.**

### 10.2 Nested far calls are DESIGNED safe and NOT QUALIFIED

The design argument stands: the outgoing bank is on the stack, so an inner
call cannot destroy an outer call's restore. **But no nested call was ever
made.** The probe calls one level deep, 6,374 times; depth 2 has never
executed.

**Production code must not nest far calls until nesting is explicitly
qualified.** §1 requires the restriction and forbids claiming measured
support. The earlier text said "nesting is safe" without that distinction.

### 10.3 Stack accounting: frames accumulate, the NMI pays once

**The earlier "budget 15 bytes per level" was wrong.** It added the handler's
frame to every level, which double-counts: only one NMI is in flight at a
time.

| | |
|---|--:|
| per nesting level, accumulating | **5 bytes** |
| the NMI's contribution, **once**, at whatever depth it arrives | **10 bytes** |
| so depth *n* with an NMI possible | **5n + 10 bytes** |

One level with an NMI is 15, which is what was measured — the error was in the
generalisation, not the measurement. Three levels is **25**, not 45.

### 10.4 An invalid target bank is UNCONTROLLED EXECUTION

**Not "an inherent CPU jam caused by opcode `$FF`".** That claim was wrong
twice over: `$FF` is `ISC abs,X`, an undocumented instruction that *executes*
rather than halting, and a filler bank is a stream of them rather than a
single opcode.

What is true: **the CPU executes whatever bytes are there, with no defined
behaviour and no diagnostic.** In a `$FF`-filled bank that is a long run of
undocumented instructions; the verification emulator raises on the first one,
which is why `break_farcall_wrong_bank.py` needed a decoy before it could
discriminate. On real hardware the outcome is undefined and may or may not
recover. **Uncontrolled execution** is the accurate description and the
reason the range matters.

### 10.5 The 4,644-cycle idle figure is not unreserved capacity

**It is measured idle, and the 4,500-cycle future-system reservation sits
inside it.** Unreserved margin is **4,644 − 4,500 = 144 cycles**.

So expressing a cost as a share of 4,644 overstates the room available, and
the honest arithmetic is sharper than the old framing:

| | |
|---|--:|
| what a caller pays for one far call per frame | **149 cycles** |
| **unreserved margin on the measured production frame** | **144 cycles** |

**One far call per frame already exceeds the unreserved margin.** It must be
charged to the 4,500-cycle reservation — which is what the reservation is
for, and which is a decision to take explicitly rather than a cost to hide in
a percentage. **The "4.0% of idle slack" framing is withdrawn.**

---

## 11. M2-F.1: bank 5, and the second call per compose

Assignment 022-C. **The convention now has a second production consumer, and
the first that executes from a bank other than 4.**

| | |
|---|---|
| bank | **5**, `COMBAT_BANK`, linked at `$8000` like every switchable bank |
| contents | `src/world/combat.s` and nothing else — `cb_initialize`, **530 of 8,192 bytes** |
| caller | `battle_init_combat`, bank 63, **18 bytes**, plus one 3-byte `jsr` |
| cadence | **once per `battle_compose`**, which is once at battle entry and once per recomposition — NOT per frame |

**Before M2-F.1, banks 2–61 held 491,520 bytes no code could execute from.**
022-B §3 reserved bank 5 for combat execution and linked a synthetic probe
into it for the dispatcher qualification; 022-C.1 deleted that probe with the
candidates. This is the first real work in it.

### Two sequential far calls in one routine, and why that is not nesting

`battle_compose` sets up two far calls back to back: `cb_initialize` in bank 5,
then `bt_load` in bank 4. **The first returns before the second is set up** —
`far_bank` and `far_addr` are written again between them, which is why the
order of the two blocks is not interchangeable.

**Measured nesting peak 1 across the whole replacement trace**, with a stack
peak of 21 bytes of 256. §8's prohibition is intact: no nested far call has
ever executed, and `combat.s` may not name `far_call`, `far_bank` or
`far_addr` at all — a host test asserts it does not, so the callee cannot
become the first nester by accident.

### What the callee may and may not read

`cb_initialize` runs with **window A holding bank 5** and **window B holding
bank 6**, the battle resource bank — which 022-B.2 maps before
`battle_init_state` precisely because initialization is the first thing to
read a relocated byte. So:

* it reads the compiled enemy definitions through **window B**;
* it reads `pty_*`, `bt_flags` and `bt_sel` from **internal RAM**;
* it writes the combatant model in **internal RAM**;
* it reads **no tileset, no map and no terrain**, which is what makes it safe
  where a far call from inside the streamer would not be.

**Window A legitimately holds bank 0 between far calls**, because `far_call`
restores it from `mmc3_banks + 6` — the exploration resource bank. A frame
boundary can fall anywhere, including inside a call, so the invariant is that
window A is only ever the resource bank, the battle bank or the combat bank.
A measurement tool asserted bank 4 at every boundary once and blamed
`far_call` for a correct restore; `measure_combat_lifecycle.py` carries the
corrected check.

### The trampoline's cost, separated from the callee's

| | cycles |
|---|--:|
| `cb_initialize` at battle entry | 2,156 |
| round trip including the trampoline | 2,320 |
| **trampoline** | **164** |

The 164 is the 149-cycle `far_call` overhead plus the 15 cycles of
`battle_init_combat`'s own register setup. §9's 149 is still the figure that
generalises to another callee; 164 is what *this* caller pays, and the two are
kept apart for the reason 022-A separated 149 from the probe's 184.

**None of it is charged against the exploration reservation.** All of it runs
inside `battle_compose`'s forced blank, with the exploration loop not running
at all.
