# Recommended integration and tagging strategy

**Prepared for Headquarters consideration. NOT EXECUTED.** No merge, no tag,
no publication.

## The shape of the problem, measured

| | |
|---|---|
| `main` | `e1b17584…`, *"docs(m2e): closure, the M2-F handoff and the accepted package status"* |
| branch | `m2f-combatant-state`, **81 commits ahead** of `main` |
| relationship | **`main` is an ancestor of HEAD** — a fast-forward is available, so no merge commit need be manufactured |
| content | M2-F.0 assessment, **M2-F.1** (accepted, Executive-validated), and **M2-F.2** (accepted, Executive-validated) |
| remote | `origin/m2f-combatant-state` at `275a771…`, which is **59 commits behind local HEAD**; `origin/main` at `e1b17584…`, unmoved |

## Recommendation: integrate at the M2-F.2 boundary, with two tags

**Integrate now, at this boundary, rather than waiting for a later M2-F
milestone.**

### Why this boundary and not a later one

1. **Two stages are already accepted and Executive-validated, and both would
   otherwise sit unintegrated behind a third.** M2-F.1's accepted artifact
   `d0f4dab7…` has been accepted since before M2-F.2 began; deferring again
   compounds the same deferral.
2. **M2-F.3 is the first stage that implements a MECHANIC.** Everything merged
   here establishes structure — banked execution, combatant state, the
   schedule — and none of it changes observable gameplay beyond what two
   Executive validations have already approved. A boundary after M2-F.3 mixes
   accepted structure with a first mechanic in one integration, which is the
   harder review and the harder revert.
3. **The fast-forward is available today and gets harder to keep.** `main` is
   an ancestor of HEAD right now. Any independent commit on `main` turns a
   clean fast-forward into a merge that has to be reasoned about.
4. **M1-D through M2-D are still unintegrated behind this too** — `M2D_CLOSURE.md`
   §5 recorded that local `main` was then at `m1c-complete`. The present
   `main` is M2-E's closure, so that backlog is already partly discharged;
   finishing it at an accepted boundary is cheaper than at an unaccepted one.

### Why it is NOT urgent, stated honestly

Nothing depends on integration: the accepted artifacts are reproducible from
the branch, every release package is preserved, and M2-F.3 can proceed on the
same branch. **This is a recommendation about debt, not about risk.**

### The strategy, step by step

1. **Verify before touching anything** — `main` at `e1b17584…`, HEAD at the
   administrative revision this closure records, the working tree clean, and
   the four accepted ROMs hashing to their recorded values.
2. **Fast-forward `main` to the M2-F.2 administrative revision.** No merge
   commit: `main` is an ancestor, and manufacturing one would misrepresent the
   history. M2-E's integration set this precedent — it was a fast-forward with
   zero divergence and no merge commit.
3. **Two annotated tags, not one**, because two stages were separately
   accepted and separately validated:
   * **`m2f1-complete`** at M2-F.1's accepted revision, naming ROM
     `d0f4dab7…`;
   * **`m2f2-complete`** at this closure's revision, naming ROM
     `943ca552…`, production-source `57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`.
   A single tag would leave M2-F.1's accepted artifact unnamed in the history
   that contains it.
4. **Re-verify after**: `main` at the expected revision, the merged tree
   byte-identical to the branch's, and a clean rebuild from the tag
   reproducing `943ca552…`, `0f1aec6f…` and `c14cf5ea…`.
5. **Publication is a SEPARATE decision.** Pushing `main` or a tag is a
   publication; `docs/PUBLICATION_AUTHORIZATION.md` lists **no** authorized
   revision, and the pre-push gate refuses any revision not named there under
   its authorized heading. Integration can be entirely local.

### What would change the recommendation

* If Headquarters intends M2-F.3 to **alter** anything M2-F.2 locked — the
  initiative arithmetic, the stage encoding, the accounting contract — then
  integrating first makes a later revert span two accepted stages, and waiting
  is better.
* If the **nonconformance** disposition is to be reflected in the remote state
  in any way, that decision should precede integration, since it concerns the
  same refs.
