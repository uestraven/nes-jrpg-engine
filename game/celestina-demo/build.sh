#!/bin/sh
# Build the CH001-D Celestina demonstration ROM.
#
#   game/celestina-demo/build.sh            # build
#   game/celestina-demo/build.sh qualify    # build, then qualify
#
# THE ENGINE IS NOT MODIFIED TO PRODUCE THIS ROM. The build is the engine's
# own parameterised `world` target with the four overrides its isolated test
# builds use, and for the same reason: WORLD_ROOT, WORLD_NAME, GEN and OBJ.
# All four matter. Missing any one lets this build overwrite a production
# artifact -- the ROM, the compiled resources, or the object files the
# production link consumes. HostAxisFixtureIsolation asserts exactly this
# discipline for the engine's own fixtures.
#
# WHAT IS GAME-OWNED AND WHAT IS NOT. Game-owned: the Celestina sprite set
# (a verified copy of the approved CH001-C Revision 3 artwork), this script,
# the tests and the evidence. NOT game-owned: the maps, tiles, tilesets,
# characters and battle resources, which are the ENGINE's demonstration
# content and are reached by symlink so a game build cannot drift onto
# artwork the engine does not ship.

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)

NAME="CH001-D-celestina-demo"
ROOT="game/celestina-demo/resources"
GEN="build/generated-celestina"
OBJ="build/obj-celestina"

cd "$REPO"

echo "repository      : $REPO"
echo "resource root   : $ROOT"
echo "artifact        : build/$NAME.nes"
echo

make --no-print-directory world \
    WORLD_ROOT="$ROOT" \
    WORLD_NAME="$NAME" \
    GEN="$GEN" \
    OBJ="$OBJ"

echo
echo "built           : build/$NAME.nes"
sha256sum "build/$NAME.nes"

if [ "${1:-}" = "qualify" ]; then
    echo
    echo "---- game-owned regression ----"
    ( cd "$HERE/tests" && python3 -m unittest -v test_game_celestina )

    echo
    echo "---- artwork verification ----"
    # No argument: the committed approved archive is the default, and the
    # tool extracts it itself. CH001_ARCHIVE still overrides, for a run
    # against a differently-sourced copy.
    python3 -I "$HERE/tools/verify_ch001_artwork.py" \
        ${CH001_ARCHIVE:+--archive "$CH001_ARCHIVE"}

    echo
    echo "---- baseline comparison ----"
    python3 -I "$HERE/tools/compare_rom.py" \
        --baseline build/jrpg-engine-demo.nes \
        --demo "build/$NAME.nes" \
        ${CH001_ARCHIVE:+--artwork-chr "$CH001_ARCHIVE/CH001-C-R3.chr"} \
        --demo-map "build/$NAME.map"

    echo
    echo "---- Mesen qualification, this ROM ----"
    python3 -I tools/container/qualify.py \
        --out game/celestina-demo/evidence/mesen \
        --world-rom-name "$NAME" \
        --only world --only world-player --only world-sprites \
        --only world-scroll --only world-seam --only world-entities \
        --only world-transitions --only world-npcs --only world-collision \
        --only world-interact --only world-visibility --only world-water \
        --only world-tear --only world-clamp --only world-timing \
        --only world-text --only world-party --only world-battle \
        --only world-combat --only world-overlay --only world-resolver \
        --only world-stress
fi
