# M2 memory architecture: comparison, ledger and NVRAM feasibility

**Assignment 016 §4 and §5.** A feasibility assessment. **No allocation,
partition or save implementation is authorised**, and nothing in the accepted
world-engine runtime was changed to produce it.

**Measured and estimated are kept apart throughout**, as §10 requires. A
figure marked **[M]** was measured on the accepted production ROM
`2e14dbc3…`; **[L]** comes from the linker map; **[E]** is an estimate and is
labelled as one wherever it appears.

---

## 1. What is actually available

### 1.1 Internal RAM — 2,048 bytes

| Range | Owner | Bytes | |
|---|---|--:|---|
| `$0000-$00A5` | zero page: shared services, scratch, the streamer's hot variables | **166** | [L] |
| `$00A6-$00FF` | **free** | **90** | [L] |
| `$0100-$01FF` | hardware stack | 256 | |
| `$0200-$02FF` | OAM shadow, page-aligned because `$4014` takes a page number | 256 | [L] |
| `$0300-$03FF` | the VRAM update queue | 256 | [L] |
| `$0400-$0636` | world state | **567** | [L] |
| `$0637-$07FF` | **free** | **457** | [L] |
| `$0800-$1FFF` | **mirrors. Not memory** — 6,144 bytes of aliased address space | 0 | |

**547 free, in two runs.** A single allocation must fit one of them, and
**zero-page bytes are not interchangeable with the others** — they are the
cheap addressing mode and the streamer has already taken what it needs.

### 1.2 THE 547 AND THE 35 ARE DIFFERENT NUMBERS

§4 requires this distinction and it is the most consequential sentence in this
document.

| | |
|---|--:|
| free internal RAM | **547 bytes** |
| the protected reservation held for future gameplay systems | **512 bytes** |
| **surplus above the reservation** | **35 bytes** |

**The reservation is not unavailable memory.** It exists *for* gameplay
systems, and §4 states it "may be deliberately allocated following
architectural approval". So:

* **without approval to spend the reservation, M2 has 35 bytes.** That is not
  enough for a four-member party under any model below.
* **with approval, M2 has 547 bytes** and the reservation is consumed rather
  than breached.

Every approach in §3 is costed against **547**, and each one states what it
leaves. **A figure that fits in 547 but not in 35 requires that approval
explicitly**; it must not be presented as fitting the existing budget.

### 1.3 The stack page is almost entirely unused — [M]

`tools/measure_stack_depth.py`, instruction level, 364,302 instructions
across the production route, synthetic states 0, 1 and 9, and boot with its
first scene load. Evidence: `evidence/m2-feasibility/stack_depth.txt`.

| | |
|---|--:|
| **deepest stack use observed, any workload** | **12 bytes of 256** |
| deepest outside the NMI | 10 bytes, in `attr_shift` |
| deepest inside the NMI | 12 bytes, in `read_raw` (`input_poll`) |
| instructions at ≤ 7 bytes of depth | **98.7%** |
| identical across all four workloads | **yes** |

**244 bytes of the stack page are never touched by anything measured.** That
is the largest single block of unused internal RAM in the machine, and it is
larger than the free run at `$0637-$07FF`.

**IT IS NOT FREE MEMORY, AND THE DIFFERENCE MATTERS.** Three reasons, in
order of seriousness:

1. **The measurement is sampled, not exhaustive.** M1-D.0's fourth acceptance
   condition applies: a call chain no workload reaches is not measured. 12 is
   a bound on *observed* use.
2. **Any future system's nesting adds to it.** A battle system's own call
   depth, an audio driver's, and a dialogue system's all push onto the same
   page. A turn executor that recurses or a driver called from the NMI could
   plausibly double the figure.
3. **Overflow is silent and catastrophic.** The 6502 stack pointer wraps
   within the page: push past `$0100` and the next push lands at `$01FF`,
   quietly overwriting the oldest return address. There is no fault.

