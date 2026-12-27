"""Coordinates are drawing evidence, independently of net assignment and access."""
from copy import deepcopy
from dataclasses import replace
import json
import math
import unittest
from unittest.mock import patch

from pinwitness import analysis, native, placement
from pinwitness.native import BoardError
from pinwitness.placement import positions
from tests.support import A, B, ROOT, artificial, point, records, stream


class Placement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = analysis.freeze(native.load(A))
        cls.doc = analysis.report(native.load(B), cls.lock)

    def test_linecheck_swap_same_locations_and_real_source_lines(self):
        row, = positions(self.doc, self.lock, ["j5.3", "J5.3"])
        self.assertEqual((row["key"], row["state"], row["unit"]), ("J5.3", "matched", "mm"))
        self.assertEqual(row["delta"], dict(dx=0, dy=0, distance=0, moved=False))
        self.assertEqual((row["changes"], row["partner"]), (["swap"], "J5.4"))
        for name, side, net in [(A, "prior", "SDA"), (B, "current", "SCL")]:
            p = row[side]
            self.assertEqual((p["x"], p["y"], p["face"], p["net"]), (45.72, 6.35, "both", net))
            self.assertEqual(p["name"], name.name)
            lines = (name / "pcb" / p["source"]).read_text(encoding="utf-8-sig").splitlines()
            data = {k: json.loads(lines[i-1].split("||")[1].removesuffix("|"))
                    for k, i in p["evidence"].items()}
            self.assertEqual(data["mapping"]["padNet"], net)
            self.assertEqual(data["designator"]["value"], "J5")
            self.assertEqual(data["pad"]["num"], "3")
            self.assertEqual(p["evidence"], dict(component=251, designator=254, footprint=255,
                                                  pad=54, mapping=249))
        self.assertIn("直线距离 0 mm", row["text"])
        self.assertIn("互换脚 J5.4", row["text"])
        self.assertEqual(placement.describe(row), row["text"])

    def test_real_reader_rotation_translation_negative_origin_and_signed_vector(self):
        def read(name, **transform):
            with patch.object(native, "_read", return_value=stream(records(**transform))):
                return native.load(name)
        # Local pad centre in mil (30,40). World (-70,-160) -> (-190,0).
        before = read("before.epcb2", x=-100, y=-200)
        after = read("after.epcb2", x=-150, y=-30, angle=90)
        lock = analysis.freeze(before)
        doc = analysis.report(after, lock)
        row, = positions(doc, lock, "J1.1")
        self.assertEqual((row["prior"]["x"], row["prior"]["y"]), (-1.778, -4.064))
        self.assertEqual((row["current"]["x"], row["current"]["y"]), (-4.826, 0))
        self.assertEqual((row["delta"]["dx"], row["delta"]["dy"]), (-3.048, 4.064))
        self.assertAlmostEqual(row["delta"]["distance"], 5.08)
        self.assertTrue(row["delta"]["moved"])
        self.assertIn("ΔX -3.048  ΔY +4.064", row["text"])
        self.assertEqual(positions(doc), [row])  # changed pad has issue.old even without the lock

    def test_threshold_and_missing_old_coordinates_never_imply_zero(self):
        lock = analysis.freeze(artificial(point("J1.1")))
        for xy, moved in [((.03, -.04), False), ((.05, .0001), True), ((.00001, 0), False)]:
            with self.subTest(xy=xy):
                doc = analysis.report(artificial(point("J1.1", xy=xy)), lock)
                row, = positions(doc, lock)
                self.assertEqual(row["delta"]["moved"], moved)
                self.assertEqual(row["delta"]["distance"], math.hypot(*xy))
                self.assertEqual(row["changes"], ["moved"] if moved else [])
                if moved:
                    self.assertNotIn("直线距离 0.05 mm", row["text"])
                else:
                    self.assertIn("未触发", row["text"])
                    no_lock, = positions(doc)
                    self.assertEqual(no_lock["state"], "unavailable")
                    self.assertIsNone(no_lock["delta"])
                    self.assertIsNone(no_lock["prior"])

    def test_scoped_add_remove_unassigned_and_outside(self):
        old = artificial(point("J1.1"), point("J1.2"), point("J2.1"))
        new = artificial(point("J1.1", ""), point("J1.3"), point("J2.1"), point("J3.1"))
        lock = analysis.freeze(old, ["J1"])
        doc = analysis.report(new, lock)
        for supplied in [lock, None]:
            rows = {r["key"]: r for r in positions(doc, supplied)}
            self.assertEqual({k:r["state"] for k,r in rows.items()},
                             {"J1.1":"matched", "J1.2":"missing", "J1.3":"added",
                              "J2.1":"outside", "J3.1":"outside"})
            self.assertEqual(rows["J1.1"]["access"], "unassigned")
            self.assertEqual(rows["J1.1"]["changes"], ["disconnected"])
            self.assertIsNone(rows["J1.2"]["current"])
            self.assertEqual(rows["J1.2"]["prior"]["net"], "N")
            for key in ("J1.2", "J1.3", "J2.1", "J3.1"):
                self.assertIsNone(rows[key]["delta"])
        for row in positions(analysis.report(new)):
            self.assertEqual(row["state"], "uncompared")
            self.assertNotIn("新增", row["text"])
            self.assertIsNone(row["prior"])

    def test_faces_access_and_selection_do_not_change_the_frame(self):
        board = native.load(ROOT / "examples" / "ribbon-test" / "G.epcb2")
        doc = analysis.report(board, skip=["K44.7"])
        bottom = analysis.report(board, face="bottom")
        hidden, blank, skipped = positions(doc, ids=["K11.6", "K22.8", "K44.7"])
        self.assertEqual((hidden["access"], blank["access"], skipped["access"]),
                         ("hidden", "unassigned", "hidden"))
        visible, = positions(bottom, ids="K11.6")
        self.assertEqual(visible["access"], "accessible")
        self.assertEqual(visible["current"], hidden["current"])
        p = visible["current"]
        self.assertEqual((p["x"], p["y"], p["face"]), (33.655, 30.48, "bottom"))
        filtered, = positions(analysis.report(board, nets=["GND"]), ids="K44.10")
        self.assertEqual(filtered["access"], "filtered")
        self.assertIn("原点", placement.NOTE)

    def test_face_change_and_peer_changes_preserve_key(self):
        lock = analysis.freeze(artificial(point("J1.1"), point("J2.1")), ["J1"])
        doc = analysis.report(artificial(point("J1.1", face="bottom"), point("J3.1")), lock,
                              face="bottom")
        row, = positions(doc, lock, "J1.1")
        self.assertEqual(set(row["changes"]), {"peers", "side", "size"})
        self.assertEqual((row["prior"]["face"], row["current"]["face"]), ("both", "bottom"))
        self.assertEqual(row["delta"]["distance"], 0)

    def test_json_detaches_result_and_keeps_first_request_order(self):
        doc, lock = deepcopy(self.doc), deepcopy(self.lock)
        rows = positions(doc, lock, iter(["Ｊ５．４", "J5.3", "j5.4"]))
        self.assertEqual([r["key"] for r in rows], ["J5.4", "J5.3"])
        self.assertEqual(rows, json.loads(json.dumps(rows, allow_nan=False)))
        rows[0]["prior"]["evidence"]["pad"] = -1
        rows[0]["current"]["evidence"]["pad"] = -1
        rows[0]["changes"].clear()
        self.assertEqual((doc, lock), (self.doc, self.lock))

    def test_wrong_lock_version_scope_or_edited_evidence(self):
        bad = deepcopy(self.lock)
        bad["pins"]["J5.3"]["x"] += 1
        for spec in [dict(self.lock, digest="0"*64), dict(self.lock, source="wrong.epcb2"),
                     analysis.freeze(native.load(A), ["J5"]), bad, {}]:
            with self.assertRaises(BoardError):
                positions(self.doc, spec, "J5.3")
        with self.assertRaises(BoardError):
            positions(analysis.report(native.load(B)), self.lock, "J5.3")

    def test_dotted_scope_collision_is_not_a_comparison(self):
        pad = point("J1.A.1")
        original = artificial(replace(pad, ref="J1", num="A.1"))
        lock = analysis.freeze(original, ["J1"])
        with self.assertRaisesRegex(BoardError, "歧义"):
            analysis.report(artificial(pad), lock)
        # An old or edited report reaching the viewer must fail there too.
        doc = analysis.report(original, lock)
        doc["pads"]["J1.A.1"].update(ref="J1.A", num="1")
        with self.assertRaises(BoardError):
            positions(doc, lock, "J1.A.1")

    def test_invalid_queries_and_malformed_coordinates_or_provenance(self):
        for ids in ("", "J50.44", [1], [None], {}, 9):
            with self.subTest(ids=ids), self.assertRaises(BoardError):
                positions(self.doc, self.lock, ids)
        for changes in [dict(x=True), dict(y=math.inf), dict(x=math.nan), dict(face="left"),
                        dict(evidence={}), dict(num="5"), dict(net=None)]:
            doc = analysis.report(artificial(point("J1.1")))
            doc["pads"]["J1.1"].update(changes)
            with self.subTest(changes=changes), self.assertRaises(BoardError):
                positions(doc, ids="J1.1")

    def test_unassigned_only_scope_has_real_positions(self):
        board = artificial(point("J1.1", "", xy=(20, -12)), point("J2.1"))
        lock = analysis.freeze(board, ["J1"])
        doc = analysis.report(board, lock)
        first, second = positions(doc, lock)
        self.assertEqual((first["state"], first["access"]), ("matched", "unassigned"))
        self.assertEqual(first["prior"]["y"], -12)
        self.assertEqual(second["state"], "outside")

    def test_report_rejects_inconsistent_swap_metadata_or_absent_added_issue(self):
        bad = deepcopy(self.doc)
        bad["issues"][0]["partner"] = "J1.1"
        with self.assertRaises(BoardError):
            positions(bad, self.lock)
        lock = analysis.freeze(artificial(point("J1.1")))
        doc = analysis.report(artificial(point("J1.1"), point("J1.2")), lock)
        doc["issues"].clear()
        with self.assertRaises(BoardError):
            positions(doc, lock, "J1.2")
