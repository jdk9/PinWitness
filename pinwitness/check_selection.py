"""Scope a set of checks before looking at any reported values."""
from __future__ import annotations

import re

from .intent import CODE
from .native import BoardError


FLAGS = re.I | re.ASCII
_EACH = r"分别|依次|逐[一个]|各自|\b(?:each|both|separately|in turn|one at a time)\b"
_AGAINST = r"跟|与|对|碰|搭|接|比|测|量|到|至|和|\b(?:to|with|against|versus|vs\.?)"
_ARM = r"(?:跟|对|到|至|接到|测到|量到|\b(?:to|against|versus|with)\b)"
_ROLE = (r"(?:\b(?:new|current|revised|present|old|previous|prior|baseline|original|former)[ -]"
         r"(?:reference|anchor)(?: +(?:pad|contact|pin))?|"
         r"(?:基准版?|原版|旧版?|本版|新版?|当前)(?:的)?参[照考](?:脚|点|针|焊盘)?)")
_ROW = (r" *的? *(?:那|这|各|每|这几|那几|这一|那一)? *(?:检查|检测|检验|测试|测量|步骤|项目?|"
        r"记录|读数|结果|填报|实测|明细|清单|点对|验证|核验|核查|校验|笔|行|条|步|组|两项)")
_ENTRY = r"[ -](?:checks?|tests?|steps?|rows?|entr(?:y|ies)|readings?|measurements?|records?|results?|pairs?|links?)\b"
_SAME = r"(?<![不非])同(?:一)?网(?:络)?|网内"
_CROSS = r"隔离|跨网|异网|[不非]同网(?:络)?|网间隔离"
_EXTRA = r"补测|额外|附加|补充"
_EXTRA_EN = r"extra|supplemental|supplementary|additional"
_SEP = r" *(?:[,、/&+](?: *(?:and\b|和))?|和|与|以及|及|\band\b) *"
_BARE = r"[0-9]+(?![a-z0-9_]|\.[a-z0-9])"
_UNIT_STEP = r"(?:步(?:骤)?|条|行|项|笔)"
_NUMBER = r"[零一二两三四五六七八九十百0-9]+"
_ROWS = r"(?:steps?|rows?|checks?|entries|entry|readings?|one)"
_EXCEPT = (r"(?:排除掉?|除去|去除|去掉|剔除|扣除|删去|不含|不包括|不包含|除了?|"
           r"\b(?:except(?: +for)?|other +than|apart +from|excluding|exclude|without|omit(?:ting)?|"
           r"leaving +out)\b(?: +(?:the +)?" + _ROWS + r"\b)?) *(?:步骤|检查项)? *")
_OUTSIDE = r" *(?:以外|之外|除外|不计入|不算在内)"
# Keep spaces on one side of each optional marker. The suffix can fail
# after a long list and must not backtrack over ways of splitting spaces.
_IDS = CODE + r"(?:" + _SEP + r"[pw](?: *#)? *" + _BARE + r")*"

