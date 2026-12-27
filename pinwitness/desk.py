"""Build an offline, searchable snapshot of one verified plan or several public ones."""
from __future__ import annotations

from html import escape
import json

from . import intent, lookup, placement, query
from .native import BoardError, revision_labels


def selector_conditions():
    """Keep the coefficient-free safety tests on the same grammar as the desk."""
    patterns = ("UNIT", "CODE", "OUTCOME", "EXPECTED", "OBSERVATION", "FUTURE", "DEFERRED",
                "RESTART", "NEW_REQUEST", "AMENDMENT")
    return dict(auxiliaries=intent.bench.AUXILIARIES, hanWeights=intent.HAN_WEIGHTS,
                guards={**intent.bench.patterns(), **{k:getattr(intent,k) for k in patterns}})


def selector():
    intent.model()
    model = json.loads(intent.read("intent.json"))
    return dict(model, **selector_conditions(), samples=intent.samples(), terms=list(intent.table("terms.tsv")),
                kernel=intent.KERNEL_WEIGHTS,
                retrieval=dict(weights=dict(sorted(intent.MATCH_WEIGHT.items())),
                               default=intent.MATCH_DEFAULT, percent=intent.MATCH_PERCENT),
                stop=sorted(intent.STOP), focus=intent.FOCUS, ignore=intent.IGNORE,
                roles=intent.ROLES,
                frames=intent.FRAMES, outside=sorted(intent.OUTSIDE), unavailable=sorted(intent.UNAVAILABLE),
                context=sorted(intent.CONTEXT), minGap=intent.MIN_GAP, minScore=intent.MIN_SCORE)


def snapshot(report, baseline, readings, results, names, verdict, *, name="local", start=None):
    """No CAD parser in the browser. The source, readings and all reference rows are bound here."""
    plan = report["plan"]
    cards = lookup.cards(report, [s["id"] for s in plan["steps"]], readings, results)
    keys = list(dict.fromkeys([*report["pads"], *(baseline["pins"] if baseline else ())]))
    facts = lookup.points(report, baseline, keys)
    available = {"coverage": True, "changes": baseline is not None,
                 "probes": bool(plan.get("diagnosis")), "log": readings is not None}
    views = {t: query.answer(t, report, readings, names, verdict) for t in query.TOPICS if available[t]}
    if not all(v["plan"] == plan["id"] and v["board"] == report["digest"] for v in views.values()):
        raise BoardError("问答数据与规划不一致")
    if start and start not in {c["id"] for c in cards}:
        raise BoardError("起始步骤不在计划里")
    if not start and readings:
        start = next(iter(readings["failed"] or readings["pending"]), None)
    if not start and cards:
        start = cards[0]["id"]
    scope = lookup.coverage(report)
    work = lookup.workload(report,readings)
    old, current = revision_labels(report)
    return dict(name=name, title=current, current=current,
                scope=scope, scopeText=lookup.describe_coverage(scope),
                work=work, workText=lookup.workload_text(work), pairKeys=lookup.pair_keys(work),
                consistency=lookup.consistency(work["measurements"]),
                rule=lookup.REFERENCE_RULE, patterns=lookup.reference_patterns(plan, results, readings),
                designNote=lookup.DESIGN_NOTE, positionNote=placement.NOTE,
                positions={p["key"]:p for p in placement.positions(report, baseline, keys)},
                visitTexts={p["key"]:lookup.visit_text(work,p["key"]) for p in facts},
                old=old, partial=bool(baseline and baseline.get("refs")),
                plan=plan["id"], face=plan["face"],
                notes=report["notes"], cards=cards, start=start,
                supplemental=[s["id"] for s in plan["steps"] if s.get("supplemental")],
                status=verdict[report["status"]], topics={t:v["evidence"] for t,v in views.items()},
                texts={t:v["text"] for t,v in views.items()},
                allPads=list(report["pads"]), facts={p["key"]:p for p in facts},
                reasons={p["key"]:lookup.access_text(p) for p in facts},
                pointTexts={p["key"]:lookup.describe_point(p) for p in facts},
                stepTexts={s["id"]:lookup.describe(s) for s in cards})


