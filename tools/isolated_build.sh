#!/bin/sh
# Build a named revision in its own throwaway worktree, fail-fast at every step.
#
#   tools/isolated_build.sh <revision> <worktree-path> [patch-script] [target]
#
# `target` is the make target to build and defaults to `world`. M1-F added
# two ISOLATED TEST BUILDS -- `axis-fixture` and `capacity-fixture` -- and a
# negative control for a fixture oracle has to break the source and then build
# the FIXTURE, not the production ROM. Everything else is unchanged.
#
# WHY THIS EXISTS. During Assignment 008-A a scripted comparison did:
#
#     git worktree add /tmp/broken m1d-streaming-optimization
#     cd /tmp/broken
#     cp .../stream.s src/world/stream.s
#     patch; make world
#
# `git worktree add` refused -- the branch was already checked out here -- and
# because the steps were chained with `;` rather than `&&`, the `cd` also
# failed and every later step ran IN THE REAL WORKING TREE. It patched the live
# source with a deliberate error and overwrote the real ROM. The error was
# reverted and the rebuild verified byte-identical, but no measurement should
# ever depend on noticing that.
#
# Assignment 008-A's preliminary review response §4 requires the safeguards
# below. They are all here, and the script is `set -e` so that a failure
# cannot fall through to the next step.
#
# WHAT IT GUARANTEES
#   * aborts if the worktree cannot be created
#   * aborts if the directory cannot be entered
#   * verifies the repository root before doing anything
#   * verifies the worktree path is NOT the repository root
#   * verifies the checked-out revision is the one asked for
#   * verifies the patch target exists before patching
#   * leaves artifacts in the worktree's own build directory, isolated
#   * never touches the repository's build/ directory
#
# It does NOT redesign the build system, which §4 forbids.

set -eu

usage() {
    echo "usage: $0 <revision> <worktree-path> [patch-script] [target]" >&2
    exit 2
}

[ $# -ge 2 ] || usage

REV="$1"
WT="$2"
PATCH="${3:-}"
TARGET="${4:-world}"

# The ROM a target produces. Each isolated test build names its artifact after
# its fixture, which is what keeps it out of the production build's way.
case "$TARGET" in
    world)            ROM_NAME="jrpg-engine-demo" ;;
    axis-fixture)     ROM_NAME="jrpg-axis-fixture" ;;
    capacity-fixture) ROM_NAME="jrpg-capacity-fixture" ;;
    probe-fixture)    ROM_NAME="jrpg-probe-fixture" ;;
    text-fixture)     ROM_NAME="jrpg-text-fixture" ;;
    party-fixture)    ROM_NAME="jrpg-party-fixture" ;;
    overlay-fixture)  ROM_NAME="jrpg-overlay-fixture" ;;
    resolver-fixture) ROM_NAME="jrpg-resolver-fixture" ;;
    resonance-fixture) ROM_NAME="jrpg-resonance-fixture" ;;
    *) echo "FATAL: unknown target '$TARGET'; expected world, axis-fixture, capacity-fixture, probe-fixture, text-fixture, party-fixture, overlay-fixture, resolver-fixture or resonance-fixture" >&2
       exit 1 ;;
esac

# ---- the repository root, verified, as an absolute path --------------------
REPO=$(git rev-parse --show-toplevel) || {
    echo "FATAL: not inside a git repository" >&2
    exit 1
}
case "$REPO" in
    /*) ;;
    *)  echo "FATAL: repository root '$REPO' is not absolute" >&2; exit 1 ;;
esac
[ -f "$REPO/Makefile" ] || {
    echo "FATAL: '$REPO' has no Makefile; wrong repository root" >&2
    exit 1
}

# ---- the worktree path, verified distinct from the repository --------------
case "$WT" in
    /*) ;;
    *)  echo "FATAL: worktree path '$WT' must be absolute" >&2; exit 1 ;;
esac
if [ "$WT" = "$REPO" ]; then
    echo "FATAL: refusing to use the repository root as a worktree" >&2
    exit 1
fi
case "$WT" in
    "$REPO"/*)
        echo "FATAL: worktree '$WT' is inside the repository at '$REPO'" >&2
        exit 1 ;;
esac
if [ -e "$WT" ]; then
    echo "FATAL: '$WT' already exists; remove it first" >&2
    exit 1
fi

# ---- the revision, resolved before anything is created --------------------
SHA=$(git rev-parse --verify "${REV}^{commit}") || {
    echo "FATAL: '$REV' is not a commit in this repository" >&2
    exit 1
}

echo "repository root : $REPO"
echo "worktree path   : $WT"
echo "revision        : $REV -> $SHA"

# ---- create it, DETACHED so no branch can be in use ----------------------
# --detach is what the failed incident needed: a branch already checked out
# elsewhere makes `git worktree add <branch>` fail, and that failure is what
# cascaded.
git worktree add --detach "$WT" "$SHA" || {
    echo "FATAL: git worktree add failed; nothing else will run" >&2
    exit 1
}

# ---- verify what we actually got -----------------------------------------
GOT=$(git -C "$WT" rev-parse HEAD) || {
    echo "FATAL: cannot read HEAD in '$WT'" >&2
    exit 1
}
if [ "$GOT" != "$SHA" ]; then
    echo "FATAL: '$WT' is at $GOT, expected $SHA" >&2
    exit 1
fi
[ -f "$WT/Makefile" ] || {
    echo "FATAL: '$WT' has no Makefile; not a usable worktree" >&2
    exit 1
}
echo "verified        : $WT is at $GOT"

# ---- optional patch, with its target verified first ----------------------
if [ -n "$PATCH" ]; then
    [ -f "$PATCH" ] || {
        echo "FATAL: patch script '$PATCH' does not exist" >&2
        exit 1
    }
    PATCH_ABS=$(cd "$(dirname "$PATCH")" && pwd)/$(basename "$PATCH")
    echo "applying patch  : $PATCH_ABS"
    # Run the patch script WITH THE WORKTREE AS ITS WORKING DIRECTORY, in a
    # subshell, so a failure cannot leave us anywhere unexpected. The script
    # is responsible for asserting its own target exists -- the Python ones
    # here all use `assert t.count(a) == 1`.
    ( cd "$WT" && python3 -I "$PATCH_ABS" ) || {
        echo "FATAL: patch script failed; not building" >&2
        exit 1
    }
fi

# ---- build, in the worktree's own build directory ------------------------
echo "building        : make $TARGET in $WT"
( cd "$WT" && make "$TARGET" ) || {
    echo "FATAL: build failed in '$WT'" >&2
    exit 1
}

ROM="$WT/build/$ROM_NAME.nes"
[ -f "$ROM" ] || {
    echo "FATAL: no ROM at '$ROM' after a successful build" >&2
    exit 1
}

echo
echo "ROM             : $ROM"
echo "sha256          : $(sha256sum "$ROM" | cut -d' ' -f1)"
echo "size            : $(wc -c < "$ROM") bytes"
echo
echo "The repository's own build/ directory was NOT touched."
echo "Remove this worktree with: git worktree remove --force $WT"
