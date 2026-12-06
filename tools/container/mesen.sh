#!/bin/sh
# Containerised Mesen 2 workflow for independent emulator verification.
#
#   tools/container/mesen.sh build     build the pinned image (needs the Mesen zip)
#   tools/container/mesen.sh verify    headless Lua verification, result in $?
#   tools/container/mesen.sh capture   boot the ROM and capture the screen to PNG
#   tools/container/mesen.sh rominfo   print Mesen's own parse of the ROM header
#   tools/container/mesen.sh shell     interactive shell in the container
#
# Why a container: Mesen 2's Linux release needs glibc 2.34+ and this host has
# 2.26, with no SDL2 and no X server. See docs/hardware/EMULATOR_ENVIRONMENT.md.
#
# Everything runs with --network none. The only writable mount is a scratch
# directory; the repository is never mounted writable.
set -eu

REPO=$(cd "$(dirname "$0")/../.." && pwd)
IMAGE=${MESEN_IMAGE:-nes-jrpg-mesen:2.1.1}
PROBE_IMAGE=${MESEN_PROBE_IMAGE:-nes-jrpg-mesen-probe:2.1.1}
ROM=${ROM:-$REPO/build/m0-diagnostics.nes}
MAP=${MAP:-$REPO/build/m0-diagnostics.map}
DBG=${DBG:-$REPO/build/m0-diagnostics.dbg}
WORK=${MESEN_WORK:-$REPO/build/mesen}
MESEN_ZIP=${MESEN_ZIP:-/tmp/mesen-dl/Mesen2.zip}
MESEN_SHA=7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9
MESEN_URL=https://github.com/SourMesen/Mesen2/releases/download/2.1.1/Mesen_2.1.1_Linux_x64.zip
PYTHON=${PYTHON:-python3}

die() { echo "mesen.sh: $*" >&2; exit 1; }

need_docker() {
    command -v docker >/dev/null 2>&1 || die "docker is not installed"
    docker info >/dev/null 2>&1 || die "the docker daemon is not reachable"
}

need_image() {
    docker image inspect "$IMAGE" >/dev/null 2>&1 \
        || die "image $IMAGE is missing; run: $0 build"
}

# Mesen writes its runtime libraries into the container's HOME as root, so the
# scratch directory is cleaned from inside a container rather than from the host.
prepare_work() {
    [ -f "$ROM" ] || die "ROM not found at $ROM; run make build first"
    mkdir -p "$WORK"
    docker run --rm -v "$WORK:/work" "$IMAGE" \
        sh -c 'rm -rf /work/.mesen-home /work/*.png /work/*.log' >/dev/null 2>&1 || true
    cp "$ROM" "$WORK/rom.nes"
    mkdir -p "$WORK/.mesen-home/.config/Mesen2"
    cp "$REPO/tools/container/settings.seed.json" \
       "$WORK/.mesen-home/.config/Mesen2/settings.json"
    "$PYTHON" -I "$REPO/tools/container/gen_lua_symbols.py" \
        --map "$MAP" --dbg "$DBG" --out "$WORK/symbols.lua"
    cat "$WORK/symbols.lua" "$REPO/tools/container/mesen_verify.lua" \
        > "$WORK/verify.lua"
    printf 'emu.stop(0)\n' > "$WORK/noop.lua"
}

cmd_build() {
    need_docker
    if [ ! -f "$MESEN_ZIP" ]; then
        echo "Mesen archive not found at $MESEN_ZIP"
        echo "fetch it once with:"
        echo "  mkdir -p $(dirname "$MESEN_ZIP") && curl -sL -o $MESEN_ZIP $MESEN_URL"
        echo "expected sha256: $MESEN_SHA"
        exit 1
    fi
    echo "$MESEN_SHA  $MESEN_ZIP" | sha256sum -c - \
        || die "Mesen archive hash mismatch; refusing to build"
    ctx=$(mktemp -d)
    trap 'rm -rf "$ctx"' EXIT
    cp "$REPO/tools/container/Dockerfile.mesen" "$ctx/Dockerfile"
    cp "$MESEN_ZIP" "$ctx/Mesen2.zip"
    docker build -t "$IMAGE" "$ctx"
    echo "built $IMAGE"
}

cmd_rominfo() {
    need_docker; need_image; prepare_work
    # Mesen parses the NES 2.0 header itself and prints what it found, which is
    # an independent reading of every field the hardware contract declares.
    docker run --rm --network none -v "$WORK:/work:rw" "$IMAGE" sh -c '
        timeout 60 xvfb-run -a /opt/mesen/Mesen --enableStdout --timeout=30 \
            --testRunner /work/noop.lua /work/rom.nes 2>&1 || true
    ' 2>/dev/null | grep -E '^\[iNes\]|^PRG |^PRG\+CHR |^File CRC32' || true
}

