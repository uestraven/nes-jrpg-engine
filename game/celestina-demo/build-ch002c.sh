#!/bin/sh
# Build the CH002-C Celestina battle demonstration ROM.
#
#   game/celestina-demo/build-ch002c.sh
#
# THE ENGINE IS NOT MODIFIED TO PRODUCE THIS ROM. It is the engine's own
# parameterised `world` target with the four overrides its isolated test
# builds use -- WORLD_ROOT, WORLD_NAME, GEN and OBJ. All four matter: missing
# any one lets this build overwrite a production artifact.
#
# A SECOND RESOURCE ROOT, NOT AN EDIT OF CH001-D's. `resources-ch002c/`
# symlinks CH001-D's approved overworld sprite set and the engine's maps,
# tiles, tilesets and characters, and carries its own `battle/` with
# Celestina's pose sheet and a battle.json that differs from the engine's in
# exactly two keys. CH001-D's ROM is an accepted artifact and must keep
# reproducing byte-identically, which it cannot do if its root is edited.

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)

NAME="CH002-C-celestina-battle-demo"
ROOT="game/celestina-demo/resources-ch002c"
GEN="build/generated-ch002c"
OBJ="build/obj-ch002c"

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
sha256sum "build/$NAME.nes"

if [ "${1:-}" = "qualify" ]; then
    echo
    echo "---- approved battle artwork ----"
    python3 -I "$HERE/tools/verify_ch002_artwork.py"

    echo
    echo "---- difference accounting, against BOTH reference ROMs ----"
    python3 -I "$HERE/tools/compare_battle_rom.py"

    echo
    echo "---- game-owned regression ----"
    ( cd "$HERE/tests" && python3 -m unittest -v test_game_celestina_battle )

    echo
    echo "---- Mesen qualification, this ROM ----"
    echo "     world-battle-poses is AUTHENTIC; battle-pose-review is"
    echo "     INSTRUMENTED and its evidence is renderer evidence, not"
    echo "     gameplay."
    python3 -I tools/container/qualify.py \
        --out game/celestina-demo/evidence-ch002c/mesen \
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
