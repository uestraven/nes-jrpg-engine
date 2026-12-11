# M1-F — integrated world-engine completion: assessment

Assignment 015. Baseline `d7c38e5`, branch `m1f-world-engine-completion`,
owner-accepted production ROM
`2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb`.

**Assessment only.** The §9 measurement-tooling and documentation corrections
are made; **no production code was changed** and none is proposed without
individual justification — §4 of this document.

---

## 0. Headline findings

**Six material gaps, and three of them are the same shape as the defect that
started M1-E-A: a condition nothing has ever rendered.**

| | finding |
|---|---|
| **G1** | **No map scrolls on one axis only.** All six are 16×15 non-scrolling or scroll on both axes. Single-axis clamping is **unqualified** |
| **G2** | **Only the EASTERN clamp has a committed displayed-palette test.** West, north, south and the corners were verified by a *probe* during M1-E-A; the probe was not committed |
| **G3** | **No transition arrives at a clamped camera on a scrolling map.** Five of six arrive on non-scrolling maps, trivially clamped; the sixth arrives mid-range at cam (16,136) |
| **G4** | **The compiler accepts 1×1 to 255×255 metatiles with no viewport check.** A sub-viewport map compiles and nothing refuses it; the *qualified* minimum is 16×15 |
| **G5** | **The binding maximum is the 8,000-byte encoded cap (≈7,900 metatiles), not the 255 dimension cap.** The largest qualified map is 64×60 = 3,976 bytes — about half |
| **G6** | **`str_qpeak` is the only queue-occupancy evidence and it is a peak, not a distribution.** 48 of 84 is sampled |

**The minimum completion work I propose is four test-only fixtures and five
committed tests. No production change is required for any gap above.**

---

## 1. Subsystem architecture and ownership inventory

### 1.1 Modules

| module | lines | segments | responsibility |
|---|--:|---|---|
| `stream.s` | 2,770 | WORLD | nametable ring, column/row streaming, attribute ownership, scene preparation |
| `entity.s` | 1,138 | WORLD, WORLDRO | the eight-slot entity table, behaviour, animation, drawing |
| `player.s` | 1,098 | WORLD | movement, step geometry, terrain collision, transition detection, interaction call site |
| `ram_world.s` | 783 | ZEROPAGE, BSS, OAM, PPUQUEUE | **the only place the production ROM reserves RAM** |
| `demo.s` | 643 | WORLD | **demonstration orchestration**: `main_loop`, `handle_input`, `load_scene` |
| `renderer.s` | 606 | WORLD, WORLDRO | metatile decode, palettes, `world_configure_banks` |
| `npc.s` | 587 | WORLD2 | authored NPC loading and activation |
| `metasprite.s` | 436 | WORLD | OAM composition, parking, the `oam_dirty` handshake |
| `camera.s` | 402 | WORLD | follow, clamp, commit |
| `interact.s` | 356 | WORLD2 | buffered interaction dispatch and publication |
| `fade.s` | 309 | WORLD2 | the approved B2 palette fade |
| `occupancy.s` | 308 | WORLD2 | `tile_occupied`, entity collision |
| `water.s` | 144 | WORLD2, WORLDRO2 | animated water: `water_tick`, `water_init` |
| `resources.s`, `app_entry.s`, `chr_data.s` | 50 | — | generated-include carriers |

Shared with the diagnostic ROM and **not** part of M1-E's change set:
`src/runtime/` (frame scheduler, RAM), `src/hardware/` (PPU, MMC3, APU,
controllers).

### 1.2 Main-loop execution order — load bearing in three places

```
main_loop
  demo_redraw? -> fade_out (walked only) -> load_scene -> fade_in
steady:
  wait_frame        ; blocks on the NMI; returns INSIDE vblank
  water_tick        ; <-- MMC3 R0; must be here, see below
  handle_input      ; B held + A = map, B = region, SELECT, START
  player_update     ; advance_step -> trans_check -> interact_update -> start_step_if_idle
  npc_tick
  ent_update_all
  camera_update
  stream_update
  camera_commit
  ms_begin / player_draw / ent_draw_all / ms_end
```

