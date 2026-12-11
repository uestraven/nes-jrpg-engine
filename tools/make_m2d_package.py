#!/usr/bin/env python3
"""Build the M2-D Executive validation package.

    python3 -I tools/make_m2d_package.py --out release-m2d

ASSIGNMENT 020 §12. An ISOLATED package: it is written to its own directory
and does not touch `release/`, `release-demo/` or `release-engine/`, which are
accepted records of earlier milestones. §2 requires those preserved and this
tool refuses to write into any of them.

WHAT IT CONTAINS, item by item from §12: the demonstration ROM, its SHA-256,
the source revision, build instructions, controller instructions, environment
and formation selection instructions, animation demonstration instructions,
screenshots of representative configurations, known limitations, and the
owner validation checklist.

THE SCREENSHOTS COME FROM THE MESEN QUALIFICATION RUN, not from a separate
capture: they are the frames the independent emulator actually rendered while
the authentic `world-battle` item was passing, so what the Executive sees in
the package is what the qualification observed.
"""
import argparse
import hashlib
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
#: Accepted records. §2 requires them preserved, so writing into one is a
#: hard error rather than a warning.
PROTECTED = {"release", "release-demo", "release-engine", "evidence"}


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
    ap.add_argument("--out", default="release-m2d")
    ap.add_argument("--build", default="build")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    if out.name in PROTECTED:
        raise SystemExit(
            f"refusing to write into {out.name}/: it is an accepted record of "
            f"an earlier milestone and assignment 020 §2 requires it "
            f"preserved")
    build = pathlib.Path(a.build)
    rom = build / "jrpg-engine-demo.nes"
    if not rom.exists():
        raise SystemExit(f"{rom} is missing; run `make world` first")

    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rom, out / rom.name)
    digest = sha256(rom)
    rev = git("rev-parse", "HEAD")
    short = git("rev-parse", "--short", "HEAD")
    dirty = git("status", "--porcelain")

    # ---- the screenshots the QUALIFICATION run produced ----
    shots = []
    src = build / "evidence" / "authentic"
    if src.is_dir():
        for p in sorted(src.glob("world-battle-*.png")):
            shutil.copy2(p, out / p.name)
            shots.append(p.name)

    (out / "SHA256SUMS.txt").write_text(
        "\n".join(f"{sha256(p)}  {p.name}"
                  for p in sorted(out.iterdir())
                  if p.suffix in (".nes", ".png")) + "\n")

    readme = f"""# M2-D battle scene — Executive validation package

**Assignment 020 §12.** This is an **engineering milestone**, and what it
asks you to judge is the battle scene's *composition, readability and
presentation* — not final artwork and not combat.

> **NO COMBAT IS IMPLEMENTED, AND NONE IS MEANT TO BE.** §14 of the
> assignment excludes turns, initiative, damage, enemy AI, magic, skills,
> Resonance resolution, status effects, rewards, random encounters and
> saving. Every command in the menu is navigable and reports what it *would*
> do.

---

## The build

| | |
|---|---|
| ROM | `{rom.name}` |
| **SHA-256** | `{digest}` |
| source revision | `{rev}` |
| | (`{short}`{", WITH UNCOMMITTED CHANGES" if dirty else ""}) |

To rebuild it from source:

```
make all          # builds every target, including the test fixtures
make world        # the demonstration ROM alone
```

The ROM is the one `ld65` wrote; nothing post-processes build output.
`make validate` performs a complete second build and compares byte for byte.

---

## Controls

### In exploration

| Input | Effect |
|---|---|
| D-pad | walk |
| **A** | interact with whatever you are facing |
| **B held + A** | change map |
| **SELECT held + A** | **ENTER THE BATTLE SCENE** |
| B | change region |
| SELECT | change the benchmark population |
| START | reset the diagnostic counters |

**SELECT held + A is the battle trigger.** Hold SELECT, then press A. It is
ignored while you are mid-step between two tiles — that is deliberate, so the
scene is never entered from a half-finished movement.

### In the battle scene

| Input | Effect |
|---|---|
| **UP / DOWN** | move the command cursor (wraps both ways) |
| **A** | choose |
| **B** | cancel — back out of a submenu or of targeting |
| **LEFT / RIGHT** | choose a target |
| **SELECT** (in the menu) | **change the battlefield ENVIRONMENT** |
| **B held + SELECT** (in the menu) | **change the enemy FORMATION** |
| **SELECT** (in a submenu) | toggle **single / all-target** |
| **START** | **leave the battle and return to exploration** |

---

## What to look at

### The battlefield and the two environments

Press **SELECT** in the command menu to switch between:

* **MEADOW** — outdoor: sky, clouds, trees, hills, grass.
* **CAVERN** — enclosed: stone roof, walls, stalagmites, floor.

The name of the current environment and formation is shown in the message
line. Switching recomposes the whole screen, which takes about two frames of
black.

### The three enemy formations

Hold **B** and press **SELECT** to cycle:

* **FOUR GRUBS** — four small enemies in a line.
* **MIXED** — one larger creature and two small ones at different depths.
* **THE WARDEN** — a single 64 × 64 pixel boss.

Enemies are drawn as **background** artwork, not sprites. That is what makes
four party members and a boss this large fit the hardware's 64-sprite limit
at once.

### The four party members

Four **distinct designs**, one per party slot, at 16 × 24 pixels and six
hardware sprites each:

| Slot | Name | Look for |
|---|---|---|
| 0 | ROWAN | a rounded hood and a cloak |
| 1 | SABLE | a conical hat and a staff |
| 2 | BRIAR | a crested helmet and broad shoulders |
| 3 | WREN | a ponytail and a bow |

**Front and back rows** are shown by a horizontal offset: ROWAN and BRIAR
stand nearer the enemies, SABLE and WREN further back. The rows are authored
and cannot be changed in play — assigning them is later work.

The **arrow** marks the acting character. The **diamond** marks the target
you are choosing. The **star** that appears over an enemy after an action is
an illustrative **Resonance mark** — it is drawn, and nothing consumes it.

### The animations

Choose **ATTACK**, pick a target and press **A**. The acting character
advances toward the enemies, plays its pose, and returns. **MAGIC** and
**SKILL** open a submenu and play a casting pose; **DEFEND** plays a guard
pose. The poses authored for each character are: two idle frames, walking,
attacking, casting, defending, taking damage, weakened, knocked out and
victory — the last three are not reachable from the menu, because reaching
them would need combat.

### Returning

Press **START**. You should come back to **exactly** where you were: the same
map, the same tile, facing the same way, with the camera where it was.

**One thing will look different, and it is expected:** NPCs are back on their
authored tiles. Returning from a battle reloads the map, which is exactly
what walking through a door already does.

---

## Screenshots

{chr(10).join(f"* `{n}`" for n in shots) if shots else "* (none captured)"}

These are frames the **independent emulator actually rendered** during the
automated `world-battle` qualification run, not separate captures.

---

## Known limitations

1. **No combat.** Every command reports what it would do and changes
   nothing — not HP, not MP, not experience, not inventory.
2. **The artwork is provisional.** The four character designs, the two
   battlefields and the three enemies are engineering fixtures for judging
   composition. They establish no character, setting, title or style, and
   final artwork is deliberately not commissioned at this milestone.
3. **NPC positions reset** when you return from a battle.
4. **Rows are authored**, not chosen in play.
5. **Knocked-out, weakened and victory poses are not reachable** from the
   menu, because reaching them needs combat.
6. **The battlefield does not scroll** and is not meant to.
7. **No sound.** Audio is a later milestone.

---

## Owner validation checklist

§12 asks you to assess twelve things. Please mark each **PASS** or record what
you saw.

| # | | PASS / observation |
|--:|---|---|
| 1 | **Battle entry presentation** — does the fade into battle read well? | |
| 2 | **Battlefield composition** — enemies left, party right, interface below: does the screen read clearly? | |
| 3 | **Environmental variety** — are MEADOW and CAVERN convincingly different places? | |
| 4 | **Character appearance and identity** — are the four distinguishable at a glance? | |
| 5 | **Front and back row positioning** — is it obvious who is forward? | |
| 6 | **Enemy artwork and formations** — do all three formations read, including the boss? | |
| 7 | **Interface readability** — are the command list and the party status legible? | |
| 8 | **Menu navigation and targeting** — does moving, choosing and cancelling feel right? | |
| 9 | **Animation presentation** — do the advance, pose and return read as an action? | |
| 10 | **Sprite stability and visual artifacts** — any flicker, tearing, dropped or stray sprites? | |
| 11 | **Return to exploration** — do you come back exactly where you left? | |
| 12 | **Overall presentation quality** — is this a foundation worth building combat on? | |

**Anything you record as an observation is a finding, not a complaint.** The
project's practice is that a defect found by playing outranks a passing
automated check — the one-frame sprite flash on map transitions was found
exactly that way, after a full round of automated qualification had passed
over it.
"""
    (out / "M2D_PLAYTEST.md").write_text(readme)
    print(f"M2-D validation package -> {out}/")
    print(f"  ROM     {rom.name}")
    print(f"  sha256  {digest}")
    print(f"  rev     {short}{' (DIRTY)' if dirty else ''}")
    print(f"  shots   {len(shots)}")
    for p in sorted(out.iterdir()):
        print(f"    {p.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
