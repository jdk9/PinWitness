"""Point a question at named steps on this exact plan. No generated pad names."""
from __future__ import annotations
from itertools import combinations, islice
import math
import re
import unicodedata

from . import intent
from .native import BoardError


STEP = re.compile(r"(?<![A-Za-z0-9_])([PW][0-9]{3,})(?![A-Za-z0-9_]|\.[A-Za-z0-9])", re.I | re.ASCII)
# v1.2 (archived) required three digits. Current queries can also use P 7, W1 or W #2.
STEP_WORD = re.compile(intent.CODE, re.I | re.ASCII)
DISMISS = tuple(x for x in intent.IGNORE if x not in
                ("i haven't measured", "i have not tested", "before i measure")) + (
                    "先别问", "先不要看", "不用管", "先不用管", "别给我看", "别看")
PAD = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]+[0-9]+\.[A-Za-z0-9]+)(?![A-Za-z0-9_])")
VALUE = {"closed": "通", "open": "断"}
STATUS = {"no-log": "未提供记录", "pending": "待测，未填写", "skip": "已跳过，仍待测",
          "match": "填报与预期一致", "mismatch": "填报与预期不符"}
LIMIT = "仅限断电、未装元件、无外接线的独立裸板。通断预期来自设计，填报来自所给记录。"


# Parse only explicit designators. Resolve aliases via the actual pad table and keep
# the original key even when the user capitalises the designator differently.
NUMBERS = dict(zip(("零","一","二","三","四","五","六","七","八","九","十",
                    "zero","one","two","three","four","five","six","seven","eight","nine","ten"),
                   [str(n) for n in range(11)] * 2))
ORDINALS = "first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth"
NUMBERS.update({w: str(i) for i,w in enumerate(ORDINALS.split("|"), 1)})
for _i in range(11, 100):
    _digits = "零一二三四五六七八九"
    _tens, _ones = divmod(_i,10)
    NUMBERS[(_digits[_tens] if _tens>1 else "")+"十"+(_digits[_ones] if _ones else "")] = str(_i)
_REF = r"(?<![a-z0-9_])([a-z]+[0-9]+)(?![0-9])"
_NUMBER = (r"([0-9]+|[二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九零]|"
           r"zero|one|two|three|four|five|six|seven|eight|nine|ten)")
_EN_PIN = r"(?:pin|terminal|contact|pad)"
_ZH_PIN = r"(?:号(?:脚|针|引脚|焊盘|管脚)?|脚|针|引脚|焊盘|管脚)"
# Each pattern captures the designator, first number and optionally a second
# number. Reverse English forms put the numeral first. The web UI imports these.
FORMS = (
    (_REF + r"\s*[#:]\s*" + _NUMBER + r"(?![a-z0-9_])", False),
    (_REF + r"[.]\s*([0-9]+)\s*[/&、]\s*([0-9]+)(?![a-z0-9_.])", False),
    (_REF + r"\s*的?\s*(?:针脚|管脚|引脚|脚|焊盘)\s*" + _NUMBER +
     r"(?![a-z0-9_])(?:\s*[、,和及与/]\s*(?:针脚|管脚|引脚|脚|焊盘)?\s*" +
     _NUMBER + r"(?![a-z0-9_]))?", False),
    (_REF + r"\s*的?\s*第?\s*" + _NUMBER + r"\s*(?:(?:" + _ZH_PIN +
     r")?\s*(?:[、,和及与/]|搭|对|跟|到|连到|连着|接到|碰|配|比|接|至)\s*第?\s*" +
     _NUMBER + r"\s*(?:两[个只]?)?\s*)?" + _ZH_PIN, False),
    (_REF + r"(?:'s)?\s+" + _EN_PIN + r"s?\s*#?\s*" + _NUMBER +
     r"(?![a-z0-9_])(?:\s*(?:,|and|&|to|versus|against|with|vs\.?)\s*(?:" +
     _EN_PIN + r"\s*)?" + _NUMBER + r"(?![a-z0-9_]))?", False),
    (r"(?<![a-z])" + _EN_PIN + r"\s*#?\s*" + _NUMBER + r"\s+(?:of|at|on|for)\s+" +
     _REF + r"(?![a-z0-9_])", True),
    (_REF + r"(?:'s)?\s+" + _NUMBER + r"(?:st|nd|rd|th)\s+" + _EN_PIN + r"(?![a-z])", False),
    (r"(?<![a-z])" + _EN_PIN + r"s?\s*#?\s*" + _NUMBER + r"\s*(?:and|&|to|/)\s*"
     r"(?:" + _EN_PIN + r"\s*)?#?\s*" + _NUMBER + r"\s+(?:of|at|on|for)\s+" +
     _REF + r"(?![a-z0-9_])", True),
    (_REF + r"(?:'s)?\s+(" + ORDINALS + r")(?:\s+and\s+(" + ORDINALS +
     r"))?\s+" + _EN_PIN + r"s?(?![a-z])", False),
    (r"(?<![a-z])(" + ORDINALS + r")(?:\s+and\s+(" + ORDINALS + r"))?\s+" +
     _EN_PIN + r"s?\s+(?:of|at|on|for)\s+" + _REF + r"(?![a-z0-9_])", True),
    (r"(?<![a-z0-9_])" + _NUMBER + r"(?:st|nd|rd|th)\s+" + _EN_PIN +
     r"\s+(?:of|at|on|for)\s+" + _REF + r"(?![a-z0-9_])", True),
)

