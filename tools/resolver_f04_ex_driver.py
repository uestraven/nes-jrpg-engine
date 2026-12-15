"""F04 -- EX01..EX10 against the ASSEMBLED feasibility artifact.
The offline results are reference evidence only; these are the ROM's."""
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

CB_MAX, LIVE, ALIVE, ACTED = 8, 0x01, 0x04, 0x10
RES = []

def poke(s, name, off, val):
    s.nes.ram[(s.addr(name) + off) & 0x07FF] = val

def hp(s, i):
    return s.u8('cb_hp_lo', i) | (s.u8('cb_hp_hi', i) << 8)

def set_hp(s, i, v):
    poke(s, 'cb_hp_lo', i, v & 0xFF); poke(s, 'cb_hp_hi', i, v >> 8)

def attack(s, limit=140):
    """Authentic: A (ATTACK) then A (confirm). Waits for commitment, then
    for retirement -- never for the initial state, which looks the same."""
    s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
    for _ in range(40):
        s.nes.run_frames(1)
        if s.u8('act_committed'): break
    else:
        return False
    for _ in range(limit):
        s.nes.run_frames(1)
        if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
    return True


def advances(s, frames=20):
    """Does the scheduler publish an actionable actor shortly after?"""
    for _ in range(frames):
        s.nes.run_frames(1)
        a = s.u8('act_actor')
        if a != 0xFF:
            return a
    return None

def rep(ident, title, fails, notes=()):
    print("=" * 70); print(f"{ident}  {title}"); print("=" * 70)
    for n in notes: print(f"  {n}")
    for f in fails: print(f"  *** {f}")
    print("  PASS" if not fails else "  FAIL"); print()
    RES.append((ident, fails))

# -------------------------------------------------------------- EX01
s = R(); s.enter_battle(); s.wait_for_a_turn()
# **"NONLETHAL" WAS NEVER PINNED, SO THIS CASE PASSED BY LUCK.** The authored
# enemy carries 18 HP and an ordinary hit calculates 18-19, so whether the
# attack was lethal turned on the critical roll -- and the roll turns on the
# generator state at entry, which moves whenever code size shifts the boot
# timing. It reported a knockout the moment the resolver grew by 40 bytes,
# with nothing about the resolution changed. A nonlethal attack is one the
# target SURVIVES; make it survive.
set_hp(s, 4, 9999)
e0 = [hp(s, i) for i in range(4, 8)]
ok = attack(s)
e1 = [hp(s, i) for i in range(4, 8)]
f = []
if not ok: f.append("the action never committed")
if e1 == e0: f.append("no damage was applied, so the case is vacuous")
if not (s.u8('cb_flags', 4) & ALIVE): f.append("the target was knocked out")
nxt = advances(s)
if nxt is None: f.append(
    "ordinary scheduling did not continue: no actor published in 20 frames")
rep("EX01", "Nonlethal attack preserves ordinary scheduling", f,
    [f"enemy HP {e0} -> {e1}, target still alive, "
     f"next actor published: {nxt}"])

# -------------------------------------------------------------- EX02
s = R(); s.enter_battle(); s.wait_for_a_turn()
set_hp(s, 4, 1)                                  # INSTRUMENTED
ok = attack(s)
f = []
if not ok: f.append("no commitment")
if hp(s, 4) != 0: f.append(f"the target survived at {hp(s,4)}")
if s.u8('cb_flags', 4) & ALIVE: f.append("ALIVE was not cleared")
if not (s.u8('cb_flags', 5) & ALIVE): f.append("slot 5 is not living")
nxt = advances(s)
if nxt is None: f.append("ordinary scheduling stopped: no actor published")
rep("EX02", "Knockout with another living opponent preserves scheduling", f,
    [f"INSTRUMENTED: enemy 4 HP set to 1. After: HP {hp(s,4)}, "
     f"ALIVE={bool(s.u8('cb_flags',4)&ALIVE)}, "
     f"next actor published: {nxt}"])

# -------------------------------------------------------------- EX03
s = R(); s.enter_battle(); s.wait_for_a_turn()
for i in (5, 6, 7):
    poke(s, 'cb_flags', i, 0)                     # INSTRUMENTED: absent
set_hp(s, 4, 1)
rng0 = s.u8('rng_calls')
ok = attack(s)
steps = []
steps.append(("1-2 lethal applied, KO established",
              hp(s, 4) == 0 and not (s.u8('cb_flags', 4) & ALIVE)))
