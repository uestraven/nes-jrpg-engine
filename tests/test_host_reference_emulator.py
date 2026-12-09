#!/usr/bin/env python3
"""HOST tests: the reference emulator contract, its generated settings file,
and the hygiene of the Mesen harness scripts.

None of these run an emulator. They check the things that would otherwise only
be noticed when a qualification run produced a quietly wrong answer:

  * the committed settings file still agrees with the contract, and is still
    exactly what the generator produces;
  * every setting the contract pins carries the reason it is pinned;
  * every harness script declares an execution mode before it runs, because an
    undeclared mode means no guard is installed and "nothing was written to
    emulated memory" becomes an unchecked claim;
  * the qualification orchestrator knows about every script that exists, so a
    script cannot be added and then silently never run.
"""
import importlib.util
import json
import pathlib
import re
import unittest

import support   # must come first: it puts tools/ on sys.path

REPO = pathlib.Path(__file__).resolve().parent.parent
REF = REPO / "config" / "reference-emulator"
CONTRACT = REF / "contract.json"
SETTINGS = REF / "settings.json"
CONTAINER = REPO / "tools" / "container"
HARNESS = CONTAINER / "harness"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HostReferenceContract(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads(CONTRACT.read_text())

    def test_the_contract_is_well_formed(self):
        for key in ("emulator", "container", "required_settings",
                    "verified_behaviour", "known_limitations"):
            self.assertIn(key, self.contract)

    def test_every_pinned_setting_says_why(self):
        """A pinned setting with no stated reason cannot be reviewed, and will
        eventually be changed by someone who cannot tell it mattered."""
        for item in self.contract["required_settings"]:
            self.assertIn("key", item)
            self.assertIn("value", item)
            self.assertIn("why", item, f"{item.get('key')!r} has no reason")
            self.assertGreater(len(item["why"]), 30,
                               f"{item['key']!r} has a token reason")

    def test_setting_keys_are_unique_and_dotted(self):
        keys = [i["key"] for i in self.contract["required_settings"]]
        self.assertEqual(len(keys), len(set(keys)), "a key is pinned twice")
        for key in keys:
            self.assertRegex(key, r"^[A-Za-z]+\.[A-Za-z0-9]+$", key)

    def test_the_topics_the_assignment_names_are_all_covered(self):
        """Region, CPU timing, the overclocking knobs, the sprite limit, HD
        packs, cheats and persistent memory each have to be pinned by name."""
        keys = {i["key"] for i in self.contract["required_settings"]}
        for required in (
            "Nes.Region",
            "Nes.PpuExtraScanlinesBeforeNmi",
            "Nes.PpuExtraScanlinesAfterNmi",
            "Nes.RemoveSpriteLimit",
            "Nes.AdaptiveSpriteLimit",
            "Nes.EnableHdPacks",
            "Nes.DisableFlashSaves",
            "Cheats.DisableAllCheats",
            "Emulation.RunAheadFrames",
        ):
            self.assertIn(required, keys)

    def test_the_archive_hash_matches_the_image_build(self):
        """The Dockerfile and the shell wrapper must pin the same archive the
        contract names, or the container is not the emulator the contract
        describes."""
        want = self.contract["emulator"]["archive_sha256"]
        self.assertEqual(len(want), 64)
        for path in (CONTAINER / "Dockerfile.mesen", CONTAINER / "mesen.sh"):
            self.assertIn(want, path.read_text(), f"{path.name} pins a "
                                                  f"different archive")

    def test_the_contract_records_the_test_runner_timeout(self):
        """Mesen's --testRunner times out after 100 wall-clock seconds unless
        --timeout=N is passed, and the switch is absent from Mesen's own
        --help. Anyone invoking Mesen without going through run.py will hit
        this, so the contract has to carry it."""
        text = " ".join(self.contract["known_limitations"])
        self.assertIn("--timeout=", text)
        self.assertIn("100 seconds", text)

    def test_the_driver_passes_the_test_runner_timeout(self):
        """The whole point of knowing the switch is that the driver uses it.
        A regression here silently caps every long run at 100 seconds again."""
        run_py = (CONTAINER / "run.py").read_text()
        self.assertIn("--timeout={mesen_timeout}", run_py)
        # The outer layers must be slower than Mesen's own timeout, or Mesen is
        # killed before it can flush its report.
        self.assertIn("shell_timeout = a.timeout + 60", run_py)

    def test_the_container_wrappers_pass_a_timeout(self):
        """mesen.sh runs Mesen directly, so it needs the switch too."""
        mesen_sh = (CONTAINER / "mesen.sh").read_text()
        self.assertIn("--timeout=", mesen_sh)
        probe = (CONTAINER / "ceiling_probe.sh").read_text()
        self.assertIn("--timeout=$MESEN_TIMEOUT", probe)


class HostReferenceSettings(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads(CONTRACT.read_text())
        self.settings = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))

    def test_the_committed_settings_satisfy_the_contract(self):
        validate = _load(CONTAINER / "validate_config.py", "validate_config")
        for item in self.contract["required_settings"]:
            got, present = validate.get_path(self.settings, item["key"])
            self.assertTrue(present, f"{item['key']} is missing")
            self.assertEqual(got, item["value"],
                             f"{item['key']}: {item['why']}")

    def test_the_settings_declare_the_pinned_schema_version(self):
        self.assertEqual(self.settings.get("Version"),
                         self.contract["emulator"]["settings_schema_version"])

    def test_the_settings_file_is_exactly_what_the_generator_produces(self):
        """The file is committed so a run needs no generation step. If it ever
        drifts from the contract, a reviewer reading the contract would be
        reading something the emulator does not use."""
        builder = _load(CONTAINER / "build_reference_settings.py",
                        "build_reference_settings")
        expected = {
            "_comment": self.settings["_comment"],
            "Version": self.contract["emulator"]["settings_schema_version"],
            "ConfigUpgrade": self.contract["emulator"]["settings_config_upgrade"],
        }
        for item in self.contract["required_settings"]:
            builder.set_path(expected, item["key"], item["value"])
        self.assertEqual(
            SETTINGS.read_text(encoding="utf-8-sig"),
            json.dumps(expected, indent=2, sort_keys=False) + "\n")

    def test_no_setting_is_pinned_in_the_file_that_the_contract_omits(self):
        """An extra setting in the file is a change nobody reviewed."""
        contract_keys = {i["key"] for i in self.contract["required_settings"]}
        found = []

        def walk(node, prefix):
            for key, value in node.items():
                if key.startswith("_") or key in ("Version", "ConfigUpgrade"):
                    continue
                path = f"{prefix}.{key}" if prefix else key
                if isinstance(value, dict):
                    walk(value, path)
                else:
                    found.append(path)

        walk(self.settings, "")
        self.assertEqual(sorted(found), sorted(contract_keys))


