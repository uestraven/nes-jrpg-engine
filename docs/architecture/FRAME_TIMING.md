# Frame timing and the vertical blank budget

## 1. The two deadlines

There are two separate limits and conflating them is the usual source of NES
timing bugs.

**The vblank deadline (hard).** PPU register and VRAM access may only happen
while the PPU is not rendering. NTSC vertical blank is 20 scanlines:

```
6,820 PPU dots / 3 = 2,273 1/3 CPU cycles
```

A `$2006`/`$2007` access after vblank ends corrupts the picture — not subtly, but
as visible garbage and a shifted scroll. **2,273 cycles is the budget.**

**The frame deadline (soft).** The main thread has one frame, 29,780 ⅔ CPU
cycles, to prepare the next frame's updates. Missing it does not corrupt
anything; it just means a frame repeats. The ROM counts those misses
(`missed_count`) rather than hiding them.

Work inside the NMI handler *after* its last PPU access spends frame time but
costs nothing against the vblank deadline. The handler is therefore ordered so
that everything PPU-related comes first.

## 2. NMI handler structure and cost

Fixed order in `src/runtime/frame.s`:

| Step | Cost | Counts against vblank? |
|---|---|---|
| Interrupt sequence (7) + `pha`/`txa`+`pha`/`tya`+`pha` (11) | 18 | yes |
| `band_on` check | 5, or 8 when enabled | yes |
| `nmi_ready` test and clear | 8 | yes |
| OAM DMA (`$2003` + `$4014`) | 513 or 514, plus 11 setup | yes |
| `queue_flush` | 15 per byte + ~40 per command + 22 fixed | yes |
| `PPUMASK`, `PPUCTRL`, `$2002` latch reset, two `PPUSCROLL` writes | 25 | yes |
| frame counter, `nmi_count`, idle latch | ~45 | no |
| `input_poll` | ~450 (two agreeing reads) to ~1,120 (four attempts) | no |
| `apu_tick` | 8 when idle, up to ~300 on a note boundary | no |
| `band_on` restore, `pla`×3, `rti` | 25 | no |

### Derived byte budget

```
2,273   vertical blank
 -514   OAM DMA
 -110   fixed overhead (entry, pushes, flags, mask/ctrl/scroll)
-------
1,649   available for queued VRAM data
 / 15   cycles per transferred byte
=======
  ~109 bytes, less ~40 cycles per command header
```

`Q_BUDGET_BYTES = 96` in `src/engine.inc` is the enforced ceiling, which leaves
headroom for command headers and for DMC cycle stealing. **The frame timing test
is the only screen allowed to exceed it, and only when the operator deliberately
raises the load.**

### Independently cross-checked, 2026-12-06

An independent emulator now measures where the frame timing screen actually
starts to overrun vertical blank, by classifying every PPU access by the
scanline it landed on rather than by calculation. See
`docs/architecture/REFERENCE_EMULATOR.md` §7 for the method and the full sweep.

The crossing point is between **61 and 77 actual `$2007` writes per frame**,
reached at a *configured* load of 48 bytes. Two things to read carefully:

* **The screen's own traffic is larger than its `VRAM/FR` figure.** That figure
  counts only the operator-selected load; at a configured 0 bytes the screen is
  already writing 29 bytes per frame for its sprite canvas, its per-frame
  scroll change and its audio. This is why a configured 48 becomes an actual 77.
* **The two models agree.** The table below gives 1,814 vblank-critical cycles
  at a configured 16 bytes and 3,928 at 128, i.e. 18.9 cycles per configured
  byte. At 48 configured bytes that implies 2,419 cycles against a 2,273-cycle
  window — the same crossing point the other emulator measures directly.

What is new is only that the intermediate steps are characterised; the table
below lists just "default" and "max load". No figure here changes, and
`Q_BUDGET_BYTES` does not change: every shipped screen measures at or below
**56** bytes per frame, well inside the budget.

One further measured distinction, worth keeping in mind when reading `MISSED`:
**overrunning vertical blank is not the same as missing a frame.** At 128 bytes
per frame the window was overrun by 88.8 accesses per frame while
`missed_count` stayed at **0** — the update still completes, just too late,
which corrupts the picture rather than dropping a frame.

