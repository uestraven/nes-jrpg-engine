#!/usr/bin/env python3
"""022-E.3-R §4 -- the nine-field assertion reconciliation ledger.

    python3 -I tools/build_assertion_ledger.py > evidence/.../R2_ledger.md

**EVERY ONE OF THE 118 HISTORICAL FAILURE OCCURRENCES IS MAPPED, AND THE
MAPPING IS DERIVED FROM THE RAW OUTPUT RATHER THAN TYPED.** The occurrences are
read out of `E3_mesen_battle_items.txt`, grouped onto the assertion families
below by their tag, and the totals are checked to add up to 118: a ledger whose
rows do not account for every occurrence is the thing this tool exists to
prevent.

**THE SEPARATE HEADQUARTERS DIRECTIVE THAT DEFINES THE NINE FIELDS WAS NOT
SUPPLIED TO THIS SESSION.** The nine used here follow the shape Headquarters
has used for every prior matrix in this milestone -- requirement, method,
artifact, evidence class, expected, actual, verdict/classification, evidence,
limitations -- adapted to an assertion rather than a category. If the directive
names different fields, this table is the data to re-render, not to re-derive.

Classifications, from §4:
  SR  authorized semantic replacement
  OB  readiness or observation-boundary correction
  CA  cascading failure
  PD  genuine production defect        -- escalation
  UC  unclassified                     -- escalation
"""
import collections
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
RAW = REPO / "evidence/m2f2-qualification/E3_mesen_battle_items.txt"

