# CH001-D — Celestina demonstration build

Game-owned content for the NES JRPG game project, integrated into the
accepted **M2-F.3** engine baseline. Nothing here modifies the engine.

| Document | What it covers |
|---|---|
| **[CONTROLS.md](CONTROLS.md)** | **Start here if you are reviewing the ROM.** Controls, the six environments, a five-minute review route |
| [CH001-D_INTEGRATION_REPORT.md](CH001-D_INTEGRATION_REPORT.md) | The full report: baseline, method, qualification, limitations, disposition |
| [PROVENANCE.md](PROVENANCE.md) | Asset provenance: archive digests, what was copied, what was verified |

## Build

```sh
game/celestina-demo/build.sh              # build
game/celestina-demo/build.sh qualify      # build, then run every check
```

Produces `build/CH001-D-celestina-demo.nes`, SHA-256
`d4f8e40354a23397c4460a8d611b37332b3f0aa1ba461a4762624a8a4a7b2c68`.

The build is the engine's own parameterised `world` target with the four
isolating overrides — `WORLD_ROOT`, `WORLD_NAME`, `GEN`, `OBJ`. **All four
matter**: missing any one lets this build overwrite a production artifact.

## Layout

```
build.sh                  the build
artwork/                  the APPROVED ARCHIVE, committed and unmodified --
                          three tools read it and its frame PNGs, atlas,
                          previews and native CHR exist nowhere else here
resources/                the resource root the asset compiler reads
  sprites/celestina.*     the approved artwork, copied byte-identically
  maps -> ... etc.        SYMLINKS into assets/world/ -- the engine's own
                          demonstration content, so a game build cannot
                          drift onto artwork the engine does not ship
tests/                    21 game-content regression tests, deliberately
                          OUTSIDE the engine's gate inventory
tools/                    verification, comparison and negative controls
evidence/                 qualification evidence, including 154 authentic
                          Mesen captures
```

## Checks

The approved artwork archive is committed under `artwork/`, and every tool
that needs it defaults to it and extracts it itself. None of these commands
takes an argument:

```sh
cd game/celestina-demo/tests && python3 -m unittest test_game_celestina

python3 -I game/celestina-demo/tools/verify_ch001_artwork.py

python3 -I game/celestina-demo/tools/compare_rom.py \
    --baseline build/jrpg-engine-demo.nes \
    --demo build/CH001-D-celestina-demo.nes \
    --demo-map build/CH001-D-celestina-demo.map

python3 -I game/celestina-demo/tools/run_celestina_controls.py

python3 -I game/celestina-demo/tools/make_review_package.py
```

## Transferring this into a game repository

Everything under this directory is game-owned and moves as a unit. Two
dependencies have to be resolved at the destination:

1. **The engine.** `build.sh` invokes the engine's `make world`. A game
   repository consumes the engine as a dependency at a named acceptance tag —
   here `m2f3-complete`.
2. **The symlinked resources.** `maps`, `tiles`, `tilesets`, `characters` and
   `battle` currently point into `assets/world/`, which is the **engine's**
   demonstration content and should stay there. A game repository authors its
   own and points the symlinks, or the directories, at those instead.

The tests import the engine's `tests/support.py` and `tools/maplib.py`
through `REPO`, derived from this file's location. That derivation is the one
thing to re-point when the directory moves.