Three orderings are not interchangeable:

* **`water_tick` immediately after `wait_frame`.** One line earlier is a whole
  frame earlier in time and puts the R0 write in the visible region.
* **`interact_update` inside `player_update`**, between the `trans_pending`
  early-out and `start_step_if_idle`. From `main_loop` buffering is impossible.
* **`camera_update` and `stream_update` after `player_update`.** A step can
  complete inside `player_update`, so a dispatch can share a frame with camera
  movement and streaming.

### 1.3 NMI execution order

`OAM DMA → queued VRAM writes → PPUCTRL/PPUMASK → scroll restore → counters →
`input_poll` → `apu_tick`.` The first four are the vblank-critical window;
invariant 5 requires timing **NMI entry to the last PPU register write**, not
the whole handler.

### 1.4 Ownership

| resource | owner |
|---|---|
| **MMC3 registers** | **main thread only.** The NMI writes none — invariant 3. `world_configure_banks` (forced blank, NMI off) and `water_tick` (vblank, rendering on) are the only writers |
| `tmp0`-`tmp7`, `ptr`, `cnt0`, `cnt1` | main thread; callers own them |
| `nmi_tmp0`-`nmi_tmp3` | NMI only |
| `str_tmp*`, `str_i` | streaming; clobbered by the attribute pass |
| PPU registers | NMI while rendering; main thread only in forced blank |
| VRAM queue | main thread enqueues, NMI drains; `Q_BUDGET_WORLD` = 84 |
| OAM | `metasprite.s` only, via `oam_dirty`; `OAM_DMA_NOW` is the one definition |
| `frame_count` | NMI increments; **the water animation phase is derived from it** |
| persistent RAM | `ram_world.s` only |

### 1.5 Lifecycles

**Scene:** `demo_redraw` → (walked only) `fade_out` → `load_scene`
(`ppu_render_off`, banks, map, region, palettes, mirroring, `player_init`,
`camera_init`, `ent_set_state`, `npc_load`, `interact_clear`, `stream_init`,
`stream_prepare_scene`, scroll, `camera_commit`, compose, `OAM_DMA_NOW`,
`ppu_render_on`) → (walked only) `fade_in`. **27 frames of forced blank**;
`demo_redraw` is a *request* flag and reads zero throughout.

**Entity:** `ENT_FREE` slot → spawn (`npc_load` or `ent_set_state`) →
`ent_update_all` / `ent_draw_all` iterate **the whole table**, never
`ent_count`. `ent_beh` is cached at spawn with no invalidation point.

**Interaction:** `act_pending` set on a press; consumed **before** the attempt
at the movement-completion boundary; `act_result/def/id/map` are a **one-frame
publication** cleared at the top of every frame.

### 1.6 Interfaces future systems will require — identified, not built

| future system | what it will read | exists today? |
|---|---|---|
| dialogue / events | `act_result`, `act_def`, `act_id`, `act_map` — four bytes, one-frame | **yes**, unused |
| | an authored text/script resource and a bank to read it through | no |
| combat | a scene-lifecycle entry point that is not `load_scene`'s map path | no |
| | party/enemy state storage | no |
| party, inventory, equipment, progression | persistent RAM beyond the 35-byte margin | **no — the binding constraint** |
| save/load | `$6000-$7FFF` NVRAM, 8 KiB, write-protected at boot | capacity yes, format no |
| audio | NMI time: **111 cycles** before the water write leaves vblank | **the binding constraint** |
| content tools | the asset compiler's JSON formats are already the interface | partially |

**No interface was implemented and no abstraction introduced.**

---

## 2. Qualification coverage matrix

**C** = committed automated test · **M** = authentic Mesen item · **P** =
probe only, not committed · **—** = gap.

