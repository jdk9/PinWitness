"""Exhaustive small-board oracles for scoped comparison and measured continuity."""
from dataclasses import replace
from itertools import combinations, product
import unittest

from pinwitness import analysis as a
from pinwitness.native import BoardError, load
from tests.support import A, B, artificial, point


class ScopedNames(unittest.TestCase):
    def test_reassignment_outside_connector_cannot_disguise_an_occupied_name(self):
        # The whole SDA group now uses SCL, formerly assigned outside the J1 lock.
        original = artificial(point("J1.1", "SDA"), point("U1.1", "SDA"), point("U2.1", "SCL"))
        current = artificial(point("J1.1", "SCL"), point("U1.1", "SCL"), point("U2.1", "DATA"))
        spec = a.freeze(original, ["J1"])
        self.assertEqual(spec["members"], {"SDA": ["J1.1", "U1.1"]})
        self.assertEqual(len(spec["netNameDigests"]), 2)
        for lock in (spec, a.freeze(original)):
            result = a.report(current, lock)
            self.assertEqual(result["status"], "blocked")
            self.assertEqual(result["issues"][0]["kind"], "rerouted")

    def test_all_three_pin_net_assignments_against_membership_oracle(self):
        # A single locked contact plus two unrestricted remote terminals.
        keys = ["J1.1", "U1.1", "U2.1"]
        boards = {nets: artificial(*(point(k, n) for k, n in zip(keys, nets)))
                  for nets in product(("", "A", "B", "C"), repeat=3) if any(nets)}
        self.assertEqual(len(boards), 63)
        for old, baseline in boards.items():
            lock = a.freeze(baseline, ["J1"])
            for new, current in boards.items():
                was, now = old[0], new[0]
                same_contacts = all((u == was) == (v == now) for u, v in zip(old, new))
                if was == now:
                    expected = ["peers"] if was and not same_contacts else []
                elif not now or not was:
                    expected = ["connected" if now else "disconnected"]
                elif same_contacts and now not in old and was not in new:
                    expected = ["renamed"]
                else:
                    expected = ["rerouted"]
                self.assertEqual([i["kind"] for i in a.compare(current, lock)], expected, (old, new))

    def test_legacy_lock_is_readable_but_cannot_prove_a_name_was_free(self):
        original = artificial(point("J1.1", "OLD"), point("U1.1", "POWER"))
        renamed = artificial(point("J1.1", "NEW"), point("U1.1", "POWER"))
        spec = a.freeze(original, ["J1"])
        self.assertEqual(a.report(renamed, spec)["status"], "review")
        spec.pop("netNameDigests")
        self.assertEqual(a.compare(original, spec), [])
        self.assertEqual(a.report(renamed, spec)["status"], "blocked")
        self.assertEqual(a.compare(renamed, a.freeze(original))[0]["kind"], "renamed")

    def test_invalid_name_indexes_are_rejected(self):
        board = artificial(point("J1.1", "A"), point("U1.1", "B"))
        spec = a.freeze(board, ["J1"])
        for index in (None, [], {}, ["0" * 64], ["bad"], [1], spec["netNameDigests"] * 2):
            with self.subTest(index=index), self.assertRaises(BoardError):
                a.compare(board, dict(spec, netNameDigests=index))

    def test_unassigned_scoped_pin_does_not_require_a_net(self):
        unassigned = point("J1.1", "")
        for other in ((), (point("U1.1", "A"),)):
            original = artificial(unassigned, *other)
            spec = a.freeze(original, ["J1"])
            self.assertFalse(spec["members"])
            self.assertEqual(len(spec["netNameDigests"]), len(other))
            self.assertEqual(a.compare(original, spec), [])
            current = artificial(replace(unassigned, net="B"), *other)
            self.assertEqual(a.compare(current, spec)[0]["kind"], "connected")

    def test_dot_in_reference_cannot_mask_a_changed_reference_and_pad_number(self):
        before = point("J1.A.1")
        after = replace(before, ref="J1", num="A.1")
        with self.assertRaisesRegex(BoardError, "J1.A.1"):
            a.compare(artificial(after), a.freeze(artificial(before)))
        local = point("J1.A.2")
        spec = a.freeze(artificial(local, after), ["J1.A"])
        self.assertEqual(a.compare(artificial(local, after), spec), [])
        with self.assertRaisesRegex(BoardError, "J1.A.1"):
            a.compare(artificial(local, before), spec)
        for invalid in (None, {}, {before.key: "X"}, {before.key: "J1.A"}):
            with self.subTest(value=invalid), self.assertRaises(BoardError):
                a.compare(artificial(local, after), dict(spec, dottedPeerRefs=invalid))


def readouts(plan, values):
    return a.audit(plan, dict(schema=a.LOG, plan=plan["id"], results=values))


def all_wirings(keys):
    """Every distinct continuity relation, independent of the design and probe plan."""
    relations = set()
    for labels in product(range(len(keys)), repeat=len(keys)):
        label = dict(zip(keys, labels))
        relations.add(frozenset(frozenset((u, v)) for u, v in combinations(keys, 2)
                                if label[u] == label[v]))
    return relations


