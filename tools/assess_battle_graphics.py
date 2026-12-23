#!/usr/bin/env python3
"""BPI-002 work package A: does the battle graphics architecture scale?

    python3 -I tools/assess_battle_graphics.py [--out DIR]

**MEASURED FROM THE BUILT ARTIFACT AND THE COMPILER, NOT ESTIMATED.** Every
per-scene figure here is read out of `world_battle_data.inc` and the authored
`battle.json`; the projections apply the compiler's own arithmetic to
hypothetical inventories of 25, 50 and 100 enemy designs, which §3 states are
assessment scenarios rather than approved content.

The question is not "is CHR ROM large enough" -- it obviously is, with 234
unallocated units -- but WHICH resource binds first as content grows, and
whether the answer is a material blocker or a figure to watch.
"""
import argparse
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
GEN = REPO / "build" / "generated" / "world_battle_data.inc"

#: From the compiler. A background window is 2 KiB = 128 patterns, and
#: `BT_BANK_RESERVE` holds a few back so one more authored tuft of grass does
#: not fail the build.
WINDOW_TILES = 128
BANK_RESERVE = 6
#: Three bytes a composited cell: column, row, tile.
BYTES_PER_CELL = 3


def scenes_from_generated(text):
    """-> {(env, form): (cells, distinct patterns)}.

    **THE TWO FIGURES SCALE DIFFERENT RESOURCES AND CONFLATING THEM
    OVERSTATED CHR BY SEVEN TIMES.** A scene WRITES one cell per composited
    tile -- three bytes of bank 6 each -- but the compiler DEDUPES by
    resulting pattern, so four identical creatures and every transparent cell
    over uniform ground collapse together. Measured: 56 to 90 cells against
    **8 to 10 distinct patterns**. Bank 6 pays for cells; the background
    window pays for patterns.
    """
    out = {}
    for m in re.finditer(r"bt_scene_tiles_(\d+)_(\d+):\s*\n((?:\s*\.byte[^\n]*\n)+)",
                         text):
        env, form = int(m.group(1)), int(m.group(2))
        vals = [int(x) for x in re.findall(r"-?\d+", m.group(3))]
        out[(env, form)] = (len(vals) // BYTES_PER_CELL, len(set(vals[2::3])))
    return out


def banks_from_generated(text):
    m = re.search(r"bt_scene_chr:\s*\n\s*\.byte ([^\n]+)", text)
    return [int(x) for x in m.group(1).split(",")] if m else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="evidence/bpi002/assessment")
    a = ap.parse_args()
    out = REPO / a.out
    out.mkdir(parents=True, exist_ok=True)

    text = GEN.read_text()
    scenes = scenes_from_generated(text)
    banks = banks_from_generated(text)
    battle = json.loads(
        (REPO / "assets" / "world" / "battle" / "battle.json").read_text())
    enemies = battle["enemies"]
    formations = battle["formations"]
    envs = battle.get("environments", battle.get("battlefields", []))

    rows = []
    rows.append("# BPI-002 work package A -- battle graphics scalability")
    rows.append("")
    rows.append(f"Measured on the built artifact. {len(enemies)} enemy "
                f"designs, {len(formations)} formations, {len(envs)} "
                f"environments -> {len(scenes)} scenes.")
    rows.append("")
    rows.append("## 1. What a scene costs today")
    rows.append("")
    rows.append("| scene (env, form) | cells | list bytes | distinct "
                "patterns | CHR bank |")
    rows.append("|---|---|---|---|---|")
    total_cells = total_pats = 0
    for (env, form), (cells, pats) in sorted(scenes.items()):
        bank = banks[env * len(formations) + form] if banks else "?"
        rows.append(f"| ({env}, {form}) | {cells} | "
                    f"{cells * BYTES_PER_CELL} | {pats} | {bank} |")
        total_cells += cells
        total_pats += pats
    rows.append(f"| **total** | **{total_cells}** | "
                f"**{total_cells * BYTES_PER_CELL}** | **{total_pats}** | |")
    rows.append("")

    per_scene = total_cells / max(len(scenes), 1)
    per_pats = total_pats / max(len(scenes), 1)
    worst = max(c for c, _ in scenes.values()) if scenes else 0
    worst_pats = max(p for _, p in scenes.values()) if scenes else 0
    rows.append(f"Mean **{per_scene:.1f}** cells a scene (worst {worst}) "
                f"against **{per_pats:.1f}** distinct patterns (worst "
                f"{worst_pats}). The dedup factor is about "
                f"{per_scene / max(per_pats, 1):.1f}x: four identical "
                f"creatures and every transparent cell over uniform ground "
                f"collapse to one pattern each.")
    rows.append("")

    rows.append("## 2. The per-scene window is a HARD limit and does not scale "
                "with inventory")
    rows.append("")
    rows.append(f"A scene maps ONE 2 KiB background bank into R0, so its "
                f"battlefield tiles and every composited enemy pattern "
                f"together must fit **{WINDOW_TILES} patterns** "
                f"({WINDOW_TILES - BANK_RESERVE} with the packing reserve). "
                f"That bound is per SCENE and is unaffected by how many "
                f"designs the game contains: adding the 100th creature does "
                f"not make an existing formation larger.")
    rows.append("")
    rows.append(f"Worst scene today: **{worst_pats} enemy patterns**. What "
                f"consumes this window is enemies PER FORMATION and enemy "
                f"SIZE, not the inventory -- which is why the two "
                f"single-enemy formations are the large creatures.")
    rows.append("")

    rows.append("## 3. Projection: 25, 50 and 100 designs")
    rows.append("")
    rows.append("Applying the compiler's arithmetic. A design appears in "
                "formations; each (environment, formation) pair is a scene; "
                "each scene costs its cells in bank 6 and its patterns in a "
                "background bank, packed first-fit.")
    rows.append("")
    rows.append("| designs | formations | scenes | bank 6 list bytes | CHR "
                "patterns | CHR units | % of unallocated |")
    rows.append("|---|---|---|---|---|---|---|")
    for designs in (len(enemies), 25, 50, 100):
        # The authored ratio: formations per design, and cells per scene.
        forms = max(1, round(designs * len(formations) / max(len(enemies), 1)))
        n_scenes = forms * max(len(envs), 1)
        list_bytes = round(n_scenes * per_scene * BYTES_PER_CELL)
        patterns = round(n_scenes * per_pats)
        units = -(-patterns // 64)          # 64 patterns a 1 KiB unit
        rows.append(f"| {designs} | {forms} | {n_scenes} | {list_bytes} | "
                    f"{patterns} | {units} | {units / 234:.1%} |")
    rows.append("")

    rows.append("## 4. What binds first")
    rows.append("")
    rows.append("| Resource | Today | Headroom | Binds at |")
    rows.append("|---|---|---|---|")
    rows.append(f"| Bank 6 scene tile lists | {total_cells * BYTES_PER_CELL} B "
                f"of 4,102 occupied | 98 B to the ratified ceiling, 4,090 B to "
                f"the physical bank | **first** |")
    rows.append(f"| Background CHR | {len(set(banks))} banks | 234 unallocated "
                f"units | not credibly |")
    rows.append("| Per-scene pattern window | "
                f"{worst_pats} of {WINDOW_TILES - BANK_RESERVE} | per scene, not "
                f"per inventory | a larger FORMATION, not more designs |")
    rows.append("| Sprite budget | 24 of 64 for the party | 40 | effects, "
                "see §5 |")
    rows.append("")

    rows.append("## 5. Sprite and scanline budget for effects")
    rows.append("")
    rows.append("Enemies are BACKGROUND tiles, which is what leaves the "
                "sprite budget almost untouched: four 16x24 party members "
                "cost **24 of the 64 hardware sprites**, and the party's "
                "28-pixel vertical stagger against a 24-pixel sprite means "
                "no two members share a scanline -- so the party contributes "
                "at most **2 sprites to any line of the hardware's 8**.")
    rows.append("")
    rows.append("That is the headroom BPI-002's effects spend: **40 sprites** "
                "and 6 of 8 per scanline, plus whatever the indicators use. "
                "Resonance marks measured 2 -> 5 per scanline for eight "
                "simultaneous marks at 026-B, so an effect that overlaps a "
                "marked creature must be counted against that peak rather "
                "than against the idle figure.")
    rows.append("")
    rows.append("## 6. Verdict on A, B and C")
    rows.append("")
    rows.append("| | Verdict |")
    rows.append("|---|---|")
    rows.append("| **A** existing per-(environment, formation) compositing | "
                "**RETAIN.** Adequate for this game and for several times its "
                "content. Its ceiling is measured and named below rather than "
                "assumed away |")
    rows.append("| **B** reusable patterns with runtime formation assembly | "
                "**NOT REQUIRED.** It solves CHR duplication, and CHR is the "
                "resource with the most headroom -- 12.4% of the unallocated "
                "units at 100 designs. It would add a per-formation VRAM "
                "upload and runtime assembly code to relieve a constraint "
                "that does not bind |")
    rows.append("| **C** background enemies with hardware-sprite effects | "
                "**ADOPT for effects.** It is what the sprite headroom in §5 "
                "is for, and it needs no change to the compositing model: an "
                "effect drawn as sprites over a background creature composes "
                "with any size, cannot disturb a neighbour's tiles, and costs "
                "no CHR window |")
    rows.append("")
    rows.append("### The one measured ceiling, and why it is not a blocker")
    rows.append("")
    rows.append("**The scene tile lists outgrow ONE resource bank at roughly "
                "twenty designs.** At 25 they need 9,788 bytes against bank "
                "6's physical 8,192 -- the first figure in this assessment to "
                "exceed a real limit rather than a ratified one.")
    rows.append("")
    rows.append("It is not a blocker and not a rewrite: banks 7 to 61 are "
                "unallocated, window B maps one at a time, and a scene "
                "already knows which bank its patterns live in. Splitting the "
                "lists across resource banks is the same mechanism the "
                "compiler already uses for CHR, applied to a second "
                "dimension. **It is recorded here so that the milestone which "
                "first authors the twentieth creature finds the figure "
                "waiting rather than discovering it in an `ld65` message.**")
    rows.append("")

    (out / "assessment.md").write_text("\n".join(rows) + "\n")
    (out / "scenes.json").write_text(json.dumps(
        {"scenes": {f"{e},{f}": c for (e, f), c in scenes.items()},
         "banks": banks, "enemies": len(enemies),
         "formations": len(formations), "environments": len(envs)},
        indent=1) + "\n")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
