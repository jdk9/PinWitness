"""Native sites must be distinguishable, and reference pads must retain their identity."""
from dataclasses import replace
from itertools import product
import unittest

from pinwitness import analysis as a
from pinwitness.native import BoardError, load
from tests.support import (Workspace, artificial, attr, component, footprint, mapping,
                           pad, point, records, section)


class AnchorIdentity(unittest.TestCase):
    def test_local_pin_moving_out_of_scope_cannot_reappear_as_a_stable_anchor(self):
        # J1 / A.1 and J1.A / 1 have the same label and different physical identities.
        remote = point("J1.A.1", "B", (1, 0))
        local = replace(remote, ref="J1", num="A.1")
        fixed = point("U1.1", "A", (-1, 0))
        target = point("J1.1", "A")
        old = artificial(target, fixed, local)
        new = artificial(replace(target, net="B"), fixed, remote)
        for first, second in ((old, new), (new, old)):
            lock = a.freeze(first, ["J1"])
            self.assertEqual(a.compare(first, lock), [])
            with self.assertRaisesRegex(BoardError, r"J1\.A\.1"):
                a.report(second, lock, diagnose=True)

    def test_legacy_lock_must_not_infer_a_remote_split_from_the_new_board(self):
        local = point("J1.1", "A")
        peer = point("U2.A.1", "A", (1, 0))
        old = artificial(local, peer)
        other = replace(peer, ref="U2", num="A.1")
        new = artificial(local, other)
        legacy = a.freeze(old, ["J1"])
        legacy.pop("dottedPeerRefs")
        legacy.pop("netNameDigests")
        with self.assertRaisesRegex(BoardError, r"U2\.A\.1.*重新"):
            a.compare(new, legacy)
        # A missing peer is an observable loss, even without its original split.
        change, = a.compare(artificial(local), legacy)
        self.assertEqual((change["kind"], change["removed"]), ("peers", [peer.key]))
        # Locally locked dotted keys still carry the full reference and pad number.
        ordinary = a.freeze(old, ["U2.A"])
        ordinary.pop("netNameDigests")
        self.assertEqual(a.compare(old, ordinary), [])


def site(n, layer, x=30):
    return pad(str(n), "land" if n == 1 else "other", layerId=layer, centerX=x,
               plated=layer == 12, hole={"width": 30} if layer == 12 else None)


class NativeSites(Workspace):
    def test_only_shared_surfaces_with_distinct_assigned_nets_conflict(self):
        sides = {1: {"top"}, 2: {"bottom"}, 12: {"top", "bottom"}}
        for left, right, net in product(sides, sides, ["GND", "", "VCC"]):
            rows = footprint(site(1, left), site(2, right)) + section()
            rows.append(mapping(net, "2", pin="other"))
            path = self.board_file(rows)
            with self.subTest(left=left, right=right, net=net):
                if net == "VCC" and sides[left] & sides[right]:
                    with self.assertRaisesRegex(BoardError, "重合"):
                        load(path)
                else:
                    self.assertEqual(len(load(path).pads), 2)

    def test_placement_rotation_is_applied_before_matching_probe_sites(self):
        # Both pad centres land on (130, 240) mil after rotating the second component.
        rows = records() + [attr("Designator", "J2", "c2"), attr("Footprint", "fp", "c2"),
                            component("c2", x=170, y=210, angle=90), mapping("VCC", component="c2")]
        with self.assertRaisesRegex(BoardError, r"J2\.1.*J1\.1.*重合"):
            load(self.board_file(rows))

    def test_proximity_alone_does_not_disqualify_distinct_sites(self):
        shape = {"padType": "RECT", "width": .8, "height": 5}
        rows = footprint(pad(defaultPad=shape), pad("2", "other", centerX=31, defaultPad=shape)) + section()
        rows.append(mapping("VCC", "2", pin="other"))
        step, = a.make_plan(load(self.board_file(rows)))["steps"]
        self.assertEqual((step["kind"], step["distance"]), ("isolate", .025))

    def test_plated_hole_needs_a_positive_ring_at_report_precision(self):
        for width in (47, 47.99999, 48, 80):
            drill = {"holeType": "ROUND", "width": width, "height": width}
            rows = footprint(pad(layerId=12, plated=True, hole=drill,
                                 defaultPad={"padType": "ELLIPSE", "width": 48, "height": 48})) + section()
            path = self.board_file(rows)
            with self.subTest(width=width):
                if width == 47:
                    pin = load(path).pads["J1.1"]
                    self.assertGreater(pin.diameter, pin.hole)
                else:
                    with self.assertRaisesRegex(BoardError, r"J1\.1.*铜环"):
                        load(path)

    def test_malformed_prior_lock_cannot_supply_impossible_hole_dimensions(self):
        current = artificial(point("J1.1", "A"))
        for face, hole in (("both", 1.6), ("both", 2), ("both", 0), ("top", 1), ("bottom", 1)):
            spec = a.freeze(current)
            spec["pins"]["J1.1"].update(face=face, hole=hole)
            with self.subTest(face=face, hole=hole), self.assertRaisesRegex(BoardError, r"J1\.1"):
                a.compare(current, spec)
