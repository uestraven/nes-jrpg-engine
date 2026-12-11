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

#: 020-D §6: ALL FOUR FORMATIONS IN BOTH ENVIRONMENTS, because composited
#: artwork depends on what is behind it -- the same creature over grass and
#: over a stone floor are different CHR in different banks. Plus the menu,
#: the targeting state and the returned exploration frame.
WANTED = (
    ("world-battle-battle-meadow-grubs.png", "meadow-grubs",
     "FOUR GRUBS in MEADOW -- two rows and two columns, the high horizon, "
     "and the grass texture running continuously THROUGH the creatures' "
     "bounding boxes"),
    ("world-battle-battle-meadow-mixed.png", "meadow-mixed",
     "MIXED in MEADOW -- a 48x48 and two 32x32 at three depths"),
    ("world-battle-battle-meadow-warden.png", "meadow-warden",
     "THE WARDEN in MEADOW -- the 64x64 large boss"),
    ("world-battle-battle-meadow-colossus.png", "meadow-colossus",
     "COLOSSUS in MEADOW -- the 80x80 major-boss case, in its own "
     "background CHR window"),
    ("world-battle-battle-cavern-grubs.png", "cavern-grubs",
     "FOUR GRUBS in CAVERN -- the same formation composited over stone, "
     "with the floor's cracks preserved"),
    ("world-battle-battle-cavern-mixed.png", "cavern-mixed",
     "MIXED in CAVERN"),
    ("world-battle-battle-cavern-warden.png", "cavern-warden",
     "THE WARDEN in CAVERN"),
    ("world-battle-battle-cavern-colossus.png", "cavern-colossus",
     "COLOSSUS in CAVERN -- the 80x80 qualified in the second environment, "
     "which §4 asks for explicitly"),
    ("world-battle-battle-menu.png", "menu",
     "the command menu, with the visible selection cursor and the "
     "right-aligned HP/MP figures"),
    ("world-battle-battle-targeting.png", "targeting",
     "target selection"),
    ("world-battle-battle-returned.png", "returned",
     "the exploration frame after returning"),
)
#: Close-ups §6 asks for: enemy artwork over textured terrain, and near a
#: scenery boundary. (slug, source slug, x, y, w, h)
CLOSEUPS = (
    ("texture-meadow", "meadow-warden", 24, 48, 96, 88,
     "the WARDEN's silhouette against grass. The stipple runs right up to "
     "the creature's edge and through the gaps in its horns and arm -- there "
     "is no rectangle, and no uniform patch where one would have been"),
    ("texture-cavern", "cavern-warden", 24, 48, 96, 88,
     "the same creature over stone. Different CHR, same preservation: the "
     "floor's cracks survive inside its bounding box"),
    ("horizon-meadow", "meadow-grubs", 24, 40, 128, 48,
     "the HORIZON BOUNDARY behind the back-row grubs. Their boxes include "
     "the horizon rim at tile row 6, and the rim is continuous across them"),
    ("horizon-cavern", "cavern-grubs", 24, 40, 128, 48,
     "the same boundary in CAVERN"),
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
    # **CLEAR WHAT WE MANAGE FIRST.** 020-C's capture set had different names,
    # and regenerating left its screenshots beside the new ones -- a reviewer
    # cannot tell a current frame from a superseded one, and the stale names
    # were the ones the previous report referred to.
    for stale in list(out.glob("*.png")) + list(out.glob("*.md")) \
            + list(out.glob("figures.json")):
        stale.unlink()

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

    # ---- the close-ups §6 asks for, at a larger integer scale ----
    shots_by_slug = {slug: out / f"{slug}.png" for _n, slug, _d in WANTED}
    closeups = []
    for slug, src_slug, x, y, w, h, desc in CLOSEUPS:
        dst = out / f"closeup-{slug}.png"
        subprocess.run(
            [sys.executable, "-I", str(HERE / "magnify_png.py"),
             str(shots_by_slug[src_slug]), str(dst),
             "--x", str(x), "--y", str(y), "--w", str(w), "--h", str(h),
             "--scale", "4"],
            check=True, capture_output=True)
        closeups.append((slug, desc, dst.name))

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

    doc = f"""# M2-D battlefield compositing — artistic review

**Assignment 020-D §6.** This is the **artistic review gate**, not a release.
The formal `release-m2d/` package is deliberately **not** regenerated, and the
full milestone qualification deliberately **not** run: §6 says to stop here
until the corrections are approved.

| | |
|---|---|
| source revision | `{rev}` |
| | {"**WITH UNCOMMITTED CHANGES**" if dirty else "clean"} |
| captures | frames the independent emulator rendered during the authentic `world-battle` qualification item |
| scaling | integer nearest-neighbour — {a.scale}x for full frames, 4x for close-ups. No filtering, so a pixel is a pixel |

---

## §3 — the rectangles are gone, and not by colour matching

020-C matched each enemy's filler colour to a flat ground colour. You
confirmed that is a material artistic defect, and it is: it hides the
rectangle only where the ground happens to be that one flat colour, and it
**erases every texture, scenery edge and horizon rim inside the enemy's
bounding box**.

Enemy artwork now carries an **explicit transparency mask** — `.` in the tile
sheet — and the enemy is **composited over the battlefield at build time**.
Three kinds of cell, and only one of them costs anything:

| cell | what it costs | what you see |
|---|---|---|
| **clear** — every pixel transparent | **no tile and no VRAM write** | the battlefield, untouched |
| **opaque** — no pixel transparent | one pattern, shared by both environments | the creature |
| **partial** | one composite per (enemy cell, battlefield tile) pair | the creature with the terrain around it |

So the terrain's texture runs continuously up to and between the creature's
edges, and the horizon rim passes behind it. The close-ups below are the
evidence.

**No runtime compositing, no CHR-RAM, no extra framebuffer** — §4 forbids all
three and none is used. Everything is in ROM, decided by the asset compiler.

### The palette constraint, since §3 asked for it explicitly

An attribute quadrant gives one palette to 16 × 16 pixels, so a composite
has to be drawable in a single four-colour palette. **It always is, and that
is enforced rather than lucky:** the compiler already refuses an enemy unless
every quadrant it covers is *already* its own palette, in *every*
environment. Both sides of a composite are therefore colour indices into the
same four entries, and a composite can never need a fifth colour. An enemy
that crossed a palette boundary would be a **build error**, not a rendering
artifact.

---

## §2 — the figures read as numbers now

`0048` became `  48`. The fields are fixed width and right aligned, unused
positions are the font's space glyph, zero shows a single `0`, and the field
is rewritten whole so a shrinking value cannot leave a stale digit.

**And that paid for the eight-character name.** 020-C spent two of the
panel's sixteen interior columns on separators and could afford only six
characters of name; §2 was right to refuse that as a permanent limitation.
Right-aligned figures put the whitespace *inside* the number instead, so the
layout is now exactly `8 + 4 + 4`, and the roster's original eight-character
contract is intact.

`wtext_dec`, `wtext_dec8` and `wtext_dec16` are **unchanged** — §2 requires
existing behaviour preserved for other callers — and the new right-aligned
entry point is a separate one.

---

## The measured figures — §4 and §6

```
{chr(10).join(figures)}
```

---

## The captures

{chr(10).join(f"### {slug}{chr(10)}{chr(10)}{desc}.{chr(10)}{chr(10)}"
              f"* native — `{n}`{chr(10)}* {a.scale}x — `{s}`{chr(10)}"
              for slug, desc, n, s in rows)}

## Close-ups — §6's textured terrain and scenery boundaries

{chr(10).join(f"### {slug}{chr(10)}{chr(10)}{desc}.{chr(10)}{chr(10)}"
              f"* 4x — `{n}`{chr(10)}"
              for slug, desc, n in closeups)}

---

## What to judge

| | |
|---|---|
| **compositing** | does any enemy still sit in a visible rectangle, in either environment? |
| **texture and scenery** | does the terrain read as continuous behind and between the creatures, including at the horizon? |
| **numeric readability** | do HP and MP read as numbers at a glance? |
| **the 80 × 80** | it is qualified in BOTH environments now. Is its presence right, or should the class change? |

---

## Remaining limitations

1. **HP and MP are four digits.** Party state holds them as 16-bit (0–65535);
   five digits would need 18 of the panel's 16 columns. The asset compiler
   **refuses** a character whose maximum exceeds 9999, so this is a
   compile-time guarantee rather than a runtime clamp — but it is a reduction
   against the stored range, and five-digit figures would need a wider panel
   or two rows per member. Two rows per member does not fit: four members
   from row 23 reaches row 30, which is the attribute table.
2. **An enemy may not cross a palette boundary.** A build error, not an
   artifact — see above.
3. **The `major` (65–80 px) class is `subject to qualification`**, not
   approved. The 80 × 80 works in both environments; nothing about its size
   is an approved decision.
4. **The artwork is provisional.** It establishes no character, setting,
   title or style.
5. **The full milestone qualification has not been re-run and the formal
   release package has not been regenerated** — §6 defers both until these
   corrections are approved.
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
