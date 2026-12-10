# The M1 world engine, end to end

**Status: consolidated architecture documentation, published for assignment
015-A §10.** It describes the engine as built at the owner-accepted production
ROM `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb`.

This page is a *map* of the engine, not a replacement for the pages it points
at. Every subsystem has a living description that goes deeper, and where this
page and one of those disagree, **the subsystem page is right and this one is
stale** — say so and fix it.

It extracts no new abstractions and proposes none. 015-A §10 is explicit on
that point and so is decision record 0002: the engine is already decoupled
from its content, and the decoupling that exists is enough until a second game
exists to generalise against.

---

## 1. What this is, and what it is not

**It is a complete, qualified NES world engine**: a player who moves on a
metatile grid, a camera that scrolls one pixel per frame in both axes, a tile
and attribute streamer that keeps a 32×60 nametable ring correct while it
does, up to eight entities with collision and authored behaviours, map
transitions with an approved fade, buffered interaction dispatch, and animated
background terrain — all within a 2 KiB RAM budget, a 2,276-cycle vertical
blank and an 84-byte-per-frame VRAM budget.

**It is not a JRPG engine.** There is no dialogue, combat, inventory,
equipment, progression, quest state, saving of the player's position, music,
or sound. `interact_update` publishes a *reference* — an interaction id and
the map and NPC it came from — and flashes the screen. **That is not
conversation, and it must not be described as conversation.**

M2 and beyond are unauthorised. `docs/milestones/M2_READINESS.md` records the
decisions that must precede them.

---

## 2. Subsystem responsibilities

Two ROM targets share the boot sequence and every hardware service, and share
nothing else. The diagnostic ROM is a frozen accepted artifact
(`M0_CLOSURE.md`); everything below is the **production** target.

| Module | Owns | Living description |
|---|---|---|
| `src/boot/reset.s` | power-on and reset, RAM clear, PPU warm-up, `jmp app_main` | `HARDWARE_CONTRACT.md` |
| `src/boot/header.s`, `prg_banks.s`, `vectors.s` | the NES 2.0 header, bank filler, the three vectors | `BUILD_SYSTEM.md` |
| `src/runtime/frame.s` | the NMI handler, `wait_frame`, the VRAM update queue, frame counters, the idle measurement | `FRAME_TIMING.md` |
| `src/hardware/ppu/ppu.s` | PPUCTRL/PPUMASK shadows, forced-blank helpers, palette and nametable clears | `HARDWARE_CONTRACT.md` |
| `src/hardware/apu/apu.s` | APU silence and `apu_tick`; **the DMC stays off** | `HARDWARE_CONTRACT.md` |
| `src/hardware/input/input.s` | `input_poll`, `pad1`, `pad1_new` | `HARDWARE_CONTRACT.md` |
| `src/hardware/mapper/mmc3.s` | every MMC3 register write, the eight-byte bank shadow, mirroring | `BANKING_CONTRACT.md` |
| `src/world/ram_world.s` | **all** production RAM. No other module declares storage | `PRODUCTION_MEMORY_MAP.md` |
| `src/world/renderer.s` | CHR bank configuration, whole-row rendering, palette loading | `WORLD_RENDERER.md` |
| `src/world/stream.s` | the nametable ring, column and row streaming, attribute ownership, the bounded queue front end | `NAMETABLE_MANAGEMENT.md`, `MAP_STREAMING.md`, `ATTRIBUTE_STREAMING.md` |
| `src/world/camera.s` | camera tracking, clamping, `cam_shown` publication | `CAMERA_SYSTEM.md` |
| `src/world/player.s` | the player entity, movement, terrain collision, transition detection | `PLAYER_ENTITY.md`, `MOVEMENT_AND_COLLISION.md` |
| `src/world/metasprite.s` | **the only** OAM writer, the `oam_dirty` handshake, slot parking | `METASPRITE_RENDERER.md`, `SPRITE_PIPELINE.md` |
| `src/world/entity.s` | the entity table, update and draw iteration, animation | `ENTITY_SYSTEM.md`, `ANIMATION.md` |
| `src/world/occupancy.s` | `tile_occupied`, derived entirely from existing state | `ENTITY_COLLISION.md` |
| `src/world/npc.s` | authored NPC instantiation, behaviours | `NPC_MANAGEMENT.md` |
| `src/world/interact.s` | the A button, buffered requests, one-frame publication | `INTERACTION.md` |
| `src/world/fade.s` | the approved twelve-frame palette fade | `MAP_TRANSITIONS.md` |
| `src/world/water.s` | animated terrain: one MMC3 R0 write per animation step | `M1E_REPORT.md` |
| `src/world/demo.s` | **the replaceable layer** — §9 below | — |
| `src/world/resources.s`, `chr_data.s` | the generated resource includes and the CHR image | `BUILD_SYSTEM.md` |

