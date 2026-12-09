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
        """The envelope is behaviour-dependent and MEASURED, not assumed: a
        vertical pacer's metasprite can cover rows its authored tile does not,
        so the scanline check must widen its band by the verified pacing
        envelope."""
        still = {"at": [3, 5], "facing": "down", "behaviour": "still"}
        pacer = {"at": [3, 5], "facing": "down", "behaviour": "pace_v"}
        lo_s, hi_s = G._npc_scanlines(
            dict(still, behaviour="still", index=0, name=None))
        lo_p, hi_p = G._npc_scanlines(
            dict(pacer, behaviour="pace_v", index=0, name=None))
        self.assertEqual(hi_s - lo_s + 1, 16,
                         "a stationary NPC covers exactly its 16 scanlines")
        self.assertGreater(
            hi_p - lo_p, hi_s - lo_s,
            "a vertical pacer must reserve a wider scanline band than a "
            "stationary NPC, or the check would under-count it")
        self.assertEqual(
            hi_p - lo_p + 1, 16 * (1 + 2 * G.PACE_ENVELOPE_METATILES),
            "the band should be the authored row widened by the envelope "
            "in both directions")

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
