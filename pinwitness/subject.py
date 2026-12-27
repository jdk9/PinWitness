"""Narrow only the identifier lookup. Classification and safety use the full question."""
from __future__ import annotations

import re
import unicodedata

from .intent import CODE
from .lookup import _FLAGS, _N, _ORD, _EN_PIN, _ZH_PIN, _R, _number
from .pin_groups import GRAMMAR, restated_pair
from .native import BoardError

# One expression, including the owner, is a possible antecedent. The two
# antecedents must be parallel, with no third designator or alternative.
_PAD = r"(?<![a-z0-9_.])[a-z]+[0-9]+\.[a-z0-9]+(?![a-z0-9_])"
_PIN = (r"(?:(?<![a-z0-9_.])(?:" + _EN_PIN + r" *#? *" + _N + r"(?![a-z0-9_])|"
        + _ORD + r" +" + _EN_PIN + r"\b)|(?:第 *|(?<![a-z0-9_.]))" + _N + r" *" + _ZH_PIN + r")")
_NAME = r"(?:" + _PAD + "|" + CODE + "|" + _R + ")"
_ENTITY = (r"(?:" + _PAD + "|" + _R + r"(?:'s| *上?的?)? *" + _PIN + "|"
           + _PIN + r" +(?:on|of|at|for) +" + _R + "|" + CODE + "|" + _R + ")")
_WRONG = (r"(?:(?:[说写报读抄填念打记]错|口误|笔误)(?:了)?|(?:was +)?(?:a +(?:typo|mistake)|"
          r"in +error|by +mistake))")
_ZH_ACTION = r"(?:核对|复核|检查|校对|确认|关心|关注|考虑|讨论|比较|问|看|查|论|要|算|核|列|验|取|保留|画|复盘)"
_LINK = r"(?:但(?:是)?|不过|可是|而是|而|却|(?:but|however|instead) +)"
_LEAD = r"^ *(?:" + _LINK + r")? *"
# Shared, case-insensitive grammar. No knowledge of board names, row counts,
# pin numbering or readings is available to this pass.
PATTERNS = dict(
    boundary=r"[,。;?!]+|(?<!rev)(?<!vs)[.](?=\s)| +(?=but +)",
    name=_NAME, entity=_ENTITY, pin=_PIN, step="^" + CODE + "$",
    # A list of candidate steps can be narrowed by a following pin clause.
    # Keep that list even if a comma precedes "only show" or "只看".
    stepToken=CODE,
    stepScope=CODE + r" *(?:这|那)?(?:[一二两三四五六七八九十几0-9]+ *[条项行步个])? *"
              r"(?:的)?(?:步骤|检查项|记录|读数|实测记录|填报)? *(?:之?中|里|(?:范围|之)?内)|"
              r"\b(?:among(?:st)?|within|out of|between|of|in|from) +"
              r"(?:(?:the|these|those|steps?|rows?|checks?|range|entries|readings|two|three|four) +){0,4}" + CODE,
    padFilter=r"涉及|包含|相关|有关|(?:只|仅)(?:想|需|需要)?(?:看|查|要|列|筛|选|保留|核对)|"
              r"\b(?:involv(?:e[sd]?|ing)|touch(?:es|ing)?|using|containing|only|just|limited to|restricted to)\b",
    join=r"^ *(?:和|与|及|以及|跟|、|&|and) *$",
    pronoun=r"前者|后者|\bthe +(former|latter)\b(?= *(?:['.,;?!]|$|(?:one|only|alone|itself|"
            r"is|was|has|had|have|in|on|for|between|from|to|of|at|read|pass|fail|carry|call|"
            r"show|require|need|change|move|stay|match|compare|appear|use|say|and|with|against|versus)\b))",
    attach=r"^ *(?:上?的?|[:,]|'s|of|at|on|for) *$",
    first=r"^(?:前者|the +former)$",
    # An adjacent correction can replace one number inside a larger pair.
    # Leave the explicit owner and the other endpoint in place.
    corrected=_PIN + r" *" + _WRONG + r" *[,。;:.-]+ *(?:(?:应该|应当|其实)?是|应为|改成|"
              r"(?:i +)?mean(?:t)? +|it +(?:is|was) +|make +that +)? *(?=" + _PIN + ")",
    focus=_LEAD + r"(?:(?:(?:现在|这次|这回|本次|目前|今天|本轮|这轮|请|我|我们|想|要|需要|打算|就|真正|实际|先|麻烦|最后|最终) *){0,6}"
          r"(?:(?:只|仅|单)(?:想|要|需|需要)?(?:再|先)?" + _ZH_ACTION + r"|" + _ZH_ACTION + r"的(?:却|才|还)?是)|"
          r"(?:这[回次]|本[次轮]|现在|今天)(?:请|要|我|请帮我|先){0,3}" + _ZH_ACTION + r"|"
          r"(?:(?:i|we)(?:'m|'re| +am| +are)? +)?(?:please +)?"
          r"(?:(?:only|just) +(?:(?=" + _NAME + r"|" + _PIN + r")|(?:check(?:ing)?|need|want|look(?:ing)?|review(?:ing)?|ask(?:ing)?|"
          r"consider(?:ing)?|use|show|list|compare|interested +in|focus(?:ing)?)\b)|"
          r"(?:focus(?:ing)? +on|stick +to|concentrate +on|restrict .{0,18} to|limit .{0,18} to|corrected +to) +)|"
          r"(?:for|on|at|about|regarding|check|review) +(?:the +)?(?:only +|[^,。;?!]{1,48} +(?:only|alone|itself)\b))",
    contrast=r"^ *(?:but +|however +|instead +|但(?:是)?|不过|可是|而是|却)",
    shifted=r"\b(?:moved?|shift(?:ed)?|switch(?:ed)?|chang(?:e|ed)|turn(?:ed)?) +to\b|"
            r"\b(?:we(?: +are|'re)|i(?: +am|'m)) +(?:now +)?(?:grouping|checking|reviewing|looking +at|"
            r"working +on|focusing +on)\b|换到|改成|转到|改为",
    discarded=r"^ *(?:我?改口(?:了)?|我?更正(?:一下)?|scratch +that|correction|i +mean(?:t)?) *$|"
              r"\b(?:by +mistake|in +error|a +typo|crossed +out|struck +(?:out|through)|"
              r"scratched +out|ignore[ds]?|disregard(?:ed)?|put +aside|set +aside|withdrawn)\b|"
              r"(?:[说写报读抄念打记]错|[划删去]掉|作废|撤回|另(?:查|排|算|看|处理)|放一边|先搁置|口误|笔误)",
    historic=r"(?:昨天|先前|之前|上次|刚才|上一[次轮班]|上回|原先|\b(?:yesterday|previously|earlier|last +time)\b)",
    replace=r"(?:换成|改成|改为|取代|更换|\b(?:changed|replaced|swapped|switched)\b)",
    relative=_LEAD + r"(?:[^,。;?!]{0,36}\b(?:back|forward|ahead|away|up|down) +(?:from +)?"
             r"(?:that|this|there|it)\b|(?:从|比)(?:这|那|它).{0,12}(?:往[前后]|[前后]移))",
)
# Restrict discourse-only pairs to overt labels, never ordinary "A from B"
# prepositional phrases. The board still validates both labels later.
_LABEL = (r"(?<![a-zA-Z0-9_.])(?:(?=[A-Z0-9_+-]*[A-Z])[A-Z0-9_+-]{2,}|"
          r"[a-zA-Z0-9]+_[a-zA-Z0-9_]+|ground|接地|地网|地线|地)(?![a-zA-Z0-9_]|\.[a-zA-Z0-9])")
