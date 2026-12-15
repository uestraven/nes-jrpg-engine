# M2-F.2 — active-turn presentation refinement

> **STATUS: implemented and technically qualified. Submitted for Milestone
> Manager review and Headquarters technical acceptance.** Assignment 022-E.7.
> The revised candidate is **pending technical and Executive acceptance**; no
> Executive playtest has been initiated, no administrative closure performed,
> no publication, no new tag, and no 022-E.6 operation reversed.

| | |
|---|---|
| **revised production-source revision** | **`9b676ceef677ae5cc3882f68fd3fe2f0bbfb0147`** |
| **revised production ROM** | **`a2bb55d30ff5a2fdf7ab83d89e368ee8b8a7a334a6fa4ce6ce559a9f89e5838b`** |
| revised PRG / CHR | `e5ab974b4ea0d71290a5a9fc1752498e8753ad0feb739c7e90ec716d88cc98c1` / `c14cf5ea…` — **CHR unchanged** |
| ROM size | 786,448 bytes |
| candidate package | `release-m2f2-candidate-r3/` |
| **previously accepted artifact** | `943ca552…` — **preserved**, with `release-m2f2/`, `release-m2f2-candidate-r2/` and every earlier package |
| regression gate | **1,432 / 1,432 PASS** |
| independent emulator | **1,181 checks, 0 failures**, authentic |
| **bank 4 recovered** | **33 bytes**; nothing else moved, nothing reallocated |

**The separate Headquarters directive referenced in §1 was not supplied to this
session.** This report follows 022-E.7's own enumeration; its fourteen
deliverables are mapped onto §13's list and the evidence is in
`evidence/m2f2-presentation-refinement/`.

---

## 1. Repository checkpoint (§2)

**022-E.6 Phase B had already executed when this directive arrived, and every
operation is preserved.**

| | |
|---|---|
| local `main` | `0be57e5ffad52dc88ae0befd5e9a1c658915fdb5`, fast-forwarded, **0 merge commits** |
| `m2f1-complete` | tag `4d726790…`, peels to `21c4c711…` |
| `m2f2-complete` | tag `5751ce75…`, peels to `0be57e5f…` |
| remote `main` | `e1b17584…`, unchanged |
| remote milestone branch | `275a771…`, unchanged |
| publication | **none** |

Nothing was reversed, moved or deleted; all remaining 022-E.6 operations are
suspended. Record: `A0_checkpoint.txt`.

---

## 2. Implementation inspection (§4)

The displacement lived in exactly two places.

| element | location | disposition |
|---|---|---|
| the displacement itself | `bt_compose`, six instructions after `cpx bt_actor` | **removed** |
| the predicate gating it | `.proc bt_ready_offset`, whose **only** caller was that block | **deleted** |
| `bt_adv`, the playback advance | the same `cpx bt_actor` arm | **preserved untouched** |
| `bt_party_x` / `bt_party_y` | authored ROM tables | never written, before or after |
| `BT_READY_OFFSET` = 8 | `world.inc` | **retained** — still used by the ally pointer, §3 |
| flags, timers or state used only by the displacement | **none exist** — it was computed from `bt_phase` and `bt_actor`, both of which have other readers | nothing to recover |

**No architectural dependency outside the authorized scope was found**, so no
escalation. The shared positioning infrastructure — `ms_px`, `ms_py`,
`ms_draw_16x24_at`, `bt_adv` — is untouched, and the presentation controller is
not redesigned.

---

## 3. The production modification (§5)

```asm
        cpx bt_actor
        bne no_adv
        sec
        sbc bt_adv              ; the PLAYBACK advance, unchanged
        sta tmp0
-       jsr bt_ready_offset     ; ----+
-       beq no_adv              ;     |
-       lda tmp0                ;     | the automatic ready displacement,
-       sec                     ;     | and the predicate that gated it
-       sbc #BT_READY_OFFSET    ;     |
-       sta tmp0                ; ----+
no_adv:
```

