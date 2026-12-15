# D -- Documentary dispositions

Assignment 022-E.11 §6. Seven records whose first form was wrong, incomplete or
superseded. **None is erased.** Each entry names what was first recorded, what
is true, and where the correction lives, because a record that quietly becomes
right is indistinguishable from one nobody checked.

| # | Disposition | Status |
|---|---|---|
| 1 | PR07 -- the initial presentation-refinement acceptance quoted a bank-4 recovery of **12 bytes**, from the displacement block alone. Deleting `.proc bt_ready_offset` with it recovered **21 more**: **33 bytes**, of which **10 were spent** by the M2-F.1 highlight-ownership guard, leaving the **23 bytes** the ledger now carries. | **RETAINED.** The 12-byte figure is a true statement about one of two deletions and is superseded, not withdrawn. `M2F2_PRESENTATION_REFINEMENT.md` §4; evidence file `E_resource_ledger.txt` derives 23 from the link. |
| 2 | PR13 -- the equivalence table reported `src/world/battle.s` **IDENTICAL** between `57c52aa` and `HEAD`. The change was uncommitted at the time, so `git diff` compared two copies of the same committed blob and the table was measuring nothing. | **RETAINED with its correction.** Re-run against the committed revision the table reports the deletion. The failure mode -- a diff of a working tree against itself -- is the reason every later equivalence table in this stage names **two revisions** rather than one revision and `HEAD`. |
| 3 | The R4 entry trace -- the first highlight-ownership measurement reported the premature highlight as present **from battle entry**. Frame-by-frame measurement showed it appears on the **first composed frame** and persists until the scheduler publishes an actor, which is a narrower and later window than "from entry". | **RETAINED.** `M2F2_HIGHLIGHT_CORRECTION.md` §3 carries both the original wording and the measured window. The defect's severity is unchanged; its description is. |
| 4 | The R4 highlight scope -- the correction was first scoped as a **scheduler** defect, on the reading that the scheduler published an actor too early. It is a **presentation ownership** defect: the scheduler was correct throughout, and `bt_actor` retained a stale value across a composition that `act_actor` had already invalidated. No scheduler instruction changed. | **RETAINED.** The four-instruction fix sits at the top of `bt_load`, in bank 4, and `combat_sched.s` is byte-identical across the correction. The misattribution is recorded because it is why HL16's control patches the **presentation** path. |
| 5 | The three exploration captures -- the first final-package run reported three Mesen captures **missing**. They were present on disk the whole time; the packager's key filter did not include the `explore-` prefix, so it excluded them from its own inventory and then reported the exclusion as absence. | **RECOVERED, not reconstructed.** All three are in `release-m2f2-r1/`, attributed by the `rom_sha256` their run recorded. A packager that reports "missing" for a file it declined to look for is the same shape as a must-fail key that selects no tests. |
| 6 | Reproducibility -- every byte-identical rebuild in this stage was performed and verified **by engineering**, in this workspace, with `make validate`'s complete second build. No independent party has reproduced any artifact. | **REPORTED AS ENGINEERING-VERIFIED.** The distinction is §9 of CLAUDE.md: host-verified is not independently verified, and the closure report may not promote it. |
| 7 | Manifest terminology -- the release manifests described their own contents as "verified" where what the packager established was that each listed file's SHA-256 **matched the manifest it is listed in**. That is self-consistency, not external agreement. | **CORRECTED.** The manifest is now written **last** and covers **every** file in the package, and the verification line states what it checked: 97 of 97 listed files present with matching digests, 0 unlisted files. The earlier wording is superseded. |

## What these have in common

Five of the seven are a **measurement that looked at the wrong thing and
reported the result as a fact about the subject** -- a diff of a tree against
itself, a filter reporting its own exclusion as absence, a manifest checking
itself, a trace describing a window it had not sampled, and a byte count from
one of two deletions. None was a defect in the engine. All five were found by
re-deriving the figure from the artifact instead of restating it, which is why
the ledger in `E_resource_ledger.txt` re-derives rather than quotes.
