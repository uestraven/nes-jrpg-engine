# The M1 world engine — baseline package

**This is the completed M1 WORLD-ENGINE FOUNDATION. It is not a completed
JRPG engine.**

That distinction is the first thing in this file because it is the easiest
thing to get wrong about this package. What is here is a qualified NES world
engine: a player who moves on a metatile grid, a camera that scrolls one pixel
per frame in both axes, a tile and attribute streamer that keeps a 32x60
nametable ring correct while it does, up to eight entities with collision and
authored behaviours, map transitions with an approved fade, buffered
interaction dispatch, and animated background terrain.

**What is NOT here:** dialogue, combat, inventory, equipment, character
progression, quest state, saving the player's position, music, or sound.
`interact_update` publishes a *reference* — an interaction id and the map and
NPC it came from — and flashes the screen. **That is not conversation.**

M2 and beyond are unauthorised. `M2_READINESS.md` records the decisions that
must precede them, and the three resource conflicts that will bind them.

---

## What is in this package

| | |
|---|---|
| `rom/` | the owner-accepted production ROM, its raw PRG and CHR images, and the build manifest |
| `SHA256SUMS` | checksums for everything in `rom/` |
| `REVISION.json` | the source revision this package was built from |
| `architecture/` | the engine's architecture and interface documentation. **Start with `ENGINE_OVERVIEW.md`** |
| `assets/` | the asset-format contracts: the metatile format and the supported map contract |
| `build/BUILD_SYSTEM.md` | how to reproduce the ROM |
| `decisions/` | the project's decision records |
| `M1_RESOURCE_LEDGER.md` | the definitive resource ledger, reconciled against the linker |
| `M1_COVERAGE.md` | the qualification coverage matrix: what is verified, and by what kind of evidence |
| `M2_READINESS.md` | what must be decided before combat |

## Reproducing the ROM

`build/BUILD_SYSTEM.md` is the full procedure. In short: cc65 2.19 (`ca65`
and `ld65`), then

    make world

which must produce a ROM whose SHA-256 matches `SHA256SUMS`. `make validate`
and `make world-validate` perform a complete second build and compare the
artifacts byte for byte — **the build is deterministic and that is a tested
property**, not a claim.

**Nothing is post-processed.** The ROM `ld65` writes is the ROM that ships.

## Using a different game's content

The engine is decoupled from its content, and decision record 0002 required
it. One parameter does it:

    python3 -I tools/gen_world_assets.py --config config/engine-demo.json \
        --resource-root path/to/your/assets --out build/generated

A resource tree is four directories:

    tilesets/<name>.json     exactly one, with its palettes and metatiles
    tiles/<name>.tiles       the tile sheet it names
    sprites/<name>.json      exactly one frame set
    maps/<name>.json         one or more maps, ids dense from 0

`assets/METATILE_FORMAT.md` is the tile and metatile contract and
`assets/MAP_CONTRACT.md` is the map contract — **read the latter before
authoring a map**: the supported dimensions are 16x15 minimum, 255 wide and
**128 tall** maximum, and the binding limit is an 8,000-byte encoded size per
map with every map plus the map table fitting one 8,192-byte PRG bank.

`src/world/demo.s` is the replaceable layer. A different game needs its own
main loop and input mapping and the same `load_scene`.
`architecture/ENGINE_OVERVIEW.md` §9 lists exactly what a game must provide.

## Known limitations

These are the engine's, not this package's, and they are stated here rather
than discovered later.

1. **Only 1 pixel per frame of scrolling is qualified.** Nothing claims
   otherwise.
2. **Four 16x16 metasprites is the scanline limit, the player included.**
   Three NPCs plus the player sits exactly at it; four exceeds it. **No
   population is inherently flicker-free.**
3. **At most eight authored NPCs per map**, with instantiate-all activation.
   The bounded activation tier is implemented and **not shipped**: it misses
   frame deadlines during row streaming.
4. **The accepted four-pixel horizontal seam boundary and the eight-pixel
   background mask** are presentation limitations of the M1-C architecture and
   are closed subjects.
5. **Rendered-frame tearing verification has not passed** for the animated
   water. It is covered by an explicit architectural exception that replaces
   it with instruction-level mapper timing qualification. **The reason Mesen's
   output is indistinguishable from a deliberately mistimed build remains
   unknown and no emulator limitation is claimed.**
6. **The vertical-blank margin at the water bank write is 111 cycles** and it
   is a **sampled minimum, not an allowance**.
7. **`stream_row` has no out-of-map boundary guard** where `stream_column`
   does. The hazard is reachable at a vertical clamp and **no consequence is
   observed** — measured, one fixture, one route. See
   `M1_COVERAGE.md`.
8. **Sub-viewport maps are rejected, not supported.**
9. **Nothing here is physically verified.** No figure in this package
   describes behaviour observed on a real console. The diagnostic ROM exists
   for that and its procedure is a separate package.
10. **An NPC animated with `ENT_BEH_ANIM` appears to walk on the spot**,
    because no idle artwork exists. Known presentation limitation, not a
    defect.

## Mandatory requalification conditions

Re-run the full gate, the authentic Mesen qualification and
`tools/measure_water_vblank.py` when a change materially affects any of:

* **NMI execution duration** — 111 cycles of vertical blank is the margin;
* **audio processing** — there is none yet, and it is the obvious claimant on
  that margin;
* **VRAM queue processing** — `Q_BUDGET_WORLD` is 84 bytes per frame;
* **mapper ownership** — R1-R7 must never drift; R0 is the water animation's;
* **CHR bank allocation** — occupied, reserved and unallocated units are
  distinguished in `M1_RESOURCE_LEDGER.md` §5;
* **background tileset layout** — the water bank sequence 0, 8, 10, 12 depends
  on it;
* **frame-counter semantics** — the animation phase is derived from
  `frame_count`;
* **the row-pointer addressing** — the 128-row cap is justified by an 8-bit
  `asl a` at six sites.

`tools/break_water_timing.py` must keep failing, and
`tools/break_clamp_guard.py` must keep reproducing the eastern-boundary
artifact. A negative control that stops failing is a test that has stopped
testing.
