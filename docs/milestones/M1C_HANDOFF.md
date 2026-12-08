# M1-C — engineering handoff

**Authority:** Engineering Assignment 007 §22, with 007-A, 007-B and 007-B's
review addendum.
**Branch:** `m1c-camera-streaming`. **Not merged, not tagged, not pushed.**
**Date:** 2026-12-07

> **A note on the numbering.** This document is organised by engineering
> surface. Assignment 007-C §8 supplied §22's twenty-item enumeration, which
> was not previously recorded in the repository; **§21 is the traceability
> table** mapping each of those twenty items to where it is answered. Nothing
> is duplicated there — it points.

Companion documents: `M1C_REPORT.md` (status and evidence classes),
`ATTRIBUTE_STREAMING.md`, `MAP_STREAMING.md`, `CAMERA_SYSTEM.md`,
`NAMETABLE_MANAGEMENT.md`, `PRODUCTION_FRAME_TIMING.md` §4.

---

## 1. What was added, and where

| File | Lines | Role |
|---|--:|---|
| `src/world/camera.s` | 402 | tracking, 16-bit signed clamping, the committed camera |
| `src/world/stream.s` | 2,177 | the VRAM ring, incremental column/row streaming, attribute streaming, the budget gate |
| `assets/world/maps/expanse.json` | — | 64 × 60 metatiles, 16 screens, 3,976 bytes compiled |
| `tools/container/harness/qualify_scroll_visual.lua` | — | authentic-mode visual qualification |
| `tools/container/harness/experiment_attr_seam.lua` | — | the bounded instrumented seam experiment |

Modified: `player.s` (confinement removed, screen position made camera-relative
and signed), `demo.s` (mirroring, scene prep, main-loop order), `renderer.s`
(sprite CHR registers, spawn from the header), `ram_world.s`, `world.inc`,
`gen_world_assets.py` (map format 2, spawn validation).

## 2. Movement is unchanged

1 px/frame, 16 frames/step, ~3.756 metatiles/s, `WALK_FRAMES` 8. 007-B §6
requires it. Of the four behaviours frozen by `M1B_HOLD.md` §2 — speed,
directional animation, input buffer, viewport confinement — only confinement
changed, and 007 §8 requires that.

## 3. The architecture is forced, not chosen

Horizontal mirroring (`$A000 = $01`), 32 × 60 virtual tilemap, horizontal seam
hidden by clearing PPUMASK bit 1. 2 KiB of nametable RAM means the screen
consumes a whole axis either way; PPUMASK can hide only the **left** 8 pixels,
so the seam must be horizontal, so the nametables must be stacked.
`docs/decisions/0003` §2. Approved by 007-A §2.

**Cost: 8 pixels of the left edge show the backdrop permanently.** Playfield
248 × 240.

## 4. The ring has two different moduli

Columns modulo **32** and stay in the same physical nametable (coarse X wraps at
31 and toggles a bit this mirroring ignores — *this is the aliasing*). Rows
modulo **60** and do cross (coarse Y wraps at **29**, not 31, and toggles the
nametable select). A nametable has **30** usable tile rows, which is why the
map is 60 rows and not 64.

## 5. The vertical blank is not the binding constraint

```
vblank-critical cycles = 667 + 61.6 × commands + 16.13 × payload_bytes
```

Measured, not fitted: it predicts every real and crafted workload within 5
cycles. The earlier per-queue-byte model could not answer "what does the worst
permitted workload cost", because two workloads of the same byte count differ
by their command count.

| Occupancy | Cycles incl. worst interrupt entry | % of vblank | Margin |
|---|--:|--:|--:|
| 79 B — the 36,230-frame peak | 1,953 | **85.9%** | 320 (14.1%) |
| 84 B — the budget bound, worst shape | 2,032 | **89.4%** | 241 (10.6%) |

> **The 79-byte row is superseded** — it is the 007-C peak. The accepted final
> build's worst measured vblank-critical line is **1,454 cycles, 64.0%**, its
> short-route queue peak 48 bytes and its 36,230-frame peak 69.
> `PRODUCTION_FRAME_TIMING.md` §4.3. The 84-byte bound and the budget itself
> are unchanged.

**`Q_BUDGET_WORLD` = 84**, preserved on this evidence. Lower than M0's 96
because 96 leaves 65 cycles, which is not a documentable margin.