class HostHarnessHygiene(unittest.TestCase):
    # GENERATED DATA FILES ARE NOT SCRIPTS. Mesen's Lua sandbox has no
    # `require`, so run.py concatenates an optional `<script>_data.lua` ahead
    # of the script it belongs to -- which is how the transition
    # qualification gets route tables generated from the authored maps
    # instead of hand-written button sequences. Such a file declares no
    # execution mode and is run by no orchestrator entry, correctly: it is
    # data, and the script it is concatenated into is what carries the mode.
    DATA_SUFFIX = "_data.lua"

    def scripts(self):
        return sorted(p for p in HARNESS.glob("*.lua")
                      if p.name != "harness.lua"
                      and not p.name.endswith(self.DATA_SUFFIX))

    def data_files(self):
        return sorted(HARNESS.glob("*" + self.DATA_SUFFIX))

    def test_every_data_file_belongs_to_a_script(self):
        """A data file whose script was renamed would be concatenated into
        nothing and silently ignored, and the script that needed it would
        read a nil global."""
        for path in self.data_files():
            owner = path.name[:-len(self.DATA_SUFFIX)] + ".lua"
            self.assertTrue(
                (HARNESS / owner).exists(),
                f"{path.name} is data for {owner}, which does not exist")

    def test_the_driver_concatenates_data_files(self):
        src = (REPO / "tools" / "container" / "run.py").read_text()
        self.assertIn('script_src.stem + "_data.lua"', src,
                      "run.py no longer picks up generated data files, so a "
                      "script that reads one would see a nil global")

    def test_there_are_harness_scripts_to_check(self):
        self.assertGreater(len(self.scripts()), 5)

    def test_every_script_declares_an_execution_mode_before_running(self):
        """H.run installs no guard of its own; the mode call does. A script
        that calls H.run without H.mode would run unguarded, and its evidence
        could not be classified."""
        for path in self.scripts():
            text = path.read_text()
            mode = re.search(r'^H\.mode\("(authentic|instrumented)"\)',
                             text, re.MULTILINE)
            self.assertIsNotNone(mode, f"{path.name} never calls H.mode")
            run_at = text.index("H.run(")
            self.assertLess(mode.start(), run_at,
                            f"{path.name} calls H.run before H.mode")

    def test_no_script_shadows_a_harness_local(self):
        """The driver concatenates the harness and the script into one Lua
        chunk, so the harness's file-locals are in scope in the script. A
        script declaring its own `held1` would break controller input in a way
        that looks like a ROM fault."""
        reserved = ("held1", "held2", "lines", "failures", "mode", "finished",
                    "frameNow", "crcTable")
        for path in self.scripts():
            for name in reserved:
                self.assertNotRegex(
                    path.read_text(), rf"^\s*local\s+{name}\b",
                    f"{path.name} shadows the harness local {name!r}")

    def test_every_script_explains_its_mode_choice(self):
        """An execution mode chosen without a stated reason is how instrumented
        evidence ends up being cited as authentic."""
        for path in self.scripts():
            text = path.read_text()
            self.assertRegex(text, r"(?i)execution[ -]mode",
                             f"{path.name} does not explain its mode")

    def test_the_orchestrator_runs_every_qualification_script(self):
        """A qualification script that nothing invokes is not qualification."""
        orchestrator = (CONTAINER / "qualify.py").read_text()
        for path in self.scripts():
            if path.name.startswith("probe_") and path.name != "probe_api.lua":
                continue      # diagnostic probes are run by hand, by design
            if path.name.startswith("experiment_"):
                # Bounded architecture experiments are PRESERVED EVIDENCE, not
                # qualification. They answer a one-off question about the
                # hardware -- can the 8-pixel mask conceal a seam -- and they
                # were run once, before the production renderer existed.
                # Assignment 007-B section 2 requires their source and output
                # be kept; re-running them on every qualification would say
                # nothing about the ROM. They are still bound by the
                # instrumented-documentation rule below.
                continue
            self.assertIn(path.name, orchestrator,
                          f"{path.name} is never run by qualify.py")

    def test_the_instrumented_scripts_are_named_in_the_documentation(self):
        """Anything that modifies emulated hardware has to be findable."""
        doc = (REPO / "docs" / "architecture"
               / "REFERENCE_EMULATOR.md").read_text()
        for path in self.scripts():
            if 'H.mode("instrumented")' in path.read_text():
                self.assertIn(path.name, doc,
                              f"{path.name} is instrumented but undocumented")


if __name__ == "__main__":
    unittest.main()
