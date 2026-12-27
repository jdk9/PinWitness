"""Panel balance and evidence checks on invented cases, with no hidden text."""
from collections import Counter
from itertools import product
import unittest
from tools import onsite as t, paired_verify


class OnsiteProtocol(unittest.TestCase):
    def test_panel_has_one_item_per_cell_and_rejects_duplicates(self):
        grid = list(product(t.BOARDS, ("zh","en"), t.LABELS, t.LANES))
        cases = [[b,l,str(i),k] for i,(b,l,k,_) in enumerate(grid)]
        lanes = [r[-1] for r in grid]
        chosen = t.sample_ids(cases,lanes)
        rows = t.select(grid,chosen)
        self.assertEqual(len(chosen),60)
        self.assertEqual(Counter(r[:3] for r in rows),Counter(set(r[:3] for r in grid)))
        self.assertEqual(Counter(r[-1] for r in rows),dict.fromkeys(t.LANES,20))
        self.assertEqual(Counter((r[1],r[2],r[3]) for r in rows),
                         dict.fromkeys(product(("zh","en"),t.LABELS,t.LANES),2))
        for row in cases:
            row[2] = "never use the words to sample"
        self.assertEqual(chosen,t.sample_ids(cases,lanes))
        self.assertEqual(sorted(rows),sorted(t.select(grid[::-1],t.sample_ids(cases[::-1],lanes[::-1]))))
        self.assertRaises(ValueError,t.sample_ids,cases+cases[:1],lanes+lanes[:1])
        self.assertRaises(ValueError,t.sample_ids,cases,lanes[1:])
        self.assertEqual(len(t.development()),200)
        self.assertEqual(len(set(t.paths())),50)

    def test_recompute_negated_status_in_a_subset(self):
        rows,points=[],{}
        for i in range(5):
            points[f"X.{i}"]=dict(net="A",evidence=dict(mapping=5))
            if i:
                rows.append(dict(id=f"P00{i}",a="X.0",b=f"X.{i}",kind="join",nets=["A","A"]))
        report=dict(plan=dict(steps=rows),source="sample",pads=points)
        values={"P001":"closed","P002":"open","P003":"skip"}
        different="P004 P002 P001 P003".split()
        for kind,order in (("notSkipped","P004 P002 P001"),("notBlank","P002 P001 P003"),
                           ("match","P001"),("measured","P002 P001"),("pending","P004")):
            info=paired_verify.checked_list(kind,report,{},values,different)
            self.assertEqual([r["id"] for r in info["log_details"]],order.split())
            self.assertEqual(info["list_filter"]["within"],different)
        for bad in (["P009"],["P002","P002"]):
            self.assertRaises(ValueError,paired_verify.checked_list,"mismatch",report,{},values,bad)
