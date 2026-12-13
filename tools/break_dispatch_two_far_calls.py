"""Negative control 4: a dispatcher path makes TWO far calls in one frame.

`HostBattleSceneContract.test_no_single_path_makes_two_far_calls` allows at
most one `jsr far_call` per routine, because a routine with two sites risks the
nesting §4 forbids. This restores the two-site structure the candidates were
deliberately converged away from.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = '        jmp do_far                  ; ONE far-call site; see below\npresent_b:'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        jsr far_call\n        jmp dispatched\npresent_b:', 1)
p.write_text(t)
print("negative control applied: battle_enter now contains two jsr far_call sites")
