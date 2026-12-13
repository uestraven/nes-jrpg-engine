# Proposed resource-metadata corrections

**Assignment 022-B.1R §4.** The exact proposed corrections to
`config/engine-demo.json`'s `prg_bank_roles` and `chr_unit_roles`.

> **PREPARED, NOT APPLIED.** §4 asks for the corrections to be *prepared*, and
> forbids changing allocation policy or allocating additional resources. These
> records **describe** ownership; correcting a description is not a policy
> change, but applying it is still a change to a configuration file and is left
> for approval. `config/engine-demo.json` is **unmodified**.
>
> **Every figure below is MEASURED** — from each build's linker map and from
> the built CHR image — not inferred from the records being corrected.

---

## 1. `prg_bank_roles`

### 1.1 What it says now, and why it is wrong

```json
"prg_bank_roles": {
  "0": "compiled world resources: tilesets, palettes, metatile tables",
  "1": "compiled world resources: demonstration maps",
  "2-61": "unallocated, $FF filled -- reserved for future maps and resources",
  "62": "fixed bank: world engine and demonstration application",
  "63": "fixed bank: boot, runtime, hardware services, interrupt handlers, vectors"
}
```

**`"2-61": "unallocated"` has been false since M2-D.** Bank 4 has held the
battle scene since `76f9d9fb…`, and 022-B.2 added bank 6. The record also says
nothing about which banks are linked for **window B** rather than window A,
which is the distinction that made the relocation nearly free.

### 1.2 Proposed replacement

```json
"prg_bank_roles": {
  "0": "compiled world resources, WINDOW A: tilesets, palettes, metatile tables. 135 of 8192 bytes",
  "1": "compiled world resources, WINDOW B (linked at $A000): demonstration maps. 6351 of 8192 bytes",
  "2-3": "unallocated, $FF filled -- reserved for future maps and resources",
  "4": "switchable bank, WINDOW A: the M2-D battle scene's CODE, reached by one far call per frame. 2655 of 8192 bytes since assignment 022-B.2 relocated its data to bank 6",
  "5": "switchable bank, WINDOW A: reserved by assignment 022-B section 3 for combat execution. EMPTY in the production ROM; the 022-B.3 dispatcher candidates link a 51-byte synthetic qualification workload here",
  "6": "compiled battle resources, WINDOW B (linked at $A000): battlefield tiles, attribute tables, palettes, scene tile lists and interface strings. 3365 of 8192 bytes. Read through window B for the whole battle and NEVER executed",
  "7-61": "unallocated, $FF filled -- reserved for future maps and resources",
  "62": "fixed bank: world engine and demonstration application. 6879 of 8192 bytes",
  "63": "fixed bank: boot, runtime, hardware services, interrupt handlers, vectors. 4237 of 8192 bytes of world code, plus DMCSAMPLE 65 and VECTORS 6 at fixed addresses near the top of the bank; largest contiguous free run 3699 bytes, because DMCSAMPLE at $FF00 and VECTORS at $FFFA fragment the tail"
}
```

### 1.3 A note the record should carry

The existing file uses `$`-prefixed keys for explanatory notes. Proposed
addition:

```json
"$prg_bank_roles_note": "TWO BANKS ARE LINKED AT $A000 RATHER THAN $8000 AND THAT IS NOT A DETAIL: banks 1 and 6 are linked for WINDOW B, so an absolute `lda label, x` resolves to an $A0xx address and reads work unchanged once the bank is mapped there. That is what made relocating 3,365 bytes out of bank 4 cost ZERO pointer rewrites. Every other switchable bank is linked at $8000 and may only EXECUTE while it is in window A, which is invariant 11. Occupancy figures are measured from the linker map, not declared."
```

### 1.4 Measured basis

| bank | measured | source |
|---|--:|---|
| 0 | 135 | `RESTILE` 119 + `RESSPR` 16 |
| 1 | 6,351 | `RESMAP` |
| 4 | 2,655 | `BANK04` |
| 5 | 0 production / 51 candidates | `BANK05` |
| 6 | 3,365 | `BTRES` |
| 62 | 6,879 | `WORLD` 6,551 + `WORLDRO` 328 |
| 63 | 4,237 | `CODE` 1,493 + `RODATA` 64 + `WORLD2` 2,487 + `WORLDRO2` 183 |