PATTERNS["pair"] = _LABEL + r" *(?:和|与|跟|对|到|至|、|↔|&|/|and|versus|to|against|with|vs\.?) *" + _LABEL
# Role markers are deliberately outside the identifier grammar. For example
# "leave A out" rejects A, but "leave one tip on A" still selects A.
_END = r" *(?=$|[,;。!?]|[.](?: |$))"
_OBJECT = r"(?:steps?|rows?|checks?|entries|entry|pads?|pins?|contacts?|points?|terminals?|endpoints?|headers?|connectors?|nets?|signals?)"
_SLOT = r"(?:个|行|步|项|条|根|只|端|处|脚|点|路|格|笔|号|位)"
PATTERNS.update(
    label=_LABEL, term="(?:" + _ENTITY + "|" + _PIN + ")", owner=_R,
    # The restrictive adverb must govern the object, not a property of it
    # ("list P1 and P2, failures only"). Commas can separate list members.
    limitStart=_LEAD + r"(?:(?:please +)?(?:use|take|list|check|review|consider|show|keep|compare|include|group|"
               r"count|look +at|for|focus +on|restrict .{1,24}? to|limit .{1,24}? to) +|"
               r"(?:i|we) +(?:want|need|mean) +|(?:最后|最终|现在|这次)?(?:只要|就|仅限|限定为|范围(?:限于?|改为)))",
    limitEnd=r"^ *(?:(?:only|alone)\b(?! +(?:if|when|where|for|after|before|because)\b)|"
             r"(?:这|那)[一二两三四五六七八九十0-9几]+[个行步条项处点脚]|这(?:一)?对)",
    identify=_LEAD + r"(?:(?:我|我们)?(?:现在|这次|真正|实际|最终|其实)?(?:想|需要|要|打算)?"
             r"(?:找|核|看|问|补|查|画|指|抄|做|比|复盘|核对|确认|保留)?的(?:其实|应当|才)?是|更正[为成]|"
             r"(?:what +(?:i|we) +(?:actually +|really +)?(?:need|want|meant) +(?:is|are)|"
             r"(?:the|my|our) +(?:[a-z0-9-]+ +){0,3}" + _OBJECT + r" +(?:in +question|"
             r"(?:that +)?(?:i|we)(?:'m|'re)? +(?:[a-z-]+ +){0,5}[a-z-]+) +(?:is|are)) +)",
    mistake=r"\b(?:my +(?:mistake|error|typo)|(?:a +)?typo|(?:i|we) +(?:misread|mistyped|miscopied|transposed)|"
            r"wrong +(?:end|side|label|number|page|connector|column|row|pin|pad|step))\b|"
            r"(?:[写看抄念记数选拿读]串|弄混|搞混|看岔|看反|读反|数反|[写抄念记报读]成了? *[0-9]+|拿错表)",
    retract=r"\b(?:(?:i|we) +)?(?:mistook|misread|misidentified|misheard|misprinted|miscopied|mistakenly +(?:took|read|copied)) +$|"
            r"(?:我|我们)?(?:把|将|错把|误把) *$",
    asWrong=r"^ *(?:for|as|(?:误|错)?(?:看|听|抄|写|念|打|记|报|读|认|当|填)(?:作|做|成|为)了?) *$",
    confused=r"\b(?:confused|mixed +up) +$|(?:把|将) *$",
    mixup=r"^ *(?:with|and) *$|^ *(?:和|跟|与|同) *$",
    mixedTail=r"^ *(?:弄混|搞混|记混|混淆|搞反|记反|弄反|说反|写反)了?",
    # A named or ordinal edit replaces one member of an already spelled-out
    # list. The marker and the verb are both required.
    edit=r"(?:^|[,;。!] *|[.] +| +\band +) *(?:please +|请)?(?:"
         r"(?:strike(?: +out)?|cross +out|scratch|replace|drop|remove|correct) +(?:the +)?|"
         r"(?:划掉|删掉|撤掉|去掉|替换|更正|把|将) *)$",
    insert=r" *(?:[,;。.:!–—-]+ *)?(?:and +)?(?:(?:i +)?mean(?:t)?|(?:instead +)?use|"
           r"make +that|with|to|(?:换|改|更正|替换)(?:为|成)|应(?:该是|为|是)) *$",
    ordinal=r"(?:(?:\b(first|second|third|last) +(?:of +the +)?" + _OBJECT + r"\b)|"
            r"(第[一二三123]|最后(?:一)?|末|首)" + _SLOT + r"(?:编号|网名|焊盘|端点|脚号|针脚|步骤)?) *$",
    slotError=r"(?:[说写抄记看报读选填念]错|[写念记抄]串|有误|不对|错|was +(?:wrong|incorrect|a +typo))了? *$",
    slotJoin=r"^ *(?:(?:[,、/&+]|与|跟|和|及|以及|到|对|至|↔|→|and|with|to|against|versus|vs\.?) *(?:and +)?)$",
    # Commands targeting a single extra object. 'except' / 'excluding'
    # on a collection or range stay with the plan-aware exclusion parser.
    dismissOne=r"(?:^|[,;。!?] *|[.] +| +(?:but|and) +|(?:但|并且|而且|且)) *"
               r"(?:(?:please +)?(?:skip|ignore|disregard|omit|drop|leave +out|"
               r"(?:(?:i|we) +)?(?:don't|do +not) +(?:need|want|include|use|count|show|check)) +"
               r"(?:(?:the|step|row|check|connector|header) +){0,2}|"
               r"(?:请|这次|现在|暂时|先|我|也){0,3}(?:(?:别|不要|不用|不必|无需|不需要|不)"
               r"(?:再|把|将)?(?:带上|算上|包括|混进|混入|掺进|加上|包含|算|查|看|列|管|按|提|加|带|用|要|理|考虑|核对|统计|计入|纳入)"
               r"|忽略|略过|跳过) *)$",
    dismissTail=r"^ *(?:(?:这|那)?(?:一)?(?:行|条|项|步|脚|端)?(?:的(?:记录|读数|结果|脚号推|填报|数据|那一?[条行项]))?"
                r"(?:了|吧|即可|就行)?|(?:for +(?:now|today|this +(?:batch|group|check|comparison|review))))" + _END,
    leave=r"(?:^|[,;。!?] *|[.] +| +(?:but|and) +|但) *(?:(?:please +)?leave +(?:the +)?|"
          r"(?:请|先|也|这次){0,3}(?:别|不要|不用|不必)(?:再)?(?:把|将) *)$",
    leftOut=r"^ *(?:(?:(?:tags?|labels?|rows?|entries|records?|readings?) +)?"
            r"(?:out|alone|aside|off(?: +(?:the|this|my) +(?:list|comparison|sheet))?)|"
            r"(?:也)?(?:算|加|带|混|列|放|写|抄|纳)(?:进来|进去|在内|入内|上|入|进去算))" + _END,
    omitted=r"^ *(?:这(?:一)?(?:行|步|条|个|脚))?(?:则|也)?(?:先|暂时)?"
            r"(?:别|不必|不用|不)(?:查|看|要|管|算|带|列|计入|考虑|算在内)(?:了|吧)?" + _END,
    repairCue=r"把|将|划掉|删掉|撤掉|去掉|替换|更正|写串|换成|改成|改为|应为|应该是|"
              r"\b(?:strike|cross|scratch|replace|drop|remove|correct|confused|mixed|mistook|"
              r"misread|misidentified|misheard|misprinted|miscopied|mistakenly)\b",
    omitCue=r"别|不|无需|忽略|略过|跳过|\b(?:skip|ignore|disregard|omit|drop|leave|don't|do +not)\b",
    rangeCue=r"(?:到|至|[-‐‑‒–—~〜]|[.]{2,}|through|thru|to) *" + CODE,
    sentence=r"[;。?!]|(?<!rev)(?<!vs)[.](?=\s)",
    unresolved=r"(?:是否|是不是|会不会|也许|可能|没有|没|不能|不要|别|不是|"
               r"\b(?:if|whether|maybe|might|could|perhaps|did|not|never|didn't|don't)\b)[^,;。?!]{0,32}$",
    queryTail=r"^ *(?:了?吗|么|了?没|[?])",
    cut=r"^[,;。.!?]",
    weakCut=r"^[,;]",
    pairChange=_LEAD + r"(?:(?:i +)?mean(?:t)? +|make +that +|correction *:? *|"
               r"(?:应为|应该是|改(?:成|为)|更正(?:成|为)?|准确地说是|其实是) *)",
    reset=r"\b(?:confused|mixed +up|misread|mistyped|miscopied)\b|(?:搞混|混淆|弄混|记混|记反|搞反|写反)",
    directive=_LEAD + r"(?:(?:please +)?(?:check|review|use|show|list|compare) +|(?:请|麻烦)?(?:看|查|核对|比较|列出))",
    source=r"^(?:把|将)$",
    qualifier=r"包含|涉及|碰到|连到|有一端|相关|有关|\b(?:involv(?:e[sd]?|ing)|touch(?:es|ing)?|"
              r"using|contain(?:s|ing)?|include[sd]?|with +(?:one|either|both) +(?:end|tip|probe)s?)\b",
    # A bare amendment inherits the old predicate, e.g. "list failed readings
    # among A and B. Use C only." No inheritance between different predicates.
    request=r"(?:列表?|给|找|统计|筛|查|看|核对|读|比较|显示|检查|实测|记录|读数|跳过|未填|异常|不符|相符|失败)|"
            r"\b(?:show|list|check|find|count|compare|report|give|read|results?|readings?|entries|"
            r"mismatches?|skipped|blank|failed|incorrect|pending|isolation|continuity)\b",
    bareLead=_LEAD + r"(?:(?:请|我|现在|这次|最后|最终|实际|就|仅|只|看|查|核对|要|想|改为|更正为){1,8}|"
             r"(?:(?:i|we) +)?(?:please +)?(?:(?:just|only) +)?(?:use|take|want|need|mean|meant|check|"
             r"show|keep|consider|look +at|review|list|for|focus +on|corrected +to)(?: +only)?"
             r"(?: +(?:step|row|check|pad|contact|pin)s?)?) *$",
    bareTail=r"^ *(?:(?:only|alone|instead|please)\b|吧|即可|就行|这[一二两三四五六七八九十0-9几]+[步条项行个])? *[.。!?;]* *$",
    memory=r"\b(?:earlier|previously|yesterday|last +time|originally|asked|started|thought|called|wrote|"
           r"copied|noted|marked|draft|notes)\b|刚才|原本|本来|之前|上次|先前|上一|昨天|先写|先圈|原来",
    ordinalOnly=r"^(?:first|second|third|last) +(?:pin|pad|contact|terminal)$",
)
# List edits are read before broad retractions ("I meant ..."). Bind literal
# identifiers first so that neither an English verb nor an ordinal can become
# an invented net. The two private delimiters never occur in printable input.
_ID = r"\x01[0-9]+\x02"
_RANK = (r"(?:(?:the +)?(?:first|second|third|last|middle|former|latter|1st|2nd|3rd)\b"
         r"(?: +(?:one|item|entry|end|endpoint|point|pin|pad|contact|terminal|net|signal|label|line|name|step|row)s?\b)?|"
         r"(?:第[一二三123]|最后|末尾|开头|中间|正中间|首|末|前|后)(?:的)?(?:那|这|一)?"
         r"(?:[个位项只根端处点条路者]|焊盘|脚号|网名|端点|个点)(?:的)?(?:焊盘|端点|脚号|尾号|编号|网名|线名|步骤)?|"
         r"(?:正?中间|末尾|最后|开头)(?:的)?)")
