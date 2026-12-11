# M2-B implementation report: production text rendering

**Assignment 018.** A minimal reusable text-rendering capability for future
battle interfaces, menus and dialogue. **None of those systems is
implemented** — §2 forbids it, and §4 forbids a dialogue interpreter, a
proportional font, animated text, a window framework and a menu system
specifically.

**Measured [M], from the linker [L], derived by counting instructions [D],
from the generator [G].** The distinction is kept throughout.

> **SUPERSEDED IN TWO PLACES BY 018-A — `M2BA_REPORT.md`.** The architect
> found a **bounds-validation defect**: an invalid starting column was folded
> into the nametable address and recovered with `and #31`, so column 32
> aliased column 0 of the following row and **at row 29 reached the attribute
> table at `$23C0`** — accepted, uncounted, and measured changing 8 attribute
> bytes for one `wtext_clear` and 15 for a 16-character write. Also corrected:
> `wtext_clear` charged **6** queue bytes for a **5**-byte fill. **The figures
> below that 018-A changes are the bank-63 code size (287 → 296) and bank 63
> free (4,815 → 4,806); RAM, CHR and every cycle figure are unchanged.** §6's
> test counts and §10's gate figure describe the build before the correction.

---

## 1. M2-A closure and its five corrections — §1

**Architectural acceptance of the far-call implementation is recorded**, and
the trampoline is **retained unchanged**: §1 directs that unless a material
defect is established, and none was.

§1's five evidence corrections are applied in
`docs/architecture/BANKED_EXECUTION.md` §10 and propagated to
`M2A_REPORT.md`, `M2_FEASIBILITY.md` and `CLAUDE.md`:

| Correction | Was | Now |
|---|---|---|
| **1.1** trampoline overhead vs probe round trip | "184 cycles" | **prologue 73 + epilogue 70 = 143 overhead; + the caller's 6-cycle `jsr` = 149 a caller pays.** The 184 includes 41 cycles of the probe's own work and only 149 generalises [M] |
| **1.2** nested calls | "nesting is safe" | **designed safe, NOT QUALIFIED.** No nested call has ever executed — 6,374 calls, all depth 1. **Production must not nest until qualified** |
| **1.3** stack accounting | "15 bytes per level" | **5 bytes per level, accumulating, plus 10 ONCE for an NMI** — depth *n* is 5*n* + 10. Three levels is 25, not 45 |
| **1.4** an invalid target bank | "an inherent CPU jam caused by opcode `$FF`" | **uncontrolled execution.** `$FF` is `ISC abs,X` and *executes*; a filler bank is a run of them, with no defined behaviour and no diagnostic |
| **1.5** the 4,644-cycle idle figure | "4.0% of idle slack" | **not unreserved capacity.** The 4,500-cycle reservation sits inside it, leaving **144 cycles** — so one 149-cycle far call per frame **already exceeds the unreserved margin** and is charged to the reservation. The percentage framing is withdrawn |

**1.5 is the one that changes a decision**, and it sharpens rather than
softens the recommendation: one far call per frame is affordable only as an
explicit draw on the reservation, and ten per frame is ten times that.

**M1 artifacts and history are preserved.** `release/`, `release-demo/`,
`release-engine/` and `evidence/owner-validation/` are untouched, and the M1
tag must still point at `e54e4d4` or its consolidation merge — §2 of
assignment 016.

---

## 2. What was built

| File | Segment → bank | Size | In the production ROM? |
|---|---|--:|---|
| **`src/world/wtext.s`** | `WORLD2` → **63, fixed** | **287 bytes** code [L] | **yes** |
| its `pow10` table | `WORLDRO2` → 63 | **10 bytes** [L] | **yes** |
| `wtext_buf`, `wtext_refused`, `wtext_bad` | `BSS` | **18 bytes** [L] | **yes** |
| the font | CHR **units 2–3** | **1,008 bytes** [G] | **yes** |
| `world_text.inc` | generated | — | the contract `wtext.s` compiles against |
| `src/world/text_probe.s` | `WORLD2`, `WORLDRO2`, `BSS` | 244 + 85 + 4 [L] | **no** |

`docs/architecture/TEXT_RENDERING.md` is the living interface description.

### §4's investigation came first, and it decided the shape

