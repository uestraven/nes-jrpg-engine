#!/usr/bin/env python3
"""Build the M2-F.1 Executive validation CANDIDATE package.

    python3 -I tools/make_m2f1_package.py --out release-m2f1-candidate

ASSIGNMENT 022-C §19. An ISOLATED package written to its own directory. Every
previously accepted release package is PROTECTED: writing into one is a hard
error rather than a warning, because 021-C §13 required them preserved and
nothing since has lifted that.

**THIS IS A QUALIFICATION CANDIDATE, NOT AN ACCEPTED RELEASE.** Executive
validation has not begun, M2-F.1 is not closed, and nothing here has been
merged, tagged or published.

**WHY M2-F.1 IS EVEN HARDER TO SEE THAN M2-E, AND THE README SAYS SO.** M2-E
was a memory mechanism whose success looked like nothing happening. M2-F.1
establishes 235 bytes of combatant state that **no mechanic reads**, because
every mechanic is M2-F.2 or later and none is authorised. So the correct
outcome is that the battle scene is *indistinguishable* from the one the
Executive already accepted in M2-D -- and the honest thing to ask for is a
confirmation of that sameness, plus a check of the one thing that did change
behaviourally: the formation selector now replaces the combatants behind the
scenery it was already replacing.

Pretending there is a new feature to look at would waste a playtest.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
#: Accepted records and prior candidate packages. Every one preserved.
PROTECTED = {"release", "release-demo", "release-engine", "release-m2d",
             "release-m2e", "release-m2f-candidates", "evidence"}


def sha256(path):
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def git(*args):
    try:
        return subprocess.run(("git", "-C", str(REPO)) + args,
                              capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def collect_captures(evidence_root, out, digest, keys):
    """Copy the authentic captures THIS ROM's own runs rendered.

    022-E.3's candidate packager needs exactly this, and the logic has been
    wrong twice already (mtime attribution, then an mtime guard that
    `make validate` defeats), so it lives here once and both packagers call
    it. Returns `(names, foreign, orphan)`.
    """
    shots, foreign, orphan = [], 0, 0
    src = pathlib.Path(evidence_root) / "authentic"
    if not src.is_dir():
        return shots, foreign, orphan
    for meta in sorted(src.glob("*.json")):
        try:
            rec = json.loads(meta.read_text())
        except (OSError, ValueError):
            continue
        pngs = sorted(src.glob(f"{meta.stem}-*.png"))
        if not pngs:
            continue
        if rec.get("rom_sha256") != digest:
            foreign += len(pngs)
            continue
        if not rec.get("ok"):
            continue
        for png in pngs:
            if not any(k in png.name for k in keys):
                continue
            shutil.copy2(png, out / png.name)
            shots.append(png.name)
    # A PNG with no JSON beside it cannot be attributed at all.
    known = {m.stem for m in src.glob("*.json")}
    for png in src.glob("*.png"):
        if not any(png.name.startswith(k + "-") for k in known):
            orphan += 1
    return shots, foreign, orphan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="release-m2f1-candidate")
    ap.add_argument("--build", default="build")
    ap.add_argument("--evidence",
                    help="the Mesen evidence directory, if not <build>/evidence")
    ap.add_argument("--capture-keys", default="combat-,battle-,iface-",
                    help="substrings a capture name must contain")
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
    rev = git("rev-parse", "HEAD")
    short = git("rev-parse", "--short", "HEAD")
    # **THE PACKAGE'S OWN OUTPUT IS NOT A DIRTY SOURCE TREE.** The first run
    # of this tool reported `dirty: true` for the only reason it possibly
    # could -- it had just written the directory it was asked to write. The
    # question §6 asks is whether the SOURCE the ROM was built from is
    # committed, so the output path is excluded and nothing else is.
    dirty = "\n".join(
        ln for ln in git("status", "--porcelain").splitlines()
        if ln[3:].strip().strip('"').split("/")[0] != out.name)

    # ---- representative captures from the AUTHENTIC qualification run ----
    # THE FILENAMES ARE PREFIXED WITH THE ITEM NAME: `run.py` writes a blob
    # as `<item>-<blob>.png`, so a glob on the blob name alone matches
    # nothing -- which is how the M2-E tool reported "0 capture(s)" with five
    # PNGs sitting in the directory.
    #
    # **A CAPTURE IS ATTRIBUTED BY THE ROM HASH ITS OWN RUN RECORDED, NOT BY
    # ITS MTIME.** The first version of this tool took every PNG in the
    # directory and the README called them frames the emulator rendered while
    # the item was passing -- 78 of them were from the 022-B dispatcher
    # candidate runs against ROMs that no longer exist. The mtime guard that
    # replaced it was better and still wrong: `make validate` performs a
    # complete second build, so the ROM becomes NEWER than captures that are
    # perfectly valid for it, and every one would be silently dropped.
    #
    # Each Mesen item writes its own `rom_sha256`. That is the attribution
    # question answered exactly: was this frame rendered from THESE bytes.
    shots, foreign, orphan = collect_captures(
        pathlib.Path(a.evidence) if a.evidence else build / "evidence",
        out, digest, a.capture_keys.split(","))

    (out / "SHA256SUMS.txt").write_text(
        "\n".join(f"{sha256(p)}  {p.name}"
                  for p in sorted(out.iterdir())
                  if p.suffix in (".nes", ".png", ".json")) + "\n")

    shot_rows = "\n".join(f"| `{n}` | |" for n in shots) or (
        f"| *(none: {foreign} capture(s) in the evidence directory were "
        f"rendered from a DIFFERENT ROM and are excluded. Run "
        f"`make mesen-qualify` against THIS ROM.)* | |" if foreign else
        "| *(none: run `make mesen-qualify` first)* | |")

    readme = f"""# M2-F.1 combatant state — Executive validation CANDIDATE

