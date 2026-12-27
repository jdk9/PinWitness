"""Resolve a constrained selection of existing plan rows, without reading a log.

Keep the portable syntax here for both clients. A query that specifies endpoints
is answered only by direct rows. Only an explicit sequence request can traverse
a same-net tree, and then the answer contains its individual edges in order.
"""
from __future__ import annotations

import re
import unicodedata

from . import check_selection, lookup
from .native import BoardError


_R = "(" + lookup._R + ")"
_PAD = lookup.PAD.pattern
_NET = r"(?<![a-z0-9_+.@/-])([a-z0-9_+]{2,64}|地线|地网|接地|地)(?![a-z0-9_+.@/-])"
_COUNT = r"(两|" + lookup._N + r")"
_REL = r"(?: *[至到对和与跟] *| +(?:to|and|against|with) +|-to-)"
_PINS = r"(?:pins|pads|contacts|terminals)"
_ROWS = r"(?:checks?|steps?|rows?|tests?|entries|pairs?|links?)"
_PAIR = r"([0-9]+) *号?脚? *(?:对|到|↔|to|vs\.?) *([0-9]+) *号?脚?"
_CLAIM = r"([a-z0-9_+]{2,64}|接地|地线|地网|地)"
_CHANNELS = {"驱动": "drive", "采样": "sense", "感测": "sense", "使能": "enable"}
_ERROR = "当前计划没有唯一符合全部条件的检查，请核对网名、位号和脚号，或逐项列出步骤编号"
# A position is anchored to an explicitly named series of the verified plan.
# Preserve plan order within a suffix. "Last three" does not mean reverse order.
_CARDINAL = r"(?:两|" + lookup._NUMBER[1:-1] + ")"
_FAMILY_EN = r"(?:[pw](?:[- ](?:series|group))?|regular|ordinary|normal|standard|" + check_selection._EXTRA_EN + ")"
_FAMILY_ZH = r"(?:(?<![a-z0-9_])[pw](?![a-z0-9_]| *#? *[0-9])|常规|普通|标准|基本|" + check_selection._EXTRA + r") *(?:组|类|系列|区)?"
_ROW_ZH = r"(?:个|条|项|步|行|笔|次)"
_LABEL_ZH = r"(?:步骤|检查项?|测项|记录|行|项|条|步)"
_POSITION_ZH = r"(?:(?:倒数)?第 *" + _CARDINAL + r"|(?:最后|前|后) *" + _CARDINAL + r"|首|末)"
_POSITION = (
    r"\b(?:(?:first|last) +" + _CARDINAL + r" +" + _FAMILY_EN + r"[- ](?:rows|checks|tests|steps|entries|readings)|"
    r"(?:" + lookup._ORD + r"|last) +" + _FAMILY_EN + r"[- ](?:row|check|test|step|entry|reading))\b|"
    + _POSITION_ZH + r" *" + _ROW_ZH + r"? *" + _FAMILY_ZH + r" *" + _LABEL_ZH + r"?|"
    + _FAMILY_ZH + r" *" + _LABEL_ZH + r"? *(?:中|里)?的? *" + _POSITION_ZH + r" *" + _ROW_ZH)
