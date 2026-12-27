"""Scope a set of checks before looking at any reported values."""
from __future__ import annotations

import re

from .native import BoardError


FLAGS = re.I | re.ASCII
_EACH = r"分别|依次|逐[一个]|各自|\b(?:each|both|separately|in turn|one at a time)\b"
_AGAINST = r"跟|与|对|碰|搭|接|比|测|量|到|至|和|\b(?:to|with|against|versus|vs\.?)"
_ARM = r"(?:跟|对|到|至|接到|测到|量到|\b(?:to|against|versus|with)\b)"
_ROLE = (r"(?:\b(?:new|current|revised|present|old|previous|prior|baseline|original|former)[ -]"
         r"(?:reference|anchor)(?: +(?:pad|contact|pin))?|"
         r"(?:基准版?|原版|旧版?|本版|新版?|当前)(?:的)?参[照考](?:脚|点|针|焊盘)?)")

# The offline desk consumes these same patterns. Keep them in the common
# subset of Python re (ASCII word boundaries) and JavaScript RegExp.
PATTERNS = dict(
    span=r"^ *(?:到|至|[-‐‑‒–—~〜]|\.{2,}|through|thru|to) *$",
    transit=r"^ *(?:to|到|至) *$",
    incomplete=r"^ *(?:(?:through|thru|to)\b|到|至|[-‐‑‒–—~〜]|\.{2,}) *(?:$|,|#? *[0-9]|[pw] *#? *(?:$|,))",
    omit=r"(?:不含|不要查|不查|略过|跳过|排除|除去|别看|不包括|"
         r"\b(?:except(?: for)?|exclude|excluding|not|without|skip|omit|leave out|ignore)(?: +step)?) *$",
    netName=r"(?:@|网名|信号|网络|\b(?:net|signal) +) *$",
    explicit=r"(?:步骤|检查项|第|\b(?:step|row|check) +) *$",
    switch=r"(?:切换|直接跳|跳转|换档|换挡|转接|跳|换) *(?:从|由)? *$|"
           r"\b(?:(?:switch|jump|transition)(?:ing|ed)?|skip(?:ping|ped)?|(?:mov|chang)(?:e|ing|ed)) +(?:from +)?$",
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
    label=r" *(?:[:=]|对应|标为|写的是) *$",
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
              r"(?:查|测|量|检查|排查|常规)(?:跨网|网间|网络间)?(?:隔离|短路|短接)|"
              r"(?:隔离|短接|短路)(?:检查|测试|测量|步骤|这项|那项|这[一两]项|那[一两]项)|"
              r"\b(?:isolation|short[- ]circuit|inter[- ]net|shorts?)[ -](?:checks?|tests?|"
              r"steps?|rows?|entries|readings?|measurements?)\b|\b(?:check|test) for shorts?\b",
    extras=r"含补测|包括补测|全部隔离|所有隔离|\ball isolation\b|\bincluding (?:the )?(?:extra|supplemental)",
    extraOnly=r"(?:补测|额外|附加)(?:的)?(?:隔离|跨网)|\b(?:extra|supplemental|additional) isolation\b",
    regular=r"常规(?:的)?(?:隔离|跨网)|\b(?:regular|ordinary|standard) isolation\b",
)


def matches(rule, text, spoken=None):
    return bool(re.search(PATTERNS[rule], text, FLAGS) or
                spoken and re.search(spoken[rule], text, FLAGS))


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
            if (matches("span", gap) and
                    not (matches("transit", gap) and matches("switch", text[:before.start()]))):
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
    """A supplemental old-net witness is not a regular short check."""
    if not (pads or steps or net_pair):
        return []
    endpoints, ids = set(pads), set(net_pair["steps"]) if net_pair else None
    rows = [row for row in plan["steps"] if row["kind"] == "isolate" and
            (ids is None or row["id"] in ids) and endpoints <= {row["a"], row["b"]}]
    if not matches("extras", words):
        if matches("extraOnly", words):
            rows = [row for row in rows if row.get("supplemental")]
        if matches("regular", words) or (not steps and len(pads) < 2 and not matches("extraOnly", words)):
            rows = [row for row in rows if not row.get("supplemental")]
    if steps:
        if not set(steps) <= {row["id"] for row in rows}:
            raise BoardError("指定的步骤与隔离点对不对应，请核对计划")
        return steps
    if not rows:
        raise BoardError("当前计划没有符合条件的隔离步骤，不能用其他点对的读数代替")
    return [row["id"] for row in rows]
