# M2-F handoff — what the next milestone inherits

**Assignment 021-F §8.** Knowledge transfer from the closed M2-E milestone to a
future M2-F Milestone Manager.

> **THIS DOCUMENT AUTHORISES NOTHING.** M2-F is **not authorised**. No combat
> system, RAM allocation, mechanic, statistic or production change is approved
> by anything written here. Where this document names an outstanding
> requirement, it is naming work that still needs Headquarters authorisation —
> not work that may begin.

---

## 1. The accepted baseline

| | |
|---|---|
| accepted M2-E revision | **`d1ca441ef166f77aa15db3e85d07c6d453e24c21`** |
| final integration revision | recorded in the 021-F administrative report (this document predates it, deliberately — see 021-F §9 on circular references) |
| integrated into | `main`, by **fast-forward**; `d1ca441` is an ancestor of the integration commit |
| milestone tag | `m2e-complete`, annotated |
| **production ROM** | **`3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba`** |
| ROM size | 786,448 bytes — 16-byte NES 2.0 header + 512 KiB PRG + 256 KiB CHR |
| diagnostic ROM | `784cff3ec3de3121766bc982f3b9a2696e6b0e75f528ccdd1185ca6a6a8423a7` |
| overlay fixture ROM | `6ebb1966c6ff4deafd5956543edd90ae28c0ca8c647ce071a2fa6ea693195736` |
| release package | **`release-m2e/`** — the Headquarters-accepted package. Do not regenerate it |
| toolchain | `cc65` pinned at source tag **V2.19** (binaries self-report `V2.18`; the manifest records both) |
| reference emulator | **Mesen 2.1.1**, `Mesen_2.1.1_Linux_x64.zip`, image `nes-jrpg-mesen:2.1.1` |
| Python | 3.15.2 |
| hardware | MMC3 (mapper 4), submapper 0, horizontal mirroring, battery, 8 KiB PRG-NVRAM, NTSC |

**Acceptance.** Technical qualification passed (§6 below); Executive validation
passed **ten of ten** checks with one observation verified as expected inherited
behaviour; Headquarters accepted `d1ca441`. `docs/milestones/M2E_CLOSURE.md` is
the closure record.

**The diagnostic ROM's hash tracks the commit and the production ROM's does
not** — `build_id` appears only in `src/diagnostics/*`. Do not read a changed
diagnostic hash as a changed contract.

---

## 2. The overlay contract

**The approved allocation, exactly.** `PRODUCTION_MEMORY_MAP.md` §3a and
`BATTLE_SCENE.md` §8 are the living descriptions.

| exploration allocation | address range | bytes |
|---|---|--:|
| `attr_shadow` | `$04A2–$0521` | 128 |
| `attr_mirror` | `$0522–$05A1` | 128 |
| `attr_stage` | `$05A2–$05B1` | 16 |
| `attr_stage_part` | `$05B2–$05C1` | 16 |
| **total** | **`$04A2–$05C1`** | **288** |

### 2.1 Names and declaration authority

| name | kind | value |
|---|---|---|
| `bov_base` | `=` alias | `attr_shadow`, i.e. `$04A2` |
| `bov_last` | `=` alias | `attr_stage_part + 16 - 1`, i.e. `$05C1` |
| `BOV_END` | constant | `bov_base + BOV_SIZE`, i.e. `$05C2` — **exclusive** |
| `BOV_SIZE` | constant in `world.inc` | **288** |
| `BOV_BASE_ADDR`, `BOV_END_ADDR` | constants in `world.inc` | `$04A2`, `$05C2` |

**`src/world/ram_world.s` is the sole declaration authority** (decision D1).
There is **no `.res`**, no new segment and — deliberately — **no new `MEMORY`
region**: two regions covering one range are invisible to ld65's own overlap
checking by construction, so adding one would disable the only tool that would
catch a 289th byte.

`BOV_SIZE` and the two address constants live in `world.inc` because **ca65
constants cannot be imported across modules**; the two *addresses* are
`.export`ed from `ram_world.s` and `.global` in `world.inc`.

### 2.2 Link-time containment assertions

**Thirteen** `.assert` statements in `ram_world.s` stand in for the absent
region check. They pin, as **literals**:

* base `$04A2`, exclusive end `$05C2`, capacity `$0120`;
* that the four physical members are **contiguous** and **exactly fill** the
  range — no gap, no overshoot;
* that `bov_base` and `bov_last` are **inside** it;
* the boundary bytes: **`act_pending + 1 = bov_base`** and
  **`ent_def = BOV_END`**.

**If you move a declaration near the range, the link fails with a named
message.** That is the intended failure mode. Do not relax an assertion to make
a link succeed.

### 2.3 Ownership transfer boundaries

**Exploration owns the 288 bytes except while a battle scene exists.** The
transfer is **structural, not conventional**: `battle_enter` does not return
until the battle is over, so `stream_update`, `stream_column`, `stream_row` and
`attr_track_owner` are **not called** while the battle owns them. Nothing is
suspended by a flag.

| boundary | what happens |
|---|---|
| **acquire** | exploration's last use precedes `battle_enter`; the battle may write any of the 288 bytes from the moment the scene exists |
| **release** | `battle_restore` returns with `bt_phase` left at `BT_PHASE_EXIT` |
| **reconstruct** | the reload branch's `load_scene` rebuilds 256 bytes and invalidates 32; it clears `bt_phase` **after** `load_scene` and the fade |

### 2.4 `bt_phase` return-boundary semantics

**`bt_phase` means "a battle scene exists **OR** the overlay has no valid
owner".** One guard in `src/world/demo.s`, between `handle_input` and
`player_update`, branches back to `main_loop` while it is set.

On the pre-M2-E baseline **eleven** steady-state routines ran after battle
release and before reconstruction — `player_update`, `interact_update`,
`npc_tick`, `ent_update_all`, `camera_update`, `stream_update`,
`camera_commit`, `ms_begin`, `player_draw`, `ent_draw_all`, `ms_end`. With the
boundary: **zero**.

**Two things were tried and are wrong:**

* **Clearing `bt_phase` before `load_scene`.** It then reads OFF through the 27
  forced-blank frames of the load, and `support.leave_battle` polls exactly that
  byte — three M2-D tests failed on a *correct* boundary.
* **Using `demo_redraw` instead.** The map and region selectors set it too, so
  testing it would change their accepted behaviour.

### 2.5 The reconstruction contract — 256 + 32

**"All 288 are rewritten" is FALSE.**

| member | bytes | how it is restored | measured |
|---|--:|---|---|
| `attr_shadow` | 128 | **rebuilt in full** by `stream_prepare_scene` | **128 of 128 written** inside `load_scene` |
| `attr_mirror` | 128 | **rebuilt in full** by the `copy_mirror` pass | **128 of 128 written** |
| `attr_stage` | 16 | **safely invalidated** — `str_staged` cleared; `stream_column` fills all 16 before setting it again | **0 reads of a byte not written since the load** |
| `attr_stage_part` | 16 | as above | as above |

**Do not add a redundant clear to make a test simpler.** 021-B §4.5 forbids it;
the existing reconstruction is already paid for by the return's map reload.

### 2.6 The qualification-only consumer, and its absence from production

`src/world/overlay_probe.s` is the **only** battle-side writer that exists. It
is compiled **only** by `make overlay-fixture`, through
`.ifdef ::OVERLAY_PROBE` hooks in `battle_entry.s` and a `-DOVERLAY_PROBE=1`
override; the production link does not include it, and
`HostOverlayFixtureIsolation` asserts the four-override isolation that keeps a
fixture build from overwriting a production artifact.

**It allocates no RAM of its own** — its pattern index, mismatch count and frame
count live in the overlay's **last four bytes**, which works because the overlay
persists frame to frame *within* a battle. **Five patterns, one per battle
frame**: `$00`, `$FF`, `$AA`, `$55` and the address's own low byte — the fifth
**computed**, because a constant pattern cannot distinguish a byte that was
written from one that already held that value.

### 2.7 The capacity is qualified as a MECHANISM, not as a workload

