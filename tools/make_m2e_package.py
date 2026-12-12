#!/usr/bin/env python3
"""Build the M2-E Executive validation CANDIDATE package.

    python3 -I tools/make_m2e_package.py --out release-m2e

ASSIGNMENT 021-C §13. An ISOLATED package written to its own directory.
**`release-m2d/` IS NOW PROTECTED TOO**: §13 forbids modifying it or any
previously accepted release package, so writing into one is a hard error
rather than a warning.

**THIS IS A QUALIFICATION CANDIDATE, NOT AN ACCEPTED RELEASE.** §13 says so in
those words, and the README repeats it, because a package that looked accepted
would be the worst kind of documentation defect: Executive validation has not
begun and 021-D has not been released.

WHAT IT CONTAINS, from §13: the production ROM, its checksum, controller
instructions, the build manifest, and representative captures.

THE CAPTURES COME FROM THE MESEN QUALIFICATION RUN, not from a separate
capture pass: they are frames the independent emulator actually rendered while
the authentic overlay item was passing. What the Executive sees is what the
qualification observed.

**WHY M2-E IS HARD TO SEE AND THE README SAYS SO.** The overlay is a memory
mechanism. Nothing about it is visible when it works -- the correct outcome is
that exploration comes back exactly as it was -- so the package asks the
Executive to look for the ABSENCE of damage after a battle rather than for a
new feature. Pretending otherwise would waste a playtest.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
#: Accepted records. §13 requires every one preserved.
PROTECTED = {"release", "release-demo", "release-engine", "release-m2d",
             "evidence"}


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="release-m2e")
    ap.add_argument("--build", default="build")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    if out.name in PROTECTED:
        raise SystemExit(
            f"refusing to write into {out.name}/: it is an accepted record "
            f"and assignment 021-C §13 requires it preserved")
    build = pathlib.Path(a.build)
    rom = build / "jrpg-engine-demo.nes"
    manifest = build / "jrpg-engine-demo-manifest.json"
    if not rom.exists():
        raise SystemExit(f"{rom} is missing; run `make all` first")

    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rom, out / rom.name)
    if manifest.exists():
        shutil.copy2(manifest, out / manifest.name)
    digest = sha256(rom)
    rev = git("rev-parse", "HEAD")
    short = git("rev-parse", "--short", "HEAD")
    dirty = git("status", "--porcelain")

    # ---- representative captures from the AUTHENTIC qualification run ----
    shots = []
    src = build / "evidence" / "authentic"
    if src.is_dir():
        # THE FILENAMES ARE PREFIXED WITH THE ITEM NAME. `run.py` writes a
        # blob as `<item>-<blob>.png`, so a glob on the blob name alone
        # matches nothing -- which is how the first run of this tool reported
        # "0 capture(s)" while five PNGs sat in the directory.
        for pattern in ("*-overlay-explore-*.png", "*-overlay-battle-*.png"):
            for p in sorted(src.glob(pattern)):
                shutil.copy2(p, out / p.name)
                shots.append(p.name)

    (out / "SHA256SUMS.txt").write_text(
        "\n".join(f"{sha256(p)}  {p.name}"
                  for p in sorted(out.iterdir())
                  if p.suffix in (".nes", ".png", ".json")) + "\n")

    shot_rows = "\n".join(f"| `{n}` | |" for n in shots) or \
        "| *(none: run `make mesen-qualify` first)* | |"

    readme = f"""# M2-E scene overlay — Executive validation CANDIDATE

> **THIS IS A QUALIFICATION CANDIDATE, NOT AN ACCEPTED RELEASE.** Assignment
> 021-C §13. Executive validation has **not** begun, M2-E is **not** closed,
> and 021-D has **not** been released. Nothing here has been merged, tagged or
> published.

**NO COMBAT IS IMPLEMENTED, AND NONE IS MEANT TO BE.** M2-E is a *memory*
milestone. The battle scene is M2-D's, unchanged in behaviour and appearance.

---

## What M2-E actually did, and why it is invisible

M2-E lets the battle scene reuse **288 bytes** of RAM that exploration needs
and a battle does not — the attribute-streaming machinery at `$04A2–$05C1`.
It adds **no new memory at all**: the same bytes carry two names, and which
scene owns them is decided by where control is.

**So when it works, nothing happens.** There is no new feature to look at.
What you are being asked to confirm is an **absence of damage**: that after a
battle, exploration comes back exactly as you left it.

| What to try | What correct looks like |
|---|---|
| Walk somewhere distinctive, enter a battle, leave it | You are on the **same tile**, facing the **same way**, on the same map, with the same scenery |
| Do it near the **right-hand edge** of the big outdoor map | The edge of the world still looks right — no wrong colours in the left-hand strip |
| Leave a battle while **holding a direction** | The player does not lurch or warp; walking resumes normally |
| Enter and leave several battles in a row | Nothing accumulates: no creeping colour errors, no missing characters |
| Press A to talk, then immediately enter a battle | After returning, nothing talks to you by itself |
| Walk around after returning | Scrolling is smooth in all four directions, with no colour seams |

**Known and accepted:** villagers return to their **starting positions** after
a battle, because returning reloads the map. That is existing behaviour from
M1-D.1 and is not an M2-E defect.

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
make all          # every target, including the six test fixtures
make world        # the demonstration ROM alone
make validate     # a complete second build, compared byte for byte
```

The ROM is the one `ld65` wrote; nothing post-processes build output.

**It differs from M2-D's accepted `76f9d9fb…` by design**: the scene-return
boundary is production code. M2-D's accepted artifact is preserved untouched
in `release-m2d/`.

---

## Controls

### In exploration

| Input | Effect |
|---|---|
| D-pad | walk |
| **A** | interact with whatever you are facing |
| **B** | cycle the region of an oversized map |
| **SELECT** | cycle the benchmark population |
| **B held + A** | cycle to the next map |
| **B held + SELECT** | toggle the vertical-blank timing band |

### Entering and leaving a battle

| Input | Effect |
|---|---|
| **SELECT held + A** | enter the battle scene (both buttons on the same frame) |
| **START** | leave the battle and return to exploration |

Entry needs you to be **standing still** — it is refused mid-step, on purpose.

### In the battle scene (M2-D, unchanged)

| Input | Effect |
|---|---|
| D-pad | move the cursor |
| A | confirm |
| B | cancel |
| SELECT | change the environment and formation |
| START | leave |

---

## Representative captures

From the authentic Mesen qualification run — the frames the independent
emulator rendered while the overlay item was passing.

| Capture | Note |
|---|---|
{shot_rows}

`overlay-explore-east-clamp.png` and `overlay-explore-restored-first-frame.png`
are the pair that matters: the same scene before a battle and on the **first
visible frame** after it. Their background pixels are bit-identical.

---

## Checksums

`SHA256SUMS.txt` covers every ROM, capture and manifest in this directory.
"""
    (out / "README.md").write_text(readme)
    print(f"wrote {out}/: ROM {digest[:16]}…, {len(shots)} capture(s), "
          f"revision {short}")
    if dirty:
        print("WARNING: the working tree has uncommitted changes, so the "
              "revision above does not fully describe this ROM")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
