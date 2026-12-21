# 026-F-R1 Work Package C — architecture confirmation

Five confirmations, each with the measurement or the assertion that holds it.
Nothing here is a restatement of intent: every claim names the test that fails
if it stops being true.

---

## C.1 Where the reaction evaluation verdict is stored, and why its lifetime is safe

**There are THREE verdicts, at three different scopes, and conflating any two
would be a defect.** They are separate because the resolution order 026 §9
mandates forces them to be.

| Verdict | Storage | Scope | Written | Cleared |
|---|---|---|---|---|
| **The evaluation was claimed for this combatant** | `act_res_done`, a BITMASK, one bit per combatant, `$056C` | per **action** | `reso_claim`, tested and set before anything is qualified | `commit` and `do_retire` |
| **A mark application is pending for the entry in flight** | **bit 7 of `cb_mark_meta[slot]`**, `$052A + slot` | per **entry** | `reso_evaluate`'s `pending` arm (`ora #$80`) | `reso_mark` (`and #$7F`), and R19's KO clear |
| **A reaction occurred in this action** | **`act_react_src`**, `$04A2 + 198` | per **action** | `reso_evaluate`'s reaction arm, with the consumed mark's CREATOR | `do_retire` |

### Why each lifetime is safe

**`act_res_done`** is cleared at both ends of an action — at commitment and at
retirement — so no action can inherit another's claims. One byte covers
`CB_MAX = 8` exactly. **R13 is structural rather than checked**: the bit is
tested and set *before* anything is qualified, so a second entry against the
same target cannot evaluate again whatever the first decided.

**Bit 7 of `cb_mark_meta`** lives only between `reso_evaluate` and `reso_mark`
inside one `do_apply` invocation. **It exists because 026 §9's own ordering
requires it**: the claim and the reaction must run BEFORE the primary HP
mutation — the reaction scales the magnitude and `apply_hp` is what reads it —
and mark application must run AFTER the status rider. The verdict therefore has
to survive `apply_hp`, the `bt_ehit` accumulation and `status_apply`, across
which no register survives and during which `cmb_a` is not the caller's.
`act_res_done` cannot carry it: that bit says "claimed", which is equally true
of a second entry.

The overload composes correctly with the two things that clear the field —
`clear_volatile`'s zeroing at battle entry and R19's KO clear — so **a target
killed by the very entry that claimed the evaluation acquires no mark**, which
is what R19 wants and which falls out of the overload rather than needing a
check of its own.

**`act_react_src`** was allocated by M2-F.1 as "whose mark a reaction consumed"
and was written once to its sentinel and read by nothing until 026-F-R1. It is
**action-scoped, which is exactly why the announcement reads it and not
`AF_REACTION`**: that flag is in `AF_PER_ENTRY`, so the top of every entry
clears it, and a multi-entry action whose first entry reacted would reach the
reading hold with the bit gone. Cleared at **retirement** rather than at
commitment, because the reading hold publishes the announcement *before*
retirement — clearing earlier would delete the thing being announced, and
clearing later would let a stale announcement reach the next action.

* `EmulatedResonanceRules.test_a_multi_entry_reaction_still_announces` is the
  oracle, and `break_reso_announce_per_entry.py` is the control: it restores
  the obvious `AF_REACTION` trigger, which **passes the single-entry oracle
  and fails the multi-entry one**.
* `test_no_stale_announcement_survives_into_the_next_action` holds the other
  end.

---

## C.2 Transient action verdicts do not conflict with the mark's creator or expiration metadata

**They share a byte, which is the whole reason this needs confirming rather
than asserting.** `cb_mark_meta[slot]` is:

```
bits 0-2   the CREATOR's combatant slot        persistent
bits 3-4   the round of application, modulo 4  persistent
bits 5-6   unused
bit  7     mark application pending            TRANSIENT
```

The transient bit is raised with `ora #RESO_PENDING` and consumed with
`and #<~RESO_PENDING`. **Neither touches bits 0-4.** A successful application
replaces the whole byte with a freshly packed value whose bit 7 is clear, so
the pending state cannot outlive the application that raised it.

**The case that matters is a FAILED application**, because that is the one where
the persistent half must survive untouched — R10. If either operation were a
plain store, a failed roll would silently rewrite the creator and the round of a
mark it did not replace, and that mark would then expire at the wrong boundary
or react for the wrong combatant. **Nothing above the roll writes `cb_mark` at
all**, and the metadata is only ever rewritten on success.

