"""Build a self-contained sample question desk. Nothing is sent to a remote model."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from pinwitness import intent, lookup, analysis, query, native
from pinwitness.__main__ import NAMES, VERDICT, audit_readings

SCENES = (
    ("forward", "换版 · 两项异常", "B", "A", "simulated-old", {}),
    ("conflict", "换版 · 读数矛盾", "B", "A", "simulated-conflict", {}),
    ("return", "备用板 · 跳过与复测", "A", "B", "simulated-return",
     dict(face="bottom", nets=["SDA","SCL"], skip=["J1.3"])),
)


def selector():
    intent.model()
    doc = json.loads(intent.read("intent.json"))
    guards = {k: getattr(intent, k) for k in ("UNIT","OFF","ENERGY","CODE","OUTCOME","EXPECTED","OBSERVATION","FUTURE")}
    return dict(doc, samples=intent.samples(), terms=list(intent.table("terms.tsv")),
                stop=sorted(intent.STOP), focus=intent.FOCUS, ignore=intent.IGNORE, guards=guards,
                outside=sorted(intent.OUTSIDE), context=sorted(intent.CONTEXT),
                minGap=intent.MIN_GAP, minScore=intent.MIN_SCORE)


def scene(name, title, current, old, sample, options):
    base = ROOT/"examples"
    now, prior = (native.load(base/("LineCheck-"+x)) for x in (current, old))
    report = analysis.report(now, analysis.freeze(prior), diagnose=True, **options)
    plan = report["plan"]
    path = sample + ".json"
    log = json.loads((base/path).read_bytes())
    checks = audit_readings(plan, log, True)
    cards = lookup.cards(report, [s["id"] for s in plan["steps"]], checks, log["results"])
    views = {t:query.answer(t, report, checks, NAMES, VERDICT) for t in query.TOPICS}
    if not all(v["plan"] == log["plan"] and v["board"] == now.digest for v in views.values()):
        raise ValueError("Unrelated records or boards")
    return dict(name=name, title=title, current=current, old=old, file=path, face=plan["face"],
                plan=plan["id"], cards=cards, topics={t:v["evidence"] for t,v in views.items()},
                texts={t:v["text"] for t,v in views.items()}, allPads=list(report["pads"]),
                stepTexts={s["id"]:lookup.exact(report, [s])["text"] for s in cards})


def data():
    return dict(selector=selector(), scenes={x[0]:scene(*x) for x in SCENES},
                label=dict(query.TOPICS, other="范围外", step="步骤查询"), status=lookup.STATUS,
                value=lookup.VALUE, limit=lookup.LIMIT)


def build_ask():
    html = (ROOT/"lab/ask.html").read_text("utf-8")
    for marker, payload in (
            ("<!--CONFIG-->", json.dumps(data(), ensure_ascii=False, separators=(",",":")).replace("<","\\u003c")),
            ("/*SELECTOR*/", (ROOT/"lab/selector.js").read_text("utf-8")),
            ("/*UI*/", (ROOT/"lab/ask.js").read_text("utf-8"))):
        if html.count(marker) != 1 or "</script" in payload.lower():
            raise ValueError("Bad inline data placeholder")
        html = html.replace(marker, payload)
    return html.encode("utf-8")