_ITEM = r"(?:" + _RANK + r"(?: *" + _ID + r")?|" + _ID + r")"
_DROP = (r"(?:(?:drop|ignore|omit|remove|skip|forget|discard|delete|strike(?: +out)?|cross +out|leave +out)\b|"
         r"去掉|删去|删除|删掉|去除|划掉|略过|跳过|拿掉|撤掉|不要了|不要|不算)")
_KEEP = (r"(?:(?:(?:only|just) +)?(?:keep|retain)(?: +only)?(?: +the +original)?\b|"
         r"(?:只|仅)?(?:保留|留下?|照旧|(?:保持)?不变))")
_CHANGE = (r"(?:(?:replace|swap|correct|change|use|make +that|(?:i +)?mean(?:t)?|"
           r"(?:i +)?(?:misread|mistook|miscopied))\b|把|将|用|不是|换成|改成|应为|应该是|更正为)")
_BACK = r"(?:in +place +of|instead +of|rather +than|替换掉?|取代|代替|(?:误|错)?[写看抄念记读]成了?|as)"
_FWD = (r"(?:with|to|for|(?:and +)?(?:use|make +that|replace +it +with|change +it +to|(?:i +)?mean(?:t)?)|"
        r"(?:改|换|更正|替换|改写)(?:为|成)|应为|应(?:该|当)?是|才是)")
