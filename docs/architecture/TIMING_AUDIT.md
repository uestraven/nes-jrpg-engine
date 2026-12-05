# Timing budget audit (M0-B)

Audits the M0-A figure of 1,917 vblank-critical CPU cycles against the NTSC
hardware budget, accounting explicitly for every term the assignment names.

**Conclusion: the budget holds, with margin, and no change to the timing
architecture is needed.** The worst case rises from 1,917 to **1,947 cycles**
once DMC DMA and interrupt-entry latency are charged — **86% of the 2,273-cycle
budget, 326 cycles of margin**. Two real gaps were found and closed: the
per-frame VRAM byte budget was a documented policy with nothing enforcing it,
and the emulator did not model DMC DMA at all.

Reproduce the measurements with `make timing`. Sources for every hardware figure
are in `docs/hardware/REFERENCES.md`.

## 1. The budget, and what it is a budget for

| Quantity | Value | Source |
|---|---|---|
| CPU clock | 1.789773 MHz | Cycle reference chart |
| CPU cycles per frame | 29,780.5 (29,780 ⅔ with rendering disabled on the 20th scanline) | Cycle reference chart |
| CPU cycles per scanline | 113 ⅔ | Cycle reference chart |
| **Vertical blank** | **2,273 ⅓ CPU cycles** (20 scanlines, 6,820 dots) | Cycle reference chart; PPU frame timing |

Two deadlines, and only one of them is hard:

* **Vblank (hard).** PPU register and VRAM access must finish inside 2,273
  cycles. A `$2006`/`$2007` access after vblank ends corrupts the picture.
* **Frame (soft).** The main thread has 29,780 cycles to prepare the next
  frame. Missing it repeats a frame and corrupts nothing; `missed_count`
  counts it.

Work in the handler *after* its last PPU access spends frame time but costs
nothing against the hard deadline. That is why the handler is ordered PPU-first,
and why this audit reports a *vblank-critical* figure separately from the total.

## 2. Term-by-term accounting

Static costs are derived from the per-opcode cycle table; measured costs come
from `tools/measure_timing.py` under `tools/nesemu`.

| # | Term | Cycles | Counts against vblank? | How obtained |
|---|---|---|---|---|
| 1 | **Worst-case interrupt-entry latency** | **+6** | yes | The NMI is recognised only at an instruction boundary. The longest documented 2A03 instruction is 7 cycles (`asl`/`rol`/`ror`/`lsr`/`inc`/`dec abs,x`, and `BRK`), so a worst-case assertion one cycle into such an instruction delays entry by 6 cycles. Not modelled by the emulator, which raises NMI on an instruction boundary, so it is charged analytically. |
| 2 | Interrupt sequence | 7 | yes | documented 6502 interrupt cost |
| 3 | **NMI register preservation** | 13 | yes | `pha`(3) + `txa`(2) + `pha`(3) + `tya`(2) + `pha`(3) |
| 4 | Instrumentation (`band_on` check) | 5 off, 8 on | yes | `lda zp`(3)+`beq`(2) / plus `lda zp`(3)+`ora`(2)+`sta abs`(4) |
| 5 | `nmi_ready` test and clear | 8 | yes | `lda zp`(3)+`beq`(2)+`lda #`(2)+... |
| 6 | **OAM DMA, including alignment** | **514** | yes | 513, plus one more when the write lands on an odd CPU cycle. The measured maxima include the 514 case. |
| 7 | **DMC DMA cycle stealing** | **+24 worst case** | yes | A fetch halts the CPU for 3 or 4 cycles; the model charges the pessimistic 4. At the fastest NTSC rate (period 54) a fetch is due every 432 cycles, so at most 5 land inside a 2,273-cycle vblank: 5 × 4 = 20, plus 4 for one landing inside the OAM DMA (2 extra) and one realignment. |
| 8 | **DMC / OAM DMA interaction** | included in 7 | yes | DMC wins the bus; OAM DMA pauses and realigns, costing 2 extra in the common case and 1 or 3 at the end of the transfer. |
| 9 | **VRAM update queue** | 15/byte + ~40/command + 22 fixed | yes | `lda abs,x`(4)+`sta abs`(4)+`inx`(2)+`dey`(2)+`bne`(3) = 15 |
| 10 | **PPU scroll and address restoration** | 25 | yes | `PPUMASK`, `PPUCTRL`, `bit $2002` latch reset, two `PPUSCROLL` writes |
| 11 | Branch and page-crossing penalties | included | yes | the queue loop's branches are counted at their taken cost; no indexed read in the handler crosses a page, because `ppu_queue` and `oam_buffer` are page-aligned by the linker |
| 12 | Frame counters, idle latch | ~45 | **no** | after the last PPU access |
| 13 | **Controller polling** | ~450 typical, ~1,120 worst | **no** | two agreeing `read_raw` passes minimum, four attempts maximum |
| 14 | Audio tick | 8 idle, ~300 on a note boundary | **no** | `apu_tick` |
| 15 | **Worst-case mapper interactions** | **0** | n/a | the NMI handler writes no MMC3 register, by contract. Mapper writes happen only on the main thread, so no bank-select/bank-data pair can be split and no mapper access appears in the vblank window at all. |

