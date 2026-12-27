"""Bind a numbered phrase to its written connector list, never to a net or step."""
from __future__ import annotations

import re

from .lookup import (_CONTACT, _EN_PIN, _FLAGS, _LINK, _N, _NUMBER, _NUM_END, _ORD, _R,
                     _ZH_PIN, PAD, SPOKEN, STEP_WORD, _number)
from .native import BoardError


# Keep patterns usable by the offline reader. A list has to carry an actual
# pin unit or a numbering label. Quantities, step numbers and voltages do not.
_HEADER = r"(?:插座|插头|接头|接插件|排针|针座|连接器|端子排|端子|接口|座子|排|座)"
_SIDE = r"(?:边|端|头|侧)"
_PART = r"(?:connector|header|socket|end|side)"
_EACH = r"(?:各自|各[取看查]|每(?:一)?(?:个|座|排|边|端|头)|\b(?:each|every)\b)"
_BOTH = r"(?:两" + _SIDE + r"|两[个只]?" + _HEADER + r"|\bboth\b|\btheir +two\b)"
_ONE_END = r"(?:另)?一(?:" + _SIDE + r"|个)(?:是|为|在)?"
_SEP = (r"(?:(?:" + _LINK + r"| +as +well +as +)(?:(?:on|of|at) +)?(?:" + _PART + r" +|" +
        _ONE_END + r" *)?| *[-–‐‑] *to *[-–‐‑] *)")
_GROUP = _R + r"(?:" + _SEP + _R + r")+"
_NUM = _N + _NUM_END
_EN = _EN_PIN + r"s?"
_MARK = r"(?:numbers?|numbered|marked|labelled|labeled|no\.?)"
_ENG = (r"(?:(?:" + _EN + r"|corners?|cavities) +" + _MARK + r" +|" + _EN +
        r" *#? *|(?:number|no\.?) +(?=" + _N + r" +" + _EN + r"\b))")
_CN = r"(?:第 *)?" + _NUM
_LABEL = (r"(?:(?:" + _CONTACT + r"|位置)(?: *[编序]?号)?|编号|标号) *(?:是|为|[:=])? *")
_START = r"(?<![a-z0-9_.零一二三四五六七八九十])"
_DIGIT = _START + r"(?:" + _ORD + r"|" + _N + r")(?![a-z0-9_零一二三四五六七八九十])"
_INVALID = r"(?:[+−-] *[0-9]+|[0-9]+\.[0-9]+)"

