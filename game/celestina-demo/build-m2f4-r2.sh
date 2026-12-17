#!/bin/sh
# Build the 024-E-R2 Celestina combat demonstration ROM -- the presentation,
# turn-ownership and visual-feedback correction.
#
#   game/celestina-demo/build-m2f4-r2.sh [qualify]
#
# **A SEPARATE SCRIPT, NOT AN EDIT OF `build-m2f4.sh`.** The 024-E and
# 024-E-R1 candidates are preserved by their own scripts so the Executive can
# compare any pair, and a script whose output overwrites another's destroys
# exactly that comparison. All four `world` overrides differ accordingly:
# artifact name, resource root, generated directory and object directory.
#
# WHAT CHANGED SINCE R1, AND IT IS ALL ENGINE:
#   A1  the command prompt is published only when a party actor owns an
#       interactive turn, and the line is CLEARED when one does not
#   A2  the name highlight follows the SCHEDULER's ownership verdict, and
#       `bt_actor` now means "which name is highlighted" and nothing else
#   C1  a struck party member's sprites are withheld for alternate pairs of
#       frames, so an impact reads as a flicker rather than a posture change
#   B   the ACTING enemy's own composited tiles blink three times during its
#       attack -- and no other enemy moves
#   C2  the STRUCK enemy's tiles leave the screen once, for twelve frames,
#       which is a different rhythm from the attack's three pulses
#
# THE RESOURCE ROOT IS CH002-C's, UNCHANGED. Every work package changed `src/`
# or the asset compiler and none changed authored content, so the difference
# between this ROM and R1's is attributable to the engine alone.

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)

NAME="M2-F4R2-celestina-combat-demo"
ROOT="game/celestina-demo/resources-ch002c"
GEN="build/generated-m2f4r2"
OBJ="build/obj-m2f4r2"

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
        --out game/celestina-demo/evidence-m2f4r2/mesen \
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
