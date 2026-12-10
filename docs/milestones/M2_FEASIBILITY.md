# M2 architecture feasibility assessment

**Assignment 016 §3 and §6-§10.** An assessment. **No combat is implemented,
the accepted world-engine runtime is unchanged, and no stage below is
authorised** — §11's stop condition.

Memory and NVRAM are in `M2_MEMORY_LEDGER.md`; this covers the objective,
PRG banking, the battle scene, the combat resource model, audio timing, and
the proposed stages.

**[M]** = measured on the accepted production ROM `2e14dbc3…`. **[L]** = from
the linker map. **[D]** = derived by counting instructions in the source.
**[E]** = estimate. §10 requires the distinction and it is kept everywhere.

---

## 1. The objective, and what it must not break

**A reusable traditional turn-based NES JRPG combat engine for a four-member
player party**, compatible with the existing exploration engine and with
future dialogue, inventory, equipment and progression systems.

Four things constrain every option below, and none is negotiable:

| | |
|---|---|
| **invariant 3** | the NMI must not write an MMC3 register |
| **invariant 11** | code in a switchable bank may only execute while that bank is in window A (`$8000`) |
| **invariant 4** | the main thread must not write a PPU register while rendering is enabled — queue it, or go through forced blank |
| **`Q_BUDGET_WORLD` = 84** | the per-frame VRAM byte budget, enforced at runtime by `stream_queue_bytes` |

And one measured margin: **111 cycles** of vertical blank remain at the
animated-water bank write. **A sampled minimum, not an allowance** — §5.

---

## 2. What already exists and is reusable

The single most useful result of this assessment. **Three proven modules are
already written and are NOT linked into the production target**, and a battle
scene needs all three.

| Module | Size [L] | In the production ROM? | What it gives a battle |
|---|--:|---|---|
| **`src/runtime/text.s`** | **326 bytes** (316 code + 10 rodata) | **no** | **a working text renderer.** The production ROM has none |
| `src/runtime/save.s` | 287 bytes | **no** | the two-slot record scheme — M3's subject, see the memory ledger §4 |
| `mmc3_prg_ram_on` / `_readonly` / `_off` | in bank 63 | **yes** | NVRAM gating |

**The text renderer is the find.** `M1F_ASSESSMENT.md` and CLAUDE.md both
record that the production ROM has no text renderer and that nothing can be
reported on screen — true, and it is a *linking* decision rather than a
missing capability. The diagnostic ROM's renderer is proven by the whole M0
suite and costs **326 bytes of bank 63's 4,953-byte free run** [L].

**Where its font must go, and this is not arbitrary.** The renderer writes
nametable tile indices, so its glyphs must be in the background pattern
table, PPU `$0000-$0FFF`:

* **R0's window (CHR units 0-1) is wrong.** `water_tick` switches R0 among
  banks 0, 8, 10 and 12, so a font there would have to be duplicated into
  every animation bank — four copies, and a fifth the day a frame is added.
* **R1's window (CHR units 2-3) is right.** R1 never changes [M: the stress
  harness asserts R1-R7 never drift], the window is **2,048 bytes and
  entirely zero-filled**, and the authored tileset uses only tile indices
  0-38 — so indices 128-255 are free for glyphs.

**Everything else a battle needs from the engine is reusable unchanged:**

| Reused as-is | Why it needs no change |
|---|---|
| `metasprite.s` and the `oam_dirty` handshake | **the only OAM writer, and a second DMA path must not be added.** A battle composes metasprites the same way exploration does |
| the NMI handler, `wait_frame`, the VRAM queue | scene-agnostic: it flushes bytes and publishes scroll |
| `fade.s` | the approved twelve-frame ramp is exactly what an encounter transition wants |
| `mmc3.s`, the bank shadow | mapper ownership is unchanged |
| `ppu.s`, forced blank, palette loading | a battle scene loads palettes the same way |
| the asset compiler's CHR and sprite pipeline | enemy artwork is a sprite set |

---

## 3. PRG banking — §6

### 3.1 The position

| | | |
|---|--:|---|
| bank 62, fixed | **1,507 bytes free**, one run `$DA1D-$DFFF` | [L] |
| bank 63, fixed | **5,138 free**: `$EBA7-$FEFF` (4,953) and `$FF41-$FFF9` (185) | [L] |
| banks 2-61, switchable | **480 KiB** | **no code can execute from them today** |

