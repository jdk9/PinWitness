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
                    "先别问", "暂不看", "暂时不看", "暂不考虑", "先不要看", "不用管", "先不用管", "别给我看", "别看", "不查", "不要查",
                    "别查", "不必查", "先略过", "先排除", "don't show", "do not show", "not interested in",
                    "刚才报成", "刚才误说", "刚才误写", "刚刚说成", "刚才说成", "刚刚报成")
OMIT_ID = (r"(?:(?<![a-z])(?:not|except|excluding|instead of|rather than) +(?:step +)?|"
           r"(?:不要查|不查|(?<!是)不是问|别查|不包括|除去|不含|不要看|(?<!是)不是|而非|排除掉) *)"
           r"(?:[a-z]+[0-9]+\.[a-z0-9]+|[pw] *#? *[0-9]+)(?![a-z0-9_]|\.[a-z0-9])")
PAD = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]+[0-9]+\.[A-Za-z0-9]+)(?![A-Za-z0-9_])")
PAD_LIST = PAD.pattern + r"(?:(?: *(?:[、,和与/&+]|以及) *| +and +)" + PAD.pattern + r")+"
PAD_PAIR = PAD.pattern + r"(?: *(?:对|到|至|↔|→|<>|—) *| +(?:to|versus|vs\.?|against) +)" + PAD.pattern
PAIR_SEPARATOR = r" *(?:[,、]|和|与|以及|及|and|&) *(?:(?:以及|and) +)?"
VALUE = {"closed": "通", "open": "断"}
STATUS = {"no-log": "未提供记录", "pending": "待测，未填写", "skip": "已跳过，仍待测",
          "match": "填报与预期一致", "mismatch": "填报与预期不符"}
LIMIT = "仅限断电、未装元件、无外接线的独立裸板。通断预期来自设计，填报来自所给记录。"


# Parse only explicit designators. Resolve aliases via the actual pad table and keep
# the original key even when the user capitalises the designator differently.
NUMBERS = dict(zip(("零","一","二","三","四","五","六","七","八","九","十",
                    "zero","one","two","three","four","five","six","seven","eight","nine","ten",
                    "eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen","twenty"),
                   [str(n) for n in range(11)] + [str(n) for n in range(21)]))
ORDINALS = ("first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|"
            "fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth")
NUMBERS.update({w: str(i) for i,w in enumerate(ORDINALS.split("|"), 1)})
for _i in range(11, 100):
    _digits = "零一二三四五六七八九"
    _tens, _ones = divmod(_i,10)
    NUMBERS[(_digits[_tens] if _tens>1 else "")+"十"+(_digits[_ones] if _ones else "")] = str(_i)
_REF = r"(?<![a-z0-9_.])([a-z]+[0-9]+)(?![0-9])"
_NUMBER = (r"([0-9]+|[二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九零]|"
           r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
           r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty)")
_EN_PIN = r"(?:pin|terminal|contact|pad|position|hole|slot)"
_CONTACT = r"(?:针脚|管脚|引脚|焊盘|接点|触点|端子|孔位|脚位|脚|针|孔)"
_ZH_PIN = r"(?:号(?:" + _CONTACT + r"|位)?|" + _CONTACT + r")"
_JOIN = r"(?: *(?:[、和及与跟到至对&↔→]|以及|->|<>) *| +(?:and|to|versus|against|with|vs\.?) +)"
_NUM_END = r"(?![a-z0-9_一二三四五六七八九十]|\.[0-9]| *(?:[次步个组对条伏欧秒米轮项]|[vamw](?![a-z])))"
_BARE_NUM = r"第? *" + _NUMBER + _NUM_END + r"(?: *" + _ZH_PIN + r")?"
_EN_OWNER = r"\s+(?:of|at|on|for)\s+"
_NEXT_NUM = (r"(?:" + _JOIN + r"| *[,/] *)(?:" + _EN_PIN + r" +)?#? *([0-9]+)" + _NUM_END +
             r"(?!" + _EN_OWNER + r"[a-z]+[0-9])")
_EN_NEXT = (r"\s*(?:,|and|&|/|to|versus|against|with|vs\.?)\s*(?:" + _EN_PIN +
            r"\s*)?#?\s*" + _NUMBER + r"(?![a-z0-9_])")
# Reverse English forms put the numeral first. The web UI imports these.
FORMS = (
    (_REF + r"\s*[#:]\s*" + _NUMBER + r"(?![a-z0-9_])", False),
    (_REF + r"(?: *[.#:] *| +)([0-9]+)" + _NEXT_NUM + r"(?:" + _NEXT_NUM + r")?", False),
    (_REF + r" *的 *" + _BARE_NUM + (r"(?:" + _JOIN + _BARE_NUM + r")?") * 2, False),
    (_REF + r"\s*的?\s*" + _CONTACT + r"\s*" + _NUMBER +
     r"(?![a-z0-9_])(?:\s*[、,和及与/]\s*" + _CONTACT + r"?\s*" +
     _NUMBER + r"(?![a-z0-9_]))?", False),
    (_REF + r"\s*的?\s*第?\s*" + _NUMBER + r"\s*(?:(?:" + _ZH_PIN +
     r")?\s*(?:[、,和及与/]|搭|对|跟|到|连到|连着|接到|碰|配|比|接|至)\s*第?\s*" +
     _NUMBER + r"\s*(?:两[个只]?)?\s*)?" + _ZH_PIN, False),
    (_REF + r"(?:'s)?\s+" + _EN_PIN + r"s?\s*#?\s*" + _NUMBER + r"(?![a-z0-9_])" +
     (r"(?:" + _EN_NEXT + r"(?!" + _EN_OWNER + r"[a-z]+[0-9]))?") * 2, False),
    (r"(?<![a-z])" + _EN_PIN + r"\s*#?\s*" + _NUMBER + _EN_OWNER + _REF + r"(?![a-z0-9_])", True),
    (_REF + r"(?:'s)?\s+" + _NUMBER + r"(?:st|nd|rd|th)\s+" + _EN_PIN + r"(?![a-z])", False),
    (r"(?<![a-z])(?<![0-9] )(?<![0-9]'s )" + _EN_PIN + r"s?\s*#?\s*" + _NUMBER +
     _EN_NEXT + r"(?:" + _EN_NEXT + r")?" + _EN_OWNER + _REF + r"(?![a-z0-9_])", True),
    (_REF + r"(?:'s)?\s+(" + ORDINALS + r")(?:\s+and\s+(" + ORDINALS +
     r"))?\s+" + _EN_PIN + r"s?(?![a-z])", False),
    (r"(?<![a-z])(" + ORDINALS + r")(?:\s+and\s+(" + ORDINALS + r"))?\s+" +
     _EN_PIN + r"s?\s+(?:of|at|on|for)\s+" + _REF + r"(?![a-z0-9_])", True),
    (r"(?<![a-z0-9_])" + _NUMBER + r"(?:st|nd|rd|th)\s+" + _EN_PIN +
     r"\s+(?:of|at|on|for)\s+" + _REF + r"(?![a-z0-9_])", True),
)

# All forms capture three connector slots (two optional), then literal net
# names, or the net names first in reverse forms. Do not consume a second
# independent expression as the continuation of a list.
_REF_JOIN = r"(?:" + _JOIN + r"| *[,/] *)"
_REFS = _REF + (r"(?:" + _REF_JOIN + _REF + r"(?![a-z0-9_]|\.[a-z0-9]))?") * 2
_SIGNAL = (r"(?![0-9]+/[0-9])(?=[a-z0-9_+#/-]*[a-z0-9])"
           r"([0-9]+\.[0-9]+v|[a-z0-9_+#/-]{1,64})(?![a-z0-9_+#/-]|\.[a-z0-9])")
_WORD = (r"(?!(?:a|an|and|or|but|any|which|what|whose|this|that|the|on|to|vs|of|for|from|"
         r"with|against|at|other|next|old|new|another|each|every|same|last|pins?|pads?|contacts?|"
         r"positions?|holes?|slots?|i|it|its|they|we|where|there|through|references?|checks?|anchors?|"
         r"terminals?|steps?|checks?|nets?|continuity|readings?|probes?|is|are|was|were|should|"
         r"beep|connect(?:ed)?|continuous|buzz|ring|conduct|shorted|signal|signals|be|have|has)"
         r"(?![a-z0-9_]))" + _SIGNAL)
_LABEL = r"(?: *(?:信号)?(?:脚|端子|焊盘|引脚|针)| +" + _EN_PIN + r"s?(?![a-z0-9_]))"
_ON = r" +(?:on|of|at) +"
_NET = _WORD + _LABEL + "?"
_NEXT_NET = (r"(?:" + _JOIN + r"| *(?:查到|测到|接到|连到|量到|对比) *)(?:the +)?(?![pw][0-9]+(?![a-z0-9_])|[a-z]+[0-9]+(?: *(?:的|上|那边|@|:|'s|[.])| +[a-z0-9_]))" +
             _NET + r"(?!" + _ON + r"[a-z]+[0-9])")
_MORE = (r"(?:" + _NEXT_NET + r")?") * 2
_BEFORE = (r"(?:(?: *[、&和与] *| +(?:and|versus|vs\.?) +)(?:the +)?" + _NET + r")?") * 2
_ON_REFS = _ON + _REFS + r"(?![a-z0-9_]|\.[a-z0-9]| *(?:'s|@|的|上|:)|" + _ON + r"[a-z]+[0-9])"
_START = (r"(?:(?<!on )(?<!of )(?<!at )" + _REF + _REF_JOIN + r")?") * 2 + _REF
# "bare" and "on" can also be ordinary prose. Only the board can confirm
# a plain word in these positions. Explicit labels and possessives are strict.
SIGNAL_FORMS = (
    (_START + r" *(?:的|上的?|那边的|@|:) *(地线|地网|接地)", "named"),
    (_START + r" *(?:的|上的?|那边的|'s +(?:the +)?|@|:) *(?!" + _EN_PIN + r"s? +)" +
     _SIGNAL + _LABEL + "?" + _MORE, "named"),
    (_START + r" *" + _WORD + _LABEL + _MORE, "named"),
    (r"(?<![a-z0-9_+#/.-])(?<!'s )" + _NET + _BEFORE + _ON_REFS, "on"),
    (_START + r" +" + _WORD + r"(?! +(?:on|of|at) +[a-z]+[0-9])" + _MORE, "bare"),
    # Resolve explicit same-signal references last, with one earlier name only.
    (_REF + r" *(?:的|上的?) *同名(?:信号|网|引脚|脚|焊盘)?", "same"),
    (r"(?<![a-z0-9_])the +(?:same(?: +(?:signal|net|pin|pad|one))?|one)" +
     _ON + _REF + r"(?![a-z0-9_]|\.[a-z0-9])", "same"),
)


# Net names can move to another contact during a revision. Never look up an
# explicitly historical label in the current design or resolve a mixed clause
# against just one side. Keep this grammar identical in the offline desk.
PRIOR = (r"旧|老版|老图|上一版|改版前|原版|原图|基准|改之前|原来|此前|"
         r"(?<![a-z0-9_])(?:old|earlier|prior|previous|original|baseline|former|"
         r"before(?! +(?:i|we|testing|measuring|probing)\b))(?![a-z0-9_])")
PRESENT = (r"新图|新版|新旧|旧新|本版|这版|现在|当前|改版后|"
           r"(?<![a-z0-9_])(?:new|current|latest|revised|now)(?![a-z0-9_])")
