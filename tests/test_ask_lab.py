"""Exercise the actual generated HTML offline. JS is optional during Python-only installation."""
import json
import re
import subprocess
import unittest

from tests.test_lab_view import NODE, DOM
from tools import ask_lab, holdout, model_check, paired_run, challenge
from pinwitness import intent


class DeskTests(unittest.TestCase):
    def test_three_separate_records_and_no_remote_calls(self):
        data = ask_lab.data()
        a, b, c = [data["scenes"][k] for k in ("forward", "conflict", "return")]
        self.assertEqual(a["plan"], b["plan"])
        self.assertNotEqual(a["plan"], c["plan"])
        self.assertEqual([len(x["cards"]) for x in (a,b,c)], [24,24,10])
        self.assertEqual([len(x["topics"]["log"]["pending"]) for x in (a,b,c)], [22,20,4])
        html = ask_lab.build_ask().decode()
        self.assertIn("connect-src 'none'", html)
        for bad in ("<!--CONFIG-->", "/*UI*/", "/*SELECTOR*/", "innerHTML",
                    "localStorage", "eval(", "fetch(", "XMLHttpRequest", "https://", "http://"):
            self.assertNotIn(bad, html)
        self.assertEqual(html.count("</script>"), 2)

    @unittest.skipUnless(NODE, "Optional script check requires Node.js")
    def test_python_and_web_must_agree_on_content_and_decisions(self):
        # A deterministic subset of training inputs, historical questions, controls and Unicode.
        words = [q for q,_,_ in intent.samples()[::17]] + [
            "P012 实测对吗？", "Ｐ０１２ 按设计应该通吗？", "Did P012 pass?", "What’s left to do?",
            "接着测哪一步？", "没断电，只问表笔落点", "Can I probe a powered circuit?", "SDA",
            "It is powered off. Where should the probes go?", "1.8 V 能接吗", "ABC-〇", "<b>读数</b>"]
        for records in (model_check.CASES, holdout.inputs()[0], paired_run.questions()[1]):
            words.extend(q for _,q,_ in records)
        words.extend(q for _,_,q,_ in challenge.inputs()[1])
        source = (ask_lab.ROOT/"lab/selector.js").read_text("utf-8") + """
const [spec,qs] = JSON.parse(require("fs").readFileSync(0,"utf8"));
const model=makeSelector(spec);
process.stdout.write(JSON.stringify(qs.map(q=>{
  const r=model.classify(q);
  return [r.choice,r.reason,r.ranked,r.nearest,[...model.concepts(model.focus(q))]];
})));
"""
        proc = subprocess.run([NODE,"-e",source], input=json.dumps([ask_lab.selector(),words],ensure_ascii=False),
                              encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(proc.returncode,0,proc.stderr[-1000:])
        out = json.loads(proc.stdout)
        self.assertEqual(len(out),len(words))
        for q, (key,reason,scores,nearest,concepts) in zip(words,out):
            with self.subTest(q=q):
                choice = intent.classify(q)
                self.assertEqual((key,reason), (choice.topic,choice.reason))
                self.assertEqual(tuple(map(tuple,scores)),choice.scores)
                self.assertEqual(tuple(map(tuple,nearest)),choice.neighbors[:3])
                self.assertEqual(concepts,intent.concepts(intent.focus(q)))

    def play(self, checks, fragment=""):
        html = ask_lab.build_ask().decode()
        payload, = re.findall(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
        script, = re.findall(r"<script>(.*?)</script>", html, re.S)
        setup = DOM + r"""
const $ = id=>ids.get(id);
Object.defineProperty(Element.prototype,"textContent",{
  get(){return (this.text || "")+this.children.map(x=>x.textContent).join(" ")},
  set(s){this.text=String(s);this.children=[]}
});
Element.prototype.addEventListener = function(name,callback){this["on"+name]=callback};
const topics = ["changes","probes","log","coverage"].map(t=>{
  const el=new Element(); el.dataset.topic=t; return el;
});
document.querySelectorAll = q=>{assert.equal(q,"[data-topic]");return topics;};
const ask = q=>{$("question").value=q; $("go").onclick()};
const scene = s=>{$("scene").value=s; $("scene").onchange()};
"""
        for key in re.findall(r'\bid="([^"]+)"',html.split('<script id="data"')[0]):
            setup += f'new Element().id = {json.dumps(key)};\n'
        setup += 'new Element().id = "data"; $("data").textContent = '+json.dumps(payload)+';\n'
        setup += '$("scene").value="forward"; $("question").value="P012 测对了吗？";\n'
        setup += 'const location = {hash:'+json.dumps(fragment)+'};\n'
        proc = subprocess.run([NODE,"-"], input=setup+script+"\n"+checks, encoding="utf-8",
                              capture_output=True, timeout=20)
        self.assertEqual(proc.returncode,0,proc.stderr[-1500:])

    @unittest.skipUnless(NODE, "Optional script check requires Node.js")
    def test_replay_links_select_the_original_plan_and_keep_text_literal(self):
        self.play(r"""
assert.equal($("scene").value,"return");
assert.equal($("question").value,"P002");
assert.match($("headline").textContent,/P002.*已跳过/);
assert.match($("scope").textContent,/bd2c23d890e4/);
""","#return?question=P002")
        self.play(r"""
assert.equal($("scene").value,"forward");
assert.equal($("question").value,"P012 测对了吗？");
""","#constructor?question=abc")
        self.play(r"""
assert.equal($("question").value,"<b>W001</b> & A+B");
""","#forward?question=%3Cb%3EW001%3C%2Fb%3E%20%26%20A%2BB")

    @unittest.skipUnless(NODE, "Optional script check requires Node.js")
    def test_direct_buttons_choose_record_enter_and_refuse_without_stale_data(self):
        self.play(r"""
assert.match($("headline").textContent,/P012.*预期通.*填报断/);
assert.match($("answer").textContent,/J4\.4.*241.*J5\.3.*249/);
$("quick").children[2].onclick(); assert.match($("headline").textContent,/待测 22/);
$("quick").children[3].onclick(); assert.match($("headline").textContent,/共 24/);
$("question").value="Ｐ０１２";
$("question").onkeydown({key:"Enter",isComposing:true});
assert.match($("headline").textContent,/共 24/);
$("question").onkeydown({key:"Enter",preventDefault(){}});
assert.equal($("topic").textContent,"步骤查询");
assert.equal($("explain").hidden,true);
assert.match($("raw").textContent,/--step P012/);
$("quick").children[5].onclick();
assert.match($("headline").textContent,/不提供带电/);
assert.equal($("raw").textContent,"");
assert.equal($("proof").hidden,true);
assert.equal($("links").hidden,true);
assert.doesNotMatch($("answer").textContent,/P012|J5\.3/);
for(const q of ["P999","   ","a\nb","\u202eabc","测".repeat(171),"J4.1 到 J5.3 应不应该响？"]) {
  ask(q);
  assert.equal($("notice").hidden,false,q);
  assert.equal($("raw").textContent,"");
  assert.equal($("answer").textContent,"");
}
topics[2].onclick();assert.match($("headline").textContent,/待测 22/);
assert.equal($("notice").hidden,true);
topics[0].onclick();assert.match($("answer").textContent,/SDA.*SCL/);
topics[1].onclick();assert.match($("answer").textContent,/P012/);
topics[3].onclick();assert.match($("headline").textContent,/共 24/);
""")

    @unittest.skipUnless(NODE, "Optional script check requires Node.js")
    def test_scene_change_keeps_explicit_question_updates_steps_and_reports(self):
        self.play(r"""
scene("conflict");assert.match($("headline").textContent,/W002.*预期断.*填报断/);
assert.match($("answer").textContent,/整组复测/);
scene("return");assert.match($("headline").textContent,/P002.*跳过/);
assert.equal($("report").href,"../reports/return/index.html");
assert.equal($("source").href,"../examples/simulated-return.json");
$("shortcuts").children[0].onclick();
assert.match($("answer").textContent,/J4\.4.*SCL.*J5\.3.*SDA/);
assert.match($("raw").textContent,/bd2c23d890e4/);
scene("forward");
assert.equal($("question").value,"W001");
assert.match($("answer").textContent,/J4\.3.*SDA.*J5\.3.*SCL/);
assert.match($("raw").textContent,/8b352ac39fe8/);
ask("J5.3 到 J4.4 刚才量出来通了吗？");
assert.match($("headline").textContent,/P012.*填报断/);
ask("J5.3 与 J5.4 分别要用哪些参照脚？");
assert.match($("headline").textContent,/4 个相关步骤/);
ask("P012"); scene("return");
assert.equal($("notice").hidden,false);
assert.equal($("proof").hidden,true);
topics[2].onclick();
assert.match($("headline").textContent,/异常 1 步，待测 4 步/);
assert.match($("answer").textContent,/P007.*W001.*P004/);
topics[3].onclick();
assert.match($("headline").textContent,/共 10/);
assert.match($("answer").textContent,/J1\.3/);
""")
