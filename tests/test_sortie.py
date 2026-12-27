"""Independent cross-checks for the unpowered Sortie sample and simulated log."""
import hashlib
from itertools import combinations
import json
import unittest

from pinwitness import analysis, native
from tools import sortie_check as check, sortie_fixture as fixture


class SortieTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = native.load(check.CURRENT)
        cls.lock = analysis.freeze(native.load(check.BASE))
        cls.plan = analysis.report(cls.board, cls.lock, diagnose=True, **fixture.OPTIONS)["plan"]
        cls.log = json.loads(check.READINGS.read_bytes())

    def test_maps_issues_plan_log_and_reference_fingerprint(self):
        # Hash the hand-built plan before checking any production output.
        reference = check.expected_plan(check.contacts(False))
        fingerprint = reference.pop("id")
        blob = json.dumps([check.DIGESTS[1], reference], ensure_ascii=False,
                          sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.assertEqual(hashlib.sha256(blob).hexdigest(), fingerprint)
        check.verify()

    def test_identity_after_rotation_and_scope(self):
        changes = analysis.compare(self.board, self.lock)
        self.assertEqual([s["kind"] for s in changes if s["key"] == "HR7.3"], ["renamed", "moved"])
        self.assertEqual(self.lock["pins"]["HR7.4"]["net"], "")
        self.assertEqual([s["kind"] for s in changes if s["key"] == "HR7.4"], ["moved"])
        scoped = analysis.freeze(native.load(check.BASE), refs=("PJ12",))
        self.assertEqual([(s["key"], s["kind"]) for s in analysis.compare(self.board, scoped)],
                         [("PJ12.2", "rerouted"), ("PJ12.3", "rerouted"), ("PJ12.4", "rerouted")])

    def test_visibility_and_log_scope(self):
        regular = analysis.make_plan(self.board, **fixture.OPTIONS)
        self.assertEqual(self.plan["steps"][:19], regular["steps"])
        self.assertEqual(self.plan["diagnosis"]["PJ12.2"]["previous"], "P017")
        self.assertEqual([s["id"] for s in self.plan["steps"][19:]], ["W001", "W002"])
        used = {step[end] for step in self.plan["steps"] for end in ("a", "b")}
        self.assertEqual(self.board.pads.keys() - used - set(self.plan["summary"]["hidden"]),
                         {"HR7.4", "PJ13.1"})
        self.assertEqual(self.board.pads["PJ13.1"].net, "ROW_C")
        unmasked = analysis.make_plan(self.board, face="top", isolation=4)
        self.assertEqual(unmasked["summary"]["accessible"], 23)
        self.assertFalse(unmasked["summary"]["singles"])
        back = analysis.report(self.board, self.lock, face="bottom", isolation=4,
                               skip=fixture.OPTIONS["skip"], diagnose=True)["plan"]
        self.assertEqual(back["summary"]["accessible"], 20)
        self.assertFalse(back["summary"]["singles"])
        for step in back["steps"]:
            for end in ("a", "b"):
                self.assertIn(self.board.pads[step[end]].face, ("both", "bottom"))
        reverse = analysis.report(native.load(check.BASE), analysis.freeze(self.board),
                                  diagnose=True, **fixture.OPTIONS)["plan"]
        for other in (regular, unmasked, back, reverse):
            with self.subTest(plan=other["id"]):
                self.assertNotEqual(other["id"], self.log["plan"])
                with self.assertRaises(native.BoardError):
                    analysis.audit(other, self.log)

    def test_cut_minima_and_cross_net_ranking(self):
        # Use the integer mil drawing and the cut property of spanning trees.
        # For each chosen link, removing it must leave two parts and no shorter
        # link may reconnect them. This needs no Prim traversal or PCB parser.
        pads = check.contacts(False)
        positions = {f"{ref}.{i}": xy for ref, (_, _, _, sites) in check.SITES.items()
                     for i, xy in enumerate(sites, 1)}

        def squared(a, b):
            x, y = positions[a]
            u, v = positions[b]
            return (x - u) ** 2 + (y - v) ** 2

        active = {k: v["net"] for k, v in pads.items()
                  if v["net"] and v["face"] != "bottom" and k not in ("HR7.3", "HC8.2")}
        regular = [s for s in self.plan["steps"] if not s.get("supplemental")]
        for net in check.MEMBERS:
            members = {k for k in active if active[k] == net}
            edges = [(s["a"], s["b"]) for s in regular if s["kind"] == "join" and s["a"] in members]
            self.assertEqual(len(edges), len(members) - 1)
            for cut in edges:
                seen = {cut[0]}
                for _ in members:
                    for a, b in edges:
                        if (a, b) != cut and (a in seen or b in seen):
                            seen.update((a, b))
                self.assertNotIn(cut[1], seen)
                crossing = [squared(a, b) for a in seen for b in members - seen]
                self.assertEqual(min(crossing), squared(*cut))
        best = {}
        for a, b in combinations(active, 2):
            if active[a] != active[b]:
                nets = frozenset((active[a], active[b]))
                best[nets] = min(best.get(nets, (float("inf"),)), (squared(a, b), a, b))
        self.assertEqual(len(best), 15)
        expected = sorted(best.values())[:4]
        self.assertEqual([d for d, _, _ in expected], [6400, 6889, 6989, 7396])
        self.assertEqual([frozenset((a, b)) for _, a, b in expected],
                         [frozenset((s["a"], s["b"])) for s in regular if s["kind"] == "isolate"])

    def test_log_consistency_is_separate_from_expected_state(self):
        steps = {s["id"]: s for s in self.plan["steps"]}
        readings = self.log["results"]
        self.assertEqual(steps.keys() - readings.keys(), {"P005", "P015"})
        self.assertEqual({k for k in readings if readings[k] == "skip"}, {"P002", "P014", "P019"})
        audit = analysis.audit(self.plan, self.log)
        self.assertNotIn("W002", audit["failed"])
        current = steps["W002"]["a"]
        for code in audit["conflicts"]["path"]:
            self.assertEqual(readings[code], "closed")
            endpoints = {steps[code]["a"], steps[code]["b"]}
            self.assertIn(current, endpoints)
            current, = endpoints - {current}
        self.assertEqual(current, steps["W002"]["b"])
        edited = dict(readings, W001="open")
        self.assertNotIn("conflicts", analysis.audit(self.plan, dict(self.log, results=edited)))
        edited.update(P009="closed", P017="open")
        self.assertEqual(analysis.audit(self.plan, dict(self.log, results=edited)),
                         dict(status="incomplete", tested=16, failed=[], pending=check.AUDIT["pending"]))
