# M2-F.3 core action resolution — feasibility evidence

Assignment 023-C. **Every artifact here describes an ISOLATED FEASIBILITY
FIXTURE, `jrpg-resolver-fixture.nes`, and none of it is evidence about the
shipped game.** The production ROM is byte-identical to the accepted R4 artifact
`7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b` across every
increment: all of this work is behind `.ifdef ::RESOLVER_FEASIBILITY` and
`src/world/combat_resolve.s` links only into the fixture.

The closure report is `docs/milestones/M2F3_CLOSURE.md`; the qualification
detail is `docs/milestones/M2F3_CORE_ACTION_RESOLUTION_FEASIBILITY.md`.
The ownership exception, approved 2026-12-15, is
`docs/milestones/M2F3_OWNERSHIP_EXCEPTION.md`.

| file | what it is |
|---|---|
| `F01_visual.txt` | the message line read from the NAMETABLE, plus a rendered-pixel count |
| `F02_target_driver.txt` | formation index → combatant slot translation |
| `F03_smoke_driver.txt` | one authentic attack and one DEFEND, end to end |
| `F04_ex_assembled.txt` | the ten lifecycle EX scenarios on the artifact |
| `F05_arithmetic.txt` | fourteen arithmetic cases against independent references |
| `F06_gate.txt` | **all five gate runs**, four of which failed, with why |
| `F07_sweep.txt` | the negative-control sweep, eleven controls |
| `F07_sweep_subset.txt` | a SUPERSEDED re-run, retained on purpose |
| `F07_sweep_a08.txt` | NC-A08 after being qualified by RNG draws |
| `F08_*.txt` | resources, stack, queue, far-call, water-vblank |
| `F09_artifact_identity.txt` | hashes, determinism, toolchain |
| `F10_ownership.txt` | which bank writes which overlay byte, attributed |
| `F11_invalidate_mask.txt` | why NC-A06 cannot discriminate |
| `F12_execution.txt` | complete-frame accounting, missed deadlines, mapper, NMI |
| `F13_control_anchors.txt` | every control patch still applies |
| `F14_overlay_ownership_stale.txt` | a PRE-EXISTING gate failure, diagnosed |
| `F15_mapper_writes.txt` | EX12: every mapper write, attributed to its writer |
| `F16_scene_calls.txt` | EX11: far calls per LOGICAL ITERATION — **not met** |
| `F17_exit_mid_action.txt` | LC10: the exit gesture is swallowed mid-action |
| `mesen/` | the INDEPENDENT emulator's run: 15 checks, 0 failed, three captures |

The drivers are `tools/resolver_f*.py`. They are measurement tools, not tests:
nothing in the gate runs them, and `F13` exists because a control driver outside
the repository is the one thing no anchor check can see.

**The Mesen captures are attributed by ROM HASH, not by mtime.**
`resolver-fixture.json` carries `rom_sha256`
`32aba24fe4b2ac43273ba74fc0a740d2f0ef85316cd8393383b67d1492756f7a`, which is
the fixture those frames were rendered from. `make validate` performs a
complete second build, so a ROM can become newer than captures that are
perfectly valid for it; an mtime guard drops every one of them silently.

**`resolver-outcome-message.png` shows `DEFEATED` with all four grubs still
drawn.** That is the deferred visual damage reaction, not a resolver defect:
`bt_ehit` is written in three places and read in none, so no damage reaction
renders at all. It is the most visible thing in the capture.

**Two figures must not be quoted loosely.** The water-vblank margin is a
**sampled minimum, 109 cycles**, not an allowance, and it has now moved twice.
And the bank-4 / bank-5 queue figures in `F10` never coexisted in one frame in
this fixture — 66 + 25 is 91 against an 84-byte budget, so if they ever shared a
frame one would be refused whole. That is an observation about this fixture's
frame scheduling, not a structural guarantee.
