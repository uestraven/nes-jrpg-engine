#!/usr/bin/env python3
"""HOST tests: the map-authored NPC compiler. Assignment 010 §6 and §14.

Every way an authored NPC can be wrong is a BUILD FAILURE. §6 is explicit
that an authored population must never be silently truncated and that the
production authoring constraints which keep activation and rendering inside
the qualified capacity must themselves be validated.

Each case starts from the REAL authored map set and breaks exactly one thing,
so a rejection cannot be an accident of some other field being absent.
"""
import json
import sys
import pathlib
import re
import unittest

import support
import gen_world_assets as G   # noqa: E402  (support puts tools/ on sys.path)


def fresh():
    """The authored maps prepared exactly as the generator prepares them.

    Mirrors the generator's own sequence rather than a convenience wrapper:
    the ordering matters, because every cross-map and terrain check needs
    every grid to exist, and the NPC validator additionally needs the sprite
    set loaded so an authored appearance can be resolved to an index.
    """
    root = support.REPO / "assets" / "world"
    cfg = json.loads((support.REPO / "config" / "engine-demo.json").read_text())
    limits = cfg["world"]
    ts_names = sorted(p.stem for p in (root / "tilesets").glob("*.json"))
    ts = G.load_tileset(root, ts_names[0])
    tiles = G.parse_tile_sheet(root / ts["tile_sheet"])
    G.validate_tileset(ts, tiles)
    names = sorted(p.stem for p in (root / "maps").glob("*.json"))
    maps = [G.load_map(root, n) for n in names]
    maps.sort(key=lambda m: m["id"])
    for m in maps:
        m["_grid"] = G.validate_map(m, ts, limits)
    G.validate_transitions(maps, ts, limits)
    sprite_names = sorted(p.stem for p in (root / "sprites").glob("*.json"))
    return maps, ts, limits, sprite_names


