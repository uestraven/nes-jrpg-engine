#!/usr/bin/env python3
"""Validate a Mesen settings file against the reference emulator contract.

Run before any acceptance test. Checks that every key the contract requires is
present with the required value, and that the file declares the pinned schema
version. Fails loudly rather than letting a test run against a configuration
that, say, has HD packs enabled or the sprite limit removed.

    python3 -I tools/container/validate_config.py \\
        --contract config/reference-emulator/contract.json \\
        --settings config/reference-emulator/settings.json
"""
import argparse
import json
import pathlib
import sys


def get_path(root, dotted):
    node = root
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None, False
        node = node[part]
    return node, True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--contract", required=True)
    ap.add_argument("--settings", required=True)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    contract = json.loads(pathlib.Path(a.contract).read_text())
    # Mesen writes its settings with a UTF-8 BOM.
    settings = json.loads(pathlib.Path(a.settings).read_text(encoding="utf-8-sig"))

    problems = []

    want_version = contract["emulator"]["settings_schema_version"]
    if settings.get("Version") != want_version:
        problems.append(f"Version is {settings.get('Version')!r}, "
                        f"expected {want_version!r}")

    checked = 0
    for item in contract["required_settings"]:
        key, want = item["key"], item["value"]
        got, present = get_path(settings, key)
        if not present:
            problems.append(f"{key} is missing (required: {want!r})")
            continue
        checked += 1
        if got != want:
            problems.append(f"{key} is {got!r}, required {want!r} "
                            f"-- {item['why']}")

    if problems:
        print("REFERENCE EMULATOR CONFIGURATION INVALID", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1

    if not a.quiet:
        print(f"reference emulator configuration valid: "
              f"{checked} pinned settings, schema {want_version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
