# Architectural Exception Request — bank-5 ownership of the outcome message line

**Assignment:** 023-C, Final Feasibility Completion
**Scope:** the isolated core-action-resolution feasibility configuration only
**Requested by:** Engineering
**Status:** **APPROVED 2026-12-15.** Headquarters granted bank-5 ownership of
the outcome message line under the G1–G5 guarantees in §3, in preference to the
59 bytes of bank-6 growth that reconciliation option 3 would have required.
Nothing in the feasibility configuration depended on the answer, and the
guarantees are measured rather than asserted — `F10_ownership.txt`.

The deviation is therefore **recorded, not outstanding**: 023-C §17's ownership
map stands for every other responsibility, and the message line is an explicit,
documented exception. **The guarantees are conditions, not observations**: G5
in particular rests on bank 4 and bank 5 never queueing in the same frame
(measured 0), which is a property of this fixture's frame scheduling and must
be re-measured if either side's per-frame write policy changes.

---

## 1. What the deviation is

023-C §17 assigns bank 4 (the battle scene) **selection, target selection,
request publication, playback and completion publication**. The outcome message
line is not in that list, and the F01 presentation work put it in **bank 5**,
beside the resolver that computes the values it reports.

Five procedures and six strings, **209 bytes of BANK05** at `$8A28`–`$8AF8`,
measured from the fixture's debug file:

| symbol | bytes | what it does |
|---|---:|---|
| `cb_outcome_msg` | 86 | chooses the label from `act_kind`, `act_flags` and `cb_flags` |
| `clear_msg_line` | 26 | two 15-tile fills, because `WTEXT_MAX` = 16 bounds a fill too |
| `cb_reject_msg` | 10 | the pre-commit rejection label |
| `put_label` | 15 | positions the cursor and writes the string |
| `put_number` | 25 | the calculated magnitude, right-aligned in four digits |
| `s_hit` … `s_notgt` | 47 | `HIT`, `CRITICAL`, `MISS`, `DEFEATED`, `DEFENDING`, `NO TARGET` |
| **total** | **209** | |

## 2. Why it was not reconciled — the arithmetic, measured

Reconciliation means bank 4 writing the line. Bank 4 can read every value it
would need straight out of RAM (`act_flags`, `act_kind`, `act_target`,
`act_dmg_lo/hi`, `cb_flags`), so there is **no architectural obstacle** — only a
capacity one. From the fixture's map file:

| segment | used | ceiling | free |
|---|---:|---:|---:|
| `BANK04` (battle scene, bank 4) | 2,841 | 2,908 | **67** |
| `BANK05` (resolver, bank 5) | 2,809 | 3,412 | 603 |
| `BTRES` (battle resources, bank 6) | 3,417 | — | growth authorized: **0 bytes** |
| bank 63 (`CODE`+`WORLD2`+`WORLDRO2`, fixed) | 4,246 | — | see note |

**Note on bank 63.** The figures above are measured from this build's map
file; the project ledger records bank 63 at **4,290 of an authorised 4,295
ceiling, 5 spare**, which is a different accounting over a different set of
contributions. **The two must not be mixed in one table**, so the measurement is
given here and the ledger figure is quoted as the ledger's. Either way bank 63
cannot absorb 209 bytes, and this work's growth there is **+5** — production
4,241, fixture 4,246 — exactly D18's allowance.

Four reconciliations were considered and each is refused by a measured number,
not by preference:

1. **Move all 209 bytes to bank 4.** 209 against 67 free. Short by **142**.
2. **Move the emitters to bank 4 and the strings to bank 6.** The emitters
   alone are 162 bytes against 67 free, and bank 6 growth is authorized at
   zero. Refused on both axes.
3. **Reuse bank 4's inherited message machinery.** This is the only reconciliation
   that is close, and it is the one worth stating precisely. Bank 4 already owns
   the line: `bt_message` publishes a message id and `bt_message_write` emits the
   string from a pointer table in **bank 6** (`battle.s:2480` opens `.segment
   "BTRES"`; `bt_m_choose` … `bt_m_toggle` follow it). Adding six outcome
   messages to that table costs **47 bytes of strings plus 12 bytes of pointers
   = 59 bytes of bank 6**, where growth is authorized at zero. Bank 4 would then
   still need the label-selection logic and the numeric field, because
   `bt_message` writes a *string* and the magnitude is a *number*:
   approximately **75 bytes** — `put_number`'s measured 25 plus a selection
   ladder of the same shape as the 86-byte `cb_outcome_msg`'s — against **67**
   free. **This figure is an estimate derived from the existing code's measured
   size, not from a built artifact**, and it is the one number in this request
   that a build could still move. It would have to come in at least 8 bytes
   under its own precedent to fit, and the bank-6 half is refused regardless.
