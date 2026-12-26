"""Native geometry, component identity and fail-closed electrical reconstruction."""
import json
import math

from pinwitness.native import BoardError, load
from tests.support import (Workspace, attr, component, footprint, header, mapping,
                           packed, pad, records, row, section)


def extra_component(ref="J2", cid="c2"):
    return [attr("Designator", ref, cid), attr("Footprint", "fp", cid),
            component(cid), mapping(component=cid)]


def tombstone(record):
    head = json.loads(record.split("||", 1)[0])
    return row(head["type"], head["id"], None)


class Connections(Workspace):
    def test_reordered_reassigned_and_recreated_mapping_tracks_last_live_line(self):
        rows = records() + [mapping("VCC"), tombstone(mapping()), mapping("SDA")]
        board = load(self.board_file(rows))
        pin = board.pads["J1.1"]
        self.assertEqual(pin.net, "SDA")
        self.assertEqual(pin.evidence["mapping"], len(rows))
        # A mapping must still resolve if the embedded footprint follows the PCB.
        self.assertEqual(load(self.board_file(section() + footprint())).pads["J1.1"].net, "GND")

    def test_component_deletion_removes_only_that_instance(self):
        old = extra_component()
        rows = records() + old
        self.assertEqual(set(load(self.board_file(rows)).pads), {"J1.1", "J2.1"})
        deleted = list(map(tombstone, old))
        self.assertEqual(set(load(self.board_file(rows + deleted)).pads), {"J1.1"})
        for spared in range(len(deleted)):
            with self.subTest(spared=spared), self.assertRaises(BoardError):
                load(self.board_file(rows + deleted[:spared] + deleted[spared + 1:]))

    def test_missing_footprints_pads_and_required_attributes_are_errors(self):
        cases = [section(), [header("FOOTPRINT", "fp")] + section(),
                 footprint() + [tombstone(pad())] + section(),
                 records() + [attr("Footprint", "missing")],
                 records() + [attr("Designator", "J2", ident="other")],
                 records() + [attr("Footprint", "fp", ident="second")]]
        for r in (component(), attr("Designator", "J1"), attr("Footprint", "fp"), mapping()):
            cases.append(records() + [tombstone(r)])
        for i, rows in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(BoardError):
                load(self.board_file(rows))

    def test_missing_pin_mapping_does_not_imply_no_connect(self):
        rows = footprint(pad(), pad("2", "other")) + section()
        with self.assertRaisesRegex(BoardError, "J1.2"):
            load(self.board_file(rows))
        rows.append(mapping("", "2", pin="other"))
        pad2 = load(self.board_file(rows)).pads["J1.2"]
        self.assertEqual(pad2.net, "")
        with self.assertRaises(BoardError):
            load(self.board_file(records(net="")))

    def test_legacy_empty_pad_id_is_unambiguous_only_when_alone(self):
        rows = [x for x in records() if x != mapping()]
        fallback = mapping("VCC", pin="")
        self.assertEqual(load(self.board_file(rows + [fallback])).pads["J1.1"].net, "VCC")
        for conflicting in (mapping(), mapping(pin="other"), mapping(component="other")):
            with self.subTest(conflicting=conflicting), self.assertRaises(BoardError):
                load(self.board_file(rows + [fallback, conflicting]))

    def test_malformed_duplicate_dangling_and_misnumbered_pad_net(self):
        keys = ["not-json", "{}", "[]", packed(["PAD_NET", "c1", "1"]),
                packed(["PAD_NET", "c1", 1, "land"]), packed(["WRONG", "c1", "1", "land"]),
                json.dumps(["PAD_NET", "c1", "1", "land"])]  # Same logical key, different spacing.
        cases = [row("PAD_NET", key, {"padNet": "GND"}) for key in keys]
        cases += [mapping(component="ghost"), mapping(number="9"), mapping(pin="ghost")]
        for extra in cases:
            with self.subTest(extra=extra), self.assertRaises(BoardError):
                load(self.board_file(records() + [extra]))

    def test_duplicate_ref_casefold_ambiguous_pin_and_unassigned_identity(self):
        cases = [records() + extra_component(ref) for ref in ("J1", "j1", "J?", "", None, 5)]
        cases += [footprint(pad(), pad(ident="second")) + section() + [mapping(pin="second")]]
        for i, rows in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(BoardError):
                load(self.board_file(rows))

    def test_network_names_preserve_symbols_but_reject_invalid_text(self):
        name = "+3V3/SCL-时钟"
        self.assertEqual(load(self.board_file(records(net=name))).pads["J1.1"].net, name)
        for invalid in ("   ", "a\nb", "x\t", "\0", False, None, [], "z" * 513):
            with self.subTest(value=repr(invalid)[:28]), self.assertRaises(BoardError):
                load(self.board_file(records(net=invalid)))