class HostNpcCompilerValidation(unittest.TestCase):
    """§6: every malformed authored NPC is refused before ROM generation."""

    def setUp(self):
        self.maps, self.ts, self.limits, self.sprites = fresh()
        self.village = next(m for m in self.maps if m["_name"] == "village")

    def run_validator(self):
        G.validate_npcs(self.maps, self.ts, self.limits, self.sprites)

    def expect_rejected(self, because):
        with self.assertRaises(G.AssetError, msg=because) as caught:
            self.run_validator()
        return str(caught.exception)

    # ------------------------------------------------------------- the control

    def test_the_authored_population_is_accepted_as_it_stands(self):
        """THE CONTROL. If this failed, every rejection below would be
        satisfied by a validator that refuses everything."""
        self.run_validator()
        total = sum(len(m["_npcs"]) for m in self.maps)
        self.assertGreaterEqual(
            total, 8, "the demonstration should author a real population")
        populated = [m["_name"] for m in self.maps if m["_npcs"]]
        self.assertGreaterEqual(
            len(populated), 4,
            f"§13 wants a populated village, two interiors and an overworld; "
            f"only {populated} carry NPCs")

    # ----------------------------------------------------------- §6's checks

    def test_a_duplicate_authored_identity_is_rejected(self):
        self.village["npcs"][1]["name"] = self.village["npcs"][0]["name"]
        msg = self.expect_rejected("two NPCs sharing a name")
        self.assertIn("already used", msg)

    def test_an_unknown_appearance_is_rejected(self):
        self.village["npcs"][0]["appearance"] = "dragon"
        msg = self.expect_rejected("an appearance that is not compiled")
        self.assertIn("not a compiled sprite set", msg)

    def test_an_unsupported_behaviour_is_rejected(self):
        """§16 excludes advanced behaviour, so a map cannot ask for one the
        runtime does not implement."""
        self.village["npcs"][0]["behaviour"] = "patrol_route"
        msg = self.expect_rejected("a behaviour the runtime lacks")
        self.assertIn("not one the runtime", msg)

    def test_an_invalid_facing_is_rejected(self):
        self.village["npcs"][0]["facing"] = "widdershins"
        msg = self.expect_rejected("a bogus facing")
        self.assertIn("facing", msg)

    def test_a_position_outside_the_map_is_rejected(self):
        self.village["npcs"][0]["at"] = [99, 99]
        msg = self.expect_rejected("a position off the map")
        self.assertIn("outside", msg)

    def test_a_position_on_unwalkable_terrain_is_rejected(self):
        """INVALID TERRAIN PLACEMENT. An NPC inside a wall is stranded, the
        same failure a bad spawn causes -- and the compiler caught exactly
        this in my own first authoring attempt."""
        blocked = None
        for y, row in enumerate(self.village["_grid"]):
            for x, _mt in enumerate(row):
                if G._collision_of(self.ts, self.village["_grid"], x, y) \
                        != G.COLLISION["open"]:
                    blocked = [x, y]
                    break
            if blocked:
                break
        self.assertIsNotNone(blocked, "the village has no solid metatile")
        self.village["npcs"][0]["at"] = blocked
        msg = self.expect_rejected("an NPC inside terrain")
        self.assertIn("not open", msg)

    def test_an_unsupported_flag_is_rejected(self):
        """The runtime owns ACTIVE, VISIBLE and DRAWN per frame; authoring
        ACTIVE would let a map claim a slot the activation policy manages."""
        self.village["npcs"][0]["flags"] = ["active"]
        msg = self.expect_rejected("a runtime-owned flag, authored")
        self.assertIn("not authorable", msg)

    def test_a_misspelled_field_is_rejected_rather_than_ignored(self):
        self.village["npcs"][0]["behavior"] = "still"      # US spelling
        msg = self.expect_rejected("a misspelled field name")
        self.assertIn("unknown field", msg)

    def test_a_malformed_position_encoding_is_rejected(self):
        self.village["npcs"][0]["at"] = "3,1"
        msg = self.expect_rejected("a position that is not a pair")
        self.assertIn("expected", msg)

    def test_an_out_of_range_interaction_id_is_rejected(self):
        self.village["npcs"][0]["interact"] = 999
        msg = self.expect_rejected("an interaction id beyond a byte")
        self.assertIn("interact", msg)

    def test_two_npcs_on_one_metatile_are_rejected(self):
        """They would overlap exactly and one would be invisible."""
        self.village["npcs"][1]["at"] = list(self.village["npcs"][0]["at"])
        msg = self.expect_rejected("two NPCs on one tile")
        self.assertIn("already used", msg)

    def test_more_npcs_than_the_format_supports_are_rejected(self):
        """NOT TRUNCATED. §6 forbids silently shipping a map missing NPCs its
        author wrote down."""
        base = dict(self.village["npcs"][0])
        opens = [[x, y] for y, row in enumerate(self.village["_grid"])
                 for x, _mt in enumerate(row)
                 if G._collision_of(self.ts, self.village["_grid"], x, y)
                 == G.COLLISION["open"]]
        cap = G.MAX_NPCS_PER_MAP
        self.assertGreater(len(opens), cap, "not enough open tiles")
        self.village["npcs"] = [dict(base, at=o, name=f"n{i}")
                                for i, o in enumerate(opens[:cap + 1])]
        msg = self.expect_rejected(f"more than {cap} NPCs")
        self.assertIn("over the", msg)

    # ------------------------- the production authoring constraints, §6 and §4

    def test_a_population_that_could_overflow_the_slots_is_rejected(self):
        """§4: the capacity check must account for RETAINED NPCs, not only
        newly eligible ones, so it uses the wider retention window.

        Packing more than the table holds into one window would force the
        activation policy to refuse an ordinary NPC, which §4 does not permit
        as a gameplay outcome.
        """
        base = dict(self.village["npcs"][0])
        opens = [[x, y] for y, row in enumerate(self.village["_grid"])
                 for x, _mt in enumerate(row)
                 if G._collision_of(self.ts, self.village["_grid"], x, y)
                 == G.COLLISION["open"]]
        # The village is 16x15 -- smaller than the viewport -- so every tile
        # is inside every window. ENT_MAX + 1 of them must therefore fail.
        want = G.NPC_MAX_ACTIVE + 1
        self.assertGreaterEqual(len(opens), want)
        self.village["npcs"] = [
            dict(base, at=o, name=f"n{i}", behaviour="still")
            for i, o in enumerate(opens[:want])]

        # THE PRODUCTION SAFEGUARD FIRES FIRST, and that is the point: a map
        # this size is refused for exceeding the supported per-map capacity
        # before the retention-window sweep is ever consulted. This test used
        # to assert the window message, which was right while the sweep was
        # the only capacity constraint.
        msg = self.expect_rejected(f"{want} NPCs, over the production cap")
        self.assertIn("authored NPCs, over the", msg)
        self.assertIn("BOUNDED ACTIVATION", msg)

        # AND THE WINDOW SWEEP STILL WORKS on the experimental path: these
        # NPCs are clustered on one small map, so every camera position holds
        # all of them and the sweep rejects them too. Checking it here keeps
        # the experimental validation exercised, which §2 asks for.
        with self.assertRaises(G.AssetError) as caught:
            G.validate_npcs(self.maps, self.ts, self.limits, self.sprites,
                            allow_bounded=True)
        self.assertIn("retention window", str(caught.exception),
                      "with the production cap lifted, the retention-window "
                      "sweep should be what refuses a clustered population")

    def test_too_many_npcs_sharing_one_scanline_are_rejected(self):
        """§6 and §11: a 16x16 metasprite puts two sprites on each of its
        sixteen scanlines, so four metasprites reach the hardware's eight and
        the player is one of them. A fourth NPC band on one line would drop
        out."""
        row = self.village["npcs"][0]["at"][1]
        opens = [[x, row] for x in range(self.village["width"])
                 if G._collision_of(self.ts, self.village["_grid"], x, row)
                 == G.COLLISION["open"]]
        want = G.NPC_SCANLINE_NPCS + 1
        self.assertGreaterEqual(len(opens), want,
                                f"row {row} has too few open tiles")
        self.village["npcs"] = [
            dict(at=o, name=f"n{i}", facing="down", behaviour="still",
                 flags=["solid"]) for i, o in enumerate(opens[:want])]
        msg = self.expect_rejected(f"{want} NPCs on one metatile row")
        self.assertIn("scanline", msg)

    def test_a_vertical_pacer_reserves_a_wider_band_than_a_still_npc(self):
        """A vertical pacer's metasprite can cover rows its authored tile
        does not, so the scanline check must widen its band.

        REWRITTEN FOR THE TERRAIN-DERIVED ENVELOPE. This used to assert the
        band equalled `16 * (1 + 2 * PACE_ENVELOPE_METATILES)` -- the
        authored row widened by a fixed radius. That radius bounds nothing
        once steps can be refused (M1-D.3 measured a pacer's excursion
        growing under blocking), so the band is now the TERRAIN-REACHABLE
        column run, and the assertion is about that instead.
        """
        v = self.village
        # A column with a genuinely bounded open run, found rather than
        # assumed, so the test does not depend on one map's geometry.
        found = None
        for x in range(v["width"]):
            for y in range(v["height"]):
                if G._collision_of(self.ts, v["_grid"], x, y) \
                        != G.COLLISION["open"]:
                    continue
                e = G._npc_envelope({"at": [x, y], "behaviour": "pace_v"},
                                    v, self.ts)
                run = e[3] - e[1] + 1
                if 2 <= run <= 8:
                    found = ((x, y), run)
                    break
            if found:
                break
        self.assertIsNotNone(
            found, "the village has no column with a bounded open run, so "
                   "this test cannot say anything about widening")
        (x, y), run = found

        still = {"at": [x, y], "behaviour": "still", "index": 0,
                 "name": None}
        pacer = {"at": [x, y], "behaviour": "pace_v", "index": 0,
                 "name": None}
        lo_s, hi_s = G._npc_scanlines(still, v, self.ts)
        lo_p, hi_p = G._npc_scanlines(pacer, v, self.ts)

        self.assertEqual(hi_s - lo_s + 1, 16,
                         "a stationary NPC covers exactly its 16 scanlines")
        self.assertGreater(
            hi_p - lo_p, hi_s - lo_s,
            "a vertical pacer must reserve a wider scanline band than a "
            "stationary NPC, or the check would under-count it")
        self.assertEqual(
            hi_p - lo_p + 1, 16 * run,
            f"the band should be the whole terrain-reachable run of "
            f"{run} metatiles at column {x}, which is what actually bounds "
            f"the pacer")

    def test_a_horizontal_pacer_does_not_widen_its_scanline_band(self):
        """THE DISCRIMINATING CASE. A pace_h NPC never changes row, so its
        band is 16 scanlines however long its segment is. A check that
        widened every pacer would over-reserve and refuse valid maps."""
        v = self.village
        found = None
        for x in range(v["width"]):
            for y in range(v["height"]):
                if G._collision_of(self.ts, v["_grid"], x, y) \
                        != G.COLLISION["open"]:
                    continue
                e = G._npc_envelope({"at": [x, y], "behaviour": "pace_h"},
                                    v, self.ts)
                if e[2] - e[0] + 1 >= 2:
                    found = (x, y)
                    break
            if found:
                break
        self.assertIsNotNone(found, "no row with a multi-tile open run")
        x, y = found
        lo, hi = G._npc_scanlines(
            {"at": [x, y], "behaviour": "pace_h", "index": 0, "name": None},
            v, self.ts)
        self.assertEqual(hi - lo + 1, 16,
                         "a horizontal pacer stays on one metatile row, so "
                         "its scanline band must not widen")

    def test_the_envelope_refuses_to_guess_without_terrain(self):
        """A pacer's envelope cannot be derived from the record alone, and
        the function must say so rather than fall back to a radius -- a
        silent fallback is how the unsound bound would come back."""
        with self.assertRaises(G.AssetError) as caught:
            G._npc_envelope({"at": [3, 5], "behaviour": "pace_h"})
        self.assertIn("not a bound", str(caught.exception))
        # A stationary NPC needs no terrain and must still work.
        self.assertEqual(
            G._npc_envelope({"at": [3, 5], "behaviour": "still"}),
            (3, 5, 3, 5))

    # --------------------------------------------------- format authority, §5

    def test_the_npc_record_width_has_one_definition(self):
        """world.inc asserts NPC_BYTES against the generator's emitted
        NPC_BYTES_GEN at assembly time; this is the host-side half, so the
        failure names the cause instead of aborting ca65."""
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^NPC_BYTES\s*=\s*(\d+)", inc, re.M)
        self.assertIsNotNone(m, "NPC_BYTES is not declared in world.inc")
        self.assertEqual(int(m.group(1)), G.NPC_BYTES)

    def test_the_slot_table_size_has_one_definition(self):
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^ENT_MAX\s*=\s*(\d+)", inc, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(
            int(m.group(1)), G.NPC_MAX_ACTIVE,
            "the runtime slot table and the compiler's NPC_MAX_ACTIVE must "
            "agree, or the compiler would validate against the wrong "
            "capacity")

    def test_the_activation_and_retention_margins_differ(self):
        """With one boundary a camera resting on it would activate and
        deactivate the same NPC on alternate frames."""
        self.assertLess(
            G.NPC_ACTIVATE_MARGIN, G.NPC_RETAIN_MARGIN,
            "the retention margin must be wider than the activation margin, "
            "or there is no hysteresis and slots churn at the boundary")

    def test_the_map_format_version_was_bumped(self):
        """§5: an added header field must be versioned correctly."""
        cfg = json.loads(
            (support.REPO / "config" / "engine-demo.json").read_text())
        self.assertGreaterEqual(
            cfg["world"]["map_format_version"], 4,
            "the NPC list added header bytes, so the format version must "
            "have been bumped")
        self.assertEqual(
            G.MAP_HEADER_BYTES, 23,
            "format 4's header is 23 bytes: 20 for format 3 plus the NPC "
            "pointer and count")