---

## 3. Initialization sequence

`reset.s` runs this order and the order is load-bearing:

1. interrupts off, decimal off, stack pointer set;
2. **MMC3 mapper IRQs disabled before anything can trip them** (invariant 7);
3. first vblank wait — the PPU is not writable before it;
4. deterministic clear of `$0000-$07FF`. **`$6000-$7FFF` is never touched**
   (invariant 8): a player's save survives power-on and reset, and there is a
   test for it;
5. second vblank wait — the PPU is now fully warmed up;
6. `mmc3_init`, `apu_init`, `input_init`, `frame_init`;
7. `ppu_init`, `ppu_clear_nametables`, `ppu_load_palette`, `ppu_clear_oam`,
   all with rendering off;
8. `jmp app_main`.

`app_main` is an alias, supplied per target by `app_entry.s`. That seam is why
the two ROMs share the boot sequence rather than forking it, and it costs
nothing: `jmp app_main` assembles to the same three bytes `jmp world_main`
would.

`world_main` then does `world_configure_banks`, `ms_init`, and enters the main
loop with a scene load pending.

**Boot leaves PRG NVRAM write-protected** (`$A001 = $C0`). Only the save paths
lift that, and each restores it.

---

## 4. Required main-loop ordering

`src/world/demo.s`, label `steady:`. **The order is a contract, not a
preference.**

```
wait_frame        ; blocks until the NMI has published the previous frame
water_tick        ; MUST be immediately after wait_frame -- see below
handle_input
player_update     ; movement, terrain collision, transition detection,
                  ;   and interact_update, which runs INSIDE it
npc_tick
ent_update_all    ; iterates the WHOLE table, skipping unoccupied slots
camera_update     ; follows the metatile the step just committed
stream_update     ; column and row crossings, attribute ownership
camera_commit     ; publishes cam_shown and the scroll shadows
ms_begin          ; opens OAM composition: ms_count = 0
player_draw       ; first, so the player holds slots 0-3
ent_draw_all      ; entities into what is left
ms_end            ; parks what this frame vacated, arms oam_dirty
```

Four orderings are each the result of a measured defect:

* **`water_tick` must be IMMEDIATELY after `jsr wait_frame`.** One line
  earlier is a whole frame earlier in time — the end of the previous
  iteration's work, mid-visible-frame — and the MMC3 R0 write landed at frame
  cycle 3,700–19,200, where it would tear the picture. Measured, not reasoned:
  reading the code did not catch it.
* **`interact_update` runs inside `player_update`, not from the main loop**,
  between the `trans_pending` early-out and `start_step_if_idle`. From the
  main loop, buffering is impossible: a held direction has already started the
  next step, so `player_step` is non-zero and a buffered request can never be
  attempted. Moving it would silently delete buffered interaction.
* **`camera_update` and `stream_update` run AFTER `player_update`**, so a
  dispatch can share a frame with camera movement and terrain streaming. A
  standing player is not a still world.
* **`player_draw` before `ent_draw_all`**, so the player owns the first four
  OAM slots and is the sprite that never drops.

---

## 5. NMI ordering

`src/runtime/frame.s`, `nmi_handler`. Also a contract:

