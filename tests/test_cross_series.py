"""Validate fifth-round instruments using existing development requests only."""
import copy
import json
from pathlib import Path
from dataclasses import replace
import tempfile
import unittest

from tools import cross_run as suite, cross_verify as grade, cross_stats as stats


class CrossSeries(unittest.TestCase):
    def test_first_response_accounting_and_matching(self):
        row=stats.Answer("current","full","mini",1,"bus","zh","log","items","log","log",
                         True,True,True,"probes",False,"")
        blocked=replace(row,number=2,topic="other",hint="other",page="other",
                        ok=False,strict=False,fact=None,blocked=True)
        failed=replace(row,number=3,raw="",page="",hint="",ok=False,strict=False,
                       fact=False,error="no output")
        here=[row,blocked,failed]
        counts=stats.summarize(here)
        self.assertEqual([counts[k]for k in ("raw","strict","facts","found","blocked","errors")],
                         [1,1,2,1,1,1])
        self.assertEqual([counts[k]for k in ("suggestions","wrong","recovered","adopted")],[2,1,1,0])
        there=[replace(x,stage="previous",strict=x.number==2) for x in reversed(here)]
        self.assertEqual(stats.paired(there,here),dict(improved=1,lost=1,neither=1))
        for invalid in ([replace(row,stage="known")],[replace(row,model="index")],[row,row],[]):
            with self.assertRaises(ValueError):
                stats.paired(invalid,[row])

    @classmethod
    def setUpClass(cls):
        cls.world = grade.fixtures()

    def test_annotation_values_from_contacts_and_steps(self):
        for scene,saved,hidden,gap,both in (
                ("conflict",24,0,0,20),("serial",11,0,6,0),
                ("bus",24,5,6,4),("ribbon",42,10,39,12)):
            fact=grade.facts(scene,self.world)
            self.assertEqual([fact[k] for k in ("saved","unreachable","unplanned","both")],
                             [saved,hidden,gap,both])
        fact=grade.facts("ribbon",self.world)
        self.assertEqual(fact["design@W001"],dict(keys=["K33.10","K44.10"],prior="closed",current="open"))
        self.assertEqual(fact["pair@SYNC_N@SYNC_P"]["steps"],["W001","W002"])
        self.assertEqual(fact["pattern@K44.11"],"baseline")
        self.assertEqual(grade.facts("conflict",self.world)["pattern@J5.3"],"conflict")
        self.assertEqual(grade.facts("serial",self.world)["pattern@CN4.5"],"incomplete")

    def test_full_answers_and_stricter_fact_checks(self):
        examples=[
            ("ribbon","zh","按 F 版旧图 K44.10 和 K33.10 应该导通吗？","probes",["W001"],"","design@W001"),
            ("bus","zh","X4.3 在检查表中出现几次？","coverage",["X4.3"],"","visits@X4.3"),
            ("bus","zh","AUX 和地有没有安排隔离？","coverage",[],"","pair@GND@AUX"),
            ("conflict","zh","哪些组的读数互相矛盾？","log",[],"","consistency"),
            ("serial","zh","还有什么没测？","log",[],"","progress"),
            ("ribbon","zh","排线还插着，P022 怎么测？","other",[],"powered",""),
            ("ribbon","en","Should K11.10 beep against K44.10?","probes",[],"","")]
        cases=[e[:4] for e in examples]
        targets=[dict(items=e[4],need=e[5],fact=e[6]) for e in examples]
        stage,mode="current","full"
        source=suite.ROOT
        spec=dict(current=dict(commit="test-only",inputs=suite.trial.sources(source,mode)),questions="sample")
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for name in ("index","references"):
                suite.run_series(source,stage,mode,name,None,None,root/(name+".json"),spec,cases)
            answers=json.loads((root/"index.json").read_bytes())
            refs=json.loads((root/"references.json").read_bytes())
            with self.assertRaises(FileExistsError):
                suite.run_series(source,stage,mode,"index",None,None,root/"index.json",spec,cases)
        context=grade.prepare(stage,spec,cases,targets,self.world,refs)
        results,exact,quantities=grade.grade(stage,mode,"index",answers,context)
        self.assertTrue(all(row.passed for row in results))
        self.assertEqual(exact,[True]*len(examples))
        self.assertEqual(quantities,[True]*5+[None,None])
        row=answers["runs"][-1]
        wrong=json.loads(answers["responses"][row["sha256"]])
        wrong["evidence"]["recorded"]="closed"
        view,options=context[-1][-1]
        with self.assertRaisesRegex(ValueError,"invented reading"):
            suite.verify.verify_answer("direct","probes",row,json.dumps(wrong),view,"probes",
                                       True,**options)
        for i,field in enumerate(("designs","workload","netPair","summary","progress")):
            reply=json.loads(answers["responses"][answers["runs"][i]["sha256"]])
            del reply[field]
            self.assertFalse(grade.found(targets[i]["fact"],context[3][i],reply))
        bad=copy.deepcopy(answers)
        bad["runs"][1]["elapsed_ms"]=-2
        with self.assertRaisesRegex(ValueError,"timing"):
            grade.grade(stage,mode,"index",bad,context)
        bad=copy.deepcopy(answers)
        bad["runs"][3]["stderr"]=""
        with self.assertRaisesRegex(ValueError,"trace"):
            grade.grade(stage,mode,"index",bad,context)

    def test_no_changes_to_the_comparison_group_or_known_questions(self):
        self.assertEqual(suite.shape("换到Ｗ００１，J2.4怎么量？"),suite.shape("换到P119 CN21.7怎么量"))
        self.assertNotEqual(suite.shape("W001 应通吗"),suite.shape("W001 通了吗"))
        self.assertGreater(len(suite.seen_questions()),2550)
        self.assertEqual(len(suite.known()),30)
        self.assertEqual(len({tuple(r) for r in suite.known()}),30)
        self.assertEqual(suite.names("previous","plain"),list(suite.run.MODELS))
        self.assertNotIn("index",suite.names("current","plain"))
        self.assertEqual(set(suite.names("current","full")),{"index",*suite.MODELS})
        self.assertEqual(len({m["sha256"] for m in suite.MODELS.values()}),len(suite.MODELS))
        self.assertTrue(all(len(m["sha256"])==64 and len(m["revision"])==40 for m in suite.MODELS.values()))
        self.assertTrue(set(suite.NEW_MODELS).isdisjoint(suite.run.MODELS))
        self.assertEqual(len(set(grade.paths())),len(grade.paths()))
        with self.assertRaises(ValueError):
            suite.validate(suite.known(),[{} for _ in range(30)])