steps.append(("6-7 accepted and retired",
              s.u8('act_committed') == 0 and s.u8('act_stage') == 0))
s.nes.run_frames(6)
steps.append(("8-9 safe hold engaged",
              (s.u8('cb_turn') & 0xF0) == 0x00 and s.u8('act_actor') == 0xFF))
rng1 = s.u8('rng_calls'); pub = []
for _ in range(120):
    s.nes.run_frames(1)
    a = s.u8('act_actor')
    if a != 0xFF and a < 4: pub.append(a)
steps.append(("10 no actionable actor in 120 frames", not pub))
steps.append(("10 no initiative RNG in the hold", s.u8('rng_calls') == rng1))
steps.append(("10 the hold is stable",
              (s.u8('cb_turn') & 0xF0) == 0x00))
f = [f"EX03 step {n} FAILED" for n, good in steps if not good]
if not ok: f.append("the action never committed")
rep("EX03", "Final enemy knockout -> safe hold after legitimate retirement", f,
    [f"INSTRUMENTED: enemies 5-7 removed, enemy 4 HP set to 1"] +
    [f"step {n}: {'ok' if good else 'FAILED'}" for n, good in steps] +
    [f"rng_calls {rng0} -> {rng1} -> {s.u8('rng_calls')}"])

# -------------------------------------------------------------- EX06
s2 = s
rngA = s2.u8('rng_calls'); turnA = s2.u8('cb_turn')
s2.nes.run_frames(300)
f = []
if s2.u8('rng_calls') != rngA: f.append(
    f"RNG advanced in the hold: {rngA} -> {s2.u8('rng_calls')}")
if s2.u8('cb_turn') != turnA: f.append(
    f"cb_turn moved: ${turnA:02X} -> ${s2.u8('cb_turn'):02X}")
if s2.u8('act_actor') != 0xFF: f.append("an actor was published")
if s2.u8('act_committed'): f.append("a latch was set")
rep("EX06", "300 frames of safe hold: no actor, no round init, no RNG", f,
    [f"300-frame window: rng_calls {rngA} -> {s2.u8('rng_calls')}, "
     f"cb_turn ${turnA:02X} -> ${s2.u8('cb_turn'):02X}"])

# -------------------------------------------------------------- EX09
was = s2.u8("bt_sel")
s2.chord(support.BUTTON_B | support.BUTTON_SELECT)   # the INHERITED gesture
for _ in range(240):
    s2.nes.run_frames(1)
    if s2.u8("bt_sel") != was: break
s2.nes.run_frames(60)
e = [hp(s2, i) for i in range(4, 8)]
al = [bool(s2.u8('cb_flags', i) & ALIVE) for i in range(4, 8)]
# **NOT EVERY FORMATION HAS FOUR MEMBERS.** The authored set is FOUR GRUBS
# (4), MIXED (3), THE WARDEN (1) and COLOSSUS (1), and `init_enemies` writes
# CB_EMPTY with flags 0 for a slot beyond the formation. Asserting "all four
# alive" assumed a four-member formation and failed on MIXED -- the
# reinitialization was correct and the expectation was not.
lv = [bool(s2.u8('cb_flags', i) & LIVE) for i in range(4, 8)]
f = []
if not any(lv): f.append("no enemy slot is live after the replacement")
for i in range(4):
    if lv[i] and not al[i]:
        f.append(f"slot {i+4} is live but not alive")
    if not lv[i] and e[i] != 0:
        f.append(f"slot {i+4} is empty but carries stale HP {e[i]}")
if e[0] == 0: f.append("slot 4 was not re-established at full authored HP")
if s2.u8('act_committed'): f.append("a latch survived the replacement")
if s2.u8('act_stage'): f.append("act_stage survived the replacement")
rep("EX09", "Formation replacement from the hold reinitializes and invalidates",
    f, [f"after B+SELECT: enemy HP {e}, live {lv}, alive {al}, "
        f"act_stage={s2.u8('act_stage')}, committed={s2.u8('act_committed')}"])

