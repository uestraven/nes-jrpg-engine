# Celestina — BPI-002 presentation preview

**This is the Celestina game ROM, which is the primary production target and
the sole Executive playtesting target.** The placeholder engine demonstration
is an internal engineering and regression resource and is not in this package.

| | |
|---|---|
| ROM | `celestina-jrpg.nes` |
| Manifest | `celestina-jrpg-manifest.json` |
| Built by | `game/celestina-demo/build-game.sh` |

The SHA-256 of every file is in `SHA256SUMS.txt`. Verify with
`sha256sum -c SHA256SUMS.txt` from inside this directory.

---

## What is new, and what to look at

Every action now draws an **effect** over the thing it happens to, and the
effect differs by what kind of action it is and what element it carries.
Nothing about damage, accuracy, costs, turn order, status chances or Resonance
has changed — this build changes only what you see.

### 1. Attacks and skills draw a slash

An ordinary **ATTACK** draws a bright orange chevron across the creature it
hits: two mirrored halves of one stroke, which appear, strike and break up over
the attack's own 48 frames. A multi-hit **SKILL** (FLURRY) draws three of them
stepping diagonally down the creature instead of one.

The slash is deliberately the same colour whatever is being hit — a sword swing
has no element and should not look as though it has one.

### 2. Spells bloom, and the colour is the element

A spell draws an expanding diamond burst: a filled core, a hollow ring, then a
thin dispersing arc. **The colour is the spell's element** —

| element | colour |
|---|---|
| fire (FLAME, BLAZE) | red |
| ice (FROST) | blue |
| dark (DRAIN) | olive |
| no element (heals, revivals, and every physical skill) | green |

A **group** spell's burst is wider and more diffuse than a single target's, so
the two read differently without any extra artwork. A **heal** rises from the
member's own position in green rather than bursting over it.

### 3. A Resonance reaction looks like a different event

When an attack consumes a Resonance mark, the effect it draws is **not** the
ordinary burst: four chevrons travel inward from the corners and meet on the
creature in a bright flash, in the colour of the mark that was consumed. Taken
with the `RESONANCE` line on the message row, a reaction should now be
unmistakable.

**This is the hardest thing to see in the build, so here is how to reach it.**
Choose **THE WARDEN** — `B` held + `SELECT` cycles the formation in battle, and
FOUR HARES cannot demonstrate Resonance because a hare dies to the hit that
would mark it. Then:

* **the ice line** — **SABLE** casts **FROST** (which applies an ice mark),
  then **WREN** uses **FLURRY** on the same creature. A *different* character
  must carry the follow-up; the same one cannot react to its own mark.
* **the fire line** — **SABLE** or **WREN** casts **FLAME**, then
  **CELESTINA** or **BRIAR** uses **LUNGE** on the same creature.

FLURRY and LUNGE are physical, so the *follow-up* draws a slash rather than a
burst — until it consumes the mark, at which point it draws the converging
reaction instead. That substitution is the thing to watch for.

### 4. The Resonance marks are redrawn

The three sigils were all the same orange and could only be told apart by
their shape. They are now **coloured by element as well** — fire red, ice blue,
dark olive — and their silhouettes were sharpened so each still reads if you
cannot see the colour:

* **fire** — a teardrop flame
* **ice** — a six-point star
* **dark** — an open crescent, which is the one of the three with a hole in it.
  The filled diamond it replaces read as a gem rather than as a mark.

### 5. A finished battle sits still

A concluded battle now schedules nothing at all while its victory line is being
read. This is a safeguard rather than something to look at: if anything ever
moved or advanced after `VICTORY` appeared, it should not any more.

---

## Everything from the previous builds is still in

The 24-frame reading interval before a defeated creature dissolves, the
32-frame row-interleaved dissolve, victory waiting for **A**, the targeting
pointer skipping defeated creatures, the damage reaction on every struck
creature, the filtered MAGIC and SKILL menus, the context-sensitive command
column and the per-ability cost suffix are all unchanged.

---

## What is NOT in this build, and is not a defect

* **Elemental effects differ by colour, layout and motion — not by separate
  artwork.** Three shapes serve all ten presentation families. Distinct
  per-element *shapes* would need sprite capacity that does not exist without
  displacing approved character artwork; that caveat was stated when the
  resource request was approved.
* **The slash is orange and so are the creatures, and there is no brighter
  option.** All four sprite palettes are `0F <body> 27 0F`: entry 2 is `$27` in
  every one and entry 3 is black in every one, so an effect that must look the
  same whatever element it carries — which a sword swing must — can only be
  that orange over black. Against MEADOW's grass it reads clearly; against the
  Thorn Hare's own yellow body it is more modest, and the black edge around the
  stroke is what makes it findable at all. **Say if it is too quiet.** The only
  levers left are a bigger slash or spending a palette on physical strikes,
  and both are decisions rather than fixes.
* **An effect is centred on a 32-pixel creature and sits left of centre on a
  larger one.** The position the engine has available is the Resonance sigil's
  anchor, and a single offset cannot centre on every creature size. If this
  reads badly on THE WARDEN or the COLOSSUS, say so — it is a known compromise
  rather than an oversight.
* **ITEM draws nothing**, because no item mechanic exists.
* No sound, no victory fanfare, no screen shake and no palette flashes.

---

## Captures

The `fx-attack-step-*.png` frames in this package are **the frames the
emulator actually rendered** while the automated presentation check was
passing, on the ROM whose hash is in `SHA256SUMS.txt` — not mock-ups. Each is
one step of an ordinary attack's slash; `fx-attack-absent.png` is the same
region with the effect gone, which is the comparison the check makes.

**Two items' captures are deliberately absent.** `world-party` and `world-text`
run on their own isolated FIXTURE ROMs rather than on the game, so their frames
belong to a different artifact and the packager excludes them by the ROM hash
each run recorded — it reports the number excluded rather than hiding it.
