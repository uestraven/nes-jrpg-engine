# M1-C — closure record

**Status: FULLY ACCEPTED.** Technical and owner acceptance both granted by
Engineering Assignment 008 §1.

**Closed:** 2026-12-07
**Baseline tag:** `m1c-complete` (annotated)
**Closure revision:** `9161f6c` — see §3
**Successor branch:** `m1d-entity-qualification`

M1-C is closed. This authorises **M1-D.0 only** — entity resource and
performance qualification, Assignment 008 §6–§14. It does not authorise
M1-D.1, map transitions, NPC implementation, or any later milestone, and
Assignment 008 §15 sets an architecture review gate that must be passed first.

---

## 1. Owner acceptance — recorded verbatim

Assignment 008 §1, *Final M1-C Owner Acceptance*:

> The project owner has approved the optimized M1-C release.

The targeted validation the owner performed on the replacement release, as
recorded in that section:

| Requirement | Result |
|---|---|
| Rightward palette flashing is reduced and acceptable | **PASS** |
| Leftward scrolling artifacts are acceptable | **PASS** |
| Alternating edge artifacts are not distracting | **PASS** |
| No new graphical or gameplay regressions | **PASS** |

> Additional observations: None.
>
> All preceding owner validation results remain accepted.
>
> M1-C technical and owner acceptance are granted.

**What this acceptance is, precisely.** Four named checks, performed by the
owner on the ROM identified in §2, against the alternating 4-pixel seam. It is
unconditional. It is also the *second* owner validation of M1-C, and the first
is not superseded by it — §1 says "all preceding owner validation results
remain accepted".

### 1a. The preceding owner validation — Assignment 007-D §1

Performed on the earlier release (build `94482635`, revision `9448263`, ROM
SHA-256 prefix `56e3e2d3`), twelve items:

| Validation item | Result |
|---|---|
| ROM boots and all five environments load | PASS |
| Horizontal scrolling in both directions | PASS |
| Vertical scrolling in both directions | PASS |
| Natural camera tracking | PASS |
| Camera boundary clamping | PASS |
| Stopping and direction reversal | PASS |
| Collision during scrolling | PASS |
| Walking speed and animation | PASS |
| Permanent 8-pixel background border | PASS |
| Residual horizontal palette seam | **OPTIMIZATION REQUESTED** |
| Stationary presentation | PASS |
| General graphical and gameplay stability | PASS |

> Eleven of twelve owner validation requirements are accepted.

The owner's observation was specific — *"flashing colors at the screen edge
when scrolling rightward … a red flash immediately before an upcoming red
object scrolls into view"* — and the architect recorded it as consistent with
the qualified seam rather than as a new defect. The owner then **explicitly
accepted the permanent 8-pixel background mask** and authorised the four-pixel
optimization, which 007-D..F delivered and §1 above accepts.

So M1-C's acceptance has two layers: twelve functional items validated on the
earlier build, and four seam-specific items validated on the optimized one.
Both are owner validation of gameplay in the reference emulator. Neither is
evidence about real hardware — §6.6.

**Independent repository confirmation**, Assignment 008 §2: the architect
inspected pushed revision `9161f6c` — the release manifest, the checksum list,
`M1C_SEAM_OPTIMIZATION.md` and the authentic Mesen seam qualification output —
and confirmed the release identity matches the owner-validated build. The
architect states plainly that they **did not independently rebuild the ROM or
rerun the test suites**. That limit is part of the record: the build and the
test results are mine, verified by the mechanisms in §4, and confirmed by the
architect at the level of identity rather than of reproduction.

---

## 2. The accepted release

| | |
|---|---|
| ROM | `release-demo/jrpg-engine-demo.nes` |
| Size | **786,448** bytes |
| **Build ID** | **`1B94A9E3`** |
| **Runtime source revision** | **`1b94a9e`** |
| Packaging revision | **`9161f6c`** — docs and release files only; the ROM is byte-identical |
| **ROM SHA-256** | `56bb22b5a19616a8ea890ef1e8265e00c5a0b573a1e641a5c3ba3ed2ad60a420` |
| PRG SHA-256 | `aecb23909f619d15f0cf2cec6e2100925a450b31e2941de2d0251a426dd8388d` |
| CHR SHA-256 | `5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd` |
| Manifest SHA-256 | `cd2bb7486256c3a69ba22b4769004b29966c70c608fadca9390005db1812df5c` |

All four digests match Assignment 008 §1's record of the build the owner
validated.

**The build identifier is not self-referential.** It is the last revision to
touch a ROM input (`tools/gen_build_id.py` `RUNTIME_INPUTS`), so the packaging
commit that carries the release files leaves the ROM unchanged. 007-C §2
required this; `HostBuildIdentity` enforces it against the `ca65
--create-full-dep` include graph, so a new runtime source file cannot silently
fall outside the identity.

