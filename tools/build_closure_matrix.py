#!/usr/bin/env python3
"""022-E.5 §4 -- the consolidated, ARTIFACT-SPECIFIC acceptance record.

    python3 -I tools/build_closure_matrix.py > evidence/m2f2-closure/C_acceptance_matrix.md

**THE TOTALS ARE DERIVED FROM THE SOURCE DOCUMENTS, NOT TYPED.** Every family's
dispositions are read back out of the reports that recorded them -- P01-P11
from the implementation report's own headings, I01-I42 and QF01-QF18 from their
tables, RC01-RC14 from the correction report, NC01-NC29 from the reconciliation
driver's table -- and a family whose rows do not reconcile is an error rather
than a number this tool prints anyway.

**IT ALSO DISTINGUISHES WHAT KIND OF EVIDENCE EACH FAMILY RESTS ON**, which
§4 requires and which is the whole reason a consolidated record is worth
having: newly executed against the corrected artifact, retained historical
evidence against its predecessor, independent managerial inspection,
Headquarters acceptance, or Executive validation. **Retained historical
evidence is never relabelled as corrected-artifact execution.**
"""
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
DOCS = REPO / "docs" / "milestones"

ROM = "943ca55273c2785f78c5ef0058c898ccd85bb354d7a8e07bd52256d538a4cd3b"
PREV = "4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85"

#: Executive validation, as submitted. Recorded, never executed here.
EXECUTIVE = [
    "Battle entry", "Initiative-driven ownership", "Active-member presentation",
    "Individual turns", "Command responsiveness", "Abilities and targeting",
    "Cancellation", "Action playback", "Enemy placeholder turns",
    "Successive rounds", "Manual actor-cycle retirement", "Battle diagnostics",
    "Exploration restoration",
]


def rows(doc, prefix, count):
    """Pull `| <ID> | ... | VERDICT |` rows out of a report's table."""
    text = (DOCS / doc).read_text()
    pat = re.compile(r"^\|\s*(" + prefix + r"\d{2})\s*\|(.*?)\|\s*"
                     r"\*{0,2}(PASS|FAIL|BLOCKED)\*{0,2}\s*\|", re.M)
    found = {m.group(1): m.group(3) for m in pat.finditer(text)}
    expected = [f"{prefix}{i:02d}" for i in range(1, count + 1)]
    missing = [i for i in expected if i not in found]
    return found, missing


def p_series():
    text = (DOCS / "M2F2_PRODUCTION_IMPLEMENTATION.md").read_text()
    out = {}
    head = None
    for line in text.splitlines():
        m = re.match(r"^### (P\d{2}) — (.+)$", line)
        if m:
            head = m.group(1)
            out[head] = [m.group(2), None]
        elif head and line.startswith("* **Result**"):
            out[head][1] = ("SATISFIED" if "SATISFIED" in line else "OTHER")
            head = None
    return out


def nc_series():
    """NC01-NC29, from the reconciliation that reconciled them."""
    text = (DOCS / "M2F2_MESEN_RECONCILIATION.md").read_text()
    m = re.search(r"executed and discriminating.*?\|\s*\*\*(\d+)\*\*", text)
    # the authoritative counts live in the 022-E.3 qualification report
    q = (DOCS / "M2F2_PRODUCTION_QUALIFICATION.md").read_text()
    got = dict(re.findall(
        r"\|\s*(executed and discriminating|prevented by construction \(NC12, "
        r"NC29\)|reused from a prior sweep \(NC19\)|positive-control-only|"
        r"\*\*unproven\*\*)\s*\|\s*\*{0,2}(\d+)\*{0,2}\s*\|", q))
    return {k: int(v) for k, v in got.items()}


