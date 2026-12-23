#!/usr/bin/env python3
"""Run the full Mesen qualification suite and aggregate its evidence.

    python3 -I tools/container/qualify.py --out build/evidence
    python3 -I tools/container/qualify.py --out build/evidence --only save
    python3 -I tools/container/qualify.py --out build/evidence --stress-frames 18000

Each item is a separate Mesen process started by tools/container/run.py, with
its own isolated work directory and its own empty save directory. This script
adds the things a single run cannot do:

  * the save chain, which needs SEVERAL processes with a .sav carried between
    them -- that is the whole point of "native persistence across independent
    emulator processes", and it cannot be faked inside one run;
  * the host-side hash comparisons that turn "the ROM did not write save
    memory" into a checked claim rather than an assertion the ROM makes about
    itself;
  * the determinism comparison, which runs one item twice and requires the
    emulated cycle counts to match -- the observable consequence of
    Nes.RandomizeCpuPpuAlignment=false and
    Nes.RandomizeMapperPowerOnState=false;
  * assertions against Mesen's OWN parse of the ROM header, which is an
    independent reading of the mapper configuration the contract declares.

Evidence is written under <out>/authentic/ and <out>/instrumented/. The split
is not cosmetic: an instrumented run has modified emulated hardware, and its
evidence must never be read as if it described unmodified gameplay. See
docs/architecture/REFERENCE_EMULATOR.md section 3.

KNOWN BLOCKER, recorded here because it changes what this script can deliver:
a Mesen process in this container dies with exit 255 after roughly 100 seconds
of wall-clock time, at any frame count -- confirmed independent of this
project's harness by tools/container/ceiling_probe.sh's bare probe. The
sustained 109,000-frame stress run needs about 400 seconds and therefore cannot
complete in one process until that is fixed. Run ceiling_probe.sh first.

--stress-frames lets the run be shortened for development; a shortened run is
NOT equivalent, because continuity over 30 emulated minutes is the property
being tested, and this script labels it as a shortfall rather than quietly
reporting a pass.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
RUN = HERE / "run.py"

# Mesen's own parse of the ROM header, which must agree with the hardware
# contract. These are substrings of lines Mesen prints to stdout on load.
EXPECTED_HEADER = [
    "[iNes] NES 2.0 file: Yes",
    "[iNes] Mapper: 4 Sub: 0",
    "[iNes] PRG ROM: 512 KB",
    "[iNes] CHR ROM: 256 KB",
    "[iNes] CHR RAM: 0 KB",
    "[iNes] Save RAM: 8 KB",
    "[iNes] Battery: Yes",
]

# The wall-clock ceiling observed in this container. Items are given timeouts
# below it where possible so a failure is a real failure and not the blocker.
OBSERVED_PROCESS_CEILING_SECONDS = 100


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Suite:
    #: The production world ROM every `world-*` item names. Substituting a
    #: different build for it is what lets the SAME item table qualify
    #: another build of the same engine -- a game-content build with its own
    #: resource root, say -- instead of a second table that can disagree with
    #: this one. The substitution is by exact name so nothing else moves.
    WORLD_ROM_NAME = "jrpg-engine-demo"

    def __init__(self, out: pathlib.Path, image: str, quiet: bool,
                 world_rom: str | None = None):
        self.out = out
        self.image = image
        self.quiet = quiet
        self.world_rom = world_rom
        self.items = []
        self.nvram = REPO / "build" / "nvram"
        self.nvram.mkdir(parents=True, exist_ok=True)

    def run_item(self, script, mode, name=None, args=None, timeout=600,
                 nvram=None, keep_nvram=None, expect_exit=0, keep_log=False,
                 note=None, rom_name="m0-diagnostics",
                 symbols="diagnostic"):
        name = name or pathlib.Path(script).stem
        if self.world_rom and rom_name == self.WORLD_ROM_NAME:
            rom_name = self.world_rom
        cmd = [sys.executable, "-I", str(RUN), "--script", script,
               "--mode", mode, "--out", str(self.out), "--name", name,
               "--timeout", str(timeout), "--image", self.image,
               "--rom-name", rom_name, "--symbols", symbols,
               "--expect-exit", str(expect_exit)]
        for pair in (args or []):
            cmd += ["--arg", pair]
        if nvram:
            cmd += ["--nvram", str(nvram)]
        if keep_nvram:
            cmd += ["--keep-nvram", str(keep_nvram)]
        if keep_log:
            cmd += ["--keep-log"]
        started = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True)
        elapsed = time.time() - started
        print(proc.stdout.rstrip())
        if proc.stderr.strip():
            print(proc.stderr.rstrip(), file=sys.stderr)

        record = {"name": name, "script": script, "mode": mode,
                  "rom": rom_name,
                  "ok": proc.returncode == 0,
                  "wall_clock_seconds": round(elapsed, 1),
                  "note": note}
        result_path = self.out / mode / f"{name}.json"
        if result_path.exists():
            data = json.loads(result_path.read_text())
            record.update({
                "exit_code": data["exit_code"],
                "checks": data["checks"],
                "failures": data["failures"],
                "evidence_class": data["evidence_class"],
                "transport_problems": data["transport_problems"],
                "blobs": sorted(data["blobs"]),
                "meta": data["meta"],
                "nvram_result_sha256": data.get("nvram_result_sha256"),
            })
        if elapsed >= OBSERVED_PROCESS_CEILING_SECONDS - 5 and not record["ok"]:
            record["suspected_blocker"] = (
                "failed at or near the observed ~100 second process ceiling; "
                "this may be the container blocker rather than a ROM fault")
        self.items.append(record)
        return record

    def check(self, name, ok, detail):
        self.items.append({"name": name, "mode": "host", "ok": bool(ok),
                           "checks": 1,
                           "failures": [] if ok else [f"FAIL {detail}"],
                           "detail": detail,
                           "evidence_class": "host-verified"})
        print(f"[{name}] host: {'PASS' if ok else 'FAIL'} -- {detail}")
        return ok


def item_header_check(suite: Suite) -> None:
    """Assert Mesen's own ROM-header parse, from a kept log."""
    log = suite.out / "authentic" / "qualify_config-mesen.log"
    if not log.exists():
        suite.check("mesen-rom-header", False,
                    "no kept Mesen log to read the ROM header from")
        return
    text = log.read_text(errors="replace")
    missing = [line for line in EXPECTED_HEADER if line not in text]
    suite.check("mesen-rom-header", not missing,
                "Mesen's own header parse agrees with the hardware contract"
                if not missing else
                f"Mesen's header parse differs: missing {missing}")