**Bank 63's free space on the relocation-only build, reconciled** [MEASURED]:
world-code occupancy **4,237**, plus `DMCSAMPLE` 65 and `VECTORS` 6 = **4,308
allocated**, leaving **3,884 unused** in two runs — **`$F08D–$FEFF` = 3,699**
and `$FF41–$FFF9` = 185. **The largest usable run is 3,699, not 3,709**; an
earlier draft of the proposed text above carried 3,709 and is corrected.
(Candidate B's figures differ because its dispatcher grows `WORLD2`: 4,295
occupied, 3,826 unused, largest run **3,641** — qualification report §13.1.)

---

## 2. `chr_unit_roles`

### 2.1 What is wrong

The M2-F assessment measured three errors against the built CHR image, and
**none has been corrected**:

| the record says | **measured** |
|---|---|
| units 14–15 hold **114** distinct tiles | **122** |
| units 20–21 hold **76** | **109** |
| units **22–255** are "UNALLOCATED, zero filled" | **units 22–23 hold battle background bank 2, 118 tiles** |

`bt_scene_chr` is `[14, 14, 14, 20, 20, 22, 22, 20]` — **three** background
banks are live, one per (environment, formation) pair. The first genuinely free
unit is **24**.

**The one-tile discrepancy against a naive non-blank count is
`BT_TILE_BACKDROP`**, which is all-zero bits in all three banks: allocated and
used, and invisible to a blank-tile heuristic.

### 2.2 Proposed replacement for the affected keys

Only the three wrong keys change. Units 0–13 and 16–19 are correct and are
left exactly as they are.

```json
"14-15": "M2-D BATTLE BACKGROUND BANK 0, OCCUPIED: one 2 KiB window selected by R0 while a battle scene is composed. 122 distinct tile patterns of 128 -- the shared terrain and interface frame plus the enemies of every formation that fits beside them. 020-C. Measured from the built CHR image; 121 are non-blank and the 122nd is BT_TILE_BACKDROP, which is all-zero bits and is allocated and used",
"20-21": "M2-D BATTLE BACKGROUND BANK 1, OCCUPIED: 109 distinct tile patterns of 128 -- the same shared terrain and interface at the SAME indices, plus the 80x80 major-boss formation, which does not fit beside the other three. ABOVE the sprite region because a background bank may not overlap it. 020-C section 4",
"22-23": "M2-D BATTLE BACKGROUND BANK 2, OCCUPIED: 118 distinct tile patterns of 128, the third (environment, formation) grouping. bt_scene_chr is [14,14,14,20,20,22,22,20], so THREE background banks are live and these units are NOT available",
"24-255": "UNALLOCATED, zero filled: 232 units, 237,568 bytes"
```

### 2.3 A note the record should carry

```json
"$chr_unit_roles_measured_note": "EVERY TILE COUNT HERE IS MEASURED FROM THE BUILT CHR IMAGE, not declared. The previous values for units 14-15 and 20-21 understated them (114 and 76 against 122 and 109) and units 22-23 were described as unallocated while holding battle background bank 2 -- bt_scene_chr proves three banks are live. A blank-tile heuristic undercounts each bank by exactly one, because BT_TILE_BACKDROP is all-zero bits and is nonetheless allocated. The R1 window (units 2-3) holds 126 allocated tiles of 128, of which two are blank -- the SPACE glyph of each of the two glyph sets -- leaving tiles 254-255 free."
```

### 2.4 Measured basis

[MEASURED, `evidence/m2f-assessment/chr_occupancy.txt`, by reading
`build/jrpg-engine-demo.chr` tile by tile]

| region | units | allocated | non-blank | free of 128 |
|---|---|--:|--:|--:|
| battle background bank 0 | 14–15 | **122** | 121 | 6 |
| battle background bank 1 | 20–21 | **109** | 108 | 19 |
| battle background bank 2 | **22–23** | **118** | 117 | 10 |
| the two glyph sets (R1) | 2–3 | 126 | 124 | **2** |
| battle sprites | 16–19 | 234 of 256 | 234 | **22**, with a 14-tile run at 242–255 |

**No CHR was allocated by 022-B**: the built CHR image is byte-identical to the
accepted baseline's at
`c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1`.

---

## 3. What applying these would and would not do

| would | would **not** |
|---|---|
| make the records agree with the measured ROM | change any allocation |
| name banks 4, 5 and 6 and the window each is linked for | move any segment |
| record that units 22–23 are occupied, so a future allocation cannot collide | allocate a CHR unit or a PRG bank |
| carry the occupancy figures as measured rather than declared | alter the ROM — **the production ROM is unchanged by this document** |

**Risk if not applied**: the same class of defect twice over. A future
assignment reading `"2-61": "unallocated"` could place code in bank 4 or 6, and
one reading `"22-255": "UNALLOCATED"` could place artwork over battle
background bank 2. Both would build cleanly.