def data(boards, names, *, public=False):
    from . import pad_names
    from . import pin_groups
    from . import check_selection, plan_query
    from . import signal_groups
    from . import subject
    return dict(public=public, selector=selector(), scenes={x["name"]:x for x in boards},
                label=dict(query.TOPICS, other="范围外", step="步骤查询", pin="焊盘查询"),
                status=lookup.STATUS, kinds=names, access=lookup.ACCESS,
                directionCandidate=lookup.DIRECTION_CANDIDATE, directionLimit=lookup.DIRECTION_LIMIT,
                logLists=query.LOG_LISTS, logLabels=query.LOG_LABELS,
                logAsk=query.LOG_ASK, logEither=query.LOG_EITHER, logModifiers=query.LOG_MODIFIERS,
                logAccepts=query.LOG_ACCEPTS, logMissing=query.LOG_MISSING,
                logScope=query.LOG_SCOPE, localRecord=query.LOCAL_RECORD, logJudgement=query.LOG_JUDGEMENT,
                forms=lookup.FORMS, signalForms=lookup.SIGNAL_FORMS, relations=lookup.RELATIONS,
                signalGroups=signal_groups.grammar(), signalLabel=lookup._LABEL,
                spoken=lookup.SPOKEN, rewrites=lookup.SPOKEN_REWRITES,
                subject=subject.PATTERNS, pinGroups=pin_groups.GRAMMAR,
                padNames=pad_names.GRAMMAR,
                numbers=lookup.NUMBERS, dismiss=lookup.DISMISS, omit=lookup.OMIT_ID,
                netPair=lookup.NET_PAIR, pairReset=lookup.PAIR_RESET,
                priorWords=lookup.PRIOR, currentWords=lookup.PRESENT,
                revision=lookup.REVISION, revArticle=lookup.REV_ARTICLE, pinRole=lookup.PIN_ROLE,
                padPair=lookup.PAD_PAIR, pairSeparator=lookup.PAIR_SEPARATOR,
                connector=lookup.CONNECTOR, pinNote=lookup.PIN_NOTE, unbound=lookup.UNBOUND,
                padClaim=lookup.PAD.pattern+lookup.PIN_NOTE,
                pad=lookup.PAD.pattern, padList=lookup.PAD_LIST,
                stepBefore=lookup.STEP_BEFORE, stepAfter=lookup.STEP_AFTER,
                stepNote=lookup.STEP_NOTE, checkSelection=check_selection.PATTERNS,
                planQuery=plan_query.grammar(),
                designValue=lookup.DESIGN_VALUE, noDirect=lookup.NO_DIRECT,
                designLimit=lookup.DESIGN_LIMIT,
                value=lookup.VALUE, limit=lookup.LIMIT)


def page(config):
    # Fill static slots in a single pass. A board name cannot create a new slot or script.
    import re
    public = config["public"]
    boards = config["scenes"]
    choices = "".join('<option value="'+escape(key, quote=True)+'">'+escape(board["title"])+'</option>'
                      for key,board in boards.items())
    html = intent.read("desk.html").decode("utf-8")
    values = dict(
        NAV=('<a href="../index.html">四步验线</a><a href="../models/field.html">模型实测</a>'
             if public else "<span>本机生成 · 只读快照</span>"),
        LABEL="选择样板和模拟记录" if public else "当前工程",
        OPTIONS=choices,
        LINKS=('<a id="report" href="../reports/diagnose/index.html">打开同一计划的报告 ↗</a>'
               '<a id="source" href="../examples/simulated-old.json">查看模拟记录 ↗</a>' if public else ""),
        NOTE=("模拟读数来自随包样例。公开网页不接收工程文件。用本机程序的 desk 命令可给自己的设计生成同样的离线问答页。"
              if public else "本页包含引脚、网名、设计差异以及生成时提供的读数。请按工程文件保护，勿随意外发。"
              "设计或记录变化后请重新生成。本页不读取后续修改，也不回写工程。"),
        FOOT=('<a href="../examples/README.md">样板与模拟记录</a>' if public else "数据保存在此文件中"),
        CONFIG=json.dumps(config,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c"),
        SELECTOR=intent.read("selector.js").decode("utf-8"),
        UI=intent.read("desk.js").decode("utf-8"),
    )
    if (sorted(re.findall(r"@@([A-Z]+)@@",html)) != sorted(values) or
            any("</script" in s.lower() for s in values.values())):
        raise BoardError("问答模板与程序版本不匹配")
    return re.sub(r"@@([A-Z]+)@@", lambda match:values[match[1]], html)


def export(path, report, baseline, readings, results, names, verdict):
    if path.suffix.lower() != ".html" or path.exists() or path.is_symlink():
        raise BoardError("选择新的 .html 文件路径，问答快照不会覆盖已有文件")
    board = snapshot(report, baseline, readings, results, names, verdict)
    payload = page(data([board],names)).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(payload)
    return len(payload)