| §5 condition | status | evidence |
|---|---|---|
| non-scrolling environments | **C + M** | `qualify_world.lua` checks maps 0, 1, 2, 3 from PRG; four one-viewport maps |
| **horizontally scrolling only** | **—** | **G1: no such map exists** |
| **vertically scrolling only** | **—** | **G1** |
| both axes | **C + M** | maps 1 and 4; `EmulatedWorldAttributePalettes`, `EmulatedWorldNametableTiles`, three 36,230-frame stability runs |
| **minimum supported dimensions** | **—** | **G4**: qualified at 16×15; the format accepts 1×1 and nothing refuses sub-viewport |
| **maximum authored dimensions** | **partial** | **G5**: largest authored 64×60 = 3,976 B against an 8,000-byte cap |
| eastern clamp | **C + M** | `EmulatedClampedCameraPalettes` (7), `world-clamp` (21 checks) |
| **western / northern / southern clamps** | **P** | **G2**: verified by the M1-E-A probe, 0/0 each; not committed |
| **camera corners** | **P + M** | north-east corner in `world-clamp` and `world-tear`; others probe only |
| direction reversals | **C + M** | `EmulatedClampedCameraPalettes`, `world-clamp` |
| stationary cameras | **C + M** | same, plus `world-tear` (both clamps, 64 frames) |
| **transitions into clamped positions** | **—** | **G3**: no scrolling-map arrival is clamped |
| nametable wrap boundaries | **C** | `test_palettes_stay_correct_across_the_nametable_row_boundary`; the column wrap is inherent to the 32-column ring and exercised throughout |
| **palette differences that make attribute defects observable** | **C, and the reason the clamp test lives where it does** | the overworld's river is palette 1 against grass 0. **On map 4 the clamped left edge is palette 0 — the same value the broken path writes — so the defect is present and INVISIBLE there**, measured at 0 mismatches on the broken build |

### Why this matters more than it looks

**The last row is the lesson of M1-E-A generalised.** A coverage matrix that
counts conditions without asking whether a defect would be *observable* under
them is how an 8-pixel permanent artifact survived four milestones: map 4 was
exercised 36,230 frames at a time and could not have shown it.

---

## 3. Material integration risks and coverage gaps

| | risk | severity | why |
|---|---|---|---|
| **R1** | **Single-axis clamping is unqualified** (G1) | **high** | the eastern-clamp defect was a both-axes map's *horizontal* clamp. A map that clamps in X but never in Y exercises `stream_column`'s guard with `stream_row` never crossing, and the reverse. Neither has ever run |
| **R2** | **Three of four clamps have no committed test** (G2) | **high** | the probe that checked them is not in the gate, so a regression would not be caught |
| **R3** | **No clamped arrival** (G3) | medium | `stream_prepare_scene` has its own ownership guard; arriving already clamped combines it with the streaming path's, and that combination is untested |
| **R4** | **Sub-viewport maps compile** (G4) | medium | `cam_max` floors at 0, so a 8×8 map would render a viewport larger than itself. Unqualified rather than known-broken |
| **R5** | **111 cycles of vblank margin** | **high, for the future** | an audio driver is the next claimant and 111 cycles is not much. Not a defect; a hard constraint |
| **R6** | **35 bytes of RAM margin** | **high, for the future** | party, inventory and progression all need persistent state. 12 bytes per entity slot is the scale that already consumed it |
| **R7** | rendered tearing is covered by an architectural exception | accepted | M1-E §6; the reason remains unknown by decision |
| **R8** | `str_qpeak` is a peak, not a distribution (G6) | low | 48 of 84 is sampled; nothing records the occupancy histogram |

**None of R1–R4 is a defect.** They are conditions nothing has rendered. §3 of
the assignment is explicit that a known limitation is not a defect unless it
violates an accepted contract, and none of these does.

---

## 4. Proposed minimum completion work

**No production code change is proposed.** Every item below is test-only.

