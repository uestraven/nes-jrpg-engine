# Celestina JRPG — the consolidated production ROM

Assignment 025-G, on top of 025-F's two playtest corrections. **This is the
game, and it is the only artifact submitted for playtesting.** Every earlier
release directory is untouched and verifies against its own `SHA256SUMS.txt`.

| | |
|---|---|
| **game ROM** | **`celestina-jrpg.nes`** |
| **SHA-256** | **`4af3c3edd155fb1701b2d751fd16f35e644f325700a1b2483353c39db18dfec1`** |
| engine ROM (internal regression resource) | `b4e9f5687b1a13e71fc0e3e71d203bc2860ee73359813a687533746a7b064278` |
| reproducible | a complete second build is **byte-identical** |
| game regression | **65 / 65** |
| affected engine suites | **151 / 151** (battle, abilities, enemy AI) |
| host tier | **531 / 531** |
| menu queue contention | **0 refusals, 0 caller errors** across 672 frames |
| new RAM / zero-page / overlay / CHR / palette allocation | **none** |

Build it with `game/celestina-demo/build-game.sh`. Controls are unchanged;
`release-celestina-m2f5/README.md` carries the gesture notes and everything
M2-F.5 added, and `release-celestina-025f/README.md` the two corrections this
builds on.

---

## What changed since 025-F

**Ability costs are no longer limited to a single digit.** The suffix is
rendered by the asset compiler now rather than converted at run time, so two
digits fit the same three characters by collapsing the unit:

```
>LUNGE 5HP      a one-digit amount keeps MP / HP
 MEND  3MP
 GUARD          free shows nothing
 WAKEN X1       a limited-use ability shows what is LEFT
```

and an authored cost of 12 would render `12M`. The bound is **99** — three
characters cannot hold a third digit and a unit together — and the compiler
refuses 100 with a message saying so.

**Every authored amount in this build is a single digit, so nothing on screen
changed.** The restriction is gone; the rows look exactly as they did.

**And it cost nothing.** A copy is smaller than the branch-and-convert it
replaced, so bank 4 went *down* 15 bytes to 3,901; the two generated tables
(74 bytes) went to bank 6, which is at 3,805 of a ceiling ratified at M2-F.5.

## What to check

1. **Open MAGIC or SKILL** — every priced ability shows its cost beside its
   name, and a free one shows nothing.
2. **Cast WAKEN** and watch `X1` become `X0`. Zero shows as `0`, not as
   blank: a spent ability says so.
3. **Navigate hard** — up and down the command column, in and out of the
   ability list, through target selection and an action. Nothing that should
   appear is missing: the menu column asks for exactly the frame's whole
   84-byte budget, and the measurement above shows nothing was refused.

## What did not change

No damage calculation, no animation cadence, no balance parameter, no
artwork, no control, and no allocation of any kind. Everything
`release-celestina-m2f5/README.md` lists under "what you will not see"
remains true.

## One item reported rather than actioned

**EN001-B "Thorn Hare" does not exist in this repository.** No asset,
identifier, table entry, assignment reference or commit on any branch
mentions it; both resource trees carry GRUB, CRAWLER, WARDEN and COLOSSUS.
It was not omitted from a stated requirement — it is content that has never
been specified to this engineering stream, and 025-G authorizes no new
development. `docs/milestones/M2F5_CORRECTIVE_025G.md` §5 records the
searches.

---

The full engineering record is `docs/milestones/M2F5_CORRECTIVE_025G.md`.