class ProbeCoverage(unittest.TestCase):
    def test_five_terminals_full_isolation_distinguishes_exactly_the_visible_partition(self):
        keys = ["J1.1", "J2.1", "J3.1", "J4.1", "J5.1"]
        states = all_wirings(keys)
        self.assertEqual(len(states), 52)
        for design in states:
            # Give each net the name of its smallest terminal.
            nets = {k: min(u for u in keys if k == u or {k, u} in design) for k in keys}
            board = artificial(*(point(k, nets[k], (i, 0), "bottom" if i == 4 else "both")
                                 for i, k in enumerate(keys)))
            for face, skip, visible in (("bottom", [], keys), ("top", ["J1.1"], keys[1:-1])):
                plan = a.make_plan(board, isolation=-1, face=face, skip=skip)
                pairs = {s["id"]: frozenset((s["a"], s["b"])) for s in plan["steps"]}
                self.assertEqual(set().union(*pairs.values()), set(visible))
                for observed in states:
                    log = {i: "closed" if pair in observed else "open" for i, pair in pairs.items()}
                    result = readouts(plan, log)
                    differs = any(pair <= set(visible) for pair in design ^ observed)
                    self.assertEqual(result["status"], "failed" if differs else "observed")
                    self.assertNotIn("conflicts", result)

    def test_a_short_on_an_unsampled_net_pair_can_be_missed(self):
        board = artificial(*(point(f"J{i}.1", f"N{i}", (i, 0)) for i in range(6)))
        short = {"J0.1", "J5.1"}
        for budget, expected, count in ((12, "observed", 12), (-1, "failed", 15)):
            plan = a.make_plan(board, isolation=budget)
            values = {s["id"]: "closed" if {s["a"], s["b"]} == short else "open"
                      for s in plan["steps"]}
            self.assertEqual(plan["summary"]["possible"], 15)
            self.assertEqual(plan["summary"]["isolate"], count)
            self.assertEqual(readouts(plan, values)["status"], expected)


class ContinuityEvidence(unittest.TestCase):
    def test_linecheck_conflict_includes_a_nominally_correct_open_reading(self):
        plan = a.report(load(B), a.freeze(load(A)), diagnose=True)["plan"]
        values = dict(P012="closed", P016="closed", W001="closed", W002="open")
        result = readouts(plan, values)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failed"], ["W001"])
        self.assertEqual(result["conflicts"], dict(open=["W002"], path=["P012", "W001", "P016"]))
        # An unchecked link can no longer support a claim of contradiction.
        values["P012"] = "skip"
        retest = readouts(plan, values)
        self.assertEqual(retest["failed"], ["W001"])
        self.assertIn("P012", retest["pending"])
        self.assertNotIn("conflicts", retest)

    def test_every_four_terminal_log_against_all_fifteen_physical_partitions(self):
        keys = ["J1.1", "J2.1", "J3.1", "J4.1"]
        board = artificial(*(point(k, k, (i, 0)) for i, k in enumerate(keys)))
        plan = a.make_plan(board, isolation=-1)
        pairs = {s["id"]: (s["a"], s["b"]) for s in plan["steps"]}
        self.assertEqual(len(pairs), 6)
        # Enumerate wiring states by assigning continuity labels, with no graph search.
        wirings = {frozenset(k for k, (u, v) in pairs.items() if {u, v} in state)
                   for state in all_wirings(keys)}
        self.assertEqual(len(wirings), 15)
        for raw in product(("open", "closed", "skip", None), repeat=6):
            values = {i: v for i, v in zip(pairs, raw) if v}
            closed = {i for i, v in values.items() if v == "closed"}
            possible = [w for w in wirings if closed <= w]
            # Each individual open contradicts the closed readings iff no state allows it.
            forced = [i for i in pairs if values.get(i) == "open" and all(i in w for w in possible)]
            result = readouts(plan, values)
            self.assertEqual(set(result["failed"]), closed, values)
            self.assertEqual(result["pending"], [i for i in pairs if values.get(i) in (None, "skip")])
            if not forced:
                self.assertNotIn("conflicts", result, values)
                continue
            conflict = result["conflicts"]
            self.assertEqual(conflict["open"], forced, values)
            start, end = pairs[forced[0]]
            position = start
            for ident in conflict["path"]:
                self.assertIn(ident, closed)
                u, v = pairs[ident]
                self.assertIn(position, (u, v))
                position = v if u == position else u
            self.assertEqual(position, end)
            # On four terminals an indirect shortest path has either two or three edges.
            first = {p for i in closed if start in pairs[i] for p in pairs[i]}
            last = {p for i in closed if end in pairs[i] for p in pairs[i]}
            self.assertEqual(len(conflict["path"]), 2 if first & last else 3)

    def test_ambiguous_step_ids_pairs_and_inconsistent_predictions_cannot_pass(self):
        plan = a.make_plan(artificial(point("J1.1", "A"), point("J2.1", "B"), point("J3.1", "C")))
        first, second, _ = plan["steps"]
        for other in (dict(second, id=first["id"]), dict(first, id="P999"),
                      dict(second, kind="typo"), dict(second, kind="join"),
                      dict(second, a=second["b"]), dict(second, nets=["wrong", "C"])):
            with self.subTest(step=other), self.assertRaises(BoardError):
                readouts(dict(plan, steps=[first, other]), {first["id"]: "open", other["id"]: "open"})
