# M2-E closure — the scene-specific RAM overlay

**Assignment 021-F.** Administrative closure of milestone M2-E.

**Accepted revision:** `d1ca441ef166f77aa15db3e85d07c6d453e24c21`
**Accepted production ROM:** `3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba`
**Decision:** Headquarters final acceptance, APPROVED.

**M2-F IS NOT AUTHORISED.** This document closes M2-E. It authorises no
further production engineering, and `docs/milestones/M2F_HANDOFF.md` transfers
knowledge without authorising work.

---

## 1. What M2-E delivered

**288 bytes of scene-exclusive working memory, at zero additional permanent
RAM.**

The exploration streamer's attribute machinery — `attr_shadow`, `attr_mirror`,
`attr_stage` and `attr_stage_part`, 288 contiguous bytes at `$04A2–$05C1` —
means nothing while a battle scene owns the screen. M2-E makes that range
addressable as a second, scene-exclusive allocation under the names `bov_base`
and `bov_last`, and establishes the ownership boundary, the reconstruction
contract and the qualification machinery that make the reuse safe.

**It is a MECHANISM, not a combat workload.** No functional combat exists, and
nothing in the production build writes the overlay from the battle side. §6
records that limitation and the handoff repeats it, because a future consumer
inheriting the mechanism does **not** inherit its qualification.

---

## 2. Headquarters architectural authorization

Assignment 021-A commissioned an architectural assessment — investigation and
proposal only, with production implementation explicitly **not** authorised.
`docs/milestones/M2E_ARCHITECTURAL_ASSESSMENT.md` (1,222 lines, preserved at
`3606e7c`) is that assessment.

**All six architectural decisions were Headquarters-approved** under 021-A.1:

| | decision | disposition |
|---|---|---|
| **D1** | overlay members declared centrally, as aliases in `ram_world.s` | approved |
| **D2** | a **mandatory structural** scene-return boundary | approved |
| **D3** | **retain** `attr_buf`, `scene_tmp` and `str_sel`; defer reclamation | approved |
| **D4** | **exactly 288 bytes** at `$04A2–$05C1` — no more | approved |
| **D5** | the 16-byte battle state stays **outside** the overlay | approved |
| **D6** | the entity arrays stay **outside** the overlay | approved |

Seven binding conditions accompanied them, including that the 124-byte
reservation-draw ceiling and the 13-byte protected surplus remain binding, and
that uncertainty U2 be resolved through a **direct execution-lifecycle oracle**
rather than by requiring observable memory corruption.

Assignment 021-B then authorised implementation within exactly that scope.

---

## 3. The approved implementation architecture

`docs/milestones/M2E_IMPLEMENTATION_REPORT.md` is the implementation record;
`PRODUCTION_MEMORY_MAP.md` §3a and `BATTLE_SCENE.md` §8 are the living
descriptions.

### 3.1 Two names for 288 bytes, and the disjointness is structural

`bov_base = attr_shadow` and `bov_last = attr_stage_part + 16 - 1` are `=`
**aliases**. There is no second `.res`, no second segment and — deliberately —
**no second `MEMORY` region**: two regions covering one range are invisible to
ld65's own overlap checking by construction, so the one tool that would catch a
289th byte would stop working. **Thirteen link-time assertions** take its
place, pinning the base `$04A2`, the exclusive end `$05C2` and the capacity
`$0120` as **literals**, asserting the four members are contiguous and exactly
fill the range, and asserting the boundary bytes `act_pending + 1 = bov_base`
and `ent_def = BOV_END`.

**Nothing is suspended by a flag.** `battle_enter` does not return until the
battle is over, so `stream_update`, `stream_column`, `stream_row` and
`attr_track_owner` are **not called** while the battle owns the bytes.

### 3.2 The structural scene-return boundary (D2)

`bt_phase` now means *"a battle scene exists **or** the overlay has no valid
owner"*. `battle_restore` leaves it at `BT_PHASE_EXIT`; one guard in `demo.s`
between `handle_input` and `player_update` branches back to `main_loop` while
it is set; the reload branch clears it **after** `load_scene` and the fade.

