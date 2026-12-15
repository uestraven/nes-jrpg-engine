#!/usr/bin/env python3
"""Build the M2-F.2 PROPOSED Executive validation candidate package.

    python3 -I tools/make_m2f2_package.py --out release-m2f2-candidate

ASSIGNMENT 022-E.3 §10. An isolated package in its own directory; every
accepted release and every prior candidate package is PROTECTED and writing
into one is a hard error.

**THIS IS A PROPOSAL, NOT A VALIDATION.** §10 is explicit: Executive
validation may not begin before Headquarters technical acceptance of this
qualification. The package exists so that validation *can* begin the moment
acceptance is given, not so that it begins now.

**WHAT IS DIFFERENT ABOUT M2-F.2, AND WHY THE CHECKLIST LOOKS NOTHING LIKE
M2-F.1's.** M2-F.1 established 235 bytes nothing read, so its honest ask was a
confirmation of sameness. M2-F.2 is the first stage in this milestone with
**behaviour a player can see**: the battle now runs rounds, and who acts is
decided by a seeded initiative order rather than by the player's left and
right. So the checklist asks for observation, not for sameness -- while
stating plainly, in the places a reader would otherwise fill the gap from
imagination, that **no action has an effect**: nothing takes damage, nothing
is healed, nothing is defeated, no enemy decides anything, and there is no
victory, defeat or reward.

The capture-attribution logic is imported from `make_m2f1_package.py` rather
than copied. It has already been wrong twice -- mtime attribution, then an
mtime guard `make validate` defeats -- and a second copy is how a packager
would quietly start citing another build's frames again.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from make_m2f1_package import collect_captures, sha256  # noqa: E402

#: Accepted records and prior candidate packages. Every one preserved.
#: **AND THE PREVIOUS M2-F.2 CANDIDATE JOINED THE LIST IN 022-E.3-R2.** §11
#: forbids overwriting any previous candidate, and `release-m2f2-candidate/`
#: describes `4e186eeb...`; the accounting correction is a NEW artifact
#: identity and gets its own directory.
PROTECTED = {"release", "release-demo", "release-engine", "release-m2d",
             "release-m2e", "release-m2f-candidates", "release-m2f1-candidate",
             "release-m2f2-candidate", "release-m2f2-candidate-r2",
             "release-m2f2-candidate-r3", "release-m2f2-candidate-r4",
             "release-m2f2", "evidence"}

#: The accepted M2-F.1 artifact, which this build must NOT be mistaken for
#: and must NOT replace. 022-E.3 §12.
M2F1_ROM = ("d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe")


def git(*args):
    try:
        return subprocess.run(("git", "-C", str(REPO)) + args,
                              capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


FINAL_HEADER = """# M2-F.2 initiative and individual turns — FINAL RELEASE PACKAGE

> **TECHNICAL PRODUCTION ACCEPTANCE: GRANTED.**
> **EXECUTIVE REVALIDATION OF R4: PASSED, 7 of 7 -- APPROVED.**
> (M2-F.2 itself was validated 13 of 13; this is the refinement's own
> focused revalidation, EV-H01 through EV-H07.)
>
> **PENDING FINAL HEADQUARTERS ADMINISTRATIVE CLOSURE.** M2-F.2 is **not**
> closed, **not** merged, **not** tagged and **not** published, and no
> milestone tag exists. This package is the accepted artifact and its
> record, prepared for that closure decision.

**NO COMBAT MECHANIC EXISTS, AND NONE IS AUTHORISED.** Nothing takes
damage, nothing is healed, no enemy decides anything, and there is no
victory, defeat, reward or drop. M2-F.2 added **who acts, in what order,
and when the round ends** — the schedule, not the actions it schedules.

## Artifact identities

| | |
|---|---|
| ROM | `jrpg-engine-demo.nes`, **{size} bytes** |
| **ROM SHA-256** | `{digest}` |
| PRG SHA-256 | `{prg}` |
| CHR SHA-256 | `{chrsum}` |
| **production-source revision** | `{src_rev}` |

A clean isolated build of that revision reproduces the ROM, PRG **and**
CHR byte-identically.

## Technical acceptance summary

