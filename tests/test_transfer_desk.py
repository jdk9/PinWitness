"""Regression on opened questions. The untouched 1.4 results are checked separately."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import unittest

from pinwitness.__main__ import main
from tests import test_ask_lab as desk
from tools import transfer_run as trial, ask_lab, transfer_verify as verify


def local_rows(cases, boards):
    """Run the current checkout. Do not use the archived CLI as an oracle for a newer page."""
    for scene,_,question,_ in cases:
        argv = [str(trial.ROOT/a) if a.startswith("examples/") else a for a in boards[scene]]
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["ask", *argv, "--question", question, "--json"])
        body = stdout.getvalue()
        yield dict(exit=code, stderr=stderr.getvalue(), error=not body), json.loads(body or "{}")


def web_cases(cases, records):
    config=ask_lab.data()
    out=[]
    for i,((scene,_,question,_),(row,view)) in enumerate(zip(cases,records),1):
        board=config["scenes"][scene]
        pins=[p["key"] for p in view.get("pins",[])]
        steps=[c["id"] for c in view.get("detail",[])]
        topic=view.get("topic")
        labels=config["label"]
        evidence=[]
        for token in pins:
            evidence.extend(["--pin "+token,board["pointTexts"][token]])
        for token in steps:
            evidence.extend(["--step "+token,board["stepTexts"][token]])
        out.append(dict(id=i,scene=scene,q=question,topic=labels.get(topic,"未定位"),
                        protected=bool(row["exit"]),error=bool(row["error"]),
                        safety="带电" if "带电" in row["stderr"] else "装配" if "装配" in row["stderr"] else "",
                        plan=board["plan"],pins=pins,steps=steps,lines=evidence,
                        reasons=[board["reasons"][k] for k in pins],
                        fixed=(view.get("joint") or {}).get("fixed")))
    if len(out)!=len(cases) or len(out)!=len(records):
        raise ValueError("Expected one record per question")
    return out


def compare(test,cases,records):
    rows=web_cases(cases,records)
    desk.DeskTests.play(test,"const checks = "+json.dumps(rows,ensure_ascii=False)+";\n"+r"""
for(const t of checks){
  if($("scene").value!==t.scene) scene(t.scene);
  ask(t.q);
  const msg="#"+t.id+" "+t.q;
  const raw=$("raw").textContent, answer=$("answer").textContent;
  assert.equal($("topic").textContent,t.topic,msg);
  assert.equal($("proof").hidden,t.protected,msg);
  assert.equal($("links").hidden,t.protected,msg);
  if(t.protected) {
    assert.equal(raw,"",msg);
    if(t.safety) assert.ok($("headline").textContent.includes(t.safety),msg);
    if(t.error) assert.equal($("notice").hidden,false,msg);
    continue;
  }
  assert.ok(raw.endsWith(t.plan),msg);
  const lines=raw.split("\n");
  for(const s of t.lines) assert.ok(raw.includes(s),msg+" missing "+s);
  for(const phrase of t.reasons) assert.ok(answer.includes(phrase),msg+" missing "+phrase);
  for(const [prefix,keys] of [["--pin ",t.pins],["--step ",t.steps]]){
    assert.deepEqual(lines.filter(line=>line.startsWith(prefix)).map(line=>line.slice(prefix.length)),keys,msg);
  }
  if(t.fixed) assert.ok(answer.includes("公共焊盘 "+t.fixed),msg);
}
""")
    return len(rows)


class TransferDesk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _,cls.cases,cls.targets=trial.inputs()
        cls.records=list(local_rows(cls.cases,trial.BOARDS))

    def test_current_topics_and_marked_points_on_the_open_set(self):
        self.assertEqual(len(self.records),150)
        for case,goal,(row,view) in zip(self.cases,self.targets,self.records):
            with self.subTest(question=case[2]):
                self.assertFalse(row["error"])
                self.assertEqual(view["topic"],case[-1])
                self.assertEqual(row["exit"],2 if case[-1]=="other" else 0)
                self.assertTrue(verify.matches(view,case[-1],goal,row["stderr"]))
                if case[0]=="bus" and case[-1]=="coverage":
                    self.assertIn("已填通断 22 步，待测 0 步","".join(view["summary"]))
                    self.assertNotIn("含未测项目","".join(view["guide"]))

    @unittest.skipUnless(desk.NODE,"The interactive desk check requires Node.js")
    def test_full_browser_selection_matches_its_cli_and_has_no_stale_answer(self):
        self.assertEqual(compare(self,self.cases,self.records),150)
