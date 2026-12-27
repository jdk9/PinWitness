"""Bind one list of literal signal names to its connector and revision.

Tracing a physical pin selects the signal on the starting drawing only.
Asking for pin numbers in *each* revision selects the union of the two
lookups. A general mention of two revisions does not imply either operation.
"""
from __future__ import annotations

import re
import unicodedata

from .native import BoardError


FLAGS = re.I | re.ASCII
TOKEN = re.compile(r"(?<![a-z0-9_+#/.-])(?:[0-9]+\.[0-9]+v|[a-z0-9_+#/-]+)(?![a-z0-9_+#/-]|\.[a-z0-9])", FLAGS)
CONTACT_TOKEN = re.compile(TOKEN.pattern + r"|地线|地网|接地", FLAGS)
REF = re.compile(r"[a-z]+[0-9]+", FLAGS)
LIST = re.compile(r" *(?:、|, *(?:and +)?|以及|和|跟|与|及|&|and|/) *(?:(?:on|of|at|the) +)?", FLAGS)
SHARED = re.compile(r"分别|各(?:自|个|处|查|用|在|有|是)|每(?:个|边|端|座)|两(?:端|边)|逐个|"
                    r"\b(?:each|both|every|respectively|separately)\b", FLAGS)
LOCATE = re.compile(
    r"几号|哪(?:一|几|个|只|些|根)*[脚孔位针]|(?:脚|孔|针)(?:号|位)|(?:的|[那这该此]一?|两)[个根只]?[脚孔针]|"
    r"引脚|焊盘|找|定位|查找|查出|追溯|追踪|"
    r"\b(?:locate|find|identify|trace|pinout|pins?|contacts?|positions?|pads?|terminals?|slots?|holes?|"
    r"which +number|where +(?:did|do|is|are|was|were))\b", FLAGS)
TRACE = re.compile(
    r"(?:同(?:一|样)|相同|这个?|那个?|这些|那些|该|此)(?:两|几|[一二三四五六七八九0-9])?(?:个|只|根)?"
    r"(?:针脚|引脚|脚|焊盘|孔|位置|接点|端子|针)|(?:按|根据|照着?) *(?:原|相同的?)?(?:脚|针|孔)号|"
    r"\b(?:(?:same|that|those|these|this|its)(?: +very)? +(?:pins?|contacts?|positions?|pads?|"
    r"terminals?|slots?|holes?|numbers?)|by +(?:the +)?(?:pin|contact|pad|position) +numbers?|"
    r"(?:beside|alongside|next +to) +each(?: +one)?)\b", FLAGS)
PER_REVISION = re.compile(
    r"分别|各(?:占|在|用|是|自|为|接|落|对应|有)|各版|每一?版|逐版|前后[都各]|"
    r"\bwhich\b[^,]{1,100},? +(?:and|but) +which +(?:one|pins?|pads?|contacts?|carr(?:ies|ied))\b|"
    r"\bwhere\b[^,]{1,100},? +(?:and|but) +where\b|"
    r"\b(?:side +by +side|respectively|each +(?:revision|version|drawing|pinout|column)|"
    r"both +(?:revisions|versions|drawings|pinouts)|before +and +after|pin +numbers? +(?:for|on|in))\b", FLAGS)
ASSIGNMENT = re.compile(r"(?:脚|针|孔)(?:位|号)|\b(?:assignment|mapping) +of +[^,]{0,48}"
                        r"\b(?:pins?|pads?|contacts?|terminals?)\b|\b(?:pin|pad|contact|terminal) +"
                        r"(?:assignments?|mappings?|locations?|positions?|numbers?)\b", FLAGS)
MOTION = re.compile(r"变(?:动|化|更|了|的)|[换挪移]到|[换移]位|"
                    r"\b(?:chang(?:e[ds]?|ing)|mov(?:e[ds]?|ing)|shift(?:ed|s)?|reassign(?:ed)?)\b", FLAGS)