| # | work | closes | justification |
|--:|---|---|---|
| **W1** | **Two test-only fixture maps**: one horizontally-scrolling-only (e.g. 32×15) and one vertically-scrolling-only (e.g. 16×30), each with **palette-1 terrain at the edge that clamps**, so an attribute defect is observable | G1, R1 | the matrix's largest hole, and the fixture must be *discriminating* — a palette-0 edge would reproduce map 4's invisibility |
| **W2** | **One sub-viewport fixture** (e.g. 8×8) and a host test that either accepts it as supported or **refuses it in the compiler with an author-facing error** | G4, R4 | the question "is this supported?" currently has no answer. Either answer is fine; silence is not |
| **W3** | **Extend `EmulatedClampedCameraPalettes` to all four clamps and the four corners**, on fixtures chosen so the clamped edge is not palette 0 | G2, R2 | promotes the M1-E-A probe into the gate |
| **W4** | **One test-only transition arriving at a clamped position** on a scrolling fixture | G3, R3 | combines the two ownership guards |
| **W5** | **A host test asserting every authored map's clamped edges have a palette that differs from 0**, or recording an explicit exemption | the matrix's last row | makes observability a checked property rather than an anecdote |

**Fixtures stay out of production content.** §5 forbids modifying approved
demonstration maps and requires test-only fixtures to be separate; W1, W2 and
W4 add maps that the demonstration never reaches, in the same way
`palette_demo` and `expanse` already are — **and like them they must stay
outside the world transition graph**, which `HostWorldAccessibility` already
enforces.

**Not proposed:** any vertical-streaming correction (§5 and §8 forbid
speculation; `stream_row`'s hazard is measured as having no reachable
consequence), any relocation of `water_tick`, any optimization.

---

## 5. Definitive M1 world-engine resource ledger

### 5.1 Internal RAM — 2,048 bytes

| | bytes | class |
|---|--:|---|
| ZEROPAGE | 166 | **used** |
| BSS | 567 | **used** |
| OAM shadow page | 256 | **allocated**, fixed by hardware |
| PPU update queue | 256 | **allocated**; `Q_BUDGET_WORLD` caps *per-frame* use at 84 |
| stack | 256 | **reserved** by hardware |
| `$0800-$1FFF` | 1,536 | **unusable** — RAM mirrors, invariant 2 |
| **available** | **547** | **genuinely available** |
| protected reservation | 512 | **reserved** by the M1-D.0 contract |
| **margin over the reservation** | **35** | the real budget for new state |

**New per-entity state costs 12 bytes a slot** at `ENT_MAX = 8` — which is why
the table is 8 and not 12.

### 5.2 CPU — measured workloads, not architectural limits

| workload | reservation | **minimum measured** | margin |
|---|--:|--:|--:|
| production (phase-swept, 16 alignments) | 4,500 | **4,644** | **+144** |
| 8-active / 3-rendered synthetic, moving | **3,750** | 4,602 | +852 |
| two-NPC synthetic | 4,500 | 7,381 | +2,881 |
| player-only synthetic | 4,500 | 8,638 | +4,138 |

**These are sampled minima over measured workloads. They are not exhaustive
worst-case guarantees** — M1-D.0's fourth acceptance condition. The 3,750
figure is a **revised reservation**, not a pass: the former 4,500 was missed by
419 cycles and the architect reallocated 750 cycles to collision.

### 5.3 Vertical blank — 2,276 cycles

| | |
|---|--:|
| **minimum remaining after the R0 animation write** | **111 cycles** |
| where | synthetic state 9, row streaming, after an NMI that drained 48 queue bytes |
| the superseded figure | 883 — under-sampled, from a walk with no row streaming |

**111 cycles is the current margin, not an allowance for future features.**

### 5.4 VRAM queue — 84 bytes per frame

| | |
|---|--:|
| budget | 84 |
| **sampled peak** | **48** |
| worst single column | 9 commands, `Q_WORST_COLUMN` |
| refused required operations | **0** |

The 48 is `str_qpeak`, a **peak**; no distribution is recorded (G6).

