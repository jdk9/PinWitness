"""Bind physical row predicates before examining any recorded values.

A connector is a set of physical pads. Searching for a single endpoint in that
set, two endpoints in it, or an unordered pair of connectors are distinct
operations. Never infer continuity from sharing a connector or a pin number.
"""
from __future__ import annotations

import re

from . import check_selection, lookup
from .native import BoardError

_REF = "(" + lookup._R + ")"
_PORT = r"(?:connectors?|headers?|sockets?|plugs?)"
_ZPORT = r"(?:接头|插头|连接器|接插件|接口|排针|插座|端子排|位号)"
_TIP = r"(?:tips?|leads?|probes?|pads?|pins?|contacts?|ends?|endpoints?|terminals?)"
_ZTIP = r"(?:端(?:点)?|头|侧|边|支表笔|个(?:脚|焊盘|端点|触点)|脚|表笔)"
_ROWS = r"(?:rows?|entries|checks?|readings?|results?|records?|tests?|steps?|pairs?|links?)"
_NOT = (r"(?:别带上?|不要带上?|不[含算]|不包含|不包括|排除|除去|去掉|不要|别列|不列|不看|忽略|"
        r"\b(?:except(?: for)?|exclude|excluding|omit|omitting|without|ignore|skip|leave out|not|no)\b)"
        r" *(?:(?:the|any|all) +)?")
# Family exclusions describe which rows may be used. They imply neither
# an electrical state nor a change to the current measurement plan.
_NO_SERIES = (r"(?:不(?:要|用|必|需(?:要)?)?|别|无需)(?:再|另|另外)?"
              r"(?:加[入上]?|添加|列入|计入|纳入|带上?|算上?|查|看|列|考虑)")
_NO_SERIES_EN = (r"\b(?:(?:do +not|don't|not|never) +(?:add|include|count|list|mix +in)|"
                 r"without +(?:adding|including|counting)) +(?:(?:the|any|all) +)?")
