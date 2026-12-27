"""Resolve a revision question on physical contacts before comparing labels.

None keeps the ordinary report. An empty list is a successful scoped lookup
with no matching pads. Neither an unknown address nor a partial lock may turn
into that result.
"""
from __future__ import annotations

import re

from . import lookup as pins, pin_groups, signal_groups as nets
from .native import BoardError

_EN, _ZH = pins._EN_PIN + "s?", pins._CONTACT
_N = "(" + pins._N + ")"
_SEP = r" *(through|thru|to|到|至|~|–|—|-) *"
_SAME = (r"(?:(?<!有)没(?:有)?|未|不)(?:改|换|变|动)|沿用|不变|保持原|照旧|"
         r"\b(?:unchanged|unmodified|untouched|unaffected|same +net|"
         r"did(?:n't| +not) +change|(?:stay(?:ed)?|remain(?:ed)?) +the +same)\b")
_DIFF = (r"换(?:了|过|网|线|接)|改(?:了|过|接|线|网|动)|变(?:化|动|了|更)|改变|不同|不一样|不一致|调换|互换|"
         r"\b(?:chang(?:e[ds]?|ing)|switch(?:ed)?|swapp?ed|rewired|reassigned|rerouted|"
         r"renamed|different|differ(?:ed|s)?)\b")
_NET = (r"网|信号|接法|接线|改接|改线|线序|接到|接啥|接什么|"
        r"\b(?:nets?|signals?|assignments?|assigned|labels?|pinout|"
        r"connections?|wiring|rewired|reassigned|rerouted|renamed|mapped)\b")