`stream.o` alone is **2,855 bytes** [L] — 29.3% of all fixed-bank code — which
is why §6's own suggestion is the right one: **put the battle subsystem in
switchable banks and do not relocate timing-critical world-engine routines.**
Moving the streamer would put the most timing-sensitive code in the project
behind a new, unqualified addressing mechanism to recover space that a new
subsystem can simply not occupy.

### 3.2 What the windows are already doing — [M]

**This is the constraint a banking design must be built around, and it is
easy to miss.**

`world_configure_banks` sets **bank 0 → window A (`$8000-$9FFF`)** and
**bank 1 → window B (`$A000-$BFFF`)** once per scene load, and **nothing
changes them for the rest of the scene.** Window A holds the compiled
**tileset** and window B the **maps**; `column_metatile`, `row_metatile`,
`world_palette_at` and `player_terrain_at` all read through them.

Therefore:

* **a banked call must restore window A**, and `mmc3_banks[6]` is the
  authoritative shadow to restore it from — no separate tracking needed;
* **a banked call is NOT safe from inside the streamer.** Those routines are
  mid-way through reading the tileset through window A; swapping it under
  them would return garbage. Banked calls are safe **at the scene or mode
  level** — once per frame, from the fixed banks, before or after the
  exploration subsystems run;
* **a banked battle subsystem cannot read the tileset through window A while
  it is resident in window A.** It has window B, or it must copy what it
  needs first. For a battle that does not stream terrain, window B is
  sufficient.

### 3.3 Interrupt safety — [M], and it is better than expected

**The NMI is window-agnostic.** It executes entirely from bank 63, which is
fixed, and it reads no resource through either window: `queue_flush` reads the
queue in RAM, `input_poll` reads `$4016`, `apu_tick` touches the APU.

So **an NMI during a banked call is harmless** and the handler needs no
save/restore — which is fortunate, because **invariant 3 forbids it writing an
MMC3 register at all.**

**The condition this rests on must become a rule:** *no code in a switchable
bank may ever be called from the NMI, and the NMI must never read through
window A or B.* Both hold today. A future audio driver in the NMI reading
sequence data through a window would break it, and that is a thing to forbid
in advance rather than discover.

### 3.4 A minimal convention [E/D]

Sketched to cost it. **§6 forbids implementing it and nothing below was
written.**

```
; far_call -- X = target bank, ptr = target address. IN A FIXED BANK.
        lda mmc3_banks + 6      ; the outgoing window-A bank, from the shadow
        pha
        txa
        jsr mmc3_set_prg_a
        jsr call_via_ptr        ; jmp (ptr), returning here
        pla
        jsr mmc3_set_prg_a      ; restore whatever was resident
        rts
```

| | |
|---|--:|
| **stack per nesting level** [E] | **~5 bytes** — 1 saved bank + 2 for the call into the stub + 2 for the inner call |
| nesting affordable against measured stack use | **ample**: 12 bytes observed of 256 [M]; 20 levels is ~100 bytes |
| `mmc3_set_bank` cost | **41 cycles** in its body, **46** through `mmc3_set_prg_a`'s `ldx`/`jmp`, **52** including the caller's `jsr` [D: counted instruction by instruction from `src/hardware/mapper/mmc3.s`, with `mmc3_select` and `mmc3_banks` in zero page] |
| **far-call round trip** | **MEASURED AT 184 CYCLES [M]** by M2-A — flat, min = median = max. The estimate below was 130; see `BANKED_EXECUTION.md` §9 |
| ~~estimated round trip~~ | ~~130 [E]~~ — **superseded. The estimate was 41% low**, because it counted two bank switches and the stub but not the callee's own work or the `jsr`/`rts` pairs between them |
| one per frame against the production idle slack | **~2.8%** of 4,644 [M] |
| **one per combatant per frame, ten combatants** [E] | **~1,300 cycles, 28% of the idle slack — too expensive** |

**Recommendation: one far call per frame, at the scene level.** The battle
subsystem gets control once per frame and runs to completion inside its bank;
it does not call back out per combatant. The per-frame cost is then noise and
the convention stays trivial.

