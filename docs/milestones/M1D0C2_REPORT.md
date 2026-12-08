# Assignment 008-C.2 — behaviour-definition caching (Lever 4)

Baseline **`285d542`**, ROM
`58eb9d9f5c1de7c47ea68c356736a969fd30b15eedcfcd290cde6159f502e669`.
Branch `m1d-behaviour-cache`.

**Scope: Lever 4 only.** Lever 2 and Lever 3 are deferred. The coordinate
architecture is not changed.

---

## 1. Pre-implementation register and flag analysis — §6

**Committed before any runtime file changed**, so the order is on the record.

### 1.1 The two call sites, and what X holds at each

```
ent_update_all:
slot_loop:
        ldx cnt1                    ; X := slot
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq next
        lda ent_step, x             ; X unchanged
        beq idle
        jsr step_advance
        jmp animate
idle:   jsr behaviour               ; <-- X = slot, PROVEN
animate:
        ldx cnt1                    ; X := slot
        jsr anim_advance            ; <-- X = slot, PROVEN
```

| Call site | X at entry | Established by |
|---|---|---|
| `behaviour` | **the slot index** | `ldx cnt1` at `slot_loop`; the three instructions between it and the `jsr` are `lda abs,x`, `and #`, `beq`, `lda abs,x`, `beq` — none writes X |
| `anim_advance` | **the slot index** | `ldx cnt1` on the instruction immediately before the `jsr` |

So **a dedicated-byte cache can be read with `lda ent_beh, x` at both sites
with no reload**, and the §11 projection's 4-cycle replacement is achievable.

`step_advance` clobbers X? No — it is entered with X = slot and uses it
throughout; it never writes X. That matters because `animate:` is reached
through `step_advance` as well as from `idle:`, and the `ldx cnt1` there
would otherwise be load-bearing. It is kept regardless: removing it would
make `anim_advance`'s precondition depend on `step_advance`'s internals.

### 1.2 What `def_byte_beh` clobbers, and who depended on it

```
def_byte_beh: ldx cnt1 / lda ent_def,x / ... / ldy #ENT_DEF_BEH / lda (ptr),y
```

| Resource | Effect |
|---|---|
| **A** | **the return value** — the behaviour byte |
| **X** | destroyed (`tax` on `ent_state` mid-routine), then *not* restored |
| **Y** | destroyed (`ldy #ENT_DEF_BEH`) |
| `tmp0`, `tmp1`, `ptr` | destroyed |
| flags | set by the final `lda`, or by `lda #ENT_BEH_STILL` on the free-slot path |

**X is the one that matters.** Four `ldx cnt1` reloads exist in the two callers
*only* because `def_byte_beh` destroyed X:

| Reload | Site | Needed after the cache? |
|---|---|---|
| `behaviour`, at `pace_v:` | after `jsr def_byte_beh`, `cmp`, `beq` | **no** — `lda ent_beh,x` / `cmp` / `beq` write neither X |
| `behaviour`, at `pace_h:` | the same | **no** |
| `behaviour`, after `jsr can_step` | `can_step` does its own `ldx cnt1` | **YES — keep.** This one is not ours |
| `anim_advance`, the POSE_STAND path | after `jsr def_byte_beh` | **no** |
| `anim_advance`, at `walking:` | reached from `bne walking` (X = caller's) and from `beq walking` (X unchanged) | **no** |

Four reloads become removable, 12 cycles. §6 permits removing a reload "only
where correctness is established and the change remains within the caching
scope"; these four exist *because* of the removed routine, which is exactly
that scope. The `can_step` reload is left alone.

### 1.3 Flag semantics are preserved exactly

Both call sites consume the value only through a `cmp` immediately after:

```
behaviour:     cmp #ENT_BEH_PACE / beq ... / cmp #ENT_BEH_PACE_V / beq ...
anim_advance:  cmp #ENT_BEH_ANIM / beq walking
```

`cmp` sets N, Z and C from its own comparison, so the flags `jsr
def_byte_beh` returned were **dead on arrival at both sites**. `lda ent_beh,x`
sets N and Z from the loaded byte and leaves C alone, where the `jsr`
returned with C from the `rts`'s caller-visible state — also dead, for the
same reason. **No flag the removal changes is read before being rewritten.**

### 1.4 The free-slot path, and why clearing the cache to zero is exact

`def_byte_beh` returns **`ENT_BEH_STILL` for a slot whose `ent_def` is
`ENT_FREE`**. `ENT_BEH_STILL` is **0**.

So `ent_init` writing **0** into every `ent_beh` slot reproduces that
behaviour byte-for-byte, and it is not a coincidence worth relying on
silently: it is asserted by a test, so that renumbering `ENT_BEH_STILL`
cannot quietly change what a free slot means.

**This path is not reachable today** — `ent_update_all` iterates
`0 .. ent_count-1` and skips any slot without `ENT_F_ACTIVE` — but it was
reachable in the routine being removed, and equivalence is the requirement.

### 1.5 The initialization point

`ent_set_state`'s spawn loop already holds the record open through `ptr` and
already reads `ENT_DEF_FLAGS` from it:

```
        ldy #ENT_DEF_FLAGS
        lda (ptr), y
        ora #ENT_F_ACTIVE
        sta ent_flags, x
```

Three instructions beside it, with X already the slot index and `ptr` already
pointing at the record:

```
        ldy #ENT_DEF_BEH
        lda (ptr), y
        sta ent_beh, x
```

`ldy #` 2 + `lda (ptr),y` 5 + `sta abs,x` 5 = **12 cycles per entity, once per
spawn.** No second pointer setup and no second layout selection.

### 1.6 The page-crossing question — §6

NESdev *CPU addressing modes* (read **2026-12-08**) lists absolute indexed
`a,x` as **"4+"** cycles and defines the plus: *"+ means add a cycle for write
instructions or for page wrapping on read instructions, called the "oops"
cycle"*, and *"Store instructions always have this "oops" cycle."*

So:

* **`lda ent_beh, x` is 4 cycles** — unless `ent_beh + X` crosses a page, in
  which case 5.
* **`sta ent_beh, x` is always 5 cycles**, which is what the spawn-time cost
  of §1.5 and the `ent_init` clear below are charged at.

With `ENT_MAX = 12` a 12-byte array straddles a page only if it starts in the
last 11 bytes of one.
The linked address is checked after the build and recorded in §2; if it
straddled, the declaration would be reordered rather than the cost accepted,
because a 1-cycle penalty on 2 of 16 reads is exactly the kind of thing that
makes a measured figure disagree with a projection for no visible reason.

### 1.7 What this means for the projection

| | Cycles |
|---|--:|
| Removed per call, measured (008-C.1) | **86** |
| Replacement, `lda ent_beh, x` | **4** (5 if page-crossing) |
| `jsr`/`rts` pair also removed | **12** |
| Redundant `ldx cnt1` reloads removed, per call that reaches them | 3 each, 4 sites |
| Added at spawn, per entity, once | **12** |

The 008-C.1 projection of 1,314 counted only the 86 → 4 change on 16 calls. It
did **not** count the `jsr`/`rts` pair or the four reloads, both of which this
analysis says also go. **The projection is therefore conservative**, and §12
reports what was actually measured rather than a revised projection.