_UNIT = r"(?<![a-z0-9_.])(" + pins._EN_PIN + r"s?)"
_POS = r"(?:[a-z]+[0-9]+)"
# Canonicalize only syntactically inclusive intervals. "A.1 to B.5"
# still denotes two addresses. Backreferences require the same owner.
REWRITES = (
    (r"(?<![a-z0-9_.])(" + _POS + r")\.([0-9]+) *(?:through|thru|至|~|–|—|-|\.{2,}) *"
     r"(?:\1\.)?([0-9]+)" + pins._NUM_END, "$1 pins $2 through $3"),
    (_UNIT + r" +(?:numbered|from|in +(?:the +)?range) +(?=#? *" + pins._N + r" *" + _SEP + r")","$1 "),
    (_UNIT + r" +between +" + _N + r" +and +" + _N + r" +inclusive\b","$1 $2 through $3"),
    (r"(?:脚号|针号|孔号|脚位|焊盘编号) *(?:从|为)? *第? *" + _N + _SEP + r"第? *" + _N +
     pins._NUM_END + r"(?! *" + pins._ZH_PIN + r")","第$1至第$3脚"),
)
# Source strings are also embedded in the offline snapshot. Limit the scope
# of each clause: e.g. "which net changed on pin N?" still asks about pin N.
GRAMMAR = dict(
    tags=r"(\b" + _EN + r" +#? *" + pins._N + r") +(?:tags?|labels?|stickers?|markings?|"
         r"legends?|columns?|entries|rows?) +(?=(?:for|on|of|at) +)",
    span=r"(?<![a-z0-9_.])(?:(?:(" + _EN + r") +#? *" + _N + _SEP +
         r"(?:" + _EN + r" +)?#? *" + _N + pins._NUM_END + r")|(?:第? *" + _N +
         r" *(" + pins._ZH_PIN + r")?" + _SEP + r"(?:第 *)?" + _N + r" *" + pins._ZH_PIN + r"))",
    rangeCue=r"区间|范围|逐[脚个一]|每[个一]?脚|各[自覆盖测]|分别[覆查列]|都(?:有|被|在|能|可|覆盖|排)|"
             r"\b(?:range|throughout|inclusive|each|every|between)\b",
    parity=r"(?:([奇偶])数(?:号)?|([单双])号)(?:的)? *(?:" + _ZH + r"|位)|"
           r"\b(odd|even)(?:[- ]numbered)? +" + _EN + r"\b",
    numberedParity=r"^ *#? *"+pins._N+pins._NUM_END,
    interval=r"\b(?:pins?|pads?|contacts?|terminals?|positions?|slots?|range) +(?:from +|between +)?"
             + pins._N + r" *(?:through|thru|to|~|–|—|-) *|"
             r"(?<![a-z0-9_.])" + _POS + r"\.[0-9]+ *(?:through|thru|至|~|–|—|-|\.{2}) *(?:[a-z0-9]|$)",
    select=r"哪(?:一个?|(?:几|两|[二三四五六七八九0-9]+)[个只根条]?|些|个|只|根|号) *(?:[改换变未没]|(?:网名?|信号|接法)[^,?]{0,15}(?:变|换|改|不同|不一样)|[^,?]{0,40}" + _ZH +
           r")|\b(?:which|what) +(?:of\b|ones?\b|(?!(?:net|label|signal)\b)[^,?]{0,60}\b" +
           _EN + r"\b)",
    onlyDiff=r"(?:只|仅)(?:需|要|想)?(?:给(?:我|出)?|看|留|写|报|列出?|保留|显示|核对|查)?(?:有|实际|发生)?(?:改[动接了]|换[了网]|变[动化了]|不同)|"
             r"\b(?:only +(?:the +)?(?:changed|modified|reassigned|rerouted)|(?:changed|modified|reassigned) +"
             + _EN + r" +only)\b|(?:" + _SAME + r")[^,]{0,8}(?:不用|不要|不必|别(?:列|报|写|抄|算|给|看|显示)|不列|略过)|"
             r"\b(?:omit|skip|exclude|leave +out|ignore|without|do +not +(?:list|include)) +(?:any +|the +)?unchanged\b",
    keep=r"\b(?:if +any(?:thing)?|if +there +is +one|if +present)\b.{0,84}\b(?:each|every)\b|"
         r"\b(?:each|every)\b.{0,84}\b(?:if +any(?:thing)?|if +there +is +one|if +present)\b|"
         r"(?:" + _SAME + r")[^,]{0,8}(?:也|照样|都要)|(?:包括|包含|保留|连同|算上|无论|不管)[^,]{0,12}(?:" + _SAME +
         r")|\b(?:include|including|keep|show|retain|even +if|whether|with) +(?:any +|the +|all +|those +|"
         r"they +|it +|are +|is +|also +|an? +|that +){0,4}(?:" + _SAME + r")|\bchanged +(?:and|or) +unchanged\b",
    onlySame=r"(?:只|仅)(?:需|要|想)?(?:看|查|给|报|列出?|保留|写)?(?:那些)?(?:" + _SAME +
             r")|\b(?:only +(?:the +)?unchanged|unchanged +" + _EN + r" +only)\b",
    same=_SAME, diff=_DIFF, net=_NET,
    swap=r"互换|对调|调换|交换|\b(?:swapped|traded +(?:places|assignments)|exchanged +(?:nets|labels|signals))\b",
    purpose=r"用途|功能|作用|\b(?:purpose|role|function)\b",
    notice=r"\b(?:change|revision) +(?:notice|log|record|note|sheet|order|request|summary|report|history)\b|变更单|改动记录",
    drawing=r"^(?:pcb|cad|eda|ecad) +(?:files?|drawings?|designs?|layouts?|revisions?|versions?|documents?)\b",
    labelSubject=r"^[a-z0-9-]+ +(?:had|has|showed|shows|listed|lists|uses|used|called|calls|puts|put)\b",
    coordinates=r"坐标|位移|轴向|偏移|平移|\b(?:axes|axis|coordinate[s]?|displacement|offset|shift(?:ed)?|mm)\b",
    compare=r"\b(?:what +(?:has +)?changed|which +(?:(?:net|signal|pin) +)?(?:net|label|signal|assignment|name)s? +"
            r"(?:have +)?changed)\b|哪些改动|改了哪|变了哪",
    axes=r"\b(?:in|along|on) +(?:the +)?(?:x +and +(?:(?:in|along|on) +)?y|y +and +(?:(?:in|along|on) +)?x)\b",
    report=r"\b(?:annotation|report|footnote|drawing +note|caption|background|reference +column)\b|"
           r"抄反|写反|认反|弄反|混淆|看错|误写|笔误|备注|注记",
    omitSame=r"(?:别|不必|不用|不要|无需|不)(?:再|把)?(?:列出?|写|报|抄|显示|保留|包含|包括|算)(?:那些)?(?:" +
             _SAME + r")|\b(?:(?:do +not|don't) +(?:list|include|show|retain|keep)|skip|omit|ignore|exclude|leave +out) +"
             r"(?:(?:any|the|all|of|those|that|are|were) +){0,4}unchanged\b",
    adjective=r"\b(?:all +)?(?:unchanged|changed|reassigned|rerouted|rewired) +(?=" + _EN + r"\b)",
    omitPad=r"(?:\b(?:except +(?:for +)?|apart +from +|other +than +|excluding +|skip +|omit +|leave +out +)(?:the +)?|"
            r"(?:除了?|不算|排除|去掉|跳过|略过) *)(?:" + pins.PAD.pattern + r"|"
            r"(?:" + pins._EN_PIN + r" +#? *" + _N + pins._NUM_END + r"|第? *" + _N + r" *" + pins._ZH_PIN +
            r")) *(?:以外|之外|外)?",
    omitNumber=r"\b((?:except +(?:for +)?|excluding +|skip +|omit +|leave +out +))(?=[0-9]+" +
               pins._NUM_END+r" *(?:[,;.!?]|$))",
    moreOmitted=r"^ *(?:、|, *(?=(?:pin|pad|[0-9]|第|[a-z]+[0-9]))|和|与|及|and +|or +|to +|至|到|~|-)",
    unclear=r"改版前后|换版前后|新旧两?版|旧新两?版|\b[a-z] +(?:versus|vs\.?) +[a-z]\b",
    restrictive=r"\b(?:where|that|whose|which) +(?:the +|their +|its +)?(?:net|label|assignment)s? +"
                r"(?:has +|have +|were +|was +)?changed\b",
    role=r"哪(?:些|几[个只根]?) *(?!(?:物理|引脚|针脚|管脚|脚|奇数|偶数|双号|单号|焊盘|号|位置|孔位|接点|触点))"
         r"[\u4e00-\u9fff]{1,6}(?:脚|焊盘|引脚)|"
         r"\b(?:only|just) +(?:the +)?(?:supply|power|signal|control|data|input|output) +" + _EN + r"\b",
    sourcePair=r"^ *(?:,? +(?:and|or|versus|vs\.?) +|、|/|和|与|或) *(?:rev(?:ision)? +|版本 *)?$",
    newSubject=r"(?:\b(?:and|but) +|, *)(?:which|where) +(?:now +)?(?:carries|carried|on|in|is|was|does|did)\b",
    unknownTail=r"^ *(?:和|及|与|、|and +|&) *(?!(?:which|what|where|how|then|is|are|do|does|follow|trace|"
                r"check|identify|compare|show|list|keep|find|give|report|track|look|in|on|at|from|to|its|the)\b)"
                r"([a-z0-9_+#/-]+)\b",
    changedPins=r"(?:改[动接]|变化|换网|变更)(?:过|了)?的?(?:脚|引脚|焊盘)|"
                r"\b(?:changed|reassigned|rewired|rerouted|renamed) +" + _EN + r"\b",
    layout=r"位置|坐标|位移|尺寸|挪|平移|旋转|换面|直径|\b(?:xy|coordinates?|displacement|"
           r"placement|rotation|diameter|size|moved|shifted|face|layer)\b",
    all=r"逐[个脚一]|每[个一只根]?脚|全[部板]|所有|分别接|对照表|各自|"
        r"\b(?:all|every|each|side +by +side|compare +the +assignments)\b",
    distributed=r"分别|各自|各[查看取]|每[个座端]|两端|\b(?:each|every|both)\b",
    phase=r"(?:编码器|\b(?:encoder|enc)\b) *(?:的|(?:channels?|phases?) +)?"
          r"(?:a *(?:[、,/和与&]|and) *b|b *(?:[、,/和与&]|and) *a) *(?:两?相|两?路|phases?|channels?)?",
    phaseNet=r"^(enc(?:oder)?[0-9]*)([_./-])([ab])$",
    historical=r"\b(?:(?:originally|formerly|previously|used +to) +(?:carr(?:y|ied)|had|be +on|"
               r"connect(?:ed)? +to|labelled|marked)|carried|had|was +(?:assigned|connected|tied) +to) +(?:the +)?$|"
               r"(?:旧[图版]|老版|原图|基准版?) *上?的? *$",
    present=r"(?:现在|目前|现今|新图|新版|当前)(?: *[是所]? *(?:标注|标记|标|接|连|属|叫|写|对应|用)"
            r"(?:着|为|到|在|于|的|作)?)? *(?:的|网名)? *$|"
            r"\b(?:now|currently|presently|current|new) +(?:(?:carries|carrying|has|labelled|marked|"
            r"(?:mapped|connected|assigned|tied) +to) +)?(?:the +)?$",
    anchor=r"\b(?:same +(?:physical +)?(?:pads?|contacts?|pins?|terminals?)|physical +(?:pins?|pads?)|"
           r"(?:pick +out|follow|trace|track|locate|identify|find)|what +(?:is|was) +(?:there|on +it))\b|"
           r"(?:同一|相同|原来|原先|那一?|这[些一]?|该)[个根只]? *(?:脚|引脚|焊盘|孔位)|追[踪溯]|按[旧新][图版标]",
    afterNet=r"^ *(?:(?:pins?|pads?|contacts?|terminals?) +)?(?:on|in|from|at|of|在|于) *$",
    aside=r"^ *,? *(?:even +if|although|though|whether|regardless +of +whether|即使|就算|哪怕|不管) *$",
    moved=r"^ *(?:moved?|shifted|changed|was +(?:reassigned|moved)|换|挪|变|改)",
    orNumber=r"(?:\bor\b|或者?) *#? *" + pins._N + pins._NUM_END,
    badSpan=r"(?:\b" + _EN + r" +|第 *)[0-9]+ *(?:through|thru|to|到|至|~|–|—|-)"
            r" *(?:第|pin |# *)?(?:[+−-] *[0-9]+|[0-9]+\.[0-9]+)",
)
RULES = {name: re.compile(pattern, pins._FLAGS) for name, pattern in GRAMMAR.items()}
UNBOUND = "不能确定换版对照范围，请明确给出位号、脚号或定位网名的版本"
UNKNOWN = "找不到所指的位号或网名，请核对两版图纸"
OUTSIDE = "所查位号超出基准锁定范围，不能比较网名"
INVALID = "指定脚号范围与焊盘列表不符，请核对每个端点和中间脚号"
LIMIT_ERROR = "不能确定限定的焊盘范围，请明确列出要保留的位号和脚号"


