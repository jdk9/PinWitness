"""Synthetic relay adapter. Run direct topics and in-memory checks, without models."""
from copy import deepcopy
import json
import unittest

from pinwitness import analysis, lookup, native, placement
from tools import cross_verify, relay_check as check, relay_fixture as fixture


class RelayFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = check.context()
        cls.doc = cls.context[1]
        cls.lock = analysis.freeze(native.load(fixture.HOME / "U.epcb2"))
        cls.board = native.load(fixture.HOME / "V.epcb2")
        cls.log = json.loads((fixture.HOME / "readings.json").read_bytes())
        rows = lookup.points(cls.doc, cls.lock, cls.board.pads)
        cls.points = {p["key"]: p for p in rows}
        cls.facts = cross_verify.facts("relay", ({"relay": cls.context}, {"relay": cls.points}))

    def test_two_distinct_inputs_share_only_the_unchanged_records(self):
        with self.assertRaises(ValueError):
            fixture.stream("UV")
        u, v = [fixture.stream(rev).splitlines() for rev in "UV"]
        self.assertEqual((len(u), len(v)), (71, 71))
        self.assertEqual([n for n, (a, b) in enumerate(zip(u, v), 1) if a != b], [28, 29, 59, 61, 64])
        self.assertEqual(self.points["RM12.2"]["prior"]["net"], "DRIVE_A")
        self.assertEqual(self.points["RM12.2"]["current"]["net"], "DRIVE_B")
        self.assertEqual(self.points["RM12.4"]["current"]["line"], 61)
        self.assertEqual(self.doc["plan"]["id"], check.PLAN)

    def test_pivot_and_unassigned_contact_move_differently(self):
        rows = {row["key"]: row for row in placement.positions(self.doc, self.lock)}
        self.assertEqual([rows[f"TX20.{n}"]["delta"]["dx"] for n in range(1, 6)],
                         [12.954, 6.096, 0, -7.874, -17.272])
        self.assertEqual(rows["TX20.3"]["changes"], [])
        self.assertEqual(rows["TX20.4"]["changes"], ["moved"])
        self.assertEqual(self.points["TX20.4"]["steps"], [])
        self.assertEqual(self.points["TX20.3"]["steps"], ["P008", "P019"])

    def test_only_one_of_the_two_witness_pairs_matches_the_new_revision(self):
        cards = self.context[3]
        self.assertEqual([cards[k]["result"] for k in ("P002", "W002", "P004", "W001")],
                         ["mismatch", "mismatch", "match", "match"])
        self.assertEqual(self.facts["pattern@RM12.2"], "current")
        self.assertEqual(self.facts["pattern@RM12.4"], "baseline")
        self.assertFalse(self.facts["consistency"])  # no open contradicted by a path of closed readings
        self.assertEqual(self.facts["progress"], dict(total=21, tested=17, matched=15,
                         skipped=["P008", "P016"], blank=["P011", "P018"]))
        self.assertEqual(cards["P016"]["recorded"], "skip")
        self.assertIsNone(cards["P018"]["recorded"])

    def test_three_reasons_for_absent_steps_and_one_reachable_single(self):
        self.assertEqual([k for k, p in self.points.items() if p["excluded"]], ["RM12.5"])
        self.assertEqual([k for k, p in self.points.items() if p["wrongFace"]],
                         ["RC2.5", "RM12.3", "TX20.5"])
        self.assertEqual([k for k, p in self.points.items() if p["access"] == "unassigned"], ["TX20.4"])
        self.assertEqual(self.points["RC2.4"]["access"], "accessible")
        self.assertEqual(self.points["RC2.4"]["steps"], ["P018"])
        self.assertEqual(self.facts["both"], 8)
        self.assertEqual(self.facts["saved"], 15)
        self.assertEqual((self.facts["unreachable"], self.facts["unplanned"]), (7, 16))
        self.assertEqual(self.facts["pair@DRIVE_A@DRIVE_B"]["steps"], ["W001", "W002"])
        self.assertEqual(self.facts["pair@GND@GUARD"]["unreachable"], ["GUARD"])
        self.assertEqual(self.facts["pair@ENABLE@SENSE_A"]["state"], "unplanned")
        self.assertEqual(lookup.coverage(self.doc)["planned"], 5)

    def test_log_cannot_follow_a_different_face_exclusion_or_isolation_count(self):
        for delta in (dict(face="bottom"), dict(skip=[]), dict(isolation=3)):
            with self.subTest(delta=delta):
                other = analysis.report(self.board, self.lock, diagnose=True, **{**fixture.OPTIONS, **delta})
                with self.assertRaisesRegex(native.BoardError, "指纹"):
                    analysis.audit(other["plan"], self.log)

    def test_checker_rejects_a_forged_endpoint_mapping_or_extra_exclusion(self):
        for target, key, value in (("steps", "b", "RM12.2"), ("pads", "net", "DRIVE_B"),
                                   ("excluded", "excluded", ["RM12.5", "TX20.5"])):
            with self.subTest(target=target):
                doc = deepcopy(self.doc)
                where = {"steps": doc["plan"]["steps"][1], "pads": doc["pads"]["RM12.4"], "excluded": doc}
                where[target][key] = value
                with self.assertRaises(ValueError):
                    check.check_plan(doc, self.lock)

    def test_same_counts_do_not_excuse_wrong_evidence(self):
        views, _, _, _, valid, _ = self.context
        for topic in ("changes", "coverage", "probes", "log"):
            with self.subTest(topic=topic):
                answer = deepcopy(views[topic][1])
                answer["raw"] = topic
                self.assertTrue(valid(topic, 0, answer))
                evidence = answer["evidence"]
                if topic == "changes":
                    evidence[0]["old"]["evidence"]["mapping"] = 61
                elif topic == "coverage":
                    evidence["hidden"][0] = "RC2.4"
                elif topic == "probes":
                    evidence["RM12.2"]["anchors"].reverse()
                else:
                    evidence["mismatches"][0]["recorded"] = "closed"
                self.assertFalse(valid(topic, 0, answer))