GRAMMAR = dict(
    hyphen=r"(?<![a-z0-9_])(" + _EN + r")[-‐‑–](?=[0-9])",
    hyphenOwner=r"(" + _R + r")[-‐‑–](?=" + _EN + r" +[0-9])",
    hash=r"(?<![a-z0-9_])(?<![pw] )# *(?=[0-9]+ +(?:at|of|on|for) +)",
    same=r"\bsame +(" + _EN_PIN + r") +number +(?=(?:at|of|on|for) +)",
    invalid=r"(?:(?<![a-z0-9_])" + _EN + r" +#? *|第 *|脚号 *(?:为|是)? *)" + _INVALID +
            r"|(?<![a-z0-9_.])" + _INVALID + r" *(?:号位|号?" + _CONTACT + r")|"
            r"\b" + _EN + r" +#? *" + _NUM + r" *(?:through|thru|to|~|–|—|-) *#? *" + _INVALID,
    invalidNext=r"^(?: *[、和与/]| +and +) *#? *" + _INVALID + r"(?![0-9a-z_]| *[vamw]\b)",
    tail=r"(" + _GROUP + r") +((?:respectively|do|does|did)(?= *,| *$)|between(?= +\S+ +and +))",
    bridge=r"(" + _START + _CN + r" *" + _ZH_PIN + r"|" + PAD.pattern + r")(" +
           _LINK + r"| *对 *)(" + _GROUP + r"|" + _R + r")",
    owners=_GROUP,
    slots=r"(?:" + _START + r"(?:" +
        _ENG + _NUM + r"(?:" + _LINK + r"(?:" + _ENG + r")?#? *" + _NUM + r")*|" +
        _ORD + r"(?:" + _LINK + _ORD + r")* +" + _EN + r"\b)|" +
        _LABEL + _NUM + r"(?:" + _LINK + r"(?:" + _LABEL + r")?" + _NUM + r")*|" +
        r"(?:" + _START + r"|(?=第))(?:" + _CN + r"(?: *" + _ZH_PIN + r")?" + _LINK + r")*" + _CN +
        r" *(?:这?两[个只根]?)?" + _ZH_PIN + r")",
    digit=_DIGIT,
    pronoun=r"(?:哪|同|每|这|那|某|任|另) *$",
    order=r"(?:倒数|最后|首尾|末尾|前|后) *$",
    # Only short grammatical links may attach a list directly. Longer prose
    # needs an explicit distribution cue and one unambiguous set of owners.
    before=r"^(?:(?:,|这|那|两|[二三四五六七八九0-9]|个|只|上|的|各|分别|都|是|要|取|看|查|各自|每|一|"
           + _HEADER + r"|" + _SIDE + r"|'s|each|every|both|the|of|on|at|" + _PART + r"s?) *){0,12}$",
    after=r"^(?:,|、|:|(?:, *)?(?:(?:on|at|of|for|across|compare)(?: +(?:each|both|every|of|the|" +
          _PART + r"s?))*|" + _ONE_END + r"|(?:位号|对象)? *(?:分别|各自)? *(?:在|位于|查|看|核对|是|对应|"
          r"取|从|对照) *(?:一下|" + _HEADER + r")?))$",
    each=_EACH,
    both=_BOTH,
    leading=r"\b(?:each +of|both) +(?:the +)?(?:" + _PART + r"s? +)?$",
    trailing=r"^ *,? *(?:(?:(?:on|at|for|of) +)?(?:each|both)\b|" + _EACH + r")",
    reverse=r"(?:\b(?:on|at|for|across|of) +|(?:核对|看|对应|在|查|取|比较) *)$",
    count=r"(两|[二三四五六七八九0-9]+)(?:[个只]?" + _HEADER + r"|[个只] *$)",
    leadingBoth=r"\bboth +(?:the +)?(?:" + _PART + r"s? +)?$",
    trailingBoth=r"^ *,? *(?:(?:on|at|for|of) +)?both\b",
    twoPins=r"两[个只根]?" + _CONTACT + r"$",
    otherOwner=r"^ *(?:'s +|@|(?:上|的) *[a-z0-9_])",
    otherNumber=r"^ *(?:[,、/&和与]|and +|plus +) *#? *[0-9]+" + _NUM_END,
    more=r"(?:另取|再查|再看|另查|以及|\b(?:also|plus|as +well +as)) *$",
    range=r"^ *(?:through|thru|to|到|至|~|–|—|-) *(?:第|pin +|# *)?" + _NUM,
    reverseSpan=(r"(?<![a-z0-9_.])(" + _EN + r") +#? *(" + _NUM + r") *"
                 r"(through|thru|to|~|–|—|-) *(?:" + _EN + r" +)?#? *(" + _NUM +
                 r") +(?:of|on|at|for) +(?:the +)?(?:" + _PART + r" +)?(" + _R + r")"),
    middle=(r"\b(?:middle|cent(?:er|re)|central) +" + _EN_PIN + r"\b|"
            r"(?:正?中间|正?中央|居中)(?:的|这|那)?一?[个只根]?" + _CONTACT),
    width=(r"(?<![a-z0-9_.-])" + _NUMBER + r"(?:[-‐‑–]| +)" + _EN + r"\b|"
           r"(?:一共|总共|共|有) *" + _NUMBER + r" *[个根只]? *" + _CONTACT),
    alternative=r"^ *(?:或者?|还是|or +) *#? *" + _NUM,
    shorthand=r"^(?:编号|标号)",
    labelOwner=_R + r" *(?:上|端|那边)? *的? *$",
    label=r"编号|标号|脚号|numbered|marked|labell?ed",
    sameBefore=r"(?:同一(?:个)?|这个|该)" + _HEADER + r"(?:上)?的? *$|"
               r"\b(?:the +same|this) +" + _PART + r"(?:'s)? +$",
    sameAfter=r"^ +(?:on|of|at) +(?:the +same|this) +" + _PART + r"\b",
    # A fixed end may be scoped earlier in the clause. Never infer a pair
    # here. The plan resolver independently validates every requested pair.
    fan=r"^ *(?:分别|逐一|依次|各自) *(?:跟|和|与|对|碰|接|比|测|搭|查|量) *" + _R +
        r"|^ *(?:to|with|against|versus) +each +of +" + _R,
)


def normalize(words):
    words = re.sub(GRAMMAR["hyphen"], r"\1 ", words, flags=_FLAGS)
    words = re.sub(GRAMMAR["hyphenOwner"], r"\1 ", words, flags=_FLAGS)
    words = re.sub(GRAMMAR["hash"], "pin ", words, flags=_FLAGS)
    words = re.sub(GRAMMAR["same"], r"same-numbered \1 ", words, flags=_FLAGS)
    if _has("invalid", words):
        raise BoardError("脚号格式有误，请核对位号和脚号")
    return words


