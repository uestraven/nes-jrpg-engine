#!/usr/bin/env python3
"""Generate the build manifest for the M0 diagnostic ROM.

Every field is derived from committed repository state, the built artifacts or
the installed toolchain -- never from the wall clock, the hostname or the build
directory -- so a clean rebuild of the same commit produces an identical
manifest as well as identical ROM artifacts.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gen_build_id  # noqa: E402
import maplib  # noqa: E402

TOOLCHAIN_PIN = {
    "name": "cc65",
    "source_tag": "V2.19",
    "source_url": "https://github.com/cc65/cc65/archive/refs/tags/V2.19.tar.gz",
    "source_sha256":
        "157b8051aed7f534e5093471e734e7a95e509c577324099c3c81324ed9d0de77",
    "note": "binaries built from the V2.19 source tarball self-report 'V2.18' "
            "because the release archive carries no git metadata for the "
            "version string; see docs/architecture/BUILD_SYSTEM.md",
}


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tool_version(exe) -> str:
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True,
                             timeout=30, check=False)
        return (out.stdout + out.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return "unavailable"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--rom", required=True)
    ap.add_argument("--prg", required=True)
    ap.add_argument("--chr", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ca65", default="ca65")
    ap.add_argument("--ld65", default="ld65")
    ap.add_argument("--print-hashes", action="store_true")
    a = ap.parse_args()

    cfg = json.loads(pathlib.Path(a.config).read_text())
    segments = maplib.parse_segments(a.map)
    bank_count = cfg["prg_bank_count"]
    bank_size = cfg["prg_bank_size"]
    usage = maplib.bank_usage(segments, bank_count)
    linked_total = sum(usage.values())

    rom_bytes = pathlib.Path(a.rom).read_bytes()
    hdr = cfg["header_size"]
    prg = rom_bytes[hdr:hdr + cfg["prg_rom_bytes"]]

    banks = []
    for b in range(bank_count):
        chunk = prg[b * bank_size:(b + 1) * bank_size]
        banks.append({
            "bank": b,
            "linked_bytes": usage[b],
            "non_fill_bytes": sum(1 for byte in chunk if byte != 0xFF),
            "sha256": hashlib.sha256(chunk).hexdigest(),
        })

    commit = gen_build_id.git("rev-parse", "HEAD") or "none"
    dirty = bool(gen_build_id.git("status", "--porcelain"))

    manifest = {
        "schema": 1,
        "build_id": gen_build_id.build_id(),
        "git": {
            "commit": commit,
            "short": (commit[:8].upper() if commit != "none" else "none"),
            "working_tree_dirty": dirty,
        },
        "toolchain": {
            "pinned": TOOLCHAIN_PIN,
            "ca65_reported": tool_version(a.ca65),
            "ld65_reported": tool_version(a.ld65),
            "generator_python": f"{sys.version_info.major}.{sys.version_info.minor}",
        },
        "rom_configuration": {
            "mapper": cfg["mapper"],
            "mapper_name": cfg["mapper_name"],
            "submapper": cfg["submapper"],
            "header_format": cfg["header_format"],
            "timing": cfg["timing_name"],
            "prg_rom_bytes": cfg["prg_rom_bytes"],
            "chr_rom_bytes": cfg["chr_rom_bytes"],
            "prg_nvram_bytes": cfg["prg_nvram_bytes"],
            "prg_bank_count": bank_count,
            "prg_bank_size": bank_size,
            "chr_unit_count": cfg["chr_unit_count"],
            "chr_unit_size": cfg["chr_unit_size"],
            "chr_initial_mode": cfg["chr_initial_mode"],
            "prg_layout": cfg["prg_layout"],
            "battery": cfg["battery"],
            "trainer": cfg["trainer"],
            "expansion_device": cfg["expansion_device_name"],
        },
        "artifacts": [],
        "prg_banks": banks,
        "rom_utilisation": {
            "prg_linked_bytes": linked_total,
            "prg_capacity_bytes": cfg["prg_rom_bytes"],
            "prg_used_percent": round(100.0 * linked_total / cfg["prg_rom_bytes"], 4),
            "prg_non_fill_bytes": sum(b["non_fill_bytes"] for b in banks),
            "chr_bytes": cfg["chr_rom_bytes"],
            "chr_used_percent": 100.0,
            "chr_note": "every CHR 1 KiB unit carries generated content, so CHR "
                        "utilisation is 100% by construction",
        },
        "internal_ram": {
            "total_bytes": 2048,
            "segments": maplib.ram_usage(segments),
            "layout": cfg["ram_allocation"],
            "compiler_runtime_bytes": 0,
            "compiler_runtime_note": "the ROM is pure ca65 assembly; no C "
                                     "compiler software stack or runtime is linked",
        },
        "prg_nvram": {
            "bytes": cfg["prg_nvram_bytes"],
            "linked_reservation_bytes": segments.get("SRAMDATA", {}).get("size", 0),
        },
    }

    for label, path in (("nes", a.rom), ("prg", a.prg), ("chr", a.chr),
                        ("map", a.map)):
        p = pathlib.Path(path)
        manifest["artifacts"].append({
            "kind": label,
            "path": str(p),
            "bytes": p.stat().st_size,
            "sha256": sha256(p),
        })
    dbg = pathlib.Path(a.rom).with_suffix(".dbg")
    if dbg.exists():
        manifest["artifacts"].append({
            "kind": "dbg",
            "path": str(dbg),
            "bytes": dbg.stat().st_size,
            "sha256": sha256(dbg),
        })

    out = pathlib.Path(a.out)
    out.write_text(json.dumps(manifest, indent=2, sort_keys=False) + "\n")

    if a.print_hashes:
        print(f"build id : {manifest['build_id']}")
        for art in manifest["artifacts"]:
            print(f"{art['kind']:>4} {art['bytes']:>9}  {art['sha256']}  {art['path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
