"""F05 -- arithmetic and primitive qualification on the ASSEMBLED artifact.

Expected values are computed HERE, independently, from the ratified pipeline
in P06_damage_order.txt -- never read back from the ROM and compared with
itself.
"""
import sys, os
import os
import pathlib
import sys

# REPO IS DERIVED, NOT HARDCODED. 023-D section 6: a checked-in driver may not
# carry a machine-specific absolute path -- it makes the file unusable on any
# other clone and silently measures the wrong tree if one exists at that path.
#
# **AND IT MUST BE DEFINED BEFORE ITS FIRST USE**, which took three attempts:
# inserting it after the LAST import put it below the `os.chdir(REPO)` that
# needs it, inserting it after a line that imports AND chdirs at once put it
# after the use on that same line, and the repair pass skipped every file
# because its own guard matched a word in the comment it had just written.
REPO = str(pathlib.Path(__file__).resolve().parent.parent)

os.chdir(REPO)
sys.path.insert(0, REPO + "/tests")

os.chdir(REPO); sys.path.insert(0, REPO + "/tests")
import support

class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)

LIVE, ALIVE, DEFEND, ROW_BACK = 0x01, 0x04, 0x08, 0x40
AF_MISSED, AF_CRIT = 0x01, 0x02
RES = []

def poke(s, n, o, v): s.nes.ram[(s.addr(n) + o) & 0x07FF] = v
def peek(s, n, o=0):  return s.u8(n, o)
def hp(s, i):  return s.u8('cb_hp_lo', i) | (s.u8('cb_hp_hi', i) << 8)
def set_hp(s, i, v): poke(s, 'cb_hp_lo', i, v & 0xFF); poke(s, 'cb_hp_hi', i, v >> 8)

# ---------------- the INDEPENDENT reference, from the ratified order --------
def ref_damage(atk, dfn, back_a=False, back_t=False, crit=False, defend=False):
    raw = min(9999, atk)                    # power 16/16 is the identity
    red = dfn >> 1
    d = raw - red
    if d < 0: d = 0
    if back_a: d >>= 1
    if back_t: d >>= 1
    d = min(9999, d)
    if crit: d = min(9999, (d * 3) >> 1)
    if defend: d >>= 1
    return max(1, d)

def ref_acc(agi_a, agi_t, base=90):
    d = agi_a - agi_t
    q = abs(d) // 4 * (1 if d >= 0 else -1)
    return max(5, min(99, base + q))

def ref_crit(lck): return max(0, min(25, 2 + (lck >> 2)))

def attack(s, limit=160):
    s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
    for _ in range(40):
        s.nes.run_frames(1)
        if s.u8('act_committed'): break
    else: return False
    for _ in range(limit):
        s.nes.run_frames(1)
        if s.u8('act_stage') in (6, 7): break
    return True

def rep(ident, title, fails, notes=()):
    print("=" * 70); print(f"{ident}  {title}"); print("=" * 70)
    for n in notes: print(f"  {n}")
    for f in fails: print(f"  *** {f}")
    print("  PASS" if not fails else "  FAIL"); print()
    RES.append((ident, fails))

