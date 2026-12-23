#!/bin/sh
# Build the Celestina JRPG -- THE PRODUCTION GAME ROM.
#
#   game/celestina-demo/build-game.sh [qualify]
#
# **THIS IS THE PRIMARY PRODUCT NOW, AND THAT IS A POLICY CHANGE RATHER THAN A
# NEW SCRIPT.** The 025-E-R1 directive discontinues the requirement to package
# two playable candidates per milestone: the Celestina game is the sole
# Executive playtesting target and the placeholder engine demonstration stays
# as an internal engineering and regression resource.
#
# So this script has a STABLE name and a stable artifact name, unlike
# `build-m2f4.sh`, `build-m2f4-r2.sh` and the rest, which were one-per-
# candidate so the Executive could compare any pair. Those remain: §6 of the
# directive forbids discarding historical artifacts or discontinuing existing
# regression fixtures, and each of them reproduces its own candidate at its own
# commit.
#
# THE RESOURCE ROOT IS `resources-ch002c`, AND THE DIRECTIVE NAMES
# `resources/`. That is a real discrepancy and the choice is deliberate:
#
#   * `resources/` is the CH001-D OVERWORLD tree. Every directory in it except
#     `sprites/` is a SYMLINK into `assets/world/`, so it carries the engine's
#     own roster -- ROWAN, not CELESTINA -- and has no Celestina battle
#     artwork at all. Building from it would put ROWAN in the party and
#     discard the approved `celestina.battlesprites`, which §3.3 forbids.
#   * `resources-ch002c` is the tree the accepted CH002-C and M2-F.4 candidates
#     were built from. It carries the real `characters/roster.json` naming
#     CELESTINA and the approved `battle/celestina.battlesprites`, and
#     symlinks the rest of the shared battle assets so the game cannot drift
#     onto artwork the engine does not ship.
#
# §6 forbids renaming resource directories, so the tree keeps its name and
# this script says why it is the production one.
#
# WHAT 025-E-R1 ADDED TO THAT TREE: the four sections M2-F.5 put in the schema
# -- `elements`, `abilities`, `behaviours` and `party_abilities` -- plus one
# balance figure. Nothing else changed, and no approved artwork was touched.

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)

NAME="celestina-jrpg"
ROOT="game/celestina-demo/resources-ch002c"
# **THE EVIDENCE DIRECTORY IS DEFINED ONCE, HERE, AND THAT IS NOT TIDINESS.**
# It was spelled inline at the `qualify.py` call site 90 lines below, so it
# lagged the revision TWICE: three 026-F runs overwrote 025-F-R2's accepted
# evidence, and then an 026-F-R1 run overwrote 026-F's. Committed qualification
# evidence is an ACCEPTED RECORD -- CLAUDE.md is explicit that it must not be
# overwritten or regenerated -- and both times the restore came out of a commit
# rather than out of a backup. Bump this one line with the revision.
EVIDENCE_DIR="game/celestina-demo/evidence-bpi002"
GEN="build/generated-game"
OBJ="build/obj-game"

cd "$REPO"

echo "repository      : $REPO"
echo "resource root   : $ROOT"
echo "artifact        : build/$NAME.nes"
echo

# All four overrides, as every isolated build in this project uses: artifact
# name, resource root, generated directory and object directory. Missing any
# one of them lets this build overwrite a production artifact -- the ROM, the
# compiled resources, or the objects another link consumes.
#
# **AND THEY MUST NOT COLLIDE WITH ANOTHER SCRIPT'S EITHER, WHICH THIS GOT
# WRONG FIRST.** `GEN` and `OBJ` were `build/generated-celestina` and
# `build/obj-celestina` -- the names `build.sh` has used for CH001-D since it
# was written. Two builds then shared one generated directory and one object
# directory, and all three Celestina ROMs came out BYTE-IDENTICAL:
# `celestina-jrpg`, `CH002-C-celestina-battle-demo` and
# `CH001-D-celestina-demo` all `5ca2870e...`, which is impossible, because
# CH001-D's tree carries ROWAN's battle sprites and not Celestina's. Three
# comparison tests reported "nothing was integrated" and "no battle-bank PRG
# byte differs" -- both true of the bytes they were handed, and both about a
# collision rather than about the content.
#
# Having a UNIQUE name is not enough: it must be unique across every script
# that builds into the same `build/`.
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
    echo "     025-E-R1 authorises no artwork change, so the engine's own"
    echo "     encoder must still reproduce the approved CHR."
    python3 -I "$HERE/tools/verify_ch002_artwork.py"

    echo
    echo "---- reproducibility: a complete second build, compared ----"
    first=$(sha256sum "build/$NAME.nes" | cut -d' ' -f1)
    rm -rf "$GEN" "$OBJ" "build/$NAME.nes"
    make --no-print-directory world \
        WORLD_ROOT="$ROOT" WORLD_NAME="$NAME" GEN="$GEN" OBJ="$OBJ" \
        >/dev/null
    second=$(sha256sum "build/$NAME.nes" | cut -d' ' -f1)
    if [ "$first" = "$second" ]; then
        echo "     IDENTICAL  $second"
    else
        echo "     DIFFERENT  $first"
        echo "                $second"
        exit 1
    fi

    echo
    echo "---- the reference ROMs, REBUILT AT THIS COMMIT ----"
    echo "     The game suites compare a demo ROM's PRG against the engine's"
    echo "     and assert the only differences are the artwork and the"
    echo "     roster. That holds only between artifacts from the SAME"
    echo "     commit: left in build/ from an earlier one, the comparison"
    echo "     fails on leftovers rather than on content."
    sh "$HERE/build.sh" | tail -1
    sh "$HERE/build-ch002c.sh" | tail -1

    echo
    echo "---- game-owned regression ----"
    # **EACH SUITE EXAMINES ITS OWN ARTIFACT, AND THAT IS NOT A GAP.**
    # `celestina-jrpg` and `CH002-C-celestina-battle-demo` are built from the
    # SAME resource tree by the same engine, so they are byte-identical -- two
    # names for one build rather than two releases. Pointing the inherited
    # suites at this name as well would also point them at the wrong generated
    # directory, which several of them read by path.
    ( cd "$HERE/tests" && python3 -m unittest -v \
        test_game_celestina test_game_celestina_battle \
        test_game_celestina_abilities test_game_en001_hare )

    echo
    echo "---- Mesen qualification, this ROM ----"
    echo "     world-battle-poses is AUTHENTIC; battle-pose-review is"
    echo "     INSTRUMENTED and its evidence is renderer evidence, not"
    echo "     gameplay. The two must not be cited interchangeably."
    python3 -I tools/container/qualify.py \
        --out "$EVIDENCE_DIR/mesen" \
        --world-rom-name "$NAME" \
        --only world --only world-player --only world-sprites \
        --only world-battle-poses --only battle-pose-review \
        --only world-scroll --only world-seam --only world-entities \
        --only world-transitions --only world-npcs --only world-collision \
        --only world-interact --only world-visibility --only world-water \
        --only world-tear --only world-clamp --only world-timing \
        --only world-text --only world-party --only world-battle \
        --only world-combat --only world-abilities --only world-overlay \
        --only world-resolver --only world-battle-fx \
        --only world-stress
fi