def item_save_chain(suite: Suite) -> None:
    """Native persistence across independent emulator processes."""
    write_sav = suite.nvram / "chain-after-write.sav"
    rec = suite.run_item("qualify_save.lua", "authentic", name="save-write",
                         args=["phase=write"], timeout=400,
                         keep_nvram=write_sav,
                         note="writes a record through the ROM's own save path")
    if not write_sav.exists():
        suite.check("save-chain", False, "the write phase produced no .sav")
        return
    seq = (rec.get("meta") or {}).get("written_seq")
    baseline = sha256(write_sav)
    print(f"       .sav after the write: sha256 {baseline[:16]}... seq {seq}")

    args = ["phase=verify"] + ([f"expect_seq={seq}"] if seq else [])
    suite.run_item("qualify_save.lua", "authentic", name="save-verify",
                   args=args, timeout=400, nvram=write_sav,
                   keep_nvram=suite.nvram / "chain-after-verify.sav",
                   note="a FRESH process reads the record back")

    # Three independent processes that must each leave save memory alone.
    for phase, note in (
        ("untouched", "plays without opening the save screen"),
        ("reset", "is reset mid-session (CLAUDE.md invariant 8)"),
        ("protect", "runs the write-protect probe and the safe bit scan"),
    ):
        out_sav = suite.nvram / f"chain-after-{phase}.sav"
        phase_args = ["phase=" + phase] + ([f"expect_seq={seq}"] if seq else [])
        suite.run_item("qualify_save.lua", "authentic", name=f"save-{phase}",
                       args=phase_args, timeout=500, nvram=write_sav,
                       keep_nvram=out_sav, note=note)
        if out_sav.exists():
            same = sha256(out_sav) == baseline
            suite.check(f"save-{phase}-byte-identical", same,
                        f"the .sav is byte-identical after a process that {note}"
                        if same else
                        f"the .sav CHANGED after a process that {note}")
        else:
            suite.check(f"save-{phase}-byte-identical", False,
                        "the phase produced no .sav to compare")

    # The ROM's own destructive test, last, against a throwaway copy.
    destruct_sav = suite.nvram / "chain-after-destruct.sav"
    suite.run_item("qualify_save.lua", "authentic", name="save-destruct",
                   args=["phase=destruct"], timeout=700, nvram=write_sav,
                   keep_nvram=destruct_sav,
                   note="runs the ROM's own destructive erase")
    if destruct_sav.exists():
        changed = sha256(destruct_sav) != baseline
        suite.check("save-destruct-did-erase", changed,
                    "the destructive test actually changed save memory"
                    if changed else
                    "the destructive test left save memory unchanged, so it "
                    "did not do what it reports")