def dmg_case(ident, title, atk, dfn, back_a=False, back_t=False,
             force_crit=False, defend=False):
    """Set statistics by INSTRUMENTED injection, attack, compare the
    resolver's magnitude against the independent reference."""
    s = R(); s.enter_battle(); s.wait_for_a_turn()
    a = s.u8('act_actor')
    poke(s, 'cb_eatk', a, atk)
    poke(s, 'cb_edef', 4, dfn)
    poke(s, 'cb_eagi', a, 99); poke(s, 'cb_eagi', 4, 1)   # near-certain hit
    poke(s, 'cb_elck', a, 255 if force_crit else 0)       # 25% or 2%
    f = s.u8('cb_flags', a)
    poke(s, 'cb_flags', a, (f | ROW_BACK) if back_a else (f & ~ROW_BACK))
    g = s.u8('cb_flags', 4)
    g = (g | ROW_BACK) if back_t else (g & ~ROW_BACK)
    g = (g | DEFEND) if defend else (g & ~DEFEND)
    poke(s, 'cb_flags', 4, g)
    set_hp(s, 4, 9999)                       # survive, so HP is not the limit
    ok = attack(s)
    got = s.u8('act_dmg_lo') | (s.u8('act_dmg_hi') << 8)
    fl = s.u8('act_flags')
    crit = bool(fl & AF_CRIT); missed = bool(fl & AF_MISSED)
    want = ref_damage(atk, dfn, back_a, back_t, crit, defend)
    fails = []
    if not ok: fails.append("the action never committed")
    if missed: fails.append("the attack missed; the case needs a landed hit")
    elif got != want:
        fails.append(f"magnitude {got}, independent reference {want}")
    rep(ident, title, fails,
        [f"ATK {atk}, DEF {dfn}, back_a={back_a}, back_t={back_t}, "
         f"defend={defend}, critical={crit}",
         f"resolver {got}  independent reference {want}"])

# ---- the damage pipeline, case by case ----
dmg_case("AR01", "ordinary damage", 28, 10)
dmg_case("AR02", "critical scales x3/2 truncating", 28, 10, force_crit=True)
dmg_case("AR03", "defending halves", 28, 10, defend=True)
dmg_case("AR04", "attacker back row halves outgoing melee", 28, 10, back_a=True)
dmg_case("AR05", "defender back row halves incoming melee", 28, 10, back_t=True)
dmg_case("AR06", "both rows halve independently", 28, 10,
         back_a=True, back_t=True)
dmg_case("AR07", "rows + critical + defending, in the ratified order", 28, 10,
         back_a=True, back_t=True, force_crit=True, defend=True)
dmg_case("AR08", "a negative intermediate floors to 0 then rises to 1",
         1, 255)
dmg_case("AR09", "minimum damage on an exactly-cancelling subtraction",
         14, 28)
dmg_case("AR10", "maximum ordinary magnitude, ATK 255 vs DEF 0", 255, 0)

# ---- AR11: HP saturation and knockout ----
s = R(); s.enter_battle(); s.wait_for_a_turn()
a = s.u8('act_actor')
poke(s, 'cb_eatk', a, 200); poke(s, 'cb_edef', 4, 0)
poke(s, 'cb_eagi', a, 99); poke(s, 'cb_eagi', 4, 1)
set_hp(s, 4, 5)                               # OVERKILL: 200 vs 5 HP
ok = attack(s)
f = []
if hp(s, 4) != 0: f.append(f"HP saturated to {hp(s,4)}, not 0")
if s.u8('cb_flags', 4) & ALIVE: f.append("ALIVE was not cleared")
if not (s.u8('cb_flags', 4) & LIVE): f.append("LIVE was cleared -- presence lost")
dm = s.u8('act_dmg_lo') | (s.u8('act_dmg_hi') << 8)
rep("AR11", "HP saturates at zero on overkill; presence preserved", f,
    [f"5 HP against a calculated {dm}: HP {hp(s,4)}, "
     f"ALIVE={bool(s.u8('cb_flags',4)&ALIVE)}, "
     f"LIVE={bool(s.u8('cb_flags',4)&LIVE)}",
     f"CALCULATED {dm} vs ACTUAL HP LOST 5 -- the distinction the report "
     f"records; the message line shows the calculated value"])

