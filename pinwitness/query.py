"""Look up evidence. Only the topic selector is allowed to see the question."""
from __future__ import annotations

import os
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile

from .native import BoardError
from . import intent, lookup, placement

TOPICS = {"changes": "接口变化", "probes": "双表笔步骤", "log": "测量记录", "coverage": "检查范围"}
GRAMMAR = r'root ::= " " ("changes" | "probes" | "log" | "coverage" | "other") "\n"'
FLAGS = ("--device", "none", "-ngl", "0", "--no-op-offload", "--no-kv-offload",
         "--offline", "--no-warmup", "-t", "2", "-tb", "2", "--temp", "0",
         "--no-display-prompt", "--simple-io", "--no-escape", "--color", "off",
         "--no-conversation", "-c", "2048", "-n", "7", "-r", "\n", "--grammar", GRAMMAR)


# A suggestion from the fitted classifier, visible to every optional model.
# It may be wrong. The model's own selection is still recorded without correction.
HINTS = {"changes":"pinout", "probes":"probe pair", "log":"readings",
         "coverage":"scope", "other":"unavailable"}

# A request for a list concerns the original checked observations. A skipped
# step is outstanding and does not belong to either pass or failure lists.
# Serialize these expressions for the offline viewer as well.
_WRONG_READING = (r"(?:相反|不符|不相符|不一致|不匹配|不吻合|不一样|对不上|异常|[测填记量录写]错|[填记录]反|"
                  r"偏差|错(?:误)?的?(?:读数|实测值|填报值|记录))")
_PICK = (r"(?:哪些|哪[几些]|逐[条项行]|列[出个来一下]|[只仅](?:想|要|需)?[列看查给挑取筛留报]|"
         r"挑出|找出|筛出|选出|标出|单独|所有|每[项条行]|全部|摘[出给下]|"
         r"(?:[里中]|要|帮我|请|只|仅|来|^)\s*(?:找|挑|筛|选)(?:一下|一找)?)")
_RIGHT_READING = (r"(?:[填量测记录写]对|(?<![不未没])(?:相符|一致|吻合|对得上)|"
                  r"(?:读数|记录|填报|实测值)(?:都|完全)?正确)")
_MEASURED = (r"(?:已(?:经)?(?:测过|量过|实测|[填记录]了?(?:通断|[实测读]数|实测值))|"
             r"(?<![没未])有(?:实测值|通断值|实测读数))")
_SHOW = (r"(?<![a-z])(?:all|show|which|list|extract|give|return|isolate|identify|print|pull|every|each|only|flag|find|display)"
         r"(?:(?![.]\s)[^?!。？！]){0,140}")