def _filter(words, omit=False):
    has = lambda key: RULES[key].search(words)
    changed, same = omit or has("onlyDiff"), has("onlySame")
    keep = RULES["keep"].search(RULES["omitSame"].sub(" ",words))
    if changed and (same or keep):
        raise BoardError(UNBOUND)
    if keep:
        return "all"
    if same or (not changed and has("select") and has("same")):
        return "same"
    if has("swap") and has("select") and not has("layout"):
        return "swap"
    if has("purpose") and not has("net") and not changed:
        # A net label is evidence. A change of function is not established
        # by a name alone, so keep the explicitly requested comparison.
        return None
    if changed or has("changedPins") or has("restrictive") or (has("compare") and has("net")) or (has("select") and
            RULES["diff"].search(RULES["notice"].sub(" ",words))):
        return "issues" if has("layout") and not has("net") else "changed"
    if has("select") and has("layout") and not has("net"):
        return "issues"
    return None


def _span(words, refs, available, *, contacts=False):
    spans = list(RULES["span"].finditer(words))
    if not spans:
        if RULES["interval"].search(words):
            raise BoardError(INVALID)
        return None
    m = spans[0]
    # A singular "pin n to pin m" can be a pair. Never fill its interior
    # without a plural unit, an explicit range cue, or an inclusive separator.
    if ((m[3] or m[7]).lower() in ("到","至","to") and (m[6] or m[1] and not m[1].lower().endswith("s"))
            and not RULES["rangeCue"].search(words) and (contacts or not RULES["select"].search(words))):
        return None
    rest = words[:m.start()] + " " + words[m.end():]
    if (not refs or len(spans)>1 or pins.PAD.search(words) or list(pin_groups._slots(rest))
            or re.search(r"[()@]", words)
            or any(pin_groups._has(name,words[m.end():]) for name in ("alternative","otherNumber","invalidNext","range"))
            or len(refs)>1 and not RULES["distributed"].search(words)):
        raise BoardError(LIMIT_ERROR if contacts else UNBOUND)
    numbers = [pins._number(n) for n in (m[2] or m[5],m[4] or m[8])]
    if not all(re.fullmatch(r"[1-9][0-9]{0,14}", n) for n in numbers):
        raise BoardError(INVALID)
    a,b = map(int,numbers)
    if a==b or abs(a-b)>=len(available):
        raise BoardError(INVALID)
    step = 1 if b>a else -1
    return [pins.canonical(f"{ref}.{n}", available) for ref in refs for n in range(a,b+step,step)]