§4 required `text.s`'s buffer, formatting, scratch and queue interfaces to be
investigated **before** new code. `TEXT_RENDERING.md` §2 is that
investigation. Three incompatibilities, of which **one is substantive**:

1. **`text.s` calls `queue_write_bytes` directly**, which enforces only the
   256-byte queue size — not `Q_BUDGET_WORLD`. Linking it into production
   would put an unbudgeted VRAM writer beside a budgeted one.
2. **`text_emit` discards the carry**, so a full queue silently drops the
   text. §4: "Do not silently truncate or discard required text updates."
3. its tile base is 0.

**So a separate production module, and `src/runtime/text.s` is
unmodified** — §7 requires the diagnostic behaviour preserved and
`HostProductionTextRenderer` asserts the file has not changed since
`6744385`.

**What IS reused:** the **font artwork unchanged**, by importing
`assets/diagnostics/font5x7.py` rather than copying the glyphs — so there is
one set of shapes and the two ROMs cannot drift; the decimal algorithm; and
the cursor arithmetic.

---

## 3. The font — §3

| | |
|---|---|
| placement | **CHR units 2–3, PPU `$0800-$0FFF`, MMC3 R1's window** |
| tile indices | **128–190** (63 glyphs); unit 3 unused |
| repertoire | **ASCII 32–94**: space, digits, upper case, punctuation |
| no glyph for | lower case, and ASCII 95 `_` |
| unsupported characters | **render as a space**, length preserved |
| encoding | production `128 + (ascii − 32)`; **diagnostic `ascii − 32`, unchanged** |

**Tile 128 is byte 2,048 of the background pattern table, which is exactly
the first byte of unit 2.** The placement §3 specifies and the CHR layout
agree without adjustment.

### Stability across the water banks is structural

`build_chr` copies only the **2 KiB R0 window — units 0–1 —** into each
animation bank, so font bytes are not part of one, and **R1 never changes**.
The glyphs are therefore identical under banks 0, 8, 10 and 12 **by
construction**.

Three independent confirmations: `HostProductionFont` asserts units 0–1 are
byte-identical with and without the font; the emulated test observes R0 on all
four banks and re-reads the text row each time; and the Mesen item compares
**rendered pixels** on all four.

**§3's "verify water animation banks and sprite graphics remain unchanged" is
met on the bytes**: units 0–1 and the sprite unit are identical with and
without the font.

---

## 4. Resource ledger — §5

**§5 warns against assuming the diagnostic renderer's 326-byte footprint is
the complete production integration cost. It is not.**

| | M2-A | after M2-B | Δ |
|---|--:|--:|--:|
| zero page | 166 | **166** | **0** — deliberately: `jmp (abs)` needs none and zero page is scarcer |
| BSS | 571 | **589** | **+18** |
| OAM + queue | 512 | 512 | 0 |
| stack page | 256 | 256 | 0 |
| **free internal RAM** | 543 | **525** | **−18** |
| **surplus above the 512-byte reservation** | 31 | **13** | **−18** |
| bank 62 free | 1,507 | **1,507** | 0 |
| bank 63 free | 5,112 | **4,815** | **−297** |
| CHR occupied | 3,264 bytes in 5 units | **4,272 in 6 units** | **+1,008**, in previously-zero space |

**The 18 bytes are an explicit allocation against the gameplay reservation**,
which §5 requires. `wtext_buf` is 16 because the queue budget chose it (§5
below), and the two 1-byte counters are separate because queue pressure and a
caller bug need different responses.

**13 bytes of surplus is the number to watch.** M2-C's party state is
estimated at ~124 bytes and will need the reservation drawn on explicitly.

---

## 5. Measured cost — §5

`tools/measure_wtext.py`, instruction level, 240 frames.
Evidence: `evidence/m2b-text/wtext_cost.txt`.

| Emitter | Cycles [M] | Queue bytes [M] |
|---|--:|--:|
| `wtext_write`, 16 characters | **1,220** | 20 |
| `wtext_write`, 15 characters | 1,179 | 19 |
| `wtext_write`, 8 characters | 773 | 12 |
| `wtext_write`, 6 characters | 661 | 10 |
| `wtext_dec16`, 5 digits | 705 | 9 |
| `wtext_dec8`, 3 digits | 548 | 7 |
| **`wtext_clear`, 8 tiles** | **293** | **5** |