**Resource access from a banked bank:** the battle's own data — enemy
statistics, formations, spell tables — should live **in the same switchable
bank as the code that reads it**, reachable directly at `$8000` with no
window juggling at all. That is the simplest arrangement available and it
removes the window-B question entirely for everything except shared tables.

### 3.5 Recommendation

| | |
|---|---|
| **put the battle subsystem in switchable banks 2-61** | 480 KiB, and it needs none of bank 62's remaining 1,507 bytes |
| **keep the trampoline in bank 63** | 4,953 bytes free there; the stub is tens of bytes |
| **do not relocate any world-engine routine** | especially not the streamer |
| **link `text.s` into the production target** | 326 bytes of bank 63, and it is already proven |
| **forbid banked code and windowed reads in the NMI** | as a written rule, before an audio driver makes it tempting |
| **mapper ownership unchanged** | R0 remains the water animation's, R1-R7 must never drift, R6/R7 remain the resource windows |

---

## 4. Battle scene architecture — §7

### 4.1 Separate scene, or a mode in the world application?

| | **A: a separate battle scene** | **B: a mode inside the world application** |
|---|---|---|
| encounter entry | fade, tear down exploration, load the battle scene | fade, switch a mode byte, keep exploration resident |
| exploration-state preservation | **must be explicit**: save map, metatile, facing — 4 bytes [E] | implicit; nothing is torn down |
| scene-specific memory ownership | **clean**: the battle overlay is the battle's | **unclear**: both sets of state are live at once, so no overlay is possible |
| memory available for combat | **~210 estimated in a 533-byte overlay** [E/M] | **35 bytes without spending the reservation**; ~547 with |
| graphics and interface | its own scene load, its own palettes, its own CHR | must coexist with a loaded map's nametables |
| turn execution | a self-contained main loop in a switchable bank | interleaved with `player_update`, `stream_update`, … |
| victory / defeat | ends the scene; return re-enters exploration | a mode change |
| **return to exploration** | **a scene load — 825,256 cycles, 27.7 frames of forced blank** [M] | immediate |
| OAM publication | `load_scene` flushes OAM before unblanking, which the existing code already does | continuous |
| future audio | a battle theme is a scene property; clean boundary | needs its own mode plumbing |

**Recommendation: A, a separate battle scene.**

**The deciding reason is memory, and it is quantified.** Mode B keeps the
streamer's 533 bytes of exploration working memory live throughout combat,
which leaves combat the 35-byte surplus — or the whole reservation, spent with
nothing recovered. Mode A makes the overlay of `M2_MEMORY_LEDGER.md` §3
possible, which roughly doubles the memory available. §7 asks for the simplest
architecture **capable of supporting the intended gameplay**, and B is simpler
only until it runs out of room.

**The cost of A is honest and it is the return journey:** re-entering
exploration costs a full `load_scene`, measured at **825,256 cycles — 27.7
frames, of which 27 are a black screen** because rendering is off. For a
random encounter that is a visible pause after every battle.

**Three mitigations, in order of preference [E]:**

1. **Cover it with the approved fade.** Twelve frames out and twelve back is
   already the transition presentation the owner selected; a black interval
   inside it is what a fade is for. This likely needs no new work at all.
2. **Reload only what changed.** Returning to the *same* map at the *same*
   metatile could in principle skip the map load and re-stream the nametables
   only — but that is an optimization of `load_scene`, which is accepted,
   qualified code. **It must not be attempted speculatively**; it needs its
   own measurement and its own authorization.
3. **Do nothing.** 27 frames is under half a second. For a 30-60 minute
   demonstration this may simply be acceptable, and finding out costs nothing.

### 4.2 What A needs that does not exist

| New interface | Why | Size [E] |
|---|---|---|
| a battle scene loader | `load_scene` is a *map* loader: it calls `world_load_map`, `stream_prepare_scene`, `camera_init`. A battle needs palettes, CHR, a static background and no streaming | ~400 bytes |
| an encounter trigger | nothing generates encounters. Terrain-based or step-count-based, in `demo.s`'s replaceable layer | ~100 bytes |
| the return point | 4 bytes of persistent state: map id, metatile x/y, facing | 4 bytes |
| a battle main loop | turn execution; **in a switchable bank** | ~1-2 KiB |
| interface rendering | windows, numbers, names — on top of the reused `text.s` | ~500 bytes |
| a number formatter | `text.s` draws strings; HP and damage need decimal conversion | ~120 bytes |