_TAG = r"([a-z][0-9]*|[0-9]+[a-z]?|[a-z0-9]+(?:-[a-z0-9]+)+)"
REVISION = (r"(?<![a-z0-9_-])(?:rev(?:[.:_-] *| +)([a-z0-9-]+)|(?:(?:revision|version)(?: +| *[-:] *)|版本 *[-:]? *)" + _TAG +
            r"(?![a-z0-9_-])|([a-z0-9]+(?:-[a-z0-9]+)*) *(?:两|两[个张])?版|([a-z]) *图|" + _TAG +
            r" +(?:revision|version)(?![a-z0-9_])|" + _TAG +
            r"(?= *[/和与、&] *[a-z0-9]+ *(?:两|两[个张])?[版图])|([a-z])(?= *, *[a-z] *(?:两|两[个张])?[版图]))")


# Distinguish an indefinite article ("a revision difference") from an
# explicit identifier ("revision A", "the A revision", "A 版").
REV_ARTICLE = r"a +(?:revision|version)(?= +(?:difference|change|comparison|mismatch|update|history|diff|issue|check|review|report|notice)s?\b)"
PIN_ROLE = r"(?:power|supply|ground|signal)"
CONNECTOR = (_REF + r"(?: *(?:(?:那|这)(?:个)?)?(?:连接器|接插件|接口|插座|排针|端子排|插头|排|座子)(?= *(?:上|的|第|引脚|针脚|[0-9]))"
             r"| +(?:connector|header|socket)(?= +" + _EN_PIN + r"s? +))")
_N = r"(?:" + _NUMBER[1:-1] + r"|" + ORDINALS + r")"
_ORD = r"(?:" + ORDINALS + r"|[0-9]+(?:st|nd|rd|th))"
PIN_NOTE = (r" *\( *(?:" + _EN_PIN + r"|" + _CONTACT + r"|第)? *#? *(" + _N +
            r"|[0-9]+(?:st|nd|rd|th)) *(?:" + _ZH_PIN + r"|" + _EN_PIN + r")? *\)")
UNBOUND = _REF + r"(?![a-z0-9_]|\.[a-z0-9])"
STEP_BEFORE = r"(" + intent.CODE + r") *(?:[:=(]|对应|标为|写的是)? *$"
STEP_AFTER = (r"^ *(?:\( *(?=" + intent.CODE + r" *\))|(?:对应(?:的)?|对|标为|写的是|[:=@]|at) *)("
              + intent.CODE + r")")
STEP_NOTE = r"(" + intent.CODE + r") *\( *([^()]{1,120})\)"

# The browser imports this grammar as data. Rewrites are purely syntactic:
# no signal, connector, ordinal range or step is invented by a substitution.
_FLAGS = re.I | re.ASCII
_R = r"(?<![a-z0-9_.])[a-z]+[0-9]+(?![a-z0-9_]|\.[a-z0-9])"
_ENG = _EN_PIN + r"s? *#? *"
_ONE = (r"(?:(" + _ORD + r") +" + _EN_PIN + r"(?![a-z])|" + _ENG + r"(" + _N +
        r")(?![a-z0-9_])|第? *(" + _N + r") *" + _ZH_PIN + r")")
_LINK = r"(?: *(?:[、/和与跟及&]|以及) *| +(?:and|with) +| *, *(?:and +)?)"
_CONNECTORS = r"(?:" + _R + _LINK + r"(?:(?:on|of|at) +)?)+" + _R
_COUNT = r"(两|" + _N + r")"
_EACH = r"(?:每(?:一)?[个座排]|逐[个座排]|各自|分别|各[取看]|(?<![a-z])(?:each|every|all)(?![a-z]))"
_CUE = (r"(?:(?:sorry|oops|actually) *,? *)?(?:make +that|i +meant|i +mean|correction|scratch +that|"
        r"更正(?:一下|为)?|改口|说错了|不对|口误|写错了) *(?:[:,] *)?(?:应该是|应为|应是|是|the +)? *")
_ADDRESS = r"(?:" + intent.CODE + r"|" + PAD.pattern + r"|" + _R + r"(?: *的? *" + _ONE + r")?)"
_MARKER = r"(?:[a-z]+[0-9]+(?:\.[a-z0-9]+)?|" + intent.CODE + r")"
_UNIT = r"(?:" + _ONE + r"|# *" + _N + r")"

SPOKEN_REWRITES = (
    # Normalize units before resolving punctuation or corrections.
    (r"第 *(" + _N + r") *个 *(?=" + _CONTACT + r")", "第$1"),
    (r"第 *(" + _N + r") *位(?![号数])", "第$1号位"),
    (r"(" + _EN_PIN + r"s?) +(?:no\.?|number) *(?=#? *" + _N + r")", "$1 "),
    # Only an adjacent, explicit correction supersedes the previous address.
    (r"(?:不对|说错了|口误|写错了) *, *(?=更正)", ""),
    (_ADDRESS + r" *,? *" + _CUE + r"(?=" + _MARKER + r")", " "),
    (_REF + r"\.[0-9]+ *, *" + _CUE + r"(?=" + _UNIT + r")", "$1 "),
    (_UNIT + r" *, *" + _CUE + r"(?=" + _UNIT + r")", " "),
    (_REF + r" *# *(" + _N + r")(?![a-z0-9_])", "$1 pin $2"),
    (_REF + r" +([0-9]+) *#", "$1.$2"),
    (_REF + r" *[-‐‑–/] *#? *([0-9]+)(?![a-z0-9_]|\.[0-9])", "$1.$2"),
    (_REF + r"(?: *, *| *: *)(?=" + _ENG + _N + r"(?![a-z0-9])|" + _ORD +
     r" +" + _EN_PIN + r"|第? *" + _N + r" *" + _ZH_PIN + r")", "$1 "),
    (_REF + PIN_NOTE, "$1 pin $2"),
    (r"(?<![a-z0-9_])(" + _EN_PIN + r"s?)(?=[0-9])", "$1 "),
    (r"(?<![a-z0-9_])(" + _EN_PIN + r"s?) +# *([0-9]+)", "$1 $2"),
    (r"([0-9]+) +(and|or|versus|vs\.?|against|to) +# *([0-9]+)", "$1 $2 $3"),
    (_REF + r" *(?:端|那边|这边|上)(?:的)? *(?:这个|那个|这根|那根|我说的是|指的是|标的是|标为) *", "$1 的 "),
    (_REF + r" *上(?:的)? *(?=第? *" + _N + r" *(?:[、,和] *第? *" + _N + r" *)?" + _ZH_PIN + r")", "$1 "),
    (r"(?:从 *|按 *|from +)([a-z]) *(?:到|至|→| +to +) *([a-z])(?![a-z0-9_])", "$1 版和 $2 版"),
)