_ERROR = "无法唯一确定步骤范围，请核对位号、网名、脚号和检查类别"
# These are serialized with the rest of the plan grammar. Use only syntax
# shared with JavaScript and include no fixture names or fixed pin counts.
RULES = dict(
    implicitPin=r"(?:同一(?:个)?|同个)" + _ZPORT + r" *的? *第? *" + lookup._N + r" *" + lookup._ZH_PIN +
                r"|\b(?:the +)?same +" + _PORT + r"(?:'s)? +" + lookup._EN_PIN + r" +" + lookup._N + r"\b",
    collection=r"记录|模拟|实测|读数|各项|检查|步骤|测项|核查|明细|哪些|每行|各行|那些行|所有|全部|逐[行条项]|列出|"
               r"\b(?:list|all|every|which|rows|checks|steps|readings|entries|tests|pairs|links|checklist|"
               r"results|records|mismatches|failures|worksheet|log)\b",
    pair=r"\b(?:between|from) +(?:the +)?(?:" + _PORT + r" +)?" + _REF +
         r" +(?:and|to) +(?:the +)?(?:" + _PORT + r" +)?" + _REF,
    pairZh=_REF + r" *(?:和|与|跟|到|至|、) *" + _REF + r" *(?:之?间|这两个" + _ZPORT + r"(?:之?间)?)",
    pairTips=r"\b(?:one|a|the first) +" + _TIP + r" +(?:on|at|in) +" + _REF +
             r"[, ]+(?:and +)?(?:the +)?(?:other|second)(?: +" + _TIP + r")? +(?:on|at|in) +" + _REF,
    pairTipsZh=r"(?:一|一个)" + _ZTIP + r"(?:落|位)?在 *" + _REF + r" *[,、和且与]? *"
               r"另(?:外)?一(?:支|个|端|头|侧|边)(?:表笔|焊盘|触点|脚)?(?:落|位)?在 *" + _REF,
    include=r"\b(?:include|including|also count|even) +(?:(?:all|any|the|those) +)?(?:" + _ROWS + r" +)?$|(?:包括|含|也算|算上) *$",
    local=r"\b(?:within|inside|internal to|local to|both +" + _TIP + r" +(?:are +)?(?:at|in|on)) +"
          r"(?:the +)?(?:" + _PORT + r" +)?" + _REF,
    localZh=r"(?:两(?:个)?|双)" + _ZTIP + r"(?:都|均|全)?(?:落|位)?在 *" + _REF +
            "|" + _REF + r" *(?:" + _ZPORT + r")?(?:内部|之内|内(?!部以外))",
    touches=r"\b(?:(?:at least +)?one +" + _TIP + r" +(?:is +)?(?:on|at|in)|"
            r"involving|involve[sd]?|touch(?:es|ing)?|using|use[sd]?|incident to|"
            + _ROWS + r" +(?:for|on|at)) +(?:the +)?(?:" + _PORT + r" +)?" + _REF,
    touchesZh=r"(?:(?:至少)?有?一" + _ZTIP + r"(?:落|位)?在|涉及|碰到|牵涉|经过|接触|包含|用到) *" + _REF +
              "|" + _REF + r" *(?:相关|有关|参与|任一端|作为一端|作一端)",
    inside=r"\b(?:within|inside|on|at|in) +(?:(?:the|a|one) +)?(?:same|single|individual|one) +" + _PORT +
           r"\b|\b(?:intra[- ]|within[- ](?:each )?)" + _PORT + r"\b|"
           r"(?:同一?个?|单个|各|每个)?" + _ZPORT + r"(?:内部|内(?!部以外))|(?:同一(?:个)?|同个)" + _ZPORT,
    across=r"\b(?:(?:between|across|on|at) +(?:(?:two|the) +)?(?:different |separate |distinct )?|"
           r"(?:cross|inter)[- ])" + _PORT + r"\b|(?:跨(?:不同)?|不同)" + _ZPORT,
    negative=_NOT + r"(?:(?:explicit |recorded )?(?:skips?|blanks?|failures?|mismatches) +(?:and|or) +)?"
             r"(?:(?:" + _ROWS + r"|导通|隔离|同网|测试|检查|任何|涉及) *){0,2}$",
    opposite=r"^ *(?:的|检查|项|行|条|记录|步骤){0,4}(?:也|都|先)?(?:不[算带要列查看含找]|别[算带列查看]|排除|除外)",
    at=r"\b(?:on|at|in|for) +" + _REF + r"|" + _REF + r" *(?:在)?(?:左|右|两边|任一侧|任一列|哪边)",
    avoid=r"(?:\b(?:not|never|without|exclude|omit|excluding) +(?:(?:the|all|rows|checks|entries|ones) +){0,3}"
          r"(?:involving|touching|using|containing)|不涉及|不碰到?|不含有?|排除涉及|不要涉及) *" + lookup.PAD.pattern,
    negatedName=r"(?:\b(?:not|without|exclude|omit|except|excluding|ignore|never) +"
                r"(?:(?:the|net|signal|involving|touching|using|containing) +){0,3}|排除|不含|不涉及|别带上?|不要) *$",
    named=r"(?<![a-z0-9_.@/-])([a-z0-9_+-]{2,64}) +(?:continuity|isolation|same[- ]net) +"
          r"(?:checks?|tests?|rows?|links?|measurements?|between|within|on|inside)\b",
    context=r"^(?:the|all|and|any|regular|extra|supplemental|additional|normal|standard|ordinary|which|"
            r"list|show|test|check|verify|of|for|only|exclude|omit|without|between|from|find|including|"
            r"planned|expected|actual|recorded|measured|with|supplementary|no|not|just|every|both)$",
    numbers=r"(?:\bboth +(?:pin|pad|contact|terminal) +numbers? +(?:(?:are|must be) +)?(?:in|from)|"
            r"两(?:端|头|侧)(?:的)?(?:脚号|针号|引脚号)(?:都|均)?(?:在|属于|取自|为)) *"
            r"\{ *([0-9]+(?: *[,、] *[0-9]+)*) *\}",
    remaining=r"[0-9_@#{}]|(?:第|前|后) *[一二三四五六七八九十两]+ *(?:号|只|个|条|脚|步|项|行)|"
              r"(?:[一二三四五六七八九十两]+号(?:脚|针|焊盘))|同号|另一个(?:位号|接口|接头)|"
              r"\b(?:same[- ]number(?:ed)?|another|other +(?:connector|header|pin)|first|last|next|odd|even[- ]numbered)\b|"
              r"\b(?:pins?|pads?|terminals?|contacts?) +" + lookup._N + r"\b",
    uppercase=r"(?<![a-zA-Z0-9_.-])[A-Z]{2,}(?![a-zA-Z0-9_-])",
    alternative=r"或者?|\bor\b",
    singular=r"\b(?:the|one|a|single) +(?:check|step|test|row|link|pair) +(?:between|from|within)\b|"
             r"(?:这|那)一?(?:项|对|条)(?:检查|测试|记录)",
    # When these are offered as two possible answers neither is a predicate.
    expectedChoice=r"\b(?:continuity +or +isolation|isolation +or +continuity)\b(?! +"
                   + _ROWS + r"\b)|(?:应|该)(?:导通还是隔离|隔离还是导通)",
    consistency=r"互相|矛盾|自洽|打架|\b(?:contradict[a-z]*|conflict[a-z]*|consistent with each other|"
                r"true (?:together|at once)|consistent as a (?:set|whole))\b",
    observations=r"\bcontinuity +(?:entries|readings|results|records|measurements)\b",
    join=r"\b(?:test(?:ing|s)?|verify|check(?:ing)?) +(?:[a-z0-9_+-]+ +)?continuity\b|"
         r"\b(?:same[- ]net|continuity) +(?:within|between|inside|on|across)\b|(?:同网|导通)(?:的)?(?:行|项|步骤|点对)",
    notIsolate=_NOT + r"(?:隔离|跨网|异网)(?:项|步骤|检查|测试|点对)?|"
               + _NOT + r"(?:isolation|cross[- ]net)(?: +" + _ROWS + r")?\b",
    notJoin=_NOT + r"(?:同网|导通)(?:项|步骤|检查|测试|点对)?|"
            + _NOT + r"(?:same[- ]net|continuity)(?: +" + _ROWS + r")?\b",
    # Only the first conjunct of a coordinated exclusion carries its verb.
    andKind=r"(?:,|and|or|及|和|与|、|的) *(?=(?:isolation|continuity|same[- ]net|隔离|同网|导通))",
    prefix=r"(?<![a-z0-9_])([pw])" + check_selection.FAMILY_ZH + "|"
           r"\b(?:starting|beginning|prefixed|start|begin) +with +(?:the +letter +)?([pw])\b|"
           r"\b([pw])" + check_selection.FAMILY_EN,
    sharedPrefix=r"(?<![a-z0-9_])([pw]) *(?:和|与|及|、|&|/|and\b) *$",
    noFamily=r"(?:" + _NOT + "|" + _NO_SERIES + r" *|" + _NO_SERIES_EN +
             r")(?:(?:rows?|checks?|steps?|entries|tests?) +|[以按] *)?$",
    familySuffix=r"^ *(?:的?(?:记录|检查|步骤|测项|行))?(?:除外|不含|不计|(?:先|暂时)?"
                 + _NO_SERIES + r"|(?:are +)?(?:excluded|omitted)\b)",
)
_PAIRS = ("pair", "pairZh", "pairTips", "pairTipsZh")
_LOCAL = ("local", "localZh")
_TOUCH = ("touches", "touchesZh")