### DMC cycle stealing

A DMC sample fetch halts the CPU for 1 to 4 cycles, and one fetch covers eight
output-unit clocks. At the fastest NTSC rate (period 54 CPU cycles) that is a
fetch roughly every 432 CPU cycles, so a 2,273-cycle vertical blank absorbs at
most about five fetches, or **up to ~20 cycles**. That is inside the headroom
above. It is not separately measured: the verification emulator does not
model DMC DMA (see `tools/nesemu/nes.py`), and on real hardware it shows up as a
slightly reduced idle count. The audio diagnostic's combined test plus the frame
timing test's band instrument is how to observe it on a console.

## 3. Measured results

Reproduce with:

```
make timing
```

Source: `tools/measure_timing.py`, 60 frames per workload, under
`tools/nesemu`. **These are emulation-verified figures, not hardware
measurements.**

```
NTSC frame = 29781 CPU cycles, vertical blank = 2273 CPU cycles
wait_frame spin loop = 14 cycles per iteration

workload                              NMI total    NMI vblank-critical    idle spare cyc missed  budget
-------------------------------------------------------------------------------------------------------
                            min    mean     max    min    mean     max
MENU (idle)                 750     750     750    101     101     101    2066     28924      0  OK
SYSTEM STATUS              1372    1372    1372    723     723     723    1802     25228      0  OK
GRAPHICS p1 tiles           750     750     750    101     101     101    2062     28868      0  OK
GRAPHICS p4 OAM anim       1279    1280    1280    630     631     631    1915     26810      0  OK
GRAPHICS p5 scroll          976     976     976    327     327     327    1967     27538      0  OK
GRAPHICS p6 sprite limit   1279    1279    1280    630     630     631    1761     24654      0  OK
CONTROLLER                 1421    1421    1421    772     772     772    1874     26236      0  OK
AUDIO all channels         1212    1223    1536    554     554     554    1923     26922      0  OK
PRG BANK sweep             1980    1980    1980   1331    1331    1331    1658     23212      0  OK
MIRRORING                  1081    1081    1081    432     432     432    1968     27552      0  OK
SAVE MEMORY                2006    2006    2006   1357    1357    1357    1694     23716      0  OK
FRAME TIMING default       2471    2474    2553   1813    1814    1814    1251     17514      0  OK
FRAME TIMING max load      4585    4588    4667   3927    3928    3928     283      3962      0  OVERRUN
STRESS                     2574    2577    2656   1916    1917    1917    1130     15820      0  OK

worst vblank-critical cost outside the deliberate overload test: 1917 cycles (84% of the 2273-cycle budget)
workloads exceeding the vblank budget: FRAME TIMING max load
```

### Reading this table

* **Worst case under the engine's own rules: 1,917 cycles, 84% of budget.** That
  is the stress test, which is the heaviest workload the ROM runs on its own.
  `docs/architecture/TIMING_AUDIT.md` re-derives this with DMC DMA cycle
  stealing and worst-case interrupt-entry latency also charged, which raises it
  to **1,947 cycles (86%)** and leaves 326 cycles of margin. That is the figure
  to design against.
* **No workload misses the frame deadline.** `missed_count` is 0 everywhere.
* **The maximum operator-selected load in the frame timing test overruns vblank
  by about 1,655 cycles**, which is 14.6 scanlines at 113 2/3 CPU cycles per
  scanline. (An earlier revision of this document said ~73 scanlines; that
  divided by cycles per *dot* rather than per scanline. Corrected in
  `TIMING_AUDIT.md` §5.) That is intentional:
  the screen exists to let the operator cross the limit and watch what happens.
  `tests/test_emulated.py::test_maximum_operator_selected_load_overruns_as_documented`
  pins the behaviour so this document stays honest, and
  `test_menu_and_every_screen_stay_inside_the_vblank_budget` asserts that nothing
  else crosses it.
* **NMI total exceeds vblank on several screens.** That is expected and harmless:
  the excess is controller polling and the audio tick, which run during the
  visible frame and touch no PPU register.