```
push A, X, Y
optional red-emphasis instrument      ; 8 cycles when on, 5 when off
if not nmi_ready: count a missed deadline and skip to the counters
clear nmi_ready
OAM DMA if oam_dirty                  ; FIRST, 513 or 514 cycles
queue_flush                           ; the frame's VRAM bytes
PPUMASK, PPUCTRL, reset the $2005 latch, scroll_x, scroll_y
---- the last PPU register write is above this line ----
frame counters, latch the idle measurement
input_poll
apu_tick
pull Y, X, A, RTI
```

Four rules:

* **The NMI must not write an MMC3 register** (invariant 3) and must not touch
  `tmp0`-`tmp7`, `ptr`, `cnt0`, `cnt1`. It gets `nmi_tmp0`-`nmi_tmp3`. That is
  what makes the main thread's bank-select/bank-data pair safe without masking
  interrupts.
* **OAM DMA is first** and is shared with `ppu_render_on` through
  `OAM_DMA_NOW` in `src/oamdma.inc`, which is the one definition of that
  sequence. Removing the forced-blank flush reintroduces a one-frame flash of
  the previous map's sprites on every transition — a defect the owner found by
  playing and that a whole round of automated qualification passed over.
* **When timing the vertical blank, time NMI entry to the last PPU register
  write**, not the whole handler. `input_poll`, `apu_tick` and the counters
  touch no PPU register and may legitimately run on past the end of vblank.
  Timing the whole handler overstates the cost by about 610 cycles and has
  already produced one false overrun report and one reverted change.
* **The PPU NMI is the only interrupt source.** Mapper IRQs, the APU frame IRQ
  and the DMC IRQ stay disabled.

---

## 6. State ownership and scratch contracts

**`src/world/ram_world.s` is the only place the production ROM reserves RAM.**
Declared in `src/world/world.inc`, documented in
`PRODUCTION_MEMORY_MAP.md`. Nothing is allocated in `$0800-$1FFF`: that is
6,144 bytes of *mirrored address space*, not memory, and using it aliases four
addresses onto one byte.

| Scratch | Owner | Rule |
|---|---|---|
| `tmp0`-`tmp7`, `ptr`, `cnt0`, `cnt1` | the main thread | callers own them; a routine that clobbers one says so in its header |
| `nmi_tmp0`-`nmi_tmp3` | the NMI | anything called from the NMI uses only these |
| `str_tmp0`-`str_tmp3`, `str_*` | `stream.s` | the streamer's own, including the hoisted coordinate cache |
| X or Y as a loop counter across a `jsr` | **nobody** | put it in `cnt0`/`cnt1`. This bit the PRG bank test |

Ownership of the interesting state:

* **the player's metatile** is committed at step completion, not at step
  start, so a mover occupies its source for all sixteen frames of a step. Both
  `advance_step` and `step_advance` work that way, and entity collision rests
  on it.
* **`player_move_dir`** is the direction a step is travelling, latched for its
  duration. **`player_dir`** is what the player faces and may change
  mid-step. **Collision reads `player_move_dir`; interaction reads
  `player_dir`.** That is not an inconsistency, and swapping either is a
  defect.
* **`ent_dir`** is written only at spawn, at activation and in `behaviour`'s
  `set_dir`, and `behaviour` runs only when `ent_step` is zero — so an
  entity's facing is stable across a step.
* **`ent_beh`** is copied from the ROM record at spawn and read with
  `lda ent_beh, x`. It has one initialization point, no invalidation point and
  no runtime check, deliberately: **a behaviour classification change must
  write `ent_beh` explicitly.**
* **`ent_count` is a population count and nothing may iterate on it.** Both
  `ent_update_all` and `ent_draw_all` walk the whole table and skip
  unoccupied slots. A prefix bound skips every occupied slot above a hole and
  the NPC freezes and then vanishes; `break_npc_prefix_bound` is the control.
