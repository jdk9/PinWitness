"""Bind one list of literal signal names to its connector and revision.

Tracing a physical pin selects the signal on the starting drawing only.
Asking for pin numbers in *each* revision selects the union of the two
lookups. A general mention of two revisions does not imply either operation.
"""
from __future__ import annotations

import re

from .native import BoardError


FLAGS = re.I | re.ASCII
TOKEN = re.compile(r"(?<![a-z0-9_+#/.-])(?:[0-9]+\.[0-9]+v|[a-z0-9_+#/-]+)(?![a-z0-9_+#/-]|\.[a-z0-9])", FLAGS)
REF = re.compile(r"[a-z]+[0-9]+", FLAGS)
LIST = re.compile(r" *(?:、|, *(?:and +)?|以及|和|跟|与|及|&|and|/) *(?:(?:on|of|at|the) +)?", FLAGS)
SHARED = re.compile(r"分别|各(?:自|个|处|查|用|在|有|是)|每(?:个|边|端|座)|两(?:端|边)|逐个|"
                    r"\b(?:each|both|every|respectively|separately)\b", FLAGS)
LOCATE = re.compile(
    r"几号|哪(?:一|几|个|只|些|根)*[脚孔位针]|(?:脚|孔|针)(?:号|位)|引脚|焊盘|找|定位|查找|查出|追溯|追踪|"
    r"\b(?:locate|find|identify|trace|pinout|pins?|contacts?|positions?|pads?|terminals?|slots?|holes?|"
    r"which +number|where +(?:did|do|is|are|was|were))\b", FLAGS)
TRACE = re.compile(
    r"(?:同(?:一|样)|相同|这个?|那个?|这些|那些|该|此)(?:两|几|[一二三四五六七八九0-9])?(?:个|只|根)?"
    r"(?:针脚|引脚|脚|焊盘|孔|位置|接点|端子|针)|(?:按|根据|照着?) *(?:原|相同的?)?(?:脚|针|孔)号|"
    r"\b(?:(?:same|that|those|these|this|its)(?: +very)? +(?:pins?|contacts?|positions?|pads?|"
    r"terminals?|slots?|holes?|numbers?)|by +(?:the +)?(?:pin|contact|pad|position) +numbers?|"
    r"(?:beside|alongside|next +to) +each(?: +one)?)\b", FLAGS)
PER_REVISION = re.compile(
    r"分别|各(?:占|在|用|是|自|为|接|落|对应|有)|各版|逐版|前后[都各]|"
    r"\b(?:side +by +side|respectively|each +(?:revision|version|drawing|pinout)|"
    r"both +(?:revisions|versions|drawings|pinouts)|before +and +after|pin +numbers? +(?:for|on|in))\b", FLAGS)
RETAIN = re.compile(
    r"(?:保留|沿用|保持|仍在|还在|仍然是|还是)(?:了|着)?(?:原来|原先|旧版|原有|原|同样|相同|同一个)"
    r"的?(?:脚号|孔位|脚位|位置|引脚|管脚|针脚)|"
    r"\b(?:keep|kept|retain(?:ed)?|preserve[ds]?|remain(?:ed)?|stay(?:ed)?|still) +"
    r"(?:(?:on|at|in|their|its|the|those|both) +)*(?:original|same|previous|old|former) +"
    r"(?:pins?|pads?|contacts?|positions?|slots?|assignments?|numbers?|pinout)\b", FLAGS)
BOTH = re.compile(r"新旧|旧新|前后两版|两[个张]?版|"
                  r"\b(?:both +(?:revisions|versions|drawings|pinouts)|before +and +after)\b", FLAGS)
PAIR = re.compile(r"\b(?:revs?|revisions?|versions?)\.? +([a-z0-9-]+) *(?:and|/|&) *"
                  r"(?:rev(?:ision)?\.? +|version +)?([a-z0-9-]+)\b|"
                  r"\b(?:on|in|for) +([a-z]) *(?:and|/|&) *([a-z])\b", FLAGS)
SHORT = re.compile(r"(?<![a-z0-9_-])([a-z])(?= +(?:drawing|pinout|schematic)\b|'s +)|"
                   r"\b(?:on|in|from|to|for) +([a-z])(?= *[,.)]|$| +(?:and|then|before|back|with)\b)", FLAGS)