# Only explicit connector + net constructions. Never substitute SDA for DATA,
# assume a particular supply voltage, or choose between duplicate ground pads.
_SIGNAL = r"([a-z0-9_+#/-]{1,64})"
_EN_SIGNAL = (r"(?!(?:a|an|and|or|but|any|which|what|whose|this|that|the|on|to|vs|of|for|"
              r"with|against|at|other|next|old|new|another|second|each|every|same|one|first|last) +)"
              + _SIGNAL)
SIGNAL_FORMS = (
    (_REF + r"(?:'s)? +" + _EN_SIGNAL + r" +(?:pin|pad|contact|terminal)(?![a-z0-9_])", False),
    (r"(?<![a-z0-9_])" + _EN_SIGNAL + r" +(?:pin|pad|contact|terminal) +(?:on|of|at) +" +
     _REF + r"(?![a-z0-9_])", True),
    (_REF + r" *(?:的|上|上的|那边的)? *" + _SIGNAL + r" *(?:信号)?(?:脚|端子|焊盘|引脚|针)", False),
    (_REF + r" *@ *" + _SIGNAL + r"(?![a-z0-9_])", False),
)


def signals(words, pool):
    """Return positions and keys only when exactly one pad carries that net on that connector."""
    for pattern, reverse in SIGNAL_FORMS:
        for m in re.finditer(pattern, words, re.I | re.ASCII):
            ref, net = m.groups()[::-1] if reverse else m.groups()
            if net.lower() in NUMBERS or re.fullmatch(r"[0-9]+(?:st|nd|rd|th)?",net,re.I):
                continue
            matches = [key for key,p in pool.items()
                       if key.rsplit(".",1)[0].lower()==ref.lower()
                       and (p["net"] or "").lower()==net.lower()]
            if len(matches)!=1:
                raise BoardError(f"{ref} 不能按当前网名 {net} 确定唯一焊盘，请改用明确脚号")
            yield m.start(), matches[0]


def step_id(text):
    """Normalize an explicit step only. The caller must confirm it exists in the plan."""
    text = unicodedata.normalize("NFKC", text).strip()
    if not STEP_WORD.fullmatch(text):
        raise BoardError("需要当前计划的步骤编号，例如 P012 或 W001")
    compact = text.upper().replace("#", "").replace(" ", "")
    return compact[0] + compact[1:].zfill(3)


def references(text):
    """Drop a clause the user explicitly sets aside, retaining case and pin separators."""
    text = unicodedata.normalize("NFKC", text).replace("’", "'")
    clauses = re.split(r"[，。;；,?!？！]+|[.](?=\s)", text)
    keep = [c for c in clauses if c.strip() and not c.strip().lower().startswith(DISMISS)]
    return ", ".join(keep).strip() or text