> **288 bytes of scene-exclusive memory have been shown to be safely
> transferable, reconstructible and ownership-enforced. NO FUNCTIONAL COMBAT
> WORKLOAD HAS BEEN QUALIFIED IN THEM.**

**No future battle consumer may assume its implementation is automatically
qualified by M2-E.** A real consumer introduces access patterns, initialisation
order, bounds, lifetime, resource use and per-frame cost that M2-E's probe does
not model. §6.3 lists what such a consumer must qualify for itself.

---

## 3. Inherited resource budgets

### 3.1 RAM, as accepted

| resource | accepted allocation |
|---|--:|
| zero page | 166 B |
| stack page | 256 B |
| OAM | 256 B |
| PPU queue | 256 B |
| physical BSS | 686 B |
| **committed RAM** | **1,620 B** of 2,048 |
| **unallocated RAM** | **428 B** |
| reservation draw | **97 / 124 B** |
| authorised headroom remaining | **27 B** |
| **protected surplus** | **13 B** |
| scene-specific overlay | 288 B (logical) |

**Physical availability and logical scene-exclusive capacity are different
things and must not be added together.** The 428 unallocated bytes are real,
unclaimed RAM. The 288 overlay bytes are **not additional memory** — they are
exploration's bytes, borrowed. A battle has roughly `428 + 288` bytes to work
with *while it runs*, and only the 428 persist.

**THE SURPLUS IS A FLOOR, NOT A POOL.** 13 bytes must stay 13: every byte above
it is a reservation draw. `resource_report.py` and
`test_internal_ram_still_has_documented_headroom` assert **both** that the draw
stays inside its authorisation **and** that the surplus is untouched — a flat
`free >= 512` would report an authorised allocation as VIOLATED.

> **THE 27-BYTE HEADROOM IS NOT BLANKET AUTHORISATION FOR M2-F PERMANENT
> ALLOCATIONS.** 43 of the original 124 were deliberately not taken, and
> assignment 019 §3 forbids allocating speculative inventory buffers, quest
> flags or battle working memory merely because a ceiling permits it. Each draw
> needs its own authorisation.

**Per-entity arithmetic, so a proposal is costed correctly:** twelve parallel
arrays mean one entity **slot** costs 12 bytes, so adding one new per-entity
**byte** costs **8** (one per slot) and adding a ninth slot costs **12**.
`ENT_MAX` is 8 and RAM decided it.

**`$0800–$1FFF` is 6,144 bytes of MIRRORED address space, not spare RAM.**
There is nothing to recover there.

**The stack page is not reusable.** Measured 12 bytes deep before banked
execution and **19 observed** with it, against 256; assignment 017 §1
**decided against** stack-page reuse. 6502 stack overflow wraps within the page
and silently overwrites the oldest return address with no fault, so recovering
any of it would need a canary guard first.

### 3.2 PRG, from the accepted qualification evidence

| bank | role | used |
|---|---|--:|
| 62 | `WORLD` + `WORLDRO` | **6,879** of 8,192 |
| 63 | `CODE` + `RODATA` + `WORLD2` + `WORLDRO2` | **4,227** of 8,192 |
| 4 | `BANK04`, the battle scene | **6,020** of 8,192 |
| 0 | `RESTILE` + `RESSPR` | 135 |
| 1 | `RESMAP` | **6,351** of 8,192 |

**Contiguous free runs:** ~**1,313 B** above `$DAD4` in bank 62, ~**3,709 B**
above `$F087` in bank 63. M2-E's net cost was **+5 bytes** (+10 in bank 62,
−5 in bank 63). **Fixed PRG capacity is fragmented, and that fragmentation —
not the total — is the binding constraint.**

**Banks 2–61 hold 491,520 bytes reachable only through the far-call
convention** (§4.11), at 149 cycles per call and with **nesting unqualified**.

**`RESMAP` is nearly full at 6,351 of 8,192** and `validate_map_bank` names the
maps largest-first if the total does not fit. The per-map cap is 8,000 encoded
bytes; the aggregate cap is the 8,192-byte bank.

### 3.3 CHR

`config/engine-demo.json`'s `chr_unit_roles` is authoritative. **Occupied,
reserved and unallocated are three different states.**

| units | state |
|---|---|
| 0 | world background tileset — 624 B of 39 tiles |
| 1 | **reserved**: the rest of R0's 2 KiB window, addressed whenever unit 0 is |
| 2–3 | **reserved**: R1's window — **and this is where the production font lives**, which is what makes it stable under animated water |
| 4 | production sprite set — 768 B |
| 5–7 | **reserved**: the rest of the sprite pattern table |
| 8–13 | M1-E animated water — three 2 KiB banks, R0 taking **0, 8, 10, 12** |
| 14–15 | M2-D battle background bank 0 — 1,824 B of 114 patterns |
| 16–19 | M2-D battle sprites — the whole 4 KiB sprite table |
| 20–21 | M2-D battle background bank 1 — 1,216 B of 76 patterns, above the sprite region because a background bank may not overlap it |
| **22–255** | **UNALLOCATED** — 234 units, **239,616 bytes** |

**CHR is the one resource that is not scarce.** Background tile indices 39–255
are unused in the world tileset.

---

## 4. Battle scene interfaces

**`src/world/battle.s`, switchable bank 4**, reached by **one far call per
frame**. `BATTLE_SCENE.md` is the governing document; this section is an index
into it, not a replacement.

**Everything below is IMPLEMENTED behaviour unless marked otherwise. No
mechanic exists.**

### 4.1 Entry

`src/world/battle_entry.s`, fixed bank 63. Gesture **SELECT held + A on the
same frame**, checked inside `handle_input`'s A-press branch, and **refused
mid-step** on purpose. `battle_enter` composes the scene and does not return
until the battle is over.

**`ppu_render_on` takes the mask in A, and falling into it is forced blank by
another name.** The battle passes `BG_ON | SPR_ON | SPR_LEFT | BG_LEFT`; the
`BG_LEFT` difference from exploration is deliberate — exploration masks the
leftmost eight background pixels for the M1-C seam and the battle scene has no
seam.

### 4.2 Exit and return

START requests the exit; `battle_restore` returns with `bt_phase` at
`BT_PHASE_EXIT` and the reload branch of `main_loop` reloads the map.

**The return costs no new RAM.** It replays the live player position through the
**existing `entry_*` record**, so `player_init` places the player,
`camera_init` **derives** the camera and `player_init` **arms** `trans_sup_*`.

**The cost is that every NPC re-instantiates at its authored tile.** That is the
arrival path working, is documented, is asserted by a test, and is **not** to be
"fixed" by storing per-NPC state.

**IF A SCENE LOAD TAKES THE NO-FADE PATH, THE BRIGHTNESS STATE MUST ALREADY BE
FULL BRIGHTNESS WHEN THE SCENE'S PALETTES ARE INSTALLED.** `load_scene`
installs palettes **through `fade_colour`**, so clearing `fade_level`
afterwards does not rewrite the PPU. This shipped a black screen past a passing
M2-D qualification: every logical assertion passed and the screenshot was
256×240 of one colour. **`ppu_mask != 0` is not an oracle for "the screen shows
something"** — a visual claim needs a visual oracle.

### 4.3 Composition and recomposition

**Enemies are background tiles, and the sprite budget is why**: four 16×24
party members already cost 24 of the 64 hardware sprites. A background enemy
also has no size limit, which is what makes a four-tile-square boss possible.

**An enemy is composited over the battlefield at BUILD TIME**, through
transparency masks: `.` in a `.battletiles` row is `BT_TRANSPARENT` and
`bt_composite` takes the battlefield's own pixel there. **Only enemy tiles may
be transparent** — nothing is behind a terrain tile.

**A scene is an (environment, formation) PAIR**: `bt_scene_tiles_<env>_<form>`
and `bt_scene_chr`, indexed `env * BT_FORM_COUNT + form`. A CLEAR cell is
**absent from the triple list entirely** — no tile, no VRAM write.

**Colour contract, enforced by `HostBattleEnemyFacing`:** colour 1 is the
filler, 3 the body, 2 the accent, and **colour 0 is forbidden inside an
enemy** — it is the shared backdrop at `$3F00` and is black. M2-D's first
enemies drew bodies in the sky colour and read as a black rectangle with two
eye dots. **Verify artwork by looking at the rendered frame, not the authored
grid.**

