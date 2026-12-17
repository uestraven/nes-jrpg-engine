# M2-F.4 — the production baseline, verified

Assignment 024-A. Everything here is **measured against the linked baseline**,
not quoted from a prior report.

---

## 1. Repository reconciliation (§4.1)

| | |
|---|---|
| Working tree | **clean** |
| `main` | `739d4720367582aea22d78f85a81190a595bdd1b` |
| `origin/main` | `739d4720367582aea22d78f85a81190a595bdd1b` — **identical, zero divergence** |
| BPI-001 workstream | `ch001d-celestina-integration`, **26 commits ahead of `main`** |
| Is `main` an ancestor? | **yes** — integration is a fast-forward, with no merge commit to manufacture |
| Existing M2-F.4 work | **none** — no branch, no tag, no feasibility tree |
| `bpi001-complete` | **did not exist**; created by this work package |

Nothing to coordinate with and nothing to overwrite.

## 2. BPI-001 closure (§4.2)

| Obligation | Result |
|---|---|
| Approved production-source identity | `629d98f257e1401310db529420015a0c4b658386` — **confirmed exactly** |
| Approved demonstration ROM | `486b59299423d93da3fcbf9587e9d7bf682e9d162ec5c77620568c54fe1437a0` — **reproduced byte-identically** |
| Reproducible clean build | generated and object trees **deleted and rebuilt**; manifest `working_tree_dirty: false`, build id `629D98F2` |
| PRG identity | `f6fc48249e83f4a86887c05624d9ce888bcf32ef1757f42e16bb6787d37e1845`, 524,288 bytes |
| CHR identity | `5f0df992973e3504fdb6cc76f55e616c3ee9f3ffb5fedb35c5be7e5c54a6ae6e`, 262,144 bytes |
| Release package checksums | **22 of 22 OK** across all three packages — `release-bpi001` 18, `release-bpi001-r1` 2, `release-bpi001-r2` 2 |
| Accepted artwork inputs | overworld **12/12**, battle **15/15** |
| Unauthorized intervening production changes | **none** |

**The absence of intervening production change is measured, not asserted.**
`git diff 629d98f..HEAD -- src/ tools/gen_world_assets.py config/ assets/
game/celestina-demo/resources-ch002c/` is **empty**. The 254 files that
changed after the approved commit are the release package, the committed
evidence and documentation — nothing the ROM is built from. That is why the
clean rebuild reproduces the approved hash from a later commit, and why the
build id still reads `629D98F2`: `gen_build_id` derives it from the last
commit to touch a **ROM input**.

**The full BPI qualification cycle was not repeated**, per §4.2. Its evidence
applies to exactly this artifact, which has been shown byte-identical.

## 3. The new engine baseline (§4.3)

Two configurations, **separately identified**, built from the same tree.

### Candidate baseline 1 — the reusable engine production configuration

