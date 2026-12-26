"""Run the shipped inline scripts with a small DOM stand-in. No browser or npm."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from pinwitness import analysis, render
from pinwitness.native import load
from tests.support import A, B, ROOT, artificial, point

NODE = shutil.which("node")
DOM = r"""
'use strict';
const assert = require('assert').strict;
const ids = new Map();
class Element {
  constructor() {
    this.style = {}; this.dataset = {}; this.classList = {add(){}};
    this.children = []; this.clientWidth = 320;
  }
  set id(key) { this.key = key; ids.set(key, this) }
  get id() { return this.key }
  setAttribute(k, v) { this[k] = String(v) }
  append(...items) { this.children.push(...items) }
  replaceChildren(...items) { this.children = items }
  focus() { document.activeElement = this }
  scrollIntoView() {}
}
const document = {
  getElementById: id => ids.get(id), createElement: () => new Element(),
  createElementNS: () => new Element(), createTextNode: s => s, addEventListener() {}
};
const window = document;
let confirm = () => true;
const upload = (results, plan=p.id) => $('upload').onchange({target:{files:[{
  text: async () => JSON.stringify({schema:'pinwitness/log-1', plan, results})
}]}});
"""


@unittest.skipUnless(NODE, "Optional interactive checks require Node.js")
class InteractiveChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = load(A)
        cls.normal = analysis.report(base, analysis.freeze(base))
        cls.swap = analysis.report(load(B), analysis.freeze(base), diagnose=True)

    def play(self, html, checks):
        script, = re.findall(r"<script>(.*?)</script>", html, re.S)
        elements = re.findall(r'\bid="([^"]+)"', html.split("<script>")[0])
        setup = f"for(const key of {json.dumps(elements)}) new Element().id = key;\n"
        for key, payload in re.findall(r'<script [^>]*id="(payload|fixture)"[^>]*>(.*?)</script>', html, re.S):
            setup += f"ids.get('{key}').textContent={json.dumps(payload)};\n"
        source = DOM + setup + script + "\n(async()=>{\n" + checks + """
        })().catch(e => {console.error(e);process.exitCode=1});
        """
        run = subprocess.run([NODE, "-"], input=source, encoding="utf-8",
                             capture_output=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_import_and_cycle_without_altering_readings(self):
        log = json.dumps(json.loads((ROOT / "examples" / "simulated-old.json").read_text("utf-8")))
        self.play(render.html(self.swap), "const log=" + log + ";" + r"""
        assert.equal(mode, 'review');
        await upload(log.results, log.plan);
        assert.equal(mode, 'measure');
        assert.equal(steps[cur].id, 'P012');
        assert.equal($('locate-异常').textContent, '异常 2');
        assert.equal($('locate-未测').textContent, '未测 22');
        assert.equal($('locate-待复测').disabled, true);
        $('locate-异常').onclick();
        assert.equal(steps[cur].id, 'W001');
        assert.equal(document.activeElement, $('locate-异常'));
        $('locate-异常').onclick();
        assert.equal(steps[cur].id, 'P012');
        assert.deepEqual(results, log.results);
        await upload({}, 'other');
        assert.match($('toast').textContent, /指纹不符/);
        assert.deepEqual(results, log.results);
        confirm = () => false;
        await upload({});
        assert.deepEqual(results, log.results);
        """)

    def test_skip_undo_resume_and_finish(self):
        self.play(render.html(self.swap), r"""
        const correct = Object.fromEntries(steps.map(s=>[s.id,s.kind==='join'?'closed':'open']));
        delete correct.P003;
        await upload({...correct,P001:'skip',P012:'open'});
        assert.equal(steps[cur].id, 'P012');
        assert.equal($('locate-异常').disabled, true);
        mark('closed');
        $('locate-待复测').onclick();
        assert.equal(steps[cur].id, 'P001');
        assert.equal(document.activeElement, $('reading'));
        mark(null);
        assert.equal($('locate-未测').textContent, '未测 2');
        await upload({...correct,P005:'skip'});
        assert.equal(steps[cur].id, 'P005');
        await upload(correct);
        assert.equal(steps[cur].id, 'P003');
        const finish = () => side.children.flatMap(e=>e.children).find(e=>e.textContent==='导出测量记录');
        assert.equal(finish(), undefined);
        mark('closed');
        assert.deepEqual(queues(), {'异常':[], '待复测':[], '未测':[]});
        let saved;
        download = text => {saved = JSON.parse(text)};
        finish().onclick();
        assert.deepEqual(saved, {schema:'pinwitness/log-1',plan:p.id,results});
        await upload(results);
        assert.match($('toast').textContent, /全部已测/);
        assert.equal(steps[cur].id, 'P001');
        mark('open');
        finish().onclick();
        assert.equal(saved.results.P001, 'open');
        assert.equal($('locate-异常').textContent, '异常 1');
        assert.equal($('toast').textContent, '');
        """)

    def test_empty_plan_never_reports_success(self):
        doc = analysis.report(artificial(point("J1.1")))
        self.play(render.html(doc), r"""
        await upload({});
        assert.match($('toast').textContent, /没有可测点对/);
        assert.equal($('locate-异常'), undefined);
        """)

    def test_four_contacts_show_the_next_actions_until_reset_or_switch(self):
        # lab imports its sibling builder when run from an isolated interpreter.
        with patch.object(sys, "path", sys.path.copy()):
            from tools.lab import fixture
            data = fixture(self.normal, self.swap)
        html = (ROOT / "lab" / "index.html").read_text("utf-8")
        self.play(html.replace('json">{}</script>', 'json">' + json.dumps(data) + '</script>'), r"""
        for (const rev of ['a','b']) {
          $(rev).onclick();
          assert.equal($('followup').hidden, true);
          for (let i=0; i<4; i++) $('next').onclick();
          assert.equal($('next').disabled, true);
          assert.equal($('followup').hidden, false);
          assert.equal($('counter').textContent, '4 / 4  ·  '+(rev==='a'?4:0)+' 项不符');
        }
        $('own').onclick();
        assert.equal($('guide').open, true);
        assert.equal(document.activeElement, $('guideTitle'));
        $('reset').onclick();
        assert.equal($('followup').hidden, true);
        """)