On the accepted baseline **eleven steady-state routines ran after battle
release and before reconstruction** — `player_update`, `interact_update`,
`npc_tick`, `ent_update_all`, `camera_update`, `stream_update`,
`camera_commit`, `ms_begin`, `player_draw`, `ent_draw_all`, `ms_end`. With the
boundary: **zero**.

**Clearing the phase before `load_scene` is wrong and was tried**: it then
reads OFF through the 27 forced-blank frames of the load, and
`support.leave_battle` polls exactly that byte, so three M2-D tests failed on a
*correct* boundary. The placement is load-bearing.

### 3.3 The reconstruction contract — 256 + 32, not 288

`attr_shadow` and `attr_mirror` are **rebuilt in full** by
`stream_prepare_scene` and its `copy_mirror` pass — measured **128 of 128 and
128 of 128** written inside `load_scene`. `attr_stage` and `attr_stage_part`
are **safely invalidated** by clearing `str_staged`; `stream_column` fills all
sixteen entries before setting it again. **Zero reads of a staging byte not
written since that load.**

**"All 288 are rewritten" is false** and no redundant clear was added to make a
test simpler — 021-B §4.5 forbids it, and the existing reconstruction is
already paid for by the return's map reload.

### 3.4 Zero additional permanent RAM

| | accepted |
|---|--:|
| zero page | 166 B |
| BSS | 686 B |
| committed RAM | 1,620 B of 2,048 |
| unallocated RAM | 428 B |
| reservation draw | **97 / 124 B** |
| protected surplus | **13 B, untouched** |
| **additional permanent RAM** | **0 B** |

`HostBaselineRamAddresses` compares all **224** symbols in the 021-A
reconciliation — recorded at `fad70a8` before any M2-E change — against the
accepted candidate: **zero relocated, zero vanished.**

---

## 4. Final technical qualification

`docs/milestones/M2E_QUALIFICATION.md`, assignments 021-C, 021-C.1 and 021-C.2.

| | result |
|---|---|
| regression gate | **1,287 tests, 0 failed, 0 errored, 0 skipped**, inventory reconciled as set algebra |
| Mesen suite | **47 items, 2,410 checks, 0 items failed** |
| negative controls | **29 objectives, all discriminating on both halves** |
| reproducible ROM targets | **3** — production, diagnostic, overlay fixture, all byte-identical on a second build |
| host tests | 614, OK |
| production ROM | `3a78f482…`, unchanged across every qualification revision |
| resource verdict | **HELD** — draw authorised, surplus intact |

Three evidence classes are kept apart, as `REFERENCE_EMULATOR.md` §4 requires:
**production-authentic** (`world-overlay`, 58 checks — the unmodified ROM,
driven entirely through the controller, reaching the eastern overworld clamp),
**fixture-authentic** (`overlay-fixture`, 205 checks) and **instrumented**
(`world-overlay-poison`, 125 checks).

Three independent oracles were required because **a corruption oracle cannot
see a missing return boundary** — measured: the continuation frame reads **none**
of the 288 bytes, because entry at a completed step leaves `cam_x` a multiple of
8 and `attr_track_owner` returns at its no-change test. So
`qualify_scene_lifecycle.py` asserts prohibited code did not **run**,
`qualify_overlay_ownership.py` asserts every access was made by the owning side,
and `qualify_overlay_reconstruction.py` asserts the 256+32 contract per byte.
**None may substitute for another.**

---

## 5. The visibility exception — investigated and resolved

**The inherited `world-visibility` Mesen item FAILED on the 021-C frozen
candidate `3cc48cf`, and that failure is retained, not erased.**
`evidence/m2e-qual/mesen_full.log` holds the failing run;
`M2E_QUALIFICATION.md` §4 carries it, the investigation, the correction and the
results in that order. **It did not pass before correction and is not
presented as having done so.**

### The diagnosis (021-C.1)

The failing check was the **proxy** `shadowOnWhileFlat <= 1`. Instruction-level
tracing found **both builds identical on the failing pass**:

| | baseline `fad70a8` | candidate | Δ |
|---|---|---|--:|
| `ppu_mask` shadow written | frame 168, cycle **12,285** | frame 168, cycle **12,285** | **0** |
| physical `$2001` written | frame 168, cycle **27,418** | frame 168, cycle **27,418** | **0** |