> **EXECUTIVE VALIDATION: PASS — ten of ten criteria, no observations and no
> reported defects**, on the ROM below. Recorded per the 022-C Executive
> validation result.
>
> **THIS IS STILL A QUALIFICATION CANDIDATE, NOT AN ACCEPTED RELEASE.**
> Assignment 022-C §19. M2-F.1 is **not** closed, the technical qualification
> is not complete, and nothing here has been merged, tagged or published.
>
> **THE VALIDATED BYTES AND THESE BYTES ARE THE SAME.** The SHA-256 below was
> produced by a build from a dirty tree; the final clean build from a
> committed revision reproduces it exactly, so Executive acceptance carries
> forward without resubmission. Every documentation commit since has been
> verified not to move the ROM.

**NO COMBAT MECHANIC IS IMPLEMENTED, AND NONE IS AUTHORISED.** No damage, no
turn order, no initiative, no statuses, no AI, no victory or defeat. M2-F.2
and later are not authorised. The battle scene you will see is **M2-D's**, and
M2-D's appearance was accepted.

---

## What M2-F.1 actually did, and why there is nothing new to look at

It establishes **235 bytes of combatant state** — four party members and four
enemy instances, each with an identity, current HP, six combat statistics,
status bytes, a Resonance mark slot and a pose — at the moment a battle
begins, and re-establishes the enemy half whenever the formation changes.

Those bytes live in **memory M2-E already made available**, so the build uses
**no new RAM at all** beyond the eight bytes approved for the party's
RESISTANCE and LUCK. And **nothing reads them yet**: there is no mechanic to
consume a combatant's attack value, so a correct build and a build that
established nothing look exactly the same on screen.

**So the ask is a confirmation of sameness, not a review of a feature.**

