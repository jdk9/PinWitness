"""Scope, topology, mechanical thresholds and lock integrity."""
from copy import deepcopy
from dataclasses import replace
import json
import math
import unittest

from pinwitness import analysis as a
from pinwitness.native import BoardError
from tests.support import artificial, point


def wired(*items):
    """Make small topologies legible in comparison tests."""
    return artificial(*(point(key, net) for key, net in items))


class ChangeAnalysis(unittest.TestCase):
    def test_partition_and_scoped_lock_store_all_and_only_relevant_peers(self):
        base = wired(("J10.2", "N10"), ("J2.10", "N2"), ("J2.1", "N2"),
                     ("J2.2", "N2"), ("J2.3", ""), ("J1.1", "N2"), ("U1.1", "GND"))
        groups = a.partition(base.pads)
        self.assertEqual(list(groups), ["GND", "N2", "N10"])
        self.assertEqual(groups["N2"], ["J1.1", "J2.1", "J2.2", "J2.10"])
        spec = a.freeze(base, ["J10", "J2", "J2"])
        self.assertEqual(spec["schema"], a.LOCK)
        self.assertEqual(spec["refs"], ["J2", "J10"])
        self.assertEqual(set(spec["pins"]), {"J10.2", "J2.1", "J2.2", "J2.3", "J2.10"})
        self.assertEqual(spec["members"], {"N2": groups["N2"], "N10": ["J10.2"]})
        self.assertEqual(a.compare(base, json.loads(json.dumps(spec))), [])
        with self.assertRaises(BoardError):
            a.freeze(base, ["J1", "missing"])

    def test_no_baseline_and_same_board_are_different_claims(self):
        b = wired(("J1.1", "A"), ("J1.2", "B"))
        unchecked = a.report(b)
        self.assertIsNone(unchecked["baseline"])
        self.assertEqual((unchecked["schema"], unchecked["status"]), (a.REPORT, "uncompared"))
        checked = a.report(b, a.freeze(b, ["J1"]))
        self.assertEqual((checked["status"], checked["issues"]), ("compatible", []))
        self.assertEqual(checked["baseline"]["refs"], ["J1"])
        self.assertEqual(checked["plan"], unchecked["plan"])

    def test_only_complete_one_to_one_net_rename_is_review(self):
        base = wired(("J1.1", "OLD"), ("U2.1", "OLD"), ("U2.2", "OTHER"))
        spec = a.freeze(base, ["J1"])
        new = wired(("J1.1", "NEW"), ("U2.1", "NEW"), ("U2.2", "OTHER"))
        doc = a.report(new, spec)
        self.assertEqual(doc["status"], "review")
        issue, = doc["issues"]
        self.assertEqual((issue["kind"], issue["severity"]), ("renamed", "review"))
        self.assertEqual((issue["old"]["net"], issue["new"]["net"]), ("OLD", "NEW"))
        for remote, extra in [("OLD", "OTHER"), ("NEW", "NEW"), ("NEW", "OLD"), ("", "OTHER")]:
            current = wired(("J1.1", "NEW"), ("U2.1", remote), ("U2.2", extra))
            with self.subTest(peer=remote, extra=extra):
                diff, = a.compare(current, spec)
                self.assertEqual((diff["kind"], diff["severity"]), ("rerouted", "block"))

    def test_existing_destination_name_cannot_hide_a_rewire(self):
        old = wired(("J1.1", "A"), ("J1.2", "B"))
        new = wired(("J1.1", "B"), ("J1.2", "C"))
        doc = a.report(new, a.freeze(old))
        self.assertEqual(doc["status"], "blocked")
        self.assertEqual([i["kind"] for i in doc["issues"]], ["rerouted", "rerouted"])

    def test_distinguishes_pin_removal_new_pin_disconnect_and_connect(self):
        old = wired(("J1.1", "A"), ("J1.2", ""), ("J1.3", "B"), ("J1.5", "D"))
        new = wired(("J1.1", ""), ("J1.2", "A"), ("J1.4", "D"), ("J1.5", "D"))
        doc = a.report(new, a.freeze(old))
        self.assertEqual(doc["status"], "blocked")
        issues = {i["key"]: i for i in doc["issues"]}
        self.assertEqual({k: (v["kind"], v["severity"]) for k, v in issues.items()},
                         {"J1.1": ("disconnected", "block"), "J1.2": ("connected", "block"),
                          "J1.3": ("missing", "block"), "J1.4": ("added", "review")})
        self.assertIsNone(issues["J1.3"]["new"])
        self.assertIsNone(issues["J1.4"]["old"])
        self.assertEqual(issues["J1.1"]["new"]["net"], "")

    def test_swap_requires_unique_inverse_edges_on_same_reference(self):
        for keys, old, new, swap in [
                (["J1.1", "J1.2"], "AB", "BA", True),
                (["J1.1", "J2.1"], "AB", "BA", False),
                (["J1.1", "J1.2", "J1.3"], "ABC", "BCA", False),
                (["J1.1", "J1.2", "J1.3"], "AAB", "BBA", False),
                (["J1.1", "J1.2", "J1.3", "J1.4"], "AABB", "BBAA", False)]:
            with self.subTest(keys=keys, old=old, new=new):
                issues = a.compare(wired(*zip(keys, new)), a.freeze(wired(*zip(keys, old))))
                self.assertEqual(len(issues), len(keys))
                self.assertEqual({i["severity"] for i in issues}, {"block"})
                self.assertEqual({i["kind"] for i in issues}, {"swap" if swap else "rerouted"})
                if swap:
                    self.assertEqual([i["partner"] for i in issues], keys[::-1])
                else:
                    self.assertFalse(any("partner" in item for item in issues))

    def test_scoped_peer_changes_are_reported_once_per_net(self):
        local = (("J1.1", "GND"), ("J1.2", "GND"))
        old = wired(*local, ("J10.1", "GND"), ("J2.1", "GND"), ("P1.1", "X"))
        new = wired(*local, ("J5.1", "GND"), ("P1.1", "Y"))
        spec = a.freeze(old, ["J1"])
        issue, = a.compare(new, spec)
        self.assertEqual((issue["kind"], issue["severity"]), ("peers", "review"))
        self.assertEqual(issue["removed"], ["J2.1", "J10.1"])
        self.assertEqual(issue["added"], ["J5.1"])
        unrelated = wired(*local, ("J10.1", "GND"), ("J2.1", "GND"), ("P1.1", "Y"))
        self.assertEqual(a.compare(unrelated, spec), [])

    def test_displacement_is_euclidean_strict_and_independent_from_side_and_size(self):
        p = point("J1.1")
        old = a.freeze(artificial(p))
        boundary = replace(p, x=-.03, y=.04, diameter=p.diameter - .01, hole=p.hole + .01)
        self.assertEqual(a.compare(artificial(boundary), old, tolerance=.05), [])
        moved = replace(boundary, face="bottom", hole=.0, diameter=1.3)
        doc = a.report(artificial(moved), old, tolerance=.04999, face="bottom")
        self.assertEqual(doc["status"], "blocked")
        issues = {i["kind"]: i for i in doc["issues"]}
        self.assertEqual(len(doc["issues"]), 3)
        self.assertEqual({k: v["severity"] for k, v in issues.items()},
                         {"moved": "review", "size": "review", "side": "block"})
        self.assertAlmostEqual(issues["moved"]["mm"], .05)
        for attr in ("hole", "diameter"):
            bigger = replace(p, **{attr: getattr(p, attr) + .01001})
            issue, = a.compare(artificial(bigger), old)
            self.assertEqual(issue["kind"], "size")

    def test_invalid_tolerance_is_rejected_even_without_a_baseline(self):
        b = artificial(point("J1.1"))
        for t in (-.01, float("inf"), float("-inf"), math.nan, False, None, "0.05"):
            for lock in (None, a.freeze(b)):
                with self.subTest(value=t, lock=bool(lock)), self.assertRaises(BoardError):
                    a.report(b, lock, tolerance=t)


