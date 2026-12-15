"""F01 -- visual evidence for authentic ATTACK and DEFEND.

**A SOFTWARE RASTERISATION OF PPU STATE, NOT AN EMULATOR'S VIDEO OUTPUT.**
`support.render_background_colours` rasterises the background from the
nametable, the attribute table and the pattern table through the live mapper
banking, and returns $3F00 palette VALUES. No sprites, no scroll, no mid-frame
register change. For a battle interface's message line those are not
approximations -- the line is background tiles -- but the distinction must be
stated, and a $00-$3F index is NOT an RGB value.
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

ROW = support.BT_MSG_ROW + 1

def line(s):
    span = s.nt_span(1, ROW, 28)
    out = []
    for t in span:
        if t == 0: out.append(' ')
        elif 128 <= t < 191: out.append(chr(t - 128 + 32))
        else: out.append('?')
    return ''.join(out).rstrip()

def pixels(s):
    """The message line as rendered palette values, 28 tiles x 8 px.

    **THE FIRST VERSION MEASURED COORDINATES, NOT PIXELS.**
    `render_background_colours` returns a DICT keyed by `(x, y)`, and
    `[v for row in px for v in row]` iterates the keys and unpacks each tuple
    into its x and y -- so the "225 distinct palette values" it reported was
    the number of distinct COORDINATES in the rectangle. A palette value is
    $00-$3F; 225 of them is arithmetically impossible, which is the tell. The
    check could not have failed on any build, whatever the screen showed.
    """
    px = support.render_background_colours(s, 8, ROW * 8, 8 + 28 * 8, ROW * 8 + 8)
    flat = list(px.values())
    assert all(0 <= v <= 0x3F for v in flat), "not palette values"
    return len(set(flat)), flat.count(max(set(flat), key=flat.count)), len(flat)

def attack(s, limit=160):
    s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
    for _ in range(40):
        s.nes.run_frames(1)
        if s.u8('act_committed'): break
    for _ in range(limit):
        s.nes.run_frames(1)
        if s.u8('act_stage') in (6, 7): break

print("F01 -- VISUAL EVIDENCE, AUTHENTIC ATTACK AND DEFEND")
print("=" * 70)

# ---- ordinary ATTACK ----
s = R(); s.enter_battle(); s.wait_for_a_turn()
print(f"  before      text {line(s)!r}")
attack(s)
dmg = s.u8('act_dmg_lo') | (s.u8('act_dmg_hi') << 8)
nc, bg, tot = pixels(s)
print(f"  ATTACK      text {line(s)!r}   calculated magnitude {dmg}")
print(f"              rendered: {nc} distinct palette values on the line, "
      f"{bg} of {tot} px hold the commonest value")
assert nc > 1, "the message line rendered as a single colour -- nothing drawn"
s.nes.run_frames(40)
print(f"  after play  text {line(s)!r}")

# ---- DEFEND ----
s2 = R(); s2.enter_battle(); s2.wait_for_a_turn()
r0 = s2.u8('rng_calls')
for _ in range(3): s2.chord(support.BUTTON_DOWN)
s2.chord(support.BUTTON_A)
for _ in range(60):
    s2.nes.run_frames(1)
    if s2.u8('act_stage') in (6, 7, 0): break
a = None
for i in range(4):
    if s2.u8('cb_flags', i) & 0x08: a = i
nc2, bg2, tot2 = pixels(s2)
print(f"  DEFEND      text {line(s2)!r}   DEFEND bit on slot {a}   "
      f"rng {r0} -> {s2.u8('rng_calls')}")
print(f"              rendered: {nc2} distinct palette values, "
      f"{bg2} of {tot2} px hold the commonest value")
assert nc2 > 1, "the DEFEND line rendered as a single colour"

# ---- consecutive turns ----
print()
print("  CONSECUTIVE-TURN BEHAVIOUR")
s3 = R(); s3.enter_battle()
for n in range(3):
    s3.wait_for_a_turn()
    attack(s3)
    d = s3.u8('act_dmg_lo') | (s3.u8('act_dmg_hi') << 8)
    rejected = line(s3) == "NO TARGET"
    print(f"    turn {n+1}: {line(s3)!r}  (magnitude {d}"
          + ("  -- STALE: a rejection republishes no magnitude, and the"
             " pipeline never ran" if rejected else "") + ")")
    s3.nes.run_frames(40)
    print(f"            after playback: {line(s3)!r}"
          + ("  -- a rejection runs NO playback, so the line stands until"
             " the next action; no turn was consumed" if rejected else ""))
print()
print("  VISIBILITY DURATION, and it differs by outcome:")
print("    * A RESOLVED action's outcome stands for the playback and is")
print("      replaced by CHOOSE A COMMAND at the inherited completion")
print("      boundary -- BT_ANIM_FRAMES, no timer and no new state.")
print("    * A REJECTED request runs NO playback, so NO TARGET stands until")
print("      the next action publishes something. No turn is consumed and the")
print("      command may be chosen again. An earlier version of this note")
print("      claimed the CHOOSE A COMMAND restoration for EVERY turn; that is")
print("      true only of the resolved case.")