def _phases(refs, tables):
    # Do not infer channel order from pin numbers. Each drawing must contain
    # one literal complementary pair with the same prefix and the same pads.
    groups = []
    for ref in refs:
        pairs = []
        for table in tables:
            hits = [(k,p["net"]) for k,p in table.items() if k.split(".")[0]==ref
                    and RULES["phaseNet"].fullmatch(p["net"] or "")]
            labels = [RULES["phaseNet"].fullmatch(n.lower()) for _,n in hits]
            if (len(hits)!=2 or labels[0].groups()[:2]!=labels[1].groups()[:2] or {m[3] for m in labels}!={"a","b"}):
                raise BoardError(UNBOUND)
            pairs.append(({k for k,_ in hits},{n for _,n in hits}))
        if pairs[0]!=pairs[1]:
            raise BoardError(UNBOUND)
        groups.extend(sorted(pairs[0][0],key=_order))
    return groups


def _source(words, signals, marks):
    """An adjacent role or named source identifies one set of physical pads."""
    if not signals:
        return None
    head = signals[0]
    prefix, tail = words[:head.start()], words[head.end():]
    qualifiers = [(j,side) for i,j,side in marks if i>=head.end() and
                  RULES["afterNet"].fullmatch(words[head.end():i])]
    end = max((j for j,_ in qualifiers),default=head.end())
    for token in signals[1:]:
        if (token[0].lower()!=head[0].lower() or not RULES["aside"].fullmatch(words[end:token.start()])
                or not RULES["moved"].match(words[token.end():])):
            return None
    if not (RULES["anchor"].search(words) or nets.TRACE.search(words)
            or nets.PHYSICAL.match(tail) or RULES["historical"].search(prefix) or RULES["present"].search(prefix)):
        return None
    if nets.RETAIN.search(words) or nets.PER_REVISION.search(words) and not RULES["anchor"].search(words):
        return None
    if nets.ALTERNATIVE.search(words):
        raise BoardError(nets.MIXED)
    if any(RULES["sourcePair"].fullmatch(words[end:i]) and side!=other
           for end,side in qualifiers for i,_,other in marks if i>=end):
        raise BoardError(nets.MIXED)
    after = {side for _,side in qualifiers}
    if len(after)>1:
        raise BoardError(nets.MIXED)
    if after:
        old = after.pop()
        if old and RULES["present"].search(prefix) or not old and nets.HISTORICAL.search(prefix):
            raise BoardError(nets.MIXED)
        return old
    if RULES["present"].search(prefix):
        return False
    if RULES["historical"].search(prefix) or nets.HISTORICAL.search(prefix):
        if not re.search(r"\bhad +$",prefix,pins._FLAGS):
            return True
    before = {side for _,j,side in marks if j<=head.start()}
    if len(before)==1 and RULES["anchor"].search(words):
        return before.pop()
    return None


