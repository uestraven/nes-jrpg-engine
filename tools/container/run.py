#!/usr/bin/env python3
"""Driver for the containerised Mesen integration test harness.

    python3 -I tools/container/run.py --script qualify_screens.lua \\
        --mode authentic --out build/evidence

Responsibilities:
  * validate the reference emulator configuration before anything runs;
  * prepare a clean, isolated work directory, including a fresh save directory
    so no run can see another's persistent memory;
  * generate the symbol prelude from the build's own map and debug files;
  * concatenate prelude + ARGS + harness + test script;
  * run Mesen headlessly in the pinned container, with no network, under a
    wall-clock timeout;
  * decode the harness's stdout reporting channel: report lines, metadata and
    length/CRC-checked binary blobs;
  * read the save-RAM channel too, when a run used that supporting transport;
  * write evidence under a directory named for the declared execution mode, so
    authentic and instrumented evidence can never be confused.

Reporting channels, in order of preference:

  1. stdout. `print` from Lua reaches the process's stdout when Mesen runs with
     --enableStdout; the harness prefixes every line with a sentinel. No size
     limit, and no emulated hardware is touched. This is the primary channel.
  2. cartridge save RAM, flushed by Mesen to an 8,192-byte .sav on clean exit.
     Writing it from outside the ROM modifies emulated hardware, so it is used
     only by the transport cross-check, and only in instrumented mode.

Mesen's Lua sandbox has no `io` and no `os`, so a script cannot write a file
itself; see tools/container/harness/probe_api.lua for the probe that
establishes this.
"""
import argparse
import base64
import binascii
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent

S_LINE = "@@L "
S_META = "@@M "
S_BLOB = "@@B "
S_DATA = "@@D "
S_EXIT = "@@X "

CHANNEL_MAGIC = 0x4D
KIND_TEXT = 1
KIND_PNG = 2

EXIT_MEANING = {
    0: "all assertions passed",
    1: "at least one assertion failed (see the report)",
    90: "menu navigation failed: input was not observed",
    91: "the Lua test script raised",
    92: "the symbol prelude was missing",
    93: "a payload did not fit the save-RAM channel",
    94: "the test exhausted its frame budget",
    95: "an execution-mode rule was broken",
    124: "Mesen exceeded the wall-clock timeout",
    255: "Mesen produced no exit code (the container died)",
}

MODES = ("authentic", "instrumented")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def docker_available(image: str) -> bool:
    if not shutil.which("docker"):
        return False
    if run(["docker", "info"]).returncode != 0:
        return False
    return run(["docker", "image", "inspect", image]).returncode == 0


def clean_dir(path: pathlib.Path, image: str) -> None:
    """Mesen runs as root in the container and leaves root-owned files, so the
    directory is emptied from inside a container rather than from the host."""
    path.mkdir(parents=True, exist_ok=True)
    run(["docker", "run", "--rm", "-v", f"{path}:/w", image, "sh", "-c",
         "rm -rf /w/..?* /w/.[!.]* /w/*"])


def parse_sram_channel(sav: bytes):
    """Decode the supporting save-RAM channel. Returns (kind, payload) or None."""
    if len(sav) < 4 or sav[0] != CHANNEL_MAGIC:
        return None
    length = (sav[2] << 8) | sav[3]
    return sav[1], bytes(sav[4:4 + length])