def steps_in(text, pool, pads):
    refs = {key.split(".", 1)[0].upper() for key in pool}
    matches = []
    for match in STEP_WORD.finditer(text):
        token = match[0].upper()
        # P1 and W1 can also be component reference designators. A pin expression
        # wins if present, otherwise ask for an unambiguous explicit step.
        if token in refs:
            if any(p.split(".", 1)[0].upper() == token for p in pads):
                continue
            raise BoardError(f"{token} 也是元件位号。请用 --step 指定步骤，或写出完整焊盘号")
        matches.append(step_id(token))
    return list(dict.fromkeys(matches))


def canonical(key, pool):
    if key in pool:
        return key
    key = unicodedata.normalize("NFKC",key)
    if key in pool:
        return key
    matches = [p for p in pool if p.casefold() == key.casefold()]
    if len(matches) != 1:
        raise BoardError(f"找不到唯一焊盘 {key}，请核对位号和脚号")
    return matches[0]


def pin_expression(text, pool, board=None):
    """A standalone contact expression is a direct lookup. Never discard extra words."""
    raw = unicodedata.normalize("NFKC", text).replace("’", "'")
    if PAD.fullmatch(raw):
        return [canonical(raw, pool)]
    if any(re.fullmatch(pattern, raw, re.I | re.ASCII) for pattern, _ in FORMS):
        return mentioned(raw, pool)
    if board and any(re.fullmatch(pattern, raw, re.I | re.ASCII) for pattern, _ in SIGNAL_FORMS):
        return mentioned(raw, board, networks=True)
    return []


def mentioned(text, pool, *, aliases=True, networks=False):
    words = references(text) if aliases else unicodedata.normalize("NFKC", text)
    hits = [(m.start(), m[1]) for m in PAD.finditer(words)
            if m[1] in pool or not re.fullmatch(r"[vV][0-9]+\.[0-9]+", m[1])]
    if aliases:
        for pattern, reverse in FORMS:
            for item in re.finditer(pattern, words, re.I | re.ASCII):
                groups = item.groups()
                if reverse:
                    groups = (groups[-1], *groups[:-1])
                for num in groups[1:]:
                    if num:
                        hits.append((item.start(), groups[0] + "." + NUMBERS.get(num.lower(), num)))
        if networks:
            hits.extend(signals(words, pool))
    hits.sort(key=lambda hit:hit[0])
    return list(dict.fromkeys(canonical(key, pool) for _, key in hits))


def points(doc, baseline, ids, *, reasons=True):
    """Return only verifiable facts for each pin, including excluded and removed pins."""
    pool = doc["pads"]
    prior = baseline["pins"] if baseline is not None else {}
    all_pads = set(pool) | set(prior)
    names = list(dict.fromkeys(canonical(key, all_pads) for key in ids))
    collection = {key: [] for key in names}
    issues = {key: [] for key in names}
    for step in doc["plan"]["steps"]:
        for end in ("a", "b"):
            if step[end] in collection:
                collection[step[end]].append(step["id"])
    for item in doc["issues"]:
        if item["key"] in issues:
            issues[item["key"]].append(item["kind"])
    def ref(owner, p):
        if p is None:
            return None
        return dict(net=p["net"], source=owner["source"], line=p["evidence"].get("mapping"))
    facts = []
    summary = doc["plan"]["summary"]
    selected = set(summary["selected"])
    hidden = set(summary["hidden"])
    omitted = set(doc.get("excluded", ()))
    if "excluded" not in doc:
        # A report without the original CLI flags can only imply an exclusion
        # for hidden pads that would have been reachable on the requested face.
        omitted.update(k for k in hidden if pool[k]["face"] in ("both",doc["plan"]["face"]))
    for key in names:
        p, old = pool.get(key), prior.get(key)
        if p is None:
            state = "missing"
        elif not p["net"]:
            state = "unassigned"
        elif p["net"] not in selected:
            state = "filtered"
        elif key in hidden:
            state = "hidden"
        else:
            state = "accessible"
        compared = bool(baseline is not None and (not baseline["refs"] or
                        (p or old)["ref"] in baseline["refs"]))
        facts.append(dict(key=key, current=ref(doc,p), prior=ref(baseline,old),
                          compared=compared, changes=issues[key], access=state,
                          steps=collection[key]))
        if reasons:
            facts[-1]["onFace"] = p["face"] if p else None
            facts[-1]["excluded"] = key in omitted
            facts[-1]["wrongFace"] = bool(p and p["face"] not in ("both",doc["plan"]["face"]))
            if (state == "hidden") != (state in {"accessible","hidden"}
                                      and (key in omitted or facts[-1]["wrongFace"])):
                raise BoardError("焊盘的排除条件与计划不符")
    return facts