# The offline desk consumes these same patterns. Keep them in the common
# subset of Python re (ASCII word boundaries) and JavaScript RegExp.
PATTERNS = dict(
    abbreviated="(" + CODE + r")((?:" + _SEP + r"(?:# *)?" + _BARE + r")+)",
    bareBefore=r"(?<![a-z0-9_.])" + _BARE + _SEP + CODE,
    partial=CODE + r"(?:" + _SEP + r"(?:[pw]\b|#|[0-9]|第? *[一二三四五六七八九十](?![个步项条行共起样]))|"
            r" +[0-9]| *(?:或(?:者)?|\bor\b) *#? *[0-9])",
    pinOrCount=r"^ *(?:号|个|脚|针|焊盘|接点|触点|孔|端子|组|次|" + _UNIT_STEP +
               r"|(?:pins?|pads?|contacts?|terminals?|positions?|times|rows?|steps?)\b)",
    relative=r"(?:(?<![补写抄填记表纸图单板面页册卡])上|(?<![剩余留])下|前|后|前后各?|[前后]移|隔) *(?:面的? *)?(?:那|这)? *(?:" + _NUMBER + r"|几)? *个? *" + _UNIT_STEP +
             r"|第 *" + _NUMBER + r" *个? *" + _UNIT_STEP + r"|(?:步骤|检查项|\bnumber) *#? *[0-9]|"
             + CODE + r" *的? *(?:之前|之后|前面|后面|前后|[上下前后]一个)" +
             r"|\b(?:next|previous|prior|following|preceding|last) +(?:[0-9]+ +|one +|two +|three +)?" + _ROWS +
             r"\b|\b" + _ROWS + r" +(?:immediately +|just +|right +)?(?:(?:after|before|following|preceding)"
             r"(?! (?:assembly|soldering|reflow|population|mounting|installation|powering|delivery|handover|shipment|shipping|packaging)\b)|#? *[0-9]+)\b"
             r"|\b(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|[0-9]+(?:st|nd|rd|th)) +" + _ROWS + r"\b",
    loosePin=r"\b(?:pins?|pads?|contacts?|terminals?|positions?) *#? *[0-9]|"
             r"(?:第 *" + _NUMBER + r"|(?<![a-z0-9_.])[0-9]+) *号? *(?:脚|针|焊盘|接点|触点|孔|端子)",
    exclude=_EXCEPT + "(" + _IDS + ")(?:" + _OUTSIDE + ")?|(" + _IDS + ")" + _OUTSIDE,
    omitClause=r"[,;。] *(?:忽略|略过|跳过|先排除|不查|不要查|别查|不要显示|别看|"
               r"ignore\b|leave +out\b|skip\b|(?:but +)?not\b) *(?=" + CODE + r"|#? *[0-9])",
    listed=r"记录|读数|实测|填报|异常|所有|全部|\b(?:list|all|every|readings|entries|results|mismatches|failures)\b|"
           + CODE + _SEP + "(?:" + CODE + "|" + _BARE + ")",
    badExclude=_EXCEPT + r"(?:$|#|[0-9]|第|[pw]\b|[a-z]+ *#? *[0-9])|" + _BARE + _OUTSIDE +
               r"|\b(?:but +)?not +#? *[0-9]",
    moreExcluded=r"^(?:" + _SEP + r"(?:#|[0-9]|第|[pw]\b|[a-z]+ *[0-9])| *(?:到|至|[-‐‑‒–—~〜]|\.{2,}|through|thru|to\b))",
    negative=r"(?:不要|不必|不用|别|未|不|\b(?:not|never|don't)) *$",
    collection=r"记录|读数|实测|填报|测量|步骤|异常|哪些|所有|全部|"
               r"\b(?:list|all|which|every|readings?|entries|results?|measurements?|mismatches|failures?|checks?|steps?|rows?)\b",
    span=r"^ *(?:到|至|[-‐‑‒–—~〜]|\.{2,}|through|thru|to) *$",
    transit=r"^ *(?:to|到|至) *$",
    incomplete=r"^ *(?:(?:through|thru|to)\b|到|至|[-‐‑‒–—~〜]|\.{2,}) *(?:$|,|#? *[0-9]|[pw] *#? *(?:$|,))",
    omit=r"(?:不含|不要查|不查|略过|跳过|排除|除去|别看|不包括|去掉|除了?|剔除|"
         r"\b(?:except(?: for)?|exclude|excluding|not|without|skip|omit|leave out|ignore)(?: +step)?) *$",
    netName=r"(?:@|网名|信号|网络|\b(?:net|signal) +) *$",
    explicit=r"(?:步骤|检查项|第|\b(?:step|row|check) +) *$",
    switch=r"(?:切换|直接跳|跳转|换档|换挡|转接|跳|换) *(?:从|由)? *$|"
           r"\b(?:(?:switch|jump|transition)(?:ing|ed)?|skip(?:ping|ped)?|(?:mov|chang)(?:e|ing|ed)) +(?:from +)?$",
    go=r"\b(?:go|going|went|proceed|proceeding|crossing|pass|passing) +(?:directly |straight )?from +$|(?:直接|接着)?从 *$",
    stationary=r"(?:共(?:用|有|同)|保持|不(?:挪|动|换)|原地|按住|固定一)|"
               r"\b(?:common|shared|stationary|fixed|in place|leave|keep|hold|stay|without moving)\b",
    choose=r"二选一|选哪|挑哪|任选|先(?:测|查|做|量)|\b(?:choose|pick|instead|next|rather than)\b",
    each=r"分别|各自|逐[行项条笔]|每[行项条笔]|两[行项条笔]都|"
         r"\b(?:both|each|individually|separately|respectively)\b",
    recorded=r"填报|记录|读数|实测|结果|\b(?:recorded|logged|entries|readings?|results?|statuses)\b",
    query=r"\b(?:did|was|were|is|are|has|have)\b|了吗|了没",
    state=r"不合|对不上|有误|偏差|填错|错了|失败|达标|(?:实测|记的|填了|记了)(?:通|断)|"
          r"\b(?:read|recorded|marked|show|showed|measured) (?:open|closed)\b|"
          r"\b(?:wrong|incorrect|incorrectly|correct|fail|pass(?:ed)?|off target|"
          r"disagree(?:d)?|deviat(?:e|ed)|errors?|exceptions?)\b",
    common=r"同一(?:个)?(?:脚|焊盘|点)|共[用有同]|公共|不[动挪]|固定(?:端|脚|笔)|"
           r"\b(?:common|shared|fixed|stationary|same (?:pad|pin|contact))\b",
    label=r" *(?:[:=@(]|对应(?:的)?|对|标为|写的是|的?(?:焊盘|触点|端点|脚号)|at|on|pad|pin|contact) *$",
    arm=_ARM + r" *(?:(?:each of|both|the) *)?$",
    split=r"[,、]|和|以及|\band\b",
    distribute=_EACH,
    marked=r"(?:" + _EACH + r") *(?:" + _AGAINST + r")",
    repeat=_ARM + r"[^,、]{1,55} *[,、] *" + _ARM,
    reference=r"(?:作|做|当|为|找)(?:为)?[参对]照|(?:新旧|旧新|新老|两版).{0,18}(?:对照|参照|参考)|"
              r"\breference (?:pads?|terminals?|leads?|probes?|for)\b",
    roleBefore=_ROLE + r"(?: *[:=]| +is|是|为|在)? *$",
    roleAfter=r"^ *\( *" + _ROLE + r" *\)",
    current=r"(?:新|本版|当前)(?:的)?(?:网|信号)|\b(?:present|current|new|revised)[ -](?:net|signal|anchor|reference)\b",
    previous=r"(?:旧|原|基准)(?:的)?(?:网|信号)|\b(?:former|prior|previous|old|original|baseline)[ -](?:net|signal|anchor|reference)\b",
    dual=r"新老|两版各",
    isolation=r"跨网(?:短接|短路|隔离)|网间(?:隔离|短接|短路)|"
              r"(?:查|(?<!实)测|量|检查|排查|常规)(?:跨网|网间|网络间)?(?:隔离|短路|短接)|"
              r"(?:短接|短路)(?:检查|测试|测量|步骤|这项|那项|这[一两]项|那[一两]项)|"
              r"(?:" + _CROSS + r")" + _ROW + r"|(?:的|补测)(?:隔离|跨网)$|(?:跨网|隔离)补测|"
              r"\b(?:isolation|short[- ]circuit|(?:inter|cross)[- ]net|shorts?)" + _ENTRY +
              r"|\b(?:check|test) for shorts?\b",
    joinRows=r"(?:" + _SAME + r")(?:" + _ROW + r"|导通|连通|通断|补测)|"
             r"(?:的|常规|补测|只看|只查|仅查) *(?:" + _SAME + r")$|"
             r"(?:导通|连通性?|通路)(?:检查|测试|检测|步骤|验证)|"
             r"\b(?:same[- ]net|intra[- ]net|join|continuity(?! (?:check|test) (?:from|between)\b))" + _ENTRY,
    # A skipped row needing another measurement retains its original kind.
    retest=r"(?:需(?:要)?|[应须该要待得再去未没]|计划去|接下来|跳过后|漏测后) *补测|"
           r"补测 *(?:什么|哪些?|哪几|后|完|过|了|一次|一下|吗|呢|回来|顺序|次序|优先级|安排|清单)|"
           r"\b(?:need(?:s|ed)?|require[ds]?) +(?:an? +)?(?:" + _EXTRA_EN + r")\b",
    bothFamilies=r"(?:常规|普通|基本)(?:测项|检查|步骤|项|行)?(?:和|与|及|、|以及|连同)(?:补测|额外|附加)|"
                 r"\b(?:regular|ordinary|standard|normal)(?:" + _ENTRY + r")? +(?:and|plus|with|including) +"
                 r"(?:the +|all +)?(?:" + _EXTRA_EN + r")\b",
    keepRowExclusion=r"^(?:(?:leave out|ignor(?:e|ing)) +(?:(?:the|all|any|explicit|recorded|marked|as) +){0,4}"
                     r"(?:isolat(?:ion|e)|continuity|same[- ]net|cross[- ]net|skip(?:s|ped)?|blanks?|empty|"
                     r"unfilled|mismatches|failures|supplemental|extra|additional|supplementary)\b|"
                     r"(?:忽略|不查|别查|别看|不看|先不看)(?:补测|额外|跳过|已跳过|空白|留空|未填|没填|隔离|同网))",
    extras=r"(?<![不未])(?:包含|包括|含|算上|加上) *(?:" + _EXTRA + r")|(?:补测|额外核查|额外检查)(?:也|一并|都)(?:要|算|查|列|含|包括)|"
           r"(?:常规|普通|基本)(?:测项|检查|步骤)?(?:和|与|及|、)(?:补测|额外|附加)|"
           r"\b(?:include[sd]?|including|with|plus|and) +(?:the +|all +)?(?:" + _EXTRA_EN + r")\b|"
           r"(?:全部|所有)(?:的)?(?:隔离|跨网)|常规(?:和|及|与|、)补测|"
           r"\ball (?:the )?(?:isolation|cross[- ]net)\b|\bincluding (?:the )?(?:" + _EXTRA_EN + r")\b",
    extraOnly=r"(?:" + _EXTRA + r") *(?:的)?(?:" + _CROSS + r"|" + _SAME + r")|"
              r"\b(?:" + _EXTRA_EN + r") (?:isolation|cross[- ]net|continuity|same[- ]net)\b",
    extraRows=r"(?:" + _EXTRA + r")" + _ROW + r"|(?:的|只看|只查|仅看|仅查|仅|额外|那条|这条|所有|全部|"
              r"同网|隔离|跨网) *补测|"
              r"\b(?:" + _EXTRA_EN + r")(?:" + _ENTRY + r"| +only\b)",
    regular=r"常规(?:的)?(?:" + _CROSS + r"|" + _SAME + r")|常规" + _ROW +
            r"|\b(?:regular|ordinary|normal|standard)(?: (?:isolation|cross[- ]net|same[- ]net|continuity)\b|" + _ENTRY + r")",
    noExtras=r"(?:不[含算加]|不包括|不包含|排除|除去|去掉|非|不要|别带上?) *(?:" + _EXTRA + r")|除补测外|"
             r"\b(?:omit|exclude|without|excluding|except(?: for)?|no|leave out|ignore|ignoring|not including|not) +(?:the +|all +)?(?:" + _EXTRA_EN + r")\b",
    kindList=r"(?:" + _SAME + r"|" + _CROSS + r"|补测)(?:" + _ROW + r")? *(?:与|和|及|以及|或|、) *"
             r"(?:常规)?(?:" + _SAME + r"|" + _CROSS + r"|补测)|"
             r"\b(?:same[- ]net|continuity|isolation|supplemental)(?:" + _ENTRY +
             r")? +(?:and|or) +(?:same[- ]net|continuity|isolation|supplemental)\b",
    rowNet=r"(?<![a-z0-9_+./@#-])[a-z0-9_+./#-]{2,64}(?![a-z0-9_+./@#-])|接地|地网|地线|屏蔽网|屏蔽线",
    netSuffix=r"^ *(?:的|网络?|信号)? *(?:常规|补测|同网|导通|隔离|跨网|额外|补充|附加)",
    netPrefix=r"(?:网名|信号|网络|@|\b(?:for|on|involving) +(?:the +)?(?:(?:net|signal) +)?) *$",
    rowContext=r"^(?:all|board|plan|sheet|worksheet|table|log|file|records?|readings?|mismatches?|errors?|failures?)$",
    scopeContext=r"^(?:exclude|it|them|these|this|that|those|the|each|pairs?|checks?|tests?|links?|entries|rows?|steps?)$",
)


