# CH001 Celestina — asset provenance

## Approved artwork

| Field | Value |
|---|---|
| Asset | CH001 — Celestina |
| Revision | CH001-C Revision 3 |
| Archive | `CH001-C-R3-production.zip` |
| Archive SHA-256 | `38a4da3cca22d325d5112a508f12a28e133b7d0646dea29f159edad8feeb396a` |
| Declared SHA-256 | identical — **verified** |
| Approval | Executive, per CH001-D §1 |

### Archive contents, each digested independently

| SHA-256 | File |
|---|---|
| `d2f3598239cff4fbb7b3c10535250756ed92e952a5a43ee2067ac0787ee19810` | `CH001-C-R3-atlas.png` |
| `00806a2af4b8d8352516bc1f8ce823712490463ca583d387a204627a6dca09f0` | `CH001-C-R3-manifest.json` |
| `7b47e5f3c43c80be084d0fc3b10dee9b9e5d742215add71122152aa8e92ab77e` | `CH001-C-R3-review.png` |
| `d5ae13e4c26ee3116c45d2a41de5e117df59c7781c3641fada834b2021a79a9c` | `CH001-C-R3-side-comparison.png` |
| `15925817fb90d920e13689b74b33316b4cf8f6f80b3e968a89b60fb9ac77a71b` | `CH001-C-R3-stationary.gif` |
| `1bfcb18e013fab2ae327384ebe11b8804fb7787b194fbf810833a703790b5ac7` | `CH001-C-R3-translating-comparison.gif` |
| `0b298e650928477d6b951c470f9e5501bc5374d37c6d8e2a8ec9d963dcbb5cf5` | `CH001-C-R3-translating.gif` |
| `eb00c096c4cc351b92dc8b0194e01526e172b46f52bf6541059d0934a3dd39ca` | `CH001-C-R3.chr` |
| `2bef0a444aefe927ffe0b9ca70b4850a9133645e32840f684443f1dacbc90e38` | `README.txt` |
| `3f0f8df8dc71353de467d6b40c0bd9b78ddebf36c25fa5b9f9c554c7a77fd844` | `sprites/celestina.json` |
| `a869b1acdee6b301f286f59f63ad1a36ab6031fa59a0432839466f381f475319` | `sprites/celestina.sprites` |
| `9643ad34e2da2c33c052208d771ca6265b1a53066180ccca5afcbc91832808ba` | `frames/down_stand.png` |
| `f84afe20192ff7a10302926c27100cee9c08c4ada517f3d24cddcb12f9af8043` | `frames/down_step_a.png` |
| `49ddd34e4cc99d757a169bdadce51c440a993ede194383cfe6643baf8e7a8678` | `frames/down_step_b.png` |
| `3b6c296a20a72198b18766c02ae6c56b019e7e48c04c50a51b5a33a89cde8f2f` | `frames/up_stand.png` |
| `491ceb62716405e508eaf208397f64e0d06358faa04a045a4a0c3bae3a43fb08` | `frames/up_step_a.png` |
| `c73a1797a322347813ac1278bcd5bc91091370d972406d391297dc78afa3fdb4` | `frames/up_step_b.png` |
| `d734ec7ca1c0b82d76bb32fd38ccd2be71a91720b8baa96c796b5d6da0d44790` | `frames/left_stand.png` |
| `24f2b36184c3effedd85280e9e627429223cbad8cbf0e713e039cbbb10993c6a` | `frames/left_step_a.png` |
| `c7e580b28742864ee0afb83545cf6422f69cf08ed0ed110952bd3d7c4a2c599b` | `frames/left_step_b.png` |
| `8f8d64a72abc77a38d599009e92c126f8b2b0045921d8241d57cb05451de28ab` | `frames/right_stand.png` |
| `5f5c08f9eb4343d5378129e459cd94bf915924dc38480c6012ce35aa587ef31e` | `frames/right_step_a.png` |
| `fc965e48c2eecc4d8a9d2c81bb645f076110e8664ade74f2585b2bb089e300df` | `frames/right_step_b.png` |

## What the integration consumes, and what changed

**The archive is unmodified**, and it is **committed** at
`game/celestina-demo/artwork/CH001-C-R3-production.zip`.