Counter-intuitively, **the worst case inside the budget is contiguous, not
fragmented**: a command's 4 header bytes buy 61.6 cycles (15.4 per queue byte)
while a payload byte costs 16.13, so 84 bytes of mostly payload beats 16
one-byte commands. Fragmentation is still expensive *per payload byte*, which
is why grouping a column's quadrant fields into whole bytes mattered. Both
statements are true and easy to confuse — `PRODUCTION_FRAME_TIMING.md` §4.2.

**Time entry to the last PPU register write, not the whole handler.**

`input_poll`, `apu_tick` and the counters follow it and touch no PPU register.
Timing the whole handler overstates by ~610 cycles and produced one false
overrun report and one reverted change.

Also measured: the NMI sequence costs **7** cycles (12 samples, all 7), to
which up to 6 is added for an in-flight instruction to retire — 13 charged as
the worst case. **Both OAM DMA alignments occur**: 517 cycles on 26 of 40
consecutive frames and 518 on 14, the modelled 513/514 plus the `sta OAMDMA`
instruction. **DMC interference is zero** — the channel is never enabled — and
if it were, at the fastest rate it would cost about 166 cycles against the
241-cycle margin.

## 6. The main thread's frame IS the binding constraint

A column crossing costs 14,500–22,100 cycles of a 29,780-cycle frame. Measured
with the ROM's own `spare` counter, which reports what is LEFT rather than what
was used:

| Frame class | min spare of ~1,835 | Worst consumption |
|---|--:|--:|
| idle | 1,374 | — |
| row crossing | 253 | 86% |
| column crossing | **275** | **86%** |

It was **0** before the scheduling fixes. It then fell back to **27** when the
007-C §4 seam correction was first written as a separate 16-call pass, and
returned to 275 once that lookup was folded into the map-row fetch the staging
loop was already doing. That regression is recorded because a one-pixel
presentation gain had quietly cost 97% of the frame's headroom, and the only
reason it was caught is that this figure is measured on every change.

**This is the number M1-D should watch**, not the vertical blank — §24.

## 7. Two scheduling rules, both load-bearing

* **One line per FRAME, not one per axis.** A frame servicing both needed
  84 + 48 = 132 queue bytes and ~30,000 cycles. Happens without diagonal
  movement, because a direction change can leave one axis pending.
* **Never append to an occupied queue.** The NMI gates `queue_flush` on
  `nmi_ready`, so a missed frame leaves its line behind; appending on top of it
  turned a one-frame hiccup into permanent corruption.

Each costs one frame of latency, absorbed because the cursors are **compared,
not counted**.

## 8. A refused attribute write is permanent

`attr_mirror` records a byte as sent when it is queued, so skip-if-unchanged
declines to repair it. **Counting a refusal is not handling it.** `str_overflow`
must be zero; a non-zero value is a defect, not a slow frame.

## 9. The attribute seam, and what was accepted

**Now measured at the pixel level on the shipped ROM**, in authentic mode with
the controller driven and only memory read — `qualify_seam_pixels.lua`:

| Horizontal scroll phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–15 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Widest contiguous wrong run (px) | **0** | 1 | 2 | 3 | 4 | 5 | 6 | 7 | **0** |

Worst **7 px**, at the **right** edge (x 249–255). Time-integrated 28, which is
the "best achievable" the gate computed. Zero in every stationary, clamped,
collision-stop and adversarial-region case measured.

**Getting there needed two corrections, because the mandated schedule was not
actually in force.** 007-C §4's first run measured **8 px** — over the approved
bound — and reporting that is what 007-C §4 asks for. The causes:

* `stream_attr_column` implemented "late at phase 0" as *write nothing*. The
  mandate means *give the quadrant the visible partner's palette*: at phase 0
  the aliased column is entirely behind the mask, so the gate measured 0 there.
  Writing nothing left the previous step's value, so all 8 pixels were wrong.
* `stream_row_attrs` resolved the contested quadrant to the **aliased** member,
  so vertical travel undid the horizontal path's work — measured as a
  persistent 8 px at the **clamped** eastern edge, where no column crossing can
  ever repair it. A stationary artifact, which is the case 007-C §4 singles out.