`BT_F_REDRAW` requests a full recomposition.

### 4.4 Phases

| constant | value | meaning |
|---|--:|---|
| `BT_PHASE_OFF` | 0 | exploration; no battle scene exists |
| `BT_PHASE_ENTER` | 1 | composing, before the first visible frame |
| `BT_PHASE_MENU` | 2 | the six-command menu |
| `BT_PHASE_SUBMENU` | 3 | a MAGIC or SKILL list |
| `BT_PHASE_TARGET` | 4 | choosing an enemy or a party member |
| `BT_PHASE_ANIM` | 5 | playing a demonstration animation |
| `BT_PHASE_EXIT` | 6 | an exit was requested |
| `BT_PHASE_COUNT` | 7 | |

**`BT_PHASE_OFF` is load-bearing beyond the battle** — §2.4.

### 4.5 Environment and formation selection

`BT_ENV_COUNT = 2`, `BT_FORM_COUNT = 4` (generated into
`build/generated/world_battle.inc`). Four formations across four size classes
(32/48/64/80 px). SELECT cycles the pair inside a battle.

**`bt_sel` persists** across battles — environment in bits 0–3, formation in
bits 4–7, one byte of the 16-byte battle state. It is **not** reset on entry, so
a battle resumes the pair last chosen.

**The attribute layout comes from the authored grid, quadrant by quadrant.**
The old fixed bands are **gone** (020-C §5): `bt_quadrants` is the one
definition the validator and the attribute emitter share, and
`validate_battle` refuses an odd-positioned or odd-sized enemy, or one whose
palette disagrees with any quadrant it covers in **any** environment. A
composited formation then needs **no attribute patch at all**. The horizon is
at tile row 6.

### 4.6 The command demonstration interface — DEMONSTRATION ONLY

**One selection cursor, presented by phase, and the menu column *is* the
list.** `bt_menu_draw` writes six rows of `cursor + six-character label` derived
from `bt_phase`, `bt_cmd` and `bt_sub` **alone** — so entering the ability list
**replaces** the command labels and a stale marker is **unrepresentable at zero
RAM**. 30 of the 84 queue bytes.

**A FLAG THAT IS SET AND NEVER READ IS INVISIBLE TO EVERY TEST THAT READS THE
VARIABLE.** `BT_F_CURSOR` was defined, set on every cursor move and consumed by
nothing: the menu navigated correctly and drew no cursor at all, while
`bt_cmd` was always right. **A test for a visible indicator must read the
NAMETABLE.**

**Three indicators are sprites; the command cursor is not** — a background glyph
is unmistakably a different kind of thing, costs no sprite and cannot flicker.
The acting member is shown by a **yellow name highlight from a SECOND GLYPH
SET** (`WTEXT_TILE_ALT_BASE` = 191, written by `wtext_write_alt`) **so no
attribute byte moves**: a quadrant is two tile rows and the panel's member rows
are 24–27, so recolouring one name by palette would recolour the one below it.

**`BT_F_ALL` is scene state and an ability can inherit it** — clear it on entry
unless the ability permits the mode. The previous single target is restored at
**zero RAM** by ignoring directional input while all-target is set.

**The Resonance mark is deliberately unreachable in ordinary playback**
(020-E.2) and its **capability is retained**: artwork, state, position helper
and draw path all remain, and an injected mark still renders. **Nothing sets
it, so a test must inject one.** `BT_NO_MARK` is `$FF` — clearing `bt_mark` to
**0** means enemy 0, not none.

**`bt_ehit` is written in three places and never read: no damage reaction
renders at all.** Deferred to M2-F with the byte retained.

### 4.7 Party-state access

`src/world/party.s`, bank 63. `PTY_MAX` members, parallel arrays.

**`pty_resolve` is the ONE validation site, and the adjacent-field hazard is
why.** The arrays are `PTY_MAX` bytes each and **consecutive**, so
`sta pty_hp_lo, x` with X = 4 writes the first byte of `pty_hp_hi` — a
different field of the same member, **no fault, plausible result**. `PF_ID`'s
**value** is checked too, because the engine dereferences it
(`chardef_name`, `chardef_sprite`). **The two halves of a 16-bit field must be
adjacent, low first**, because `party_get` reaches the high byte at
`base + PTY_MAX`; `ram_world.s` **asserts** that adjacency.

**`party_count` is a ROUTINE, not a variable, and nothing may iterate on its
result** — a party of two can occupy slots 0 and 3. **Nothing derived is
stored**: the effective combat statistic (base plus equipment) is the obvious
cache and is **deliberately absent**, because §4 of 019 forbids finalising
equipment effects, so there is no formula to cache. Host tests forbid
`pty_sprite`, `pty_name`, `pty_count` and `pty_effective*`.

### 4.8 Text rendering

`src/world/wtext.s`, bank 63. **Not `src/runtime/text.s`** — that one calls
`queue_write_bytes` directly, enforces only the 256-byte queue size, and
`text_emit` **discards the carry**, so a full queue silently drops text.
`src/runtime/text.s` is **unmodified and must stay that way**; what is reused is
the **font artwork**, imported from `assets/diagnostics/font5x7.py` so the two
ROMs cannot drift.