# An adjacent historical modifier selects the source contact even when the
# sentence opens with a list of drawings. "Previous pin assignment" alone
# does not provide a physical anchor.
HISTORICAL = re.compile(
    r"(?:原(?:来|先|本)?|之前|此前|过去|旧版|旧图)(?: *[是曾所]? *(?:标注|标记|标|接|连|属|叫|写|对应|用)"
    r"(?:着|为|到|在|于|的|作)?)? *(?:的|网名)? *$|"
    r"\b(?:former(?:ly)?|previous(?:ly)?|original(?:ly)?|old|prior) +"
    r"(?:(?:marked|labe(?:l|ll)ed|named|called|assigned|connected) +(?:to +)?)?$", FLAGS)
PHYSICAL = re.compile(
    r"^ *(?:的? *(?:这|那)?一?[只个根]?(?:引脚|针脚|管脚|脚|焊盘|接点|针|孔)(?![号位])|"
    r"(?:pin|pad|contact|terminal|position|slot|hole)\b(?! +(?:assignment|number|mapping|location)))", FLAGS)
RETAIN = re.compile(
    r"(?:保留|沿用|保持|仍在|还在|仍然是|还是)(?:了|着)?(?:原来|原先|旧版|原有|原|同样|相同|同一个)"
    r"的?(?:脚号|孔位|脚位|位置|引脚|管脚|针脚)|"
    r"\b(?:keep|kept|retain(?:ed)?|preserve[ds]?|remain(?:ed)?|stay(?:ed)?|still) +"
    r"(?:(?:on|at|in|their|its|the|those|both) +)*(?:original|same|previous|old|former) +"
    r"(?:pins?|pads?|contacts?|positions?|slots?|assignments?|numbers?|pinout)\b", FLAGS)
BOTH = re.compile(r"新旧|旧新|前后两版|两[个张]?版|各版|每一?版|逐版|"
                  r"\b(?:both +(?:revisions|versions|drawings|pinouts)|"
                  r"each +(?:revision|version|drawing|pinout)|before +and +after)\b", FLAGS)
PAIR = re.compile(r"\b(?:revs?|revisions?|versions?)\.? +([a-z0-9-]+) *(?:and|/|&) *"
                  r"(?:rev(?:ision)?\.? +|version +)?([a-z0-9-]+)\b|"
                  r"\b(?:on|in|for) +([a-z]) *(?:and|/|&) *([a-z])\b", FLAGS)
SHORT = re.compile(r"(?<![a-z0-9_-])([a-z])(?= +(?:drawing|pinout|schematic|wiring +(?:diagram|list))\b|'s +)|"
                   r"\b(?:on|in|from|to|for|compared +(?:with|to)|replacement *,) +"
                   r"([a-z])(?= *[,.)]|$| +(?:and|then|before|back|with|compared)\b)", FLAGS)
DRAWINGS = re.compile(
    r"(?<![a-z0-9_-])([a-z]) +and +([a-z])(?= +(?:columns|drawings|revisions|versions|pinouts)\b)|"
    r"\b(?:(?:between|across) +|(?:each|both) +(?:versions?|drawings?|revisions?|pinouts?) *, +)([a-z]) +and +([a-z])\b|"
    r"从 *([a-z]) *(?:换到|改到|切换到|变到|升级到|改为|变成) *([a-z])(?![a-z0-9_-])", FLAGS)
# A tag such as R12 also looks like a component. Only a documented drawing
# name with a revision cue can occupy that role. Never hide a real owner.
_ID = r"(?:[a-z0-9]+-)*[a-z][0-9]+(?![a-z0-9_-]|\.[a-z0-9])"
TAGGED = re.compile(
    r"(?<![a-z0-9_.-])(?:(?:rev(?:ision)?s?\.?|versions?|on|in|from|to|between|across|"
    r"old|prior|previous|new|current|compared +(?:with|to)) +|(?:从|换到|切换到|到|至|版本|[新旧]图|[新旧]版|基准版|当前版) *)(" + _ID + r")"
    r"(?: *(?:and +|to +|versus +|vs\.? +|[/&和与、至]|换到|到) *(?:rev(?:ision)?\.? +|version +)?(" + _ID + r"))?|"
    r"(?<![a-z0-9_.-])(" + _ID + r")(?: *(?:[/&和与、]|and +) *(" + _ID +
    r"))? *(?=(?:两[张个]?)?[版图]|(?:revisions?|versions?|drawings?)\b)", FLAGS)