**Everything else is reuse.** The scene lifecycle's hard-won rules carry over
unchanged, and two of them must be restated because a new scene type is
exactly where they would be lost:

* **`load_scene` must flush OAM before unblanking.** `OAM_DMA_NOW` is the one
  definition and the NMI shares it. Omitting it reintroduces a one-frame flash
  of the previous scene's sprites — a defect the owner found by playing and
  that a full round of automated qualification passed over.
* **`demo_redraw` indicates a REQUESTED redraw, not a completed scene**, and
  the `ppu_mask` shadow is not proof that a frame has rendered. Any battle
  readiness check must use the ROM's own state the way `wait_ready` does.

### 4.3 What exploration data need not stay resident

§7 says not to assume it must, and it must not:

* **the map** — a battle does not read terrain. Window B can hold battle data
  instead;
* **the nametables** — overwritten by the battle background;
* **the streamer's 533 bytes** — the overlay;
* **the entity table's 101 bytes** — combatants are not movement entities
  (`M2_MEMORY_LEDGER.md` §2).

**What must survive:** the return point (4 bytes), the party's persistent
state (~124 bytes), and the shared runtime — OAM shadow, VRAM queue, NMI
state, mapper shadow.

---

## 5. Preliminary combat resource model — §8

**Every figure is an estimate [E].** §8 calls these feasibility categories,
not approved mechanics, and **enemy capacity, formulas and presentation are
not finalized.** The purpose is to establish whether the shape fits, and it
does.

### 5.1 Per-combatant state

| Field | Bytes | Note |
|---|--:|---|
| HP current / maximum | 2 + 2 | 2 bytes allows up to 9,999, conventional for the genre |
| MP current / maximum | 1 + 1 | 0-255 |
| level | 1 | |
| attack / defence / speed / magic | 4 | one byte each |
| status-effect bitmask | 1 | |
| equipment: weapon / armour / accessory | 3 | ids into ROM tables |
| class or sprite-set id | 1 | |
| experience | 2 | up to 65,535 |
| **persistent per player character** | **18** | |
| **× 4 party members** | **72** | |

| Battle-only, per combatant | Bytes |
|---|--:|
| turn-order slot and initiative | 2 |
| status-effect timers, 4 × 1 | 4 |
| target index | 1 |
| animation state and frame | 2 |
| screen position x / y | 2 |
| damage accumulator | 1 |
| **per combatant** | **12** |
| **× 10** (4 players + up to 6 enemies [E, not final]) | **120** |

| Enemy instance, beyond the shared 12 | Bytes |
|---|--:|
| species id | 1 | 
| HP current | 2 |
| **× 6** | **18** |

Enemy *definitions* — maximum HP, statistics, resistances, reward, artwork —
live in **ROM**, in the battle's own switchable bank, not in RAM.

### 5.2 Battle machinery

| Item | Bytes [E] |
|---|--:|
| turn queue (10 entries) and index | 12 |
| the action in flight: actor, kind, item/spell id, target, phase, timer | 8 |
| menu and cursor state | 10 |
| interface and message state | 40 |
| outcome: result, experience earned, rewards | 8 |
| **sub-total** | **78** |

### 5.3 Totals, against the measured budget

| | Bytes [E] | Where |
|---|--:|---|
| **persistent** (party 72, inventory 32, flags 16, return point 4) | **~124** | internal RAM, non-overlaid — **against the 547, requiring approval to spend the reservation** |
| **battle working memory** (120 + 18 + 78) | **~216** | **the 533-byte exploration overlay** [M] |
| **remaining internal RAM** | **~423 of 547** | |
| **remaining overlay** | **~317 of 533** | available to a dialogue system later |
| enemy and spell tables, formulas, artwork | — | **ROM**: 480 KiB switchable, 242 KiB CHR |

**The shape fits with substantial margin**, and the margin comes from the
overlay rather than from the reservation. That is the result worth carrying
into the review: **the memory question is answered by scene separation, not by
spending RAM.**

### 5.4 What is NOT estimated here