A **15,133-cycle, 0.5081-frame** delay that **crosses no frame boundary** — the
register write lands 24 cycles past the start of vblank, because
`ppu_render_on` tail-calls `frame_begin`, which waits for vblank and writes
PPUMASK directly. **The shadow is legitimately on for half a frame inside
forced blank**, so a frame-granular sampler counts 2 if it happens to read
twice inside that window. The scene load differs by **one cycle** (799,969 →
799,970) and sits **436 cycles short of a 26-frame boundary**, which is enough
to move which side of a boundary a `H.wait(1)` lands on. **The specific
instruction contributing the cycle is not isolated** and was not claimed to be.

### The resolution (021-C.2)

**The bound was not raised — the proxy was replaced, and the oracle is
STRICTER.** The criterion is now `registerOnWhileFlat == 0`, read from the
**physical** PPUMASK via `emu.getState()`, with the reading **bracketed**
against the completed video frame: `emu.getScreenBuffer()` returns the last
*completed* frame, so a violation counts only when rendering was enabled
**entering** the frame *and* at the sample. `shadowOnWhileFlat` is retained as
logged diagnostic evidence and asserts nothing. Every other inherited
assertion, and authentic execution, are preserved. **No production assembly,
linker configuration or gameplay was touched.**

| | `world-visibility` |
|---|---|
| accepted M2-D baseline `fad70a8` | 24 checks, **0 failed** |
| M2-E candidate | 24 checks, **0 failed** |
| `break_visibility_black_frame` | 24 checks, **10 failed** — 212 / 214 / 214 real black frames |
| `break_visibility_transient_black` | 24 checks, **5 failed** — **exactly 1** real black frame per pass |

The second control is the strictness proof 021-C.2 §4 required: a **one-frame**
black destination is detected where the old criterion saw nothing.

---

## 6. Executive validation

**Ten of ten checks PASSED.** Recorded by the M2-E Milestone Manager in
assignment 021-F §3; the validation was performed by the Executive against the
accepted candidate package, not by the engineering thread, and is recorded here
as the Manager reported it.

**One Executive observation, verified as expected inherited behaviour:**
**SELECT cycles the diagnostic NPC benchmark populations.** This is the
pre-existing diagnostic selector, not an M2-E change and not a defect. It is
carried forward as a **maintenance obligation** — §7 item 3 — because
diagnostic controls must be separated from final gameplay controls before a
demonstration release, which is a presentation decision and not authorised
here.

---

## 7. Remaining limitations and inherited obligations

**Every M2-D limitation stands**, including the visual damage reaction deferred
to M2-F with `bt_ehit` retained.

Recorded at M2-E closure:

1. **No functional production consumer of the overlay exists.** The 288 bytes
   are qualified as a mechanism. The only battle-side writer is the
   **qualification-only** `overlay_probe.s`, which the production build does
   not compile.
2. **NPC positions reset to their authored tiles after a battle.** M1-D.1
   arrival-path behaviour, investigated and deliberately not changed — the
   return replays the live player position through the existing `entry_*`
   record at **zero new RAM**, and the cost is a map reload that
   re-instantiates every NPC. Not to be "fixed" by storing per-NPC state.
3. **SELECT cycles diagnostic NPC benchmark populations**, and diagnostic
   controls need separating from gameplay controls before a demo release.
4. **Three dead allocations retained by decision D3**: `attr_buf` 64 B,
   `scene_tmp`'s upper 15 B, `str_sel` 1 B. `world_render_view` is still
   `.global` and in the Lua prelude with **no caller**.
5. **The stage-2 extension to the row buffers is NOT approved.** D4 says
   "exactly 288"; `stream_row`'s writes are not gated the way `attr_stage` is,
   so the ownership trace and the access audit would both need re-running
   first.
6. **The overlay's alias visibility depends on ld65 recording `seg=`** for an
   address-valued equate. A toolchain change could drop it silently;
   `HostAddressValuedAliasVisibility` fails loudly if it does. **The
   visibility accessor should be hardened before an emulator upgrade.**
