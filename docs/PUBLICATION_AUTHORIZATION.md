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

*(none)*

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