_MISTAKE = (r"(?:(?:我|我们)?(?:把)?(?:尾号|编号|网名|脚号)?(?:我)?[看写说抄念读记报填]"
            r"(?:错|串|岔|反|偏|重|漏)(?:[行列号字])?了?|错了|有误|"
            r"(?:was|is) +(?:wrong|incorrect|a +typo)|(?:i +)?(?:misread|mistyped) +it)")
_TARGETS = _ITEM + r"(?:(?: *, *(?:and +)?| +and +| *[、及与和&] *)" + _ITEM + r"(?! *" + _FWD + r"))*"
_EDIT_START = r"(?:^|[,;。!?:—–]|[.] +| +(?:but|and|then) +) *(?:then +|please +|请|再|然后|我|先)? *"
_SWAP = r"(?:换成|改成|改为|应为|应当是|应该是|更正为|替换为|替换成|才是)"
PATTERNS.update(
    memberPad=_PAD,
    memberNet=r"(?<![a-z0-9_.@])(?:[a-z0-9_+-]+|接地|地网|地线|地|屏蔽网|屏蔽线)(?![a-z0-9_]|\.[a-z0-9])",
    memberCue=_DROP + "|" + _KEEP + "|" + _CHANGE + "|换成|改为|替换为|代替|取代|in +place +of|instead +of|rather +than",
    memberID=_ID, memberItem=_ITEM, memberRank="^" + _RANK,
    memberEdit=_EDIT_START +
               r"(" + _DROP + "|" + _KEEP + "|" + _CHANGE + r")? *(" + _TARGETS + r")"
               r"(?: *(?:(" + _MISTAKE + r") *[,;:。.—-]?|[,;:—-]?) *(" + _BACK + "|" + _FWD + r") *(" + _ITEM + r")|"
               r" *(" + _DROP + "|" + _KEEP + r"|留着|照旧|不动|不改|不换|out|stays?)(?:了)?)?"
               r"(?: +(?:from|off) +(?:(?:the|my|our|that|this) +)?(?:request|list|comparison|query|notes?|set|group))?"
               r"(?: +(?:only|instead|please)|即可|就行|吧)?(?= *(?:[,;。!?]|[.](?: |$)|$|(?:and|but|then) +"
               r"(?:then +)?(?:" + _DROP + "|" + _KEEP + "|" + _CHANGE + "|" + _ITEM + r" +(?:with|to)\b)))",
    memberDrop="^" + _DROP + "$|^out$",
    memberKeep="^" + _KEEP + "$|^(?:留着|照旧|不动|不改|不换|stays?)$",
    memberReverse="^" + _BACK + "$",
    memberMisread=r"misread|mistook|miscopied",
    memberAs=r"^(?:as|for)$",
    memberSwap="^" + _SWAP + "$",
    memberContinue=r"^ *(?:and|then) +",
    memberLink=r"^(?:with|to)$",
    memberReset=r"^(?:(?:i +)?mean(?:t)?|make +that|use|换成|改成|应为|应该是|更正为)$",
    memberIncomplete=_EDIT_START + r"(?:(?:replace|swap|correct|change) +" + _ITEM +
                     r" +(?:with|to|for)\b|(?:把|将)? *" + _ITEM + r" *" + _SWAP + ")",
    memberNetRank=r"\b(?:nets?|signals?|lines?)\b|网名|线名",
    memberPadRank=r"\b(?:pads?|pins?|contacts?|terminals?)\b|焊盘|脚号",
    memberStepRank=r"\b(?:steps?|rows?)\b|步骤",
    memberOnly=r"(?:\b(?:only|just)\b|只|仅)",
    memberInvalid=r"(?:\b(?:maybe|possibly|perhaps|unsure|uncertain|not +sure)\b|也许|可能是|不确定|说不准)",
    memberRepairLead=r"(?:^|[,;。!?]|[.] +) *(?:correction|(?:我|我们)?(?:刚才|刚刚|先前)?"
                     r"[抄看读念报填记说听](?:错|串|岔|反)(?:了)?) *$",
    memberPairRank=r"^[前后]|\b(?:former|latter)\b",
    memberAside=r"^(?:omit|ignore|skip|略过|跳过)$",
    memberRankFirst=r"^(?:the +)?(?:first|former|1st|前|第一|第1|首|开头)",
    memberRankSecond=r"^(?:the +)?(?:second|2nd|第二|第2)",
    memberRankThird=r"^(?:the +)?(?:third|3rd|第三|第3)",
    memberMiddle=r"middle|中间",
    memberRecap=r"\b(?:the +)?(?:first|second|third|last|middle|former|latter) +(?:pad|contact|pin) +and +"
                r"(?:the +)?(?:corrected|replacement|revised|new) +(?:one|pad|contact|pin)\b",
)
_PAT = {k: re.compile(v, re.ASCII if k in ("label","pair") else _FLAGS) for k, v in PATTERNS.items()}