`EmulatedResonanceRules.test_a_failed_application_preserves_the_existing_marks_metadata`
is the oracle. It plants a mark of an element the cast is **not** applying — so
a success and a failure differ in the stored TYPE rather than having to be
inferred — and requires the metadata byte-identical when the type is unchanged.

**The expiration metadata is also safe against the round counter's wrap.**
`cb_round` is one byte and `inc` wraps at 256; the age is a MASKED difference,
so modular subtraction is exact in any modulus dividing 256.
`test_the_expiry_age_is_correct_across_the_round_counter_wrap` drives the
`now_parity 0 / stored_parity 3` case, and `break_reso_expiry_wrap.py` removes
the mask and is **discriminating** while the ordinary expiry still passes.

---

## C.3 Elemental affinity and Resonance compatibility remain logically distinct

A mark's TYPE is the applying ability's authored `element`, which is a
deliberate reuse of a field that has existed since 025-C. **It is a reuse, not
a conflation, and two separate facts keep it that way:**

1. **There is no elemental affinity at all.** `damage`'s step 9 — where an
   element multiplier would go — is explicitly absent and has been since
   M2-F.3. So an element currently has exactly one mechanical meaning: which
   sigil a mark shows, and which `react` record matches it.
2. **`bt_abil_react` is authored independently of `bt_abil_elem`.** What an
   ability reacts TO is a separate authored field from what it IS: LUNGE's
   element is `none` and it reacts to **fire**; SPORE's is `none` and it reacts
   to **dark**. A design that derived one from the other would make "reacts to
   fire" mean "is fire", and a future affinity table would then silently also
   be the compatibility table.

`HostResonanceControlReachability.test_elemental_affinity_and_resonance_compatibility_stay_distinct`
asserts both halves, and **it fails the day affinity is implemented** — at
which point it must be replaced by one that keeps the affinity table and the
compatibility table separate, rather than by one that notes an absence.

---

## C.4 Actual consumption of the existing CHR reservation

**Measured by reading the built CHR image, not computed.**

| | |
|---|---|
| Region | the battle sprite reservation, **CHR units 16–19** |
| Size | 4,096 bytes, 256 tile indices |
| Non-empty tiles | **237** |
| Highest occupied index | **244** |
| Bytes occupied through it | **3,920** |
| **Tile indices remaining** | **11** |
| **Bytes remaining** | **176** |

The three Resonance sigils are at indices **242, 243 and 244** — fire, ice and
dark — and all three carry real pixels (16, 14 and 14 non-zero bytes of 16), so
none is an accidentally blank allocation. The eight indices below 244 that are
empty are pre-existing: `gru00` is all-transparent in both artworks and several
pose cells are blank.

**No new CHR was allocated.** The image is the same size as the accepted build's
and the sigils fit inside a reservation that already existed. The remaining 11
indices are room for the other four elements at 16 bytes and one index apiece,
should 026-D-era content author them.

---

## C.5 Compile-time sprite placement and runtime scanline qualification are complete

Both, and they are **independent derivations of one number**.

**Compile time.** `_validate_mark_placement` in the asset compiler derives the
worst per-scanline sprite count over **every formation with every combatant
marked** — a state no authored content reaches, which 026-B had to inject to
observe at all. It refuses three things: a sigil not wholly on screen, a sigil
sharing an 8×8 box with its own combatant's selection cursor, and a per-scanline
count above the hardware's eight. **Proven peak: 5 sprites, on scanline 53,
formation FOUR GRUBS.**

`HostResonanceMarkPlacement` pins that figure rather than bounding it — `<= 8`
is satisfied by a layout that has crept to the hardware's exact limit — and
proves the validator can refuse, by collapsing the party's 28-pixel stagger
onto one y, by putting a party member too high, and by putting a formation
member too low.

**Run time.** `EmulatedResonanceOccupancy` marks all eight combatants and
rasterises the live OAM: **32 sprites, peak 5 per scanline**, agreeing with the
compiler exactly, and it asserts the peak MOVED from the unmarked baseline so it
cannot pass on a build that draws no sigils. `break_reso_invisible_mark.py` is
the control and it is **discriminating** — it withholds the sprite and leaves
every byte of state correct, so both state oracles pass and only the OAM readers
fail.

**And the immediate-removal requirement is structural.** `bt_draw_marks`
rebuilds the whole set from `cb_mark` every frame, so a mark that has gone
cannot leave a sprite behind — the same property that makes a stale command
cursor unrepresentable. `test_an_expired_mark_leaves_the_screen_on_the_next_frame`
clears the state and advances one frame.
