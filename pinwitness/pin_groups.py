"""Bind a numbered phrase to its written connector list, never to a net or step."""
from __future__ import annotations

import re
import unicodedata

from .lookup import (_CONTACT, _EN_PIN, _FLAGS, _LINK, _N, _NUMBER, _NUM_END, _ORD, _R,
                     _ZH_PIN, PAD, PAD_PAIR, SPOKEN, STEP_WORD, _expanded, _number, canonical)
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
_ENG = (r"(?:(?:" + _EN + r"|corners?|cavities|entries|entry) +" + _MARK + r" +|" + _EN +
        r" *#? *|(?:number|no\.?) +(?=" + _N + r" +" + _EN + r"\b))")
_CN = r"(?:第 *)?" + _NUM
_LABEL = (r"(?:(?:" + _CONTACT + r"|位置)(?: *[编序]?号)?|编号|标号) *(?:是|为|[:=])? *")
_START = r"(?<![a-z0-9_.零一二三四五六七八九十])"
_DIGIT = _START + r"(?:" + _ORD + r"|" + _N + r")(?![a-z0-9_零一二三四五六七八九十])"
_INVALID = r"(?:[+−-] *[0-9]+|[0-9]+\.[0-9]+)"
_ADDRESS = r"(?:" + PAD.pattern + r"|" + _R + r")"
_BREAK = r"(?:^|[,;!?。:—–]+ *|[.] +)"
_CLAIM = r"(?:pin|pad|contact|terminal|position|hole|slot|connector|header|socket|end|drawing|page|label|number)"
_RESET = (r"(?:(?:i +)?(?:take +that +back|meant|mean)\b|scratch +that\b|make +that\b|correction\b|"
          r"(?:i +)?(?:misread|miscounted|mistyped)(?! +" + _ADDRESS + r" +as +)|"
          r"(?:我|刚才|刚刚|我刚才)?(?:[看读报写抄数念说拿选](?:错|偏|漏|串|掉)|口误|笔误)|"
          r"(?:我|我们)?(?:实际|真正|其实|现在)?(?:想|要|需要)?(?:问|查|核对|要|指|看)的是|"
          r"(?:我|请)?(?:(?:改|应该|应当)(?:查|看|问|核对|数|统计)|更正(?:为|成)?|改口))")
_TURN = (r"(?:(?:sorry|oops|actually|no|hold +on|wait|hang +on)\b|等一?下|等等|哎|不对|算了)")
_NUMERAL = r"[0-9]+" + _NUM_END + r"(?! +(?:times?|readings?|steps?|checks?|visits?|lines?|rows?)\b)"
_CHAIN = _NUMERAL + r"(?:" + _LINK + r"[.#]? *" + _NUMERAL + r")+"
_EITHER = r"(?:" + _ENG + _NUM + r"|" + PAD.pattern + r")"
_ALSO = r"(?:" + _LINK + r"| *,? +(?:(?:and +)?also|plus|as +well +as) +)"