def _kind(token):
    if _PAT["step"].fullmatch(token):
        return "step"
    return "pad" if "." in token or _PAT["pin"].search(token) else "owner"


def _pronoun(text):
    pronouns = list(_PAT["pronoun"].finditer(text))
    if len(pronouns) != 1:
        return text
    p, = pronouns
    entities = list(_PAT["entity"].finditer(text[:p.start()]))
    first = _PAT["first"].fullmatch(p[0])
    prefix = text[:p.start()]
    if len(entities) == 1:
        # A single connector with exactly two explicitly numbered positions.
        # Use the same units and numbering as the full pin-group parser.
        names = list(_PAT["name"].finditer(prefix))
        slots = list(re.finditer(GRAMMAR["slots"], prefix, _FLAGS))
        if len(names) == len(slots) == 1 and _kind(names[0][0]) == "owner":
            nums = [_number(n) for n in re.findall(GRAMMAR["digit"], slots[0][0], _FLAGS)]
            a, b = sorted((names[0], slots[0]), key=lambda m: m.start())
            if (len(nums) == len(set(nums)) == 2 and a.end() <= b.start()
                    and _PAT["attach"].fullmatch(prefix[a.end():b.start()])):
                key = names[0][0] + "." + nums[0 if first else 1]
                return prefix[:a.start()] + prefix[b.end():] + key + text[p.end():]
    if len(entities) != 2:
        raise BoardError("前后指代缺少两个明确的位号、焊盘或步骤，请直接写出目标")
    a, b = entities
    if (a[0].lower() == b[0].lower() or _kind(a[0]) != _kind(b[0]) or
            not _PAT["join"].fullmatch(text[a.end():b.start()])):
        raise BoardError("前后指代的焊盘或步骤不能唯一确定，请直接写出目标")
    keep = a if first else b
    # Resolve in place, so "the latter against C" keeps both operands.
    return prefix[:a.start()] + prefix[b.end():] + keep[0] + text[p.end():]


def _has(key, text):
    return _PAT[key].search(text)


def narrows_steps(text):
    return bool(_has("stepScope", text) or _has("padFilter", text))


def _terms(text):
    """A complete qualified address takes priority over an embedded label."""
    terms = list(_PAT["term"].finditer(text))
    for m in _PAT["label"].finditer(text):
        if not any(t.start() < m.end() and t.end() > m.start() for t in terms):
            terms.append(m)
    return sorted(terms, key=lambda t: t.start())


def _role(token):
    if _has("name", token):
        return _kind(token)
    return "pin" if _has("pin", token) else "net"


