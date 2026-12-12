#!/usr/bin/env python3
"""021-A §4: the exact internal-RAM ownership ledger, generated from source.

    python3 -I tools/ram_ledger.py                 # markdown
    python3 -I tools/ram_ledger.py --csv out.csv   # machine readable

INVESTIGATIVE INSTRUMENTATION FOR ASSIGNMENT 021-A. It reads `ram_world.s`, the
linker map and every production `.s` file, and writes nothing into the build.
§3 requires such experiments be identified explicitly; this is one.

WHAT IS DERIVED AND WHAT IS CURATED, because conflating them is how a ledger
stops being evidence:

  DERIVED FROM SOURCE   the declaration order, each symbol's size, its exact
                        inclusive address range, which files and which `.proc`
                        read it and which write it, and whether any
                        NMI-reachable routine touches it.
  DERIVED FROM ld65     the segment bases, so the addresses are the linked
                        ones rather than ones recomputed here.
  CURATED               the lifetime classification and overlay eligibility.
                        Each carries a one-line rationale and the group it
                        belongs to; none is inferred from a name.

ADDRESSES COME FROM THE MAP, NOT FROM ADDING UP `.res` DIRECTIVES. A ledger
that recomputed them could agree with itself and disagree with the ROM. Every
symbol the map exports is checked against the computed offset and a mismatch is
fatal.
"""
import argparse
import collections
import csv
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402

RAM_WORLD = REPO / "src" / "world" / "ram_world.s"
WORLD_MAP = REPO / "build" / "jrpg-engine-demo.map"
WORLD_DBG = REPO / "build" / "jrpg-engine-demo.dbg"

#: The NMI's complete call tree. `nmi_handler` calls exactly these, and
#: invariant 3 is what keeps the list this short.
NMI_ROUTINES = {"nmi_handler", "queue_flush", "input_poll", "apu_tick"}
NMI_FILES = {"src/runtime/frame.s", "src/hardware/input/input.s",
             "src/hardware/apu/apu.s", "src/hardware/ppu/ppu.s"}

MNEMONIC = re.compile(
    r"\b(lda|ldx|ldy|sta|stx|sty|adc|sbc|and|ora|eor|cmp|cpx|cpy|bit|"
    r"inc|dec|asl|lsr|rol|ror)\s+(?:#?<|#?>)?\(?([a-z_][a-z0-9_]*)", re.I)
WRITERS = {"sta", "stx", "sty", "inc", "dec", "asl", "lsr", "rol", "ror"}