SPOKEN = dict(
    ref=_R, each=_EACH, join=_JOIN,
    doubleOwner=r"(" + _R + r") +" + _ONE + _EN_OWNER + r"(" + _R + r")",
    role=r"(?<![a-z0-9_])(?:transmit|receive|supply|power|ground|return) +" + _EN_PIN + r"s?\b|"
         r"(?:接收|发送|发射|供电|接地)(?:信号)?(?:引脚|脚|端子|焊盘)",
    direction=r"(?<![a-z0-9_@])(?:transmit(?:ter|ting)?|receiv(?:e|er|ing)) +"
              r"(?:signal +)?" + _EN_PIN + r"s?\b|(?:接收|发送|发射|收发)(?:信号)?(?:引脚|脚|端子|焊盘|接点)",
    directionNet=r"^(?=[a-z0-9_+./-]{1,40}$)(?:[a-z0-9_+./-]*[_+./-])?(?:rx|tx)d?[0-9]*(?:$|[_+./-])",
    directionOwner=r"^ *(?:of |at |on |在|位于) *(" + _R + r")",
    there=r"(?<![a-z0-9_+#/.-])"+_WORD+r" +"+_EN_PIN+r" +(?:there|on +(?:that|this) +(?:header|connector|socket))\b",
    visit=r"how +many +times|how +often|number +of +(?:visits|touches)|几次|多少次|几回|几笔",
    focus=_WORD + _LABEL + _ON + r"(" + _R + r")",
    descriptor=r"^(?:bus|signal|differential|data|power|sync|clock)$",
    peer=r"(?:\b(?:where|(?:what|which) +" + _EN_PIN + r"s?) +(?:on|at|of) +(" + _R + r")|"
         r"(" + _R + r") *(?:上|的|上的|那边的)? *哪(?:只|个|一|一只|一个|根|一根|几只|几个|些|一号)?" + _CONTACT + r")",
    sameNet=r"(?:同(?:一)?网|同名|导通|应通|该通|该响|\b(?:continuity|continuous|same +(?:signal|net)|"
            r"should +(?:beep|ring|conduct|buzz))\b)",
    negative=r"(?:不|没|非|无)(?:应|应该|会|该|是|要|有)?(?:导通|通|响|同网|同名)|"
             r"\b(?:no|not|never|without|shouldn't|doesn't|isn't|won't|can't)\b[^,]{0,30}"
             r"\b(?:same|continuity|continuous|beep|ring|conduct|buzz)\b",
    distribute=r"(?:各(?:自|该|应|要)|分别|逐个|依次|\b(?:each|respective|respectively)\b)",
    unfinished=PAD.pattern + r"(?: *(?:到|至|↔|→|->) *| +(?:to|against|versus|vs\.?) *)"
               r"(?:(?:a|an|the|another|other|unknown|missing|unspecified|invalid|unnamed|same) +)*(?:" + _EN_PIN +
               r"\b|未说明|哪只脚|哪根针|未知|[., ]*$)",
    keyNote=r"^ *\( *" + PAD.pattern + r" *\)",
    netNote=r"^ *\( *(?:(net|signal|网名|网络|信号) *[:=]? *)?([a-z0-9_+#/-]+) *\)",
    noteHint=r"[(行接连]|网名|网络|信号|\b(?:lines?|connected|tied|net|signal)\b",
    linkedNet=r"^ *(?:\( *)?(?:[=:/@]|接(?:到|入)?|连(?:接)?(?:到|至)?|(?:is +)?(?:connected +to|tied +to|on) +|"
              r"(?:网名|网络|信号) *(?:为|是|[:=])?|(?:net|signal) +) *"
              r"(?:(?:网名|网络|信号|net\b|signal\b) *[:=]? *)?" + _SIGNAL + r" *(?=[,)]|$|的?(?:实测|记录|读数))",
    timeLink=r"^ *(?:is +)?(?:on|connected +to|tied +to) +"
             r"(?:now|then|before|after|formerly|previously|originally|currently|earlier|presently) *$",
    padJoin=r"^ *(?:[、,与和及跟对到至接↔→&/]|以及|and|to|against|versus|vs\.?) *$",
    lineNote=r"^ *(?:[(=:] *)?(?:(?:分别|依次)? *(?:对应(?:的)?|映射到|位于|见|在)? *(?:映射|源文件)? *"
             r"(?:行号? *[:=]? *[0-9]+|第? *[0-9]+ *(?:行? *[、,和与及/] *第? *[0-9]+ *)*行)|"
             r"(?:(?:correspond(?:ing)? +to|at|on|from) +)?(?:(?:source|mapping) +)?lines? *#? *[0-9]+"
             r"(?: *(?:,|and|&|/) *(?:line +)?#? *[0-9]+)*(?![a-z0-9_.]))",
    orElse=r"(?:或者?|还是| +or +) *(?:" + _ADDRESS + r"|" + _ONE + r")",
    auditAny=r"(?:哪|有没有|是否|有无|任一|其中|都|\b(?:either|which|whether|any|both)\b)",
    auditState=r"(?:空白|空着|未填|漏填|没填|跳过|漏测|未测|待测|没测|未做|没做|不符|异常|"
               r"\b(?:unanswered|unrecorded|unfilled|untested|unchecked|unmeasured|skipped|pending|"
               r"blank|missing|empty|unfinished|failed|mismatch(?:es|ed)?|left +out|not +(?:done|recorded|tested))\b)",
    bareEnd=PAD.pattern + r"(?: *(?:到|对|至|↔|→|->) *| +(?:to|against|versus|vs\.?) +)"
            r"([a-z_][a-z0-9_+#/-]*)(?![a-z0-9_]|\.[a-z0-9])",
    shared=r"(" + _CONNECTORS + r") *,? *(?:(?:这|那)?(?:[两三四五六2-6])(?:个)?(?:插座|排针|接口|座|排))?"
           r" *,? *(?:各自|各|分别|每个|两边)? *的? *,? *" + _ONE,
    sharedAfter=_ONE + r" +(?:on|at|of|for) +(" + _CONNECTORS + r")",
    more=r"^(?:" + _JOIN + r"| *, *)(?:" + _ONE + r"|#? *[0-9]+" + _NUM_END + r")",
    span=r"(" + _R + r") *(through|thru|to|到|至|~|–|—|-|\.{2,}) *(" + _R + r")",
    slots=r"(" + _R + r"|(?<![a-z0-9_])[a-z]+[0-9]+(?=\.)) *(?:的? *第? *|[.#]|" + _ENG +
          r")(" + _N + r") *(?:" + _ZH_PIN + r")? *(through|thru|to|到|至|~|–|—|-) *"
          r"(?:第|" + _ENG + r")? *(" + _N + r")" + _NUM_END,
    number=r"(?<![a-z0-9_])(?:" + _ENG + r"(" + _N + r")(?![a-z0-9_])(?:" + _LINK +
           r"(?:" + _ENG + r")?(" + _N + r")(?![a-z0-9_]))?|(" + _ORD + r") +" +
           _EN_PIN + r"(?![a-z])|(?:第? *(" + _N + r") *" + _ZH_PIN + r")(?:" + _LINK +
           r"第? *(" + _N + r") *" + _ZH_PIN + r")?)",
    listed=r"(?:一个(?:是|为)|一边是|分别是|分别为|具体(?:说)?是|即|也就是) *(" + _N +
           r") *(?:和|与|、|, *(?:另)?(?:一(?:个|边|头|处)|一个孔)(?:是|为)) *(" + _N + r")" + _NUM_END,
    edge=r"(?:首尾|头尾)(?![部段])|(?:最前和最后|第一(?:个)?(?:脚|孔|针)?[和与、]最后一|first +and +last) *(?:两|两个|个)? *(?:"
         + _ZH_PIN + r"|" + _EN_PIN + r"s?)",
    count=r"(头|前|最后|后|first|last) *" + _COUNT + r" *(?:个)? *(?:" + _CONTACT + r"|" + _EN_PIN + r"s\b)",
    reverse=r"(?:倒数第? *(" + _N + r") *(?:个)? *" + _CONTACT + r"|(" + _ORD +
            r")[- ](?:to[- ])?last +" + _EN_PIN + r"\b)",
    last=r"(?:最后一(?:个)?|末|尾|last +)(?:" + _CONTACT + r"|" + _EN_PIN + r"\b)",
    whole=r"(?:整个?(?:座子|插座|连接器|排针|插头)|整排(?:的)?(?:引脚|脚|针|焊盘)|"
          r"(?:每一?|所有|全部)(?:个|根|只)?(?:的)?" + _CONTACT + r"|"
          r"(?<![a-z])(?:all +(?:the +)?|every +|each +(?:of +the +)?|the +(?=" + _N + r" +" + _EN_PIN +
          r"s? +(?:assignments|mappings|definitions)))" + r"(?:(" + _N + r") +)?" + _EN_PIN +
          r"s?\b|(?:whole|entire) +(?:header|connector|socket))",
    same=r"(?:同号|相同编号|同一编号|同一个号|同样号)(?:的)?(?:" + _CONTACT + r")?",
    mate=r"(?:the +|its +|their +)?(?:same(?:[- ]number(?:ed)?)? +(?:" + _EN_PIN +
         r"s?|mates?|counterparts?)|matching +(?:numbers?|mates?|counterparts?)) +(?:of|on|at|for) +(" + _R + r")",
    family=r"(?:each|every|all) +([a-z]+) +(?:headers?|connectors?|sockets?)\b",
    reference=r"双参[照考]|[参对][照考](?:脚|点|端|针|焊盘)|(?:两个?|两组|新旧|旧新)(?:个)?参[照考]|"
              r"哪两个?(?:位置|孔位|脚位|脚|孔|针|焊盘)(?:去)?(?:比|对照|测)|"
              r"(?:本版|新版|当前|基准版?|旧版|原版|新|旧)(?:的)?参[照考]|"
              r"(?<![a-z])(?:anchors?|references|(?:prior|old|new|current|baseline|previous|dual|two|both)[- ]references?|"
              r"reference +(?:checks?|steps?|pins?|pairs?|points?|contacts?|tests?))(?![a-z])",
    current=r"(?<!旧)(?:本版|新版|当前|新)(?:的)?参[照考]|(?:new|current|revised)[- ](?:reference|anchor)",
    previous=r"(?<!新)(?:基准版?|旧版|原版|旧)(?:的)?参[照考]|(?:prior|old|previous|baseline)[- ](?:reference|anchor)",
    dual=r"新旧|旧新|双参[照考]|(?:两个?|两组)参[照考]|(?:both|two|dual)[- ]|"
         r"(?:本版|新版|当前|基准版?|旧版|原版|新|旧)[和与及、](?:本版|新版|当前|基准版?|旧版|原版|新|旧)|"
         r"(?:current|new|revised|old|previous|prior|baseline) +and +(?:current|new|revised|old|previous|prior|baseline)",
    fan=r"(?:分别|依次|逐一|各自)(?:跟|和|与|对|碰|接|比|测|搭|查|量)|"
        r"(?<![a-z])(?:(?:to|with|against|versus) +each|each +of|in +turn|separately|one +at +a +time)(?![a-z])",
)
SPOKEN["sameBefore"] = (r"(" + _R + r") *,? *(?:上|的|上的)? *(?:" + SPOKEN["same"] +
                        r"|(?:the +)?same(?:[- ]numbered)? +" + _EN_PIN + r"s?\b)")

# These relations have scoped operands. Resolving them before simpler forms
# prevents a verb after a connector from being mistaken for a signal name.
RELATIONS = (
    (r"(?<![a-z0-9_+#/.-])" + _WORD + r" +(?:(?:continuity|test|signal) +)?"
     r"(?:run|path|track|leg|route|trace|line|net|link|span|connection|continuity) +"
     r"(?:between|from|on|across) +" + UNBOUND + _JOIN + UNBOUND, "route"),
    (r"(?<![a-z0-9_+#/.-])(?!(?:going|moving|starting|go|went|range|ranging|counting|spanning) +from +)" +
     _WORD + r" +from +" + UNBOUND +
     r" +(?:(?:across|over|through) +)?to +" + UNBOUND, "route"),
    (UNBOUND + r" *(?:往|向|到|至|和|与|跟) *" + UNBOUND +
     r" *(?:查|测|量|找|核对|比对|测量|检查|验证)(?:一下|一条)? *" + _WORD, "shared"),
    (UNBOUND + _JOIN + UNBOUND + r" *(?:间|之间|的)? *(?:这段|那段|这条|那条)? *"
     r"(地线|地网|接地|[a-z0-9_+#/-]+(?= *(?:这条|这段|的)?(?:线|网|信号|路径|通路)))", "shared"),
    (_REF + r" *(?:的|上的?|@|:) *" + _SIGNAL +
     r" *(?:现在|当前|这次|新版|改版后) *(?:是|在|用|放在|占用|占|接替|取代|换到|改到|对应|顶替|换成|移到|挪到)"
     r"(?:了|着|用)?(?:的是|的|到)? *(?:旧版|原来|旧图|之前|此前|上一版|改版前|原版)(?:的)? *" + _SIGNAL, "replace"),
    (_REF + r"(?:'s +| *@ *)" + _SIGNAL +
     r" +(?:is +|has +|does +)?(?:now|currently) +(?:occup(?:y|ies)|us(?:e|es)|tak(?:e|es)|replac(?:e|es)|"
     r"sit(?:s)? +on|on|at|in|mapped +to|assigned +to) +(?:the +)?(?:old|previous|former|original) +" +
     _SIGNAL, "replace"),
    (_REF + _JOIN + _REF + r" +(?:form|make +up|define|carry|provide|share|used +in|listed +in) +"
     r"(?:(?:the|an?|our|intended|chosen|planned|same|end-to-end|continuity|connection|probe|test|signal) +){0,7}"
     r"(?:tests?|checks?|pairs?|paths?|connections?|links?|routes?|continuity) +(?:for|on|along) +(?:the +)?" +
     _WORD, "shared"),
)


def scope_for(words, prior, current):
    def labels(name):
        name = (name or "").lower()
        return {name, name.rsplit("-",1)[-1]}
    old, new = labels((prior or {}).get("name")), labels(current)
    tags = {"".join(m.groups("")).lower() for m in re.finditer(REVISION, words, re.I | re.ASCII)
            if not re.match(REV_ARTICLE, words[m.start():], re.ASCII)}
    if tags - old - new:
        raise BoardError("指定版本与所给图纸不符，请核对基准版和当前版")
    return tuple(bool(tags & names or re.search(pattern, words, re.I | re.ASCII))
                 for names, pattern in ((old, PRIOR), (new, PRESENT)))


def _same_contacts(words, pool, numbered, mates):
    """Same number uses the numeric suffix, not the net assignment at either end."""
    hits = []
    for pattern in ("mate", "sameBefore"):
        for m in re.finditer(SPOKEN[pattern], words, _FLAGS):
            earlier = list(dict.fromkeys(pin for pos, pin in numbered if pos < m.start()))
            if not earlier and pattern == "mate" and re.search(r"same +pin ", m[0], _FLAGS):
                continue  # a preceding explicit net is handled in SIGNAL_FORMS
            if (len({p.split(".")[0].lower() for p in earlier}) != 1 or
                    len(earlier)>1 and not re.search(SPOKEN["each"] + r"|mates|counterparts|同号各", words, _FLAGS)):
                raise BoardError("同号脚缺少唯一的前置脚号，请写明两端的位号和脚号")
            for pin in earlier:
                other = canonical(m[1] + "." + pin.split(".")[1], pool)
                if other == pin:
                    raise BoardError("同号脚指向同一焊盘，请写出两个不同的焊盘")
                if mates is not None:
                    mates.append((pin, other))
                hits.append((m.start(), other))
            words = words[:m.start()] + " " * len(m[0]) + words[m.end():]
    return words, hits


def _peer(words):
    if re.search(SPOKEN["sameNet"], words, _FLAGS):
        m = re.search(SPOKEN["peer"], words, _FLAGS)
        if m:
            return (m[1] or m[2]).lower()


class DirectionRequest(BoardError):
    """A protocol role alone does not identify a net, a physical pin or a step."""


DIRECTION_CANDIDATE = r"^([a-z0-9_+./-]*[_+./-]|)(rx|tx)(d?[0-9]*)$"
DIRECTION_LIMIT = ("以下仅列两条候选网名对应的图纸脚位，按脚号对照两版。"
                   "网名不能证明实物收发方向，不据此分配表笔或判定读数。")