### Derived ceiling

```
 2,273   vertical blank
    -6   worst-case interrupt-entry latency
    -7   interrupt sequence
   -13   register preservation
    -8   instrumentation (enabled)
    -8   nmi_ready handshake
  -514   OAM DMA including alignment
   -24   DMC DMA worst case inside one vblank
   -25   PPUMASK/PPUCTRL/latch/scroll
   -22   queue flush fixed cost
--------
 1,646   available for queued VRAM data and command headers
  / 15   cycles per transferred byte
========
  ~109 bytes, less ~40 cycles per command header
```

`Q_BUDGET_BYTES = 96` in `src/engine.inc` is the enforced ceiling, which leaves
room for several command headers.

## 3. Measured results

`make timing`, 60 frames per workload, `tools/nesemu`.

```
NTSC frame = 29781 CPU cycles, vertical blank = 2273 CPU cycles
wait_frame spin loop = 14 cycles per iteration

workload                              NMI total    NMI vblank-critical    idle spare cyc missed dmcSteal  budget
----------------------------------------------------------------------------------------------------------------
                            min    mean     max    min    mean     max
MENU (idle)                 750     750     750    101     101     101    2066     28924      0        0  OK
SYSTEM STATUS              1372    1372    1372    723     723     723    1794     25116      0        0  OK
GRAPHICS p1 tiles           750     750     750    101     101     101    2062     28868      0        0  OK
GRAPHICS p4 OAM anim       1279    1280    1280    630     631     631    1915     26810      0        0  OK
GRAPHICS p5 scroll          976     976     976    327     327     327    1967     27538      0        0  OK
GRAPHICS p6 sprite limit   1279    1279    1280    630     630     631    1761     24654      0        0  OK
CONTROLLER                 1421    1421    1421    772     772     772    1874     26236      0        0  OK
AUDIO all channels         1212    1223    1536    554     554     554    1923     26922      0        0  OK
PRG BANK sweep             1980    1980    1980   1331    1331    1331    1659     23226      0        0  OK
MIRRORING                  1081    1081    1081    432     432     432    1968     27552      0        0  OK
SAVE MEMORY                2006    2006    2006   1357    1357    1357    1694     23716      0        0  OK
FRAME TIMING default       2471    2474    2553   1813    1814    1814    1236     17304      0        0  OK
FRAME TIMING max load      4585    4588    4667   3927    3928    3928     311      4354      0        0  OVERRUN
STRESS                     2574    2577    2656   1916    1917    1917    1130     15820      0        0  OK
STRESS + DMC forced on     2574    2585    2681   1916    1922    1941    1130     15820      0     4728  OK
```

### Worst case, fully charged

| | Cycles | % of 2,273 |
|---|---|---|
| M0-A reported worst case (stress test) | 1,917 | 84% |
| + DMC DMA at its fastest rate, measured | **1,941** | 85% |
| + worst-case interrupt-entry latency (analytic) | **1,947** | **86%** |
| **Remaining margin** | **326** | 14% |

The last row is the number to carry forward. **326 cycles is 21 queued VRAM
bytes, or about 2.9 scanlines.**

The DMC row is constructed, not natural: the ROM never plays the DMC while
running the stress workload (the stress test uses pulse 1). The DMC is forced on
from outside the ROM, at its fastest NTSC rate, because a production frame could
combine them and the budget has to survive that.

### Per-frame VRAM bytes

| Screen | Worst bytes/frame | Budget 96 |
|---|---|---|
| menu, graphics p1 | 0 | OK |
| mirroring | 13 | OK |
| audio | 17 | OK |
| status | 20 | OK |
| controller | 23 | OK |
| CHR bank | 38 | OK |
| PRG bank | 44 | OK |
| frame timing, default | 45 | OK |
| save memory | 54 | OK |
| **stress** | **56** | OK (58% of budget) |
| frame timing, **maximum operator load** | 157 | over, **by design** |

## 4. Two gaps found and closed

### 4.1 The VRAM byte budget was unenforced

`Q_BUDGET_BYTES = 96` was documented and respected by every screen, but nothing
checked it, and **the queue's own size does not protect the budget**: the queue
holds 256 bytes, and a single 250-byte command would cost roughly 3,800 cycles
of flush on its own — about 170% of the whole vblank window.

Closed by instrumenting the emulator to count `$2007` writes performed inside
the NMI handler, and asserting the budget per screen:
`tests/test_emulated.py::test_every_screen_respects_the_documented_vram_byte_budget`.

A runtime guard in the ROM was considered and rejected: it would cost cycles in
the exact window it protects, and a test costs nothing on the target.

