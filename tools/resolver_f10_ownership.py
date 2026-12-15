"""F10 -- the bank-5 presentation ownership measurement.

Two questions, both answered by measurement rather than by reading the code:

  1. WHAT VRAM DOES THE OUTCOME PRESENTATION TOUCH? Every queued command is
     decoded from `ppubuf` AT NMI ENTRY -- `ppubuf_len` at a frame boundary is
     always zero, because the flush has already happened, and a tool that
     sampled there would report nothing while verifying nothing (the trap is
     recorded in CLAUDE.md and had already reached two battle tests). The NMI
     is bracketed by its entry address from the vector, exactly as
     `measure_queue_distribution.py` brackets it.

  2. WHAT DOES IT COST THE BUDGET? The peak `ppubuf_len` the handler is asked
     to drain across the whole action, against `Q_BUDGET_WORLD` = 84.
"""
import os, sys, pathlib, pathlib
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

os.chdir(REPO)
sys.path.insert(0, "tests")
import support

Q_BUDGET_WORLD = 84


class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)


s = R()
nes = s.nes
_img = pathlib.Path('build/jrpg-resolver-fixture.prg').read_bytes()
nmi_entry = _img[-6] | (_img[-5] << 8)   # the vector, as the other tools read it
if not 0x8000 <= nmi_entry <= 0xFFFF:
    raise SystemExit(f'the NMI vector reads ${nmi_entry:04X}')
base, lenaddr = s.addr("ppu_queue"), s.addr("ppubuf_len")
# **ENUMERATING THE QUEUE IS NOT ATTRIBUTING IT.** The first version decoded
# every command the handler drained and found seven nametable rows -- but rows
# 23-28 are `bt_menu_draw`'s six-row command column, issued by BANK 4, and row
# 20 is written by bank 4's `bt_message_write` as well as by bank 5. The
# question is which SIDE issued each write, and the two banks are both linked
# at $8000, so the caller's address cannot answer it. The MMC3 window-A shadow
# can: every queue call is bracketed at `stream_queue_bytes`, the mapped bank
# recorded on entry, and the command it appended decoded on return.
# **THE FILL PATH IS A SECOND ENTRY POINT AND HOOKING ONLY ONE UNDERSTATES
# THE COST.** `wtext_clear` has its own budget check and calls
# `queue_write_fill` directly (wtext.s:383-409), so a hook on
# `stream_queue_bytes` alone attributed 2 commands and 15 bytes to bank 5 while
# the raw decode plainly showed two more -- the clear's two 15-tile spans.
qbytes = (s.sym["stream_queue_bytes"], s.sym["queue_write_fill"])
banksh = s.addr("mmc3_banks") + 6          # R6 == window A
cmds, peak, nmis, issued, per_frame = [], 0, 0, [], {}


def decode():
    """Decode the queue the handler is about to drain."""
    global peak, nmis
    nmis += 1
    n = nes.ram[lenaddr & 0x07FF]
    if not n:
        return
    peak = max(peak, n)
    i = 0
    while i < n:
        count = nes.ram[(base + i) & 0x07FF]
        if count == 0:
            break
        flags = nes.ram[(base + i + 1) & 0x07FF]
        addr = (nes.ram[(base + i + 2) & 0x07FF] << 8) | \
            nes.ram[(base + i + 3) & 0x07FF]
        fill = bool(flags & 0x40)
        cmds.append((addr, count, "fill" if fill else "run"))
        i += 4 + (1 if fill else count)


pending = {"depth": None, "len": None, "bank": None}


def step_frames(frames, until=None):
    target = nes.frame + frames
    while nes.frame < target:
        if nes.cpu.pc == nmi_entry:
            decode()
        if nes.cpu.pc in qbytes and pending["depth"] is None:
            pending["depth"] = nes.cpu.sp
            pending["len"] = nes.ram[lenaddr & 0x07FF]
            pending["bank"] = nes.ram[banksh & 0x07FF]
        nes.step_instruction()
        if pending["depth"] is not None and nes.cpu.sp > pending["depth"]:
            n0, n1 = pending["len"], nes.ram[lenaddr & 0x07FF]
            if n1 > n0:                       # the command was ACCEPTED
                addr = (nes.ram[(base + n0 + 2) & 0x07FF] << 8) | \
                    nes.ram[(base + n0 + 3) & 0x07FF]
                issued.append((pending["bank"], addr, n1 - n0))
                per_frame.setdefault(nes.frame, set()).add(pending["bank"])
            pending["depth"] = None
        if until and until():
            return True
    return False