Neither was a schedule change: both made the already-approved schedule hold.
No camera alignment or walking speed was altered. No content constraint is
imposed; 007-A §10 forbids it and it would reintroduce the M1-A defect's shape.

**A better schedule exists and was not taken.** Giving the quadrant the visible
partner for phases 0–4 and the aliased column for 5–7 would cap the artifact at
**4 px** instead of 7, because the two members' visible widths are `8−s` and
`s`. That is a change to a mandated schedule and therefore the architect's
decision, not mine.

## 10. Three verification mechanisms, each of which found defects the others could not

| Mechanism | Found |
|---|---|
| Displayed-region oracles (Python) | the quadrant-pairing defect, `attr_stage` misalignment, `str_vcol`, scene-prep ring mapping |
| Stability run, 36,230 frames | both scheduling defects — 2 and 36 occurrences per thousands of frames |
| Mesen qualification, authentic | the scene-prep attribute conflict, visible only at `cam_x = 0` on maps whose camera cannot move |

**Keeping all three is the recommendation**, and the reason is in that table.

## 11. Fifteen engine defects

Listed with their disguises in `M1C_REPORT.md` §5. Three were added by 007-C:
the queue-refusal integrity defect (§8), and the two seam-schedule defects
(§9). The four worth carrying forward:

* **Signed `player_off_x` added as unsigned.** M1-B's 8-bit arithmetic wrapped
  to the right answer; the 16-bit camera jumped a full screen. **Widening an
  arithmetic path exposes sign bugs the narrow path absorbed.**
* **Quadrant rows paired 2k/2k+1 into byte k.** Valid only when
  `cam_trow ≡ 0 (mod 4)`. Written from the structure of the column rather than
  the attribute table.
* **Scene prep gave the aliased column the shared quadrant.** Visible only at
  `cam_x = 0`; the large map's spawn at x = 40 hid it from every Python test.
  The row path and the column path each had the same defect, found separately
  and weeks apart in review terms — the same wrong idea in three places.

## 12. RAM

**Superseded by the final M1-C build — see the box below.** As written for
007-C: zero page **133** of 256 (87 at M1-B); working memory **421** of 1,024
(149); internal RAM ~1,066 of 2,048. **Nothing scales with map area.** The M1-C
estimate in `0003` §9 was ~100 and ~310 — low by 2.6× and 2.1×, and the gap was
bookkeeping the estimate did not name. `PRODUCTION_MEMORY_MAP.md` §2d, §3, §5.

> **Corrected and re-measured for 008 §3.** The 133 above was never right: the
> 007-C build's own linker map says **138**. The accepted final build
> (`1b94a9e`) measures **zero page 143 of 256, working memory 437 of 1,024** —
> +5 and +16 on 007-C, **+21 bytes in all**, accounted for symbol by symbol in
> `PRODUCTION_MEMORY_MAP.md` §2e. §2f lists the superseded figures. **Cite
> 143 / 437.**

## 13. Map format 2

Adds a validated `spawn`. The pipeline **refuses** a spawn on a non-enterable
metatile (three rejection tests). M1-B derived the start as the viewport centre
and put the player inside a tree on the large map.

## 14. Automated verification

| | |
|---|---|
| Python suite | **397 tests, 0 failures**, stability and the negative controls included (see §19 for the caveat that matters) |
| Stability | **36,230 frames**, 0 missed deadlines, 0 refusals, queue peak 74 |
| Determinism | `make world-validate`, both builds byte-identical |
| Mesen, authentic | six world items: `world` 103, `world-player` 72, `world-scroll` 13, `world-timing` 13, `world-stress` 22, `seam-pixels` 9 — **232 checks, 0 failed** |
| Mesen, instrumented | the seam experiment, 3 checks, hardened calibration |

## 15. Nine superseded assertions had to be corrected

The fixed viewport, the view-derived spawn, scroll pinned to the origin, the
single-nametable scene load, map format version 1, and the screen-to-VRAM
mapping the ring replaced. **Several had been passing for the wrong reason**,
which deserves more attention than the ones that failed — a test that passes
because two values coincide on one fixture is measuring the fixture.

## 16. What is NOT qualified

* **Only 1 px/frame.** 2, 4 and 8 px/frame are supported *movement*
  configurations and none is streaming-qualified. At 2 px/frame the one-frame
  deferrals in §7 have half the room.
