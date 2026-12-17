#!/bin/sh
# Build the M2-F.4 Celestina PLAYABLE COMBAT demonstration ROM -- Candidate B
# of assignment 024 §11: the approved Celestina resource configuration with
# functional enemy AI, authentic party damage and combat-driven presentation.
#
# **CANDIDATE A IS THE ENGINE CONFIGURATION AND IS A DIFFERENT ARTIFACT.**
# §11 requires two separately identified reproducible candidates: the reusable
# engine, which contains the complete AI implementation without needing any
# Celestina content, and this one, which provides the intended Executive
# gameplay experience. `make world` builds the first; nothing in the AI is
# conditional on the resource root.
#
#   game/celestina-demo/build-m2f4.sh [qualify]
#
# **A SEPARATE SCRIPT, NOT AN EDIT OF `build-bpi001.sh`, BECAUSE §5 REQUIRES
# THE ORIGINAL CANDIDATE BE PRESERVED FOR DIRECT COMPARISON.** Both build the
# same resource root on the engine at whatever revision the tree holds, so the
# pacing difference is the only difference between the two artifacts -- which
# is the comparison the Executive asked for, and it is not available if one
# script's output overwrites the other's. All four `world` overrides differ
# accordingly: artifact name, generated directory and object directory.
#
# THE RESOURCE ROOT IS CH002-C's, UNCHANGED. BPI-001 is an ENGINE
# assignment: every one of its four work packages changed `src/` or the
# asset compiler, and none of them changed authored content. So this script
# differs from `build-ch002c.sh` in exactly one thing -- the artifact name --
# and the difference between the two ROMs is therefore attributable to the
# engine alone, which is what makes `compare_battle_rom.py`'s accounting mean
# anything.
#
# A SEPARATE NAME, GEN AND OBJ ARE NOT OPTIONAL. The engine's own `world`
# target takes four overrides and all four matter: missing any one lets this
# build overwrite a production artifact -- the ROM, the compiled resources,
# or the objects the production link consumes. `HostAxisFixtureIsolation`
# asserts all four are present for the fixture builds and the same reasoning
# applies here.
#
# THE CH001-D AND CH002-C ROMS NO LONGER REBUILD FROM THIS TREE, BY DESIGN.
# BPI-001 changes the engine, so an engine-derived ROM built after it cannot
# be byte-identical to one built before it. `ACCEPTED_ARTIFACTS.md` records
# all three approved identities with the commits that produced them, which is
# this project's own R4 precedent rather than a new practice.

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)

NAME="M2-F4-celestina-combat-demo"
ROOT="game/celestina-demo/resources-ch002c"
GEN="build/generated-m2f4"
OBJ="build/obj-m2f4"

cd "$REPO"

echo "repository      : $REPO"
echo "resource root   : $ROOT  (CH002-C's, unchanged)"
echo "artifact        : build/$NAME.nes"
echo

make --no-print-directory world \
    WORLD_ROOT="$ROOT" \
    WORLD_NAME="$NAME" \
    GEN="$GEN" \
    OBJ="$OBJ"

echo
sha256sum "build/$NAME.nes"

if [ "${1:-}" = "qualify" ]; then
    echo
    echo "---- approved battle artwork, still reproduced byte-for-byte ----"
    echo "     BPI-001 authorises no artwork change, so the engine's own"
    echo "     encoder must still reproduce the approved 960-byte CHR."
    python3 -I "$HERE/tools/verify_ch002_artwork.py"

    echo
    echo "---- the reference ROMs, REBUILT AT THIS COMMIT ----"
    echo "     The game suites assert that a demo ROM's PRG matches the"
    echo "     engine's and that its only differences are the artwork and"
    echo "     the roster. Those invariants still hold -- but only between"
    echo "     artifacts from the SAME commit. Left in build/ from an earlier"
    echo "     one, CH001-D's and CH002-C's maps still said bank 4 held"
    echo "     3,115 bytes while the engine's said 3,122, and three tests"
    echo "     failed on a difference that was entirely the leftovers."
    echo "     Their HASHES will not match the accepted artifacts -- BPI-001"
    echo "     changes the engine, see ACCEPTED_ARTIFACTS.md -- but their"
    echo "     STRUCTURE is what these tests examine."
    sh "$HERE/build.sh" | tail -1
    sh "$HERE/build-ch002c.sh" | tail -1

    echo
    echo "---- game-owned regression ----"
    ( cd "$HERE/tests" && python3 -m unittest -v \
        test_game_celestina test_game_celestina_battle )

    echo
    echo "---- Mesen qualification, this ROM ----"
    echo "     world-battle-poses is AUTHENTIC; battle-pose-review is"
    echo "     INSTRUMENTED and its evidence is renderer evidence, not"
    echo "     gameplay. The two must not be cited interchangeably."
    python3 -I tools/container/qualify.py \
        --out game/celestina-demo/evidence-m2f4/mesen \
        --world-rom-name "$NAME" \
        --only world --only world-player --only world-sprites \
        --only world-battle-poses --only battle-pose-review \
        --only world-scroll --only world-seam --only world-entities \
        --only world-transitions --only world-npcs --only world-collision \
        --only world-interact --only world-visibility --only world-water \
        --only world-tear --only world-clamp --only world-timing \
        --only world-text --only world-party --only world-battle \
        --only world-combat --only world-overlay --only world-resolver \
        --only world-stress
fi
