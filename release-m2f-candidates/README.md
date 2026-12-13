# M2-F execution architecture — Executive comparison package

> **FOUR ROMs, NOT AN ACCEPTED RELEASE.** Assignment 022-B §12. This package
> exists so the Executive can compare two candidate dispatchers against the
> accepted baseline by playing them. **No acceptance is claimed and none has
> been received.** `release-m2e/` remains the accepted M2-E release package and
> is untouched.

**NO COMBAT IS IMPLEMENTED, AND NONE IS MEANT TO BE.** 022-B authorises the
*execution architecture* only — no damage, initiative, statuses, enemy AI,
Resonance or outcomes. The battle scene is M2-D's, unchanged in behaviour and
appearance. **What is being compared is how it FEELS to drive, not what it
does.**

---

## The four ROMs

| file | what it is |
|---|---|
| `00-accepted-m2e-baseline.nes` | the **accepted** M2-E ROM, byte-identical to `release-m2e/` |
| `01-relocation-only.nes` | 022-B.2 only: 3,365 bytes of battle resources moved out of the battle's code bank. **No dispatcher change.** |
| `02-candidate-a-alternating.nes` | **Candidate A** — the far call alternates every frame between presentation and a synthetic workload |
| `03-candidate-b-state-driven.nes` | **Candidate B** — the far call goes where the work is: presentation every frame while you are choosing, the other bank only during playback |

**Why four and not the three §12 asks for.** `01` isolates the relocation from
the dispatcher. If `01` already felt different from `00`, no dispatcher
comparison would mean anything — so it is included to let you rule that out in
about thirty seconds.

| | SHA-256 |
|---|---|
| `00-accepted-m2e-baseline.nes` | `3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba` |
| `01-relocation-only.nes` | `1da1f31d5496934516a3115e471945391e458d75a2a13fad75634d3e7b0ce947` |
| `02-candidate-a-alternating.nes` | `05ce6324712ede9db030902ca40360e4339e953cf69952714630fd3816b6d503` |
| `03-candidate-b-state-driven.nes` | `1e8b39d829198c73fdf7bc296a68168b54a45382ce949a159a331c74d5bb817e` |

`SHA256SUMS.txt` covers every file here.

---

## What to look for

**The question is responsiveness — and the measurements have since gone
further than they had when this guide was first written.** Candidate A
deliberately gives the battle screen half the frames; Candidate B gives it
every frame while you are choosing.

> **TWO STATEMENTS IN THE FIRST VERSION OF THIS GUIDE ARE NOW SUPERSEDED BY
> MEASUREMENT.**
>
> It said *"the measurements say playback lasts the same wall-clock time on all
> four"*. **That is false for Candidate A.** Measured: the attack animation
> takes **26 frames on the baseline and 58 on Candidate A** — more than twice
> as long — because A advances every scene-side timer at half rate. Candidate B
> is 26 presentation frames plus a bounded 4-frame pause before the animation
> starts.
>
> And it said A costs *"one extra frame of latency"*. Measured more precisely:
> A costs **one extra frame on about half of all presses** — whichever land on
> a frame the battle screen is not running — and, more seriously, **it can drop
> a press entirely** when two different buttons are pressed on consecutive
> frames. Pressing a direction and then A quickly loses the A; pressing A and
> then B loses the B.
>
> **So Candidate A is already recommended against on measured evidence.** This
> package is still worth playing: what the measurements cannot tell us is
> whether Candidate B's 4-frame pause before an animation, or its unchanged
> feel elsewhere, reads as right to you.

Play `00` or `01` first to set your expectation, then `02`, then `03`.

| What to try | What to compare |
|---|---|
| Hold a direction on the command menu | Does the cursor move at the same rate on all four? |
| **Tap** a direction once, quickly | Does the cursor move **every** time, on every ROM? |
| Tap A and B quickly, alternating | Does every press register? Anything feel sticky or dropped? |
| Mash the d-pad fast | Does the cursor keep up, or lag behind your thumb? |
| Enter the ability list, move around, cancel out | Same feel on all four? |
| Choose a target and watch the animation play | Is the playback equally smooth? Does it take the same **time**? |
| Press buttons **during** the animation | Input is deliberately ignored there. Does anything get *remembered* and fire late? |
| Press SELECT to change battlefield and formation | Does the scene rebuild cleanly? Any flicker beyond the baseline's? |
| Enter and leave several battles | Does exploration come back correct every time? |
| Walk around after returning | Scrolling smooth, colours right, no seams? |

**The two things most worth your attention:**

1. **Two buttons in quick succession** — a direction then A, or A then B. This
   is where Candidate A is measurably broken: it remembers *which* buttons you
   pressed but not the *order*, and the battle screen acts on only one of them
   per frame, so one press is discarded. On `02` this should be reproducible by
   hand; on `00`, `01` and `03` it should never happen.
2. **The pause before an attack animation on `03`.** Candidate B spends four
   frames computing before the animation begins — about a fifteenth of a
   second, in a moment that already ignores your input. The measurements say
   the animation itself then runs at exactly the baseline's speed. **If that
   pause is noticeable, that is a finding the measurements cannot make for
   us.**

On `02`, the attack animation taking roughly twice as long is **expected** and
measured; it is not something to hunt for.

**Known and unchanged from the baseline:** villagers return to their starting
positions after a battle; the Resonance indicator is absent; enemies do not
react to anything, because nothing does damage.

---

## Controls

Unchanged from the accepted baseline.

### In exploration

| Input | Effect |
|---|---|
| D-pad | walk |
| **A** | interact with whatever you are facing |
| **B** | cycle the region of an oversized map |
| **SELECT** | cycle the benchmark population |
| **B held + A** | cycle to the next map |
| **SELECT held + A** | **enter the battle scene** (both on the same frame) |

### In the battle scene

| Input | Effect |
|---|---|
| D-pad | move the cursor |
| A | confirm |
| B | cancel |
| SELECT | change the environment and formation |
| **START** | leave the battle — **from the command menu**; cancel back with B first |

Battle entry needs you to be **standing still**; it is refused mid-step, on
purpose.

---

## Rebuilding from source

Branch `m2f-execution`. All four are reproducible: `make validate` performs a
complete second build and compares byte for byte.

```
make world          # 01-relocation-only.nes  -> build/jrpg-engine-demo.nes
make candidate-a    # 02                      -> build/jrpg-candidate-a.nes
make candidate-b    # 03                      -> build/jrpg-candidate-b.nes
```

`00` is the preserved accepted artifact and is copied, never rebuilt.

**The candidates are isolated builds.** Each uses its own generated-resource
directory, object directory and artifact name, so building either **cannot**
overwrite the production ROM — and the production ROM is verified
byte-identical after both candidate builds.