def _key(token):
    if _role(token) == "step":
        compact = token.lower().replace(" ", "").replace("#", "")
        return compact[0] + compact[1:].zfill(3)
    pin, owner = _has("pin", token), _has("owner", token)
    if pin:
        digit = re.search(GRAMMAR["digit"], pin[0], _FLAGS)
        if digit:
            return (owner[0].lower() if owner else "") + "." + _number(digit[0])
    return token.lower()


def _joined(text, a, b):
    return _has("slotJoin", text[a.end():b.start()])


def _listed_contacts(text):
    """Expand a single attached, explicitly numbered list only for an edit."""
    owner = _has("owner", text)
    if not owner:
        return text
    unit = re.search(GRAMMAR["slots"], text, _FLAGS)
    if not unit:
        return text
    a, b = sorted((owner, unit), key=lambda m: m.start())
    if (a.end() > b.start() or _has("memberPad", text[:a.start()]) or
            not _PAT["attach"].fullmatch(text[a.end():b.start()])):
        return text
    nums = re.findall(GRAMMAR["digit"], unit[0], _FLAGS)
    if len(nums) < 2:
        return text
    pads = "、".join(owner[0] + "." + _number(n) for n in nums)
    return text[:a.start()] + pads + text[b.end():]


def edit_members(text, aliases=None):
    """Apply explicit edits to one written list, in order, before retractions.

    With aliases the caller supplies board net names. Otherwise only fully
    qualified pads can be edited. The remaining identifiers are subsequently
    checked by the ordinary board, revision, and plan resolvers.
    """
    nets = aliases is not None
    if (not _has("memberCue", text) or "\x01" in text or "\x02" in text or
            (not nets and _has("stepToken", text))):
        return text
    original = text
    # Bound backtracking at optional joins even for pasted, padded columns.
    text = re.sub(" +", " ", text)
    if not nets:
        text = _listed_contacts(text)

    def key(name):
        return (aliases.get(name.lower()) if nets else None) or name.lower()
    def literal(m):
        return not nets or m[0].lower() in aliases or m[0].isupper() and len(m[0]) > 1
    pattern = _PAT["memberNet" if nets else "memberPad"]
    tokens = [m for m in pattern.finditer(text) if literal(m)]
    count = 1
    while count < len(tokens) and _joined(text, tokens[count-1], tokens[count]):
        count += 1
    if count < 2 or nets and count != 2:
        return original
    group = tokens[:count]
    members = [m[0] for m in group]
    invalid = "更正后的焊盘或网名不明确，请按顺序写出要保留的完整列表"
    # Preserve the identity and case of each mention even when a name is
    # repeated. Markers are used only in the edit clauses, never in lookup.
    tail = text[group[-1].end():]
    identifiers = []
    def mark(m):
        if not literal(m):
            return m[0]
        identifiers.append(m[0])
        return "\x01" + str(len(identifiers)-1) + "\x02"
    tail = pattern.sub(mark, tail)
    def name(m):
        return identifiers[int(m[0][1:-1])]
    def position(item, *, aside=False):
        rank = _has("memberRank", item)
        token = _has("memberID", item)
        size = len(members)
        if rank:
            if (size < 2 or size != 2 and _has("memberPairRank", item) or
                    _has("memberStepRank", item) or _has("memberPadRank" if nets else "memberNetRank", item)):
                raise BoardError(invalid)
            if _has("memberMiddle", item):
                if size % 2 == 0:
                    raise BoardError(invalid)
                index = size // 2
            else:
                index = next((i for i, k in enumerate(("First", "Second", "Third"))
                              if _has("memberRank"+k, item)), size-1)
            if index >= size or token and key(name(token)) != key(members[index]):
                raise BoardError(invalid)
            return index
        found = [j for j, val in enumerate(members) if key(val) == key(name(token))]
        if not found and aside:
            return None
        if len(found) != 1:
            raise BoardError(invalid)
        return found[0]

    edits = list(_PAT["memberEdit"].finditer(tail))
    swapped = False
    retained = set()
    pieces, end = [], 0
    for edit in edits:
        verb, targets, mistake, via, other, suffix = (part or "" for part in edit.groups())
        drop = _has("memberDrop", suffix or verb)
        keep = _has("memberKeep", suffix or verb)
        reverse = _has("memberReverse", via)
        if _has("memberAs", via):
            if not verb or via.lower() == "as" and not _has("memberMisread", verb):
                continue
            reverse = _has("memberMisread", verb)
        link = _has("memberLink", via)
        if link and _has("memberReset", verb):
            continue  # "Make that A with B" is a complete replacement, not a slot edit.
        swap = via and (verb or mistake or _has("memberSwap", via) or reverse
                        or swapped and link and _has("memberContinue", edit[0]))
        if not (swap or drop or keep):
            continue
        if len({key(v) for v in members}) != len(members) or _has("memberInvalid", tail):
            raise BoardError(invalid)
        items = _PAT["memberItem"].findall(targets)
        if swap:
            if len(items) != 1 or keep:
                raise BoardError(invalid)
            old, new = (other, items[0]) if reverse else (items[0], other)
            fresh = _PAT["memberID"].fullmatch(new)
            if not fresh:
                raise BoardError(invalid)
            index = position(old)
            if (key(members[index]) in retained or
                    any(j != index and key(val) == key(name(fresh)) for j, val in enumerate(members))):
                raise BoardError(invalid)
            members[index] = name(fresh)
            swapped = True
        else:
            slots = [position(item, aside=_has("memberAside", verb)) for item in items]
            if None in slots:
                if len(slots) > 1:
                    raise BoardError(invalid)
                continue  # An unrelated "ignore X" is handled by the subject parser.
            if len(set(slots)) != len(slots):
                raise BoardError(invalid)
            # "Keep B, replace A with C" confirms B. "Keep only B" narrows.
            if keep:
                retained.update(key(members[j]) for j in slots)
            if drop or _has("memberOnly", edit[0]) or (verb and len(edits) == 1):
                members = [v for j, v in enumerate(members) if (j in slots) != bool(drop)]
                if not members or not retained <= {key(v) for v in members}:
                    raise BoardError(invalid)
        pieces.extend((_PAT["memberRepairLead"].sub("", tail[end:edit.start()]), ", "))
        end = edit.end()
    rest = "".join(pieces) + tail[end:]
    if _has("memberIncomplete", rest):
        raise BoardError(invalid)
    if not end:
        return original
    repeats = [key(name(m)) for m in _PAT["memberID"].finditer(rest)]
    active = [key(v) for v in members]
    if repeats and repeats != active and not (nets and repeats == active[::-1]):
        raise BoardError(invalid)
    rest = _PAT["memberID"].sub(name, rest)
    if not nets:
        rest = _PAT["memberRecap"].sub(" ", rest)
    head = text[:group[0].start()]
    if repeats and not nets:
        # A complete, ordered restatement already contains the surviving
        # pads. Keep that occurrence and its notes, not a second endpoint.
        return head + rest
    for i, value in enumerate(members):
        if i:
            head += text[group[i-1].end():group[i].start()]
        head += value
    return head + rest


