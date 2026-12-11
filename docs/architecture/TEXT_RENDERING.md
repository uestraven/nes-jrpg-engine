# Production text rendering

**The living description of `src/world/wtext.s` and the production font.**
Published for assignment 018 §4 and §8.

Minimal and reusable: positioned strings, decimal numbers, region clearing,
forced-blank and queued rendering. **No dialogue interpreter, proportional
font, animated text, window framework or menu system** — §4 forbids all five
and none exists.

---

## 1. The interface

```
wtext_cursor   A = column 0..31, X = row 0..29.   Sets the cursor.
wtext_write    ptr = NUL-terminated ASCII.        Draws at the cursor.
wtext_dec8     A = value.                         Three digits at the cursor.
wtext_dec16    tmp4/tmp5 = value.                 Five digits at the cursor.
wtext_clear    Y = count.                         Blank glyphs at the cursor.
```

Every emitter returns **carry clear on success, carry set on refusal**, and
every refusal is counted:

| Counter | Cause | What a caller should do |
|---|---|---|
| `wtext_refused` | the queue would have exceeded `Q_BUDGET_WORLD` | **retry next frame** — ordinary back pressure |
| `wtext_bad` | the request was out of range | **fix the caller** — it is a programming error |

Both saturate at 255, for the reason `str_overflow` saturates: a count that
wraps to zero reads as "no failures".

**Two counters rather than one, deliberately.** Queue pressure and a caller
bug need different responses, and a single counter would make them
indistinguishable in exactly the situation where the distinction matters.

Scratch: `tmp0`/`tmp1` the cursor, `tmp2` queue flags, `tmp3` length,
`tmp4`/`tmp5` the numeric value, `tmp6`, `cnt0`/`cnt1`, `ptr`. Main thread
only, and callers own them — the same contract `text.s` has.

**`cnt0` holds the cursor's row and `cnt1` the digit count.** A first version
used `cnt0` for both, so every numeric write was range-checked against a row
number of 3 or 5.

---

## 2. Why this is not `src/runtime/text.s` — §4's investigation

§4 asks for `text.s` to be reused where practical and for its buffer,
formatting, scratch and queue interfaces to be investigated **before** new
code is written. The investigation:

| `text.s` has | Production needs | Compatible? |
|---|---|---|
| tile index = `ascii - 32`, base 0 | base **128** | no — a base is needed |
| `text_buf`, **36 bytes** in the diagnostic RAM module | a bounded buffer in production RAM | no — different module |
| `queue_write_bytes` directly | **`stream_queue_bytes`**, which enforces `Q_BUDGET_WORLD` | **no — this is the substantive one** |
| `text_emit` tail-calls the queue and **discards the carry** | the refusal returned to the caller | **no** |
| nametable 0 only, no range validation | refuse writes outside the tile region | no |
| `tmp0`-`tmp5`, `cnt0`/`cnt1`, `ptr` | the same | **yes** |
| repeated subtraction over a `pow10` table | the same | **yes** |

**Three incompatibilities, and only the first is cosmetic.** Linking `text.s`
into the production ROM would put an unbudgeted VRAM writer beside a budgeted
one, and would silently drop text when the queue filled — which is exactly
what §4 forbids.

### What is reused

* **the font artwork, unchanged.** `gen_world_assets.py` imports
  `assets/diagnostics/font5x7.py` — the diagnostic ROM's own module — rather
  than copying the glyphs, so there is one set of shapes and the two ROMs
  cannot drift apart. §3 asks for the diagnostic encoding to be *preserved*,
  and reading the same source is the strongest form of that;
* **the decimal algorithm**: repeated subtraction over a power-of-ten table,
  which is the right approach on a 6502 and did not need reinventing;
* **the cursor arithmetic**: row × 32 by five shifts with the carry folded
  into the high byte.

### What was not touched

**`src/runtime/text.s` is unmodified.** §7 requires the diagnostic
text-rendering behaviour preserved, and the diagnostic ROM's contract is a
frozen accepted artifact. `HostProductionTextRenderer` asserts the file has
not changed since the M2-A baseline.

---

## 3. The font

| | |
|---|---|
| artwork | the diagnostic 5×7 font, **unchanged** |
| repertoire | **ASCII 32–94 inclusive, 63 glyphs** — space, digits, upper case and the punctuation between them |
| tile indices | **128–190** |
| CHR | **units 2–3**, PPU `$0800-$0FFF` — **MMC3 R1's window** |
| bytes | 1,008 of unit 2's 1,024; unit 3 is unused |
| **unsupported characters** | **render as a space**, and the string keeps its length |

**The tile index of a character is `128 + (ascii − 32)`.** The diagnostic
ROM's own renderer uses `ascii − 32` with no base; both draw the same glyphs
at different indices.

**No lower case and no `_`.** ASCII 95 has no glyph in this font or the
diagnostic one — tile 63 of CHR unit 0 is the bank signature there.

**An unsupported character is substituted, not dropped.** Dropping it would
shift everything after it and the caller would get a shorter string than it
asked for; a visible space is the lesser surprise.

### Why the placement makes the font stable under animated water

**Structurally, not by inspection.** `build_chr` copies only the **2 KiB R0
window — units 0–1 —** into each water animation bank. The font is in units
2–3, so it is not part of any animation bank, and **R1 never changes**:
`qualify_world_stress.lua` asserts R1–R7 never drift.

So the glyphs are identical under banks 0, 8, 10 and 12 by construction.
`HostProductionFont` asserts the structural argument on the bytes and the
Mesen item `world-text` observes it in **actual rendered video** on all four
banks.

**If the font ever moved into units 0–1 that stability would vanish** — and
the host test fails if it does.