def for_signals(words, numbered):
    """Keep the net parser from reading a numbered operand as a second net."""
    owners = {pin.split(".")[0].lower() for _, pin in numbered}
    if len(owners) < 2:
        return words

    def mask(m):
        if m[2].islower() and all(r.lower() in owners for r in re.findall(_R, m[1], _FLAGS)):
            return m[0][:-len(m[2])] + "·" * len(m[2])
        return m[0]

    def isolate(m):
        if all(r.lower() in owners for r in re.findall(_R, m[4], _FLAGS)):
            return m[1] + "·" * len(m[3]) + m[4]
        return m[0]

    words = re.sub(GRAMMAR["bridge"], isolate, words, flags=_FLAGS)
    return re.sub(GRAMMAR["tail"], mask, words, flags=_FLAGS)


def _has(name, text):
    return re.search(GRAMMAR[name], text, _FLAGS)


def is_pronoun(words, match):
    return match[0].lstrip().startswith("一") and _has("pronoun", words[:match.start()].rstrip())


def _slots(words, bound=()):
    pattern = re.compile(GRAMMAR["slots"], _FLAGS)
    for m in pattern.finditer(words):
        # In "A pin x and pin y on B and C", x is already owned by A.
        if any(lo < m.start() < hi < m.end() for lo, hi in bound):
            for lo, hi in bound:
                if m.start() < lo < m.end() < hi:
                    suffix = pattern.match(words, lo)
                    if suffix and suffix.end() == m.end():
                        m = suffix
                        break
        if is_pronoun(words, m) or _has("order", words[:m.start()]):
            continue
        if _has("shorthand", m[0]) and not _has("labelOwner", words[:m.start()]):
            continue
        if _has("invalidNext", words[m.end():]):
            raise BoardError("脚号格式有误，请核对位号和脚号")
        values = [_number(n) for n in re.findall(GRAMMAR["digit"], m[0], _FLAGS)]
        if len(values) != 2 and _has("twoPins", m[0]):
            raise BoardError("指定脚数与所列脚号不一致")
        if values:
            yield m, values


def _bind(pos, refs, nums):
    if len({r.lower() for r in refs}) != len(refs) or len(set(nums)) != len(nums):
        raise BoardError("重复的位号或脚号，请逐个写出不同的焊盘")
    return [(pos, f"{ref}.{n}") for ref in refs for n in nums]