QUALIFIED = (r"旧版|旧图|基准版|\b(?:old|prior|previous) +(?:(?:rev\.?|revision|version) +)?",
             r"新版|新图|当前版|\b(?:new|current) +(?:(?:rev\.?|revision|version) +)?")
ALTERNATIVE = re.compile(r"(?:或者?|还是|\bor\b) *(?!(?:not|is|are|was|were|do|does|did|can|will|have|has)\b)"
                         r"(?:旧版|新版|当前版|基准版|[a-z0-9_+#/-])", FLAGS)
DIRECTION = (r"(?:收[、/和与]?发|发[、/和与]?收)(?:两[路线根条端]|各|信号|线|端)|"
             r"\b(?:transmit +and +receive|receive +and +transmit) +(?:signals?|lines?|wires?)\b")
PREFIX = re.compile(r"(?:找|定位|追踪|接|的|在|查|@|:|\b(?:locate|find|identify|trace|for|carr(?:y|ies)|is|are|was|were|nets?|signals?) +) *$", FLAGS)
SUFFIX = re.compile(r"^ *(?:在|接|是|用|脚|引脚|焊盘|几号|\b(?:pins?|pads?|contacts?|on|at|nets?|signals?)\b)", FLAGS)
FAMILY = re.compile(
    r"\b(?:two|both|2) +(?:(grounds)\b|([a-z][a-z0-9_]{1,31}) +"
    r"(?:pins|pads|contacts|terminals|lines|signals|nets|wires)\b)|"
    r"(?:两|(?<![a-z0-9_.])2) *[根条路只个]? *(同步|串口|驱动|接地|地|[a-z][a-z0-9_]{1,31}) *"
    r"(?:信号线?|引脚|针脚|焊盘|线|脚|针|网)|"
    r"(?<![a-z0-9_])(同步|串口|驱动|接地|地|[a-z][a-z0-9_]{1,31}) *"
    r"(?:两|2)[根条路](?:信号线?|线|网)", FLAGS)
FAMILY_ALIAS = {"grounds":"ground", "地":"ground", "接地":"ground", "同步":"sync",
                "驱动":"drive", "串口":"serial"}
COMPLEMENTS = (("a","b"), ("p","n"), ("h","l"), ("+","-"), ("tx","rx"), ("txd","rxd"))
SERIAL_STEM = r"^((?:u(?:s)?art|serial)[0-9]*)(?=$|[_./+-])"
SERIAL_LABEL = r"(?:^|[_./+-])(?:tx|rx)d?[0-9]*(?:$|[_./+-])"
MEMBER = r"^([_./-])([a-z]+)$|^([+-])$"
OUTCOMES = r"\b(?:continuity|open|closed|short) +or +(?:an? +)?(?:continuity|open|closed|short)\b"
PAIR_ERROR = "该位号的网名不能确定唯一一对焊盘，请列出两个完整脚号"
MIXED = "网名涉及多个版本，请写明从哪一版定位并追溯同一脚，或分别查询每版的脚号"
UNBOUND = "多个位号或网名不能唯一配对，请分别写明图纸的位号和完整网名"