### Checksums — verified locally for this closure

`sha256sum -c release-demo/SHA256SUMS.txt`, run 2026-12-07 in this working
tree:

| File | Result |
|---|---|
| `jrpg-engine-demo.nes` | **OK** |
| `jrpg-engine-demo.prg` | **OK** |
| `jrpg-engine-demo.chr` | **OK** |
| `jrpg-engine-demo-manifest.json` | **OK** |
| `DEMO_QUICK_START.md` | **OK** |
| `EMULATOR_VALIDATION.md` | **OK** |
| `reference-emulator/contract.json` | **OK** |
| `reference-emulator/settings.json` | **OK** |

Eight of eight. The complete list is preserved in the repository at
`release-demo/SHA256SUMS.txt`.

---

## 3. Closure mechanics

| | |
|---|---|
| Accepted closure revision | `9161f6c0e1669b78ca712269243f5211766ed68b` |
| `main` before closure | `2a64aa7` — the M1-B merge record |
| Ancestry verified | `git merge-base --is-ancestor main 9161f6c` succeeded, so the move is a **fast-forward**: no merge commit, no rewritten history |
| `main` after closure | `9161f6c` |
| Tag | **`m1c-complete`**, annotated, at `9161f6c` |
| Existing tags | `m0-complete`, `m1a-complete`, `m1b-complete`, `M1-A-release-demo` — **unaltered** |
| Successor branch | `m1d-entity-qualification`, created from the closure revision |
| Pushed | **no.** Assignment 008 §3 withholds push authorization; `origin/m1c-camera-streaming` already carries `9161f6c` because the owner pushed it for the playtest |

This closure record and the documentation reconciliation of §5 are committed on
top of the closure revision, on `m1d-entity-qualification`. **The tag and
`main` point at `9161f6c`**, the revision the owner validated and the architect
inspected — not at this commit, which postdates both.

---

## 4. Preserved evidence

Assignment 008 §3 names eight items to preserve. Each is in the repository at
the location given, and the figure beside it is what that evidence records.

| # | Item | Where | Recorded result |
|--:|---|---|---|
| 1 | Accepted ROM and manifest | `release-demo/jrpg-engine-demo.nes`, `…-manifest.json` | digests in §2, re-verified |
| 2 | Complete release checksums | `release-demo/SHA256SUMS.txt` | 8 of 8 **OK**, §2 |
| 3 | 415-test regression baseline | `tests/`, run by `make test` | **415 tests, 0 failures** (`M1C_SEAM_OPTIMIZATION.md` F8). Re-collected for this closure: **415 tests collected, no load errors** |
| 4 | 248 authentic Mesen checks | `make mesen-qualify`, evidence under `build/evidence/authentic/` | `world` 103, `world-player` 72, `world-scroll` 13, `world-timing` 13, `world-seam` 25, `world-stress` 22 — **248 checks, 0 failed** |
| 5 | 36,230-frame stability qualification | `EmulatedWorldStability`, `tests/test_emulated_world.py` | 0 missed deadlines, 0 refused VRAM updates, queue peak **69** of 84, 451 direction changes, camera inside its limits, palette and tile oracles clean at all 30 samples |
| 6 | Eleven negative controls | `EmulatedOracleNegativeControls` (6), `EmulatedRendererInvariants` (5) | each demonstrated to fail on its matching corruption |
| 7 | Original 007-C comparison baseline | revision `9448263`, ROM `56e3e2d3` | the owner-tested build the optimization was measured against; `M1C_SEAM_OPTIMIZATION.md` F6, F7, F9 |
| 8 | Final optimization evidence | `M1C_SEAM_OPTIMIZATION.md`, `tools/container/harness/qualify_seam_pixels.lua` | seam **4 px maximum, 16 pixel-frames integrated**, matching `SEAM_TARGET` at all 16 phases in both directions |

**Item 3's re-collection is a collection count, not a re-run.** The 415 figure
and its zero failures come from the run recorded in `M1C_SEAM_OPTIMIZATION.md`
F8; for this closure I re-enumerated the suite to confirm the count still
stands and nothing has been lost from it, which is a weaker check and is
labelled as one. `CLAUDE.md` §5 forbids reporting a test as passed without
executing it, and `HostDocumentedTestsExist` exists because I twice deleted a
test class with a span edit and the suite reported a clean count without it.

**Monitoring classes**, per 007-C §6: the stability run is **EXHAUSTIVE** over
36,230 frames for deadlines, refusals and queue occupancy; **SAMPLED** at 30
points for the palette and tile oracles; and **END-OF-RUN** for the camera
limits and the aggregate counters. The distinction matters because a sampled
oracle cannot support a claim of continuous correctness, and one of this
assignment's defects — the stale re-ownership rewrite — was found only because
the exhaustive channel ran long enough to reach it.

