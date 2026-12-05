#!/usr/bin/env python3
"""Generate the reference Mesen settings file from the contract.

Writes config/reference-emulator/settings.json containing exactly the keys the
contract requires, plus the schema version Mesen needs in order not to show its
first-run wizard. Every other setting takes Mesen 2.1.1's own default, which the
contract records as a deliberate choice.

    python3 -I tools/container/build_reference_settings.py
"""
import argparse
import json
import pathlib
import sys


def set_path(root: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    node = root
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--contract",
                    default="config/reference-emulator/contract.json")
    ap.add_argument("--out", default="config/reference-emulator/settings.json")
    a = ap.parse_args()

    contract = json.loads(pathlib.Path(a.contract).read_text())
    emu = contract["emulator"]

    settings = {
        "_comment": (
            "GENERATED -- do not edit. Produced by "
            "tools/container/build_reference_settings.py from "
            "config/reference-emulator/contract.json. Keys not listed here take "
            "Mesen " + emu["version"] + "'s own defaults. The mere presence of "
            "this file also suppresses Mesen's modal first-run wizard, which "
            "otherwise blocks --testRunner indefinitely."),
        "Version": emu["settings_schema_version"],
        "ConfigUpgrade": emu["settings_config_upgrade"],
    }
    for item in contract["required_settings"]:
        set_path(settings, item["key"], item["value"])

    text = json.dumps(settings, indent=2, sort_keys=False) + "\n"
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists() or out.read_text() != text:
        out.write_text(text)
    print(f"wrote {out} with {len(contract['required_settings'])} pinned settings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