QUALIFIED = (r"旧版|旧图|基准版|\b(?:old|prior|previous) +(?:(?:rev\.?|revision|version) +)?",
             r"新版|新图|当前版|\b(?:new|current) +(?:(?:rev\.?|revision|version) +)?")
ALTERNATIVE = re.compile(r"(?:或者?|还是|\bor\b) *(?!(?:not|is|are|was|were|do|does|did|can|will|have|has)\b)"
                         r"(?:旧版|新版|当前版|基准版|[a-z0-9_+#/-])", FLAGS)
DIRECTION = (r"(?:收[、/和与]?发|发[、/和与]?收)(?:两[路线根条端]|各|信号|线|端)|"
             r"\b(?:transmit +and +receive|receive +and +transmit) +(?:signals?|lines?|wires?)\b")
PREFIX = re.compile(r"(?:找|定位|追踪|接|的|在|查|@|:|\b(?:locate|find|identify|trace|for|carr(?:y|ies)|is|are|was|were|nets?|signals?) +) *$", FLAGS)
SUFFIX = re.compile(r"^ *(?:在|接|是|用|脚|引脚|焊盘|几号|\b(?:pins?|pads?|contacts?|on|at|nets?|signals?)\b)", FLAGS)
MIXED = "网名涉及多个版本，请写明从哪一版定位并追溯同一脚，或分别查询每版的脚号"
UNBOUND = "多个位号或网名不能唯一配对，请分别写明图纸的位号和完整网名"


def grammar():
    """Portable source patterns for the offline snapshot."""
    return dict(token=TOKEN.pattern, ref=REF.pattern, list=LIST.pattern, shared=SHARED.pattern,
                locate=LOCATE.pattern, trace=TRACE.pattern, perRevision=PER_REVISION.pattern, retain=RETAIN.pattern,
                both=BOTH.pattern, pair=PAIR.pattern, short=SHORT.pattern, qualified=QUALIFIED,
                alternative=ALTERNATIVE.pattern, direction=DIRECTION, prefix=PREFIX.pattern,
                suffix=SUFFIX.pattern, mixed=MIXED, unbound=UNBOUND)


def _markers(words, prior, current, patterns):
    """Return version mentions with offsets. Match the display name or its final tag."""
    previous, present, revision, article = patterns
    labels = {}
    for old, name in ((True, (prior or {}).get("name")), (False, current)):
        if name:
            for tag in {name.lower(), name.lower().rsplit("-", 1)[-1]}:
                labels.setdefault(tag, set()).add(old)
    marks = set()

    def tag_at(start, end, tag, expected=None):
        sides = labels.get(tag.lower(), set())
        if not sides or expected is not None and expected not in sides:
            raise BoardError("指定版本与所给图纸不符，请核对基准版和当前版")
        if len(sides)>1:
            raise BoardError("版本简称不能唯一标识图纸，请指定完整版本名")
        marks.add((start, end, next(iter(sides))))

    for old, pattern in ((True, previous), (False, present)):
        marks.update((m.start(), m.end(), old) for m in re.finditer(pattern, words, FLAGS))
    for m in re.finditer(revision, words, FLAGS):
        if not re.match(article, words[m.start():], FLAGS):
            tag_at(*m.span(), "".join(m.groups("")))
    # Short informal revision names need a context. A free-standing letter
    # can equally well be an article, a net, or part of a component name.
    for m in PAIR.finditer(words):
        second = m[2] or m[4]
        if not second.isupper() and second.lower() not in labels:
            continue  # "on rev A and then ..." is not a pair of version names
        for i in ((1, 2) if m[1] else (3, 4)):
            tag_at(*m.span(i), m[i])
    for m in SHORT.finditer(words):
        group = 1 if m[1] else 2
        if m[group].isupper():
            tag_at(*m.span(group), m[group])
    for old, prefix in zip((True, False), QUALIFIED):
        for m in re.finditer("(?:" + prefix + r") *([A-Z])(?![a-zA-Z0-9_-])", words):
            tag_at(*m.span(1), m[1], old)
    for token in TOKEN.finditer(words):
        if "-" in token[0] and (token[0].lower() in labels or (
                re.search(r"\b(?:on|in|from|to) +$", words[:token.start()], FLAGS)
                and any(token[0].lower().rsplit("-",1)[0]==label.rsplit("-",1)[0]
                        for label in labels if "-" in label))):
            tag_at(*token.span(), token[0])
    return sorted(marks)