def grammar():
    """Portable source patterns for the offline snapshot."""
    from . import change_scope
    return dict(change=change_scope.GRAMMAR, changeRewrites=change_scope.REWRITES,
                token=TOKEN.pattern, contactToken=CONTACT_TOKEN.pattern,
                ref=REF.pattern, list=LIST.pattern, shared=SHARED.pattern,
                locate=LOCATE.pattern, trace=TRACE.pattern, perRevision=PER_REVISION.pattern, retain=RETAIN.pattern,
                assignment=ASSIGNMENT.pattern, motion=MOTION.pattern,
                historical=HISTORICAL.pattern, physical=PHYSICAL.pattern, drawings=DRAWINGS.pattern,
                tagged=TAGGED.pattern, drawingId=_ID,
                family=FAMILY.pattern, familyAlias=FAMILY_ALIAS, complements=COMPLEMENTS,
                serialStem=SERIAL_STEM, serialLabel=SERIAL_LABEL,
                member=MEMBER, pairError=PAIR_ERROR, outcomes=OUTCOMES,
                both=BOTH.pattern, pair=PAIR.pattern, short=SHORT.pattern, qualified=QUALIFIED,
                alternative=ALTERNATIVE.pattern, direction=DIRECTION, prefix=PREFIX.pattern,
                suffix=SUFFIX.pattern, mixed=MIXED, unbound=UNBOUND)


def contact_versions(text, pool, prior, current):
    """Represent confirmed designator-shaped drawing names by their role.

    Keep the original question for routing. Numeric slot binding must not
    mistake a revision tag for another possible antecedent.
    """
    text = unicodedata.normalize("NFKC",text)
    labels = {}
    for side,name in (("旧版",(prior or {}).get("name")),("新版",current)):
        if name and re.fullmatch(_ID,name,FLAGS):
            for tag in (name.lower(),name.lower().rsplit("-",1)[-1]):
                labels.setdefault(tag,set()).add(side)
    if not labels or not TAGGED.search(text):
        return text
    tables = (pool,(prior or {}).get("pins",{}))
    reserved = {key.split(".")[0].lower() for table in tables for key in table}
    reserved.update((fact.get("net") or "").lower() for table in tables if isinstance(table,dict)
                    for fact in table.values() if isinstance(fact,dict))
    for expected,pattern in zip(("旧版","新版"),QUALIFIED):
        for claim in re.finditer(r"(?:"+pattern+r") *("+_ID+r")",text,FLAGS):
            tag = claim[1].lower()
            if tag in labels and tag not in reserved and expected not in labels[tag]:
                raise BoardError("指定版本与所给图纸不符，请核对基准版和当前版")
    def replace(m):
        tags = [tag.lower() for tag in m.groups() if tag]
        if not any(tag in labels for tag in tags):
            return m[0]
        if any(tag in reserved for tag in tags):
            return m[0]  # The ordinary parser retains explicit revision syntax.
        out = m[0]
        for tag in tags:
            sides = labels.get(tag,set())
            if len(sides)!=1:
                raise BoardError("指定版本不能唯一标识所给图纸，请核对基准版和当前版")
            out = re.sub(r"(?<![a-z0-9_-])"+re.escape(tag)+r"(?![a-z0-9_-])",next(iter(sides)),out,flags=FLAGS)
        return out
    return TAGGED.sub(replace,text)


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
    for m in DRAWINGS.finditer(words):
        groups = [i for i, tag in enumerate(m.groups(), 1) if tag]
        if all(m[i].isupper() for i in groups):
            for i in groups:
                tag_at(*m.span(i), m[i])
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


def _comparison(words, sides, *, retain=False, middle=False):
    """A change in pin assignment compares the supplied drawings, never just today's."""
    if len(sides)<2:
        if retain or BOTH.search(words):
            return [True,False]
        if MOTION.search(words) and (middle or ASSIGNMENT.search(words)):
            if sides:
                raise BoardError(MIXED)
            return [True,False]
    return sides


