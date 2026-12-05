#!/bin/sh
# Diagnose the ~100-second Mesen process ceiling.
#
#   tools/container/ceiling_probe.sh            # run both variants
#   tools/container/ceiling_probe.sh xvfbrun    # the current wrapper only
#   tools/container/ceiling_probe.sh xvfb       # a long-lived Xvfb only
#
# The symptom, recorded in docs/architecture/REFERENCE_EMULATOR.md section 8: a
# Mesen process in this container exits 255 after about 100 seconds of wall
# clock, at any frame count. Three observations at 4,207, 27,000 and 29,400
# frames all died at 100-101 seconds.
#
# This script deliberately uses NO part of the project's Lua harness -- no
# symbol prelude, no memory callbacks, no emu.getState(), no reporting
# transport. The test script is a single endFrame counter. That is what
# established the ceiling is not caused by the harness, and it is why this
# probe does not go through tools/container/run.py.
#
# The two variants differ in one thing only: who owns the X server's lifetime.
#   xvfbrun  xvfb-run starts and reaps the server around Mesen (what run.py
#            and mesen.sh do today). xvfb-run returns 255 on several of its own
#            error paths, and 255 is exactly what is observed.
#   xvfb     a long-lived Xvfb is started first and Mesen is given DISPLAY.
#
# If `xvfb` survives past the ceiling and `xvfbrun` does not, the cause is the
# wrapper and the fix is a one-line change to the docker command in run.py.
# Stderr is captured to its own file in both variants, because the failing runs
# so far have had stdout and stderr merged, which may have hidden a message.
set -eu

REPO=$(cd "$(dirname "$0")/../.." && pwd)
IMAGE=${MESEN_IMAGE:-nes-jrpg-mesen:2.1.1}
ROM=${ROM:-$REPO/build/m0-diagnostics.nes}
WORK=${CEILING_WORK:-$REPO/build/mesen/ceiling}
FRAMES=${FRAMES:-60000}        # about 220 s at the observed ~270 fps
LIMIT=${LIMIT:-600}            # hard timeout, well past the ceiling

[ -f "$ROM" ] || { echo "ceiling_probe: no ROM at $ROM; run make build" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "ceiling_probe: docker missing" >&2; exit 1; }

mkdir -p "$WORK"
# Mesen runs as root in the container and leaves root-owned files behind.
docker run --rm -v "$WORK:/w" "$IMAGE" \
    sh -c 'rm -rf /w/..?* /w/.[!.]* /w/*' >/dev/null 2>&1 || true
cp "$ROM" "$WORK/rom.nes"
mkdir -p "$WORK/.mesen-home/.config/Mesen2"
cp "$REPO/config/reference-emulator/settings.json" \
   "$WORK/.mesen-home/.config/Mesen2/settings.json"

cat > "$WORK/test.lua" <<LUA
-- Bare ceiling probe: no harness, no memory callbacks, no getState.
local n = 0
emu.addEventCallback(function()
  n = n + 1
  if n % 600 == 0 then print("@@TICK " .. n) end
  if n >= $FRAMES then print("@@DONE " .. n); emu.stop(0) end
end, emu.eventType.endFrame)
LUA

report() {
    variant=$1
    log="$WORK/$variant.out"
    err="$WORK/$variant.err"
    last=$(grep '@@TICK' "$log" 2>/dev/null | tail -1 || true)
    done_line=$(grep '@@DONE' "$log" 2>/dev/null || true)
    echo "--- $variant ---"
    echo "  wall clock : ${wall}s"
    echo "  exit code  : $code"
    echo "  last tick  : ${last:-none}"
    if [ -n "$done_line" ]; then
        echo "  RESULT     : SURVIVED to $FRAMES frames"
    else
        echo "  RESULT     : DIED before $FRAMES frames"
    fi
    if [ -s "$err" ]; then
        echo "  stderr     :"
        sed 's/^/    /' "$err" | tail -20
    else
        echo "  stderr     : empty"
    fi
}

run_xvfbrun() {
    start=$(date +%s)
    docker run --rm --network none -v "$WORK:/work:rw" "$IMAGE" sh -c "
        timeout $LIMIT xvfb-run -a -s '-screen 0 1024x768x24' \
            /opt/mesen/Mesen --enableStdout --testRunner /work/test.lua \
            /work/rom.nes > /work/xvfbrun.out 2> /work/xvfbrun.err
        echo \$? > /work/xvfbrun.code
    " >/dev/null 2>&1 || true
    wall=$(( $(date +%s) - start ))
    code=$(cat "$WORK/xvfbrun.code" 2>/dev/null || echo "no code")
    report xvfbrun
}

run_xvfb() {
    start=$(date +%s)
    docker run --rm --network none -v "$WORK:/work:rw" "$IMAGE" sh -c "
        Xvfb :99 -screen 0 1024x768x24 > /work/xvfb.server.log 2>&1 &
        sleep 3
        DISPLAY=:99 timeout $LIMIT \
            /opt/mesen/Mesen --enableStdout --testRunner /work/test.lua \
            /work/rom.nes > /work/xvfb.out 2> /work/xvfb.err
        echo \$? > /work/xvfb.code
    " >/dev/null 2>&1 || true
    wall=$(( $(date +%s) - start ))
    code=$(cat "$WORK/xvfb.code" 2>/dev/null || echo "no code")
    report xvfb
}

echo "ceiling probe: $FRAMES frames, image $IMAGE"
echo "the ceiling to beat is about 100 seconds / ~27,000-29,400 frames"
echo

case "${1:-both}" in
    xvfbrun) run_xvfbrun ;;
    xvfb)    run_xvfb ;;
    both)    run_xvfbrun; echo; run_xvfb ;;
    *)       sed -n '2,8p' "$0"; exit 64 ;;
esac

echo
echo "artifacts in $WORK"
