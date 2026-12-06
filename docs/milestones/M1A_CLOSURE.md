# M1-A — closure record

**Status: FULLY ACCEPTED.** Closed administratively under Engineering
Assignment 006 §2; formal owner approval recorded under *Assignment 006 —
Authorization to Continue*.

**Closed:** 2026-12-06
**Baseline tag:** `m1a-complete`
**Merge revision:** see §6

M1-A is closed. **This does not complete M1**, and it does not authorise M1-C,
a production game repository, or any later milestone. M1-B is authorised
separately by Assignment 006.

---

## 1. Owner acceptance — recorded verbatim

Two statements, in the order they were given, both on 2026-12-06. They are
recorded separately because the second supersedes the first and the sequence is
part of the record.

**First**, in answer to a direct question about the acceptance gate, with the
palette defect already raised:

> **"Accepted with the palette defect noted."**

**Then**, after the palette correction was implemented and reported
(*Assignment 006 — Authorization to Continue*):

> **"The project owner has officially approved the M1-A demonstration ROM.
> M1-A is fully accepted."**

The same document records that **Assignment 006 §4 is technically accepted**
and that the 298-test regression baseline is accepted as reported.

So M1-A's acceptance was conditional for the length of time it took to correct
the defect, and is now unconditional. The defect record is not withdrawn by
that — §2 and `M1A_ERRATUM.md` stand, because what was shipped and reviewed is
a matter of fact regardless of what was later fixed.

**What this acceptance is, precisely.** Unlike M0, M1-A had **no numbered owner
validation checklist** and **no per-check PASS record**. `DEMO_QUICK_START.md`
offers a guided tour and a "what would be wrong" list, not an enumerated
protocol. So:

| Claim | Status |
|---|---|
| M1-A is accepted | **yes, unconditionally** — recorded above |
| The palette defect was known at the first acceptance | **yes** — the owner raised it, and that acceptance was explicitly conditioned on it being noted |
| The defect is now corrected | **yes** — `04d06a5`, on the M1-B branch, not in the `m1a-complete` tag. §2 and `M1A_ERRATUM.md` §6 |
| A numbered owner check sequence passed | **no such sequence exists for M1-A.** Do not cite one |
| Anything was observed on real hardware | **no.** Optional M9 |

That last distinction matters because M0's closure record *can* cite eleven
observed PASS results, and someone reading both records should not assume
M1-A's acceptance has the same shape of evidence behind it. It does not. It has
the automated evidence of §3 plus the owner's stated approval.

---

## 2. The defect found at acceptance — and its correction

**The NES attribute byte holds four independent 2-bit palette selections — one
per 16 × 16 metatile — not one palette per 32 × 32 area.** M1-A discarded three
of the four, made the asset pipeline *reject* mixed-palette blocks, and
documented the restriction as a hardware constraint while citing a NESdev page
that says the opposite.

| | |
|---|---|
| Raised by | the project owner / architect, Assignment 006 §4 |
| When | **after** the engineering work was technically complete |
| Rendered wrongly? | **no.** A replicated byte is a legal attribute byte, and every M1-A map was authored to pass the rejection. The loss was capability, not correctness |
| Documentation corrected | 2026-12-06, revision `372c36d` — **inside** the `m1a-complete` tag |
| Engine, pipeline and tests corrected | revision `04d06a5`, Assignment 006 §4 — **outside** the tag, on the M1-B branch |
| Status | **resolved**, and technically accepted by the owner |
| Full account, including the measured cost | `docs/milestones/M1A_ERRATUM.md` §6 |

**The tag deliberately contains the defect.** `m1a-complete` points at
`a1518f2`, which has the corrected *documentation* but the restricted *code* —
because that is the artifact the owner reviewed, and a baseline tag that
silently included later fixes would misrepresent what was demonstrated. The
correction is reachable only from `m1b-player-movement`. Verified:
`git merge-base --is-ancestor 04d06a5 m1a-complete` fails, as it should.

The erratum records how it happened rather than only what it was, because the
mechanism is the useful part: the renderer's own comment proves the four fields
were understood, the simplification was legitimate, and what turned it into a
defect was documenting it as hardware law and enforcing it on the author
without reading the cited page. `CLAUDE.md` §3 requires reading it. That
requirement was bypassed, and it is the rule that would have caught this.

**No test caught it, and no test could have**, because three tests assert the
wrong rule — including one well-written test with a hand-computed expectation
that passes and encodes the defect as the specification.

---

## 3. Accepted baseline evidence

Every figure below was executed and observed. Nothing is a projection.

| Evidence | Value |
|---|---|
| Host regression tests | **286 passing**, zero skipped |
| World qualification items | **3, zero failed** |
| World qualification assertions | **110 passing** |
| Stability run | **18,210 frames, zero errors** |
| Rendered scenes verified from Mesen's own PPU memory | **7** (3 maps + 4 overworld regions) |
| Determinism | both ROM targets byte-identical across independent clean builds |
| Diagnostic ROM machine code | **unchanged** by M1-A, verified by byte comparison |
| Demonstration package checksums | **8 of 8 verified** |

The 286-test figure was re-confirmed on the erratum revision `372c36d`, after
the documentation corrections, as a full run with no skips.

Supporting detail: `docs/milestones/M1A_REPORT.md` is the technical handoff.
Read its §4 subsection *only* with the erratum banner that now heads it.

---

## 4. Canonical demonstration artifact — frozen