if __name__ == "__main__":
    unittest.main()


class HostNpcProductionCapacity(unittest.TestCase):
    """The compiler refuses a map authoring more NPCs than production supports.

    Assignment 010's final review §2 and §3. The supported production policy
    is instantiate-all with at most `NPC_MAX_ACTIVE` authored NPCs per map; a
    larger population would need the bounded activation tier, which is
    implemented and NOT qualified.

    THE POINT OF §3's TEST IS THAT THE OLD CHECK WOULD HAVE ACCEPTED IT.
    Before this safeguard the only capacity constraint was the
    retention-window sweep: it refused a map only if more than the table's
    worth of definitions could be inside the window AT ONE CAMERA POSITION.
    Nine NPCs spread far enough apart satisfy that sweep and still exceed the
    slot table, so the sweep alone would have let the map through and the
    engine would have selected the unqualified tier at runtime.
    """

    # The generator is imported at module scope as G; bound here so the
    # methods below read the same way as the other class in this file.
    G = G

    def spread_npcs(self, m, ts, count):
        """`count` NPCs on a large map, spread so no window holds them all.

        Placed on distinct metatile rows far apart, which also keeps each one
        in its own scanline band so the scanline constraint cannot be what
        rejects the map.
        """
        G = self.G
        opens = {}
        for y, row in enumerate(m["_grid"]):
            for x, _mt in enumerate(row):
                if G._collision_of(ts, m["_grid"], x, y) \
                        == G.COLLISION["open"]:
                    opens.setdefault(y, []).append(x)
        rows = sorted(opens)
        # Rows spaced widely, and x alternating between the far edges.
        step = max(1, len(rows) // count)
        out = []
        for i in range(count):
            y = rows[min(i * step, len(rows) - 1)]
            xs = opens[y]
            x = xs[0] if i % 2 == 0 else xs[-1]
            out.append({"name": f"s{i}", "at": [x, y], "facing": "down",
                        "behaviour": "still", "flags": ["solid"]})
        return out

    def big_map(self, maps):
        """The largest map, so the spread actually has room."""
        return max(maps, key=lambda m: m["width"] * m["height"])

    def test_nine_spatially_distributed_npcs_are_rejected(self):
        """§3: rejected even though the retention-window sweep accepts it."""
        maps, ts, limits, sprites = fresh()
        m = self.big_map(maps)
        n = self.G.NPC_MAX_ACTIVE + 1
        m["npcs"] = self.spread_npcs(m, ts, n)
        self.assertEqual(len(m["npcs"]), n)

        with self.assertRaises(self.G.AssetError) as caught:
            self.G.validate_npcs(maps, ts, limits, sprites)
        msg = str(caught.exception)
        self.assertIn("authored NPCs, over the", msg)
        self.assertIn("BOUNDED ACTIVATION", msg,
                      "the error must tell the author why, not just that")
        self.assertIn("NOT truncated", msg,
                      "the error must say the population is not silently cut")

    def test_the_retention_window_sweep_alone_would_have_accepted_it(self):
        """THE CONTROL FOR THE TEST ABOVE. Without it, the nine-NPC rejection
        could be the old sweep firing rather than the new safeguard, and the
        test would prove nothing about the safeguard at all.

        Run with the experimental tier allowed, the same nine-NPC map must
        pass: the sweep finds no camera position holding more than the table.
        """
        maps, ts, limits, sprites = fresh()
        m = self.big_map(maps)
        m["npcs"] = self.spread_npcs(m, ts, self.G.NPC_MAX_ACTIVE + 1)
        # allow_bounded=True is the explicitly isolated development path §2
        # permits; nothing in the build uses it.
        self.G.validate_npcs(maps, ts, limits, sprites, allow_bounded=True)
        worst = m["_npc_worst_window"]
        self.assertLessEqual(
            worst, self.G.NPC_MAX_ACTIVE,
            f"the spread put {worst} NPCs in one retention window, so the "
            f"sweep would have rejected this map and the test above does not "
            f"demonstrate the safeguard. Spread them further apart.")

    def test_eight_npcs_remain_authorable(self):
        """§3: the supported maximum must still build."""
        maps, ts, limits, sprites = fresh()
        m = self.big_map(maps)
        m["npcs"] = self.spread_npcs(m, ts, self.G.NPC_MAX_ACTIVE)
        self.G.validate_npcs(maps, ts, limits, sprites)
        self.assertEqual(len(m["_npcs"]), self.G.NPC_MAX_ACTIVE)

    def test_the_shipped_maps_are_all_within_the_production_capacity(self):
        """The authored demonstration must not rely on the experimental tier."""
        maps, ts, limits, sprites = fresh()
        self.G.validate_npcs(maps, ts, limits, sprites)
        for m in maps:
            self.assertLessEqual(
                len(m["_npcs"]), self.G.NPC_MAX_ACTIVE,
                f"{m['_name']!r} authors {len(m['_npcs'])} NPCs, over the "
                f"production capacity")

    def test_the_format_capacity_and_the_production_capacity_are_distinct(self):
        """§2: the distinction must be preserved, not collapsed. Conflating
        them would either cap the format at eight -- forcing a format change
        to qualify bounded activation later -- or let the production
        safeguard drift up to the format's limit."""
        self.assertGreater(
            self.G.MAX_NPCS_PER_MAP, self.G.NPC_MAX_ACTIVE,
            "the format's representational capacity should exceed the "
            "supported production capacity")
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^ENT_MAX\s*=\s*(\d+)", inc, re.M)
        self.assertEqual(
            int(m.group(1)), self.G.NPC_MAX_ACTIVE,
            "the production capacity must be the runtime slot table, which is "
            "the authoritative existing constant")


class HostNpcPlacementProtection(unittest.TestCase):
    """§7: an authored population may not obstruct an essential tile or
    disconnect an essential route.

    TWO HAZARDS, kept apart because they are not equally bad. A solid NPC
    whose behaviour never moves it holds its tile for the life of the scene,
    so a door under one is permanently dead. A solid pacer USUALLY only
    delays the player -- but it is refused on the conservative ground that it
    CANNOT BE ASSUMED TO VACATE, because M1-D.3 measured that a pacer can be
    PINNED and then holds its tile indefinitely. The rejection message says
    so, and a test below asserts it never claims a pacer vacates.
    """

    def setUp(self):
        self.maps, self.ts, self.limits, self.sprites = fresh()
        self.village = next(m for m in self.maps if m["_name"] == "village")
        self.overworld = next(m for m in self.maps if m["_name"] == "overworld")

    def run_validator(self):
        G.validate_npcs(self.maps, self.ts, self.limits, self.sprites)

    def expect_rejected(self, because):
        with self.assertRaises(G.AssetError, msg=because) as caught:
            self.run_validator()
        return str(caught.exception)

    def npc(self, at, behaviour="still", solid=True, name="probe"):
        return {"name": name, "at": list(at), "facing": "down",
                "behaviour": behaviour,
                "flags": ["solid"] if solid else [], "interact": 0}

    # ------------------------------------------------------------- the control

    def test_the_shipped_maps_all_pass_the_placement_checks(self):
        """THE CONTROL. Without it every rejection below would be satisfied
        by a validator that refuses every population."""
        self.run_validator()
        prot = G._protected_tiles(self.village, self.maps)
        self.assertIn(tuple(self.village["spawn"]), prot)
        self.assertGreaterEqual(
            len(prot), 4,
            f"the village should have a spawn, three triggers and the entry "
            f"tiles pointing back at it; found {sorted(prot)}")

    def test_protected_tiles_include_entries_authored_in_other_maps(self):
        """An entry tile BELONGS to this map but is authored in whichever map
        points here, so gathering them from this map alone would miss every
        one of them."""
        prot = G._protected_tiles(self.village, self.maps)
        entries = [t for t, what in prot.items() if "entry" in what]
        self.assertTrue(
            entries,
            "no entry tile was attributed to the village, so an NPC could be "
            "authored exactly where the player arrives")
        for t in entries:
            self.assertNotIn(
                t, [tuple(tr["at"]) for tr in self.village["_transitions"]],
                f"{t} was classified as an entry but is this map's own "
                f"trigger")

    # --------------------------------------------- permanent obstruction

    def test_a_solid_still_npc_on_the_spawn_tile_is_rejected(self):
        self.village["npcs"].append(self.npc(self.village["spawn"]))
        msg = self.expect_rejected("a still NPC standing on the spawn")
        self.assertIn("spawn", msg)
        self.assertIn("never moves", msg)

    def test_a_solid_still_npc_on_a_transition_trigger_is_rejected(self):
        trig = self.village["_transitions"][0]["at"]
        self.village["npcs"].append(self.npc(trig))
        msg = self.expect_rejected("a still NPC standing on a door")
        self.assertIn("trigger", msg)

    def test_a_solid_still_npc_on_a_destination_entry_tile_is_rejected(self):
        """The tile the player ARRIVES on, authored in the other map. A
        stationary NPC there means arriving on top of it."""
        prot = G._protected_tiles(self.village, self.maps)
        entry = next(t for t, what in prot.items() if "entry" in what)
        self.village["npcs"].append(self.npc(entry))
        msg = self.expect_rejected("a still NPC on an arrival tile")
        self.assertIn("entry tile", msg)

    def test_an_anim_npc_counts_as_stationary(self):
        """`anim` animates but never moves, so it obstructs permanently --
        the hazard is movement, not animation."""
        trig = self.village["_transitions"][1]["at"]
        self.village["npcs"].append(self.npc(trig, behaviour="anim"))
        msg = self.expect_rejected("an anim NPC standing on a door")
        self.assertIn("never moves", msg)

    # --------------------------------------------- transient obstruction

    def test_a_pacers_terrain_segment_over_a_protected_tile_is_rejected(self):
        """§4: a pacer whose TERRAIN-REACHABLE SEGMENT can reach a protected
        tile is refused, because a pacer cannot be assumed to vacate.

        THE PROBE IS SEARCHED FOR BY SEGMENT, NOT BY DISTANCE. The earlier
        version placed a pacer `PACE_ENVELOPE_METATILES` away from a trigger
        and expected a rejection; under the terrain rule that placement is
        correctly ACCEPTED when a wall stands between the two. On the village
        a pacer at (1,5) is confined to (0,5)-(1,5) by the house wall at
        column 2 and cannot reach the door at (4,5) at all -- so the old
        test's premise was simply false once the bound became sound.
        """
        found = None
        for m in self.maps:
            prot = G._protected_tiles(m, self.maps)
            for y in range(m["height"]):
                for x in range(m["width"]):
                    if (x, y) in prot:
                        continue
                    if G._collision_of(self.ts, m["_grid"], x, y) \
                            != G.COLLISION["open"]:
                        continue
                    for beh in ("pace_h", "pace_v"):
                        e = G._npc_envelope({"at": [x, y], "behaviour": beh},
                                            m, self.ts)
                        seg = {(a, b)
                               for a in range(e[0], e[2] + 1)
                               for b in range(e[1], e[3] + 1)}
                        hit = seg & set(prot)
                        if hit:
                            found = (m, (x, y), beh, sorted(hit)[0], e)
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                break

        self.assertIsNotNone(
            found,
            "no tile on any map has a pacer segment reaching a protected "
            "tile, so this rejection cannot be exercised by the authored "
            "geometry and the rule is UNVERIFIED")
        m, at, beh, tile, env = found
        m["npcs"].append(self.npc(at, behaviour=beh))
        msg = self.expect_rejected(
            f"a {beh} NPC at {at}, segment {env}, reaching {tile}")
        self.assertIn("TERRAIN-REACHABLE SEGMENT", msg)
        self.assertIn("CANNOT BE ASSUMED TO VACATE", msg)
        self.assertNotIn(
            "vacates every tile", msg,
            "the message still claims a pacer vacates, which §4 "
            "specifically rejects")

    def test_a_pacer_clear_of_every_protected_tile_is_accepted(self):
        """THE PERMISSIVE-SIDE CONTROL for the rejection above.

        Searches every map for one placement a solid pacer may legitimately
        take and asserts that at least one exists. Written as a search rather
        than a fixed coordinate because a fixed one skipped on the village's
        geometry, and a skipped control is no control -- the authoritative
        gate requires zero skips for exactly this reason.
        """
        placed = None
        for m in self.maps:
            prot = G._protected_tiles(m, self.maps)
            r = G.PACE_ENVELOPE_METATILES
            for y in range(m["height"]):
                for x in range(m["width"]):
                    if (x, y) in prot:
                        continue
                    if G._collision_of(self.ts, m["_grid"], x, y) \
                            != G.COLLISION["open"]:
                        continue
                    span = {(x + d, y) for d in range(-r, r + 1)}
                    if span & set(prot):
                        continue
                    maps, ts, limits, sprites = fresh()
                    mm = next(q for q in maps if q["_name"] == m["_name"])
                    mm["npcs"].append(self.npc((x, y), behaviour="pace_h"))
                    try:
                        G.validate_npcs(maps, ts, limits, sprites)
                    except G.AssetError:
                        continue
                    placed = (m["_name"], (x, y))
                    break
                if placed:
                    break
            if placed:
                break
        self.assertIsNotNone(
            placed,
            "no map admits a single additional solid pacer anywhere, so the "
            "placement rules refuse every pacer and the rejections above "
            "prove nothing")

    # ----------------------------------------------------- non-solid NPCs

    def test_a_non_solid_npc_on_a_trigger_is_rejected_as_presentation(self):
        """§7: a non-solid NPC must NOT be treated as a solid obstacle. It is
        still refused on a door -- the player would walk through a figure
        standing in it -- but for a different reason, and the message has to
        say so or the author will move the wrong thing."""
        trig = self.village["_transitions"][0]["at"]
        self.village["npcs"].append(self.npc(trig, solid=False))
        msg = self.expect_rejected("a non-solid NPC in a doorway")
        self.assertIn("non-solid", msg)
        self.assertIn("presentation", msg)
        self.assertNotIn("never moves", msg)

    def test_a_non_solid_npc_beside_a_trigger_is_accepted(self):
        """THE DISCRIMINATING CASE: a non-solid NPC adjacent to a door is
        fine, because it obstructs nothing. A validator that treated it as
        solid would refuse this, and the rejection test above would still
        pass -- so this is what separates the two rules.

        Searched, not fixed, so it can never skip.
        """
        placed = None
        for m in self.maps:
            prot = G._protected_tiles(m, self.maps)
            trigs = sorted(t for t, w in prot.items() if "trigger" in w)
            for trig in trigs:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    cand = (trig[0] + dx, trig[1] + dy)
                    if not (0 <= cand[0] < m["width"]
                            and 0 <= cand[1] < m["height"]):
                        continue
                    if cand in prot:
                        continue
                    if G._collision_of(self.ts, m["_grid"],
                                       cand[0], cand[1]) \
                            != G.COLLISION["open"]:
                        continue
                    maps, ts, limits, sprites = fresh()
                    mm = next(q for q in maps if q["_name"] == m["_name"])
                    mm["npcs"].append(
                        self.npc(cand, solid=False, behaviour="anim"))
                    try:
                        G.validate_npcs(maps, ts, limits, sprites)
                    except G.AssetError:
                        continue
                    placed = (m["_name"], trig, cand)
                    break
                if placed:
                    break
            if placed:
                break
        self.assertIsNotNone(
            placed,
            "no non-solid NPC may be authored adjacent to any trigger on any "
            "map, which means non-solid NPCs ARE being treated as solid "
            "obstacles -- the opposite of what §7 requires")

    def test_a_non_solid_npc_may_share_a_row_with_anything(self):
        """Solidity is read from the flag and from nothing else -- never
        inferred from behaviour, appearance or position."""
        self.assertFalse(
            G._npc_is_solid({"flag_bits": 0, "behaviour": "still"}))
        self.assertTrue(
            G._npc_is_solid({"flag_bits": G.NPC_FLAGS["solid"],
                             "behaviour": "still"}))
        self.assertFalse(G._npc_moves({"behaviour": "anim"}))
        self.assertTrue(G._npc_moves({"behaviour": "pace_h"}))

    # ------------------------------------------------- route connectivity

    def test_stationary_npcs_that_cut_the_only_route_are_rejected(self):
        """§7: "Verify that solid stationary NPC placement does not
        disconnect essential routes."

        THE CHOKEPOINT IS SEARCHED FOR, across every map, rather than
        assumed. The first version plugged the village's row-7 fence gap --
        which contains the spawn tile, so the population was refused by the
        permanent-obstruction rule before connectivity was ever consulted,
        and the test would have passed with the connectivity check deleted.

        A usable chokepoint is a walkable tile that is NOT itself protected
        and whose removal cuts a protected tile off from the spawn.
        """
        target = None
        for m in self.maps:
            prot = G._protected_tiles(m, self.maps)
            origin = tuple(m["spawn"])
            open_tiles = {
                (x, y)
                for y in range(m["height"]) for x in range(m["width"])
                if G._collision_of(self.ts, m["_grid"], x, y)
                == G.COLLISION["open"]
            }
            before = G._flood(open_tiles, origin)
            goals = [t for t in prot if t in before and t != origin]
            if not goals:
                continue
            for goal in sorted(goals):
                for cut in sorted(G._cut_tiles(open_tiles, origin, goal)):
                    if cut in prot:
                        continue    # refused by the permanent rule first
                    target = (m, cut, goal)
                    break
                if target:
                    break
            if target:
                break

        self.assertIsNotNone(
            target,
            "no map has a single unprotected chokepoint on an essential "
            "route, so this check cannot be exercised by the authored "
            "geometry -- the connectivity rule is UNVERIFIED")
        m, cut, goal = target
        m["npcs"] = [n for n in (m.get("npcs") or [])]
        m["npcs"].append(self.npc(cut, name="plug"))
        msg = self.expect_rejected(
            f"a still NPC at {cut}, the only route to {goal} in "
            f"{m['_name']!r}")
        self.assertIn("essential route", msg)
        self.assertIn(str(goal), msg)

    def test_a_pacer_is_a_permanent_obstacle_for_connectivity(self):
        """THE REVERSED DECISION, pinned so it cannot drift back.

        An earlier version of this file asserted the opposite -- that the
        connectivity check *ignores* pacers, on the reasoning that a pacer
        always vacates. The final review's §4 rejects that reasoning
        outright: "Moving NPCs cannot be assumed to vacate a tile merely
        because their behavior classification is PACE or PACE_V." A pacer
        pinned between the player and a wall has no legal step either way.

        So every tile of a solid pacer's terrain-reachable segment counts as
        possibly occupied.
        """
        v = self.village
        G.validate_npcs(self.maps, self.ts, self.limits, self.sprites)
        pacers = [n for n in v["_npcs"]
                  if G._npc_is_solid(n) and G._npc_moves(n)]
        self.assertTrue(pacers, "the village should author a solid pacer")
        for n in pacers:
            seg = G._segment_of(n, v, self.ts)
            self.assertGreater(
                len(seg), 1,
                f"the pacer at {n['at']} has a single-tile segment, so this "
                f"test cannot distinguish the two policies")
            self.assertIn(tuple(n["at"]), seg)

    def test_a_moving_solid_npc_that_cuts_an_essential_passage_is_rejected(
            self):
        """§5: "A moving solid NPC could obstruct an essential passage."

        CHECKED AS TWO CLAIMS, because the authored geometry will not
        isolate it as one. Every chokepoint on every shipped map that a
        pacer could occupy ALSO has its segment reaching a protected tile,
        so the protected-tile rule always fires first and no placement
        exists that would exercise the connectivity message alone. Saying
        so is better than building a synthetic map to make a message
        appear.

        So: (1) a pacer in a chokepoint is refused, whichever rule catches
        it; and (2) the connectivity machinery does classify that pacer's
        segment as cutting the route, which is the substantive claim.
        """
        target = None
        for m in self.maps:
            prot = G._protected_tiles(m, self.maps)
            origin = tuple(m["spawn"])
            open_tiles = {
                (x, y)
                for y in range(m["height"]) for x in range(m["width"])
                if G._collision_of(self.ts, m["_grid"], x, y)
                == G.COLLISION["open"]
            }
            before = G._flood(open_tiles, origin)
            goals = [t for t in prot if t in before and t != origin]
            cuts = set()
            for goal in goals:
                cuts |= G._cut_tiles(open_tiles, origin, goal)
            for cut in sorted(cuts - set(prot)):
                target = (m, cut, open_tiles, origin, goals)
                break
            if target:
                break

        self.assertIsNotNone(
            target, "no map has an unprotected chokepoint on an essential "
                    "route at all")
        m, cut, open_tiles, origin, goals = target

        # ---- claim 2 first: the segment genuinely cuts the route ----
        beh = "pace_h"
        seg = G._segment_of({"at": list(cut), "behaviour": beh},
                            m, self.ts)
        after = G._flood(open_tiles - seg, origin)
        cut_off = [g for g in goals if g in G._flood(open_tiles, origin)
                   and g not in after and g not in seg]
        self.assertTrue(
            cut_off or any(g in seg for g in goals),
            f"a {beh} NPC at {cut} -- a chokepoint on an essential route -- "
            f"has segment {sorted(seg)} which neither contains nor cuts off "
            f"any protected tile, so the connectivity rule would not "
            f"classify it as obstructing")

        # ---- claim 1: it is refused ----
        m["npcs"].append(self.npc(cut, behaviour=beh))
        msg = self.expect_rejected(f"a {beh} NPC in the chokepoint at {cut}")
        self.assertTrue(
            "essential route" in msg or "TERRAIN-REACHABLE SEGMENT" in msg,
            f"the rejection cited neither the route nor the segment: {msg}")

    def test_the_new_rule_catches_what_the_old_radius_missed(self):
        """§5: "A pacer could reach a protected tile beyond the old measured
        radius."

        THE REGRESSION CASE, and it is the shipped village's own history.
        The merchant was authored at (2,9) on the full-width path row, whose
        open run is (0,9)-(15,9). The village's arrival tile from the
        overworld is (8,9) -- SIX metatiles away, twice
        PACE_ENVELOPE_METATILES, so the old radius check accepted it. The
        pacer could have been standing on the tile the player arrives on.
        """
        v = self.village
        merchant = next(n for n in v["npcs"] if n.get("name") == "merchant")
        prot = G._protected_tiles(v, self.maps)
        entry = next(t for t, w in prot.items() if "entry" in w)

        # Put it back where it was and confirm the rule now refuses it.
        merchant["at"] = [2, 9]
        e = G._npc_envelope({"at": [2, 9], "behaviour": "pace_h"},
                            v, self.ts)
        distance = abs(entry[0] - 2)
        self.assertGreater(
            distance, G.PACE_ENVELOPE_METATILES,
            f"{entry} is only {distance} metatiles from (2,9), within the "
            f"old radius of {G.PACE_ENVELOPE_METATILES}, so this is not a "
            f"case the old check would have missed")
        self.assertTrue(
            e[0] <= entry[0] <= e[2] and e[1] <= entry[1] <= e[3],
            f"the terrain segment {e} does not reach {entry}, so the "
            f"premise of this test is wrong")
        msg = self.expect_rejected(
            f"the historical merchant placement, {distance} metatiles from "
            f"the arrival tile")
        self.assertIn("TERRAIN-REACHABLE SEGMENT", msg)

    def test_a_drifting_vertical_pacer_is_counted_for_scanlines(self):
        """§5: "A drifting vertical pacer could invalidate the previous
        scanline estimate."

        A pace_v NPC's band is its whole terrain-reachable column run, so a
        long run can contend for scanlines the old radius-based band never
        reached. Placed with enough company to cross the three-band limit.
        """
        found = None
        for m in self.maps:
            prot = set(G._protected_tiles(m, self.maps))
            for x in range(m["width"]):
                for y in range(m["height"]):
                    if (x, y) in prot:
                        continue
                    if G._collision_of(self.ts, m["_grid"], x, y) \
                            != G.COLLISION["open"]:
                        continue
                    e = G._npc_envelope({"at": [x, y], "behaviour": "pace_v"},
                                        m, self.ts)
                    run = e[3] - e[1] + 1
                    if run > 1 + 2 * G.PACE_ENVELOPE_METATILES:
                        found = (m, (x, y), run)
                        break
                if found:
                    break
            if found:
                break
        self.assertIsNotNone(
            found,
            f"no column anywhere has an open run longer than the old "
            f"radius-based band of {1 + 2 * G.PACE_ENVELOPE_METATILES} "
            f"metatiles, so a drifting vertical pacer could not invalidate "
            f"the old estimate and this case is moot")
        m, at, run = found
        lo, hi = G._npc_scanlines(
            {"at": list(at), "behaviour": "pace_v", "index": 0,
             "name": None}, m, self.ts)
        old_band = 16 * (1 + 2 * G.PACE_ENVELOPE_METATILES)
        self.assertGreater(
            hi - lo + 1, old_band,
            f"a pace_v NPC at {at} spans {run} metatiles of terrain but its "
            f"band is only {hi - lo + 1} scanlines, which is not more than "
            f"the {old_band} the old radius reserved -- the scanline check "
            f"is still using the unsound bound")


class HostWorldAccessibility(unittest.TestCase):
    """The connected world: every environment whole, every NPC approachable.

    THIS IS THE CHECK THAT WAS MISSING FOR FOUR MILESTONES. The overworld's
    river ran `W~~W` down columns 14-17 on all thirty rows with no crossing
    anywhere, so the authored terrain was TWO connected components of 343 and
    338 walkable metatiles -- and both entries, the spawn (8,8) and the village
    arrival (8,15), were in the western one. Half that map had never been
    reached by a player, a test or a measurement. The two NPCs recorded as
    "unreachable" were simply on the far side.

    A PER-TILE WALKABILITY CHECK CANNOT SEE THIS, and the compiler's existing
    validators could not either: they ask whether an *essential* tile stays
    connected to the spawn, which was true, rather than whether the whole map
    does. These tests ask the second question, and they ask it as map
    arithmetic, so they run in milliseconds and need no emulator.

    Assignment 013 §7. `tools/break_river_barrier.py` is the negative control.
    """

    @classmethod
    def setUpClass(cls):
        cls.maps, cls.ts, cls.limits, sprites = fresh()
        # VALIDATE THE NPCs, which `fresh()` does NOT do. This is what
        # populates `_npcs`, `flag_bits` and the derived envelopes; without
        # it `m.get("_npcs")` is absent and every NPC loop below iterates
        # NOTHING. The approachability test passed vacuously until the river
        # negative control failed to break it -- "do not believe a control
        # that passes" caught this one, which is the fifth vacuous test this
        # project has found that way.
        G.validate_npcs(cls.maps, cls.ts, cls.limits, sprites)
        cls.by_name = {m["_name"]: m for m in cls.maps}

    # ------------------------------------------------------------------ helpers
    #: The four maps that are PLACES. `palette_demo` is M1-B's attribute test
    #: pattern and `expanse` is M1-C's streaming fixture; both are reachable
    #: only through the diagnostic selector and must stay that way, so neither
    #: belongs in a connectivity claim about the demonstration world.
    WORLD = ("village", "overworld", "interior", "storeroom")

    def open_tiles(self, m):
        return {(x, y)
                for y in range(m["height"])
                for x in range(m["width"])
                if G._collision_of(self.ts, m["_grid"], x, y)
                == G.COLLISION["open"]}

    def entries(self, m):
        """Every tile a player can legitimately come to stand on from outside:
        the authored spawn, plus every arrival tile authored in another map."""
        out = {tuple(m["spawn"])}
        for other in self.maps:
            for tr in other.get("_transitions") or []:
                if tr["to_id"] == m["id"]:
                    out.add(tuple(tr["enter"]))
        return out

    def blocked_by_npcs(self, m):
        """Every tile a solid authored NPC holds for the LIFE of the scene.

        STATIONARY SOLID NPCs ONLY, and this test therefore establishes
        CANDIDATE accessibility, not a guarantee. `world_routes`'
        `route_obstacles` sets out the four claims that must be kept apart;
        the conservative essential-route GUARANTEE is the compiler's
        `_validate_npc_placement`, which uses a pacer's whole terrain segment
        and states that a pacer CANNOT BE ASSUMED TO VACATE. Nothing here
        weakens that.

        A PACER IS NOT MERELY A DELAY. M1-D.3 measured that `behaviour`
        commits the reversed facing before `can_step`, so a refusal shifts
        the oscillation window instead of cancelling out, and a pacer can be
        PINNED against a wall with the player on the other side -- after
        which it holds its tile indefinitely and can deny a route.

        Blocking whole segments here said o1 at (3,27) was unapproachable.
        It is not: o4 is a `pace_h` NPC at (8,20) whose terrain segment is
        the maximal open run on row 20, which is the ENTIRE WIDTH of the
        western half -- so treating it as a wall severed everything below
        row 20 from both entries. The integrated traversal confirms the
        opposite by walking past the village merchant, with twelve refused
        steps recorded as the delay they are.

        So this is exactly `world_routes.parked_tiles`' rule, derived here
        from the compiled population rather than the raw JSON because that is
        what carries `flag_bits`.
        """
        return {tuple(npc["at"]) for npc in m.get("_npcs") or []
                if G._npc_is_solid(npc) and not G._npc_moves(npc)}

    def approach_tiles(self, m, npc, free):
        return [t for t in ((npc["at"][0], npc["at"][1] - 1),
                            (npc["at"][0], npc["at"][1] + 1),
                            (npc["at"][0] - 1, npc["at"][1]),
                            (npc["at"][0] + 1, npc["at"][1]))
                if t in free]

    # ------------------------------------------------------------------- tests
    def test_every_world_map_is_one_connected_component_from_its_entries(self):
        """Terrain connectivity: no walkable tile is stranded.

        Flooded from EVERY entry, not just the spawn, because an arrival tile
        is a way into a map too -- and in the overworld the two differ.
        """
        bad = {}
        for name in self.WORLD:
            m = self.by_name[name]
            free = self.open_tiles(m)
            seen = set()
            for e in self.entries(m):
                seen |= G._flood(free, e)
            if seen != free:
                comps = []
                rest = set(free)
                while rest:
                    c = G._flood(rest, next(iter(sorted(rest))))
                    comps.append(len(c))
                    rest -= c
                bad[name] = (len(seen), len(free), sorted(comps, reverse=True))
        self.assertEqual(
            bad, {},
            "these maps have walkable terrain no player can ever stand on "
            "(reachable, walkable, component sizes): " + repr(bad))

    def test_every_authored_npc_is_approachable_through_the_connected_world(self):
        """§7: ACTUAL approachability, not merely terrain connectivity.

        Two things beyond the previous check. First, the route is found in a
        grid with every STATIONARY solid NPC's tile removed, so an NPC walled
        in by its neighbours fails even though the terrain around it is open
        -- see `blocked_by_npcs` for why a pacer's segment is deliberately
        not removed. Second, it starts from the map's entries rather than
        from anywhere, so an approach tile in a stranded pocket does not
        count.
        """
        bad = {}
        for name in self.WORLD:
            m = self.by_name[name]
            free = self.open_tiles(m)
            walkable_free = free - self.blocked_by_npcs(m)
            seen = set()
            for e in self.entries(m):
                # An entry tile may itself be inside nothing; it is protected
                # terrain, so it is in `free` by construction.
                seen |= G._flood(walkable_free | {e}, e)
            population = m.get("_npcs")
            self.assertTrue(
                population,
                f"{name} has no prepared NPC population, so this test would "
                f"check nothing; validate_npcs must run in setUpClass")
            for npc in population:
                near = self.approach_tiles(m, npc, free)
                ok = [t for t in near if t in seen]
                if not ok:
                    bad[f"{name}/{npc['name']}"] = {
                        "at": tuple(npc["at"]),
                        "walkable neighbours": near,
                        "reachable neighbours": ok,
                    }
        self.assertEqual(
            bad, {},
            "these authored NPCs cannot be approached and faced by a player "
            "who entered the map legitimately: " + repr(bad))

    def test_the_river_crossing_is_what_connects_the_two_overworld_halves(self):
        """The crossing is load bearing, and this says so in numbers.

        Restoring the barrier here -- in the test, not in the data -- must
        split the map back into 343 and 338. A test that merely asserted "one
        component" would still pass if the halves were joined by something
        else entirely, and would not record what the bridge is for.
        """
        m = self.by_name["overworld"]
        free = self.open_tiles(m)
        self.assertEqual(len(free), 689)

        spawn = tuple(m["spawn"])
        self.assertEqual(len(G._flood(free, spawn)), 689,
                         "the whole overworld should be one component")

        # The eight metatiles of the crossing, removed.
        crossing = {(x, y) for x in range(14, 18) for y in (14, 15)}
        self.assertTrue(crossing <= free,
                        f"the crossing tiles are not all walkable: "
                        f"{sorted(crossing - free)}")
        severed = free - crossing
        west = G._flood(severed, spawn)
        east = severed - west
        self.assertEqual(
            (len(west), len(east)), (338, 343),
            "without the crossing the overworld must split into the 338 "
            "western and 343 eastern metatiles this bridge was authored to "
            "join")

    def test_the_crossing_shares_no_attribute_cell_with_the_river(self):
        """The map's `$palette_rule` survives the bridge exactly.

        The river is palette 1 and the grass beside it palette 0, and the rule
        exists so the two never land in one attribute byte. Rows 14-15 are an
        ALIGNED pair and `path` is palette 0, so both affected 2x2 blocks
        become uniformly palette 0. If a future edit put the crossing on an
        unaligned row pair, or used a palette-1 metatile, this fails.
        """
        m = self.by_name["overworld"]
        pal = {mt["name"]: mt["palette"] for mt in self.ts["metatiles"]}
        legend = m["legend"]
        for bx in (14, 16):
            cell = {pal[legend[m["rows"][y][x]]]
                    for y in (14, 15) for x in (bx, bx + 1)}
            self.assertEqual(
                len(cell), 1,
                f"the attribute cell at columns {bx}-{bx + 1}, rows 14-15 "
                f"holds palettes {sorted(cell)}; the crossing must not mix "
                f"palettes inside one attribute byte")

    def test_the_diagnostic_fixtures_stay_out_of_the_world_graph(self):
        """`palette_demo` and `expanse` are fixtures, not places.

        One is M1-B's adversarial attribute pattern and the other M1-C's
        64x60 streaming map. Connecting either to the world would make a test
        pattern part of a demonstration adventure, which Assignment 013 §4
        forbids. They stay reachable only through the diagnostic selector.
        """
        for name in ("palette_demo", "expanse"):
            m = self.by_name[name]
            self.assertFalse(
                m.get("_transitions"),
                f"{name} authored a transition; it is a diagnostic fixture "
                f"and must stay outside the connected world")
            inbound = [(o["_name"], tr["at"])
                       for o in self.maps
                       for tr in (o.get("_transitions") or [])
                       if tr["to_id"] == m["id"]]
            self.assertEqual(
                inbound, [],
                f"something transitions INTO the diagnostic fixture {name}: "
                f"{inbound}")


class HostRouteHelperSingleSource(unittest.TestCase):
    """There is ONE route finder, in tools/world_routes.

    Three private copies of `tile_path` existed for about an hour during
    M1-D.3 and two of them were already wrong in the same way: they routed
    straight through the tile a stationary solid NPC stands on, so the walk
    could never complete the step and the goal behind the NPC was reported
    unreachable. One of them silently turned a 3,669-frame measurement into
    a measurement of a tool defect.

    This is the same guard `HostBenchmarkLabels` applies to the benchmark
    label tables, and for the same reason: the failure is not a crash, it is
    agreement between two wrong copies.
    """

    OWNER = support.REPO / "tools" / "world_routes.py"
    SEARCH = (
        support.REPO / "tools",
        support.REPO / "tests",
    )

    def test_world_routes_owns_the_router(self):
        src = self.OWNER.read_text()
        self.assertIn("def tile_path(", src)
        self.assertIn("def parked_tiles(", src)

    def test_nothing_else_defines_a_router(self):
        offenders = []
        for root in self.SEARCH:
            for path in sorted(root.rglob("*.py")):
                if path == self.OWNER:
                    continue
                text = path.read_text()
                for pattern in (r"^def tile_path\(", r"^def parked_tiles\(",
                                r"^def _parked_tiles\("):
                    if re.search(pattern, text, re.M):
                        offenders.append(f"{path.name}: {pattern}")
        self.assertEqual(
            offenders, [],
            f"a second route finder exists: {offenders}. Import "
            f"world_routes.tile_path instead -- two copies drift, and the "
            f"drift is invisible because both still return a route")

    def test_the_shared_router_avoids_what_it_is_told_to(self):
        """The behaviour the private copies got wrong."""
        import world_routes as WR
        maps, _ts, walkable = WR.load()
        m = maps["overworld"]
        parked = WR.parked_tiles(m["npcs"])
        self.assertTrue(parked, "the overworld should park some NPCs")
        blocked = sorted(parked)[0]
        direct = WR.tile_path(m, walkable, tuple(m["spawn"]), blocked)
        self.assertIsNotNone(
            direct,
            "with no avoid set, a route onto an NPC's own tile must still be "
            "found -- that is how a test walks INTO one")
        avoided = WR.tile_path(m, walkable, tuple(m["spawn"]), blocked,
                               parked)
        self.assertIsNone(
            avoided,
            f"{blocked} is in the avoid set, so no route to it may be "
            f"returned")

    def test_a_pacer_is_not_a_permanent_obstacle(self):
        """`parked_tiles` must include only still and anim NPCs. A pacer
        vacates, so excluding its tile would refuse routes that are in fact
        always walkable."""
        import world_routes as WR
        maps, _ts, _walkable = WR.load()
        for name, m in maps.items():
            parked = WR.parked_tiles(m.get("npcs") or [])
            for npc in (m.get("npcs") or []):
                if npc.get("behaviour") in ("pace_h", "pace_v"):
                    self.assertNotIn(
                        tuple(npc["at"]), parked,
                        f"{name}: the pacer at {npc['at']} was treated as a "
                        f"permanent obstacle")
                if "solid" not in (npc.get("flags") or []):
                    self.assertNotIn(
                        tuple(npc["at"]), parked,
                        f"{name}: the NON-SOLID NPC at {npc['at']} was "
                        f"treated as an obstacle at all")


class HostNpcItineraryCopies(unittest.TestCase):
    """The generated Mesen plan exists twice and must stay identical.

    Mesen's Lua sandbox has no `require`, so tools/container/run.py
    concatenates `<script>_data.lua` before each harness. Two harnesses read
    the same plan, so the plan needs two files with two name stems. They are
    written from ONE pass of tools/gen_npc_itinerary.py.

    WHY A TEST. The generated plan has gone stale twice already -- the map
    format version at both bumps, and the entity harness's ENT_MAX. A stale
    plan does not crash: it asserts the wrong population and passes, or it
    fails in a way that looks like an engine regression. Two copies double
    that risk, so both the equality and the freshness are pinned here.
    """

    HARNESS = support.REPO / "tools" / "container" / "harness"
    COPIES = ("qualify_world_npcs_data.lua",
              "qualify_world_collision_data.lua",
              "qualify_world_interact_data.lua")

    def paths(self):
        return [self.HARNESS / n for n in self.COPIES]

    def test_both_copies_exist(self):
        for path in self.paths():
            self.assertTrue(
                path.exists(),
                f"{path.name} is missing; regenerate with "
                f"tools/gen_npc_itinerary.py --out <npcs> --also "
                f"<collision> --also <interact>")

    def test_the_copies_are_byte_identical(self):
        first, rest = self.paths()[0], self.paths()[1:]
        want = first.read_bytes()
        for path in rest:
            self.assertEqual(
                path.read_bytes(), want,
                f"{path.name} differs from {first.name}. They are written "
                f"from one pass of the generator, so a difference means one "
                f"was regenerated and the other was not -- and the Mesen "
                f"harness reading the stale one would assert the wrong "
                f"population without crashing")

    def test_the_plan_is_current_with_the_authored_maps(self):
        """Regenerating must change nothing. A stale plan is the failure
        mode that looks like an engine regression."""
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "plan.lua"
            r = subprocess.run(
                [sys.executable, "-I",
                 str(support.REPO / "tools" / "gen_npc_itinerary.py"),
                 "--out", str(out)],
                capture_output=True, text=True, cwd=str(support.REPO))
            self.assertEqual(r.returncode, 0,
                             f"the generator failed: {r.stderr}")
            self.assertEqual(
                out.read_text(), self.paths()[0].read_text(),
                "the committed Mesen plan does not match the authored maps. "
                "Regenerate it: tools/gen_npc_itinerary.py --out "
                "tools/container/harness/qualify_world_npcs_data.lua --also "
                "tools/container/harness/qualify_world_collision_data.lua "
                "--also tools/container/harness/qualify_world_interact_data"
                ".lua")

    def test_the_plan_carries_solidity_for_every_authored_npc(self):
        """The collision qualification's oracle. Without it the harness would
        have to ask the ROM which entities are solid and then check that
        those were the ones that blocked, which proves nothing."""
        text = self.paths()[0].read_text()
        self.assertIn("solid = {", text)
        self.assertIn("solid_count = ", text)
        self.assertIn("collision = {", text)
        self.assertIn("interact = {", text,
                      "the plan carries no authored interaction references, "
                      "so the Mesen interaction qualification has no oracle "
                      "to check the ROM against")
        import world_routes as WR
        maps, _ts, _walkable = WR.load()
        nonsolid = [(n, npc) for n, m in maps.items()
                    for npc in (m.get("npcs") or [])
                    if "solid" not in (npc.get("flags") or [])]
        self.assertTrue(
            nonsolid,
            "no non-solid NPC is authored anywhere, so the plan cannot "
            "exercise the non-solid contract on any emulator")
        self.assertIn("nonsolid = {", text,
                      "a non-solid NPC is authored but the plan carries no "
                      "route to walk through it")
