# Repository consolidation report

**Assignment 016 §2.** The merge of the accepted M1 completion branch into
`main` is **prepared and verified. It is not published**, and §2 withholds
authorization for publishing the merge, a tag or a GitHub release.

---

## 1. What was verified, and how

Every figure below was recomputed locally rather than taken from the
assignment, and all four of the architect's statements are confirmed exactly.

| Statement | Verified |
|---|---|
| main at `1fa8412` | **yes** — `Merge pull request #2 from uestraven/m1d-map-transitions` |
| accepted completion branch at `e54e4d4` | **yes** |
| completion branch ahead by **43** commits | **yes** — `git rev-list --left-right --count 1fa8412...e54e4d4` gives `2 43` |
| main contains **two historical merge commits** absent from the branch's ancestry | **yes** — and that is *all* it contains |

**The two merge commits:**

```
1fa8412  Merge pull request #2 from uestraven/m1d-map-transitions
6a9412c  Merge pull request #1 from uestraven/m1d-oam-optimization
```

**`git rev-list --no-merges 1fa8412 ^e54e4d4` is EMPTY.** Main has no
non-merge commit the branch lacks, so main carries no content of its own —
only two merge records. The merge base is `0102d85`, the accepted M1-D.1
commit.

**A NOTE ON WHICH REF WAS USED.** The local `main` ref is at `9161f6c` and
`origin/main` at `095d2ae`; both are stale relative to the `1fa8412` the
architect identified. **Every computation above names `1fa8412` explicitly**
rather than a local branch name, so none of it depends on a stale ref. The
commit object is present locally, which is why the verification could run at
all.

---

## 2. The prepared merge

Prepared in an **isolated integration branch in a throwaway worktree**, which
is what §2 permits. The repository's own working tree was not used and
`build/` was not touched.

```
git worktree add -b m1-integration /tmp/m1-integration e54e4d4
cd /tmp/m1-integration
git merge --no-ff --no-edit 1fa8412
```

| | |
|---|---|
| integration branch | `m1-integration` |
| merge commit | `32fbc21` |
| parents | `e54e4d4` (accepted branch) **first**, `1fa8412` (main) second |
| strategy | `ort`, **no conflicts** |

**`--no-ff` is deliberate.** A fast-forward is impossible anyway — main has
two commits the branch lacks — but stating it means the merge record is
explicit in the history rather than implied.

### What was NOT done, as §2 requires

* **no force-push** — nothing was pushed at all;
* **no rebase of historical accepted commits** — `e54e4d4` and every one of
  the 43 commits behind it are ancestors of the merge, unchanged, at their
  original hashes;
* **no merge history discarded** — `1fa8412` and `6a9412c` are both ancestors
  of the merge result. Verified with `git merge-base --is-ancestor`.

---

## 3. The verification that matters

### The merge changes nothing

| | |
|---|---|
| `git diff --stat e54e4d4 32fbc21` | **empty** |
| tree of `e54e4d4` | `a91106493ff88f7b6ecde91daf60c116ad88f47d` |
| tree of `32fbc21` | `a91106493ff88f7b6ecde91daf60c116ad88f47d` |

**The merge result's tree is byte-identical to the accepted branch's tree.**
That is the expected consequence of main carrying no non-merge commits, and it
is checked rather than assumed: the merge adds history and no content.

### The artifacts are byte-identical

`make all` in the integration worktree, from a clean `build/`:

| Artifact | SHA-256 | |
|---|---|---|
| **`jrpg-engine-demo.nes`** | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` | **the owner-accepted production ROM** |
| `m0-diagnostics.nes` | `3964603a8849eef8703926932f8b9634d26c27d17897cd52a4f5b8e88f84ca61` | |
| `jrpg-axis-fixture.nes` | `952fd45771ae7e6151aada55569a48d9d8be0efcb0fe739e431155d101d3f4f9` | test-only |
| `jrpg-capacity-fixture.nes` | `05a6f30450fb075fd353af2c1097b0ee10b10be5721ddfc54e7fe219b2982ee0` | test-only |

**All four match the accepted artifacts exactly.** §2's requirement — "confirm
that the resulting production ROM remains byte-identical" — is met, and the
diagnostic ROM's hash matching as well is a stronger result than required:
that ROM's hash tracks the commit by design, and it matches because the merge
introduced no commit whose `build_id` differs.

**No regression suite was re-run against the merge result**, and it is not
needed: the trees are identical, so the suite would read the same bytes it
already passed against at `e54e4d4`. §1 of this assignment makes the same
point about documentation changes.

---

## 4. Proposed tag

| | |
|---|---|
| **proposed name** | **`m1-complete`** |
| proposed target | the merge commit (`32fbc21` as prepared; re-created on authorization) |
| proposed kind | **annotated**, so the acceptance has a message of its own |

**Why `m1-complete`.** It is the project's established pattern —
`m0-complete`, `m1a-complete`, `m1b-complete`, `m1c-complete` — and M1 is
what closed, not M1-F. Tagging `m1f-complete` would name the completion
assignment rather than the milestone.

**Proposed annotation:**

```
M1 complete: the world engine.

Production ROM 2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb,
owner-accepted and byte-identical since M1-E.

873/873 regression tests, zero skips. Mesen: 41 items, 1,801 checks,
0 failed. Both targets deterministic. All six M1-F integration
dispositions architecturally accepted (assignment 016 section 1).

Limitations retained: see docs/milestones/M1_CLOSURE.md section 5.
```

**Not created.** §2 withholds authorization for publishing the tag, and a tag
is cheap to create at the moment it is authorised — creating it now would
leave an unpublished tag that could be mistaken for an accepted one.

---

## 5. Recommended publication sequence

For when authorization is given. Each step is verifiable before the next.

1. **Re-create the merge from the then-current `main`.** `1fa8412` may have
   moved; the prepared merge is a verification, not an artifact to ship. Steps
   2-4 are what make re-creating it safe to do.
2. **Assert the merge result's tree equals `e54e4d4`'s tree.** If main has
   gained content by then this will fail, and that failure is the signal to
   stop and re-assess rather than to resolve a conflict by hand.
3. **Build and confirm the four hashes of §3.**
4. **Only then** fast-forward `main` to the merge, tag it, and delete the
   integration branch.

**Do not fast-forward `main` to `e54e4d4` directly.** That is the shortcut
this report exists to avoid: it would discard `1fa8412` and `6a9412c` from
`main`'s history, which §2 forbids.

---

## 6. Cleanup

The integration branch `m1-integration` and its worktree at
`/tmp/m1-integration` are **left in place for inspection**. Neither is
reachable from `main` or from the accepted branch, and removing them is

```
git worktree remove --force /tmp/m1-integration
git branch -D m1-integration
```

Nothing else in the repository was changed by this verification.