ACCESS = {"accessible":"计划可达", "hidden":"已排除或本面不可达", "filtered":"网络未选中",
          "unassigned":"未分配网络", "missing":"当前板无此焊盘"}


def access_text(fact):
    if "onFace" not in fact or not fact["onFace"]:
        return ACCESS[fact["access"]]
    side = {"top":"顶面", "bottom":"底面", "both":"两面"}[fact["onFace"]]
    why = [] if fact["access"] == "hidden" else [ACCESS[fact["access"]]]
    if fact["excluded"]:
        why.append("已排除（--skip 指定）")
    if fact["wrongFace"]:
        why.append("不在所选检查面")
    return side + "焊盘 · " + "，".join(why)


def describe_point(fact):
    def side(p):
        if p is None:
            return "无此焊盘"
        line = ":"+str(p["line"]) if p["line"] is not None else ""
        return (p["net"] or "未分配") + f" [{p['source']}{line}]"
    prior = side(fact["prior"]) if fact["compared"] else "无对照或不在锁定范围"
    work = "、".join(fact["steps"]) or "没有对应步骤"
    return (f"{fact['key']}  基准 {prior} → 当前 {side(fact['current'])} · "
            f"{access_text(fact)} · {work}")


def access_groups(doc):
    """Keep overlapping causes visible. A pad can be excluded and on the opposite face."""
    plan = doc["plan"]
    pads = doc["pads"]
    hidden = set(plan["summary"]["hidden"])
    wrong = {k for k in hidden if pads[k]["face"] not in ("both",plan["face"])}
    skipped = hidden.intersection(doc["excluded"]) if "excluded" in doc else hidden-wrong
    if skipped|wrong != hidden:
        raise BoardError("无法从排除项与检查面复核不可达焊盘")
    return dict(excluded=sorted(skipped),wrongFace=sorted(wrong),
                unassigned=sorted(k for k,p in pads.items() if not p["net"]))


def describe_access(groups):
    lines = []
    for key,title in (("excluded","参数排除"),("wrongFace","不在所选检查面"),("unassigned","全板未分配网络")):
        pads=groups[key]
        if pads:
            suffix = " … 完整清单见 --json 的 accessGroups" if len(pads)>20 else ""
            lines.append(f"{title} {len(pads)} 点　"+"、".join(pads[:20])+suffix)
    if set(groups["excluded"]).intersection(groups["wrongFace"]):
        lines.append("有些焊盘同时符合两种排除条件，统计可达点时只减一次。")
    return lines


def by_pin(doc, facts):
    lines = [f"{doc['name']} · {doc['plan']['face']} · 计划 {doc['plan']['id'][:12]}", LIMIT]
    lines.extend(map(describe_point, facts))
    lines.extend("提示  " + n for n in doc["notes"])
    lines.append("同一网名不代表其他连接、位置或实物一致。完整换版差异请查 --topic changes。")
    return dict(topic="pin", status=doc["status"], plan=doc["plan"]["id"], board=doc["digest"],
                baseline=doc["baseline"], evidence=facts, text="\n".join(lines))