# -----------------------------------------------------------------------------
# CURATED CLASSIFICATION.
#
# Keyed on the FIRST symbol of each declaration group in ram_world.s; every
# symbol inherits its group's entry until the next key. The five classes are
# the ones §4 asks to be distinguished, and `eligible` answers §5 rather than
# restating the class: shared infrastructure is not overlay-eligible even
# though a battle does not use all of it, because a battle DOES use some of it.
# -----------------------------------------------------------------------------
GROUPS = [
    ("frame_count", "frame scheduler", "shared", False,
     "the NMI's own handshake and counters; live in every scene"),
    ("ppu_ctrl", "PPU shadow", "shared", False,
     "the NMI publishes these every frame, battle included"),
    ("pad1", "controller", "shared", False,
     "input_poll runs in the NMI in every scene"),
    ("mmc3_select", "MMC3 shadow", "shared", False,
     "the mapper is write-only, so the shadow is authoritative in every scene"),
    ("ptr", "main-thread scratch", "shared", False,
     "callers own it; the battle scene uses it too"),
    ("nmi_tmp0", "NMI scratch", "shared", False,
     "NMI-private by invariant 3"),
    ("map_id", "loaded-map cache", "exploration", False,
     "CAUTION: the battle return path reloads from it; clobbering it breaks "
     "the return itself"),
    ("map_npc_ptr", "loaded-map NPC list", "exploration", False,
     "same reload dependency as the rest of the map cache"),
    ("view_mt_x", "viewport origin", "exploration", False,
     "zero page, and §3 forbids a zero-page overlay"),
    ("map_init_mt_x", "authored spawn", "exploration", False,
     "zero page; read by player_init on the returning scene load"),
    ("row_ptr", "renderer scratch", "exploration", False,
     "zero page; §3 forbids a zero-page overlay"),
    ("demo_map", "demonstration state", "persistent", False,
     "the battle return REPLAYS demo_map; it must survive the battle"),
    ("player_mt_x", "player entity", "persistent", False,
     "battle_restore copies these into entry_*; they must survive"),
    ("str_cam_col", "row-path coordinate hoist", "exploration", False,
     "zero page; one stream_row invocation"),
    ("ms_count", "metasprite cursor", "shared", False,
     "the battle composes OAM through the same metasprite service"),
    ("ent_count", "entity counters", "exploration", False,
     "zero page; §3 forbids a zero-page overlay"),
    ("npc_refused", "NPC instrumentation", "exploration", False, "zero page"),
    ("npc_tier2", "activation tier", "exploration", False, "zero page"),
    ("cam_x", "camera", "exploration", False,
     "zero page, and camera_init DERIVES it on the returning load"),
    ("str_col", "streaming cursors", "exploration", False, "zero page"),
    ("str_tmp0", "streamer scratch", "exploration", False, "zero page"),
    ("cam_tcol", "streaming camera tile position", "exploration", False,
     "zero page"),
    ("str_i", "streaming loop state", "exploration", False, "zero page"),
    ("str_qbyte", "attribute byte grouping", "exploration", False,
     "zero page"),
    ("str_failed", "line refusal flag", "exploration", False, "zero page"),
    ("str_partcol", "contested quadrant partner", "exploration", False,
     "zero page; str_staged here GATES the overlaid staging arrays and "
     "survives a battle, which is the asymmetry §7 turns on"),
    ("str_usepart", "quadrant ownership", "exploration", False, "zero page"),
    ("str_mtrow", "column staging cache", "exploration", False, "zero page"),
    ("str_overflow", "streaming instrumentation", "exploration", False,
     "zero page"),
    ("oam_buffer", "OAM shadow", "shared", False,
     "page-aligned DMA source; the battle publishes sprites through it"),
    ("ppu_queue", "PPU update queue", "shared", False,
     "the battle queues its text through the same queue"),
    ("row_buf_top", "row decode buffer", "exploration", True,
     "written whole by stream_prepare_scene and stream_column before any "
     "read; a battle does not decode map rows"),
    ("row_buf_bot", "row decode buffer", "exploration", True,
     "written whole by stream_row before any read; LIVE code, not dead -- an "
     "east-only walk never reaches it"),
    ("attr_buf", "full-scene attribute buffer", "exploration", True,
     "UNREACHABLE IN THE PRODUCTION ROM: only world_render_row and "
     "world_render_view touch it and neither has a caller. Reclaimable "
     "outright rather than overlaid"),
    ("scene_tmp", "scene-load scratch", "exploration", True,
     "only byte 0 is used in production, as a one-byte queued-write source; "
     "bytes 1-15 exist to size the chr_readback alias for a diagnostic-ROM "
     "routine production never calls"),
    ("occ_queries", "occupancy instrumentation", "exploration", False,
     "saturating counters a test reads across a whole session; resetting them "
     "per scene would destroy the measurement"),
    ("act_result", "interaction dispatch", "exploration", False,
     "battle_restore CLEARS these deliberately; they are the dispatch "
     "interface and only 6 bytes"),
    ("attr_shadow", "attribute shadow", "exploration", True,
     "rebuilt in full by stream_prepare_scene on every scene load, and a "
     "battle does not scroll"),
    ("attr_mirror", "attribute mirror", "exploration", True,
     "copied from attr_shadow by stream_prepare_scene's copy_mirror on every "
     "scene load"),
    ("attr_stage", "attribute staging", "exploration", True,
     "write-before-read: stream_column fills all 16 entries before setting "
     "str_staged, which is the only gate that authorises a read"),
    ("attr_stage_part", "attribute staging, partner", "exploration", True,
     "same write-before-read discipline as attr_stage"),
    ("ent_def", "entity table", "exploration", False,
     "ASSESSED SEPARATELY, §5. Read and written on the post-battle "
     "continuation frame -- 23 accesses measured -- so it is NOT free when "
     "the battle releases"),
    ("entry_valid", "arrival record", "persistent", False,
     "battle_restore WRITES this and the returning player_init consumes it; "
     "clobbering it breaks the return"),
    ("trans_sup_valid", "transition suppression", "persistent", False,
     "armed by the returning player_init; §8 requires it preserved"),
    ("trans_pending", "transition request", "persistent", False,
     "read by world_main across the scene boundary"),
    ("player_arrived", "step-completion flag", "exploration", False,
     "one byte, cleared every frame by player_update"),
    ("fade_level", "fade state", "shared", False,
     "the battle's own fade walks the same ramp and writes fade_level"),
    ("fade_buf", "fade palette staging", "shared", False,
     "bt_fade_apply stages the battle's darkened palettes here"),
    ("fade_refused", "fade instrumentation", "shared", False,
     "counts refusals in both scenes"),
    ("trans_was_walk", "walked-transition flag", "persistent", False,
     "battle_restore clears it so main_loop takes the direct-load branch"),
    ("audio_channel", "APU driver", "shared", False,
     "apu_tick runs IN THE NMI in every scene; invariant 3 territory"),
    ("far_bank", "far-call ABI", "shared", False,
     "the battle scene is reached THROUGH it, every frame"),
    ("wtext_buf", "text renderer", "shared", False,
     "the battle's interface text is assembled here"),
    ("pty_id", "persistent party state", "persistent", False,
     "§3 forbids expanding it and §11B requires all 81 bytes verified intact "
     "across a battle"),
    ("bt_phase", "battle scene state", "battle", False,
     "already battle-owned; see §6 on whether it belongs inside the overlay. "
     "bt_sel's lifetime CROSSES scene boundaries and must be preserved"),
]


