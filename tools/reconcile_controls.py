#!/usr/bin/env python3
"""022-E.3 §4 B4/B5 -- the control inventory, reconciled and attributed.

Reads the two drivers' tables and the raw sweep outputs, and produces the
reconciliation §4 B4 asks for: every NC01-NC29 objective and every production
control placed in exactly ONE of five dispositions, with the attribution
contract §4 B5 requires recorded per executed control.

**POSITIVE QUALIFICATION IS NOT A DISCRIMINATING CONTROL**, so the two are
separate columns and an objective covered only by positive evidence is listed
with its outstanding obligation named.
"""
import importlib.util
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
EV = REPO / "evidence" / "m2f2-qualification"


def load(name):
    spec = importlib.util.spec_from_file_location(
        name.replace(".py", ""), REPO / "tools" / name)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def verdicts(path, pattern):
    out = {}
    if not path.exists():
        return out
    for m in re.finditer(pattern, path.read_text(), re.M):
        out[m.group(1)] = m.group(2).strip()
    return out


def main():
    nc = load("run_nc_production.py")
    pc = load("run_production_controls.py")
    # **THE FIRST SWEEP AND ITS CORRECTED RERUN ARE BOTH KEPT.** §4 B5
    # requires unsuccessful control attempts preserved; the rerun's verdict
    # supersedes, and the original file still records the failure. NC26's
    # first run reported THE PATCH DID NOT APPLY because the objective had
    # been dropped from the parameterised table while NC25 was being given its
    # own script -- a stale table, not a weak oracle.
    sweep = verdicts(EV / "B4_nc_sweep.txt", r"^  => (\S+): (.+)$")
    sweep.update(verdicts(EV / "B4_nc_sweep_rerun.txt", r"^  => (\S+): (.+)$"))
    rom = {}
    for f in ("B1_rom_controls.txt", "B2_nc20_control.txt",
              "B4_combat_control.txt", "production_controls.txt",
              "control_manual_cycle.txt", "control_input_gate.txt"):
        rom.update(verdicts(EV / f, r"^  => (\S+): (.+)$"))
        rom.update(verdicts(REPO / "evidence/m2f2-production" / f,
                            r"^  => (\S+): (.+)$"))

    print("CONTROL INVENTORY RECONCILIATION -- 022-E.3 §4 B4")
    print("=" * 78)
    print()
    print("  Five dispositions, each objective in exactly one. Positive")
    print("  qualification evidence is NOT a discriminating negative control")
    print("  and is never counted as one.")
    print()

    # **NC05B IS A SECOND MUTATION FOR NC05, NOT A THIRTIETH OBJECTIVE.**
    # 022-E.3 §4 B3 requires bounded order-construction execution and
    # duplicate-order prevention discriminated SEPARATELY, so NC05 carries two
    # mutations: the nontermination one and the terminating double insert.
    # Counting NC05B as its own objective would inflate the inventory.
    EXTRA_MUTATIONS = {"NC05B": "NC05"}
    # Objectives whose discriminating mutation is a ROM-level control rather
    # than a module patch. §4 B4 wants executed mutations distinguished from
    # positive qualification, and these ARE executed -- just in a built ROM.
    ROM_DISCRIMINATED = {
        "NC13": "cancel_consumes",
        "NC14": "enemy_to_party",
        "NC16": "no_invalidation",
        "NC17": "newform_always_raised (combat driver)",
        "NC18": "edge_on_refusal_only",
        "NC20": "presentation_advances",
    }
    executed, prevented, positive, reused, outstanding = [], [], [], [], []
    extra = []
    for objective, spec in sorted(nc.OBJECTIVES.items()):
        if objective in EXTRA_MUTATIONS:
            extra.append((objective, EXTRA_MUTATIONS[objective],
                          sweep.get(objective, "NOT EXECUTED"),
                          ",".join(spec[1])))
            continue
        must_fail = spec[1]
        v = sweep.get(objective, "NOT EXECUTED")
        if not must_fail:
            prevented.append((objective, v))
        elif v.startswith("DISCRIMINATING"):
            executed.append((objective, v, ",".join(must_fail)))
        else:
            outstanding.append((objective, v))
    for objective, why in sorted(nc.NOT_APPLICABLE.items()):
        if objective in nc.OBJECTIVES:
            continue
        if objective in ROM_DISCRIMINATED:
            ctrl = ROM_DISCRIMINATED[objective]
            v = rom.get(ctrl.split()[0], "NOT EXECUTED")
            if v.startswith("DISCRIMINATING"):
                executed.append((objective, f"{v} via {ctrl}", "ROM-level"))
            else:
                outstanding.append((objective, f"{v} via {ctrl}"))
        elif "Reconciled by `break_integ" in why or "re-executed" in why:
            reused.append((objective, why))
        else:
            positive.append((objective, why))

    def block(title, rows, fmt):
        print("-" * 78)
        print(f"{title}  ({len(rows)})")
        print("-" * 78)
        for row in rows:
            print(fmt(row))
        print()

    block("1b. ADDITIONAL MUTATIONS FOR AN OBJECTIVE ALREADY COUNTED", extra,
          lambda r: f"  {r[0]:8s} -> {r[1]:6s} must-fail {r[3]:10s} {r[2]}")
    block("1. EXECUTED DISCRIMINATING MUTATIONS, on the production module",
          executed,
          lambda r: f"  {r[0]:8s} must-fail {r[2]:10s} {r[1]}")
    block("2. DEMONSTRABLY PREVENTED CONDITIONS, with a measured reason",
          prevented, lambda r: f"  {r[0]:8s} {r[1]}")
    block("3. REUSED EVIDENCE, revalidated against production", reused,
          lambda r: f"  {r[0]:8s} {r[1][:66]}")
    block("4. POSITIVE QUALIFICATION ONLY -- an OUTSTANDING control obligation",
          positive, lambda r: f"  {r[0]:8s} {r[1][:66]}")
    if outstanding:
        block("5. UNPROVEN -- must be resolved or escalated", outstanding,
              lambda r: f"  {r[0]:8s} {r[1]}")
    else:
        print("-" * 78)
        print("5. UNPROVEN  (0)")
        print("-" * 78)
        print("  none")
        print()

    print("-" * 78)
    print("THE SEVEN-PLUS PRODUCTION CONTROLS")
    print("-" * 78)
    for name in sorted(pc.CONTROLS):
        spec = pc.CONTROLS[name]
        kind = "prevented-condition" if not spec[2] else "discriminating"
        print(f"  {name:22s} {rom.get(name, 'NOT EXECUTED'):34s} ({kind})")
    print()

    total = (len(executed) + len(prevented) + len(reused) + len(positive)
             + len(outstanding))
    print("-" * 78)
    print("TOTALS, DERIVED FROM THE TABLES ABOVE")
    print("-" * 78)
    print(f"  executed discriminating        {len(executed)}")
    print(f"  demonstrably prevented         {len(prevented)}")
    print(f"  reused, revalidated            {len(reused)}")
    print(f"  positive only, OBLIGATION OPEN {len(positive)}")
    print(f"  unproven                       {len(outstanding)}")
    print(f"  TOTAL NC OBJECTIVES            {total}")
    print(f"  production controls            {len(pc.CONTROLS)}")
    print(f"  additional mutations           {len(extra)} "
          f"(counted against an existing objective)")
    ok = (total == 29 and not outstanding
          and all(v[2].startswith("DISCRIMINATING") for v in extra))
    print()
    print(f"VERDICT: {'the 29 NC objectives reconcile with nothing unproven' if ok else 'THE INVENTORY DOES NOT RECONCILE'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