| | |
|---|---|
| ROM | `08582d1f0a056c3039033313a3b6fad3fe4d220968ed7b06b2469eecd03de49a` |
| PRG | `f28bc5092fd345b4009f3aa9a947098ed993c1dcaf4cef69e691a3b7f715b38d` |
| CHR | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` |
| build id | `629D98F2`, clean tree |

### Candidate baseline 2 — the approved Celestina game content

| | |
|---|---|
| ROM | `486b59299423d93da3fcbf9587e9d7bf682e9d162ec5c77620568c54fe1437a0` |
| PRG | `f6fc48249e83f4a86887c05624d9ce888bcf32ef1757f42e16bb6787d37e1845` |
| CHR | `5f0df992973e3504fdb6cc76f55e616c3ee9f3ffb5fedb35c5be7e5c54a6ae6e` |
| build id | `629D98F2`, clean tree |

**These are M2-F.4's starting artifacts.** Candidate A and Candidate B of
§11 will be their successors.

### The protected M2-F.3 artifact

`9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adcd5119a1aeb7e65` is
**preserved and verified present** at
`release-m2f3-candidate/jrpg-engine-demo.nes`.

**It does not reproduce from this tree and must not be expected to.** BPI-001
changed the engine by design, so an engine-derived ROM built after it cannot
be byte-identical to one built before it — the same precedent the R4 ROM
established and `ACCEPTED_ARTIFACTS.md` records. Protection means the bytes
are kept and the identity is recorded, not that the build is reproducible.

## 4. Regression baseline (§4.4)

| Qualification | Inherited report | Verified here |
|---|---|---|
| Engine regression | 1,458/1,458 PASS | **1,458 identifiers, 0 duplicates** |
| Independent Mesen items | 24 | 24 |
| Mesen checks | 2,398 | 2,398 |
| Failed Mesen checks | 0 | 0 |
| Artwork verification | 15/15 | **15/15, re-run** |
| Game-content verification | 57/57 | **57 identifiers, 0 duplicates** |

**The identity inventory is the deliverable, not the total.**
`evidence/m2f4-baseline/engine_test_inventory.txt`, SHA-256
`9da1315c39ce6e862b2ad525146597738e2cb1dc0446ce6fdd6eb9e482e54dbf`, holds all
1,458 sorted identifiers: **698 `Host*`, 64 `Tool*`, 696 `Emulated*`**. A
count reconciles just as well while running one test twice and omitting
another, which is why `gate_runner.py` treats the inventory as set algebra.

`evidence/m2f4-baseline/game_content_test_inventory.txt` holds the 57.

**Both were enumerated through unittest's loader, not by parsing verbose
output** — a grep over `-v` lines captured 55 of the 57 silently, which is
precisely the error a total cannot reveal.

## 5. Resource position, reconciled (§9)

Measured from `build/jrpg-engine-demo.map` at the baseline above.

| Resource | §9 reports | **Measured** | Ceiling | Verdict |
|---|---:|---:|---:|---|
| Bank 4 — presentation | 3,128 | **3,128** | 8,192 physical | matches |
| Bank 5 — combat execution | 2,931 | **2,931** | **3,412 authorised** | matches |
| Bank 6 — battle resources | 3,408 | **3,408** | 8,192 physical | matches |
| Bank 63 — world code | 4,282 | **4,282** | — | matches |

**The principal combat-code budget is 481 bytes in Bank 5**, confirmed
against the actual link: `3,412 − 2,931 = 481`.

RAM at the baseline: ZEROPAGE **166**, BSS **694**, OAM 256, PPUQUEUE 256.
M2-F.4 is authorised **zero** additional permanent or zero-page bytes.

### The historical references §9 asks to be reconciled

Both configuration entries carry the chain of figures that produced the
current one. **The current figure is the only one that describes this
baseline; every other figure in those entries is historical and must not be
quoted as current.**

| Bank | Current | Historical figures in the record, and what each was |
|---|---:|---|
| 4 | **3,128** | 2,655 after 022-B.2 relocated data to bank 6; 2,740/2,750/2,773 across 022-E's refinements; **3,122** at BPI-001; **3,158** at BPI-001-R1; 3,128 after R2 returned 30 |
| 63 | **4,282** | **4,295** M2-F.1's tighter ceiling; **4,310** the authorised ceiling at M2-F.3, ratified 83/83 with zero remaining; 4,318 the transient over-ceiling state BPI-001-D corrected by removing the dead `chardef_name` table; 4,282 after it returned 28 |

**Bank 4's M2-F.3 ceiling was 2,865 and is superseded by the approved BPI
allocation of 3,128.** §9 authorises preserving that occupancy and optimising
within it, not growing past it.

**The 28 bytes BPI returned from Bank 63 are protected and are not an
engineering allowance.** Bank 63's authorisation for M2-F.4 is **zero net
growth from 4,282**.

## 6. What this baseline does not establish

* No enemy AI, party damage or combat progression exists yet — that is
  024-B onward.
* The 481-byte Bank 5 budget is a **ceiling**, not an estimate of what the
  implementation needs; 024-B must measure the requirement.
* Physical switchable-bank capacity is not allocation authority: banks 4 and
  6 have thousands of physical bytes free and **no authorisation to use
  them**.
* Historical sampled timing margins — the water-vblank margin among them —
  are not transferable spending allowances. The escalation threshold is 100
  cycles and the last measurement was 109.