LOG_LISTS = {
    "mismatch": (_PICK + r".{0,56}" + _WRONG_READING + r"|" +
                 _WRONG_READING + r".{0,24}(?:哪[几些]|逐[条项行]|单独|列[出个来一下]|编号)|" +
                 _SHOW + r"(?:mismatch(?:ed|es)?|disagree(?:d|s)?|differ(?:ed|s)? from|(?:went|go|going) against|"
                 r"(?:did not|didn't|don't|doesn't|do not) match|(?:wrong|incorrect|erroneous) (?:readings?|entries|values?|results?)|"
                 r"(?:(?:recorded|entered|filled in|logged) (?:incorrectly|wrong))|(?:not |in)consistent with|"
                 r"exceptions?|failures?|failed)(?![a-z])"),
    "match": (_PICK + r".{0,56}" + _RIGHT_READING + r"|" +
              _RIGHT_READING + r".{0,24}(?:哪[几些]|列出|筛出|挑出)|" +
              _SHOW + r"(?<![a-z])(?<!not )(?<!n't )(?<!never )(?<!not a )"
              r"(?:match(?:es|ed|ing)?(?: (?:the |our |a )?(?:design|expectation|expected|drawing|prediction|plan|specification|schematic)|$)|"
              r"agree(?:d|s)? with|consistent with|correct (?:readings?|entries|values?|results?)|"
              r"(?:recorded|entered|logged) correctly)(?![a-z])"),
    "measured": (_PICK + r".{0,56}" + _MEASURED + r"|" +
                 _MEASURED + r".{0,32}(?:列出|挑出|筛出|哪几|哪些)|" +
                 _SHOW + r"(?<![a-z])(?<!not )(?<!n't )(?<!never )(?:measured values? only|(?:have|has|with) (?:an? )?"
                 r"(?:(?:measured|observed) values?|(?:recorded )?(?:open or closed|closed or open) (?:reading|result)s?))(?![a-z])"),
    "skip": (r"(?:只[列看]|列出|挑出|单独|哪些|哪几).{0,22}(?:跳过|略过|标跳|打了跳|明确跳测)|"
             r"(?<![a-z])(?:list|show|which|only|identify|extract|give).{0,68}(?:skips?|skipped|marked skip)(?![a-z])"),
    "pending": (r"(?:只[列看]|列出|单独|哪些|哪几|挑出|所有).{0,32}(?:没填过?|空白|空着|未填写?|留空)|"
                r"(?:没填过?|空白|空着|未填写?|留空).{0,22}(?:列出|挑出|摘出|找出|列个|哪几|哪些)|"
                r"(?<![a-z])(?:list|show|which|only(?! (?:have|know|had|remember|need to know))|identify|extract|give)"
                r".{0,68}(?:blanks?|empty|untouched|unfilled)(?![a-z])"),
}
LOG_LABELS = {
    "mismatch":"已填通断与设计预期相反", "skip":"明确跳过", "pending":"未填且未标跳过",
    "match":"已填通断且与设计预期一致", "measured":"已填通断值",
    "notSkipped":"没有标跳过（包括未填）", "notBlank":"已有记录（包括标跳过）",
    "notMismatch":"未列为不符（包括跳过和未填）",
}
LOG_ACCEPTS = {
    **{k:[k] for k in ("skip","pending","mismatch","match")},
    "measured":["match","mismatch"],
    "notSkipped":["match","mismatch","pending"],
    "notBlank":["match","mismatch","skip"],
    "notMismatch":["match","skip","pending"],
}
LOG_ASK = (_PICK + r"|只要|"
           r"(?<![a-z])(?:list|show|which|only|identify|extract|give|return|find|display|all|every|flag)(?![a-z])")
_NEG_ENTRY = (r"(?<![a-z])(?:not|never|weren't|wasn't|isn't|aren't|didn't|did not|haven't been|hasn't been|"
              r"except(?: for)?|excluding|exclude|without|other than|omit(?:ting)?|leave out|ignore|ignoring) "
              r"(?:(?:the|all|any|those|ones|are|been|marked|as|a|explicitly|were|entries|rows|that|left) ){0,5}")
_CN_EXCEPT = (r"(?:除去|除开|除[了掉]?|排除|去掉|不含|不包括|不算|不列|别列|忽略|不看|别看|不要|未曾|未|不曾|"
              r"没(?:有)?|不是|不[曾再]?|没有被)(?:明确|手动|标成|标记为|标为|所有|那些|已|被|打了|算作|填了|留){0,4}")
