# M2-E scene overlay — the ACCEPTED release package

> **THIS IS THE HEADQUARTERS-ACCEPTED M2-E RELEASE PACKAGE.** Executive
> validation passed **ten of ten** checks and Headquarters accepted revision
> **`d1ca441ef166f77aa15db3e85d07c6d453e24c21`**; M2-E is **closed**
> (`docs/milestones/M2E_CLOSURE.md`, assignment 021-F).
>
> The ROM in this directory is **byte-identical** to the accepted artifact
> `3a78f482…` and to a clean rebuild of the accepted revision. Only this
> status text changed on acceptance — **the ROM, the manifest and the captures
> were not regenerated**, so the provenance line under "The build" below still
> names the revision the package was *produced* at.
>
> **Nothing has been published remotely.** Publication is reserved for the
> Executive.

**NO COMBAT IS IMPLEMENTED, AND NONE IS MEANT TO BE.** M2-E is a *memory*
milestone. The battle scene is M2-D's, unchanged in behaviour and appearance.

---

## What M2-E actually did, and why it is invisible

M2-E lets the battle scene reuse **288 bytes** of RAM that exploration needs
and a battle does not — the attribute-streaming machinery at `$04A2–$05C1`.
It adds **no new memory at all**: the same bytes carry two names, and which
scene owns them is decided by where control is.

**So when it works, nothing happens.** There is no new feature to look at.
What you are being asked to confirm is an **absence of damage**: that after a
battle, exploration comes back exactly as you left it.

| What to try | What correct looks like |
|---|---|
| Walk somewhere distinctive, enter a battle, leave it | You are on the **same tile**, facing the **same way**, on the same map, with the same scenery |
| Do it near the **right-hand edge** of the big outdoor map | The edge of the world still looks right — no wrong colours in the left-hand strip |
| Leave a battle while **holding a direction** | The player does not lurch or warp; walking resumes normally |
| Enter and leave several battles in a row | Nothing accumulates: no creeping colour errors, no missing characters |
| Press A to talk, then immediately enter a battle | After returning, nothing talks to you by itself |
| Walk around after returning | Scrolling is smooth in all four directions, with no colour seams |

**Known and accepted:** villagers return to their **starting positions** after
a battle, because returning reloads the map. That is existing behaviour from
M1-D.1 and is not an M2-E defect.

---

## The build

| | |
|---|---|
| ROM | `jrpg-engine-demo.nes` |
| **SHA-256** | `3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba` |
| source revision | `802b4407ccf9ca85b09c82a527167f591d1b181f` |
| | (`802b440`, WITH UNCOMMITTED CHANGES) |
| build manifest | `jrpg-engine-demo-manifest.json` |

To rebuild from source:

```
make all          # every target, including the six test fixtures
make world        # the demonstration ROM alone
make validate     # a complete second build, compared byte for byte
```

The ROM is the one `ld65` wrote; nothing post-processes build output.

**It differs from M2-D's accepted `76f9d9fb…` by design**: the scene-return
boundary is production code. M2-D's accepted artifact is preserved untouched
in `release-m2d/`.

---

## Controls

### In exploration

| Input | Effect |
|---|---|
| D-pad | walk |
| **A** | interact with whatever you are facing |
| **B** | cycle the region of an oversized map |
| **SELECT** | cycle the benchmark population |
| **B held + A** | cycle to the next map |
| **B held + SELECT** | toggle the vertical-blank timing band |

### Entering and leaving a battle

| Input | Effect |
|---|---|
| **SELECT held + A** | enter the battle scene (both buttons on the same frame) |
| **START** | leave the battle and return to exploration |

Entry needs you to be **standing still** — it is refused mid-step, on purpose.

### In the battle scene (M2-D, unchanged)

| Input | Effect |
|---|---|
| D-pad | move the cursor |
| A | confirm |
| B | cancel |
| SELECT | change the environment and formation |
| START | leave |

---

## Representative captures

From the authentic Mesen qualification run — the frames the independent
emulator rendered while the overlay item was passing.

| Capture | Note |
|---|---|
| `world-overlay-overlay-explore-after-streaming.png` | |
| `world-overlay-overlay-explore-east-clamp.png` | |
| `world-overlay-overlay-explore-restored-first-frame.png` | |
| `world-overlay-overlay-battle-composed.png` | |
| `world-overlay-overlay-battle-recomposed.png` | |

`overlay-explore-east-clamp.png` and `overlay-explore-restored-first-frame.png`
are the pair that matters: the same scene before a battle and on the **first
visible frame** after it. Their background pixels are bit-identical.

---

## Checksums

`SHA256SUMS.txt` covers every ROM, capture and manifest in this directory.
