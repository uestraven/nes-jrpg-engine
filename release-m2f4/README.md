# M2-F.4 — enemy AI, authentic party damage and playable combat

Assignment 024, §11's two separately identified reproducible candidates.
**Submitted for 024-E technical acceptance and Executive validation. Not
merged, no tag, nothing published** — 024-F is locked.

**Source revision:** `1a9e423` on `m2f4-enemy-ai`
**Build id:** `ADB4DB99`, both candidates, clean tree
(`working_tree_dirty: false`)

## Candidate A — the reusable engine

The standard engine configuration, containing the **complete functional
enemy AI without requiring any Celestina content**. Nothing in the AI is
conditional on the resource root.

| | |
|---|---|
| ROM | `candidate-A-jrpg-engine-demo.nes` |
| SHA-256 | `014462c84a7bf644e18a9ea84b3de2f230c566ca024b030f8d4e520afc0a7814` |
| PRG | `a9ed3e25d5452b9c839bbfbe4976733cf7a2a98ba5be9fe92c91871867630d68` |
| CHR | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` |

## Candidate B — the playable combat demonstration

The approved Celestina resource configuration: the intended Executive
gameplay experience.

| | |
|---|---|
| ROM | `candidate-B-M2-F4-celestina-combat-demo.nes` |
| SHA-256 | `9637197fa910b74f11a574c16bc8e9b6f235bf1662ecf56fe3467e671617ed15` |
| PRG | `8790cbb993907973192531c80a0533ff198d01af8c429719c18aaf431ba82d70` |
| CHR | `5f0df992973e3504fdb6cc76f55e616c3ee9f3ffb5fedb35c5be7e5c54a6ae6e` |

**CHR is byte-identical to the BPI-001-R2 artifact** — §8's approved
Celestina assets are unchanged, which is PC16.

---

## What is new

**Enemies genuinely fight back.** They take autonomous turns, select legal
actions and targets, and cause actual combat consequences **through the
accepted shared resolver** — the same action lifecycle a player command
uses. An enemy action is literally the same three writes a player command
is; the architectural difference is selection and nothing else.

| Observation | Reachable with the controller alone |
|---|---|
| enemies attacking | **yes** |
| party members losing HP | **yes** |
| successful and missed attacks | **yes** |
| visible hurt reactions | **yes** |
| party members becoming weakened | **yes**, about two minutes |
| genuine knockouts | **yes**, about three to four minutes |
| automatic turn progression | **yes** |
| successive rounds | **yes**, 51 measured |
| final-side exhaustion | **yes**, enemy side |

`CONTROLS.md` carries four reproducible routes, with timings taken from
measurement. **Read its controls table rather than BPI-001's** — the
inherited one lists `B` + `A` for the battle environment and that is the
exploration map selector; the environment is `SELECT`, the formation is
`B` held + `SELECT`, and leaving a battle is `START`. Route 3 only works
with the correct gesture.

## Qualification

| | |
|---|---:|
| Engine regression gate | **1,471 / 1,471, zero skips**, inventory reconciled |
| Independent Mesen qualification | **52 items / 3,555 checks / 0 items failed** |
| Negative controls | **6**, all discriminating, both halves of each |
| Water-vblank margin | **109**, zero rendering-enabled writes outside vblank |

Full record: `docs/milestones/M2F4_QUALIFICATION.md`. Baseline and
architecture: `M2F4_BASELINE.md`, `M2F4_ARCHITECTURE.md`.

**PC06 and PC07 are authentic.** 024-D forbids a diagnostic write from
establishing weak or KO, and none was used: 274 controller presses across
51 rounds drove three of four members to a quarter of their maximum HP and
then to zero.

## Resources

| Bank | Baseline | Now | Change |
|---|---:|---:|---:|
| 4 — presentation | 3,128 | **3,125** | **−3** |
| 5 — combat execution | 2,931 | **3,060** | **+129 of 481 authorised** |
| 6 — battle resources | 3,408 | **3,408** | 0 |
| 63 — world code | 4,282 | **4,269** | **−13** |

**Zero permanent RAM, zero page, CHR and sprite-palette growth.** The
combat overlay's layout and ownership are unchanged — enemy behaviour
reads `cb_ai`, an existing field that had been written three times and
read never since M2-F.1.

**The 13 returned bank-63 bytes are not an allowance.**

## Known limitations

1. **No victory, defeat or battle conclusion**, and the victory pose does
   not appear — §6 C6 and §8 both forbid it here, and BPI-001-R2 removed
   the enemy-liveness trigger.
2. **The dead command menu after the last enemy falls** is a documented
   limitation of the incomplete battle lifecycle, **not a soft-lock**:
   leave with `START`.
3. **No enemy abilities.** Only ATTACK and DEFEND have functional
   resolution; a caster falls back to ATTACK rather than casting something
   that resolves to nothing.
4. **The SUPPORT behaviour class is authored by nothing**, so it is
   unreachable in this content — a resource fact, not a runtime gap.
5. **An enemy action does not name its target in words.** The flinch and
   the falling HP figure are the association. **Submitted to Headquarters
   as a measured requirement** with three options in §7 of the
   qualification report, because naming it needs either a duplicate of the
   name lookup or bank-63 authorisation.
6. **Party HP does not persist out of battle** — the battle works on a
   copy, as it always has.
7. **Party-side exhaustion is instrumented, not authentic.** The roster's
   fourth member has 999 HP and 200 authentic enemy attacks removed 130, so
   a full wipe extrapolates to roughly 200,000 frames. The enemy side is
   authentic.