### What each mechanism found that the others could not

Recorded because it is the argument for keeping all of them.

| Mechanism | Found |
|---|---|
| Python emulated oracles, long runs | the stale re-ownership rewrite — mid-screen, 9 of 20 samples, invisible to the seam oracle and not reached by a 1,400-frame walk |
| Authentic Mesen pixel oracle | that the phase-0 seam had returned to 8 px when the re-ownership gate was written too strictly |
| Baseline comparison against `9448263` | both regressions above, and the false tile defect I reported in the owner-tested build — my oracles had been reading the next frame's camera, not the displayed one |

---

## 5. Documentation reconciliation performed for this closure

Assignment 008 §3 asks that outdated architecture documentation and RAM
accounting be reconciled **without changing runtime code**. No file under
`src/` was touched. What changed:

| Document | Change |
|---|---|
| `PRODUCTION_MEMORY_MAP.md` §2e | final totals — zero page **143** of 256, working memory **437** of 1,024 — plus the reconciliation table and the symbol-by-symbol accounting |
| `PRODUCTION_MEMORY_MAP.md` §2f | **new**: every superseded intermediate measurement, so an old number found in an old report is recognisable as superseded rather than contradictory |
| `PRODUCTION_MEMORY_MAP.md` §3, §5, §6 | working-memory table gains `attr_stage_part`; free-space and comparison figures follow the final totals |
| `PRODUCTION_FRAME_TIMING.md` §4.3 | occupancy table rebuilt on the accepted build: **1,454 cycles, 64.0%** worst measured, 48-byte short-route peak, 69-byte long-run peak, with the 007-B and 007-C rows retained and marked superseded |
| `PRODUCTION_FRAME_TIMING.md` §4.4a, §4.4b | stability table gains an accepted-build column; the binding-constraint statement follows the corrected figure |
| `docs/decisions/0003` §5a | **new**: the final visibility-weighted ownership policy, in force, superseding 007-B §3's phase schedule |
| `ATTRIBUTE_STREAMING.md` | header states the accepted 4-pixel bound and marks §2, §3 and §3a as the superseded schedules they describe; the four places that presented 7 px as the boundary now say so |
| `M1C_SEAM_OPTIMIZATION.md` F6, F9 | the RAM-increase arithmetic corrected, with the measurement method recorded |
| `M1C_HANDOFF.md` §12 and the §22 table | the 133/421 figures marked superseded, pointing at the reconciliation |

### The RAM increase: +21, not +22

Assignment 008 §3 asks specifically that "the reported 22-byte RAM increase" be
reconciled against the final totals. It does not reconcile, because **both
numbers in that comparison were wrong**.

Method: the accepted 007-C revision `9448263` was rebuilt in a detached
worktree and its `ld65` map read directly, then diffed against the final
`1b94a9e` map.

| | 007-C accepted (`9448263`) | Final (`1b94a9e`) | Δ |
|---|--:|--:|--:|
| Zero page | `$0000-$0089` = **138** | `$0000-$008E` = **143** | **+5** |
| Working memory | `$0400-$05A4` = **421** | `$0400-$05B4` = **437** | **+16** |
| | | | **+21** |

The symbol diff accounts for every byte: six new RAM symbols, none removed —
`attr_stage_part` (16 B) plus `str_ownnow`, `str_staged`, `str_stagedali`,
`str_switched`, `str_usepart` (1 B each). 16 + 5 = 21.

Two errors produced the "+22":

* I reported the increase from my own running tally of flags rather than from
  the map, and the tally drifted — the reports say +22, +24, +25 and +26 in
  different places.
* `PRODUCTION_MEMORY_MAP.md` recorded the 007-C zero page as **133** when that
  build measures **138**, so every delta computed against it was wrong by 5
  before any tally error.

**Cite 143 / 437 and +21.** The derivation is in `PRODUCTION_MEMORY_MAP.md`
§2e and the superseded figures are listed in §2f. The lesson is the narrow one:
a quantity the linker reports exactly should be read from the linker, every
time it is quoted.

---

## 6. Accepted limitations

Assignment 008 §3 names six. Each is accepted, documented and **not** to be
re-opened — §3 also says *"Do not reopen the seam optimization."*

### 6.1 A permanent eight-pixel background mask

The leftmost 8 pixels of the background are permanently masked. Approved by
007-D §1. It is not a workaround for a defect but the standard NES technique
for hiding the column that enters while the scroll is mid-step; the
alternative is a visibly corrupt column at the left edge. It costs 8 of 256
horizontal pixels and the sprite layer is unaffected.