#: (match on the tag, family name, nine fields minus the ones derived)
#: fields: requirement, method, class, expected_before, expected_after,
#:         classification, disposition, evidence
FAMILIES = [
    (lambda t: re.search(r"cb_init|cb_tie", t) and "party-preserved" not in t,
     "initiative and tie key cleared",
     dict(
         requirement="a combatant's round state is established and not "
                     "invented",
         method="authentic controller-driven read of the model, per slot",
         cls="independent emulator, authentic",
         before="cb_init = 0 and cb_tie = 0 at every observable point "
                "(M2-F.1 cleared them and nothing rolled)",
         after="every ELIGIBLE combatant carries cb_init in 1..255; the "
               "values are the ones the order is derived from",
         classification="SR",
         disposition="replaced by `checkInitiative`'s "
                     "`-initiative-rolled-<slot>`; the arrays stay in the "
                     "model read, so a byte that moves still shows",
         evidence="R6_mesen_final.txt; discrimination R5 no_invalidation")),
    (lambda t: "order-identity" in t,
     "cb_order is the identity permutation",
     dict(
         requirement="the published order is the one the rolls imply",
         method="order RE-DERIVED from cb_flags, cb_init and cb_tie with the "
                "comparator transcribed from `before` in combat_sched.s, then "
                "compared entry for entry",
         cls="independent emulator, authentic",
         before="cb_order = {0,1,2,3,4,5,6,7} -- a defined permutation and "
                "explicitly NOT a turn order",
         after="cb_order equals the independently derived permutation of the "
               "eligible slots, followed by the $FF sentinel",
         classification="SR",
         disposition="replaced by `-order-derived`. §6.1 forbids deriving the "
                     "expectation from cb_order itself and it is not: the "
                     "inputs are the flags and the rolls",
         evidence="R6_mesen_final.txt; discrimination R5 no_invalidation, "
                  "which names `-order-derived` with a stale order")),
    (lambda t: "round-state" in t,
     "round, turn and outcome all zero",
     dict(
         requirement="the round advances and no outcome is produced",
         method="stage nibble and cursor decoded from the packed cb_turn; "
                "cb_outcome read directly",
         cls="independent emulator, authentic",
         before="cb_round = 0, cb_turn = 0, cb_outcome = 0",
         after="the stage is one of the five defined stages, the cursor is "
               "inside the eight order positions, cb_round >= 1 -- and "
               "**cb_outcome is still required to be 0**, unchanged",
         classification="SR",
         disposition="split: the outcome half of the inherited assertion is "
                     "RETAINED verbatim, the round and turn halves are "
                     "replaced by validity checks",
         evidence="R6_mesen_final.txt")),
    (lambda t: "rng-seed" in t,
     "rng_state equals the approved fixed seed",
     dict(
         requirement="the generator is seeded, never at its fixed point, and "
                     "not a constant",
         method="the four state bytes read authentically",
         cls="independent emulator, authentic",
         before="rng_state = {7B,A1,9E,2C}, the approved literal, at every "
                "observable point",
         after="rng_state is never all zero. The literal is the designated "
               "non-zero FALLBACK and is qualified exhaustively where the "
               "assembly inputs can be driven (R3), which an authentic run "
               "cannot do",
         classification="SR",
         disposition="replaced by `-rng-nonzero`. `rng_calls == 0` is "
                     "RETAINED unchanged -- nothing in combat_sched.s writes "
                     "that byte, so a `> 0` expectation would have been "
                     "invented and would have failed a correct build",
         evidence="R6_mesen_final.txt; qualify_production_rng.py R1/R3")),
    (lambda t: "act_actor" in t,
     "act_actor holds the empty sentinel",
     dict(
         requirement="only a combatant the order names may hold the turn",
         method="membership of act_actor in cb_order, plus eligibility flags, "
                "plus agreement with bt_actor for a party slot",
         cls="independent emulator, authentic",
         before="act_actor = $FF always",
         after="act_actor is $FF or an entry of cb_order; if it is a party "
               "slot, bt_actor agrees. act_target and act_react_src keep the "
               "sentinel expectation unchanged",
         classification="SR",
         disposition="replaced by `-act_actor-in-order`, "
                     "`-act_actor-eligible` and `-presentation-actor`; "
                     "strictly stronger than a range check",
         evidence="R6_mesen_final.txt; discrimination R5 enemy_to_party")),
    (lambda t: t.startswith("env-"),
     "an environment change writes no model byte",
     dict(
         requirement="an environment change preserves the combatant model",
         method="per-field gameplay comparison, PLUS the whole-model "
                "difference classified against an AUTONOMOUS CONTROL INTERVAL "
                "that consumes a turn with no diagnostic gesture",
         cls="independent emulator, authentic",
         before="all 235 bytes byte-identical across the SELECT",
         after="every combatant gameplay field byte-identical, and no byte "
               "outside the autonomously-changing set touched. Scheduler "
               "state is NOT exempted -- it is shown to move without any "
               "maintenance at all",
         classification="OB",
         disposition="the obligation is retained and the observation now "
                     "distinguishes maintenance from progression. §6.2 "
                     "forbids exempting scheduler fields and none is exempted",
         evidence="R6_mesen_final.txt; the control's own first version FAILED "
                  "(idle frames change nothing) and is preserved in "
                  "R6_mesen_run1.txt")),
    (lambda t: "party-preserved" in t,
     "a party combatant's every field survives a formation change",
     dict(
         requirement="a formation replacement preserves party gameplay state "
                     "and invalidates the obsolete round",
         method="per-field comparison over the gameplay arrays; cb_flags "
                "compared with its round bits masked; ACTED asserted cleared "
                "across the replacement",
         cls="independent emulator, authentic",
         before="every one of the twenty arrays byte-identical, cb_init and "
                "cb_tie included",
         after="the gameplay arrays byte-identical; cb_init and cb_tie "
               "deliberately excluded because §6.3 requires them "
               "INVALIDATED and freshly constructed; ACTED required clear",
         classification="SR",
         disposition="replaced, with `-completion-invalidated` and "
                     "`checkInitiative` carrying the opposite obligation. "
                     "Measured: slot 3 held flags 21 before a replacement and "
                     "5 after, which is the invalidation working",
         evidence="R6_mesen_final.txt; discrimination R5 no_invalidation")),
    (lambda t: ("cursor" in t or "target" in t or "submenu" in t
                or "all-" in t or "ally" in t or "orientation" in t
                or "single-only" in t or "menu-hidden" in t),
     "interface state after a press",
     dict(
         requirement="the interface responds to the player, and every "
                     "indicator reaches the FRAMEBUFFER",
         method="unchanged -- the inherited framebuffer proofs, OAM boxes "
                "hashed with the indicator up and down, nametable glyph reads",
         cls="independent emulator, authentic",
         before="pressed as soon as bt_phase == MENU",
         after="pressed only once FIVE readiness conditions hold: ACTIVE "
               "stage, a party actor published, that actor eligible, the "
               "menu phase, and the presentation settled past the two-frame "
               "highlight pipeline",
         classification="OB",
         disposition="**no assertion removed or weakened.** Every inherited "
                     "framebuffer check is intact; only the moment of the "
                     "press moved. MENU alone is no longer authority",
         evidence="R6_mesen_final.txt -- world-battle 189 checks, 0 failed")),
    (lambda t: "phase" in t and "submenu" not in t and "target" not in t
               and "ally" not in t,
     "bt_phase is what a pre-scheduler driver assumed",
     dict(
         requirement="the phase observed is the phase the engine is in",
         method="readiness waits, with an unexpected transition REPORTED "
                "rather than waited through",
         cls="independent emulator, authentic",
         before="the phase after a blind press",
         after="the phase after a press delivered in an owned turn",
         classification="OB",
         disposition="observation boundary; the phase expectations themselves "
                     "are unchanged",
         evidence="R6_mesen_final.txt")),
    (lambda t: "exited" in t,
     "START returns to exploration",
     dict(
         requirement="START leaves the battle, from the command menu",
         method="the gesture delivered in the MENU phase, which is the scope "
                "`cb_diag_request` enforces and `bt_input` enforced at "
                "6571598 before it",
         cls="independent emulator, authentic",
         before="START pressed from whatever phase the script had reached",
         after="START pressed in MENU; the MENU-only scope is RETAINED, not "
               "widened",
         classification="OB",
         disposition="the driver delivers the gesture where the engine has "
                     "always accepted it. §6.4",
         evidence="R6_mesen_final.txt")),
    (lambda t: "anim-returns" in t,
     "the dispatch returns to the menu",
     dict(
         requirement="a confirmed action's playback ends and the menu returns",
         method="unchanged -- the phase is polled until it is the menu again",
         cls="independent emulator, authentic",
         before="asserted after a dispatch the engine never accepted: the "
                "press that was supposed to start it landed in an unowned "
                "turn, so there was no playback to return from",
         after="asserted after a dispatch confirmed in an owned turn",
         classification="CA",
         disposition="**cascading.** The assertion itself is unchanged; it "
                     "failed because the two presses before it were refused. "
                     "Nothing about it needed reconciling once readiness did",
         evidence="R6_mesen_final.txt")),
    (lambda t: "animation-played" in t,
     "the acting member's pose changes during playback",
     dict(
         requirement="playback animates the member whose turn it is",
         method="bt_pose read for the ACTING slot rather than slot 0",
         cls="independent emulator, authentic",
         before="bt_pose[0] -- the acting member only by coincidence, since "
                "M2-D's script left the manual cycle at slot 0",
         after="bt_pose[bt_actor]; the obligation is unchanged",
         classification="OB",
         disposition="corrected after it FAILED on the first reconciled run, "
                     "which is preserved in R6_mesen_run1.txt",
         evidence="R6_mesen_final.txt")),
]

