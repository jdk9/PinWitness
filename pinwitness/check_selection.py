"""Scope a set of checks before looking at any reported values."""
from __future__ import annotations

import re

from .intent import CODE, RESTART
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
_EXTRA_EN = r"extra|supplemental|supplementary|additional|add[- ]on"
_SEP = r" *(?:[,、/&+](?: *(?:and\b|和))?|和|与|以及|及|\band\b) *"
_BARE = r"[0-9]+(?![a-z0-9_]|\.[a-z0-9])"
_UNIT_STEP = r"(?:步(?:骤)?|条|行|项|笔)"
_NUMBER = r"[零一二两三四五六七八九十百0-9]+"
_ROWS = r"(?:steps?|rows?|checks?|entries|entry|readings?|one)"
# A complete family heading after an ID list is not a truncated identifier.
FAMILY_ZH = r" *(?:字母)?(?:开头|起头|打头|前缀|组|类|系列|区|行|步骤|检查项)"
FAMILY_EN = r"[- ](?:series|group|prefix|rows?|entries|entry|checks?|steps?|tests?|readings?)\b"
_EXCEPT = (r"(?:排除掉?|除去|去除|去掉|剔除|扣除|删去|不含|不包括|不包含|除了?|"
           r"\b(?:except(?: +for)?|other +than|apart +from|excluding|exclude|without|omit(?:ting)?|"
           r"leaving +out)\b(?: +(?:the +)?" + _ROWS + r"\b)?) *(?:步骤|检查项)? *")
_OUTSIDE = r" *(?:以外|之外|除外|不计入|不算在内)"
# Keep spaces on one side of each optional marker. The suffix can fail
# after a long list and must not backtrack over ways of splitting spaces.
_IDS = CODE + r"(?:" + _SEP + r"[pw](?: *#)? *" + _BARE + r")*"
_CUT = r"(?:^|[,。;?!]|[.](?![0-9])) *"
_COMMAND = r"(?:" + _CUT + r"|: *| +and +)(?:(?:and|but|then|now|please) +|请|然后|再){0,3}"
_INDEX = r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|[0-9]+(?:st|nd|rd|th)|last)"
_SLOT_EN = r"(?:row|item|card|entry|slot|line|check|test|step|one|reference|identifier|id|code|number)"
_SLOT = (r"(?:\b(?:(?:the|that|this) +)?(?:(?:" + _INDEX + r"|middle) +" + _SLOT_EN + "|" +
         _SLOT_EN + r" +#? *[0-9]+)\b|(?:第 *" + _NUMBER + r"|(?:最后|中间|末尾)那?一?|首|末) *"
         r"(?:张|个|次|格|" + _UNIT_STEP + r")(?:卡|检查|编号|序号)?)")
_MEMBER = r"(?:" + _SLOT + r"|\bthe +(?:" + _INDEX + r"|middle)\b|" + CODE + r")"
_AMEND = r"(?:更正|修正|替换|改|换)(?:成|为)"
_DRAFT = r"(?:原(?:本|来|先)?|最初|起初|一开始|先)(?:[用写填记抄列排印]|定为|写成|写的[是为]?)(?:了|着)?"
# A correction can identify its target twice, by position and by ID. The
# two descriptions must point to the same row before either is removed.
_NOTICE = (_COMMAND + r"(?:(?:(?:i|we) +(?:copied|read|wrote|typed|said) +|(?:我|我们)?(?:把|将))?(" +
           _MEMBER + r") *(?:的?(?:字母|前缀|尾号|编号|序号|号码|数字))? *(?:"
           r"(?:[写抄念报记读说看打]错|有误|不对|错)了?|[写抄念报记读说看](?:早|晚|偏)了?一[步项条行]|"
           r"(?:was +|is +)?(?:a +typo|incorrect|wrong)\b)|"
           r"(?:correction +(?:to|for) +|(?:[仅只]?更正|[仅只]改) *)(" + _MEMBER + r")(?: +only)?)")
_WIDTH = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|[0-9]+)"
_HELD_ROWS = r"(?: +(?:rows|items|checks|steps|entries|numbers|references|ids|ones))?"
_HELD_GROUP = (r"(?:\b(?:the +)?(?:first|last|other|remaining) +" + _WIDTH + _HELD_ROWS + r"\b|"
               r"(?:头|前|最后|后|末|其余|其他|另外?) *" + _NUMBER + r" *(?:个|张|" + _UNIT_STEP + r")(?:编号|序号)?)")