**Recommendation [E]: treat `$0180-$01FF` (128 bytes) as the stack and
`$0100-$017F` (128 bytes) as allocatable**, which is **more than ten times the
observed depth** and leaves 128 bytes recoverable. **Conditional on a
runtime guard**: a canary byte at `$0180` checked once per frame, reported
like `str_overflow` is. Without the guard this is an unbounded risk for a
one-time 128-byte gain, and should not be taken.

### 1.4 PRG and CHR — [L]

| | | |
|---|--:|---|
| bank 62, fixed | **1,507 bytes free**, one run `$DA1D-$DFFF` | 81.6% full |
| bank 63, fixed | **5,138 free in two runs**: `$EBA7-$FEFF` (4,953) and `$FF41-$FFF9` (185) | 37.3% full |
| banks 2-61, switchable | **480 KiB unallocated** | **no code can execute from them** — §6 of `M2_FEASIBILITY.md` |
| CHR units 14-255 | 242 KiB unallocated | ample for battle artwork |

---

## 2. Exploration-only working memory — the overlay opportunity

**Measured by attributing every `.res` in `src/world/ram_world.s` to a
subsystem, reconciled against the linker's 166 / 567 / 512 split.** [M/L]

| Subsystem | zp | BSS | Total | Meaningful during a battle? |
|---|--:|--:|--:|---|
| **streamer** (`str_*`, `attr_*`) | 47 | 352 | **399** | **no** |
| row buffers (`row_buf_top/bot`) | 0 | 64 | **64** | **no** |
| camera (`cam_*`, `view_*`) | 18 | 0 | **18** | **no** |
| scene scratch (`scene_tmp`) | 0 | 16 | **16** | **no** |
| loaded-map cache (`map_*`) | 14 | 0 | **14** | **no** |
| transitions (`trans_*`, `fade_*`) | 0 | 11 | **11** | the **fade** is reusable; the trigger state is not |
| renderer scratch (`row_ptr`, `rend_*`, `vram_*`, `mt_index`) | 7 | 0 | **7** | **no** |
| arrival state (`entry_*`) | 0 | 4 | **4** | **no** |
| **sub-total, unambiguously exploration-only** | **86** | **447** | **533** | |
| occupancy counters (`occ_*`) | 0 | 12 | 12 | diagnostic counters |
| interaction (`act_*`) | 0 | 6 | 6 | semantics differ in battle |
| NPC management (`npc_*`) | 2 | 0 | 2 | no |
| **entity table** (`ent_*`) | 5 | 96 | **101** | **undecided — see below** |
| metasprite (`ms_*`, `oam_*`) + OAM buffer | 7 | 0 (+256) | 263 | **yes, reused as-is** |
| runtime/shared (NMI, frame, `tmp*`, `ptr`, pad, mapper, PPU shadows) + queue | 49 | 0 (+256) | 305 | **yes, reused as-is** |

**The headline [M]: 533 bytes of internal RAM hold exploration working memory
that means nothing during a battle** — 352 of it the attribute-streaming
machinery (`attr_shadow` 128, `attr_mirror` 128, `attr_buf` 64, `attr_stage`
16, `attr_stage_part` 16), 64 the row buffers.

**That is more than the 547 free.** An overlay that reuses it roughly
**doubles** the memory a battle scene can work with, and it is the single
largest lever available.

**§4 says not to assume combatants must use the existing entity table, and
they should not.** The table is 12 bytes per slot for *movement* — metatile
position, sub-tile offset, step counter, walk timer, pose, facing — of which a
turn-based combatant needs almost nothing. 101 bytes buys 8 slots of the wrong
shape. A battle roster wants different fields (§8 of `M2_FEASIBILITY.md`) and
should be its own table **inside the battle overlay**, where it costs nothing
from the 547.

---

## 3. The three approaches

Each is costed against the **547** of §1.2, and each states the approval it
needs.

### Approach A — internal RAM only

Every byte of combat state gets its own address. No sharing, no NVRAM.