def paired_labels(question, pool, prior, current):
    """List one complete pair as design evidence. Never bind a single role.

    This is only available in the two-drawing view when the requested
    connector, starting revision and two complementary labels are unique.
    A second port or even a duplicate pad makes the choice ambiguous.
    """
    from . import signal_groups
    words = references(question)
    group = re.search(signal_groups.DIRECTION,words,_FLAGS)
    if (not prior or not group or re.search(intent.CODE,words,_FLAGS)
            or re.search(PAD,words) or len(re.findall(signal_groups.DIRECTION,words,_FLAGS))!=1):
        return []
    refs = {r.lower() for r in re.findall(_R,words,_FLAGS)}
    if len(refs)!=1:
        return []
    markers = signal_groups._markers(words,prior,current,(PRIOR,PRESENT,REVISION,REV_ARTICLE))
    # The reference frame must be explicit. A second drawing is allowed
    # after the group only as a lookup of the same contacts.
    if not markers:
        return []
    if len({side for _,_,side in markers})>1:
        if (markers[0][0] >= group.start() or not signal_groups.TRACE.search(words)
                or any(side!=markers[0][2] and i<group.end() for i,_,side in markers)):
            return []
    table = prior["pins"] if markers[0][2] else pool
    contacts = [(key,pad["net"] or "") for key,pad in table.items()
                if key.split(".")[0].lower() in refs]
    matches = [(key,re.fullmatch(DIRECTION_CANDIDATE,name,_FLAGS)) for key,name in contacts
               if re.match(SPOKEN["directionNet"],name,_FLAGS)]
    if len(matches)!=2 or not all(m for _,m in matches):
        return []
    if (len({key.split(".")[0] for key,m in matches})!=1
            or {m[2].lower() for _,m in matches}!={"rx","tx"}
            or len({(m[1].lower(),m[3].lower()) for _,m in matches})!=1):
        return []
    return sorted(key for key,_ in matches)


def _direction_hint(words, pool, old):
    """Offer literal net lookups, without assigning a role, step or reading."""
    from .signal_groups import DIRECTION, LOCATE, TOKEN
    direction = re.search(SPOKEN["direction"], words, _FLAGS)
    if not direction and LOCATE.search(words):
        direction = re.search(DIRECTION, words, _FLAGS)
        if direction:
            labels = {(p["net"] or "").lower() for p in pool.values()}
            if len({t[0].lower() for t in TOKEN.finditer(words)} & labels)>=2:
                return  # An explicit pair of net names needs no inferred direction.
    if not direction:
        return
    refs = {r.lower() for r in re.findall(_R,words,_FLAGS) if not STEP_WORD.fullmatch(r)}
    if not refs and STEP_WORD.search(words):
        return
    prefix = {r.lower() for r in re.findall(_R,words[:direction.start()],_FLAGS)} & refs
    owner = re.match(SPOKEN["directionOwner"],words[direction.end():],_FLAGS)
    if owner and owner[1].lower() in refs:
        prefix.add(owner[1].lower())
    target = prefix or refs
    parts = {k.split(".")[0] for k in pool if k.split(".")[0].lower() in target}
    message = "方向描述不能确定真实收发端或唯一焊盘。"
    options = []
    if len(parts)==len(target)==1 and not old and len(re.findall(SPOKEN["direction"],words,_FLAGS))==1:
        ref = parts.pop()
        names = sorted({p["net"] for k,p in pool.items() if k.split(".")[0]==ref
                        and re.match(SPOKEN["directionNet"],p["net"] or "",_FLAGS)})
        if names:
            message += f"当前图纸中 {ref} 的相关网名有 " + "、".join(names[:4]) + ("等。" if len(names)>4 else "。")
            for label in names[:4]:
                keys = [k for k,p in pool.items() if k.split(".")[0]==ref
                        and (p["net"] or "").lower()==label.lower()]
                if len(keys)==1 and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*\.[a-zA-Z0-9_]+",keys[0]):
                    options.append((label,keys[0]))
    error = DirectionRequest(message + "请注明版本、插座位号和完整网名或脚号。")
    error.options = options
    raise error


def _peers(words, pool, prior, current, hits, mates):
    """A request for continuity to a named connector needs a unique far end
    on that exact net. The plan must still contain every requested pair."""
    target = _peer(words)
    if not target or not hits:
        return []
    keys = list(dict.fromkeys(pin for _,pin in hits))
    refs = {p.split(".")[0].lower() for p in keys}
    if target in refs and len(refs)>1:
        return []  # Both ends are already explicit.
    if re.search(SPOKEN["negative"],words,_FLAGS):
        raise BoardError("不能从不导通的条件推定唯一焊盘，请明确写出两个脚号")
    if (len(refs)!=1 or target in refs or
            len(keys)>1 and not re.search(SPOKEN["distribute"], words, _FLAGS)):
        raise BoardError("同网脚的起点或目标不明确，请写出完整焊盘号")
    old, new = scope_for(words, prior, current)
    tables = ([(prior or {}).get("pins",{})] if old else []) + ([pool] if new or not old else [])
    out = []
    for pin in keys:
        found = set()
        for pads in tables:
            net = (pads.get(pin) or {}).get("net")
            other = [k for k,p in pads.items() if k.split(".")[0].lower()==target and net and p["net"]==net]
            if len(other)!=1:
                raise BoardError("不能按网名确定唯一的另一端，请核对目标位号和脚号")
            found.update(other)
        if len(found)!=1:
            raise BoardError("两版的同网焊盘不一致，请明确指定位号和脚号")
        peer = found.pop()
        out.append((len(words), peer))
        if mates is not None:
            mates.append((pin,peer))
    return out


def signals(words, pool, *, prior=None, current=None, numbered=()):
    """Return positions and keys only when exactly one pad carries that net on that connector."""
    from . import pin_groups
    old, new = scope_for(words, prior, current)
    if numbered and re.search(pin_groups.GRAMMAR["middle"], words, _FLAGS):
        raise BoardError("中间焊盘与明确脚号不能混用，请逐个写出位号和脚号")
    if not numbered:
        _direction_hint(words,pool,old)

    def number(n):
        return n.lower() in NUMBERS or re.fullmatch(r"[0-9]+(?:st|nd|rd|th)?", n, re.I)

    def resolve(ref, net, weak, old=old, new=new):
        def bound(pads, complete=True):
            target = net.lower()
            if complete and target in ("地线", "接地", "地网", "ground"):
                # Same conservative alias as the isolation lookup. The net
                # must be unique across this revision AND on this connector.
                names = {p["net"] for p in pads.values() if p["net"]}
                if pair_keys(dict(counts=names, excluded=[])).get("ground") == "GND":
                    target = "gnd"
            return [key for key,p in pads.items()
                    if key.rsplit(".",1)[0].lower()==ref.lower()
                    and (p["net"] or "").lower()==target]
        matches = bound(pool)
        previous = bound((prior or {}).get("pins", {}),not (prior or {}).get("refs")) if old else []
        if weak and not matches and not previous and re.fullmatch(r"[A-Za-z]+", net) and not net.isupper():
            return None
        if old:
            if new and previous != matches:
                raise BoardError(f"{ref} 的 {net} 在两版中不能确定同一个脚，请指定脚号")
            matches = previous
        if len(matches)!=1:
            revision = "基准" if old else "当前"
            raise BoardError(f"{ref} 不能按{revision}网名 {net} 确定唯一焊盘，请改用明确脚号")
        return matches[0]

    if not numbered:
        from .signal_groups import resolve_group
        group = resolve_group(words, pool, prior, current, resolve=resolve,
                              patterns=(PRIOR,PRESENT,REVISION,REV_ARTICLE), step=STEP_WORD)
        if group is not None:
            yield from group
            return
    named = []
    for m in re.finditer(SPOKEN["there"],words,_FLAGS):
        owners = {r.lower() for r in re.findall(_R,words[:m.start()],_FLAGS) if not STEP_WORD.fullmatch(r)}
        if len(owners)!=1:
            raise BoardError("代词不能确定唯一的位号，请直接指定焊盘号")
        yield m.start(), resolve(owners.pop(),m[1],False)
        words = words[:m.start()] + " " * len(m[0]) + words[m.end():]
    for pattern, relation in RELATIONS:
        for match in re.finditer(pattern, words, re.I | re.ASCII):
            ref, second, third = match.groups()
            if relation == "route":
                ref, second, third = second, third, ref
            if relation != "replace" and any(STEP_WORD.fullmatch(r) and
                    not any(k.split(".")[0].lower()==r.lower() for k in pool) for r in (ref,second)):
                continue  # Switching from one step to another does not name a route.
            if relation == "replace":
                yield match.start(), resolve(ref, second, False, False, True)
                yield match.start(), resolve(ref, third, False, True, False)
            else:
                pair = [resolve(r, third, False) for r in (ref,second)]
                tail = words[match.end():]
                # A route may be background for a subsequent one-pad count.
                if re.search(SPOKEN["visit"],tail,_FLAGS):
                    focus = re.search(SPOKEN["focus"],tail,_FLAGS)
                    if focus and focus[1].lower()==third.lower() and focus[2].lower() in (ref.lower(),second.lower()):
                        pair = []  # The explicit pad in the question remains in scope.
                for key in pair:
                    yield match.start(), key
                named.append((match.start(), third.lower()))
            words = words[:match.start()] + " " * len(match[0]) + words[match.end():]
    for pattern, style in SIGNAL_FORMS:
        for m in re.finditer(pattern, words, re.I | re.ASCII):
            if style=="same":
                names = {name for pos,name in named if pos<m.start()}
                if len(names)!=1:
                    raise BoardError("同名脚缺少唯一的前置网名，请写明位号和网名")
                yield m.start(), resolve(m[1], names.pop(), False)
                continue
            groups = m.groups()
            if style=="on":
                groups = groups[-3:] + groups[:-3]
            refs = [r for r in groups[:3] if r]
            refs = [r for r in refs if not STEP_WORD.fullmatch(r) or
                    any(k.split(".")[0].lower()==r.lower() for k in pool)]
            nets = [n for n in groups[3:] if n]
            if (len(nets)==1 and STEP_WORD.fullmatch(nets[0]) and not re.search(
                    r"@|网名|信号|网络|" + _LABEL, m[0], _FLAGS)
                    and not any((p["net"] or "").lower()==nets[0].lower()
                                for table in (pool,(prior or {}).get("pins",{})) for p in table.values())):
                continue  # A step alongside its connector is validated against the plan.
            if len(refs)>1 and len(nets)>1:
                raise BoardError("多个位号和网名不能唯一配对，请逐个写出位号和脚号")
            if len(nets)>1 and len({n.lower() for n in nets})==1:
                raise BoardError("两端指向同一焊盘，请提供两个不同的脚号")
            if all(map(number, nets)) and (len(refs)==1 or all(
                    any(p.split(".")[0].lower()==r.lower() for _,p in numbered) for r in refs)):
                continue  # ordinary numeric lists belong to FORMS
            weak = style=="bare" or (style=="on" and re.match(_SIGNAL + _ON, m[0], re.I | re.ASCII))
            if weak and (re.search(_JOIN + "$", words[:m.start()], re.I) or re.match(_JOIN, words[m.end():], re.I)):
                weak = False
            for ref in refs:
                for net in nets:
                    if number(net):
                        yield m.start(), ref + "." + NUMBERS.get(net.lower(), re.sub(r"(st|nd|rd|th)$", "", net.lower()))
                        continue
                    # A lower-case role may introduce an explicitly numbered pin.
                    # Keep literal names, uppercase nets and missing pins strict.
                    role = (style=="on" and len(refs)==len(nets)==1 and re.fullmatch(PIN_ROLE, net)
                            and any(p[1].split(".")[0].lower()==ref.lower() for p in PAD.finditer(words)))
                    if (len(refs)==len(nets)==1 and re.fullmatch(SPOKEN["descriptor"],net)
                            and re.match(r" +pair\b",words[m.end():],_FLAGS)
                            and len({p for _,p in numbered if p.split(".")[0].lower()==ref.lower()})==2):
                        if any((p["net"] or "").lower()==net for table in
                               (pool,(prior or {}).get("pins",{})) for p in table.values()):
                            raise BoardError("描述同时也是图纸上的网名，请分别指定焊盘号")
                        continue
                    key = resolve(ref, net, weak or role)
                    if key:
                        note = re.match(PIN_NOTE, words[m.end():], re.I | re.ASCII)
                        if note:
                            number_key = _number(note[1])
                            if len(refs)!=1 or len(nets)!=1 or key.lower()!=(ref+"."+number_key).lower():
                                raise BoardError("括注的脚号与网名不能确定同一焊盘，请核对版本和脚号")
                        tail = words[m.end():]
                        key_note = re.match(SPOKEN["keyNote"], _expanded(tail) if "(" in tail else tail, _FLAGS)
                        if key_note and key.lower()!=key_note[1].lower():
                            raise BoardError("括注焊盘与网名不能确定同一脚，请核对版本和脚号")
                        named.append((m.start(), net.lower()))
                        yield m.start(), key