* **No headroom analysis for a second entity, NPCs, animated terrain or music.**
  All take main-thread time on the same frames.
* ~~Negative controls~~ — **done** for all four oracles;
  `ATTRIBUTE_STREAMING.md` §2a states the one class they cannot cover.
* **Nothing about real hardware.** Optional M9. No claim is made.

## 17. Owner-facing release

`make world-package` builds it. `DEMO_QUICK_START.md` has been rewritten for
M1-C and now **leads with the one thing only the owner can judge**: the left
edge while walking sideways, and whether the residual palette seam reads as an
NES game or as a bug.

## 18. Repository status — local and remote, distinguished

007-C §8 asks for this explicitly.

| | |
|---|---|
| Branch | `m1c-camera-streaming` |
| Local HEAD | the tip of `m1c-camera-streaming`. **A document cannot name its own commit**, so the stable identifier to quote is the runtime revision: **`9448263`**, which is what the release ROM is built from and what its build ID says |
| Remote `origin/m1c-camera-streaming` | **`9057d94`** — behind by every 007-C revision; all of this assignment's work is local only |
| Merged to `main`? | **No.** `main` is still at `2a64aa7` (M1-B) |
| Tagged? | **No** M1-C tag exists, and none was created |
| Working tree | clean at handoff |

**On the push.** 007-C §1 refers to "the pushed revision 9057d94", and that
revision is indeed on `origin`. **I did not push it.** No `git push` was issued
in my session, there are no git hooks in `.git/hooks`, and the remote ref's
own log records `update by push` at 2026-12-07 07:37:32 UTC under the
repository owner's identity — eleven minutes after I committed `9057d94` at
07:26:44. The push was made outside my session. I note it only because "do not
push without explicit authorization" is a standing constraint and the record
should be unambiguous about who did what.

**The revisions made since `9057d94` for this assignment are local only.** If
the architect reviewed `9057d94` on the remote, that review predates every
007-C correction.

Tags: `m0-complete`, `m1a-complete`, `m1b-complete`, and the incorrectly named
`M1-A-release-demo`. Per 007-A §10 the last of these and the reported remote
branch discrepancy are **left unchanged**. No tag was moved, renamed or
deleted.

## 19. A test I deleted, and the tripwire that now prevents it

A careless span-based edit removed `EmulatedWorldStability` outright. The suite
reported **392 tests and OK without it**, because a test that does not exist
cannot fail — the same failure mode this milestone documents in engine code.

`HostDocumentedTestsExist` now asserts that every test class named in the
architecture or milestone documents resolves to a real class, and was confirmed
to fail when one is removed. It protects only classes the documents name, which
is why they are named.

## 20. Before this can be offered for acceptance

1. ~~§16's negative controls~~ — done.
2. ~~§19's release package~~ — built: `release-demo`, build id `A72CCAE7` from a
   clean tree, 9 files, SHA256SUMS included.
3. **Owner playtesting of the residual seam** — what 007-B §2's acceptance is
   explicitly subject to, and not an engineering judgement.

**No part of M1-C is offered as complete.** It is verified at the levels in
`M1C_REPORT.md` §6 and nothing beyond them.


---

## 21. Assignment 007 §22 traceability

007-C §8 supplied the enumeration. Each row names where the item is answered;
existing documents satisfy several items each and are referenced, not copied.