def requested(text, doc, *, aliases=True):
    """Resolve explicit steps, one pad or a unique pair of numbered pads in either order."""
    words = references(text) if aliases else unicodedata.normalize("NFKC", text)
    pads = mentioned(text, doc["pads"], aliases=aliases, networks=aliases)
    steps = (steps_in(words, doc["pads"], pads) if aliases
             else list(dict.fromkeys(x.upper() for x in STEP.findall(words))))
    if len(pads) == 1 and not steps:
        related = [s["id"] for s in doc["plan"]["steps"] if pads[0] in (s["a"], s["b"])]
        if not related:
            raise BoardError("该焊盘不在当前计划的任何测量点对中，请核对表面和筛选条件")
        return related
    if len(pads) == 2 and not steps:
        pairs = [s["id"] for s in doc["plan"]["steps"] if {s["a"], s["b"]} == set(pads)]
        if len(pairs) != 1:
            diagnosis = doc["plan"].get("diagnosis", {})
            if all(p in diagnosis for p in pads) and re.search(
                    r"各自|分别|参考脚|参照|两组|each|respective|anchors", words, re.I):
                return list(dict.fromkeys(diagnosis[p][k] for p in pads for k in ("current", "previous")))
            raise BoardError("当前计划未单独测这一对焊盘，不能用其他点对的读数代替")
        return pairs
    if len(pads) > 2 and not steps:
        raise BoardError("一次请指定一对焊盘，或直接列出步骤编号")
    if steps and pads:
        keys = {s[p] for s in doc["plan"]["steps"] if s["id"] in steps for p in ("a", "b")}
        if not set(pads) <= keys:
            raise BoardError("问题中的焊盘和步骤不对应，请核对编号")
    return steps


def cards(doc, ids, readings, recorded):
    """The caller passes only log values already checked against the plan by audit()."""
    pool = {s["id"]: s for s in doc["plan"]["steps"]}
    conflicts = (readings or {}).get("conflicts", {})
    group = set(conflicts.get("open", ())) | set(conflicts.get("path", ()))
    result = []
    for ident in dict.fromkeys(ids):
        if ident not in pool:
            raise BoardError(f"当前计划没有步骤 {ident}，请核对计划指纹、表面和筛选条件")
        step = pool[ident]
        expected = "closed" if step["kind"] == "join" else "open"
        observed = None if recorded is None else recorded.get(ident)
        if recorded is None:
            status = "no-log"
        elif observed is None:
            status = "pending"
        elif observed == "skip":
            status = "skip"
        else:
            status = "match" if observed == expected else "mismatch"
        pins = []
        for key, net in zip((step["a"], step["b"]), step["nets"]):
            pad = doc["pads"][key]
            if net != pad["net"]:
                raise BoardError("步骤与焊盘网名不一致")
            pins.append(dict(key=key, net=net, source=doc["source"], line=pad["evidence"]["mapping"]))
        result.append(dict(id=ident, pins=pins, expected=expected, recorded=observed,
                           result=status, conflict=ident in group))
    return result


def describe(card):
    pair = " ↔ ".join(f"{p['key']} {p['net']} [{p['source']}:{p['line']}]" for p in card["pins"])
    read = "，填报" + VALUE[card["recorded"]] if card["recorded"] in VALUE else ""
    warn = " · 涉及矛盾读数，请保留原记录并整组复测" if card["conflict"] else ""
    return (f"{card['id']}  {pair}  预期{VALUE[card['expected']]}{read} · "
            f"{STATUS[card['result']]}{warn}")


def shared_contact(rows):
    """Find a physical contact shared by every requested step, never merely a shared net."""
    if len(rows) < 2:
        return None
    joint = {p["key"] for p in rows[0]["pins"]}
    for row in rows[1:]:
        joint.intersection_update(p["key"] for p in row["pins"])
    if len(joint) != 1:
        return dict(fixed=None, sequence=[])
    key, = joint
    sequence = []
    for row in rows:
        other, = [p["key"] for p in row["pins"] if p["key"] != key]
        sequence.append(dict(id=row["id"], other=other, expected=row["expected"]))
    return dict(fixed=key, sequence=sequence)


def describe_shared(joint):
    if not joint["fixed"]:
        return "这几步没有唯一的公共焊盘。请按各步的两个实际脚号复核。"
    sequence = " → ".join(f"{s['other']}（{s['id']} 应{VALUE[s['expected']]}）"
                          for s in joint["sequence"][:12])
    if len(joint["sequence"])>12:
        sequence += " …"
    return f"公共焊盘 {joint['fixed']}。按所列顺序，另一端依次为 {sequence}。"


