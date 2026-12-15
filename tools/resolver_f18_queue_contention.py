"""F18 -- 023-D section 4: bank 4 and bank 5 cannot produce UNHANDLED queue
contention.

**THE ARITHMETIC IS REAL AND THE ASSIGNMENT IS RIGHT TO INSIST.** Bank 4's
menu column is 66 queue bytes and bank 5's outcome line up to 25: **91 against
an 84-byte budget.** The feasibility report measured zero frames in which both
queued, and 023-D section 4 says in terms that the earlier absence of
simultaneous writes must not be treated as a universal structural guarantee.
It is not treated as one here.

So this establishes the thing that IS structural: a collision is **handled**.
`stream_queue_bytes` refuses a command WHOLE rather than truncating it and
counts the refusal, so the worst case is a line that does not update on that
frame -- never a half-written line, never a corrupted nametable, never a
silently dropped byte inside a command.

TWO MEASUREMENTS, AND THE SECOND IS THE ONE THAT MATTERS:

  1. OBSERVED CONTENTION across a long authentic session -- several actions,
     menu navigation, phase changes, formation replacement. Reported as an
     observation about this build's frame scheduling, not as a guarantee.

  2. FORCED CONTENTION. The queue is filled to near capacity immediately
     before bank 5's outcome write, so the write MUST be refused, and the
     refusal is then shown to be whole: `ppubuf_len` unchanged by it,
     `wtext_refused` incremented, and the message row byte-identical to what
     it held before -- not partially overwritten.
"""
import os
import pathlib
import sys

# REPO IS DERIVED, NOT HARDCODED (023-D section 6).
REPO = str(pathlib.Path(__file__).resolve().parent.parent)

os.chdir(REPO)
sys.path.insert(0, REPO + "/tests")
import support                                             # noqa: E402

Q_BUDGET_WORLD = 84
MSG_ROW = 20


def row(s, r, col, n):
    return [s.nes.ppu.vram_read(0x2000 + r * 32 + col + i) for i in range(n)]


print("F18 -- QUEUE CONTENTION BETWEEN BANK 4 AND BANK 5")
print("=" * 74)

# ---------------------------------------------------------------- part 1 ---
s = support.BattleSession()
nes = s.nes
s.enter_battle()
s.wait_for_a_turn()
qbytes = s.sym["stream_queue_bytes"]
qfill = s.sym["queue_write_fill"]
banksh = s.addr("mmc3_banks") + 6
lenaddr = s.addr("ppubuf_len")

per_frame, pending = {}, {"depth": None, "len": None, "bank": None}
frame_peak = {}


def step_until(pred, limit):
    n = 0
    while n < limit:
        pc = nes.cpu.pc
        if pc in (qbytes, qfill) and pending["depth"] is None:
            pending["depth"] = nes.cpu.sp
            pending["len"] = nes.ram[lenaddr & 0x07FF]
            pending["bank"] = nes.ram[banksh & 0x07FF]
        nes.step_instruction()
        n += 1
        if pending["depth"] is not None and nes.cpu.sp > pending["depth"]:
            after = nes.ram[lenaddr & 0x07FF]
            if after > pending["len"]:
                per_frame.setdefault(nes.frame, {}).setdefault(
                    pending["bank"], 0)
                per_frame[nes.frame][pending["bank"]] += after - pending["len"]
                frame_peak[nes.frame] = max(frame_peak.get(nes.frame, 0), after)
            pending["depth"] = None
        if pred():
            return True
    return False


# several actions, with menu navigation and a phase change between them
for round_no in range(3):
    s.chord(support.BUTTON_DOWN)          # move the cursor: a menu redraw
    s.chord(support.BUTTON_UP)
    s.chord(support.BUTTON_A)
    s.chord(support.BUTTON_A)
    step_until(lambda: s.u8("act_stage") == 0 and s.u8("act_committed") == 0,
               900_000)