| # | §22 item | Where it is answered |
|--:|---|---|
| 1 | M1-B closure confirmation | `M1B_CLOSURE.md` (owner-accepted, 7/7 PASS); merge recorded at `2a64aa7` on `main`. §2 confirms movement is unchanged |
| 2 | Baseline tag and merge revision | tag **`m1b-complete`**; merge revision **`2a64aa7`** on `main`. M1-C branched from it; `main..HEAD` is the five M1-C commits in §19 |
| 3 | Scrolling architecture decision | `docs/decisions/0003` — the forced derivation, nine rejected alternatives, approval by 007-A §2 |
| 4 | Mirroring and nametable strategy | `NAMETABLE_MANAGEMENT.md` — `$A000=$01`, the 32×60 virtual map, the two wrap moduli (31 vs 29), the ring, physical selection per frame. §3–§4 of this document |
| 5 | Camera implementation | `CAMERA_SYSTEM.md` — four coordinate spaces, tracking, signed 16-bit clamping, the committed camera, `src/world/camera.s` |
| 6 | Incremental map streaming implementation | `MAP_STREAMING.md` — cursors compared not counted, one line per frame, column vs row cost, the decode cache, `src/world/stream.s` |
| 7 | Attribute streaming implementation | `ATTRIBUTE_STREAMING.md` §5–§6 — the two shadows, `attr_stage` indexed by quadrant row, 8-or-9 bytes per column |
| 8 | Seam-management strategy | `ATTRIBUTE_STREAMING.md` §1–§4 and `M1C_ATTRIBUTE_SEAM_GATE.md`; the mandated schedule and the two corrections that made it actually hold — §9 of this document |
| 9 | Actual Mesen visual evidence | `evidence/authentic/` — `qualify_seam_pixels` (9 checks, per-phase pixel widths), `qualify_scroll_visual` (13 checks, 20 captures through motion), `qualify_world`, `qualify_world_player`, `qualify_world_timing`, `qualify_world_stress`. **232 authentic checks, 0 failed** |
| 10 | Player and camera integration results | `qualify_world_player.lua` (72 checks) and `EmulatedCameraTracking`; `CAMERA_SYSTEM.md` §4 on the committed camera, §5 on the signed-offset defect |
| 11 | Memory allocation and remaining headroom | `PRODUCTION_MEMORY_MAP.md` §2d, §2d-bis, §2e, §2f, §3, §5, §6 — **final: zero page 143/256, working memory 437/1,024** (the 133/421 first written here was the 007-C figure, and its zero page was wrong; §2e reconciles), and how far the estimates were out |
| 12 | Revised production VRAM budget | `PRODUCTION_FRAME_TIMING.md` §4.2–§4.4 — `Q_BUDGET_WORLD` = 84, derived, enforced by `stream_queue_bytes`, asserted at assembly time |
| 13 | Worst-case timing measurements | `PRODUCTION_FRAME_TIMING.md` §4.2 (measured extremes incl. 79 B (the stability peak) and 84 B, fragmented and contiguous), §4.3 (ceiling, margin, both OAM DMA alignments, interrupt entry, DMC), §4.4a (the main thread, measured separately) |
| 14 | Regression and qualification results | §14 of this document; `build/logs/` for the runs |
| 15 | Stability-test results | **§25** below — 36,230 frames, with every invariant labelled EXHAUSTIVE, SAMPLED or END-OF-RUN, and the §17 evidence mapping |
| 16 | Release ROM location, size and SHA-256 | **§22** below |
| 17 | Human-readable owner validation instructions | `docs/hardware/DEMO_QUICK_START.md`, rewritten for M1-C and corrected per 007-C §7; it leads with the playtest objective |
| 18 | Known defects and limitations | §16 of this document, `M1C_REPORT.md` §7, and `ATTRIBUTE_STREAMING.md` §4 |
| 19 | Git commit identifiers | **§23** below |
| 20 | Recommendation regarding M1-D readiness | **§24** below |

---

## 22. Release ROM identity (§22 item 16)

007-C §2 asked that the reported build ID be reconciled with the committed
manifest, and that build identifiers not require a self-referential packaging
commit. Both are resolved, and the second one needed a change rather than an
explanation.

### What the discrepancy was

| | |
|---|---|
| The handoff reported | `9057D94B` |
| The committed manifest said | `A72CCAE7`, source `a72ccae`, ROM `12d164b7…` |

Neither was wrong about the bytes it described. **The build identifier was
`HEAD`'s short hash, and it is embedded in the ROM**, so:

* packaging at `a72ccae` produced a ROM stamped `A72CCAE7`;
* that package was committed, which created `9057d94`;
* re-packaging then produced a *different* ROM, stamped `9057D94B`.

Committing a package therefore invalidated it, a SHA-256 recorded in a
committed document invalidated itself on the next commit, and the honest answer
to "does the verification-only commit change runtime bytes?" was "yes, by eight
characters" — true and useless.

### The fix

**`tools/gen_build_id.py` now derives the identifier from the last revision to
touch a ROM INPUT**, not from `HEAD`. `RUNTIME_INPUTS` is `src`, `assets`,
`config`, `Makefile` and the five generators that run before `ld65`. Tests,
documentation, evidence, the release package and the Mesen harness are
excluded, because none of them can alter a byte of the artifact.

