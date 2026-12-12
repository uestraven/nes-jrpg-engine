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

**WHY THERE ARE NOW SEVEN AND NOT THREE.** The first package carried the
command menu, the targeting state and the returned exploration frame. The
Executive's playtest returned item 2 (battlefield composition) as FAIL, item 8
(menu navigation) as FAIL and item 6 (enemy artwork and formations) as HOLD --
and none of those three can be judged from that trio: two of them are about
artwork the trio never shows. The re-review assignment asks for evidence of
the command menu with a visible indicator, the targeting state, all THREE
formations and the returned frame, which is six; the seventh is the second
battlefield, because the assignment also requires the selection indicator be
obvious against CAVERN as well as MEADOW. Every one is a frame the
qualification run rendered, so the package did not grow by adding captures --
it grew by keeping more of what the run already produced.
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
| **UP / DOWN** | move the selection cursor (wraps both ways) |
| **LEFT / RIGHT** | **change the acting party member** — occupied slots only |
| **A** | choose |
| **B** | cancel — back to whichever list you came from |
| **SELECT** *while choosing a target* | **toggle single / all targets**, where the ability allows it |
| **SELECT** in the command menu | change the battlefield **ENVIRONMENT** |
| **B held + SELECT** in the command menu | change the enemy **FORMATION** |
| **START** | **leave the battle and return to exploration** |

**ONE CURSOR, AND IT FOLLOWS WHAT YOU ARE CHOOSING.** It marks the selected
command; choosing MAGIC or SKILL replaces the command list with the ability
list and the cursor moves into it; choosing a target hides the menu cursor
entirely and puts a pointer beside the target. During an action animation
there is no cursor at all. Two selection cursors are never on screen together.

**THE ACTING MEMBER IS THE ONE WHOSE NAME IS YELLOW**, and it also stands
eight pixels forward. Press LEFT or RIGHT to hand the turn to another member.

**WHICH ABILITIES AIM WHERE.** `ATTACK` targets one enemy. In the ability
list, **FLAME and FROST aim at the enemies** and **MEND and WARD aim at the
party**. `WARD` is single-target only, so SELECT does nothing on it — that is
deliberate.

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
* **THE WARDEN** — a single boss, **four tiles square: 32 × 32 pixels**.

All three face **right**, toward the party. They were front-facing in the
previous build and that is the defect you reported.

Enemies are drawn as **background** artwork, not sprites. That is what makes
four party members and a boss this large fit the hardware's 64-sprite limit
at once.

> **ON THE BOSS'S SIZE, WHICH YOU PUT ON HOLD.** You wrote that it "actually
> feels small but it could be the forward-facing defect throwing me off".
> Investigating that found a documentation error rather than a judgement
> error: **every earlier statement of the boss's pixel size was wrong by a
> factor of two in each axis.** A `tiles` entry is one 8 × 8 tile, so the
> four-by-four WARDEN is 32 × 32 pixels and covers a QUARTER of the area the
> documents claimed. Your impression was correct and the figure was not.
> **No dimensional change has been made** — the assignment authorises none —
> and the mass has been redistributed within the same four-by-four box
> instead. If it still lacks presence, that is now a size decision to take
> with the real number in front of you.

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

There is no arrow beside the acting character and no Resonance mark: the
acting member is identified by its **yellow name** and its forward stance, and
the premature Resonance indicator was removed. The only battlefield indicator
is the **pointer beside the target you are choosing**.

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

## What changed since your playtest

Only two things, and both are presentation:

1. **The enemies now face right, toward the party.** All three designs were
   redrawn in profile. Investigating the report also found that the enemy
   body colour was the same palette entry as the MEADOW sky — so the
   creatures were literally invisible against it and what you were reading as
   a front-facing face was the **black negative space around them**, two
   white eye dots included. The body is now a colour that differs from both
   battlefields' backgrounds.
2. **The command menu has a visible cursor** — a `>` immediately left of the
   current command. It moves with UP and DOWN, wraps both ways, and stays
   where it is while you are choosing a target or inside a submenu. It is a
   background character rather than a sprite, so it is a different kind of
   thing from the acting-character arrow, the targeting diamond and the
   Resonance mark, all three of which are sprites.

Nothing else was touched: no combat, no new mechanic, no layout change, no
party or formation change, no new RAM.

---

## Known limitations

1. **No combat.** Every command reports what it would do and changes
   nothing — not HP, not MP, not experience, not inventory. There is no turn
   order, which is why the acting member is chosen with LEFT and RIGHT.
2. **No visual damage reaction.** Deferred to a later milestone along with
   functional damage processing.
3. **The artwork is provisional.** The four character designs, the two
   battlefields and the three enemies are engineering fixtures for judging
   composition. They establish no character, setting, title or style, and
   final artwork is deliberately not commissioned at this milestone.
4. **NPC positions reset** when you return from a battle.
5. **Rows are authored**, not chosen in play.
6. **Knocked-out, weakened and victory poses are not reachable** from the
   menu, because reaching them needs combat.
7. **The battlefield does not scroll** and is not meant to.
8. **No sound.** Audio is a later milestone.
8. **An enemy occupies a rectangle of background tiles**, and the empty part
   of that rectangle is filled with the battlefield's own palette-1 colour
   rather than being transparent. In MEADOW that is the sky and the fill is
   invisible; in CAVERN it is a dark brown and you may see a faint box
   around each creature. Real transparency is not available to a background
   tile on this hardware without a different palette layout, and that is a
   decision rather than a fix.
9. **Cancelling target selection returns to the ability submenu**, even for
   ATTACK, which never opened one — so a second B press is needed to get back
   to the command list. Found while testing the cursor, left alone because
   the re-review assignment scopes only the two presentation defects, and
   recorded here rather than silently changed.

---

## Owner validation checklist

§12 asks you to assess twelve things. Please mark each **PASS** or record what
you saw.

| # | | PASS / observation |
|--:|---|---|
| 1 | **Battle entry presentation** — does the fade into battle read well? | |
| 2 | **Battlefield composition** — enemies left, party right, interface below: does the screen read clearly? **(RE-REVIEW — was FAIL)** | |
| 3 | **Environmental variety** — are MEADOW and CAVERN convincingly different places? | |
| 4 | **Character appearance and identity** — are the four distinguishable at a glance? | |
| 5 | **Front and back row positioning** — is it obvious who is forward? | |
| 6 | **Enemy artwork and formations** — do all three formations read, including the boss? **(RE-REVIEW — was HOLD)** | |
| 7 | **Interface readability** — are the command list and the party status legible? | |
| 8 | **Menu navigation and targeting** — does moving, choosing and cancelling feel right, and is the current selection always obvious? **(RE-REVIEW — was FAIL)** | |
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