def grammar():
    return dict(rules=RULES, pairs=_PAIRS, local=_LOCAL, touch=_TOUCH, error=_ERROR)


def _has(key, words):
    return re.search(RULES[key], words, lookup._FLAGS)


def normalize(words):
    words = re.sub(RULES["expectedChoice"], " ", words, flags=lookup._FLAGS)
    if _has("consistency", words):
        words = re.sub(RULES["observations"], " ", words, flags=lookup._FLAGS)
    return words


def resolve(words, doc, prior, original):
    """Intersect explicit predicates. Defer ordinary addresses to the pin resolver."""
    if not _has("collection", words) or _has("implicitPin", words):
        return None
    flags = lookup._FLAGS
    rules = _PAIRS + _LOCAL + _TOUCH + ("inside", "across", "numbers", "avoid")
    if not any(_has(key, lookup.STEP_WORD.sub(" ", words)) for key in rules):
        return None

    def require(ok):
        if not ok:
            raise BoardError(_ERROR)

    from . import plan_query, query
    if _has("pair", words) and re.search(plan_query._RULES["sequence"], words, flags):
        return None
    # A named route, a multi-pin expression or a reference task has its own
    # resolver. Never degrade it into a connector-only search.
    if check_selection.matches("reference", words, lookup.SPOKEN):
        return None
    raw = lookup._expanded(words)
    owners = {p.split(".")[0] for p in doc["pads"]}
    selected = set(doc["plan"].get("summary", {}).get("selected", ()))
    excluded = {p["net"] for p in doc["pads"].values() if p.get("net")} - selected
    aliases = lookup.pair_keys(dict(counts=selected, excluded=excluded))
    routes = list(re.finditer(plan_query._RULES["route"], raw, flags))
    if len(routes) > 1 or any(m[1].lower() in aliases for m in routes):
        return None  # Named routes require one physical endpoint per owner and net.

    def owner(token):
        refs = [ref for ref in owners if ref.lower() == token.lower()]
        require(len(refs) == 1 and token.lower() not in aliases and not lookup.STEP_WORD.fullmatch(token))
        return refs[0]

    refs, relations, numbers, avoid = set(), set(), set(), set()
    rest = raw
    for rule in rules:
        def consume(m):
            neg = _has("negative", rest[:m.start()]) or _has("opposite", rest[m.end():])
            if rule == "avoid":
                require(not neg)
                avoid.add(lookup.canonical(m[1], doc["pads"]))
            elif rule == "numbers":
                require(not neg and not numbers)
                labels = re.findall(r"[0-9]+", m[1])
                numbers.update(labels)
                require(len(labels) == len(numbers))
            elif rule in ("inside", "across"):
                relations.add("inside" if (rule == "inside") != bool(neg) else "across")
                if neg:
                    return " exclude "
            else:
                require(not neg)
                names = [owner(v) for v in m.groups() if v]
                if rule in _PAIRS:
                    require(len(set(names)) == 2)
                    relations.add("across")
                elif rule in _LOCAL and not _has("include", rest[:m.start()]):
                    relations.add("inside")
                refs.update(names)
            return " "
        rest = re.sub(RULES[rule], consume, rest, flags=flags)
    if not refs and not relations and not numbers and not avoid:
        return None
    require(len(relations) <= 1 and (len(refs) <= 1 or len(refs) == 2 and "across" in relations))
    if refs:
        def repeated(m):
            require(not _has("negative", rest[:m.start()]) and owner(m[1] or m[2]) in refs)
            return " "
        rest = re.sub(RULES["at"], repeated, rest, flags=flags)
    # The whole range is validated before restricting it to particular ends.
    # Unsupported addresses or a second relationship cannot disappear.
    if lookup.PAD.search(rest) or lookup.STEP_WORD.search(rest):
        if not refs and not relations and not avoid:
            raise BoardError(_ERROR)
        require(not (lookup.PAD.search(rest) and lookup.STEP_WORD.search(rest)))
    old, _ = lookup.scope_for(words, prior, doc.get("name"))
    require(not old)
    rest = re.sub(lookup.REVISION, " ", rest, flags=flags)
    name = doc.get("name")
    if name:
        rest = re.sub(r"(?<![a-z0-9_-])" + re.escape(name) + r"(?![a-z0-9_-])", " ", rest, flags=flags)
    rest = re.sub(r"\bexclude *" + RULES["andKind"], " exclude ", rest, flags=flags)
    rest, join = re.subn(RULES["notIsolate"], " ", rest, flags=flags)
    rest, isolate = re.subn(RULES["notJoin"], " ", rest, flags=flags)
    if isolate:
        rest += " 隔离检查"
    if join or _has("join", rest):
        rest += " 同网检查"
    pads = {lookup.canonical(m[1], doc["pads"]) for m in lookup.PAD.finditer(rest)}
    require(len(pads) <= 1 and not (pads & avoid))
    rest = lookup.PAD.sub(" ", rest)
    steps = lookup.steps_in(rest, doc["pads"], [], limit=len(doc["plan"]["steps"]), original=original)
    remaining = lookup.STEP_WORD.sub(" ", rest)
    net = check_selection._row_net(remaining, doc, scoped=True)
    for m in re.finditer(RULES["named"], remaining, flags):
        require(m[1].lower() in aliases or _has("context", m[1]))
    # Permit numeric and underscored signal names only when the board
    # identifies the exact net. A stray number remains a hard failure.
    def mask(m):
        if m[0].lower().rstrip(".") not in aliases:
            return m[0]
        require(not _has("negatedName", remaining[:m.start()]))
        return " "
    remaining = re.sub(check_selection.PATTERNS["rowNet"], mask, remaining, flags=flags)
    counts = [plan_query._number(m[1] or m[2]) for m in re.finditer(plan_query._RULES["count"], remaining, flags)]
    remaining = re.sub(plan_query._RULES["count"], " ", remaining, flags=flags)
    for rule in ("eitherValue", "bothUnread"):
        remaining = re.sub(query.READING_RULES[rule], " ", remaining, flags=flags)
    require(not _has("remaining", remaining) and not _has("alternative", remaining))
    for m in re.finditer(RULES["uppercase"], remaining):
        require(m[0].lower() in aliases or m[0] in ("ID", "IDs"))
    if numbers:
        for ref in refs or (None,):
            labels = {key.split(".")[1] for key in doc["pads"] if not ref or key.split(".")[0] == ref}
            require(numbers <= labels)
    bank = {s["id"]: s for s in doc["plan"]["steps"]}
    require(set(steps) <= bank.keys())
    ids = []
    for ident in steps or bank:
        row = bank[ident]
        keys = (row["a"], row["b"])
        ports = {p.split(".")[0] for p in keys}
        if (not refs <= ports or not pads <= set(keys) or avoid.intersection(keys) or
                (net and net not in row["nets"]) or
                ("inside" in relations and len(ports) != 1) or ("across" in relations and len(ports) != 2) or
                (numbers and not all(p.split(".")[1] in numbers for p in keys))):
            continue
        ids.append(ident)
    require(ids)
    if steps and len(steps) != len(ids):
        from . import subject
        require(subject.narrows_steps(words) and not check_selection.matches("common", words))
    ids = check_selection.filter_kinds(rest, doc, ids, broad=not steps)
    require((len(ids) == 1 or not _has("singular", words)) and all(n == str(len(ids)) for n in counts))
    return ids
