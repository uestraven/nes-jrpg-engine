# Assignment 009 — transition presentation: the artistic review

> ## CLOSED — the owner selected Candidate B2
>
> The owner completed hands-on validation of Candidates A and B2 and
> **explicitly selected Candidate B2**, the twelve-frame palette fade. All
> four criteria passed for both candidates: sprite flashes eliminated,
> transition duration appropriate, visual presentation polished, movement
> resumes naturally. Additional observations: none. **The artistic decision
> is final.**
>
> | | |
> |---|---|
> | Approved comparison revision | `2b750ee` |
> | Owner-validated ROM sha256 | `529f0d269ab8f05fc988b1d4d78046f02a3405af0999b76cd40e5d5c52174e88` |
> | Preserved at | `evidence/owner-validation/candidate-b2-slow-fade.nes` |
> | Approved ramp | `1,1,1,1,2,2,2,2,3,3,4,4` — locked, not to be refined, shortened or lengthened |
>
> **This document is now history, not a decision.** It records how the
> presentation was chosen, including two defects that every automated check
> had passed and one candidate that measured correct and proved
> imperceptible. The living description of what the engine actually does is
> `docs/architecture/MAP_TRANSITIONS.md`.
>
> Candidate B — the six-frame fade — is **superseded and removed from the
> runtime**. Its measurements are kept below because they are the evidence
> that a measurably-correct fade can still be invisible, which is the whole
> reason B2 exists.

---

**This was the approval gate.** Three candidates were implemented, measured
and qualified under the reference emulator, and none was locked in until the
owner chose.

---

## 0. What the owner's playtest changed

The first playtest reported: no perceptible difference between A and B, no
recognizable fade, transition duration fine, movement fine, **and sprite
flashes after transitions**. Duration and movement are accepted. Two things
came out of the rest.

### 0a. The sprite flash was real, and every automated check had missed it

**Root cause.** `ppu_render_on` set `oam_dirty` and a comment claimed that
would "push the prepared OAM shadow on frame 1". It did not. The NMI's OAM
DMA is gated on `nmi_ready` *as well as* `oam_dirty`; `ppu_render_off` zeroes
`nmi_ready`; and only `wait_frame` sets it again — which happens a whole frame
**after** rendering resumes. So the first visible frame of every scene load
was drawn from the PPU's internal OAM, still holding the **previous map's**
sprites.

| | |
|---|---|
| Duration | **exactly one frame, 16.6 ms**, per transition |
| What was shown | the player and NPCs at their **source-map** positions over the destination's background |
| Example | village → storeroom displayed sprites at `(176,80)` while the engine had composed `(112,191)` |
| Population could differ too | 12 live OAM entries displayed where 8 were composed |
| Affected | **every transition** — 12 of 12 crossings, both styles, held and released input |

**Why the checks passed.** The Mesen qualification read *real* sprite RAM,
which was right, but it read it at the **frame boundary** — after that frame's
NMI had already run its DMA — and compared it against the screen buffer of the
frame just *rendered*, which was drawn from OAM as it stood *before* that DMA.
It compared one frame's video against the next frame's sprite state, and a
single stale frame fell straight through the gap. My earlier "compose before
the unblank" fix made the *shadow* correct and left this half in place: **a
correct shadow that has not been DMA'd is not on screen.**

**Correction.** `load_scene` now flushes the composed shadow into the PPU's
OAM itself, while still in forced blank, via a new `OAM_DMA_NOW` macro in
`src/oamdma.inc` shared with the NMI handler. A macro rather than a routine so
the vertical blank pays no `jsr`/`rts`; one definition so the two sites cannot
drift. This is not a second OAM path: both expansions move the same shadow
`src/world/metasprite.s` composes and consume the same `oam_dirty` flag.

**The fix is in the production ROM, not in the shared `ppu_render_on`**, and
that placement was forced by a test rather than chosen. Putting it in
`ppu_render_on` worked, but that file is shared with the diagnostic ROM, and
`HostDiagnosticRomUnchanged` caught the result: **4,093 bytes of an accepted
release artifact changed** because six extra instructions shifted the bank.
The defect is production-only, so the flush belongs there. The diagnostic ROM
is byte-identical apart from its build identifier.

