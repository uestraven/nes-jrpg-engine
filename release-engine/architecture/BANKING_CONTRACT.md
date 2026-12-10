# Banking contract

MMC3 register semantics here follow the NESdev MMC3 and Programming MMC3 pages
(verified 2026-12-05 — see `docs/hardware/REFERENCES.md`). The rules in §4 are
project policy, not hardware facts; they exist to make banking auditable.

## 1. PRG ROM architecture

512 KiB of PRG ROM, 64 banks of 8 KiB, bank numbers 0-63. Bank-select bit 6 of
`$8000` is held at 0 for all of M0, giving:

| CPU range | Window | Source | Contents |
|---|---|---|---|
| `$8000-$9FFF` | A | switchable, MMC3 **R6** | any bank; signature banks 0-61 are linked for this window |
| `$A000-$BFFF` | B | switchable, MMC3 **R7** | any bank, **data access only** |
| `$C000-$DFFF` | C | fixed, bank **62** | diagnostic application (`DIAG`, `DIAGRO`) |
| `$E000-$FFFF` | D | fixed, bank **63** | boot, runtime, handlers, vectors, DMC sample, and the diagnostic overflow (`DIAG2`, `DIAGRO2`) |

R6 and R7 ignore their top two bits on real hardware, so bank numbers are
effectively 6-bit — exactly the 64 banks this ROM has.

### Bank roles

| Bank(s) | Role |
|---|---|
| 0 | shared switchable bank, parked in window A by default; carries its signature block |
| 1 | parked in window B by default; carries its signature block |
| 2-61 | PRG bank-test signature banks |
| 62 | fixed: diagnostic application code and data |
| 63 | fixed: boot, runtime, interrupt handlers, vectors |

Banks 62 and 63 are not special to the mapper — R6/R7 can select them like any
other bank, and the PRG bank test does exactly that. What makes them special is
that the linker places them at `$C000`/`$E000`, which the mapper hardwires in PRG
mode 0, so the code in them is reachable regardless of what the switchable
windows point at.

### Why bank 63 holds part of the diagnostic

The two fixed banks together are 16 KiB and are the only always-mapped code
space. The diagnostic application outgrew bank 62 alone (it needs about 10 KiB),
so `DIAG2`/`DIAGRO2` place the frame-timing, graphics and stress screens in the
spare room in bank 63. Both banks are fixed, so calls between them are ordinary
`jsr`/`jmp` with no banking involved at all.

### Reset and interrupt reachability

* The vectors live at `$FFFA-$FFFF`, inside bank 63.
* `reset_handler`, `nmi_handler` and `irq_handler` are all in bank 63's `CODE`
  segment.
* `tests/test_host_rom.py::test_interrupt_vectors_are_in_the_fixed_bank` checks
  that each vector points into `$E000-$FFF9` and matches the expected symbol.

So no bank selection, valid or garbage, can make an interrupt unserviceable.

## 2. CHR ROM architecture

256 KiB of CHR ROM, 256 units of 1 KiB, unit numbers 0-255. The initial and
default CHR mode is **mode 0** (`$8000` bit 7 clear):

| PPU range | Size | Register | Default unit(s) |
|---|---|---|---|
| `$0000-$07FF` | 2 KiB | R0 | 0 and 1 (font, UI) |
| `$0800-$0FFF` | 2 KiB | R1 | 2 and 3 (patterns) |
| `$1000-$13FF` | 1 KiB | R2 | 4 (sprites) |
| `$1400-$17FF` | 1 KiB | R3 | 5 |
| `$1800-$1BFF` | 1 KiB | R4 | 6 |
| `$1C00-$1FFF` | 1 KiB | R5 | 7 |

In mode 1 (`$8000` bit 7 set) the halves swap: R2-R5 drive four 1 KiB windows in
`$0000-$0FFF` and R0/R1 drive two 2 KiB windows in `$1000-$1FFF`.

### 2 KiB window alignment

R0 and R1 **ignore bit 0 of their value**. `mmc3_set_chr_reg` therefore expects an
even unit number for R0 and R1, and the CHR bank test verifies the rule rather
than assuming it: phase 2 programs R0 with an odd value and asserts that the
mapping does not move.

### Safe graphics bank changes

* CHR register writes take effect immediately, so changing a CHR bank while the
  PPU is fetching pattern data for the current scanline produces a visible tear.
  All CHR changes in this ROM happen either in forced blank or once per frame
  from the main thread before `wait_frame`, never from the NMI.
* PPU **reads** of pattern memory through `$2007` are only valid with rendering
  disabled, and the first read after setting `$2006` returns the stale read
  buffer. `ppu_read_vram_tile` discards that byte, and the CHR bank sweep runs
  entirely inside forced blank.

