# Assignment 009 — transition presentation: the artistic review

**This is the approval gate.** Both candidates are implemented, measured and
qualified under the reference emulator. **Neither is locked in.** The owner
selects one, or asks for refinement.

**How to try them:** the comparison ROM is `build/jrpg-engine-demo.nes` —
there is only one ROM, and **START held + B** toggles the style at any time
during play. Candidate A is the default at boot.

---

## 1. The finding that reframes the choice

**Candidate A is not an instantaneous cut.** It already shows a black screen
for **24–25 frames, about 420 ms** at 60.0988 fps, and that is
*hardware-required loading time*: two nametables, both attribute tables, four
background palettes, the sprite palette, the mirroring register and the entity
table, all written in forced blank.

So the choice is not *nothing* versus *a fade*. It is:

| | |
|---|---|
| **Candidate A** | a bare ~420 ms black flash |
| **Candidate B** | the same ~420 ms black, with a short fade either side of it |

**The black interval is identical in both.** The fade brackets it; it does not
extend it. That is measured, from video, not argued.

---

## 2. Measured, from actual video

`emu.getScreenBuffer()` under pinned Mesen 2.1.1, every connection walked in
both directions by ordinary controller input.

| | **A, abrupt** | **B, fade** |
|---|--:|--:|
| Genuinely black frames | **24–25** | **24–25** |
| Frames, last step → first visible destination frame | **42–43** | **51–54** |
| Added over A | — | **~9–11 frames, ~150–180 ms** |
| Non-black frames while rendering disabled | **0** | **0** |
| Stale source-map frame | **none** | **none** |
| VRAM queue refusals | **0** | **0** |
| Missed frame deadlines | **0** | **0** |

**§3's two distinctions, kept:**

* **PPUMASK shadow versus observed video.** The shadow says 25 blank frames;
  the video says 24–25 genuinely black frames. They agree here, but they are
  different measurements and only the second is what a player sees. The
  Python verification emulator models PPU memory and registers, **not video**,
  so it cannot answer this at all — the figures above are Mesen's.
* **Hardware-required versus deliberate presentation time.** The ~420 ms black
  is the loader. The ~150–180 ms either side of it is the choice.

**No coloured flash.** §3 asked that the PPU's habit of displaying the
addressed palette entry during forced blank be accounted for and verified.
Across twelve transitions in two styles, **zero** non-black frames were
observed while rendering was disabled.

---

## 3. What Candidate B costs to own

| | |
|---|--:|
| RAM | **19 bytes** — 16 staging, `fade_level`, `fade_refused`, `trans_style` |
| ROM | the `fade.s` module and a six-byte ramp table |
| Per-frame cost when **not** transitioning | **zero.** `fade_level` is 0 and `fade_colour` returns on its first branch |
| VRAM per fade frame | **20 bytes** against the 84-byte budget, with the streamer idle |
| New PPU paths | **none** — the existing VRAM queue |
| New OAM DMA paths | **none** |
| Interrupt or PPU ownership changes | **none** |

**The base colours stay in ROM.** `world_palettes` and
`player_sprite_palette` remain the only copy of the authored values; each fade
step recomputes into the staging buffer. This is not a palette shadow.

**Both layers fade**, per §2: the sprite palette is darkened with the
background, so the player does not stay bright while the world goes dark.

**Palette mirroring is respected.** `$3F10` mirrors `$3F00`, so the sprite
write starts at `$3F11` and covers three entries rather than writing the
backdrop a second time from a different base.

**The destination arrives already dark.** `world_load_palettes` and
`ms_load_sprite_palette` apply `fade_level` too, so the forced-blank palette
write — which would otherwise *be* the full-brightness frame §2 forbids —
lands at the intended darkness.

**`$0D` is refused twice**, at build time and at runtime. The architect
confirmed through NESdev's Errata that it can cause video instability; `$0F`
is this project's black and every authored palette already uses it as the
backdrop.

---

## 3a. What the transition system costs when nothing is happening — §15

| | |
|---|--:|
| `trans_check` per call | **146 cycles** |
| Called | **once per completed step**, never mid-step |
| **Averaged per frame, walking** | **9.6 cycles** |
| Against the 4,500-cycle reservation | **0.2%** |
| Against `ent_update_all` (~878/frame) | ~1% |

**Transition detection does not silently consume the future-system
reservation**, which §15 asks be verified rather than assumed. The scan is
linear in the record count and was measured across maps holding one and three
records; a map with sixteen — the format maximum — would cost proportionally
more and still be under 1% of a frame.

Per-frame cost of the *fade* when not transitioning is **zero**: `fade_level`
is 0 and `fade_colour` returns on its first branch.

| New persistent RAM, total | **27 bytes** |
|---|--:|
| transition machinery | `entry_valid`, `entry_mt_x/y`, `entry_dir`, `trans_sup_valid`, `trans_sup_x/y`, `trans_pending`, `trans_was_walk`, `player_arrived` — 10 |
| zero page | `map_trans_ptr` (2), `map_trans_count` (1) — 3 |
| Candidate B | `fade_buf` (16), `fade_level`, `fade_refused`, `trans_style` — 19, of which 16 is staging |

*The three groups overlap in the table above only in that Candidate B's 19 is
listed separately; the linked total is reported in the final handoff after the
style is chosen, since dropping Candidate B would return 19 bytes.*

---

## 4. The screen wipe, refused analytically

§2 asked for feasibility, not implementation. **It is not worth it here, and
the reason is structural rather than a matter of effort.**

| Mechanism | Why not |
|---|---|
| Rewriting nametable rows per frame | 84 bytes/frame against 960 tiles per nametable is ~12 frames *per screen* and collides with the streaming budget |
| A mid-screen PPUMASK change on a scanline | **Needs a timed IRQ.** The MMC3 IRQ is disabled by invariant 7 and the PPU NMI is the only interrupt source in M0. Enabling it is the "material change to rendering architecture" §6 says to stop for |
| Sprite-0 hit polling | A busy-wait for most of a frame, every frame of the wipe, and it cannot blank a region |
| Palette-based masking | Attribute granularity is 16×16 px and all four palettes share entry 0, so it would advance in visible 16-pixel bands |

Candidate B achieves a comparable softening inside the contracts that already
exist.

---

## 5. What is NOT being asked, and what I am not claiming

* **I am not claiming the fade looks good.** Its timing is the architect's
  provisional preference — a six-frame ramp each way, four distinct darkness
  levels — and the owner validates presentation by play test. The ramp table
  is one line of data (`fade_seq`) if the timing wants changing.
* **I am not claiming ~420 ms is a hardware minimum.** §1 of the acceptance
  is explicit that it must not be characterised that way. It is what *this*
  loader currently costs. Whether that warrants work is the owner's call after
  the play test; no loader optimization was attempted.
* **The diagnostic map selector stays abrupt in both styles.** The comparison
  being asked for is about walking through a door, and fading the debug
  selector would muddle it.

---

## 6. The decision in front of the owner

1. **Candidate A** — ship the bare black flash. Nothing more to build.
2. **Candidate B** — ship the fade. ~150–180 ms slower per transition, 19
   bytes of RAM, zero steady-state cost.
3. **Refine B** — change the ramp length or shape. One data table.
4. **Something else** — but not a screen wipe, which §7 leaves unauthorized
   and §4 above argues against on structural grounds.

**Nothing is locked.** The final full qualification gate is deliberately **not
run yet**, per §7 of the acceptance: the artistic selection comes first, and
whichever style is chosen may change what the gate is qualifying.
