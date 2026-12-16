#!/usr/bin/env python3
"""Run CH002-C's negative controls and report each half separately.

CH002-C section 10 asks for controls establishing that incorrect pose
ordering, palette assignments or altered artwork would be detected. Each
control declares TWO halves and both are reported, because a control whose
must-fail half passes verified nothing and a control that breaks everything
proves nothing about which oracle saw what.

Every control is a RESOURCE control: it mutates a copy of the game resource
root in a scratch directory and builds under a scratch artifact name, with
all four isolating overrides, so no engine source is touched and no
production artifact can be reached.

    python3 -I game/celestina-demo/tools/run_battle_controls.py
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys

GAME = pathlib.Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
TOOLS = GAME / "tools"
SCRATCH = pathlib.Path(os.environ.get("TMPDIR", "/tmp")) / "ch002c-controls"
SRC_ROOT = GAME / "resources-ch002c"

BATTLE_LINKS = ("chars_sable.battlesprites", "chars_briar.battlesprites",
                "chars_wren.battlesprites", "field.battletiles",
                "field_cavern.battlefield", "field_meadow.battlefield",
                "icons.battlesprites")


def artifact(name):
    return f"ch002c-control-{name}"


def run_tests(keys, root, art):
    """unittest -k over the game-owned battle suite -> (ok, detail).

    A KEY THAT SELECTS NO TESTS IS A STALE KEY, NOT A PASS: `unittest -k`
    with a name nothing matches exits non-zero under discovery, which a
    must-fail half would read as success.
    """
    env = dict(os.environ)
    env["CH002C_RESOURCE_ROOT"] = str(root)
    env["CH002C_ROM_NAME"] = art
    cmd = [sys.executable, "-m", "unittest", "-v",
           "test_game_celestina_battle"]
    for k in keys:
        cmd += ["-k", k]
    p = subprocess.run(cmd, cwd=GAME / "tests", capture_output=True,
                       text=True, env=env, timeout=1800)
    out = p.stdout + p.stderr
    ran = 0
    for line in out.splitlines():
        if line.startswith("Ran ") and " test" in line:
            ran = int(line.split()[1])
    if ran == 0:
        return None, "SELECTED NO TESTS -- STALE KEY"
    return p.returncode == 0, f"ran {ran}, exit {p.returncode}"


def control(name, patch, must_fail, must_pass, verbose):
    art = artifact(name)
    base = SCRATCH / name
    if base.exists():
        shutil.rmtree(base)
    root = base / "resources"
    (root / "battle").mkdir(parents=True)

    # The same shape as the real root: CH001-D's sprites and the engine's
    # other trees by symlink, a game-owned battle directory by copy.
    (root / "sprites").symlink_to(GAME / "resources" / "sprites")
    for d in ("maps", "tiles", "tilesets", "characters"):
        (root / d).symlink_to(REPO / "assets" / "world" / d)
    for f in BATTLE_LINKS:
        (root / "battle" / f).symlink_to(
            REPO / "assets" / "world" / "battle" / f)
    for f in ("battle.json", "celestina.battlesprites"):
        shutil.copy2(SRC_ROOT / "battle" / f, root / "battle" / f)

    applied = subprocess.run([sys.executable, "-I", str(TOOLS / patch),
                              str(root)], capture_output=True, text=True)
    if applied.returncode != 0 \
            or "negative control applied" not in applied.stdout:
        return {"name": name, "applied": False,
                "detail": (applied.stdout + applied.stderr).strip()[:400]}

    build = subprocess.run(
        ["make", "--no-print-directory", "world",
         f"WORLD_ROOT={root}", f"WORLD_NAME={art}",
         f"GEN={base / 'gen'}", f"OBJ={base / 'obj'}"],
        cwd=REPO, capture_output=True, text=True, timeout=1800)
    if build.returncode != 0:
        return {"name": name, "applied": True, "built": False,
                "detail": "BUILD FAILED: "
                          + (build.stdout + build.stderr).strip()[-500:]}

    res = {"name": name, "applied": True, "built": True, "artifact": art,
           "note": applied.stdout.strip(), "halves": {}}
    for half, keys in (("must_fail", must_fail), ("must_pass", must_pass)):
        ok, detail = run_tests(keys, root, art) if keys else (None, "none")
        res["halves"][half] = {"keys": keys, "ok": ok, "detail": detail}
    return res


CONTROLS = {
    "poseorder": (
        "break_battle_pose_order.py",
        ["slot_zero_chr_is_the_approved_artwork",
         "each_pose_occupies_its_contract_tile_base"],
        ["the_sheet_carries_the_ten_contract_poses_in_order",
         "battle_sprite_palette_for_slot_zero",
         "six_tiles_form_one_sixteen_by_twenty_four_block",
         "compiled_pose_tables_name_those_tiles"],
        "exchanged attack and defend artwork is invisible to every "
        "structural, tile-table and palette oracle and visible only to the "
        "approved-bytes comparison"),
    "palette": (
        "break_battle_palette.py",
        ["battle_sprite_palette_for_slot_zero",
         "only_slot_zero_changed_in_the_battle_configuration"],
        ["slot_zero_chr_is_the_approved_artwork",
         "each_pose_occupies_its_contract_tile_base",
         "the_sheet_carries_the_ten_contract_poses_in_order"],
        "a reverted palette fails every palette oracle and no artwork oracle"),
    "artwork": (
        "break_battle_artwork.py",
        ["slot_zero_chr_is_the_approved_artwork",
         "resource_root_sheet_equals_the_archive_member",
         "each_pose_occupies_its_contract_tile_base"],
        ["the_sheet_carries_the_ten_contract_poses_in_order",
         "battle_sprite_palette_for_slot_zero",
         "compiled_pose_tables_name_those_tiles"],
        "ONE altered pixel of the approved idle_a master is caught, while "
        "every structural property is unchanged"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()

    SCRATCH.mkdir(parents=True, exist_ok=True)
    results = []
    for name, (patch, mf, mp, proves) in CONTROLS.items():
        if a.only and name not in a.only:
            continue
        print(f"=== control {name} ===", flush=True)
        print(f"    proves: {proves}", flush=True)
        r = control(name, patch, mf, mp, a.verbose)
        r["proves"] = proves
        results.append(r)
        print(json.dumps(r, indent=2), flush=True)

    print("\n================ SUMMARY ================")
    bad = 0
    for r in results:
        line = [r["name"].ljust(10)]
        if not r.get("applied", True) or not r.get("built", True):
            line.append("NOT PROVEN -- " + r.get("detail", "")[:140])
            bad += 1
        else:
            for half, h in (r.get("halves") or {}).items():
                want = False if half == "must_fail" else True
                if h["ok"] is None:
                    line.append(f"{half}: {h['detail']}")
                    bad += 1
                elif h["ok"] is want:
                    line.append(f"{half}: as required ({h['detail']})")
                else:
                    line.append(f"{half}: WRONG ({h['detail']})")
                    bad += 1
        print("  " + " | ".join(line))
    print(f"\n{len(results)} control(s), {bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
