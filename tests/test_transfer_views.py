"""Check the scoring contract without using any of the new blind questions."""
import copy
import json
import unittest

from tools import transfer_verify as verify
from tools.transfer_run import FULL, BOARDS
from tests.test_desk import invoke
from pinwitness import intent


class TransferViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = verify.fixtures()

    def test_pause_saves_a_failure_and_resume_continues_at_next_question(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import contextlib
        import io
        trial = verify.trial
        requests = [("bus",str(i)) for i in range(3)]
        info = {FULL:{"commit":"test"},"questions":"sample"}
        success = (0, '{"topic":"log"}\n', "", None)
        with TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            path=Path(d)/"test.json"
            params=(Path(d),FULL,"index",None,None,path,info,requests)
            with patch.object(trial,"invoke",side_effect=[success,KeyboardInterrupt]):
                with self.assertRaises(KeyboardInterrupt):
                    trial.capture(*params)
            first=json.loads(path.read_bytes())["runs"]
            self.assertEqual([r["id"] for r in first],[1,2])
            self.assertIsNone(first[-1]["exit"])
            self.assertEqual(first[-1]["error"],"no output")
            with self.assertRaises(ValueError):
                trial.capture(*params,resume="changed")
            with self.assertRaises(FileExistsError):
                trial.capture(*params)
            with patch.object(trial,"invoke",return_value=success) as invoke_one:
                trial.capture(*params,resume=trial.run.digest(path))
                invoke_one.assert_called_once_with(Path(d),FULL,"bus","2",None,None,boards=BOARDS)
            current=json.loads(path.read_bytes())["runs"]
            self.assertEqual(first,current[:2])
            self.assertEqual(len(current),3)
            with self.assertRaises(ValueError):
                trial.capture(*params,resume=trial.run.digest(path))

    def test_common_contact_must_be_physical_and_the_step_set_exact(self):
        cards = self.world[0]["bus"][3]
        shared = [cards[k] for k in ("P004","W002")]
        self.assertEqual(verify.common(shared)["fixed"],"X4.3")
        self.assertIsNone(verify.common([cards["P012"],cards["P016"]])["fixed"])
        raw = invoke(self,"ask",*BOARDS["bus"],"--question","P004 和 W002 哪一支表笔可以不动？","--json")
        response=json.loads(raw)
        annotations=dict(items=["P004","W002"],need="joint")
        self.assertTrue(verify.matches(response,"probes",annotations,""))
        del response["joint"]
        self.assertFalse(verify.matches(response,"probes",annotations,""))
        annotations["need"]=""
        self.assertTrue(verify.matches(response,"probes",annotations,""))
        response["detail"].append(cards["P007"])
        self.assertFalse(verify.matches(response,"probes",annotations,""))

    def test_reason_is_required_for_specific_refusals_and_exclusions(self):
        power = dict(items=[],need="powered")
        self.assertFalse(verify.matches({},"other",power,"选题有分歧"))
        self.assertTrue(verify.matches({},"other",power,"不支持带电情形，仅限独立裸板"))
        refs = dict(items=["CN1.1"],need="access")
        old=self.world[0]["serial"][2]["CN1.1"]
        new=self.world[1]["serial"]["CN1.1"]
        self.assertFalse(verify.matches(dict(pins=[old]),"coverage",refs,""))
        self.assertTrue(verify.matches(dict(pins=[new]),"coverage",refs,""))
        self.assertTrue(new["excluded"])
        self.assertFalse(new["wrongFace"])

    def test_rebuild_from_checked_in_board_and_operator_log(self):
        cases = [
            ("bus","zh","P004 和 W002 哪一支表笔可以不动？","probes"),
            ("serial","zh","CN1.1 被排除了吗？","coverage"),
            ("conflict","zh","查 W002 填得对吗？","log"),
            ("bus","zh","X4.2 换了信号吗？","changes"),
        ]
        refs=verify.trial.reference(verify.ROOT,FULL,[(s,q) for s,_,q,_ in cases])
        verify.validate_refs(FULL,refs,cases)
        contexts=verify.contexts(cases,self.world,FULL,refs)
        contexts=verify.score.augment(cases,contexts,BOARDS,self.world[0])
        for (scene,_,q,goal),(view,options) in zip(cases,contexts):
            with self.subTest(q=q):
                out=invoke(self,"ask",*BOARDS[scene],"--question",q,"--json")
                def grade(payload):
                    return verify.score.verify_answer("self-check",goal,dict(exit=0,error=None),payload,
                                                      view,intent.classify(q).topic,True,**options)
                self.assertTrue(grade(out).passed)
                original=json.loads(out)
                for key in ("joint","progress","pins","detail","scope","guide","accessGroups",
                            "summary","designs","patterns","workload"):
                    if key in original:
                        changed=copy.deepcopy(original)
                        del changed[key]
                        with self.assertRaises(ValueError):
                            grade(json.dumps(changed))
                if "pins" in original:
                    original["pins"][0]["excluded"]=not original["pins"][0]["excluded"]
                    with self.assertRaises(ValueError):
                        grade(json.dumps(original))

    def test_plain_retrieval_never_uses_fitted_class_prediction(self):
        from dataclasses import replace
        from pinwitness.query import prompt
        for q,_,_ in intent.samples()[::83]:
            choice=intent.classify(q)
            initial=prompt(q,choice,no_hint=True)
            for tag in intent.LABELS:
                alternative=replace(choice,topic=tag,scores=(),reason="ambiguous")
                self.assertEqual(initial,prompt(q,alternative,no_hint=True))
            self.assertNotIn(" | ",initial)

    def test_trace_survives_an_unresolved_request_without_exposing_the_question(self):
        from unittest.mock import patch
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from pinwitness.__main__ import main
        q="P999 按设计应该响吗？"
        for e in (FULL,verify.PLAIN):
            args=["ask",*BOARDS["bus"],"--question",q,"--json","--trace-choice",
                  "--runner","llama-completion","--model","dummy.gguf"]
            if e==verify.PLAIN:
                args.append("--no-hint")
            with patch("pinwitness.query.run_model",return_value=" probes\n"), \
                    redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err:
                code=main(args)
            self.assertEqual(code,2)
            self.assertEqual(out.getvalue(),"")
            self.assertNotIn(q,err.getvalue())
            item=dict(exit=code,error="no output",stderr=err.getvalue())
            c=intent.classify(q)
            ref=dict(index=c.topic,reason=c.reason)
            note,message=verify.trace(e,"smol",item,ref,"")
            self.assertEqual(note["raw"]," probes\n")
            self.assertEqual(note["hint"],"probe pair" if e==FULL else None)
            self.assertIn("P999",message)
            with self.assertRaises(ValueError):
                verify.trace(e,"smol",item,dict(ref,index="log"),"")
            with self.assertRaises(ValueError):
                verify.trace(e,"smol",dict(item,error=None),ref,json.dumps(dict(raw=" log\n")))