cmd_verify() {
    need_docker; need_image; prepare_work
    set +e
    docker run --rm --network none -v "$WORK:/work:rw" "$IMAGE" sh -c '
        timeout 600 xvfb-run -a -s "-screen 0 1024x768x24" /opt/mesen/Mesen \
            --enableStdout --timeout=540 --testRunner /work/verify.lua /work/rom.nes \
            > /work/mesen.log 2>&1
        echo "$?" > /work/exitcode
    ' >/dev/null 2>&1
    set -e
    code=$(cat "$WORK/exitcode" 2>/dev/null || echo 255)
    grep -E '^\[iNes\]|^PRG |^PRG\+CHR |^File CRC32' "$WORK/mesen.log" 2>/dev/null || true
    echo "--- Mesen verification exit code: $code ---"
    case "$code" in
      0)   echo "PASS, verified independently under Mesen 2.1.1:"
           echo "  - boots and draws the menu (read from Mesen's nametable)"
           echo "  - background and sprite rendering and the vblank NMI enabled"
           echo "  - PPU palette memory holds the ROM's default palette"
           echo "  - execution observed at the NMI handler (exec breakpoint)"
           echo "  - PRG bank test  : 128 pass / 0 fail"
           echo "  - CHR bank test  : 1152 pass / 0 fail"
           echo "  - mirroring      : 4 of 4 alias checks pass" ;;
      10)  echo "FAIL: the menu text was not found in the nametable" ;;
      11)  echo "FAIL: background or sprite rendering was not enabled" ;;
      12)  echo "FAIL: the vblank NMI was not enabled" ;;
      20)  echo "FAIL: the PRG bank test did not reach FINISHED" ;;
      21)  echo "FAIL: the PRG bank test pass count was not 128" ;;
      22)  echo "FAIL: the PRG bank test reported failures" ;;
      30)  echo "FAIL: the CHR bank test did not reach FINISHED" ;;
      31)  echo "FAIL: the CHR bank test pass count was not 1152" ;;
      32)  echo "FAIL: the CHR bank test reported failures" ;;
      40)  echo "FAIL: a nametable mirroring alias check failed" ;;
      50)  echo "FAIL: PPU palette memory did not hold the ROM's palette" ;;
      51)  echo "FAIL: no execution was observed at the NMI handler address" ;;
      70)  echo "ERROR: symbols.lua was missing or unreadable" ;;
      71)  echo "ERROR: the Lua verification script raised" ;;
      90)  echo "ERROR: menu navigation failed (input was not observed)" ;;
      124) echo "ERROR: Mesen timed out" ;;
      *)   echo "ERROR: unexpected exit code" ;;
    esac
    return "$code"
}

cmd_capture() {
    need_docker
    docker image inspect "$PROBE_IMAGE" >/dev/null 2>&1 || {
        echo "building the capture image (adds x11-apps and imagemagick)"
        printf 'FROM %s\nRUN apt-get update && apt-get install -y --no-install-recommends x11-apps imagemagick && rm -rf /var/lib/apt/lists/*\n' \
            "$IMAGE" > /tmp/mesen-capture.Dockerfile
        docker build -f /tmp/mesen-capture.Dockerfile -t "$PROBE_IMAGE" /tmp
    }
    prepare_work
    seconds=${CAPTURE_SECONDS:-18}
    docker run --rm --network none -v "$WORK:/work:rw" "$PROBE_IMAGE" sh -c "
        Xvfb :99 -screen 0 1024x768x24 >/dev/null 2>&1 &
        sleep 2
        DISPLAY=:99 /opt/mesen/Mesen /work/rom.nes >/dev/null 2>&1 &
        sleep $seconds
        xwd -root -display :99 | convert xwd:- /work/mesen-menu.png
        chmod 666 /work/mesen-menu.png
        pkill -9 -f /opt/mesen/Mesen; pkill -9 Xvfb; true
    " >/dev/null 2>&1
    [ -f "$WORK/mesen-menu.png" ] || die "capture produced no image"
    echo "captured $WORK/mesen-menu.png"
}

cmd_shell() {
    need_docker; need_image; prepare_work
    docker run --rm -it --network none -v "$WORK:/work:rw" "$IMAGE" bash
}

case "${1:-}" in
    build)   cmd_build ;;
    verify)  cmd_verify ;;
    rominfo) cmd_rominfo ;;
    capture) cmd_capture ;;
    shell)   cmd_shell ;;
    *)       sed -n '2,12p' "$0"; exit 64 ;;
esac