### 5.5 ROM

| | capacity | used | class |
|---|--:|--:|---|
| PRG | 512 KiB (64 × 8 KiB) | **16,241 bytes linked** | banks 0, 1 resources; 62, 63 fixed code; **2–61 unallocated** |
| of which RESTILE / RESSPR / RESMAP | — | 119 / 16 / 6,351 | generated |
| CHR | 256 KiB (256 × 1 KiB) | **5 units carry data** — 0, 4, 8, 10, 12 | units 1, 2–3, 5–7 **reserved/padding**; **14–255 unallocated** |
| NVRAM | 8 KiB battery-backed | **0 bytes used** | reset must never write it; write-protected at boot |

### 5.6 Authored content limits

| | |
|---|--:|
| map format maximum | 255 × 255 metatiles |
| **binding maximum** | **the 8,000-byte encoded cap ≈ 7,900 metatiles (≈ 88 × 88)** |
| largest authored and qualified | **64 × 60 = 3,976 bytes** |
| format minimum | **1 × 1, with no viewport check** (G4) |
| qualified minimum | **16 × 15**, one viewport |
| NPCs per map | `MAX_NPCS_PER_MAP` 32 format, `NPC_MAX_ACTIVE` 8 production |

---

## 6. Reusability assessment

### 6.1 What is what, today

| class | files |
|---|---|
| **production engine** | `stream.s`, `renderer.s`, `camera.s`, `player.s`, `entity.s`, `occupancy.s`, `npc.s`, `metasprite.s`, `interact.s`, `fade.s`, `water.s` |
| **demonstration orchestration** | **`demo.s`** — `main_loop`, `handle_input`, `load_scene`, the region/population selectors |
| **shared runtime and hardware** | `src/runtime/`, `src/hardware/` — also serve the diagnostic ROM |
| **diagnostic-only** | `src/diagnostics/*` — a separate ROM, separate link |
| **authored world resources** | `assets/world/{maps,tilesets,tiles,sprites}` |
| **build-time generated** | `world_chr.bin`, `world_tileset.inc`, `world_sprites.inc`, `world_maps.inc`, `world_defs.inc`, the Lua plan files |
| **test-only fixtures** | `expanse` (M1-C streaming), `palette_demo` (M1-B attributes) — both deliberately outside the transition graph |
| **reusable interfaces** | `--resource-root` (decision 0002), the JSON asset formats, the four interaction bytes |

### 6.2 The coupling, honestly

**The engine is substantially decoupled from its content already**, and that is
not an accident: decision record 0002 required resource loading to consume an
external content tree, and `--resource-root` is the parameter that does it. A
different game's maps, tilesets, tiles and sprites compile without an engine
change.

**The coupling that remains is concentrated in one file.** `demo.s` holds the
main loop, the input mapping, the scene loader and the diagnostic selectors —
and a different game needs its own main loop and input mapping but the *same*
`load_scene`. That is the one structural seam worth naming.

**Three smaller couplings:**

* `WORLD_BANK_TILESET` / `WORLD_BANK_MAPS` are fixed at banks 0 and 1; a larger
  content set needs more resource banks and a selector.
* The benchmark populations (`ent_set_state`) are demonstration scaffolding
  linked into the production ROM.
* `demo_map` / `demo_region` are diagnostic selectors, not a game's scene
  state.

### 6.3 Minimum work proposed for reuse — documentation, not extraction

| | |
|---|---|
| **D1** | **An engine interface page** naming, for each subsystem, what a game must call and in what order — §1.2's three load-bearing orderings above all. The information exists across a dozen architecture pages; it is not collected anywhere |
| **D2** | **A "what a game must provide" page**: a main loop, an input mapping, a scene policy, and the asset tree `--resource-root` expects |
| **D3** | **Mark `demo.s` explicitly as the replaceable layer** in its own header and in `BUILD_SYSTEM.md` |

**Not proposed: extracting a framework, splitting the repository, or creating a
game repository.** §10 forbids all three and nothing measured here argues for
them. The right time is when a second game exists to generalise against.

