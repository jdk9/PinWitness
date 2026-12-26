"""A diagnosis fixes one probe and distinguishes current from previous wiring."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
import math
import random
import unittest

from pinwitness import analysis as a
from pinwitness.__main__ import main
from pinwitness.native import BoardError, load
from tests.support import A, B, Workspace, artificial, packed, point


def diagnose(current, spec, **kw):
    return a.report(current, spec, diagnose=True, **kw)["plan"]


class PublishedDiagnosis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.new = load(A), load(B)
        cls.lock = a.freeze(cls.old, ["J5"])

    def test_two_current_joins_reused_two_old_connections_checked_both_directions(self):
        for old, new in ((self.old, self.new), (self.new, self.old)):
            ordinary = a.make_plan(new)
            plan = diagnose(new, a.freeze(old, ["J5"]))
            self.assertEqual(plan["steps"][:22], ordinary["steps"])
            summary = plan["summary"]
            self.assertEqual([summary[k] for k in ("totalNets", "joins", "isolate", "extra")],
                             [4, 16, 6, 2])
            steps = {s["id"]: s for s in plan["steps"]}
            pairs = {frozenset([s["a"], s["b"]]) for s in steps.values()}
            self.assertEqual(len(steps), len(pairs))
            self.assertEqual(len(pairs), 24)
            self.assertEqual(set(plan["diagnosis"]), {"J5.3", "J5.4"})
            for key, test in plan["diagnosis"].items():
                self.assertEqual(test["nets"], [new.pads[key].net, old.pads[key].net])
                self.assertEqual(steps[test["current"]]["a"] == key,
                                 steps[test["previous"]]["a"] == key)
                for which, method, anchor, name in zip(("current", "previous"), ("join", "isolate"),
                                                       test["anchors"], test["nets"]):
                    step = steps[test[which]]
                    self.assertEqual(step["kind"], method)
                    self.assertEqual({step["a"], step["b"]}, {key, anchor})
                    self.assertTrue(anchor.startswith("J4."))
                    self.assertEqual(old.pads[anchor].net, name)
                    self.assertEqual(new.pads[anchor].net, name)
                    self.assertEqual(bool(step.get("supplemental")), which == "previous")
                    # Verifying the opposite prediction against the old source is independent of plan IDs.
                    self.assertEqual(old.pads[key].net == old.pads[anchor].net, which == "previous")

    def test_skipped_targets_and_anchors_and_restricted_networks(self):
        p = diagnose(self.new, self.lock, skip=["J5.4", "J4.4", "J4.3"])
        self.assertEqual(list(p["diagnosis"]), ["J5.3"])
        self.assertEqual(p["diagnosis"]["J5.3"]["anchors"], ["J3.4", "J3.3"])
        self.assertFalse({k for s in p["steps"] for k in (s["a"], s["b"])}
                         .intersection(p["summary"]["hidden"]))
        for nets in (["GND"], ["SDA"], ["SCL", "GND"]):
            p = diagnose(self.new, self.lock, nets=nets)
            self.assertEqual((p["diagnosis"], p["summary"]["extra"]), ({}, 0))
        for scope in (["J1"], ["J1", "J2"]):
            p = diagnose(self.new, a.freeze(self.old, scope))
            self.assertFalse(p["diagnosis"])  # A peer change is not a local rewire.

    def test_zero_regular_isolation_budget_keeps_explicit_diagnostic_pairs_separate(self):
        p = diagnose(self.new, self.lock, isolation=0)
        self.assertEqual(p["summary"]["isolate"], 0)
        self.assertEqual(p["summary"]["extra"], 2)
        self.assertEqual([s["kind"] for s in p["steps"]], ["join"] * 16 + ["isolate"] * 2)

    def test_extra_steps_are_included_in_manual_audit_and_reject_other_plan_versions(self):
        plain = a.make_plan(self.new)
        plan = diagnose(self.new, self.lock)
        self.assertNotEqual(plain["id"], plan["id"])
        results = {s["id"]: "closed" if s["kind"] == "join" else "open" for s in plain["steps"]}
        log = dict(schema=a.LOG, plan=plain["id"], results=results)
        with self.assertRaises(BoardError):
            a.audit(plan, log)
        log["plan"] = plan["id"]
        missing = a.audit(plan, log)
        self.assertEqual(missing["status"], "incomplete")
        self.assertEqual(missing["pending"], [s["id"] for s in plan["steps"][22:]])
        results.update({k: "open" for k in missing["pending"]})
        self.assertEqual(a.audit(plan, log)["status"], "observed")
        results[missing["pending"][0]] = "closed"
        self.assertEqual(a.audit(plan, log)["failed"], missing["pending"][:1])
        with self.assertRaises(BoardError):
            a.audit(diagnose(self.new, self.lock, face="bottom"), log)


class StableAnchorSelection(unittest.TestCase):
    def setUp(self):
        self.target = point("J1.1", "B")
        self.left = point("J2.1", "A", (-1, 0))
        self.right = point("J3.1", "B", (1, 0))
        self.previous = replace(self.target, net="A")

    def test_reuses_both_steps_even_when_pair_direction_is_reversed(self):
        lock = a.freeze(artificial(self.previous, self.left, self.right))
        now = artificial(self.target, self.left, self.right)
        ordinary = a.make_plan(now)
        p = diagnose(now, lock)
        self.assertEqual(p["summary"]["extra"], 0)
        self.assertEqual(p["steps"], ordinary["steps"])
        pair = p["diagnosis"]["J1.1"]
        self.assertEqual(pair["anchors"], ["J3.1", "J2.1"])
        self.assertEqual([pair["current"], pair["previous"]], [s["id"] for s in ordinary["steps"]])

    def test_nearer_but_changed_or_new_pad_cannot_anchor_a_diagnosis(self):
        moved = point("J4.1", "C", (.01, 0))
        old = artificial(self.previous, self.left, self.right, moved)
        now = artificial(self.target, self.left, self.right, replace(moved, net="B"),
                         point("J5.1", "A", (-.01, 0)))
        p = diagnose(now, a.freeze(old))
        self.assertEqual(p["diagnosis"]["J1.1"]["anchors"], ["J3.1", "J2.1"])
        self.assertEqual(p["summary"]["extra"], 2)
        self.assertEqual([s["kind"] for s in p["steps"][-2:]], ["join", "isolate"])

    def test_anchor_must_be_accessible_on_the_requested_face(self):
        top = replace(self.left, face="top", hole=0)
        bottom = point("J6.1", "A", (-2, 0), "bottom")
        anchors = (top, bottom, self.right)
        old = a.freeze(artificial(self.previous, *anchors))
        new = artificial(self.target, *anchors)
        for face, expected in (("top", "J2.1"), ("bottom", "J6.1")):
            plan = diagnose(new, old, face=face)
            self.assertEqual(plan["diagnosis"]["J1.1"]["anchors"], ["J3.1", expected])
            self.assertEqual(diagnose(new, old, face=face, skip=[expected])["diagnosis"], {})
        top_only = artificial(replace(self.target, face="top", hole=0), *anchors)
        self.assertEqual(diagnose(top_only, old, face="bottom")["diagnosis"], {})

    def test_tied_anchor_uses_natural_order_and_missing_stable_peer_is_not_guessed(self):
        eq = point("J10.1", "B", (0, 1))
        old = artificial(self.previous, self.left, self.right, eq)
        now = artificial(self.target, self.left, eq, self.right)
        p = diagnose(now, a.freeze(old))
        self.assertEqual(p["diagnosis"]["J1.1"]["anchors"][0], "J3.1")
        # Neither a missing old endpoint nor a scoped spec without any B peers authorizes a guess.
        for current, lock in [(artificial(self.target, self.right), a.freeze(old)),
                              (now, a.freeze(old, ["J1"])), (now, a.freeze(now))]:
            plan = diagnose(current, lock)
            self.assertEqual((plan["diagnosis"], plan["summary"]["extra"]), ({}, 0))
        with self.assertRaises(BoardError):
            a.report(now, diagnose=True)


class MixedProbeAccess(unittest.TestCase):
    def test_mixed_scope_face_and_skip_filters_match_nearest_stable_pad_oracle(self):
        rng = random.Random(171)
        diagnosed = 0
        for case in range(60):
            # Keep all four networks present. The other 24 contacts can move between nets and faces.
            fixed = [point(f"U1.{i}", n, (i, 0)) for i, n in enumerate("ABCD", 1)]
            keys = [f"J{j}.{i}" for j in range(1, 7) for i in range(1, 5)]
            old = artificial(*fixed, *(point(k, rng.choice("ABCD")) for k in keys))
            new = artificial(*fixed, *(point(k, rng.choice("ABCD"), (rng.random(), rng.random()),
                                             rng.choice(["both", "top", "bottom"])) for k in keys))
            refs = rng.choice([[], ["J1", "J2"], ["J5"]])
            spec = a.freeze(old, refs)
            nets = rng.choice(["ABCD", "AB", "CAD"])
            side = rng.choice(["top", "bottom"])
            skip = rng.sample(keys, 4)
            plan = diagnose(new, spec, nets=list(nets), face=side, skip=skip, isolation=case % 4)
            available = {k: p for k, p in new.pads.items()
                         if p.net in nets and k not in skip and p.face in ("both", side)}
            expected = {}
            for k, target in available.items():
                prior = old.pads[k].net
                if k not in spec["pins"] or target.net == prior:
                    continue
                found = []
                for name in (target.net, prior):
                    candidates = [p for key, p in available.items()
                                  if p.net == name and key in spec["members"].get(name, [])]
                    if candidates:
                        nearest = min(candidates, key=lambda p: math.hypot(target.x - p.x, target.y - p.y))
                        found.append(nearest.key)
                if len(found) == 2:
                    expected[k] = found
            with self.subTest(case=case):
                self.assertEqual({k: t["anchors"] for k, t in plan["diagnosis"].items()}, expected)
                pairs = [frozenset([s["a"], s["b"]]) for s in plan["steps"]]
                self.assertEqual(len(pairs), len(set(pairs)))
                self.assertTrue(all(pair <= available.keys() for pair in pairs))
            diagnosed += len(expected)
        self.assertGreater(diagnosed, 50)


class DiagnosisCLI(Workspace):
    def test_cli_requires_a_spec_persists_steps_and_rejects_mutated_diagnosis(self):
        dest = self.work / "report"
        args = ["check", str(B), "--diagnose", "-o", str(dest)]
        with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
            self.assertEqual(main(args), 2)
            self.assertEqual(main(args + ["--base", str(A)]), 1)
            doc = json.loads((dest / "report.json").read_text(encoding="utf-8"))
            diag = doc["plan"]["diagnosis"]["J5.3"]
            self.assertIn(diag["previous"], stdout.getvalue())
            self.assertIn(diag["previous"], (dest / "probes.csv").read_text("utf-8-sig"))
            log = self.write("empty.json", packed(dict(schema=a.LOG, plan=doc["plan"]["id"], results={})))
            self.assertEqual(main(["audit", str(dest / "report.json"), str(log)]), 3)
            diag["previous"] = diag["current"]
            changed = self.write("changed.json", packed(doc))
            self.assertEqual(main(["audit", str(changed), str(log)]), 2)
