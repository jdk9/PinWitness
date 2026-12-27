"""Run an independent check on both scenarios before collecting any new model responses."""
import json
import unittest
from tools import field_verify as field, serial_fixture, paired_verify as score
from tests.test_desk import invoke
from pinwitness import intent, lookup, native, analysis


class FieldReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures={name:field.context(name) for name in field.field.BOARDS}

    def test_unseen_fixture_is_synthetic_and_deterministic(self):
        for rev in ("R","S"):
            self.assertEqual((serial_fixture.HOME/f"{rev}.epcb2").read_bytes(),serial_fixture.sample(rev))
        views,report,pins,steps,_,state=self.fixtures["serial"]
        self.assertEqual(report["plan"]["id"],field.SERIAL_PLAN)
        self.assertEqual(len(steps),18)
        self.assertEqual(len(pins),20)
        self.assertEqual(len(views["changes"][1]["evidence"]),2)
        self.assertEqual(state["matched"],13)
        self.assertEqual(state["skipped"],["P004","P010"])
        self.assertEqual(state["blank"],["P005","P012","P015"])

    def test_replay_real_responses_and_identify_wrong_or_missing_items(self):
        inputs=[
            ("serial","zh","按图，P010 应该通吗？","probes",["P010"]),
            ("conflict","en","Did W002 pass?","log",["W002"]),
            ("serial","en","Is CN1.1 included in the inspection plan?","coverage",["CN1.1"]),
            ("conflict","zh","J5.3 是不是换了信号？","changes",["J5.3"]),
        ]
        for scene,lang,q,goal,refs in inputs:
            with self.subTest(word=q):
                view,extra=field.contexts([(scene,lang,q,goal)],self.fixtures,field.LAST)[0]
                view,extra=score.augment([(scene,lang,q,goal)],[(view,extra)],
                                         field.field.BOARDS,self.fixtures)[0]
                extra["access_groups"]=lookup.access_groups(self.fixtures[scene][1])
                # New lookups also explain the side and explicit exclusions. Historical
                # field records remain tied to the 1.3 pin facts they actually emitted.
                if extra.get("pins"):
                    report = self.fixtures[scene][1]
                    lock = analysis.freeze(native.load(field.field.BOARDS[scene][2]))
                    extra["pins"] = lookup.points(report,lock,[p["key"] for p in extra["pins"]])
                    if goal=="coverage":
                        extra["cover_pins"]=extra["pins"]
                raw=invoke(self,"ask",*field.field.BOARDS[scene],"--question",q,"--json")
                args=("fixture",goal,dict(exit=0,error=None))
                choice=intent.classify(q).topic
                def grade(text):
                    return score.verify_answer(*args,text,view,choice,True,**extra)
                self.assertTrue(grade(raw).passed)
                for key in ("progress","detail","pins","scope"):
                    changed=json.loads(raw)
                    if key in changed:
                        del changed[key]
                        with self.assertRaises(ValueError):
                            grade(json.dumps(changed))
                case=(scene,lang,q,goal)
                self.assertTrue(field.expected_items(1,case,extra,{"1":refs}))
                self.assertFalse(field.expected_items(1,case,extra,{"1":["other"]}))
                self.assertIsNone(field.expected_items(1,case,extra,{}))