_RULES = dict(
    route=_NET + r" +(?:(?:same[- ]net|continuity) +)?" + _ROWS + r" +(?:from|between) +" + _R + _REL + _R,
    routeZh=_NET + r" *(?:从|由) *" + _R + r" *(?:到|至|→) *" + _R +
            r" *(?:的)?(?:连通性|通断|导通|同网|检查|连通|那项|这项)",
    fan=_R + r" *(?:分别|各自|逐[个一]) *(?:到|至|对|跟|与) *" + _R +
        r" *(?:和|与|及|、|以及) *" + _R,
    fanEn=_R + r" +(?:to|against) +(?:both|each of) +" + _R + r" +and +" + _R,
    sequence=r"依次|逐[对段步项]|从头到尾|哪几对|整条|\b(?:sequence|in order|in turn|along the path)\b",
    span=r"(?:从|由|\bfrom +|\bbetween +|\b" + _PINS + r" +(?:on|at|of|from) +|"
         r"(?:两端|端点|触点|焊盘|针脚)(?:分别)?(?:在|位于)) *" + _R +
         r"(?: *(?:核|查|测|量|一路|一直)?[到至和与] *| +(?:to|and) +)" + _R,
    joins=_NET + r" *的? *(?:同(?:一)?网(?:检查|导通|步骤|测试|通断|连通)?|导通(?:检查|清单|项|步骤))",
    joinsEn=r"\b(?:between|among) +" + _NET + r" +" + _PINS + r"\b",
    joinsOf=r"\b(?:same[- ]net|continuity) +" + _ROWS + r" +(?:for|on|of) +(?:the +)?" + _NET,
    owner=_R + r" *(?:作为|为|当作|做|作)(?:其中)?一端的? *" + _NET +
          r" *(?:同网|连通|通断|导通|检查)",
    across=_R + r"(?:-to-| +to +)" + _R + r" +" + _ROWS +
           r" +(?:involving|using|that (?:use|include)) +" + _PAD,
    toPads=_PAD + r"(?: +(?:to|against|and|with) +(?:the |both |all )?" + _PINS +
           r" +(?:on|of|at) +| *(?:与|和|到|对|跟) *(?=" + lookup._R +
           r" *(?:上|的|上的)?(?:各|所有|全部)(?:脚|焊盘)))" + _R,
    many=r"各(?:自|项|步|记|有|是|填|测)|分别|全部|所有|逐[条项个]|\b(?:every|each|both|all|respectively)\b",
    toFamily=_PAD + r" +(?:to|against|and|with) +(?:the +)?(?:both|two|2) +" + _NET +
             r" +" + _PINS + r" +(?:on|of|at) +" + _R,
    grouped=_PAD + r"(?: *的?(?:原始|实测|实际|本次)?(?:记录|读数|结果))? *,? *(?:跟|与|对|和|到) *" +
            _R + r" *的? *第? *" + _COUNT + r" *号?脚? *[、,和与] *第? *" + _COUNT +
            r" *(?:两)?号?脚 *(?:分别|逐一|各自)?(?:配对|成对|搭配)",
    numbered=_R + r" *(?:和|与|跟|、|到|and) *" + _R + r" *的? *(?:[两二三四五六七八九0-9]+组)?"
             r"同号(?:脚|针|焊盘)? *,? *(" + _PAIR + r"(?: *(?:[、,和及]|以及|and) *" + _PAIR + r")*)",
    numberPair=_PAIR,
    equalFamily=r"\bsame[- ]number(?:ed)? +(?:pairs? +of +)?" + _NET + r" +" + _PINS +
                r" +(?:on|of|at|between) +" + _R + r" +and +" + _R,
    bothEnds=r"(?:两边|两端|双方|两头) *(?:都|均)? *(?:在|是|为|用|取)? *第? *" + _COUNT +
             r" *号?(?:脚|焊盘|针) *(?:的)?(?:那|这)?(?:一)?(?:条|项|步)?(?:额外)?补测",
    bothEndsEn=r"\b(?:extra|supplemental|additional) +" + _ROWS + r" +(?:using|with|on) +"
               r"(?:pin|pad|contact) +" + _COUNT + r" +(?:on|at) +both +(?:ends|sides)\b",
    twoPins=_R + r"(?:'s +| *(?:的|上|上的) *)(?:two|both|两|2) *(?:只|个|根)? *" +
            _NET + r"(?: +" + _PINS + r"|(?:脚|针|焊盘))?",
    channel=_R + r" *(?:上|的|上的|内) *([a-z0-9]) *路 *(驱动|采样|感测|使能) *对 *(地线|地网|地)",
    isolate=r"(?<![a-z0-9_.@/-])" + _CLAIM + r"(?:-to-| +(?:to|and|versus|against) +| *[与和对到至跟] *)" +
            _CLAIM + r"(?![a-z0-9_+.@/-]) *(?:的)?(?:隔离|isolation\b)",
    place=r"(?:\b(?:on|at|in|within) +|(?:在|位于) *)" + _R + r"(?: *内部)?",
    internal=r"内部|同一(?:个)?(?:位号|接口|插座)|\bwithin\b",
    position=_POSITION,
    size=r"\b(?:first|last) +(" + _CARDINAL + r")\b|(?:最?后|前) *(" + _CARDINAL + ")",
    rank=r"\b(" + lookup._ORD + r"|last)\b|第 *(" + _CARDINAL + r")|([首末])",
    tail=r"\blast\b|倒数|末|后",
    family=r"(?<![a-z0-9_])([pw])(?![a-z0-9_])",
    added=r"\b(?:" + check_selection._EXTRA_EN + r")\b|" + check_selection._EXTRA,
    unresolvedFamily=r"\b(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|"
                     r"[0-9]+(?:st|nd|rd|th)) +(?:[a-z0-9]+ +)?" + _FAMILY_EN + r"[- ](?:rows?|checks?|steps?|entries|tests?)\b|"
                     + _FAMILY_ZH + r" *" + _LABEL_ZH + r"? *(?:中|里)?的? *(?:第|前|后|倒数|最后) *(?:几|[0-9一二三四五六七八九十])",
    outside=r"[0-9_@#]|(?<![a-z])(?:[A-Z]{2,}|[A-Z][0-9]+)(?![a-z])|"
            r"(?:[一二三四五六七八九十] *号?(?:脚|针|焊盘))",
    unresolved=r"\b(?:" + lookup._EN_PIN + r" +(?:number +)?" + lookup._N + r"|" + lookup._N +
               r" +" + lookup._EN_PIN + r"|through +(?:the +)?" + lookup._N + r")\b|"
               r"(?:第|前|后|只看) *" + _COUNT + r" *(?:个|条|项|步|脚|号)|"
               r"(?:(?:某|其他)(?:个)?(?:脚|焊盘)|同一(?:个)?(?:位号|接口)|\b(?:single|same) +(connector|header)\b)",
    singular=r"\b(?:the|one|a|single) +(?:check|row|step|test|link) +between\b|(?:这|那)(?:一)?(?:条|项)(?:同网|导通|检查)",
    extra=r"额外补测|仅补测|只看补测|\b(?:extra|supplemental|additional) +only\b",
    unboundLeft=r"(?:[a-z][a-z0-9_]* +(?:and|plus)|[a-z][a-z0-9_]* *(?:和|与|以及|还有|、)) *$",
    unboundRight=r"^ *(?:(?:and|plus) +(?:the +)?[a-z]|(?:和|与|以及|还有|、|另查|还要查) *[a-z])",
    alternative=r"(?:(?:或者?|还是) *[a-z0-9_]|\bor +(?!an? +open\b)[a-z0-9_])|"
                r"另[一1](?:个|组|项)|不包括|不含|除外|\b(?:except|excluding|without|instead of|other than)\b",
    count=r"(?<![a-z0-9_])" + _COUNT + r" *(?:组同号|项|条检查|步检查| +(?:same[- ]net +)?"
          r"(?:checks|tests|steps|rows|entries|pairings)\b)|\b(both) +" + _ROWS + r"\b",
    token=r"(?<![a-z0-9_.@/-])[a-z0-9_+]{2,64}(?![a-z0-9_.@/-])",
    ground=r"^(?:ground|grounds|地|地线|地网|接地)$",
    ending=r"^(?:([_./-])([abpnhl+-])|([+-]))$",
    joiner=r"^ *(?:, *(?:and +)?|and +(?:the +)?|、|和|与|以及|及) *$",
)