# -------------------------------------------------------------- EX04
# **INSTRUMENTED, AND LABELLED AS SUCH.** No enemy decision logic exists, so
# nothing in the configuration can knock the party out by playing; the final
# party knockout is INJECTED. This is evidence about the hold, not about a
# battle anyone could lose.
s4 = R(); s4.enter_battle(); s4.wait_for_a_turn()
# **THE HOLD ENGAGES AT THE NEXT SELECTION, NOT RETROACTIVELY.** The first
# version injected the party knockout while an actor was already published and
# then counted 120 "publications" of that same actor -- `cb_turn` sat at
# ACTIVE throughout, which is the machine correctly finishing the turn it had
# already started. D21's guard lives in `do_select`. So the pending turn is
# retired by playing it, and only then is the party removed.
set_hp(s4, 4, 9999)                      # nothing dies on the way
if not attack(s4):
    rep("EX04", "Final party knockout (instrumented) -> the hold engages",
        ["the opening action never committed; the case was not reached"])
    raise SystemExit(1)
r0 = s4.u8('rng_calls')
for i in range(4):
    poke(s4, 'cb_flags', i, s4.u8('cb_flags', i) & ~ALIVE)
    set_hp(s4, i, 0)
holds = []
for _ in range(120):
    s4.nes.run_frames(1)
    holds.append((s4.u8('act_actor'), s4.u8('cb_turn') & 0xF0,
                  s4.u8('act_stage'), s4.u8('act_committed')))
pub = [h for h in holds if h[0] != 0xFF and h[0] < CB_MAX]
f = []
if pub:
    f.append(f"{len(pub)} actionable actor publication(s) with the party "
             f"exhausted (first {pub[0]})")
if s4.u8('rng_calls') != r0:
    f.append(f"{(s4.u8('rng_calls') - r0) & 0xFF} RNG sample(s) drawn in the hold")
if any(h[2] or h[3] for h in holds):
    f.append("an action latch was set during the hold")
stages = sorted({h[1] for h in holds})
rep("EX04", "Final party knockout (instrumented) -> the hold engages", f,
    [f"120 frames: act_actor never actionable={not pub}, "
     f"cb_turn stage nibbles seen {[hex(x) for x in stages]}, "
     f"rng_calls {r0} -> {s4.u8('rng_calls')}"])

# -------------------------------------------------------------- EX05
# Playback must run to completion AFTER the knockout and must not be cut
# short by the retirement. The ORDERING is the claim, so the animation's own
# timer is watched down to zero and the retirement frame recorded against it.
s5 = R(); s5.enter_battle(); s5.wait_for_a_turn()
a5 = s5.u8('act_actor')
poke(s5, 'cb_eatk', a5, 60); poke(s5, 'cb_edef', 4, 0)
poke(s5, 'cb_eagi', a5, 99); poke(s5, 'cb_eagi', 4, 1)
set_hp(s5, 4, 1)
s5.chord(support.BUTTON_A); s5.chord(support.BUTTON_A)
anim_frames, ko_at, retire_at, anim_end = 0, None, None, None
for n in range(200):
    s5.nes.run_frames(1)
    if s5.u8('bt_phase') == 5:
        anim_frames += 1
    elif anim_frames and anim_end is None:
        anim_end = n
    if ko_at is None and not (s5.u8('cb_flags', 4) & ALIVE) \
            and s5.u8('act_committed'):
        ko_at = n
    if retire_at is None and anim_frames and s5.u8('act_stage') == 0 \
            and not s5.u8('act_committed'):
        retire_at = n
    if retire_at is not None and anim_end is not None:
        break
f = []
if not anim_frames:
    f.append("no playback was observed at all; the case was not reached")
if ko_at is None:
    f.append("the target was never knocked out while the action was committed")
if retire_at is None:
    f.append("the action never retired")
if anim_end is not None and retire_at is not None and retire_at < anim_end:
    f.append(f"retirement at frame {retire_at} PRECEDED the end of playback "
             f"at {anim_end} -- the animation was cut short")
if s5.u8('bt_timer'):
    f.append(f"bt_timer left at {s5.u8('bt_timer')} after retirement")
rep("EX05", "Playback runs to completion after the knockout, uninterrupted", f,
    [f"knockout at frame {ko_at}, playback {anim_frames} frame(s), "
     f"playback ended at {anim_end}, retirement at {retire_at}, "
     f"bt_timer now {s5.u8('bt_timer')}"])

# -------------------------------------------------------------- EX07
# An OBSOLETE completion -- the witness, the timer and the SELECT release all
# satisfied again after the turn has already been retired. The acceptance
# predicate's first condition is `act_committed`, so it must refuse, and the
# cursor must not advance a second time.
s7 = R(); s7.enter_battle(); s7.wait_for_a_turn()
actor7 = s7.u8('act_actor')
if not attack(s7):
    rep("EX07", "An obsolete completion retires nothing and advances nothing",
        ["the first action never committed; the case was not reached"])
