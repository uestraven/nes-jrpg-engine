"""Does bank 4 ever read through window B during a battle? -- 022-A section 5.

OBSERVATION ONLY: wraps NES.cpu_read to COUNT reads in $A000-$BFFF. No state is
injected, no memory is written, the ROM is unmodified. Non-production evidence.
"""
import pathlib, sys
sys.path.insert(0, 'tools')
import maplib
import measure_battle_frame as mbf
from nesemu.nes import NES, BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_SELECT, BUTTON_UP

sym = maplib.symbols(pathlib.Path('build/jrpg-engine-demo.map'),
                     pathlib.Path('build/jrpg-engine-demo.dbg'))
probe = mbf.BattleFrame(pathlib.Path('build/jrpg-engine-demo.nes'), sym)

hits = {}
orig = NES.cpu_read
armed = [False]
def spy(self, addr):
    if armed[0] and 0xA000 <= addr <= 0xBFFF:
        hits[addr] = hits.get(addr, 0) + 1
    return orig(self, addr)
NES.cpu_read = spy

print("exploration baseline (window B SHOULD be read -- the streamer reads maps):")
armed[0] = True
probe.nes.run_frames(60)
print("  reads in $A000-$BFFF over 60 exploration frames: %d distinct, %d total"
      % (len(hits), sum(hits.values())))
base_total = sum(hits.values())

hits.clear(); armed[0] = False
if not probe.enter_battle():
    print("FAILED to enter a battle"); sys.exit(1)
print("entered battle: bt_phase=%d fade_level=%d" % (probe.phase(), probe.u8('fade_level')))

armed[0] = True
script = [(0, 30), (BUTTON_DOWN, 6), (BUTTON_UP, 6), (BUTTON_A, 10), (0, 20),
          (BUTTON_B, 8), (BUTTON_A, 10), (BUTTON_A, 10), (0, 30),
          (BUTTON_SELECT, 10), (0, 30)]
frames = 0
for btn, n in script:
    probe.nes.set_buttons(0, btn)
    for _ in range(n):
        probe.nes.run_frames(1); frames += 1
    probe.nes.set_buttons(0, 0); probe.nes.run_frames(2); frames += 2
armed[0] = False
print()
print("BATTLE: %d frames measured, bt_phase=%d at the end" % (frames, probe.phase()))
print("  reads in $A000-$BFFF during the battle: %d distinct, %d total"
      % (len(hits), sum(hits.values())))
if hits:
    for a in sorted(hits)[:12]:
        print("    $%04X  x%d" % (a, hits[a]))
else:
    print("    NONE -- window B is not read while the battle owns the screen")
print()
print("exploration control total was %d, so the spy demonstrably WORKS." % base_total)