| | [M] |
|---|--:|
| stack, the renderer's own depth | **4 bytes** |
| peak `ppubuf_len` in any frame | **20 of 84** |
| NMI duration, frames carrying a text update | median **1,443**, max 1,604 |
| refusals in the demonstration | **0** |

**About 41 cycles per character** plus ~400 fixed. **Clearing is the cheapest
operation in both dimensions** — a fill is 5 queue bytes whatever the count.

### A byte run costs payload + 4, not + 5 — a correction I made against the measurement

Every comment in the first version said "plus five", counting the terminator.
**The terminator is written past `ppubuf_len` and overwritten by the next
command, so it is never charged**; `stream_queue_bytes` tests
`ppubuf_len + payload + Q_CMD_HEADER` with `Q_CMD_HEADER` = 4. The
measurement said 20 for a 16-character write and the comments were corrected
in five places.

So the contract is:

| | |
|---|--:|
| a 16-character write | **20** of 84 |
| the streamer's worst frame, a row crossing | **48** |
| **together** | **68 of 84 — one text update coexists with it** |
| two text updates beside a row crossing | **88 — refused** |

**`WTEXT_MAX` = 16 because that arithmetic chose it.** In a non-streaming
scene the whole 84 is available and four updates fit.

---

## 6. Qualification — §6 and §7

### The isolated demonstration ROM

`make text-fixture` → `jrpg-text-fixture.nes`, the production engine plus the
probe and two conditional `.ifdef` lines in `demo.s`. **Qualification content
is out of the production exploration experience**, which §6 requires:
`HostProductionTextRenderer` asserts `text_probe.s` is not in the production
source list and that `world.inc` names none of its symbols.

**The demonstration is stable because of the map.** `wtext` writes nametable
0, which the streamer owns while the world scrolls; the village is 16×15 so
both camera maxima are zero and no crossing can occur. That is what lets a
rendered row be compared at all — and it is the honest limit of M2-B
(`TEXT_RENDERING.md` §6.1).

### Rendered evidence, and an independent expectation

| | |
|---|---|
| **Mesen item `world-text`** | **16 checks, 0 failed** |
| the nametable half | compared against tile indices the Lua script computes from the documented contract — **not from the ROM, and not from the generated header the renderer compiled against** |
| the rendered half | `emu.getScreenBuffer()`: the glyph pixels reach the framebuffer, and are **identical on all four approved water banks** |
| screenshot | `text-screen`, in the authentic evidence directory |

**`H.ntChar` could not be used.** It decodes tiles 0–62 back to ASCII, which
is the *diagnostic* encoding; every production glyph would read as ".". Raw
PPU reads instead.

### Emulated tests

**22 tests**, `tests/test_emulated_text.py`: alphabetic text, digits,
punctuation, both decimal widths with leading zeros, placement at two columns
of one row, clearing with **both states observed**, queued updates,
forced-blank initialization, the font's window, stability across every water
bank, the world still rendering, the four refusal paths and their control, and
queue pressure.

**Queue pressure is instrumented and labelled as such.** The probe makes one
update per frame — 20 of 84 — so the budget is never close; the pressure
tests issue updates back to back by forcing the PC, which an authentic test
cannot do because no code in the ROM does it. Four 16-byte runs fit and the
fifth is refused.

### Host tests

**20 tests**: 10 in `HostProductionFont`, 9 in `HostProductionTextRenderer`
and **1 added to the existing CHR class**
(`test_the_font_is_in_the_rom_at_tile_128`, which reads the built CHR image
rather than the generator). They assert: the artwork is the diagnostic module
and not a copy, the repertoire, the tile base, the generated contract agreeing
with the generator and with `tests/support.py`, the font landing in units 2–3,
units 0–1 byte-identical with and without it, a tileset that grew into the font
being rejected, `text.s` unmodified, the budgeted queue gate, saturating
counters, the length bound in the interface, the `+4` arithmetic, the 18-byte
RAM cost, and the probe's absence from production.

---

## 7. Negative controls — §8

Six, and **each discriminates on both halves**. A control that failed
everything would prove only that the suite notices a broken build.
`tools/run_farcall_controls.sh` runs all six and reports both halves.