_SELECTORS = ("position", "bothEnds", "bothEndsEn", "numbered", "equalFamily",
             "grouped", "toFamily", "across", "toPads", "twoPins", "channel", "isolate",
             "fan", "fanEn", "owner", "joins", "joinsEn", "joinsOf")


def grammar():
    from . import query, row_scope
    return dict(rules=_RULES, selectors=_SELECTORS, channels=_CHANNELS, error=_ERROR,
                scope=row_scope.grammar(), readings=query.READING_RULES)


def _require(condition):
    if not condition:
        raise BoardError(_ERROR)


def _one(items):
    _require(len(items) == 1)
    return items[0]


def _number(raw):
    return "2" if raw.lower() in ("两", "both") else lookup._number(raw)


def _position(label, rows):
    """Read a rank or a bounded prefix/suffix from the actual filtered rows."""
    def get(key):
        return re.search(_RULES[key], label, lookup._FLAGS)

    family = get("family")
    if family:
        eligible = [r for r in rows if r["id"].startswith(family[1].upper())]
    else:
        added = bool(get("added"))
        eligible = [r for r in rows if bool(r.get("supplemental")) == added]
    size, rank = get("size"), get("rank")
    _require(size or rank)
    raw = next(t for t in (size or rank).groups() if t)
    count = "1" if raw.lower() in ("last", "首", "末") else _number(raw)
    _require(len(count) < 8 and count.isascii() and count.isdigit() and 0 < int(count) <= len(eligible))
    n = int(count)
    if size:
        return eligible[-n:] if get("tail") else eligible[:n]
    return [eligible[-n if get("tail") else n-1]]