### 6.2 A four-pixel maximum residual palette seam, under qualified conditions

The contested attribute quadrant serves two physical columns, and they are
visible for `s` and `8 − s` pixels. Whichever is favoured, the other is wrong
by `min(s, 8 − s)` — **peaking at 4**. The accepted policy favours the wider,
so the measured bound is 4 px and the integrated cost 16 pixel-frames per
16-phase cycle. Both are the arithmetic minimum of this choice.

**"Qualified conditions" means:** horizontal scrolling at 1 px/frame, in the
five committed environments, on the maps in `assets/`, measured by the
authentic-mode pixel oracle at all 16 phases in both directions. Going below
4 px requires different hardware or a different mirroring architecture — not a
better schedule.

### 6.3 The seam location alternates

Within each 8-pixel step the artifact moves between the left edge (x 8–15−s)
and the right edge (x 256−s–255) as ownership changes. That is a direct
consequence of favouring the wider partner, not a defect, and the owner
validated it as "not distracting" (§1).

### 6.4 The bounded seam may persist at certain stopped camera phases

A camera stopped mid-step keeps the artifact belonging to the phase it stopped
on, up to 4 px, indefinitely. Eight of sixteen phases are clean (`s = 0` and
every odd coarse X); the other eight hold 1–4 px. It is reported rather than
described as transient.

### 6.5 Only 1 px/frame scrolling is streaming-qualified

The default set by Assignment 006-A after playtesting. Faster scrolling is
arithmetically plausible — a 2 px/frame crossing still fits the 84-byte queue
budget — but **no faster rate has been qualified**, and `MAP_STREAMING.md` §5
forbids claiming otherwise. At 1 px/frame there are eight frames between
crossings, which is what lets a column cost one frame of latency without
consequence.

### 6.6 No physical hardware qualification

Nothing in M1-C has run on a real console. Every result is from the Python
verification emulator or from pinned Mesen 2.1.1. Physical validation remains
**optional M9**, and `docs/hardware/PHYSICAL_VALIDATION.md` is an unexecuted
protocol. No claim here may be promoted to "verified on hardware".

### 6.7 Two further limitations, not in §3's list but part of the record

* **No headroom analysis for a second entity, NPCs, animated terrain or
  music.** This is precisely what M1-D.0 exists to establish, and §6 of
  Assignment 008 says why: the worst row-streaming frame already consumes
  about 87% of the measured idle slack, so average utilisation cannot support
  a claim about future workloads.
* **The worst row frame regressed by one percentage point** against the
  accepted baseline, 86% → 87% of idle slack, while every other measure
  improved. Disclosed in `M1C_SEAM_OPTIMIZATION.md` F9 and accepted with the
  release.

---

## 7. What M1-C established, and what it did not

| Claim | Class |
|---|---|
| The ROM is well formed, deterministic and matches its manifest | **host-verified** |
| Streaming sustains 1 px/frame in four directions with 0 missed deadlines and 0 refused VRAM updates over 36,230 frames | **emulation-verified**, Python model |
| The residual palette seam is ≤ 4 px at all 16 phases in both directions | **emulation-verified**, authentic Mesen 2.1.1, pixel-exact against an independently computed viewport |
| The worst vblank-critical line costs 1,454 cycles, 64.0% of the vertical blank | **measured**, Python model, entry-to-last-PPU-write plus worst-case interrupt entry |
| A 69-byte line's cycle cost on the accepted build | **not measured.** Bounded above by the 84-byte row at 89.4%; do not interpolate — cost depends on shape as well as length |
| The engine behaves correctly on a real NES | **no evidence.** Optional M9 |
| Any scroll rate above 1 px/frame | **not qualified** |
| Capacity for NPCs or any additional system | **not established.** M1-D.0 |

---

## 8. Open items carried into M1-D

* The six M1-C prerequisites recorded in `docs/decisions/0004` are now all
  implemented and qualified; the decision record is closed with M1-C.
* `Q_BUDGET_WORLD` stays at **84**, re-derived by measurement for M1-C
  (`PRODUCTION_FRAME_TIMING.md` §4). Assignment 008 §10 requires it preserved
  through the entity benchmarks.
* `Q_BUDGET_BYTES` for the diagnostic ROM stays at **96**, which remains a
  decision taken by silence: it was derived against a vertical blank with
  nothing in it. The diagnostic ROM does not run OAM DMA every frame, so it is
  not unsafe — but it is not re-derived either.
* The main thread's frame, not the vertical blank, is the binding constraint —
  87% of idle slack on the worst row frame. Every M1-D.0 measurement must be
  taken against that, and §6 forbids equating spare-loop percentages with
  total frame utilisation.