def decode_stdout(text: str):
    """Pull the harness channel out of Mesen's stdout.

    Returns (lines, meta, blobs, exit_code, transport_problems). A blob whose
    decoded length or CRC-32 does not match its declared header is reported as
    a transport problem and its bytes are NOT written as evidence -- silently
    accepting a truncated PNG is exactly the failure mode this guards against.
    """
    lines, meta, blobs, problems = [], {}, {}, []
    exit_code = None
    pending = None  # (name, length, crc, [b64 chunks])

    def close_pending():
        nonlocal pending
        if pending is None:
            return
        name, want_len, want_crc, chunks = pending
        pending = None
        try:
            data = base64.b64decode("".join(chunks), validate=True)
        except (binascii.Error, ValueError) as exc:
            problems.append(f"blob {name!r}: base64 did not decode ({exc})")
            return
        if len(data) != want_len:
            problems.append(f"blob {name!r}: {len(data)} bytes decoded, "
                            f"header declared {want_len}")
            return
        got_crc = binascii.crc32(data) & 0xFFFFFFFF
        if got_crc != want_crc:
            problems.append(f"blob {name!r}: crc32 {got_crc:08X}, "
                            f"header declared {want_crc:08X}")
            return
        blobs[name] = data

    for raw in text.splitlines():
        if raw.startswith(S_DATA):
            if pending is None:
                problems.append("a data line arrived with no blob header")
                continue
            pending[3].append(raw[len(S_DATA):].strip())
            continue
        close_pending()
        if raw.startswith(S_LINE):
            lines.append(raw[len(S_LINE):])
        elif raw.startswith(S_META):
            key, _, value = raw[len(S_META):].partition("=")
            meta[key] = value
        elif raw.startswith(S_BLOB):
            parts = raw[len(S_BLOB):].split()
            if len(parts) != 3:
                problems.append(f"malformed blob header: {raw!r}")
                continue
            name, length, crc = parts
            try:
                pending = (name, int(length), int(crc, 16), [])
            except ValueError:
                problems.append(f"malformed blob header: {raw!r}")
        elif raw.startswith(S_EXIT):
            try:
                exit_code = int(raw[len(S_EXIT):].strip())
            except ValueError:
                problems.append(f"malformed exit line: {raw!r}")
    close_pending()
    return lines, meta, blobs, exit_code, problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True,
                    help="file name under tools/container/harness/")
    ap.add_argument("--mode", choices=MODES, required=True,
                    help="the execution mode the script declares; the driver "
                         "cross-checks what the harness actually reported")
    ap.add_argument("--arg", action="append", default=[], metavar="KEY=VALUE",
                    help="passed to the script as ARGS.KEY")
    ap.add_argument("--rom", default=None)
    ap.add_argument("--map", default=None)
    ap.add_argument("--dbg", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--out", default=None, help="evidence root directory")
    ap.add_argument("--name", default=None, help="evidence base name")
    ap.add_argument("--timeout", type=int, default=900,
                    help="wall-clock seconds allowed for the emulation. This "
                         "is passed to Mesen as --timeout=N; the outer shell "
                         "and subprocess limits are derived from it with "
                         "margin, so Mesen always gets to time out first and "
                         "emit its report")
    ap.add_argument("--image", default="nes-jrpg-mesen:2.1.1")
    ap.add_argument("--rom-name", default="m0-diagnostics",
                    help="build/<name>.nes and its map/dbg files")
    ap.add_argument("--symbols", default="diagnostic",
                    help="symbol profile for the Lua prelude; the two ROM "
                         "targets have different RAM allocations")
    ap.add_argument("--nvram", default=None,
                    help="seed the isolated save directory with this .sav")
    ap.add_argument("--keep-nvram", default=None,
                    help="copy the resulting .sav here after the run")
    ap.add_argument("--keep-log", action="store_true",
                    help="copy Mesen's raw stdout into the evidence directory")
    ap.add_argument("--expect-exit", type=int, default=0,
                    help="the exit code that counts as success")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    rom = pathlib.Path(a.rom or REPO / "build" / f"{a.rom_name}.nes")
    mapf = pathlib.Path(a.map or REPO / "build" / f"{a.rom_name}.map")
    dbgf = pathlib.Path(a.dbg or REPO / "build" / f"{a.rom_name}.dbg")
    name = a.name or pathlib.Path(a.script).stem
    work = pathlib.Path(a.work or REPO / "build" / "mesen" / f"run-{name}")
    out = (pathlib.Path(a.out) / a.mode) if a.out else None

    for p in (rom, mapf, dbgf):
        if not p.exists():
            print(f"error: {p} is missing; run `make build` first",
                  file=sys.stderr)
            return 2

    if not docker_available(a.image):
        print(f"error: docker or the image {a.image} is unavailable. "
              f"Run: tools/container/mesen.sh build", file=sys.stderr)
        return 3

    # --- the configuration gate: never run a test against an unchecked config
    contract = REPO / "config" / "reference-emulator" / "contract.json"
    settings = REPO / "config" / "reference-emulator" / "settings.json"
    gate = run([sys.executable, "-I", str(HERE / "validate_config.py"),
                "--contract", str(contract), "--settings", str(settings),
                "--quiet"])
    if gate.returncode != 0:
        print("error: the reference emulator configuration is invalid; "
              "refusing to run an acceptance test", file=sys.stderr)
        print(gate.stdout + gate.stderr, file=sys.stderr)
        return 4

    # --- prepare an isolated work directory, with a fresh save directory
    clean_dir(work, a.image)
    shutil.copy2(rom, work / "rom.nes")
    cfg = work / ".mesen-home" / ".config" / "Mesen2"
    cfg.mkdir(parents=True, exist_ok=True)
    shutil.copy2(settings, cfg / "settings.json")
    saves = cfg / "Saves"
    saves.mkdir(parents=True, exist_ok=True)
    seeded_sha = None
    if a.nvram:
        shutil.copy2(a.nvram, saves / "rom.sav")
        seeded_sha = hashlib.sha256(
            pathlib.Path(a.nvram).read_bytes()).hexdigest()

    prelude = run([sys.executable, "-I", str(HERE / "gen_lua_symbols.py"),
                   "--map", str(mapf), "--dbg", str(dbgf),
                   "--profile", a.symbols,
                   "--out", str(work / "symbols.lua")])
    if prelude.returncode != 0:
        print(prelude.stdout + prelude.stderr, file=sys.stderr)
        return 5

    args_lua = ["ARGS = {"]
    for pair in a.arg:
        key, _, value = pair.partition("=")
        try:
            args_lua.append(f"  {key} = {int(value)},")
        except ValueError:
            args_lua.append(f'  {key} = "{value}",')
    args_lua.append("}")

    script_src = HERE / "harness" / a.script
    if not script_src.exists():
        print(f"error: no such script {script_src}", file=sys.stderr)
        return 6

    # AN OPTIONAL GENERATED DATA FILE, concatenated before the script.
    # Mesen's Lua sandbox has no `require` and no `package`, so a script
    # cannot pull in a sibling file -- and the transition qualification needs
    # route tables that are GENERATED from the authored maps rather than
    # hand-written, because hand-written button sequences go stale silently
    # when a map is edited. `<script>_data.lua` is picked up automatically if
    # it exists and defines globals the script then reads.
    data_src = script_src.with_name(script_src.stem + "_data.lua")
    data_lua = (data_src.read_text() + "\n") if data_src.exists() else ""
    if data_lua:
        print(f"note: including generated data {data_src.name} "
              f"({len(data_lua)} bytes)")

    (work / "test.lua").write_text(
        (work / "symbols.lua").read_text()
        + "\n" + "\n".join(args_lua) + "\n"
        + (HERE / "harness" / "harness.lua").read_text()
        + "\n" + data_lua
        + "\n" + script_src.read_text())

    # --- run it
    #
    # FOUR coordinated timeout layers, innermost first. They must be ordered
    # so that Mesen's own timeout fires before anything kills it, because only
    # Mesen can flush the harness report and the save file on the way out. A
    # layer that fires early produces a truncated report, which the transport
    # correctly flags as incomplete but which tells us nothing useful.
    #
    #   1. Mesen      --timeout=N          N
    #   2. shell      timeout N+60         60 s of margin
    #   3. subprocess timeout=N+180        a further 120 s
    #   4. the harness's own frame budget, set by each script
    #
    # Mesen's --timeout is wall-clock SECONDS and defaults to 100, which is
    # what capped every long run before this was found. It is deliberately
    # absent from Mesen's own GetAvailableSwitches, so it does not appear in
    # --help; see docs/architecture/REFERENCE_EMULATOR.md section 8.
    mesen_timeout = a.timeout
    shell_timeout = a.timeout + 60
    started = time.time()
    cmd = [
        "docker", "run", "--rm", "--network", "none",
        "-v", f"{work}:/work:rw", a.image, "sh", "-c",
        f"timeout {shell_timeout} xvfb-run -a -s '-screen 0 1024x768x24' "
        f"/opt/mesen/Mesen --enableStdout --timeout={mesen_timeout} "
        "--testRunner /work/test.lua "
        "/work/rom.nes > /work/mesen.log 2>&1; echo $? > /work/exitcode"
    ]
    proc = run(cmd, timeout=a.timeout + 180)
    elapsed = time.time() - started

    code_file = work / "exitcode"
    code = int(code_file.read_text().strip()) if code_file.exists() else 255
    if not code_file.exists():
        print(proc.stdout + proc.stderr, file=sys.stderr)

    log_path = work / "mesen.log"
    log_text = log_path.read_text(errors="replace") if log_path.exists() else ""
    lines, meta, blobs, lua_exit, problems = decode_stdout(log_text)

    # The harness's own exit line and the process exit code must agree. A
    # mismatch means the process died before finishing, so the report is not a
    # complete account of the run and must not be read as one.
    if lua_exit is not None and lua_exit != code:
        problems.append(f"the harness reported exit {lua_exit} but the process "
                        f"exited {code}")
    if lua_exit is None and code not in (124, 255):
        problems.append("the harness never emitted its exit line, so the "
                        "report is incomplete")

    # Mode cross-check: what the script declared must match what it did.
    reported_mode = meta.get("mode_final") or meta.get("mode")
    if a.mode == "authentic":
        if reported_mode != "authentic":
            problems.append(f"--mode authentic but the harness reported "
                            f"{reported_mode!r}")
        if meta.get("mutating_calls") not in (None, "0"):
            problems.append(f"--mode authentic but {meta.get('mutating_calls')}"
                            f" mutating calls were made")
    elif reported_mode not in ("instrumented", "mixed"):
        problems.append(f"--mode instrumented but the harness reported "
                        f"{reported_mode!r}")

    sav = saves / "rom.sav"
    sav_bytes = sav.read_bytes() if sav.exists() else None
    sram = parse_sram_channel(sav_bytes) if sav_bytes else None
    sram_text, sram_png = None, None
    if sram:
        kind, payload = sram
        if kind == KIND_TEXT:
            sram_text = payload.decode("latin-1")
        elif kind == KIND_PNG:
            sram_png = payload

    if a.keep_nvram and sav_bytes is not None:
        dest = pathlib.Path(a.keep_nvram)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(sav_bytes)

    ok = (code == a.expect_exit) and not problems

    result = {
        "script": a.script,
        "declared_mode": a.mode,
        "reported_mode": reported_mode,
        "args": a.arg,
        "exit_code": code,
        "exit_meaning": EXIT_MEANING.get(code, "unexpected exit code"),
        "expected_exit": a.expect_exit,
        "ok": ok,
        "wall_clock_seconds": round(elapsed, 1),
        "timeouts": {
            "mesen_seconds": mesen_timeout,
            "shell_seconds": shell_timeout,
            "subprocess_seconds": a.timeout + 180,
        },
        "rom": str(rom),
        "rom_name": a.rom_name,
        "symbol_profile": a.symbols,
        "rom_sha256": hashlib.sha256(rom.read_bytes()).hexdigest(),
        "emulator": "Mesen 2.1.1 (containerised, reference configuration)",
        "evidence_class": ("emulation-verified, authentic execution"
                           if a.mode == "authentic" else
                           "emulation-verified, instrumented execution"),
        "meta": meta,
        "report_lines": lines,
        "checks": sum(1 for line in lines
                      if line.startswith(("PASS ", "FAIL "))),
        "failures": [line for line in lines if line.startswith("FAIL ")],
        "blobs": {k: {"bytes": len(v),
                      "crc32": f"{binascii.crc32(v) & 0xFFFFFFFF:08X}"}
                  for k, v in sorted(blobs.items())},
        "transport_problems": problems,
        "nvram_seeded_sha256": seeded_sha,
        "nvram_result_sha256": (hashlib.sha256(sav_bytes).hexdigest()
                                if sav_bytes is not None else None),
        "sram_channel": ("text" if sram_text else "png" if sram_png else None),
    }

    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{name}.json").write_text(json.dumps(result, indent=2) + "\n")
        if lines:
            (out / f"{name}.txt").write_text("\n".join(lines) + "\n")
        for blob_name, data in blobs.items():
            suffix = ".png" if data[:4] == b"\x89PNG" else ".bin"
            (out / f"{name}-{blob_name}{suffix}").write_bytes(data)
        if sram_png:
            (out / f"{name}-sram.png").write_bytes(sram_png)
        if sram is not None:
            # ALWAYS write the save-RAM payload as raw bytes. Writing it as
            # text re-encodes it: a latin-1 decode followed by pathlib's UTF-8
            # write turns every byte above 0x7F into two, which inflated an
            # 8,188-byte payload to 12,283 on disk and made a byte-for-byte
            # comparison against the stdout blob fail for no good reason. The
            # whole point of this channel is that it can be compared.
            (out / f"{name}-sram.bin").write_bytes(sram[1])
        if sram_text:
            (out / f"{name}-sram.txt").write_text(sram_text, encoding="latin-1")
        if a.keep_log:
            (out / f"{name}-mesen.log").write_text(log_text)

    if not a.quiet:
        print(f"[{name}] {a.mode}: exit {code} ({result['exit_meaning']}), "
              f"{result['checks']} checks, {len(result['failures'])} failed, "
              f"{result['wall_clock_seconds']}s")
        for line in lines:
            if line.startswith("FAIL"):
                print(f"   {line}")
        for blob_name, info in result["blobs"].items():
            print(f"   blob {blob_name}: {info['bytes']} bytes "
                  f"crc32={info['crc32']}")
        for p in problems:
            print(f"   TRANSPORT: {p}")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
