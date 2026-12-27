"""Check panel construction and paired accounting on generated labels only."""
import copy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools import handoff_models as panel, handoff_study as study
from tools import shift_panel as prior, shift_scores as score, shift_truth as truth


def layout():
    cells = list(product(sorted(truth.BOARDS), score.LANGS, score.TOPICS, score.STYLES))
    return [(b,lang,str(i),topic) for i,(b,lang,topic,_) in enumerate(cells)], [x[-1] for x in cells]


def fake():
    data = {mode:{} for mode in panel.MODES}
    for mode,name in panel.groups():
        rows = []
        for i in range(1,71):
            row = dict(id=i,empty=False,routed=i != (1 if mode=="fixed" else 2))
            if mode!="fixed":
                row.update(complete=row["routed"] and i!=3,executed=True,exposed=False,blocked=False)
            rows.append(row)
        data[mode][name] = rows
    return data


class HandoffTests(TestCase):
    def test_one_per_cell_and_rotate_styles(self):
        cases,styles = layout()
        spec = panel.config(cases,styles)
        self.assertEqual(sum(spec["sizes"].values())*len(spec["ids"]),2660)
        self.assertEqual(len(set(spec["ids"])),70)
        self.assertTrue(set(prior.indices(cases,styles)).isdisjoint(spec["ids"]))
        self.assertEqual(len({(cases[i-1][0],cases[i-1][1],cases[i-1][3]) for i in spec["ids"]}),70)
        selected = [styles[i-1] for i in spec["ids"]]
        self.assertEqual(sorted(selected.count(k) for k in score.STYLES),[23,23,24])
        self.assertEqual(set(panel.FIRST),set(spec["first"]))
        self.assertEqual(set(panel.MODELS),set(spec["models"]))
        self.assertEqual(study.preset()["panel"],panel.rules())

    def test_missing_stratum_fails_even_if_not_selected(self):
        cases,styles = layout()
        omitted = [k for k in range(210) if k+1 not in panel.indices(cases,styles)]
        i,j = omitted[:2]
        cases[i],styles[i] = cases[j],styles[j]
        with self.assertRaises(ValueError):
            panel.indices(cases,styles)
        with self.assertRaises(ValueError):
            panel.indices(cases[:-1],styles[:-1])

    def test_fixed_and_lookup_scores_have_distinct_denominators(self):
        data = fake()
        totals = panel.compare(data)
        result = totals["fixed-full-routed"]
        self.assertEqual(result,dict(n=350,both=340,neither=0,gained=5,lost=5,
                                     left=345,right=345,unanimous=[69,69]))
        self.assertEqual(totals["previous-full-complete"]["n"],770)
        self.assertEqual(totals["plain-full-complete"]["both"],748)
        self.assertNotIn("complete",totals["fixed"]["all"])
        self.assertEqual(totals["full"]["all"]["complete"],748)
        name = next(iter(panel.FIRST))
        data["fixed"][name][0].update(empty=True,routed=False)
        self.assertEqual(panel.compare(data)["fixed"]["all"]["empty"],1)

    def test_bad_rows_fail_instead_of_shrinking_the_denominator(self):
        data = fake()
        name = next(iter(panel.FIRST))
        for damage in ("missing","short","order","duplicate","not_an_integer"):
            bad = copy.deepcopy(data)
            rows = bad["full"][name]
            if damage=="missing":
                del bad["fixed"][name]
            elif damage=="short":
                rows.pop()
            elif damage=="order":
                rows.reverse()
            elif damage=="duplicate":
                rows[2]["id"] = rows[1]["id"]
            else:
                rows[0]["id"] = True
            with self.subTest(damage=damage),self.assertRaises(ValueError):
                panel.compare(bad)

    def test_no_answers_without_a_verified_index(self):
        with TemporaryDirectory() as td:
            path = Path(td)
            (path/"records.json").write_bytes(b"{}")
            for f in (panel.verify,study.verify):
                with self.subTest(f=f.__module__),self.assertRaises(ValueError):
                    f(path)
