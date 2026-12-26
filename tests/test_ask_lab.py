"""Exercise the actual generated HTML offline. JS is optional during Python-only installation."""
import json
import re
import subprocess
import unittest

from tests.test_lab_view import NODE, DOM
from tools import ask_lab, holdout, model_check, paired_run, challenge
from pinwitness import intent


class DeskTests(unittest.TestCase):
    def test_separate_records_and_no_remote_calls(self):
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
        source = (ask_lab.ROOT/"pinwitness/selector.js").read_text("utf-8") + """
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

    def play(self, checks, fragment="", html=None):
        html = html or ask_lab.build_ask().decode()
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
        first = next(iter(json.loads(payload)["scenes"]))
        setup += '$("scene").value='+json.dumps(first)+'; $("question").value="";\n'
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
for (const [q, why] of [
  ["Can I keep the battery hooked up while I test?", /带电/],
  ["插入了 USB，红笔放哪儿？", /带电/],
  ["Where do I probe a populated PCB?", /装配/],
  ["有元件的板，P012 怎么测？", /装配/],
]) {
  ask("P012");
  assert.match($("raw").textContent,/P012/);
  ask(q);
  assert.match($("headline").textContent, why);
  assert.equal($("proof").hidden, true);
  assert.equal($("links").hidden, true);
  assert.match($("answer").textContent, /表笔指引/);
  assert.doesNotMatch($("answer").textContent, /P012|J4\.4|J5\.3/);
  assert.equal($("raw").textContent, "");
}
ask("没有元件的裸板，红笔怎么放？");
assert.match($("answer").textContent,/P012/);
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
    @unittest.skipUnless(NODE, "Optional script check requires Node.js")
    def test_step_aliases_pin_search_scope_and_reverse_plan(self):
        self.play(r"""
ask("W ＃1");
assert.match($("headline").textContent,/W001/);
ask("不是问 P012，W1 测对了吗？");
assert.match($("headline").textContent,/W001/);
assert.doesNotMatch($("answer").textContent,/P012/);
ask("Ignore P012, which pads does W002 call for?");
assert.match($("headline").textContent,/W002/);
ask("J5 的 3 脚和 4 脚");
assert.match($("headline").textContent,/J5\.3、J5\.4/);
ask("3rd pin of J5");
assert.match($("headline").textContent,/J5\.3/);
ask("J5 的 3 脚和 J4 的 4 脚明明填了通，这条在本轮算合格吗？");
assert.match($("headline").textContent,/P012.*预期通.*填报断/);
ask("j5.3");assert.equal($("topic").textContent,"焊盘查询");
assert.match($("answer").textContent,/基准.*SDA.*249.*当前.*SCL.*249/);
assert.match($("raw").textContent,/--pin J5.3/);
$("filter").value="J5.3";$("filter").oninput();
assert.equal($("pinOptions").children.length,1);
$("pinOptions").children[0].onclick();
assert.match($("answer").textContent,/P012.*W001/);
scene("return");
assert.match($("answer").textContent,/基准.*SCL.*249.*当前.*SDA.*249/);
ask("J1.3");
assert.match($("answer").textContent,/已排除.*没有该焊盘/);
scene("serial");ask("CN4.2");
assert.match($("answer").textContent,/UART_RX.*UART_TX/);
assert.match($("scope").textContent,/08361bf1ac07/);
topics[3].onclick();
assert.match($("answer").textContent,/去重后安排 4 对，未安排 6 对/);
assert.match($("answer").textContent,/双参照新增.*UART_RX ↔ UART_TX/);
assert.match($("answer").textContent,/未安排隔离.*3V3 ↔ GND/);
topics[2].onclick();
assert.match($("answer").textContent,/已跳过 2 步，未填 3 步/);
assert.match($("headline").textContent,/异常 0 步，待测 5 步/);
topics[0].onclick();
assert.match($("answer").textContent,/CN4\.2.*换脚.*UART_RX.*UART_TX/);
assert.doesNotMatch($("answer").textContent,/J5|SDA/);
assert.equal($("report").href,"../reports/serial/index.html");
""")

    @unittest.skipUnless(NODE, "Optional script check requires Node.js")
    def test_individual_html_has_no_sample_fallback_or_live_link(self):
        import tempfile
        from pathlib import Path
        from tests.test_desk import invoke, A
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/"private.html"
            invoke(self,"desk",A,"-o",target)
            self.play(r"""
assert.equal($("scene").value,"local");
assert.equal($("scene").disabled,true);
assert.equal(topics[0].disabled,true);
assert.equal(topics[1].disabled,true);
assert.equal(topics[2].disabled,true);
assert.equal(topics[3].disabled,false);
assert.equal($("links").hidden,true);
ask("P001");assert.match($("headline").textContent,/未提供记录/);
ask("还剩几步没测？");
assert.equal($("notice").hidden,false);
assert.match($("notice").textContent,/未提供配套记录/);
assert.equal($("raw").textContent,"");
ask("J5.3");
assert.match($("answer").textContent,/无对照.*SDA/);
""","#return?question=W002",target.read_text("utf-8"))
