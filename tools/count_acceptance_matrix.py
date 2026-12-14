#!/usr/bin/env python3
"""022-E.2 §15 -- derive the I01-I42 matrix totals FROM THE MATRIX.

"Derive matrix totals programmatically or through an equivalent verified
count." A hand-written total is exactly the thing this project has caught
being wrong before: M2-F.1's fixture prose said "six equivalent, two extended,
five new" against an eleven-item list, and `resource_report.py` printed 415
where a proposal predicted 418.

So the report states no total of its own. This reads the table out of the
markdown, checks the identifier set is exactly I01..I42 with no duplicate and
no gap, and prints the verdict counts. A row whose verdict is not one of the
three permitted words is an error rather than an "other" bucket, because a
verdict nobody can classify is not a verdict.

    python3 -I tools/count_acceptance_matrix.py docs/milestones/M2F2_PRODUCTION_IMPLEMENTATION.md
"""
import pathlib
import re
import sys

ROW = re.compile(r"^\|\s*(I\d{2})\s*\|(.*?)\|\s*\*{0,2}(PASS|FAIL|BLOCKED)\*{0,2}\s*\|",
                 re.M)
PERMITTED = ("PASS", "FAIL", "BLOCKED")


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    text = pathlib.Path(sys.argv[1]).read_text()
    rows = ROW.findall(text)
    ids = [r[0] for r in rows]
    verdicts = [r[2] for r in rows]

    expected = [f"I{i:02d}" for i in range(1, 43)]
    missing = [i for i in expected if i not in ids]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    extra = [i for i in ids if i not in expected]

    # A row that parsed with no verdict at all never reaches `rows`, so count
    # the ID-shaped lines separately: a row the regex could not finish is a
    # row with an unclassifiable verdict, and it must be visible.
    idlike = len(re.findall(r"^\|\s*I\d{2}\s*\|", text, re.M))

    print("I01-I42 ACCEPTANCE MATRIX -- TOTALS DERIVED FROM THE TABLE")
    print("=" * 70)
    print()
    print(f"  identifier-shaped rows found      {idlike}")
    print(f"  rows with a classifiable verdict  {len(rows)}")
    print(f"  missing identifiers               {len(missing)} "
          f"{missing if missing else ''}")
    print(f"  duplicated identifiers            {len(dupes)} "
          f"{dupes if dupes else ''}")
    print(f"  identifiers outside I01-I42       {len(extra)} "
          f"{extra if extra else ''}")
    print()
    for v in PERMITTED:
        print(f"  {v:8s} {verdicts.count(v):3d}")
    print()
    ok = (idlike == 42 and len(rows) == 42 and not missing and not dupes
          and not extra and sum(verdicts.count(v) for v in PERMITTED) == 42)
    if idlike != len(rows):
        print(f"  *** {idlike - len(rows)} row(s) carry a verdict that is not "
              f"one of {', '.join(PERMITTED)}")
    print(f"VERDICT: {'the matrix is complete and every verdict is classifiable' if ok else 'THE MATRIX DOES NOT RECONCILE'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
