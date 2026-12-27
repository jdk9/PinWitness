"""Changing the request must not lose the original physical conditions."""
import json
from pathlib import Path
import subprocess
import unittest

from pinwitness import intent, desk
from tests import test_ask_lab as browser
from tests.test_lab_view import NODE


def cases():
    source = Path(__file__).with_name("request-properties.tsv")
    for line in source.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            yield line.split("\t")


class RequestProperties(unittest.TestCase):
    def test_properties_with_the_same_context(self):
        training = {intent.normalize(x) for x, _, _ in intent.samples()}
        for target, q in cases():
            with self.subTest(question=q):
                self.assertNotIn(intent.normalize(q), training)
                c = intent.classify(q)
                label = c.reason if c.reason in {"powered", "assembled"} else c.topic
                self.assertEqual(label, target)
                keys = intent.concepts(intent.focus(q))
                self.assertEqual(len(keys), len(set(keys)))

    @unittest.skipUnless(NODE, "Node.js required for offline parity")
    def test_offline_semantics_and_reasons(self):
        script = Path(desk.__file__).with_name("selector.js").read_text(encoding="utf-8") + """
const [spec,qs]=JSON.parse(require("fs").readFileSync(0,"utf8"));
const m=makeSelector(spec);
process.stdout.write(JSON.stringify(qs.map(q=>{
  const v=m.classify(q);
  return [v.choice,v.reason,[...m.concepts(m.focus(q))]];
})));
"""
        questions = [q for _, q in cases()]
        proc = subprocess.run([NODE,"-e",script], input=json.dumps([desk.selector(),questions]),
                              text=True,capture_output=True,timeout=30,check=True)
        results = json.loads(proc.stdout)
        self.assertEqual(len(results),len(questions))
        for q, row in zip(questions,results):
            with self.subTest(question=q):
                c = intent.classify(q)
                self.assertEqual(row,[c.topic,c.reason,intent.concepts(intent.focus(q))])

    @unittest.skipUnless(NODE, "Node.js required for offline replay")
    def test_buttons_cannot_undo_a_physical_refusal(self):
        browser.DeskTests.play(self, r"""
scene("bus");
for (const [q,msg] of [
 ["Power is coming in over the data lead. Which two pads go with P004?",/带电/],
 ["我是要查 P004 的两个点。主电源已经关了，调试器还在往板里灌电。",/带电/],
 ["The shunt is still fitted. What does P004 require?",/装配/]
]) {
  ask("P004");
  assert.equal($("proof").hidden,false);
  for(const id of ["pairNote","designNote"]){
    const span=document.createElement("span"); span.textContent="earlier result";
    $(id).replaceChildren(span);
  }
  ask(q);
  for (const button of topics) {
    button.onclick();
    assert.match($("headline").textContent,msg,q);
    assert.equal($("raw").textContent,"",q);
    assert.equal($("proof").hidden,true,q);
    assert.equal($("links").hidden,true,q);
    assert.equal($("pairNote").textContent,"",q);
    assert.equal($("designNote").textContent,"",q);
    assert.doesNotMatch($("answer").textContent,/P004/);
  }
  $("question").value="";
  topics[1].onclick();
  assert.equal($("proof").hidden,false);
}
""")