4. **Have bank 4 call bank 5 for the presentation.** Refused on architecture,
   not capacity: bank 4 is itself entered by a far call, so a bank-4 → bank-5
   call is **nesting**, which production code must not do and which has never
   been qualified. This is the one option that would be wrong even with room.

**Bank 5 was chosen because `wtext_*` lives in the FIXED bank**, so bank 5
reaches the text renderer with an ordinary `jsr` — no far call, no nesting, no
bank change — and strings declared in `BANK05` cost bank 4, bank 6 and bank 63
exactly nothing. The deviation buys **zero growth in every constrained bank**.

## 3. Ownership guarantees, each with the measurement behind it

Evidence: `evidence/F10_ownership.txt`, produced by
`023c2-evidence/F10_ownership.py`. Every queued command is decoded from
`ppu_queue` **at NMI entry** — `ppubuf_len` at a frame boundary is always zero
because the flush has happened, and a tool sampling there reports nothing while
verifying nothing — and attributed to the bank mapped in **window A** at the
moment of the call, because bank 4 and bank 5 are both linked at `$8000` and the
caller's address cannot distinguish them.

| guarantee | measured |
|---|---|
| **G1. The deviation touches one nametable row and nothing else.** | Bank 5 issued **4 commands, 25 queue bytes, nametable row 20 only**. **0** attribute bytes, **0** palette bytes, **0** writes to any other nametable, **0** OAM writes. Bank 4's 6 commands and 66 bytes went to rows 23–28, its own command column. |
| **G2. Bank 5 recalculates nothing.** | Every emitted value is read from `act_kind`, `act_flags`, `act_target`, `cb_flags` and `act_dmg_lo/hi`, all written by the pipeline before `ACT_STAGE_READY`. The presentation contains no statistic arithmetic. |
| **G3. No far call, no nesting, no bank change.** | `wtext_*` is in fixed bank 63; the presentation reaches it with `jsr`. `combat_resolve.s` may not name `far_call`, `far_bank` or `far_addr`, and a host test asserts it does not. |
| **G4. Bank 4 keeps every §17 responsibility.** | Selection, target selection, request publication, playback and completion publication are unchanged, and the message work added **0 bytes** to bank 4. |
| **G5. The budget is respected and the two banks never contend for it.** | Peak `ppubuf_len` asked of the handler: **66 of 84** — bank 4's menu column, not the outcome line. Bank 5's largest single command is **8** bytes. Frames queueing from both banks: **0**. `wtext_refused` **0**, `wtext_bad` **0**, `str_overflow` **0**. |

G5 matters beyond capacity: the menu column is 66 bytes and the outcome line up
to 25, which is **91 against an 84-byte budget**, so if the two ever shared a
frame `stream_queue_bytes` would refuse one **whole** and it would simply not
appear. Measured, they do not — but that is an observation about this
fixture's frame scheduling, **not a structural guarantee**, and it is the thing
to re-measure if either side's per-frame write policy changes.

## 4. What is requested

**Authorize bank 5 to own the outcome message line in the feasibility
configuration**, under G1–G5, with the deviation recorded in the living
architecture description rather than silently absorbed.

Alternatively, **authorize 59 bytes of bank-6 growth**, and reconciliation
option 3 becomes available — subject to the bank-4 half fitting in 67 bytes,
which has not been built and which I would not assert without building.

## 5. What is NOT requested

No change to the §17 ownership map for any other responsibility. No bank-4,
bank-6 or bank-63 growth. No new RAM. No far-call nesting. No production
implementation. No authorization for the feasibility configuration to become a
production candidate. If Headquarters prefers reconciliation, the work is
bounded and the numbers above say exactly what it costs.

## 6. One related presentation observation, not part of this request

`bt_m_attack` reads **`ATTACK: NO DMG`**, which was true when nothing resolved
and is now false. Bank 4 publishes it at dispatch and bank 5 overwrites the line
with the outcome a few frames later, so the inherited text is briefly visible.
Correcting that string is bank-6 work and is not proposed here.