| | |
|---|---|
| regression gate | **1,437 / 1,437 PASS** — zero failures, errors, skips, missing, duplicated or unexpected identities, and zero nonterminal outcomes |
| independent emulator (Mesen, authentic) | **1,181 checks, 0 failures** across three inherited items |
| acceptance matrices | **P01–P11 satisfied · I01–I42 PASS · QF01–QF18 PASS · RC01–RC14 PASS** |
| negative controls | **NC01–NC29 reconciled, nothing unproven**; the RNG counter-removal control discriminating on both halves |
| resources | bank 4 **2,750 B** -- 23 of the 33 bytes recovered by removing the ready displacement remain unspent; bank 5, bank 63, zero page, BSS, the combat overlay and CHR all unmoved; RAM verdict **HELD** |
| timing | **0 missed deadlines**; water-vblank minimum **109 cycles**, 0 of 1,308 writes outside vblank |

## Executive validation record

All seven refinement items **PASS -- Approved**: initial battle
presentation · first-turn ownership · resting formation · command and action
presentation · successive turns · battle diagnostics · battle restoration.

**Defect M2F2-PRES-001 is CLOSED.** The R3 result of 6 of 7 is retained as the
historical record and is not overwritten.

## Known limitations

| | |
|---|---|
| no combat mechanic | damage, healing, status effects, enemy AI, victory, defeat and rewards are all deferred |
| enemy turns are a placeholder | released in **1–4 frames (17–67 ms)**, with no creature action — measured, and not a timer |
| enemy figures | provisional and unbalanced; no balance parameter is authorised |
| `rng_calls` | one byte, wrapping every sixteen full rounds, by contract |
| timing figures | **sampled** maxima and minima, not transferable allowances |
| the acting-member cue | the highlighted NAME alone -- 022-E.7 removed the automatic forward step and 020-E §4.1 had already removed the arrow |
"""

README = """# M2-F.2 initiative and individual turns — PROPOSED Executive \
validation candidate

> **THIS IS A PROPOSAL AND VALIDATION HAS NOT BEGUN.** Assignment 022-E.3 §10
> and §13: the proposed candidate and checklist are prepared for Headquarters,
> and Executive validation may not start before Headquarters accepts the
> technical qualification. M2-F.2 is **not** closed, **not** merged, **not**
> tagged and **not** published.

**NO COMBAT MECHANIC EXISTS, AND NONE IS AUTHORISED.** Nothing takes damage,
nothing is healed, no enemy decides anything, and there is no victory, defeat,
reward or drop. What M2-F.2 added is **who acts, in what order, and when the
round ends** — the schedule, not the actions it schedules.

---

## What changed, in one paragraph

A battle now runs **rounds**. On entry the engine seeds a random number
generator from the frame counter, rolls an initiative value for every
participating combatant, sorts them into an order, and grants the turn to one
at a time. The acting party member is the one whose **name is highlighted in
the status panel**, and the selection interface belongs to that member and no
other. Confirming an action plays the existing animation, ends that turn and
grants the next; an enemy's turn passes by itself after a brief placeholder
delay. When everyone has had a turn the round ends and a new order is rolled.
Because the seed comes from the frame counter, **the order differs from battle
to battle**.

**The player can no longer choose who acts.** The left/right actor cycle M2-D
used to demonstrate the highlight is retired: the schedule owns that now.

---

## The checklist

Twelve things to look at. For each, what correct looks like is in the right
column; anything else is the finding.

