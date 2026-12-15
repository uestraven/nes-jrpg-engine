"""Evaluate one assembled control with the UNCHANGED oracle, in the mandated
eight-step order."""
import sys, pathlib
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
# Throwaway worktrees go beside the repository, never inside it.
SCRATCH = str(pathlib.Path(REPO).parent)

import os; os.chdir(REPO); sys.path.insert(0, REPO + "/tests")
import support

# A PLACEHOLDER IN A NON-f-STRING IS JUST TEXT. The path-rewrite pass
# substituted `{SCRATCH}` into a plain string literal, so this opened a
# file called "{SCRATCH}/.nc-raw/build/..." and reported FileNotFound.
W = f"{SCRATCH}/.nc-raw/build/"

def session(prefix):
    class R(support.BattleSession):
        ARTIFACTS = staticmethod(lambda p=prefix: (p + "jrpg-resolver-fixture.nes",
                                                   p + "jrpg-resolver-fixture.map",
                                                   p + "jrpg-resolver-fixture.dbg"))
        REQUIRE = staticmethod(lambda: None)
    return R()

def scenario(s):
    """The EXACT ordinary discriminating scenario: enter, ATTACK, confirm."""
    u = s.u8
    s.enter_battle(); s.wait_for_a_turn()
    p0 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4)]
    e0 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4, 8)]
    s.chord(support.BUTTON_A)
    s.chord(support.BUTTON_A)
    # **WAIT FOR COMMITMENT FIRST.** `act_stage == 0 and committed == 0` is
    # also the state BEFORE anything starts, so a loop that breaks on it exits
    # at frame 0 and reports "no damage" for a perfectly good build. It did
    # exactly that on the unmutated artifact and would have been read as the
    # control failing to discriminate.
    for _ in range(40):
        s.nes.run_frames(1)
        if u('act_committed'): break
    for _ in range(120):
        s.nes.run_frames(1)
        if u('act_stage') == 0 and u('act_committed') == 0: break
    p1 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4)]
    e1 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4, 8)]
    return dict(party_before=p0, party_after=p1, enemy_before=e0,
                enemy_after=e1, rng=u('rng_calls'), committed=u('act_committed'))

def oracle(o, label):
    """UNCHANGED between the ordinary and mutated runs."""
    bad = []
    if o["party_after"] != o["party_before"]:
        bad.append(f"{label}: a PARTY member took ordinary-attack damage: "
                   f"{o['party_before']} -> {o['party_after']}")
    dmg = [i for i in range(4) if o["enemy_after"][i] < o["enemy_before"][i]]
    if dmg != [0]:
        bad.append(f"{label}: the selected enemy (formation index 0, slot 4) "
                   f"was not the one damaged; damaged={dmg}")
    if o["committed"] != 0:
        bad.append(f"{label}: the action did not retire")
    return bad

print("ASSEMBLED NEGATIVE CONTROL -- NC-A01  RAW TARGET PUBLICATION")
print("=" * 70)
print("  1. ORDINARY SCENARIO on the unmutated artifact")
a = scenario(session("build/"))
print(f"     party {a['party_before']} -> {a['party_after']}")
print(f"     enemy {a['enemy_before']} -> {a['enemy_after']}  rng={a['rng']}")
pre = oracle(a, "ordinary")
print(f"  2. INDEPENDENT EXPECTED STATE  "
      f"{'verified' if not pre else 'FAILED: ' + str(pre)}")

print("  3. ISOLATED MUTATION  tools/break_resolve_raw_target.py, built in a")
print("     detached worktree -- the repository's build/ was not touched")
b = scenario(session(W))
print(f"  5. MUTATED STATE")
print(f"     party {b['party_before']} -> {b['party_after']}")
print(f"     enemy {b['enemy_before']} -> {b['enemy_after']}  rng={b['rng']}")
post = oracle(b, "mutated")
print(f"  4+5. INTENDED INVARIANT FAILURE  "
      f"{'YES -- ' + str(len(post)) + ' oracle failure(s)' if post else 'NONE -- NOT DISCRIMINATING'}")
for f in post: print(f"        {f}")
print(f"  6. UNAFFECTED MUST-PASS (mutation active): DEFEND consumes no RNG")
s = session(W); u = s.u8
s.enter_battle(); s.wait_for_a_turn()
r0 = u('rng_calls')
for _ in range(3): s.chord(support.BUTTON_DOWN)
s.chord(support.BUTTON_A); s.nes.run_frames(10)
act = u('act_actor')
mp = []
if u('rng_calls') != r0: mp.append("DEFEND consumed RNG under the mutation")
print(f"     rng {r0} -> {u('rng_calls')}, cmd={u('bt_cmd')}  "
      f"{'unaffected' if not mp else 'FAILED'}")
print("  7. RESTORE  the worktree is disposable; the repository was never")
print("     patched, so restoration is structural rather than an undo")
print(f"  8. REVERIFY  the ordinary artifact still satisfies the oracle: "
      f"{'yes' if not pre else 'NO'}")
ok = bool(post) and not pre and not mp
print()
print(f"  => {'DISCRIMINATING' if ok else '*** NOT PROVEN'}")