| | |
|---|---|
| **persistent state** [E] | party: 4 × ~18 = **72**; inventory ~34; equipment in the party record; progression/flags ~16 → **~122** |
| **scene-specific working memory** [E] | battle roster 4 + 6 combatants × ~12 = **~120**; turn queue ~12; action in flight ~8; target/menu/cursor ~10; interface and message state ~40 → **~190** |
| **zero page** [E] | ~24 of the 90 free: a turn executor wants indexed access to the roster |
| **ordinary RAM** [E] | ~288 of the 457 free |
| **stack** [M/E] | 12 observed + a battle executor's own nesting; **no change to the page** |
| **expected remaining** | **~547 − 312 ≈ 235 bytes** |
| **complexity** | **lowest.** No linker changes, no overlay discipline, no new failure mode |
| **data integrity risk** | **lowest.** Nothing aliases anything |
| **approval needed** | **spending the 512-byte reservation** — 312 ≫ 35 |

**Verdict: viable, and it is the baseline.** It fits, with ~235 bytes spare
for dialogue, inventory UI and audio. Its weakness is that it spends the whole
reservation on one system and leaves nothing for a second surprise.

### Approach B — internal RAM with mutually exclusive overlays

Exploration working memory and battle working memory share the same addresses.
Enforced by the **linker**, not by convention: two memory areas with the same
start address in the generated `ld65` config, one segment each, and a build
that fails if either outgrows the region.

| | |
|---|---|
| **persistent state** [E] | the same **~122**, in non-overlaid RAM |
| **scene-specific working memory** [E] | the same ~190, **inside the overlay** — costing **0** from the 547 |
| **zero page** [E] | the overlay must cover zero page too (86 of the 533 is zp), which is where the discipline gets hard: `str_*` zero-page variables would be aliased by battle variables |
| **ordinary RAM** [E] | ~122 persistent only |
| **stack** [M/E] | unchanged |
| **expected remaining** | **~547 − 122 ≈ 425 bytes**, plus the 533-byte overlay fully used |
| **complexity** | **moderate.** Linker config generation, an overlay-clear at every scene change, and tests that a stale pointer cannot read the other overlay |
| **data integrity risk** | **real and specific:** a pointer or counter left over from exploration reads battle bytes, or the reverse. The failure is silent and looks like a logic bug anywhere in either system |
| **approval needed** | spending **~122** of the reservation — still ≫ 35 |

**Mitigations that make B defensible:**

1. **Zero the overlay on entry to each scene.** 533 bytes is about 2,700
   cycles with a simple loop — well inside the forced-blank window a scene
   load already uses (825,256 cycles [M]).
2. **A build-time assertion that the two overlay segments do not fit
   simultaneously**, so nobody can quietly make them coexist and then depend
   on it.
3. **A negative control** in the project's established style: alias one
   overlay onto the other deliberately and assert a test notices.

**Verdict: the best memory position, at a cost in discipline.** It is the only
approach that leaves a large margin after combat is built.

### Approach C — B plus cartridge NVRAM

Approach B, with some state moved to the 8 KiB at `$6000-$7FFF`.

| | |
|---|---|
| **persistent state** [E] | party, inventory, equipment and progression in NVRAM: **~122 bytes of 8,192**, with room for a hundred times more |
| **scene-specific working memory** [E] | the overlay as in B; NVRAM could also host interface scratch |
| **zero page** [E] | least pressure of the three: pointers into NVRAM, not copies |
| **ordinary RAM** [E] | near zero beyond the overlay |
| **stack** [M/E] | unchanged |
| **expected remaining** | **~500+ bytes of internal RAM**, nearly the whole reservation intact |
| **complexity** | **highest.** §4 below: the write-protect decision is not a detail |
| **data integrity risk** | **highest, and of a different kind** — a crash or reset mid-write can damage state the player cannot recover |
| **approval needed** | an NVRAM partition, which §5 does not authorise |

**Verdict: premature.** It solves a problem the other two do not have — M2
needs ~122 bytes of persistent state and internal RAM has 547. The NVRAM's
value is for a **save system**, which is M3's subject, not for relieving
pressure that does not yet exist.

### Recommendation

**Approach B, with Approach A's allocation as the fallback**, and C deferred
to the save system.

