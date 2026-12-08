# Assignment 009 §6 — pre-implementation investigation

Written and committed **before any runtime change**, as 008-A, 008-B and
008-C.2 were. Baseline `23bb2dc` (tooling), runtime `012b318`, ROM
`d2b6612d…`.

**Conclusion: proceed with the straightforward implementation.** Nothing here
requires a material change to banking, memory mapping, rendering architecture
or resource contracts, so the §6 stop condition is not triggered.

---

## 1. What already exists, and how much of §9 it covers

`load_scene` in `src/world/demo.s` is **already very close to the reusable
world service §6 asks about**. It takes one input — `demo_map` — and performs
a complete scene change in forced blank.

§9's eleven-step lifecycle, against what the existing code does:

| § | Step | Existing coverage |
|--:|---|---|
| 1 | resolve and validate the destination | **absent** — `demo_map` is a counter, and `world_load_map` validates the *record*, not a transition |
| 2 | complete or terminate the current movement | **free** — the trigger will fire at step completion, so there is no partial step to terminate |
| 3 | safely suspend world-frame publication | **done** — `ppu_render_off` clears the PPUCTRL NMI bit **and** zeroes `nmi_ready`, so nothing publishes |
| 4 | load destination map resources | **done** — `world_load_map`, `apply_region`, `world_load_palettes`, `ms_load_sprite_palette`, `mmc3_set_mirroring` |
| 5 | initialize the player at the destination | **the one real gap** — `player_init` always reads `map_init_mt_x/y` and always faces `DIR_DOWN` |
| 6 | camera position and committed scroll | **done** — `camera_init` then `camera_commit`, and `scroll_x/y` are explicitly zeroed |
| 7 | rebuild destination terrain | **done** — `stream_init` + `stream_prepare_scene`, both nametables in forced blank |
| 8 | reset synthetic entity state | **done** — `ent_set_state` respawns every slot, which also reinitializes `ent_beh` |
| 9 | eliminate stale source-map OAM and VRAM work | **VRAM done, OAM needs checking** — see §5 |
| 10 | present the destination coherently | **done** — `ppu_render_on` |
| 11 | resume ordinary player control | **done**, and better than expected — see §4 |

**So the smallest change set is genuinely small.** `load_scene` becomes a
service taking a destination, `player_init` honours it, and a trigger check
is added at one point in `player_update`.

---

## 2. The measured baseline — §6, and amendment §1

`tools/measure_scene_load.py`, read-only, controller-driven.

| Transition | Load cycles | **Visible blank** | Blank frames | NMIs while blank |
|---|--:|--:|--:|--:|
| map 0 → 1 | 791,084 | 764,396 | 25.67 | **0** |
| 1 → 2 | 748,099 | 721,411 | 24.22 | 0 |
| 2 → 3 | 748,177 | 721,454 | 24.23 | 0 |
| **3 → 4** | **797,830** | **771,156** | **25.89** | 0 |
| 4 → 0 | 748,162 | 721,460 | 24.23 | 0 |

**The two numbers the amendment asks be separated:**

* **Hardware-required loading time: up to 797,830 cycles.** Two nametables,
  both attribute tables, four background palettes, the sprite palette, the
  mirroring register and the entity table. This is work. It can be moved but
  not removed.
* **Visible blank interval: up to 771,156 cycles — 25.9 frames, about
  430 ms** at 60.0988 fps.

### 2.1 The finding that matters for the artistic review

**Candidate A is not an instantaneous cut.** The "abrupt" transition already
shows the player a black screen for about **0.43 seconds**. Whatever the owner
decides, they are not choosing between "nothing" and "a fade" — they are
choosing between a **bare 26-frame black flash** and **a 26-frame black
bracketed by a short fade**.

That changes the shape of the comparison, and it is the sort of thing that
would have been invisible if the blank interval had not been measured
separately from the load.

---

## 3. Presentation candidates: feasibility

### 3.1 Candidate A — abrupt forced blank

**Feasible; it is what exists.** Zero new RAM, zero new ROM, no new PPU path.

### 3.2 Candidate B — palette fade

**Feasible, through the existing VRAM queue, with no new PPU path and no new
publication path.** The constraint that decides the design:

> **The NMI is off during forced blank.** `ppu_render_off` clears the PPUCTRL
> NMI bit and zeroes `nmi_ready`; the measurement above confirms **0 NMIs
> serviced** across every scene load. So the VRAM queue is **not drained**
> during the load, and a fade cannot be animated inside it.

