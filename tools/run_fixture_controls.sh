#!/bin/sh
# Run every negative control for M1-F's fixture oracles and report.
#
# ASSIGNMENT 015-A SECTION 7. Each new oracle has to be shown DISCRIMINATING:
# it must fail on a build with the defect it is there to catch, and -- just as
# importantly -- the cases it is NOT about must keep passing. A control that
# breaks everything proves only that the suite notices a broken build.
#
# Each control gets its own throwaway worktree via tools/isolated_build.sh,
# which verifies the revision, refuses to use the repository root, asserts the
# patch target exists before patching and builds in the worktree's own build/
# directory. The tests then run FROM INSIDE the worktree, so they read that
# build's ROM and not the repository's.
#
#   tools/run_fixture_controls.sh [revision]
#
# Writes each control's unittest output to /tmp/fixture-controls/<name>.log.
set -u

REV="${1:-HEAD}"
REPO=$(git rev-parse --show-toplevel)
OUT=/tmp/fixture-controls
rm -rf "$OUT"
mkdir -p "$OUT"

# name | patch script | make target | test file | MUST FAIL | MUST PASS
run_control() {
    name="$1"; patch="$2"; target="$3"; pat="$4"
    must_fail="$5"; must_pass="$6"
    wt="/tmp/fixture-control-$name"
    rm -rf "$wt"
    git worktree remove --force "$wt" 2>/dev/null
    echo "=============================================================="
    echo "CONTROL: $name  (patch $patch, target $target)"
    echo "=============================================================="
    if ! "$REPO/tools/isolated_build.sh" "$REV" "$wt" \
            "$REPO/tools/$patch" "$target" > "$OUT/$name.build" 2>&1; then
        echo "  BUILD FAILED -- see $OUT/$name.build"
        tail -20 "$OUT/$name.build"
        return 1
    fi
    echo "  built: $(grep '^sha256' "$OUT/$name.build" | head -1)"

    # tests/test_emulated_world.py reads build/generated/world_defs.inc AT
    # IMPORT TIME, and a fixture-only build never produces it -- so every
    # control reported "Ran 1 test ... errors=1", which is a loader failure
    # and not a failing assertion. `world-assets` only runs the compiler, so
    # it cannot undo the patch, which is in assembly source.
    ( cd "$wt" && make world-assets ) >> "$OUT/$name.build" 2>&1 || {
        echo "  GENERATING PRODUCTION ASSETS FAILED"
        return 1
    }

    for cls in $must_fail; do
        ( cd "$wt" && python3 -I -m unittest discover -s tests -t tests \
            -p "$pat" -k "$cls" -v ) \
            > "$OUT/$name.$cls.log" 2>&1
        rc=$?
        n=$(grep -c '^Ran ' "$OUT/$name.$cls.log")
        if [ "$rc" -ne 0 ]; then
            echo "  MUST FAIL  $cls ... FAILED as required"
            grep -E '^(FAILED|Ran )' "$OUT/$name.$cls.log" | sed 's/^/      /'
        else
            echo "  MUST FAIL  $cls ... *** PASSED -- THE ORACLE DOES NOT"
            echo "             DISCRIMINATE THIS DEFECT ***"
            grep -E '^Ran ' "$OUT/$name.$cls.log" | sed 's/^/      /'
        fi
    done

    for cls in $must_pass; do
        ( cd "$wt" && python3 -I -m unittest discover -s tests -t tests \
            -p "$pat" -k "$cls" -v ) \
            > "$OUT/$name.$cls.log" 2>&1
        rc=$?
        if [ "$rc" -eq 0 ]; then
            echo "  MUST PASS  $cls ... passed as required"
            grep -E '^Ran ' "$OUT/$name.$cls.log" | sed 's/^/      /'
        else
            echo "  MUST PASS  $cls ... *** FAILED -- the control is too"
            echo "             broad to establish discrimination ***"
            grep -E '^(FAILED|Ran )' "$OUT/$name.$cls.log" | sed 's/^/      /'
        fi
    done
    echo "  worktree kept at $wt for inspection"
    echo
}

# 1. The M1-E-A column guard, on a map that scrolls in X ONLY. The guard has
#    only ever been exercised with stream_row able to cross as well.
run_control clampguard break_clamp_guard.py axis-fixture \
    test_emulated_axis.py \
    "EmulatedSingleAxisHorizontalScroll" \
    "EmulatedSingleAxisVerticalScroll"

# 2. The vertical oracle's sensitivity. stream_row has no guard to remove, so
#    this forces the blank palette a row defect would publish, at the Y clamp
#    and nowhere else.
run_control rowclamp break_row_clamp.py axis-fixture \
    test_emulated_axis.py \
    "EmulatedSingleAxisVerticalScroll" \
    "EmulatedSingleAxisHorizontalScroll"

# 3. The row-addressing fold, on the capacity fixture. Rows above 63 render
#    the wrong data; rows 0-63 do not.
run_control rowalias break_row_alias.py capacity-fixture \
    test_emulated_axis.py \
    "test_the_last_addressable_row_is_not_row_zero" \
    "test_returning_to_row_zero_is_correct"

# 4. THE EXISTING CONTROL, ON THE PRODUCTION BUILD. §7: "The existing
#    break_clamp_guard control must continue to reproduce the known
#    eastern-boundary artifact." It is re-run here rather than trusted,
#    because M1-F changed the oracle it fails against -- the body moved to
#    `displayed_palette_mismatches` -- and a refactor that quietly stopped
#    the oracle discriminating would leave every clamped test passing.
run_control clampguard_prod break_clamp_guard.py world \
    test_emulated_world.py \
    "EmulatedClampedCameraPalettes" \
    "EmulatedWorldAttributePalettes"

echo "logs in $OUT"
