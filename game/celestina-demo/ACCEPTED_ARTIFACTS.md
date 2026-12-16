# Accepted artifact identities

**These are preserved records, not rebuild targets.**

Each ROM below was approved on the bytes named here. Once a later engine
milestone changes the engine, the ROM no longer rebuilds byte-identically --
and that is correct, not a regression. The precedent is this project's own:

> **THE R4 ROM `7294e369…` IS PRESERVED AS THE HISTORICAL REFERENCE AND IS
> DELIBERATELY NO LONGER REPRODUCED.**

What survives an engine change is the *approval*, which attaches to the bytes,
and the *inertness of the game content*, which is asserted by comparing builds
of the **same** engine revision rather than against a frozen digest.

| Artifact | SHA-256 | Approved at | Approval |
|---|---|---|---|
| Engine production ROM, M2-F.3 | `9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adcd5119a1aeb7e65` | tag `m2f3-complete`, commit `22975ce` | Headquarters + Executive playtest |
| CH001-D Celestina overworld demo | `d4f8e40354a23397c4460a8d611b37332b3f0aa1ba461a4762624a8a4a7b2c68` | commit `8da1c22` | Executive playtest, CLOSED |
| CH002-C Celestina battle demo | `efe1110be3b2325405c9a795ed75f9d907a9b8c706e412cbb2016d5fb61c3a05` | commit `65b4b7b` | Executive playtest, CLOSED |

## Why they no longer reproduce

**BPI-001 is engine development.** It corrects a targeting defect, adds
runtime producers for five battle poses, replaces the held attack pose with a
state-driven sequence, and widens the battle status panel's name field. Every
one of those changes the engine ROM, and therefore every ROM built on it.

Reproducing an entry above requires checking out the commit named beside it.

## Approved artwork, which does NOT change

Artwork identities are independent of the engine and must keep matching
exactly:

| Archive | SHA-256 |
|---|---|
| `CH001-C-R3-production.zip` | `38a4da3cca22d325d5112a508f12a28e133b7d0646dea29f159edad8feeb396a` |
| `CH002-B-Celestina-battle-poses-production.zip` | `60540bfcabf6b9ac945b98a7bf0755f6dccc8da5c1972064d28f3e8281d17d2f` |

Those two are rebuild targets and the game tests still assert them byte for
byte, because no engine change may alter approved artwork -- BPI-001 §7
forbids it explicitly.