Which gives the only shape a fade can have:

```
  rendering ON    fade out    queue 16 palette bytes per step, NMI drains them
  rendering OFF   the load    ~26 frames of hard black, unavoidable
  rendering ON    fade in     queue 16 palette bytes per step
```

* **Writes go through `queue_write_bytes`**, which is the approved path:
  invariant 4 is respected because the main thread queues and the NMI writes.
  Sixteen bytes against the 84-byte `Q_BUDGET_WORLD` is comfortable, and
  during a fade the player is frozen and streaming is idle, so the whole
  budget is free.
* **No second OAM DMA path and no change to interrupt or PPU ownership** —
  §9's prohibitions are satisfied by construction, because the fade uses the
  queue the engine already owns.
* **A palette shadow in RAM is required.** `world_load_palettes` writes
  `$3F00` directly from ROM and keeps no copy, so a fade needs the 16 current
  background bytes somewhere it can darken them: **16 bytes of RAM**, plus a
  fade-step counter and a state byte.

#### The darkening rule, and an honest gap

**NESdev's *PPU palettes* page returned HTTP 403 on two attempts and was not
read.** It is recorded as unread in `docs/hardware/REFERENCES.md`, and **no
claim here rests on it.**

The rule is instead derived from **this project's own authored palettes**,
which are in-repo and checkable. `assets/world/tilesets/village.json`
annotates its own colours:

| Authored | Note |
|---|---|
| `01`, `11`, `31` | "dark blue, blue, pale blue" |
| `06`, `16`, `30` | "dark red, red, white" |
| `09`, `19`, `27` | "dark green, mid green, tan" |
| `0F` | "backdrop" — black, in all four palettes |

So within this asset set, a **higher high nibble is brighter at the same
hue**, and `0F` is the project's black. The fade subtracts `$10` per step and
clamps to `0F`.

**The one uncertainty is handled by refusing to depend on it.** Decrementing
a high nibble could in principle produce `$0D`, which I believe is unsafe on
some displays but could not confirm. **A build-time check will refuse any
fade output whose low nibble is `$D`** — no authored colour has low nibble
`D`, so the check passes today and would fail loudly if someone authored one.
The unresolved question therefore cannot reach the ROM.

### 3.3 Directional screen wipe — analytical only, as instructed

**Feasible in principle, and not worth it here.** A wipe must reveal the
destination progressively while rendering is enabled, which on this hardware
means one of:

| Mechanism | Verdict |
|---|---|
| Rewriting nametable rows per frame | **Refused.** 84 bytes/frame against 960 tiles per nametable is ~12 frames minimum *per screen* and collides directly with the streaming budget the engine already spends |
| A mid-screen PPUMASK change on a scanline boundary | **Needs a timed IRQ.** The MMC3 IRQ is disabled by invariant 7 and the PPU NMI is the only interrupt source for all of M0. Enabling it is exactly the "material change to rendering architecture" §6 says to stop for |
| Sprite-0 hit polling to split the screen | A busy-wait in the main thread for most of a frame, every frame of the wipe; it also cannot blank a region, only change registers |
| Palette-based column/row masking | The attribute granularity is 16×16 pixels and all four palettes share entry 0, so a "wipe" would advance in 16-pixel steps with visible banding |

**Recommendation: do not implement a wipe.** It needs either a new interrupt
source or a bulk VRAM budget the engine does not have, and §5 of the
amendment forbids a major rendering redesign. Candidate B achieves a
comparable softening within the contracts that already exist.

---

## 4. Input and player state — §10

Better covered by the existing code than expected. `ppu_render_on` already:

* calls **`queue_reset`**, discarding any queued VRAM work from the source
  map (§9 item 9, for VRAM);
* sets `oam_dirty` so the shadow is pushed on the first frame;
* **resets the input edge state** — `pad1_prev = pad1`, `pad1_new = 0`.

That last is what §10's "no repeated transition caused by a held button"
needs at the *input* layer: a button held across the load does not read as a
fresh press afterwards.

And `player_init` already clears `player_off_x/y`, `player_step`,
`player_pose`, `player_walk` and sets `player_buffer = DIR_NONE`, which
covers "no invalid partial-step state" and "no stale buffered direction".