| # | What to do | What correct looks like |
|---|---|---|
| 1 | **Battle entry.** Stand still in exploration and press **SELECT held + A** | The M2-D battle scene you accepted appears: same battlefield, creatures, panel and colours. One party member's **name is highlighted in yellow** and the command list is waiting for that member |
| 2 | **Individual acting-member progression.** Pick a command and confirm it, then watch | The animation plays as before, then the turn passes: the highlight **moves to another member** and the command list is waiting again. One member acts at a time, never two |
| 3 | **Initiative-driven party order.** Note who acts first; leave the battle and enter a new one several times | The **first actor is not always the same member**, and the order within a round varies between battles. It is not the party's listed order and it is not the one you chose last time |
| 4 | **Command and target responsiveness.** Move the cursor through the command list, enter the ability list, choose a target with the d-pad | Exactly as responsive as M2-D: the cursor moves immediately, the labels change when you enter the ability list, and the battlefield pointer follows the d-pad |
| 5 | **Cancellation without turn consumption.** Enter the ability list or the targeting step and press **B** to back out — repeatedly | You come back to the command list **with the same member still acting**. Cancelling never passes the turn and never skips anybody |
| 6 | **Active-member highlight, and nobody stepping forward.** Watch the party as the turn passes | The highlight is on **exactly one** name at a time, and **nobody moves**: every member stays at its authored position, including the one whose turn it is. 022-E.7 removed the automatic forward step, so the highlighted name is the whole cue. A member stepping forward while merely choosing is the finding |
| 7 | **Existing action playback.** Confirm an action and watch it through | The same animation M2-D played, the same length. **Nothing takes damage and no number changes** — there is no damage mechanic, so the figures in the panel stay exactly where they are |
| 8 | **Enemy placeholder progression.** When the turn passes to a creature, do nothing | **You will almost certainly see nothing at all, and that is correct.** A creature's turn is released by the scheduler in the same breath it is granted — **measured at 1 to 4 frames, about 17–67 ms, typically 2 frames** across 32 observed enemy turns — so there is no pause to watch and no timer behind it. What you should see is the highlight moving on to the next **party** member without the creature acting, choosing or attacking: there is no enemy behaviour to observe. Your input does nothing during those frames, on purpose |
| 9 | **Continuous round progression.** Keep confirming actions, round after round, for a few minutes | It keeps going indefinitely. Every member gets a turn in each round, the order is re-rolled between rounds, and nothing stalls, repeats a member twice in one round, or stops granting turns |
| 10 | **Environment and formation diagnostics.** Press **SELECT** to change the environment; press **B held + SELECT** to change the formation | The backdrop changes, or the creatures change, as in M2-D. A **formation** change starts a fresh round — the highlight returns to a first actor — because the combatants are different creatures. An **environment** change does not disturb the round in progress |
| 11 | **Battle exit and exploration restoration.** Press **START** to leave, then walk around | Exploration comes back as you left it: same map, same position, same facing, water still animating. Leaving works from the command list |
| 12 | **Repeated battles and visible stability.** Enter and leave several battles, changing formation and environment in each | Nothing accumulates: no leftover highlight, no creature from a previous formation, no wrong colours, no member stuck forward, no stall. Each battle begins cleanly |

**Known and accepted, unchanged from earlier milestones:** villagers return to
their starting positions after a battle, because returning reloads the map;
and **SELECT in exploration still cycles the diagnostic benchmark
populations**, which is inherited behaviour carried forward as a maintenance
obligation rather than a defect.

---

## What is deliberately absent

| | |
|---|---|
| damage, healing, any HP change | no mechanic applies one; M2-F.3 and later |
| functional enemy AI | the AI class is recorded in the ROM and **nothing dispatches on it**. An enemy turn is a timed placeholder |
| victory, defeat, outcomes | **M2-F.7**; not authorised |
| rewards and drops | M2-F.6; not authorised |
| statuses doing anything | the bytes exist and nothing reads them |
| the visual damage reaction | deferred to M2-F; `bt_ehit` is written and never read |
| a balanced encounter | every enemy figure is a **provisional, unbalanced placeholder**. No balance parameter has Headquarters authorisation |

The order is produced by a seeded generator and an agility-weighted roll. It
is **not** tuned, and the fact that a fast member tends to act earlier is the
mechanism working, not a balance decision.

---

## The build

| | |
|---|---|
| ROM | `jrpg-engine-demo.nes` |
| **SHA-256** | `{digest}` |
| production-source revision | `{src_rev}` |
| package revision | `{rev}` |
| build manifest | `jrpg-engine-demo-manifest.json` |
| working tree | {tree} |

To rebuild from source:

```
make all          # every target, including the test fixtures
make world        # the demonstration ROM alone
make validate     # a complete second build, compared byte for byte
```

The ROM is the one `ld65` wrote; nothing post-processes build output.

**The accepted M2-F.1 artifact `d0f4dab7…` is preserved untouched** in
`release-m2f1-candidate/`, together with every earlier accepted package in
`release/`, `release-demo/`, `release-engine/`, `release-m2d/` and
`release-m2e/`. This ROM does not replace any of them.