---

## 7. M2 and M3 readiness

### 7.1 Prerequisites

| system | architectural prerequisite | blocked by |
|---|---|---|
| **M2 combat** | a scene lifecycle that is not map-shaped; party and enemy state; a non-map resource bank | **RAM (R6)**, and a scene entry point `load_scene` does not provide |
| **dialogue / events** | a text renderer for the production ROM (**it has none**); an authored script resource; a bank window to read it through; an event interpreter reading the four `act_*` bytes | the text renderer is the gating item |
| **party state** | persistent RAM | **35-byte margin (R6)** |
| **inventory / equipment** | persistent RAM; an item resource format | **R6** |
| **progression** | persistent RAM; tables | **R6** |
| **save persistence** | a format and a checksum over `$6000-$7FFF`; the transport already exists and is qualified | format only — **capacity is free, 8 KiB unused** |
| **audio** | NMI time | **111 cycles (R5)** |
| **content tools** | the JSON formats are the interface; a desktop editor is out of scope | nothing architectural |

### 7.2 The three resource conflicts, ranked

1. **Internal RAM, 35 bytes.** Party, inventory, equipment and progression all
   want persistent state and the margin is 35 bytes against a 512-byte
   protected reservation. **This is the hardest constraint in the project** and
   it will force a decision about the reservation itself, not about any one
   feature.
2. **NMI duration, 111 cycles.** An audio driver in the NMI is the obvious
   design and 111 cycles is the whole budget before the water bank write leaves
   vblank. Options exist — move `water_tick` later in vblank, drive audio from
   the main thread, requalify with a shorter queue drain — and **none should be
   chosen speculatively**; §8 forbids relocating the animation routine
   speculatively and this assessment does not.
3. **Fixed PRG bank capacity.** Banks 62 and 63 hold all engine code and are
   near their useful limit for new subsystems; banks 2–61 are free but
   switchable, so code there may only execute while mapped at `$8000`
   (invariant 11). A combat engine will need either a bank-switched code
   discipline or a trampoline convention. **Neither exists.**

### 7.3 Readiness verdict

**The world engine is a sound foundation and two of its three resource
constraints will bind M2 before any gameplay design does.** That is a
statement about sequencing, not about quality: the engine is finished, and the
next milestone's first decision is a budget decision.

---

## 8. Proposed final M1 acceptance criteria

1. **W1–W5 complete**, with each new fixture demonstrated *discriminating* by
   a negative control — a fixture whose clamped edge is palette 0 proves
   nothing.
2. **The full reconciled parallel gate** at zero failures, errors, skips,
   missing, duplicated and unexpected.
3. **Authentic Mesen qualification** with every item passing.
4. **Both ROM targets deterministic**, verified by a complete second build.
5. **All resource contracts held** and reported as the ledger of §5, with
   sampled minima labelled as such.
6. **Historical artifacts intact** — releases, owner-validation ROMs, the four
   artistic candidates, committed evidence.
7. **The architecture and ownership inventory of §1 published** as a living
   architecture page, not only as a milestone document.
8. **No production code change**, or each one individually justified and
   separately approved.

---

## 9. Recommended world-engine release structure

Mirroring `release/` and `release-demo/`, which already exist for the
diagnostic and demonstration ROMs:

| | contents |
|---|---|
| `release-demo/` | the production ROM, its manifest, hashes, the owner playtest sheet — **already exists and must not be overwritten**; the current one holds the M1-D.1 artifact |
| **proposed `release-engine/`** | the M1 engine baseline: ROM, manifest, the §1 inventory, the §5 ledger, the asset-format contracts, the `--resource-root` instructions, and the coverage matrix of §2 |
| `evidence/` | unchanged; qualification evidence by execution mode |

**One deliberate exception to "generated files are not committed" already
exists** for `release/`, on the grounds that the owner must obtain a
deliverable without a toolchain. The same argument applies to an engine
baseline and to nothing else.

