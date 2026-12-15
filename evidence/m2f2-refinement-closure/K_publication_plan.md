# K — Publication plan (022-E.11 §13)

**PREPARED, NOT EXECUTED.** Publication is reserved to the Executive. Nothing
below has been performed, and this document does not authorize any of it.

## 1. What would be published

| ref | current local | current remote | effect of publishing |
|---|---|---|---|
| `refs/heads/main` | `046e5e35cb446ff31a03a5ef7b7c9fb937b1f16c` | `e1b17584b4de61463b1fab829e3db07bc40af694` | fast-forward, **32 commits**, zero merge commits |
| `refs/heads/m2f-combatant-state` | `046e5e35cb446ff31a03a5ef7b7c9fb937b1f16c` | `275a771427fd6c2880f5ed6cdfd3ca83469f777e` | fast-forward |
| `refs/tags/m2f1-complete` | `4d726790…` → `21c4c711…` | absent | new annotated tag |
| `refs/tags/m2f2-complete` | `5751ce75…` → `0be57e5f…` | absent | new annotated tag |
| `refs/tags/m2f2-r1-complete` | `b88cb82c…` → `046e5e35…` | absent | new annotated tag |

**Every ref movement is a fast-forward.** No force push, no history rewrite and
no tag overwrite is required or contemplated. Remote `main` at `e1b17584…` is
`m2e-complete`, so publishing `main` would publish M2-F.1, M2-F.2 and the three
refinement revisions **at once** — fourteen revisions of recorded milestone
work in a single ref movement. That is the scope the Executive would be
approving, and it is stated here so the decision is not mistaken for a routine
sync.

## 2. The gate, and what it does not do

`tools/check_publication_authorization.py` is installed as a local pre-push
hook. It reads `docs/PUBLICATION_AUTHORIZATION.md` and refuses any ref movement
whose revision is not named there beside an authorizing assignment. Measured on
this revision:

```
REFUSED: publication of main to refs/heads/main is not authorized.
```

**Authorized revisions: NONE.**

The gate is **procedural, not technical**. It cannot stop `git push
--no-verify`, a push from another clone, a push through the web interface, or
anyone who removes the hook. It is a reminder with a non-zero exit code, and it
must not be cited as a control that makes unauthorized publication impossible.

## 3. The retained nonconformance

Remote revision `275a771427fd6c2880f5ed6cdfd3ca83469f777e` was **published
without authorization**. Headquarters permitted the remote state to stand and
**did not retroactively authorize the push**. Both facts are recorded in
`docs/PUBLICATION_AUTHORIZATION.md` and neither is withdrawn by this
assignment. The remote branch is preserved at that revision.

## 4. The sequence, should authorization be granted

Each step is listed so that the person performing it can verify rather than
trust. **Do not begin any step until `docs/PUBLICATION_AUTHORIZATION.md` names
the revision beside the authorizing assignment**, because the hook reads that
file and a hook-refused push is the intended outcome otherwise.

1. Record the authorization in `docs/PUBLICATION_AUTHORIZATION.md`, naming
   revision `046e5e35…` and the authorizing assignment. Commit it — which moves
   the revision, so authorize the **resulting** revision, not this one. This
   ordering problem is inherent to recording authorization inside the
   repository it governs and must be resolved explicitly, not worked around.
2. Re-run the ten pre-integration prerequisites
   (`H_prerequisites.txt`'s checks) against the new revision.
3. Verify the production ROM is still
   `7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b`.
4. Push `main` **without** `--no-verify`, and confirm the hook permits it on
   the strength of the recorded authorization rather than being bypassed.
5. Push `m2f-combatant-state`.
6. Push the three tags, each by name. **Never `--tags`** — it publishes every
   local tag, including the eight lightweight release-demo tags that were never
   intended for the remote. **Authorize each tag by its TAG OBJECT, not its
   peeled commit**: `git push` hands the pre-push hook the value of the ref,
   which for an annotated tag is the tag object. The first version of the
   022-E.11 grant named the peeled commits and the push was refused —
   `REFUSED: publication of 7f8b66cbebf2 to refs/tags/m2f2-r1-complete`. The
   tag object is also the right thing to name: it carries the annotation, and
   the annotation is the acceptance record.
7. Verify each published ref resolves to the revision this plan names, and that
   `m2f1-complete`, `m2f2-complete` and `m2f2-r1-complete` arrive as
   **annotated** objects peeling to `21c4c711…`, `0be57e5f…` and `046e5e35…`.
8. Record the publication, with the date and the authorizing assignment, in
   `docs/PUBLICATION_AUTHORIZATION.md`.

## 5. What publication would not change

Publishing a ref changes nothing about the artifact, the acceptance state or
any limitation. **No combat mechanic exists**, M2-F.3 is not authorised, the
19-byte permanent-RAM headroom is not available, far-call nesting is not
qualified, and no independent party has reproduced any artifact. A published
tag is a record of where the work stands, not a statement that it is more
verified than it was.