_ENDS = (r"(?:\b(?:the +)?first +and +(?:the +)?last" + _HELD_ROWS + r"\b|首尾(?:两[步项行条])?|"
         r"(?:第一|首)[步项行条][与和及、](?:最后一?|末)[步项行条])")
_HELD = r"(?:" + _HELD_GROUP + "|" + _ENDS + "|" + _MEMBER + ")"
_HELD_NAMES = CODE + r"(?: *(?:和|与|及|、|&|and) *" + CODE + ")+"

# The offline desk consumes these same patterns. Keep them in the common
# subset of Python re (ASCII word boundaries) and JavaScript RegExp.
PATTERNS = dict(
    # An explicit edit of a single member is processed before subject
    # selection. A range, alternative or duplicate is not an editable list.
    edit=_COMMAND + r"(?:(?:change|replace|correct|swap) +|[仅只]?[把将]|(?=" + _MEMBER +
         r" *(?:" + _AMEND + r"|应(?:该是|为|是)|should +(?:be|read)|[写抄念报记读]错))) *(" + _MEMBER +
         r") *(?:[写抄念报记读]错了? *,? *(?:应该?|请)? *)?(?:" + _AMEND +
         r"|应(?:该是|为|是)|是|填|写|用|为| +(?:with|to|for|by|should +(?:be|read)) +) *(" + CODE + ")",
    editReverse=_COMMAND + r"(?:(?:make +that|use|put|write|substitute|i +mean(?:t)?) +|用|换用|请用) *(" +
                CODE + r") *(?:(?:for|as|in|instead +of|in +place +of) +|替换|替代|取代|作为|放在) *(" +
                _MEMBER + ")",
    editInstead=_COMMAND + r"(?:instead +of|in +place +of) +(" + _MEMBER +
                r") *,? *(?:use|put|take|make +that) +(" + CODE + r")",
    editError=_NOTICE + r" *[.,;:!。]+ *(?:(?:please +)?(?:use|make +that|i +meant) +|请?(?:" +
              _AMEND + r"|应(?:该是|为|是)|用) *)(" + CODE + r")(?! +(?:in +place +of|instead +of|in|for|as) +" + _MEMBER + ")",
    editNotice=_NOTICE + r" *[.,;:!。]? *$",
    editSource=r"^ +(?:in +place +of|instead +of) +(" + _MEMBER + ")",
    replaces=_COMMAND + "(" + CODE + r") *(?:(?:(?:should|will) +replace|replaces|in +place +of|instead +of) +|替换|取代|代替) *(" + _MEMBER + ")",
    held=_COMMAND + r"(?:(?:keep(?:ing)?|retain(?:ing)?|leav(?:e|ing)) +(" + _IDS + "|" + _HELD +
         r")(?: +(?:unchanged|as +(?:they +are|it +is|is)))?|"
         r"(?:保留|留着|别动) *(" + _IDS + "|" + _HELD + r")|(" + _HELD_NAMES + "|" + _HELD +
         r") *(?:(?:都|均)?(?:保持)?(?:不动|不变|不改|保留|照旧|原样)|(?:stays?|remains?) +unchanged))"
         r" *(?=$|[.,;。!?]|and +)",
    heldAll=_COMMAND + r"(?:(?:(?:keep|leave) +)?(?:both|all)" + _HELD_ROWS +
            r" +(?:(?:stay|remain) +)?unchanged\b|(?:全部|所有|两)(?:[步项行条])?(?:都|均)?(?:保持)?不(?:动|变|改))",
    heldEnds="^" + _ENDS + "$",
    heldGroup="^" + _HELD_GROUP + "$",
    heldCount=_NUMBER + r"|\b" + _WIDTH + r"\b",
    heldTail=r"\blast\b|后|末",
    heldRest=r"\b(?:other|remaining)\b|其余|其他|另",
    badEdit=r"\b(?:replace|swap|change|correct) +" + _MEMBER + r" +(?:with|to|for|by)\b|"
            + _SLOT + r" *(?:" + _AMEND + r"|(?:should|might|could|may) +(?:be|read) +(?:#? *[0-9]|[pw](?:\b|[0-9])))|" +
            CODE + r" +(?:(?:go|be) +)?in +place +of +" + _MEMBER +
            r"|(?:如果|要不要|能否|可否|可以|不要|别) *(?:把|将)? *" + CODE + r" *" + _AMEND,
    editTarget=r"^(?:" + CODE + ")$",
    editIndex=r"[0-9]+|[零一二两三四五六七八九十百]+|\b(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|middle)\b|首|末|最后|中间",
    editLast=r"^(?:last|末|最后)$",
    editMiddle=r"^(?:middle|中间)$",
    editJoin=r"^(?:" + _SEP + r"| *(?:→|->|再?接着?|然后|接下来|转到?|[,+]? *(?:and +)?then|followed +by) *)$",
    editQuestion=r"^ *(?:了?吗|了?没|是否|会不会|[?]|\b(?:if|unless|or|maybe|perhaps)\b|或)",
    editMore=r"^(?:" + _SEP + r"| *(?:起?[到至]|[-‐‑‒–—~〜]|\.{2,}|through|thru|to) *)(?=" + CODE + r"|#? *[0-9])",
    selfEdit=r"^ *, *(?:(?:oops|sorry) *, *)?(?:correction|i +meant|make +that|改口|更正|口误|不对|说错了)"
             r" *[,:]? *(?:应(?:为|该是)|是)? *$",
    incompleteEdit=_CUT + r"(?:correction|i +meant|make +that|改口|更正|口误|" + _AMEND + r") *[,:]? *#? *[0-9]",
    draft=_DRAFT + r" *$",
    adjacent=r"^ *(?:[写抄念报记读]错了? *)?[,。;.!?:–—-]+ *(?:不对 *,? *)?" + _AMEND + r" *$",
    newList=_CUT + _AMEND + r" *$",
    # A strong discursive reset can start after a question mark. A wait
    # word, an unexpected reading, or another number alone is insufficient.
    restart=_CUT + r"(?:(?:wait|actually|hang +on|hold +on|sorry|oops) *,? +|"
            r"(?:等等|等一下|等下|等会儿?|稍等|不对|抱歉) *,? *)?"
            r"(?:(?:我|我们)?(?:把|将)?(?:刚才|这个|那个|末尾|最后)?(?:那一?|这一?)?"
            r"(?:(?:尾号|编号|序号|顺序|行号|单子|步骤|页码|单号|范围|位置)?"
            r"(?:[念抄说写看报记读拿选弄]错了?|[抄写读拿看]串了?|[抄写读拿看](?:到|成)了?[上下]一[组行页项条张步])|"
            r"(?:范围|顺序|次序|编号|安排|步骤|列表|清单|计划)(?:又|临时|刚刚|已经)?"
            r"(?:[改换变]了|有变|变更了?|调整了?|报[宽窄大小]了)|"
            r"(?:问题|范围|顺序|次序|列表|清单|计划|步骤)" + _AMEND + r"|"
            r"(?:这次|现在)?(?:改为|换成|改成)(?=只[看查要列报读]|仅[查看列]|从)|"
            r"(?:工单|清单|卡片|[复核测操交检][核查作试接]?单)上(?:实际|现在)?(?:排|写|列|标)的是)|"
            r"\b(?:(?:i|we) +(?:have|had|got|(?:am|was|were) +(?:on|reading|using)|picked|read|copied) +"
            r"(?:the +|a +)?wrong +(?:row|line|entry|sheet|card|page|ticket|order|number|step|list|pair|handoff)|"
            r"(?:that|this|it) +was +(?:yesterday's|an? +earlier|the +previous|last +[a-z]+'s) +"
            r"(?:question|list|order|request|job|ticket|card)|"
            r"(?:back +up|go +back|move +back) +(?:one|a|[0-9]+) +(?:line|row|step|entry)s?|"
            r"(?:the +)?(?:order|sequence|range|list|scope|schedule) +(?:has +)?(?:changed|was +wrong))\b)",
    revised=_CUT + r"(?:(?:actually|sorry|no|oops) *,? +)?"
            r"(?:(?:i|we) +(?:really +|actually +)?mean(?:t)? +"
            r"(?:(?:the|those|two|pair|points?|row|step|one|check|number|card|under|on|in|for|at) +){0,6}|"
            r"(?:其实|实际|我|我们|真正|本来|要|想){0,5}(?:指|问|说|查|看|抄)的是 *)$",
    historic=r"(?:刚才|本来|原来|之前|先前|上次|先写|早先|\b(?:earlier|originally|previously|yesterday|last +time)\b)",
    contrast=_CUT + r"(?:but +|however +|但(?:是)?|不过)(?=[^,;。?!]{0,60}(?:是|为|\b(?:is|are|need|want)\b) *$)",
    withdrawn=r"^ *(?:这(?:一)?(?:项|行|条|步))?(?:先|暂时|这次|本次)?(?:不用了|作废了?|取消了?|不[列看查算]了)"
              r" *(?=$|[,;。!]|[.](?= |$))",
    # Order labels describe already named rows, never additional rows.
    ordinalLabel="(" + _SLOT + r") *(?:(?:" + _DRAFT + r"|用|是|填|写|为|查|做|测|[:=]|"
                 r"is|uses?|was|should +be) *)?(?=" + CODE + ")",
    wholeRun=r"(?:从|由) *(?:这" + _NUMBER + r"步的?)?(?:第一|首)(?:步|项|行)"
             r" *(?:就|开始|起|一直|始终|夹住?|按住?|压着?|固定|不动|保持|留着){0,5}到(?:最?后|末)(?:一?[步项行])?"
             r"|\bfrom +(?:the +)?first +(?:step|check|row|one) +(?:all +the +way +)?(?:to|through|until) +"
             r"(?:the +)?last(?: +(?:step|row|check|one))?\b",
    runCount=r"(?:这|那|共|全部) *(" + _NUMBER + r") *" + _UNIT_STEP + r"|\b(?:these|those|all) +(" +
             _WIDTH + r")(?: +(?:steps|rows|checks|entries|tests)\b|(?= *[,.?!;]|$))|\b(both) +(?:checks|steps|rows)\b",
    abbreviated="(" + CODE + r")((?:" + _SEP + r"(?:# *)?" + _BARE + r")+)",
    bareBefore=r"(?<![a-z0-9_.])" + _BARE + _SEP + CODE,
    partial=CODE + r"(?:" + _SEP + r"(?:[pw]\b(?!" + FAMILY_ZH + "|" + FAMILY_EN +
            r")|#|[0-9]|第? *[一二三四五六七八九十](?![个步项条行共起样]))|"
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
    # In a trailing status predicate the object precedes the verb. This
    # exemption never consumes an address or a following exclusion target.
    stateTail=r"(?:跳过|略过|跳测|空着|空白|未填|没填|留空|未测|没测|有通断值|有实测值|不符|相符|异常)"
              r"(?:的|记录|步骤|读数|行|项|条){0,3}(?:均|都|一律|全部)?(?:先|暂时)?排除 *$",
    moreExcluded=r"^(?:" + _SEP + r"(?:#|[0-9]|第|[pw]\b|[a-z]+ *[0-9])| *(?:到|至|[-‐‑‒–—~〜]|\.{2,}|through|thru|to\b))",
    negative=r"(?:不要|不必|不用|别|未|不|\b(?:not|never|don't)) *$",
    collection=r"记录|读数|实测|填报|测量|步骤|异常|哪些|所有|全部|"
               r"\b(?:list|all|which|every|readings?|entries|results?|measurements?|mismatches|failures?|checks?|steps?|rows?)\b",
    span=r"^ *(?:起?(?:一直)?[到至]|[-‐‑‒–—~〜]|\.{2,}|(?:through|thru)(?: +to)?|to|up +to(?: +and +including)?) *$",
    transit=r"^ *(?:to|到|至) *$",
    incomplete=r"^ *(?:(?:(?:through|thru)(?: +to)?|to|up +to(?: +and +including)?)\b|起?(?:一直)?[到至]|[-‐‑‒–—~〜]|\.{2,}) *(?:$|,|#? *[0-9]|[pw] *#? *(?:$|,))",
    unanchored=r"(?:第|倒数第?) *" + _NUMBER + r" *个? *" + _UNIT_STEP +
               r"|\b(?:" + _INDEX + r" +(?:check|entry|row|step)|(?:check|row|step) +#? *[0-9]+)\b",
    omit=r"(?:不含|不要查|不查|略过|跳过|排除|除去|别看|不包括|去掉|除了?|剔除|"
         r"\b(?:except(?: for)?|exclude|excluding|not|without|skip|omit|leave out|ignore)(?: +step)?) *$",
    netName=r"(?:@|网名|信号|网络|\b(?:net|signal) +) *$",
    explicit=r"(?:步骤|检查项|第|\b(?:step|row|check) +) *$",
    switch=r"(?:切换|直接跳|跳转|换档|换挡|转接|跳|换) *(?:从|由)? *$|"
           r"\b(?:(?:switch|jump|transition)(?:ing|ed)?|skip(?:ping|ped)?|(?:mov|chang)(?:e|ing|ed)) +(?:from +)?$",
    go=r"\bfrom +$|(?:直接|接着)?从 *$",
    stationary=r"共[用有同]|保持|不[用必需]?[挪动换松抬]|原地|按住|固定|[压夹按]着|(?:一直|始终)[压夹按]|留在|"
               r"\b(?:common|shared|stationary|fixed|in place|stay|without moving|"
               r"(?:leave|keep|hold) +(?:(?:the|a|one|same|either|my|other|first|second|black|red) +){0,4}"
               r"(?:tip|probe|lead|contact|pad|pin))\b",
    interval=r"范围|起止|区间|逐[条行项步]|为止|含首尾|两头都算|\b(?:inclusive|range|every +(?:row|step|check))\b",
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
                     r"unfilled|mismatches|failures|supplemental|extra|additional|supplementary|[pw][- ](?:rows|checks|steps|entries|series))\b|"
                     r"(?:忽略|不查|别查|别看|不看|先不看) *(?:补测|额外|跳过|已跳过|空白|留空|未填|没填|隔离|同网|[pw] *(?:组|系列|开头|类|行))|"
                     r"(?:先|暂时)?不(?:用|要)?(?:再|另)?(?:加[入上]?|添加|带上?|计入|列入|纳入|算上?) *[pw] *(?:组|系列|开头|类|行|步骤|检查项))",
    extras=r"(?<![不未])(?:包含|包括|含|算上|加上) *(?:" + _EXTRA + r")|(?:补测|额外核查|额外检查)(?:也|一并|都)(?:要|算|查|列|含|包括)|"
           r"(?:常规|普通|基本)(?:测项|检查|步骤)?(?:和|与|及|、)(?:补测|额外|附加)|"
           r"\b(?:include[sd]?|including|with|plus|and) +(?:the +|all +)?(?:" + _EXTRA_EN + r")\b|"
           r"(?:全部|所有)(?:的)?(?:隔离|跨网)|常规(?:和|及|与|、)补测|"
           r"\ball (?:the )?(?:isolation|cross[- ]net)\b|\bincluding (?:the )?(?:" + _EXTRA_EN + r")\b",
    extraOnly=r"(?:" + _EXTRA + r") *(?:的)?(?:" + _CROSS + r"|" + _SAME + r")|"
              r"\b(?:" + _EXTRA_EN + r") (?:isolation|cross[- ]net|continuity|same[- ]net)\b",
    extraRows=r"(?:" + _EXTRA + r")(?:" + _ROW + r"|组|系列|区|栏)|(?:的|只看|只查|仅看|仅查|仅|额外|那条|这条|所有|全部|"
              r"同网|隔离|跨网) *补测|"
              r"\b(?:" + _EXTRA_EN + r")(?: +[pw])?(?:" + _ENTRY + r"| +only\b)",
    regular=r"(?:常规|普通|标准|基本)(?:的)?(?:" + _CROSS + r"|" + _SAME + r"|" + _ROW + r"|组|系列|区|栏)" +
            r"|\b(?:regular|ordinary|normal|standard)(?: +[pw])?(?: (?:isolation|cross[- ]net|same[- ]net|continuity)\b|" + _ENTRY + r")",
    noExtras=r"(?:不[含算加]|不包括|不包含|排除|除去|去掉|非|不要|别带上?) *(?:" + _EXTRA + r")|除补测外|"
             r"\b(?:omit|exclude|without|excluding|except(?: for)?|no|leave out|ignore|ignoring|not including|not) +(?:the +|all +)?(?:" + _EXTRA_EN + r")\b",
    kindList=r"(?:" + _SAME + r"|" + _CROSS + r"|补测)(?:" + _ROW + r")? *(?:与|和|及|以及|或|、) *"
             r"(?:常规)?(?:" + _SAME + r"|" + _CROSS + r"|补测)|"
             r"\b(?:same[- ]net|continuity|isolation|supplemental)(?:" + _ENTRY +
             r")? +(?:and|or) +(?:same[- ]net|continuity|isolation|supplemental)\b",
    rowNet=r"(?<![a-z0-9_+./@#-])[a-z0-9_+./#-]{2,64}(?![a-z0-9_+./@#-])|接地|地网|地线|屏蔽网|屏蔽线",
    netSuffix=r"^ *(?:的|网络?|信号)? *(?:常规|补测|同网|导通|隔离|跨网|额外|补充|附加)",
    netPrefix=r"(?:网名|信号|网络|@|\b(?:for|on|involving) +(?:the +)?(?:(?:net|signal) +)?) *$",
    rowContext=r"^(?:all|board|plan|sheet|worksheet|table|log|file|records?|readings?|mismatches?|errors?|failures?|rows?|checks?|entries|steps?|tests?)$",
    scopeContext=r"^(?:exclude|it|them|these|this|that|those|the|each|pairs?|checks?|tests?|links?|entries|rows?|steps?)$",
)