**Verification.** `tools/investigate_sprite_flash.py` samples hardware OAM
against the composed shadow at `VBLANK_END` — the instant that determines what
the frame shows, which is the sampling point the old check got wrong.
`EmulatedTransitionSpriteComposition` holds three targeted regression tests.
Against the pre-fix ROM rebuilt in an isolated worktree, **all three fail and
the tool reports 12 stale frames; against the fix, all three pass and it
reports 0.**

### 0b. "No recognizable fade" was also real, and measurable

Candidate B's ramp is six frames, but §2b's brightness measurement shows
**levels 3 and 4 are indistinguishable from the forced blank** — so only about
**four frames, 66 ms**, do any visible work. That is below what a player
registers as a ramp. **Candidate B2** is the diagnostic response: twelve frames
each way, with eight of them in the two levels that are actually visible.

| | visible ramp frames | visible ramp duration |
|---|--:|--:|
| **B** | ~4 | 66 ms |
| **B2** | **10** | **166 ms** |

**How to try them — one ROM per candidate, so there is nothing to infer.**
`make comparison-roms` writes three ROMs whose **filename is the candidate**:

| ROM | boots into | sha256 |
|---|---|---|
| `build/comparison/candidate-a-abrupt.nes` | **A**, abrupt | `d1a05292ed0b4263…` |
| `build/comparison/candidate-b-fade.nes` | **B**, 6-frame fade | `f70f20aff3061b8e…` |
| `build/comparison/candidate-b2-slow-fade.nes` | **B2**, 12-frame fade (diagnostic) | `529f0d269ab8f05f…` |

§3 of the correction asks that the owner not have to infer the selected style
from an effect they cannot distinguish, and the previous single ROM required
exactly that. Each ROM boots hard-wired to its candidate — verified by reading
`trans_style` after boot, not assumed — and `candidate-a-abrupt.nes` is
**byte-identical to the canonical `build/jrpg-engine-demo.nes`**
(`d1a05292ed0b4263…`), so the build-time default changes nothing.

**START held + B** still cycles **A → B → B2 → A** in every build, including
these, if you want to compare without swapping ROMs. (It used to be `eor #$01`,
which flips between two and would have skipped B2 entirely.)

**Real-time clips, if you want them before the play test:**

| | |
|---|---|
| `build/capture/candidate-a-abrupt.mp4` / `.gif` | the same door, abrupt |
| `build/capture/candidate-b-fade.mp4` / `.gif` | the same door, faded |
| `build/capture/candidates-side-by-side.mp4` | A left, B right |

72 frames each — the village's south door, walked onto by controller input in
**authentic** mode, one PNG per frame, assembled at 60.0988 fps with no
interpolation and no dropped frames. Mesen has no video-recording API, so
`tools/make_transition_capture.py` assembles the sequence host-side and
refuses a run with a gap in it, since a gap would make the clip play faster
than the hardware.

These live under `build/`, which is not committed, so to regenerate them:

```sh
python3 -I tools/container/qualify.py --out build/capture \
        --only capture-abrupt --only capture-fade
python3 -I tools/make_transition_capture.py
```

---

## 1. The finding that reframes the choice

**Candidate A is not an instantaneous cut.** It already shows a black screen
for **24–25 genuinely black frames — 26 frames with rendering disabled, about
430 ms** at 60.0988 fps, and that is *loading time*: two nametables, both
attribute tables, four
background palettes, the sprite palette, the mirroring register and the entity
table, all written in forced blank.

So the choice is not *nothing* versus *a fade*. It is:

| | |
|---|---|
| **Candidate A** | a bare ~430 ms black flash |
| **Candidate B** | the same ~430 ms black, with a short fade either side of it |

**The black interval is identical in both — 26 frames, measured separately
for each candidate.** The fade brackets it; it does not extend it. That is
measured, from video and from the rendering state, not argued.

**Two defects were found and fixed before this review, and both had passed
every check that existed at the time.**

