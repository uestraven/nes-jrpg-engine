#!/usr/bin/env python3
"""Assemble the M1 world-engine baseline package.

    make engine-package

ASSIGNMENT 015-A SECTION 14. A NEW, DEDICATED DIRECTORY: `release-engine/`.
`release/` holds the frozen accepted M0 diagnostic artifact and
`release-demo/` holds the owner-validated M1-A demonstration package. **§14
requires both be preserved without modification**, so this script refuses to
write anywhere near them.

WHAT THE PACKAGE IDENTIFIES ITSELF AS. **The completed M1 world-engine
foundation, not a completed JRPG engine.** §14 requires that distinction and
`README.md` below leads with it: there is no dialogue, combat, inventory,
equipment, progression, quest state, saved player position, music or sound,
and interaction publishes a reference rather than a conversation.

WHAT IT REFUSES TO DO:

  * package a production ROM whose SHA-256 is not the owner-accepted
    `2e14dbc3...`. §16 requires that hash be preserved, and a package built
    from different bytes would carry the owner's acceptance onto something
    they never played;
  * package a ROM that is not byte-identical to `build/`;
  * write to `release/` or `release-demo/`;
  * invent a document. Every entry in `DOCS` must exist.

IT DOES NOT CREATE A GITHUB RELEASE OR PUBLISH ANYTHING. §14 forbids that
without authorization, and this script has no network access of any kind.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

ROM_BYTES = 786448

#: §16. The owner-accepted production ROM. A package built from anything else
#: would be a package the owner has not accepted.
ACCEPTED_SHA256 = (
    "2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb")

#: (source, destination). Copied, not linked, so the package survives being
#: moved off this machine. The list is §14's, item by item.
DOCS = (
    # architecture and interface documentation
    ("docs/architecture/ENGINE_OVERVIEW.md", "architecture/ENGINE_OVERVIEW.md"),
    ("docs/architecture/HARDWARE_CONTRACT.md",
     "architecture/HARDWARE_CONTRACT.md"),
    ("docs/architecture/BANKING_CONTRACT.md",
     "architecture/BANKING_CONTRACT.md"),
    ("docs/architecture/FRAME_TIMING.md", "architecture/FRAME_TIMING.md"),
    ("docs/architecture/PRODUCTION_MEMORY_MAP.md",
     "architecture/PRODUCTION_MEMORY_MAP.md"),
    ("docs/architecture/PRODUCTION_FRAME_TIMING.md",
     "architecture/PRODUCTION_FRAME_TIMING.md"),
    ("docs/architecture/WORLD_RENDERER.md",
     "architecture/WORLD_RENDERER.md"),
    ("docs/architecture/NAMETABLE_MANAGEMENT.md",
     "architecture/NAMETABLE_MANAGEMENT.md"),
    ("docs/architecture/ATTRIBUTE_STREAMING.md",
     "architecture/ATTRIBUTE_STREAMING.md"),
    ("docs/architecture/MAP_STREAMING.md", "architecture/MAP_STREAMING.md"),
    ("docs/architecture/CAMERA_SYSTEM.md", "architecture/CAMERA_SYSTEM.md"),
    ("docs/architecture/PLAYER_ENTITY.md", "architecture/PLAYER_ENTITY.md"),
    ("docs/architecture/MOVEMENT_AND_COLLISION.md",
     "architecture/MOVEMENT_AND_COLLISION.md"),
    ("docs/architecture/METASPRITE_RENDERER.md",
     "architecture/METASPRITE_RENDERER.md"),
    ("docs/architecture/SPRITE_PIPELINE.md",
     "architecture/SPRITE_PIPELINE.md"),
    ("docs/architecture/ANIMATION.md", "architecture/ANIMATION.md"),
    ("docs/architecture/ENTITY_SYSTEM.md", "architecture/ENTITY_SYSTEM.md"),
    ("docs/architecture/ENTITY_COLLISION.md",
     "architecture/ENTITY_COLLISION.md"),
    ("docs/architecture/NPC_MANAGEMENT.md", "architecture/NPC_MANAGEMENT.md"),
    ("docs/architecture/MAP_TRANSITIONS.md",
     "architecture/MAP_TRANSITIONS.md"),
    ("docs/architecture/INTERACTION.md", "architecture/INTERACTION.md"),
    # asset-format contracts and the resource root
    ("docs/architecture/METATILE_FORMAT.md", "assets/METATILE_FORMAT.md"),
    ("docs/architecture/MAP_CONTRACT.md", "assets/MAP_CONTRACT.md"),
    ("docs/architecture/BUILD_SYSTEM.md", "build/BUILD_SYSTEM.md"),
    # the ledger, the coverage matrix and the limitations
    ("docs/milestones/M1_RESOURCE_LEDGER.md", "M1_RESOURCE_LEDGER.md"),
    ("docs/milestones/M1_COVERAGE.md", "M1_COVERAGE.md"),
    ("docs/milestones/M2_READINESS.md", "M2_READINESS.md"),
)

#: Trees copied whole.
TREES = (
    ("docs/decisions", "decisions"),
)

PRESERVE = ("release", "release-demo")


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def revision(repo: pathlib.Path, ignore: str) -> dict:
    """The source revision, from git. NOT a timestamp or a hostname.

    §8 of CLAUDE.md forbids a timestamp, hostname, path or build counter in
    the ROM or the manifest, and the build identifier comes from the git
    commit. The same rule is applied here: this records the commit and
    whether the SOURCE tree was clean, and nothing else about the machine it
    ran on.

    TWO THINGS THIS GETS RIGHT THAT THE FIRST VERSION DID NOT.

    It is called BEFORE anything is written, and it EXCLUDES the output
    directory. The first version ran afterwards and reported the package
    itself as uncommitted modifications -- "tree_clean: false" because the
    script had just rewritten its own REVISION.json and SHA256SUMS. That is
    self-referential noise, and worse, it would make a package built from a
    genuinely clean checkout claim to be dirty.

    And it slices the porcelain prefix at 2, not 3. `git status --porcelain`
    is a two-character status code, a space, then the path -- but a renamed
    entry is `R  old -> new` and a path containing a space or quote is
    `?? "a b"`, so a fixed 3-character slice dropped the first character of a
    path and produced "elease-engine/REVISION.json".
    """
    def git(*args):
        return subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, text=True,
                              check=True).stdout.strip()
    paths = []
    for line in git("status", "--porcelain").splitlines():
        path = line[2:].strip()
        if path.startswith(ignore.rstrip("/") + "/") or path == ignore:
            continue
        paths.append(path)
    return {
        "commit": git("rev-parse", "HEAD"),
        "commit_short": git("rev-parse", "--short", "HEAD"),
        "subject": git("log", "-1", "--pretty=%s"),
        "source_tree_clean": paths == [],
        "$clean_note": ("Excludes this package's own directory: the script "
                        "writes REVISION.json and SHA256SUMS, so counting "
                        "them would make every package claim to be dirty."),
        "modified_paths": sorted(paths) or None,
    }


README = """\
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

    python3 -I tools/gen_world_assets.py --config config/engine-demo.json \\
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
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--build", default="build")
    ap.add_argument("--out", default="release-engine")
    ap.add_argument("--name", default="jrpg-engine-demo")
    ap.add_argument("--allow-any-rom", action="store_true",
                    help="package a ROM that is not the owner-accepted one. "
                         "For a FUTURE accepted artifact only; §16 requires "
                         "the current hash be preserved")
    a = ap.parse_args()

    repo = pathlib.Path(a.repo).resolve()
    build = (repo / a.build).resolve()
    out = (repo / a.out).resolve()

    # ---- refuse to go anywhere near the preserved packages ----
    for name in PRESERVE:
        if out == (repo / name).resolve():
            print(f"error: refusing to write to {name}/, which §14 requires "
                  f"be preserved without modification", file=sys.stderr)
            return 1
    if not out.is_relative_to(repo):
        print(f"error: {out} is outside the repository", file=sys.stderr)
        return 1

    rom = build / f"{a.name}.nes"
    if not rom.exists():
        print(f"error: {rom} is missing; run `make world` first",
              file=sys.stderr)
        return 1
    if rom.stat().st_size != ROM_BYTES:
        print(f"error: {rom} is {rom.stat().st_size} bytes, expected "
              f"{ROM_BYTES}", file=sys.stderr)
        return 1
    digest = sha256(rom)
    if digest != ACCEPTED_SHA256 and not a.allow_any_rom:
        print(f"error: {rom} is\n  {digest}\nand the owner-accepted "
              f"production ROM is\n  {ACCEPTED_SHA256}\n"
              f"§16 requires the accepted hash be preserved. A package built "
              f"from different bytes would carry the owner's acceptance onto "
              f"something they never played. If a NEW artifact has been "
              f"accepted, update ACCEPTED_SHA256 in this script -- do not "
              f"pass --allow-any-rom to work around it.", file=sys.stderr)
        return 1

    # ---- every document must exist before anything is written ----
    missing = [src for src, _dst in DOCS if not (repo / src).exists()]
    missing += [src for src, _dst in TREES if not (repo / src).is_dir()]
    if missing:
        print("error: these documents are missing, so the package would be "
              "incomplete:", file=sys.stderr)
        for m in missing:
            print(f"  {m}", file=sys.stderr)
        return 1

    # THE REVISION IS READ BEFORE ANYTHING IS WRITTEN. See `revision`.
    rev = revision(repo, out.relative_to(repo).as_posix())

    if out.exists():
        shutil.rmtree(out)
    (out / "rom").mkdir(parents=True)

    artifacts = []
    for suffix in (".nes", ".prg", ".chr"):
        src = build / f"{a.name}{suffix}"
        if not src.exists():
            print(f"error: {src} is missing", file=sys.stderr)
            return 1
        shutil.copy2(src, out / "rom" / src.name)
        artifacts.append(src.name)
    manifest = build / f"{a.name}-manifest.json"
    if not manifest.exists():
        print(f"error: {manifest} is missing", file=sys.stderr)
        return 1
    shutil.copy2(manifest, out / "rom" / manifest.name)
    artifacts.append(manifest.name)

    for src, dst in DOCS:
        target = out / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / src, target)
    for src, dst in TREES:
        shutil.copytree(repo / src, out / dst)

    (out / "README.md").write_text(README)
    (out / "REVISION.json").write_text(json.dumps(rev, indent=2) + "\n")

    lines = [f"{sha256(out / 'rom' / n)}  rom/{n}" for n in artifacts]
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n")

    print(f"M1 world-engine baseline package -> {out}")
    print(f"  production ROM {digest}")
    print(f"    {'the owner-accepted artifact' if digest == ACCEPTED_SHA256 else '*** NOT the accepted artifact ***'}")
    print(f"  {len(artifacts)} artifacts, {len(DOCS)} documents, "
          f"{len(TREES)} tree(s)")
    print(f"  revision {rev['commit_short']} "
          f"({'clean' if rev['source_tree_clean'] else 'DIRTY: '
             + ', '.join(rev['modified_paths'] or [])})")
    print(f"  release/ and release-demo/ untouched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