Deliberately, because §8 forbids finalizing them: enemy capacity beyond "up
to 6 [E]", any combat formula, turn-order rules, the number of status effects,
spell counts, battle presentation, animation timing, and the
sprites-per-scanline consequences of a given enemy layout. **The last of those
is a real constraint and not an estimate**: four 16×16 metasprites is the
scanline limit [M], the player included, so an enemy formation's *vertical*
arrangement is bounded by the same rule the overworld obeys.

---

## 6. Audio and timing — §9

### 6.1 The binding figure

**111 cycles of vertical blank remain at the animated-water bank write** [M] —
the minimum of 1,308 observations across the production route and synthetic
states 0, 1 and 9 at sixteen phase offsets each, and in **every** workload the
minimum coincides with the 48-byte queue drain of a row-streaming frame.

**It is a sampled minimum and a cliff, not an allowance.** §9 retains it as a
binding integration concern and this assessment treats it as one.

For context [M]: the whole NMI handler runs **1,275 cycles at the median and
2,049 at its worst**, the worst always on a 48-byte row crossing. That figure
**overstates the vertical-blank cost by about 610 cycles**, because
`input_poll`, `apu_tick` and the frame counters run after the last PPU
register write (invariant 5).

### 6.2 Three arrangements [E]

| | **A: driver in the NMI** | **B: driver on the main thread** | **C: split** |
|---|---|---|---|
| where | after `apu_tick`, inside the handler | after `wait_frame`, in the main loop | register writes in the NMI, sequencing on the main thread |
| **what it spends** | **the 111 cycles** | **the main thread's idle slack** | a few cycles of vblank, the rest of the frame |
| tempo stability | **best** — locked to the frame | good — the main loop is frame-locked by `wait_frame` | best |
| risk | **pushes the water bank write out of vblank and the picture tears** | competes with the worst row-streaming frame, which already uses ~87% of its idle slack | more moving parts |
| requalification | `measure_water_vblank.py` **must** be re-run; `break_water_timing.py` must keep failing | `frame_budget.py` complete-frame accounting | both |

**Observation, not a recommendation:** a typical NES driver's per-frame tick
is *hundreds* of cycles, so **arrangement A as stated does not fit** — 111 is
not enough. The realistic candidates are B, or C with only the register writes
in the handler.

**And the water animation is the thing that yields, not audio.** §9 states
that animated terrain remains subordinate to gameplay and audio. The options
if audio needs vblank are, in order: move the water write later in the main
loop (it is *immediately* after `wait_frame` today because one line earlier
put it mid-visible-frame [M]); reduce its frequency; or drop it. **None is
authorised now, and §9 forbids relocating it during this assessment.**

### 6.3 What must be requalified when audio arrives

From `M1E_QUALIFICATION.md` §10, unchanged: NMI execution duration, audio
processing, VRAM queue processing, mapper ownership, CHR bank allocation,
background tileset layout, frame-counter semantics. The operative gate is
`tools/measure_water_vblank.py`, which fails on a rendering-enabled write
outside vblank **and** on observing no animation updates at all; the control
`tools/break_water_timing.py` must keep failing.

**And the rendered-tearing exception travels with the feature.** Rendered-frame
tearing verification has not passed; it is replaced by instruction-level
mapper timing qualification under an explicit architectural exception, and
**the reason Mesen's output is indistinguishable from a deliberately mistimed
build remains unknown.** Audio work that changes NMI timing inherits that gap.

### 6.4 One constraint to write down now

**The APU frame IRQ and the DMC IRQ stay disabled** (invariant 7); the PPU NMI
is the only interrupt source. A driver wanting the frame IRQ for tempo reopens
that invariant, and **`$2007` must never be read with the DMC enabled** — a
DMA collision causes three extra reads on the 2A03 and would silently corrupt
a CHR or nametable readback.

---

## 7. Recommended M2 stages and approval gates — §10

Each stage ends at a gate, produces evidence, and **does not begin until the
previous one is accepted.** The ordering is by dependency: every stage's
decisions are inputs to the next.

