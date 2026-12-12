#!/usr/bin/env python3
"""Window-B mapping lifecycle for the relocated battle resources -- 022-B.2.

WHAT IT PROVES. The battle resource bank must be in window B from BEFORE the
first operation that reads a relocated byte until AFTER the fade out, and
exploration's map bank must be back before any map access resumes. This samples
the MMC3 R7 shadow (`mmc3_banks + 7`) at every phase boundary AND counts reads
in $A000-$BFFF, because the two claims are different: the shadow says what is
mapped, the read count says whether anyone looked.

It also asserts the NEGATIVE: that no read in $A000-$BFFF happens while the
WRONG bank is mapped for the reader's purpose -- a map read with bank 6 mapped,
or a battle-resource read with bank 1 mapped. That is the defect
`break_battle_res_bank.py` and `break_battle_res_stale.py` inject.

Observation only: no state injected, no memory written, ROM unmodified.
Production-authentic evidence.
"""
import pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib, measure_battle_frame as mbf
from nesemu.nes import (NES, BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_RIGHT,
                        BUTTON_SELECT, BUTTON_START, BUTTON_UP)

REPO = HERE.parent
MAPS_BANK = 1
RES_BANK = 6

def main():
    sym = maplib.symbols(REPO / "build/jrpg-engine-demo.map",
                         REPO / "build/jrpg-engine-demo.dbg")
    p = mbf.BattleFrame(REPO / "build/jrpg-engine-demo.nes", sym)
    r7 = (sym["mmc3_banks"] & 0x07FF) + 7

    phase = ["exploration before entry"]
    tally = {}
    orig = NES.cpu_read
    def spy(self, addr):
        if 0xA000 <= addr <= 0xBFFF:
            d = tally.setdefault(phase[0], [0, set(), set()])
            d[0] += 1; d[1].add(addr); d[2].add(self.ram[r7])
        return orig(self, addr)
    NES.cpu_read = spy

    def bank(): return p.nes.ram[r7]
    def run(n):
        for _ in range(n): p.nes.run_frames(1)

    rows = []
    def snap(label):
        rows.append((label, bank()))

    snap("boot / exploration")
    run(30)

    phase[0] = "entry: fade_out, map, init_state, compose, fade_in"
    p.nes.set_buttons(0, BUTTON_SELECT | BUTTON_A)
    for _ in range(120):
        p.nes.run_frames(1)
        if p.u8("pad1") == (BUTTON_SELECT | BUTTON_A): break
    p.nes.run_frames(3); p.nes.set_buttons(0, 0)
    for _ in range(400):
        p.nes.run_frames(1)
        if p.phase() not in (0, 1) and p.u8("fade_level") == 0: break
    snap("battle, composed and faded in")

    phase[0] = "interactive battle frames"
    for btn, n in [(0, 20), (BUTTON_DOWN, 6), (BUTTON_UP, 6), (BUTTON_A, 10),
                   (0, 15), (BUTTON_B, 8), (BUTTON_A, 10), (0, 20)]:
        p.nes.set_buttons(0, btn); run(n); p.nes.set_buttons(0, 0); run(2)
    snap("interactive")

    phase[0] = "recomposition (SELECT)"
    p.nes.set_buttons(0, BUTTON_SELECT); run(10); p.nes.set_buttons(0, 0); run(40)
    snap("after recomposition")

    phase[0] = "exit: fade_out, restore, load_scene, reconstruction"
    # RETURN TO THE MENU PHASE FIRST. `bt_input` handles START only in the
    # MENU branch, so a probe that presses it from TARGET or SUBMENU reports
    # "the battle never exited" -- and it does so on the ACCEPTED build too,
    # which is how this was identified as a probe defect and not a
    # regression. Measured on both builds. B cancels back one level.
    for _ in range(8):
        if p.phase() == 2: break
        p.press_mask(BUTTON_B)
        for _ in range(30):
            p.nes.run_frames(1)
            if p.phase() == 2: break
    p.nes.set_buttons(0, BUTTON_START)
    for _ in range(180):
        p.nes.run_frames(1)
        if p.u8("pad1") != 0: break
    p.nes.run_frames(3); p.nes.set_buttons(0, 0)
    for _ in range(180):
        p.nes.run_frames(1)
        if p.u8("pad1") == 0: break
    exited = False
    for _ in range(600):
        p.nes.run_frames(1)
        if p.phase() == 0:
            exited = True; break
    # AND VERIFY IT. Falling through this loop silently would make every
    # later assertion a measurement of a battle that never ended.
    if not exited:
        print("FATAL: the battle never exited -- no figures below mean anything")
        return 1
    snap("returned to exploration")
    phase[0] = "exploration after return"
    run(40)
    p.nes.set_buttons(0, BUTTON_RIGHT)   # walk, to force map reads
    run(60)
    p.nes.set_buttons(0, 0)
    snap("exploration, walking")

    NES.cpu_read = orig

    print("WINDOW B (MMC3 R7) AT EACH PHASE BOUNDARY")
    print("%-40s %s" % ("point", "bank in window B"))
    print("-" * 60)
    for label, b in rows:
        print("%-40s %d" % (label, b))
    print()
    print("READS IN $A000-$BFFF, AND WHICH BANK WAS MAPPED WHEN")
    print("%-50s %7s %9s  %s" % ("phase", "reads", "distinct", "banks seen"))
    print("-" * 86)
    for k in ["exploration before entry",
              "entry: fade_out, map, init_state, compose, fade_in",
              "interactive battle frames", "recomposition (SELECT)",
              "exit: fade_out, restore, load_scene, reconstruction",
              "exploration after return"]:
        n, s, bk = tally.get(k, [0, set(), set()])
        print("%-50s %7d %9d  %s" % (k, n, len(s), sorted(bk) if bk else "-"))

    checks, failed = 0, 0
    def check(cond, msg):
        nonlocal checks, failed
        checks += 1
        if not cond:
            failed += 1; print("  FAIL %s" % msg)
    print()
    print("ASSERTIONS")
    boot = dict(rows)["boot / exploration"]
    check(boot == MAPS_BANK, "window B at boot is bank %d, want %d" % (boot, MAPS_BANK))
    for label in ("battle, composed and faded in", "interactive", "after recomposition"):
        b = dict(rows)[label]
        check(b == RES_BANK, "window B at '%s' is bank %d, want %d" % (label, b, RES_BANK))
    for label in ("returned to exploration", "exploration, walking"):
        b = dict(rows)[label]
        check(b == MAPS_BANK, "window B at '%s' is bank %d, want %d" % (label, b, MAPS_BANK))
    # every read must have happened under a bank appropriate to its phase
    for k, want in (("entry: fade_out, map, init_state, compose, fade_in", RES_BANK),
                    ("interactive battle frames", RES_BANK),
                    ("recomposition (SELECT)", RES_BANK)):
        n, s, bk = tally.get(k, [0, set(), set()])
        check(bk <= {want}, "%s read window B under bank(s) %s, want only %d"
              % (k, sorted(bk), want))
    n, s, bk = tally.get("exploration after return", [0, set(), set()])
    check(bk <= {MAPS_BANK}, "post-return reads under bank(s) %s, want only %d"
          % (sorted(bk), MAPS_BANK))
    check(n > 0, "no window-B reads after the return -- the probe proved nothing")
    print("  %d checks, %d failed" % (checks, failed))
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