Confirmed against `release-demo/jrpg-engine-demo-manifest.json`.

| | Value |
|---|---|
| ROM | `jrpg-engine-demo.nes` |
| Size | 786,448 bytes |
| SHA-256 | `32905c7f806ea60df425e6c757fe2ed7dcab649669be0860816dd0de83778102` |
| Source revision | `a93df80172231209a9724f0df75fef38723de6e3` |
| Manifest build identifier | `A93DF801` |
| Packaging revision | `376894c` |
| Erratum revision | `372c36d` (documentation only; **does not change the ROM**) |
| Working tree at build | clean |

**The production ROM embeds no build identifier**, because it has no text
renderer to display one, so its bytes do not depend on the git state at all.
The manifest carries provenance instead. This is a limitation, recorded in the
M1-A report, not a determinism claim.

**This artifact is frozen, deliberately including its packaged copy of
`DEMO_QUICK_START.md` with the pre-erratum wording.** Repackaging to correct a
sentence would rebuild the ROM, and a rebuild is not free of consequence: it
would move the manifest's provenance off the revision the owner reviewed. The
live document under `docs/hardware/` is the corrected one.

`release/` — the frozen accepted M0 diagnostic package — is untouched and
remains a separate directory for exactly this reason.

---

## 5. Assignments closed

| Assignment | Subject | Status |
|---|---|---|
| 005 | M0 closure and M1-A world engine foundation | **complete** |
| 005 Addendum A | engine and game repository separation | **complete** — decision recorded, no game repository created |
| 006 §4 | palette architecture correction | **documentation corrected; code correction is M1-B work, not started** |

---

## 6. Closure operations

| Step | Result |
|---|---|
| Repository state verified | clean tree on `m1a-world-engine` |
| Full test suite re-run after the erratum | 286 tests, OK, zero skipped |
| Owner disposition recorded | §1, verbatim |
| Known defect logged against the milestone | §2, and in the M1-A report §15 |
| Documentation erratum committed | `372c36d`, docs only |
| Fast-forward merge into local `main` | see below |
| Annotated tag | `m1a-complete` |
| M1-B development branch created | `m1b-player-movement` |

**Merge revision: `3f4893c`.** `main` was fast-forwarded from `6537dbd` to
`3f4893c`, advancing **4 commits with zero merge commits** and no history
rewrite. `git merge-base --is-ancestor` was checked first, so the fast-forward
was known to be possible rather than attempted and hoped for.

`3f4893c` is the commit carrying this record, so the hash could only be written
after the record existed — the same two-step M0-C used, and the reason
`6537dbd` exists. This paragraph is that second step.

Note the three distinct revisions, which are easy to conflate:

| Revision | What it is |
|---|---|
| `a93df80` | **source revision** — the engine and pipeline the demonstration ROM was built from |
| `376894c` | **packaging revision** — the commit containing `release-demo/` |
| `372c36d` | **closure revision** — adds the erratum and this record; neither is in the package |

**Nothing has been pushed.** No commit and no tag has left this machine, and no
push is authorised.

---

## 7. What M1-A delivered

A production map renderer and asset pipeline, in a second ROM target that
leaves the accepted M0 diagnostic ROM's machine code untouched:

* a 16 × 16 metatile format with per-metatile palette, terrain class and
  collision metadata, stored as parallel arrays because the 6502 has no
  multiply;
* a row-indexed map format supporting maps larger than one screen, with a row
  pointer table rather than arithmetic;
* **a renderer whose RAM cost does not scale with content** — 64 bytes for any
  map the format allows, structurally rather than by fitting under a limit;
* an asset pipeline from authored ASCII-art maps and text tile sheets to CHR
  and PRG resources, deterministic, with a test proving every rejection path
  fires;
* three demonstration environments, one of them four screens, with original
  temporary engineering artwork;
* verification that reads the rendered nametable and attribute table out of
  Mesen's own PPU memory, rather than inspecting screenshots.

### Carried into M1-B

| | |
|---|---|
| 1 | **The palette defect is M1-B's first task** — §2 and Assignment 006 §4 |
| 2 | Collision metadata is in `mt_flags` bits 5–6 and unused; no format change needed to read it |
| 3 | Ten bytes of zero page are reserved for the player and camera; 176 more free |
| 4 | The entire 96-byte VRAM queue budget is unspent, and `world_render_row` is already separate from the VRAM write |
| 5 | Fixed viewport, one nametable, no sprites, no scrolling — M1-B and M1-C |
| 6 | The even-origin rule is genuine and becomes the camera's problem in M1-C |
| 7 | Column access is asymmetric — measure before assuming vertical scrolling costs what horizontal does |
| 8 | M0's six carried limitations still stand; see `M0_CLOSURE.md` §8 |
| 9 | **Nothing in M1-A is evidence about real hardware.** Optional M9 |

---

## 8. Closing note

M1-A's technical result and its one defect have the same root: the project's
rules were followed everywhere they were mechanised and bypassed in the one
place they were not.

The renderer's RAM cost is structural because `CLAUDE.md` makes
`src/runtime/ram.s` the only place storage may be reserved, and a test reads
the linker map. The ROM is byte-identical across builds because `make validate`
performs a second complete build and compares. Those held.

The palette claim was wrong because citing a hardware reference and recording
the date it was read is a rule only a person can follow, and it was not
followed. The fix for the claim is a documentation commit. The fix for the rule
is that the erratum names the mechanism, so the next hardware assertion in this
project is written with the page open.