def family_keys(table, ref, stem, *, partial=False):
    """Require two complementary *labels* under one literal local prefix.

    Number order is only for display. In particular, UART_RX/TX are never
    interpreted as physical directions or a choice of probe polarity.
    """
    stem = FAMILY_ALIAS.get(stem.lower(), stem.lower())
    entries = [(k, p["net"] or "") for k,p in table.items() if k.split(".")[0].lower()==ref.lower()]
    if len({k.split(".")[0] for k,_ in entries})!=1:
        raise BoardError(PAIR_ERROR)
    if stem == "ground":
        from .lookup import pair_keys
        names = {p["net"] for p in table.values() if p["net"]}
        if partial or pair_keys(dict(counts=names, excluded=[])).get("ground") != "GND":
            raise BoardError(PAIR_ERROR)
        keys = [k for k,n in entries if n=="GND"]
    else:
        serial = stem == "serial"
        if serial:
            prefixes = {m[1].lower() for _,n in entries if (m := re.match(SERIAL_STEM, n, FLAGS))}
            if len(prefixes)!=1:
                raise BoardError(PAIR_ERROR)
            stem, = prefixes
        parts = [(k,n[len(stem):].lower()) for k,n in entries if n.lower().startswith(stem)
                 and (not n[len(stem):] or n[len(stem)] in "_./+-")]
        if serial and {k for k,n in entries if re.search(SERIAL_LABEL,n,FLAGS)} != {k for k,_ in parts}:
            raise BoardError(PAIR_ERROR)
        parsed = [re.fullmatch(MEMBER, suffix, FLAGS) for _,suffix in parts]
        if (len(parsed)!=2 or not all(parsed) or parsed[0][1]!=parsed[1][1]
                or not any({m[2] or m[3] for m in parsed}==set(pair) for pair in COMPLEMENTS)):
            raise BoardError(PAIR_ERROR)
        keys = [k for k,_ in parts]
    if len(keys)!=2:
        raise BoardError(PAIR_ERROR)
    if all(re.fullmatch(r"[1-9][0-9]{0,14}", k.split(".")[1]) for k in keys):
        return sorted(keys, key=lambda k:int(k.split(".")[1]))
    return sorted(keys)


def _family(words, group, tokens, owners, tables, prior, marks):
    stem = next(item for item in group.groups() if item)
    refs = [t for t in tokens if REF.fullmatch(t[0]) and not group.start()<=t.start()<group.end()]
    if len(refs)!=1:
        return None  # Multi-connector pairing must be verified against the plan.
    ref, = refs
    if (ref[0].lower() not in owners or ALTERNATIVE.search(re.sub(OUTCOMES," ",words,flags=FLAGS))
            or len(FAMILY.findall(words))!=1 or re.search("[@#]",words)
            or any(t!=ref and not group.start()<=t.start()<group.end() and
                   (t[0].isupper() and t[0]!="I" or "_" in t[0]) for t in tokens)):
        raise BoardError(UNBOUND)
    sides = _comparison(words, list(dict.fromkeys(old for _,_,old in marks)))
    selected, names = [], []
    for old in sides or [False]:
        table = tables[int(old)]
        keys = family_keys(table, ref[0], stem, partial=old and bool((prior or {}).get("refs")))
        names.append({table[k]["net"] for k in keys})
        selected.append(keys)
    if len(selected)==2 and (names[0]!=names[1] or (selected[0]!=selected[1] and
            (TRACE.search(words) or not (PER_REVISION.search(words) or
                                        ASSIGNMENT.search(words) and MOTION.search(words))))):
        raise BoardError(MIXED)
    pos = min(ref.start(),group.start())
    return [(pos,k) for k in dict.fromkeys(k for keys in selected for k in keys)]


def _middle(words, middle, tokens, marks, tables, names):
    from .lookup import _number
    from .pin_groups import GRAMMAR, middle_key
    refs = [t for t in tokens if REF.fullmatch(t[0])]
    widths = list(re.finditer(GRAMMAR["width"], words, FLAGS))
    if (len(refs)!=1 or len(widths)>1 or len(re.findall(GRAMMAR["middle"], words, FLAGS))!=1
            or ALTERNATIVE.search(words) or re.search(r"[@#]", words)
            or any(t not in refs and (t[0].lower() in names or "_" in t[0] or
                   re.search("[0-9]",t[0]) and not any(m.start()<=t.start()<m.end() for m in widths))
                   for t in tokens)):
        raise BoardError(UNBOUND)
    count = _number(widths[0][1] or widths[0][2]) if widths else None
    sides = _comparison(words, list(dict.fromkeys(old for _,_,old in marks)), middle=True)
    keys = {middle_key(tables[int(old)], refs[0][0], count) for old in sides or [False]}
    if len(keys)!=1:
        raise BoardError(MIXED)
    return [(middle.start(),keys.pop())]