1. **`fade_colour` counted its level down in X**, and every caller indexes a
   palette with X or Y — so `fade_apply` had its ROM offset destroyed and
   entries 2 and 3 of every background palette were staged from the wrong
   address. Candidate B's faded palettes were wrong from the first
   implementation until `1519af2`. It still *looked* like a fade, which is why
   the blackness, OAM and deadline checks all passed over it. Palette values
   are now derived independently from the authored data by a test, backed by a
   negative control.
2. **The one-frame stale-OAM sprite flash** — §0a above, the one the owner
   found. Why the suite could not see it is recorded there, because that is
   the more useful half of the finding.

The clips, brightness tables and timings in this document are all from the
corrected build.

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
| Stale source-map frame | ~~none~~ **see below** | ~~none~~ **see below** |
| VRAM queue refusals | **0** | **0** |
| Missed frame deadlines | **0** | **0** |

**The "stale source-map frame: none" row was wrong**, and it is struck through
rather than quietly edited because it is the claim the owner's playtest
overturned. There *was* one stale frame per transition — §0a — and this row
read "none" because the check behind it sampled OAM one DMA too late. The
background was never stale; the sprites were, on every transition. After the
fix the row reads **0 stale frames out of 12 crossings**, measured at the
sampling point that can actually see them.

**§3's two distinctions, kept:**

* **PPUMASK shadow versus observed video.** The shadow says 26 rendering-off
  frames; the video says 24–25 genuinely black frames. They do **not** have
  to agree and the one- or two-frame gap is not an error: the shadow counts
  the frames on which rendering was *configured* off, including the frame it
  was switched on, while the video counts frames actually *presented* as
  black. Only the second is what a player sees. The Python verification
  emulator models PPU memory and registers, **not video**, so it cannot
  answer this at all — the video figures are Mesen's.
* **Hardware-required versus deliberate presentation time.** The ~430 ms
  black is the loader. The time either side of it is the choice.

**No coloured flash.** §3 asked that the PPU's habit of displaying the
addressed palette entry during forced blank be accounted for and verified.
Across twelve transitions in two styles, **zero** non-black frames were
observed while rendering was disabled.

### 2a. The five intervals, measured separately — §4

Conflating these into one "the transition takes N frames" is what the
correction asks to stop. `tools/measure_transition.py`, the village's south
door, the Python verification emulator (register-level, so these are
rendering-state and `fade_level` transitions, not pixels):

| | **A, abrupt** | **B, fade** | **B2, slow** |
|---|--:|--:|--:|
| **Final movement step** — press to trigger | 16 f, 266 ms | 16 f, 266 ms | 16 f, 266 ms |
| **Activation → first visible destination** | **27 f, 449 ms** | **33 f, 549 ms** | **39 f, 649 ms** |
| **Fully black interval** (rendering off) | **26 f, 433 ms** | **26 f, 433 ms** | **26 f, 433 ms** |
| **Activation → palettes fully restored** | 27 f, 449 ms | **39 f, 649 ms** | **51 f, 849 ms** |
| **Control moves the player again** | 16 f | 16 f | 16 f |

**The black interval is 26 frames in all three.** The fade brackets the
loader; it never extends it. B costs 12 frames over A, B2 costs 24.

Reading them:

* **The final movement step is not transition cost.** It is one metatile of
  ordinary walking, `MOVE_STEP_FRAMES`, and it costs the same whether the
  tile is a door or grass. It is listed because it is easy to count into the
  transition when watching.
* **The black interval is identical in both — 26 frames.** The fade does not
  lengthen the loader. This is the figure that the earlier "~420 ms"
  describes; measured against the rendering state it is 433 ms.
* **B's cost is 12 frames, about 200 ms**, split 6 before the blank and 6
  after. That is the whole of the artistic choice.
* **Control resumption adds nothing.** Both report 16 frames, and 16 frames
  *is* one metatile step — a press lands a full step in the normal time. The
  player is not locked out beyond the fade's own duration.

### 2b. The ramp, measured in brightness — and it is uneven

This is the part worth looking at before choosing. `tools/frame_luminance.py`
reads the mean of every R, G and B sample in the captured frames, so the ramp
is a number rather than an impression. An unfaded village frame is 61.5; the
interior is 54.5.