def exact(doc, rows):
    lines = [f"{doc['name']} · {doc['plan']['face']} · 计划 {doc['plan']['id'][:12]}", LIMIT]
    joint = shared_contact(rows)
    if joint:
        lines.append(describe_shared(joint))
    lines.extend(map(describe, rows))
    lines.extend("提示  " + n for n in doc["notes"])
    lines.append("单步查询不能代替整份记录的审核，不能证明实板质量。")
    extra = {"joint":joint} if joint else {}
    return dict(topic="step", status=doc["status"], plan=doc["plan"]["id"], board=doc["digest"],
                baseline=doc["baseline"], evidence=rows, text="\n".join(lines), **extra)


def coverage(doc):
    """Count distinct net pairs, independent of readings or repeated witness steps."""
    plan = doc["plan"]
    summary = plan["summary"]
    selected = set(summary["selected"])
    hidden = set(summary["hidden"])
    assigned = {p["net"] for p in doc["pads"].values() if p["net"]}
    reachable = {p["net"] for k, p in doc["pads"].items()
                 if k not in hidden and p["net"] in selected}
    regular, witness = set(), set()
    for row in plan["steps"]:
        if row["kind"] != "isolate":
            continue
        pair = tuple(sorted(row["nets"]))
        if pair[0] == pair[1] or not set(pair) <= reachable:
            raise BoardError("隔离步骤与可达网络不一致")
        (witness if row["id"].startswith("W") else regular).add(pair)
    planned = regular | witness
    possible = math.comb(len(selected), 2)
    if possible != summary["possible"] or len(regular) != summary["isolate"]:
        raise BoardError("隔离统计与实际步骤不一致")
    # Showing a bounded preview avoids allocating O(number of nets squared) on
    # large boards. Each unlisted pair still counts in the exact total.
    gaps = (p for p in combinations(sorted(selected), 2) if p not in planned)
    return dict(excluded=sorted(assigned - selected), unreachable=sorted(selected - reachable),
                regular=len(regular), additional=[list(p) for p in sorted(witness - regular)],
                planned=len(planned), reachable=math.comb(len(reachable), 2), possible=possible,
                missing=possible-len(planned), preview=[list(p) for p in islice(gaps, 12)])


def describe_coverage(scope):
    text = (f"选中网络有 {scope['possible']} 对，其中 {scope['reachable']} 对两端可达。"
            f"常规隔离 {scope['regular']} 对，双参照另覆盖 {len(scope['additional'])} 对，"
            f"去重后安排 {scope['planned']} 对，未安排 {scope['missing']} 对。计划不代表读数。")
    for key, label in (("excluded","未选网络"), ("unreachable","无可达点的已选网络")):
        items = scope[key]
        if items:
            text += f"\n{label}  " + "、".join(items[:20]) + (" …" if len(items)>20 else "")
    for key, label in (("additional","由双参照新增"), ("preview","未安排隔离")):
        items = scope[key]
        if items:
            omitted = len(items) > 12 or (key == "preview" and len(items)<scope["missing"])
            text += f"\n{label}  " + "、".join(" ↔ ".join(p) for p in items[:12]) + (" …" if omitted else "")
    return text


def progress(audit, recorded):
    """A skipped measurement still needs a reading. An untouched row is distinct."""
    waiting = audit["pending"]
    skipped = [key for key in waiting if recorded.get(key) == "skip"]
    blank = [key for key in waiting if key not in recorded]
    if len(skipped)+len(blank) != len(waiting):
        raise BoardError("待测编号与记录不一致")
    return dict(total=audit["tested"]+len(waiting), tested=audit["tested"],
                matched=audit["tested"]-len(audit["failed"]), skipped=skipped, blank=blank)


def describe_progress(state):
    def group(label, keys):
        if not keys:
            return label + " 0 步"
        short = "、".join(keys[:20])
        if len(keys) > 20:
            short += " … 完整编号见 --json 的 progress"
        return f"{label} {len(keys)} 步（{short}）"
    return (f"计划 {state['total']} 步，已填通断 {state['tested']} 步，"
            f"{group('跳过', state['skipped'])}，{group('未填', state['blank'])}。跳过和未填都待测。")