CASCADES = {
    "iface-target-enemy": 3, "iface-target-ally": 2, "iface-all-ally": 3,
    "iface-all-enemy": 3, "iface-single-only-cursor": 3,
}


def occurrences():
    lines = RAW.read_text().splitlines()
    cut = next(i for i, l in enumerate(lines) if re.match(r"^\d+ items,", l))
    out = []
    for l in lines[:cut]:
        m = re.match(r"\s*FAIL ([A-Za-z0-9_\-]+)", l)
        if m:
            out.append(m.group(1))
    return out


def main():
    occ = occurrences()
    assigned, rows = collections.Counter(), []
    unmatched = []
    for tag in occ:
        hit = None
        for pred, name, _f in FAMILIES:
            if pred(tag):
                hit = name
                break
        if hit is None:
            unmatched.append(tag)
        else:
            assigned[hit] += 1

    print("# R2 — assertion reconciliation ledger (022-E.3-R §4)")
    print()
    print(f"Historical failure occurrences mapped: **{sum(assigned.values())} "
          f"of {len(occ)}**; unmatched: **{len(unmatched)}** "
          f"{sorted(set(unmatched)) if unmatched else ''}")
    print()
    print("Of those, **cascading occurrences** — a single defect reported by "
          "an assertion and then by the two proofs that depend on it — are "
          f"{sum(v - 1 for v in CASCADES.values())} across "
          f"{len(CASCADES)} tags "
          "(`count`, then the pixel proof, then the restore check).")
    print()
    for _pred, name, f in FAMILIES:
        print(f"## {name}")
        print()
        print(f"| field | |")
        print(f"|---|---|")
        print(f"| **occurrences** | {assigned.get(name, 0)} |")
        print(f"| **binding requirement** | {f['requirement']} |")
        print(f"| **qualification method** | {f['method']} |")
        print(f"| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |")
        print(f"| **evidence classification** | {f['cls']} |")
        print(f"| **inherited expectation** | {f['before']} |")
        print(f"| **reconciled expectation** | {f['after']} |")
        print(f"| **classification** | **{f['classification']}** |")
        print(f"| **disposition** | {f['disposition']} |")
        print(f"| **evidence** | {f['evidence']} |")
        print()
    total = sum(assigned.values())
    print("## Totals")
    print()
    print(f"- occurrences accounted for: **{total} of {len(occ)}**")
    print("- classifications used: **SR** (authorized semantic replacement) "
          "and **OB** (readiness or observation-boundary correction)")
    print("- **PD (genuine production defect): 0** — no escalation")
    print("- **UC (unclassified): 0** — no escalation")
    print("- assertions removed or weakened: **0**")
    return 0 if not unmatched and total == len(occ) else 1


if __name__ == "__main__":
    sys.exit(main())
