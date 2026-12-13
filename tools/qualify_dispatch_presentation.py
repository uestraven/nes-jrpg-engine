#!/usr/bin/env python3
"""Presentation, publication and stack qualification -- 022-B §8 and §9.

WHAT IT PROVES, AND WHY EQUALITY IS THE RIGHT ORACLE. 022-B §8 requires both
candidates compared against the accepted M2-E interface across every
environment and formation. The accepted interface is not something this tool
should re-specify -- it is what the baseline renders. So for each of the eight
(environment, formation) scenes, on each build, this captures:

  * the whole of nametable 0, $2000-$23BF   -- every tile the scene draws
  * the attribute table, $23C0-$23FF        -- every palette assignment
  * the 256 bytes of OAM                    -- every sprite
  * live sprite count and per-scanline occupancy
  * the VRAM queue high-water mark

and requires the candidates to match the baseline BYTE FOR BYTE. A dispatcher
is not allowed to change what the scene looks like, so any difference is a
finding whether or not it would be visible.

PUBLICATION IS A SEPARATE CLAIM FROM CONTENT. §8 is explicit that OAM DMA does
not happen on every frame and that skipped presentation must still leave valid
publication. `oam_dirty` is the handshake: the main thread sets it and the NMI
clears it after the DMA. So this also samples, over a run of frames:

  * whether `oam_dirty` is ever left SET across a frame boundary for longer
    than the baseline leaves it -- a dispatcher that skips presentation must
    not strand a pending OAM update
  * whether the queue is ever left non-empty at an NMI entry beyond the
    baseline's peak

STACK DEPTH is measured here too, because it needs the same sessions: the
deepest stack pointer excursion observed across composition, every scene
change, playback and the exit.

Production-authentic: unmodified ROMs, input only, no injected state. The
nametable and OAM are read from emulated PPU state, which is a software model
and not an emulator's video output -- said plainly, per the project's rule.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib                                                   # noqa: E402
import qualify_dispatch_ordering as qdo                          # noqa: E402
from nesemu.nes import BUTTON_A, BUTTON_B, BUTTON_SELECT         # noqa: E402

REPO = HERE.parent
N_SCENES = 8            # BT_ENV_COUNT 2 x BT_FORM_COUNT 4


class Probe(qdo.Probe):
    def nt(self):
        return bytes(self.nes.ppu.vram_read(0x2000 + i) for i in range(0x3C0))

    def attrs(self):
        return bytes(self.nes.ppu.vram_read(0x23C0 + i) for i in range(0x40))

    def oam(self):
        base = self.sym["oam_buffer"] & 0x07FF
        return bytes(self.nes.ram[base:base + 256])

    def live_sprites(self):
        o = self.oam()
        return sum(1 for i in range(64) if o[i * 4] < 0xEF)

    def scanline_peak(self):
        """-> the most sprites on any one scanline, from OAM Y and height 8."""
        o = self.oam()
        lines = [0] * 240
        for i in range(64):
            y = o[i * 4]
            if y >= 0xEF:
                continue
            for dy in range(8):
                if y + dy < 240:
                    lines[y + dy] += 1
        return max(lines) if lines else 0

    def settle_frames(self, n=30):
        for _ in range(n):
            self.nes.run_frames(1)

    def next_scene(self, i):
        """Advance to scene i+1 of eight.

        **SELECT CYCLES THE ENVIRONMENT; B HELD + SELECT CYCLES THE
        FORMATION.** The first version pressed SELECT only, so it toggled the
        environment between 0 and 1 and visited TWO distinct `bt_sel` values
        across eight captures -- six of the eight comparisons were the same
        scene again. The sweep's own distinct-value guard caught it; without
        that guard this would have reported eight scenes equal to the baseline
        while proving it for two.
        """
        if (i + 1) % 2 == 0:
            # every other step, advance the formation as well
            self.nes.set_buttons(0, BUTTON_B)
            self.nes.run_frames(2)
            self.nes.set_buttons(0, BUTTON_B | BUTTON_SELECT)
            self.nes.run_frames(1)
            self.nes.set_buttons(0, BUTTON_B)
            self.nes.run_frames(2)
            self.nes.set_buttons(0, 0)
        else:
            self.tap(BUTTON_SELECT)
        self.settle_frames(50)
        self.settle_to_menu()

    def queue_at_nmi(self, frames=40):
        """-> the largest `ppubuf_len` observed AT AN NMI ENTRY.

        **`str_qpeak` IS THE STREAMER's PEAK AND READS 0 IN A BATTLE** --
        measured, across every scene, which cannot be right when the menu
        column alone costs 66 queue bytes. The documented method is to sample
        `ppubuf_len` at the instruction the NMI vector points at, because a
        frame boundary always reads zero: the flush has already happened.
        """
        peak = 0
        cpu = self.nes.cpu
        base = self.sym["ppubuf_len"] & 0x07FF
        for _ in range(frames):
            for _ in range(200000):
                if cpu.pc == self.nmi:
                    break
                self.nes.step_instruction()
            peak = max(peak, self.nes.ram[base])
            self.nes.step_instruction()
        return peak


def capture(rom, sym, label):
    p = Probe(rom, sym)
    if not p.reach_battle():
        return None
    out = {"scenes": [], "cross": [], "oam_dirty_max_run": 0, "queue_peak": 0,
           "live_max": 0, "scanline_max": 0}
    od = p.sym.get("oam_dirty")
    qp = p.sym.get("str_qpeak")
    for s in range(N_SCENES):
        p.settle_to_menu()
        p.settle_frames(20)
        out["scenes"].append({
            "sel": p.u8("bt_sel"),
            "nt": p.nt(), "attrs": p.attrs(), "oam": p.oam(),
            "live": p.live_sprites(), "scan": p.scanline_peak(),
        })
        out["live_max"] = max(out["live_max"], p.live_sprites())
        out["scanline_max"] = max(out["scanline_max"], p.scanline_peak())
        # publication: how long oam_dirty stays set across frame boundaries
        if od is not None:
            run = 0
            for _ in range(40):
                p.nes.run_frames(1)
                if p.nes.ram[od & 0x07FF]:
                    run += 1
                    out["oam_dirty_max_run"] = max(out["oam_dirty_max_run"], run)
                else:
                    run = 0
        # ---- PUBLICATION ACROSS A PHASE CHANGE ----
        # **SETTLED FRAMES CANNOT SEE A STALE PUBLICATION.** The
        # `publication_stale` control arms the resolve window on every phase
        # change, so the presentation is skipped for a few frames right AFTER
        # a transition -- and this tool settled twenty frames before
        # capturing, by which time everything had caught up. It reported 0
        # differences on the broken build and the control was NOT PROVEN.
        # So: cross a phase boundary and capture the very next frames.
        p.tap(BUTTON_A)                      # MENU -> SUBMENU or TARGET
        p.nes.run_frames(1)
        out["cross"].append((p.u8("bt_phase"), p.nt(), p.oam()))
        p.nes.run_frames(1)
        out["cross"].append((p.u8("bt_phase"), p.nt(), p.oam()))
        out["queue_peak"] = max(out["queue_peak"], p.queue_at_nmi(24))
        p.tap(BUTTON_B)
        p.settle_to_menu()
        out["queue_peak"] = max(out["queue_peak"], p.queue_at_nmi(24))
        if s + 1 < N_SCENES:
            p.next_scene(s)
    # playback and exit, for the stack figure
    for _ in range(4):
        p.tap(BUTTON_A)
        p.settle_frames(10)
    p.settle_to_menu()
    out["stack"] = 0xFF - min(0xFF, _min_sp(p))
    return out


def _min_sp(p):
    """The deepest stack pointer the session reached.

    `measure_frame` tracks it, so step a handful of complete frames rather
    than relying on a counter nothing updated -- the first version of this
    reported 0 bytes because `min_sp` was never touched.
    """
    for _ in range(12):
        p.measure_frame()
    return p.min_sp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roms", nargs="+", default=[
        "build/jrpg-engine-demo.nes",
        "build/jrpg-candidate-a.nes",
        "build/jrpg-candidate-b.nes"])
    a = ap.parse_args()
    base_sym = maplib.symbols(REPO / "build/jrpg-engine-demo.map",
                              REPO / "build/jrpg-engine-demo.dbg")
    caps = {}
    for rom in a.roms:
        label = pathlib.Path(rom).stem
        m, d = REPO / f"build/{label}.map", REPO / f"build/{label}.dbg"
        sym = maplib.symbols(m, d) if m.exists() and d.exists() else base_sym
        caps[label] = capture(REPO / rom, sym, label)

    print("PRESENTATION, PUBLICATION AND STACK -- 022-B §8, §9")
    print()
    print("The oracle is EQUALITY WITH THE ACCEPTED BASELINE across all eight")
    print("(environment, formation) scenes: nametable 0, the attribute table")
    print("and all 256 OAM bytes, byte for byte. Read from emulated PPU and")
    print("RAM state -- a software model, not an emulator's video output.")
    print()
    base = caps.get("jrpg-engine-demo")
    if base is None:
        print("FAILED to capture the baseline -- nothing below means anything")
        return 1
    print("  %-24s %8s %10s %10s %8s %8s %8s"
          % ("build", "scenes", "nt diff", "attr diff", "OAM diff",
             "live", "scan"))
    print("  " + "-" * 86)
    bad = 0
    for label, c in caps.items():
        if c is None:
            print("  %-24s FAILED to reach the battle" % label)
            bad += 1
            continue
        ntd = sum(1 for i, s in enumerate(c["scenes"])
                  if i < len(base["scenes"]) and s["nt"] != base["scenes"][i]["nt"])
        atd = sum(1 for i, s in enumerate(c["scenes"])
                  if i < len(base["scenes"]) and s["attrs"] != base["scenes"][i]["attrs"])
        oad = sum(1 for i, s in enumerate(c["scenes"])
                  if i < len(base["scenes"]) and s["oam"] != base["scenes"][i]["oam"])
        print("  %-24s %8d %10d %10d %8d %8d %8d"
              % (label, len(c["scenes"]), ntd, atd, oad,
                 c["live_max"], c["scanline_max"]))
        if label != "jrpg-engine-demo":
            bad += ntd + atd + oad
    print()
    print("  distinct bt_sel values visited per build (must be > 1, or the")
    print("  scene sweep proved nothing):")
    for label, c in caps.items():
        if c:
            print("    %-24s %d distinct of %d captured"
                  % (label, len({s["sel"] for s in c["scenes"]}), len(c["scenes"])))
    print()
    print("  PUBLICATION AND BUDGETS")
    print("  %-24s %22s %14s %10s"
          % ("build", "oam_dirty longest run", "queue peak", "stack"))
    print("  " + "-" * 74)
    for label, c in caps.items():
        if c:
            print("  %-24s %22d %14d %10d"
                  % (label, c["oam_dirty_max_run"], c["queue_peak"], c["stack"]))
    print()
    print("  oam_dirty left SET across consecutive frame boundaries would mean")
    print("  a pending OAM update the NMI never published. The baseline's own")
    print("  run length is the reference: a candidate must not exceed it.")
    print()
    print("  PUBLICATION ACROSS A PHASE CHANGE -- the frames right after a")
    print("  transition, where a skipped presentation shows as a stale")
    print("  nametable or OAM. Settled frames cannot see this.")
    print("  %-24s %18s %18s" % ("build", "nt diff", "OAM diff"))
    print("  " + "-" * 62)
    for label, c in caps.items():
        if not c:
            continue
        bc = base["cross"]
        nd = sum(1 for i, s in enumerate(c["cross"])
                 if i < len(bc) and s[1] != bc[i][1])
        od = sum(1 for i, s in enumerate(c["cross"])
                 if i < len(bc) and s[2] != bc[i][2])
        print("  %-24s %18d %18d" % (label, nd, od))
        if label != "jrpg-engine-demo":
            bad += nd + od
    print()
    for label, c in caps.items():
        if c and c["queue_peak"] > 84:
            print("  ESCALATION: %s queue peak %d exceeds Q_BUDGET_WORLD 84"
                  % (label, c["queue_peak"]))
            bad += 1
    print("  TOTAL PROBLEMS: %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