7. **The precise origin of §5's one-cycle phase shift is not isolated.**
8. **Qualification is SAMPLED, not exhaustive.** Every cycle figure, queue
   high-water, stack depth and vblank margin is a measured workload, not a
   proven worst case.
9. **Physical NES validation remains deferred** — `PHYSICAL_VALIDATION.md`;
   never automated.
10. **The visibility control's summary line double-counts** its failing checks
    (the driver reported 15 and 10 where the item's own report says 10 and 5,
    counting the duplicated summary lines). The per-control halves and the
    item's report are authoritative; the summary line is not.
11. **Superseded historical inventory counts** must not be reverted to — the
    host-test inventory is artifact-dependent (525 with only `make world`, 579
    after `make all`, 614 at closure), and the gate inventory moved
    1,211 → 1,215 → 1,216 → 1,287 for reasons recorded in
    `M2E_QUALIFICATION.md` §2.
12. **Stale temporary worktree cleanup.** An aborted Mesen run leaves
    `build/mesen/*/.mesen-home/.config/Mesen2/Debugger` without owner write
    permission, so a control worktree under `/tmp` can survive both
    `git worktree remove --force` and `shutil.rmtree`. The driver now uses a
    unique path per run and reports a cleanup it could not perform; two such
    directories from this milestone remain on disk and need removing by hand.

**None of the above is authorisation to implement a corrective change now.**

---

## 8. Administrative integration and artifact verification

### 8.1 Integration

| | |
|---|---|
| pre-integration local `main` | `fad70a8d082cadeebc5cf80f835b3889a7abd380` |
| pre-integration `origin/main` | `fad70a8d082cadeebc5cf80f835b3889a7abd380` — identical, zero divergence |
| accepted M2-E revision | `d1ca441ef166f77aa15db3e85d07c6d453e24c21` |
| ancestry | `main` is a **strict ancestor** of the accepted revision |
| method | **fast-forward**, 20 commits — no merge commit was manufactured |

**Zero commits existed on `main` that were not already in the accepted
revision**, so no unexpected production change, divergent development or
conflicting modification was discovered. **No rebase, squash, cherry-pick,
history rewrite or force-push** was performed, and no production source was
changed.

### 8.2 Clean rebuild

The production ROM rebuilt from a clean tree with the pinned toolchain matches
`3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba`
byte for byte, and is byte-identical to `release-m2e/jrpg-engine-demo.nes`. The
physical RAM resource verdict is unchanged: **HELD**.

### 8.3 Artifacts

`release-m2e/` is preserved as the Headquarters-accepted M2-E release package.
Only its README's administrative status text was updated, from qualification
candidate to formally accepted; **its ROM, manifest and captures were not
regenerated, replaced or modified.**

`release/`, `release-demo/`, `release-engine/`, `release-m2d/` and
`evidence/owner-validation/` were verified against pre-integration checksum
inventories and are **unchanged**. No earlier release directory was
overwritten, deleted or repurposed.

Exact figures, file counts and checksums are in the 021-F administrative
report.

---

## 9. Preserved records

| document | what it is |
|---|---|
| `M2E_ARCHITECTURAL_ASSESSMENT.md` | the 021-A assessment and the six approved decisions |
| `M2E_IMPLEMENTATION_REPORT.md` | the 021-B implementation record |
| `M2E_QUALIFICATION.md` | the 021-C / C.1 / C.2 formal qualification, including the retained original failure |
| `M2F_HANDOFF.md` | knowledge transfer to M2-F — **not** an authorisation |
| `PRODUCTION_MEMORY_MAP.md` §3a, `BATTLE_SCENE.md` §8 | the living descriptions |
| `evidence/m2e-overlay/`, `evidence/m2e-impl/`, `evidence/m2e-qual/` | the three evidence directories, unmodified |

**No historical result was rewritten.**

---

## 10. Closure

M2-E is **CLOSED and Headquarters-accepted at `d1ca441`**, with the production
ROM `3a78f482…`.

**Nothing is published.** Remote publication of any branch or tag is reserved
for the Executive; the 021-F administrative report carries the exact
recommended commands, unexecuted.

**M2-F is not begun and is not authorised.**
