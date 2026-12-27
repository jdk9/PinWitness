"""Check the independent reference and scoring rules without running a question."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools import sortie_study as study, sortie_models as panel
from tools import sortie_check, sortie_truth, shift_scores
from tests.test_handoff import fake


class KeypadTest(TestCase):
    def test_original_inputs_and_work_order(self):
        self.assertEqual(len(study.fixtures()),9)
        sortie_check.verify()
        w=sortie_truth.build()
        self.assertEqual(set(w["trace"]),set(w["pads"]))
        self.assertEqual(w["facts"]["progress"],dict(total=21,tested=16,matched=13,
                                                       skipped=["P002","P014","P019"],blank=["P005","P015"]))
        self.assertEqual(w["contradicted"],["W002"])
        self.assertEqual(w["steps"]["W002"]["outcome"],"match")
        self.assertEqual(w["steps"]["P005"]["outcome"],"pending")
        self.assertEqual(w["steps"]["P014"]["outcome"],"skip")
        self.assertEqual(w["facts"]["design@P017"],dict(keys=["TS3.2","PJ12.2"],prior="closed",current="open"))
        self.assertEqual(w["facts"]["saved"],17)
        self.assertEqual(w["facts"]["pair@ROW_A@ROW_C"]["state"],"unplanned")
        self.assertEqual(w["facts"]["pair@COL_1@COL_3"]["steps"],["W002"])

    def test_original_line_and_contact_order(self):
        w=sortie_truth.build()
        rows=[]
        for k,s in w["steps"].items():
            pins=[dict(key=key,**w["trace"][key]["current"]) for key in s["pads"]]
            rows.append(dict(id=k,pins=pins,expected=s["expected"],recorded=s["actual"],result=s["outcome"]))
        self.assertTrue(shift_scores.valid_steps(rows,w))
        for mutation in ("line","swap","blank","wrong_expectation"):
            altered=copy.deepcopy(rows)
            if mutation=="line":
                altered[0]["pins"][0]["line"]+=1
            elif mutation=="swap":
                altered[5]["pins"].reverse()
            elif mutation=="blank":
                altered[4]["recorded"]="skip"
            else:
                altered[16]["expected"]="closed"
            with self.subTest(mutation=mutation):
                self.assertFalse(shift_scores.valid_steps(altered,w))

    def test_panel_counts_and_pairing(self):
        groups=fake()
        for batch in groups.values():
            for records in batch.values():
                del records[60:]
        totals=panel.compare(groups)
        self.assertEqual(sum(totals[mode]["all"]["n"] for mode in panel.MODES),2280)
        self.assertEqual(totals["fixed-full-routed"],
                         dict(n=300,unanimous=[59,59],left=295,right=295,gained=5,lost=5,neither=0,both=290))
        self.assertEqual(totals["previous-full-complete"]["both"],638)
        self.assertEqual(totals["plain-full-routed"]["n"],660)
        self.assertEqual(len(panel.config()["ids"]),60)
        self.assertEqual(study.preset()["panel"],panel.rules())
        groups["full"][next(iter(panel.FIRST))].reverse()
        with self.assertRaises(ValueError):
            panel.compare(groups)

    def test_archive_cannot_be_replaced(self):
        with TemporaryDirectory() as td:
            path=Path(td)
            (path/"records.json").write_bytes(b"{}")
            for check in (study.verify,panel.verify):
                with self.assertRaises(ValueError):
                    check(path)