def matches(rule, text, spoken=None):
    return bool(re.search(PATTERNS[rule], text, FLAGS) or
                spoken and re.search(spoken[rule], text, FLAGS))


def plan_subject(words, step_pattern):
    """Keep 'P012 的同网检查' from binding P012 as a net in the plan grammar."""
    if matches("joinRows", words):
        return step_pattern.sub(r"(\g<0>)", words)
    return words


def _row_net(words, doc, *, scoped=False):
    """A named signal in an otherwise unaddressed request limits the search."""
    from .lookup import pair_keys
    selected = set(doc["plan"].get("summary", {}).get("selected", ()))
    excluded = {p["net"] for p in doc["pads"].values() if p.get("net")} - selected
    aliases = pair_keys(dict(counts=selected, excluded=excluded))
    if aliases.get("ground") == "GND":
        aliases.update(dict.fromkeys(("接地", "地网", "地线"), "GND"))
    names = set()
    for m in re.finditer(PATTERNS["rowNet"], words, FLAGS):
        token = m[0].lower().rstrip(".")
        if scoped and token not in aliases and matches("scopeContext", token):
            continue
        target = matches("netPrefix", words[:m.start()]) and (m[0].isupper() or not words[m.end():].strip())
        if (token in aliases or matches("netSuffix", words[m.end():]) or
                target and not matches("rowContext", token)):
            names.add(aliases.get(token))
    if None in names or len(names)>1:
        raise BoardError("无法确定唯一的检查网名，请核对计划或指定步骤编号")
    return next(iter(names), None)