### 4.2 The emulator did not model DMC DMA

M0-A's figures were measured with no DMC cycle stealing at all, and the report
said so. A model is now implemented (`tools/nesemu/nes.py`), validated by
`tests/test_tool_model.py`, and its approximations are stated rather than
implied:

* the fetch interval comes from the rate index (one fetch per eight timer
  periods) rather than from a modelled DMC output unit;
* every fetch is charged the pessimistic 4 cycles rather than 3 or 4;
* a failed halt on a write cycle, which can add up to 3 further cycles, is not
  modelled;
* the **extra reads** a collision causes are not reproduced — see §6.

## 5. Does the timing diagnostic detect real failures?

The assignment asks this directly, and the honest answer has three parts.

**Yes for the frame deadline.** `missed_count` reacts to a genuine loss of CPU
time. Demonstrated by fault injection:
`tests/test_emulated.py::test_timing_diagnostic_detects_a_real_timing_failure`
steals cycles hard enough that the main thread cannot finish a frame, and the
counter moves from 0 to 20 over 90 frames. A counter that could not be made to
move would be worthless, so this is tested rather than asserted.

**Yes for relative headroom.** `idle_min` is a software counter, but it is a
*calibrated* one: the `wait_frame` spin loop costs a fixed 14 cycles per
iteration, so the count converts to cycles. It falls as the workload rises, which
is also tested. On hardware, a lower-than-documented `idle_min` would indicate
the machine is doing more work per frame than the model predicts.

**No for vblank overrun, and this is a real limitation.** The ROM **cannot**
detect from software that its PPU writes ran past the end of vertical blank:
nothing readable changes, and `missed_count` measures a different deadline.
`tests/test_emulated.py::test_vblank_overrun_is_not_programmatically_detectable`
pins this down — at the overloaded setting the handler demonstrably overruns by
1,655 cycles while `missed_count` stays at zero.

The mitigation is the **red-emphasis band**: the handler sets `PPUMASK` bit 5 on
entry and restores it on exit, so every pixel rendered while the handler is still
running is tinted. If the handler finishes inside vblank nothing is tinted; if it
overruns, the band's height in scanlines *is* the overrun.

```
overrun scanlines = (critical cycles - 2273) / 113.667
```

At the maximum operator-selected load, 3,928 − 2,273 = 1,655 cycles ÷ 113.667 =
**14.6 scanlines**, which should be a thin but clearly visible red band. (The
earlier estimate of ~73 scanlines in `FRAME_TIMING.md` divided by cycles per
*dot* rather than per scanline; the corrected figure is 14.6.) That prediction is
falsifiable on real hardware, which is the entire point of validation check 11.

## 6. Assumptions requiring physical verification

| # | Assumption | Why software cannot settle it |
|---|---|---|
| T1 | The 2,273-cycle vblank window is the real one on NTSC silicon | documented, but the model asserts it rather than measuring it |
| T2 | The vblank-critical figure of 1,947 cycles holds on hardware | the figure comes from a software model; the red band is the hardware instrument |
| T3 | The predicted 14.6-scanline band at maximum load | needs the photograph in validation check 11 |
| T4 | DMC DMA costs no more than the modelled 24 cycles per vblank | the model is an approximation; a real DMC fetch can retry on a write cycle |
| T5 | **DMC collisions do not corrupt the handler's `$2007` writes** | NESdev records that a collision causes **3 extra reads** of `$2007`. The handler only ever *writes* `$2007`, and a failed halt on a write cycle retries rather than repeating, so writes should be safe — but this is reasoning from documentation, not observation. The combined audio test plus the stress test is the way to see it. |
| T6 | Four re-read attempts suffice against DMC-corrupted controller reads | NESdev documents the re-read mitigation but **specifies no attempt count**, and records that a collision can cause 1, 3, or with a bus conflict 0 or 4 extra reads. The four-attempt bound is this project's engineering choice. Validation checks 3 and 5, run with the combined audio test playing, are the test. |
| T7 | Interrupt-entry latency never exceeds 6 cycles | follows from the instruction set, but the main-thread instruction mix at the moment of the NMI is not exhaustively enumerated |

## 7. Recommendation

No change to the timing architecture. The ordering (PPU work first, everything
else after), the bounded queue, the main-thread-only mapper rule and the
calibrated idle counter all satisfy the contract with 14% margin after charging
every term the assignment names.

Two things to carry into later milestones:

1. **326 cycles of margin is 21 VRAM bytes.** A production frame that wants more
   per-frame VRAM throughput has to buy it: drop OAM DMA on frames with no
   sprite movement (514 cycles), move controller polling to the main thread
   (~450 cycles, though it is already outside the critical window), or split
   large updates across frames. The budget is not generous and should be treated
   as a design constraint from the start.
2. **The red band is the only hardware-truthful timing instrument this project
   has.** It should survive into the production engine as a debug build option.