plus the deletion of `.proc bt_ready_offset` in full. **One file,
`src/world/battle.s`.** Exact diff: `B_production_correction.diff`.

**The ally-targeting pointer is deliberately NOT adjusted.** It sits at
`bt_party_x[target] − (8 + BT_READY_OFFSET)`, and that constant was never a
compensation for the displacement: an ally pointer may target any member, and
for a non-acting target it always produced an 8-pixel gap from the sprite's
left edge. Removing the displacement makes that gap **uniform for every
target**, where previously the actor-as-target case was flush. Changing the
constant would be a presentation change nobody asked for, and §4 says prefer
the smallest removal.

Requirements of §5, each satisfied and evidenced in §5 of this report: members
rest at authored positions during command, ability and target selection;
transfers move nobody forward or backward; the name highlight is unchanged;
cancellation consumes no turn and moves nobody; playback keeps its motion and
timing; members are at rest after playback; the diagnostics and the exit are
correct. **No replacement animation, effect, option or state was introduced**,
and the initiative, RNG, scheduler, ownership, lifecycle and completion
semantics are untouched.

---

## 4. Architecture equivalence (§9)

**Six of the seven production modules are byte-identical to the accepted
revision**: `combat_sched.s`, `combat_adapt.s`, `combat.s`, `ram_world.s`,
`world.inc` and `battle_entry.s`. Those files own the Candidate A initiative
arithmetic, tie-breaking, xorshift32 (8, 9, 23), resumable unbiased range
sampling, runtime logical RNG accounting, eligibility, actor ownership,
initiative-order construction, turn and round progression, completion
freshness, input ownership and diagnostic maintenance precedence. They cannot
have changed what they own.

**The claim is stated narrowly.** Source identity establishes that the code is
unchanged, not that runtime behaviour is — a presentation change could in
principle perturb shared state — which is why PR11 is executed separately
rather than inferred from the table.

**The first version of that table was meaningless and is recorded as such**: it
ran `git diff 57c52aa HEAD` while the change was uncommitted, compared two
commits neither of which contained it, and reported `battle.s` as IDENTICAL on
the one tree where `battle.s` was the only changed file. Record:
`F_equivalence.txt`.

---

## 5. The PR01–PR14 qualification matrix (§6)

Execution classes: **E** verification emulator on the revised ROM · **H** host,
the built artifact and its link · **I** independent emulator (Mesen),
authentic controller-driven · **S** exact source comparison.