def filter_kinds(words, doc, ids, *, broad=False):
    """Narrow an open search, but require *every* named row or pair to qualify.

    Whether a check was added for diagnosis is independent of its expected
    continuity. Neither property is inferred from the reported reading.
    """
    from . import plan_query, row_scope
    words = re.sub(PATTERNS["retest"], " ", words, flags=FLAGS)
    family_words = re.sub(plan_query._RULES["first"], " ", words, flags=FLAGS)
    families = {"".join(m.groups("")).upper() for m in re.finditer(row_scope.RULES["prefix"], family_words, FLAGS)}
    join, isolate = matches("joinRows", words), matches("isolation", words)
    include = matches("extras", words) or matches("bothFamilies", words)
    exclude = matches("noExtras", words)
    extra = not (include or exclude) and (matches("extraOnly", words) or matches("extraRows", words))
    regular = exclude or matches("regular", words) and not matches("bothFamilies", words)
    if join and isolate or extra and regular or matches("kindList", words):
        raise BoardError("请分别指定各类检查的步骤或点对，避免混用不同的读数")
    if not (join or isolate or extra or regular or families):
        return ids
    if broad and isolate and not (include or extra):
        regular = True
    net = _row_net(words, doc) if broad and not ids else None
    bank = {row["id"]: row for row in doc["plan"]["steps"]}
    result = []
    candidates = bank if broad and not ids else ids
    for ident in candidates:
        row = bank[ident]
        if ((families and ident[0] not in families) or (net and net not in row["nets"]) or
                (join and row["kind"] != "join") or
                (isolate and row["kind"] != "isolate") or
                (regular and row.get("supplemental")) or (extra and not row.get("supplemental"))):
            if not broad:
                raise BoardError("指定的步骤或点对与检查种类不符，请核对计划")
            continue
        result.append(ident)
    if not result:
        raise BoardError("当前计划没有符合该检查种类的步骤，不能用其他读数代替")
    return result


