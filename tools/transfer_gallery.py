"""Build a read-only page from the independently validated four-way first responses."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))
from tools import study_gallery as studies, transfer_verify as verify
from tools.transfer_run import BASE, PRIOR, PLAIN, FULL, VERSIONS, DATA

SCENES = {"conflict":"换脚 · 矛盾读数", "serial":"串口 · 没测完", "bus":"总线 · 两面可达性"}
NAMES = dict(studies.NAMES,index="仅内置分类器")
TITLES = {BASE:"1.1 固定例句", PRIOR:"1.3 有提示", PLAIN:"1.4 无提示", FULL:"1.4 有提示"}
NEEDS = {"access":"分清手动排除和表面限制", "joint":"给出唯一共用端点和另一端",
         "powered":"明确拒绝带电指引", "assembled":"明确拒绝装配后指引"}


def payload(folder=DATA):
    cases, goals, rows, strict = verify.check(folder)
    load = lambda path: json.loads((folder/path).read_bytes())
    manifest = json.loads((DATA/"manifest.json").read_bytes())
    refs = {e: load(e+"/references.json") for e in (PRIOR,FULL)}
    replies = {}
    questions = [
        dict(id=i+1,scene=scene,lang=lang,text=q,goal=target,**goals[i],
             hints={e:ref[i]["index"] for e,ref in refs.items()},
             prompts={PRIOR:refs[PRIOR][i]["prompt"], PLAIN:refs[FULL][i]["plain"],
                      FULL:refs[FULL][i]["prompt"]},answers={e:{} for e in VERSIONS})
        for i,(scene,lang,q,target) in enumerate(cases)
    ]
    for e in VERSIONS:
        for name,results in rows[e].items():
            data=load(f"{e}/{name}.json")
            replies.update(data["responses"])
            for i,(result,record) in enumerate(zip(results,data["runs"])):
                query=questions[i]
                digest=record["sha256"]
                text=replies[digest]
                message=json.loads(text) if not result.error else {}
                pre=None
                err=record["stderr"]
                if e in (PLAIN,FULL) and "interruption" not in record:
                    pre,err=verify.trace(e,name,record,refs[FULL][i],text)
                raw=result.raw
                if pre:
                    raw=pre["index"] if name=="index" else pre["raw"].strip()
                found=[r["key"] for r in message.get("pins",())]
                found.extend(r["id"] for r in message.get("detail",()))
                out=dict(raw=raw, selected=result.selected, ok=result.passed,
                         strict=None if e==BASE else strict[e][name][i], found=found,
                         code=record["exit"], error=record.get("interruption") or result.error,
                         stderr=record["stderr"], diagnostic=err, ms=record["elapsed_ms"], output=digest)
                query["answers"][e][name]=out
    return dict(questions=questions,responses=replies,scenes=SCENES,needs=NEEDS,names=NAMES,
                models=verify.run.MODELS,labels=studies.TOPICS,languages=studies.LANG,
                titles=TITLES,commits={e:manifest[e]["commit"] for e in VERSIONS},
                hash=manifest["questions"])


def score(questions, edition, names, key):
    answers=[q["answers"][edition][name] for q in questions for name in names]
    if not answers or any(r[key] is None for r in answers):
        return None
    return sum(r[key] for r in answers),len(answers)


def summary(data):
    questions=data["questions"]
    names=list(data["models"])
    def cell(targets, edition, metric):
        counts=score(questions,edition,targets,metric)
        return f"{counts[0]}/{counts[1]}" if counts else "—"
    sections=[]
    for e in VERSIONS:
        wins,total=score(questions,e,names,"ok")
        ratio=f"{wins*100/total:.1f}%"
        label=escape(TITLES[e])
        exact=cell(names,e,"strict")
        sections.append(f"""<div><h3>{label}</h3><b>{ratio}</b>
<div class="meter"><i style="width:{ratio}"></i></div>
<span>可比 {wins}/{total}</span><span>严格 {exact}</span></div>""")
    body=[]
    for name in names+[None,"index"]:
        targets=names if name is None else [name]
        cols=[]
        for e in VERSIONS:
            values=[cell(targets,e,k) if name!="index" or e in (PRIOR,FULL) else "—"
                    for k in ("ok","strict")]
            cols.append(f'<td>{values[0]}<small>{values[1]}</small></td>')
        label=escape(NAMES[name]) if name else "五款合计"
        body.append('<tr><th scope="row">'+label+'</th>'+"".join(cols)+'</tr>')
    return {"SCORES":"".join(sections), "TABLE":"".join(body),
            "N":str(len(questions)), "HITS":str(sum(bool(q["items"]) for q in questions)),
            "NAMES":str(len(names)), "TOTAL":str(len(names)*len(questions)*len(VERSIONS)),
            "INDEX":cell(["index"],FULL,"strict")}


def build_transfer(folder=DATA):
    config=payload(folder)
    safe=json.dumps(config, ensure_ascii=False, separators=(",",":")).replace("<","\\u003c")
    html=(ROOT/"lab/transfer.html").read_text("utf-8")
    for k,v in summary(config).items():
        html=html.replace("@@"+k+"@@",v)
    code=(ROOT/"lab/transfer.js").read_text("utf-8")
    if "@@" in html.replace("@@DATA@@","").replace("@@SCRIPT@@","") or "</script" in code.lower():
        raise ValueError("Bad replay template")
    return html.replace("@@SCRIPT@@",code).replace("@@DATA@@",safe).encode("utf-8")
