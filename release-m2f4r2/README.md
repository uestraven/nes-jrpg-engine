# release-m2f4r2 — 024-E-R2 candidate package

The combat presentation, turn-ownership and visual-feedback correction.
**Nothing here is merged, tagged or published.**

| file | what it is |
|---|---|
| `candidate-B-M2-F4R2-celestina-combat-demo.nes` | **the candidate to play** — the Celestina resource root on this revision's engine |
| `candidate-B-manifest.json` | its build manifest |
| `candidate-A-jrpg-engine-demo.nes` | the engine's own demonstration build, same engine, engine resource root |
| `candidate-A-manifest.json` | its build manifest |
| `SHA256SUMS.txt` | both identities |
| `REVALIDATION.md` | **what the Executive should look for**, observation by observation |

## Reproducing

```sh
make world                                  # candidate A
sh game/celestina-demo/build-m2f4-r2.sh     # candidate B
```

Both build from the same tree at this revision. The only difference between
them is the resource root — every work package in this revision changed `src/`
or the asset compiler and none changed authored content — so a difference in
behaviour between the two would itself be a finding.

## What changed, in one line each

| | |
|---|---|
| A1 | the command prompt is published only when a party actor owns an interactive turn, and the line is cleared otherwise |
| A2 | the name highlight follows the scheduler's ownership verdict; `bt_actor` now means "which name is highlighted" and nothing else |
| C1 | a struck party member's sprites are withheld for alternate pairs of frames, so an impact reads as a flicker |
| B | the acting enemy's own composited tiles blink three times during its attack, and no other enemy moves |
| C2 | the struck enemy's tiles leave the screen once for twelve frames — a different rhythm from the attack |
| D | the weak pose's runtime passes six of six; its **artwork** is returned to the artwork workstream |
| E | the critical-hit formula and eligibility are verified; the production probability is **not** raised |

`docs/milestones/M2F4R2_CORRECTION.md` is the report, including the three
defects this revision's own measurements found and corrected, and the bank-4
overage that needs ratification.