| ID | requirement | fixture | method | observation | disposition |
|---|---|---|---|---|---|
| PR01 | the active actor rests at its authored position during command selection | `BattleSession`, a full cycle of actors | E — OAM read per occupied slot, leftmost cell compared with the authored column | every occupied member's leftmost cell at its authored column, the actor included; **no** cell at the retired ready position | **PASS** |
| PR02 | inactive members retain their authored positions | same, all four slots each iteration | E | same assertion applied to every slot, not only the actor | **PASS** |
| PR03 | the name highlight is unchanged | `EmulatedBattleActiveCharacter` | E — nametable read of the alternate glyph set | `test_exactly_one_name_is_highlighted_and_it_is_the_actor` unmodified and passing | **PASS** |
| PR04 | a natural transfer introduces no displacement | `advance_to_next_actor()` | E — the previous actor's cell set compared **across** the transfer | the set is unchanged; both the previous and the new actor are at authored columns | **PASS** |
| PR05 | ability and target selection remain visually correct | `world-battle` | I — framebuffer and OAM, every inherited proof retained | submenu glyphs, cursor rows, enemy and ally pointers, counts and orientation all pass | **PASS** |
| PR06 | cancellation preserves ownership and position | `qualify_world_combat.lua` nav block | I — authentic presses | `nav-rng-unchanged` and `nav-turn-retained` pass; the resting-position checks pass in the same frames | **PASS** |
| PR07 | playback animation is unchanged | `measure_sched_frames.py`, `world-battle` | E + I | `bt_adv` untouched in source (**S**); 489 playback iterations, 1 scene call each; `battle-animation-played` passes; `anim-duration` inside its band | **PASS** |
| PR08 | resting positions restored after playback | `world-battle`, post-animation frames | I | `iface-resting-position-<actor>` passes on every post-playback iteration | **PASS** |
| PR09 | successive rounds and repeated actors behave correctly | 2,400-frame emulated run and the Mesen sweep | E + I | 3 scheduled transfers, 4 distinct actors, no slot granted twice in a round | **PASS** |
| PR10 | environment and formation diagnostics remain correct | `world-combat` | I | 4 formations visited, 4 replacements, env preservation strict, all accounting checks pass | **PASS** |
| PR11 | initiative, RNG accounting and scheduler behaviour unchanged | the shipping routines | E + S | `qualify_production_rng.py` **5/5** (12,032 exhaustive pairs), `qualify_production_scheduler.py` **12/12** (65,536 exhaustive pairs); six modules byte-identical | **PASS** |
| PR12 | the complete protected regression inventory passes | `make test-parallel` | H + E | **1,432 / 1,432**, zero failures, errors, skips, missing, duplicated, unexpected and nonterminal; artifacts unchanged | **PASS** |
| PR13 | resource limits and affected execution invariants satisfied | the linked build | H + E | every resource at or under its maximum, 33 bytes recovered; depth 1, stack 23/256, queue 66/84, 0 missed deadlines, water 109 with 0 writes outside vblank | **PASS** |
| PR14 | the revised ROM is reproducible and separately identified | isolated worktree build | H | ROM, PRG **and** CHR reproduced byte-identically; `release-m2f2-candidate-r3/` verified 94/94 | **PASS** |

**14 of 14 PASS.** Artifact for every row: `a2bb55d3…`, production-source
`9b676cee…`. Historical evidence is cited only where it is labelled as such —
the exhaustive RNG and scheduler figures in PR11 were **re-executed** on this
build, not retained.

---

## 6. Regression reconciliation (§7)

**1,432 identities preserved; five replaced; 1,427 untouched; nothing
deleted.**

| # | identity | original requirement | original assertion | authorized change | replacement | preserved obligation | discriminating evidence |
|---:|---|---|---|---|---|---|---|
| 1 | `EmulatedBattleActiveCharacter.test_the_acting_member_stands_forward_and_no_other_does` | the actor stands 8 px forward, exclusively | actor's cells include `assigned − 8`; no other member's do | 022-E.7 §5 | `test_every_member_stands_at_its_authored_position_while_choosing` | exclusivity, inverted: "none forward", still over every occupied slot across a full actor cycle | the control displaces the actor and this fails |
| 2 | `…test_the_ready_position_preserves_the_row_assignment` | the offset applies to both rows, preserving the row order | `front < back`, `front − off < back − off`, `front < back − off` | 022-E.7 §5 | `test_the_row_cue_is_the_authored_columns_alone` | the front row is nearer the enemies and rendered columns are the authored ones | the control moves a rendered column |
| 3 | `…test_the_ready_position_never_writes_the_formation` | the rendered position returns to the assigned column | after a transfer, cells include `assigned`, not `assigned − 8` | 022-E.7 §5 and its "no step forward **or backward**" | `test_a_transfer_moves_nobody` | the authored table is never written (source-level) and the column after a transfer is the authored one; **strengthened**: the cell set is compared *across* the transfer | the control changes the set |
| 4 | `HostBattleActiveCharacter.test_the_ready_offset_is_a_presentation_offset_only` | the offset is applied when composing, not stored | `bt_compose` contains `sbc #BT_READY_OFFSET` and `cpx bt_actor` | 022-E.7 §5 | `test_no_automatic_ready_displacement_remains` **and** `test_the_authored_positions_are_never_written` | the read-only table rule, kept as its own test; **and the playback advance is asserted present**, so the pair cannot pass on a build that animates nothing | the control reinstates `sbc #BT_READY_OFFSET` |
| 5 | `…test_the_ready_offset_is_withdrawn_during_the_animation` | the predicate excludes `BT_PHASE_ANIM` so the offsets cannot compound | `bt_ready_offset` names the three selection phases and not ANIM | 022-E.7 §5 | folded into `test_no_automatic_ready_displacement_remains`: the predicate must **not exist** | compounding is now unrepresentable rather than prevented | the control's displacement is caught by the resting-position checks |