---

## 4. The queue contract

| | |
|---|--:|
| budget | **`Q_BUDGET_WORLD` = 84 bytes per frame** |
| a queued byte run costs | **its payload + 4** — the header |
| a queued fill costs | **5**, whatever the count |
| so a 16-character write costs | **20** |
| the streamer's worst frame | **48** (a row crossing) |
| **48 + 20** | **68 of 84 — one text update coexists with it** |
| 48 + 40 | **88 — two do not** |

**Payload + 4, not + 5.** The terminator byte is written *past*
`ppubuf_len` and is overwritten by the next command, so it is never charged;
`stream_queue_bytes` agrees, testing `ppubuf_len + payload + Q_CMD_HEADER`
with `Q_CMD_HEADER` = 4. Measured: a 16-character write advances `ppubuf_len`
by exactly 20. **Every comment in M2-B first said "plus five" and was
corrected against the measurement.**

**`WTEXT_MAX` is 16 because that arithmetic chose it**, not because sixteen
characters is a satisfying number. In a scene that does not stream — a battle
— the whole 84 is available and **four** updates fit.

**Nothing is silently truncated or discarded.** A string longer than
`WTEXT_MAX` is **refused**, not shortened: a caller that asked for 20
characters and got 16 has been given something it did not ask for.

---

## 5. What is refused, and why refused rather than clamped

`wtext_check` refuses, and counts in `wtext_bad`, when:

| Condition | Why it matters |
|---|---|
| length is 0 or > `WTEXT_MAX` | a caller bug either way |
| row > 29 | row 30 is the **attribute table** at `$23C0`; a write there changes the palettes of a whole screen band |
| column + length > 32 | it would **wrap into the next row** and corrupt the line below the one the caller asked for |

**Refused, not clamped.** A clamped write silently gives the caller less than
it asked for; a wrapped one silently damages something else. Both are the
failure mode §4 exists to prevent.

`EmulatedProductionTextLimits` has a **control for these**: column 24 plus 8
is exactly 32 and row 29 is the last tile row, and both must be *accepted*.
Without it an off-by-one in the bounds would make the refusal tests pass for
the wrong reason.

---

## 6. Known limitations

1. **Text is drawn to nametable 0, which the exploration streamer owns.**
   `stream_column` and `stream_row` overwrite `$2000-$23BF` while the world
   scrolls, so **text over a scrolling world does not persist.** That is not
   a defect in the renderer: a battle scene does not stream, and M2-B is not
   authorised to provide scrolling-world text. The demonstration runs on the
   village, which is 16×15 and cannot scroll.
2. **One queued update per frame while streaming.** Two exceed the budget
   beside a row crossing. In a non-streaming scene, four fit.
3. **No lower case, no `_`, no proportional spacing.** The repertoire is
   ASCII 32–94 and §4 forbids a proportional font.
4. **The attribute table is never written**, so text takes the palette of
   whatever is already underneath it. A battle scene that wants a particular
   text colour must set the attributes itself. **This is visible, not
   theoretical:** in `evidence/m2b-text/world-text-text-screen.png` the
   demonstration text runs across several attribute quadrants of the village's
   terrain and changes colour within a single word. **Do not read that
   screenshot as a judgement of the font** — it is a judgement of the grass
   underneath it.
5. **No window framework, no menu, no dialogue.** Forbidden by §4 and absent.
6. **The renderer has no caller in the production ROM.** Like the far-call
   trampoline, it is shipped and unused until a scene calls it. The
   capability is qualified on a test-only build.
7. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here.

---

## 7. Measured cost

`tools/measure_wtext.py`, instruction level, 240 frames.
Evidence: `evidence/m2b-text/wtext_cost.txt`.

| Emitter | Cycles | Queue bytes |
|---|--:|--:|
| `wtext_write`, 16 characters | **1,220** | 20 |
| `wtext_write`, 15 characters | 1,179 | 19 |
| `wtext_write`, 8 characters | 773 | 12 |
| `wtext_write`, 6 characters | 661 | 10 |
| `wtext_dec16`, 5 digits | 705 | 9 |
| `wtext_dec8`, 3 digits | 548 | 7 |
| **`wtext_clear`, 8 tiles** | **293** | **5** |

| | |
|---|--:|
| stack, the renderer's own depth | **4 bytes** |
| peak `ppubuf_len` in any frame | **20 of 84** |
| NMI duration on a frame carrying a text update | median **1,443**, max 1,604 cycles |
| refusals in the demonstration | **0** |

**Clearing is the cheapest operation in both dimensions** — a fill is 5 queue
bytes whatever the count and needs no character conversion. A caller that
wants to blank a field should clear it rather than write spaces.

**About 41 cycles per character** plus roughly 400 fixed, which is the
conversion loop plus the queue command.

---

## 8. Resource cost

| | | |
|---|--:|---|
| fixed-bank code, bank 63 | **287 bytes** | `wtext.o`'s `WORLD2` |
| its `pow10` table | **10 bytes** | `WORLDRO2` |
| **persistent RAM** | **18 bytes** | `wtext_buf` 16, `wtext_refused` 1, `wtext_bad` 1 |
| zero page | **0** | deliberately: `jmp (abs)` needs none and zero page is scarcer |
| CHR | **1,008 bytes** | of unit 2's 1,024, in previously-zero space |

**§5 warns against assuming the diagnostic renderer's 326-byte footprint is
the complete production integration cost, and it is not.** The production
integration is **297 bytes of code and table, 18 bytes of RAM and 1,008 bytes
of CHR** — and the RAM is the part that matters, because it comes out of the
gameplay reservation. `M2B_REPORT.md` §4 carries the ledger.
