"""The panel is selected on inventory alone. No inference on an unopened paper."""
from collections import Counter
from itertools import product
import unittest
from tools import practical as p, paired_verify, transfer_verify


class PracticalVerification(unittest.TestCase):
    def test_the_log_and_probe_locators_cannot_vouch_for_one_another(self):
        for a,b in (([],None),(None,[]),([{"id":"P001"}],None),(None,[{"id":"P001"}])):
            options = dict(details=a,log_details=b)
            self.assertEqual(transfer_verify.resolved("log",options), b is not None)
            self.assertEqual(transfer_verify.resolved("probes",options), a is not None)
            # Archived programs have one locator for both kinds of requests.
            self.assertEqual(transfer_verify.resolved("log",dict(details=a)),a is not None)

    def test_fixed_blind_panel_is_independent_of_wording_and_order(self):
        grid=list(product(p.BOARDS,("zh","en"),p.LANES,p.LABELS))
        cases=[[s,l,f"placeholder {i}",t] for i,(s,l,_,t) in enumerate(grid)]
        lanes=[kind for _,_,kind,_ in grid]
        chosen=p.sample_ids(cases,lanes)
        self.assertEqual(len(chosen),60)
        self.assertEqual([dict(Counter(k[i] for k in p.select(grid,chosen))) for i in range(4)],
                         [dict.fromkeys(p.BOARDS,10),dict(zh=30,en=30),dict.fromkeys(p.LANES,20),dict.fromkeys(p.LABELS,12)])
        for row in cases:
            row[2]="new text"
        back=p.sample_ids(cases[::-1],lanes[::-1])
        self.assertEqual(p.select(grid,chosen),p.select(grid[::-1],back)[::-1])
        bad=lanes[:]
        bad[0]=p.LANES[1]
        self.assertRaises(ValueError,p.sample_ids,cases,bad)
        self.assertRaises(ValueError,p.sample_ids,cases[:-1],lanes)
        self.assertEqual(len(set(p.paths())),50)
        self.assertNotIn("panel/references.json",p.paths())
        self.assertEqual(len([s for s in p.paths() if "/index.json" in s]),3)

    def test_capture_requires_predeclared_stages(self):
        for stage,mode,model in (("previous","plain","index"),("current","full","qwen3"),
                                 ("panel","full","references"),("panel","full","index")):
            with self.assertRaises(ValueError):
                p.capture(None,stage,mode,model,None,None,None,None,None,None,[])

    def test_failed_rows_are_checked_independently(self):
        report=dict(plan=dict(steps=[]),pads={},source="input.epcb2")
        for key in ("A7.1","A7.2","A7.3"):
            report["pads"][key]=dict(net="IO",evidence=dict(mapping=5))
        for i,(a,b) in enumerate(((1,2),(1,3),(2,3)),1):
            report["plan"]["steps"].append(dict(id=f"P{i:03d}",a=f"A7.{a}",b=f"A7.{b}",
                                               nets=["IO","IO"],kind="join"))
        # Intentionally give a wrong summary to demonstrate independent selection.
        audit=dict(failed=["P003"],pending=["P001"])
        log={"P001":"open","P002":"skip"}
        for kind,key in [("pending","P003"),("skip","P002"),("mismatch","P001")]:
            info=paired_verify.checked_list(kind,report,audit,log)
            self.assertEqual([s["id"] for s in info["log_details"]],[key])
        self.assertRaises(ValueError,paired_verify.checked_list,"pass",report,audit,log)
        self.assertRaises(ValueError,paired_verify.checked_list,"skip",report,audit,{**log,"P003":"?"})