def _path(rows, start, end):
    """The reachable component must be a tree. Never substitute an indirect reading."""
    edges = {}
    for row in rows:
        a, b = row["a"], row["b"]
        edges.setdefault(a, []).append((b, row))
        edges.setdefault(b, []).append((a, row))
    parent, queue = {start: None}, [start]
    for key in queue:
        for other, row in edges.get(key, ()):
            if parent[key] and parent[key][1] is row:
                continue
            _require(other not in parent)
            parent[other] = (key, row)
            queue.append(other)
    _require(end in parent and start != end)
    result = []
    while start != end:
        end, row = parent[end]
        result.append(row)
    return result[::-1]


def resolve(source, doc, original):
    """Return IDs for a complete expression, or defer to the regular address parser."""
    positional = re.search(_RULES["position"], source, lookup._FLAGS)
    _require(positional or not re.search(_RULES["unresolvedFamily"], source, lookup._FLAGS))
    if (re.search(lookup.PRIOR + "|" + lookup.REVISION, source, lookup._FLAGS) or
            check_selection.matches("reference", source, lookup.SPOKEN)):
        _require(not positional)
        return None
    explicit = list(lookup.STEP_WORD.finditer(source))
    if explicit and not any(re.search(_RULES[k], source, lookup._FLAGS) for k in
                            ("position", "joins", "joinsEn", "joinsOf", "bothEnds", "bothEndsEn", "owner")):
        return None
    words = lookup._expanded(source)

    def find(rule, text=words):
        return re.search(_RULES[rule], text, lookup._FLAGS)

    def matches(rule, text=words):
        return list(re.finditer(_RULES[rule], text, lookup._FLAGS))

    # Try only an explicit grammar. No free text retrieval against row descriptions.
    routes = sorted(matches("route") + matches("routeZh"), key=lambda m: m.start())
    kind = None
    if not routes:
        for rule in _SELECTORS:
            match = find(rule)
            if match:
                kind = rule
                break
        if not kind:
            return None
    used = routes or [match]
    if explicit and kind != "position":
        # Existing literal steps take precedence. A second independent row
        # selection must not silently disappear behind a single identifier.
        _require(not any(re.search(_RULES[k], source, lookup._FLAGS) for k in
                         ("joins", "joinsEn", "joinsOf", "bothEnds", "bothEndsEn", "owner")))
        return None
    pads, rows = doc["pads"], doc["plan"]["steps"]
    names = {p["net"] for p in pads.values() if p.get("net")}
    aliases = lookup.pair_keys(dict(counts=names, excluded=[]))
    owners = {key.split(".")[0] for key in pads}

    def owner(raw):
        return _one([ref for ref in owners if ref.lower() == raw.lower()])

    def net(raw):
        key = "ground" if find("ground", raw) else raw.lower()
        name = aliases.get(key)
        _require(name and not any(ref.lower() == key for ref in owners))
        return name

    def pins(ref, labels):
        prefix = owner(ref) + "."
        return [p for p, fact in pads.items() if p.startswith(prefix) and fact.get("net") in labels]

    def family(ref, raw):
        stem = raw.lower()
        variants = [n for n in names if n.lower().startswith(stem) and n[len(stem):len(stem)+1] in set("_./-+")]
        if variants:
            suffix = [find("ending", n[len(stem):]) for n in variants]
            _require(stem not in aliases and len(variants) == 2 and all(suffix) and suffix[0][1] == suffix[1][1])
            _require("".join(sorted((s[2] or s[3]).lower() for s in suffix)) in ("ab", "np", "hl", "+-"))
            keys = pins(ref, variants)
            _require(len({pads[k]["net"] for k in keys}) == 2)
        else:
            _require(find("ground", raw) and aliases.get("ground") == "GND")
            keys = pins(ref, ["GND"])
        _require(len(keys) == 2)
        return sorted(keys, key=lambda k: (len(k.split(".")[1]), k))

    def direct(a, b):
        _require(a != b)
        return _one([r for r in rows if {r["a"], r["b"]} == {a, b}])

    def between(signal, a, b):
        # Keep the endpoint unambiguous even if other pads on this net were excluded.
        return direct(_one(pins(a, [signal])), _one(pins(b, [signal])))

    def links(key, ref):
        _require(find("many") or find("count"))
        prefix = owner(ref) + "."
        _require(not key.startswith(prefix))
        return [r for r in rows if (r["a"] == key and r["b"].startswith(prefix)) or
                (r["b"] == key and r["a"].startswith(prefix))]

    if routes:
        if len(routes) == 1 and routes[0][1].lower() in ("the", "each", "both", "that", "which", "what"):
            return None
        for a, b in zip(routes, routes[1:]):
            _require(find("joiner", words[a.end():b.start()]))
        result = [between(net(m[1]), m[2], m[3]) for m in routes]
    elif kind == "position":
        used = sorted(matches("position") + list(lookup.STEP_WORD.finditer(words)),
                      key=lambda m: m.start())
        result = []
        for i, item in enumerate(used):
            if i:
                _require(find("joiner", words[used[i-1].end():item.start()]))
            if lookup.STEP_WORD.fullmatch(item[0]):
                code = lookup.step_id(item[0])
                _require(item[0].upper() not in {r.upper() for r in owners} and item[0].lower() not in aliases)
                result.append(_one([row for row in rows if row["id"] == code]))
            else:
                result.extend(_position(item[0], rows))
    elif kind in ("bothEnds", "bothEndsEn"):
        num = _number(match[1])
        result = [_one([r for r in rows if r.get("supplemental") and
                        all(r[k].split(".")[1] == num for k in ("a", "b"))])]
    elif kind == "numbered":
        left, right = map(owner, (match[1], match[2]))
        result = []
        for pair in matches("numberPair", match[3]):
            _require(pair[1] == pair[2])
            result.append(direct(left + "." + pair[1], right + "." + pair[2]))
    elif kind == "equalFamily":
        a, b = (family(ref, match[1]) for ref in (match[2], match[3]))
        _require([k.split(".")[1] for k in a] == [k.split(".")[1] for k in b])
        result = [direct(x, y) for x, y in zip(a, b)]
    elif kind == "grouped":
        key = lookup.canonical(match[1], pads)
        result = [direct(key, owner(match[2]) + "." + _number(n)) for n in (match[3], match[4])]
    elif kind == "toFamily":
        key = lookup.canonical(match[1], pads)
        result = [direct(key, other) for other in family(match[3], match[2])]
    elif kind == "across":
        key = lookup.canonical(match[3], pads)
        other = {owner(match[1]), owner(match[2])} - {key.split(".")[0]}
        _require(len(other) == 1 and match[1].lower() != match[2].lower())
        result = links(key, other.pop())
    elif kind == "toPads":
        result = links(lookup.canonical(match[1], pads), match[2])
    elif kind == "twoPins":
        result = [direct(*family(match[1], match[2]))]
    elif kind in ("channel", "isolate"):
        if kind == "channel":
            ref = owner(match[1])
            first, second = net(_CHANNELS[match[3]] + "_" + match[2]), net(match[4])
        else:
            place = find("place")
            if place:
                used.append(place)
            ref = owner(place[1]) if place else None
            first, second = net(match[1]), net(match[2])
        _require(first != second)
        result = [r for r in rows if r["kind"] == "isolate" and set(r["nets"]) == {first, second}]
        if not check_selection.matches("extras", words):
            extra = check_selection.matches("extraOnly", words) or bool(find("extra"))
            _require(not (extra and check_selection.matches("regular", words)))
            result = [r for r in result if bool(r.get("supplemental")) == extra]
        if ref:
            require_ref = all if kind == "channel" or find("internal") else any
            result = [r for r in result if require_ref(r[k].split(".")[0] == ref for k in ("a", "b"))]
    elif kind in ("fan", "fanEn"):
        signals = [m for m in matches("token") if m[0].lower() in aliases and
                   not match.start() <= m.start() < match.end()]
        signal = _one(signals)
        used.append(signal)
        result = [between(net(signal[0]), match[1], ref) for ref in (match[2], match[3])]
    else:
        signal = net(match[2] if kind == "owner" else match[1])
        result = [r for r in rows if r["kind"] == "join" and tuple(r["nets"]) == (signal, signal)]
        if kind == "owner":
            key = _one(pins(match[1], [signal]))
            result = [r for r in result if key in (r["a"], r["b"])]
        elif span := find("span"):
            used.append(span)
            start, end = (_one(pins(ref, [signal])) for ref in (span[1], span[2]))
            result = _path(result, start, end) if find("sequence") else [direct(start, end)]

    # A second identifier outside the parsed selection invalidates the whole
    # answer. A requested cardinality is a check on the result, not a row limit.
    rest = words
    for m in used:
        rest = rest[:m.start()] + " " * len(m[0]) + rest[m.end():]
    _require(not find("unresolvedFamily", rest) and not find("position", rest))
    for count in matches("count"):
        if kind == "position" and any(m.start() <= count.start() < m.end() for m in used):
            continue
        _require(_number(count[1] or count[2]) == str(len(result)))
        rest = rest[:count.start()] + " " * len(count[0]) + rest[count.end():]
    _require(not re.search(_RULES["outside"], rest, re.ASCII) and not find("alternative", rest))
    _require(not find("unresolved", rest) and not (len(result) > 1 and find("singular")))
    _require(not any(m[0].lower() in aliases for m in matches("token", rest)))
    _require(not find("unboundLeft", words[:min(m.start() for m in used)]) and
             not find("unboundRight", words[max(m.end() for m in used):]))
    ids = [r["id"] for r in result]
    _require(ids and len(ids) == len(set(ids)))
    # references() elides explicit exclusions. Never add them back through
    # a group such as "first five steps" or "all checks for net X".
    for omit in re.finditer(lookup.OMIT_ID, unicodedata.normalize("NFKC", original), lookup._FLAGS):
        step = lookup.STEP_WORD.search(omit[0])
        pad = lookup.PAD.search(omit[0])
        _require(not step or lookup.step_id(step[0]) not in ids)
        _require(not pad or all(pad[1].lower() != r[k].lower() for r in result for k in ("a", "b")))
    return ids