* **`cam_x`/`cam_y`** are next frame's camera; **`cam_shown_x`/`cam_shown_y`**
  are what the NMI gave the PPU and therefore what is on screen. **Every
  oracle must read `cam_shown`.** Reading `cam_x` evaluates a viewport one
  pixel ahead of the display and once reported eight tile columns of
  corruption that did not exist.

---

## 7. Mapper ownership

**Every MMC3 register write goes through `src/hardware/mapper/mmc3.s`**, which
keeps an eight-byte shadow of R0-R7 plus the mirroring and protect registers.

| Register | Window | Who writes it |
|---|---|---|
| R0 | PPU `$0000-$07FF`, 2 KiB background | `world_configure_banks` at scene load, then **`water_tick`, once per sixteen frames** |
| R1 | PPU `$0800-$0FFF`, 2 KiB background | scene load only |
| R2-R5 | PPU `$1000-$1FFF`, 1 KiB each, sprites | scene load only |
| R6 | CPU `$8000-$9FFF`, window A | resource reads; **code in a switchable bank may only execute while that bank is in window A** (invariant 11) |
| R7 | CPU `$A000-$BFFF`, window B | **data reads through computed pointers only** |
| `$A000` | mirroring | `mmc3_set_mirroring`, at scene load |
| `$A001` | PRG-RAM protect | boot leaves it `$C0`; only the save paths lift it, and each restores it |

**R0 is not a constant any more and a test once assumed it was.**
`qualify_world_stress.lua` required the whole eight-register shadow to equal
its initial value; animated water switches R0 among 0, 8, 10 and 12, so it
reported 24 drifts of correct behaviour. The contract is now split and
stricter: **R1-R7 must never drift at all**, and R0 must be one of the banks
the asset compiler approved, read from the generated `WATER_PLAN`.

**The water bank sequence is 0, 8, 10, 12 and is deliberately not an
arithmetic progression.** Units 2-3 are R1's window and 4-7 are the sprite set
and its reservation, so incrementing by two would select unit 2 and swap 2 KiB
of zeros into the background pattern table. The runtime indexes a generated
table.

---

## 8. Lifecycles

### 8.1 Scene

`load_scene` in `demo.s`, entirely in forced blank:

```
ppu_render_off
world_configure_banks        ; CHR banks, including water_init
world_load_map               ; validate the header, cache its fields
apply_region / world_set_view
world_load_palettes, ms_load_sprite_palette
mmc3_set_mirroring
player_init, camera_init
ent_set_state, npc_load      ; the authored population
interact_clear
stream_init, stream_prepare_scene   ; fills BOTH physical nametables
camera_commit
ms_begin, player_draw, ent_draw_all, ms_end
ppu_render_on                ; flushes OAM in forced blank, then frame_begin
```

**It takes 825,256 cycles — 27.7 frames — and the screen is black for 27 of
them because rendering is OFF.** That is what filling both nametables costs.
Three things follow, and all three have been got wrong in this project's own
documentation:

* **`demo_redraw` indicates a REQUESTED redraw, not a completed scene**, and
  it is cleared at the *top* of `load_scene`, so it reads zero throughout.
* **The `ppu_mask` shadow is not proof that a frame has rendered.**
  `ppu_render_on` writes the shadow and tail-calls `frame_begin`, which waits
  for vblank, writes PPUMASK **directly**, and only then returns — so the
  register follows the shadow by one vblank wait *inside* `load_scene`, and
  the window is sub-frame.
* **`load_scene` does not write dark palettes.** A diagnostic selection never
  fades, and `fade_colour` at level 0 is the identity.

A transition adds the approved fade around it: twelve frames out, load, twelve
frames in, ramp `1,1,1,1,2,2,2,2,3,3,4,4`. **The owner selected that ramp by
hands-on validation and it must not be refined, shortened or lengthened.**
`HostApprovedFadeRamp` holds it as a literal.

### 8.2 Entity

`ENT_MAX` is **8**, and RAM decided it: twelve parallel arrays mean a slot
costs twelve bytes, and at twelve slots the build left a ten-byte margin over
the 512-byte reservation. **Adding one new per-slot BYTE costs eight bytes —
one per slot — not twelve;** twelve is the current allocation *per slot*. Do
not raise the table without redoing that arithmetic.