Two Mesen checks were reconciled the same way: `iface-ready-position-<actor>` →
`iface-resting-position-<actor>`, `iface-ready-exclusive-<actor>` →
`iface-none-displaced-<actor>`. The member-cell locator in
`EmulatedBattleCharacterRendering` stopped compensating for a displacement that
no longer happens — it would have looked 8 pixels left of every acting member.

**Gate result:** 1,432 discovered / started / terminal / **passing**; 0
failures, errors, skips, expected failures, unexpected successes, missing,
duplicated, unexpected identities and nonterminal outcomes; all six artifacts
unchanged. Raw: `D_gate.log`.

### 6.1 Two failures in the first gate run, neither caused by this change

Both are preserved rather than smoothed over.

1. **A control driver named the renamed test.** `run_farcall_controls.sh`
   carried `test_the_acting_member_stands_forward_and_no_other_does` as a key
   in two places — exactly the stale-key defect `HostNegativeControlAnchors`
   exists to catch, working as designed. Repointed.
2. **`HostDiagnosticRomUnchanged` sliced the build-id field from the first
   *differing* byte.** The accepted and built identifiers are `9212EF68` and
   `9B676CEE` — **both begin with `9`** — so the slice started one byte inside
   the field and ran one byte past it into the NUL terminator, reporting the
   **accepted M0 artifact** as "not a build identifier". Latent since the test
   was written and triggered by a 1-in-16 hash coincidence. The field is now
   recovered by widening from the differing run while both artifacts hold
   hex-ASCII, with a new assertion that the recovered field actually differs —
   strictly stronger than what it replaced.

---

## 7. Independent emulator and visual evidence (§8)

| item | checks | failures | mode | ROM |
|---|---:|---:|---|---|
| `world-overlay` | 58 | 0 | authentic | `a2bb55d3…` |
| `world-battle` | 189 | 0 | authentic | `a2bb55d3…` |
| `world-combat` | 934 | 0 | authentic | `a2bb55d3…` |
| total | **1,181** | **0** | | |

ROM verified before and after execution: unchanged. **90 framebuffer captures
are attributed to this exact ROM** by the `rom_sha256` each run recorded, with
52 excluded as another build's frames; they cover the initial actor, transfers,
ability selection, enemy and ally targeting, cancellation, playback, the return
to rest, successive rounds, both diagnostics and exploration restoration.

**Action playback is established as unchanged separately from the removal.**
The advance instruction is byte-identical in source; 489 playback iterations
each make exactly one scene call; the pose-change proof and the duration band
both pass; and the per-call cost is identical at this tool's resolution — the
costliest bank-4 presentation call is **332 cycles in both builds**. What
changed is that no offset is applied while *choosing*; the animation's own
motion is untouched.

### 7.1 The discriminating control

`break_prod_ready_displacement.py` restores the displacement.
**DISCRIMINATING on both halves:** `world-battle` fails naming
`iface-resting-position-2` **and** `iface-none-displaced-2`, while
`qualify_production_rng.py` (5/5) and `qualify_production_scheduler.py` (12/12)
pass inside the same mutated worktree.