class Geometry(Workspace):
    def test_component_translation_rotation_and_local_offsets_in_mil(self):
        a = math.sqrt(2) / 2
        for angle, dx, dy in ((0, 30, 40), (90, -40, 30), (180, -30, -40),
                              (-90, 40, -30), (450, -40, 30), (45, -10 * a, 70 * a)):
            with self.subTest(angle=angle):
                point = load(self.board_file(records(x=-100, y=200, angle=angle))).pads["J1.1"]
                self.assertAlmostEqual(point.x, (-100 + dx) * .0254, delta=.000005)
                self.assertAlmostEqual(point.y, (200 + dy) * .0254, delta=.000005)
                self.assertAlmostEqual(point.diameter, 48 * .0254)
                self.assertEqual(point.hole, 0.0)

    def test_pad_faces_zero_smd_placeholder_and_plated_through_hole(self):
        for layer, plated, width, side in [(1, False, 0, "top"), (2, False, 0, "bottom"),
                                            (1, True, 0, "top"), (12, True, 30, "both")]:
            rows = footprint(pad(layerId=layer, plated=plated, hole={"width": width})) + section()
            with self.subTest(layer=layer, plated=plated):
                p = load(self.board_file(rows)).pads["J1.1"]
                self.assertEqual((p.face, p.hole), (side, width * .0254))

    def test_bottom_components_and_layer_replacements_are_never_guessed(self):
        for transform in ({"layerId": 2}, {"layerIdReplacements": {"1": 2}}, {"layerId": True}):
            with self.subTest(transform=transform), self.assertRaises(BoardError):
                load(self.board_file(records(**transform)))

    def test_invalid_numbers_do_not_produce_nonfinite_locations(self):
        for value in (None, "10", [], True, 10**10, float("inf"), float("nan")):
            for k in ("x", "y", "angle"):
                with self.subTest(k=k, value=value), self.assertRaises(BoardError):
                    load(self.board_file(records(**{k: value})))
            with self.subTest(center=value), self.assertRaises(BoardError):
                load(self.board_file(footprint(pad(centerX=value)) + section()))

    def test_unsupported_electrical_pads_and_malformed_geometry(self):
        cases = [dict(layerId=x) for x in (3, 11, 12, "1", True, {}, None)]
        cases += [dict(defaultPad=x) for x in [None, {}, {"width": -1, "height": 30},
                  {"width": 10, "height": 0}, {"width": 1e-6, "height": 40}]]
        cases += [dict(layerId=12, hole=h, plated=True) for h in
                  (1, [], {}, {"width": -10}, {"width": 0}, {"width": 1e-6})]
        cases += [dict(layerId=layer, hole={"width": 20}, plated=plated)
                  for layer, plated in [(1, True), (2, True), (12, False), (12, "false")]]
        for invalid in cases:
            with self.subTest(invalid=invalid), self.assertRaises(BoardError):
                load(self.board_file(footprint(pad(**invalid)) + section()))

    def test_ignore_only_mechanical_footprint_pad_and_draw_free_npth(self):
        hole = pad("", "drill", layerId=12, hole={"width": 60}, plated=False)
        rows = footprint(pad(), hole) + section() + [hole]
        board = load(self.board_file(rows))
        self.assertEqual(list(board.pads), ["J1.1"])
        self.assertEqual(board.holes, [[.762, 1.016, 1.524]])

    def test_nonplated_footprint_hole_cannot_round_to_zero(self):
        drill = pad("", "drill", layerId=12, hole={"width": 1e-6}, plated=False)
        with self.assertRaises(BoardError):
            load(self.board_file(footprint(pad(), drill) + section()))

    def test_rejects_free_electrical_pads_and_bad_free_drills(self):
        cases = [dict(hole={"width": 30}, plated=True), dict(hole={"width": 20}, netName="GND"),
                 dict(hole=True), dict(hole=None), dict(hole={"width": -1}), dict(hole={"width": 0})]
        for data in cases:
            with self.subTest(free=data), self.assertRaises(BoardError):
                load(self.board_file(records() + [pad("", "drill", **data)]))

    def test_non_outline_and_empty_polygon_paths_never_invent_a_board_edge(self):
        rows = records() + [row("POLY", "silk", {"layerId": 3, "path": [0, 0, 1, 1]}),
                            row("POLY", "empty", {"layerId": 11, "path": None})]
        board = load(self.board_file(rows))
        self.assertEqual(board.outlines, [])
        self.assertTrue(board.notes)

    def test_outline_trace_layer_filter_and_partial_arc_diagnostic(self):
        rows = records()
        for layer in (1, 2, 11, 3):
            rows.append(row("LINE", str(layer), dict(layerId=layer, netName="GND",
                            startX=-100, startY=0, endX=100, endY=100)))
        rows += [row("POLY", "straight", {"layerId": 11, "path": [0, 0, "L", 100, 0, 100, 200]}),
                 row("POLY", "arc", {"layerId": 11, "path": [0, 0, "A", 50, 50, 30]})]
        b = load(self.board_file(rows))
        self.assertEqual(b.outlines, [[[-2.54, 0], [2.54, 2.54]], [[0, 0], [2.54, 0], [2.54, 5.08]]])
        self.assertEqual([(t["layer"], t["pts"], t["net"]) for t in b.traces],
                         [(n, b.outlines[0], "GND") for n in (1, 2)])
        self.assertTrue(any(str(len(rows)) in note for note in b.notes))
        self.assertTrue(load(self.board_file(records())).notes)