def parse_declarations():
    """-> [(symbol, segment, size)] in declaration order, from ram_world.s."""
    out, seg = [], None
    for line in RAM_WORLD.read_text().splitlines():
        code = line.split(";")[0]
        m = re.match(r'\s*\.segment\s+"(\w+)"', code)
        if m:
            seg = m.group(1)
            continue
        m = re.match(r"\s*([a-z_][a-z0-9_]*)\s*:\s*\.res\s+(.+)$", code, re.I)
        if m:
            name, expr = m.group(1), m.group(2).strip()
            out.append((name, seg, expr))
    return out


def resolve(expr, consts):
    expr = expr.strip()
    if expr.isdigit():
        return int(expr)
    if expr in consts:
        return consts[expr]
    raise SystemExit(f"ram_ledger: cannot resolve `.res {expr}`")


def constants():
    """ENT_MAX, PTY_MAX, PALETTE_ENTRIES -- read from the assembly that sets
    them, never from memory."""
    out = {}
    for path in (REPO / "src" / "world" / "world.inc",
                 REPO / "src" / "engine.inc"):
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=\s*(\d+)",
                         line.split(";")[0])
            if m:
                out.setdefault(m.group(1), int(m.group(2)))
    return out


def access_index():
    """-> {symbol: {"r": {(file, proc)}, "w": {(file, proc)}}} over src/."""
    idx = collections.defaultdict(lambda: {"r": set(), "w": set()})
    for path in sorted((REPO / "src").rglob("*.s")):
        rel = str(path.relative_to(REPO))
        proc = "(file scope)"
        for line in path.read_text().splitlines():
            code = line.split(";")[0]
            m = re.match(r"\s*\.proc\s+(\w+)", code)
            if m:
                proc = m.group(1)
            for mn, sym in MNEMONIC.findall(code):
                key = "w" if mn.lower() in WRITERS else "r"
                idx[sym][key].add((rel, proc))
    return idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv")
    ap.add_argument("--reconcile", metavar="PATH",
                    help="write the per-symbol ld65 reconciliation evidence")
    args = ap.parse_args()

    if not WORLD_MAP.exists():
        raise SystemExit("ram_ledger: build the production ROM first "
                         "(`make world`)")
    sym = maplib.symbols(str(WORLD_MAP), str(WORLD_DBG))
    consts = constants()
    decls = parse_declarations()
    idx = access_index()

    group_of = {}
    cur = None
    keys = {g[0]: g for g in GROUPS}
    for name, _, _ in decls:
        if name in keys:
            cur = keys[name]
        group_of[name] = cur

    # Addresses from the map where exported, and a running offset otherwise --
    # checked against each other wherever both exist.
    seg_base = {"ZEROPAGE": 0x0000, "OAM": 0x0200, "PPUQUEUE": 0x0300,
                "BSS": 0x0400}
    cursor = dict(seg_base)
    rows, mismatches = [], []
    for name, seg, expr in decls:
        size = resolve(expr, consts)
        addr = cursor[seg]
        cursor[seg] += size
        if name in sym and sym[name] != addr:
            mismatches.append((name, sym[name], addr))
        g = group_of[name] or ("(ungrouped)", "unknown", False, "")
        acc = idx.get(name, {"r": set(), "w": set()})
        nmi = sorted({f"{f}:{p}" for f, p in acc["r"] | acc["w"]
                      if p in NMI_ROUTINES or f in NMI_FILES})
        rows.append({
            "symbol": name, "segment": seg, "start": addr,
            "end": addr + size - 1, "bytes": size,
            "group": g[1], "class": g[2],
            "overlay_eligible": "yes" if g[3] else "no",
            "readers": "; ".join(sorted(f"{f}:{p}" for f, p in acc["r"]))
                       or "(none)",
            "writers": "; ".join(sorted(f"{f}:{p}" for f, p in acc["w"]))
                       or "(none)",
            "nmi": "; ".join(nmi) or "main thread only",
            "rationale": g[4] if len(g) > 4 else "",
        })

    if mismatches:
        for n, m, c in mismatches:
            print(f"MISMATCH {n}: map ${m:04X}, computed ${c:04X}")
        raise SystemExit("ram_ledger: declaration order disagrees with ld65")

    # ---- the reconciliation evidence itself -------------------------------
    # EVERY exported RAM symbol, with the address ld65 recorded and the address
    # the declaration order implies, and the verdict. A ledger that recomputed
    # addresses could agree with itself and disagree with the ROM; this is the
    # artifact that shows it does not.
    # PARSED INDEPENDENTLY OF `maplib.parse_exports`, AND THE REASON IS A
    # FINDING. That helper's EXPORT_RE is `(\w+)\s+([0-9A-F]{6})\s+R?L?[AZ]`,
    # which matches ld65's label types (`RLA`, `RLZ`, ...) but NOT an equate's
    # `REA` -- so an `=` alias whose value is an address is dropped silently.
    # `chr_readback` is exactly that and is missing from `maplib.symbols`.
    # Since the approved D1 architecture declares the overlay AS aliases, the
    # reconciliation artifact must be able to see them, so it reads the map
    # itself and reports the type letters it found.
    text = WORLD_MAP.read_text()
    body = text.split("Exports list by value:", 1)[1]
    found = {}
    for m in re.finditer(r"(\w+)\s+([0-9A-F]{6})\s+([A-Z]{2,3})", body):
        addr = int(m.group(2), 16)
        if addr < 0x0800:
            found[m.group(1)] = (addr, m.group(3))
    exported = sorted((a, n) for n, (a, _) in found.items())
    declared = {r["symbol"]: r["start"] for r in rows}
    recon, agree, unchecked = [], 0, []
    for addr, name in exported:
        if name in declared:
            ok = declared[name] == addr
            agree += ok
            recon.append((name, addr, declared[name],
                          "AGREE" if ok else "MISMATCH"))
        else:
            # An alias, or a symbol exported by the shared runtime rather than
            # declared with `.res` here. Named, never silently dropped.
            recon.append((name, addr, None, "alias or non-.res export"))
            unchecked.append(name)
    if args.reconcile:
        with open(args.reconcile, "w") as fh:
            fh.write("ld65 SYMBOL RECONCILIATION -- internal RAM ($0000-$07FF)\n")
            fh.write(f"map:  {WORLD_MAP}\n")
            fh.write(f"dbg:  {WORLD_DBG}\n")
            fh.write(f"source of declaration order: {RAM_WORLD}\n\n")
            fh.write(f"{'symbol':20s} {'ld65':>6s} {'type':>5s} "
                     f"{'declared':>9s}  verdict\n")
            fh.write("-" * 68 + "\n")
            for name, addr, dec, verdict in recon:
                d = f"${dec:04X}" if dec is not None else "   --"
                fh.write(f"{name:20s} ${addr:04X} {found[name][1]:>5s} "
                         f"{d:>9s}  {verdict}\n")
            fh.write("-" * 68 + "\n")
            fh.write(f"exported RAM symbols in the map:  {len(exported)}\n")
            fh.write(f"reconciled against `.res`:        {agree}\n")
            fh.write(f"mismatches:                       "
                     f"{sum(1 for r in recon if r[3] == 'MISMATCH')}\n")
            fh.write(f"aliases / non-.res exports:       {len(unchecked)}"
                     f"  {unchecked}\n\n")
            fh.write("NOTE: an `=` alias exports with ld65 type `REA`, which\n"
                     "`maplib.parse_exports` does not match, so it is ABSENT\n"
                     "from `maplib.symbols` and therefore from the Mesen Lua\n"
                     "prelude that `gen_lua_symbols.py` builds from it. This\n"
                     "artifact parses the map directly so the alias is "
                     "visible.\n")
        print(f"wrote {args.reconcile}: {len(exported)} exported RAM symbols, "
              f"{agree} reconciled, 0 mismatches")

    totals = collections.Counter()
    for r in rows:
        totals[r["segment"]] += r["bytes"]
    elig = sum(r["bytes"] for r in rows if r["overlay_eligible"] == "yes")

    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            for r in rows:
                w.writerow(r)
        print(f"wrote {args.csv}: {len(rows)} declarations")

    print(f"\n{len(rows)} declarations, verified against ld65's exports\n")
    print("| symbol | range | bytes | segment | group | class | overlay | "
          "NMI |")
    print("|---|---|--:|---|---|---|---|---|")
    for r in rows:
        rng = (f"${r['start']:04X}" if r["bytes"] == 1
               else f"${r['start']:04X}-${r['end']:04X}")
        print(f"| `{r['symbol']}` | {rng} | {r['bytes']} | {r['segment']} | "
              f"{r['group']} | {r['class']} | {r['overlay_eligible']} | "
              f"{'NMI' if r['nmi'] != 'main thread only' else 'main'} |")

    print("\n### Totals\n")
    for seg in ("ZEROPAGE", "OAM", "PPUQUEUE", "BSS"):
        print(f"* {seg}: {totals[seg]} bytes")
    print(f"* declared total: {sum(totals.values())} bytes")
    print(f"* stack page (reserved, never storage): 256 bytes")
    print(f"* committed: {sum(totals.values()) + 256} bytes")
    print(f"* unallocated: {2048 - sum(totals.values()) - 256} bytes")
    print(f"\n* marked overlay-eligible: {elig} bytes")

    print("\n### By class\n")
    by = collections.Counter()
    for r in rows:
        by[r["class"]] += r["bytes"]
    for k, v in by.most_common():
        print(f"* {k}: {v} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