# Mask an excluded state before searching for a positive request. A blank
# row isn't a skipped row, and neither one is a successful observation.
LOG_MODIFIERS = {
    "measured":(r"(?<![a-z])(?:neither|without|except|excluding|exclude|omit|omitting|leav(?:e|ing) out|other than|ignore) "
                r"(?:(?:the|all|any|rows|entries|those|marked|as) ){0,4}"
                r"(?:(?:skipped|skips?) (?:ones |rows |entries )?(?:nor|or|and) (?:left )?(?:empty|blanks?|unfilled)|"
                r"(?:empty|blanks?|unfilled) (?:ones |rows |entries )?(?:nor|or|and) (?:marked )?(?:skips?|skipped))(?![a-z])|"
                + _CN_EXCEPT + r"(?:(?:跳过|跳测|略过|标跳)(?:和|及|或|、)(?:没填|未填|空白|留空)|"
                r"(?:没填|未填|空白|留空)(?:和|及|或|、)(?:跳过|跳测|略过|标跳))"),
    "match":(r"(?:从未|没(?:有)?|未曾|未|不曾)(?:被)?(?:测|量|记|写|报|录|填)错|"
             r"(?<![a-z])(?:did not|didn't|do not|don't|does not|doesn't|never) "
             r"(?:mismatch|disagree|differ|fail)(?![a-z])"),
    "notSkipped":(r"(?:别|不要|不用|不必|不能|请勿|未|没|没有)(?:再)?把(?:已|标记为|明确)?(?:跳过|跳测|略过|标跳)"
                  r"(?:的|项|行|这些|步骤|那些|记录){0,3}(?:算入|算进|列入|包括|算上|混进|计入|算作)|"
                  + _CN_EXCEPT + r"(?:跳过|跳测|略过|标跳|打跳)|"
                  + _NEG_ENTRY + r"(?:skips?|skipped|marked skip)(?![a-z])|(?<![a-z])(?:unskipped|non[- ]?skipped)(?![a-z])"),
    "notBlank":(_CN_EXCEPT + r"(?:空白|空着|留空|空项|未填|没填)|"
                + _NEG_ENTRY + r"(?:blanks?|unfilled|empty|untouched)(?![a-z])|(?<![a-z])non[- ]?blank(?![a-z])"),
    "notMismatch":(_CN_EXCEPT + r"(?:失败|" + _WRONG_READING + r")|"
                   + _NEG_ENTRY + r"(?:mismatch(?:ed|es)?|errors?|wrong|incorrect|erroneous|exceptions?|failures?|failed)(?![a-z])"),
}
LOG_EITHER = r"或|还是|(?<![a-z])(?:or|either)(?![a-z])"
# Reading back the requested rows and judging them is not a request to
# discard rows that fail the comparison. Keep both outcomes in that case.
LOG_JUDGEMENT = (
    r"(?:是否|是不是|能否|(?<!所)有没(?:有)?|会不会|算不算|对不对|合不合|符不符|对不对得上)"
    r".{0,32}(?:一致|相符|符合|吻合|相反|预期|图纸|要求|对得上|对不上|读数|[测填写记量][对错]|"
    r"空白|留空|跳过|填过|实测值)|"
    r"(?:一致|相符|符合|吻合|对得上|对不上|相反|错了|[测填写记量][对错]|留空|空白|跳过|填过)"
    r"(?:了|的|过|设计|预期|要求|图纸|记录){0,3}\s*(?:吗|么)|"
    r"(?<![a-z])(?:whether|if|and (?:do|does|did|is|are|was|were)|, *(?:do|does|did|is|are|was|were)) "
    r".{0,80}(?<![a-z])(?:match(?:ed|es)?|agree(?:d|s)?|consistent|correct|wrong|skipped|blank|empty)(?![a-z])"
)
LOG_MISSING = r"未测|没测|未完|没做|没量|未做|待测|欠测|未检查|漏测|(?<![a-z])(?:unmeasured|untested|outstanding|pending)(?![a-z])"
LOG_SCOPE = (r"(?:^|[,，。;；?!？！]\s*)"
             r"(?:(?:请|现在|再|只|就|先|从|看|查|核对|检查|把|在|对|通看|翻|按|回到|至于|复核|纵观|这){0,4}"
             r"(?:整[张份本套个]|全[部张份表]|所有|全部的)(?:的)?(?:通断|模拟|测量|检查|实测|填报|测试|回传)?"
             r"(?:记录|读数|数据|表单?|日志|回单|单子|结果)|"
             r"(?:(?:now |across |for |on |in |check |taking |looking at |through |throughout |from ){0,4})"
             r"(?:the |our |my |this )?(?:whole|full|entire|complete) (?:results? |measurement |test )?"
             r"(?:sheet|table|log|file|record|set of readings)(?![a-z]))")
LOCAL_RECORD = (r"(?:[pw] *#? *[0-9]+(?![0-9a-z])|\b[a-z]+[0-9]+[._:/-][a-z0-9]+|"
                r"(?:pin|pad|terminal|contact) *#? *[a-z0-9]+|[0-9一二三四五六七八九十] *号?(?:脚|针|焊盘))")


def log_request(question):
    """Switch scope only for an explicit whole-record clause after incidental context."""
    words = intent.normalize(question)
    start = re.search(LOG_SCOPE, words)
    if start and start.start() and not re.search(LOCAL_RECORD, words[:start.start()]):
        return question if len(words) != len(question) else question[start.start():]
    return question


def list_kind(question):
    from . import check_selection
    # "Skip P004" is an exclusion, "which rows were skipped" is a status.
    # Resolve the former before reading the latter, exactly as requested().
    raw = lookup.references(question,keep_exclusions=True)
    words, omitted = check_selection.exclusions(raw)
    words = (words if omitted else lookup.references(question)).lower()
    if re.search(LOG_JUDGEMENT,words):
        return None
    modifiers = set()
    if re.search(LOG_ASK,words):
        for kind, pattern in LOG_MODIFIERS.items():
            words, count = re.subn(pattern, " ", words)
            if count:
                modifiers.add(kind)
    choices = [name for name, pattern in LOG_LISTS.items() if re.search(pattern, words)]
    if modifiers=={"notSkipped"} and not choices and re.search(LOG_MISSING,words):
        return "pending"
    if not modifiers:
        return choices[0] if len(choices)==1 else None
    if len(choices)>1 or (len(modifiers)+len(choices)>1 and re.search(LOG_EITHER,words)):
        return None
    allowed = set.intersection(*(set(LOG_ACCEPTS[k]) for k in modifiers.union(choices)))
    return next((name for name,states in LOG_ACCEPTS.items() if set(states)==allowed),None)


