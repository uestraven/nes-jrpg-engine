# 0002 — Engine and game repository separation

**Status:** accepted
**Date:** 2026-12-06
**Authority:** Engineering Assignment 005, Architectural Addendum A
**Supersedes:** nothing. **Affects:** all M1 and later work.

---

## Decision

This repository is a **reusable, general-purpose native NES JRPG engine**, not
the source repository of a single commercial game.

The first production game will live in a **separate Git repository** that
consumes a pinned engine revision, provisionally through a Git submodule.

That repository is **not created during M1-A**, and the engine source is never
duplicated into a game repository.

---

## Why this is recorded now

M1-A is the first milestone that introduces content: tilesets, palettes,
metatiles, maps, artwork. Content is exactly where engine and game blur. If the
boundary is drawn after a village map, a tree tile and a viewport selector have
been written, it gets drawn around whatever was built rather than where it
belongs.

So the boundary is drawn first, and M1-A's demonstration assets are built as
**replaceable fixtures** from the outset.

---

## Ownership

### Engine-owned — this repository

* The hardware contract, and every service that implements it: reset, the frame
  scheduler and NMI, the VRAM update queue, PPU access, MMC3 banking,
  controller polling, the APU driver, save-record primitives.
* Resource **formats**: the metatile encoding, the map encoding, tileset and
  palette layout, and their version fields.
* Resource **loaders and decoders**: the code that reads a compiled map and
  renders it, without knowing what it depicts.
* The renderer, the camera, collision evaluation, and later the map engine,
  party management, combat resolution, inventory mechanics and dialogue
  presentation — the *mechanisms*.
* The host-side asset pipeline: converters, validators, and the determinism
  guarantees.
* The verification apparatus: the purpose-built emulator, the Mesen harness,
  the test classes, the evidence rules.

### Game-owned — the future separate repository

* Artwork, palettes and tilesets as *content*.
* Maps, world geography, and the arrangement of places.
* Characters, their names and their identities.
* Narrative, dialogue text, quest structure.
* Monster, item and equipment tables; progression curves; balance numbers.
* Music and sound content.
* Title, branding, and artistic style.

### The line, stated as a test

> If replacing it with something else would produce a *different game* using
> the same engine, it is game-owned. If replacing it would produce a *broken*
> or *differently capable* engine, it is engine-owned.

A tree tile is game-owned. The fact that a metatile has four tile indices and a
palette selector is engine-owned. A map of a village is game-owned. The ability
to render a map larger than the screen without decompressing it into 2 KiB of
RAM is engine-owned.

---

## Consequences for M1-A

1. **Demonstration assets are fixtures.** The village, the overworld and the
   interior room exist to demonstrate the renderer. They are temporary
   engineering artwork, they establish no setting, character, title or style,
   and they live under a path that marks them as such.
2. **No game-specific identifier appears in a reusable module.** No engine
   source file names a character, a place, a story element or a progression
   rule. Maps and tilesets are referenced by numeric or symbolic resource
   identifiers resolved at build time, not by names baked into engine code.
3. **The build consumes a resource set, not a fixed directory.** The asset
   pipeline takes an input root and produces compiled binary resources; which
   root it reads is a build parameter. That is what later lets a game
   repository supply its own without the engine changing. For M1-A the root is
   the in-tree demonstration content, and the parameter exists and is used
   rather than being hypothetical.
4. **One ROM, deterministically.** Engine code and game resources compile into a
   single native NES ROM, and the build stays byte-reproducible from committed
   state. A submodule arrangement changes where the resources come from, not
   how the ROM is produced.
5. **Versioned resource interfaces where justified.** Compiled resource headers
   carry a format version, so an engine revision can reject a resource set it
   does not understand instead of rendering garbage. This is justified now
   because a pinned-revision submodule makes version skew a real, expected
   failure mode. It is a version field and a check, not a migration framework.

---

## Explicitly not being built

Per the addendum, and consistent with the project's standing rule against
speculative abstraction:

* no plugin system;
* no generalised scripting language or VM;
* no abstraction layer introduced for a requirement no implemented feature has;
* no second repository during M1-A;
* no duplicated engine source.

The engine evolves according to demonstrated game-development requirements. A
seam is introduced when a real need crosses it, not in anticipation.

---

## How this is verified rather than merely asserted

A convention nothing checks is a convention that decays. M1-A adds host tests
that enforce the parts of this decision that can be enforced mechanically:

* reusable engine modules contain no game-content identifiers;
* compiled resources carry a format version, and the loader checks it;
* the asset pipeline's input root is a parameter, exercised as one;
* asset conversion is deterministic — identical inputs produce identical bytes.

See `docs/architecture/ASSET_PIPELINE.md` and
`docs/architecture/PRODUCTION_RUNTIME.md` for the implementation, and
`tests/test_host_*.py` for the checks.
