# BPI-001 — Battle Presentation and Character Interface, playtest candidate

**ROM:** `BPI-001-celestina-presentation-demo.nes`
**SHA-256:** `f9554283ee66aa0575222ba5dc65195bf587e5d3780396e0b0cac75c8cf89012`
**Source revision:** `b8c47cf` on `ch001d-celestina-integration`
**Built by:** `game/celestina-demo/build-bpi001.sh`, clean tree,
manifest `working_tree_dirty: false`

**CHECK THE HASH BEFORE PLAYING.** `SHA256SUMS.txt` has it. An earlier
candidate, `f29eac16…`, exists in this session's history and a playtest of
it proves nothing about this one.

**NOT ACCEPTED.** Submitted for your judgement. Not merged to `main`, no tag
created, nothing published.

---

## What this ROM is

The CH002-C demonstration on the corrected engine. Celestina walks the
overworld in her approved CH001-D artwork and fights as party slot 0 in her
approved CH002-B artwork. **No artwork changed** — the engine's own encoder
still reproduces both approved CHR images byte for byte, 15 of 15 checks.

The CH002-C resource root built on this engine is **byte-identical to this
ROM**: BPI-001 changed the engine and no authored content, so the two
artifacts differ only in filename.

## What to look at

The full route is `game/celestina-demo/CONTROLS-BPI001.md`. In brief, four
changes and about five minutes:

| | What to do | What you should see |
|---|---|---|
| **D** | Enter a battle — `SELECT` + `A` on the **same frame** | The status panel reads **`CELESTINA`** in full, nine characters, HP `48` MP `12` beside it. All six command labels intact |
| **B** | Watch the party stand still | Two idle poses alternating every 16 frames |
| **C** | Wait for Celestina's turn (her name highlights), choose `ATTACK`, confirm | She **walks** out, the **sword strike** lands at full reach, she holds the follow-through, **walks** back. Previously the strike pose was held rigid across the whole advance and return |
| **C** | Choose `MAGIC`, pick an ability | The same walk out and back with the **casting** pose at the apex |
| **C** | Choose `DEFEND` | She holds the guard **without stepping forward** — preserved from 023-D.1 at your request |
| **A** | Defeat an enemy, then press a direction while targeting | The pointer **skips the defeated enemy**. Before BPI-001 it rested on the corpse and `A` did nothing at all |
| **B** | Defeat the whole formation, about a dozen turns | **All four members take the victory pose and hold it** |

## Three poses you will NOT see

`hurt`, `weak` and `ko` are implemented and correct, and **nothing in this
engine can damage a party member** — an enemy turn is a placeholder that
publishes no action, and there is no friendly-fire path. Measured over
twelve real turns, party HP never changed. Making them appear needs enemy
action selection and resolution, which is new combat mechanics and is
**referred to the combat milestone rather than worked around**.

Their artwork is in `instrumented/` below.

## The two evidence directories are not interchangeable

| | |
|---|---|
| `authentic/` | Frames the emulator rendered from **unmodified gameplay**. Seven frames, from the items that ran on this ROM |
| `instrumented/` | Frames from `review_battle_poses.lua`, which **injects state** to show all ten poses including the three no lifecycle can drive. **Renderer evidence, not gameplay** — it must not be read as implemented combat functionality |

Every capture's `rom_sha256` is recorded by its own run. Twenty-two of the
twenty-four Mesen items carry this ROM's hash; `world-party` and
`world-text` carry their isolated fixture ROMs', which is by design.

## Qualification behind it

| | |
|---|---:|
| Engine gate, `make test-parallel` | **1,452 / 1,452, zero skips**, inventory reconciled |
| Mesen items / checks / failed | 24 / 2,394 / **0** |
| Approved-artwork checks | 15 / 15 |
| Game-content tests | 54 / 54 |
| Negative controls | five, all discriminating |
| New RAM, CHR, sprite palette, OAM | **none** |
| Fixed-bank growth | **none — 28 bytes returned** |

Full record: `docs/milestones/BPI001_REPORT.md`. Evidence:
`game/celestina-demo/evidence-bpi001/`.

## Two things that are expected

**The three other party members are temporary engineering artwork.** Only
slot 0 is Celestina; CH002-C §6 required the others be preserved and they
are, byte for byte.

**`SELECT` alone cycles the diagnostic NPC populations** — inherited
behaviour, a recorded maintenance obligation since M2-E closure. Avoid it
during review.