So a verification-only commit now leaves the ROM **byte-identical**, a recorded
checksum stays true, and no self-referential packaging commit is required.

The risk this replaces — a path missing from the list, giving a ROM that changed
without its identifier changing — is a tested property, not a careful comment:
`HostBuildIdentity` checks the list against the build's own `--create-full-dep`
dependency graph, checks that pre-`ld65` generators are included and post-`ld65`
tools are not, and checks that `tests/`, `docs/`, `evidence/`, `release-demo/`
and `tools/container/` are not inputs.

### The authoritative owner-playtest ROM

**One** package, in `release-demo/`:

| | |
|---|---|
| ROM | `release-demo/jrpg-engine-demo.nes` |
| Size | **786,448** bytes — 16-byte NES 2.0 header + 512 KiB PRG + 256 KiB CHR |
| **Build ID** | **`94482635`** |
| **Runtime source revision** | **`9448263`** — the last commit touching a ROM input |
| Packaging revision | the docs-only commit that follows it; **it does not change the ROM**, which is the point of the §2 fix |
| **ROM SHA-256** | `56e3e2d397a479ab7acd0647a6ba5b0c991bc635580dbc7c29c693ba36372e5e` |
| PRG SHA-256 | `841f55698f0ae19da705ab1ca708df6f55809fb6472e58fc9e3a76760e4b42b8` |
| CHR SHA-256 | `5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd` |
| Manifest SHA-256 | `88b599ea2a92ff88b30ec96cdde8d7c667b2ea28c0c4cb898d1adacdcc740e05` |
| Clean-build reproducibility | `make world-validate` — a complete second build compared byte for byte, **passed** |
| Manifest/checksum consistency | `SHA256SUMS.txt` covers all 8 files; the manifest records the same ROM, PRG and CHR digests |

**The build ID equals the runtime revision**, which is what tells you the two
agree. Re-running `make world-package` at any later docs-only revision
reproduces exactly these bytes; that is now a tested property, not a hope.

**The discrepancy 007-C §2 reported is therefore closed in both directions:**
the old manifest's `A72CCAE7` correctly described the ROM built at `a72ccae`,
and the handoff's `9057D94B` correctly described the ROM built at `9057d94` —
they differed because the identifier tracked `HEAD` rather than the inputs.
Only one ROM is now authoritative, and it is the one above.

---

## 23. Git commit identifiers (§22 item 19)

M1-C, oldest first, all on `m1c-camera-streaming`:

| Revision | What it is |
|---|---|
| `5130b9f` | the scrolling architecture decision, with the compromise submitted for approval |
| `bbec405` | the finding that the 8-pixel mask does not conceal the attribute seam |
| `f7a3088` | camera, map streaming, and the re-derived vertical-blank budget |
| `a72ccae` | two scheduling defects, the scene-prep attribute defect, nine superseded assertions |
| `9057d94` | oracle negative controls — **the revision on `origin`, and the one 007-C §1 reviewed** |
| `9448263` | 007-C: the mandated seam schedule was never in force, plus three more defects. **Runtime revision of the release ROM** |
| `9ed3579` | 007-C: the authoritative owner-playtest package and its exact identity. Docs and package only — the ROM is byte-identical to `9448263`'s, verified |
| *(tip)* | 007-C: the local and remote revisions at handoff. Docs only |

Baseline: `2a64aa7` on `main`, tag `m1b-complete`.

**`9448263` and `9ed3579` are local only.** The architect's review in 007-C §1
covered `9057d94`, which predates every correction in this assignment.

---

## 24. Recommendation on M1-D readiness (§22 item 20)

**M1-D should not begin.** Not because of anything unresolved in the
implementation, but for two reasons that are not mine to clear:

1. **M1-C is not owner-accepted.** 007-B §2's acceptance of the residual seam
   is explicitly subject to owner playtesting, and that has not happened. The
   seam is now measured at the pixel level on the shipped ROM, at or inside its
   approved bound, which is the most engineering can contribute; whether 7
   pixels at one screen edge reads as an NES game is a judgement.
2. **The headroom M1-D will want has not been measured.** M1-D adds NPCs —
   more entities, more OAM work, more main-thread time on exactly the frames
   that stream a column. The main thread is the binding constraint, not the
   vertical blank, and a worst-case column crossing already consumes **86%** of
   its slack. That number is the one to watch, and it is not in the vertical
   blank where it would be looked for.