| | |
|---|---|
| **recommended** | **B** — persistent state in dedicated RAM, battle working memory in an overlay against the streamer's 533 bytes |
| why not A | it spends the entire reservation on one system; a second surprise would have nowhere to go |
| why not C | it takes on save-integrity risk to solve a shortage that does not exist, and §5 does not authorise a partition |
| **the decision B actually needs** | whether the **zero-page** part of the overlay (86 bytes) is worth its discipline, or whether the overlay should be BSS-only (447 bytes) and zero page allocated plainly. **BSS-only is the safer first step** and recovers 447 of the 533 |

**A staged path exists and is preferable to choosing now:** implement A's
allocation first, measured and working; introduce the BSS-only overlay as a
separate, separately-qualified change once battle memory is known rather than
estimated. §10 of `M2_FEASIBILITY.md` proposes exactly that.

---

## 4. Cartridge NVRAM feasibility — §5

### 4.1 What exists

| | |
|---|---|
| hardware | **8 KiB battery-backed PRG RAM at `$6000-$7FFF`**, ordinary load/store, no banking |
| currently used by the production ROM | **nothing** |
| gating | `$A001`: **bit 7 chip enable, bit 6 write protect**. Boot leaves `$C0` — enabled and **write-protected** |
| existing routines | `mmc3_prg_ram_on`, `mmc3_prg_ram_readonly`, `mmc3_prg_ram_off` — **already written and in the production ROM's bank 63** |
| existing record format | `src/runtime/save.s`, **287 bytes** [L], a proven two-slot scheme — **not linked into the production target** |

**Invariant 8 is the contract M2 must keep: reset must never write
`$6000-$7FFF`.** A player's save survives power-on and reset, and there is a
test for it.

### 4.2 THE WRITE-PROTECT BIT IS NOT AN INTEGRITY GUARANTEE

**This is the finding that shapes the whole partition question**, and it comes
from the project's own banking contract rather than from reasoning:

> NESdev records that many mapper-4 implementations omit the write-protect
> bits entirely, and that some emulators ignore them to avoid conflicting with
> MMC6. The diagnostic therefore reports the write-protect check as
> **informational**: a FAIL means writes were not blocked, which may be a
> property of the board rather than a fault.

So `$A001` bit 6 is **defence in depth on boards that implement it** and
nothing at all on boards that do not. **Integrity must come from the record
format**, and the existing scheme already provides it: magic, format version,
sequence number, length, payload, 16-bit checksum, and a **validity marker
written LAST**, with the target slot's marker cleared **first**. A power loss
at any point leaves the target slot detectably invalid and the other slot
intact — **single-fault tolerant, not journalling**, and `save.s` says so in
its own header.

### 4.3 Four regions, and the one trade that decides the layout

§5 asks for separate regions. A partition that keeps them separate [E]:

| Region | Size [E] | Protect while running | Purpose |
|---|--:|---|---|
| **A. committed save data** | 2 × 1 KiB slots | **protected except during a commit** | the player's game: party, inventory, progression, position |
| **B. save metadata and integrity** | 64 bytes | with its slot | magic, version, sequence, length, checksum, validity marker — **the marker written last** |
| **C. persistent gameplay state** | 512 bytes | **unprotected** if written during play | state that must survive a scene change but not a power cycle |
| **D. temporary working memory** | up to 4 KiB | **unprotected** | battle scratch, interface buffers |

**And here is the trade.** Regions C and D require the write-protect lifted
**for the whole session**, which is exactly the protection that currently
guards region A. The choice is therefore:

* **keep the protect on and lift it only for commits** — then NVRAM is
  **save storage only**, and C and D do not exist; or
* **lift it for the session** — then NVRAM can be working memory, and region
  A's only defence is the record format of §4.2.

**Recommendation [E]: the first.** Keep `$A001 = $C0` except during a commit.
NVRAM becomes the save system's and nothing else's.

