#!/usr/bin/env python3
"""022-E.3-R §10 -- the procedural publication-authorization check.

A push publishes. Assignments 022-C through 022-E.3 all forbade publication
while a qualification was open, and `275a771427fd6c2880f5ed6cdfd3ca83469f777e`
reached `origin/m2f-combatant-state` anyway. Headquarters has permitted the
remote state to stand; it did **not** retroactively authorize the push, and
**remote history must not be modified**. What this tool adds is the procedural
gate that was missing: a push is refused unless the exact revision being
pushed is named in a committed authorization record.

    # as a gate, by hand or from a pre-push hook
    python3 -I tools/check_publication_authorization.py --rev <sha> --ref <ref>

    # prove the gate itself still discriminates
    python3 -I tools/check_publication_authorization.py --self-test

Install it as the local hook (NOT committed, because `.git/hooks` is not
version controlled -- which is itself why this file exists in `tools/`):

    python3 -I tools/check_publication_authorization.py --install-hook

THE AUTHORIZATION RECORD is `docs/PUBLICATION_AUTHORIZATION.md`. A revision is
authorized only if that file names its full 40-character SHA-1 on a line that
also names the authorizing assignment. Naming a branch is not enough: the
whole point is that the authority attaches to specific bytes, the way every
artifact identity in this project does.

**THIS CANNOT PREVENT A PUSH NOBODY ROUTES THROUGH IT.** `--no-verify` skips
hooks and a push from another clone never sees it. It is a procedural control,
recorded as such, not a technical guarantee.
"""
import argparse
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
RECORD = REPO / "docs" / "PUBLICATION_AUTHORIZATION.md"
HOOK = REPO / ".git" / "hooks" / "pre-push"

HOOK_BODY = """#!/bin/sh
# 022-E.3-R §10 -- installed by tools/check_publication_authorization.py.
# Refuses a push whose revisions are not named in the committed authorization
# record. Not version controlled, because .git/hooks never is.
while read -r _local_ref local_sha remote_ref _remote_sha; do
  [ "$local_sha" = "0000000000000000000000000000000000000000" ] && continue
  python3 -I "$(git rev-parse --show-toplevel)/tools/check_publication_authorization.py" \\
      --rev "$local_sha" --ref "$remote_ref" || exit 1
done
exit 0
"""


#: Only this section grants authority. Everything after the next heading --
#: including the nonconformance table -- is a RECORD, not a grant.
SECTION = "## Authorized revisions"


def authorized(rev, text=None):
    """True when `rev` is named beside an assignment identifier, IN THE
    AUTHORIZED SECTION.

    **THE SECTION BOUND IS THE WHOLE CHECK AND THE FIRST VERSION LACKED IT.**
    Measured: `275a771…` is named in the nonconformance table beside the
    assignment that forbade publishing it, so a whole-file search reported it
    as AUTHORIZED -- the record of a violation read as a permission. A gate
    that cannot tell "this was published without authority" from "this may be
    published" is worse than no gate, because it reports approval.
    """
    if text is None:
        text = RECORD.read_text() if RECORD.exists() else ""
    if SECTION not in text:
        return False
    body = text.split(SECTION, 1)[1]
    body = re.split(r"^##\s", body, maxsplit=1, flags=re.M)[0]
    for line in body.splitlines():
        if rev.lower() in line.lower() and re.search(r"\b0\d{2}-[A-Z]", line):
            return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rev")
    ap.add_argument("--ref", default="(unnamed ref)")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--install-hook", action="store_true")
    a = ap.parse_args()

    if a.install_hook:
        if not HOOK.parent.is_dir():
            raise SystemExit("no .git/hooks directory; not a git worktree")
        HOOK.write_text(HOOK_BODY)
        HOOK.chmod(0o755)
        print(f"installed {HOOK}")
        return 0

    if a.self_test:
        rev = "a" * 40
        cases = [
            ("", False, "an absent record authorizes nothing"),
            (f"- {rev} authorized\n", False,
             "a revision with no assignment named is not authorized"),
            ("- 022-E.3-R authorizes the branch\n", False,
             "naming a branch rather than a revision is not authorization"),
            (f"- `{rev}` -- authorized for publication by 022-E.3-R\n", False,
             "a grant OUTSIDE the authorized section does not count"),
            (SECTION + f"\n\n- `{rev}` -- authorized by 022-E.3-R\n", True,
             "a revision named beside its assignment INSIDE the authorized "
             "section is authorized"),
            (SECTION + "\n\n*(none)*\n\n## Published without authorization\n"
             + f"\n| `{rev}` | ref | 022-E.3 | nonconformance |\n", False,
             "a NONCONFORMANCE record is not a grant -- the defect this case "
             "exists for, measured on the first version of this gate"),
        ]
        bad = 0
        for text, want, what in cases:
            got = authorized(rev, text)
            ok = got == want
            bad += 0 if ok else 1
            print(f"  [{'OK ' if ok else 'BAD'}] {what}")
        print(f"\n{len(cases) - bad} of {len(cases)} self-test case(s) pass")
        return 1 if bad else 0

    if not a.rev:
        raise SystemExit(__doc__)
    if authorized(a.rev):
        print(f"publication of {a.rev[:12]} to {a.ref} is authorized by "
              f"{RECORD.relative_to(REPO)}")
        return 0
    print(f"REFUSED: publication of {a.rev[:12]} to {a.ref} is not authorized.",
          file=sys.stderr)
    print(f"  {RECORD.relative_to(REPO)} does not name that revision beside an",
          file=sys.stderr)
    print("  authorizing assignment. Publication is reserved to Headquarters;",
          file=sys.stderr)
    print("  obtain authorization and record it there before pushing.",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