| fade-out frame | 1 | 2 | 3 | 4 | 5 | 6 |
|---|--:|--:|--:|--:|--:|--:|
| level | 1 | 1 | 2 | 3 | 4 | 4 |
| **mean brightness** | **27.5** | **27.5** | **12.7** | **4.5** | **0.0** | **0.0** |

| fade-in frame | 1 | 2 | 3 | 4 | 5 | 6 | done |
|---|--:|--:|--:|--:|--:|--:|--:|
| level | 4 | 4 | 3 | 2 | 1 | 1 | 0 |
| **mean brightness** | **0.0** | **0.0** | **0.5** | **5.0** | **19.0** | **19.0** | **54.5** |

**Two things fall out of that, and neither is a defect:**

1. **The ramp is strongly bottom-weighted.** One level of fade removes more
   than half the brightness (61.5 → 27.5), because subtracting `$10` from a
   palette entry is a large perceptual step on the NES. Levels 3 and 4 are
   visually indistinguishable from the blank, so **two of the six frames each
   way do no visible work** — the effective ramp is about four frames, not six.
2. **The return to full brightness is the largest single step** — 19.0 → 54.5
   in one frame. If anything in the fade reads as a pop rather than a ramp,
   that is where it is.

Both are properties of the `fade_seq` table, which is one line of data.

**The owner's playtest confirmed the consequence**: Candidate B is not
perceptible as a fade. **Candidate B2 is the diagnostic answer** — it keeps
the algorithm, the five levels and the queue path untouched and changes only
the table:

| | ramp table | frames at level 1 (27.5) | at level 2 (12.7) | at near-black (4.5 / 0) |
|---|---|--:|--:|--:|
| **B** | `1,1,2,3,4,4` | 2 | 1 | 3 |
| **B2** | `1,1,1,1,2,2,2,2,3,3,4,4` | **4** | **4** | 4 |

Measured fade-out for B2, same tool: **61.5 → 27.5 ×4 → 12.7 ×4 → 4.5 ×2 →
black**. Ten frames of visible ramp, 166 ms, against B's four and 66 ms.

**B2 is an artistic diagnostic, not a proposed production timing** — §4 of the
correction is explicit, and it costs 24 frames per transition against A.

*The measured interval and the brightness table are taken at different points
and will differ by a frame: `fade_level` reaching 0 is a main-thread write,
and the palette it queues reaches the screen on the following vertical blank.
Full brightness is first **presented** at frame 58 of the capture, one frame
after `fade_level` hits 0.*

---

## 3. What Candidate B costs to own

| | |
|---|--:|
| RAM | **7 bytes** — `fade_buf` (4), `fade_level`, `fade_refused`, `trans_style` |
| ROM | the `fade.s` module and a six-byte ramp table |
| Per-frame cost when **not** transitioning | **zero.** `fade_level` is 0 and `fade_colour` returns on its first branch |
| VRAM per fade frame | **44 bytes** against the 84-byte budget, with the streamer idle |
| New PPU paths | **none** — the existing VRAM queue |
| New OAM DMA paths | **none** |
| Interrupt or PPU ownership changes | **none** |

**Seven bytes, not nineteen, and why this document said nineteen.** The first
implementation staged all sixteen background palette bytes in RAM and queued
them as one command: 19 bytes of RAM, 20 of VRAM budget. That put internal RAM
at 1,539 of 2,048 committed, which breaks M1-D.0's documented promise that at
least a quarter stays unallocated — so the staging was reduced to **one palette
wide** and the loop now runs four times. The trade is 12 bytes of RAM back
against 24 more bytes of the VRAM budget (44 of 84 rather than 21), taken while
the budget is idle and the reservation is not. The 19-byte figure survived in
this document after the code changed; it is corrected here.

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

| New persistent RAM | **bytes** |
|---|--:|
| transition machinery | `entry_valid`, `entry_mt_x/y`, `entry_dir`, `trans_sup_valid`, `trans_sup_x/y`, `trans_pending`, `trans_was_walk`, `player_arrived` — **10** |
| zero page | `map_trans_ptr` (2), `map_trans_count` (1) — **3** |
| Candidate B | `fade_buf` (4), `fade_level`, `fade_refused`, `trans_style` — **7** |
| Candidate B2 | **0** — a second ramp table in ROM, no new RAM |
| The sprite-flash fix | **0** — a macro in the existing unblank path |
| **total added by assignment 009** | **20** |