| Stage | Delivers | Gate asks |
|---|---|---|
| **M2-0** resource and scene architecture feasibility checkpoint | **this assessment and `M2_MEMORY_LEDGER.md`** | the five decisions below |
| **M2-A** the banked-code convention | the trampoline, a hello-world subsystem in a switchable bank, a far-call cost **measured** rather than estimated, and a negative control that proves a missing bank restore is caught | does the convention hold under the NMI, and is the measured cost what §3.4 estimated? |
| **M2-B** the text renderer in production | `text.s` linked, its font in R1's window, numbers formatted, a committed test that a string renders | does it cost the 326 bytes [L] predicted, and is R1 still drift-free? |
| **M2-C** persistent party state | the ~124 bytes allocated per `M2_MEMORY_LEDGER.md` §5.1, with the reservation spent **by approval**, and the ledger updated to measured figures | is the measured allocation what was approved? |
| **M2-D** the battle scene shell | encounter entry, a static battle screen, the return journey, exploration state preserved and restored — **no combat** | is the return cost acceptable, measured, and does OAM publication hold? |
| **M2-E** the exploration/battle overlay | the linker-enforced overlay, the overlay clear, and a negative control that aliases them deliberately | is the recovered memory what was measured, and does the control fail? |
| **M2-F** turn execution | the turn system, actions, targeting, outcomes | does the frame budget hold with a full battle running? |
| **M2-G** qualification and closure | the full gate, Mesen, determinism, a resource ledger reconciled against the linker | the usual |

### The five decisions M2-0's gate is asking for

1. **May the 512-byte reservation be spent?** Without it M2 has 35 bytes and
   cannot proceed. `M2_MEMORY_LEDGER.md` §1.2.
2. **Approach B — the exploration/battle overlay — or A, plain allocation?**
   Recommended: **B's allocation, reached in stages**, with A's plain
   allocation first (M2-C) and the overlay separately qualified (M2-E).
   Recommended scope: **BSS-only, 447 of the 533 bytes**, leaving zero page
   plainly allocated.
3. **A separate battle scene, or a mode?** Recommended: **a separate scene**,
   on the memory argument of §4.1, accepting the 27-frame return cost and
   covering it with the approved fade.
4. **Is the banked-code convention of §3.4 the right shape?** Recommended:
   **yes, one far call per frame at the scene level**, battle code and battle
   data in the same switchable bank.
5. **Where does audio run?** Not decidable yet, and §6.2's finding is the
   input: **111 cycles is too few for a driver in the NMI**, so the answer is
   B or C and the water animation is what yields if anything must.

### What is explicitly out of scope for all of M2

Carried from the project's standing scope: dialogue content, a desktop editor,
PAL support, custom mapper hardware, story, a general-purpose
entity-component framework, a configurable transition-effects framework, and
**the production save system, which is M3's** — M2 needs persistent state in
RAM, not committed saves (`M2_MEMORY_LEDGER.md` §4.4).

**And one thing that is not a stage:** extracting a reusable framework.
`demo.s` is the replaceable layer, decision record 0002 required the
decoupling that exists, and **a framework must not be extracted before a
second game exists to generalise against.** A battle subsystem is a second
*scene*, not a second game.

---

## 8. Estimates, and how far they should be trusted

§10 requires the distinction, so here it is in one place.

**Measured [M] or from the linker [L]** — these are facts about the accepted
ROM: 547 free internal RAM bytes in two runs; 166 / 567 / 512 / 256 allocation;
**533 bytes of exploration-only working memory**; **12 bytes of stack use
observed of 256**; 1,507 and 5,138 free fixed-bank bytes; 480 KiB switchable;
242 KiB CHR; `text.s` 326 bytes; `stream.o` 2,855 bytes; `load_scene` 825,256
cycles; production idle 4,644 cycles; queue peak 48 of 84; **111 cycles of
vblank**; NMI 1,275 median / 2,049 worst.

**Derived [D]** — counted from source, not run: a bank switch is **52
cycles** including the caller's `jsr` (41 in `mmc3_set_bank`'s body, 46 through
`mmc3_set_prg_a`).

**Estimated [E]** — every combat byte figure, the far-call round trip of ~130
cycles, the new-code sizes of §4.2, and the ~6-enemy capacity. **These are the
numbers most likely to be wrong**, and the stage plan is arranged so that each
is replaced by a measurement before anything depends on it: M2-A measures the
far call, M2-C measures the party allocation, M2-D measures the return
journey, M2-E measures the overlay.

**M1-D.0's fourth acceptance condition applies to every measured figure
here:** sampled cycle and depth measurements are not an exhaustive worst case.