def step_id(text):
    """Normalize an explicit step only. The caller must confirm it exists in the plan."""
    text = unicodedata.normalize("NFKC", text).strip()
    if not STEP_WORD.fullmatch(text):
        raise BoardError("需要当前计划的步骤编号，例如 P012 或 W001")
    compact = text.upper().replace("#", "").replace(" ", "")
    return compact[0] + compact[1:].zfill(3)


def spoken(text):
    text = re.sub(r" +", " ", text)
    for pattern, template in SPOKEN_REWRITES:
        text = re.sub(pattern, re.sub(r"\$([0-9]+)", r"\\g<\1>", template), text, flags=_FLAGS)
    return text.strip()


def references(text, *, keep_exclusions=False):
    """Drop a clause the user explicitly sets aside, retaining case and pin separators."""
    from . import check_selection, subject
    # Collapse spacing before clause matching, including the exclusion pass.
    # Repeated spaces have no meaning inside a row identifier.
    normalized = re.sub(" +", " ", unicodedata.normalize("NFKC", text).replace("’", "'"))
    if check_selection.step_scope(normalized):
        text = check_selection.active_steps(subject.select(check_selection.amend_steps(normalized)))
    else:
        text = subject.select(normalized)
    if keep_exclusions:
        # A trailing instruction on an existing list is an exclusion. A
        # leading "ignore X" still belongs to the discarded context.
        text = re.sub(check_selection.PATTERNS["omitClause"], lambda m:
                      ", 排除 " if check_selection.matches("listed", text[:m.start()]) else m[0],
                      text, flags=_FLAGS)
    clauses = re.split(r"[，。;；,?!？！]+|(?<!rev)(?<!vs)[.](?=\s)", text, flags=re.I | re.ASCII)
    keep = [c for c in clauses if c.strip() and (not c.strip().lower().startswith(DISMISS)
            or check_selection.matches("keepRowExclusion", c.strip()))
            and not re.search(intent.DEFERRED,c.strip().lower())]
    words = ", ".join(keep).strip()
    if keep_exclusions:
        return words
    words = re.sub(OMIT_ID, " ", words, flags=re.I | re.ASCII)
    return spoken(re.sub(CONNECTOR, r"\1", words, flags=_FLAGS))


def steps_in(text, pool, pads, *, limit=None, original=None, prior=None):
    from . import check_selection
    text = check_selection.complete_list(text, list(STEP_WORD.finditer(text)), pads)
    refs = {key.split(".", 1)[0].upper() for key in pool}
    nets = {(table.get(p, {}).get("net") or "").upper() for p in pads
            for table in (pool, (prior or {}).get("pins", {})) if isinstance(table, dict)}
    matches = []
    for match in STEP_WORD.finditer(text):
        token = match[0].upper()
        if token in nets:
            prefix = text[:match.start()]
            if check_selection.matches("netName", prefix):
                continue
            if not check_selection.matches("explicit", prefix):
                raise BoardError(f"{token} 也是该焊盘的网名，请明确写出步骤或使用位号@网名")
        # P1 and W1 can also be component reference designators. A pin expression
        # wins if present, otherwise ask for an unambiguous explicit step.
        if token in refs:
            if any(p.split(".", 1)[0].upper() == token for p in pads):
                continue
            raise BoardError(f"{token} 也是元件位号。请用 --step 指定步骤，或写出完整焊盘号")
        matches.append((match, step_id(token)))
    # Without a plan use the planner's ceilings: one tree edge and at
    # most two witness edges per pad, plus at most 20,000 isolation rows.
    bound = limit if limit is not None else 3 * len(pool) + 20000
    ids = check_selection.expand_ranges(text, matches, bound)
    # references() drops exclusions and corrections. A range must not put
    # an explicitly discarded row back into the result.
    explicit = {ident for _, ident in matches}
    if original and len(ids) > len(explicit):
        raw = unicodedata.normalize("NFKC", original)
        raw = raw[check_selection.replaced_range(raw):]
        for item in STEP_WORD.finditer(raw):
            code = step_id(item[0])
            if code in ids and (code not in explicit or check_selection.matches("omit", raw[:item.start()])):
                raise BoardError("步骤范围内还有被撤回或排除的编号，请逐项列出需要核对的步骤")
    return ids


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
    from . import pad_names, pin_groups
    raw = unicodedata.normalize("NFKC", text).replace("’", "'")
    if re.fullmatch(PAD_LIST,raw,_FLAGS):
        return list(dict.fromkeys(canonical(key,pool) for key in PAD.findall(raw)))
    named = pad_names.expand(raw, pool, board, direct=True)
    if named != raw:
        return named.split("/")
    raw = spoken(raw)
    if PAD.fullmatch(raw):
        return [canonical(raw, pool)]
    if any(re.fullmatch(pattern, raw, re.I | re.ASCII) for pattern, _ in FORMS):
        return mentioned(raw, pool)
    normal = pin_groups.normalize(raw,validate=False)
    if pin_groups.standalone(normal):
        return mentioned(raw,pool)
    if board and any(re.fullmatch(pattern, raw, re.I | re.ASCII) for pattern, _ in SIGNAL_FORMS):
        return mentioned(raw, board, networks=True)
    return []


def _number(raw):
    return NUMBERS.get(raw.lower(), re.sub(r"(st|nd|rd|th)$", "", raw.lower()))


def _numeric_forms(words):
    for pattern, reverse in FORMS:
        for m in re.finditer(pattern, words, _FLAGS):
            groups = list(m.groups())
            ref = groups.pop(-1 if reverse else 0)
            nums = [_number(n) for n in groups if n]
            if len(nums)!=len(set(nums)):
                raise BoardError("两端指向同一焊盘，请提供两个不同的脚号")
            yield m, [ref+"."+n for n in nums]


def _expanded(words):
    """Put single aliases on the same footing as dot addresses for pair and note checks."""
    edits = [(m.start(),-m.end(),keys[0]) for m, keys in _numeric_forms(words) if len(keys)==1]
    out, end = [], 0
    for start, neg_end, key in sorted(edits):
        if start>=end:
            out.extend((words[end:start],key))
            end = -neg_end
    return "".join(out)+words[end:]


def _check_notes(words, pool, prior, current):
    old, new = scope_for(words,prior,current)
    tables = ([(prior or {}).get("pins",{})] if old else []) + ([pool] if new or not old else [])
    group = []
    for m in PAD.finditer(_expanded(words)):
        tail = m.string[m.end():]
        if group and not re.match(SPOKEN["padJoin"], m.string[group[-1].end():m.start()], _FLAGS):
            group.clear()
        group.append(m)
        lines = re.match(SPOKEN["lineNote"], tail, _FLAGS)
        link = re.match(SPOKEN["linkedNet"], tail, _FLAGS)
        if link and not link[1].isupper() and re.fullmatch(SPOKEN["timeLink"], link[0], _FLAGS):
            link = None  # "Which net is ... on now?" is not a claimed net named NOW.
        if link:
            lines = re.match(SPOKEN["lineNote"], tail[link.end():].lstrip(", "), _FLAGS)
        elif lines:
            link = re.match(SPOKEN["linkedNet"], tail[lines.end():].lstrip(", "), _FLAGS)
        if lines:
            numbers = re.findall(r"[0-9]+", lines[0])
            pins = group if len(numbers) > 1 else [m]
            if len(numbers) != len(pins):
                raise BoardError("映射行号与焊盘数量不符，请逐个标注")
            for pin, number in zip(pins, numbers):
                for table in tables:
                    key = canonical(pin[1], table)
                    actual = table[key].get("evidence", {}).get("mapping")
                    if str(actual) != number.lstrip("0"):
                        raise BoardError(f"{key} 的映射行号与图纸不符，请核对版本和脚号")
        note = re.match(SPOKEN["keyNote"], tail, _FLAGS)
        if note and m[1].lower()!=note[1].lower():
            raise BoardError("括注的焊盘与指定焊盘不符")
        net = re.match(SPOKEN["netNote"],tail,_FLAGS)
        if link or net and (net[1] or (net[2].isupper() or "_" in net[2]) and not STEP_WORD.fullmatch(net[2])):
            claim = link[1] if link else net[2]
            for table in tables:
                key = canonical(m[1], table)
                if (table[key]["net"] or "").lower() != claim.lower():
                    raise BoardError(f"{key} 的网名注记与图纸不符，请核对版本和脚号")


def _spoken_hits(words, pool, numbered, bound=()):
    """Resolve scoped lists, ranges or a complete connector.

    A through-range is a claim about every intermediate designator. Never
    silently shorten a range or turn the order of input records into pin order.
    """
    from . import pin_groups, change_scope

    def find(key):
        return next((m for m in re.finditer(SPOKEN[key], words, _FLAGS)
                     if key != "number" or not pin_groups.is_pronoun(words, m)), None)

    def owners(text):
        return list(dict.fromkeys(r.lower() for r in re.findall(_R, text, _FLAGS)
                                  if not STEP_WORD.fullmatch(r) or
                                  any(p.split(".")[0].lower()==r.lower() for p in pool)))

    def numbers(groups):
        return [_number(n) for n in groups if n]

    def position(n):
        value = _number(n)
        if not re.fullmatch(r"[0-9]{1,15}", value):
            raise BoardError("指定编号超出焊盘范围")
        return int(value)

    for m in re.finditer(SPOKEN["doubleOwner"], words, _FLAGS):
        if m[1].lower()!=m.groups()[-1].lower():
            raise BoardError("同一脚号前后标注的位号不一致，请指定完整焊盘号")
    refs = owners(words)
    if (len(refs)==1 and change_scope.RULES["span"].search(words)
            and not pin_groups._has("reverseSpan",words) and not STEP_WORD.search(words)):
        keys = change_scope._span(words,refs,pool,contacts=True)
        if keys is not None:
            for key in keys:
                yield 0,key
            return
    grouped = pin_groups.grouped(words, pool, numbered, bound)
    if grouped:
        yield from grouped
        return
    separate = len({k.lower() for _,k in numbered})>1
    if find("listed") and _peer(words):
        refs = [r for r in refs if r!=_peer(words)]
    slots = find("slots")
    if slots and (slots[3].lower() not in ("到","至","to") or find("each")):
        ref, first, _, last = slots.groups()
        start, end = position(first), position(last)
        if start==end or abs(end-start)>=len(pool):
            raise BoardError("指定脚号范围与焊盘列表不符")
        step = 1 if end>start else -1
        for n in range(start,end+step,step):
            yield slots.start(), ref+"."+str(n)
        return
    # A step range is not a range of connectors, even when followed by "pin 4".
    span = next((m for m in re.finditer(SPOKEN["span"], words, _FLAGS)
                 if owners(m[0])), None)
    if not separate and span and find("number") and (span[2].lower()!="to" or find("each")):
        if len(refs)!=2:
            raise BoardError("位号范围之外还有其它位号，请逐个写出焊盘号")
        lo, hi = [re.fullmatch(r"([a-z]+)([0-9]+)", s) for s in refs]
        family = find("family")
        start, end = position(lo[2]), position(hi[2])
        if (lo[1]!=hi[1] or (family and family[1].lower()!=lo[1]) or
                len(lo[2])>15 or len(hi[2])>15 or abs(end-start)>=len(pool)):
            raise BoardError("位号范围不能确定完整的焊盘列表，请逐个写出位号")
        width = len(lo[2]) if lo[2].startswith("0") or hi[2].startswith("0") else 1
        step = 1 if end>=start else -1
        run = [lo[1]+str(n).zfill(width) for n in range(start,end+step,step)]
        if [run[0],run[-1]] != refs:
            raise BoardError("位号范围的编号格式不一致，请逐个写出位号")
        refs = run
    elif numbered or len(refs)!=1:
        return
    edge, count, last, whole, reverse = map(find, ("edge","count","last","whole","reverse"))
    m = find("listed") or find("number")
    if m and not (edge or count or last or reverse):
        nums = numbers(m.groups())
        if len(refs)>1 and len(nums)!=1:
            raise BoardError("多个位号和脚号不能唯一配对，请逐个写出位号和脚号")
        for ref in refs:
            for n in nums:
                yield min(span.start(),m.start()) if span else m.start(), ref+"."+n
        return
    m = edge or reverse or count or last or whole
    if not m:
        return
    if len(refs)!=1 or len(re.findall(SPOKEN["count"],words,_FLAGS))>1:
        raise BoardError("多组焊盘范围不能唯一配对，请逐个写出位号和脚号")
    ref, = refs
    slots = [k.split(".")[1] for k in pool if k.split(".")[0].lower()==ref]
    if not slots or any(not re.fullmatch(r"[1-9][0-9]{0,14}", n) for n in slots):
        raise BoardError("该位号没有明确的数字脚序，请指定完整焊盘号")
    slots.sort(key=int)
    if edge or count or last or reverse:
        if any(i!=int(n) for i,n in enumerate(slots,1)):
            raise BoardError("脚号不连续，不能按首尾推断焊盘")
        if edge:
            if len(slots)<2:
                raise BoardError("该位号缺少两个不同的首尾焊盘")
            slots = [slots[0],slots[-1]]
        elif reverse:
            pos = position(reverse[1] or reverse[2])
            if not 0<pos<=len(slots):
                raise BoardError("指定脚号超出该位号的焊盘范围")
            slots = [slots[-pos]]
        elif count:
            size = position("2" if count[2]=="两" else count[2])
            if not 0<size<=len(slots):
                raise BoardError("指定脚数超出该位号的焊盘范围")
            slots = slots[:size] if count[1].lower() in ("头","前","first") else slots[-size:]
        else:
            slots = slots[-1:]
    elif whole[1] and position(whole[1])!=len(slots):
        raise BoardError("指定脚数与该位号的焊盘总数不一致")
    for n in slots:
        yield m.start(), ref+"."+n


