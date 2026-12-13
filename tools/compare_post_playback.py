import pathlib, sys
sys.path.insert(0,'tools')
import maplib, qualify_dispatch_presentation as qp
from nesemu.nes import BUTTON_A, BUTTON_B
bs = maplib.symbols(pathlib.Path('build/jrpg-engine-demo.map'), pathlib.Path('build/jrpg-engine-demo.dbg'))
cs = maplib.symbols(pathlib.Path('build/jrpg-candidate-b.map'), pathlib.Path('build/jrpg-candidate-b.dbg'))
def after_playback(rom, sym):
    p = qp.Probe(pathlib.Path(rom), sym); assert p.reach_battle(), rom
    for _ in range(6):
        if p.phase()==5: break
        p.tap(BUTTON_A); p.nes.run_frames(6)
    for _ in range(300):
        p.nes.run_frames(1)
        if p.phase()!=5: break
    p.settle_to_menu(); p.settle_frames(30)
    return p
a = after_playback('build/jrpg-engine-demo.nes', bs)
b = after_playback('build/jrpg-candidate-b.nes', cs)
d = lambda x,y: sum(1 for i in range(len(x)) if x[i]!=y[i])
print("AFTER a completed playback, baseline vs Candidate B:")
print("  nametable 0 differing bytes : %d of 960" % d(a.nt(), b.nt()))
print("  attribute table             : %d of 64"  % d(a.attrs(), b.attrs()))
print("  OAM                         : %d of 256" % d(a.oam(), b.oam()))
oa, ob = a.oam(), b.oam()
idx=[i for i in range(256) if oa[i]!=ob[i]]
print("  differing OAM byte indices  : %s" % idx[:16])
print("  byte roles (i%%4: 0=Y 1=tile 2=attr 3=X):",
      sorted({i%4 for i in idx}))
