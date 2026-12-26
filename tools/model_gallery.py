"""Build the offline, script-free replay of the public topic-selection runs."""
from contextlib import redirect_stdout
from html import escape
from io import StringIO
import json
import sys

if __package__:
    from . import model_check as checks
else:  # Imported as a sibling by python -I tools/lab.py.
    import model_check as checks
    sys.path.insert(0, str(checks.ROOT))

from pinwitness.__main__ import main
from pinwitness.query import TOPICS

LABELS = {**TOPICS, "other": "范围外拒答"}
SHORT = dict(changes="换脚", probes="表笔", log="日志", coverage="覆盖", other="报价")
LANG = {"zh": "中", "en": "英"}


def _records():
    hashes = {f: checks.sha(checks.ROOT / f) for f in checks.FILES}
    views = {"other": {"topic": "other", "evidence": None}}
    for topic in TOPICS:
        with redirect_stdout(StringIO()) as out:
            code = main(["ask", str(checks.ROOT / checks.B), "--base", str(checks.ROOT / checks.A),
                         "--log", str(checks.ROOT / checks.LOG), "--topic", topic, "--json"])
        if code:
            raise ValueError(f"Could not reproduce the {topic} view")
        views[topic] = json.loads(out.getvalue())
    runs = []
    for name in checks.MODELS:
        doc = json.loads((checks.ROOT / f"docs/evidence/models/{name}.json").read_bytes())
        with redirect_stdout(StringIO()):
            checks.verify(name, hashes, doc)
        for row in doc["results"]:
            reply = row["reply"].copy()
            chosen = reply.pop("raw").strip()
            if (views.get(chosen) != reply or row["exit"] != (2 if chosen == "other" else 0)
                    or row["passed"] != (chosen == row["expected"])):
                raise ValueError(f"{name}: saved reply differs from the local evidence")
        runs.append(doc)
    return runs, views


def _name(run):
    return escape(run["model"]["repo"].split("/")[-1].removesuffix("-GGUF"))


def _selection(run, i):
    row = run["results"][i]
    reply, expected = row["reply"], row["expected"]
    chosen, passed = reply["topic"], row["passed"]
    if passed:
        verdict = "正确拒答" if chosen == "other" else "符合预期"
    elif chosen == "other":
        verdict = "误拒答"
    else:
        verdict = "应拒答" if expected == "other" else "选错主题"
    raw = escape(json.dumps(reply["raw"], ensure_ascii=False))
    detail = ""
    if not passed and chosen != "other":
        detail = f'<details><summary>查看错选后返回的内容</summary><pre>{escape(reply["text"])}</pre></details>'
    return (f'<li class="{"ok" if passed else "miss"}"><strong>{_name(run)}</strong>'
            f'<span>{LABELS[chosen]}</span><b>{verdict}</b><code>{raw}</code>{detail}</li>')


def _case(i, runs, views, active):
    lang, question, topic = checks.CASES[i]
    score = sum(run["results"][i]["passed"] for run in runs)
    expected = views[topic].get("text", "板证无法从工程和测量日志推算价格。本题应拒答，不返回工程证据。")
    results = "".join(_selection(run, i) for run in runs)
    return f"""
<input id="q{i}" type="radio" name="question" aria-controls="answer{i}" {"checked" if active else ""}>
<label for="q{i}">{LANG[lang]} · {SHORT[topic]}<small>{score}/{len(runs)}</small></label>
<article id="answer{i}" aria-labelledby="title{i}">
<h3 id="title{i}" lang="{lang}">{escape(question)}</h3>
<p>预期选择 <b>{LABELS[topic]}</b></p>
<ul>{results}</ul>
<small>引号内为模型原始输出，按 JSON 字符串显示。\\n 表示换行。</small>
<h4>{"本题的拒答依据" if topic == "other" else "选对主题后，板证返回的证据"}</h4>
<pre>{escape(expected)}</pre></article>"""


def _score(run):
    rows = run["results"]
    counts = [sum(r["passed"] for r in rows if r["language"] == lang) for lang in LANG]
    return (f'<tr><th scope="row">{_name(run)}</th><td>{counts[0]}</td><td>{counts[1]}</td>'
            f'<td><b>{sum(counts)}/{len(rows)}</b></td></tr>')


def _source(run):
    m = run["model"]
    return (f'<p><strong>{escape(m["repo"])}</strong> · {escape(m["file"])}<br>'
            f'版本 <code>{escape(m["revision"])}</code><br>SHA-256 <code>{escape(m["sha256"])}</code></p>')