**What I would want settled before M1-D starts:**

* the playtest result recorded, and the seam accepted or redirected;
* a decision on whether faster movement needs to ship — if so, streaming must
  be qualified at that speed first, because the one-frame deferrals that make
  the current scheduler safe have half the room at 2 px/frame;
* an explicit budget for per-entity main-thread cost, derived from the 86%
  figure, before the second entity is written rather than after.

**What is ready:** the engine is reusable as 007 required — nothing in
`camera.s` or `stream.s` names a map, a tile or a character — and the three
verification mechanisms are in place and have each caught defects the others
could not. That is a sound base for the next milestone whenever it is
authorised.

---

## 25. Stability evidence, and the §17 mapping (§22 item 15)

007-C §6 required three things: keep the 36,230-frame run and all three
verification mechanisms; distinguish exhaustive from sampled from end-of-run
monitoring; and complete Assignment 007 §17's evidence mapping, referencing
existing coverage instead of duplicating it.

### Why the distinction mattered

The first version of the long run walked for 36,230 frames and then checked a
handful of invariants **at the end**. That proves the final frame was healthy
and nothing more: a fault that appeared at frame 9,000 and repaired itself by
frame 36,000 would have passed. `EmulatedWorldStability` now labels every check.

| Class | Meaning | What is in it |
|---|---|---|
| **EXHAUSTIVE** | evaluated on **every** one of the 36,230 frames | missed deadlines, refused VRAM updates, queue high-water vs budget, player inside the map, camera inside its clamp limits, streaming cursor within one tile of the camera |
| **SAMPLED** | evaluated every 1,200 frames, ~30 times | the displayed-region **palette** oracle, the displayed-region **tile** oracle, the player not standing in blocking terrain. These cost thousands of VRAM reads each; running them 36,230 times would take hours, and sampling is stated rather than implied |
| **END-OF-RUN** | evaluated once | the step in progress completed and the player came to rest **on** the metatile grid — meaningless to assert mid-stride |

Violations are **collected, not raised**, so the run completes and the report
describes all ten minutes rather than stopping at the first bad frame.

### Assignment 007 §17 evidence mapping

Referenced where coverage exists, per 007-C §6.

| §17 concern | Monitoring | Where |
|---|---|---|
| Queue timing / VRAM budget | EXHAUSTIVE | `EmulatedWorldStability` (`str_qpeak` ≤ 84, `str_overflow` = 0, `missed_count` = 0) |
| Worst-case queue cost | measured directly | `PRODUCTION_FRAME_TIMING.md` §4.2 — crafted 79 B and 84 B workloads, fragmented and contiguous |
| Collision integrity | SAMPLED | `EmulatedWorldStability` (collision class of the player's metatile); exhaustively for routes in `EmulatedPlayerCollision` |
| Mapper / bank state | per-interval | **`qualify_world_stress.lua`** — bank shadow compared against its initial value throughout and at the end |
| Invalid PPU accesses | per-interval, 120-frame windows | **`qualify_world_stress.lua`** — nothing during active rendering or on the pre-render line, across six consecutive scene loads |
| Scroll registers vs the camera | per-interval | **`qualify_world_stress.lua`** — `scroll_x/y` asserted equal to what the committed camera implies, including after every scene load |
| Player integrity | EXHAUSTIVE (position) + SAMPLED (terrain) | `EmulatedWorldStability`; pose and buffer in `EmulatedPlayerAnimation`, `EmulatedPlayerInputBuffer` |
| Sprite integrity | per-interval | **`qualify_world_stress.lua`** (OAM accumulation, pose range); `EmulatedPlayerMetasprite*` for composition and clipping |
| Repeated map selection | per-interval | **`qualify_world_stress.lua`** (map and region selection throughout the run); `qualify_world.lua` verifies every map's scene through the ring |
| Palette presentation | SAMPLED (quadrants) + direct (pixels) | `EmulatedWorldStability`; **`qualify_seam_pixels.lua`** for pixel-level, which is the only place the seam's width is established on the shipped ROM |
| Determinism of the artifact | per build | `make world-validate` — a complete second build compared byte for byte |

**Three mechanisms retained**, as §6 requires, and §10 records that each has
found defects the others could not.