---

## Controls

### In exploration

| Input | Effect |
|---|---|
| D-pad | walk |
| **A** | interact with whatever you are facing |
| **B** | cycle the region of an oversized map |
| **SELECT** | cycle the benchmark population *(diagnostic, inherited)* |
| **B held + A** | cycle to the next map |
| **B held + SELECT** | toggle the vertical-blank timing band |

### Entering and leaving a battle

| Input | Effect |
|---|---|
| **SELECT held + A** | enter the battle scene (both buttons on the same frame) |
| **START** | leave the battle and return to exploration |

Entry needs you to be **standing still** — it is refused mid-step, on purpose.

### In the battle scene

| Input | Effect |
|---|---|
| D-pad | move the selection cursor, or the target pointer |
| A | confirm |
| B | cancel, without passing the turn |
| **SELECT** | change the environment |
| **B held + SELECT** | change the formation — which starts a fresh round |
| START | leave |

**LEFT and RIGHT no longer change who is acting.** That was M2-D's
demonstration of the highlight; the initiative order decides it now.

---

## Captures

From the authentic Mesen qualification run — frames the independent emulator
actually rendered while the item was passing, not a separate capture pass.
Each is attributed by the **ROM hash its own run recorded**.

| file | what it shows |
|---|---|
{shot_rows}

---

## What this package is not

