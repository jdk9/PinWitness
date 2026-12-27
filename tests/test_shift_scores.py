"""Synthetic checks for the seven-board grader, independent of the exam questions."""
import copy
import json
from pathlib import Path
import tempfile
from unittest import TestCase

from tools import shift_scores as score, shift_study as study, shift_panel as panel


def result(view, *, code=0, reason="classified", detail="", choice=None):
    token = dict(schema="pinwitness/choice-1",index=choice or view["topic"],reason=reason)
    return dict(id=1,exit=code,stderr=json.dumps(token)+"\n"+detail,stdout=json.dumps(view))


def sample():
    a,b,c = "XA41.1","XA41.2","ZB16.7"
    traces = {p:dict(current=dict(net="TEST",source="test.epcb2",line=i),
                     prior=dict(net="REF",source="base.epcb2",line=i+8)) for i,p in enumerate((a,b,c),13)}
    steps = {k:dict(pads=[a,p],expected="closed",actual=None,outcome="pending")
             for k,p in (("P700",b),("P701",c))}
    points = {x:dict(surface="top",access="accessible",wrongFace=False,excluded=False,
                    steps=[k for k,s in steps.items() if x in s["pads"]]) for x in traces}
    world = dict(plan="plan",trace=traces,pads=points,steps=steps,facts={"both":0})
    rows = [dict(id=k,pins=[dict(key=p,**traces[p]["current"]) for p in s["pads"]],
                 expected="closed",recorded=None,result="pending") for k,s in steps.items()]
    return world,dict(topic="probes",plan="plan",evidence={},detail=rows,joint=dict(fixed=a))


class ShiftTests(TestCase):
    def test_exact_steps_and_source_are_both_required(self):
        world,body=sample()
        answer=dict(items=["P701","P700"],need="joint",fact="")
        question=("a","zh","","probes")
        score.check_goal("probes",answer,world)
        self.assertTrue(score.grade(result(body),question,answer,world)["complete"])
        self.assertFalse(score.grade(result(body,choice="log"),question,answer,world)["complete"])
        self.assertFalse(score.grade(result(body,code=2),question,answer,world)["complete"])
        self.assertFalse(score.grade(dict(exit=-1,stderr="timeout",stdout=""),question,answer,world)["complete"])
        def check(change):
            altered=copy.deepcopy(body)
            change(altered)
            self.assertFalse(score.grade(result(altered),question,answer,world)["complete"])
        check(lambda b: b["detail"].pop())
        check(lambda b: b["detail"].append(b["detail"][0]))
        check(lambda b: b["joint"].update(fixed="XA41.2"))
        check(lambda b: b.update(plan="other-plan"))
        check(lambda b: b["detail"][1].update(recorded="skip"))
        check(lambda b: b["detail"][0].update(expected="open"))
        check(lambda b: b["detail"][0].update(result="skip"))
        check(lambda b: b["detail"][0]["pins"][0].update(line=300))

    def test_missing_document_and_wrong_access(self):
        world,_=sample()
        k="XA41.1"
        info=world["pads"][k]
        pin=dict(key=k,onFace=info["surface"],**world["trace"][k],
                 **{name:info[name] for name in ("steps","access","wrongFace","excluded")})
        good=dict(topic="coverage",plan="plan",evidence={},pins=[pin])
        goal=dict(items=[k],need="access",fact="")
        q=("a","en","","coverage")
        score.check_goal("coverage",goal,world)
        self.assertTrue(score.grade(result(good),q,goal,world)["complete"])
        for change in (dict(excluded=True),dict(steps=[]),dict(wrongFace=True),dict(prior=None),dict(onFace="bottom")):
            other=dict(good,pins=[dict(pin,**change)])
            self.assertFalse(score.grade(result(other),q,goal,world)["complete"])
        with self.assertRaises(ValueError):
            score.check_goal("coverage",dict(goal,items=["UNKNOWN.78"]),world)
        with self.assertRaises(ValueError):
            score.check_goal("coverage",dict(goal,items=[]),world)
        with self.assertRaises(ValueError):
            score.check_goal("probes",dict(items=["P700"],need="joint",fact=""),world)

    def test_refusals_do_not_pass_with_protected_evidence_or_a_wrong_reason(self):
        q=("a","en","","other")
        g=dict(items=[],fact="",need="powered")
        view=dict(topic="other",evidence=None)
        def grade(data,reason="powered"):
            return score.grade(result(data,code=2,reason=reason,detail="带电 / 裸板"),q,g,{})
        self.assertTrue(grade(view)["complete"])
        self.assertFalse(grade(view,"ambiguous")["complete"])
        self.assertFalse(grade(dict(view,pins=["XA41.1"]))["complete"])
        self.assertTrue(grade(dict(view,evidence=[]))["exposed"])
        self.assertFalse(grade(dict(view,evidence=[]))["complete"])

    def test_paired_score_requires_both_answers(self):
        cases=[dict(previous={"complete":True},current={"complete":b})for b in (False,True)]
        paired=study.paired_results(cases,[dict(left=1,right=2)])
        self.assertEqual((paired[0]["previous"],paired[0]["current"]),(True,False))

    def test_external_error_remains_an_error_when_blocked(self):
        ref=result(dict(topic="other",evidence=None),reason="powered",detail="带电 / 裸板",code=2)
        trace=score.trace(ref)
        raw=" probes\n"
        value=dict(ref,question=1,error=None,stdout=json.dumps(dict(topic="other",evidence=None,raw=raw)),
                   stderr=json.dumps(dict(trace,raw=raw,hint="unavailable"))+"\n带电 / 裸板")
        args=([("a","en","","other")],[dict(items=[],need="powered",fact="")],{"a":{}},[1],[ref])
        row,=panel.evaluate([value],*args)
        self.assertEqual((row["first"],row["blocked"],row["complete"],row["exposed"]),("probes",True,False,False))
        with self.assertRaises(ValueError):
            panel.evaluate([dict(value,stderr=value["stderr"].replace("unavailable","probe pair"))],*args)
        empty,=panel.evaluate([dict(value,exit=-1,stderr="",stdout="",error="timeout")],*args)
        self.assertTrue(empty["empty"])
        self.assertFalse(empty["complete"])

    def test_dropped_or_reordered_transcript_is_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"commands.jsonl"
            p.write_text('{"id":1}\n{"id":2}\n',encoding="utf-8")
            self.assertEqual(len(study.transcript(p,2)),2)
            with self.assertRaises(ValueError):
                study.transcript(p,3)
            p.write_text('{"id":2}\n{"id":1}\n',encoding="utf-8")
            with self.assertRaises(ValueError):
                study.transcript(p,2)