---

## 10. Proposed owner integration playtest

**One continuous session, ordinary controls, no diagnostic selector.** The
route is `M1D5_HANDOFF.md` §7's plus the M1-E-A boundary walk, which together
already exercise every item in §6 of the assignment.

1. Village: walk **through** the stray cat (non-solid), then talk to it.
2. West house: the vertical pacer; talk, then return by the same door.
3. East house: the horizontal pacer; talk, then return.
4. South to the overworld; **east over the river crossing**.
5. **Press A a little early** walking at an NPC — it should resolve on arrival.
6. **Hold into a solid NPC** — you should stop, not pass.
7. Continue east to where **the screen stops scrolling**; check the left-edge
   water strip stays blue while walking, standing, and moving up and down.
8. Walk **back west** until it scrolls again, then **east into the boundary a
   second time**.
9. North-east corner: same check.
10. **West across the crossing** and back into the village; leave and re-enter
    once more.
11. Throughout: **the water should ripple gently** — four states, about 3.75
    changes a second — and transitions should fade.

**What to judge:** whether it feels like one coherent world; whether anything
reachable is unreachable; whether any edge shows a wrong colour; whether
movement, interaction and transitions feel consistent everywhere.

**No new owner playtest is required for this assessment** — production bytes
are unchanged. This is the sheet for M1's *final* acceptance, after W1–W5.

---

## 11. The §9 corrections, made

**Authorised by §14 and limited to measurement tooling and documentation. No
production runtime change.**

| | |
|---|---|
| **per-workload verdict** | `measure_water_vblank.py` promised failure when *any* workload observed zero animation updates but checked only the aggregate. It now records R0 writes per workload and **fails naming the empty ones** |
| **R0 distinguished from other bank-data writes** | `mmc3_set_bank` writes the index to `$8000` and the value to `$8001`, so a hook on `$8001` alone counts PRG and sprite bank changes as animation updates. The bank-select shadow is now tracked and only index 0 counts. **Proven discriminating: a scene load produces 7 non-R0 writes** alongside R0's — before the fix all eight would have counted |
| **queue entry length vs confirmed consumption** | the length at NMI entry is what the handler was *asked* to drain; consumption is entry minus the length at return. Both are now reported, with a partial-drain count (**0 observed**) |
| **M1-E closure publication status** | corrected to record the owner's confirmed push; it had said "not pushed" |

The mistimed-write control still discriminates: **160 of 160 writes outside
vblank, exit code 1**, against the shipped build's 0 and exit code 0.

### What the corrections did and did not change

**The reported figures are unchanged**: re-run with the corrected tool, the
sweep still gives **1,308 R0 writes, 1,308 of 1,308 inside vblank, a minimum
remaining vblank of 111 cycles**, zero partial drains, and non-zero counts in
all four workloads — 734 / 184 / 191 / 199.

**That is not a reason to think the corrections were cosmetic.** The R0 filter
reports **0 non-R0 writes in these routes because none of them contains a
scene load**; the earlier figures were R0-only by accident of the route, not by
construction. Any future workload that crosses a transition would have counted
`world_configure_banks`' seven PRG and sprite bank writes as animation updates,
and the per-workload verdict would have let a silent workload hide behind the
others. Both are now impossible rather than merely absent.

| | before | after |
|---|---|---|
| a scene load in the route | 8 writes counted as animation | **1 counted, 7 excluded** |
| one workload observing nothing | masked by the aggregate | **fails, naming it** |
| a partial queue drain | reported as consumption | **reported separately** |

---

## 12. Production code changes believed necessary

**None.**

Every gap in §3 is a coverage gap closable with test-only fixtures and
committed tests. The one candidate for a production change — **refusing a
sub-viewport map in the compiler** (W2) — is an *asset-pipeline* change, not a
runtime one, and I am proposing the test first precisely so the decision rests
on whether sub-viewport maps should be supported rather than on my assumption
that they should not.
