"""A local, inspectable comparison of first outputs. Generate only after offline verification."""
from pathlib import Path
import sys
import json
from html import escape

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import challenge, paired_run as run, paired_verify as verify

NAMES = {
    "qwen3": "Qwen3-0.6B", "smol": "SmolLM2-360M", "granite": "Granite-4.0-350m",
    "mini": "MiniCPM5-1B", "olmo": "OLMo-2-0425-1B",
}
TOPICS = dict(changes="接口变化", probes="表笔预期", log="测量记录", coverage="计划范围", other="应拒答")
LANG = {"zh":"中文","en":"英文"}
SCENES = {"forward":"B 对 A · 顶面全板", "return":"A 对 B · 底面两网"}


def payload(final):
    if final:
        cases, index, paired, _, _ = challenge.check()
        folder = challenge.DATA
        scores = challenge.scores(cases, paired)
    else:
        old, index, paired = verify.check()
        folder = run.DATA
        scores = verify.aggregate(old, paired)
        cases = [("forward",*row) for row in old]
    replies, records = {}, {}
    for name in (*paired,"index"):
        for stage in run.VERSIONS:
            if stage == "before" and name == "index":
                continue
            doc = json.loads((folder/f"{stage}-{name}.json").read_bytes())
            replies.update(doc["responses"])
            records[(stage, name)] = doc["runs"]

    def info(stage, key, i, result):
        row = records[(stage, key)][i]
        return dict(chosen=result.raw, selected=result.selected, ok=result.passed,
                    error=result.error, exit=row["exit"], ref=row["sha256"])

    questions = []
    for i,(scene,lang,q,t) in enumerate(cases):
        answers = {name:[info(stage,name,i,r) for stage,r in zip(run.VERSIONS,rows[i])]
                   for name,rows in paired.items()}
        questions.append(dict(id=i+1, scene=scene, lang=lang, text=q, goal=t, answers=answers,
                              builtin=info("after","index",i,index[i])))
    return dict(names=NAMES, models=run.MODELS, labels=TOPICS, questions=questions, responses=replies,
                summary=scores, languages=LANG, scenes=SCENES if final else {"forward":SCENES["forward"]},
                builtin=sum(r.passed for r in index), final=final)


def build_study(final=True):
    data = payload(final)
    stats = data["summary"]
    total = stats["all"]
    length = len(data["questions"])
    title = "第二轮 · 两种换版场景" if final else "第一轮 · 检索方案初测"
    name = "1.2.0" if final else "首版检索"
    def row(key, label):
        r = stats[key]
        cols = ["before","after","fixed","lost"]
        return "<tr><th scope=\"row\">"+escape(label)+"</th>"+"".join(
            f"<td>{r[c]}/{r['n']}</td>" if c in ("before","after") else f"<td>{r[c]}</td>"
            for c in cols)+"</tr>"
    rows = "".join(row(k,v) for k,v in NAMES.items())
    splits = "".join(row(k,v) for k,v in {**LANG, **data["scenes"], **TOPICS}.items() if k in stats)
    labels = {
        "TITLE": title, "VERSION": name, "COUNT": str(length), "SAMPLES": str(length*len(NAMES)),
        "BEFORE": str(total["before"]), "AFTER": str(total["after"]),
        "BEFORE_RATE": f"{100*total['before']/total['n']:.1f}%",
        "AFTER_RATE": f"{100*total['after']/total['n']:.1f}%",
        "FIXED": str(total["fixed"]), "LOST": str(total["lost"]),
        "BOTH": str(total["both"]), "NEITHER": str(total["neither"]),
        "ERRORS": str(total["after_error"]+total["before_error"]),
        "BLOCKED": str(total["blocked"]), "BUILTIN": str(data["builtin"]),
        "ROUND": "paired.html" if final else "challenge.html",
        "OTHER": "第一轮 50 题" if final else "第二轮 100 题",
        "ROWS": rows, "SPLITS": splits,
        "NOTE": ("本轮两组各 50 题，第二组将换版方向倒过来，底面只查两条网，并换用另一份记录。"
                 if final else "本轮用 720 条例句训练的首版检索方案。结果公开后，这组问题已用于调试。"),
        "CHECK": "challenge.py --verify" if final else "paired_verify.py",
        "DATA": json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c"),
        "SCRIPT": (ROOT/"lab/study.js").read_text("utf-8"),
    }
    html = (ROOT/"lab/study.html").read_text("utf-8")
    for key, value in labels.items():
        token = "@@"+key+"@@"
        if token not in html:
            raise ValueError("Missing " + token)
        html = html.replace(token,value)
    return html.encode("utf-8")