def _single_list(words, items):
    return all(LIST.fullmatch(words[a.end():b.start()]) for a,b in zip(items,items[1:]))


def resolve_group(words, pool, prior, current, *, resolve, patterns, step):
    """Return None for ordinary aliases, numeric lists, routes and separate clauses."""
    if not LOCATE.search(words):
        return None
    tokens = list(TOKEN.finditer(words))
    if not any(REF.fullmatch(t[0]) for t in tokens):
        return None
    tables = (pool, (prior or {}).get("pins", {}))
    owners = {key.split(".",1)[0].lower() for table in tables for key in table}
    if any(m[0].lower() not in owners for m in step.finditer(words)):
        return None  # A P or W designator can be a real connector too.
    names = {p["net"].lower() for table in tables for p in table.values() if p["net"]}
    if not any(t[0].lower() in names for t in tokens):
        return None
    marks = _markers(words, prior, current, patterns)
    # A revision identifier such as R12 is not a second component.
    tokens = [t for t in tokens if not any(i<=t.start()<j for i,j,_ in marks)]
    # Ordinary English words may also be net labels. Detached occurrences
    # such as "return the data" are not sufficient to identify a contact.
    candidates = [t for t in tokens if t[0].lower() in names]
    signals = [t for t in candidates if t[0].isupper() or not t[0].isalpha()
               or PREFIX.search(words[:t.start()]) or SUFFIX.search(words[t.end():])]
    if not signals:
        return None
    if _single_list(words, candidates):
        signals = candidates
    refs = [t for t in tokens if REF.fullmatch(t[0]) and (t[0].lower() in owners or t not in signals)]
    if ALTERNATIVE.search(words) or any(t[0].lower() not in owners for t in refs):
        raise BoardError(UNBOUND)
    if not refs or not _single_list(words, refs) or not _single_list(words, signals):
        return None
    if len(refs)>1 and not SHARED.search(words):
        return None
    if any(t in refs for t in signals):
        raise BoardError("网名和位号重名，请用完整焊盘号")
    if len(refs)>1 and len(signals)>1:
        raise BoardError(UNBOUND)
    if len({t[0].lower() for t in signals})<len(signals):
        raise BoardError("网名重复，请明确指定不同的焊盘")
    sides = list(dict.fromkeys(old for _,_,old in marks))
    retain = RETAIN.search(words)
    trace = TRACE.search(words)
    if trace and not retain and len(sides)==1 and trace.start()<marks[0][0]:
        # A lone destination revision does not name the starting drawing.
        raise BoardError(MIXED)
    if (BOTH.search(words) or retain) and len(sides)<2:
        sides = [True,False]
    if len(sides)>1:
        if trace and not retain:
            # The source name may precede its qualifier ("ALERT on rev A")
            # but must be given before a transition to a second drawing.
            change = next((i for i,_,old in marks if old!=sides[0]), -1)
            if (change<signals[-1].end() or any(old==sides[0] and
                    (i>change or LIST.fullmatch(words[j:change])) for i,j,old in marks)):
                raise BoardError(MIXED)
            sides = sides[:1]
        elif not retain and not PER_REVISION.search(words):
            raise BoardError(MIXED)
    # Never discard a second label just because the first one is valid.
    for token in tokens:
        if token in refs or token in signals:
            continue
        for t in signals:
            gap = words[min(t.end(),token.end()):max(t.start(),token.start())]
            if not LIST.fullmatch(gap):
                continue
            if token[0].isupper() or "_" in token[0] or (
                    gap.strip() in {"、","和","与","及","跟","and","&","/"}
                    and token[0].lower() not in {"where","which","what","how","then","is","are","do","does"}):
                raise BoardError(UNBOUND)
    pos = min(signals[0].start(), refs[0].start())
    keys = [resolve(ref[0], net[0], False, old, not old)
            for old in sides or [False] for ref in refs for net in signals]
    return [(pos,key) for key in dict.fromkeys(keys)]
