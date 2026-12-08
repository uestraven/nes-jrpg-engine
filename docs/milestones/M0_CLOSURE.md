# M0 — closure record

**Status: CLOSED.** Accepted by the project owner, approved by the project
architect, and closed administratively under Engineering Assignment 005 §2.

**Closed:** 2026-12-06
**Baseline tag:** `m0-complete`
**Merge revision:** see §7

M0 is closed. **This does not make the whole project complete, and it does not
authorise M1-B.** M1-A is authorised separately by Assignment 005 §4.

---

## 1. Owner acceptance

The project owner completed all eleven validation checks of
`release/EMULATOR_VALIDATION.md` §9 against canonical diagnostic build
**9212EF68**.

| # | Check | Result |
|---|---|---|
| 1 | Installation | **PASS** |
| 2 | ROM boot | **PASS** |
| 3 | Visual presentation | **PASS** |
| 4 | Controller input | **PASS** |
| 5 | Graphics demonstration | **PASS** |
| 6 | Audio | **PASS** |
| 7 | PRG banking | **PASS** |
| 8 | CHR banking | **PASS** |
| 9 | Mirroring | **PASS** |
| 10 | Save persistence | **PASS** |
| 11 | Timing and stability | **PASS** |

**Owner feedback:** *"It feels flawless."*

**Defects reported: none.**

Two of these results are worth singling out, because no automated run in this
project could produce them:

* **Check 6, audio.** The engineering container's audio device was a dummy, so
  the audio diagnostic had only ever been verified to the extent of its
  register writes and its on-screen state. This is the first and only
  confirmation that the ROM actually sounds correct.
* **Check 10, save persistence.** Automated runs established this across twelve
  independent emulator processes by scripting. The owner's pass is the first
  time a human quit the emulator and reopened it, which is the version a player
  experiences.

The owner also implicitly validated the Windows or macOS installation path,
which the engineering agent had marked `[DOCUMENTED]` rather than `[VERIFIED]`
because no such machine was available. No corrections were reported, so those
instructions are now confirmed as working at least on the owner's platform.

---

## 2. Accepted baseline evidence

Every figure below was executed and observed. Nothing here is a projection.

| Evidence | Value |
|---|---|
| Host regression tests | **230 passing** |
| Qualification assertions | **820 passing** |
| Qualification items | **24, zero failed** |
| Continuous stress frames | **109,000** |
| Emulated stress duration | **30.23 minutes** |
| Missed frame deadlines | **0** |
| Invalid PPU accesses, sampled stress frames | **0** |
| Native persistence qualification | **12 independent emulator processes** |
| Release file checksums verified | **127 of 127** |
| Owner validation checks | **11 passing** |

Supporting detail: `docs/milestones/M0B_ASSIGNMENT_004_REPORT.md` is the
consolidated technical handoff. `docs/milestones/M0A_REPORT.md` and
`M0B_REPORT.md` are the earlier handoffs and are superseded in part.

---

## 3. Canonical release — locked

Confirmed against `release/m0-diagnostics-manifest.json` at closure.

| | Value | Confirmed |
|---|---|---|
| ROM | `m0-diagnostics.nes` | yes |
| Size | 786,448 bytes | yes |
| Build identifier | `9212EF68` | yes |
| Source revision | `9212ef68463ec90059e97a19fad6e2e8e024f84e` | yes |
| Packaging revision | `52654c6` | yes |
| SHA-256 | `9f0957334f334805e16ee209ba1ed94986c00c28e0219573bfcc5168c61f3e5c` | yes |

The manifest reports `working_tree_dirty: false`, so the build is reproducible
by anyone at that revision.

**This artifact is frozen.** It is the accepted M0 deliverable and must not be
regenerated or replaced by later work. M1-A introduces a *separate* production
ROM target precisely so that this one is left alone.

### Preserved qualification evidence

| Location | Contents |
|---|---|
| `evidence/` | committed source of truth: 14 native save files, 55 screenshots, 41 reports, `EVIDENCE_MANIFEST.json` |
| `release/evidence/` | the owner-facing copy, hashed in `release/SHA256SUMS.txt` |
| `release/reference-emulator/` | the pinned emulator contract and generated settings |

Evidence lives in a committed tree rather than under `build/`, so `make clean`
cannot destroy it. `tools/preserve_evidence.py` is what populates it and
verifies every copy by re-hashing it.

---

## 4. Assignments closed

| Assignment | Subject | Status |
|---|---|---|
| 001 | project foundation | **complete** |
| 002 | hardware contract and build system | **complete** |
| 003 | M0-A diagnostic ROM | **complete** |
| 004 | independent emulator qualification | **complete** |
| 004-R | session recovery and continuation | **complete** |
| 004-F | final qualification and handoff | **complete** |
| 004-G | final blocker resolution | **complete** |
| 004-H | release finalisation | **complete** |

---

## 5. Locked architecture

The accepted hardware contract carries forward **unchanged** into M1 and
beyond. Full statement: `docs/architecture/HARDWARE_CONTRACT.md`.