def _order(key):
    n = key.split(".")[-1]
    return (0,int(n),n) if re.fullmatch(r"[0-9]{1,15}",n) else (1,n)


def _exclusions(text):
    excluded = list(RULES["omitPad"].finditer(text))
    if excluded:
        m = excluded[0]
        if len(excluded)>1 or RULES["moreOmitted"].search(text[m.end():]):
            raise BoardError(LIMIT_ERROR)
        text = text[:m.start()]+" "+text[m.end():]
    return text,excluded


def _parity(words):
    return {(m[1] or m[2] or m[3]).lower() in ("偶","双","even")
            for m in RULES["parity"].finditer(words)}


def _units(text):
    return RULES["parity"].sub(lambda m:" pins " if m[3] else " 脚号 ",text)


def coverage_limits(question):
    """Pin-level restrictions on a range do not remove or add plan rows."""
    if not (RULES["parity"].search(question) or RULES["omitPad"].search(question) or
            RULES["omitNumber"].search(question)) or pins.STEP_WORD.search(question):
        return question,None
    words = pin_groups.normalize(question,validate=False)
    if not RULES["span"].search(words):
        return question,None
    text,excluded = _exclusions(RULES["omitNumber"].sub(r"\1pin ",question))
    return _units(text),(words,excluded,_parity(words))