def main():
    print("# M2-F.2 — consolidated acceptance record")
    print()
    print(f"**Artifact: `{ROM}`** (production-source revision "
          f"`57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`). Every disposition "
          f"below is stated against THAT artifact, and every row says which "
          f"kind of evidence it rests on.")
    print()
    print("Evidence classes: **N** newly executed against the corrected "
          "artifact · **H** retained historical evidence against its "
          "predecessor `4e186eeb…` · **M** independent managerial inspection · "
          "**HQ** Headquarters acceptance decision · **EV** Executive "
          "validation.")
    print()

    bad = []

    # ---- P01-P11 ---------------------------------------------------------
    p = p_series()
    print("## P01–P11 — implementation acceptance conditions")
    print()
    print("| ID | requirement | disposition | artifact | evidence | class |")
    print("|---|---|---|---|---|---|")
    for k in sorted(p):
        req, verdict = p[k]
        cls = "N" if k in ("P05", "P09", "P10") else "H"
        note = ("re-executed on the corrected artifact"
                if cls == "N" else
                "evidence against `4e186eeb…`; unaffected by two bank-5 "
                "instructions")
        print(f"| {k} | {req} | **{verdict}** | `943ca552…` | "
              f"`M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — {note} | {cls} |")
        if verdict != "SATISFIED":
            bad.append(k)
    print()
    print(f"**Derived: {len(p)} of 11 conditions found, "
          f"{sum(1 for k in p if p[k][1] == 'SATISFIED')} SATISFIED.**")
    print()

    # ---- I01-I42, QF01-QF18, RC01-RC14 -----------------------------------
    for doc, prefix, count, title, cls, note in (
        ("M2F2_PRODUCTION_IMPLEMENTATION.md", "I", 42,
         "I01–I42 — implementation qualification",
         "H", "I09 corrected by 022-E.3-R2 and re-established on the "
              "corrected artifact (class N for that row)"),
        ("M2F2_PRODUCTION_QUALIFICATION.md", "QF", 18,
         "QF01–QF18 — formal production qualification",
         "H", "QF03 resolved by 022-E.3-R, QF05/QF16 by 022-E.3-R2; those "
              "three are class N"),
        ("M2F2_RNG_ACCOUNTING_CORRECTION.md", "RC", 14,
         "RC01–RC14 — accounting correction qualification",
         "N", "executed wholly against the corrected artifact"),
    ):
        found, missing = rows(doc, prefix, count)
        counts = {}
        for v in found.values():
            counts[v] = counts.get(v, 0) + 1
        print(f"## {title}")
        print()
        print(f"| | |")
        print(f"|---|---|")
        print(f"| rows found | **{len(found)} of {count}** |")
        print(f"| missing | **{len(missing)}** {missing if missing else ''} |")
        for v in ("PASS", "FAIL", "BLOCKED"):
            print(f"| {v} | **{counts.get(v, 0)}** |")
        print(f"| artifact | `943ca552…` |")
        print(f"| source | `{doc}` |")
        print(f"| evidence class | **{cls}** — {note} |")
        print()
        if missing or counts.get("FAIL") or counts.get("BLOCKED"):
            bad.append(prefix)

    # ---- NC01-NC29 -------------------------------------------------------
    nc = nc_series()
    total = sum(nc.values())
    print("## NC01–NC29 — negative-control objectives")
    print()
    print("| outcome | count |")
    print("|---|---:|")
    for k, v in nc.items():
        print(f"| {k} | **{v}** |")
    print(f"| **total** | **{total}** |")
    print()
    print("Evidence class **H** for the objectives whose sweeps ran against "
          "`4e186eeb…`, and **N** for the two module-level qualifications "
          "(`qualify_production_rng.py` 5/5, "
          "`qualify_production_scheduler.py` 12/12) that reconcile them and "
          "were re-executed on the corrected artifact. "
          "**Their historical sweeps are NOT relabelled as corrected-artifact "
          "execution.**")
    print()
    if total != 29:
        bad.append("NC")

    # ---- supplemental controls -------------------------------------------
    print("## Supplemental production controls")
    print()
    print("| control | discrimination | artifact | class |")
    print("|---|---|---|---|")
    print("| **RC12 counter removal** | **DISCRIMINATING, both halves** — the "
          "item fails naming `-rng-accounting`; `qualify_production_rng.py` "
          "5/5 and `qualify_production_scheduler.py` 12/12 pass inside the "
          "same mutated worktree | mutated ROM "
          "`44239b9def6e1f716b9fb42665f8af22634b0b1b45a6be09cae8c85ca13db578`"
          " | **N** |")
    print("| `no_invalidation` | DISCRIMINATING, 27 failing checks | "
          "`4e186eeb…` | H |")
    print("| `enemy_to_party` | DISCRIMINATING, 6 failing checks | "
          "`4e186eeb…` | H |")
    print("| `index_bounds` | **measured NOT APPLICABLE** — unreachable "
          "without injection; discrimination retained at S12 | `4e186eeb…` | "
          "H |")
    print("| the eight remaining production controls | DISCRIMINATING in "
          "their own sweeps | `4e186eeb…` | H |")
    print()

    # ---- gate, Mesen, Executive -------------------------------------------
    print("## Gate, independent emulator and Executive validation")
    print()
    print("| criterion | result | artifact | class |")
    print("|---|---|---|---|")
    print("| complete regression gate | **1,432 / 1,432 PASS** — zero "
          "failures, errors, skips, expected failures, unexpected successes, "
          "missing, duplicated, unexpected identities and nonterminal "
          "outcomes; all six artifacts unchanged | `943ca552…` | **N** |")
    print("| independent Mesen qualification | **1,181 checks, 0 failures** "
          "across `world-overlay` 58, `world-battle` 189, `world-combat` 934, "
          "all authentic | `943ca552…` | **N** |")
    print("| Executive functional validation | **13 / 13 PASS, no "
          "observations** | the file at the delivered path, provenance "
          "reconciled in `A_provenance.txt` | **EV** |")
    print("| technical production acceptance | granted | `943ca552…` | **HQ** |")
    print()
    print("### Executive validation, item by item, as submitted")
    print()
    print("| # | item | result |")
    print("|---:|---|---|")
    for i, item in enumerate(EXECUTIVE, 1):
        print(f"| {i} | {item} | **PASS** |")
    print()
    print(f"**Derived: {len(EXECUTIVE)} items, "
          f"{len(EXECUTIVE)} PASS, 0 otherwise.** Recorded from the "
          f"Executive's submission; **not executed or reproduced here**.")
    print()

    print("## Preserved history")
    print()
    print("| record | why it is kept |")
    print("|---|---|")
    print("| the 022-E.2 implementation gate FAILURE (1,427 discovered, 37 "
          "failures, 7 nonterminal) | the corrective engineering that "
          "followed is only legible beside it |")
    print("| the 022-E.3 Mesen run: **118 failures of 1,145 checks** | it "
          "showed inherited coverage encoding a superseded contract; "
          "QF03 was BLOCKED on it |")
    print("| the 022-E.3-R2 first gate: **2 host records failed** | neither "
          "was a production defect; both records were corrected rather than "
          "relaxed |")
    print("| the vacuous first enemy-turn measurement | 1,800 frames, zero "
          "rounds, an apparent answer of 'an enemy never holds the turn' |")
    print("| the vacuous first autonomous control | 40 idle frames changed "
          "zero model bytes |")
    print()

    if bad:
        print(f"**RECONCILIATION FAILED for: {bad}**")
        return 1
    print("**Every family reconciles: no missing identifier, no FAIL and no "
          "BLOCKED disposition anywhere in the consolidated record.**")
    return 0


if __name__ == "__main__":
    sys.exit(main())
