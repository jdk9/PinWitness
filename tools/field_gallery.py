"""Additional controls and strict results for a three-way comparison on the same inputs."""
from html import escape
import json

from tools import field_verify as study, paired_run as run


def field_payload(folder=study.DATA):
    cases, results, checks, _ = study.check(folder)
    base, prior, last = study.field.VERSIONS
    keys = (*run.MODELS, "index")
    targets = json.loads((study.DATA/"targets.json").read_bytes())
    replies, records = {}, {}
    for version, rows in results.items():
        for name in rows:
            record = json.loads((folder/version/(name+".json")).read_bytes())
            replies.update(record["responses"])
            records[version, name] = record["runs"]

    def output(version, name, i):
        test = results[version][name][i]
        row = records[version, name][i]
        out = dict(chosen=test.raw, selected=test.selected, ok=test.passed,
                   error=test.error, exit=row["exit"], ref=row["sha256"])
        if "interruption" in row:
            out["interrupted"] = True
        if version == last:
            out["strict"] = test.passed and checks[name].get(i+1, True)
            out["items"] = []
            if not test.error and str(i+1) in targets:
                doc = json.loads(replies[out["ref"]])
                out["items"] = [x["key"] for x in doc.get("pins", [])]
                out["items"] += [x["id"] for x in doc.get("detail", [])]
        return out

    questions = []
    for i,(scene,lang,q,t) in enumerate(cases):
        answers = {n:[output(s,n,i) for s in (base,last)] for n in run.MODELS}
        questions.append(dict(id=i+1, scene=scene, lang=lang, text=q, goal=t, answers=answers,
                              middle={n:output(prior,n,i) for n in keys},
                              builtin=output(last,"index",i), targets=targets.get(str(i+1),[])))
    scope = dict(conflict="B 对 A · 矛盾记录", serial="S 对 R · 合成串口")
    strict = {key:sum(study.strict(results[last][key], checks[key])) for key in keys}
    found = {key:sum(checks[key].values()) for key in keys}
    return dict(questions=questions, responses=replies, scenes=scope, field=True, final=True,
                builtin=sum(r.passed for r in results[last]["index"]),
                priorBuiltin=sum(r.passed for r in results[prior]["index"]),
                marked=len(targets), strict=strict, found=found,
                summary=study.tally(cases,results[base],results[last]),
                comparison=study.tally(cases,results[prior],results[last]))


def field_section(data):
    names = dict(data["names"], index="仅内置")
    n = len(data["questions"])
    marked = data["marked"]
    rows = []
    for name, label in names.items():
        head = '<th scope="row">'+escape(label)+'</th>'
        comp = data["comparison"].get(name)
        previous = data["priorBuiltin"] if name=="index" else comp["before"]
        current = data["builtin"] if name=="index" else comp["after"]
        cells = [f"{previous}/{n}", f"{current}/{n}", f"{data['found'][name]}/{marked}",
                 f"{data['strict'][name]}/{n}"]
        rows.append("<tr>"+head+"".join(f"<td>{cell}</td>" for cell in cells)+"</tr>")
    full = sum(data["strict"][key] for key in data["names"])
    total = n*len(data["names"])
    lookup = sum(data["found"][key] for key in data["names"])
    comp = data["comparison"]["all"]
    table = "".join(rows)
    return f"""<section class="box compare">
<div class="between"><h2>问到哪一脚，能查到哪一脚吗？</h2><a href="#replay">逐题检查 ↓</a></div>
<div class="compareGrid"><div>
<p class="cap">1.3 严格通过</p><strong class="big">{full}/{total}</strong>
<p>其中 {marked} 题预先指定了要找到的脚号或步骤号。五款模型有 {lookup}/{marked*len(data['names'])} 次完整找到目标。
多给、漏给、答错或没输出，都不能通过定位检查。</p>
<p>本轮 1.2 的同题成绩是 {comp['before']}/{total}。按可比口径，1.3 改对 {comp['fixed']} 次，退步 {comp['lost']} 次。</p>
</div><div><table aria-label="按指定焊盘或步骤核对">
<thead><tr><th>同一批题</th><th>1.2</th><th>1.3</th><th>1.3 定位</th><th>1.3 严格</th></tr></thead>
<tbody>{table}</tbody></table></div></div>
<p class="note">1.2 和 1.3 两列按主题与实际返回的证据评分。严格列另要求所有点名题准确定位。
各模型收到同一内置分类器给出的检索提示，可能一起出错。内置一行单独统计。原始输出可在下方展开。
1.1 的 SmolLM2 第 40 题运行中断，计失败，不重试。这个问题也保留在对照表中。</p>
</section>"""