**What is NOT covered, and needs the re-arm rule.** `direction_from_held`
reads the *held* pad, not a new press — correctly, because that is what makes
control resumption natural. So a player who holds a direction through a
transition will immediately start a step on the destination's first frame.
That is desirable, and it is also precisely the reciprocal-loop risk if the
destination sits on or beside a return trigger.

**The proposed mechanism, which is the smallest reliable one §8 asks for:**

| | |
|---|---|
| One byte, `trans_armed` | the trigger is live only while it is set |
| Cleared | when a transition fires |
| Set | when the player **completes a step onto a metatile that is not a trigger** |

So arriving on a reciprocal trigger does nothing, and the player must step
off a trigger tile before any trigger can fire again. No timer, no cooldown,
no event interpreter.

### 4.1 Where the trigger is evaluated

`player_update` is three calls:

```asm
jsr advance_step            ; commits player_mt_x/y when the step completes
                            ; <-- HERE
jsr start_step_if_idle      ; may begin the next step
jmp advance_animation
```

**Between the first and second.** At that point, if a step has just
completed, `player_off_x/y` are zero and `player_mt_x/y` is the new logical
metatile — §8's "well-defined logical movement boundary" exactly. A trigger
cannot fire partway through a step because the check only runs on the frame
`player_step` reached zero.

`advance_step` will need to report that it completed a step; it currently
returns nothing.

---

## 5. The one risk worth a test before trusting it — §9 item 9, OAM

`ppu_render_on` sets `oam_dirty = 1` to "push the prepared OAM shadow on
frame 1", but at that moment the shadow still holds **the source map's
composition** — the player metasprite at its old screen position — because
`world_main` has not yet composed the destination's.

So the first DMA after unblanking may present source-map sprite positions for
one frame. Whether it actually does depends on the order of the first
`world_main` iteration against the first NMI, which is exactly the kind of
ordering this project has got wrong before (the `sync_to_dma` lesson, and
008-C.2's tile oracle reading mid-queue).

**This is not reasoned about further; it is tested.** §14's "source-map
sprite removal" becomes a test that inspects real OAM on the first presented
frame after a transition.

---

## 6. The proposed transition record — §7

A **16-byte map header with two reserved bytes at the end** already exists,
and one more reserved byte at offset 11. The record design uses them:

| | |
|---|---|
| **Source map association** | **implicit** — each map header carries a pointer to its own transition list, so no record stores a source id and no assembly branch selects per map |
| Record | 5 bytes: trigger x, trigger y, destination map id, destination x, destination y, packed facing |

```
map header (16 bytes, unchanged in size)
  +0  'M','P'            +8  init view x
  +2  format version     +9  init view y
  +3  map id             +10 flags
  +4  width              +11 reserved
  +5  height             +12 row table pointer (2 bytes)
  +6  tileset id         +14 spawn x
  +7  palette id         +15 spawn y
```

The spawn bytes are at +14/+15 and the two "reserved → 16-byte header" bytes
are what the generator emits last. **Using them for a transition-list pointer
keeps the header at 16 bytes**, which matters because `world_load_map` reads
a fixed-size header into zero page.

**Lookup is a linear scan of the current map's own list**, which §7 asks for:
a handful of connections per map, checked once per completed step. No index,
no RAM copy, no map-specific branching. §15 will measure the per-frame cost;
if a map ever had enough connections for the scan to matter, that is when an
index would be justified — not before.

**Format version.** Adding a field changes the compiled map layout, so
`WORLD_MAP_VERSION` must increment and the engine's version check will reject
an old resource set. That is the mechanism working as intended.

---

## 7. What this does not require

Stated explicitly, because §6's stop condition turns on it:

* **No banking change.** Transition records live in `RESMAP` (bank 1, window
  B) beside the maps they belong to, read through the same window by the same
  mechanism.
* **No memory-map change** beyond named bytes in `ram_world.s`: 3 for the
  entry override, 1 for the arm flag, and for Candidate B 16 for the palette
  shadow plus 2 for fade state. All within the 541 free bytes.
* **No rendering architecture change.** The fade uses the existing VRAM
  queue; the wipe that *would* have required one is refused in §3.3.
* **No resource contract change** other than the map format version
  increment, which the existing version check already handles.
* **No second OAM DMA path**, no change to interrupt ownership, no new
  interrupt source.

**Therefore: proceed.**
