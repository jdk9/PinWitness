"""Cross-check the two distributed boards against editor and schematic evidence."""
import hashlib
import json
import math
import re
import unittest

from pinwitness import analysis, native
from tests.support import A, B, ROOT, Workspace, pcb


def schematic_groups(protel):
    """Read only net blocks, independent of the application's PCB parser."""
    groups = {}
    for block in re.findall(r"^\(\n(.*?)\n\)$", protel.replace("\r\n", "\n"), re.M | re.S):
        title, *rows = block.splitlines()
        groups[title.strip()] = {r.split()[0].replace("-", ".") for r in rows}
    return groups


class PublishedBoards(unittest.TestCase):
    def test_editor_pad_table_netlist_and_source_agree(self):
        for rev, folder in (("A", A), ("B", B)):
            with self.subTest(revision=rev):
                proof = json.loads((ROOT / "docs" / "evidence" / (rev + ".json")).read_text("utf-8"))
                editor = proof["editor"]
                self.assertEqual(proof["units"], "mil")
                self.assertTrue(editor["sch"] and editor["pcb"])
                self.assertEqual(editor["airs"], 0)
                b = native.load(folder)
                self.assertEqual(b.digest, proof["pcb_sha256_with_uuid"])
                self.assertEqual(b.name, editor["name"])
                self.assertEqual(len(b.pads), 20)
                expected = {ref + "." + num: (net, x, y)
                            for ref, pins in editor["pads"].items() for num, net, x, y in pins}
                self.assertEqual(b.pads.keys(), expected.keys())
                for key, (net, x, y) in expected.items():
                    p = b.pads[key]
                    self.assertEqual((p.net, p.face), (net, "both"), key)
                    self.assertLess(math.hypot(p.x - x * .0254, p.y - y * .0254), .001, key)
                    self.assertAlmostEqual(p.hole, 1.0, places=3)
                    self.assertAlmostEqual(p.diameter, 1.75, places=3)
                nets = schematic_groups(editor["netlist"])
                self.assertEqual({n: set(keys) for n, keys in analysis.partition(b.pads).items()}, nets)
                self.assertEqual({k: len(v) for k, v in nets.items()},
                                 {"GND": 5, "3V3": 5, "SDA": 5, "SCL": 5})

    def test_each_source_pointer_resolves_to_the_claimed_pin(self):
        for folder in (A, B):
            b = native.load(folder)
            lines = pcb(folder).read_text("utf-8-sig").splitlines()

            def record(line_no, expected_type):
                self.assertGreater(line_no, 0)
                raw_head, raw_data = lines[line_no - 1].split("||", 1)
                h = json.loads(raw_head)
                self.assertEqual(h["type"], expected_type)
                return h["id"], json.loads(raw_data.removesuffix("|"))

            for key, pin in b.pads.items():
                with self.subTest(board=b.name, pin=key):
                    ref = pin.evidence
                    cid, _ = record(ref["component"], "COMPONENT")
                    _, des = record(ref["designator"], "ATTR")
                    _, fp = record(ref["footprint"], "ATTR")
                    pid, data = record(ref["pad"], "PAD")
                    mid, wire = record(ref["mapping"], "PAD_NET")
                    self.assertEqual((des["parentId"], des["key"], des["value"]),
                                     (cid, "Designator", pin.ref))
                    self.assertEqual((fp["parentId"], fp["key"]), (cid, "Footprint"))
                    self.assertEqual(data["num"], pin.num)
                    self.assertEqual(json.loads(mid), ["PAD_NET", cid, pin.num, pid])
                    self.assertEqual(wire["padNet"], pin.net)

    def test_directory_index_and_record_file_identify_the_same_board(self):
        for folder in (A, B):
            index = folder / (folder.name + ".eprj3")
            uuid, = json.loads(index.read_text(encoding="utf-8"))["profile"]["pcbs"]
            source = pcb(folder)
            digest = hashlib.sha256(source.read_bytes() + b"\0" + uuid.encode()).hexdigest()
            by_dir = native.load(folder)
            for path, choice in ((folder, "PCB1"), (index, uuid), (source, None), (source, uuid)):
                with self.subTest(path=path.name, selected=choice):
                    b = native.load(path, choice)
                    self.assertEqual(b.digest, digest)
                    self.assertEqual(b.pads, by_dir.pads)
                    self.assertEqual(b.outlines, by_dir.outlines)
                    self.assertEqual(b.traces, by_dir.traces)

    def test_chamfer_board_extent_and_cross_under(self):
        a, b = native.load(A), native.load(B)
        self.assertEqual(a.outlines, b.outlines)
        shape, = a.outlines
        self.assertEqual(shape[0], shape[-1])
        self.assertEqual(set(map(tuple, shape)),
                         {(0, 0), (0, 13.24), (2, 15.24), (50.8, 15.24), (50.8, 0)})
        self.assertEqual({t["layer"] for t in a.traces}, {1})
        self.assertEqual({t["layer"] for t in b.traces}, {1, 2})

    def test_only_changed_interface_is_j5_despite_two_clean_drc_results(self):
        a, b = native.load(A), native.load(B)
        self.assertNotEqual(a.digest, b.digest)
        for base, current in ((a, b), (b, a)):
            lock = analysis.freeze(base, refs=["J5"])
            self.assertEqual(len(lock["pins"]), 4)
            self.assertEqual(len(lock["members"]["SCL"]), 5)
            doc = analysis.report(current, lock)
            self.assertEqual(doc["status"], "blocked")
            changes = {i["key"]: i for i in doc["issues"]}
            self.assertEqual(len(doc["issues"]), 2)
            self.assertEqual(set(changes), {"J5.3", "J5.4"})
            for key, partner in (("J5.3", "J5.4"), ("J5.4", "J5.3")):
                it = changes[key]
                self.assertEqual((it["kind"], it["severity"], it["partner"]), ("swap", "block", partner))
                self.assertEqual(it["old"]["net"], base.pads[key].net)
                self.assertEqual(it["new"]["net"], base.pads[partner].net)
            peers = analysis.report(current, analysis.freeze(base, ["J1", "J2"]))
            self.assertEqual(peers["status"], "review")
            self.assertEqual(len(peers["issues"]), 2)
            self.assertEqual({it["kind"] for it in peers["issues"]}, {"peers"})
            self.assertEqual({(tuple(i["removed"]), tuple(i["added"])) for i in peers["issues"]},
                             {(("J5.3",), ("J5.4",)), (("J5.4",), ("J5.3",))})
            self.assertEqual(analysis.report(base, lock)["status"], "compatible")

    def test_reference_probe_budget_and_distances(self):
        for folder in (A, B):
            board = native.load(folder)
            p = analysis.make_plan(board, isolation=-1)
            summary = p["summary"]
            self.assertEqual([summary[k] for k in ("joins", "naive", "isolate", "possible")], [16, 40, 6, 6])
            self.assertEqual(len(p["steps"]), 22)
            self.assertEqual(len({s["id"] for s in p["steps"]}), 22)
            for step in p["steps"]:
                u, v = (board.pads[step[k]] for k in ("a", "b"))
                self.assertEqual(step["kind"] == "join", u.net == v.net)
                self.assertEqual(step["nets"], [u.net, v.net])
                self.assertAlmostEqual(step["distance"], math.hypot(u.x - v.x, u.y - v.y), delta=.00051)


class PackagedBoard(Workspace):
    def test_real_records_in_epro2_are_read_without_extracting(self):
        for folder in (A, B):
            data = pcb(folder).read_bytes()
            path = self.archive([("project2.json", "{}"), ("assets/unused.png", b"omit"),
                                 ("circuit.epru", data)])
            before = set(self.work.iterdir())
            packed, direct = native.load(path), native.load(folder)
            self.assertEqual(packed.source, "circuit.epru")
            self.assertEqual(packed.digest, direct.digest)
            self.assertEqual(packed.pads, direct.pads)
            self.assertEqual(analysis.compare(packed, analysis.freeze(direct)), [])
            self.assertEqual(analysis.make_plan(packed)["id"], analysis.make_plan(direct)["id"])
            self.assertEqual(set(self.work.iterdir()), before)
