# The first authentic Mesen run of M2-F.1, and its two failures

**RETAINED, NOT ERASED.** 022-C's final disposition item 3 requires the initial
Mesen failures be kept alongside the corrected re-run. Both were defects in
the QUALIFICATION MACHINERY rather than in the ROM, and both were found by
running the suite rather than by reasoning about it.

| item | failure | cause | fix |
|---|---|---|---|
| `world-combat` | `lua error: symbol not in the prelude: pty_atk` | the world Lua profile carried only the party symbols M2-D's status panel reads — `pty_id`, `pty_hp_*`, `pty_mp_*`, `pty_level` — and nothing had ever needed `pty_atk`. The new script compares `cb_eatk` against its source, so it named a symbol the prelude lacked | `pty_atk`, `pty_def`, `pty_agi` and `pty_mag` added to `COMBAT_SYMBOLS` in `gen_lua_symbols.py` |
| `overlay-fixture` | exit non-zero after 1.2 s, no JSON written | the fixture ROM and its map predated `src/world/combat.s`, so the world profile's new `cb_*` aliases could not be resolved for it and the prelude could not be generated at all. `make world` does not build the fixtures | `make all`, which rebuilds every fixture |

**THE FIRST FAILURE IS `gen_lua_symbols` DOING ITS JOB.** A script naming a
symbol the profile lacks **raises** rather than reading address zero — which
is the behaviour 021-B's `parse_exports` correction was made to preserve. A
build that let it through would have compared `cb_eatk` against whatever sits
at `$0000` and reported agreement or disagreement with equal confidence.

**AND THE SECOND IS THE "REGENERATING ASSETS IS A BUILD" RULE IN ANOTHER
FORM.** `make world` links the production ROM; the six isolated fixtures are
built by `make all`. A gate run requires zero skips and the fixture sessions
raise `SkipTest` when the artifact is missing, so the fixtures have to be
current for the gate too — not only for Mesen.

Neither failure touched the production ROM, whose SHA-256 is unchanged at
`d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` across
both runs.

The corrected re-run is `../mesen_rerun.log` and
`../mesen_rerun_summary.json`: **48 items, 3,325 checks, 0 items failed.**