It is not a release, not a merge, not a tag and not a publication, and it is
not an Executive validation. It is a ROM, its checksum and a checklist,
prepared for Headquarters to release into validation if and when the technical
qualification is accepted.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="release-m2f2-candidate")
    ap.add_argument("--build", default="build")
    ap.add_argument("--evidence",
                    help="the Mesen evidence directory, if not <build>/evidence")
    # **`explore-` JOINED THE DEFAULT IN 022-E.11 §6.** Three exploration
    # captures the overlay item renders -- after-streaming, the eastern clamp
    # and the restored first frame -- were attributable to the ROM and
    # EXCLUDED by this filter, which is the "three missing exploration-related
    # framebuffer captures" the documentary disposition names. They were never
    # lost; they were never selected.
    ap.add_argument("--capture-keys",
                    default="combat-,battle-,iface-,sched-,scheduler-,explore-",
                    help="substrings a capture name must contain")
    ap.add_argument("--source-revision", default="e5b4bd3",
                    help="the revision production sources last changed at")
    ap.add_argument("--final", action="store_true",
                    help="022-E.5 §7: the FINAL release package -- Executive "
                         "validation has passed, and the record says so, "
                         "pending final Headquarters administrative closure")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    if out.name in PROTECTED:
        raise SystemExit(
            f"refusing to write into {out.name}/: it is an accepted record "
            f"or a prior candidate package, and must be preserved")
    build = pathlib.Path(a.build)
    rom = build / "jrpg-engine-demo.nes"
    manifest = build / "jrpg-engine-demo-manifest.json"
    if not rom.exists():
        raise SystemExit(f"{rom} is missing; run `make world` first")

    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rom, out / rom.name)
    if manifest.exists():
        shutil.copy2(manifest, out / manifest.name)
    digest = sha256(rom)
    if digest == M2F1_ROM:
        raise SystemExit(
            "this ROM IS the accepted M2-F.1 artifact; the build directory "
            "holds the wrong build and packaging it as an M2-F.2 candidate "
            "would misattribute an accepted record")
    rev = git("rev-parse", "HEAD")
    # The package's own output is not a dirty source tree -- the first run of
    # the M2-F.1 tool reported `dirty: true` because it had just written the
    # directory it was asked to write.
    dirty = "\n".join(
        ln for ln in git("status", "--porcelain").splitlines()
        if ln[3:].strip().strip('"').split("/")[0] != out.name)

    shots, foreign, orphan = collect_captures(
        pathlib.Path(a.evidence) if a.evidence else build / "evidence",
        out, digest, a.capture_keys.split(","))


    shot_rows = "\n".join(f"| `{n}` | |" for n in shots) or (
        f"| *(none: {foreign} capture(s) in the evidence directory were "
        f"rendered from a DIFFERENT ROM and are excluded. Run "
        f"`make mesen-qualify` against THIS ROM.)* | |" if foreign else
        "| *(none: run `make mesen-qualify` first)* | |")

    readme = README.format(
        digest=digest, rev=rev, src_rev=a.source_revision,
        tree=("**clean**" if not dirty else
              "**has uncommitted changes** at packaging time"),
        shot_rows=shot_rows)
    if a.final:
        # 022-E.5 §7: the candidate banner is replaced, because validation has
        # happened. Everything below the first rule is KEPT -- the checklist
        # becomes the record of what was validated rather than a request.
        _, _, rest = readme.partition("\n---\n")
        readme = FINAL_HEADER.format(
            digest=digest, src_rev=a.source_revision,
            prg=sha256(build / "jrpg-engine-demo.prg"),
            chrsum=sha256(build / "jrpg-engine-demo.chr"),
            size=f"{(out / rom.name).stat().st_size:,}") + "---\n" + rest
    (out / "README.md").write_text(readme)
    (out / "PACKAGE.json").write_text(json.dumps({
        "milestone": "M2-F.2",
        "status": (
            "FINAL RELEASE PACKAGE -- technical production acceptance granted "
            "and Executive functional validation PASSED 13/13 with no "
            "observations. PENDING FINAL HEADQUARTERS ADMINISTRATIVE CLOSURE: "
            "not closed, not merged, not tagged, not published"
            if a.final else
            "PROPOSED Executive validation candidate; Executive validation "
            "has NOT begun and may not begin before Headquarters technical "
            "acceptance; not closed, not merged, not tagged, not published"),
        "assignment": "022-E.5 §7" if a.final else "022-E.3 §10",
        "executive_validation": ({
            "verdict": "PASS", "items_passed": 13, "items_total": 13,
            "observations": 0,
            "artifact_provenance": "evidence/m2f2-closure/A_provenance.txt",
        } if a.final else None),
        "prg_sha256": sha256(build / "jrpg-engine-demo.prg"),
        "chr_sha256": sha256(build / "jrpg-engine-demo.chr"),
        "rom": rom.name,
        "sha256": digest,
        "production_source_revision": a.source_revision,
        "package_revision": rev,
        "dirty": bool(dirty),
        "protected_m2f1_rom": M2F1_ROM,
        "is_not_the_protected_m2f1_rom": digest != M2F1_ROM,
        "captures": shots,
        "captures_excluded_foreign_rom": foreign,
        "captures_unattributable": orphan,
        "combat_mechanics_implemented": False,
        "mechanics_absent": ["damage", "healing", "enemy AI", "victory",
                             "defeat", "rewards", "status effects",
                             "visual damage reaction"],
        "checklist_items": 12,
    }, indent=2) + "\n")
    # **THE MANIFEST IS WRITTEN LAST, AND IT COVERS THE PROSE TOO.** 022-E.5
    # §7 asks for the package manifest to be verified independently of the
    # required-content inventory, and doing that caught two defects this line
    # fixes. The manifest used to be written BEFORE `PACKAGE.json`, so its
    # entry for that file was the PREVIOUS run's hash -- stale in every
    # package this tool has produced. And the filter was `.nes`, `.png`,
    # `.json`, so `README.md` -- the document the package is about, and the
    # one carrying the Executive record -- was never checksummed at all.
    # Earlier packages are PROTECTED records and are deliberately NOT
    # regenerated; the defect is recorded against them instead.
    (out / "SHA256SUMS.txt").write_text(
        "\n".join(f"{sha256(f)}  {f.name}"
                  for f in sorted(out.iterdir())
                  if f.is_file() and f.name != "SHA256SUMS.txt") + "\n")

    print(f"wrote {out}/ -- ROM {digest[:16]}..., {len(shots)} capture(s)")
    if foreign:
        print(f"  {foreign} capture(s) EXCLUDED: their run recorded a "
              f"different ROM hash, so they are another build's frames and "
              f"may not be cited as this build's evidence")
    if orphan:
        print(f"  {orphan} PNG(s) have no item record beside them and "
              f"therefore cannot be attributed to any ROM at all")
    if dirty:
        print("  NOTE: the working tree has uncommitted changes, and the "
              "README says so")


if __name__ == "__main__":
    main()