```
ent_set_state         ; clears the table, or installs a benchmark population
npc_load              ; instantiate-all: every authored NPC, at most 8
  per slot: ent_state, ent_def, ent_mt_x/y, ent_dir, ent_beh, ent_flags, ...
ent_update_all        ; whole table; behaviour -> can_step -> step_advance
                      ;   -> anim_advance
ent_draw_all          ; whole table, into the OAM slots the player left
```

* **The supported activation policy is instantiate-all.** The bounded
  activation tier is implemented and **not shipped**: it misses frame
  deadlines during row streaming, and a scan cadence cuts the mean while
  leaving the worst frame unchanged. `NPC_MAX_ACTIVE` (8) and
  `MAX_NPCS_PER_MAP` (32) are deliberately different numbers.
* **`ent_def` carries the authored identity**, and anything resolving a record
  from it must gate on `ent_state == 0` *and* bound the index against
  `map_npc_count` — a synthetic benchmark entity's `ent_def` is its slot
  index, not an identity.
* **Three rendered NPCs plus the player is the scanline limit** on both axes
  of the envelope; four exceeds it. No population is inherently flicker-free.

### 8.3 Interaction

`interact_update`, inside `player_update`. Five persistent bytes plus
`act_pending`.

* **`act_pending` is one flag and that is deliberate.** At the insertion point
  `player_step == 0` means *either* stationary *or* just-arrived, so one
  condition serves both and no arrival flag is needed. It is consumed before
  the attempt, so it expires whatever the outcome; presses coalesce; nothing
  about the target is captured at press time.
* **`act_result` is a ONE-FRAME publication and a reader must sample every
  frame.** All four `act_*` bytes are cleared at the top of every frame and
  set only on the frame a press resolves, so a non-zero result always means
  "an event happened *this* frame". A test that presses A and then looks sees
  zero — the Mesen harness got this wrong first.
* **A is the interaction button; the map selector is `B held + A`.** Use the
  one definition in each language — `support.WorldSession.cycle_map()`,
  `maplib.world_map_select_mask()`, `H.selectMap()` — and never spell the
  gesture out again. **The M0 diagnostic ROM's A is still its menu button.**
* **It publishes a reference and flashes the screen. It is not dialogue.**

---

## 9. `demo.s` is the replaceable layer

The engine is already substantially decoupled from its content. Decision
record 0002 required it, and `--resource-root` is how a different game's
assets compile without an engine change. The coupling that remains is
concentrated in `demo.s`: its main loop, its input mapping, its scene loader
and its diagnostic selectors.

**A different game needs its own main loop and input mapping and the same
`load_scene`.** What it must provide:

| The game provides | The engine provides |
|---|---|
| a resource tree: `tilesets/`, `tiles/`, `sprites/`, `maps/` | `tools/gen_world_assets.py`, which compiles it |
| a main loop in the order of §4 | `wait_frame`, every subsystem call in it |
| an input mapping | `input_poll`, `pad1`, `pad1_new` |
| scene selection policy | `load_scene`, `world_load_map`, `stream_prepare_scene` |
| interaction semantics | the `act_*` publication |
| artwork and maps | everything above |

**Do not extract a framework before a second game exists to generalise
against.** 015-A §10 forbids new runtime abstractions and forbids creating a
separate game repository.

---

## 10. Asset compiler contracts

`tools/gen_world_assets.py`, one tool producing all five generated artifacts
from one resource tree so they cannot disagree with each other.

| Artifact | Segment | Contains |
|---|---|---|
| `world_chr.bin` | `CHR` | the whole 256 KiB CHR image |
| `world_tileset.inc` | `RESTILE` (bank 0, window A) | palettes, metatile tables, `mt_flags` |
| `world_sprites.inc` | `RESSPR` (bank 0) | the frame-set order |
| `world_maps.inc` | `RESMAP` (bank 1, window B) | `world_map_table` and every map |
| `world_defs.inc` | — | assembly-time constants, including `WATER_PLAN` |

