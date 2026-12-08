#!/bin/sh
# Regression probe for Mesen's --testRunner wall-clock timeout.
#
#   tools/container/ceiling_probe.sh            # both variants
#   tools/container/ceiling_probe.sh xvfbrun    # the wrapper run.py uses
#   tools/container/ceiling_probe.sh xvfb       # a long-lived Xvfb
#
# RESOLVED 2026-12-05. Mesen's --testRunner enforces a wall-clock timeout that
# defaults to 100 seconds, which capped every long run at wherever the host
# happened to reach in 100 seconds: 4,207 frames with an expensive watcher
# installed, 27,000 under the stress workload, 29,400 for this bare probe. The
# process then exits 255 having written nothing further, so the harness report
# is truncated.
#
# The switch is --timeout=N, in wall-clock seconds. It is deliberately omitted
# from Mesen's own GetAvailableSwitches, so it does not appear in --help, which
# is why five guessed spellings all failed before the project architect read
# the tagged 2.1.1 source. See docs/architecture/REFERENCE_EMULATOR.md
# section 8 for the full account and for the six hypotheses eliminated first.
#
# With MESEN_TIMEOUT set (the default below), this probe runs 60,000 frames to
# completion and exits 0. Set MESEN_TIMEOUT=100 to reproduce the original
# failure, which is what makes this a regression probe rather than a relic.
#
# This script deliberately uses NO part of the project's Lua harness -- no
# symbol prelude, no memory callbacks, no emu.getState(), no reporting
# transport. The test script is a single endFrame counter. That is what
# established the ceiling was not caused by the harness, and it is why this
# probe does not go through tools/container/run.py.
#
# The two variants differ only in who owns the X server's lifetime, and both
# behave identically -- that eliminated xvfb-run as a cause. Stderr is captured
# separately in each, because the original failing runs merged it with stdout.
set -eu

REPO=$(cd "$(dirname "$0")/../.." && pwd)
IMAGE=${MESEN_IMAGE:-nes-jrpg-mesen:2.1.1}
ROM=${ROM:-$REPO/build/m0-diagnostics.nes}
WORK=${CEILING_WORK:-$REPO/build/mesen/ceiling}
FRAMES=${FRAMES:-60000}            # about 205 s at the observed ~295 fps
MESEN_TIMEOUT=${MESEN_TIMEOUT:-900}  # Mesen's own --timeout, in seconds
LIMIT=${LIMIT:-960}                # outer shell timeout, with margin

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
            /opt/mesen/Mesen --enableStdout --timeout=$MESEN_TIMEOUT \
            --testRunner /work/test.lua \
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
            /opt/mesen/Mesen --enableStdout --timeout=$MESEN_TIMEOUT \
            --testRunner /work/test.lua \
            /work/rom.nes > /work/xvfb.out 2> /work/xvfb.err
        echo \$? > /work/xvfb.code
    " >/dev/null 2>&1 || true
    wall=$(( $(date +%s) - start ))
    code=$(cat "$WORK/xvfb.code" 2>/dev/null || echo "no code")
    report xvfb
}

echo "ceiling probe: $FRAMES frames, Mesen --timeout=$MESEN_TIMEOUT, image $IMAGE"
echo "with the default 100 s timeout this stops at ~29,400 frames; set"
echo "MESEN_TIMEOUT=100 to reproduce that failure"
echo

case "${1:-both}" in
    xvfbrun) run_xvfbrun ;;
    xvfb)    run_xvfb ;;
    both)    run_xvfbrun; echo; run_xvfb ;;
    *)       sed -n '2,8p' "$0"; exit 64 ;;
esac

echo
echo "artifacts in $WORK"