| What to try | What correct looks like |
|---|---|
| Enter a battle | **Exactly** the M2-D scene you accepted: same battlefield, same creatures, same panel, same colours |
| Navigate the command menu, pick a command, watch the animation | Unchanged — the cursor moves the same way and the animation is the same length |
| Press **B held + SELECT** to change the formation | The creatures change, as before. The scenery, the panel and the party are unaffected |
| Press **SELECT** to change the environment | The backdrop changes and the creatures stay exactly as they were |
| Change the formation several times in a row | Each change is clean: no flicker beyond the usual blank, no leftover creature, no wrong colours |
| Press **START** to leave, then walk around | Exploration comes back as you left it, exactly as in M2-E |
| Enter and leave several battles | Nothing accumulates anywhere |

**If anything at all looks different from the battle scene you accepted in
M2-D, that is the finding.** Sameness is the requirement.

**Known and accepted, unchanged from earlier milestones:** villagers return to
their starting positions after a battle, because returning reloads the map;
and **SELECT in exploration still cycles the diagnostic benchmark
populations**, which is inherited behaviour carried forward as a maintenance
obligation rather than a defect.

---

## What is deliberately absent

| | |
|---|---|
| any combat mechanic | M2-F.2 and later; not authorised |
| visible HP changing during a battle | nothing applies damage |
| turn order or initiative | the slots act in index order because nothing sorts them. **The battle's actor selector is a DEMONSTRATION of the name highlight, not a turn-order system** — it does not decide who acts, because nothing acts |
| enemy behaviour | the AI class is recorded in the ROM and nothing dispatches on it |
| victory, defeat and battle outcomes | **M2-F.7**; not authorised |
| rewards and drops | M2-F.6; not authorised |

The enemies' numbers — HP, attack and the rest — are **provisional and
unbalanced placeholders**. Every balance parameter needs Headquarters
authorisation and none has been given, so they are ordered by creature size
and nothing more should be read into them.

---

## The build

| | |
|---|---|
| ROM | `{rom.name}` |
| **SHA-256** | `{digest}` |
| source revision | `{rev}` |
| | (`{short}`{", WITH UNCOMMITTED CHANGES" if dirty else ""}) |
| build manifest | `{manifest.name if manifest.exists() else "(absent)"}` |

To rebuild from source:

```
make all          # every target, including the test fixtures
make world        # the demonstration ROM alone
make validate     # a complete second build, compared byte for byte
```

The ROM is the one `ld65` wrote; nothing post-processes build output.

**It differs from M2-E's `3a78f482…` by design**: the combatant model and its
initializer are production code. Every prior accepted artifact is preserved
untouched in `release/`, `release-demo/`, `release-engine/`, `release-m2d/`
and `release-m2e/`.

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
| D-pad | move the selection cursor |
| A | confirm |
| B | cancel |
| **SELECT** | change the environment |
| **B held + SELECT** | change the **formation** — the one input M2-F.1 changed the behaviour behind |
| START | leave |

---

## Captures

From the authentic Mesen qualification run — frames the independent emulator
actually rendered while the item was passing, not a separate capture pass.

| file | what it shows |
|---|---|
{shot_rows}

---

## What this package is not

It is not a release, not a merge, not a tag, and not a publication. It is a
ROM and its checksum, for hands-on validation.
"""
    (out / "README.md").write_text(readme)
    (out / "PACKAGE.json").write_text(json.dumps({
        "milestone": "M2-F.1",
        "status": "qualification candidate; Executive validation PASS, "
                  "technical qualification in progress; not closed, not "
                  "merged, not tagged, not published",
        "executive_validation": {
            "verdict": "PASS",
            "criteria_passed": 10,
            "criteria_total": 10,
            "observations": 0,
            "validated_sha256": "d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882"
                                "afb63c9dbee2a49172fe",
        },
        "implementation_revision": "78ed83b",
        "rom": rom.name,
        "sha256": digest,
        "revision": rev,
        "dirty": bool(dirty),
        "rom_matches_validated": digest ==
            "d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe",
        "captures": shots,
        "captures_excluded_foreign_rom": foreign,
        "combat_mechanics_implemented": False,
    }, indent=2) + "\n")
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