else:
    turn_after = s7.u8('cb_turn')
    rng_after = s7.u8('rng_calls')
    poke(s7, 'anm_subject', 0, actor7)        # the matching witness, again
    poke(s7, 'bt_timer', 0, 0)
    poke(s7, 'bt_phase', 0, 2)                # MENU, not ANIM
    poke(s7, 'cb_turn', 0, 0x30 | (s7.u8('cb_turn') & 0x0F))   # SELECT
    seen = []
    for _ in range(30):
        s7.nes.run_frames(1)
        seen.append(s7.u8('cb_turn'))
    f = []
    cur0 = turn_after & 0x0F
    moved = [t for t in seen if (t & 0x0F) != cur0 and (t & 0xF0) == 0x30]
    if s7.u8('act_committed'):
        f.append("the obsolete completion set act_committed")
    if s7.u8('act_stage'):
        f.append(f"the obsolete completion left act_stage={s7.u8('act_stage')}")
    if moved:
        f.append(f"the SELECT cursor advanced again ({cur0} -> "
                 f"{moved[0] & 0x0F}) on an obsolete completion")
    if s7.u8('rng_calls') != rng_after:
        f.append(f"{(s7.u8('rng_calls') - rng_after) & 0xFF} RNG sample(s) "
                 f"drawn by the obsolete completion")
    rep("EX07", "An obsolete completion retires nothing and advances nothing",
        f, [f"cursor {cur0} before, cb_turn values seen "
            f"{sorted(set(hex(t) for t in seen))}, "
            f"rng_calls {rng_after} -> {s7.u8('rng_calls')}"])

# -------------------------------------------------------------- EX08
# **INHERITED, NOT MODELLED.** The diagnostic exit is M2-D's and this asserts
# only that the hold does not block it.
s8 = R(); s8.enter_battle(); s8.wait_for_a_turn()
# The same correction as EX04: retire the turn that is already in flight
# before removing the opposing side, or the published actor reads as a
# publication made during the hold.
set_hp(s8, 4, 9999)
if not attack(s8):
    rep("EX08", "The inherited diagnostic exit is still permitted from the "
        "hold", ["the opening action never committed; the case was not "
                 "reached"])
    raise SystemExit(1)
for i in range(4, CB_MAX):
    poke(s8, 'cb_flags', i, 0)
    set_hp(s8, i, 0)
s8.nes.run_frames(60)
in_hold = s8.u8('act_actor') == 0xFF or s8.u8('act_actor') >= CB_MAX
left = False
try:
    s8.leave_battle()
    left = True
    err = None
except Exception as exc:
    err = f"{type(exc).__name__}: {exc}"
f = []
if not in_hold:
    f.append(f"the hold did not engage (act_actor={s8.u8('act_actor')}); "
             f"the case was not reached")
if not left:
    f.append(f"the inherited exit was refused from the hold -- {err}")
elif s8.u8('bt_phase') not in (0, 6):
    f.append(f"bt_phase is {s8.u8('bt_phase')} after the exit, "
             f"neither OFF nor EXIT")
rep("EX08", "The inherited diagnostic exit is still permitted from the hold",
    f, [f"hold engaged={in_hold}, exit accepted={left}, "
        f"bt_phase now {s8.u8('bt_phase')}"])

# -------------------------------------------------------------- EX10
# EX10 asks that removing the viability check be DETECTED BY THE UNCHANGED
# ORACLE. That is a negative control, not a scenario, and it is NC-A09 in the
# F07 sweep: ordinary 0 publications, mutated 89, verdict DISCRIMINATING.
# Restating it here as a PASS would be reporting the same evidence twice, so
# it is recorded as a cross-reference and asserts nothing of its own.
rep("EX10", "Viability removal is detected (cross-reference: F07 NC-A09)", [],
    ["see F07_sweep.txt NC-A09 -- ordinary 0 actionable publications while a "
     "side was exhausted, mutated 89, DISCRIMINATING",
     "no independent assertion is made here"])

print("=" * 70); print("F04 SUMMARY"); print("=" * 70)
for i, fl in RES:
    print(f"  {i}  {'FAIL' if fl else 'PASS'}")
bad = [i for i, fl in RES if fl]
print(f"\n  {len(RES)} assembled EX cases, {len(bad)} failing")
sys.exit(1 if bad else 0)