## 3. CHR banking is not CHR RAM

The header declares zero CHR-RAM and zero CHR-NVRAM. PPU writes below `$2000`
are discarded by a CHR-ROM board. No mixed ROM/RAM configuration (as mapper 119
provides) is used or permitted.

## 4. Register ownership rules

These are the rules that make banking safe to reason about. Each is checkable.

1. **Every MMC3 register is write-only.** `mmc3_select`, `mmc3_mirror`,
   `mmc3_ram_prot` and `mmc3_banks[0..7]` in zero page are the authoritative
   shadow. Reading mapper state means reading the shadow.

2. **Only the main thread writes an MMC3 register, and only through
   `src/hardware/mapper/mmc3.s`.** The NMI handler does not touch the mapper at
   all. This is what removes the bank-select/bank-data race: a `$8000` write
   followed by a `$8001` write can never be split by an interrupt that also
   writes `$8000`, because nothing in the interrupt path does.

   The one exception is `irq_handler`, which writes `$E000` to acknowledge a
   mapper IRQ. That path only exists for an interrupt that cannot occur while
   mapper IRQs are disabled, which they are for all of M0.

3. **`mmc3_set_bank` uses no scratch variable.** It holds the bank value on the
   stack while it composes the select byte, so it is safe to call from anywhere
   in the main thread without knowing which `tmp` locations the caller owns.

4. **Code in a switchable bank may only execute while that bank is in window A.**
   Every switchable bank is linked at `$8000`, so a label inside one is only
   correct in window A. Window B is used for data reads through computed pointers
   only. The per-bank identity routine (`lda #bank / rts` at bank offset `$40`)
   is position-independent, which is why the PRG test can call it.

5. **Mapper IRQs stay disabled.** `$E000` is written during reset before the
   first vblank wait, and `$E001` is never written.
   `tests/test_emulated.py::test_mapper_irqs_are_never_enabled` asserts the
   enable register is never touched across a visit to every screen.

6. **Every test that changes banking restores the default before returning to the
   menu.** `diag_back_check` calls `mmc3_default_banks`, which reprograms R0-R7,
   clears both mode bits and restores the default mirroring.
   `tests/test_emulated.py::test_returning_to_the_menu_restores_the_default_banking`
   checks the registers after a round trip.

## 5. Nametable mirroring

`$A000` bit 0. The naming below is stated in terms of the cartridge wiring
because the words "horizontal" and "vertical" are used for opposite things
depending on whether one is describing the *arrangement* of the nametables or the
*mirroring* of them — the NESdev MMC3 register page and the NESdev Mirroring page
use them in opposite senses.

| `$A000` | Wiring | Aliasing | Arrangement | Commonly called | Use for |
|---|---|---|---|---|---|
| `$00` | CIRAM A10 = PPU **A10** | `$2000`≡`$2800`, `$2400`≡`$2C00` | side by side (horizontal) | **vertical mirroring** | horizontal scrolling |
| `$01` | CIRAM A10 = PPU **A11** | `$2000`≡`$2400`, `$2800`≡`$2C00` | stacked (vertical) | **horizontal mirroring** | vertical scrolling |

The default is `$00`. The mirroring diagnostic writes four distinct marker bytes
and reads them back through the addresses that must alias them, so the convention
above is *verified on the target* rather than assumed. A board that ignores
`$A000`, or that is wired the other way round, fails those checks — which
`tests/test_emulated.py::test_checks_fail_when_mirroring_is_wired_backwards`
demonstrates by making the model ignore the register.

## 6. PRG NVRAM gating (`$A001`)

| Bit | Meaning |
|---|---|
| 7 | PRG RAM chip enable (0 = disabled, reads return open bus) |
| 6 | write protection (1 = deny writes) |

Policy: NVRAM is left **enabled and write-protected** (`$A001 = $C0`) whenever the
save diagnostic is not actively writing. `save_store` enables writes, performs
the write in the documented order, and re-protects before returning.

NESdev records that many mapper-4 implementations omit the write-protect bits
entirely, and that some emulators ignore them to avoid conflicting with MMC6. The
diagnostic therefore reports the write-protect check as **informational**: a FAIL
means writes were not blocked, which may be a property of the board rather than a
fault.

## 7. Scope limit

No generalised cross-bank execution framework (trampolines, far-call thunks,
bank-switched overlays) exists. M0 does not need one: all code lives in the two
fixed banks, and the only execution from a switchable bank is the three-byte
position-independent identity routine the PRG test calls. Introducing such a
framework is a later-milestone decision and belongs in a new decision record.
