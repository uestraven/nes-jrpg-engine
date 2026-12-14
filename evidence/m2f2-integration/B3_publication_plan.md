# Proposed publication plan — PREPARED, NOT EXECUTED

**NO PUBLICATION IS AUTHORIZED.** 022-E.6 §8. Nothing below has been run, and
the authorization gate refuses every revision named here.

## Current state against intended targets

| remote reference | current revision | intended target | change |
|---|---|---|---|
| `refs/heads/main` | `e1b17584b4de61463b1fab829e3db07bc40af694` | `0be57e5ffad52dc88ae0befd5e9a1c658915fdb5` | **fast-forward, 87 commits** |
| `refs/heads/m2f-combatant-state` | `275a771427fd6c2880f5ed6cdfd3ca83469f777e` | `0be57e5ffad52dc88ae0befd5e9a1c658915fdb5` | **fast-forward, 59 commits** |
| `refs/tags/m2f1-complete` | absent | `4d726790969f6bbabcb6d44a2007efcdb1fe5830` (peels to `21c4c711…`) | **create** |
| `refs/tags/m2f2-complete` | absent | `5751ce7523330320042f995f94c8f2dfb465bfae` (peels to `0be57e5f…`) | **create** |

**Also absent from the remote, and deliberately not part of this plan:**
`m1-complete`, `m2d-complete` and `m2e-complete` exist locally only. Whether
earlier stage tags should be published is a separate decision; this plan does
not assume it.

## Authorization requirements, in order

1. **Headquarters publication authorization**, naming each revision to be
   published. `docs/PUBLICATION_AUTHORIZATION.md` currently lists **no**
   authorized revision.
2. **Record it before pushing.** Each full 40-character revision goes under
   `## Authorized revisions` beside its authorizing assignment; the gate reads
   that section only, and a nonconformance entry is **not** a grant — a
   self-test case pins exactly that, because the first version of the gate got
   it wrong.
3. **The authorization commit itself moves HEAD.** If `main` is to be published
   at the authorized revision, either authorize the revision *being* published
   (and accept that the authorizing commit is a later descendant), or
   authorize the descendant and fast-forward `main` again before pushing.
   **This is the step most likely to be got wrong**, and it is the reason the
   gate names revisions rather than branches.
4. **The nonconformance record stays.** `275a771…` remains recorded as
   published without authorization; publishing now does not retroactively
   authorize it.

## Execution sequence, when authorized

```
# 1. verify nothing moved since this plan
git rev-parse main m2f-combatant-state m2f1-complete m2f2-complete
git ls-remote origin refs/heads/main refs/heads/m2f-combatant-state

# 2. the gate must APPROVE, not be bypassed
python3 -I tools/check_publication_authorization.py \
    --rev 0be57e5ffad52dc88ae0befd5e9a1c658915fdb5 --ref refs/heads/main

# 3. branches, then tags, each explicitly -- never --all, never --force
git push origin main:refs/heads/main
git push origin m2f-combatant-state:refs/heads/m2f-combatant-state
git push origin refs/tags/m2f1-complete refs/tags/m2f2-complete
```

**`--no-verify` must not be used.** Bypassing the gate to publish is the
nonconformance this project already has one of.

## Verification afterwards

| check | expected |
|---|---|
| `git ls-remote origin refs/heads/main` | `0be57e5f…` |
| `git ls-remote origin refs/heads/m2f-combatant-state` | `0be57e5f…` |
| `git ls-remote --tags origin refs/tags/m2f{1,2}-complete` | the two tag objects above |
| tag peeling at the remote | `21c4c711…` and `0be57e5f…` |
| forced updates | **none** — every push above is a fast-forward or a creation |
| accepted ROM hashes | unchanged; publication touches no artifact |

## What publication would NOT do

It would not close M2-F.2 — that is Headquarters' decision on the
administrative record — and it would not authorise M2-F.3.