def middle_key(table, ref, count):
    """Require the numeric middle to be the centre of one regular row."""
    row = {k:p for k,p in table.items() if k.split(".")[0].lower()==ref.lower()}
    n = len(row)
    owners = {k.split(".")[0] for k in row}
    error = "无法同时确认编号和空间的中间焊盘，请指定完整脚号"
    if len(owners)!=1 or n<3 or n%2==0 or count and count!=str(n):
        raise BoardError(error)
    owner, = owners
    keys = [f"{owner}.{i}" for i in range(1,n+1)]
    if any(k not in row for k in keys) or len({p.get("face") for p in row.values()})!=1:
        raise BoardError(error)
    for axis in ("x","y"):
        coords = [row[k].get(axis) for k in keys]
        if any(type(v) not in (int,float) or not -1e8<v<1e8 for v in coords):
            raise BoardError(error)
        pitch = (coords[-1]-coords[0])/(n-1)
        if any(abs(v-(coords[0]+i*pitch))>1e-5 for i,v in enumerate(coords)):
            raise BoardError(error)
    if all(abs(row[keys[0]][a]-row[keys[-1]][a])<=2e-5*(n-1) for a in ("x","y")):
        raise BoardError(error)
    return keys[n//2]


def grouped(words, pool, numbered, bound):
    """Return additional positioned keys. The caller checks each against the board."""
    def usable(ref):
        return not STEP_WORD.fullmatch(ref) or any(
            key.split(".")[0].lower() == ref.lower() for key in pool)

    refs = [r for r in re.finditer(_R, words, _FLAGS) if usable(r[0])
            and not words[:r.start()].endswith(".")]
    # A singular "pin A to pin B" can denote a two-tip check. Only expand
    # that wording with a distribution cue or an explicitly plural unit.
    span = _has("reverseSpan", words)
    if span and (span[3].lower() != "to" or span[1].lower().endswith("s") or
                 re.search(SPOKEN["each"], words, _FLAGS)):
        lo, hi = _number(span[2]), _number(span[4])
        if (len(refs) != 1 or PAD.search(words) or any(
                not span.start() <= m.start() < span.end() for m, _ in _slots(words, bound))
                or not all(re.fullmatch(r"[1-9][0-9]{0,14}", n) for n in (lo, hi))
                or any(_has(name, words[span.end():]) for name in ("otherNumber","alternative","invalidNext"))):
            raise BoardError("请写出单个位号及完整的数字脚号范围")
        start, end = int(lo), int(hi)
        if start == end or abs(end-start) >= len(pool):
            raise BoardError("指定脚号范围与焊盘列表不符")
        step = 1 if start < end else -1
        return [(span.start(), f"{span[5]}.{i}") for i in range(start, end+step, step)]
    slots = list(_slots(words, bound))
    if not slots:
        return []
    groups = list(re.finditer(GRAMMAR["owners"], words, _FLAGS))
    assigned = {k.split(".")[0].lower() for _, k in numbered}
    hits = []
    consumed = set()
    ambiguous = "多个位号和脚号不能唯一配对，请逐个写出位号和脚号"
    if refs and (re.search(SPOKEN["orElse"], words, _FLAGS)
                 or any(_has("alternative", words[m.end():]) for m, _ in slots)):
        raise BoardError("有多个备选焊盘，请明确指定要核对的脚号")
    for group in groups:
        owners = [r[0] for r in refs if group.start() <= r.start() < group.end()]
        if len(owners) < 2 or (len(slots) > 1 and all(r.lower() in assigned for r in owners)):
            continue  # "pin N on A and B pin M" has two independent operands.
        candidates = []
        for m, nums in slots:
            first = m.end() <= group.start()
            gap = (words[m.end():group.start()] if first else words[group.end():m.start()]).strip()
            start, end = min(m.start(), group.start()), max(m.end(), group.end())
            direct = _has("after" if first else "before", gap)
            prefix, suffix = words[:start], words[end:]
            if first and _has("otherOwner", suffix):
                continue
            if first and direct and any(lo < m.start() and hi >= m.end() for lo, hi in bound):
                raise BoardError(ambiguous)
            distributed = (_has("each", gap) or (first and _has("both", gap)) or
                           (not first and _has("leading", prefix)) or _has("trailing", suffix))
            if not direct:
                if len(refs) != len(owners) or len(slots) != 1 or PAD.search(words):
                    continue
                if not (distributed or _has("both", gap) or _has("both", prefix) or
                        _has("both", suffix) or first and _has("reverse", words[:group.start()])):
                    continue
            candidates.append((m, nums, start, gap, distributed, suffix))
        if len(candidates) > 1:
            raise BoardError(ambiguous)
        if not candidates:
            continue
        m, nums, pos, gap, distributed, suffix = candidates[0]
        if m.start() in consumed:
            raise BoardError(ambiguous)
        # An incomplete Chinese label (e.g. "2 号和 3 号脚") does not
        # establish two complete pin identifiers on every connector.
        if len(nums) > 1 and (not distributed or re.search(r"号 *(?:和|与|、|,)", m[0])):
            raise BoardError(ambiguous)
        if len(owners) != 2 and (_has("both", gap) or _has("leadingBoth", words[:pos]) or
                                 _has("trailingBoth", suffix)):
            raise BoardError("指定两端与所列位号数不一致")
        for claim in re.finditer(GRAMMAR["count"], gap, _FLAGS):
            if ("2" if claim[1] == "两" else _number(claim[1])) != str(len(owners)):
                raise BoardError("所列位号数与指定插座数不一致")
        if (_has("otherNumber", suffix) or _has("range", words[m.end():]) or
                re.match(SPOKEN["keyNote"], re.sub(r"^ *(?:on|at) +", "", suffix), _FLAGS)):
            raise BoardError(ambiguous)
        consumed.add(m.start())
        hits.extend(_bind(pos, owners, nums))

    for m, nums in slots:
        if m.start() in consumed:
            continue
        before, after = words[:m.start()], words[m.end():]
        if _has("sameBefore", before) or _has("sameAfter", after):
            earlier = {pin.split(".")[0] for pos, pin in numbered if pos < m.start()}
            if len(earlier) != 1 or {r[0].lower() for r in refs if r.end() <= m.start()} - {
                    pin.lower() for pin in earlier}:
                raise BoardError("同一插座缺少唯一的前置位号，请写出完整焊盘号")
            hits.extend(_bind(m.start(), earlier, nums))
        elif len(refs) == 1 and len(slots) == 1 and not PAD.search(words) and (
                len(nums) > 1 or not numbered and _has("label", m[0])):
            hits.extend(_bind(m.start(), [refs[0][0]], nums))
        elif len(refs) == 2 and refs[0].end() <= m.start() < refs[1].start() and (
                _has("fan", after) or (re.search(SPOKEN["reference"], after, _FLAGS)
                                      and re.search(SPOKEN["peer"], after, _FLAGS))):
            if refs[0][0].lower() not in assigned and not PAD.search(before):
                hits.extend(_bind(m.start(), [refs[0][0]], nums))
        elif (consumed or numbered and _has("more", before)) and not any(
                lo <= m.start() and m.end() <= hi for lo, hi in bound):
            raise BoardError(ambiguous)
    return hits