def mentioned(text, pool, *, aliases=True, networks=False, prior=None, current=None,
              include_removed=False, mates=None, within_note=False):
    from . import pad_names, pin_groups, signal_groups, change_scope
    words = unicodedata.normalize("NFKC", text)
    available = set(pool) | set(prior["pins"]) if include_removed and prior else pool
    limits = None
    if aliases:
        if (networks and not include_removed and mates is None and not within_note
                and _only_net_pair(words, pool, prior)):
            return []
        words = pin_groups.focus(signal_groups.contact_versions(words,pool,prior,current),available)
        if networks and not include_removed and mates is None and not within_note:
            words,limits = change_scope.coverage_limits(words)
        words = pin_groups.normalize(references(words))
        words = pad_names.expand(words, available, pool, prior)
    hits = [(m.start(), m[1]) for m in PAD.finditer(words)
            if m[1] in pool or not re.fullmatch(r"[vV][0-9]+\.[0-9]+", m[1])]
    if aliases:
        for claim in re.finditer(PAD.pattern+PIN_NOTE, words, re.I | re.ASCII):
            number = _number(claim[2])
            if claim[1].rsplit(".",1)[1].lower() != number.lower():
                raise BoardError("括注的脚号与焊盘不对应，请核对脚号")
        bound = []
        for item, keys in _numeric_forms(words):
            bound.append(item.span())
            note = re.match(PIN_NOTE, words[item.end():], _FLAGS)
            if note and (len(keys)!=1 or keys[0].split(".")[1]!=_number(note[1])):
                raise BoardError("括注的脚号与焊盘不对应，请核对脚号")
            hits.extend((item.start(),key) for key in keys)
        extra = list(_spoken_hits(words, available, hits, bound))
        hits = extra + hits
        hits.sort(key=lambda x:x[0])
        numbered = [(pos,canonical(pin,available)) for pos,pin in hits]
        remaining, same = _same_contacts(words, available, numbered, mates)
        hits = numbered + same
        if networks:
            # The full question carries revision markers outside a step's parentheses.
            if not within_note and re.search(SPOKEN["noteHint"], words, _FLAGS):
                _check_notes(words,pool,prior,current)
            remaining = pin_groups.for_signals(remaining, numbered)
            hits.extend(signals(remaining, pool, prior=prior, current=current, numbered=numbered))
            hits.sort(key=lambda h:h[0])
            hits.extend(_peers(words,pool,prior,current,hits,mates))
    hits.sort(key=lambda hit:hit[0])
    keys = list(dict.fromkeys(canonical(key, available) for _, key in hits))
    if networks and not keys and re.search(SPOKEN["role"],words,_FLAGS) and any(
            not STEP_WORD.fullmatch(r) for r in re.findall(_R,words,_FLAGS)):
        raise BoardError("仅凭功能描述不能确定唯一焊盘，请写明图纸中的网名和位号或完整脚号")
    if keys and re.search(SPOKEN["orElse"], words, _FLAGS):
        raise BoardError("有多个备选焊盘，请明确指定要核对的脚号")
    if aliases and len(keys)==1 and re.search(_JOIN, words[hits[0][0]:hits[-1][0]], re.I | re.ASCII):
        raise BoardError("两端指向同一焊盘，请提供两个不同的脚号")
    if limits:
        keys = change_scope.restrict(keys,available,*limits)
        if not keys:
            raise BoardError("限定范围内没有可查询的焊盘，请核对位号和脚号")
    return keys


def change_pads(text, pool, prior, current, issues=()):
    """Use only for design changes. Coverage and probe pairs have different scope rules."""
    from .change_scope import select
    return select(text, pool, prior, current, issues)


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


def explicit_pairs(words, pads, doc):
    """Accept disjoint phrases, never infer a pairing from an unordered pin list."""
    groups = list(re.finditer(PAD_PAIR, words, re.I | re.ASCII))
    if (len(groups) < 2 or 2*len(groups) != len(PAD.findall(words)) or
            any(not re.fullmatch(PAIR_SEPARATOR, words[a.end():b.start()], re.I | re.ASCII)
                for a, b in zip(groups, groups[1:]))):
        raise BoardError("每组请明确写出一对焊盘，用逗号分隔，或直接列出步骤编号")
    return planned_pairs([tuple(canonical(p,doc["pads"]) for p in m.groups()) for m in groups], pads, doc)


def planned_pairs(groups, pads, doc):
    """All or none. A matching net, or a path through a third pad, is not a reading."""
    used, ids = set(), []
    for group in groups:
        pair = set(group)
        steps = [s["id"] for s in doc["plan"]["steps"] if {s["a"], s["b"]} == pair]
        if len(pair) != 2 or len(steps) != 1 or steps[0] in ids:
            raise BoardError("有重复点对或未单独测量的点对，请核对当前计划")
        used.update(pair)
        ids.extend(steps)
    if used != set(pads):
        raise BoardError("点对之外还有焊盘，请逐对写出对应脚号")
    return ids


def _reference_steps(words, pads, doc, prior):
    """Select only the actual diagnosis rows, never unrelated isolation checks."""
    from . import check_selection
    roles, dual = check_selection.reference_roles(words, SPOKEN)
    if not roles or not pads:
        return []
    diagnosis = doc["plan"].get("diagnosis", {})
    fixed_pads = [p for p in pads if p in diagnosis]
    if not fixed_pads:
        raise BoardError("该焊盘在当前计划中没有双参照步骤")
    supplied = set(pads) - set(fixed_pads)
    if len(fixed_pads) > 1 and supplied:
        raise BoardError("多个固定焊盘与参照点不能唯一配对，请逐对写明")
    if supplied:
        chosen = diagnosis[fixed_pads[0]]["anchors"]
        for pin in PAD.finditer(words):
            label = (re.search(check_selection.PATTERNS["roleBefore"], words[:pin.start()], _FLAGS) or
                     re.match(check_selection.PATTERNS["roleAfter"], words[pin.end():], _FLAGS))
            if label:
                key = canonical(pin[1], doc["pads"])
                role = int(check_selection.matches("previous", label[0], SPOKEN))
                if key in supplied and key != chosen[role]:
                    raise BoardError("标注的参照脚与当前计划的新旧参照不对应")
    owners = {p.split(".")[0].lower() for p in pads}
    aliases = {(table.get(p,{}).get("net") or "").lower() for p in pads
               for table in (doc["pads"], (prior or {}).get("pins",{}))}
    named = {r.lower() for r in re.findall(_R, words, _FLAGS) if not STEP_WORD.fullmatch(r)}
    other = named - owners - aliases
    ids, anchors = [], set()
    rows = {s["id"]: s for s in doc["plan"]["steps"]}
    for fixed in fixed_pads:
        pair = diagnosis[fixed]
        for role in roles:
            anchor = pair["anchors"][0 if role=="current" else 1]
            if supplied and anchor not in supplied and not dual:
                continue
            row = rows.get(pair[role])
            if (not row or {row["a"], row["b"]} != {fixed, anchor} or
                    row["kind"] != ("join" if role == "current" else "isolate")):
                raise BoardError("参照步骤与当前计划的焊盘不一致，请核对计划")
            anchors.add(anchor)
            ids.append(pair[role])
    if other and other != {p.split(".")[0].lower() for p in anchors} - owners:
        raise BoardError("指定的参照位号与计划不符，请核对参照脚号")
    if not ids or supplied and supplied != anchors:
        raise BoardError("指定焊盘与所选参照不符，不能用其他点对的读数代替")
    return list(dict.fromkeys(ids))


def _scoped_steps(words, pads, steps, doc):
    """Validate each local annotation before applying independent pad filters."""
    from . import check_selection, subject
    ids = set(steps)
    bank = {s["id"]: {s["a"], s["b"]} for s in doc["plan"]["steps"] if s["id"] in ids}
    bound, free = set(), set()
    pins = list(PAD.finditer(words))
    start = 0
    for i, pin in enumerate(pins):
        if i+1 < len(pins) and re.match(SPOKEN["padJoin"], words[pin.end():pins[i+1].start()], _FLAGS):
            continue
        prefix = words[:pins[start].start()]
        before = re.search("(" + intent.CODE + ")" + check_selection.PATTERNS["label"], prefix, _FLAGS)
        after = re.match(STEP_AFTER, words[pin.end():], _FLAGS)
        keys = {canonical(m[1], doc["pads"]) for m in pins[start:i+1]}
        for label in (before, after):
            if label and not keys <= bank.get(step_id(label[1]), set()):
                raise BoardError("标注的焊盘与相邻步骤不对应，请逐条核对")
        (bound if before or after else free).update(keys)
        start = i+1
    required = (set(pads) - bound) | free
    if required and (len(required) <= 2 or subject.narrows_steps(words)):
        # Preserve order. The caller interprets [] as the entire log.
        steps = [ident for ident in steps if required <= bank[ident]]
        if not steps:
            raise BoardError("指定步骤范围内没有同时符合焊盘条件的点对，请核对编号和脚号")
        if len(steps) != len(ids) and check_selection.matches("common", words):
            raise BoardError("指定焊盘不是这些步骤的公共触点，请核对编号和脚号")
    return steps


