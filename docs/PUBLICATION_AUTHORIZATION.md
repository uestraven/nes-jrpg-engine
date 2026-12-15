# Publication authorization

**Publication is reserved to Project Headquarters.** Pushing a revision to a
remote publishes it. No revision of this repository may be published unless it
is named below, by its full 40-character SHA-1, on a line that also names the
authorizing assignment.

`tools/check_publication_authorization.py` enforces this as a pre-push gate.
Install it with `--install-hook`; prove it still discriminates with
`--self-test`. It is a **procedural** control, not a technical guarantee:
`--no-verify` bypasses hooks and a push from another clone never sees it.

## Authorized revisions

| revision | ref | authorizing assignment | what it publishes |
|---|---|---|---|
| `b5398d16d2601986c420912385e1d48043dfce70` | `refs/heads/main` | 022-E.11 (Executive authorization, 2026-12-15) | the M2-F.2 refinement closure baseline, ROM `7294e369…` |
| `b5398d16d2601986c420912385e1d48043dfce70` | `refs/tags/m2f2-r1-complete` | 022-E.11 | the annotated refinement tag |
| `0be57e5ffad52dc88ae0befd5e9a1c658915fdb5` | `refs/tags/m2f2-complete` | 022-E.11 | the M2-F.2 stage tag |
| `21c4c7113719a65245d8d98846958edfb3e443f3` | `refs/tags/m2f1-complete` | 022-E.11 | the M2-F.1 stage tag |

**Every one of these ref movements is a fast-forward.** No force push, no
history rewrite and no tag overwrite is authorized, and `refs/heads/main`
is authorized at that revision only -- not "whatever main holds".

### The one thing this authorization deliberately does NOT cover

**The commit that records this authorization.** A revision cannot name its own
hash, so the commit adding these lines is a new, unnamed revision and the gate
refuses it -- correctly, because nobody has authorized it. Local `main` will
therefore sit **one commit ahead** of the published `main` after this push,
and that is the intended end state rather than a mistake to tidy up. A later
authorization names it. This is the ordering problem
`evidence/m2f2-refinement-closure/K_publication_plan.md` §4 step 1 records,
resolved by holding the record back rather than by widening the grant to
"whatever is on the branch".

**Push the revision, not the branch tip:**

    git push origin b5398d16d2601986c420912385e1d48043dfce70:refs/heads/main
    git push origin m2f2-r1-complete m2f2-complete m2f1-complete

Never `--tags`: it publishes every local tag, including eight lightweight
release-demo tags that were never intended for a remote.

## Revisions published WITHOUT authorization

These are recorded, not authorized. Headquarters has permitted the remote
state to stand; **remote history must not be modified**, and nothing here
retroactively authorizes the push.

| revision | ref | assignment in force | disposition |
|---|---|---|---|
| `275a771427fd6c2880f5ed6cdfd3ca83469f777e` | `refs/heads/m2f-combatant-state` | 022-E.3 (§12: "No repository publication") | **nonconformance**, recorded in `docs/milestones/M2F2_MESEN_RECONCILIATION.md` §8 and permitted to stand by 022-E.3-R §10 |

## Why the gate names revisions and not branches

Authority in this project attaches to **bytes**, the way every artifact
identity does: an accepted ROM is a SHA-256, not "the current build". A branch
name authorizes whatever is on it at push time, which is the authorization a
qualification cannot rely on. So naming a branch here does nothing, and the
self-test asserts exactly that.