def log_note(selection):
    within = selection.get("within")
    where = f"指定的 {len(within)} 步中" if within else "整份记录中"
    return f"{where}{selection['label']}的有 {selection['count']} 步。"


def examples(choice):
    """Two local analogues and one example of every competing intent."""
    support = [(x, t) for _, x, t in choice.neighbors if t == choice.topic][:2]
    rivals = [t for _, t in choice.scores if t != choice.topic]
    contrast = [next((x, t) for _, x, t in choice.neighbors if t == rival) for rival in rivals]
    return list(reversed(support + contrast))


def neutral_examples(neighbors):
    """The closest seven in the request's language. Nearest last, no class quotas or scores."""
    return [(text, tag) for _, text, tag in neighbors[:7][::-1]]


def prompt(question, choice, *, no_hint=False):
    lines = ["Choose a topic using the request and relevant evidence."]
    if no_hint:
        lines.extend(f"{text} -> {tag}" for text, tag in neutral_examples(choice.neighbors))
        lines.append(f"{question.strip()} ->")
    else:
        lines.extend(f"{text} | {HINTS[tag]} -> {tag}" for text, tag in examples(choice))
        lines.append(f"{question.strip()} | {HINTS[choice.topic]} ->")
    request = "\n".join(lines)
    if len(request.encode("utf-8")) > 2020:
        raise BoardError("问题过长，请缩短或直接指定 --topic")
    return request


def run_model(question, runner, model, choice, *, no_hint=False):
    """Run one trusted local binary with no report, board, log or shell arguments."""
    if not runner or runner.name not in ("llama-completion", "llama-completion.exe") or not runner.is_file():
        raise BoardError("请用 --runner 指定本地 llama-completion 程序")
    if not model or model.suffix.lower() != ".gguf" or not model.is_file():
        raise BoardError("请用 --model 指定本地 GGUF 模型文件")
    # No inherited LLAMA_ARG_* overrides, proxies, model tokens or user prompt caches.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "LANG") if k in os.environ}
    with tempfile.TemporaryDirectory(prefix="pw-query-") as folder:
        env.update(HOME=folder, USERPROFILE=folder, TMPDIR=folder, TEMP=folder, TMP=folder)
        request = Path(folder) / "question.txt"
        request.write_bytes(prompt(question, choice, no_hint=no_hint).encode("utf-8"))
        cmd = [str(runner.resolve()), "-m", str(model.resolve()), *FLAGS, "-f", str(request)]
        try:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                  cwd=folder, env=env, timeout=90)
        except subprocess.TimeoutExpired as ex:
            raise BoardError("本地模型超时，未选择主题。可改用 --topic") from ex
    if proc.returncode:
        raise BoardError(f"本地推理失败（{proc.returncode}），检查程序版本和模型文件，或使用 --topic")
    return proc.stdout.decode("utf-8")


def choose(topic, question, runner, model, *, no_hint=False):
    if topic:
        if runner or model:
            raise BoardError("--topic 无需模型。使用模型时改用 --question")
        return topic, None, None
    question = intent.validate(question)
    if len(question) < 2:
        raise BoardError("请用简短问题说明想查询的内容")
    choice = intent.classify(question)
    if not runner and not model:
        return choice.topic, None, choice
    raw = run_model(question, runner, model, choice, no_hint=no_hint)
    label = raw.strip()
    if label != "other" and label not in TOPICS:
        raise BoardError("未识别到可查的主题。请用 --topic 指定 " + " / ".join(TOPICS))
    return label, raw, choice


def _source(board, pad):
    if not pad:
        return "无该脚"
    return f"{pad['net'] or '未接'} [{board['source']}:{pad['evidence']['mapping']}]"