def check_bindings(words, pads, steps, doc, prior, *, net_pair=None):
    """Never turn an unresolved second endpoint into a one-pin search or swap step labels."""
    from . import check_selection
    flags = re.I | re.ASCII
    refs = {p.split(".")[0].lower() for p in pads}
    # Checking whether either entry has a particular status requires both
    # rows. A bare alternative still does not identify the requested step.
    if (len(steps)>1 and re.search(SPOKEN["orElse"], words, flags)
            and not check_selection.checks_both(words, SPOKEN)):
        raise BoardError("有多个备选步骤，请指定要核对的步骤")
    references_wanted = _reference_steps(words, pads, doc, prior)
    if pads:
        if net_pair:
            refs.update(net.lower() for net in net_pair["nets"])
        for key in pads:
            # A real net label such as GPIO2 is not another connector.
            for table in (doc["pads"],(prior or {}).get("pins",{})):
                net = (table.get(key,{}).get("net") or "").lower()
                if net and not any(k.split(".")[0].lower()==net for k in doc["pads"]):
                    refs.add(net)
        for m in re.finditer(UNBOUND, words, flags):
            if m[1].lower() in refs or STEP_WORD.fullmatch(m[1]):
                continue
            if not references_wanted:
                raise BoardError("另一端的位号没有对应脚号，请写出两个完整焊盘号")
        if len(pads)==1:
            if re.search(SPOKEN["unfinished"],words,flags) and not references_wanted:
                raise BoardError("另一端缺少完整焊盘号，不能用其他点对的读数代替")
            for m in re.finditer(SPOKEN["bareEnd"], words, flags):
                if (m[2].isupper() or not words[m.end():].strip(" .,")) and not STEP_WORD.fullmatch(m[2]):
                    raise BoardError("另一端缺少完整焊盘号，不能用其他点对的读数代替")
    else:
        named = {r.lower() for r in re.findall(_R,words,flags) if not STEP_WORD.fullmatch(r)}
        if net_pair:
            named -= {net.lower() for net in net_pair["nets"]}
        if named:
            rows = [{s["a"],s["b"]} for s in doc["plan"]["steps"] if s["id"] in steps]
            check_selection.check_context(words, named, rows)
    if not steps or not pads:
        return references_wanted
    bank = {s["id"]:{s["a"],s["b"]} for s in doc["plan"]["steps"] if s["id"] in steps}
    for note in re.finditer(STEP_NOTE,words,flags):
        step = step_id(note[1])
        if step not in bank:
            continue
        keys = mentioned(note[2],doc["pads"],networks=True,prior=prior,current=doc["name"],within_note=True)
        if not set(keys)<=bank[step]:
            raise BoardError("括注焊盘与相邻步骤不对应，请逐条核对")
    for match in re.finditer(PAD_PAIR,words,flags):
        pair = {canonical(pin,doc["pads"]) for pin in match.groups()}
        label = (re.search(STEP_BEFORE,words[:match.start()],flags) or
                 re.match(STEP_AFTER,words[match.end():],flags))
        choices = [bank.get(step_id(label[1]))] if label else bank.values()
        if len(pair)!=2 or pair not in choices:
            raise BoardError("指定点对与步骤不对应，请逐条核对")
    return references_wanted


def requested(text, doc, *, aliases=True, prior=None):
    """Resolve the positive scope first. A rejected exclusion must never mean all rows."""
    from . import check_selection
    if aliases:
        scope, excluded = check_selection.exclusions(references(text, keep_exclusions=True))
        if excluded:
            ids = _requested_in_scope(scope, doc, prior=prior, original=text)
            omissions = set(steps_in(", ".join(excluded), doc["pads"], ()))
            if not ids:
                if not check_selection.matches("collection", scope):
                    raise BoardError("请写明排除步骤后要核对的记录范围")
                ids = [s["id"] for s in doc["plan"]["steps"]]
            if not omissions <= set(ids):
                raise BoardError("要排除的步骤不在指定范围内，请核对计划和编号")
            kept = [key for key in ids if key not in omissions]
            if not kept:
                raise BoardError("排除后没有可核对的步骤，请确认范围")
            return kept
    return _requested_in_scope(text, doc, aliases=aliases, prior=prior)


def _requested_in_scope(text, doc, *, aliases=True, prior=None, original=None):
    """Resolve explicit steps, one pad or a unique pair of numbered pads in either order."""
    from . import check_selection, pad_names, plan_query, row_scope
    words = row_scope.normalize(references(text)) if aliases else unicodedata.normalize("NFKC", text)

    def checked(ids, *, broad=False):
        return check_selection.filter_kinds(words, doc, ids, broad=broad) if aliases else ids

    if aliases:
        scoped = row_scope.resolve(words, doc, prior, original or text)
        if scoped is not None:
            return scoped
        selected = plan_query.resolve(check_selection.plan_subject(words, STEP_WORD), doc, original or text)
        if selected is not None:
            return checked(selected)
    mates = []
    pads = mentioned(text, doc["pads"], aliases=aliases, networks=aliases, prior=prior,
                     current=doc.get("name"), mates=mates)
    if aliases:
        words = pad_names.expand(words, doc["pads"], doc["pads"], prior)
    steps = (steps_in(words, doc["pads"], pads, limit=len(doc["plan"]["steps"]), original=original or text, prior=prior) if aliases
             else list(dict.fromkeys(x.upper() for x in STEP.findall(words))))
    if aliases:
        words = _expanded(words)
        if steps:
            valid = {s["id"] for s in doc["plan"]["steps"]}
            for ident in steps:
                if ident not in valid:
                    raise BoardError(f"当前计划没有步骤 {ident}，请核对计划指纹、表面和筛选条件")
            if pads:
                steps = _scoped_steps(words, pads, steps, doc)
        isolation = check_selection.matches("isolation", words)
        net_pair = None
        if isolation and "summary" in doc["plan"]:
            data = workload(doc)
            net_pair = named_pair(text, data)
            if not net_pair and pair_issue(text, data):
                raise BoardError("指定网名不能确定唯一隔离点对，请核对计划")
        wanted = check_bindings(words,pads,steps,doc,prior,net_pair=net_pair)
        if not mates:
            mates = check_selection.distributed(words, pads, PAD, SPOKEN["fan"])
        if mates:
            paired = planned_pairs(mates,pads,doc)
            if wanted and set(paired) != set(wanted):
                raise BoardError("指定点对与参照步骤不一致，请逐对核对")
            wanted = paired
        if isolation and not wanted and len(pads) <= 2:
            wanted = check_selection.isolation_steps(words, doc["plan"], pads, steps, net_pair)
            return checked(wanted, broad=not steps and len(pads)<2)
        if wanted:
            if steps and set(steps)!=set(wanted):
                raise BoardError("指定步骤与要求核对的点对不一致")
            return checked(steps or wanted)
    if aliases and not steps and (len(pads) > 2 or len(re.findall(PAD_PAIR, words, re.I | re.ASCII)) > 1):
        return checked(explicit_pairs(words, pads, doc))
    if len(pads) == 1 and not steps:
        related = [s["id"] for s in doc["plan"]["steps"] if pads[0] in (s["a"], s["b"])]
        if not related:
            raise BoardError("该焊盘不在当前计划的任何测量点对中，请核对表面和筛选条件")
        return checked(related, broad=True)
    if len(pads) == 2 and not steps:
        pairs = [s["id"] for s in doc["plan"]["steps"] if {s["a"], s["b"]} == set(pads)]
        if len(pairs) != 1:
            raise BoardError("当前计划未单独测这一对焊盘，不能用其他点对的读数代替")
        return checked(pairs)
    if len(pads) > 2 and not steps:
        raise BoardError("一次请指定一对焊盘，或直接列出步骤编号")
    if steps and pads:
        keys = {s[p] for s in doc["plan"]["steps"] if s["id"] in steps for p in ("a", "b")}
        if not set(pads) <= keys:
            raise BoardError("问题中的焊盘和步骤不对应，请核对编号")
    return checked(steps, broad=not steps)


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


DESIGN_VALUE = (r"蜂鸣|导通|通断|应通|该通|断开|开路|闭合|鸣叫|响|同网|"
                r"(?<![a-z])(?:beep|ring|buzz|conduct|connected|continuous|continuity|"
                r"closed|open|same net|shorted|tone)(?![a-z])")
NO_DIRECT = "当前计划没有直接测这一对的步骤，没有可引用的点对读数。以下只核对设计。"
DESIGN_LIMIT = "只比较设计网名，不代表实测导通、可达性或实物状态。"


def unplanned_design(question, doc, prior):
    """Allow a drawing-only answer for an explicit expectation, never for a reading."""
    words = references(question)
    normalized = intent.normalize(words)
    if (not re.search(intent.EXPECTED,normalized) or not re.search(DESIGN_VALUE,normalized)
            or re.search(intent.OBSERVATION,normalized) or STEP_WORD.search(words)):
        return []
    pins = mentioned(question, doc["pads"], networks=True, prior=prior, current=doc["name"],
                     include_removed=True)
    if len(pins)!=2 or any({s["a"],s["b"]}==set(pins) for s in doc["plan"]["steps"]):
        return []
    check_bindings(_expanded(words),pins,[],doc,prior)
    if re.search(SPOKEN["reference"],words,_FLAGS):
        return []
    return pins


def compare_terminals(facts, current, old):
    """Compare intended net membership, with no dependence on the active plan or readings."""
    if len(facts) != 2 or facts[0]["key"] == facts[1]["key"]:
        raise BoardError("请提供两个不同的完整焊盘号")
    keys = [p["key"] for p in facts]
    def design(side, version, label):
        endpoints = [p[side] for p in facts]
        if side == "prior" and not all(p["compared"] for p in facts):
            reason = "缺少基准或超出锁定范围"
        elif any(p is None for p in endpoints):
            reason = "缺少对应焊盘"
        elif not all(p["net"] for p in endpoints):
            reason = "存在未分配网名的焊盘"
        else:
            reason = None
        if reason:
            expected = None
            text = f"{label} {version or ''} · {reason}，无法判断设计通断。"
        else:
            expected = "closed" if endpoints[0]["net"] == endpoints[1]["net"] else "open"
            def show(key, p):
                source = p["source"] + (":"+str(p["line"]) if p["line"] is not None else "")
                return f"{key} {p['net']} [{source}]"
            text = f"{label} {version} · 应{VALUE[expected]}　" + " ↔ ".join(map(show, keys, endpoints))
        return dict(version=version, expected=expected, pins=endpoints, text=text)
    return dict(keys=keys, prior=design("prior",old,"基准"), current=design("current",current,"当前"))


def comparisons(rows, facts, current, old):
    return [dict(step=c["id"], **compare_terminals(
        [facts[p["key"]] for p in c["pins"]],current,old)) for c in rows]


DESIGN_NOTE = "以下按网名分别判断设计预期。步骤编号和填报只属于当前计划，不能当作基准版的读数。"
REFERENCE_RULE = ("按本版参照、基准参照的顺序，在两端接触稳定、参照脚未改网的前提下，"
                  "通再断符合本版线序，断再通符合基准线序。同通或同断需复测。"
                  "两个读数不能单独确认板子版本或故障。")


def reference_patterns(plan, recorded, audit, rows=()):
    """Interpret only complete, named two-anchor checks. Never infer a board revision."""
    ids = {r["id"] for r in rows}
    out = []
    for fixed, pair in plan.get("diagnosis", {}).items():
        steps = [pair["current"], pair["previous"]]
        if ids and not set(steps) <= ids:
            continue
        values = [(recorded or {}).get(step) for step in steps]
        if recorded is None:
            key, text = "no-log", "未提供记录"
        elif any(v not in ("closed", "open") for v in values):
            key, text = "incomplete", "未收齐两次通断值"
        elif audit and audit.get("conflicts"):
            key, text = "conflict", "整份记录有矛盾，请先复测，不判断线序"
        elif values == ["closed", "open"]:
            key, text = "current", "这两项与本版线序预期一致"
        elif values == ["open", "closed"]:
            key, text = "baseline", "这两项与基准线序预期一致"
        else:
            key, text = "neither", "两种预期都不符合，需复测"
        # Interpret in canonical order, then display in the operator's order.
        if rows and next(c["id"] for c in rows if c["id"] in steps) == steps[1]:
            steps.reverse()
            values.reverse()
        codes = " → ".join(step + " " + VALUE.get(v, "跳过" if v == "skip" else "未填")
                           for step, v in zip(steps, values))
        roles = f"本版参照 {pair['current']}、基准参照 {pair['previous']}"
        out.append(dict(fixed=fixed, steps=steps, recorded=values, pattern=key, explanation=text, roles=roles,
                        text=f"{fixed} · {roles}。{codes}。{text}。"))
    return out


