"""Cross-check the synthetic greenhouse projects without using a question parser."""
from itertools import combinations
import json
import unittest

from pinwitness import analysis, native
from tools import greenhouse_check as check, greenhouse_fixture as fixture


class GreenhouseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = native.load(check.CURRENT)
        cls.lock = analysis.freeze(native.load(check.BASE))
        cls.plan = analysis.report(cls.board, cls.lock, diagnose=True, **fixture.OPTIONS)["plan"]
        cls.log = json.loads(check.READINGS.read_bytes())

    def test_fixture_and_full_plan(self):
        check.verify()

    def test_visibility_and_reuse(self):
        unmasked = analysis.make_plan(self.board, face="bottom", isolation=5)
        self.assertEqual(set(self.plan["summary"]["hidden"]) - set(unmasked["summary"]["hidden"]),
                         {"KM8.3", "VB5.3"})
        self.assertEqual(unmasked["summary"]["accessible"], 30)
        self.assertEqual(unmasked["summary"]["singles"], ["DRAIN"])
        top = analysis.report(self.board, self.lock, diagnose=True, face="top", isolation=5)
        self.assertEqual(top["status"], "blocked")
        self.assertEqual(top["plan"]["summary"]["accessible"], 19)
        self.assertEqual(top["plan"]["diagnosis"], {})
        reverse = analysis.report(native.load(check.BASE), analysis.freeze(self.board),
                                  diagnose=True, **fixture.OPTIONS)
        for other in (unmasked, top["plan"], reverse["plan"]):
            with self.subTest(plan=other["id"]):
                self.assertNotEqual(other["id"], self.log["plan"])
                with self.assertRaises(native.BoardError):
                    analysis.audit(other, self.log)

    def test_geometry_by_integer_distances(self):
        # Build a Kruskal forest from the absolute mil coordinates, independent
        # of the planner's traversals and floating-point coordinate transforms.
        locations = {f"{ref}.{i}": site for ref, (_, _, _, sites) in check.SITES.items()
                     for i, site in enumerate(sites, 1)}
        pads = check.contacts(False)
        available = {k: v["net"] for k, v in pads.items()
                     if v["net"] and v["face"] != "top" and k not in ("KM8.3", "VB5.3")}
        distances = []
        for a, b in combinations(available, 2):
            x, y = locations[a]
            u, v = locations[b]
            distances.append(((x - u) ** 2 + (y - v) ** 2, a, b))
        components = {k: {k} for k in available}
        forest, nearest = set(), {}
        for _, a, b in sorted(distances):
            pair = frozenset((a, b))
            if available[a] != available[b]:
                nearest.setdefault(frozenset((available[a], available[b])), pair)
            elif components[a] != components[b]:
                forest.add(pair)
                merged = components[a] | components[b]
                for k in merged:
                    components[k] = merged

        def pairs(kind):
            return {frozenset((s["a"], s["b"])) for s in self.plan["steps"]
                    if s["kind"] == kind and not s.get("supplemental")}

        self.assertEqual(pairs("join"), forest)
        self.assertEqual(pairs("isolate"), set(list(nearest.values())[:5]))
        self.assertEqual(len(nearest), 36)

    def test_log_states_and_conflict(self):
        results = self.log["results"]
        ids = {s["id"] for s in self.plan["steps"]}
        self.assertEqual(ids - results.keys(), {"P008", "P023"})
        self.assertEqual({k for k, v in results.items() if v == "skip"}, {"P004", "P019", "P022"})
        changed = dict(self.log, results=dict(results, W002="open"))
        audit = analysis.audit(self.plan, changed)
        self.assertEqual(audit["failed"], ["P005", "W001"])
        self.assertNotIn("conflicts", audit)