def restrict(keys, available, words, excluded, parity, direct=True):
    """Check the whole requested interval before excluding or filtering any pad."""
    if excluded:
        m = excluded[0]
        if m[1]:
            drop = m[1]
        else:
            bound = {k.split(".")[0] for k in keys}
            if len(bound)!=1:
                raise BoardError(LIMIT_ERROR)
            drop = bound.pop()+"."+pins._number(m[2] or m[3])
        drop = pins.canonical(drop,available)
        if drop not in keys:
            raise BoardError(LIMIT_ERROR)
        keys = [key for key in keys if key!=drop]
    if parity:
        if len(parity)>1 or any(not re.fullmatch(r"[1-9][0-9]{0,14}",k.split(".")[-1]) for k in keys):
            raise BoardError(INVALID)
        kept = [k for k in keys if (int(k.split(".")[-1])%2==0) in parity]
        for m in RULES["parity"].finditer(words):
            count = pin_groups._has("orderCount",words[:m.start()])
            if count and pins._number(count[1])!=str(len(kept)):
                raise BoardError(LIMIT_ERROR)
            if not direct and len(kept)!=len(keys) and RULES["numberedParity"].match(words[m.end():]):
                raise BoardError(LIMIT_ERROR)
        keys = kept
    return keys


def select(question, pool, prior, current, issues=()):
    """Bind the scope independently of the plan, face, hidden and skipped pins."""
    from .subject import select as subject
    old = (prior or {}).get("pins",{})
    available = set(old) | set(pool)
    question = RULES["tags"].sub(r"\1 ",pin_groups.focus(nets.contact_versions(question,pool,prior,current),available))
    focused = subject(question)
    omit = bool(RULES["omitSame"].search(focused))
    if RULES["omitNumber"].search(focused) and RULES["span"].search(pin_groups.normalize(focused,validate=False)):
        focused = RULES["omitNumber"].sub(r"\1pin ",focused)
    positive,excluded = _exclusions(focused)
    if excluded:
        question = positive
    words = pin_groups.normalize(pins.references(question),comparison=True)
    tables = (pool,old)
    mode = _filter(words,omit)
    # Coordinate pairs use the same single letters as revision suffixes.
    drawing_words = RULES["axes"].sub(lambda m: " "*len(m[0]),words) if RULES["coordinates"].search(words) else words
    marks = nets._markers(drawing_words,prior,current,(pins.PRIOR,pins.PRESENT,pins.REVISION,pins.REV_ARTICLE))
    owners, by_ref = {}, {}
    for key in available:
        ref = key.split(".")[0]
        owners.setdefault(ref.lower(),set()).add(ref)
        by_ref.setdefault(ref,[]).append(key)
    names = {p["net"].lower() for table in tables for p in table.values() if p["net"]}
    tokens = [m for m in nets.CONTACT_TOKEN.finditer(drawing_words)
              if not any(i<=m.start()<j for i,j,_ in marks)]
    bare = [m for m in re.finditer(pins._R,words,pins._FLAGS)
            if not any(i<=m.start()<j for i,j,_ in marks)
            and (m[0].lower() in owners or m[0].lower() not in names)]
    refs = []
    for m in bare:
        matches = owners.get(m[0].lower(),set())
        if len(matches)!=1:
            raise BoardError(UNKNOWN)
        if m[0].lower() in names:
            raise BoardError(UNBOUND)
        ref, = matches
        if ref not in refs:
            refs.append(ref)
    parity = _parity(words)
    signals = [m for m in tokens if m[0].lower() in names and (m[0].isupper() or "_" in m[0]
               or nets.PREFIX.search(words[:m.start()]) or nets.SUFFIX.search(words[m.end():]))]
    if (len(parity)>1 or re.search(pins.SPOKEN["orElse"],words,pins._FLAGS)
            or RULES["orNumber"].search(words) or RULES["badSpan"].search(words)):
        raise BoardError(UNBOUND)
    phase = RULES["phase"].search(words)
    keys = _span(words,refs,available)
    direct = keys is not None
    separate = bool(RULES["newSubject"].search(words) and len(signals)==1 and len({m[2] for m in marks})==2)
    source = _source(words,signals,marks) if refs and not pins.PAD.search(words) and not separate else None
    if (signals and source is None and RULES["unclear"].search(words) and not separate
            and not nets.PER_REVISION.search(words) and not pins.PAD.search(words)):
        raise BoardError(nets.MIXED)
    if direct and (phase or signals):
        raise BoardError(UNBOUND)
    if phase or source is not None or separate:
        if (not refs or pins.PAD.search(words) or list(pin_groups._slots(words)) or "(" in words
                or len(refs)>1 and not nets._single_list(words,bare)
                or phase and (signals or len(RULES["phase"].findall(words))>1)):
            raise BoardError(UNBOUND)
        direct = True
        if phase:
            keys = _phases(refs,tables)
        else:
            keys = []
            extra = RULES["unknownTail"].match(words[signals[0].end():])
            if extra and extra[1].lower() not in owners:
                raise BoardError(UNBOUND)
            for side in dict.fromkeys(m[2] for m in marks) if separate else [source]:
                for ref in refs:
                    hits = [key for key,p in tables[int(side)].items() if key.split(".")[0]==ref and
                            (p["net"] or "").lower()==signals[0][0].lower()]
                    if len(hits)!=1:
                        raise BoardError(UNBOUND)
                    if hits[0] not in keys:
                        keys.append(hits[0])
    if not direct:
        # "odd-numbered contacts" is a predicate, not a literal signal name.
        target = _units(question) if parity else question
        if mode and not signals:
            target = RULES["adjective"].sub("",target)
        keys = pins.mentioned(target,pool,networks=True,prior=prior,current=current,include_removed=True)
        if keys:
            selected = {key.split(".")[0].lower() for key in keys}
            for m in bare:
                if m[0].lower() in selected:
                    continue
                clause = words[:m.start()].rsplit(",",1)[-1]+words[m.start():].split(",",1)[0]
                if not RULES["report"].search(clause):
                    raise BoardError(UNBOUND)
    if excluded and not refs and not keys:
        raise BoardError(UNBOUND)
    if not keys and not refs and not mode and not parity:
        if list(pin_groups._slots(words)):
            raise BoardError(UNBOUND)
        return None
    if direct or not keys:
        # A misspelling must never be treated as a request for the whole header.
        versions = {s.lower() for name in ((prior or {}).get("name"), current) if name
                    for s in (name,name.rsplit("-",1)[-1])}
        for t in tokens:
            if (t[0].lower() in owners or t in signals or t[0]=="I" or
                    RULES["drawing"].match(words[t.start():]) or
                    t[0].lower() in versions and RULES["labelSubject"].match(words[t.start():]) or
                    phase and phase.start()<=t.start()<phase.end()):
                continue
            if t[0].isupper() or "_" in t[0]:
                raise BoardError(UNKNOWN)
        if not keys:
            if signals or list(pin_groups._slots(words)) or parity and not refs or RULES["role"].search(words):
                raise BoardError(UNBOUND)
            if not refs and mode in (None,"all","issues"):
                return None
            if not refs:
                refs = sorted({k.split(".")[0] for k in available})
                if (prior or {}).get("refs"):
                    refs = sorted(prior["refs"])
            keys = [k for ref in refs for k in sorted(by_ref[ref],key=_order)]
            if not mode and not (parity or RULES["all"].search(words) or RULES["net"].search(words)):
                mode = "issues"
    locked = (prior or {}).get("refs")
    if locked and any(k.split(".")[0] not in locked for k in keys):
        raise BoardError(OUTSIDE)
    keys = restrict(keys,available,words,excluded,parity,direct)
    if (mode in ("changed","same") and not excluded and not parity and len(keys)==1 and (source is not None or pins.PAD.search(words))
            and not (omit or RULES["onlyDiff"].search(words) or RULES["onlySame"].search(words))):
        return keys
    if mode in ("changed","same"):
        keys = [k for k in keys if k in pool and k in old and
                (pool[k]["net"]!=old[k]["net"])==(mode=="changed")]
    if mode in ("issues","swap"):
        # The design comparison only marks a swap after verifying the
        # reciprocal net assignments. A one-way reassignment is insufficient.
        changed = {i["key"] for i in issues if mode=="issues" or i["kind"]=="swap"}
        keys = [k for k in keys if k in changed]
    return keys
