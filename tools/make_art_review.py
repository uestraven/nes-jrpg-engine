#!/usr/bin/env python3
"""Assemble the 020-C §8 ARTISTIC REVIEW package.

    python3 -I tools/make_art_review.py --out evidence/m2d-art-review

§8 asks for five named captures, at native resolution AND integer-scaled, plus
the actual dimensions, tile allocations and palette assignments of every
formation. This gathers all of it into one directory.

**THE CAPTURES COME FROM THE MESEN QUALIFICATION RUN**, not from a separate
pass: they are the frames the independent emulator rendered while the authentic
`world-battle` item was passing, so what the Executive looks at is what the
qualification observed. Run `make mesen-qualify` (or `--only world-battle`)
first.

**IT IS NOT THE RELEASE PACKAGE.** 020-C is explicit that the formal
`release-m2d/` must not be regenerated until the revised presentation is
approved, so this tool refuses to write there, and writes no ROM.
"""
import argparse
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
#: Accepted records, and the formal release package §8 defers.
PROTECTED = {"release", "release-demo", "release-engine", "release-m2d"}

#: The five captures §8 names, and what each is evidence OF.
WANTED = (
    ("world-battle-battle-menu.png", "grubs-meadow",
     "FOUR GRUBS in MEADOW -- the two-row, two-column formation of §3, the "
     "high horizon of §5 and the command cursor"),
    ("world-battle-battle-cavern.png", "grubs-cavern",
     "FOUR GRUBS in CAVERN -- the same formation and the same cursor against "
     "the second environment"),
    ("world-battle-battle-formation-mixed.png", "mixed",
     "MIXED -- a 48x48 medium and two 32x32 smalls at three depths, which is "
     "§3's differently sized enemies without overlap"),
    ("world-battle-battle-formation-warden.png", "warden-64",
     "THE WARDEN -- the 64x64 large boss of §4"),
    ("world-battle-battle-formation-colossus.png", "colossus-80",
     "COLOSSUS -- the 80x80 major-boss feasibility case of §4, in its own "
     "background CHR window"),
)
SCALE = 3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="evidence/m2d-art-review")
    ap.add_argument("--shots", default="build/evidence/authentic")
    ap.add_argument("--scale", type=int, default=SCALE)
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    if out.name in PROTECTED:
        raise SystemExit(
            f"refusing to write into {out.name}/: 020-C §8 defers the formal "
            f"release package until the revised presentation is approved")
    shots = pathlib.Path(a.shots)
    out.mkdir(parents=True, exist_ok=True)

    missing = [n for n, _s, _d in WANTED if not (shots / n).exists()]
    if missing:
        raise SystemExit(
            f"missing {len(missing)} capture(s) in {shots}: "
            f"{', '.join(missing)}. Run the Mesen `world-battle` item first; "
            f"these must be frames the qualification actually rendered.")

    rows = []
    for name, slug, desc in WANTED:
        native = out / f"{slug}.png"
        native.write_bytes((shots / name).read_bytes())
        scaled = out / f"{slug}-x{a.scale}.png"
        subprocess.run(
            # **THE WHOLE FRAME, EXPLICITLY.** magnify_png.py's crop defaults
            # to a narrow column -- it was written to magnify an 8-pixel
            # artifact -- so the first version of this tool produced
            # integer-scaled copies of a 32-pixel strip of each capture.
            [sys.executable, "-I", str(HERE / "magnify_png.py"),
             str(native), str(scaled), "--x", "0", "--y", "0",
             "--w", "256", "--h", "240", "--scale", str(a.scale)],
            check=True, capture_output=True)
        rows.append((slug, desc, native.name, scaled.name))

    # ---- the figures, from the ASSET COMPILER rather than retyped ----
    gen = subprocess.run(
        [sys.executable, "-I", str(HERE / "gen_world_assets.py"),
         "--config", "config/engine-demo.json",
         "--resource-root", "assets/world", "--out", "build/generated"],
        cwd=REPO, capture_output=True, text=True, check=True).stdout
    figures = [ln for ln in gen.splitlines()
               if ln.strip().startswith(("battle ", "bg bank", "enemy ",
                                         "formation ", "environment "))
               or ln.lstrip().startswith(("GRUB", "CRAWLER", "WARDEN",
                                          "COLOSSUS"))]

    rev = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                         capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"],
                           capture_output=True, text=True).stdout.strip()

    doc = f"""# M2-D battlefield presentation — artistic review

**Assignment 020-C §8.** This is the **artistic review gate**, not a release.
The formal `release-m2d/` package is deliberately **not** regenerated: §8 says
to stop here until the revised presentation is approved.

| | |
|---|---|
| source revision | `{rev}` |
| | {"**WITH UNCOMMITTED CHANGES**" if dirty else "clean"} |
| captures | frames the independent emulator rendered during the authentic `world-battle` qualification item |
| scaling | integer, {a.scale}x nearest-neighbour — no filtering, so a pixel is a pixel |

---

## What changed, and why

### §3 — formations are two-dimensional

The four-grub line is gone. It is now **two rows and two columns**, the front
pair lower and further left so the arrangement has depth. The mixed formation
places a 48 × 48 and two 32 × 32 at **three** depths with no overlap.

### §4 — the size hierarchy

| class | §4 range | this demonstration | tiles |
|---|---|---|--:|
| small | 16–32 | **GRUB, 32 × 32** | 4 × 4 |
| medium / humanoid boss | 33–48 | **CRAWLER, 48 × 48** | 6 × 6 |
| large | 49–64 | **WARDEN, 64 × 64** | 8 × 8 |
| major | 65–80 | **COLOSSUS, 80 × 80** | 10 × 10 |

Every creature was composed from shapes in **continuous coordinates and
rasterised at its own size**. §4 forbids nearest-neighbour upscaling and this
is not it: a 64 × 64 design carries 64 × 64 worth of detail. Authoring tile by
tile is what made the previous boss read as a rectangle — a silhouette is a
property of the whole figure.

### §5 — a coherent combat surface

**The ground now begins at tile row 6 instead of row 12.** The party's feet
are at y = 56, 84, 112 and 140; the old horizon at y = 96 left the top two
members standing in the sky, which is what you reported. Scenery — clouds,
trees, hills, the cave roof — sits **above** the horizon, behind the combat
area, where it cannot break an enemy silhouette or a targeting indicator.

That boundary was not expressible before. The compiler modelled the
battlefield as two fixed bands changing only at row 12; see the correction
below.

### §5 — the rectangles around the enemies are gone

An enemy is a rectangle of background tiles and **there is no transparency**,
so the question is what the unused part of that rectangle is filled with.
Enemies now stand in the **ground** palette, whose colour 1 is the flat ground
in *both* environments — so the filler is invisible in MEADOW *and* in CAVERN
without a per-environment composited tile set.

### §6 — cancelling ATTACK

B from target selection now returns **straight to the command list** for
ATTACK, ITEM, DEFEND and FLEE, and to the ability list only for MAGIC and
SKILL, which are the only two that opened one.

### §6 — HP *and* MP

The panel showed HP only and the architecture document described that as the
design. The approved interface is restored rather than the document reduced:
the panel's interior is sixteen columns, which is a six-character name, a
four-digit HP and a four-digit MP with a space between each. **Four digits,
not five** — five would not fit twice beside a name — so the asset compiler
refuses a character whose maximum HP or MP exceeds 9999. That is the
outstanding limitation, and it is a compile-time guarantee rather than a
runtime clamp.

### §7 — the attribute-region correction

An attribute **byte** covers a **32 × 32 pixel** region (4 × 4 tiles) and
selects a palette **independently for each of its four 16 × 16 pixel (2 × 2
tile) quadrants**. The compiler previously collapsed that to "the palette is a
function of the tile row, changing only at row 12", which is stricter than the
hardware and is exactly what pinned the horizon down there. The real rule is
now enforced: each 2 × 2 tile quadrant holds one palette, and **any even tile
row or column may be a boundary**.

---

## The measured figures — §8

```
{chr(10).join(figures)}
```

**The figure that binds is simultaneously mapped background CHR, not the
total.** One 2 KiB window is 128 tiles. The four sizes together need more than
that, so a formation declares the window it wants and the compiler packs them:
the three shipped sizes share one, and the 80 × 80 major boss gets its own.
A single-enemy encounter never needs the other enemies' tiles mapped. CHR ROM
was free — units 20–255 were unallocated.

---

## The captures

{chr(10).join(f"### {slug}{chr(10)}{chr(10)}{desc}.{chr(10)}{chr(10)}"
              f"* native — `{n}`{chr(10)}* {a.scale}x — `{s}`{chr(10)}"
              for slug, desc, n, s in rows)}

---

## What to judge

§8 asks for the five captures above and nothing else; the questions still open
are items **2**, **6** and **8** of the validation checklist.

| | |
|---|---|
| **2 battlefield composition** | does the screen read as two sides on one surface? |
| **6 enemy artwork and formations** | do all four sizes read, and does the 64 × 64 Warden have presence now? |
| **8 menu navigation** | is the current selection always obvious, and does cancelling ATTACK land where you expect? |

**On boss size.** Item 6 was a HOLD, not a rejection. The WARDEN is now a real
64 × 64 — four times the area of the thing you judged, which was 32 × 32
however the documents described it. The 80 × 80 COLOSSUS is included so the
next size up can be judged against something rather than argued about.

**The artwork remains provisional.** It establishes no character, setting or
style, and §4's instruction was to author artwork that uses the larger canvas
— not to commission final art.
"""
    (out / "ART_REVIEW.md").write_text(doc)
    (out / "figures.json").write_text(json.dumps(
        {"revision": rev, "dirty": bool(dirty), "scale": a.scale,
         "figures": figures}, indent=2) + "\n")
    print(f"artistic review package -> {out}/")
    for p in sorted(out.iterdir()):
        print(f"    {p.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