| fact | value |
|---|---|
| `WTEXT_MAX` | **16** — and it bounds a **fill** too |
| repertoire | ASCII 32–94; an unsupported character renders as a **space**, not dropped |
| font location | tile 128, **CHR units 2–3 (R1's window)** — identical under water banks 0/8/10/12 **by construction** |
| cost of a 16-char write | **20 queue bytes** (payload + `Q_CMD_HEADER` 4), **1,220 cycles** |
| cost of a clear | **5 queue bytes** whatever the count, **293 cycles** |
| refusal reporting | `wtext_refused` (queue pressure, retry) or `wtext_bad` (out of range, a caller bug) — **returned to the caller** |

**`wtext_cursor` bounds the cursor BEFORE its first `sta tmp1`**, with an
invalid-cursor sentinel of `$FF` in **`cnt0`**, because a coordinate folded into
an address cannot be validated afterwards and **`and #31` is not a bounds
check** — column 32 *is* column 0 of the next row, and at row 29 that is
**`$23C0`, the attribute table**. A 951-test gate missed this.

**Scratch discipline, measured the hard way:** `wtext_cursor` stores its row in
**`cnt0`** and `wtext_dec` its digit count in **`cnt1`**, so neither can hold a
loop counter across a text call — a battle text loop that did hung `bt_load`
with a black screen. **`tmp7` is the one scratch byte `wtext` does not
touch**; `tmp0`/`tmp1` are the **live cursor** between `wtext_cursor` and
`wtext_write`.

**Row 30 is the attribute table.** The nametable has 30 tile rows, 0–29, and
`wtext_check` refuses row 30 as a caller bug — which is why four members at two
rows each from row 23 does not fit.

**TEXT GOES TO NAMETABLE 0, WHICH THE STREAMER OWNS**, so text over a
scrolling world does not persist. Not a renderer defect and not authorised to
fix.

> **SIMULTANEOUS PRODUCTION TEXT RENDERING AND WORLD STREAMING IS NOT
> AUTHORISED.** 018-A §4. The queue arithmetic (48 + 20 = 68 of 84) is about
> **VRAM bytes only**; the binding constraint is the **main thread's frame**, the
> worst row-streaming frame already uses ~87% of the measured idle slack, and
> **nothing has measured the two in one frame**. What is missing is a
> measurement, not an optimisation.

**The panel's figures are right-aligned**, four digits, written **whole** so a
shrinking value cannot leave a stale digit; `wtext_decr` blanks leading zeros
and **stops one short of the units place**. Layout is exactly **8 + 4 + 4**
(`BT_PANEL_NAME_MAX` = `PTY_NAME_MAX` = 8). The asset compiler refuses an
authored maximum over 9999.

### 4.9 Metasprite services

`src/world/metasprite.s` is the **only** thing that writes OAM, through the
existing `oam_dirty` handshake. **Do not add a second DMA path.**
`ms_begin` … `ms_end` brackets a frame's sprite emission.

**`load_scene` must flush OAM before unblanking** — `OAM_DMA_NOW` in
`src/oamdma.inc` is the one definition and the NMI handler shares it. Removing
the forced-blank flush reintroduces a one-frame flash of the previous map's
sprites on every transition: a defect the owner found by playing and that a
whole round of automated qualification passed over, because the check sampled
OAM one DMA too late.

**Native sprite limits stand.** Four 16×16 metasprites is the scanline limit,
**the player included**. The battle party's **vertical stagger is
load-bearing** — 28 pixels apart against a 24-pixel sprite means no two members
share a scanline, so the party contributes at most 2 sprites to any line;
`validate_battle` enforces the stagger at compile time.

### 4.10 The VRAM queue interface

| | |
|---|--:|
| queue size | 256 B — **not** a budget |
| **production budget `Q_BUDGET_WORLD`** | **84** |
| diagnostic budget `Q_BUDGET_BYTES` | 96 |
| `Q_CMD_HEADER` | 4 |
| `Q_FILL_BYTES` | `Q_CMD_HEADER + 1` = **5** |

**`stream_queue_bytes` refuses a command WHOLE rather than truncating it, and
counts the refusal.** A byte run costs **payload + 4**: the terminator is
written past `ppubuf_len` and overwritten by the next command, so it is never
charged. A fill costs **5 whatever the count**.

**Any two queued text writes in one battle frame exceed the budget** — the menu
column is 66, four party names 48, a message line 30. `bt_update` writes **at
most one per frame**; `bt_message` only **publishes** (`bt_msg` + `BT_F_MSG`)
and `bt_message_write` does the work. **An actor change must redraw only the
NAMES**, because the column's content does not depend on the actor.

**`ppubuf_len` AT A FRAME BOUNDARY IS ALWAYS ZERO**, and two M2-D battle tests
measured it there — one asserted the peak was *exactly 0* while sampling at a
frame boundary, so it would have passed on a build queueing 84 bytes every
frame. **Sample at the instruction the NMI vector points at, and assert the
arithmetic rather than the ceiling.**

### 4.11 Palette and fade services

**`fade_in` and `fade_out` both apply the LOADED MAP's palettes, so neither can
fade any other kind of scene.** `fade_apply` reads `world_palettes` and
`player_sprite_palette`; calling `fade_in` after composing the battle replaced
**every** battle palette with the overworld's.

**The RAMP is shared and the SOURCE is not.** `fade_seq` is `.global` and
`battle_fade_in` walks that very table, far calling `bt_fade_apply`, which
re-applies the battle's own palettes through `fade_colour` and
`stream_queue_bytes` (**60 of the 84-byte budget per step**) and borrows
`fade_buf` — safe, because exploration's fade cannot run while a battle does.

**The approved ramp is `1,1,1,1,2,2,2,2,3,3,4,4` and is owner-locked.** It must
not be refined, shortened or lengthened; `HostApprovedFadeRamp` holds it as a
literal and exists to prevent a second copy.

**A `$00–$3F` palette index is not an RGB value.** Comparing one against
`emu.getScreenBuffer()` reported 0 of 4 cursors drawn on a build where all four
plainly were. Prove a sprite reaches the screen **by difference**: hash its OAM
box with it up and with it down and require the two to differ.

### 4.12 The far-call ABI and bank restoration

`src/world/farcall.s`, fixed bank 63, **26 bytes**. `BANKED_EXECUTION.md` is
the ABI.

| | |
|---|---|
| protocol | set `far_bank` and `far_addr`, then `jsr far_call` |
| valid range | banks **2–61** (`FAR_BANK_FIRST`/`LAST`), `$8000–$9FFF` (`FAR_ADDR_FIRST`/`LAST`) — **deliberately not checked at run time** |
| **cost** | **149 cycles** (trampoline 143 = prologue 73 + epilogue 70, plus the caller's 6-cycle `jsr`) |
| registers | **A and X are NOT argument registers** (`mmc3_set_prg_a` clobbers both); **Y survives**; **C is preserved**; X and Y are clobbered on return; Z/N reflect the returned A |
| stack | **5 bytes per nesting level, accumulating, plus 10 ONCE for an NMI** — depth *n* is `5n + 10`, not `15n` |
| mapper writes | **4 per call** |
| restoration | window A is restored from **`mmc3_banks + 6`** |

**The 184-cycle figure is the probe's complete round trip** and includes 41
cycles of the probe's own work. Only **149** generalises.

> **NESTING IS DESIGNED SAFE AND IS NOT QUALIFIED. PRODUCTION CODE MUST NOT
> NEST A FAR CALL** until nesting is explicitly qualified — 6,374 calls, all at
> depth 1. The design argument is that the outgoing bank is **on the stack**: a
> variable would be overwritten by an inner call and the outer call would
> restore the wrong bank, which is the obvious implementation and is wrong.
> `far_retv` **is** a variable and is safe for the opposite reason — it is
> written only after the callee returns.

**A wrong target bank is uncontrolled execution** — not a wrong answer, and
**not** an inherent CPU jam from opcode `$FF` (that is `ISC abs,X`, an
undocumented instruction that executes). The CPU runs whatever bytes are there
with no defined behaviour and no diagnostic.

**One far call per frame, at the scene level — and it is not free.** The
4,644-cycle measured idle is **not** unreserved capacity: the 4,500-cycle
reservation sits inside it, leaving **144 cycles unreserved**, so **one
149-cycle call already exceeds the unreserved margin** and must be charged to
the reservation explicitly. Ten per frame is **not qualified**.

**A far call is not safe from inside the streamer**: `column_metatile`,
`row_metatile`, `world_palette_at` and `player_terrain_at` are mid-way through
reading the tileset through window A.

**NO CODE IN A SWITCHABLE BANK MAY BE CALLED FROM THE NMI, AND THE NMI MUST
NEVER READ THROUGH A PRG WINDOW.** Both hold today, which is what makes an NMI
during a far call harmless — including **between the `$8000` and `$8001`
writes**, which invariant 3 covers by forbidding the handler any mapper write
at all. Exercised: 99 NMIs during banked execution, **7 inside the switch
sequence**, 0 failures. **An audio driver reading sequence data through window A
would break the convention for everything.**

### 4.13 The existing 16-byte battle state

`src/world/ram_world.s`, **outside** the overlay by decision D5, **unmoved
since approval**.

| byte(s) | name | meaning |
|--:|---|---|
| 1 | `bt_phase` | `BT_PHASE_*` — **and the overlay ownership indicator** (§2.4) |
| 1 | `bt_actor` | the active party slot |
| 1 | `bt_cmd` | command cursor |
| 1 | `bt_sub` | submenu cursor |
| 1 | `bt_target` | target index |
| 1 | `bt_flags` | `BT_F_*` |
| 1 | `bt_timer` | animation and message timer |
| 1 | `bt_msg` | which demonstration message is displayed |
| 1 | **`bt_sel`** | **environment bits 0–3, formation bits 4–7 — PERSISTS across battles** |
| 1 | `bt_adv` | advance/return pixel offset of the acting character |
| 4 | `bt_pose` | per-member demonstration pose, `PTY_MAX` bytes |
| 1 | `bt_mark` | which combatant shows a Resonance mark, + side |
| 1 | `bt_ehit` | which enemy shows a damage reaction — **written, never read** |
| **16** | | |

---

## 5. Timing constraints

**Every figure below is a SAMPLED MEASUREMENT of a specific workload. None is
an exhaustive worst case and none is an authorised allowance.**

| | measured | ceiling |
|---|--:|--:|
| **minimum water-vblank margin** | **109 cycles** | — |
| battle VRAM queue high-water | **66** | 84 |
| queue refusals / partial drains | **0 / 0** | — |
| OAM occupancy | **28** | 64 |
| maximum sprites per scanline | **4** | 8 |
| sampled battle stack depth | **16 bytes** (12 outside the NMI) | 256 |
| sampled NMI entry → last PPU write | **1,674 cycles** (max of 40; min 624) | 2,276 |
| `battle_compose`, render_off → render_on | 84,563 cyc (2.8 frames) | — |

### 5.1 The water-vblank margin is a cliff, and it moves

**`water_tick` MUST be called immediately after `jsr wait_frame`, and one line
earlier is a whole frame earlier** — the position above `wait_frame` put the
MMC3 R0 write at frame cycle 3,700–19,200, which would tear the screen.
Measured, not reasoned.

The margin is **recorded AT the write**, so the tick's cost is already spent and
subtracting it again double-counts. Swept across the production route and
synthetic states 0, 1 and 9 over 16 phase offsets — **1,308 writes, all inside
vblank** — the minimum is **111** at M2-C and **109** at M2-D, and every
workload's minimum coincides with a **row-streaming** vblank where the NMI
drains 48 of 84 queue bytes.

**It is not a constant.** M2-D added no work to the steady frame, but
`metasprite.s` gained two procs and `battle_entry.s` 209 bytes of `WORLD2`, so
bank 62/63 code **relocated** — and on the 6502 an indexed read costs **+1
cycle when the index carries across a page**. Only one of four workloads moved
and the specific access was not isolated. **Re-measure after any change that
moves bank 62 or 63 code.**

> **AN AUDIO DRIVER HAS ABOUT 109 CYCLES OF VBLANK BEFORE THE WATER BANK WRITE
> LEAVES IT.** That is a measured margin, not an allowance.

The operative check is `tools/measure_water_vblank.py`, which fails on any
rendering-enabled write outside vblank **and** on observing no animation
updates at all. `tools/break_water_timing.py` is the control and **must keep
failing** (160 of 160 writes outside vblank, exit 1).

**Mesen does not show a mid-frame CHR bank change**, so only cycle measurement
catches a mistimed write — four rendered-frame methods all passed on the broken
build. **Do not claim rendered tearing verification on cycle evidence**; 014-C
§2 replaced that criterion with timing qualification under an **explicit
architectural exception**.

### 5.2 The main thread's frame is the binding constraint

**Not the vertical blank.** The worst row-streaming frame already uses about
**87%** of the measured idle slack. Do not equate a spare-loop percentage with
total frame utilisation — **the spare-loop counter is advisory**, is latched for
the previous interval, and produced three false reservation violations during
008-A.

**Any capacity or headroom claim must come from the complete-frame accounting
in `tools/frame_budget.py`**, which charges every cycle including the NMI.

**The synthetic reservation and the production contract are different numbers.**
The eight-active / three-rendered synthetic workload's reservation was revised
to **3,750**; **production qualification keeps 4,500**. Never quote one as the
other. **Only 1 px/frame scrolling is qualified.**

> **FUTURE COMBAT SYSTEMS MUST ESTABLISH THEIR OWN COMPLETE-FRAME COSTS AND
> DEMONSTRATE PRESERVATION OF THE INHERITED TIMING CONTRACTS.** Nothing in
> M2-E's measurements transfers to a workload M2-E did not run.

---

## 6. Qualification obligations

### 6.1 The accepted inventory

| | accepted |
|---|--:|
| regression tests | **1,287** — 0 failed, 0 errored, **0 skipped** |
| Mesen items | **47** |
| Mesen checks | **2,410** — 0 failed |
| negative-control objectives | **29** |
| reproducible ROM targets | **3** |

**Iterate with `make test-quick`; gate with `make test` or
`make test-parallel`, once.** `test-parallel` runs the same complete inventory
in about a third of the time and reconciles it as **set algebra over test
identifiers** — missing, duplicated and unexpected are each **fatal**, because
a count alone would pass while running one test twice and omitting another.
**The serial `make test` is preserved permanently as the reference**, and
**a gate run reports zero skips**. **Reproduce any parallel failure serially
before believing it.**

**Serialise builds against verification runs.** Never rebuild the ROM while a
suite, a Mesen qualification or a long measurement is reading it. **Regenerating
assets IS a build**: `make world-assets` rewrites the generated tables and
`make world` links them.

### 6.2 The three evidence classes, which must never be conflated

| class | what it proves | M2-E instance |
|---|---|---|
| **production-authentic** | the unmodified ROM behaves correctly, driven only through the controller | `world-overlay`, 58 checks — reached the eastern overworld clamp with every leg asserted |
| **fixture-authentic** | an **isolated test build** behaves correctly in a state no authored content can reach | `overlay-fixture`, 205 checks |
| **instrumented** | behaviour under injected state | `world-overlay-poison`, 125 checks |

A harness script declares `H.mode("authentic")` or `H.mode("instrumented")`
before `H.run`. **Authentic execution may not write emulated memory, inject
state, add a cheat or load a save state** — the harness enforces this by
replacing those entry points — and its evidence goes to a separate directory.
**Instrumented evidence must never be cited as describing unmodified
gameplay**, and **no save-memory test may use the save-RAM reporting channel**,
because it would overwrite the bytes under test.

**An observation on a fixture ROM is evidence about the ENGINE**, not about the
shipped game's content, and no figure measured on one may be quoted as a
production measurement.

### 6.3 What must be carried forward

| obligation | mechanism |
|---|---|
| overlay **ownership** | `tools/qualify_overlay_ownership.py` — classifies every access by phase **and by address**, from ld65's module extents |
| overlay **lifecycle** | `tools/qualify_scene_lifecycle.py` — asserts prohibited code did not **run** (11 entries on the baseline, 0 now) |
| **reconstruction** | `tools/qualify_overlay_reconstruction.py` — the 256+32 contract **per byte** |
| read-before-initialisation | the reconstruction qualifier's zero-read assertion, plus the fixture's `uninitialised` control |
| boundary integrity | `act_pending + 1 = bov_base`, `ent_def = BOV_END`, link-time |
| party-state integrity | `test_the_party_survives_every_transition`, with **at least two distinct maps asserted** |
| NVRAM isolation | boot leaves PRG NVRAM write-protected (`$A001 = $C0`); reset must never write `$6000–$7FFF` |
| displayed palettes | `displayed_palette_mismatches` in `test_emulated_world.py` — **the one oracle**; `maplib.attr_quadrant` — **the one quadrant mapping** |
| **visibility** | the corrected **physical-register** oracle in `qualify_world_visibility.lua` |
| visibility controls | `break_visibility_black_frame.py` (**persistent** black) and `break_visibility_transient_black.py` (**one-frame** black) |
| inventory reconciliation | `gate_runner.py`'s set algebra |
| fixture isolation | `HostOverlayFixtureIsolation`, `HostIsolatedBuildTargets`, `HostAxisFixtureIsolation` — all four Makefile overrides |
| reproducible builds | `check_determinism.py` on all three targets |
| control anchoring | `HostNegativeControlAnchors` — **every control's patch must still apply, and every control key must select a non-zero number of tests** |

**Three oracles, three claims, and none may substitute for another.** A
**corruption** oracle cannot see a missing return boundary: measured, the
continuation frame reads **none** of the 288 bytes, because entry at a
completed step leaves `cam_x` a multiple of 8 and `attr_track_owner` returns at
its no-change test. The `no_boundary` control fails the lifecycle oracle while
all ten `EmulatedBattleReturnLifecycle` tests **pass**, which is the point.

**Two control checks are mandatory for any milestone qualification** (020-G §4)
and `HostNegativeControlAnchors` enforces both **from the gate**: every patch
must still apply, and every key must select a non-zero number of tests. **A
must-fail key that selects no tests PASSES the control** — `unittest -k` with a
name nothing matches exits non-zero under discovery. **A qualification report
may not quote a control count without them.** Nine vacuous test shapes have
been found in this project; "19 controls" was once true with three of them
verifying nothing.

> **FUTURE OVERLAY CONSUMERS REQUIRE ADDITIONAL QUALIFICATION COVERING THEIR
> ACTUAL ACCESS PATTERNS, INITIALISATION, BOUNDS, LIFETIME, RESOURCE USAGE AND
> TIMING.** M2-E qualified a probe, not a combat system.

---

## 7. Outstanding combat requirements

From `docs/design/BATTLE_SYSTEM_DESIGN.md` and the milestone scope. **This is a
survey of what is unfinished, not a design and not an authorisation.**

### 7.1 Implemented infrastructure

Scene separation in bank 4 via one far call per frame; two environments and
four formations with build-time compositing through transparency masks; the
attribute layout derived from the authored grid; party state (`party.s`) with
single-site validation; production text rendering (`wtext.s`); the far-call
ABI; the 288-byte scene overlay with its ownership, lifecycle and
reconstruction contracts; palette and fade services with a battle-specific
palette source; metasprite rendering with a compile-time-enforced stagger; the
16-byte battle state.

### 7.2 Demonstration-only behaviour

The six-command menu and its submenus; the targeting interface and its
single/all toggle; the acting-member name highlight; the demonstration messages
and poses; `bt_adv`'s advance/return offset; the Resonance mark as a **retained
but unreachable** capability. **None of these resolves an action, computes a
value or changes any state outside the battle.**

### 7.3 Outstanding approved requirements

* **the effective-statistic derivation** (base plus equipment) — named in
  `M2C_REPORT.md` §11 as the first thing a battle needs and the first thing
  M2-C deliberately did not define;
* **the visual damage reaction**, deferred here with `bt_ehit` retained,
  written in three places and read nowhere;
* **the row assignment interface** — the rows are *rendered* and nothing lets a
  player *change* a character's row.

### 7.4 Architectural decisions still requiring Headquarters authorisation

* **every numerical balance parameter** — damage coefficients, accuracy curves,
  initiative variance, status durations, encounter intervals;
* **RES and LCK** — 8 bytes, unallocated;
* **Resonance mark storage** — ~2 bytes per combatant, unallocated;
* **Resonance's mechanics**, `[RESERVED]` in the design;
* **the combat rules themselves**, `[RESERVED]` in §2 of the design;
* **any permanent RAM draw** against the 27-byte authorised headroom;
* **far-call nesting**, if a design needs it;
* **simultaneous text rendering and world streaming**, if a design needs it.

> **DO NOT DESIGN NEW COMBAT SYSTEMS, ASSIGN STATISTICS, INVENT MECHANICS,
> ALLOCATE NEW RAM OR IMPLEMENT COMBAT CODE ON THE STRENGTH OF THIS DOCUMENT.**

---

## 8. Known limitations and maintenance obligations

Carried forward from `M2E_CLOSURE.md` §7. **Recorded obligations, not
authorisation to implement corrective changes now.**

1. **No functional production consumer of the overlay exists.** The only
   battle-side writer is the qualification-only probe.
2. **NPC positions reset to authored origins after a battle** — M1-D.1 arrival
   behaviour, deliberately unchanged, not to be "fixed" with per-NPC state.
3. **SELECT cycles the diagnostic NPC benchmark populations**, and **diagnostic
   controls require separation from final gameplay controls before a demo
   release.** The Executive observed this and it is expected inherited
   behaviour.
4. **Qualification is sampled rather than exhaustive** — every cycle figure,
   queue high-water, stack depth and vblank margin.
5. **Physical NES validation remains deferred** — `PHYSICAL_VALIDATION.md`,
   never automated.
6. **The visibility accessor should be hardened before an emulator upgrade.**
   The corrected oracle reads `ppu.mask.backgroundEnabled` /
   `spritesEnabled` from `emu.getState()`; a Mesen upgrade could rename or
   restructure that. Relatedly, the overlay's alias visibility depends on ld65
   recording `seg=` for an address-valued equate —
   `HostAddressValuedAliasVisibility` fails loudly if a toolchain change drops
   it.
7. **The visibility control's summary line double-counts** its failing checks
   (15 and 10 reported where the item's own report says 10 and 5, counting
   duplicated summary lines). **The per-control halves and the item report are
   authoritative.**
8. **Superseded historical inventory counts must not be reverted to.** The
   host-test inventory is **artifact-dependent** (525 with only `make world`,
   579 after `make all`, 614 at closure) and the gate inventory moved
   1,211 → 1,215 → 1,216 → 1,287 for reasons recorded in
   `M2E_QUALIFICATION.md` §2.
9. **Stale temporary worktree cleanup.** An aborted Mesen run leaves
   `build/mesen/*/.mesen-home/.config/Mesen2/Debugger` without owner write
   permission, so a control worktree under `/tmp` can survive both
   `git worktree remove --force` and `shutil.rmtree`. The driver now uses a
   unique path per run and **reports** a cleanup it could not perform; two
   directories from this milestone remain on disk.
10. **Three dead allocations retained by decision D3** — `attr_buf` 64 B,
    `scene_tmp`'s upper 15 B, `str_sel` 1 B; `world_render_view` is `.global`
    and in the Lua prelude with **no caller**. Reclamation is **deferred by
    Headquarters**; do not "fix" them.
11. **The stage-2 extension to the row buffers is NOT approved.** D4 says
    exactly 288, and `stream_row`'s writes are not gated the way `attr_stage`
    is.
12. **The precise origin of the one-cycle visibility phase shift is not
    isolated.**

---

## 9. Where to start reading

| before touching | read |
|---|---|
| anything | `docs/architecture/ENGINE_OVERVIEW.md`, `HARDWARE_CONTRACT.md` |
| the overlay | `PRODUCTION_MEMORY_MAP.md` §3a, `BATTLE_SCENE.md` §8, `M2E_QUALIFICATION.md` |
| the battle scene | `BATTLE_SCENE.md`, `docs/design/BATTLE_SYSTEM_DESIGN.md` |
| party state | `PARTY_STATE.md` |
| text | `TEXT_RENDERING.md` §4.1, §5a, §5.1 |
| banked execution | `BANKED_EXECUTION.md` §10 |
| per-frame work | `FRAME_TIMING.md`, `PRODUCTION_FRAME_TIMING.md` §4 |
| the harness | `REFERENCE_EMULATOR.md` §4, §4a |
| what resource is left | `M1_RESOURCE_LEDGER.md`, `M2_MEMORY_LEDGER.md` |
| what is verified, and by what evidence | `M1_COVERAGE.md`, `M2E_QUALIFICATION.md` |

**And `CLAUDE.md`, which carries the project's accumulated defect lessons.**
Most of what is in this document is there in compressed form; the ones that cost
the most to learn are about **disbelieving a passing test**.

---

## 10. M2-F.2 — initiative and individual turn progression (ACCEPTED)

> **Technical production acceptance granted; Executive functional validation
> PASSED 13/13 with no observations; pending final Headquarters
> administrative closure.** Accepted artifact
> **`943ca55273c2785f78c5ef0058c898ccd85bb354d7a8e07bd52256d538a4cd3b`**,
> production-source revision
> **`57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`**. The full record is
> `M2F2_CLOSURE.md`; the living descriptions are `BATTLE_SCENE.md` §9 and
> `BANKED_EXECUTION.md` §11.

### 10.1 What M2-F.2 delivers

**Who acts, in what order, and when the round ends — and nothing else.** There
is still **no combat mechanic**: no damage, healing, status processing, enemy
behaviour, victory, defeat, reward or drop. `bt_ehit` is still written and
never read.

| delivered | where |
|---|---|
| a seeded generator and an unbiased range sampler | `combat_sched.s`, bank 5 |
| an initiative roll and tie key per eligible combatant | `roll_one` |
| a sorted turn order and per-turn actor publication | `build_order`, `do_select` |
| round progression with one turn per eligible combatant | `complete_turn` |
| input ownership gated on the scheduled actor | `cb_sync_actor`, bank 4 |
| diagnostic transition authority, MENU-only | `cb_diag_request`, bank 4 |
| runtime logical-sample accounting | `rng_calls`, two `inc` in `roll_one` |

### 10.2 LOCKED: the initiative arithmetic and tie-breaking

**Do not re-derive these. They are qualified exhaustively and a change
invalidates that evidence.**

* **Generator: xorshift32 `(8, 9, 23)`**, in that order — `x ^= x<<8;
  x ^= x>>9; x ^= x<<23`. **Not** the textbook `(13,17,5)`.
* **Spread** = `clamp(agility >> 1, 4, 48)`; the bound `n = spread + 1`.
* **Initiative** = `agility + roll`, **saturating at 255**, then
  `− (spread >> 1)`, **floored at 1**. Qualified over all **65,536**
  `(agility, raw byte)` pairs: 5,880 saturate, 514 floor.
* **Range mapping** is rejection-based: a power-of-two bound takes the
  **unconditional** mask path; otherwise the threshold is
  `256 − (256 mod n)` and a byte at or above it is **rejected**. Retry budget
  **four per invocation**; exhaustion **suspends** the sample. Qualified over
  **12,032** `(bound, byte)` pairs on the real routine.
* **Order comparator** (`before`): initiative **descending**, then the tie key
  **descending**, then the slot index **ascending**. The tie key is a
  full-byte sample, unrestricted.
* **Roll budget: at most two combatants per invocation**, counted at
  `roll_one`'s entry address.

### 10.3 Round and turn progression, eligibility, ownership, freshness

* Stages are packed into `cb_turn` as `(stage << 4) | cursor`:
  `INIT $00 · ROLL $10 · SORT $20 · SELECT $30 · ACTIVE $40`. The **fixed
  bank** compares against `CB_STAGE_ACTIVE` and does not enter bank 5 above
  it — that conditional dispatch is part of the contract, not an
  optimisation.
* **Eligibility keeps six independent meanings** (`LIVE`, `ENEMY`, `ALIVE`,
  `DEFEND`, `ACTED`, `FLED`, `REVIVED`), qualified over all 256 flag values.
  **An absent slot has LIVE and ALIVE both clear, so those two checks are not
  independent on real data** — that is why all 256 are driven.
* `cb_order` holds **eligible slot indices only**, sentinel-filled with `$FF`.
  Both order-index bounds matter and **each masks the other**: removing one
  changes nothing observable.
* **An in-range actor that the order does not name is the dangerous case**, not
  an out-of-range one. S12 exists because S6 could not see it.
* **Completion freshness:** `complete_turn` compares `act_actor` against
  `anm_subject` and **rejects a mismatch rather than migrating it**. A forged
  claim consumes nobody's turn.
* **`both_sides_live` holds the round when one side has no living combatant**,
  bounded, consuming no RNG, publishing `$FF` — and **it is not victory**.
* **Enemy turns are a placeholder with no timer.** `cb_sync_actor`'s enemy arm
  releases the stage in the same invocation it observes an enemy actor;
  measured at **1–4 frames (17–67 ms, mean 2.1 frames)** over 32 observed
  enemy turns. A player perceives no pause.

### 10.4 Runtime logical RNG accounting

**`rng_calls` counts COMPLETED LOGICAL SAMPLES, modulo 256** — one initiative
range sample and one full-byte tie sample per combatant **eligible at round
initialization**, so a full eight-combatant round advances it by **exactly
16** and it wraps every sixteen rounds.

* **A rejection is not a sample.** The counter is incremented *past* the
  acceptance branch, so rejected draws, exhausted budgets and suspended
  slices increment nothing; a resumption counts **once**, on completion.
* **Lifetime:** battle entry clears it (`init_scalars`); a **formation
  replacement preserves it** and the new round adds to it; an
  **environment-only change preserves it exactly**.
* **Nothing else may write it.** It is two `inc rng_calls` in `roll_one`,
  6 bytes of bank 5, 12 cycles per completed pair.
* **It is not a raw-draw counter**, and a test that reads it as one will be
  wrong by the rejection rate.

### 10.5 Diagnostic and maintenance authority

* `cb_diag_request` is the **one definition** of START, SELECT and
  `B + SELECT`, and all three are honoured **only while `bt_phase` is the
  command menu**. That scope predates M2-F.2 — `bt_input`'s menu arm had it
  at `6571598` — and must not be widened.
* `cb_initialize`'s three paths are the maintenance contract: **entry**
  establishes everything, a **formation replacement** re-establishes the four
  enemy slots only, an **environment change writes nothing at all**. It
  compares nothing and rewrites unconditionally; the rejected alternative —
  comparing `(definition id, slot presence)` — carries a wounded creature
  forward under a fresh one's identity.
* **An input edge is consumed on the common path**, because one video frame
  can carry **two** logical battle-loop iterations.

### 10.6 Presentation integration

* The scheduled actor reaches the screen through `bt_actor`, which the
  inherited name highlight and ready displacement already read — **zero
  additional presentation state**.
* **The highlight follows the actor by two frames**: the 48-byte name redraw
  goes through `stream_queue_bytes` and the NMI drains it in the next vertical
  blank. That is a rendering-pipeline boundary, not latency to remove.
* **Bank 4's entire authority is the completion claim and the stage release** —
  measured write ledger `{anm_subject: 9, cb_turn: 18}`, with **zero** writes
  to `act_actor`, `cb_flags` or `rng_state`.
* **The manual actor cycle is retired.** LEFT/RIGHT no longer change who acts;
  the gesture is inert by construction and a test asserts it cannot alter
  ownership.

### 10.7 Final memory and execution contracts

| | |
|---|---:|
| Bank 4 / Bank 5 / Bank 63 world code | 2,773 / **1,562** / 4,305 B |
| cumulative fixed-bank draw (ceiling 83) | **78 B**, 5 protected and unspent |
| zero page / BSS / committed RAM | 166 / 694 / 1,628 B |
| unallocated RAM · reservation draw · surplus | 420 B · 105/124 · **13 B** |
| combat overlay | **235/288 B**, 53 spare |

**M2-F.2 added no permanent RAM of any kind** — its working state is eleven
`=` aliases over `cmb_a` and `cmb_prod`, which M2-F.1 established. CHR is
byte-identical to M2-F.1's.

Execution: **far-call nesting depth 1** (nesting remains forbidden), **one
scene call per logical iteration** in every workload class, **two far calls
per frame** at most, **stack 23/256**, **queue 66/84 at NMI entry**, **zero
missed deadlines**, **water-vblank minimum 109 cycles** with the **100-cycle
escalation threshold retained**. All sampled, none transferable.

### 10.8 The protected regression baseline

**1,432 test identities.** The 1,430 M2-F.2 inherited plus the two targeted
accounting tests; **nothing was removed**, and the one B1 semantic replacement
from 022-E.3-R is Headquarters-approved and preserved.

### 10.9 Accepted qualification limitations

1. **Controlled-seed equivalence extends through initial actor publication**,
   not complete multi-round execution.
2. **D03 (ROUND_SORT) is qualified instrumented**, not authentically — the
   stage does not survive to a frame boundary an unmodified controller edge
   can reach. D04 is the authentic corroboration.
3. **`index_bounds` cannot discriminate authentically**; its defect needs an
   injected order entry and its discrimination lives at S12.
4. **The readiness predicate exists in two harness copies**, because
   `harness.lua` was outside the authorized file list.
5. **Sampled cycle figures are not proven bounds** — the costliest bank-5
   invocation measured 2,975 against a calculated worst of 4,062.
6. **Simultaneous production text rendering and world streaming remains
   unqualified** and unauthorised.

### 10.10 Deferred combat functionality, and what M2-F.3 depends on

**Nothing below is authorised, and M2-F.3 design has not begun.**

| deferred | note |
|---|---|
| action resolution and damage | the `act_*` singletons exist and are cleared; nothing resolves |
| healing, status processing | the status bytes exist and nothing reads them |
| functional enemy AI | `cb_ai` is stored and **nothing dispatches on it** |
| victory, defeat, outcomes | `cb_outcome` exists and is required to stay 0 |
| rewards and drops | M2-F.6 |
| the visual damage reaction | `bt_ehit` retained, unread |
| every numerical balance parameter | needs Headquarters authorisation |

**Dependencies a successor inherits:** the locked arithmetic of §10.2; the
stage encoding and its fixed-bank comparison; the completion-freshness
comparison; the accounting contract of §10.4, which any new RNG consumer must
either respect or explicitly extend; the MENU-only diagnostic scope; and the
**19 bytes of permanent RAM headroom** left in the reservation.

**Outstanding project-level risks, unchanged in kind:** internal RAM is the
binding resource, the vertical-blank margin is **109 cycles** with an audio
driver the obvious next claimant, and fixed PRG bank capacity remains
fragmented. The publication-authorization gate is **procedural, not
technical**, and no revision is authorized for publication.

---

## 11. The final R4 refinement baseline (ACCEPTED — this is the current one)

> **This section supersedes §10's artifact identities and nothing else.**
> §10's interfaces, locked arithmetic, accounting contract, limitations and
> deferrals all stand unchanged; the three refinement revisions changed
> presentation and recorded state, not the scheduler. Where §10 and §11
> disagree about a hash or a test count, §11 is current.

| identity | value |
|---|---|
| production ROM | **`7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b`** |
| production-source revision | **`72438934c95220f87a0f22f3bea8cc2ce11dbcf0`** |
| release package | `release-m2f2-r1/` (97 files, manifest-complete) |
| closure record | `M2F2_REFINEMENT_CLOSURE.md` |
| technical production acceptance | **granted** |
| Executive validation | **7 / 7 PASS — Approved**, EV-H01…EV-H07, no observations |
| protected regression baseline | **1,437 / 1,437 PASS**, zero skips |
| independent Mesen qualification | **1,181 checks, zero failures** |
| defect M2F2-PRES-001 | **CLOSED** |

### 11.1 What the three refinement revisions changed

Nothing in the scheduler. `combat_sched.s` is **byte-identical** from the
M2-F.2 acceptance through R4; `qualify_world_overlay.lua` is unchanged; no RAM
was allocated and none was moved.

| revision | change | source |
|---|---|---|
| **R2** | `rng_calls` counts **completed logical samples**, two `inc` in `roll_one`, 6 bytes of bank 5 | 022-E.3-R2 |
| **R3** | the automatic ready-position displacement is **removed**; party members stand at their authored positions throughout a turn | 022-E.7 |
| **R4** | the highlight-ownership correction, four instructions at the top of `bt_load`, 10 bytes of bank 4 | 022-E.9 |

### 11.2 The highlight-ownership contract, which a successor must not break

`bt_actor` is **presentation** state and `act_actor` is **scheduler** state,
and the second owns the first. A composition entered before the scheduler has
published an actor must not paint a highlight, so `bt_load` reads `act_actor`
first and writes `CB_EMPTY` into `bt_actor` when the scheduler has published
nobody. Omit that and the highlight appears on the first composed frame against
whatever `bt_actor` happened to hold — which is the defect M2F2-PRES-001 was,
and `break_prod_premature_highlight.py` is the control that keeps it closed.

**Three consequences for anyone touching the battle scene:**

1. **A stale presentation byte survives a composition that invalidates it.**
   `bt_actor` is not cleared by `battle_init_state`, by `BT_F_REDRAW`, or by a
   formation change. Any future presentation byte derived from scheduler state
   needs the same explicit re-derivation at composition, or it inherits the
   previous scene's value.
2. **A settlement test needs two stages, and conflating them hides a defect.**
   `settle_presentation()` waits up to 240 frames for the **scheduler** to
   publish (Stage A) and then 3 frames for **presentation** to agree (Stage B),
   with distinct failure messages. A single-stage wait reports a scheduler that
   has not run yet as a presentation failure, and vice versa.
3. **The authored positions are now the only positions.** `bt_ready_offset` is
   gone, not disabled. A test that compensates for displacement passes on a
   build that reintroduces it; `test_the_authored_positions_are_never_written`
   and `test_no_automatic_ready_displacement_remains` are what prevent that,
   and the second strips comments before checking so it cannot match the prose
   describing the removal.

### 11.3 Resource position at R4

| resource | drawn | note |
|---|---|---|
| bank 4 | 2,750 of 8,192 | **23 bytes net recovered** and retained unreallocated |
| bank 5 | 1,562 of 8,192 | +6 for the accounting correction |
| bank 63 | 4,305 of the 4,310 ceiling | **78 of 83 authorised, 5 protected bytes unspent** |
| zero page / BSS | 166 / 694 | **no new permanent RAM in any of the three revisions** |
| reservation draw | 105 of 124 | **19 bytes of headroom**, surplus 13 intact |
| combat overlay | 235 of 288 | 53 spare |

**No measured margin is discretionary execution authorization.** The 23
recovered bank-4 bytes, the 5 protected fixed-bank bytes, the 19 bytes of
reservation headroom and the 53 overlay bytes are all **unallocated and
unauthorised**, not available capacity.

### 11.4 Timing at R4

Worst sampled ACTIVE frame **11,539 cycles**, remaining sampled active margin
**18,241**; costliest bank-5 invocation **2,975** against a calculated worst of
4,062; costliest sampled presentation call **332**; stack high-water **23 of
256**; VRAM queue high-water **66 of 84** read at NMI entry; far-call depth
**1** with a maximum of **2 per video frame** and zero frames above the bound;
**zero** missed deadlines; water-vblank minimum **109 cycles** with **zero**
rendering-enabled writes outside vblank in 1,308, escalation threshold **100**.

### 11.5 What is still not authorised

Everything §10.10 lists, unchanged. **M2-F.3 design has not begun**, no
numerical balance parameter is authorised, and **publication of any revision
remains reserved to the Executive** — the gate is procedural, not technical,
and `tools/check_publication_authorization.py` reports its state rather than
granting it.

---

## 12. M2-F.4, closed by 024-F

`M2F4_CLOSURE.md` is the closure record and `M2F4_ACCEPTANCE_MATRIX.md` the
86-criterion disposition. What a successor inherits:

### 12.1 What exists now that did not

Enemy turns execute autonomously through the shared resolver — `cb_enemy_turn`,
`ai_action` and `ai_target` in `src/world/combat_sched.s` (bank 5) — and the
presentation reads: the acting enemy's own composited tiles pulse three times,
a struck enemy's leave the screen once for twelve frames, a struck party
member's sprites flicker, and the command prompt and name highlight follow the
**scheduler's ownership verdict** rather than the phase or elapsed time.

**`bt_actor` means "which name is highlighted" and `act_actor` means "who is
acting".** Anything about the artwork reads `act_actor`; only the highlight
reads `bt_actor`, which is `CB_EMPTY` whenever no party actor owns an
interactive turn. Three consumers had the old meaning and the acting member
consequently never posed or advanced.

### 12.2 The resource position, and it is tighter than M2-F.3's

| bank | occupancy | ceiling | free |
|---|--:|--:|--:|
| 4 | 3,567 | **3,567** | **0 authorized** |
| 5 | 3,069 | 3,412 | 343 |
| 6 | 3,435 | 3,440 | 5 |
| 63 | 4,269 | 4,269 | **0 authorized** |

**Two banks are now at their ceilings.** Bank 4 joined bank 63 there, and both
are asserted from the gate. The combat overlay holds 238 of 288 with **50
protected spare bytes that may not be drawn without a new ledger**. Permanent
RAM is unchanged: draw 105 of 124, protected surplus 13, zero new bytes.

### 12.3 The five-byte fix that is specified and not authorized

The enemy painter re-reads `bt_enemy_want` at pass completion rather than
capturing it, which leaves a **one-frame margin** on THE WARDEN. Encoding the
pass direction in bit 7 of `anm_shake` removes the re-read and costs about
five bytes of bank 4. `M2F4_ACCEPTANCE_MATRIX.md` §5 specifies it. It is not
authorized and the hazard is covered by an oracle instead.

### 12.4 What a combat successor must still not assume

* **Victory and defeat do not exist.** A defeated formation or a wiped party
  holds safely and forever; there is no resolution presentation and no reward.
* **Enemies have no abilities, costs, healing or all-target actions.** AI06,
  AI09 and AI14 are NOT APPLICABLE for that reason and become testable the
  moment one is added.
* **Two of the four behaviour classes are indistinguishable in effect** —
  AGGRESSIVE and CASTER both select ATTACK.
* **No numerical balance parameter is authorised**, including WREN's
  deliberate outlier statistics.
* **The weak pose's artwork is CH002-D's**, by Headquarters disposition. The
  runtime selection is qualified and must be preserved: `HP ≤ floor(max/4)`
  with KO taking precedence.
* **Diagnostic controls are still mixed with gameplay controls.** The M2-E
  obligation to separate them before a demo release is unmet.
