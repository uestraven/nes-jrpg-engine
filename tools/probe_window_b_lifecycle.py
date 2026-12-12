"""Window-B reads across the WHOLE battle lifecycle -- 022-A.1 section 5.

The 022-A probe armed only AFTER the fade-in completed, so it covered the
interactive frames and NOTHING ELSE. This arms across every phase the
assignment enumerates, and attributes each read to the phase it happened in.
Observation only: no state injected, no memory written.
"""
import pathlib, sys
sys.path.insert(0, 'tools')
import maplib, measure_battle_frame as mbf
from nesemu.nes import NES, BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_SELECT, BUTTON_UP

sym = maplib.symbols(pathlib.Path('build/jrpg-engine-demo.map'),
                     pathlib.Path('build/jrpg-engine-demo.dbg'))
p = mbf.BattleFrame(pathlib.Path('build/jrpg-engine-demo.nes'), sym)

phase = ["(unarmed)"]
tally = {}
orig = NES.cpu_read
def spy(self, addr):
    if 0xA000 <= addr <= 0xBFFF and phase[0] != "(unarmed)":
        d = tally.setdefault(phase[0], [0, set()])
        d[0] += 1; d[1].add(addr)
    return orig(self, addr)
NES.cpu_read = spy

def run(n):
    for _ in range(n): p.nes.run_frames(1)

phase[0] = "1. exploration steady (CONTROL)"
run(40)

# entry gesture + everything through the fade-in
phase[0] = "2-6. entry: fade_out, init_state, compose, fade_in"
p.nes.set_buttons(0, BUTTON_SELECT | BUTTON_A)
for _ in range(120):
    p.nes.run_frames(1)
    if p.u8("pad1") == (BUTTON_SELECT | BUTTON_A): break
p.nes.run_frames(3); p.nes.set_buttons(0, 0)
for _ in range(400):
    p.nes.run_frames(1)
    if p.phase() not in (0, 1) and p.u8("fade_level") == 0: break
entered = p.phase() not in (0, 1)
print("entered battle: %s  bt_phase=%d" % (entered, p.phase()))

phase[0] = "7. interactive battle frames"
for btn, n in [(0, 20), (BUTTON_DOWN, 6), (BUTTON_UP, 6), (BUTTON_A, 10),
               (0, 15), (BUTTON_B, 8), (BUTTON_A, 10), (BUTTON_A, 10), (0, 20)]:
    p.nes.set_buttons(0, btn); run(n); p.nes.set_buttons(0, 0); run(2)

phase[0] = "8. recomposition (SELECT)"
p.nes.set_buttons(0, BUTTON_SELECT); run(10); p.nes.set_buttons(0, 0); run(40)

phase[0] = "9-10. exit: fade_out, restore, load_scene, reconstruction"
p.nes.set_buttons(0, 0x10)   # START leaves the battle
for _ in range(120):
    p.nes.run_frames(1)
    if p.u8("pad1") == 0x10: break
p.nes.run_frames(3); p.nes.set_buttons(0, 0)
for _ in range(500):
    p.nes.run_frames(1)
    if p.phase() == 0: break
print("returned to exploration: bt_phase=%d" % p.phase())
phase[0] = "11. exploration after return"
run(40)
phase[0] = "(unarmed)"

print()
print("%-46s %8s %10s" % ("phase", "reads", "distinct"))
print("-" * 66)
for k in ["1. exploration steady (CONTROL)",
          "2-6. entry: fade_out, init_state, compose, fade_in",
          "7. interactive battle frames",
          "8. recomposition (SELECT)",
          "9-10. exit: fade_out, restore, load_scene, reconstruction",
          "11. exploration after return"]:
    n, s = tally.get(k, [0, set()])
    print("%-46s %8d %10d" % (k, n, len(s)))