GRAMMAR = dict(
    # Only the contact parser can carry an owner through a spoken repair.
    # Do not run this pass on plan row IDs or on the topic/safety decision.
    address=_ADDRESS,
    reset=_BREAK + r"(?:(?:" + _TURN + r" +)?" + _RESET + r"|" + _TURN + r")",
    turn=_TURN + r" *$",
    replacement=r"\b(?:wrong|other) +(?:[a-z-]+ +){0,2}" + _CLAIM + r"\b|"
                r"\b(?:only|just|alone|instead|i +meant|make +that|set +[^,;.!?]{1,50} +aside|"
                r"(?:the|my|our) +(?:ticket|request|job|note) +is +for)\b|"
                r"(?:问|查|核对|要|指)的是|(?:应该|请|只|改)(?:看|查|核|问|数)|[读抄数写念说看](?:错|漏|偏|掉)",
    immediate=r"^[ ,;:。!?-]*(?:是|应为|应该是|the +)? *(?:" + _ADDRESS + r"|" + _ENG + _NUM + r"|第? *" + _NUM + r" *" + _ZH_PIN + r")",
    uncertain=r"\b(?:perhaps|possibly|maybe|might|unsure|not +sure|can't +remember)\b|也许|或许|可能是|不确定|记不清",
    additive=r"^[ ,;:。!?-]*(?:(?:and|also|include|add|plus|as +well +as)\b|以及|还有|加上|另外|再加)",
    omitThen=_BREAK + r"(?:drop|ignore|omit|skip|disregard) +" + PAD.pattern +
             r" *,? +and +(?:check|use|compare|review|list|show) +(?:only +)?(?=" + _ADDRESS + r")",
    dropRank=_BREAK + r"(?:(?:drop|omit|remove|ignore|skip|discard|leave +out) +(?:the +)?"
             r"(first|second|third|last) +(?:one|item|entry|contact|pad|pin)\b|"
             r"(?:去掉|删去|删掉|去除|略过|跳过)(第[一二三123]|最后一)[个项只根])(?= *[,;.!?。]|$)",
    memberGap=r"^" + _LINK + r"$",
    # Distinguish a question about a set from a choice of one of two pads.
    either=r"\b(did|does|do|has|have|is|was|are|were|whether) +either +(" + _EITHER + r") +or +"
           r"((?:" + _ENG + r")?" + _NUM + r"|" + PAD.pattern + r")",
    property=r"\b(?:chang(?:e[ds]?|ing)|switch(?:ed)?|different|reassigned|renamed|rewired|"
             r"unchanged|moved?|accessible|reachable|covered|included|excluded|blocked|hidden|used)\b",
    dotList=r"(?<![a-z0-9_.])([a-z]+[0-9]+)(?:\.| *: *| +)(" + _CHAIN + r")",
    amendNumbers=r"^[ ,;:。.!?-]*(?:# *)?(" + _NUMERAL + r"(?:" + _LINK + r"[.#]? *" + _NUMERAL +
                 r")*)(?= *[,;。!?]|[.](?: +|$)|$)",
    unboundChoice=PAD.pattern+r" *(?:or +|或者?|还是) *[.#]? *" + _NUM,
    amendSpan=r"^[ ,;:。.!?-]*(?:# *)?("+_NUMERAL+r" *(?:through|thru|to|~|–|—|-) *"+_NUMERAL+r")",
    amendDigit=r"^[ ,;:。!?-]*(?:pin[s]? *)?#? *[+−-]?[0-9]",
    crossRange=PAD.pattern+r" *(?:through|thru|~|\.{2,}) *" + PAD.pattern,
    eitherMeasure=r"\b(?:choose|pick(?! +up)|select|try|use|check|compare|test|measure|look +at)\b|(?:查|选|试|测)",
    directAdjective=r"(" + _R + r") +(?:in|did|does|do|has|have|will|can|should|would|could|was|were|are|is|which|what|"
                    r"take|use|list|check|show|compare|count|inspect|review|choose|consider) +"
                    r"(?=" + _ENG + _NUM + r")",
    ordinalTail=r"^(?:[ ,;:。!?-]*(?:only|alone|instead|please|吧|即可))?[ ,;:。.!?-]*$",
    inOrder=r"(" + _R + r") +(?:in|by) +(?:ascending +|descending +)?(?:pin|pad|contact|terminal) +"
            r"(?:number +)?(?:order|number)\b",
    numberedEntry=r"^entr(?:y|ies)\b",
    entryOwner=_R + r"(?:'s)? +$",
    entryAfter=r"^ +(?:at|of|on|for) +" + _R,
    request=r"^(?:[,;:。.!? ]*(?:我|这次|应该|应当|应为|是|请|只|查|看|问|核对|要|的|第|"
            r"please|the|only|just|check|use|compare|review|show|list|instead) *){0,8}[ ,;:。.!?-]*$",
    exclusive=r"\b(?:only|just|alone|instead|take +that +back|scratch +that)\b|只|仅|改[问查核数看]",
    incompatible=r"(?:(?:第|最后)[一二三123个项只根]*|(?:first|second|third|last) +(?:pin|pad|one)) *$",
    orderCount=r"(?<![a-z0-9_.])(" + _N + r") +(?:(?:odd|even)(?:[- ]numbered)? +)?$",
    entryCount=r"(?<![a-z0-9_.])(" + _N + r") +" + _R + r"(?:'s)? +$",
    listedCount=_START + r"((?:" + _CN + r"(?: *" + _ZH_PIN + r")?" + _LINK + r")+" + _CN +
                r") *这 *(两|" + _N + r") *[个根只]? *(?="+_CONTACT+r")",
    listTail=r"([0-9一二三四五六七八九十]) *各(?="+_CONTACT+r")",
    measure=r"([,、] +)([0-9]+) +(?=(?:visits?|touches|times?|minutes?|seconds?|volts?|mm)\b)",
    countable=r"^(?:" + _EN_PIN + r"s|entries)\b",
    inheritedOwner=r"\b(?:on|of|at|for) +(?:the +same|this) +" + _PART + r"\b|"
                   r"\b(?:the +same|this) +" + _PART + r"(?:'s)? +(?=" + _ENG + _NUM + r")|"
                   r"(?:同一(?:个)?|这个|该)" + _HEADER + r"(?:上)?的? *(?=第? *" + _NUM + ")",
    inheritedNumber=r"\b(?:the +)?same(?:[- ]numbered +" + _EN_PIN + r"|" +
                    r" +" + _EN_PIN + r" +number) +(?:of|on|at|for) +(" + _R +
                    r")|(" + _R + r") *的? *(?:同号|同一编号|相同编号)(?:的)?" + _CONTACT,
    bothBefore=r"^[ ,:。;!-]*(?:(?:这|那)?(?:两" + _SIDE + r"|两[个只]?" + _HEADER +
               r"|两个端点) *(?:都|均|各自|各)? *(?:在|取|用|是|为|的|落在|对应)? *|"
               r"both +(?:(?:ends|sides|tips|probes|headers|connectors|sockets) +)?"
               r"(?:(?:are|at|on|use|using|the) +){0,4})$",
    bothAfter=r"^ *(?:(?:on|at|for|of) +both +(?:ends|sides|tips|probes|headers|connectors|sockets)\b|"
              r"两[端边头侧](?:都|各|均))",
    disputedNumber=r"(?:\bor\b|还是|或者?) *#? *" + _NUM,
    ellipsis=r"(?<=[ ,&、和与及/])\.(?=[0-9])|# *(?=[0-9])",
    markList=r"(?<![a-z0-9_.])(?<![pw] )# *(?=" + _CHAIN + r" +(?:on|of|at|for) +)",
    directOwner=r"^(" + _R + r")(?:'s| *上?的?)? *",
    directEnd=r"^ +(?:at|of|on|for) +" + _R + r"$",
    hyphen=r"(?<![a-z0-9_])(" + _EN + r")[-‐‑–](?=[0-9])",
    hyphenOwner=r"(" + _R + r")[-‐‑–](?=" + _EN + r" +[0-9])",
    hash=r"(?<![a-z0-9_])(?<![pw] )# *(?=[0-9]+ +(?:at|of|on|for) +)",
    same=r"\bsame +(" + _EN_PIN + r") +number +(?=(?:at|of|on|for) +)",
    invalid=r"(?:(?<![a-z0-9_])" + _EN + r" +#? *|第 *|脚号 *(?:为|是)? *)" + _INVALID +
            r"|(?<![a-z0-9_.])" + _INVALID + r" *(?:号位|号?" + _CONTACT + r")|"
            r"\b" + _EN + r" +#? *" + _NUM + r" *(?:through|thru|to|~|–|—|-) *#? *" + _INVALID,
    invalidNext=r"^(?: *[、和与/]| *, *(?:and +)?| +and +) *#? *" + _INVALID + r"(?![0-9a-z_]| *[vamw]\b)",
    tail=r"(" + _GROUP + r") +((?:respectively|do|does|did)(?= *,| *$)|between(?= +\S+ +and +))",
    bridge=r"(" + _START + _CN + r" *" + _ZH_PIN + r"|" + PAD.pattern + r")(" +
           _LINK + r"| *对 *)(" + _GROUP + r"|" + _R + r")",
    owners=_GROUP,
    slots=r"(?:" + _START + r"(?:" +
        _ENG + _NUM + r"(?:" + _ALSO + r"(?:" + _ENG + r")?#? *" + _NUM + r")*|" +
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


def _drop_member(text, edit):
    """An ordinal removal refers to an actual list, never to a board position."""
    left, rest = text[:edit.start()], text[edit.end():]
    named = list(re.finditer(GRAMMAR["address"], left, _FLAGS))
    if not named:
        return text
    invalid = "不能确定要去掉的焊盘，请明确列出需要保留的焊盘"
    first, last = named[0].start(), named[-1].end()
    slots = list(_slots(left))
    if len(named)==len(slots)==1 and "." not in named[0][0]:
        m, nums = slots[0]
        first, last = min(first,m.start()), max(last,m.end())
        keys = [named[0][0]+"."+n for n in nums]
    elif not slots and all("." in m[0] for m in named) and all(
            _has("memberGap", left[a.end():b.start()]) for a,b in zip(named,named[1:])):
        keys = [m[0] for m in named]
    else:
        raise BoardError(invalid)
    rank = (edit[1] or edit[2]).lower()
    idx = (0 if rank in ("first","第一","第1") else 1 if rank in ("second","第二","第2")
           else 2 if rank in ("third","第三","第3") else len(keys)-1)
    if len(keys)<2 or idx>=len(keys) or len(set(k.lower() for k in keys))!=len(keys):
        raise BoardError(invalid)
    keys.pop(idx)
    repeated = [m[0].lower() for m in re.finditer(GRAMMAR["address"],rest,_FLAGS)]
    if (repeated and repeated != [k.lower() for k in keys]) or list(_slots(rest)):
        raise BoardError(invalid)
    return left[:first] + ("" if repeated else "、".join(keys)) + left[last:] + rest


def restated_pair(before, rest):
    """Check a repeated number against two independently written endpoints."""
    if any(_has(k,rest) for k in ("address","uncertain","disputedNumber")):
        return False
    units = list(_slots(rest))
    if len(units)!=1 or len(units[0][1])!=1:
        return False
    unit,nums = units[0]
    lead,tail = rest[:unit.start()],rest[unit.end():]
    if not (_has("bothBefore",lead) or (not lead.strip(" ,:") and _has("bothAfter",tail))):
        return False
    prior = _expanded(before)
    pads = PAD.findall(prior)
    return (len(pads)==2 and len({key.split(".")[0].lower() for key in pads})==2 and
            not list(_slots(prior)) and all(key.split(".")[1]==nums[0] for key in pads) and
            not any(_has(k,tail) for k in ("otherNumber","range")))


def focus(text,pool):
    """Carry only an unambiguous contact owner across an explicit retraction.

    The generic subject parser already handles local edits inside pairs.
    Here punctuation can separate two questions. A question mark, a pause,
    or a later identifier on its own must never revoke the first target.
    """
    from .subject import edit_members
    text = unicodedata.normalize("NFKC", text).replace("’", "'")
    if STEP_WORD.search(text):
        return text
    text = edit_members(text)
    if _has("either",text):
        def enumerate_set(m):
            tail = re.split(r"[,;.!?。]", text[m.end():],1)[0]
            # A finite yes/no property of two explicit contacts is different
            # from asking us to choose which of the two to operate on.
            if (bool(m[3])==bool(m[5]) and _has("property",tail) and
                    not _has("eitherMeasure",tail) and not _has("uncertain",text)):
                return m[1]+" "+m[2]+" and "+m[4]
            return m[0]
        text = re.sub(GRAMMAR["either"],enumerate_set,text,flags=_FLAGS)
    edit = _has("dropRank",text)
    if edit:
        return _drop_member(text,edit)
    omit = _has("omitThen",text)
    if omit and not _has("address",text[:omit.start()]):
        if any(m[1].lower()==omit[1].lower() for m in PAD.finditer(text[omit.end():])):
            raise BoardError("同一个焊盘同时被指定和排除，请核对脚号")
        text = text[:omit.start()]+" "+text[omit.end():]
    for cue in reversed(list(re.finditer(GRAMMAR["reset"],text,_FLAGS))):
        before, rest = text[:cue.start()], text[cue.end():]
        old = list(re.finditer(GRAMMAR["address"],before,_FLAGS))
        if not old or _has("additive",rest) or _has("incompatible",before):
            continue
        names = list(re.finditer(GRAMMAR["address"],rest,_FLAGS))
        slots = list(_slots(rest))
        if not (names or slots) and not _has("turn",cue[0]):
            if re.search(SPOKEN["direction"],rest,_FLAGS):
                # A withdrawn numeric address is not evidence of direction.
                return rest.lstrip(" ,;。!?:—–")
            amended = _has("amendNumbers",rest) or _has("amendSpan",rest)
            if amended and (PAD.search(before) or list(_slots(before))):
                rest = "pins "+re.sub(GRAMMAR["ellipsis"],"",amended[1])+rest[amended.end():]
                slots = list(_slots(rest))
            elif _has("amendDigit",rest):
                raise BoardError("更正后的脚号不明确，请写出完整焊盘号")
        if not (names or slots):
            continue
        start = min([m.start() for m in names]+[m.start() for m,_ in slots])
        end = max([m.end() for m in names]+[m.end() for m,_ in slots])
        if (_has("turn",cue[0]) and not (_has("immediate",rest) or _has("replacement",rest[:end+24]))):
            continue
        if _has("uncertain",rest):
            raise BoardError("更正后的焊盘仍不确定，请写出完整位号和脚号")
        owners = {m[0].split(".")[0].lower() for m in old}
        if len(old)==2 and restated_pair(before,rest):
            return before+", "+rest
        if not names and len(owners)!=1:
            raise BoardError("更正后的脚号缺少唯一位号，请写出完整焊盘号")
        same = _has("inheritedNumber",rest)
        if same:
            units = list(_slots(before))
            if len(old)!=1 or len(names)!=1 or slots or _has("dotList",before) or re.search(
                    SPOKEN["slots"],before,_FLAGS) or (units and (
                    "." in old[0][0] or len(units)!=1 or len(units[0][1])!=1)):
                raise BoardError("同号脚缺少唯一的前置脚号，请写出完整焊盘号")
            num = units[0][1][0] if units else old[0][0].partition(".")[2]
            if not num:
                raise BoardError("同号脚缺少唯一的前置脚号，请写出完整焊盘号")
            canonical(old[0][0].split(".")[0]+"."+num,pool)
            return rest[:same.start()]+(same[1] or same[2])+"."+num+rest[same.end():]
        simple = _has("request",rest[:start]) and _has("ordinalTail",rest[end:])
        if len(old)>1 and not _has("exclusive",text[cue.start():]) and len(names)<2:
            if not names:
                raise BoardError("多个焊盘不能确定要改哪一个，请列出完整焊盘号")
            continue  # Leave an adjacent single-end edit to the subject parser.
        if simple and len(old)==1:
            units = list(_slots(before))
            if len(units)<=1:
                lo, hi = old[0].span()
                if units:
                    lo = min(lo, units[0][0].start())
                    hi = max(hi, units[0][0].end())
                replacement = ("" if names else old[0][0].split(".")[0]+" ") + rest[start:end]
                return before[:lo]+replacement+before[hi:]
        # A stand-alone replacement question supersedes the old predicate.
        # Keep a leading drawing qualifier separated from that predicate.
        prefix = re.split(r"[,;。!?]",before)
        lead = prefix[0]+", " if len(prefix)>1 and not _has("address",prefix[0]) and not list(_slots(prefix[0])) else ""
        if not names:
            rest = re.sub(GRAMMAR["inheritedOwner"]," ",rest,flags=_FLAGS)
        return lead + ("" if names else old[0][0].split(".")[0]+", ") + rest.lstrip(" ,;。!?:—–")
    return text


def normalize(words, *, validate=True, comparison=False):
    from .change_scope import REWRITES
    # The exact same range and ellipsis notation is valid in a revision
    # request, in plan coverage, and as a stand-alone pad lookup.
    for i,(pattern, template) in enumerate(REWRITES):
        if not i and not comparison and re.search(PAD_PAIR,words,_FLAGS):
            continue  # A fully written two-tip pair may use a dash or 至.
        words = re.sub(pattern,re.sub(r"\$([0-9]+)",r"\\g<\1>",template),words,flags=_FLAGS)
    def counted(m):
        count = "2" if m[2]=="两" else _number(m[2])
        if validate and count!=str(len(re.findall(GRAMMAR["digit"],m[1],_FLAGS))):
            raise BoardError("指定脚数与所列脚号不一致")
        return m[1]
    words = re.sub(GRAMMAR["listedCount"],counted,words,flags=_FLAGS)
    words = re.sub(GRAMMAR["listTail"],r"\1",words,flags=_FLAGS)
    words = re.sub(GRAMMAR["measure"],r"\1· ",words,flags=_FLAGS)
    words = re.sub(GRAMMAR["dotList"],lambda m:m[1]+" pins "+re.sub(GRAMMAR["ellipsis"],"",m[2]),
                   words,flags=_FLAGS)
    words = re.sub(GRAMMAR["markList"],"pins ",words,flags=_FLAGS)
    words = re.sub(GRAMMAR["hyphen"], r"\1 ", words, flags=_FLAGS)
    words = re.sub(GRAMMAR["hyphenOwner"], r"\1 ", words, flags=_FLAGS)
    words = re.sub(GRAMMAR["hash"], "pin ", words, flags=_FLAGS)
    words = re.sub(GRAMMAR["same"], r"same-numbered \1 ", words, flags=_FLAGS)
    if validate and _has("invalid", words):
        raise BoardError("脚号格式有误，请核对位号和脚号")
    if validate and (_has("crossRange",words) or _has("unboundChoice",words)):
        raise BoardError("脚号范围或备选焊盘不明确，请逐个写出位号和脚号")
    return words


def standalone(words):
    """Require the entire expression to be one owner and one list or interval."""
    from .change_scope import RULES
    head = _has("directOwner",words)
    if head:
        part = words[head.end():]
        return bool(re.fullmatch(GRAMMAR["slots"],part,_FLAGS) or RULES["span"].fullmatch(part))
    for pattern in (GRAMMAR["slots"],RULES["span"].pattern):
        m = re.match(pattern,words,_FLAGS)
        if m and _has("directEnd",words[m.end():]):
            return True
    return False


def for_signals(words, numbered):
    """Keep the net parser from reading a numbered operand as a second net."""
    owners = {pin.split(".")[0].lower() for _, pin in numbered}
    if owners:
        for rule in ("inOrder","directAdjective"):
            words = re.sub(GRAMMAR[rule],lambda m: m[1]+"·"*(len(m[0])-len(m[1]))
                           if m[1].lower() in owners and not m[0][len(m[1]):].isupper() else m[0],
                           words,flags=_FLAGS)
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
        if _has("numberedEntry",m[0]) and not (_has("entryOwner",words[:m.start()]) or
                                                _has("entryAfter",words[m.end():])):
            continue
        if _has("invalidNext", words[m.end():]):
            raise BoardError("脚号格式有误，请核对位号和脚号")
        values = [_number(n) for n in re.findall(GRAMMAR["digit"], m[0], _FLAGS)]
        count = _has("orderCount",words[:m.start()]) if _has("countable",m[0]) else None
        if _has("numberedEntry",m[0]):
            count = count or _has("entryCount",words[:m.start()])
        if count and _number(count[1]) != str(len(values)) and not _has("range",words[m.end():]):
            raise BoardError("指定脚数与所列脚号不一致")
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
        if len(nums)>1 and _has("entryOwner",before) and _has("entryAfter",after):
            raise BoardError(ambiguous)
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