def item_determinism(suite: Suite) -> None:
    """Two identical runs must agree on emulated cycle counts."""
    markers = []
    for n in (1, 2):
        rec = suite.run_item("qualify_config.lua", "authentic",
                             name=f"determinism-{n}", timeout=500,
                             keep_log=(n == 1),
                             note="run twice to compare emulated cycle counts")
        markers.append((rec.get("meta") or {}).get("determinism_cpu_cycles"))
    ok = markers[0] is not None and markers[0] == markers[1]
    suite.check("determinism", ok,
                f"both runs reached the same emulated cycle count "
                f"({markers[0]}), as Nes.RandomizeCpuPpuAlignment=false and "
                f"Nes.RandomizeMapperPowerOnState=false require"
                if ok else
                f"the two runs disagreed: {markers[0]} vs {markers[1]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/evidence")
    ap.add_argument("--image", default="nes-jrpg-mesen:2.1.1")
    ap.add_argument("--world-rom-name",
                    help="run every world-* item against this build instead "
                         "of " + Suite.WORLD_ROM_NAME + ", so a build of the "
                         "same engine from another resource root is "
                         "qualified by the SAME item table rather than by a "
                         "second copy of it. The diagnostic ROM's items are "
                         "unaffected.")
    # 109,000 and not the round 108,000: NTSC runs at 60.0988 fps, not 60, so
    # 108,000 frames is 1,797.0 emulated seconds and falls three seconds short
    # of the required 30 minutes. 109,000 gives 1,813.7 s.
    ap.add_argument("--stress-frames", type=int, default=109000)
    # 18,100 frames is 301.2 emulated seconds, just over the five
    # minutes Assignment 005 section 16 asks for M1-A.
    ap.add_argument("--world-stress-frames", type=int, default=18100)
    ap.add_argument("--only", action="append", default=[],
                    help="run only these groups: probe, screens, diag, "
                         "timing, config, integration, save, stress, session, "
                         "transport, guard, determinism, world, "
                         "world-player, world-sprites, world-battle-poses, "
                         "battle-pose-review, world-scroll, "
                         "world-seam, "
                         "world-entities, world-transitions, world-npcs, "
                         "world-collision, world-interact, "
                         "world-visibility, world-water, world-tear, world-clamp, "
                         "clamp-capture, "
                         "capture-transition, world-timing, "
                         "world-stress, world-text, world-party, "
                         "world-battle, world-combat, world-abilities, world-overlay, "
                         "overlay-fixture, world-overlay-poison, "
                         "world-resolver, world-battle-anim, "
                         "world-battle-fx")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    suite = Suite(out, a.image, a.quiet, world_rom=a.world_rom_name)
    groups = set(a.only) if a.only else None

    def want(group):
        return groups is None or group in groups

    if want("probe"):
        suite.run_item("probe_api.lua", "authentic", timeout=300,
                       note="records the Lua sandbox's actual capabilities")

    if want("config"):
        suite.run_item("qualify_config.lua", "authentic", timeout=500,
                       keep_log=True,
                       note="observable verification of the pinned settings")
        item_header_check(suite)

    if want("screens"):
        suite.run_item("qualify_screens.lua", "authentic", timeout=700,
                       note="every screen, with a real PNG of each")

    if want("diag"):
        suite.run_item("qualify_diag.lua", "authentic", timeout=900,
                       note="every self-test run to completion")

    if want("timing"):
        suite.run_item("qualify_timing.lua", "authentic", timeout=1500,
                       note="PPU access classification with both controls")

    if want("integration"):
        suite.run_item("qualify_integration.lua", "authentic", timeout=1300,
                       note="controller-driven integration")

    if want("guard"):
        # The execution-mode guard must actually stop a forbidden call. This
        # item is EXPECTED to exit 95; a zero exit would mean the guard is
        # decorative.
        suite.run_item("mode_guard_check.lua", "authentic",
                       name="mode-guard", timeout=300, expect_exit=95,
                       note="deliberately violates authentic mode; must be "
                            "stopped with exit 95")

    if want("save"):
        item_save_chain(suite)

    if want("determinism"):
        item_determinism(suite)

    if want("session"):
        suite.run_item("qualify_session.lua", "authentic", timeout=1800,
                       note="a representative owner session at normal pacing")

    if want("stress"):
        rec = suite.run_item("qualify_stress.lua", "authentic",
                             args=[f"frames={a.stress_frames}"],
                             timeout=2100,
                             note=f"integrated stress run, {a.stress_frames} "
                                  f"frames")
        emulated = a.stress_frames / 60.0988
        if emulated < 1800:
            rec["shortfall"] = (
                f"{a.stress_frames} frames is {emulated:.1f} emulated seconds, "
                f"short of the required 1800 (30 minutes at 60.0988 fps). This "
                f"does NOT satisfy the sustained stress requirement, because "
                f"continuity over 30 emulated minutes is the property under "
                f"test")

    # ---- M1-A production engine, a SEPARATE ROM target ----
    if want("world"):
        suite.run_item("qualify_world.lua", "authentic", name="world-render",
                       timeout=700, rom_name="jrpg-engine-demo",
                       symbols="world",
                       note="renders all three demonstration environments and "
                            "verifies the nametable and attribute table "
                            "against the compiled resources")

    if want("world-player"):
        # The movement configuration is compiled in as immediate operands, so
        # it cannot be read back out of RAM. It is passed to the script and
        # cross-checked against the measured behaviour, which is what makes
        # this a verification rather than a restatement.
        suite.run_item("qualify_world_player.lua", "authentic",
                       name="world-player", timeout=700,
                       args=["px_per_frame=1", "step_frames=16",
                             "walk_frames=8"],
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="player movement, collision, animation cadence, "
                            "viewport confinement, selection, PPU timing and "
                            "mapper state under controller-driven execution")

    if want("world-sprites"):
        # A SEPARATE ITEM FROM `world-player`, and the split is the point.
        # `world-player` qualifies MOVEMENT -- step length, pixel rate,
        # collision, the viewport. This one qualifies ARTWORK REACHING THE
        # SCREEN: the OAM tile indices against the compiled frame table, the
        # quadrant geometry, the installed sprite palette against the
        # compiled one, and both OAM flip bits clear so no facing is drawn by
        # mirroring another. Added for CH001-D, which needed exactly this
        # evidence for a replacement player sprite set and found the engine
        # had no item that produced it; the script derives every expectation
        # from the ROM under test, so it qualifies whichever sprite set a
        # resource root supplied -- here, the engine's own.
        suite.run_item("qualify_world_sprites.lua", "authentic",
                       name="world-sprites", timeout=700,
                       args=["step_frames=16", "walk_frames=8",
                             "walk_map=2", "scroll_map=4", "npc_map=1"],
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="the compiled player sprite set as rendered: "
                            "twelve frames, four facings, OAM tiles and "
                            "quadrant geometry, palette installation and "
                            "restoration, NPC coexistence and camera "
                            "tracking, under controller-driven execution")

    if want("world-battle-poses"):
        # A SEPARATE ITEM FROM `world-battle`, which drives the interface.
        # This one qualifies the party CHARACTER ARTWORK reaching OAM: the
        # six tiles against the compiled `bt_pose_tile` / `bt_char_offset`
        # tables, the 16x24 quadrant geometry, one sprite palette per slot,
        # both flip bits clear, and WHICH poses gameplay actually drives.
        # Added for CH002-C, which needed that evidence for a replacement
        # battle sheet and found no item produced it. Every expectation is
        # derived from the ROM under test.
        suite.run_item("qualify_world_battle_poses.lua", "authentic",
                       name="world-battle-poses", timeout=900,
                       args=["slot=0"],
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="the battle character poses as rendered: the "
                            "compiled pose tables, the idle alternation, the "
                            "command-driven poses, the other members' "
                            "designs and the sprite budget")

    if want("battle-pose-review"):
        # INSTRUMENTED, and the split from `world-battle-poses` is the point:
        # five of the ten poses have NO runtime writer, so the only way to
        # see them is to write `bt_pose`. Its evidence lands in the
        # instrumented directory and describes the RENDERER, never gameplay.
        suite.run_item("review_battle_poses.lua", "instrumented",
                       name="battle-pose-review", timeout=900,
                       args=["slot=0"],
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="displays all ten battle poses through the "
                            "existing renderer, including the five no "
                            "gameplay path reaches. RENDERER EVIDENCE, NOT "
                            "GAMEPLAY.")

    if want("world-scroll"):
        suite.run_item("qualify_scroll_visual.lua", "authentic",
                       name="world-scroll", timeout=700,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="camera scrolling in both axes on the large map, "
                            "with the approved mask and mirroring asserted in "
                            "force, and screenshots through the motion")

    if want("world-seam"):
        suite.run_item("qualify_seam_pixels.lua", "authentic",
                       name="world-seam", timeout=900,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="the residual palette seam measured in VISIBLE "
                            "PIXELS on the production ROM, against an "
                            "expected viewport derived from the compiled map, "
                            "CHR patterns and palette RAM -- not from the "
                            "attribute table, which is what is under test")

    if want("world-entities"):
        suite.run_item("qualify_world_entities.lua", "authentic",
                       name="world-entities", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-D.0 entity populations on an independent "
                            "emulator: OAM occupancy, sprites per scanline, "
                            "the four populations, and the deadline record of "
                            "the qualified workload -- all from real OAM with "
                            "Mesen's sprite limitations intact")

    if want("world-transitions"):
        suite.run_item("qualify_world_transitions.lua", "authentic",
                       name="world-transitions", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-D.1 map transitions on an independent "
                            "emulator: every connection walked in both "
                            "directions in THE APPROVED PRESENTATION -- the "
                            "owner-selected twelve-frame fade, which is now "
                            "the only one the ROM has. The blackness and "
                            "colored-flash checks are taken from ACTUAL "
                            "VIDEO rather than the PPUMASK shadow, which the "
                            "Python emulator cannot see. Assignment 009's "
                            "final approval section 4 requires that final "
                            "qualification exercise the approved production "
                            "presentation rather than the obsolete "
                            "comparison configurations: the two style-"
                            "parameterised runs this replaced can no longer "
                            "be expressed, because there is no style to pass")

    if want("world-npcs"):
        suite.run_item("qualify_world_npcs.lua", "authentic",
                       name="world-npcs", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-D.2 production NPC management on an "
                            "independent emulator: every connected "
                            "environment's authored population verified by "
                            "ordinary controller traversal, the bounded "
                            "activation map walked until the activation and "
                            "retention boundaries are both genuinely "
                            "crossed, and the absence of flat-fill frames "
                            "and stale OAM taken from ACTUAL VIDEO rather "
                            "than a shadow buffer, which §15 requires be "
                            "distinguished")

    if want("world-collision"):
        suite.run_item("qualify_world_collision.lua", "authentic",
                       name="world-collision", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-D.3 entity collision on an independent "
                            "emulator: the player refused by a solid NPC and "
                            "passing freely through the non-solid one, both "
                            "by ordinary controller traversal on generated "
                            "routes, with solidity taken from the AUTHORED "
                            "JSON rather than from the ROM's own flags read "
                            "twice. The absence of flat-fill frames while "
                            "blocked, and the fact that the blocked player "
                            "and the NPC that blocked it are BOTH still "
                            "composed, are taken from ACTUAL VIDEO and OAM "
                            "rather than a shadow buffer -- the Python "
                            "emulator cannot see either.")

    if want("world-interact"):
        suite.run_item("qualify_world_interact.lua", "authentic",
                       name="world-interact", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-D.4 interaction dispatch on an independent "
                            "emulator: the player walks up to an authored "
                            "NPC by a generated route, faces it, presses A, "
                            "and the published identity and reference are "
                            "checked against the AUTHORED JSON rather than "
                            "against the ROM's own state read twice. The "
                            "demonstration flash is confirmed to have "
                            "changed the ACTUAL FRAMEBUFFER and then "
                            "restored the presentation exactly -- neither of "
                            "which the Python emulator can see, because it "
                            "models PPU memory but not video.")

    # ---- M2-B production text, a FOURTH ROM target ----
    if want("world-text"):
        suite.run_item("qualify_world_text.lua", "authentic",
                       name="world-text", timeout=900,
                       rom_name="jrpg-text-fixture", symbols="text",
                       note="M2-B production text rendering, on a TEST-ONLY "
                            "build. Two independent kinds of evidence: the "
                            "NAMETABLE compared against tile indices the "
                            "script computes from the documented font "
                            "contract -- not from the ROM and not from the "
                            "generated header the renderer compiled against "
                            "-- and emu.getScreenBuffer, which proves the "
                            "glyph pixels actually reach the framebuffer and "
                            "are IDENTICAL on all four approved water banks. "
                            "The font is in MMC3 R1's window, which never "
                            "changes, so that stability is structural; this "
                            "item is what observes it.")

    # ---- M2-E the scene overlay: THREE ITEMS, THREE EVIDENCE CLASSES ----
    # 021-C §5 requires them kept apart, and the reason is specific rather
    # than procedural: the production ROM has NO battle-side overlay writer,
    # so its unchanged memory during a battle proves nothing about
    # reconstruction surviving overwritten contents. §5.1 says so explicitly.
    if want("world-overlay"):
        suite.run_item("qualify_world_overlay.lua", "authentic",
                       name="world-overlay", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M2-E scene overlay, AUTHENTIC, on the PRODUCTION "
                            "ROM. Reaches the EASTERN OVERWORLD CLAMP -- the "
                            "one camera state nothing examined for four "
                            "milestones -- by a route whose every leg is "
                            "asserted, because walking straight down column 8 "
                            "steps onto the trigger at (8,14) and returns to "
                            "the village. Verifies that the newly exported "
                            "overlay aliases resolve through the generated "
                            "prelude, that exploration is restored, and that "
                            "the FIRST visible restored frame is correct from "
                            "the framebuffer rather than from a nonzero "
                            "PPUMASK. It does NOT claim reconstruction under "
                            "overwrite: there is no writer here.")

    if want("world-resolver"):
        suite.run_item("qualify_world_resolver.lua", "authentic",
                       name="world-resolver", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M2-F.3 core action resolution, on the PRODUCTION "
                            "CANDIDATE. 023-D adopted the resolver into the "
                            "ordinary build, so this is the shipped "
                            "configuration rather than a fixture. "
                            "An unrelated emulator drives ATTACK and "
                            "DEFEND through the controller and reads the "
                            "outcome off the NAMETABLE against an expectation "
                            "computed in the script, then requires the glyph "
                            "pixels to reach the framebuffer as more than one "
                            "colour -- a correct nametable over an unmapped "
                            "pattern table renders a uniform band and every "
                            "tile-index oracle passes on it. Also pins the "
                            "two-sample-per-attack RNG contract and that "
                            "DEFEND draws none. EVIDENCE ABOUT THE ENGINE "
                            "MECHANISM, not about shipped gameplay: the "
                            "production ROM contains no resolver and is "
                            "byte-identical to the accepted artifact. A pass "
                            "here is NOT a general rendering guarantee -- four "
                            "video methods passed on a deliberately mistimed "
                            "CHR write in 014-C.")

    if want("overlay-fixture"):
        suite.run_item("qualify_overlay_fixture.lua", "authentic",
                       name="overlay-fixture", timeout=1800,
                       rom_name="jrpg-overlay-fixture", symbols="world",
                       note="M2-E scene overlay, FIXTURE-AUTHENTIC. The "
                            "isolated qualification ROM running unmodified, "
                            "whose battle-side writer puts all 288 bytes "
                            "through the approved aliases with executed 6502 "
                            "instructions and reads them back. All five poison "
                            "patterns, both endpoints explicitly, three "
                            "repeated transitions with restoration verified "
                            "after each. EVIDENCE ABOUT THE ENGINE MECHANISM, "
                            "not about shipped gameplay: a fixture ROM is the "
                            "engine in a state no authored map can reach.")

    if want("world-overlay-poison"):
        suite.run_item("qualify_world_overlay_poison.lua", "instrumented",
                       name="world-overlay-poison", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M2-E scene overlay, INSTRUMENTED, on the "
                            "PRODUCTION ROM. Deliberate poisoning with $00, "
                            "$FF, $AA, $55 and an address-dependent pattern, "
                            "then reconstruction, invalidation, isolation, "
                            "subsequent rendering and persistent state. "
                            "NOTHING HERE DESCRIBES UNMODIFIED GAMEPLAY. The "
                            "save-RAM transport is never used in this script, "
                            "because 5.3 forbids it in any test claiming NVRAM "
                            "integrity -- the channel would overwrite the "
                            "bytes under test.")

    # ---- M2-D the battle scene, ON THE PRODUCTION ROM ----
    # NOT a fixture: §4 puts the scene in a switchable bank of the shipped
    # ROM, so the thing under test is the production artifact and the thing
    # driven is the demonstration gesture an Executive would use.
    if want("world-battle"):
        suite.run_item("qualify_world_battle.lua", "authentic",
                       name="world-battle", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M2-D battle scene, AUTHENTIC: the entry "
                            "gesture, the command menu, targeting, the "
                            "demonstration dispatch and the exit are all "
                            "driven through the controller. Two kinds of "
                            "evidence the Python emulator cannot give: "
                            "emu.getScreenBuffer proves the battlefield and "
                            "the command text reach the framebuffer rather "
                            "than merely reaching PPU memory, and the whole "
                            "round trip is observed on an unrelated "
                            "emulator. Every expected tile index is computed "
                            "in the script from the documented font "
                            "contract.")

    # ---- 024-E-R2 the enemy animation, ON THE SCREEN ----
    # A SEPARATE ITEM FROM `world-battle`, and the split is the same one
    # `world-combat` makes: `world-battle` drives the presentation SURFACE and
    # captures the eight scenes; this one is about whether the enemy
    # animation REACHES THE FRAMEBUFFER, which is the single thing an
    # unrelated emulator can establish that the Python oracle cannot.
    #
    # **THE PER-CELL EXACTNESS IS DELIBERATELY NOT HERE.**
    # `EmulatedEnemyArtwork` owns which cells belong to which enemy, that each
    # holds either its composited tile or the battlefield's, that nothing
    # outside an enemy is ever written, and the cadence counts. A second copy
    # of that arithmetic in Lua would be a second definition of the same
    # oracle, which this project has paid for four times.
    if want("world-battle-anim"):
        suite.run_item("qualify_world_battle_anim.lua", "authentic",
                       name="world-battle-anim", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="024-E-R2 enemy animation, AUTHENTIC: a party "
                            "attack that strikes an enemy and an enemy's own "
                            "action, both driven through the controller. The "
                            "claims are PIXEL claims made by DIFFERENCE -- "
                            "the creature's own screen region must differ "
                            "between a frame on which it is present and one "
                            "on which it is absent, and the rest of the "
                            "enemy half must not -- because a correct "
                            "nametable is not a visible change: 020-D's "
                            "enemies had every tile index right and were "
                            "invisible. No palette index is compared against "
                            "a screen pixel, which is the vacuous shape "
                            "020-E.1 recorded. Sequential captures of both "
                            "reactions are written as the frames this run "
                            "actually rendered.")

    # ---- BPI-002 the action effect, ON THE SCREEN ----
    # A SEPARATE ITEM FROM `world-battle-anim`, and the split is the same one
    # that separates the anim item from `world-battle`: that one is about the
    # enemy's own BACKGROUND tiles leaving and returning, this is about the
    # SPRITE effect the action draws over them.
    #
    # **THE TABLE-LEVEL EXACTNESS IS DELIBERATELY NOT HERE.**
    # `EmulatedActionEffects` owns which family an ability resolves to, the
    # frame order, the four flips of a four-cell burst, the cells' authored
    # offsets and that no effect outlives its action. A second copy of that
    # arithmetic in Lua would be a second definition of the same oracle, which
    # this project has paid for six times.
    if want("world-battle-fx"):
        suite.run_item("qualify_world_battle_fx.lua", "authentic",
                       name="world-battle-fx", timeout=1200,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="BPI-002 action presentation, AUTHENTIC: one "
                            "ordinary ATTACK driven through the controller. "
                            "The claim is a PIXEL claim made by DIFFERENCE -- "
                            "the effect's own OAM box must render differently "
                            "with the effect up and with it gone -- because an "
                            "OAM entry is not a pixel: M2-D's command cursor "
                            "was set in a variable and drawn nowhere, and "
                            "BPI-002's own first build drew fire magic's "
                            "bloom for every sword swing with every table "
                            "correct. No palette index is compared against a "
                            "screen pixel, which is the vacuous shape 020-E.1 "
                            "recorded. The tile range is MIRRORED from the "
                            "generated constants and pinned by "
                            "HostBattleEffects, because BT_TILE_* are "
                            "assembler constants and not in the prelude. "
                            "Sequential captures of each effect step are the "
                            "frames this run actually rendered.")

    # ---- M2-F.1 combatant state, 022-C §4 and §16 ----
    # A SEPARATE ITEM FROM `world-battle`, and the split is deliberate.
    # `world-battle` drives the PRESENTATION surface and captures all eight
    # environment/formation scenes; this drives the MODEL -- 235 bytes of
    # combatant state read on an unrelated emulator -- and the two cases a
    # gesture can reach without injection: an environment change preserving
    # every byte, and repeated formation replacement re-establishing the
    # enemy half while the party is untouched.
    #
    # **IT CANNOT PROVE THE STALE-STATE CASES AND DOES NOT CLAIM TO.** No
    # mechanic writes a combatant field after initialization, so no gesture
    # can produce a wounded enemy, a stale mark or an applied status;
    # demonstrating that a replacement CLEARS those needs injection, which is
    # instrumented, and lives in `test_emulated_combat.py` and the fourteen
    # negative controls. The script says so at the top.
    if want("world-combat"):
        suite.run_item("qualify_world_combat.lua", "authentic",
                       name="world-combat", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M2-F.1 combatant state, AUTHENTIC: entry, an "
                            "environment change, repeated formation "
                            "replacement, command navigation, the dispatch "
                            "animation, the exit and the restored "
                            "exploration frame, all driven through the "
                            "controller. The party half of the model is "
                            "compared against `pty_*` read from the same RAM "
                            "on the same frame, so the script needs no "
                            "authored expectation and the two sides are "
                            "written by different code in different banks. "
                            "Also measures the presentation animation's "
                            "duration, which 022-C §6.3 requires restored to "
                            "the accepted 26 frames after Candidate B's "
                            "four-frame synthetic resolve window was not "
                            "adopted.")

    # ---- 025-E: THE FIRST MESEN ITEM ABOUT A MECHANIC ----
    # `world-battle` drives the presentation surface and `world-combat` reads
    # the combatant model; NEITHER could say anything about a mechanic,
    # because until 025-C none existed -- `world-combat`'s own header records
    # that no gesture could produce a wounded enemy or an applied status.
    #
    # **THE MP CLAIM IS RENDERED RATHER THAN STATEFUL, AND THAT IS WHY THE
    # ITEM EXISTS.** 024-E-R1 found the panel displaying the PERSISTENT party
    # HP through six damaging attacks -- six decreases in `cb_hp` and zero
    # changes on screen -- past a qualification that read `cb_hp_*` and never
    # the nametable. Giving abilities real MP costs reached the same door from
    # the other side, so this script DECODES the MP field out of the
    # nametable and requires it to agree with `cb_mp_*`.
    #
    # The refusal cases -- an unaffordable ability, a silenced caster,
    # Poison's 1 HP floor -- need a prepared pool or status and are
    # INSTRUMENTED. They are in `test_emulated_abilities.py` and the thirteen
    # negative controls, and their evidence may never be cited as describing
    # unmodified gameplay.
    if want("world-abilities"):
        suite.run_item("qualify_world_abilities.lua", "authentic",
                       name="world-abilities", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M2-F.5 abilities, costs and statuses, "
                            "AUTHENTIC: the ability submenu, a cast driven "
                            "through the menu, the cost paid, the status "
                            "panel's MP field DECODED FROM THE NAMETABLE and "
                            "required to agree with `cb_mp_*`, every "
                            "published enemy command checked against the set "
                            "the resolver executes, and the packed status "
                            "bytes checked for a kind with no duration. The "
                            "magnitudes are NOT pinned: 025-A D4 makes every "
                            "numerical balance parameter demonstration "
                            "content.")

    # ---- 022-B.1R §3: THE SAME SCRIPT ON CANDIDATE B ----
    # Rendered Mesen output for the recommended dispatcher, captured by the
    # SAME script that captures the baseline's, so the two screenshot sets are
    # frame-for-frame comparable. This is an ISOLATED QUALIFICATION BUILD, not
    # production: the dispatcher candidates are never linked into the shipped
    # ROM. The PPU-state comparison of the qualification report §6 is retained
    # as a SEPARATE oracle -- it reads nametable, attribute and OAM bytes,
    # where this reads the framebuffer an unrelated emulator actually drew.
    # **RETIRED WITH THE CANDIDATES THEY RENDER, AND OPT-IN ONLY.**
    # 022-C.1 adopted Candidate B into production and deleted both candidate
    # make targets, so `build/jrpg-candidate-b.nes` and
    # `build/jrpg-accepted-m2e.nes` cannot be rebuilt from a clean tree --
    # a default run on a fresh clone would fail on a MISSING ROM and the
    # failure would say nothing about this milestone. Their rendered evidence
    # IS the 022-B.1R record and stands, in `evidence/m2f-execution/`; what is
    # no longer true is that they can be re-run without first recreating the
    # candidate builds by hand. Named explicitly with --only, they still work
    # if the ROM is present.
    if want("world-battle-candb") and groups is not None:
        suite.run_item("qualify_world_battle.lua", "authentic",
                       name="world-battle-candb", timeout=1800,
                       rom_name="jrpg-candidate-b", symbols="world",
                       note="022-B Candidate B, AUTHENTIC, FIXTURE-ISOLATED "
                            "BUILD: the same battle script as world-battle, "
                            "run against the state-driven dispatcher so the "
                            "rendered frames can be compared against the "
                            "baseline's frame for frame.")

    # ---- 022-B.1R SUPPLEMENT §1: THE ACCEPTED M2-E ROM ITSELF ----
    # The accepted artifact is PRESERVED, not rebuilt, so its map and debug
    # file are not in the tree; the supplement asks for them to be recovered
    # through an isolated reproducible build of e1b1758 and for the SAME
    # rendering qualification to run against it. That is what distinguishes
    # "the relocation changed nothing visible" from "the relocation was never
    # compared".
    if want("world-battle-accepted") and groups is not None:
        suite.run_item("qualify_world_battle.lua", "authentic",
                       name="world-battle-accepted", timeout=1800,
                       rom_name="jrpg-accepted-m2e", symbols="world",
                       note="THE ACCEPTED M2-E ROM 3a78f482..., rebuilt "
                            "byte-identically from e1b1758 in an isolated "
                            "worktree. The same battle script as "
                            "world-battle and world-battle-candb, so all "
                            "three rendered sets are comparable frame for "
                            "frame.")

    # ---- M2-C persistent party state, a FIFTH ROM target ----
    if want("world-party"):
        suite.run_item("qualify_world_party.lua", "authentic",
                       name="world-party", timeout=900,
                       rom_name="jrpg-party-fixture", symbols="party",
                       note="M2-C persistent party state, on a TEST-ONLY "
                            "build. AUTHENTIC: the probe scripts itself from "
                            "frame_count and the only input is the ordinary "
                            "map-selector gesture. The expected values are "
                            "computed in the script from the documented "
                            "pattern, and every field is read straight out "
                            "of RAM rather than through party_get -- a check "
                            "that used the routine it is checking could not "
                            "tell a correct value from a consistently wrong "
                            "address. The central property is persistence "
                            "across repeated map transitions: load_scene "
                            "must not touch party state.")

    if want("world-water"):
        suite.run_item("qualify_world_water.lua", "authentic",
                       name="world-water", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-E animated water. Two independent kinds of "
                            "evidence and NEITHER is a mapper shadow: the "
                            "MAPPED PPU pattern table, read through the "
                            "current banking, proves the water tiles cycle "
                            "and that every other background byte and the "
                            "whole sprite table are identical across banks; "
                            "and emu.getScreenBuffer proves the change is "
                            "actually visible, lands only on cadence frames "
                            "-- so there is no partial-frame change -- and "
                            "survives a moving camera and a scene load. The "
                            "Python emulator can see the first half and not "
                            "the second, because it models PPU memory and "
                            "not video.")

    if want("world-visibility"):
        suite.run_item("qualify_world_visibility.lua", "authentic",
                       name="world-visibility", timeout=900,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-D.5 diagnostic scene visibility from ACTUAL "
                            "VIDEO. Two explanations of the same black screen "
                            "were wrong: load_scene does not write dark "
                            "palettes, and rendering was off rather than on. "
                            "This pairs the rendered frame with the runtime "
                            "state every frame and bounds the window in which "
                            "the ppu_mask SHADOW claims rendering while the "
                            "screen is still flat -- the register follows the "
                            "shadow by one vblank wait inside frame_begin, so "
                            "at frame granularity it can coincide at most "
                            "once. The Python emulator cannot see video at "
                            "all, which is why this half has to live here.")

    if want("world-tear"):
        suite.run_item("qualify_world_tear.lua", "authentic",
                       name="world-tear", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-E final: SPATIAL frame-consistency for "
                            "animated water. A torn frame is stable from one "
                            "frame to the next, so a temporal cadence check "
                            "cannot see one -- three such checks all passed "
                            "on the deliberately mistimed build. This "
                            "captures settled reference images of the water "
                            "region, one per bank, and requires every frame "
                            "of a full cycle to match EXACTLY ONE of them. A "
                            "frame drawn partly from the old bank and partly "
                            "from the new matches none.")

    if want("world-clamp"):
        suite.run_item("qualify_world_clamp.lua", "authentic",
                       name="world-clamp", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="M1-E-A: the eastern camera clamp from ACTUAL "
                            "RENDERED PIXELS. Compares three vertical strips "
                            "of ONE frame -- the corrupted left edge, the "
                            "shoreline beside it (also palette 1) and grass "
                            "(palette 0) -- which makes it independent of the "
                            "water animation phase, because the animation "
                            "permutes which pixels carry a colour and never "
                            "introduces one outside the palette. Reads no "
                            "attribute byte and no mapper shadow.")

    if want("clamp-capture"):
        suite.run_item("experiment_clamp_attr.lua", "authentic",
                       name="clamp-capture", timeout=1800,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="Assignment 014-A: authentic screenshots around "
                            "the eastern camera clamp, where the leftmost "
                            "visible background column renders in the wrong "
                            "palette. An EXPERIMENT -- it asserts almost "
                            "nothing and exists to produce evidence a human "
                            "looks at.")

    if want("capture-transition"):
        suite.run_item("capture_transition.lua", "authentic",
                       name="capture-transition", timeout=1800,
                       args=["frames=72"],
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="a per-frame PNG sequence of one transition in "
                            "the approved presentation. Mesen's Lua API has "
                            "no video recorder, so the sequence is assembled "
                            "host-side at the NTSC rate; it is also what "
                            "tools/frame_luminance.py measures the ramp's "
                            "brightness from")

    if want("world-timing"):
        suite.run_item("qualify_world_timing.lua", "authentic",
                       name="world-timing", timeout=900,
                       rom_name="jrpg-engine-demo", symbols="world",
                       note="production frame budget: steady state against "
                            "forced-blank scene loading, and the headroom left")

    if want("world-stress"):
        rec = suite.run_item("qualify_world_stress.lua", "authentic",
                             name="world-stress",
                             args=[f"frames={a.world_stress_frames}"],
                             timeout=1200, rom_name="jrpg-engine-demo",
                             symbols="world",
                             note=f"production stability, "
                                  f"{a.world_stress_frames} frames")
        emulated = a.world_stress_frames / 60.0988
        if emulated < 300:
            rec["shortfall"] = (
                f"{a.world_stress_frames} frames is {emulated:.1f} emulated "
                f"seconds, short of the 300 (five minutes) Assignment 005 "
                f"section 16 requires for M1-A")

    if want("transport"):
        suite.run_item("transport_check.lua", "instrumented",
                       name="transport-check", timeout=600,
                       keep_nvram=suite.nvram / "transport.sav",
                       note="transport round trip and save-diagnostic fault "
                            "injection; corrupts save memory on purpose")

    # ---------------------------------------------------------------- summary
    total_checks = sum(i.get("checks", 0) or 0 for i in suite.items)
    failed_items = [i for i in suite.items if not i["ok"]]
    # **PER-ITEM ROM PROVENANCE, 022-E.3-R §8.** The top level used to carry
    # the DIAGNOSTIC ROM's path and hash unconditionally, whatever the items in
    # the run actually booted -- so a run of the three production items
    # reported `cd02c56a...`, the diagnostic artifact, as though it were the
    # qualified one. A reader comparing that against a production candidate's
    # SHA-256 would find a mismatch that means nothing. The identity is now
    # recorded per ROM NAME, for exactly the ROMs this run used, and each item
    # already carries its own `rom_sha256` in its own result file.
    roms = {}
    for i in suite.items:
        name = i.get("rom") or "m0-diagnostics"
        path = REPO / "build" / f"{name}.nes"
        if name not in roms and path.exists():
            roms[name] = {"path": str(path), "sha256": sha256(path)}
    summary = {
        "emulator": "Mesen 2.1.1 (containerised, reference configuration)",
        "roms_used": roms,
        "items": suite.items,
        "item_count": len(suite.items),
        "total_checks": total_checks,
        "failed_items": [i["name"] for i in failed_items],
        "stress_frames_requested": a.stress_frames,
        "all_ok": not failed_items,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "qualification-summary.json").write_text(
        json.dumps(summary, indent=2) + "\n")

    print()
    print(f"{len(suite.items)} items, {total_checks} checks, "
          f"{len(failed_items)} items failed")
    for i in failed_items:
        print(f"  FAILED {i['name']}")
        for f in i.get("failures", [])[:5]:
            print(f"     {f}")
        if i.get("suspected_blocker"):
            print(f"     NOTE {i['suspected_blocker']}")
    print(f"summary written to {out / 'qualification-summary.json'}")
    return 0 if not failed_items else 1


if __name__ == "__main__":
    sys.exit(main())
