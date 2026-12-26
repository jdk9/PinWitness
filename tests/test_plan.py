"""Independent distance oracle, probe coverage, isolation budgets and manual evidence."""
from dataclasses import replace
import hashlib
import itertools
import json
import math
import random
import unittest

from pinwitness import analysis as a
from pinwitness.native import BoardError
from tests.support import artificial, point


def distance(p, q):
    return math.hypot(p.x - q.x, p.y - q.y)


def kruskal(pins):
    """Small complete graphs only. No production distance or tree code is used."""
    labels = list(range(len(pins)))
    pairs = itertools.combinations(range(len(pins)), 2)
    edges = sorted((distance(pins[i], pins[j]), i, j) for i, j in pairs)
    result = []
    for length, i, j in edges:
        if labels[i] == labels[j]:
            continue
        result.append(length)
        old, new = labels[j], labels[i]
        labels = [new if value == old else value for value in labels]
    return math.fsum(result)


class SpanningTree(unittest.TestCase):
    def test_equivalent_numeric_labels_have_a_stable_order_and_fingerprint(self):
        pins = [point("J1.01", "N1", (0, 0)), point("J1.1", "N1", (2, 0)),
                point("J1.2", "N1", (1, 0)), point("J2.1", "N01", (1, 1))]
        baseline = a.make_plan(artificial(*pins))
        for ordered in itertools.permutations(pins):
            board = artificial(*ordered)
            groups = a.partition(board.pads)
            self.assertEqual(list(groups), ["N01", "N1"])
            self.assertEqual(groups["N1"], ["J1.01", "J1.1", "J1.2"])
            self.assertEqual(a.make_plan(board), baseline)

    def test_plan_spans_every_point_and_matches_kruskal_total_length(self):
        rng = random.Random(3721)
        inputs = [[(0, 0)], [(0, 0)] * 9, [(0, 0), (0, 1), (1, 0), (1, 1)],
                  [(i, 0) for i in range(-10, 10)], [(0, 0), (0, 1.0002), (0, 1.0001)]]
        for n in range(2, 26):
            inputs.append([(rng.randint(-3, 3), rng.randint(-3, 3)) for _ in range(n)])
            inputs.append([(rng.uniform(-40, 40), rng.uniform(-25, 45)) for _ in range(n)])
        for serial, coordinates in enumerate(inputs):
            with self.subTest(case=serial, count=len(coordinates)):
                pins = [point("J1." + str(i + 1), xy=xy) for i, xy in enumerate(coordinates)]
                b = artificial(*pins)
                plan = a.make_plan(b)
                steps = plan["steps"]
                self.assertEqual(len(steps), len(pins) - 1)
                self.assertEqual(plan["summary"]["naive"], math.comb(len(pins), 2))
                graph = {key: set() for key in b.pads}
                lengths = []
                for step in steps:
                    x, y = step["a"], step["b"]
                    self.assertEqual(step["kind"], "join")
                    self.assertNotEqual(x, y)
                    self.assertNotIn(y, graph[x])
                    graph[x].add(y)
                    graph[y].add(x)
                    lengths.append(distance(b.pads[x], b.pads[y]))
                    self.assertAlmostEqual(lengths[-1], step["distance"], delta=.0005001)
                # A connected simple graph with n - 1 edges cannot contain a cycle.
                visited, pending = set(), [pins[0].key]
                while pending:
                    key = pending.pop()
                    if key not in visited:
                        visited.add(key)
                        pending.extend(graph[key] - visited)
                self.assertEqual(visited, set(b.pads))
                self.assertAlmostEqual(math.fsum(lengths), kruskal(pins), places=9)
                rng.shuffle(pins)
                self.assertEqual(a.make_plan(artificial(*pins)), plan)


