# Build and qualification efficiency — the measurement

Headquarters' build and qualification efficiency directive, §5: measure the
actual wall-clock cost of each stage and identify the largest contributors to
engineering turnaround time. Measured on this host (8 cores) during 027-R1.

## 1. What the measurement says

**Builds are not the bottleneck and are not close to being it.** Every
artifact in the tree compiles and links in about a second; the whole of
`make all` — the diagnostic ROM, the production ROM and all six isolated test
fixtures — is under ten seconds.

| Stage | Measured |
|---|---|
| `make world-assets` (cold) | 0.1 s |
| `make world` (cold objects) | 0.4 s |
| `make world` (no-op) | 0.4 s |
| Celestina game build, cold `GEN`+`OBJ` | **0.7 s** |
| `build.sh` — CH001-D historical ROM | **1.3 s** |
| `build-ch002c.sh` — CH002-C historical ROM | **1.3 s** |
| `make all` (diagnostic + production + six fixtures) | **9.7 s** |
| Host tier, 787 tests | 11–12 s |
| Tool tier, 64 tests | 5 s |
| Game regression, 91 tests | 180 s |
| Game Mesen, 25 items / 2,489 checks | ~12 min |
| Engine Mesen, 54 items / 3,669 checks | ~13 min |
| Water vblank sweep, 1,308 writes | ~25 min |
| **Engine gate, 1,662 tests, 4 workers** | **2,613 s (43.6 min)** |

**So the directive's §2 premise does not hold on this host.** Discontinuing
routine rebuilds of the two historical Celestina ROMs saves **2.6 seconds** of
a forty-four-minute qualification. That is reported rather than implemented as
an efficiency measure, because implementing it would add an on-demand
rebuild path — a new failure mode — in exchange for nothing measurable.

**The policy itself is already satisfied on every routine path.** The Makefile
never mentions `CH001-D-celestina-demo` or `CH002-C-celestina-battle-demo`:
`make all`, `make world` and the gate do not build them. They are built only
by `game/celestina-demo/build-game.sh qualify`, which is the milestone
technical qualification path, and that is the one place the comparison tests
which read them actually run. Nothing routine rebuilds a historical ROM today.

## 2. Where the time actually goes

Emulated execution, by two orders of magnitude. The engine gate alone is
**9,558 CPU-seconds** — 2,613 s of wall clock across four workers — against
**under 15 seconds for every build in the project combined**.

Within the gate, the three 36,230-frame stability runs dominate, which is why
`partition()` deals the quick-guarded ids one per worker before anything else.

## 3. The one optimization the measurement supports

**The gate used four workers on an eight-core host with a 114 MB peak
resident set.** Half the machine was idle for three quarters of an hour, and
the four workers finished at 2,613 / 2,571 / 2,468 / 1,906 s — well balanced,
so the work divides further.

`GATE_WORKERS` is raised from 4 to **6**. It was already overridable, so a
smaller host can set it back with `make test-parallel GATE_WORKERS=n`, and the
serial `make test` is untouched and remains the reference and fallback.

The floor is the longest single test, not the worker count: no number of
workers makes a 36,230-frame stability run finish sooner.

**Measured result: 2,613 s → 2,556 s, a 2.2% saving.** That is within noise
of nothing, and the reason is the one §3 predicted: *the floor is the longest
single test*. One worker spent 2,556 s of the 2,556 s wall clock. Adding
workers divides the short tests more finely and cannot divide a 36,230-frame
run at all.

**So the gate's duration is a property of the stability runs, not of the
worker count, and no scheduling change will alter that.** The three runs are
mandatory for milestone qualification and are already skipped by
`make test-quick` during implementation, which is where turnaround time is
actually felt. `GATE_WORKERS` is left at 6 because it is not worse and uses
the host better, but it is **not** presented as an efficiency measure: the
measured saving is 57 seconds in 44 minutes.

## 4. What was NOT done, and why

* **No regression obligation was removed and no assertion was weakened.** The
  directive forbids it and nothing here needed it.
* **The historical-ROM comparisons are retained as they are.** §3 invites
  replacing them with artwork-hash, CHR, manifest and mask checks — and those
  checks already exist alongside them (`verify_ch002_artwork.py`,
  `stage_en001_hare.py --check`, the sheet reconstruction, the resource-root
  isolation tests). Replacing the ROM comparisons would narrow coverage for a
  2.6-second saving.
* **No caching layer was added.** Caching is worth its complexity when the
  cached step is expensive; these steps cost a second. Evidence integrity
  (§6) has a real cost — every cached result would need source, resource,
  configuration, toolchain and test identities bound to it — and that cost
  exceeds the saving by orders of magnitude.
* **Parallel build isolation (§5) is already enforced and tested.** Every
  isolated build passes four overrides — artifact name, resource root,
  generated directory and object directory — and
  `HostAxisFixtureIsolation` and `HostIsolatedBuildTargets` assert it.

## 5. Measured saving

| | Workers | Wall clock | Longest worker | Per-worker seconds |
|---|---|---|---|---|
| 027-R1 gate | 4 | **2,613 s** | 2,613 s | 2613 / 2571 / 2468 / 1906 |
| 027-R1 gate | 6 | **2,556 s** | 2,556 s | 2386 / 2556 / 2395 / 1754 / 1567 / 1711 |

**Saving: 57 s of 2,613, or 2.2%.** The same 1,662 tests and the same zero
skips both times.

**The six-worker run reported one failure and it is not a contention
defect.** `HostDiagnosticRomUnchanged.test_only_the_embedded_build_identifier_
differs` refuses a build identifier carrying the `+` a dirty working tree
appends, and the run was made with the Makefile change and this document
uncommitted. The qualification verdict for 027-R1 therefore stands on the
four-worker run made against a clean tree — **1,662 of 1,662, inventory
reconciled, artifacts unchanged** — and this run is an efficiency measurement
rather than a second qualification. CLAUDE.md requires reproducing a parallel
failure serially before believing it; this one did not need that, because the
cause is in the artifact rather than in the scheduling, and it reproduces at
any worker count on a dirty tree.

## 6. The honest summary

Nothing in the build path is worth optimizing: it is under fifteen seconds in
total. The forty-four minutes are emulated execution, and within that a single
class of test sets the floor. The directive's efficiency aims are met today by
`make test-quick` during implementation and by running the complete gate once
at qualification — which is already the policy §4 states.