| Control | Must fail | Result | Must still pass | Result |
|---|---|---|---|---|
| `break_wtext_base.py` | `EmulatedProductionText*` | **7 of 22 failed** | `EmulatedProductionTextLimits` | **4 of 4 passed** |
| `break_wtext_no_refusal.py` | `…TextQueuePressure` | **5 failed** | `…TextLimits` | **passed** |
| `break_wtext_range.py` | the row-30 refusal | **failed** | the legal-edge control | **passed** |
| `break_farcall_no_restore.py` | the bank is restored | failed | the return value survives | passed |
| `break_farcall_wrong_bank.py` | the banked data read | failed | the bank is restored | passed |
| `break_farcall_return_context.py` | the return value survives | failed | the bank is restored | passed |

**`break_wtext_no_refusal.py` is the one that matters most**, because it
targets §4's requirement directly: it discards the carry the budget gate
returns — which is exactly what `text.s` does — and **every ordinary
rendering test still passes**, because under one update per frame nothing is
ever refused. The defect is invisible until the queue is under pressure, which
is why a test has to create the pressure deliberately.

---

## 8. Defects in my own work, found before they were believed

Recorded because the project's practice is to record them.

1. **The jump table was indexed twice.** `wtp_tick` doubled the phase for a
   table that is two *separate* byte arrays indexed by the phase itself, read
   past `jump_lo` into `jump_hi`, and the ROM jumped into the tileset —
   "undocumented opcode `$53` at `$8001`". **That is what §1.4's uncontrolled
   execution looks like**, observed by accident on the first run.
2. **Three test defects, all phase- or window-related.** The cost measurement
   read `wtp_phase` at `wtp_tick`'s entry, before the routine writes it, and
   attributed every figure to the previous emitter — a 16-character write
   appeared to cost what a 6-character one does. The clearing test chased
   phases and saw the cleared row where it expected the written one. The
   queued-update test scanned 600 instructions, about 2% of a frame, found an
   empty queue and reported the renderer as bypassing it.
3. **"Payload plus five" was wrong in five places**, and the measurement said
   20 rather than 21 for a 16-character write. §5.
4. **Forcing the PC left the stack unbalanced.** The direct-call helper did
   not push a return address, so each routine's `rts` popped two bytes that
   were never pushed; SP drifted up two per call and after a few calls the CPU
   ran into zero page — "undocumented opcode `$1C` at `$000B`". A sentinel
   return address fixed it, and the helper now asserts the stack is balanced
   on return.
5. **The Mesen script was written against an API I guessed at.** `H.check`
   takes `(ok, label)` and I had the arguments reversed; I then tried to fix
   16 call sites with a regex, which mangled them because Lua conditions
   contain commas. Rewritten by hand.
6. **The first Mesen run sampled at frame 10**, inside `load_scene`'s 27.7
   frames of forced blank, and reported the forced-blank text as missing. It
   also sampled 128 pixels of a 96-pixel text row, so four tiles of animated
   water made the row change with R0 — a stability failure with nothing to do
   with the font.

---

## 9. Production ROM identity, and whether an owner evaluation is warranted — §8

| | |
|---|---|
| M1 closure, owner-accepted | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| after M2-A | `e61305e9098373ad13742e47198bb0a2343ee5b46c130b97f76328cd88ca8954` |
| **after M2-B** | **`5b4c6ce44feeb86d695a8e581d9055c8367884115fc72870e1e186a798e8a779`** |
| what changed | the 297-byte renderer, 18 bytes of BSS and 1,008 bytes of CHR in units 2–3. **Nothing calls any of it** |

### Is an owner visual evaluation warranted? **Not yet, and here is the reasoning.**

**Nothing in the production ROM draws any text.** `wtext.s` has no caller: the
production build contains the renderer and the font, and the two conditional
call sites are absent. So the production ROM's **appearance is unchanged** —
the only additions are 297 bytes of unreachable code and 1,008 bytes of CHR
in units 2–3, which nothing selects into a nametable.

**What an owner evaluation would be for**, when it is warranted: judging the
font's legibility at size, the text colour against the background palettes,
and the placement of a real interface. **None of those exists yet.** The
glyphs are the ones the owner has already seen throughout M0's diagnostic
screens.

**Recommendation: defer the owner evaluation to the first stage that puts
text on screen in the production ROM** — a battle interface, M2-D or later.
The `text-screen` screenshot in the authentic Mesen evidence is available now
if the Executive wants a look at the font in the production palette, and
`M2B_PLAYTEST.md` would be premature.

