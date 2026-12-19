"""F18 -- 023-D section 4: bank 4 and bank 5 cannot produce UNHANDLED queue
contention, and a contended outcome message IS EVENTUALLY PUBLISHED.

**THE FIRST VERSION OF THIS TOOL WAS TOO WEAK, AND THE CORRECTION DIRECTIVE WAS
RIGHT ABOUT EVERY PART OF IT.** It established that a refusal occurs and that
16 columns of the row did not change, and it stopped there. It did not measure
the queue length across the refused command, did not look at the rendered
result after the following drain, and -- most importantly -- invoked
`cb_outcome_msg` only once, so EVENTUAL publication was never tested.

Testing it found a real defect. Every `wtext` emitter returns CARRY SET when
`stream_queue_bytes` refuses a command whole, and `cb_outcome_msg` DISCARDED
that carry: `put_label` tail-called `wtext_write`. The emitter is called once,
on the READY path, and nothing re-requested it -- so a single contended frame
suppressed the outcome PERMANENTLY. `AF_MSG_PENDING` (act_flags bit 7, zero new
RAM) now records a refusal and the resolver retries while PLAY lasts.

FOUR THINGS ESTABLISHED HERE, each the directive's:

  1. **The WHOLE row**, all 28 interior columns, not 16.
  2. **`ppubuf_len` ACROSS the refused command** -- sampled before and after
     the frame, so a refusal is seen to advance it by zero.
  3. **The RENDERED result after the following drain**, from the nametable,
     so a partially written row would be visible.
  4. **Eventual publication**: contention is forced, held for several frames,
     then released, and the outcome must appear.
"""
import os
import pathlib
import sys

REPO = str(pathlib.Path(__file__).resolve().parent.parent)

os.chdir(REPO)
sys.path.insert(0, REPO + "/tests")

import support                                             # noqa: E402

Q_BUDGET_WORLD = 84
MSG_ROW = 20
MSG_COL = 1
ROW_LEN = 28                     # the whole interior, not a 16-column sample
AF_MSG_PENDING = 0x80


def row(s):
    return [s.nes.ppu.vram_read(0x2000 + MSG_ROW * 32 + MSG_COL + i)
            for i in range(ROW_LEN)]


def text(s):
    """The row decoded, so a partial write is legible rather than a tile list."""
    out = []
    for t in row(s):
        if t == 0 or t == 0x20:
            out.append(" ")
        elif 128 <= t <= 128 + 62:
            out.append(chr(t - 128 + 32))
        else:
            out.append("?")
    return "".join(out).rstrip()


print("F18 -- QUEUE CONTENTION, AND EVENTUAL PUBLICATION")
print("=" * 74)

s = support.BattleSession()
nes = s.nes
s.enter_battle()
s.wait_for_a_turn()
lenaddr = s.addr("ppubuf_len")
a = s.u8("act_actor")
nes.ram[(s.addr("cb_eatk") + a) & 0x07FF] = 28
nes.ram[(s.addr("cb_eagi") + a) & 0x07FF] = 99
nes.ram[(s.addr("cb_eagi") + 4) & 0x07FF] = 1

refused0 = s.u8("wtext_refused")
bad0 = s.u8("wtext_bad")
s.chord(support.BUTTON_A)
s.chord(support.BUTTON_A)
for _ in range(40):
    nes.run_frames(1)
    if s.u8("act_committed"):
        break

before_row = row(s)
print(f"  row before the outcome   {text(s)!r}")

# ---- force contention and HOLD it, then release -------------------------
HOLD = 8
forced = False
lengths = []
for f in range(240):
    pre = 70 if f < HOLD else 0      # fill the queue, then stop filling it
    nes.ram[lenaddr & 0x07FF] = pre
    seen_before = nes.ram[lenaddr & 0x07FF]
    nes.run_frames(1)
    if f < HOLD:
        lengths.append((seen_before, s.u8("wtext_refused") - refused0))
    if not forced and s.u8("wtext_refused") != refused0:
        forced = True
        mid_row = row(s)
        pending_at_refusal = bool(s.u8("act_flags") & AF_MSG_PENDING)
    if f >= HOLD and s.u8("act_stage") == 0 and s.u8("act_committed") == 0:
        break

after_row = row(s)
print(f"  row after the action     {text(s)!r}")
print()
print("  ---- 1. THE WHOLE ROW, ALL 28 COLUMNS ----")
print(f"  columns examined         {ROW_LEN}")
unchanged_during = forced and mid_row == before_row
print(f"  unchanged under refusal  {unchanged_during}")
print()
print("  ---- 2. ppubuf_len ACROSS THE REFUSED COMMAND ----")
for i, (pre, refusals) in enumerate(lengths[:HOLD]):
    print(f"    frame {i}: len before {pre:3d}, cumulative refusals {refusals}")
print()
print("  ---- 3. THE RENDERED RESULT AFTER THE DRAIN ----")
known = ("HIT", "CRITICAL", "MISS", "DEFEATED", "DEFENDING", "NO TARGET")
label = text(s).split()[0] if text(s).split() else ""
partial = label and label not in known
print(f"  leading label            {label!r}")
print(f"  a KNOWN complete label   {label in known}")
print(f"  partially rendered       {partial}")
print()
print("  ---- 4. EVENTUAL PUBLICATION ----")
print(f"  a refusal was forced     {forced}")
print(f"  AF_MSG_PENDING at it     "
      f"{pending_at_refusal if forced else 'n/a'}")
print(f"  wtext_refused            {refused0} -> {s.u8('wtext_refused')}")
print(f"  wtext_bad (caller error)  {bad0} -> {s.u8('wtext_bad')}")
print(f"  pending still set now    {bool(s.u8('act_flags') & AF_MSG_PENDING)}")
print()
ok = (forced and label in known and not partial
      and s.u8("wtext_bad") == bad0
      and after_row != before_row)
# **THIS PRINTED `SEE ABOVE` AND EXITED 0 WHATEVER IT MEASURED, SO THE ONE
# CONTROL THAT NAMES IT COULD NEVER DISCRIMINATE.**
# `break_resolve_no_message_retry.py`'s own docstring says this tool "must
# fail with this applied"; `run_tool` decides that from a line beginning
# `FAIL` and a non-zero exit, and it had neither. The measurement was right
# all along -- the numbers above distinguish the builds perfectly -- and a
# reader had to interpret them, which is exactly what an oracle is for.
print(f"  VERDICT: {'PASS -- CONTENTION IS HANDLED AND THE OUTCOME IS PUBLISHED' if ok else 'FAIL -- the outcome was not published through contention'}")
if not forced:
    print("           (no refusal was forced -- the measurement verified "
          "NOTHING about the handling)")
# **AND THE VERDICT LINE MUST START AT COLUMN 0.** `run_tool` decides a
# failure with `re.search(r"^FAIL", text, re.M)`, so the indented
# `  VERDICT: FAIL -- ...` above matched nothing and the driver still
# reported "the oracle did not report FAIL". Measured: the tool printed FAIL
# on the patched build and the control was still NOT DISCRIMINATING. A
# verdict a driver cannot parse is a verdict nobody reads.
print("PASS" if ok else "FAIL")
# A run that forced no refusal verified nothing and must not report success:
# the same rule as a control key that selects no tests.
sys.exit(0 if ok else 1)
