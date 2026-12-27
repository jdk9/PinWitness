"""Preflight with intentionally small developer inputs. Never import a held-out answer."""
from pathlib import Path
from unittest.mock import patch
import copy
import unittest

from tools import contrast as c, control


class ContrastTest(unittest.TestCase):
    def test_exact_facts_and_pair_denominators(self):
        result = ([None]*6, [True,True,True,False,True,True], [None,True,False,False,None,None])
        self.assertEqual(c.complete(result), [True,True,False,False,True,True])
        self.assertEqual(c.paired(result, [[3,6],[4,5],[1,2]]), [False,False,True])
        self.assertRaises(ValueError,c.complete,(result[0],result[1],result[2][:-1]))
        self.assertEqual(len(c.paths()),72)
        self.assertEqual(len(set(c.paths())),72)
        self.assertEqual(sum(30 if stage=="known" else 240 for stage in c.STAGES
                             for mode in c.MODES for key in c.names(stage,mode) if key in c.MODELS),11220)
        self.assertEqual(c.names("previous","full"),c.names("current","full"))
        self.assertEqual(c.names("previous","plain"),c.names("current","plain"))
        self.assertNotIn("index",c.names("previous","plain"))

    def test_disjoint_coverage_and_refusal_metrics(self):
        answers = [(label,"",[]) for label in ("log","coverage","other","log")]
        controls = [("log","en",""),("other","zh",""),("changes","zh",""),("probes","en","")]
        self.assertEqual(control.report(controls,answers),
                         dict(correct=1,en=1,log=1,false_accept=1,false_reject=1,wrong_topic=1))
        self.assertRaises(ValueError,control.report,controls,answers[1:])

    def test_resolved_operands_are_not_measurements(self):
        qs = [("ribbon","zh","按 F 版 K44 的 SYNC_P 和 K11.10 按图应该通吗？","probes"),
              ("ribbon","en","What about coverage between SYNC_N and SYNC_P?","coverage")]
        marks = [dict(items=[],need="",fact=""),dict(items=[],need="",fact="pair@SYNC_N@SYNC_P")]
        spec = dict(current=dict(inputs=c.trial.sources(c.ROOT,"full")), questions="dev")
        reqs = [(s,q) for s,_,q,_ in qs]
        refs = c.trial.reference(c.ROOT, "full", reqs, boards=c.BOARDS, bindings=True)
        self.assertEqual(refs[0]["drawing"], ["K44.10","K11.10"])
        self.assertEqual(refs[1]["isolation"], ["SYNC_N","SYNC_P"])
        world = c.fixtures()
        context = c.prepare("current",spec,qs,marks,world,refs)
        draw = context[-1][0][1]["drawing"]
        self.assertFalse(draw["planned"])
        self.assertNotIn("recorded",draw["evidence"])
        self.assertEqual(draw["evidence"]["prior"]["expected"],"closed")
        self.assertEqual(draw["evidence"]["current"]["expected"],"open")
        extra = context[-1][1][1]["extras"]("coverage",[],[])
        self.assertEqual(extra["netPair"]["steps"],["W001","W002"])
        self.assertTrue(c.found(marks[1]["fact"],context[3][1],extra))
        wrong = copy.deepcopy(refs)
        wrong[1]["isolation"].reverse()
        with self.assertRaisesRegex(ValueError,"differ"):
            c.prepare("current",spec,qs,marks,world,wrong)
        spec["current"]["inputs"] = {}
        wrong[1]["isolation"] = ["one","one"]
        with self.assertRaisesRegex(ValueError,"Invalid reference"):
            c.prepare("current",spec,qs,marks,world,wrong)

    def test_controls_must_be_sent_without_labels(self):
        queries = ["Which checks have no readings?", "P012 应该是通还是断？"]
        with patch("tools.control.subprocess.run") as fake:
            fake.return_value.stdout = "[]"
            control.evaluate(Path.cwd(),queries)
            self.assertEqual(c.json.loads(fake.call_args.kwargs["input"]),queries)
        self.assertEqual([r[0] for r in control.evaluate(c.ROOT,queries)],["log","probes"])


if __name__=="__main__":
    unittest.main()
