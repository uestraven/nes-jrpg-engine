#!/bin/sh
# The three M2-A negative controls, with both halves of each reported.
#
# ASSIGNMENT 017 §8 requires DISCRIMINATING controls for a missing bank
# restoration, an incorrect target bank and a corrupted return context.
# Discriminating means each must fail what it is about AND leave what it is
# not about passing -- a control that broke everything would prove only that
# the suite notices a broken build.
#
# EACH CONTROL ALSO REBUILDS THE PRODUCTION ROM. The production build makes no
# far calls, so its hash must be unchanged by any of these patches; a control
# that moved it would be breaking something other than the convention.
#
#   tools/run_farcall_controls.sh [revision]
set -u
REV="${1:-HEAD}"
REPO=$(git rev-parse --show-toplevel)
OUT=/tmp/farcall-controls
rm -rf "$OUT"; mkdir -p "$OUT"

run() {
    name="$1"; patch="$2"; must_fail="$3"; must_pass="$4"
    wt="/tmp/farcall-control-$name"
    rm -rf "$wt"; git worktree remove --force "$wt" 2>/dev/null
    echo "=============================================================="
    echo "CONTROL: $name  ($patch)"
    echo "=============================================================="
    if ! "$REPO/tools/isolated_build.sh" "$REV" "$wt" \
            "$REPO/tools/$patch" probe-fixture > "$OUT/$name.build" 2>&1; then
        echo "  BUILD FAILED"; tail -15 "$OUT/$name.build"; return 1
    fi
    echo "  built: $(grep '^sha256' "$OUT/$name.build" | head -1)"
    # test_emulated_world reads build/generated/world_defs.inc at import time
    # and a fixture-only build never produces it.
    ( cd "$wt" && make world-assets ) >> "$OUT/$name.build" 2>&1 || {
        echo "  GENERATING PRODUCTION ASSETS FAILED"; return 1; }

    for k in $must_fail; do
        ( cd "$wt" && python3 -I -m unittest discover -s tests -t tests \
            -p 'test_emulated_banked.py' -k "$k" -v ) \
            > "$OUT/$name.$k.log" 2>&1
        rc=$?
        if [ "$rc" -ne 0 ]; then
            echo "  MUST FAIL  $k ... FAILED as required"
            grep -E '^(FAILED|Ran )' "$OUT/$name.$k.log" | sed 's/^/      /'
        else
            echo "  MUST FAIL  $k ... *** PASSED -- NOT DISCRIMINATING ***"
            grep -E '^Ran ' "$OUT/$name.$k.log" | sed 's/^/      /'
        fi
    done
    for k in $must_pass; do
        ( cd "$wt" && python3 -I -m unittest discover -s tests -t tests \
            -p 'test_emulated_banked.py' -k "$k" -v ) \
            > "$OUT/$name.$k.log" 2>&1
        rc=$?
        if [ "$rc" -eq 0 ]; then
            echo "  MUST PASS  $k ... passed as required"
            grep -E '^Ran ' "$OUT/$name.$k.log" | sed 's/^/      /'
        else
            echo "  MUST PASS  $k ... *** FAILED -- too broad ***"
            grep -E '^(FAILED|Ran )' "$OUT/$name.$k.log" | sed 's/^/      /'
        fi
    done
    ( cd "$wt" && make world > /dev/null 2>&1 \
        && sha256sum build/jrpg-engine-demo.nes ) | sed 's/^/      prod /'
    echo "  worktree kept at $wt"
    echo
}

run norestore break_farcall_no_restore.py \
    "test_the_outgoing_bank_is_restored" \
    "test_the_returned_value_survives_the_restore"

run wrongbank break_farcall_wrong_bank.py \
    "test_the_banked_routine_reads_its_own_banks_data" \
    "test_the_outgoing_bank_is_restored"

run retcontext break_farcall_return_context.py \
    "test_the_returned_value_survives_the_restore" \
    "test_the_outgoing_bank_is_restored"

echo "logs in $OUT"
