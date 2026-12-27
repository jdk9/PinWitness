"""Panel balance and evidence checks on invented cases, with no hidden text."""
from collections import Counter
from itertools import product
import unittest
from tools import rephrase as t


class RephraseProtocol(unittest.TestCase):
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

    def test_keep_earlier_studies_out_of_this_set(self):
        self.assertNotEqual(t.SEED, t.prior.SEED)
        self.assertNotEqual(t.DATA, t.prior.DATA)
        previous = {t.base.shape(q) for _,_,q in t.prior.development()}
        previous.update(t.base.shape(q) for _,_,q,_ in t.prior.manifest()[1])
        self.assertFalse(previous.intersection(t.base.shape(q) for _,_,q in t.development()))