It is committed because it is a genuine input, not an attachment. Three
committed tools read it — `verify_ch001_artwork.py`, `compare_rom.py` and
`make_review_package.py` — and its non-engine contents, the twelve frame
PNGs, the 48 × 64 atlas, the three previews, the review art and the native
`.chr`, exist **nowhere else in the repository**. Without it the artwork
verification and the review package cannot be reproduced from a clone. Each
of those tools now defaults to it and extracts it itself, so no manual
unpacking step stands between a fresh clone and a full re-verification.

A committed binary that nothing checks is a liability, so two tests guard it:
`test_the_committed_archive_is_the_approved_one_and_is_complete` pins its
SHA-256 and asserts all eighteen expected members are present, and
`test_the_resource_root_copy_equals_the_archive_member` compares the resource
root's two files against the archive members themselves rather than only
against a recorded digest.

Two of its files are copied verbatim into the game resource root and nothing
else is taken:

| Game-owned file | Source | Adaptation |
|---|---|---|
| `resources/sprites/celestina.sprites` | `sprites/celestina.sprites` | **none — byte-identical**, digest `a869b1ac…`, asserted by `GameHostApprovedArtworkProvenance` |
| `resources/sprites/celestina.json` | `sprites/celestina.json` | **none — byte-identical** |

No pixel was placed, moved or recoloured. No palette index was changed. No
frame was added or removed. The `.sprites` format the Art Agent emitted — a
`frame <name>` line followed by sixteen rows of sixteen characters, with `0`
for the transparent index — is **already** the engine's own sprite-sheet
format; `PIXEL_CHARS` in `tools/gen_world_assets.py` accepts `0` and `.`
interchangeably for index 0. **No format conversion was required and none
was performed.**

### The one integration-specific adaptation, documented as §7 requires

The engine's asset compiler takes **exactly one sprite set per resource
root** and the player is whichever one it finds:

```
sprite_names = sorted(p.stem for p in (root / "sprites").glob("*.json"))
if len(sprite_names) != 1:
    raise AssetError(...)
```

So the game resource root contains `celestina.json` **and not**
`player.json`. The engine's own `assets/world/sprites/player.json` is
untouched and still compiles the engine's demonstration ROM. There is no
runtime selector, no configuration key and no engine change: the binding is
*which file is in the root*.

Everything else in the game resource root — `maps`, `tiles`, `tilesets`,
`characters`, `battle` — is a **symlink** into `assets/world/`, so a game
build cannot drift onto content the engine does not ship. That is the
discipline the engine's own isolated fixture trees use, for the same reason.

## Independent verification performed

Engineering did not rely on the Art Agent's qualification report. Every
claim below was re-derived from the delivered bytes by
`tools/verify_ch001_artwork.py` — **12 of 12 checks PASS**:

* twelve frames present, each exactly 16 × 16;
* indices 0, 1, 2 and 3 all used — three visible colours plus transparency;
* every PNG alpha value is 0 or 255 — transparency is binary;
* `facing * 3 + pose` yields the mandated order, and each frame's first
  native tile is `4 × index`;
* palette `$0F $22 $0C $37` and CHR unit 4, in both the sprite set and the
  manifest;
* all twelve manifest pixel matrices equal the indexed source;
* all twelve native PNGs decode to the indexed source;
* the 48 × 64 atlas is those twelve frames, a row per facing;
* all twelve frames are distinct artwork;
* **the delivered 768-byte `.chr` is byte-identical to what the ENGINE's own
  `encode_sprite_frame` produces from the indexed source.** This is the
  strongest pipeline-compatibility result available and it was obtained
  before any ROM was built. The encoder was *imported* from
  `tools/gen_world_assets.py`, not transcribed — a transcribed encoder would
  qualify itself and leave the shipping code unexamined.

### One manifest field could not be verified, and is reported rather than assumed

`approved_reference_sha256` is `bafba4bf45a83a6e89c8ec8c5f2d6456a9d7f375061ebdad2792af1a7edc835d`.
It matches **no file in the archive**. The archive's README describes the
down-standing frame as matching "the recovered CH001-B reference", so the
digest most likely names that external object. It is recorded here as
unverifiable from the delivered bytes. Nothing in the integration depends on
it: the substantive artwork check is the CHR round-trip above, which is
independent of it.

## Battle artwork

**The battle character designs are NOT Celestina.** `assets/world/battle`
carries temporary engineering artwork for four party members, unchanged by
this assignment and reached by symlink. CH001-D §8 puts it out of scope and
it must not be represented as Celestina's approved battle design.