def workload(doc, audit=None):
    """One linear pass over actual steps. Keep unplanned net pairs implicit."""
    plan=doc["plan"]
    report=plan["summary"]
    scope=coverage(doc)
    counts={net:0 for net in report["selected"]}
    hidden=set(report["hidden"])
    both=0
    for key,pad in doc["pads"].items():
        if pad["net"] in counts and key not in hidden:
            counts[pad["net"]]+=1
            both+=pad["face"]=="both"
    visits={}
    pairs={}
    for step in plan["steps"]:
        column="extra" if step.get("supplemental") else step["kind"]
        for terminal in ("a","b"):
            count=visits.setdefault(step[terminal],dict(join=0,isolate=0,extra=0))
            count[column]+=1
        if step["kind"]=="isolate":
            pair=tuple(sorted(step["nets"]))
            pairs.setdefault(pair,[]).append(step["id"])
    measured=None
    if audit is not None:
        measured=dict(tested=audit["tested"],pending=len(audit["pending"]),failed=len(audit["failed"]),
                      conflict=bool(audit.get("conflicts")))
        if measured["tested"]+measured["pending"]!=len(plan["steps"]):
            raise BoardError("记录与计划工作量不一致")
    if (sum(counts.values())!=report["accessible"] or len(pairs)!=scope["planned"] or
            sum(sum(row.values()) for row in visits.values())!=2*len(plan["steps"])):
        raise BoardError("计划统计和测点明细不一致")
    return dict(saved=report["naive"]-report["joins"],unreachable=scope["possible"]-scope["reachable"],
                unplanned=scope["reachable"]-scope["planned"],both=both,counts=counts,visits=visits,
                excluded=scope["excluded"],
                measurements=measured,pairs=[dict(nets=list(key),steps=ids) for key,ids in pairs.items()])


def visit_text(data,key):
    counts=data["visits"].get(key,dict(join=0,isolate=0,extra=0))
    return (f"{key} 在计划中出现 {sum(counts.values())} 次。常规同网 {counts['join']} 次，"
            f"常规隔离 {counts['isolate']} 次，补测 {counts['extra']} 次。")


def progress_text(measured):
    if measured is None:
        return "未提供记录，不能据此推断测量进度。"
    return (f"已填通断 {measured['tested']} 步，待测 {measured['pending']} 步，"
            f"与设计不符 {measured['failed']} 步。")


def consistency(measured):
    if not measured or not measured["tested"]:
        return "没有已填的通断值，无法核对记录之间是否矛盾。"
    if measured["conflict"]:
        return "接触稳定时，已填记录存在互相矛盾的通路。请保留原始记录，整组复测。"
    return "在已填记录中，未发现被导通路径反驳的断开记录。这不能证明实板合格。"


def workload_text(data):
    return [f"仅比较同网检查，生成树比逐对测量少 {data['saved']} 步。",
            f"未安排的隔离网对中，{data['unreachable']} 对有网络无可达点，"
            f"另有 {data['unplanned']} 对两边都可达但未安排。",
            f"可达点中有 {data['both']} 个双面接点。",
            progress_text(data["measurements"])]


def isolation_pair(data,left,right):
    """Distinguish a planned pair from an inaccessible one and a sampling gap."""
    counts=data["counts"]
    if left not in counts or right not in counts:
        raise BoardError("请逐字指定当前选中的两个网名，可用 --topic coverage --explain 查看")
    if left==right:
        raise BoardError("隔离需要两个不同的网络")
    pair=sorted((left,right))
    missing=[net for net in pair if not counts[net]]
    ids=next((x["steps"] for x in data["pairs"] if x["nets"]==pair),[])
    state="planned" if ids else "unreachable" if missing else "unplanned"
    return dict(nets=pair,steps=ids,unreachable=missing,state=state)


def pair_text(pair):
    label=" ↔ ".join(pair["nets"])
    if pair["steps"]:
        return label+" 已安排隔离，步骤 "+"、".join(pair["steps"])+"。计划不代表读数。"
    if pair["unreachable"]:
        return label+" 未安排隔离。“"+"、".join(pair["unreachable"])+"”在本计划中无可达点。"
    return label+" 两边都可达，但计划未安排这对隔离。"


def pair_keys(data):
    """Only name a pair automatically when both names are unambiguous on the whole board."""
    names = [*data["counts"], *data["excluded"]]
    groups = {}
    for name in names:
        simple = unicodedata.normalize("NFKC", name).lower()
        if re.fullmatch(r"[a-z0-9_+-]{2,}", simple) and re.search("[a-z]", simple):
            groups.setdefault(simple, []).append(name)
    keys = {token: hits[0] if len(hits) == 1 and hits[0] in data["counts"] else None
            for token, hits in groups.items()}
    if keys.get("gnd") == "GND" and not any(k != "GND" and re.search("gnd|ground|地", k, re.I) for k in names):
        keys["ground"] = "GND"
    # A translated name must have an exact, selected counterpart and no
    # competing names, even among nets omitted from the current plan.
    shield = keys.get("shield")
    if any(n != shield and re.search("shield|shld|屏蔽", unicodedata.normalize("NFKC", n), re.I) for n in names):
        shield = None
    keys.update(dict.fromkeys(("屏蔽网", "屏蔽线"), shield))
    return keys


_NET_WORD = r"([a-z0-9_+-]+|接地|地网|地线|地|屏蔽网|屏蔽线)"
SPOKEN["pairChoice"] = r"(?<![a-z0-9_.@])" + _NET_WORD + r" *(?:\bor\b|或者?|还是) *" + _NET_WORD
# A nominal suffix can sit between a net name and the conjunction. Keep
# the global two-name check, even if a board also has a net named RAIL.
_NET_SUFFIX = r"(?: +(?:rails?|lines?|signals?|nets?)| *(?:电源轨|信号线|网络|电源线|网|轨|线))?"
# Match overlapping candidates. In "isolation from A to B", consuming
# "isolation from A" would hide the only pair of literal net names.
NET_PAIR = (r"(?=(?<![a-z0-9_+.@-])" + _NET_WORD +
            _NET_SUFFIX +
            r"(?: *(?:和|与|同|跟|对|到|至|、|↔|&|/|<>|→|短接到|短到) *|"
            r" +(?:and|vs\.?|versus|to|against|(?:paired +)?with|from|short(?:ing|ed|s)? +to|"
            r"(?:(?:that +)?(?:i|we) +(?:need|want) +)?opposite) +(?:the +)?)"
            + _NET_WORD + r"(?![a-z0-9_+-]|\.[a-z0-9]))")


def _only_net_pair(words, pool, prior):
    """A net like SNS4 can resemble a reference. Guard only pure net queries.

    A real connector, a qualified pad, or a pin number still goes through
    all normal binding checks. The isolation resolver validates both nets.
    """
    from . import pin_groups
    refs = {ref.lower() for ref in re.findall(_R, words, _FLAGS)}
    if (not refs or PAD.search(words) or STEP_WORD.search(words) or "@" in words
            or re.search(pin_groups.GRAMMAR["slots"], words, _FLAGS)):
        return False
    if any(k.split(".")[0].lower() in refs for table in (pool, (prior or {}).get("pins", {})) for k in table):
        return False
    names = {(p["net"] or "").lower() for p in pool.values()}
    return refs <= names and any(a in names and b in names for a, b in re.findall(NET_PAIR, words.lower()))


# A new selection must name both endpoints. Never borrow a missing one
# from a withdrawn question or choose between simultaneous alternatives.
PAIR_RESET = (
    r"(?:^|[,。;?!:—]) *(?:"
    r"(?:我|我们)?(?:真正|实际|现在)?(?:要|想|需要|打算)(?:核对?|问|看|查|确认|比较|对照)"
    r"的是(?:这对|这组|两个网|这一对)?|"
    r"(?:这|那)?(?:一对网|网名|线名|信号名|栏|列|项|端点|条线)?"
    r"(?:我|我们)?(?:刚才|刚刚|先前)?(?:抄|看|读|念|报|填|记|说|听)(?:错|串|岔|反)(?:了)?(?= *[,。;?!:—]| *$)|"
    r"(?:the +)?(?:network +|net +|signal +|line +)?pair +(?:(?:i|we) +(?:actually +|really +)?"
    r"(?:need|want|mean|meant|intended|am +checking|are +checking)|to +(?:check|compare|inspect|use)) +is\b|"
    r"(?:i|we) +(?:followed|read|copied|quoted|traced|listed|marked|was +following|were +following) +"
    r"(?:the +)?wrong +(?:trace|wire|net|signals?|line|pair|path|column|row|connection|label)\b|"
    r"更正为|修正为|改查|改问|改成查|改为核对|我说的是|核实的应是|"
    r"(?:it's|it +is) +(?=[a-z0-9_+-]+ +(?:that +)?(?:i|we) +(?:need|want) +opposite\b)|"
    r"(?:please +)?(?:check|use|compare|test|try) +(?=[^,;。!?]{1,80} +instead\b)|"
    r"(?:correction|i +meant|we +meant|make +that|check +instead|switch +to|change +that +to)\b)"
)


def pair_words(question, keys=None):
    from .subject import edit_members
    if keys is not None:
        try:
            question = edit_members(unicodedata.normalize("NFKC", question).replace("’", "'"), keys)
        except BoardError:
            return None
    words = re.split(PAIR_RESET, references(question), flags=re.I | re.ASCII)[-1]
    # A misspelled alternative is still an alternative. Do not let the
    # board-wide set of *known* labels reduce it to a single valid pair.
    if keys is not None:
        for choice in re.findall(SPOKEN["pairChoice"], words, _FLAGS):
            if all(t.lower() in keys or "_" in t or t.isupper() and len(t)>1 for t in choice):
                return None
    return words


def named_pair(question, data):
    """Bind neighbours in one retained clause. Never fill an unknown endpoint from elsewhere."""
    keys = pair_keys(data)
    if keys.get("ground") == "GND":
        keys.update(dict.fromkeys(("接地","地网","地线","地"),"GND"))
    text = (pair_words(question, keys) or "").lower()
    hits = {keys[t] for t in re.findall(_NET_WORD, text) if t in keys}
    if len(hits) != 2 or None in hits:
        return None
    for a,b in re.findall(NET_PAIR, text):
        if {keys.get(a),keys.get(b)} == hits:
            return isolation_pair(data,keys[a],keys[b])
    return None


def pair_issue(question, data):
    """Explain a literal unresolved endpoint without inventing a pair or diagnosing a short."""
    keys = pair_keys(data)
    if keys.get("ground") == "GND":
        keys.update(dict.fromkeys(("接地","地网","地线","地"),"GND"))
    words = pair_words(question, keys)
    if words is None:
        return "无法唯一确定更正后的网名，请写出要查询的两个不同网络。"
    for group in re.findall(NET_PAIR, words, re.I | re.ASCII):
        left,right = [keys.get(t.lower()) for t in group]
        if left and left==right:
            return f"{left} 两次指向同一网络。隔离查询需要两个不同的网络。"
        if (left is None) == (right is None):
            continue
        token = group[0 if not left else 1]
        if ((token.lower() in keys or re.fullmatch(r"[A-Z][A-Z0-9_+-]{1,}",token))
                and not re.fullmatch(r"[A-Z]+[0-9]+",token) and token not in ("I","II","III")):
            return f"无法按 {token} 唯一确定选中的网名，本次只列范围，不判断该对隔离。"
    return None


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