def _before(text, marker):
    return text[:marker.start() + int(bool(_has("cut", marker[0])))].rstrip()


def _splice(base, rest):
    if base and rest and _has("cut", base[-1]) and _has("cut", rest):
        if _has("weakCut", base[-1]):
            base = base[:-1]
        else:
            rest = rest[1:]
    return (base + rest).strip()


def _repair(text):
    """Replace one *identified* list member in place, preserving order and joins."""
    if not _has("repairCue", text):
        return text
    terms = _terms(text)
    for i, current in enumerate(terms):
        before = text[:current.start()]
        after = text[current.end():]
        if i:
            old = terms[i-1]
            lead, gap = text[:old.start()], text[old.end():current.start()]
            read = _has("asWrong", gap) and _has("retract", lead)
            command = _has("edit", lead)
            if read:
                # In "misread A as B", A was the source, B the transcription.
                if _has("unresolved", lead) or _has("queryTail", after):
                    raise BoardError("更正对象尚不确定，请写出要查的编号或网名")
                command, old, new = read, current, old
            elif command and _PAT["insert"].fullmatch(gap) and not _has("ordinalOnly", old[0]):
                new = current
            else:
                command = None
            if command:
                matches = [m for m in terms[:i-1] if _key(m[0]) == _key(old[0])]
                if not matches and not read and _has("source", command[0].strip(" ,。;.!")):
                    continue  # a physical change of wiring could name both ends
                if (len(matches) > 1 or _role(old[0]) != _role(new[0]) or
                        (not matches and not read and any(_role(t[0]) == _role(old[0]) for t in terms[:i-1])) or
                        (matches and any(t not in matches and _key(t[0]) == _key(new[0]) for t in terms[:i-1]))):
                    raise BoardError("更正的对象或新编号不明确，请写出完整的步骤、焊盘或网名列表")
                base = _before(text, command)
                if matches:
                    at, = matches
                    return _splice(base[:at.start()] + new[0] + base[at.end():], after)
                return (base + " " + new[0] + after).strip()
        verb = _has("insert", before)
        if not verb:
            continue
        head = before[:verb.start()]
        error = _has("slotError", head)
        if error:
            head = head[:error.start()]
        slot = _has("ordinal", head)
        if not slot:
            continue
        lead = head[:slot.start()]
        command = _has("edit", lead)
        if not (error or command):
            continue
        base = _before(lead, command) if command else lead
        members = [t for t in terms[:i] if _role(t[0]) == _role(current[0])]
        rank = (slot[1] or slot[2]).lower()
        index = (0 if rank in ("first", "首", "第一", "第1") else
                 1 if rank in ("second", "第二", "第2") else
                 2 if rank in ("third", "第三", "第3") else len(members)-1)
        if (len(members) < 2 or index >= len(members) or
                (_role(current[0]) == "step" and _has("rangeCue", base)) or
                any(not _joined(text, a, b) for a, b in zip(members, members[1:])) or
                len({_key(t[0]) for t in members}) != len(members) or
                any(j != index and _key(t[0]) == _key(current[0]) for j, t in enumerate(members))):
            raise BoardError("不能确定更正的是哪一个对象，请写出完整的步骤、焊盘或网名列表")
        at = members[index]
        return _splice(base[:at.start()] + current[0] + base[at.end():], after)
    return text


def _unambiguous(text):
    if not _has("repairCue", text):
        return text
    terms = _terms(text)
    for a, b in zip(terms, terms[1:]):
        lead = _has("confused", text[:a.start()])
        if (lead and _has("mixup", text[a.end():b.start()])
                and (lead[0].isascii() or _has("mixedTail", text[b.end():]))):
            raise BoardError("混淆的两个对象无法唯一确定，请写出要查的编号或网名")
    return text