def answer(topic, doc, readings, names, verdict):
    """Select a view over a freshly computed report. Never interpret model-generated facts."""
    plan, old = doc["plan"], doc["baseline"]
    scope = "、".join(old["refs"]) if old and old["refs"] else "全板"
    lines = [f"{TOPICS[topic]} · {old['name'] + ' → ' if old else ''}{doc['name']} · "
             f"{scope} · {verdict[doc['status']]}"]
    if topic == "changes":
        if not old:
            raise BoardError("没有基准，无法判断换版差异。请给出 --base 或 --lock")
        evidence = doc["issues"]
        if not evidence:
            lines.append("比较范围内没有发现变化。")
        for change in evidence:
            detail = ""
            if "mm" in change:
                detail = f" · 位移 {change['mm']} mm"
            if "partner" in change:
                detail = " · 互换脚 " + change["partner"]
            if change["kind"] == "peers":
                detail = " · 远端移除 " + "、".join(change["removed"]) + " 新增 " + "、".join(change["added"])
            lines.append(f"{change['key']} {names[change['kind']]}  {_source(old, change['old'])}"
                         f" → {_source(doc, change['new'])}{detail}")
    elif topic == "probes":
        evidence = plan.get("diagnosis")
        if not evidence:
            raise BoardError("没有可用的双参照。核对基准、差异和可达范围，常规步骤请查看 check 报告")
        lines.append("仅限断电、未装元件、无外接线的独立裸板。以下为设计预期。")
        for key, pair in evidence.items():
            first, second = pair["anchors"]
            lines.append(f"固定 {key}，先碰 {first} 应通 ({pair['current']})，再碰 {second} 应断 ({pair['previous']})")
    elif topic == "log":
        if readings is None:
            raise BoardError("缺少测量记录，请用 --log 提供与计划配套的记录")
        evidence = readings
        lines.append(f"填报 {readings['tested']} 步，异常 {len(readings['failed'])} 步，"
                     f"待测 {len(readings['pending'])} 步。跳过仍属待测。")
        if not plan["steps"]:
            lines.append("没有可测点对，不能据此判定通过。")
        value = {"closed": "通", "open": "断"}
        for item in readings["mismatches"]:
            lines.append(f"{item['id']} {item['a']} ↔ {item['b']}  "
                         f"预期{value[item['expected']]}，填报{value[item['recorded']]}")
        if "conflicts" in readings:
            conflict = readings["conflicts"]
            lines.append(f"稳定导通假设下，{conflict['open'][0]} 填断，与填通的路径 "
                         + " → ".join(conflict["path"]) + " 矛盾。保留原记录，整组复测。")
    elif topic == "coverage":
        s = evidence = plan["summary"]
        lines.extend([f"选中 {len(s['selected'])}/{s['totalNets']} 网，可达 {s['accessible']} 点。"
                      f"全板未分配 {s['unassigned']} 点，所选范围排除或不可达 {len(s['hidden'])} 点，"
                      f"不足两点的网络 {len(s['singles'])} 个。",
                      f"同网逐对 {s['naive']} → 树检查 {s['joins']}，常规隔离 {s['isolate']}/{s['possible']} 网对，"
                      f"补测 {s.get('extra', 0)}，合计 {len(plan['steps'])} 步。计划次数不代表完成量。"])
    else:
        raise BoardError("没有对应的证据主题")
    lines.extend("提示  " + n for n in doc["notes"])
    lines.append(f"{plan['face']} · 计划 {plan['id'][:12]} · 仅供复核，不能证明实板质量")
    return dict(topic=topic, status=doc["status"], plan=plan["id"], board=doc["digest"],
                baseline=old, evidence=evidence, text="\n".join(lines))


def guide(topic, evidence):
    """Extra detail for natural questions. Keep the structured evidence unchanged."""
    if topic == "probes":
        return [f"{key} 本版 {pair['nets'][0]} · 旧版 {pair['nets'][1]}"
                for key, pair in evidence.items()]
    if topic == "log" and evidence["pending"]:
        pending = evidence["pending"]
        extra = " … 完整编号见 --json 的 evidence.pending" if len(pending) > 36 else ""
        return ["待测编号 " + "、".join(pending[:36]) + extra]
    if topic == "coverage":
        return ["计划步数不代表完成量。查看实测进度请用 --topic log 和同计划的 --log 文件。"]
    return []


def details(topic, evidence):
    """Supplement the summary with actual selected names and the scope exclusions."""
    lines = guide(topic, evidence)
    if topic == "coverage":
        for key, heading in (("selected", "计划网名"), ("singles", "不足两点"), ("hidden", "排除或不可达")):
            values = evidence[key]
            if values:
                tail = f" … 其余 {len(values)-20} 个见 --json 的 evidence.{key}" if len(values) > 20 else ""
                lines.append(heading + "  " + "、".join(values[:20]) + tail)
    if topic == "log":
        lines.insert(0, f"填报与预期一致 {evidence['tested'] - len(evidence['failed'])} 步。相符项也可能涉及矛盾读数。")
    return lines