def resolve_group(words, pool, prior, current, *, resolve, patterns, step):
    """Return None for ordinary aliases, numeric lists, routes and separate clauses."""
    from .pin_groups import GRAMMAR
    middle = re.search(GRAMMAR["middle"], words, FLAGS)
    family = FAMILY.search(words)
    if not (middle or family or LOCATE.search(words)):
        return None
    tokens = list(CONTACT_TOKEN.finditer(words))
    if not any(REF.fullmatch(t[0]) for t in tokens):
        return None
    tables = (pool, (prior or {}).get("pins", {}))
    owners = {key.split(".",1)[0].lower() for table in tables for key in table}
    if any(m[0].lower() not in owners for m in step.finditer(words)):
        return None  # A P or W designator can be a real connector too.
    names = {p["net"].lower() for table in tables for p in table.values() if p["net"]}
    if "gnd" in names:
        # The existing resolve() callback still verifies global alias
        # uniqueness and one occurrence on this connector for each drawing.
        names.update(("ground", "地网", "地线", "接地"))
    if any((t[0].isupper() or "_" in t[0]) and t[0].lower() not in names and t[0].lower() not in owners
           and HISTORICAL.search(words[:t.start()]) and PHYSICAL.search(words[t.end():]) for t in tokens):
        raise BoardError(UNBOUND)
    if not (middle or family or any(t[0].lower() in names for t in tokens)):
        return None
    marks = _markers(words, prior, current, patterns)
    # A revision identifier such as R12 is not a second component.
    tokens = [t for t in tokens if not any(i<=t.start()<j for i,j,_ in marks)]
    if middle:
        if family:
            raise BoardError(UNBOUND)
        return _middle(words, middle, tokens, marks, tables, names)
    if family:
        return _family(words, family, tokens, owners, tables, prior, marks)
    # Ordinary English words may also be net labels. Detached occurrences
    # such as "return the data" are not sufficient to identify a contact.
    candidates = [t for t in tokens if t[0].lower() in names]
    signals = [t for t in candidates if t[0].isupper() or not re.fullmatch("[a-z]+",t[0],FLAGS)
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
    source = None
    if len(signals)==1 and not retain and PHYSICAL.search(words[signals[0].end():]):
        source = HISTORICAL.search(words[:signals[0].start()])
        if source:
            before = {old for _,end,old in marks if end<=source.start()}
            if before == {False}:
                raise BoardError(MIXED)
            sides, trace = [True], None
    if trace and not retain and len(sides)==1 and trace.start()<marks[0][0]:
        # A lone destination revision does not name the starting drawing.
        raise BoardError(MIXED)
    if not source and (not trace or retain or BOTH.search(words)):
        sides = _comparison(words, sides, retain=retain)
    if len(sides)>1:
        if trace and not retain:
            # The source name may precede its qualifier ("ALERT on rev A")
            # but must be given before a transition to a second drawing.
            change = next((i for i,_,old in marks if old!=sides[0]), -1)
            if (change<signals[-1].end() or any(old==sides[0] and
                    (i>change or LIST.fullmatch(words[j:change])) for i,j,old in marks)):
                raise BoardError(MIXED)
            sides = sides[:1]
        elif not (retain or PER_REVISION.search(words) or ASSIGNMENT.search(words) and MOTION.search(words)):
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
    keys = []
    for old in sides or [False]:
        found = [resolve(ref[0], net[0], False, old, not old) for ref in refs for net in signals]
        if len(set(found))!=len(found):
            raise BoardError("同一版的多个名称指向同一焊盘，请明确指定不同的脚号")
        keys.extend(found)
    return [(pos,key) for key in dict.fromkeys(keys)]