def complete_list(text, tokens, pads):
    """Inherit a family only in a contiguous list of unambiguous step IDs."""
    if not tokens:
        return text
    families = {m[0][0].upper() for m in tokens}

    def expand(m):
        if len(families) != 1 or pads or matches("pinOrCount", text[m.end():]):
            raise BoardError("省略的编号可能属于不同步骤或焊盘，请逐个写出完整编号")
        return m[1] + re.sub(r"(?:# *)?[0-9]+", lambda n: m[1][0]+n[0], m[2])

    result = re.sub(PATTERNS["abbreviated"], expand, text, flags=FLAGS)
    compact = re.sub(CODE, "P0", result, flags=FLAGS)
    if (matches("relative", result) or matches("partial", compact) or
            not pads and (matches("bareBefore", compact) or matches("loosePin", compact))):
        raise BoardError("步骤位置或编号不明确，请逐个写出带 P 或 W 的完整步骤编号")
    return result


def exclusions(text):
    """Keep excluded rows separate from the positive scope, before OMIT_ID runs."""
    excluded = []

    def take(m):
        if matches("moreExcluded", text[m.end():]) or matches("negative", text[:m.start()]):
            raise BoardError("排除范围不明确，请逐个写出要排除的完整步骤编号")
        excluded.extend(re.findall(CODE, m[1] or m[2], FLAGS))
        return " "

    rest = re.sub(PATTERNS["exclude"], take, text, flags=FLAGS)
    if matches("badExclude", rest):
        raise BoardError("排除条件缺少完整的步骤编号，请核对范围")
    return rest, excluded