## 4. Instrumentation, and what it costs

### Idle counter

`wait_frame` spins until the NMI consumes its updates, counting iterations in a
16-bit zero-page pair. The loop body is:

```
loop:   inc idle_lo      ; 5
        bne :+           ; 3 (taken)
:       cmp nmi_count    ; 3
        beq loop         ; 3 (taken)
```

A fixed **14 cycles per iteration**, so `spare_cycles = idle_count × 14`. Every
256th iteration costs 18 (the high byte increments), which is a 1.1% error at
most and is ignored.

This instrument costs nothing that the program would otherwise use: it only runs
in slack time. What it **cannot** see is time spent inside the NMI handler, so it
measures main-thread headroom, not total headroom. The handler's own cost comes
from the emulator's stack-pointer-based measurement, which is external to the ROM
and perturbs nothing.

`idle_min` tracks the smallest idle count since the screen opened. That is the
number that matters for a budget.

### Vblank-overrun band

`SELECT` on the frame timing test toggles `band_on`. When set, the NMI handler
sets the red emphasis bit in `PPUMASK` on entry and restores the shadow value on
exit. Emphasis tints every pixel rendered while it is set, so:

* if the handler finishes inside vertical blank, nothing is tinted;
* if it overruns, a red band appears at the top of the picture and **its height
  in scanlines is the overrun**.

Cost: 8 CPU cycles per frame when enabled, 5 when disabled — both inside the
vblank-critical window, and both included in the measured figures above.

This is the one measurement here that works identically on a real console and in
an emulator, which makes it the figure to photograph during physical validation.
See `docs/hardware/PHYSICAL_VALIDATION.md`.

### Missed-deadline detection

If an NMI arrives with `nmi_ready` clear, the main thread did not finish in time.
The handler sets `frame_missed` and increments a saturating 16-bit
`missed_count`. `frame_begin` zeroes it when rendering is armed, so the count
reflects the current screen only.

## 5. Thread model

| Rule | Why it holds |
|---|---|
| The main thread never writes a PPU register while rendering is on | all in-frame updates go through the `$0300-$03FF` queue |
| The NMI handler never writes an MMC3 register | so a bank-select/bank-data pair cannot be split; see `BANKING_CONTRACT.md` §4 |
| The NMI handler never touches `tmp0`-`tmp7`, `ptr`, `cnt0`, `cnt1` | it uses `nmi_tmp0`-`nmi_tmp3` exclusively |
| The hand-off needs no critical section | `nmi_ready` is written by main and cleared by the NMI; `nmi_count` only by the NMI. Each byte has one writer, and a single-byte write is atomic on the 6502 |
| Interrupts are never masked outside reset | there is no `sei`/`cli` pair anywhere in the runtime |

A forced-blank screen redraw is the one place where the NMI is switched off.
`ppu_render_off` disables NMI, waits for a vblank, then disables rendering;
`ppu_render_on` re-arms both on a vblank boundary. While NMI is off the
controller is not sampled, so `ppu_render_on` resynchronises the input edge state
(`pad1_prev = pad1`, `pad1_new = 0`) — otherwise a button already held across a
screen transition would be reported as newly pressed afterwards.

No `wait_frame` call is legal between `ppu_render_off` and `ppu_render_on`,
because no NMI will arrive to release it.

## 6. Limitations of these measurements

* They come from a software model. `tools/nesemu/nes.py` lists what it does not
  model: pixel rendering, sprite evaluation, DMC DMA cycle stealing, and MMC3
  scanline IRQ counting. A result from it is weaker evidence than a console.
* Frame timing is serviced at instruction granularity, not dot granularity, so
  the exact cycle on which vblank is raised can be off by up to the length of one
  instruction (at most 7 cycles).
* The odd-frame dot skip is modelled as an alternating 29,781/29,780-cycle frame
  rather than as a skipped dot during rendering.
* "A diagnostic that happens to work in one emulator is not evidence of timing
  compliance." These figures are a budget to check against hardware, not a
  substitute for checking.