**Why:** internal RAM has 547 free bytes against M2's ~122 bytes of persistent
state. Regions C and D buy capacity that is not short, at the cost of removing
the one hardware protection the save has — and on a board that does implement
bit 6, that protection is real. **Do not trade a real protection for unneeded
capacity.**

### 4.4 What a save system inherits, and what it must add

| Reusable as-is | Must be new |
|---|---|
| `mmc3_prg_ram_on` / `_readonly` / `_off` | the production record layout: multi-slot, versioned, migration-capable |
| the write ordering: clear marker, write body, write checksum, write marker last | a format that holds a party, inventory, equipment, progression and position rather than a 16-byte test payload |
| the two-slot single-fault-tolerant scheme | a commit policy: at save points, on a timer, or on transition |
| the 16-bit checksum | a version-migration path |
| the reset-time no-write contract and its test | a save-corrupted-on-boot recovery path, and a test that exercises it |

**`save.s` says of itself: "THIS IS NOT THE PRODUCTION SAVE SYSTEM… The
production format belongs to M3."** That remains the right place for it. M2
needs *persistent state in RAM*, not *committed saves*; conflating them would
pull M3's subject into M2 and take on its integrity risk early.

---

## 5. Proposed persistent and scene-specific memory ledger

**Proposed. Not allocated.** Sizes marked [E] are estimates and §8 of
`M2_FEASIBILITY.md` derives them. The point of this table is the *shape* — what
is persistent, what is scene-specific, and therefore what can be overlaid.

### 5.1 Persistent: survives a scene change

| Item | Bytes [E] | Where | Why persistent |
|---|--:|---|---|
| party roster, 4 × ~18 | **72** | internal RAM, non-overlaid | HP, MP and progression carry across battles |
| inventory, ~16 slots × 2 | 32 | internal RAM, non-overlaid | |
| party/progress flags | 16 | internal RAM, non-overlaid | |
| the exploration return point (map, metatile, facing) | 4 | internal RAM, non-overlaid | **the one piece of exploration state a battle must preserve** |
| **sub-total** | **~124** | | **against the 547, with approval to spend the reservation** |

### 5.2 Scene-specific: valid only inside its own scene

| Item | Bytes [E] | Overlay |
|---|--:|---|
| battle roster: 4 players + up to 6 enemies × ~12 | **~120** | **battle** |
| turn order queue and index | 12 | battle |
| action in flight (actor, kind, id, target, phase, timer) | 8 | battle |
| target selection and menu cursor state | 10 | battle |
| interface and message state | ~40 | battle |
| status-effect timers | ~20 | battle |
| **battle sub-total** | **~210** | **against the 533-byte exploration overlay** |
| the streamer, camera, map cache, row buffers, scene scratch | **533** [M] | **exploration** |

**The overlay region must be sized by the larger of the two, which is
exploration's 533** — so battle's ~210 fits with ~320 bytes of the overlay
unused, available for a dialogue system's own scene memory later.

### 5.3 Unchanged and shared by both scenes

| Item | Bytes | |
|---|--:|---|
| OAM shadow | 256 | [L] |
| VRAM update queue | 256 | [L] |
| runtime/shared: NMI, frame counters, scratch, pad, mapper and PPU shadows | 49 | [L] |
| metasprite state | 7 | [L] |
| hardware stack | 256, of which **12 observed** | [M] |

**`metasprite.s` and the `oam_dirty` handshake are reused unchanged.** CLAUDE.md
is explicit that anything writing OAM goes through them and that a second DMA
path must not be added — that applies to a battle scene exactly as it applies
to exploration.

---

## 6. What this assessment does not decide

* **No allocation is made.** Not one byte of `ram_world.s` changed.
* **No NVRAM partition is defined**, and §5 does not authorise one.
* **No overlay mechanism is implemented**, and the linker configuration is
  untouched.
* **The stack-page recovery of §1.3 is a recommendation with a precondition**
  — the canary guard — and is not proposed for M2's first stage.
* **Every byte figure for combat state is an estimate [E]** derived in §8 of
  `M2_FEASIBILITY.md`. The measured figures are the current engine's, and they
  are marked [M] or [L].