def matches(rule, text, spoken=None):
    return bool(re.search(PATTERNS[rule], text, FLAGS) or
                spoken and re.search(spoken[rule], text, FLAGS))


def _rank(label, count):
    from .lookup import _number
    rank = re.search(PATTERNS["editIndex"], label, FLAGS)
    if rank:
        if matches("editLast", rank[0]):
            return count
        if matches("editMiddle", rank[0]):
            return count // 2 + 1 if count % 2 else 0
        num = "1" if rank[0] == "首" else _number(rank[0])
        if num.isascii() and num.isdigit() and len(num) < 8:
            return int(num)
    return 0


def amend_steps(words):
    """Apply a named or ordinal substitution in place, without inventing a step.

    Only a contiguous, duplicate-free list can be edited by position. Each pass
    consumes one directive, so several changes retain the original order.
    """
    from . import lookup, subject
    held = set()

    def locate(label, keys):
        if matches("editTarget", label):
            key = lookup.step_id(label)
            return keys.index(key) if key in keys else -1
        return _rank(label, len(keys)) - 1

    def conflicts(label, keys, at):
        if matches("heldEnds", label):
            return at in (0, len(keys)-1)
        if matches("heldGroup", label):
            from .plan_query import _number
            width = _number(re.search(PATTERNS["heldCount"], label, FLAGS)[0])
            if not width.isascii() or not width.isdigit() or len(width) >= 8:
                return True
            width = int(width)
            if not width:
                return True
            if matches("heldRest", label):
                return width != len(keys)-1
            distance = len(keys) - 1 - at if matches("heldTail", label) else at
            return width > distance
        names = lookup.STEP_WORD.findall(label)
        return any(not 0 <= (pos := locate(t, keys)) < len(keys) or pos == at for t in names or [label])

    while True:
        edits = [(m, k) for k in ("edit", "editReverse", "editInstead", "editError", "replaces")
                 for m in re.finditer(PATTERNS[k], words, FLAGS)]
        if edits:
            if matches("heldAll", words):
                raise BoardError("同时要求保留全部步骤和替换其中一项，请核对编号")
            # Confirmations such as "keep the first" must be true of the
            # amended list, but do not add a duplicate operand to it.
            keep = next((m for m in re.finditer(PATTERNS["held"], words, FLAGS)
                         if lookup.STEP_WORD.search(words[:m.start()])), None)
            if keep:
                held.add(next(t for t in keep.groups() if t))
                words = subject._splice(subject._before(words, keep), words[keep.end():])
                continue
        for edit, rule in sorted(edits, key=lambda p: p[0].start()):
            base, tail = subject._before(words, edit), words[edit.end():]
            notice = re.search(PATTERNS["editNotice"], base, FLAGS)
            labels = []
            if notice:
                labels.append(next(t for t in notice.groups() if t))
                base = subject._before(base, notice)
            source = re.match(PATTERNS["editSource"], tail, FLAGS)
            if source:
                labels.append(source[1])
                tail = tail[source.end():]
            members = list(lookup.STEP_WORD.finditer(base))
            old, new = (t for t in edit.groups() if t)
            if rule in ("editReverse", "replaces"):
                old, new = new, old
            # A comma followed by another complete assignment separates
            # two edits. A second replacement value on its own is ambiguous.
            if (matches("editQuestion", tail) or (matches("editMore", tail) and
                    not any(m.start() == len(words) - len(tail) for m, _ in edits))):
                raise BoardError("一个步骤只能替换为一个确定的编号，请核对列表")
            if not members:
                if labels or held or not matches("editTarget", old):
                    raise BoardError("更正的步骤缺少原始列表，请给出完整步骤编号")
                words = base + " " + new + tail
                break
            keys = [lookup.step_id(m[0]) for m in members]
            at = locate(old, keys)
            if (not 0 <= at < len(keys) or len(set(keys)) != len(keys) or
                    matches("abbreviated", base) or any(locate(t, keys) != at for t in labels) or
                    any(conflicts(t, keys, at) for t in held) or
                    lookup.step_id(new) in keys[:at] + keys[at+1:] or
                    any(not matches("editJoin", base[a.end():b.start()]) for a, b in zip(members, members[1:]))):
                raise BoardError("步骤列表或替换位置不明确，请逐项写出更正后的完整编号")
            item = members[at]
            words = subject._splice(base[:item.start()] + new + base[item.end():], tail)
            break
        else:
            if matches("badEdit", words) or matches("incompleteEdit", words):
                raise BoardError("步骤替换尚不明确，请直接给出要核对的编号列表")
            # A correction directly attached to the last operand in a
            # continuing list has a single local antecedent.
            refs = list(lookup.STEP_WORD.finditer(words))
            if len(refs) > 2:
                a, b, c = refs[-3:]
                if matches("editJoin", words[a.end():b.start()]) and matches("selfEdit", words[b.end():c.start()]):
                    if (any(lookup.step_id(t[0]) == lookup.step_id(c[0]) for t in refs[:-2]) or
                            matches("editQuestion", words[c.end():])):
                        raise BoardError("更正后的步骤重复或不明确，请核对计划")
                    return words[:b.start()] + words[c.start():]
            return words