Hard rules:

* exactly **one** tileset and **one** sprite set per resource tree;
* **map ids must be dense from 0** so the table can be indexed by id;
* a map's **spawn must be enterable**, every **transition destination must
  exist and its arrival metatile must be inside that map and walkable**, and
  two transitions may not share a trigger;
* **NPC placement is validated conservatively.** A pacer's bound comes from
  **terrain** — the maximal contiguous open run containing its authored tile —
  and **a pacer is not assumed to vacate anything**. `_npc_envelope` requires
  the map and tileset and raises rather than fall back to a radius, because a
  silent fallback is how the unsound bound would return;
* **resources are read through a window, never executed.**

Compiled resources are **data**, and the only reason the distinction matters
is invariant 11.

---

## 11. Supported map dimensions and capacity

**This is the final M1 contract.** `docs/architecture/MAP_CONTRACT.md` is the
living page; the numbers are repeated here because they are the ones a game
author needs.

| | |
|---|--:|
| **minimum** | **16 × 15 metatiles** — exactly one viewport |
| **maximum width** | 255 metatiles |
| **maximum height** | **128 metatiles** |
| **binding maximum** | the **8,000-byte encoded size**, about 7,900 metatiles |
| aggregate | every map plus the map table in **one 8,192-byte PRG bank** |
| largest authored and qualified | 64 × 60 = 3,976 bytes |
| largest qualified at all | **60 × 128**, the capacity fixture, 7,959 bytes |

* **The minimum is 16 × 15 because `camera_limits` floors `cam_max` at zero.**
  On a smaller map the viewport extends past the map edge and the renderer
  fills the remainder from `column_metatile`'s blank path. The engine does no
  padding, centering or sub-viewport rendering and none is authorised.
* **The maximum height is 128 and the RUNTIME decides it, not the format.**
  Every map-row lookup — `world_render_row`, `player_terrain_at` and four
  sites in `stream.s` — computes the row-pointer offset as `lda <row>` /
  `asl a` / `tay` and then `lda (ptr), y`. The shift is on the 8-bit
  accumulator with the carry discarded and `(ptr),y` reaches 256 bytes, so
  exactly **128 two-byte entries are addressable: row 128 would alias row 0.**
  Each site bounds-checks the row against `map_height` first, which rejects
  rows past the end of the map and does nothing about aliasing — a 200-row map
  would have rendered and collided rows 128-199 as rows 0-71.
  `HostSupportedMapDimensions` pins the cap to that reasoning in the source,
  and `EmulatedCapacityLimits` qualifies row 127 on a real ROM.
* **The dimension caps are not reachable together.** 255 × 128 is 32,640
  metatiles and is rejected on encoded size. The largest square that fits is
  88 × 88.
* **A compiler that accepts a map is not evidence that the runtime renders
  it** — 015-A §6 says so explicitly, and the capacity fixture exists because
  of it.

---

## 12. Where the numbers are

Resource figures are not repeated here; they go stale. The authoritative
places:

| | |
|---|---|
| per-bank PRG, RAM, CHR, queue and cycle ledger | `docs/milestones/M1_RESOURCE_LEDGER.md` |
| per-frame CPU and VRAM budget | `PRODUCTION_FRAME_TIMING.md` §4 |
| what is qualified and by what evidence | `docs/milestones/M1_COVERAGE.md` |
| the three conflicts that will bind M2 | `docs/milestones/M2_READINESS.md` |

Two standing cautions about any figure in this project:

* **Sampled cycle measurements are not an exhaustive worst case.** M1-D.0's
  fourth acceptance condition applies to every figure.
* **Cite the figure whose build you mean, and say which sample it came from.**
  Several published CPU figures describe builds that had no transition
  service, no NPC management or no collision, and subtracting a cost measured
  on one build from an absolute measured on another reports a breach that no
  controlled comparison shows.