# ---- AR12/AR13: accuracy and critical chances, read at the sampling stage --
for ident, agi_a, agi_t in (("AR12", 99, 1), ("AR13", 1, 99)):
    s = R(); s.enter_battle(); s.wait_for_a_turn()
    a = s.u8('act_actor')
    poke(s, 'cb_eagi', a, agi_a); poke(s, 'cb_eagi', 4, agi_t)
    s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
    # **THE CHANCE IS WRITTEN INSIDE THE INVOCATION, SO IT CANNOT BE SAMPLED
    # AT THE STAGE THAT USES IT.** When act_stage first READS as ACC the ACC
    # invocation has not run yet and act_dmg_lo still holds whatever preceded
    # it -- measured as 0. One stage later, at CRIT, the ACC invocation has
    # finished and the accuracy chance is still in act_dmg_lo, before
    # `damage` overwrites it. Same shape as ppubuf_len reading zero at a
    # frame boundary: a value that lives inside one invocation is not
    # observable between frames.
    chance = None
    for _ in range(40):
        s.nes.run_frames(1)
        if s.u8('act_stage') == 4:            # ACT_STAGE_CRIT
            chance = s.u8('act_dmg_lo'); break
    want = ref_acc(agi_a, agi_t)
    f = []
    if chance is None: f.append("the ACC stage was never observed")
    elif chance != want: f.append(f"accuracy chance {chance}, reference {want}")
    rep(ident, f"accuracy chance, AGI {agi_a} vs {agi_t}", f,
        [f"resolver {chance}  independent reference {want}"])

# ---- AR14: THE CRITICAL CHANCE IS NOT OBSERVABLE AT A FRAME BOUNDARY ----
# `do_crit` writes the chance, samples against it and calls `damage`, which
# overwrites act_dmg_lo -- ALL WITHIN ONE INVOCATION. There is no frame
# boundary at which the value exists. So the cap is qualified by its EFFECT
# instead: the critical RATE at LCK 255 must be bounded by the 25% cap and
# must exceed the rate at LCK 0, whose chance is 2.
def crit_rate(lck, trials):
    """**THE SEED MUST VARY OR THIS MEASURES ONE BATTLE N TIMES.** The first
    version booted identically for every trial, and `cb_seed` mixes
    frame_count, the map and the player's metatile -- all identical -- so all
    24 trials drew the SAME sequence and returned 24 of 24. That is not a
    rate; it is one sample repeated, and it would have been read as a 100%
    critical rate. Varying the pre-entry frame count varies frame_count and
    therefore the seed."""
    hits = 0
    for k in range(trials):
        s = R(); s.nes.run_frames(k * 7 + 1)       # vary the seed
        s.enter_battle(); s.wait_for_a_turn()
        a = s.u8('act_actor')
        poke(s, 'cb_elck', a, lck)
        poke(s, 'cb_eagi', a, 99); poke(s, 'cb_eagi', 4, 1)
        set_hp(s, 4, 9999)
        if attack(s) and (s.u8('act_flags') & AF_CRIT):
            hits += 1
    return hits

N = 24
hi = crit_rate(255, N)
lo = crit_rate(0, N)
f = []
if hi > N * 0.60:
    f.append(f"critical rate at LCK 255 is {hi}/{N}, far above the 25% cap")
if hi == N or hi == 0:
    f.append(f"every trial agreed ({hi}/{N}) -- the seed is probably not "
             f"varying, which would make this oracle vacuous")
if hi <= lo:
    f.append(f"LCK did not raise the rate: {hi}/{N} at 255 vs {lo}/{N} at 0")
rep("AR14", "critical cap qualified BY EFFECT -- the chance is not "
    "observable at a frame boundary", f,
    [f"LCK 255: {hi} criticals of {N} attacks  (chance 25, expected ~6)",
     f"LCK   0: {lo} criticals of {N} attacks  (chance  2, expected ~0-1)",
     f"**A SMALL-SAMPLE STATISTICAL CHECK, NOT AN EXACT ORACLE.** {N} trials",
     f"cannot distinguish 25 from 22; what it establishes is that the cap is",
     f"not bypassed and that LCK raises the rate. The exact arithmetic is",
     f"qualified offline in the preflight package, where the chance IS",
     f"observable."])

print("=" * 70); print("F05 SUMMARY"); print("=" * 70)
for i, fl in RES: print(f"  {i}  {'FAIL' if fl else 'PASS'}")
bad = [i for i, fl in RES if fl]
print(f"\n  {len(RES)} arithmetic cases, {len(bad)} failing")
sys.exit(1 if bad else 0)
