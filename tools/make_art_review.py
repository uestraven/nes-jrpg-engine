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

#: 020-E §11's ten review states, then 020-D §6's eight scenes, which the
#: Executive has already passed and which are kept so a regression is visible.
WANTED = (
    ("world-battle-iface-command-rowan.png", "command-rowan",
     "COMMAND SELECTION, ROWAN acting -- the cursor is on the command and "
     "ROWAN stands in its READY POSITION, eight pixels toward the enemies. "
     "There is no arrow beside it: the displacement IS the cue"),
    ("world-battle-iface-command-sable.png", "command-sable",
     "SABLE acting -- the BACK row, so the ready position is 200 - 8 and the "
     "row cue is preserved"),
    ("world-battle-iface-command-briar.png", "command-briar",
     "BRIAR acting -- front row"),
    ("world-battle-iface-command-wren.png", "command-wren",
     "WREN acting -- back row"),
    ("world-battle-iface-ability.png", "ability",
     "ABILITY SELECTION. The command list has been REPLACED by the ability "
     "list in the same column and the cursor is in it; there is no second "
     "cursor anywhere"),
    ("world-battle-iface-target-small.png", "target-small",
     "SINGLE-ENEMY TARGETING, a 32x32 grub. The menu cursor is GONE and the "
     "pointer sits off the enemy's RIGHT edge, pointing left at it -- never "
     "behind or underneath the artwork"),
    ("world-battle-iface-target-warden.png", "target-warden",
     "the 64x64 WARDEN targeted"),
    ("world-battle-iface-target-colossus.png", "target-colossus",
     "the 80x80 COLOSSUS targeted"),
    ("world-battle-iface-target-ally.png", "target-ally",
     "ALLY TARGETING. The same artwork MIRRORED, sitting off the member's "
     "left edge and pointing right at it"),
    ("world-battle-iface-all-enemy.png", "all-enemy",
     "ALL-ENEMY targeting -- one pointer per eligible enemy, no menu cursor"),
    ("world-battle-iface-all-ally.png", "all-ally",
     "ALL-ALLY targeting, reached with SELECT from INSIDE target selection "
     "-- 020-E.1 §3. One pointer per occupied party slot"),
    ("world-battle-iface-single-again.png", "single-again",
     "SELECT again returns to single-target, on the SAME enemy the cursor "
     "was on before the toggle -- §3's restoration, at zero extra RAM"),
    ("world-battle-iface-single-only-cursor.png", "single-only",
     "WARD, an ability declared SINGLE-TARGET ONLY. SELECT does nothing and "
     "one pointer remains -- §3's \"only allow toggling for abilities that "
     "support it\""),
    ("world-battle-iface-animation.png", "animation",
     "ACTION ANIMATION. NO selection cursor of any kind: the menu column "
     "carries none and no pointer is on the battlefield"),
    ("world-battle-iface-restored.png", "restored",
     "CURSOR RESTORED after the animation, on the command it was left on"),
    ("world-battle-battle-meadow-grubs.png", "meadow-grubs",
     "FOUR GRUBS in MEADOW -- 020-D's compositing, unchanged"),
    ("world-battle-battle-meadow-mixed.png", "meadow-mixed", "MIXED in MEADOW"),
    ("world-battle-battle-meadow-warden.png", "meadow-warden",
     "THE WARDEN in MEADOW"),
    ("world-battle-battle-meadow-colossus.png", "meadow-colossus",
     "COLOSSUS in MEADOW"),
    ("world-battle-battle-cavern-grubs.png", "cavern-grubs",
     "FOUR GRUBS in CAVERN"),
    ("world-battle-battle-cavern-mixed.png", "cavern-mixed", "MIXED in CAVERN"),
    ("world-battle-battle-cavern-warden.png", "cavern-warden",
     "THE WARDEN in CAVERN"),
    ("world-battle-battle-cavern-colossus.png", "cavern-colossus",
     "COLOSSUS in CAVERN"),
    ("world-battle-battle-menu.png", "menu",
     "the command menu, HP and MP right-aligned"),
    ("world-battle-battle-returned.png", "returned",
     "the exploration frame after returning"),
)
#: Close-ups. (slug, source slug, x, y, w, h, caption)
CLOSEUPS = (
    ("cursor-enemy", "target-small", 56, 44, 64, 40,
     "the pointer at a grub's right edge. A closed black outline separates it "
     "from the grass AND from the enemy -- MEADOW's enemy body is $28 and the "
     "pointer's fill is $27, adjacent NES entries that read as one orange "
     "without it"),
    ("cursor-ally", "target-ally", 144, 24, 72, 40,
     "the same tile MIRRORED beside a party member, pointing right"),
    ("name-highlight", "command-sable", 112, 180, 144, 52,
     "020-E.1 §2's ACTIVE-CHARACTER NAME HIGHLIGHT. SABLE is acting and its "
     "name is yellow; ROWAN directly above it is unaffected, which is the "
     "point -- an attribute quadrant is TWO tile rows, so a palette change "
     "could never highlight one name alone. This is a different colour INDEX "
     "in the same palette, so no attribute byte moves. HP and MP stay in "
     "their standard colour"),
    ("ready-position", "command-rowan", 152, 24, 72, 112,
     "the acting member's READY POSITION. ROWAN and BRIAR are both FRONT "
     "row, assigned the same column -- and ROWAN, which is acting, stands "
     "eight pixels left of it while BRIAR does not. That displacement is the "
     "whole of the active-character cue; §4.1 removed the arrow"),
    ("texture-meadow", "meadow-warden", 24, 48, 96, 88,
     "020-D's compositing, unchanged: the grass stipple runs through the "
     "creature's bounding box"),
    ("texture-cavern", "cavern-warden", 24, 48, 96, 88,
     "the same over stone"),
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

    import hashlib
    rom = REPO / "build" / "jrpg-engine-demo.nes"
    rom_sha = hashlib.sha256(rom.read_bytes()).hexdigest() \
        if rom.exists() else "unknown"
    rev = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                         capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"],
                           capture_output=True, text=True).stdout.strip()

    doc = f"""# M2-D context-sensitive battle interface — review

**Assignment 020-E §11.** The Executive interface review gate. The full
milestone qualification is deliberately **not** run and `release-m2d/` is
deliberately **not** regenerated — §13 defers both until this revision is
approved.

| | |
|---|---|
| source revision | `{rev}` |
| | {"**WITH UNCOMMITTED CHANGES**" if dirty else "clean"} |
| ROM SHA-256 | `{rom_sha}` |
| captures | frames the independent emulator rendered during the authentic `world-battle` item |
| scaling | integer nearest-neighbour — {a.scale}x full frames, 4x close-ups |

---

## Controller instructions

### Reaching the battle scene

| Input | Effect |
|---|---|
| **SELECT held + A** in exploration | enter the battle scene |
| **START** | leave it |

### The command menu

| Input | Effect |
|---|---|
| **UP / DOWN** | move the cursor; wraps both ways |
| **LEFT / RIGHT** | **change the acting party member** — the demonstration controller of §7. It steps through OCCUPIED slots only |
| **A** | choose |
| **SELECT** | change the battlefield environment |
| **B held + SELECT** | change the enemy formation |

### Choosing a target

| Input | Effect |
|---|---|
| **LEFT / RIGHT / UP / DOWN** | move between targets |
| **A** | commit — plays the demonstration animation |
| **B** | cancel back to whichever list this came from |

### Which abilities aim where

`ATTACK` targets one enemy. `MAGIC` and `SKILL` open the ability list, and in
it **FLAME and FROST aim at the enemies while MEND and WARD aim at the
party** — that is how ally targeting is reachable by hand. **SELECT** in the
ability list toggles **all-target**. Nothing is executed: §12 excludes every
mechanic.

---

## §4 — one cursor system, and only ever one cursor

| phase | acting member | the only visible cursor |
|---|---|---|
| command selection | ready position | the selected command |
| ability selection | ready position | the selected ability |
| single-enemy targeting | ready position | a pointer at that enemy |
| single-ally targeting | ready position | a pointer at that member |
| all-enemy / all-ally | ready position | a pointer at each eligible target |
| action animation | animation-controlled | **none** |

The menu column **is** whichever list the phase is choosing from: entering the
ability list replaces the command labels in place, and the command cursor is
not merely hidden but absent, because every row is rewritten from `bt_phase`,
`bt_cmd` and `bt_sub` alone. A stale marker is unrepresentable.

The old active-character arrow is **gone** (§4.1) and so is the circular
reticle (§5).

## §5 — the cursor artwork

**One 8 × 8 sprite**, a solid arrowhead, original work. It points **left** by
default — the enemies are on the left — and sits off the enemy's **right**
edge, between it and the party, never behind or underneath the artwork. For an
ally the same tile is drawn **mirrored** (OAM attribute bit 6) off the
member's left edge. One tile serves both directions.

> **On contrast.** The fill is `$27` over a **closed black outline**. The
> first version outlined only the trailing diagonal and was hard to pick out
> beside a grub, because MEADOW's enemy body is `$28` and the fill is `$27` —
> adjacent NES entries that read as one orange at 8 × 8. There is no brighter
> option: all four sprite palettes are `0F <body> 27 0F`, entry 3 is black in
> every one and all four character sheets use it for their outlines, so
> widening the shape and closing the outline was the only lever.

## 020-E.1 §2 — the active character, by NAME HIGHLIGHT

The acting member's name in the status panel is **yellow**; every other name
and every figure stays white. It transfers the moment you press LEFT or RIGHT.

> **It is a second glyph set, not a palette change, and the hardware decided
> that.** An attribute quadrant is **two tile rows** and the member rows are
> 24–27, so quadrant 24–25 covers ROWAN *and* SABLE — recolouring one name by
> palette would recolour the one below it, which §2 forbids. So the highlight
> is the same shapes at a different colour **index**: 63 glyphs at tiles
> 191–253, inside R1's existing window with two tiles spare. **No attribute
> byte moves.** The UI palette's entry 2 was unused — the frame tiles draw in
> indices 0 and 1 only — so nothing that existed changes appearance.

The 8-pixel ready position is kept as a **secondary** cue. If you meant that
cancelled too, it is a two-line change.

## 020-E.1 §3 — single/all switching inside the cursor

**SELECT** toggles between one target and all eligible targets *without
leaving target selection*. Toggling back lands on the same target you were on.
`ATTACK` is always single-target, and `WARD` is declared single-target-only so
SELECT does nothing there.

## 020-E.2 §2 — the brown graphic is gone

It was the Resonance demonstration mark, and it had three faults at once: it
never expired, it appeared on an unrelated enemy even for ally actions, and
its colour was a dark olive. **020-E.2 removed it from ordinary playback
entirely** — a mark nothing earns cannot be read. The artwork and the
rendering capability are preserved for the functional implementation; nothing
in M2-D sets it.

## §6 — the acting character

The acting member stands **eight pixels toward the enemies**. It is a
presentation offset: `bt_party_x` is never written, so the front/back row
assignment is untouched and the offset applies equally to either row. The
`closeup-ready-position` capture shows ROWAN and BRIAR, both front row, with
only the acting one displaced.

> **§6.2, the status-panel highlight: NOT DONE, and the reason is the
> hardware.** The four member rows are tile rows 24–27 and an attribute
> quadrant is **two tile rows**, so quadrant 24–25 covers ROWAN *and* SABLE
> and quadrant 26–27 covers BRIAR *and* WREN. Highlighting one member by
> palette would recolour its neighbour — precisely the palette-quadrant
> artifact §6.2 says not to introduce — and §6.2 forbids another arrow beside
> the name. So it is omitted and recorded as a limitation, which is what §6.2
> asks for when clean highlighting is not possible.

---

## The measured figures

```
{chr(10).join(figures)}
```

---

## The captures

{chr(10).join(f"### {slug}{chr(10)}{chr(10)}{desc}.{chr(10)}{chr(10)}"
              f"* native — `{n}`{chr(10)}* {a.scale}x — `{s}`{chr(10)}"
              for slug, desc, n, s in rows)}

## Close-ups

{chr(10).join(f"### {slug}{chr(10)}{chr(10)}{desc}.{chr(10)}{chr(10)}"
              f"* 4x — `{n}`{chr(10)}"
              for slug, desc, n in closeups)}

---

## Known limitations

1. **No status-panel highlight** — the attribute-quadrant reason above.
2. **No turn order.** The acting member is chosen with LEFT/RIGHT because
   M2-D has nothing to derive one from; §12 excludes initiative and turns.
3. **Nothing is executed.** Every command reports what it would do.
4. **Four-digit HP and MP**, with the compiler refusing an authored maximum
   over 9999 — carried over from 020-D.
5. **The `major` 65–80 px enemy class is `subject to qualification`**, not
   approved.
6. **The artwork is provisional.**
7. **The full qualification suite has not been run and `release-m2d/` has not
   been regenerated** — §13 defers both.
"""
    (out / "ART_REVIEW.md").write_text(doc)
    (out / "figures.json").write_text(json.dumps(
        {"revision": rev, "dirty": bool(dirty), "scale": a.scale,
         "rom_sha256": rom_sha, "figures": figures}, indent=2) + "\n")
    print(f"review package -> {out}/")
    for p in sorted(out.iterdir()):
        print(f"    {p.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