class LockValidation(unittest.TestCase):
    def setUp(self):
        self.b = wired(("J1.1", "N"), ("J1.2", "GND"), ("U1.1", "N"))
        self.lock = a.freeze(self.b, ["J1"])

    def test_schema_range_membership_and_digest_must_be_consistent(self):
        for changes in [dict(schema="pinwitness/lock-999"), dict(digest=None), dict(digest="0" * 63),
                        dict(digest="g" * 64), dict(source=""), dict(name=None), dict(refs=["J1", "J1"]),
                        dict(refs=["J1", "J2"]), dict(refs=["J2"]), dict(refs=[]), dict(refs=[1]),
                        dict(pins={}), dict(members={}), dict(members={"N": ["J1.1"], "GND": []}),
                        dict(members={"N": ["J1.1", "U1.1", "U1.1"], "GND": ["J1.2"]}),
                        dict(members={"N": ["J1.1", "U1.1"], "GND": ["J1.2", "U1.1"]}),
                        dict(members={"N": ["J1.2"], "GND": ["J1.1"]})]:
            with self.subTest(changes=changes), self.assertRaises(BoardError):
                a.compare(self.b, {**self.lock, **changes})
        absent = deepcopy(self.lock)
        del absent["digest"]
        for lock in (None, [], {}, absent):
            with self.assertRaises(BoardError):
                a.compare(self.b, lock)

    def test_scoped_members_are_complete_but_other_dotted_refs_are_legal(self):
        for key in ("unknown", "J1.42", ".1", "J1."):
            malformed = deepcopy(self.lock)
            malformed["members"]["N"].append(key)
            with self.subTest(key=key), self.assertRaises(BoardError):
                a.compare(self.b, malformed)
        b = wired(("J1.1", "N"), ("J1.sub.1", "N"))
        self.assertEqual(a.compare(b, a.freeze(b, ["J1"])), [])

    def test_rejects_broken_key_coordinates_dimensions_and_source_lines(self):
        for key, invalid in [("num", 1), ("ref", "J2"), ("key", "J1.2"), ("face", "edge"),
                             ("net", None), ("x", False), ("y", float("inf")), ("diameter", 0),
                             ("hole", -1), ("evidence", []), ("evidence", {})]:
            spec = deepcopy(self.lock)
            spec["pins"]["J1.1"][key] = invalid
            with self.subTest(key=key, value=invalid), self.assertRaises(BoardError):
                a.compare(self.b, spec)
        for key in self.lock["pins"]["J1.1"]["evidence"]:
            for value in (0, True, "1"):
                spec = deepcopy(self.lock)
                spec["pins"]["J1.1"]["evidence"][key] = value
                with self.subTest(line=key, value=value), self.assertRaises(BoardError):
                    a.compare(self.b, spec)