| | |
|---|---|
| Console | unmodified NTSC NES, native timing |
| CPU | Ricoh 2A03, documented supported 6502 instructions only |
| Mapper | standard MMC3 (mapper 4) |
| PRG ROM | 512 KiB |
| CHR ROM | 256 KiB |
| PRG NVRAM | 8 KiB, battery-backed |
| Internal CPU RAM | 2 KiB |
| Nametable RAM | 2 KiB |
| Resolution | 256 × 240 |
| Palette and sprites | original NES palette and sprite restrictions |
| Audio | native five-channel APU |
| Input | standard controller interface |
| ROM format | NES 2.0 |

**Reference emulator: Mesen 2.1.1**, pinned by archive SHA-256
`7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9`, with 23
settings pinned by `config/reference-emulator/contract.json`.

No emulator extension, overclocking, additional scanline, external gameplay
calculation or memory injection may become a runtime dependency. The
authentic-execution guard in the Mesen harness enforces the memory-injection
half of that mechanically; see `docs/architecture/REFERENCE_EMULATOR.md` §4.

---

## 6. Deferred to optional M9 — not reopening M0

These remain explicitly **unverified**, and are **not** M0 acceptance
requirements:

* original NES electrical behaviour;
* physical cartridge operation;
* physical battery-backed retention;
* CRT presentation;
* real-silicon timing, including the CPU/PPU alignment the reference emulator
  pins to one fixed value while real hardware varies.

The hardware procedures stay in the release package
(`QUICK_START.md`, `PHYSICAL_VALIDATION.md`, `RESULTS_TEMPLATE.md`) so these
questions *can* be answered if and when someone chooses to. **M0 is not
reopened because they remain deferred.**

---

## 7. Closure operations

| Step | Result |
|---|---|
| Repository state verified | clean tree on `m0b-assignment-004` |
| Owner results recorded | §1 |
| Closure report finalised | this document |
| Assignments 001–004 and continuations marked complete | §4 |
| Emulator and hardware architecture locked | §5 |
| Canonical release and evidence preserved | §3 |
| Fast-forward merge into local `main` | verified possible, then performed |
| Annotated tag | `m0-complete` |
| Working tree clean after closure | verified |
| M1-A development branch created | `m1a-world-engine` |

**Merge revision: `d8e8106`.** `main` was fast-forwarded from `095d2ae` to
`d8e8106`, advancing **16 commits with zero merge commits** and no history
rewrite. `git merge-base --is-ancestor` was checked first, so the
fast-forward was known to be possible rather than attempted and hoped for.

Note the distinction from the *packaging* revision `52654c6`, which is the
commit that contains `release/` and the one the canonical ROM's provenance
refers to (§3). `d8e8106` additionally carries this closure record and decision
record 0002, neither of which is in the release package.

**Nothing has been pushed.** No commit and no tag has left this machine, and no
push is authorised.

---

## 8. What M0 delivered

A controller-operated diagnostic ROM that exercises the approved hardware
target, together with the build system, the memory and banking contracts, and
the verification apparatus the engine is built on:

* a deterministic cc65 build producing a byte-identical 786,448-byte NES 2.0
  ROM, with the build identifier derived only from committed state;
* ten diagnostic screens covering PRG banking (64 banks × 2 windows), CHR
  banking (256 units × 4 window shapes), nametable mirroring, battery-backed
  save memory, the APU's five channels, controller input, frame timing with a
  vertical-blank instrument, and an integrated stress workload;
* a purpose-built verification emulator with host, tool and emulated test
  classes, 230 tests;
* independent qualification under Mesen 2.1.1 with authentic and instrumented
  execution kept mechanically apart, and a second opinion from jsnes;
* an owner-facing release package needing no compiler, no Docker and no test
  harness.

### Carried into M1 as known limitations

| | Limitation |
|---|---|
| 1 | Controller port 2 cannot be driven from Mesen's scripting interface; verified only in the project's own emulator |
| 2 | Audio verified by register writes and now by the owner's ears, not by automated signal analysis |
| 3 | Abnormal termination mid-save-write is untested; the write ordering in `save.s` was designed for it |
| 4 | DMC DMA cycle stealing is derived (~20 cycles of a 356-cycle margin), not measured |
| 5 | jsnes does not implement the MMC3's ignored low bit on 2 KiB CHR registers — an emulator inaccuracy, not a ROM defect |
| 6 | The save format is preliminary; the production format is later-milestone work |

---

## 9. Closing note

The diagnostic ROM's purpose was to make the hardware contract testable rather
than merely declared, and to make the project's claims checkable rather than
merely stated. The honesty rules in `CLAUDE.md` §9 — distinguishing documented,
assumed, host-verified, emulation-verified and physically verified — are what
made the owner's eleven checks meaningful instead of ceremonial: the automated
evidence said exactly what it did and did not cover, so the two gaps only a
human could close were visible in advance.

Both of those gaps are now closed.
