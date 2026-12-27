"""Open all requests in the actual JavaScript desk using a local DOM stand-in."""
import json
import unittest

from tests import test_ask_lab as desk
from tools import transfer_run as trial, ask_lab


def web_cases(folder):
    _,cases,_=trial.inputs()
    info=json.loads((folder/"full/index.json").read_bytes())
    config=ask_lab.data()
    out=[]
    for i,((scene,_,question,_),row) in enumerate(zip(cases,info["runs"]),1):
        board=config["scenes"][scene]
        stdout=info["responses"][row["sha256"]]
        view=json.loads(stdout) if not row["error"] else {}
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
    if len(out)!=len(cases) or len(out)!=len(info["runs"]):
        raise ValueError("Expected one record per question")
    return out


def compare(test,folder):
    rows=web_cases(folder)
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


@unittest.skipUnless(desk.NODE,"The interactive desk check requires Node.js")
class TransferDesk(unittest.TestCase):
    def test_full_browser_selection_matches_its_cli_and_has_no_stale_answer(self):
        self.assertEqual(compare(self,trial.DATA),150)