### Linked RAM, from the build's own linker map

§4 asks for allocation **as linked** rather than hand-summed, and the reason is
immediate: the 19-byte figure above was a hand-sum that outlived the code.
These come from `ld65`'s map file via `tools/measure_transition.py`:

| segment | bytes |
|---|--:|
| `ZEROPAGE` | 161 |
| `OAM` | 256 |
| `PPUQUEUE` | 256 |
| `BSS` | 598 |
| stack page | 256 |
| **committed** | **1,527 of 2,048** |
| **unallocated** | **521 — 25.4%** |

**The M1-D.0 reservation holds**, with 521 bytes free against the 512 the
quarter-of-RAM promise requires. That margin is 9 bytes, which is why the
16-byte staging buffer had to go: it would have left 509.

**Choosing Candidate A returns 7 of these bytes**, not 19 — so the choice
between the candidates is no longer a meaningful RAM decision. It is an
artistic one, costing about 200 ms per transition and 44 bytes of an idle VRAM
budget. The final linked total is restated in the handoff once a style is
chosen.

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
  levels — and the owner validates presentation by play test. §2b measures
  what that ramp actually does to screen brightness, and the answer is that it
  is uneven; the table is one line of data (`fade_seq`) if the shape wants
  changing.
* **I am not claiming ~430 ms is a hardware minimum.** §1 of the acceptance
  is explicit that it must not be characterised that way. It is what *this*
  loader currently costs. Whether that warrants work is the owner's call after
  the play test; no loader optimization was attempted.
* **The clips are evidence of timing, not a substitute for the play test.**
  They are authentic-mode frames at the true frame rate, so the durations in
  them are real — but they show one door, with the two-NPC population, and a
  video file on a desktop is not a CRT. The ROM is the artifact to judge from.
  The clips predate Candidate B2 and the sprite-flash fix; §5 of the playtest
  correction says no further video exports are required, so they were not
  regenerated. **Judge from the three ROMs, not the clips.**
* **B2's twelve frames are a diagnostic, not a proposal.** §4 is explicit. If
  a fade is wanted, its production length is a separate decision and a
  one-line table.
* **I am not claiming the sprite flash was the only thing the owner saw.** It
  is the one I could reproduce, root-cause and fix, and it matches the
  description. If something still flashes in the three ROMs above, that is new
  information and worth reporting.
* **The diagnostic map selector stays abrupt in both styles.** The comparison
  being asked for is about walking through a door, and fading the debug
  selector would muddle it.

---

## 6. The decision in front of the owner

1. **Candidate A** — ship the bare black flash. Nothing more to build, and it
   returns 7 bytes of RAM. The owner found its duration acceptable, and after
   the sprite-flash fix it is a clean cut.
2. **Candidate B** — ship the 6-frame fade. **~200 ms** slower per transition,
   7 bytes of RAM, zero steady-state cost — but the playtest says it is **not
   perceptible**, so this buys 200 ms for an effect the owner cannot see. I do
   not recommend it.
3. **Candidate B2** — ship the 12-frame fade, or a timing between B and B2.
   **~400 ms** slower per transition, same 7 bytes, same zero steady-state
   cost, and a ramp that is actually visible (166 ms against 66). **If a fade
   is wanted at all, this is the one to judge it by.** Its exact length is a
   one-line table.
4. **Something else** — but not a screen wipe, which §7 leaves unauthorized
   and §4 above argues against on structural grounds.

**My reading, offered not assumed:** the real choice is now between **A** and
**B2**. B is dominated — it costs duration and delivers nothing the owner can
perceive. Whether B2's 400 ms is worth a visible softening is exactly the
judgement the play test exists to make, and it is yours.

**Nothing is locked.** The final full qualification gate is deliberately **not
run yet**, per §7 of the acceptance: the artistic selection comes first, and
whichever style is chosen may change what the gate is qualifying.