s.enter_battle(); s.wait_for_a_turn()
a = s.u8('act_actor')
nes.ram[(s.addr('cb_eatk') + a) & 0x07FF] = 28
nes.ram[(s.addr('cb_eagi') + a) & 0x07FF] = 99
nes.ram[(s.addr('cb_eagi') + 4) & 0x07FF] = 1
cmds.clear(); issued.clear(); per_frame.clear(); peak = 0; nmis = 0   # the ACTION, not the entry
s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
step_frames(40, until=lambda: bool(s.u8('act_committed')))
step_frames(180, until=lambda: s.u8('act_stage') == 0
            and s.u8('act_committed') == 0)

s_refused = s.u8('wtext_refused')
s_bad = s.u8('wtext_bad')
s_overflow = s.u8('str_overflow') | (s.u8('str_overflow', 1) << 8)
# one entry per frame: the set of banks that queued anything during it
frames_mixed = [len(v) > 1 for v in per_frame.values()]

uniq = sorted(set(cmds))
print("F10 -- OUTCOME PRESENTATION OWNERSHIP, MEASURED")
print("=" * 74)
print(f"  NMIs bracketed             {nmis}")
print(f"  queued commands observed   {len(cmds)} ({len(uniq)} distinct)")
print(f"  peak ppubuf_len asked      {peak} of {Q_BUDGET_WORLD}")
print()
print("  target  region                     count kind  position")
attr = pal = other_nt = 0
for addr, count, kind in uniq:
    if 0x2000 <= addr < 0x23C0:
        region, where = "nametable 0 tiles", \
            f"row {(addr - 0x2000) // 32:2d} col {(addr - 0x2000) % 32:2d}"
    elif 0x23C0 <= addr < 0x2400:
        region, where = "** ATTRIBUTE TABLE 0 **", ""; attr += 1
    elif 0x2400 <= addr < 0x3F00:
        region, where = "** NAMETABLE 1+ **", ""; other_nt += 1
    elif addr >= 0x3F00:
        region, where = "** PALETTE **", ""; pal += 1
    else:
        region, where = "pattern table", ""
    print(f"  ${addr:04X}  {region:26s} {count:4d} {kind:5s} {where}")
rows = sorted({(a - 0x2000) // 32 for a, c, k in uniq if 0x2000 <= a < 0x23C0})
print()
print("  ---- ATTRIBUTED BY THE BANK MAPPED IN WINDOW A AT THE CALL ----")
by_bank = {}
for bank, addr, grew in issued:
    by_bank.setdefault(bank, []).append((addr, grew))
for bank in sorted(by_bank):
    ws = by_bank[bank]
    brows = sorted({(a - 0x2000) // 32 for a, g in ws if 0x2000 <= a < 0x23C0})
    bad = [f"${a:04X}" for a, g in ws if not 0x2000 <= a < 0x23C0]
    what = {4: "battle scene", 5: "resolver"}.get(bank, "?")
    print(f"  bank {bank:2d} ({what:13s}) {len(ws):3d} command(s), "
          f"{sum(g for a, g in ws):4d} queue byte(s), rows {brows}"
          + (f"  OUTSIDE NAMETABLE 0: {bad}" if bad else ""))
b5 = by_bank.get(5, [])
b5rows = sorted({(a - 0x2000) // 32 for a, g in b5 if 0x2000 <= a < 0x23C0})
b5peak = max((g for a, g in b5), default=0)
print()
print(f"  bank-5 rows                        {b5rows}")
print(f"  bank-5 largest single command      {b5peak} queue byte(s)")
print(f"  distinct nametable-0 rows written  {rows}  (both banks)")
print(f"  attribute bytes written            {attr}")
print(f"  other nametable writes             {other_nt}")
print(f"  palette writes                     {pal}")
print()
# **CAPACITY IS NOT TIMING SAFETY AND COEXISTENCE IS NOT CAPACITY.** The menu
# column alone is 66 queue bytes and the outcome line is up to 25, which is 91
# against an 84-byte budget -- so if the two ever shared a frame one would be
# REFUSED WHOLE. The refusal counters are the engine's own oracle for that.
print()
print(f"  wtext_refused (queue pressure)     {s_refused}")
print(f"  wtext_bad (caller error)           {s_bad}")
print(f"  str_overflow (queue refusals)      {s_overflow}")
mixed = sum(1 for f in frames_mixed if f)
print(f"  frames queueing from BOTH banks    {mixed}")

MSG_ROW = 20          # BT_MSG_ROW + 1, the one row the deviation may touch
verdict = (attr == 0 and pal == 0 and other_nt == 0
           and 0 < peak <= Q_BUDGET_WORLD
           and b5rows == [MSG_ROW] and b5
           and s_refused == 0 and s_bad == 0 and s_overflow == 0
           and mixed == 0)
print(f"  VERDICT: {'CONFINED TO THE MESSAGE LINE' if verdict else 'NOT CONFINED'}")
if not b5:
    print("           (no bank-5 queue command was observed at all -- the "
          "measurement verified NOTHING)")