def step_scope(words):
    """A family heading alone can be the subject of a canceled request."""
    from . import lookup, row_scope, plan_query
    return (lookup.STEP_WORD.search(words) or row_scope._has("prefix", words) or
            matches("extraRows", words) or matches("regular", words) or
            re.search(plan_query._RULES["position"], words, FLAGS))


def active_steps(words):
    """Distinguish a revoked request from a corrected argument of the same request."""
    from . import lookup
    items = list(lookup.STEP_WORD.finditer(words))
    if items and matches("withdrawn", words[items[-1].end():]):
        raise BoardError("最后一个步骤已撤回，请明确写出保留的编号")
    # A canceled request can have just a family heading and no individual
    # identifiers. Never retire an earlier scope on a bare "wait" or "only".
    resets = [m for rule in (PATTERNS["restart"], RESTART)
              for m in re.finditer(rule, words, FLAGS)]
    for marker in sorted(resets, key=lambda m: m.end(), reverse=True):
        before = words[:marker.start()]
        after = words[marker.end():].lstrip(" .,;:。!?")
        if not step_scope(before) or not step_scope(after):
            continue
        if matches("editQuestion", words[marker.end():]):
            continue
        return after
    for i in range(len(items)-1, 0, -1):
        old, new = items[i-1:i+1]
        before, gap, tail = words[:old.start()], words[old.end():new.start()], words[new.end():]
        if matches("withdrawn", gap) and len({lookup.step_id(t[0]) for t in items[:i]}) == 1:
            cancel = re.search(PATTERNS["withdrawn"], gap, FLAGS)
            if lookup.step_id(old[0]) == lookup.step_id(new[0]):
                raise BoardError("撤回与保留的步骤相同，请明确需要的编号")
            # Keep the intervening family requirement if there was a repeated cancellation.
            return (words[items[0].end():old.start()] + gap[cancel.end():] + words[new.start():]).strip()
        repair = re.search(PATTERNS["revised"], gap, FLAGS)
        if not repair and matches("historic", words[:new.start()]):
            repair = re.search(PATTERNS["contrast"], gap, FLAGS)
        adjacent = matches("adjacent", gap)
        if len(items) > i+1 and matches("editJoin", words[new.end():items[i+1].start()]):
            adjacent = adjacent or matches("newList", gap)
        if not (repair or adjacent):
            continue
        if matches("editQuestion", tail) or (i > 1 and len(items) == i+1 and matches("span", words[items[i-2].end():old.start()])):
            raise BoardError("更正的步骤或范围尚不确定，请写出完整列表")
        if adjacent and matches("draft", before):
            return before + words[new.start():]
        if i > 1 and len(items) == i + 1:
            raise BoardError("请明确需要替换哪个步骤，或列出全部新编号")
        if i == 1 and len(items) == 2 and not (repair and gap[:repair.start()].strip()):
            return before + words[new.start():]
        return words[new.start():]
    return words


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
    words = re.sub(plan_query._RULES["position"], " ", words, flags=FLAGS)
    families, omitted = set(), set()
    for m in re.finditer(row_scope.RULES["prefix"], words, FLAGS):
        both = row_scope._has("sharedPrefix", words[:m.start()])
        group = {"".join(m.groups("")).upper()}
        if both:
            group.add(both[1].upper())
        negative = row_scope._has("noFamily", words[:both.start() if both else m.start()])
        (omitted if negative or row_scope._has("familySuffix", words[m.end():]) else families).update(group)
    if omitted & families:
        raise BoardError("同一组步骤同时被指定和排除，请核对计划范围")
    join, isolate = matches("joinRows", words), matches("isolation", words)
    include = matches("extras", words) or matches("bothFamilies", words)
    exclude = matches("noExtras", words)
    extra = not (include or exclude) and (matches("extraOnly", words) or matches("extraRows", words))
    regular = exclude or matches("regular", words) and not matches("bothFamilies", words)
    if join and isolate or extra and regular or matches("kindList", words):
        raise BoardError("请分别指定各类检查的步骤或点对，避免混用不同的读数")
    if not (join or isolate or extra or regular or families or omitted):
        return ids
    if broad and isolate and not (include or extra or families or omitted):
        regular = True
    net = _row_net(re.sub(row_scope.RULES["prefix"], " ", words, flags=FLAGS), doc) if broad and not ids else None
    bank = {row["id"]: row for row in doc["plan"]["steps"]}
    result = []
    candidates = bank if broad and not ids else ids
    for ident in candidates:
        row = bank[ident]
        if ((families and ident[0] not in families) or ident[0] in omitted or (net and net not in row["nets"]) or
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
        if not pads and matches("unanchored", text):
            raise BoardError("步骤序号缺少所属系列，请写出带 P 或 W 的编号")
        return text
    families = {m[0][0].upper() for m in tokens}

    def expand(m):
        if len(families) != 1 or pads or matches("pinOrCount", text[m.end():]):
            raise BoardError("省略的编号可能属于不同步骤或焊盘，请逐个写出完整编号")
        return m[1] + re.sub(r"(?:# *)?[0-9]+", lambda n: m[1][0]+n[0], m[2])

    result = re.sub(PATTERNS["abbreviated"], expand, text, flags=FLAGS)
    # A position labeling a full ID can be checked against the list. Never
    # convert a relative position by itself to a row of the plan.
    def checked_label(m):
        pos = len(re.findall(CODE, result[:m.start()], FLAGS)) + 1
        if _rank(m[1], len(tokens)) != pos or len(tokens) < 2 or len(tokens) != len(re.findall(CODE, result, FLAGS)):
            raise BoardError("步骤顺序与编号列表不符，请逐项列出需要检查的完整编号")
        return " "

    checked = re.sub(PATTERNS["ordinalLabel"], checked_label, result, flags=FLAGS)
    if len(tokens) > 1 and matches("stationary", checked):
        checked = re.sub(PATTERNS["wholeRun"], " ", checked, flags=FLAGS)
    compact = re.sub(CODE, "P0", checked, flags=FLAGS)
    if (matches("relative", checked) or matches("partial", compact) or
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
    from . import row_scope
    checked = re.sub(row_scope.RULES["prefix"], "family", rest, flags=FLAGS)
    if matches("badExclude", re.sub(PATTERNS["stateTail"], " ", checked, flags=FLAGS)):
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
                start[0] != ident[0] and matches("go",prefix) and matches("stationary",text)
                and not matches("interval", text))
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
    if result and (matches("stationary", text) or matches("common", text)):
        from .plan_query import _number
        for count in re.finditer(PATTERNS["runCount"], text, FLAGS):
            if _number(next(t for t in count.groups() if t)) != str(len(result)):
                raise BoardError("共用表笔的步骤数与所列编号不符，请核对步骤范围")
    return list(result)


def replaced_range(words):
    """Only a complete old interval can be superseded by another interval.

    An individual withdrawn row or any explicit exclusion remains binding,
    even when a later range would otherwise pick it up as an interior row.
    """
    from . import lookup
    items = list(lookup.STEP_WORD.finditer(words))
    if len(items) != 4 or matches("exclude", words) or matches("omitClause", words):
        return 0
    a, b, c, d = items
    if (matches("span", words[a.end():b.start()]) and matches("span", words[c.end():d.start()])
            and matches("restart", words[b.end():c.start()]) and
            not any(matches("omit", words[:m.start()]) for m in (a, b))):
        return b.end()
    return 0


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