def expand_ranges(text, tokens, limit):
    """Expand only two explicit, same-family identifiers. Bound work by the plan."""
    result = {}
    previous = None
    for match, ident in tokens:
        if matches("incomplete", text[match.end():]):
            raise BoardError("步骤范围缺少完整终点，请写出两个步骤编号")
        if previous:
            before, start = previous
            gap = text[before.end():match.start()]
            prefix = text[:before.start()]
            transition = matches("switch",prefix) or (
                start[0] != ident[0] and matches("go",prefix) and matches("stationary",text))
            if matches("span", gap) and not (matches("transit",gap) and transition):
                if start[0] != ident[0] or max(len(start), len(ident)) > 16:
                    raise BoardError("步骤范围需要同一组中的两个有效编号，请逐项核对")
                a, b = int(start[1:]), int(ident[1:])
                if not a or not b or abs(a-b) >= limit:
                    raise BoardError("步骤范围超出当前计划，请核对起止编号")
                direction = 1 if b >= a else -1
                for n in range(a+direction, b, direction):
                    result[f"{start[0]}{n:03d}"] = None
        result[ident] = None
        previous = match, ident
    return list(result)


def checks_both(words, spoken):
    """A choice of next operation is different from testing a property of both rows."""
    if matches("choose", words):
        return False
    query = matches("query", words) or re.search(spoken["auditAny"], words, FLAGS)
    state = matches("state", words) or re.search(spoken["auditState"], words, FLAGS)
    return bool(matches("each", words) and matches("recorded", words) or query and state)


def check_context(words, named, rows):
    """A connector can describe a row, but cannot stand in for a common contact."""
    def owners(pads):
        return {p.split(".")[0].lower() for p in pads}

    if not rows or not all(named <= owners(row) for row in rows):
        raise BoardError("位号缺少可核对的焊盘，请指定脚号或唯一网名")
    if len(rows) > 1 and matches("common", words):
        common = set.intersection(*rows)
        if len(common) != 1 or named != owners(common):
            raise BoardError("指定的位号没有唯一公共焊盘，请核对步骤和脚号")


def distributed(words, pads, pad_pattern, fan):
    """Return two directed pairs only when the repeated endpoint is identifiable."""
    if len(pads) != 3:
        return []
    a, b, c = pads
    forward, reverse = [(a, b), (a, c)], [(a, c), (b, c)]
    hits = list(pad_pattern.finditer(words))
    if len(hits) > 3:
        return []  # e.g. two independent, fully stated pairs
    if (len(hits) == 3 and [m[1].lower() for m in hits] == [p.lower() for p in pads]):
        left, middle, right = hits
        gaps = [words[left.end():middle.start()], words[middle.end():right.start()]]
        directed = [matches("arm", gap) for gap in gaps]
        if all(directed):
            if matches("split", gaps[1]):
                return forward
            raise BoardError("连续三个焊盘不能唯一配对，请分别列出每一对")
        if matches("distribute", words):
            if any(directed):
                return forward if directed[0] else reverse
            marked = [matches("marked", gap) for gap in gaps]
            if sum(marked) == 1:
                return forward if marked[0] else reverse
    # One named terminal followed by two destinations with a repeated
    # preposition. The first destination may inherit the source connector.
    if (hits and hits[0][1].lower() == a.lower() and
            matches("repeat", words[hits[0].end():])):
        return forward
    # A grouped expression such as "each of pins 2 and 4 on ...".
    if re.search(fan, words, FLAGS):
        first, second, last = (p.split(".")[0] for p in pads)
        if first != second == last:
            return forward
        if first == second != last:
            return reverse
    return []


def reference_roles(words, spoken):
    """Identify reference tasks, including anchors described by their net role."""
    if not matches("reference", words, spoken):
        return [], False
    current = matches("current", words, spoken)
    previous = matches("previous", words, spoken)
    dual = current and previous or matches("dual", words, spoken)
    if not dual and (current or previous):
        return ["current" if current else "previous"], False
    return ["current", "previous"], dual


def isolation_steps(words, plan, pads, steps, net_pair):
    """Match endpoints first. The shared kind filter handles supplemental scope."""
    if not (pads or steps or net_pair):
        return []
    endpoints, ids = set(pads), set(net_pair["steps"]) if net_pair else None
    rows = [row for row in plan["steps"] if row["kind"] == "isolate" and
            (ids is None or row["id"] in ids) and endpoints <= {row["a"], row["b"]}]
    if steps:
        if not set(steps) <= {row["id"] for row in rows}:
            raise BoardError("指定的步骤与隔离点对不对应，请核对计划")
        return steps
    if not rows:
        raise BoardError("当前计划没有符合条件的隔离步骤，不能用其他点对的读数代替")
    return [row["id"] for row in rows]