**And the screenshot shows exactly why an evaluation now would be
misleading.** `evidence/m2b-text/world-text-text-screen.png` is the
demonstration ROM's village with six rows of text over it, and the glyphs are
**hard to read** — because **the renderer never writes the attribute table**
(limitation 5), so each 16×16 pixel quadrant takes the palette of the terrain
underneath it and the text changes colour across its own width. That is the
documented behaviour, not a defect: a battle scene will set its own attributes
over a background it controls. **An owner judging legibility from this
screenshot would be judging the village's grass palette, not the font.**

---

## 10. Final qualification — §7

Everything below was executed and its result observed. Evidence is in
`evidence/m2b-text/`.

### The reconciled gate

| | |
|---|---|
| command | `make test-parallel`, four workers |
| **tests expected / executed** | **951 / 951** |
| passed / failed / errored / **skipped** | **951 / 0 / 0 / 0** |
| missing, duplicated, unexpected | **none** — the runner reconciles identifiers as set algebra |
| wall clock | **1,682 s** on the slowest worker |
| verdict | **PASS** |

**+42 tests on M2-A's 909**, and they account exactly: **22**
`test_emulated_text.py`, **10** `HostProductionFont`, **9**
`HostProductionTextRenderer`, **1** in the existing CHR class.

### The independent emulator

| | |
|---|---|
| command | `make mesen-qualify` |
| **items / checks / failed** | **42 / 1,817 / 0** |
| M2-B's new item | **`world-text`**, 16 checks + the screenshot, **authentic** mode, 395 frames, **0 mutating calls** |
| the previous figure | 41 items / 1,801 checks at M1-E |

`world-text`'s nametable half compares against tile indices the Lua script
derives from the documented contract — **not** read from the ROM and **not**
taken from the generated header the renderer compiled against — and its
rendered half reads `emu.getScreenBuffer()`. Both halves are in
`evidence/m2b-text/world-text.txt`; the screenshot is
`world-text-text-screen.png`.

### Determinism

| | |
|---|---|
| `make validate` | **exit 0** — complete second build, artifacts byte for byte identical |
| `make world-validate` | **exit 0** |

### Water-animation timing, re-measured on the M2-B production ROM

§7 requires it because M2-B changes the CHR image and bank 63. The
`measure_water_vblank.py` sweep across the production route and synthetic
states 0, 1 and 9 over 16 phase offsets:

| | [M] |
|---|--:|
| rendering-enabled R0 animation writes | **1,308** |
| **writes outside vertical blank** | **0** |
| writes after a partial NMI drain | **0** |
| **minimum remaining vblank, any workload** | **111 cycles** (state 9, "8 active / 3 rendered, moving") |
| per workload | production route 113, state 0 115, state 1 113, state 9 **111** |

**The 111-cycle cliff is unchanged by M2-B**, which is the result that
matters: the font is 1,008 bytes of CHR in R1's window and 297 bytes of fixed
bank 63, and neither is on the NMI's path. The figure is identical to
M1-E's — the same binding case, a 48-byte queue drain — so the margin an
audio driver will have to fit inside has not moved.

### Negative controls

`tools/run_farcall_controls.sh`, **6 controls, exit 0**, each reported on both
halves. §7's table above carries the results.

### What a gate run is not

Every figure here is **sampled**. M1-D.0's fourth acceptance condition applies:
1,200 instruction-level frames out of 36,232 in the stability runs, 1,308 water
writes, 395 Mesen frames for the text item. No exhaustive worst case is
claimed.

---

## 11. Known limitations — §8

1. **The renderer has no caller in the production ROM.** Like the far-call
   trampoline, the capability is shipped and qualified **on a test-only
   build**. That is deliberate and it is the honest status.
2. **Text over a scrolling world does not persist.** Nametable 0 is the
   exploration ring; the streamer overwrites it. Not authorised to fix in
   M2-B.
3. **One queued update per frame while streaming.** Two exceed the budget
   beside a row crossing.
4. **No lower case, no `_`, no proportional spacing**, and the repertoire is
   ASCII 32–94.
5. **The attribute table is never written**, so text takes the palette of
   whatever is underneath. A scene wanting a particular text colour must set
   attributes itself.
6. **No window framework, menu or dialogue**, per §4.
7. **Nested far calls remain unqualified** — §1.2.
8. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here.