**It also exposed a weakness in my own assertion, which is why the control was
worth running before claiming anything.** The first form of
`iface-resting-position` asked whether *a* sprite sat at the authored column —
and a 16-pixel-wide member displaced 8 pixels left still has its **right**
column there, so the check passed on a displaced member and only the companion
fired. It now reads the **leftmost** column. Record: `E_control.txt`.

---

## 8. Resources (§10) and timing (§11)

| resource | maximum | measured | recovered |
|---|---:|---:|---:|
| Bank 4 | 2,773 | **2,740** | **33** |
| Bank 5 | 1,562 | 1,562 | 0 |
| Bank 63 world code | 4,305 | 4,305 | 0 |
| Cumulative fixed-bank | 78 | 78 | 0 |
| Zero page | 166 | 166 | 0 |
| BSS | 694 | 694 | 0 |
| Committed RAM | 1,628 | 1,628 | 0 |
| Combat overlay | 235 | 235 | 0 |

The 33 bytes are **12 from the composition block and 21 from the deleted
predicate**. Permanent RAM, zero page, overlay and CHR recovered **zero** —
§10 says that is acceptable, and no declaration was touched. The five
protected fixed-bank bytes, the 13-byte RAM surplus and the 53-byte overlay
surplus are untouched. **Nothing is reallocated.**

**Recovered bank capacity is not a smaller ROM file.** The `.nes` file is
786,448 bytes before and after: the cartridge configuration fixes PRG at
512 KiB, so the 33 bytes become 33 more unused bytes inside bank 4.

Timing, measured on both builds: worst complete frame 29,785 both; costliest
bank-5 invocation 2,975 both; costliest presentation call 332 both; far-call
entries 994 both; nesting depth 1; **0 missed deadlines**; stack 23/256; queue
66/84; mapper transitions identical; water **1,308 writes, 0 outside vertical
blank, binding minimum 109**, with the 100-cycle threshold retained.

**One figure moved and it is not a breach.** *Worst far calls in one video
frame* went 2 → 3, with one frame above that tool's 2-call bound. The totals
are identical — 994 entries, 95 bank-5 invocations, 899 presentation calls, 6
rounds, 393 confirmations — so no call was added; the **distribution** shifted,
and one video frame now carries two logical iterations plus a dispatch. **The
contract is per logical iteration and re-qualifies at exactly one** in all four
classes (`H_scene_calls.txt`). **No recovered cycles are claimed as
authorization for further execution.**

---

## 9. The revised candidate (§12)

| | |
|---|---|
| directory | `release-m2f2-candidate-r3/` — did not previously exist |
| ROM / PRG / CHR | `a2bb55d3…` / `e5ab974b…` / `c14cf5ea…` |
| size | 786,448 bytes |
| clean isolated reproduction | **ROM, PRG and CHR byte-identical** |
| manifest | **94 of 94 verified, 0 mismatches, 0 unlisted**; `PACKAGE.json` and `README.md` both covered |
| captures | 90 attributable |
| status | **pending technical and Executive acceptance** |

The packaging tool now protects `release-m2f2/` and `release-m2f2-candidate-r2/`
as well, so neither can be overwritten. **Checklist item 6 was corrected**: it
asked the Executive to watch for a ready-position transfer, and now asks them
to confirm that **nobody moves**.

---

## 10. Remaining limitations

1. **`BT_READY_OFFSET` survives** as the ally pointer's gap component; the name
   now overstates what it does.
2. **The ally pointer's gap is uniform at 8 px for every target**, where the
   actor-as-target case used to be flush. No change was made there.
3. **The acting member is now identified by ONE cue**, the highlighted name —
   the arrow was removed in 020-E §4.1 and the step forward here.
4. **The 3-call video frame** is a distribution artefact of the per-frame tool,
   not of the contract; re-measure after any change that moves bank 4 code.
5. Everything recorded in `M2F2_CLOSURE.md` §8 still stands, including the
   procedural publication gate and the absence of any combat mechanic.
6. **The previously accepted artifact `943ca552…` keeps its acceptance; this
   revision has none yet.**