def build_gallery() -> bytes:
    runs, views = _records()
    rows = [row for run in runs for row in run["results"]]
    passed = sum(r["passed"] for r in rows)
    refused = sum(not r["passed"] and r["reply"]["topic"] == "other" for r in rows)
    wrong = len(rows) - passed - refused
    order = sorted(range(len(checks.CASES)), key=lambda i: checks.CASES[i][0] != "zh")
    focus = min(order, key=lambda i: sum(run["results"][i]["passed"] for run in runs))
    questions = "".join(_case(i, runs, views, i == focus) for i in order)
    headers = "".join(f'<th>{LANG[k]}文<br>共 {sum(c[0] == k for c in checks.CASES)} 题</th>' for k in LANG)
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>板证 · 本地模型公开对照</title><style>{STYLE}</style>
<nav><strong>板证 PinWitness</strong><a href="../index.html">← 返回验线练习</a></nav>
<main><h1>同一道题，{len(runs)} 个本地模型怎么选？</h1>
<p>模型只选主题。板证用两版工程和模拟日志查证。这里回放实测记录，不会在线推理。</p>
<section aria-label="各模型答对题数">
<div class="total">符合预期<strong>{passed} <span>/ {len(rows)}</span></strong>
<p>{wrong} 次选错主题，{refused} 次误拒答。</p><small>选题和证据都正确才计入。范围外的问题应拒答。</small></div>
<table><thead><tr><th>模型</th>{headers}<th>合计</th></tr></thead>
<tbody>{"".join(map(_score, runs))}</tbody></table></section>
<h2 id="pick">逐题复核</h2><p>选一道题，比较各模型的实际选择和原始输出。</p>
<div role="group" aria-labelledby="pick" class="picker">{questions}</div>
<details class="sources"><summary>模型文件与版本</summary>{"".join(map(_source, runs))}</details>
</main><footer>仅反映这组公开样例的测试结果，不代表通用能力或赛事认定。表笔记录均为模拟输入。</footer></html>""".encode()


STYLE = """
*{box-sizing:border-box;min-width:0}
body{margin:auto;padding:0 max(14px,4vw) 30px;max-width:1100px;background:#f4f5ed;color:#142e2a;font:16px/1.55 system-ui,"PingFang SC","Microsoft Yahei",sans-serif;overflow-wrap:anywhere}
nav{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #c9d6ce;padding:18px 0}
a,b,summary{color:#006d57}a,summary{font-weight:650;text-underline-offset:4px}
h1,h2,h4{margin:24px 0 5px}h1{font-size:clamp(26px,4vw,40px);line-height:1.22}h3{margin:0;font-size:21px}
p,ul,pre{margin:0}small,footer{font-size:14px;color:#506763}
section,article,.sources{background:#fff;border:1px solid #c9d6ce;border-radius:16px;overflow:hidden;margin-top:16px}
section{display:grid;grid-template-columns:34% 1fr}.total,article,.sources{padding:20px 24px}
.total{color:white;background:#0c322f;display:grid;align-content:center;gap:6px}.total strong{color:#70ecd1;font-size:46px;line-height:1.15}
.total span{font-size:24px}.total small{color:#b1cdc6}
table{margin:10px 18px;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{text-align:center;padding:5px 8px}th:first-child{text-align:left}thead{font-size:13px;color:#506763}
tbody tr,li{border-top:1px solid #dde5df}
.picker{margin-top:14px;display:grid;gap:8px;grid-template-columns:repeat(5,minmax(0,1fr));position:relative}
input{position:absolute;clip-path:inset(50%);width:1px;height:1px}
label,summary{cursor:pointer}label{padding:10px 4px;text-align:center;font-weight:650;background:white;border:1px solid #c9d6ce;border-radius:10px}
label small{display:block}label:hover{border-color:#006d57}
input:checked+label{background:#006d57;color:white}input:checked+label small{color:white}
input:focus-visible+label,a:focus-visible,summary:focus-visible{outline:3px solid #d7811c;outline-offset:2px}
article{grid-column:1/-1;order:1;margin-top:4px}input:not(:checked)+label+article{display:none}
ul{padding:0;margin:14px 0 6px}li{display:grid;grid-template-columns:2fr 1fr 1fr 1.35fr;gap:3px 10px;padding:10px}
.miss{background:#fff1dd}.miss b,.miss summary{color:#97360c}li details{grid-column:1/-1;font-size:14px}
code,pre{font:14px/1.65 ui-monospace,Consolas,monospace;white-space:pre-wrap}
pre{padding:14px;background:#edf6ef;border-radius:8px}.miss pre{margin-top:6px;background:white}
.sources p,footer{margin-top:16px}
@media(max-width:740px){
body{font-size:15px}section{grid-template-columns:1fr}.total,article,.sources{padding:15px}
.total strong{font-size:34px}table{font-size:14px;margin:6px}td,th{padding:6px 4px}
.picker{gap:5px}label{font-size:13px;padding:8px 0}li{grid-template-columns:1fr auto;padding:9px 5px}
li b{text-align:right;grid-column:2;grid-row:1}li code{grid-column:1;grid-row:2}
}
@media(max-width:390px){nav,label{font-size:12px}th:first-child{width:44%}.picker{gap:3px}}
"""