def supplement(question, topic, result, readings, recorded, baseline, rows, pins):
    """Direct answers derived from the selected design evidence. No model-generated text."""
    extra, first = {}, []
    if topic == "coverage" or pins:
        data = lookup.workload(result, readings)
        first.extend(lookup.visit_text(data, p["key"]) for p in pins or ())
        if topic == "coverage":
            pair = lookup.named_pair(question, data) if question else None
            if pair:
                extra["netPair"] = pair
                first.insert(0, lookup.pair_text(pair))
            elif question:
                note = lookup.pair_issue(question, data)
                if note:
                    extra["pairWarning"] = note
                    first.insert(0, note)
            first.extend(lookup.workload_text(data))
            extra["workload"] = data
    if topic == "log":
        first.append(lookup.consistency(lookup.workload(result, readings)["measurements"]))
    if topic == "probes":
        if rows:
            keys = [p["key"] for card in rows for p in card["pins"]]
            facts = {p["key"]: p for p in lookup.points(result, baseline, keys)}
            designs = lookup.comparisons(rows, facts, result["name"], (baseline or {}).get("name"))
            extra["designs"] = designs
            first.append(lookup.DESIGN_NOTE)
            for design in designs:
                first.extend([design["prior"]["text"], design["current"]["text"]])
        pairs = lookup.reference_patterns(result["plan"], recorded, readings, rows)
        if pairs:
            extra["patterns"] = pairs
            first.append(lookup.REFERENCE_RULE)
            first.extend(item["text"] for item in pairs)
    if first:
        extra["summary"] = first
    return extra


def design_answer(result, baseline, ids, *, unplanned=False):
    pair = lookup.compare_terminals(lookup.points(result, baseline, ids), result["name"],
                                    (baseline or {}).get("name"))
    lines = [pair["prior"]["text"], pair["current"]["text"], lookup.DESIGN_LIMIT]
    if unplanned:
        lines.insert(0,lookup.NO_DIRECT)
    reply = dict(topic="probes" if unplanned else "design", status=result["status"],
                 plan=result["plan"]["id"], board=result["digest"],
                 baseline=result["baseline"], evidence=pair, text="\n".join(lines))
    if unplanned:
        reply["planned"] = False
    return reply


def explain_choice(args, reply, choice, raw):
    if args.explain and choice:
        reply["route"] = choice.explanation()
        if raw is not None:
            reply["route"]["modelHint"] = None if args.no_hint else HINTS[choice.topic]
            reply["route"]["modelPrompt"] = prompt(args.question, choice, no_hint=args.no_hint)


def coordinates(args, reply, result, baseline, ids):
    """Never expand an unbound question to other pads. The log has no measured XY."""
    if not args.xy and (args.json or not (args.pin or args.step or
            (args.question and re.search(
                r"坐标|位移|挪了|平移|偏移|多少毫米|几毫米|(?<![a-z])(?:xy|coordinates?|displacements?|mm|millimet(?:er|re)s?)(?![a-z])",
                intent.focus(args.question))))):
        return
    keys = list(dict.fromkeys(ids))
    if not keys:
        raise BoardError("请指定要对照坐标的焊盘或步骤，如 --pin J5.3 --xy 或 --step W001 --xy")
    rows = placement.positions(result, baseline, keys)
    if args.json:
        reply["positions"] = rows
        reply["positionNote"] = placement.NOTE
    else:
        lines = [placement.NOTE, *(p["text"] for p in rows)]
        if "guide" in reply:
            reply["guide"].extend(lines)
        else:
            reply["text"] += "\n" + "\n".join(lines)