def _omit(text):
    """Drop one expressly unwanted identifier, never a filter or range endpoint."""
    if not _has("omitCue", text):
        return text
    terms = _terms(text)
    for i, obj in enumerate(terms):
        head, tail = text[:obj.start()], text[obj.end():]
        cmd, suffix = _has("dismissOne", head), _has("dismissTail", tail)
        if not (cmd and suffix):
            cmd, suffix = _has("leave", head), _has("leftOut", tail)
        if not (cmd and suffix):
            cmd, suffix = None, _has("omitted", tail)
            if not suffix:
                continue
        role = _role(obj[0])
        others = [m for m in terms if m != obj and _role(m[0]) == role]
        if role == "pin":
            qualified = [m for m in terms if _role(m[0]) == "pad"]
            if any(_key(m[0]).endswith(_key(obj[0])) for m in qualified):
                raise BoardError("要排除的脚号缺少位号，请写出完整焊盘号")
            others.extend(qualified)
        if not others:
            continue  # e.g. "list all readings except P4": leave it to the plan
        if role == "step" and _has("rangeCue", text):
            continue
        base = _before(text, cmd) if cmd else head.rstrip()
        stop = obj.end() + suffix.end()
        rest = text[stop:]
        prior = [m for m in others if _key(m[0]) == _key(obj[0])]
        if prior:
            # Only an explicit, simple list can be edited without the board.
            if len(prior) != 1 or len(others) == 1 or role == "pin":
                raise BoardError("排除后无法确定查找范围，请直接列出保留的对象")
            at, = prior
            j = others.index(at)
            if at.start() >= len(base):
                raise BoardError("保留和排除的对象重复，请明确查找范围")
            if j and _joined(text, others[j-1], at):
                start, end = others[j-1].end(), at.end()
            elif j+1 < len(others) and _joined(text, at, others[j+1]):
                start, end = at.start(), others[j+1].start()
            else:
                raise BoardError("排除对象不在明确列表中，请明确查找范围")
            base = base[:start] + base[end:]
        return _splice(base, rest)
    return text


def _limited(rest):
    """Recognise 'use A, B and C only' across commas in a list."""
    if not _has("limitStart", rest):
        return False
    sentence = _PAT["sentence"].split(rest, 1)[0]
    terms = _terms(sentence)
    return any(_has("limitEnd", sentence[t.end():]) for t in terms)


def _refocus(before, rest):
    """Keep a predicate when the replacement supplies only its new argument."""
    if not _has("request", before) or _has("memory", before) or _has("mistake", before):
        return rest
    new = _terms(rest)
    if (not new or not _has("bareLead", rest[:new[0].start()]) or
            not _has("bareTail", rest[new[-1].end():])):
        return rest
    role = _role(new[0][0])
    old = [m for m in _terms(before) if _role(m[0]) == role]
    if not old or any(_role(m[0]) != role for m in new):
        return rest
    for source, terms in ((before, old), (rest, new)):
        if any(not _joined(source, a, b) for a, b in zip(terms, terms[1:])):
            return rest
    return before[:old[0].start()] + rest[new[0].start():new[-1].end()] + before[old[-1].end():]


def _scope(text):
    cuts = list(_PAT["boundary"].finditer(text))
    for i in reversed(range(len(cuts))):
        cut = cuts[i]
        before, rest = text[:cut.start()], text[cut.end():].lstrip()
        if not rest or "?" in text[:cut.end()]:
            continue
        clause = text[cut.end():cuts[i+1].start() if i+1 < len(cuts) else None]
        if _has("pronoun", clause):
            continue  # the target still needs its antecedents
        last = text[cuts[i-1].end() if i else 0:cut.start()]
        moved = _has("contrast", clause) and _has("shifted", clause)
        replaced = _has("historic", before) and _has("replace", last) and _has("pair", clause)
        relative = _has("relative", clause)
        stated = _has("identify", clause)
        designated = stated and (_PAT["term"].match(clause[stated.end():].lstrip()) or
                                  _PAT["pair"].match(clause[stated.end():].lstrip()))
        mistake = (_has("mistake", last) and not _has("name", last)
                   or _has("reset", last) and _has("directive", clause))
        pair_change = _has("pairChange", clause) and _has("pair", clause) and _has("pair", before)
        refocused = (moved or replaced or relative or _has("focus", clause)
                     or designated or mistake or pair_change or _limited(rest))
        if not (refocused or _has("discarded", last)):
            continue
        names = _PAT["name"].findall(before)
        if not names and not _has("pair", before):
            continue
        if (not (moved or replaced or relative or _has("discarded", last) or _has("historic", last))
                and _has("stepToken", before) and not _has("stepToken", clause)
                and (_has("stepScope", before) or _has("qualifier", clause)
                     or cut[0] == "," and _has("padFilter", clause))):
            continue
        if _has("name", clause) or _has("pair", clause):
            # Retracting one entry does not retract the preceding list.
            if not refocused and i and _has("name", last):
                start = cuts[i-1].end()
                if _has("name", text[:start]):
                    return text[:start] + " " + rest
            return _refocus(before, rest) if refocused else rest
        # A number-only correction may borrow one explicit connector, never
        # an endpoint chosen from a list, or a number inferred by arithmetic.
        if relative or _has("pin", clause):
            owners = {s.split(".")[0].lower(): s.split(".")[0] for s in names if _kind(s) != "step"}
            if not owners and not relative:
                continue
            # "Both ends at pin N" may confirm the spelled-out pair.
            # Do not borrow a single owner's number if the ends disagree.
            if not relative and len(names)==len(owners)==2:
                lead = _has("focus",rest) or _has("identify",rest)
                if restated_pair(before,rest[lead.end():] if lead else rest):
                    return text
            if len(owners) != 1 or _has("name", rest) or not _has("pin", rest):
                raise BoardError("更正后的脚号缺少唯一位号，请写出完整焊盘号")
            return next(iter(owners.values())) + ", " + rest
    return text


def select(text):
    """Recognise an explicit change of subject. A later mention alone never wins."""
    text = unicodedata.normalize("NFKC", text).replace("’", "'")
    text = _repair(_PAT["corrected"].sub(" ", edit_members(text)))
    return _pronoun(_omit(_unambiguous(_scope(text))))