class ProbeSelection(unittest.TestCase):
    def setUp(self):
        self.b = artificial(point("J1.1", "A", (0, 0)), point("J1.2", "A", (4, 0), "top"),
                            point("J1.3", "A", (10, 0), "bottom"), point("J1.4", "B", (5, 0)),
                            point("J1.5", "B", (20, 0)), point("J1.6", "C", (20, .1), "bottom"),
                            point("J1.7", "D", (5, 2), "top"), point("J1.8", "", (25, 15)))

    def test_selected_skipped_hidden_and_unassigned_pads_are_distinct(self):
        p = a.make_plan(self.b, nets=["C", "A", "B", "A"], skip=["J1.1"], isolation=-1)
        summary = p["summary"]
        expected = dict(total=8, unassigned=1, accessible=3, totalNets=4, selected=["A", "B", "C"],
                        hidden=["J1.1", "J1.3", "J1.6"], singles=["A", "C"],
                        joins=1, naive=1, isolate=1, possible=3)
        self.assertEqual({k: summary[k] for k in expected}, expected)
        self.assertEqual({s[k] for s in p["steps"] for k in ("a", "b")}, {"J1.2", "J1.4", "J1.5"})
        self.assertEqual([s["kind"] for s in p["steps"]], ["join", "isolate"])
        self.assertEqual(p["steps"][-1]["distance"], 1)
        self.assertEqual(a.make_plan(self.b, nets=["A", "B", "C"], skip=["J1.1", "J1.1"],
                                     isolation=42), p)

    def test_changing_face_excludes_other_side_but_preserves_through_holes(self):
        top, bottom = [a.make_plan(self.b, face=f, isolation=-1) for f in ("top", "bottom")]
        self.assertEqual(top["summary"]["hidden"], ["J1.3", "J1.6"])
        self.assertEqual(bottom["summary"]["hidden"], ["J1.2", "J1.7"])
        self.assertEqual(top["summary"]["possible"], 6)
        self.assertEqual([p["summary"]["isolate"] for p in (top, bottom)], [3, 3])
        self.assertNotEqual(top["id"], bottom["id"])
        for p in (top, bottom):
            seen = {s[k] for s in p["steps"] for k in ("a", "b")}
            self.assertTrue({"J1.1", "J1.4", "J1.5"} <= seen)
            self.assertFalse(seen.intersection(p["summary"]["hidden"]))

    def test_isolation_is_one_closest_pair_per_network_sorted_by_actual_distance(self):
        for face in ("top", "bottom"):
            points = [p for p in self.b.pads.values() if p.net and p.face in (face, "both")]
            mins = {}
            for u, v in itertools.combinations(points, 2):
                if u.net != v.net:
                    key = frozenset((u.net, v.net))
                    mins[key] = min(mins.get(key, math.inf), distance(u, v))
            all_steps = a.make_plan(self.b, face=face, isolation=-1)["steps"]
            across = [s for s in all_steps if s["kind"] == "isolate"]
            self.assertEqual(len(across), len(mins))
            self.assertEqual({frozenset(s["nets"]) for s in across}, set(mins))
            self.assertEqual([s["distance"] for s in across], sorted(round(v, 3) for v in mins.values()))
            for step in across:
                x, y = self.b.pads[step["a"]], self.b.pads[step["b"]]
                self.assertAlmostEqual(distance(x, y), mins[frozenset((x.net, y.net))])
            for cap in (0, 1, 2, 3, 99):
                p = a.make_plan(self.b, face=face, isolation=cap)
                self.assertEqual(p["steps"], all_steps[:p["summary"]["joins"] + cap])

    def test_submillimetre_ranking_precedes_display_rounding(self):
        b = artificial(point("J1.1", "A", (0, 0)), point("J1.2", "B", (1.0004, 0)),
                       point("J1.3", "C", (2.0005, 0)))
        step, = a.make_plan(b, isolation=1)["steps"]
        self.assertEqual((step["nets"], step["distance"]), (["B", "C"], 1.0))

    def test_invalid_filters_and_empty_accessible_scope_are_rejected(self):
        for options in [dict(face="both"), dict(isolation=-2), dict(isolation=True), dict(isolation=1.5),
                        dict(skip=["J99.1"]), dict(nets=["A", "absent"]), dict(nets=["C"], face="top"),
                        dict(skip=list(self.b.pads)), dict(nets=["D"], skip=["J1.7"])]:
            with self.subTest(options=options), self.assertRaises(BoardError):
                a.make_plan(self.b, **options)

    def test_unbounded_isolation_limit_does_not_disable_small_sample(self):
        b = artificial(*(point(f"J1.{i}", "N" + str(i), (i, 0)) for i in range(1, 202)))
        with self.assertRaises(BoardError):
            a.make_plan(b, isolation=-1)
        plan = a.make_plan(b, isolation=2)
        self.assertEqual(plan["summary"]["possible"], 20100)
        self.assertEqual(len(plan["steps"]), 2)

    def test_fingerprint_binds_source_digest_surface_selection_and_steps(self):
        p = a.make_plan(self.b)
        payload = [self.b.digest, {k: v for k, v in p.items() if k != "id"}]
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(p["id"], hashlib.sha256(canonical.encode()).hexdigest())
        variants = [a.make_plan(replace(self.b, digest="b" * 64)), a.make_plan(self.b, face="bottom"),
                    a.make_plan(self.b, skip=["J1.2"]), a.make_plan(self.b, nets=["B"]),
                    a.make_plan(self.b, isolation=0), p]
        self.assertEqual(len({v["id"] for v in variants}), len(variants))


class ManualEvidence(unittest.TestCase):
    def setUp(self):
        board = artificial(point("J1.1", "A"), point("J2.1", "A"), point("J1.2", "B"))
        self.plan = a.make_plan(board)
        self.join, self.isolate = [s["id"] for s in self.plan["steps"]]

    def log(self, results):
        return dict(schema=a.LOG, plan=self.plan["id"], results=results)

    def test_blank_or_skipped_checks_remain_pending_and_failure_wins(self):
        j, i = self.join, self.isolate
        cases = [({}, "incomplete", [], [j, i]), ({j: "closed"}, "incomplete", [], [i]),
                 ({j: "closed", i: "skip"}, "incomplete", [], [i]),
                 ({j: "open"}, "failed", [j], [i]),
                 ({j: "closed", i: "closed"}, "failed", [i], []),
                 ({j: "open", i: "closed"}, "failed", [j, i], []),
                 ({j: "closed", i: "open"}, "observed", [], [])]
        for values, status, failed, missing in cases:
            with self.subTest(values=values):
                verdict = a.audit(self.plan, self.log(values))
                self.assertEqual(verdict, dict(status=status, failed=failed, pending=missing,
                                               tested=2 - len(missing)))

    def test_no_steps_never_counts_as_observed(self):
        p = a.make_plan(artificial(point("J1.1")))
        self.assertEqual(p["steps"], [])
        result = a.audit(p, dict(schema=a.LOG, plan=p["id"], results={}))
        self.assertEqual((result["status"], result["tested"]), ("incomplete", 0))

    def test_unknown_schema_wrong_plan_unknown_step_or_bad_value_are_rejected(self):
        bad = [None, [], {}, dict(self.log({}), schema="pinwitness/log-2"),
               dict(self.log({}), plan="0" * 64), self.log(None), self.log([]),
               self.log({"P999": "open"})]
        bad.extend(self.log({self.join: value}) for value in ("", "pass", None, True, 0, [], {}))
        for record in bad:
            with self.subTest(record=record), self.assertRaises(BoardError):
                a.audit(self.plan, record)
