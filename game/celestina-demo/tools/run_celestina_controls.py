#!/usr/bin/env python3
"""Run CH001-D's negative controls and report each half separately.

A passing qualification says nothing until the oracles have been shown to
fail on a build that deserves to fail. This project has found NINE vacuous
test shapes; most were found by disbelieving a control that passed.

Every control declares TWO halves and both are reported:

  must_fail  -- oracles the defect breaks. A control whose must-fail half
                passes verified nothing.
  must_pass  -- oracles the defect must NOT break. This is what stops a
                control from being reported as discriminating when it merely
                broke the build, and it is where the interesting result
                usually is: the frame-swap control leaves EVERY structural
                and behavioural oracle passing, which is precisely why the
                artwork digest has to exist.

Two kinds of control:

  resource -- mutates a COPY of the game resource root in a scratch
              directory and builds under a scratch artifact name. The engine
              sources are never touched and no production artifact can be
              reached, because WORLD_NAME, GEN and OBJ are all overridden.

  engine   -- patches engine source and must therefore go through
              tools/isolated_build.sh, which builds a named revision in its
              own throwaway worktree and aborts if anything is not as
              expected. The generic Mesen sprite oracle is then run against
              THAT build: the oracle derives its expectations from the ROM
              under test, so a defect it catches on the engine's own sprite
              set is a defect it would catch on Celestina's.

    python3 -I game/celestina-demo/tools/run_celestina_controls.py
    python3 -I game/celestina-demo/tools/run_celestina_controls.py --only palette
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

GAME = pathlib.Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
TOOLS = GAME / "tools"
SCRATCH = pathlib.Path(os.environ.get("TMPDIR", "/tmp")) / "ch001d-controls"
IMAGE = "nes-jrpg-mesen:2.1.1"

#: A scratch artifact name no production or fixture rule writes, so a
#: control build cannot overwrite the demonstration ROM, the engine ROM, or
#: any fixture -- the four-override discipline HostAxisFixtureIsolation
#: enforces for the engine's own fixtures, applied here.
#:
#: **PER CONTROL, AND THAT IS A CORRECTION.** A single shared name let the
#: second resource control overwrite the first one's artifact, so re-running
#: one control by hand examined the other one's ROM -- which reported a
#: palette control as having changed CHR. The artifacts have to outlive the
#: run for any of this to be re-checkable.
def control_name(name):
    return f"ch001d-control-{name}"


def sh(cmd, cwd=None, timeout=1800):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout)


def run_game_tests(keys, root, artifact):
    """unittest -k over the game-owned suite. Returns (ok, detail).

    A KEY THAT SELECTS NO TESTS IS A STALE KEY, NOT A PASS. `unittest -k`
    with a name nothing matches exits non-zero under discovery, which a
    must-fail half would read as "failed as required" -- measured on two
    M2-D controls, the ninth vacuous shape this project found. So the
    selection count is checked first and reported.
    """
    env = dict(os.environ)
    env["CH001D_RESOURCE_ROOT"] = str(root)
    env["CH001D_ROM_NAME"] = artifact
    cmd = [sys.executable, "-m", "unittest", "-v", "test_game_celestina"]
    for k in keys:
        cmd += ["-k", k]
    proc = subprocess.run(cmd, cwd=GAME / "tests", capture_output=True,
                          text=True, env=env, timeout=1800)
    out = proc.stdout + proc.stderr
    ran = 0
    for line in out.splitlines():
        if line.startswith("Ran ") and " test" in line:
            ran = int(line.split()[1])
    if ran == 0:
        return None, "SELECTED NO TESTS -- STALE KEY"
    return proc.returncode == 0, f"ran {ran}, exit {proc.returncode}"


def run_mesen(rom_stem, out, rom=None, mapf=None, dbg=None, timeout=700):
    cmd = [sys.executable, "-I", str(REPO / "tools" / "container" / "run.py"),
           "--script", "qualify_world_sprites.lua", "--mode", "authentic",
           "--rom-name", rom_stem, "--symbols", "world",
           "--out", str(out), "--timeout", str(timeout), "--image", IMAGE,
           "--arg", "step_frames=16", "--arg", "walk_frames=8",
           "--arg", "walk_map=2", "--arg", "scroll_map=4",
           "--arg", "npc_map=1", "--expect-exit", "0"]
    if rom:
        cmd += ["--rom", str(rom), "--map", str(mapf), "--dbg", str(dbg)]
    proc = sh(cmd, timeout=timeout + 120)
    report = out / "authentic" / "qualify_world_sprites.json"
    failures = None
    if report.exists():
        data = json.loads(report.read_text())
        failures = data.get("failures") or []
    return proc.returncode == 0, failures, proc.stdout + proc.stderr


# ------------------------------------------------------------- resource
def resource_control(name, patch, must_fail, must_pass, verbose):
    artifact = control_name(name)
    root = SCRATCH / name / "resources"
    if root.parent.exists():
        shutil.rmtree(root.parent)
    root.parent.mkdir(parents=True)
    # copy the sprite set; symlink everything else at the engine's own tree,
    # exactly as the real game root does.
    (root / "sprites").mkdir(parents=True)
    for f in ("celestina.json", "celestina.sprites"):
        shutil.copy2(GAME / "resources" / "sprites" / f, root / "sprites" / f)
    for d in ("maps", "tiles", "tilesets", "characters", "battle"):
        (root / d).symlink_to(REPO / "assets" / "world" / d)

    applied = sh([sys.executable, "-I", str(TOOLS / patch), str(root)])
    if applied.returncode != 0 or "negative control applied" not in applied.stdout:
        return {"name": name, "applied": False,
                "detail": (applied.stdout + applied.stderr).strip()[:400]}

    gen = SCRATCH / name / "gen"
    obj = SCRATCH / name / "obj"
    build = sh(["make", "--no-print-directory", "world",
                f"WORLD_ROOT={root}", f"WORLD_NAME={artifact}",
                f"GEN={gen}", f"OBJ={obj}"], cwd=REPO)
    if build.returncode != 0:
        return {"name": name, "applied": True, "built": False,
                "detail": "BUILD FAILED: "
                          + (build.stdout + build.stderr).strip()[-400:]}

    rom = REPO / "build" / f"{artifact}.nes"
    res = {"name": name, "applied": True, "built": True, "artifact": artifact,
           "note": applied.stdout.strip(), "halves": {}}

    # The host oracles are run against the CONTROL artifact by pointing the
    # suite's module-level paths at it through the environment, which the
    # suite reads; see CH001D_RESOURCE_ROOT in the test module.
    for half, keys in (("must_fail", must_fail), ("must_pass", must_pass)):
        ok, detail = run_game_tests(keys, root, artifact) if keys \
            else (None, "none")
        res["halves"][half] = {"keys": keys, "ok": ok, "detail": detail}

    out = SCRATCH / name / "mesen"
    mok, mfail, mlog = run_mesen(
        artifact, out, rom=rom,
        mapf=REPO / "build" / f"{artifact}.map",
        dbg=REPO / "build" / f"{artifact}.dbg")
    res["mesen"] = {"ok": mok, "failures": mfail}
    if verbose:
        res["mesen"]["log"] = mlog[-2000:]
    return res


# --------------------------------------------------------------- engine
def engine_control(name, patch, verbose):
    wt = SCRATCH / f"wt-{name}-{int(time.time())}"
    rev = sh(["git", "rev-parse", "HEAD"], cwd=REPO).stdout.strip()
    built = sh([str(REPO / "tools" / "isolated_build.sh"), rev, str(wt),
                str(TOOLS / patch), "world"], timeout=2400)
    res = {"name": name, "worktree": str(wt)}
    if built.returncode != 0:
        res["built"] = False
        res["detail"] = "BUILD FAILED: " \
            + (built.stdout + built.stderr).strip()[-600:]
        return res
    res["built"] = True
    res["note"] = next((ln for ln in built.stdout.splitlines()
                        if "negative control applied" in ln), "")

    out = SCRATCH / name / "mesen"
    mok, mfail, mlog = run_mesen(
        "jrpg-engine-demo", out,
        rom=wt / "build" / "jrpg-engine-demo.nes",
        mapf=wt / "build" / "jrpg-engine-demo.map",
        dbg=wt / "build" / "jrpg-engine-demo.dbg")
    res["mesen"] = {"ok": mok, "failures": mfail}
    if verbose:
        res["mesen"]["log"] = mlog[-2000:]
    # Report a cleanup that could not be performed rather than hiding it: an
    # aborted Mesen run leaves a Debugger directory without owner write
    # permission, and a silenced PermissionError makes every later run lie.
    rm = sh(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)
    if rm.returncode != 0:
        try:
            shutil.rmtree(wt)
            res["cleanup"] = "worktree removed by rmtree"
        except OSError as exc:
            res["cleanup"] = f"COULD NOT REMOVE {wt}: {exc}"
    else:
        res["cleanup"] = "worktree removed"
    return res


# THE MESEN EXPECTATION IS PER CONTROL, AND GETTING THAT WRONG IS HOW THE
# FIRST SWEEP REPORTED TWO DISCRIMINATING CONTROLS AS "NOT PROVEN".
# `qualify_world_sprites.lua` compares the INSTALLED palette against the
# ROM's OWN compiled table and the OAM tiles against the ROM's own frame
# table. It is an oracle of INSTALLATION FIDELITY, not of APPROVAL -- so a
# palette that is wrong but consistently wrong, and artwork that is swapped
# but consistently swapped, are both invisible to it BY CONSTRUCTION. That is
# not a weakness to be patched out; it is the reason the approved-bytes
# comparison in the host suite has to exist, and declaring `mesen="pass"`
# here is what records the division of labour as a checked claim.
CONTROLS = {
    # name: (kind, patch, must-fail keys, must-pass keys, mesen, proves)
    "palette": (
        "resource", "break_celestina_palette.py",
        ["ApprovedArtworkProvenance", "sprite_palette_is_the_approved_one"],
        ["frame_table", "compiled_player_chr", "unused_tail", "quadrant",
         "walking", "standing_pose"],
        "pass",
        "a wrong palette index fails every APPROVED-palette oracle, no frame "
        "or geometry oracle, and NOT the Mesen installation check -- which "
        "compares the PPU against the ROM's own table and so cannot see a "
        "consistently wrong colour"),
    "frameswap": (
        "resource", "break_celestina_frame_swap.py",
        ["compiled_player_chr_is_the_approved_artwork"],
        ["frame_table", "sprite_palette_is_the_approved_one", "quadrant",
         "header_and_mapper", "walking", "standing_pose",
         "unused_tail", "facing_selects"],
        "pass",
        "THE SHARPEST CONTROL HERE: swapped left/right artwork leaves every "
        "structural, geometric, behavioural and Mesen oracle passing "
        "completely, and is seen ONLY by the approved-bytes comparison"),
    "mirroring": (
        "engine", "break_player_mirroring.py", None, None, "fail",
        "a forced OAM flip bit fails the no-mirroring oracle while the CHR, "
        "the frame table and the quadrant positions stay correct"),
    "quadrant": (
        "engine", "break_player_quadrant.py", None, None, "fail",
        "a one-pixel bottom-quadrant displacement fails the geometry oracle "
        "while every tile index stays correct"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()

    SCRATCH.mkdir(parents=True, exist_ok=True)
    results = []
    for name, spec in CONTROLS.items():
        if a.only and name not in a.only:
            continue
        kind, patch, mf, mp, mesen_must, proves = spec
        print(f"=== control {name} ({kind}) ===", flush=True)
        print(f"    proves: {proves}", flush=True)
        if kind == "resource":
            r = resource_control(name, patch, mf, mp, a.verbose)
        else:
            r = engine_control(name, patch, a.verbose)
        r["proves"] = proves
        r["kind"] = kind
        r["mesen_must"] = mesen_must
        results.append(r)
        print(json.dumps(r, indent=2), flush=True)

    print("\n================ SUMMARY ================")
    bad = 0
    for r in results:
        line = [r["name"].ljust(10)]
        if not r.get("applied", True) or not r.get("built", True):
            line.append("NOT PROVEN -- " + r.get("detail", "")[:120])
            bad += 1
        else:
            m = r.get("mesen", {})
            want_pass = r["mesen_must"] == "pass"
            nf = len(m.get("failures") or [])
            if m.get("ok") is want_pass:
                line.append("mesen " + ("PASSED as required"
                                        if want_pass
                                        else f"FAILED as required ({nf})"))
            else:
                line.append(
                    "WRONG -- the Mesen sprite oracle "
                    + ("PASSED where it must fail" if not want_pass
                       else f"FAILED where it must pass ({nf} checks)"))
                bad += 1
            for half, h in (r.get("halves") or {}).items():
                verdict = h["ok"]
                want = False if half == "must_fail" else True
                if verdict is None:
                    line.append(f"{half}: {h['detail']}")
                    bad += 1
                elif verdict is want:
                    line.append(f"{half}: as required ({h['detail']})")
                else:
                    line.append(f"{half}: WRONG ({h['detail']})")
                    bad += 1
        print("  " + " | ".join(line))
    print(f"\n{len(results)} control(s), {bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
