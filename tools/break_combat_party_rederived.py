"""Negative control 12: the party is re-derived on a formation replacement.

The plausible shortcut: `init_party` is idempotent given unchanged
persistent state, so running it again produces identical bytes TODAY and
the contract looks satisfied. It is not: the moment M2-F.2 writes a party
`cb_*` field -- a status, a mark, an initiative roll, a spent turn -- a
formation change silently discards it. The tests inject a party value
before the change for exactly this reason.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        jsr consume_newform\n        jmp init_enemies            ; the party and the scalars are untouched'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        jsr consume_newform\n        jsr init_party\n        jmp init_enemies', 1)
p.write_text(t)
print("negative control applied: a formation replacement re-derives the party from persistent state")