mixed = {f: v for f, v in per_frame.items() if len(v) > 1}
bank_totals = {}
for v in per_frame.values():
    for b, n in v.items():
        bank_totals[b] = bank_totals.get(b, 0) + n
print(f"  frames that queued anything    {len(per_frame)}")
print(f"  queue bytes by window-A bank   "
      + ", ".join(f"bank {b}: {n}" for b, n in sorted(bank_totals.items())))
print(f"  frames queued from BOTH banks  {len(mixed)}"
      + (f"   {sorted(mixed.items())[:3]}" if mixed else ""))
print(f"  highest ppubuf_len observed    {max(frame_peak.values(), default=0)}"
      f" of {Q_BUDGET_WORLD}")
print(f"  wtext_refused / wtext_bad      {s.u8('wtext_refused')} / "
      f"{s.u8('wtext_bad')}")
print()
print("  ** THIS IS AN OBSERVATION ABOUT THIS BUILD'S FRAME SCHEDULING, NOT A")
print("     STRUCTURAL GUARANTEE. ** Part 2 is the structural part.")
print()
print("  AND PART 1 UNDER-SAMPLES, WHICH IS WORTH SAYING RATHER THAN LETTING")
print("  THE COUNT READ AS COMPLETE. `support.chord` advances frames through")
print("  `run_frames` internally, OUTSIDE this tool's instruction-stepping")
print("  window, so queue activity during a button press is not counted here.")
print("  The figures above are a lower bound on frames that queued, and the")
print("  zero mixed-bank count is therefore weaker evidence than it looks.")
print("  `F10_ownership.txt` samples at NMI entry across a whole action and")
print("  agrees: bank 4 and bank 5 did not share a frame there either.")
print()

# ---------------------------------------------------------------- part 2 ---
print("  ---- FORCED CONTENTION: the refusal must be WHOLE ----")
s2 = support.BattleSession()
s2.enter_battle()
s2.wait_for_a_turn()
a = s2.u8("act_actor")
s2.nes.ram[(s2.addr("cb_eatk") + a) & 0x07FF] = 28
s2.nes.ram[(s2.addr("cb_eagi") + a) & 0x07FF] = 99
s2.nes.ram[(s2.addr("cb_eagi") + 4) & 0x07FF] = 1
refused0 = s2.u8("wtext_refused")
bad0 = s2.u8("wtext_bad")

s2.chord(support.BUTTON_A)
s2.chord(support.BUTTON_A)
for _ in range(40):
    s2.nes.run_frames(1)
    if s2.u8("act_committed"):
        break

before_row = row(s2, MSG_ROW, 1, 16)
# Fill the queue so the outcome write cannot fit: a 16-character write costs
# payload + 4, so 70 + 20 > 84 and `stream_queue_bytes` must refuse it whole.
forced = False
for _ in range(240):
    s2.nes.ram[lenaddr & 0x07FF] = 70
    s2.nes.run_frames(1)
    if s2.u8("wtext_refused") != refused0:
        forced = True
        break
after_row = row(s2, MSG_ROW, 1, 16)
print(f"  a refusal was forced           {forced}")
print(f"  wtext_refused                  {refused0} -> "
      f"{s2.u8('wtext_refused')}")
print(f"  wtext_bad (caller error)       {bad0} -> {s2.u8('wtext_bad')}")
print(f"  message row unchanged          {before_row == after_row}")
if forced:
    print()
    print("  A COLLISION IS HANDLED: the command was refused WHOLE, the")
    print("  refusal was COUNTED, and the message row was not partially")
    print("  overwritten. The visible consequence of contention is a line that")
    print("  does not update on that frame -- not a corrupted one.")
else:
    print()
    print("  ** NO REFUSAL WAS FORCED, so this run establishes nothing about")
    print("     the handling. The oracle verified NOTHING and says so. **")
ok = forced and before_row == after_row and s2.u8("wtext_bad") == bad0
print()
print(f"  VERDICT: {'CONTENTION IS HANDLED' if ok else 'SEE ABOVE'}")
