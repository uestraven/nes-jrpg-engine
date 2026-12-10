# M1-E water-animation candidates

Assignment 014 §10. **Four separate deterministic builds, no runtime
selector.** Each was produced by a patch script through
`tools/isolated_build.sh`; candidate B is the committed build.

| candidate | file | frames | period | reproduce with |
|---|---|--:|--:|---|
| Static | `water-static.nes` | — | — | `tools/candidate_water_static.py` |
| A | `water-a.nes` | 2 | 16 | `tools/candidate_water_a.py` |
| **B** | `water-b.nes` | 4 | 16 | the committed build — `make world` |
| C | `water-c.nes` | 4 | 32 | `tools/candidate_water_c.py` |

Hashes are in `SHA256SUMS`. All four verified deterministic by a complete
second build.

**The static build's CHR is byte-identical to pre-M1-E**
(`5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd`). Its full
ROM hash differs because the PRG still carries `water_tick` and `water_init`
as two `rts` stubs and their two call sites, so a true byte-for-byte return to
`e21ebecf…` means reverting the commits rather than building this candidate.

## What to do

Load each in turn and walk the same route: from the village go south to the
overworld, follow the path east **over the river crossing**, then look at the
village pond.

* **Static** — the baseline. Water does not move.
* **A** — two states, about 3.75 changes a second.
* **B** — four states at the same rate; a fuller sway.
* **C** — the same four states at half the rate, about 1.9 a second.

## What to judge

The criterion is artistic, not technical — all four hold every resource
contract.

* Does the water feel alive, or does it pull attention off the characters?
* Is it subtle rippling, or a pattern sliding?
* Does the shoreline still read as a shoreline?
* Is any of them distracting while walking?
* **Is Static preferable?** That is a legitimate answer; the build exists so
  it can be chosen.

Owner evaluation instructions are also in `M1E_REPORT.md` §9.