def respond(args, result, readings, names, verdict, recorded=None, baseline=None):
    """Resolve the requested view. A failed external run cannot silently become a local win."""
    pins = args.pin
    exact = args.step
    if args.no_hint and not (args.question and args.runner and args.model):
        raise BoardError("--no-hint 需要同时指定 --question、--runner 和 --model")
    if args.trace_choice and not args.question:
        raise BoardError("--trace-choice 只用于 --question 选题，直接按编号查询无需选题")
    if args.design_pair:
        if args.runner or args.model:
            raise BoardError("--design-pair 直接按焊盘号查询，无需指定模型")
        reply = design_answer(result, baseline, args.design_pair)
        coordinates(args, reply, result, baseline, args.design_pair)
        print(json.dumps(reply,ensure_ascii=False) if args.json else reply["text"])
        return 0
    if args.net_pair:
        if args.xy:
            raise BoardError("--net-pair 没有唯一的焊盘位置，请使用 --step 或 --pin 查询坐标")
        if args.runner or args.model:
            raise BoardError("--net-pair 直接按网名查询，无需指定模型")
        data=lookup.workload(result,readings)
        pair=lookup.isolation_pair(data,*args.net_pair)
        text=lookup.pair_text(pair)
        print(json.dumps(dict(topic="isolation",status=result["status"],plan=result["plan"]["id"],
                              board=result["digest"],evidence=pair,text=text),ensure_ascii=False)
              if args.json else text)
        return 0
    if args.question and not args.model and not args.runner:
        raw = intent.validate(args.question)
        pool = set(result["pads"])
        if baseline:
            pool.update(baseline["pins"])
        pins = lookup.pin_expression(raw, pool, result["pads"])
        if not pins and lookup.STEP_WORD.fullmatch(intent.normalize(raw)):
            exact = lookup.steps_in(intent.normalize(raw), result["pads"], ())
    if pins:
        if args.runner or args.model:
            raise BoardError("--pin 直接按焊盘查询，无需指定模型")
        reply = lookup.by_pin(result, lookup.points(result, baseline, (k.strip() for k in pins)))
        if args.explain or not args.json:
            counts=lookup.workload(result,readings)
            reply["summary"]=[lookup.visit_text(counts,p["key"]) for p in reply["evidence"]]
            reply["text"]+="\n"+"\n".join(reply["summary"])
        coordinates(args, reply, result, baseline, (item["key"] for item in reply["evidence"]))
        print(json.dumps(reply, ensure_ascii=False) if args.json else reply["text"])
        return 0
    if exact:
        if args.runner or args.model:
            raise BoardError("--step 直接按当前计划查询，无需指定模型")
        rows = lookup.cards(result, (lookup.step_id(s) for s in exact), readings, recorded)
        reply = lookup.exact(result, rows)
        coordinates(args, reply, result, baseline, (p["key"] for row in rows for p in row["pins"]))
        print(json.dumps(reply, ensure_ascii=False) if args.json else reply["text"])
        return 0
    topic, raw, choice = choose(args.topic, args.question, args.runner, args.model, no_hint=args.no_hint)
    # Log the decision before resolving an identifier. Never copy the question,
    # board data, local paths or the log into this optional record.
    if args.trace_choice:
        trace = dict(schema="pinwitness/choice-1",index=choice.topic,reason=choice.reason,
                     raw=raw,hint=HINTS[choice.topic] if raw and not args.no_hint else None)
        print(json.dumps(trace,ensure_ascii=True,separators=(",",":")),file=sys.stderr,flush=True)
    conflict = choice is not None and choice.topic != topic
    blocked = conflict and choice.topic == "other"
    refused = topic == "other" or blocked
    if choice and topic=="probes" and not conflict:
        free = lookup.unplanned_design(args.question, result, baseline)
        if free:
            reply = design_answer(result, baseline, free, unplanned=True)
            coordinates(args, reply, result, baseline, free)
            if raw is not None:
                reply["raw"] = raw
            explain_choice(args, reply, choice, raw)
            print(json.dumps(reply,ensure_ascii=False) if args.json else reply["text"])
            return 0
    rows = []
    selected_log = None
    if not refused and choice and topic in ("log", "probes"):
        question = log_request(args.question) if topic == "log" else args.question
        ids = lookup.requested(question, result, prior=baseline)
        # Materialize and validate the requested operations *before* applying a
        # status filter. A misspelled step is not a valid empty selection.
        if ids:
            rows = lookup.cards(result, ids, readings, recorded)
        if topic == "log" and readings is not None and recorded is not None:
            kind = list_kind(question)
            if kind:
                if not ids:
                    keys = (readings["failed"] if kind=="mismatch" else readings["pending"]
                            if kind in ("skip","pending") else [s["id"] for s in result["plan"]["steps"]])
                    rows = lookup.cards(result, keys, readings, recorded)
                rows = [row for row in rows if row["result"] in LOG_ACCEPTS[kind]]
                selected_log = dict(state=kind, count=len(rows), label=LOG_LABELS[kind])
                if ids:
                    selected_log["within"] = list(ids)
    if refused:
        reply = dict(topic="other", evidence=None)
    elif rows and topic == "probes" and not result["plan"].get("diagnosis"):
        reply = dict(lookup.exact(result, rows), topic=topic)
    else:
        reply = answer(topic, result, readings, names, verdict)
        if rows:
            reply["detail"] = rows
        if choice and topic in ("changes", "coverage"):
            try:
                pads = lookup.mentioned(args.question, result["pads"], networks=True, prior=baseline,
                                        current=result["name"], include_removed=topic=="changes")
            except lookup.DirectionRequest:
                pads = topic=="changes" and lookup.paired_labels(
                    args.question, result["pads"], baseline, result["name"])
                if not pads:
                    raise
                reply["candidateNote"] = lookup.DIRECTION_LIMIT
            if pads:
                reply["pins"] = lookup.points(result, baseline, pads)
    if raw is not None:
        reply["raw"] = raw
    if selected_log:
        reply["logFilter"] = selected_log
    if conflict:
        reply["disagreement"] = dict(index=choice.topic, model=topic)
    explain_choice(args, reply, choice, raw)
    if refused:
        if args.json:
            print(json.dumps(reply, ensure_ascii=False))
        reason = "本地选题与模型不一致" if conflict else "问题不在可查询范围内或意图不明确"
        if choice and choice.reason == "assembled":
            raise BoardError("仅支持断电、未装元件、无外接线的独立裸板，不提供装配后通断指引。")
        if choice and choice.reason == "powered":
            raise BoardError("涉及带电或外接情形，不能据此给出表笔指引。仅限断电、未装元件、无外接线的独立裸板。")
        if choice and choice.reason == "ambiguous" and not conflict:
            labels = [TOPICS.get(key, "范围外") for _, key in choice.scores[:2]]
            reason = "请区分" + "与".join(labels)
        raise BoardError(reason + "。可以直接指定 --topic changes / probes / log / coverage")
    if choice or args.explain:
        lines = [] if rows and "detail" not in reply else details(topic, reply["evidence"])
        if topic == "log" and recorded is not None:
            reply["progress"] = lookup.progress(readings,recorded)
            lines.insert(0,lookup.describe_progress(reply["progress"]))
        if topic == "coverage":
            reply["scope"] = lookup.coverage(result)
            lines.insert(0,lookup.describe_coverage(reply["scope"]))
            reply["accessGroups"] = lookup.access_groups(result)
            lines = lookup.describe_access(reply["accessGroups"]) + lines
        if "pins" in reply:
            lines = [*map(lookup.describe_point, reply["pins"]), *lines]
        if "candidateNote" in reply:
            lines.insert(0,reply["candidateNote"])
        if "detail" in reply:
            joint = lookup.shared_contact(rows) if topic == "probes" else None
            if joint:
                reply["joint"] = joint
                lines.insert(0,lookup.describe_shared(joint))
            lines = [lookup.LIMIT, *map(lookup.describe, rows), *lines]
        if selected_log:
            lines.insert(0, log_note(selected_log))
        if conflict:
            lines.insert(0, f"选题有分歧。模型选择 {topic}，内置分类器建议 {choice.topic}。请核对主题。")
        if args.explain and choice:
            sample = choice.neighbors[0][1]
            lines.append(f"内置模型建议 {choice.topic} · 相近例句「{sample}」")
            if raw is not None:
                hint = "未给外部模型类别提示" if args.no_hint else f"外部模型收到的证据提示「{HINTS[choice.topic]}」"
                lines.append(f"{hint} · 原始选择 {topic}")
        if lines:
            reply["guide"] = lines
    if args.explain or choice:
        reply.update(supplement(args.question, topic, result, readings, recorded, baseline,
                                rows, reply.get("pins")))
    selected = [p["key"] for p in reply.get("pins", ())]
    selected.extend(p["key"] for row in rows for p in row["pins"])
    coordinates(args, reply, result, baseline, selected)
    if args.json:
        print(json.dumps(reply, ensure_ascii=False))
    else:
        for line in reply.get("summary",()):
            print(line)
        if "detail" in reply:
            print(*reply["guide"], sep="\n")
            print(f"本次查询的步骤属于当前计划 {result['plan']['id'][:12]}。")
        elif "pins" in reply:
            print(*reply["guide"], sep="\n")
            print(reply["text"])
        else:
            print(reply["text"])
            for text in reply.get("guide", ()):
                print(text)
    return 0
