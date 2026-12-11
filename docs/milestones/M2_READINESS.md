# M2 readiness record

**Published for assignment 015-A §15.** These are the architectural decisions
that must precede combat implementation.

**Everything here is a future investigation topic. None of it is an approved
implementation**, and §15 is explicit that **M2 must begin with a resource and
scene architecture feasibility checkpoint** rather than with code.

No gameplay system is authorised. This record exists so that the checkpoint
starts from measured facts rather than from a fresh survey.

---

## 1. The three resource conflicts, ranked

**These will bind M2 before any gameplay design does.** Measured, not
estimated; `M1_RESOURCE_LEDGER.md` is the reconciliation.

### 1.1 Internal RAM — 35 bytes of margin

2,048 bytes of internal RAM. **1,501 used, 547 free, against a 512-byte
reservation held for exactly this purpose: a 35-byte margin.**

The 547 free bytes are in **two runs** — 90 in page zero (`$00A6-$00FF`) and
457 above the world state (`$0637-$07FF`) — and a single allocation must fit
one of them. Zero-page bytes are not interchangeable with the others; they are
the cheap ones and the streamer has already taken what it needs.

What wants persistent state and does not have it: party composition, inventory,
equipment, character progression, quest flags, and the player's position
across a power cycle. The entity table costs **twelve bytes per slot** today —
and **adding one new per-entity byte costs eight**, one per slot, not twelve
(see the ledger's correction 1).

**The questions for the checkpoint:**

* **Is party state persistent RAM or NVRAM?** The cartridge has 8 KiB of
  battery-backed PRG NVRAM at `$6000-$7FFF` that M1 uses only for the
  diagnostic ROM's save tests. It is not internal RAM — it is behind a
  write-protect register that boot deliberately leaves enabled — but it is
  storage, and it is four times the size of all internal RAM.
* **Can exploration and combat share working memory?** A battle scene does not
  need the streamer's 200-odd bytes of ring state while it runs, and
  exploration does not need a turn queue. A union would be the single largest
  recovery available — and it is also the single easiest way to produce a
  defect that only appears on the transition between the two.
* **Does `ENT_MAX` stay at 8?** RAM decided it: at twelve slots the build left
  a ten-byte margin over the reservation, so one new per-slot byte would have
  breached it. Combatants may not want to be entities at all.

### 1.2 NMI duration — 111 sampled cycles

The vertical blank is **2,276 cycles**. OAM DMA takes 513 or 514 of them, the
queue drain takes up to 48 bytes' worth, and **the animated-water bank write
lands with a measured minimum of 111 cycles of vblank remaining.**

**111 is a sampled minimum, not an allowance** (ledger correction 4). It is
the smallest of 1,308 observations across the production route and synthetic
states 0, 1 and 9 at sixteen phase offsets each, and in every workload the
minimum coincides with the 48-byte drain of a row-streaming frame.

**An audio driver is the obvious next claimant**, and an NES audio driver's
per-frame tick is not small. The questions:

* **Where does audio run?** Inside the NMI is conventional and is where the
  111 cycles would go. On the main thread it competes with the 4,500-cycle
  reservation instead, and the worst main-thread frame already uses about 87%
  of its measured idle slack during row streaming.
* **Does the water bank write move?** It is where it is because one line
  earlier put it mid-visible-frame, measured. Any change requires
  requalification through `tools/measure_water_vblank.py`, and
  `tools/break_water_timing.py` must keep failing.
* **The rendered-tearing criterion is still replaced by instruction-level
  timing qualification**, under the explicit architectural exception of
  014-C §2. That exception travels into M2 with the feature.

### 1.3 Fixed PRG bank capacity — 6,645 fragmented bytes

| | |
|---|--:|
| bank 62, the world engine | 6,685 used of 8,192 — **81.6% full**, 1,507 free in one run |
| bank 63, boot and runtime | 3,054 used of 8,192, free in two runs of 4,953 and 185 |
| banks 2-61 | **491,520 bytes, and no code can execute from them** |

**Invariant 11 is the problem.** Code in a switchable bank may only execute
while that bank is in window A, every switchable bank is linked at `$8000`,
and **no bank-switched code or trampoline convention exists.** So half a
megabyte of ROM is available to *resources* today and to *code* only after
someone designs a convention.

`stream.o` alone is 2,855 bytes — 29.3% of all fixed-bank code. A battle
system, an audio driver and a dialogue system will not fit in 6,645
fragmented bytes.

**The questions:**

* **What is the trampoline convention?** A far-call stub in a fixed bank that
  saves the current window-A bank, switches, calls, restores. Its cost per
  call, where the stub lives, and what it may not do (it cannot be in the
  bank it switches) are all unanswered.
* **Which subsystem moves first?** The streamer is the largest and the most
  timing-critical, which makes it the worst candidate. A battle scene is
  self-contained and the best one.
* **Does the map table gain a bank number?** `world_map_table` carries none,
  so a second resource bank needs a runtime change. **No map-resource banking
  expansion is authorised** (015-A §6).

---

## 2. Scene architecture

### 2.1 Scene-specific working memory

M1 has **one** scene kind — a map — and `load_scene` is 825,256 cycles of
forced blank, 27.7 frames, almost all of it filling both physical nametables.
A battle scene is a different thing: it does not scroll, it does not stream,
and it wants most of its RAM for turn state.

**The questions:** whether a battle scene reuses `load_scene` or has its own
loader; whether the streamer's state is simply left stale or must be torn
down; whether the 27-frame black screen is acceptable entering a battle, or
whether the approved twelve-frame fade covers it as it covers a map
transition.

**What must not change:** the approved B2 transition presentation. The owner
selected the twelve-frame palette fade by hands-on validation and the ramp
`1,1,1,1,2,2,2,2,3,3,4,4` must not be refined, shortened or lengthened.
**Reintroducing a configurable transition-effects framework is out of scope.**

### 2.2 Battle-scene lifecycle

Unanswered: what triggers a battle; what state is captured when one starts and
restored when it ends; whether the overworld scene is reloaded on return or
preserved; where combatant state lives (§1.1); and whether a battle is a
*scene* at all or a mode within one.

**The one thing M1 settles:** `load_scene` must flush OAM before unblanking.
`OAM_DMA_NOW` in `src/oamdma.inc` is the one definition of that sequence and
the NMI handler shares it. Removing the forced-blank flush reintroduces a
one-frame flash of the previous scene's sprites — a defect the owner found by
playing and that a whole round of automated qualification passed over.

### 2.3 Cartridge NVRAM

8 KiB at `$6000-$7FFF`, battery-backed, currently used by nothing in the
production ROM.

**What M1 guarantees and M2 must keep:** **reset must never write
`$6000-$7FFF`** (invariant 8). A player's save survives power-on and reset,
and there is a test for it. Boot leaves PRG NVRAM **write-protected**
(`$A001 = $C0`); only the save paths lift that, and each restores it.

**The questions:** how the 8 KiB is partitioned; whether party state lives
there permanently or is paged into internal RAM; what the save format's
versioning and checksum rules are; and whether a save is written on a timer,
at save points, or on every transition.

---

## 3. Audio timing constraints

There is **no audio**. `apu.s` silences the APU at boot and `apu_tick` runs at
the end of the NMI, after the last PPU register write.

What is already decided and constrains any driver:

* **The APU frame IRQ and the DMC IRQ stay disabled.** The PPU NMI is the only
  interrupt source. A driver that wants the frame IRQ reopens invariant 7.
* **Never read `$2007` with the DMC enabled.** A DMC DMA collision causes
  three extra reads on the 2A03, which would silently corrupt a CHR or
  nametable readback.
* **`DMCSAMPLE` occupies 65 bytes at `$FF00`** for a sample nothing plays;
  `apu.s` asserts its length and references it, so the segment must exist.
* **`apu_tick` already runs in the NMI**, after the PPU writes, which is the
  natural home for a driver — and is where the 111 cycles of §1.2 would be
  spent.

---

## 4. What M1 settles, and M2 must not reopen

Carried forward so the checkpoint does not spend time on them:

| Settled | Where |
|---|---|
| the M1-C presentation architecture and its four-pixel seam boundary | `M1C_CLOSURE.md` §6 |
| camera synchronisation | assignment 008's architecture response |
| the movement parameters, and **only 1 px/frame scrolling is qualified** | the same |
| the queue integrity contract, `Q_BUDGET_WORLD` = 84 | `PRODUCTION_FRAME_TIMING.md` §4 |
| the approved transition presentation | `M1D1_REPORT.md`, `HostApprovedFadeRamp` |
| the animated-water design: 4 frames, period 16, banks 0/8/10/12 | `M1E_CLOSURE.md` |
| the supported map contract | `MAP_CONTRACT.md` |
| **four 16×16 metasprites is the scanline limit, the player included** | `M1D0A_REPORT.md` §6.3 |
| instantiate-all NPC activation; the bounded tier is preserved, not shipped | `M1D2_REPORT.md` §6 |

Two standing cautions that apply to every M2 measurement:

* **Sampled cycle measurements are not an exhaustive worst case.** M1-D.0's
  fourth acceptance condition.
* **Never present raw CPU capacity as production rendering capacity.** The
  seven capacities of `M1D0_REPORT.md` §11e are different numbers with
  different binding constraints.

---

## 5. The feasibility checkpoint's agenda

§15 requires M2 to begin with one. The shortest sufficient agenda, in
dependency order:

1. **Where does persistent state live** — internal RAM, NVRAM, or both — and
   what is the partition? Everything else depends on the answer.
2. **May exploration and combat share working memory?** If yes, the union is
   designed before either system is written. If no, §1.1's 35 bytes is the
   whole budget.
3. **What is the bank-switched code convention?** Until it exists, 491,520
   bytes of ROM are unavailable to code and the fixed banks are 81.6% and
   37.3% full.
4. **Where does audio run, and what does it cost?** The answer claims either
   the 111 cycles of vblank or part of the main thread's reservation.
5. **Is a battle a scene or a mode?** That decides whether `load_scene` is
   reused, extended or paralleled.
6. **Only then**: the battle-scene lifecycle and the turn system.

**No implementation is authorised until that checkpoint has an architectural
decision behind it.**
