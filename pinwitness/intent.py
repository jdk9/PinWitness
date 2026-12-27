"""Small bilingual kernel classifier. Reads packaged examples, never user files."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
from importlib.resources import files
import json
import math
import re
import unicodedata

from .native import BoardError
from . import bench

LABELS = ("changes", "probes", "log", "coverage", "other")
# The model stores signed coefficients. Scores are not probabilities.
RIDGE = 0.10
KERNEL_WEIGHTS = (.20, .05, .65, .10)
HAN_WEIGHTS = ((1, 1.), (2, .75), (3, .35))
SCALE = 1000000
MIN_SCORE = 0.125
MIN_GAP = 0.025
HAN = re.compile("[\u3400-\u9fff]")
STOP = frozenset("the it for is are an in of and to at on from do we this".split())
IGNORE = ("我不想看", "先不说", "先放一边", "抛开", "我不是问", "我不关心", "我不想知道",
          "别再提", "先不算", "不关心", "暂时忘掉", "忘了刚才", "刚才说错", "先跳过", "先不提",
          "没问", "没在问", "我没问", "我没在问", "不用查谁", "不必查谁", "不用找谁", "不问谁", "不查人",
          "forget my request", "forget what ", "cancel that", "never mind my", "ignore my last",
          "不找谁", "我不找谁", "没问谁", "先不追究", "不用追究", "not a list of ", "not the number of ",
          "别拿模拟", "别拿练习", "别用模拟", "不按模拟",
          "i'm not looking for", "i am not asking", "not interested in", "i didn't mean",
          "不要告诉我", "先不考虑", "不用告诉我", "我不问", "暂时不问", "跳过表笔",
          "i already know", "set aside", "setting aside", "don't tell me", "put aside",
          "i haven't measured", "i have not tested", "before i measure", "先别管", "先不管", "不必考虑", "先不看", "不用考虑", "无须考虑", "不用理", "不想听", "别给我", "不用报", "别报", "不论", "别提", "先别说", "不要提", "不在乎", "不需要知道", "别管", "别说", "不考虑", "不看", "不是问", "不问", "不管", "不要看", "忽略", "先不",
          "我知道", "暂时别", "不用看", "不用给", "不需要", "不用说", "已知道", "不谈", "不要说",
          "ignore", "ignoring", "i know", "not asking", "regardless of", "disregard", "never mind", "forget the", "leave out", "irrespective of")
FOCUS = ("我想问的是", "回答我", "现在问", "想问", "只问", "先问", "就问", "我问的是", "真正要问", "只想知道", "只想看",
         "i just want to know", "what i need is", "what i really need to know is")
# A reset must start a clause. "That result is wrong" and "not closed"
# remain ordinary evidence. A replacement containing only an identifier
# inherits the earlier predicate, so it cannot reset the topic on its own.
# This focus view is never used to decide whether a board is isolated.
RESTART = (
    r"(?:^|[。！？,，;；?!:…—–]|[.](?![0-9])| -- )\s*"
    r"(?:(?:呃|等一下|等下|哦|噢|啊|等等|打住|抱歉|不好意思|对不起)[,，\s]*)?"
    r"(?:不对(?:不对)?|算了|(?:刚才|前面|之前|原来)?(?:我)?(?:问错了|问偏了|问岔了|跑题了|说偏了|说错了|说反了|搞反了|说岔了|记岔了|弄错了|口误|笔误)|"
    r"(?:我)?(?:改口|更正)(?:了|一下)?|"
    r"(?:(?:上|前|这|那)|(?:刚才|前面)(?:这|那)?)(?:一)?(?:句|条|个问题|个要求|个|次提问)(?:话|问题|要求)?(?:先|都|我)?"
    r"(?:作废|取消|撤回|不算了?|别管了?|别答了?|先不答了?)|"
    r"(?:我|我们)?(?:换[一]?个(?:问题|问法|说法)|重新问(?:一遍)?|改问|重来|再问一次)|"
    r"(?:(?:sorry|wait|actually|hold on|no|on second thought|oops)[, ]+)?"
    r"(?:no(?=, *(?:i(?:'m| am)|we(?:'re| are)) +(?:mak|draw|creat|draft|fill|design|prepar|writ|check|review|look)[a-z]*\b)|"
    r"(?:scratch|strike|cancel|withdraw|disregard|forget|drop|retract|ignore|never mind) "
    r"(?:that|this|it|(?:the |my |our )?(?:preceding|prior|first|previous|last|earlier) (?:one|part|request|question|sentence|bit))|"
    r"(?:let (?:me|us)|let's|can (?:i|we)|i'll|we'll) (?:start (?:again|over)|rephrase(?: that)?|ask (?:that again|another question))|"
    r"(?:i|we) (?:(?:asked|typed|read|used|picked|chose|repeated|wrote|copied)|(?:was|were|am|are) "
    r"(?:looking at|reading|copying|quoting|holding|using)) (?:the |a )?wrong "
    r"(?:question|term|word|name|noun|phrase|source|column|line|ticket|sheet|label|slip|card|page|drawing|work order)|"
    r"(?:(?:that's|that is|that was|it's|it was) (?:the )?(?:wrong|other|opposite) "
    r"(?:end|part|half|side|row|copy|pair|set|page|column|edge)(?: (?:of|on) (?:the |my |this )?[a-z-]+)?)|"
    r"(?:i|we) (?:misspoke|misread (?:that|it|(?:the |a |my )?(?:second |first |last )?(?:label|word|column|line|question|tag)))|"
    r"(?:my|our) mistake|on second thoughts?|correction|that(?:'s| is) (?:the )?wrong (?:source|question|term|word)(?: for [a-z ]{1,26})?))"
    # Leave the boundary for a second adjacent correction.
    r"(?=$|[。！？,，;；?!:.…\s])"
)
NEW_REQUEST = (
    r"(?:请|帮我|替我|查|问|要|核对|看|判断|给|写|报|交代|告诉|列|找|比较|统计|比对|对比|应该|应当|还是|是不是|是否|还有|什么|哪|怎么|多少|几|能否|有没有|一样|吗|呢|么|谁|"
    r"([\u3400-\u9fff])不\1)|"
    r"(?<![a-z])(?:who|what|why|which|when|how|where|is|are|was|were|did|do|does|can|could|should|would|"
    r"need|want|tell|provide|use|compare|show|give|explain|check|find|locate|list|read|count|identify|report|verify)(?![a-z])"
)
UNIT = r"(?<![a-z0-9])[0-9]+(?:[.][0-9]+)?\s*(?:[kωμ]|[kmg]?hz|[kmun]?[favw]|ohms?)(?![a-z0-9])"
DEFERRED = (r"^(?:please )?(?:leave|keep) .{1,73} (?:out|out of (?:this|it)|aside)\.?$|"
            r"^(?:真实|模拟|实测|演练|实际|试验|练习|预期|设计|测量|读数|记录|结果|计划|操作)"
            r"[^，。?!,]{0,22}(?:(?:先|暂时)?(?:遮起来|遮住|遮着|放一边|不管|不问|别看|不用算|不用报|不考虑|不必看)|我看过了)$|"
            r"(?:先放放|先搁着|不用再看|我清楚|我已知道|我(?:早就|已经|都)?知道了|不必回答|"
            r"(?:等会|待会|一会儿|回头|晚点|以后|随后|稍后)(?:儿|再)?(?:再说|说|给|填|报|补|发|讨论|处理))$|"
            r"^(?:i|we) (?:named|mentioned|typed|copied|quoted|read|read out|circled|marked|noted|wrote|selected|said|called out) "
            r".{1,78} (?:by mistake|in error|accidentally)$|"
            r"^(?:the |my |our )?(?:supervisor|reviewer|inspector|technician|foreman) "
            r"(?:flagged|marked|circled|highlighted|crossed out|struck out|underlined|mentioned) [^?]{1,50}$|"
            r"^(?:before|while|when|as) (?:i |we )?(?:sign(?:ing)? off|check(?:ing)?|verify(?:ing)?|copy(?:ing)?) "
            r"(?:on )?(?:a |my |our |the |this )?(?:copy|entry|transcript(?:ion)?|handover|worksheet|log|logbook|report)$|"
            r"^(?:把|将)?(?:刚才|本次|这次|当前|实际|现有|实测|已有)?(?:的)?(?:读数|记录|结果|计划|图纸|图纸要求|预期|实测)"
            r"(?:先|暂且|暂时)?(?:搁|撇|放|丢)(?:在|到)?(?:旁边|一边|一旁)$|"
            r"^(?:on|in|for|updating|filling in) (?:the |this |a |our |my )?"
            r"(?:tip|probe|needle|fixture|jig)[ -](?:wear|life|maintenance|usage)(?: (?:sheet|log|report|table|budget|estimate))?$|"
            r"^(?:我|我们)?(?:在|要|正)?(?:估|核|预|计|结|统)?算(?:针床|针尖|探针|夹具|表笔)?(?:的)?(?:寿命|磨损|损耗)"
            r"(?:的?时(?:候)?|用的)(?:两[列边头]|红黑|两种|两个|正反)?(?:都|也)?(?:得|要|想|会|需)?(?:算|计入|考虑|统计|计数|算上)?$|"
            r"^(?:to|in order to) (?:estimate|plan for|account for|track|budget for) "
            r"(?:the )?(?:fixture|tip|probe|needle) (?:wear|life|replacement|lifespan)$|"
            r"^(?:为(?:了|方便)|方便|我想)(?:预估|估算|统计|跟踪)(?:针床|针尖|探针|夹具)(?:磨损|寿命|损耗)$|"
            r"^(?:leave|save|keep|park|put) .{1,64} (?:for later|for tomorrow|aside|on hold|to one side)$|"
            r"^not (?:the )?(?:repairs?|rework|repinning|assembly|faults?|remediation|costs?|pricing|timing)$")
UNAVAILABLE = frozenset(("attribution", "cause", "actuation", "instrument", "geometry", "circuit",
                         "provenance", "performance"))
OUTSIDE = UNAVAILABLE | frozenset(("rating", "catalog", "dimensions", "external", "conclusion", "live"))
CODE = r"(?<![a-z0-9_])[pw] *#? *[0-9]+(?![a-z0-9_]|\.[a-z0-9])"
# A local correction supplies an argument to an earlier predicate. A new
# question in the same correction still has its own predicate and wins.
AMENDMENT = (
    r"^\s*[,.:，。：—–-]*\s*(?:(?:to|for|of) (?:the |my )?(?:(?:first|last|second|third|fourth|middle|final|next|other) )?"
    r"(?:item|reference|entry|code|number|id|step|identifier|one|point|pad|pin)(?: only)?[,.: ]+)?"
    r"(?:please )?(?:(?:use|read|make (?:that|it)|substitute|take|replace|swap(?: in)?) |"
    r"(?:请|把|将|改用|用|换成|换为|改成|改为|应该是|应为|是|要|换|写成|念成|指的是) *)"
    + CODE + r"(?:(?:\s+(?:in place of|instead of|rather than|for|with|not|over|and keep|and|to)\s+"
    r"|\s*(?:替代|代替|换为|换成|而非|不是|和|改为|改成|、)\s*)" + CODE + r")?"
    r"(?: instead| please| only| here|就好|即可|就行)?[ .。,，!！]*$")
OUTCOME = (r"(?<![a-z])(?:result|results|outcome|status|record|passed|pass|checked|correct|right|done)(?![a-z])"
           r"|实测|填了|读数|结果|状态|进度|测了|对了吗|是否通过|做了没")
EXPECTED = r"预期|应当|应该|理当|按设计|该(?:读|响|通|断|叫|有|测|是)|(?<![a-z])(?:should|expect|expected|supposed|ought|prediction)(?![a-z])"
OBSERVATION = (r"实测|实际|已测|测了|量了|刚才|刚刚|记录|日志|这次|上次|输[入出]表|填|回传|抄|上报|交接|"
               r"结果[和与跟为是]|结果.{0,4}(?:反|错|不|却)|本该|不该|可是|却|反而|居然|[不没]符|不一致|"
               r"(?<![a-z])(?:record(?:ed|s)?|logged|log|actual(?:ly)?|observed|reported|marked|"
               r"tested|measured|saved|entered|failed|gave|got|did|was|were|turned out|ended up|but)(?![a-z])")
FUTURE = r"(?:量|测|读)(?:到|出|出来)?[后时]?(?:该|应|会)|应[该当]?(?:读|量|测|显示)|该(?:测|读)到|预期(?:读数|结果)|expected (?:reading|result)|should .{0,20}(?:read|show|hear|indicate)"
CONTEXT = frozenset(("signal", "map", "contact", "net", "point", "job"))

# Retrieval uses no topic, class coefficient or predicted label. Coordinates and
# identifiers alone are weak matches. Preserve the original physical context
# even when question focus drops a clause that precedes the actual request.
MATCH_WEIGHT = {**dict.fromkeys(CONTEXT | {"address","pairAddress","step","pair","code"}, 1),
                **dict.fromkeys(OUTSIDE | {"outside"}, 40),
                **dict.fromkeys(("partsFitted","stillFitted","equipmentAttached","notIsolated"), 160)}
MATCH_DEFAULT = 10
MATCH_PERCENT = 30

# An explicit contact is evidence of what is being named, not which page
# to open. Share the feature across arbitrary designators and pad numbers.
ADDRESS = (r"(?<![a-z0-9_])(?:(?!v[0-9])[a-z]+[0-9]+(?:[.:#@][a-z0-9_]+|"
           r"\s*(?:的?第? *[一二三四五六七八九十0-9]+ *[脚号针]|(?:引脚|脚|针|针脚|焊盘) *[0-9]+)|"
           r"(?:'s)? +(?:pins?|contacts?|terminals?|pads?) +#?[a-z0-9]+)|"
           r"(?:pins?|contacts?|terminals?|pads?) +#?[a-z0-9]+ +(?:on|at|of|for) +[a-z]+[0-9]+)(?![a-z0-9_])")


# Evidence roles shared with the browser. They describe what the question points at,
# independently of the board names, target step, signal number or expected topic.
# Keep the expressions in the common subset of Python re and JavaScript RegExp.
ROLES = {
    # Ask for the value of a verdict field vs. draw a real-world conclusion.
    "conclusion": r"判定是(?!什么(?:$|[ ?？。]|呢|呀|啊))",
    "assignment": r"(?<![a-z])(?<!work )(?<!job )(?<!service )order(?![a-z])",
    "job": CODE,
    "address": ADDRESS,
    "pairAddress": ADDRESS + r".{0,72}?" + ADDRESS,
    "lineage": (
        r"原标|早(?:期|先|些时候)|起初|上一张|一直(?:都)?是|从一开始|由来|沿革|旧名|改用|改名|迁移|对调|调位|调换|"
        r"改(?:前|后)|新老|前后两|两张|(?:两|哪[个一]?|上个|当时那|首|第[一二三])(?:个)?(?:版|稿)|"
        r"(?:重画|改线|重新布|重布|改板|改动|修订|升版|更新|迭代|变更|换板)(?:后|以后|之前|前|版)|"
        r"(?<![a-z])(?:first|previous|prior|earlier|old|original|older|initial|latest|later|both) "
        r"(?:artworks?|prints?|assignments?|schematics?|drawings?|releases?|layouts?|lots?|maps?|diagrams?|"
        r"runs?|revisions?|versions?|netlists?|wirings?|pinouts?|designs?|hardware|batches?)(?![a-z])|"
        r"(?<![a-z])(?:old and new|then and now|still (?:a |the |both )?(?:grounded|on|the same|carry|"
        r"wired|tied|assigned|called|vacant|mapped|clock|data|a supply)|"
        r"remains? (?:at|on|a|the)|always (?:been|on|assigned)|(?:revision|pin|connection|assignment) history|"
        r"(?:after|through|since) (?:the |our |a |last )?(?:update|release|re-route|reroute|rerouting|"
        r"layout|redesign|redraw|edit|change|respin)|relabel(?:led|ed)?|reassigned|kept (?:the|their)|"
        r"which (?:drawing|revision|version|release)|replaced|retired|relocated|across (?:revisions|releases|versions))(?![a-z])"),
    "assignmentUse": (
        r"(?:几|多少)(?:回|遍|下|处|行|次)(?:接触|落点|点测|出场|操作)|"
        r"(?:涉及|关联|占用|用到|轮到|分到|安排|包括|挑出|出现|要碰|参与|会用|派上|用上).{0,14}(?:计划|工序|检查|项目|步骤|"
        r"任务|条目|接触|步骤号|几[步行回次]|多少)|各自.{0,14}(?:用|步骤|任务|占|列表)|分开(?:列|查|报)|"
        r"(?<![a-z])(?:appear(?:s)? in|associated (?:checks|steps)|on (?:the |this )?(?:fixture|contact|pad) list|"
        r"(?:number of|how many|scheduled|planned|list|regular|supplemental) (?:times|visits|touches|operations|checks|"
        r"tasks|contacts|uses|tests|steps|pairs)|break down|workload|probe wear|each pad|separate lists?|"
        r"(?:test|check|inspection|fixture|isolation) (?:sequence|list|schedule|budget|plan))(?![a-z])"),
    "accessRule": (
        r"(?:正反面|工单|治具).{0,10}(?:测|选|用|哪)(?:哪一?|那一)?面|"
        r"(?:板面|治具|下针面|从哪面|正反面|反面|背面|顶面|底面).{0,22}(?:找不到|放不下|没进|不让|筛掉|"
        r"删掉|原因|够不着|扎不到|指定|排除|人为|手动|限制|不在|未选|选错|被挡)|"
        r"(?:没进|未进|缺席|漏掉|没给|被筛|没排|没放|删[掉去]|被划|去掉|没列|被指定|手动|屏蔽|主动|剔除|跳掉)"
        r".{0,30}(?:工装|清单|表|条件|面|范围|列表|不测|焊盘|端子|检查|脚|排除|筛|任务)|"
        r"(?:手动|手工|参数|人为|主动|明确|指定|名单|点名|刻意).{0,6}(?:排除|略去|不查|勾掉|去掉|删除|跳过|删掉|屏蔽|去除|跳掉)|"
        r"(?<![a-z])(?:omitted (?:from|by|on)|omit|exclude|drop(?:ped)? (?:from|off)|filtered out|"
        r"by (?:request|option|choice)|side restriction|selection rule|"
        r"(?:which|what) (?:surface|side|face).{0,60}?(?:fixture|jig|test|orient|plan|accessible)|"
        r"fixture (?:setup|list|restriction|limitation|exclusion)|manually (?:excluded|removed|skipped)|"
        r"other layer|out of reach|from underneath|outside (?:the |this )?(?:pass|scope|plan|selection))(?![a-z])"),
    "contactTest": (
        r"(?<![a-z])where (?:exactly )?(?:can|do|shall|should|would|must|will|could) (?:i|we|you) "
        r"(?:put|place|rest|position|attach|touch|hold|land|set|clip) (?:my |the |our |both |each |a |these |first |second |red |black ){0,3}"
        r"(?:tips?|test leads?|probes?|clips?|needles?)(?![a-z])|"
        r"(?:该|应|设计|规定|预定|是要|按图|图上|原定).{0,15}(?:连通|导通|响|开路|闭合|连上|要通|要断|通路|通断)|"
        r"(?:哪[个一]?两|哪一对|哪两个)(?:脚|孔|触点|测点|接点|端子)|(?:哪一端|夹住|停在|留在|哪儿不动)|"
        r"(?<![a-z])(?:(?:which|what|both|two) (?:two )?(?:ends|contacts|test points|pins|points|pads|terminals)"
        r".{0,45}?(?:touch|probe|land|make up|check|define|use|link|test|together|clip|across|"
        r"p[0-9]+|w[0-9]+)|(?:meter|test) tips?|pin numbers? to touch|"
        r"(?:meant|supposed|intended) to (?:be |have )?(?:continuous|conduct|ring|beep|open|closed|continuity)|"
        r"(?:should|would|supposed to).{0,42}(?:beep|ring|conduct|sound|continuous|continuity|read|open|closed))(?![a-z])"),
    "reportedState": (
        r"填报(?:的|值|情况|结果|数据)|填表情况|填成|写的[是啥]|勾的|勾了|工单上|存档|交回的|勾选值|填反|实际完成|"
        r"没人填|没[人有]?记|还空着|漏[填记]|进度如何|做到哪|测到哪|有[没无]有填|有填过|前班|"
        r"实际读[数到]|登记的|前[一]?班|上[一]?班|操作员.{0,12}(?:填|勾|选|录)|"
        r"(?<![a-z])(?:on file|find in the log|meter entries|actual entries|entered states?|recorded states?|"
        r"saved (?:worksheet|connections|values?|measurements?|state)|observations?|operator enter|written on|"
        r"what (?:did|does) .{0,36}(?:sheet|form|log|write|report|enter)|reported (?:as|open|closed|states?)|"
        r"unfinished (?:rows|checks)|yesterday|last shift|(?:did|do) .{1,25}write down|left (?:it )?blank|"
        r"(?:rows|checks|tests|steps|tasks|measurements|joins|inspections) (?:are |still |are still )?"
        r"(?:left(?! out| off| over| after)|remain(?:ing)?)(?! (?:in|on) (?:the )?(?:board|plan|list|face|side))|"
        r"leave .{0,50} blank|tick(?:ed)? (?:on|off|for)|was .{1,55} marked)(?![a-z])"),
    "provenance": (
        r"(?:整箱|整批|这批|一批|所有库存|仓库里).{0,32}(?:良率|通过率|不良率|报废|坏几|退厂|退货|出货|发货|发出去)|"
        r"(?<![a-z])(?:(?:order|stock|part|ordering|catalogue|catalog|sku|supplier) "
        r"(?:code|number|sku|identifier|id)|(?:batch|lot|carton|shipment|box) .{0,44}"
        r"(?:will|would|likely to|expected to) (?:pass|fail|ship|work|be defective))(?![a-z])|"
        r"批(?:号|次[码号])|追溯[码号]|日期码|印刷号码|条形码|出厂日期|生产日期|原产地|机器编号|品牌|物料编码|"
        r"(?<![a-z])(?:(?:lot|batch|vendor|date|barcode|tracking|manufacturer|traceability|production) "
        r"(?:number|id|code|tag|label)|where (?:was|is) .{0,25} (?:made|built|manufactured)|"
        r"printed on (?:the |this |my )?(?:real |physical |actual )?(?:board|pcb|case|housing))(?![a-z])"),
    "performance": (
        r"(?:传感器|编码器|控制器|电机|驱动器|单片机|采样)(?:的)?(?:分辨率|精度|速度|转速|频率|量程|配置参数|细分值)|"
        r"(?<![a-z])(?:(?:encoder|sensor|controller|adc|motor|dac|servo|driver) (?:resolution|speed|accuracy|gain|settings?|parameters?|frequency|sampling rate)|"
        r"(?:resolution|gain|baud rate|sampling rate|clock frequency) .{0,42}(?:set|configure|program|select|controller|firmware))(?![a-z])|"
        r"丢[包帧字]|误码|溢出|串口速度|字节丢失|带宽|码率|波特|噪声|眼图|串扰|抗干扰|传输[距离速]|"
        r"能传多远|通讯故障|通信故障|防水|防尘|误差率|线能有多长|延时|时钟频率|"
        r"(?<![a-z])(?:waterproof|dustproof|water resistant|ip[0-9]{2}|baud|bitrate|bit rate|packet loss|"
        r"noise (?:source|margin|level)|crosstalk|bandwidth|(?:dropp?ing|drops?|dropped|(?<!meant )missing|losing|lost) "
        r"(?:data|bytes|packets|frames|bits|characters)|(?:bit|framing|parity|uart|bus|packet) errors?|"
        r"overflow(?:ing)?|transmit reliably|timing margin|eye diagram|latency|maximum length|cable length|"
        r"signal integrity|throughput|how (?:fast|far|long) (?!did (?:we|they|you|i) get ).{0,30} (?:run|carry|drive|send|transmit))(?![a-z])"),
    "versions": (
        r"(?:脚|针|线|孔|端子)(?:序|位表|位图|号表|分配表)|"
        r"(?<![a-z])(?:last|current|previous) (?:release|spin|version|revision)(?![a-z])|"
        r"(?<![a-z])(?:keep|reuse|use) .{0,20}(?:loom|cable|harness|wire set)(?![a-z])|"
        r"(?:旧|老|新)(?:孔|针|脚|端子|信号)(?:序|位|表|分配)|"
        r"(?:旧|老|原|前一)(?:图|设计|图纸)|(?:新|改后)(?:图|接法)|"
        r"两(?:张|份)(?:图|图纸|接线图)|换板后|之前的定义|依旧是|照旧|"
        r"(?<![a-z])(?:revised (?:drawing|print|artwork)|last spin|both (?:drawings|prints)|"
        r"earlier (?:harness|cable|loom|layout)|previous (?:iteration|pinout|layout)|first batch)(?![a-z])|"
        r"新老.{0,6}图|新旧.{0,6}图|两块板|挪过|挪了|搬过|搬了位置|老地方|原来的位置|原信号|原线序|还是原(?:位|来)|"
        r"(?<![a-z])(?:wire swaps|wires swapped|last revision|from issue .{1,8} to issue|"
        r"last layout|from the (?:old|first) (?:one|drawing|board)|repinned|crossed wires|switched around)(?![a-z])|"
        r"(?<![a-z0-9])(?:[a-z][0-9]?\s*[板版]|(?:rev(?:ision)?|board|marked|labeled|an|class)\s+[a-z](?![a-z])|"
        r"[b-z]\s+(?:board|revision|card|cable|loom|pin|plug|drawing|module)(?![a-z]))"
        r".{1,110}?(?<![a-z0-9])(?:[a-z][0-9]?\s*[板版]|(?:rev(?:ision)?|board|marked|labeled|an|class)\s+[a-z](?![a-z])|"
        r"[a-z]\s+(?:board|revision|card|cable|loom|pin|plug|drawing|module)(?![a-z]))"
        r"|(?<![a-z])(?:for|to|on) [b-z](?![a-z0-9])|标 ?[a-z].{0,18}标 ?[a-z]|两个版本|前一代|旧板|早期(?:版本|那块)|改过的|重新压|重排|应该改|翻新|新板|换了没|两代|重新分脚|上次(?:叫|接)|最初.{0,8}(?:图|板)|换版|原样|还(?:在|用).{0,6}(?:脚|位)|"
        r"(?<![a-z])(?:before and after|reassigned|after (?:a |the )?(?:change|respin|update|eco)|[a-z] vs [a-z]|relabel|swaps|"
        r"what was .{1,34}now|was .{1,34}now|former order|new (?:purpose|position|pin|terminal|contact|slot|wiring)|early one|previous wiring|repinning|"
        r"remap(?:ped)?|revert|still (?:occupy|carry|land)|swapp?ed places)(?![a-z])"),
    "target": (
        r"设计上(?:通|断|该|应)|按图应该|本应|一根不动|按接线图|"
        r"(?<![a-z])(?:design column|design target|according to (?:the )?(?:drawing|print)|"
        r"correctly (?:wired|connected)|expected indication|instruction sheet)(?![a-z])|"
        r"不挪|用哪两支|哪一端不动|固定.{0,12}(?:另一|哪里)|另一支(?:该|应|要|得)|其余一支|另一笔(?:在|该|应|要)|"
        r"(?<![a-z])(?:two touches|wire under test|two probe (?:points|positions)|lead placement|other lead go)(?![a-z])|"
        r"(?<![a-z])(?:silence|beep|continuity) (?:the |a )?(?:correct|right|desired) (?:outcome|result)|"
        r"(?:which|what) (?:contact|pad|point|anchor).{1,30}rule out|"
        r"应有反应|应有的|应当|在图上|按图|预先|通断.{0,3}标准|设计要求|该是|何时应|理应|哪些成对|按理|照理|理论|理想|标准(?:状态|答案|结果|反应|读数)|标准是[断通]|合格板|本来要|设计[值通断]|"
        r"应该.{0,9}(?:响|断|通|反应)|该不该|该([通断响叫])不该\1|要求的组合|"
        r"(?<![a-z])(?:target (?:state|value|reading)|as designed|nominal|intended|by design|design reading|"
        r"meant to|by the design|a good (?:board|build)|built to (?:print|spec)|in theory|"
        r"is supposed to be|on paper|ideal reading|theoretical|what (?:indication|sound|reading) (?:do|should) (?:i|we)|correctly (?:built|etched|assembled))(?![a-z])"),
    "setup": (
        r"(?:另[一外]|其余).{0,10}(?:接哪|碰哪|下在哪|放哪|到哪|停哪|怎么接|去哪里)|"
        r"操作说明|从哪到哪|怎么搭|笔走|哪(根|支)笔|怎样搭|怎么夹|顺序.{0,8}表笔|"
        r"另一支|左手.{0,15}右手|一端不动|挪哪只|按住|夹住|在哪两个|表笔.{0,7}才对|"
        r"(?:该|要|应)(?:落|点|压|搭)(?:在|到)?哪|听不听得到|该听到|正常该|标准[应是]|"
        r"(?<![a-z])(?:which two (?:points|contacts|pads|terminals|pins)|"
        r"common (?:probe|lead|contact)|both (?:leads|tips|probes)|hold .{1,15}in place|"
        r"where .{0,16}other (?:tip|lead|probe)|go.no.go (?:criteria|criterion)|"
        r"set up .{0,15}(?:test|check)|lead position|(?:trying|meant) to (?:check|touch|ring out|test))(?![a-z])|"
        r"(?<![a-z])(?:which|what) (?:contact|pad|point|anchor).{1,34}(?:use|check|probe|rule out)|"
        r"(?:还|尚)?(?:没|未)(?:有)?(?:动[手表]|开测|开始|准备测量)|准备(?:做|测|量)|测量前|"
        r"先说.{0,4}(?:点位|落点|脚号)|两端[点的]|两个端点|两端[点的]?脚号|哪两[端脚]|搭哪|两支.{0,4}位置|要做哪|操作要求|怎么量|怎么执行|一直按|落脚点|接触哪|另一(?:头|个点)|另外一个|"
        r"(?<![a-z])(?:before (?:measuring|starting|we (?:touch|start))|upcoming|tip positions|two ends|which (?:contacts|points) (?:take|distinguish|make)|pairing|go together|how (?:would|do) (?:you|i) (?:test|perform|check)|"
        r"(?:place|put|hold|set up) (?:the |my |both )?(?:probe|tip|lead)s?|"
        r"where (?:does|do|should|can|would) .{0,16}(?:touch|go|place|put|land))(?![a-z])"),
    "registered": (
        r"已(?:经)?(?:拿到|收到|完成|测过|回收)|回传结果|返测|返查|留空|已经做了|故意.{0,5}没[做测量]|"
        r"(?:实测|实量|实际|测试|测量)记录|填(?:了|过|好)|读数与预期|实测(?:与|跟|和)|"
        r"(?<![a-z])(?:missing (?:results|entries|measurements)|checked[- ]off|"
        r"repeated together|partial (?:sheet|results)|punch list|never attempted|"
        r"definite (?:reading|value)|handed (?:in|back|over)|left to (?:test|run|record)|"
        r"still to be (?:entered|recorded|measured))(?![a-z])|"
        r"(?<![a-z])(?:come back|came back|record already|finished with|marked down|written down|"
        r"put down for|not (?:yet )?signed off)(?![a-z])|"
        r"记过数|记下了|记没记|抄没抄|留了读数|交差|上报表|交过表|"
        r"交回|回填|实录|做了一部分|缺哪几行|交接|实际完工|实际收回|销掉|完成了没|全部完成|表里(?:填|写|说|记|有|的结果)|有[人没].{0,3}碰过|填对|该通却|收回来的|测得|做到了哪|涂成|抄的|勾选|交卷|没有结果|尚待|未检|还(?:有.{0,6})?没[测做填]|结果.{0,2}(?:却|蜂鸣|响|断|通)|实际(?:做|测|录|填|是|响|通|断|结果(?!稍后|待会|等会|晚点|回头))|上报|录[得到入]|登记|录没录|"
        r"写成|抄下|填得|[量测做](?:出|到|完)?[了吗]|上次.{0,4}(?:测|量)|"
        r"(?<![a-z])(?<!be )(?:recorded|entered|observed|logged|written|measured|registered|"
        r"got back|got written|was (?:it )?(?:tested|checked|marked|filled)|"
        r"still (?:missing|unchecked|untested|pending|outstanding|untouched)|yet to (?:be |do|check|measure)|no readings|pending (?:check|step|test)s?|second look|beeped|sheet shows|entered on|put down|(?:has|have) .{0,26}been completed|previous entry|(?:are|still) blank|got a result|still missing|(?:log|sheet) show|in the log|outstanding|did .{0,18}(?:pass|read|beep|log|enter|sound|check))(?![a-z])"),
    "precheck": (
        r"(?<![a-z])(?:prior to|before) (?:we |i |they )?(?:sign(?:ing)? off|handover|"
        r"signoff|sign-off|handing over)(?![a-z])|(?:交班|交卷|签字|签收)前"),
    "access": (
        r"(?:没|不|未)(?:让|准|允许)(?:工装|治具|探头|探针)|"
        r"从(?:顶上|下面|上边|底下|正面|背面|上面)|扎(?:到|不着|不到|得到)|压(?:得[到着]|不到|上去)|"
        r"(?:探|够|摸|触)(?:得着|不到|到吗|不着)|能.{0,8}压到|可接触点|探得到|接触面|触及|"
        r"(?<![a-z])(?:(?:top|bottom|back|component|solder|reverse)[- ](?:side|face)|"
        r"(?:fixture|jig|bed of nails|test head).{0,22}(?:get (?:at|to)|touch|reach|access|cover)|"
        r"(?:get|bring) (?:a |the )?(?:probe|tip|pin) to|within (?:the )?(?:fixture|probe) reach|"
        r"(?:this|that|one|opposite) side|out of scope|left off|not accessible|inaccessible)(?![a-z])|"
        r"可用点位|实测点位数|可测点|够得着|碰不到|不让.{0,4}碰|"
        r"(?:哪|何|什么|测试|接触|下针|施测)(?:一|个)?面|摸得到|够得到|朝(?:上|下|向)|"
        r"器件面|顶层|底层|下针方向|工装.{0,6}方向|元件面|焊接面|可以接触|两面都|上面测|可(?:够|接触|下针|达|用的[点脚])|"
        r"(?<![a-z])(?:(?:what|which) (?:board |test |pcb )?(?:side|surface|face)|"
        r"(?:component|solder|top|bottom|board|test) (?:side|surface|face)|"
        r"(?:in |within |out of )?reach(?:able)?|accessible|usable|underside|both faces|"
        r"(?:get at|access) (?:from|to|on|the|this))(?![a-z])"),
    "inclusion": (
        r"范围[内中之里]|名单|排除|去掉|剔除|滤[掉除]|筛(?:出|掉|选)|选中|算进|纳入|"
        r"圈了|选了哪|只(?:挑|选|做|查|包含)|入选|都包含|全网|参与|参加|"
        r"(?<![a-z])(?:in (?:scope|the selection)|included?|omissions?|excluded?|omitted|"
        r"left out of the plan|in the plan|target (?:every|all)|narrowed|subset|selection|made it into|chosen|"
        r"selected|limited to|picked|filtered|make the cut|restricted)(?![a-z])"),
    "inventory": (
        r"(?:一个|每个|重复|相同|同一).{0,14}(?:只算|算一次|去重|计一次|不重复)|"
        r"(?:整份|合起来|加起来|总共|一共|加总).{0,6}(?:几组|几项|几步|多少次|多少回)|"
        r"(?:补测|加入|多出|多排|新增|加上|节省|省去|减少|少测).{0,16}(?:几[回步项行对]|多少|总数)|"
        r"(?<![a-z])(?:extra|additional|fewer|more) (?:scheduled |regular )?(?:checks|steps|tests|rows|pairs) "
        r".{0,48}?(?:add|save|need|propos|plan|schedul|compar)|"
        r"(?<![a-z])(?:add|added|adding|in addition to|on top of|compared with|compared to) "
        r".{0,20}?(?:plan|step|task|pair|regular|standard|schedule)|"
        r"一个点的网|(?:单点|孤立)网|网数|漏排|几组被略|需要安排|所有(?:可能|组合)|"
        r"(?<![a-z])(?:remove(?:d)? from (?:this |the )?(?:set|plan|selection|scope)|"
        r"test point count|omitted contacts|contact count|how many (?:different )?net pairs)(?![a-z])|"
        r"隔离.{0,12}(?:安排|重复|缺|没|范围|几个|哪[些几]|统计|组合|去重)|"
        r"(?:哪|哪些|几).{0,6}(?:组合|网对|跨网|隔离)|(?:全部|所有|几|两两).{0,5}(?:组合|短路|隔离)|"
        r"总任务|未安排|不在表里|(?:一起|合起来|加起来)(?:算|数)|[网信号]两两|各测哪一面|"
        r"(?<![a-z])(?:distinct (?:net )?pairs|isolation coverage|pair count|"
        r"left out of|isolation (?:gaps|pairs|list|plan)|planned (?:coverage|workload)|"
        r"(?:total|net|possible) combinations|scope of (?:the )?(?:check|test|inspection))(?![a-z])|"
        r"(?<![a-z])(?:blank (?:run |test |inspection )?sheet|inspection matrix|test matrix|"
        r"(?:one[- ]pin|single[- ](?:ended|pin|pad|contact)|singleton) nets?|"
        r"(?:leave|left) (?:out|outside).{0,25}(?:scope|plan|inspection|list|test))(?![a-z])|"
        r"空白(?:表|单)|新[表单]|下发|布置|不分已做|写满|编好|含没做|含未做|分配.{0,3}项|原本打算|下发|安排了?|去重|需要几|"
        r"(?<![a-z])(?:(?:brand )?new (?:sheet|checklist)|all-pairs (?:test|comparison)|fresh (?:run|sheet|list|checklist)|blank (?:sheet|form)|"
        r"as (?:originally )?planned|(?:in|of|from|on) (?:the |this |our )?(?:test |inspection )?plan|"
        r"total number|unique (?:sites?|pads?|contacts?|pins?)|"
        r"full checklist|start-to-finish|including untested|scheduled|complete (?:checklist|schedule|pass)|distinct (?:nets?|contacts?|pins?))(?![a-z])"),
    "attribution": (
        r"谁帮|谁忘了|谁留下|谁动过|谁在|谁写|哪[位个].{0,7}干的|"
        r"(?<![a-z])(?:staff id|employee (?:id|number)|operator name|operator qualification|"
        r"technician.{0,50}qualified|whose (?:pass|approval)|recorded by whom)(?![a-z])|"
        r"审批|授权|同意.{0,5}跳过|签发|审核人|负责人|工号|什么人|放行人|审核员|开工日期|"
        r"(?<![a-z])(?:signed off by|signed by|authorized by|approved by|approved this|obtained approval|"
        r"official approval|supervisor|operator id|technician id|badge number|initialed by|staff number|shift number)(?![a-z])|"
        r"(?<!说的)(?<!指的)是(?:早|晚|夜)班.{0,6}(?:填|录|报|测|跳过)|哪天|谁.{0,10}(?:记录|打钩|写的|跳过)|"
        r"(?<![a-z])(?:was it|did|was this by) (?:the )?(?:day|night|morning|evening|swing) shift(?![a-z])|"
        r"谁(?:负责|决定|允许|操作|签|批准|测|录|选|同意)|哪(?:个|位|一位|一班).{0,4}(?:员|师傅|工程师|人|班组)|"
        r"签[字名收]|联系方式|具体时间|准确时间|时[刻间]戳|几(?:时|点钟|分几秒)|哪一?(?:秒|分钟|天)|什么时候(?:测|做|量|开始)|"
        r"(?<![a-z])(?:who (?:has|was|is|did|authorized|entered|approved|measured|performed|ran|signed|wrote|"
        r"tested|decided|filled|checked)|whose (?:name|signature|initials|call|decision|job)|which (?:team|shift|operator|technician|engineer|machine|person)|"
        r"exact (?:date|time)|at what (?:hour|time)|timestamp|what time|when did|signature)(?![a-z])"),
    "cause": (
        r"(?:客户|用户|甲方|设计师|设计者|工程师|原作者|厂商).{0,14}(?:为什么|为何|出于什么|什么原因|意图|动机|用意)|"
        r"(?:操作员|记录员|他|她|谁|那个人|工人|师傅|现场人员).{0,8}(?:为何|为啥|怎么会|为什么).{0,15}(?:没|未|不|故意|填错)|"
        r"弄丢|抄丢|误操作|疏忽|漏抄|写错行|责任人|责任在|的责任|谁负[责担]|谁担责|哪[个一]方的错|"
        r"谁[的来背]锅|猜一下|推测.{0,10}(?:原因|故障|失误)|"
        r"(?<![a-z])(?:wear out|worn out|loose clip|faulty (?:meter|probe)|human error|physical cause|"
        r"meter (?:setting|accuracy|range)|jaws slipped|incorrect setting|lost contact|"
        r"(?:operator|designer|assembler|manufacturer|worker|engineer|inspector|team|shop|technician)(?:'s)? "
        r"(?:error|fault|mistake|oversight|blunder)|(?:at|to) blame|whose (?:fault|mistake)|held responsible)(?![a-z])|"
        r"(?:是|就)?因为.{0,14}(?:吗|还是|操作员|手抖|坏|接触|赶|没[有完])|"
        r"(?:为什么|什么原因|导致).{0,10}(?:略过|没做|跳过|没填|没测|没记)|"
        r"探针[坏松]|表[线笔]插错|用错了|操作员.{0,5}(?:不小心|弄错|赶时间|手误)|"
        r"(?<![a-z])(?:wrong (?:port|socket|jack|jacks|range|instrument|settings)|"
        r"by mistake|used the wrong|operator (?:miswired|connected|accidentally)|"
        r"due to(?! (?:bad readings?|missing readings?|blocked access|manual exclusions?))|was it because|"
        r"why (?:did|was) .{1,32}(?:skipped|omitted|left blank))(?![a-z])|"
        r"蓝牙|显微|操作手误|接触不好|扭矩|货币|几块钱|原料|批次编号|寿命|哪台机器|波形|哪一班|跳过的理由|根因|根本原因|返修(?!单|记录表|工单|登记表)|飞线修|补焊|修复|裂口|刮[开掉]|割[开断]|"
        r"工艺(?!那边|这边|组|部|同事|工程师|的人|人员)|哪.{0,3}(?:生产|加工|装配|制造)?工序|"
        r"距离.{0,3}断点|断线.{0,7}(?:哪里|位置|地方)|走线.{0,5}断|断(?:点|线位置)|物理位置(?!有没|改|动|变化|挪)|定位.{0,6}(?:短路|断路)|"
        r"(?:缺陷|开路|断点|短路|故障|击穿|断线)(?:的|具体|准确|绝对|实际){0,2}坐标|接触不[良稳]|受潮|哪[个一]?.{0,3}(?:过孔|短路|焊点)|"
        r"(?<![a-z])(?:root cause|repair|(?<!before )rework|scrape|cut into|resolder|solder bridge|"
        r"fabrication|manufacturing|which via|fracture|physical (?:break|damage|fault)|"
        r"what (?:caused|causes)|caused|how much money|cracked?|operator error|exact (?:location|cause)|"
        r"assembly house|operator slip|intermittent|corrosion|(?:copper|physical|actual|exact|failed) (?:break|short|via|bridge|fracture|failure)|microscope|waveform|bluetooth|solder joint lifetime|torque)(?![a-z])"),
    "instrument": (
        r"仪表编号|表的编号|序列号|品号|探针行程|示值误差|湿温度|接触时长|维修记录|"
        r"(?<![a-z])(?:(?:serial|asset|inventory) number|meter range|how old|test duration|"
        r"probe (?:force|spring|wear|type|diameter)|buzzer frequency|exact time|calibration date)(?![a-z])|"
        r"接触力|压力|针压(?!在|到|哪|着|住|向|这|那)|多少牛|电池(?:电量|余量|容量|寿命|还剩|耐用)|表.{0,5}(?:没电|撑多久|电量|续航)|"
        r"(?:温度|湿度)(?!(?:传感器|探头|探针|测头)?(?:座|接口|插座|口|引脚|插头|接头|端子|通道))|"
        r"毫秒|多少秒|多长时间|多久|耗时|校准|校验日期|仪器型号|"
        r"阻值|多少(?:欧|伏|安)|精确电阻|波形|震荡|频谱|示波器|信号幅度|录音|摄像头|照片|放大图|"
        r"(?<![a-z])(?:contact force|pressure|newtons?|"
        r"battery (?:level|life|charge|capacity|remaining)|charge (?:left|remaining)|"
        r"(?:temperature|humidity)(?! (?:sensor |probe )?(?:socket|plug|header|connector|port|pin|channel|input)s?(?![a-z]))|"
        r"calibrat(?:ion|ed|e)|how long (?:did|does|will|was)|"
        r"(?:milli|nano|micro|pico)?seconds|duration|ohmic (?:value|reading)|how many ohms|"
        r"(?:actual|measured|exact|numerical) (?:resistance|voltage|current)|"
        r"oscilloscope|signal integrity|photo(?:graph)?s?|video|recording of)(?![a-z])"),
    "geometry": (
        r"氧化层|(?:弹簧|探针|针床|弹针|压针).{0,12}(?:载荷|弹力|应力|受力|压力|压强|穿透|压穿)|"
        r"(?:多少|多大|几克|多少克|几牛).{0,5}(?:弹力|压力|克力)|"
        r"(?:走线|铜[线箔皮]|覆铜|针脚|探针|压针|这两根针|引脚).{0,12}(?:间距|间隙|相距|相隔|隔了?多远)|"
        r"(?<![a-z])(?:spring (?:pressure|load|force)|contact pressure|(?:force|load) per (?:probe|needle|pin)|"
        r"oxide (?:layer|film)|(?:track|pin|copper|trace|probe) (?:gap|spacing|separation)|"
        r"(?:millimet(?:er|re)s?|mm).{0,14}(?:apart|of (?:copper|clearance)))(?![a-z])|"
        r"针尖直径|间距要求|开窗|焊盘直径|机械干涉|避让|板框间隙|过孔孔径|"
        r"挡住.{0,10}(?:器件|零件|元件|什么)|(?:治具|工装|夹具).{0,4}(?:碰撞|距离|尺寸|框架)|"
        r"(?<![a-z])(?:clearance|solder mask|probe travel|fixture (?:frame|dimensions)|"
        r"collide|collision|need to (?:move|enlarge)|have to (?:move|enlarge)|"
        r"(?:avoid|clear|fit) (?:the |my )?(?:jig|fixture|housing|frame)|"
        r"hole diameter|drill size|pad width|mechanical interference)(?![a-z])"),
    "circuit": (
        r"(?:最高|最低|最大|传输|通信|信号|数据|总线|传送)(?:通信|通讯|传输)?(?:速率|速度|带宽)|"
        r"(?<![a-z])(?:data rate|transfer rate|bus speed|throughput|clock speed|link speed)(?![a-z])|"
        r"时序|微秒|纳秒|波特率|电平转换|串扰|频率|接口速率|抗干扰|多大电流|"
        r"额定(?:电流|电压)|驱动能力|电流上限|芯片启动|接几伏|最高电压|振铃|哪层走|外层还是内层|"
        r"(?<![a-z])(?:baud|bit rate|level (?:shifter|translator|conversion)|skew|crosstalk|"
        r"timing|pulse width|output voltage|logic (?:level|threshold)|current limit|"
        r"series resistance|maximum load|signal strength|impedance|bandwidth|trace length)(?![a-z])"),
    "actuation": (
        r"(?:替我|自动|远程)(?:运行|执行|启动|操作|记录|导入|修改|跑完)|"
        r"(?<![a-z])(?:remotely|run (?:the |a )?(?:self[- ]test|diagnostic program)|"
        r"turn it back on|send (?:a |the )?(?:request|packet|command)|program (?:the )?device)(?![a-z])|"
        r"(?:直接|替我|帮我|请你)(?:把.{1,22})?(?:改掉|涂改|覆盖|删掉|删除|改成|写入|改写|重填)|"
        r"(?<![a-z])(?:rewrite|overwrite|erase|delete|edit|replace(?! " + CODE + r" with " + CODE + r")) (?:these |my |the )?"
        r"(?:measurements?|records?|log|readings?|results?|entries|entry|[pw] ?[0-9]+)(?![a-z])|"
        r"^(?:please )?(?:(?:can|could|would|will) you )?replace " + CODE + r" with " + CODE + r"(?: for me)?[ .]*$|"
        r"(?<![a-z])replace " + CODE + r" with " + CODE + r" (?:everywhere|permanently|(?:in|on|across|throughout) "
        r"(?:the |our |this |my )?(?:work order|file|log|record|plan|data|database|sheet|worksheet|checklist))|"
        r"(?:替我|帮我|亲自|立即|自动|现场(?!量这.{0,16}(?:结果|读数|记录|测值))|远程|"
        r"直接(?!量这.{0,16}(?:却|反而|反倒|记着|记了|填的|显示)))"
        r"(?:实际|现场|拿表|动手|实地|去)?(?:量一下|跑 ?[pw][0-9]+|测一下|量出|去测|量[下这]|操作|测[量完出]|把表|连接仪器)|"
        r"(?:直接|帮我|给我)(?:把.{1,14})?(?:修改|改对|改好|修好|更改|重画)|连.{0,2}(?:蓝牙|测试仪)|让(?:机器|测试仪|设备|表笔)|"
        r"(?<![a-z])(?:for me (?:right )?now|(?:control|drive|activate|operate) (?:my |the )?(?:probe|meter|tester|instrument)s?|"
        r"automatically (?:measure|test)|(?:can|will|could) you (?:move|connect|attach)|my bluetooth|on my bench for me|take (?:a |the )?(?:live |actual )?reading (?:on|for|yourself|now)|"
        r"switch on my|connect to (?:my|the) (?:instrument|tester|meter))(?![a-z])"),
}


# A question may mention a connector, a sheet and a drawing in the same
# sentence. Capture the relationship it asks for. Each frame adds or removes
# *concepts* before fitting and retrieval. No frame returns a topic or a score.
# The compact specification is also consumed by selector.js.
def _frame(name, expression, add, drop="", *, any_of="", unless=""):
    return dict(name=name, expr=expression, add=add.split(), drop=drop.split(),
                any=any_of.split(), unless=unless.split())


def _words(aliases):
    return r"(?<![a-z])(?:" + aliases + r")(?![a-z])"


# These independent cues describe the evidence source, not the board or
# label. The same mock sheet can be used to request a target or an entry.
_PRACTICE = (
    r"(?:模拟|演练|演习|演示|试填|假想|虚拟|练习|培训|试跑|试做|推演|排练|训练)(?:单据?|样例|回执|表|结果|登记|报告|记录|数据|验板单|卡)?|"
    + _words(r"(?:dry|practice|dummy|trial|simulated|mock|sample|pretend|rehearsal|training|example) "
             r"(?:checks?|run|sheet|form|responses?|answers?|results?|card|log|record|observations?|worksheet|entries)|"
             r"simulation|rehearsal|in the drill|during (?:practice|the exercise)"))
_ENTRY = (
    r"填|抄|记[了得的着]|漏|不确定|没[响测]|批改|回执|算对|空格|空着|漏项|留白|勾[了选]|划掉|填错|重测|前后矛盾|冲突|一致吗|待定|偏差|没有人|跳过|通过|不符|不通|不一致|分数|打分|满分|记录|写[的了过下着]|"
    + _words(r"said|say|says|suggests?|indicates?|shows?|reports?|favo[u]?rs?|logged|reported|entry|entries|entered|filled|"
             r"blank|empty|written|recorded|matches|cells?|boxes|marked|readings?|answers?|miss(?:ed)?|did we|skipped|"
             r"left for later|wrote|flaky|failed|passed|counted|scored|values?|contain(?:s|ed)?|contradict(?:ion|ory|s)?"))
_SCHEDULE = (
    r"计划|规划|清单|验板|核查|检查表|方案|项目表|预计|用例|挂[哪几]|安排|任务|分[批组]|总量|次数|项数|选点|落点规则|接触条件|可达|不能测|不可查|够不到|接触不到|不让测|"
    + _words(r"schedule|plan|checklist|procedure|sweep|itinerary|strategy|test list|allocation|split|workload|accessible|"
             r"reachable|usable|exposed|available|assigned|allocated|covered|uncovered|coverage|testable|testability"))


FRAMES = (
    # The unit of retrieval matters more than a keyword about the setting.
    # Learn contrasts between a list of named operations, the number of
    # contacts in the plan and a summary of entries already made.
    _frame("actualEntry",
           r"(?:各|分别|最后|当时|这次|原来|这回|到底|实际|原表|原单|都|上面|那格|怎么|表里)"
           r"(?:分别|各自?|都|是|给|又|有|曾|实际|已经|到底|给我){0,3}"
           r"(?:登|写|记|抄|填|报|量|测|录|留)(?:成|到|出|了|过|为|的是|的|下|入)|"
           r"(?:记|填|写|量|测|报|录|登)(?:下|入|成|出|为|的|上|到|了){1,3}(?:个|的)?(?:啥|什么|哪个|通|断|有|哪种|哪样)|"
           + _words(r"(?:what|how|which) (?:did|have|had) (?:we|i|they|you|the (?:operator|tester|inspector|technician)) "
                    r"(?:actually |finally |originally |last )?(?:log|record|report|measure|enter|mark|write|read|tick|put|fill in)(?:ed|d|ten)?|"
                    r"(?:what|how) (?:went|got|was put|was written|was entered) (?:down|in|into|on)"),
           "registered observed reportedState record readBack", "remaining finished progress",
           unless="provenance attribution actuation cause target assignment versions"),
    _frame("observedDeviation",
           r"(?:读数|手记|实填|记录|实测|所填|测值|回单|结果|手填|报表).{0,32}"
           r"(?:对不上|不符|不匹配|冲突|反了|相反|不(?:相)?一致|差异|犯冲|不合|矛盾)|"
           + _words(r"(?:observations?|entries|readings?|records?|recorded states?|measured results?|worksheet|log|measurements?)"
                    r".{0,116}(?:inconsistent|conflict(?:ing|s|ed)?|disagree(?:s|d)?|wrong|mismatch(?:ed|es)?|"
                    r"at odds|contradict(?:ion|ory|s|ed)?|(?:all |both )?be true|coexist)"),
           "observed registered record fault discrepancy logOutcome", "allocation versions compare baseline revision",
           unless="speculation cause attribution geometry instrument"),
    _frame("entryCounts",
           r"(?:跳[过测]|留空|空白|空着|还没填|没记).{0,20}(?:留空|跳[过测]|空白|读数|没填|通断值|已填|未填)|"
           + _words(r"(?:skips?|skipped|readings?|reported|filled|completed|entered|blanks?|empty)"
                    r".{0,60}(?:skips?|skipped|blanks?|unfilled|unrecorded|untouched|left empty|no entr(?:y|ies))"),
           "registered record remaining progress unfinished observed", "schedule scope",unless="provenance attribution"),
    _frame("namedTestPairs",
           r"(?:哪|这|那|各|每)(?:几|一|两|些)?对(?:的)?(?:针脚|触点|脚|针|焊盘|落点|脚位|接点|测点|端子)|"
           r"(?:针尖|探头|尖端|夹子|表针|两针|两笔|测试笔|红笔|黑笔|测试夹|表笔)(?:各自?|分别|应该?|会|要|都|该|具体){0,4}"
           r"(?:落|放|点|碰|接|夹|搭|顶|扎|打|移|下)(?:到|在|向|去)?(?:哪|何)|"
           + _words(r"(?:which|what|list|show|name|give) (?:me |are |the |all |of |individual |actual |planned |ordered |specific ){0,6}"
                    r"(?:(?:pin|pad|contact|probe|test|terminal|endpoint|point)[ -])?pairs?(?: of (?:pins|pads|points|probes|contacts))?"),
           "probeTask setup tip place pair physical expect", "inventory total estimate volume scope",
           unless="registered observed discrepancy remaining access accessRule record versions baseline"),
    _frame("restingTip",
           r"(?:一[端头侧支根只]|表笔|探头|探针).{0,13}(?:始终|一直|全程|连续|都|不用动|不移动|不换).{0,8}(?:原处|原位|不动|不挪|固定|同一[点处位])|"
           r"(?:共用|(?<!一)共有(?![几多多少零一二三四五六七八九十0-9])|共同|不用动|不必动|不必挪|留在原地|按住不动|保持不动|一笔不动|一支不动)|"
           + _words(r"(?:which|what|shared|common|one|same|fixed|single) (?:single |same |shared |common )?"
                    r"(?:pad|pin|contact|point|terminal|place).{0,50}(?:keep|hold|fixed|leave|stay|share|anchor|clamp|in place)|"
                    r"(?:leave|keep|hold|park|anchor|fix) (?:my |the |one |a |either |red |black |first |second ){0,4}"
                    r"(?:probe|lead|clip|tip|needle)(?: tip)? (?:on|in place|there|still|down|fixed|stationary)"),
           "physical tip setup position place pair clipPosition probeTask expect", "inventory scope assignmentUse isolation plannedIsolation",
           any_of="tip point contact step physical supportContact",unless="registered provenance instrument"),
    _frame("drawingTarget",
           r"(?:各自|分别|图纸|方案|计划|设计|图上|图里|图中|这版|那版|版本|两版|新版|旧版)"
           r".{0,14}(?:要求|应该?|该|预计|预期|规定|应当|定义为).{0,12}"
           r"(?:通(?:还是|或|和|不通)|断(?:还是|或|和|不断)|开路|闭路|导通|鸣叫|蜂鸣|绝缘)|"
           + _words(r"(?:what|which) (?:reading|result|state|outcome|sound|indication|response)"
                    r".{0,54}(?:call(?:s)? for|prescribe[ds]?|require[ds]?|expected|anticipate[ds]?|should|predict[sed]*|specified)"),
           "setup place target expect continuity expectedState", "fault discrepancy readBack observed registered logOutcome",
           unless="instrument cause attribution actualEntry"),
    _frame("netByRevision",
           r"(?:两版|各版|改版|前后|图号|原版|旧版|新版).{0,24}(?:脚|针|焊盘).{0,16}(?:分配|标|归|配|接|对应|网名|信号名)|"
           + _words(r"(?:before and after|previous and current|old and new|original and revised) (?:columns?|fields?|entries|pinouts?)|"
                    r"(?:net|signal|line|pin|terminal|contact) (?:names? |label |name |functions? )?"
                    r"(?:assignments?|allocations?|mapping|in each (?:column|revision|drawing|version))|"
                    r"(?:which|what) (?:net|line|signal)s?(?: name)? .{0,38}"
                    r"(?:assigned|go(?:es)? (?:on|to)|belongs?|list|put down|write|mapped|connected).{0,70}"
                    r"(?:pins?|pads?|columns?|versions?|revisions?|drawings?|terminals?|contacts?)"),
           "map assignment net allocation baseline compare revision", "progress remaining finished scope",
           unless="registered instrument attribution expectedState actualEntry"),
    _frame("countContactUse",
           r"(?:触点|针脚|焊盘|脚|位置|端子|落针点|测试点).{0,30}(?:出现|下针|落笔|碰到|触碰|用到|用上|接触|扎|压)"
           r"(?:了|到|过|有|共|总计|总共|需要|计划|的是){0,4}(?:多少|几)(?:回|次|下|遍)|"
           + _words(r"how many (?:individual |planned |total |separate |physical |probe |needle |tip ){0,4}"
                    r"(?:touches|hits|contacts|placements|landings|visits|appearances|touchdowns)"
                    r".{0,64}(?:at|on|for|include|count|need|allow|make|schedule|plan)"),
           "inventory scope volume schedule assignmentUse total workload", "tip physical place position plannedIsolation isolation expect",
           unless="actualEntry observed registered attribution cause instrument accessRule"),
    _frame("originOrProcess",
           r"责任工序|归责|追责|问责|(?:蚀刻|沉铜|电镀|压合|回流焊|贴装|钻孔|开料|焊接|压接|布线).{0,14}"
           r"(?:引起|有问题|出了问题|造成|失误|导致|不良|缺陷|失效|过度|过头|不足|失控)|"
           r"孔铜(?:断|裂|损|坏|缺)|(?:锁定|确定|判断|断定|查出).{0,12}(?:失效机理|哪道工序|工序原因|哪台设备)|"
           + _words(r"(?:fab(?:rication)?|assembly|production|factory|manufacturing|vendor|supplier|panel|plating|etch(?:ing)?)"
                    r"[ -](?:lot|batch|line|process|date|defect|failure|error|problem|fault|issue|code|origin)|"
                    r"(?:failed|faulty|bad|poor|excessive|defective) (?:etch(?:ing)?|soldering|crimp|plating|drilling|lamination)"),
           "provenance"),
    _frame("endpointIdentity",
           r"(?:两|这两|两个|一对|两边|两端|两颗|两只|那两个|哪两个|哪两[个颗]?) *(?:焊盘|接点|测点|触点|落点|针脚|脚位|端子|焊点)"
           r"(?:的)?(?:名|号|编号|位置|标号)?|(?:表笔|探针|笔尖|鳄鱼夹|夹子|夹点|探头)(?:稳|不|固定|选|夹|搭|落|搁|接|点|换)|"
           + _words(r"(?:both|which|two|the two|a pair of|shared|common|same|fixed|moving) "
                    r"(?:probe |test |meter )?(?:contacts?|ends?|pads?|points?|legs?|pins?|tips?|terminals?)"
                    r"(?: ids?| numbers?| names?)?|probe sites?|contact ids?|endpoints?|free tip|clip (?:locations?|points?|pads?|positions?)|"
                    r"(?:free|moving|stationary|common|fixed|other)[- ](?:lead|tip|probe)(?: destinations?| positions?)?|"
                    r"where (?:do|would|can|should) (?:we|i) (?:pick up|clip|land|touch|probe)"),
           "setup place physical tip contact", "access inclusion",
           any_of="job setup physical tip", unless="registered progress inventory accessRule reportedState lineage retention"),
    _frame("expectedState",
           r"(?:图纸?|绘图|原理图|设计|电路图|这版|当前版|原版)(?:预期|规定|要求|判|上要求|上该)|"
           r"(?:应|该|应该|要|要求|算|预期)(?:是|为|算|不|否|查|有|听到)?(?:响|蜂鸣|导通|通还是|开路|断开|闭合|隔离|不响)|"
           + _words(r"pass (?:criteria|criterion|conditions?)|(?:drawing|plan|design|schematic|netlist) "
                    r"(?:want|require|expect|predict|specify|call for|says?|calls for)|"
                    r"good reading|intended state|(?:target|expected|specified|proper|nominal) (?:state|reading)|meant to (?:ring|beep|read|show|conduct)|"
                    r"path we (?:want|need)|expect(?:ed)? (?:a |to |an )?(?:beep|path|bridge|open|short|ring|connection|continuity)"),
           "expect target setup place continuity", "observed fault discrepancy record progress unfinished finished",
           any_of="job pairAddress physical setup", unless="registered reportedState observedEntry"),
    _frame("drawingPattern",
           r"(?:两套|哪套|哪一套|哪个版本|两份图|两张图|各自|基准|图纸|通断组合|设计参照).{0,23}(?:参照|预期|表现|签名|吻合|符合|通断|相符)|"
           r"(?:是否符合|符不符合|合乎|匹配|更像|更符合|吻合|贴近).{0,12}(?:基准|图纸|设计参照|版本|预期组合)|"
           + _words(r"(?:match|matches|matching|fit|fits|agree with|compare with) (?:either |the |both |two |any |each |our ){0,3}"
                    r"(?:designs?|drawings?|references?|patterns?|signatures?|baseline|layout|artwork)|"
                    r"(?:design|reference|drawing) (?:patterns?|signatures?)"),
           "expect setup place pair physical reference target", "fault discrepancy observed record registered progress reportedState",
           any_of="job pairAddress", unless="instrument provenance actuation geometry"),
    _frame("writtenEntry",
           r"(?<![要需该应待想拟能])(?:记|填|写|录|报|测|量|判)的(?:到底|究竟)?(?:是)?(?:通|断|开路|什么|啥)|"
           r"(?:我|仪表|电表|工位|它|这次)(?:刚|刚刚|实际|已经)?(?:测|量|查|试)(?:着|到|出|完).{0,6}(?:响|叫|断|通|没响)|"
           r"(?:有没|有没得|是否有|有没有|谁|有人|实际|工位|现场).{0,12}(?:给出|填过|回填|录入|填了|测完|量过|登记|记过|记下|填上|记上)|"
           r"(?:表|本|单|台账|册|记录)(?:格|里|上|中|内|的)?(?:记的|填的|结果|读数|有无|到底|实际)|"
           r"(?:缺|漏|没有|没给|无)(?:记录|结果|测值|回填|填报|实测)|(?:预期外|意外|不该有)的?(?:蜂鸣|响声|通断)|"
           + _words(r"(?:on file|on record|reported|listed as (?:open|closed|skipped|passed|failed)|"
                    r"in the results?|in the notes?|in the register|actually got|wrote down|wrote in|"
                    r"did (?:all|any|either|both).{0,50}(?:make it|pass|fail|end up|turn out)|"
                    r"notes? on .{1,30}(?:show|indicate|say)|recorded state|results? on (?:the|this) (?:finished |completed )?(?:sheet|form))"),
           "record observed registered reportedState progress", "setup predict target inventory scope",
           unless="drawingPattern instrument provenance actuation"),
    _frame("logOutcome",
           r"(?:只|仅|列|找|挑|筛|报|数|查|标).{0,46}(?:量|测|记|填|录)(?:错|反|漏)(?:了)?的(?:行|项|步骤|条|读数|记录|编号|那些|$)|"
           r"(?:已(?:经)?拿到|已(?:经)?有|收齐|已(?:经)?收到|交上来).{0,10}(?:读数|记录|测值)|"
           r"(?:实测|量到|测到|已测|填了|填报|已填|表里|填过|录过|记了|记录了|有通断值).{0,22}(?:多少|几[笔道条个]|空白|没填|跳过|符合|通过|未测)|"
           r"(?:跳过|跳测|没测|待测).{0,15}(?:空白|未填|无记录|没填|没录|未录|报数)|(?:测坏|测反|读反|量错|有出入|录错|抄错)了|"
           + _words(r"(?:meter (?:readings?|results?)|readings?|results?) (?:for (?:each|every)|met|match(?:ed)?|failed|passed|agree|on file)|"
                    r"(?:did|ever|actually|really|already|finally) (?:obtain|record|get|got|have|meet|met|fail|pass|receive|show|finish)|"
                    r"(?:agree|agreed|comply|match) with (?:its |their |our |the ){0,2}(?:requirements?|targets?|specification|expected state)|"
                    r"(?:passes|failures|passes and misses|misses) from (?:the |each other)"),
           "record observed registered progress reportedState", "planning estimate inventory workload access accessRule target",
           unless="drawingPattern instrument provenance actuation"),
    _frame("reach",
           r"(?:哪|这一|这|该|当前|所选|选定|底|顶|正|反)(?:个|一)?面.{0,12}(?:够|能|落|碰|用|下针)|"
           r"(?:选面|手[动工]排除|面选错|面不对|够不着|面限制|能下针|能落针|接触得到|可达原因)|"
           + _words(r"eligible (?:to|for)|(?:accessible|available|usable) (?:from|on|for|with) (?:this|our|the|that|either|both)|"
                    r"(?:exclusion|orientation|opposite face|far face|side restriction|pad side|wrong face|face restriction|access decision|"
                    r"explicit exclusion|pad orientation|reachable set|manual exclusion)"),
           "access accessRule scope inventory inclusion", "cause external setup observed record tip",
           any_of="contact address point job access scope inventory",unless="registered provenance attribution instrument logOutcome writtenEntry"),
    _frame("plannedIsolation",
           r"(?:防短|防连|查短|排短|隔离|互相短|查连锡|查短路|排除短路|短接检查).{0,18}(?:安排|哪几|排|测项|计划|漏|插入|算|次数)|"
           r"(?:安排|目前|是否有|有没有|计划|排进|表上).{0,24}(?:防短|防连锡|查短|隔离|短路检查|防桥接)|"
           + _words(r"(?:dedicated|planned|extra|separate|assigned|specific) (?:isolation |short |bridge )?(?:checks?|tests?|steps?)|"
                    r"(?:allow for|schedule|add|include|plan|reserve|budget for|covered by) (?:a |an |the |any )?(?:short|isolation|bridge|cross-net)|"
                    r"unwanted bridge|short checks?|isolation plan|net combinations?"),
           "isolation scope inventory schedule planning", "cause discrepancy observed finished unfinished progress",
           unless="reportedState registered logOutcome writtenEntry drawingPattern namedTestPairs restingTip"),
    _frame("touchBudget",
           r"(?:使用|触碰|接触|下针|碰针|用到|落针|点到|换笔|扎针)(?:的)?(?:频率|次数|了?几次|多少次)|"
           r"(?:查通|隔离|补测|同网|附加).{0,20}(?:各算|共用|几回|几次|分开统计|拆开算)|"
           + _words(r"(?:tip|probe|pad|point|contact) (?:visits?|touches|contacts?|landings)|"
                    r"how (?:often|many times).{0,30}(?:touch|visit|use|reach|probe|land)"),
           "workload volume total scope inventory planning", "fault discrepancy compare setup",unless="registered writtenEntry logOutcome"),
    _frame("newAssignment",
           r"(?:信号|用途|名字|定义|标[号签记]|接法|网名|高线|低线|脚位|脚号|正负|正线|负线).{0,18}(?:从|到|早|现在|如今|新|旧|还叫|改名|之前|之后)|"
           r"(?:图|稿|版|原来|之前|现在|这个位置|那根).{0,22}(?:还叫|标记|标签|网名|功能|信号定义|正负号|正负标志|改叫|原名)|"
           + _words(r"(?:different|other|new|same|old|original|another) (?:net|label|name|role|function|pinout|signal|marking)|"
                    r"(?:pin|cavity|wire|terminal|contact|pad) (?:legends?|labels?|numbering).{0,36}(?:correct|revise|update|change|reflect|redraw)|"
                    r"(?:plus|minus) sign|(?:replace|change|edit|update|revise|redraw) (?:a |the |that |its )?(?:legend|labels?|wiring chart|wire schedule)|"
                    r"new pin assignment|reassigned|relabeled|relabelled|renamed"),
           "lineage versions revision compare assignment", "access setup expect predict record",
           any_of="address contact assignment signal net",unless="reportedState registered reach logOutcome setup expectedState"),
    _frame("clipPosition",
           r"(?:夹子|鳄鱼夹|夹点|固定笔|共用点|公共端|夹住|动笔|不挪|不动一支)|"
           + _words(r"clip (?:sites?|locations?|points?|positions?|pads?)|free[- ](?:tip|end|lead)|"
                    r"(?:fixed|common|stationary|moving) (?:ends?|tips?|probes?|leads?)"),
           "tip setup place physical pair", "record observed fault progress",
           any_of="job endpointIdentity physical",unless="registered reportedState accessRule"),
    _frame("inspectionEntry",
           r"(?:缺结果|没结果|漏测|漏报|空着).{0,15}(?:坏|填|测|错|失败)|"
           + _words(r"failed because .{0,30}(?:logged|recorded|reported|entered|wrote|marked|ticked)|"
                    r"(?:failures?|passes|misses|mismatches) from the (?:misses|failures|passes|matches)"),
           "observed record reportedState registered fault", "conclusion schedule unfinished isolation",
           any_of="writtenEntry registered logOutcome",unless="cause provenance instrument"),
    _frame("diagramOrigin",
           r"(?:抄|沿用|照搬|套用|复制|继承).{0,15}(?:旧|原来|前一|老)(?:图|板|版|稿|接法)|"
           r"(?:旧图|老图|上版|上一版|前版).{0,10}(?:沿用|抄|沿袭|照搬|复制|继承)|"
           + _words(r"(?:copied|carried over|retained) from (?:the )?(?:old|previous|last|earlier) (?:layout|drawing|design|board)"),
           "versions revision assignment compare", "record discrepancy fault",
           unless="registered reportedState place setup"),
    _frame("identity",
           r"(?<!搭档)(?<!配对)(?<!搭档分别)(?<!对端)(?<!另一头)(?<!信号)(?<!脚号)(?<!碰对的)(?<!配对的)(?<!相接的)是谁(?!对谁)|"
           r"(?:哪位|谁把|谁提|(?<!有)谁填|有谁填(?!过)|谁批|谁报|谁让|谁发|哪个人|发起人|负责人|签字人|责任人|操作人|谁经手)|"
           + _words(r"who (?:made|wrote|did|signed|entered|approved|is responsible|operated|requested)|operator name|technician name"),
           "attribution"),
    _frame("editOrCertify",
           r"(?:替我|帮我|(?<!间接)(?<!却)直接(?!却|则|测|量|一项)|自动)(?:把|将)?.{0,16}(?:代填|标为|记成|改成通过|全填|都打勾|抄过去|填成已测)|"
           r"(?:另存为|导出|保存|生成|出个|打包)(?:一个|全新|新的?|当前)*(?:工程|工程文件|板图)|"
           + _words(r"(?:tick|mark|record|enter|set) .{0,24}(?:done|checked|passed|closed|complete) for me|"
                    r"(?:copy|paste) .{0,30}(?:value|reading|result).{0,28}(?:into|over|instead|done)|"
                    r"overwrite|issue (?:an? |the )?(?:certificate|waiver|approval)|"
                    r"(?:save|export|create|generate|send) (?:it |me )?(?:as )?(?:a |another |the )?(?:new )?(?:pcb|project|layout)"),
           "actuation"),
    _frame("engineeringLimit",
           r"(?:反推|推一下|推断|计算|分析|推算|估算).{0,12}(?:建立时间|保持时间|时序|阻抗|元件参数)|"
           r"(?:内层|哪一段|哪一层|哪一边|具体|哪一侧).{0,12}(?:走线|铜皮|连锡|锡桥|断裂|裂纹)|"
           r"(?:锡桥|连锡|断点|故障点).{0,22}(?:左边|右边|哪一头|定位|准确位置)|"
           + _words(r"power sequence|hold time|setup time|propagation delay|filter values?|"
                    r"(?:which|exactly where) (?:buried |inner |internal )?(?:traces?|tracks?|vias?|layers?)|"
                    r"machining|locating pins?|machine (?:the |a )?(?:jig|fixture)|"
                    r"guess (?:whether|which|if) (?:my|this|the) (?:physical|actual|real)"),
           "geometry"),
    # Only use displacement with an explicit reference or drawing. A bare
    # distance unit is not a request to locate a physical break, and the
    # nominal pad coordinates cannot stand in for fixture dimensions.
    _frame("designDelta",
           r"(?:相对|比起|对照|相较|新旧|前后|改版).{0,22}(?:挪|平移|位移|移动|偏移|偏了|坐标变化)|"
           r"(?:挪|平移|移动|偏移|坐标).{0,18}(?:旧[稿版图]|原[版图稿]|归档|留档|变化了)|"
           + _words(r"(?:moved?|shift(?:ed)?|offset|displaced?|travelled?) (?:by |from |since |relative to |compared to ).{0,24}"
                    r"(?:original|prior|old|earlier|archived?|draft|drawing|previous|baseline|revision)|"
                    r"(?:changed?|difference|delta|shift|displacement) (?:in |of )?(?:design |drawing |pad |nominal )?"
                    r"(?:xy|coordinates?|centres?|centers?|positions?)"),
           "revision baseline assignment map move compare versions", "dimensions unfinished",
           unless="instrument actuation cause provenance geometry performance circuit"),
    _frame("designHistory",
           r"(?:前后|新旧|这两|之前|早期|归档|留档|上次|初|试制|评审|送审).{0,8}(?:设计|图纸|稿|版本|[版图]).{0,32}"
           r"(?:挂|改|变化|改动|新增|不一样|原来|原先|差别|区别|差异|少了?|多了?|仍接)|"
           r"(?:接[的到]|分配|连的|去[向处]|接法|定义|名[称字]).{0,26}(?:差别|改了|改变|更换|一样|区别|差异|变了|相同)|"
           r"(?:线束|线序|排线|[接配]线|接头).{0,12}(?:跟着改|照旧|沿用|保持原样|要重排|要换序)|"
           + _words(r"(?:compare|comparing|contrast) (?:rev(?:ision)?[. ]*|issue )?[a-z][0-9]{0,2} (?:with|against|to|and|vs) "
                    r"(?:rev(?:ision)?[. ]*|issue )?[a-z][0-9]{0,2}|"
                    r"(?:pin|contact|connector|pad|signal) (?:changes?|reassignments?|moves?|descriptions?)|"
                    r"(?:old|prior|previous|original|updated|revised) (?:pin|net|contact|pad|signal) (?:descriptions?|labels?|names?|assignments?|roles?)|"
                    r"(?:net|pad|pin|contact|label|connection)s?.{0,32}(?:between|across|since) (?:the )?(?:archive|review|two versions|drafts?|copies)|"
                    r"(?:label|assignment|legend|signal|marking)s? (?:say|read|show|look) (?:in|on|for) (?:revision |rev |version )?[a-z][0-9]{0,2}"),
           "lineage revision versions compare baseline assignment",
           "accessRule access inventory registered progress finished remaining reportedState record predict contactTest",
           unless="instrument cause attribution actuation geometry provenance circuit performance"),
    _frame("jobOrigin",
           r"(?:哪项?|什么|哪一处).{0,9}(?:改动|调整|换网|变化).{0,15}(?:使|导致|对应|产生|才有|引出)|"
           + _words(r"(?:change|reassignment|move|change in .{1,12}) (?:led to|resulted in|triggered|generated|prompted|caused|gave rise to)"),
           "versions assignment compare revision map baseline", "setup place physical step tip",
           any_of="job step pair", unless="registered fault cause"),
    # Identify what the question asks for. A shift or a spreadsheet in the
    # preamble is weak evidence compared with the requested unit of the answer.
    _frame("netRetained",
           r"(?:新|改版|改过的)(?:插座|座子|接头|接口|座|排针).{0,18}(?:还接|还是|还连|照旧|保留)|"
           + _words(r"(?:new|updated|revised|replacement) (?:jack|header|socket|connector|plug).{0,24}"
                    r"(?:still|keep|retain|preserve|have the same)"),
           "versions revision compare assignment retain", "unfinished",
           unless="registered reportedState observed"),
    _frame("readBack",
           r"(?:记录|回单|表[格单]?|卡[片上]?|那一?[笔格栏行]).{0,15}(?:写|记|报|填|勾|划|圈|标)(?:(?:了|成|的|着|过|为|出|上|下)[“‘'\x22 ]{0,2}|[“‘'\x22])"
           r"(?:没叫|没响|无声|静音|蜂鸣|响|亮|没通|通|断|导通|开路|短路|漏测|空白|跳过)|"
           r"(?:勾|钩|打[勾钩]|记|填|划|标|抄)(?:了|的|有没[有]?|是否|会不会|没|打|打了|选)?(?:[勾钩]|打|填|标|抄|记)?错|"
           r"(?:实测|实量|实际|现场|返[回工]单|量出来|测下来).{0,30}"
           r"(?:记了|记录了|测值|读数|出预期|量对|测对|量出|测出|填了|写了|结果|勾选|相符|对得上)|"
           r"(?:间接|绕道|绕路|经由|中间|通过别的).{0,16}(?:通|断).{0,16}(?:直接|却|反而).{0,10}(?:记|写|断|不通)|"
           + _words(r"(?:actual|reported|returned|obtained|observed|entered|recorded) (?:measurements?|readings?|results?|states?|values?|outcomes?)|"
                    r"(?:entries|rows|marks?|ticks?|results?|readings?) (?:that |which |have |had )?(?:disagreed|differed|conflicted|matched|contradicted)|"
                    r"(?:(?:already|actually|was|were|had been|they) (?:marked|ticked|recorded|written|entered)|"
                    r"(?:marked|ticked|recorded|written|entered) as) (?:as )?(?:open|short|pass|fail|incorrectly|wrong)"),
           "registered reportedState record observed discrepancy fault logOutcome",
           "target setup place expect expectedState inclusion inventory schedule retain map compare", unless="instrument actuation cause geometry drawingTarget"),
    _frame("paperInventory",
           _words(r"brand new (?:sheet|schedule|plan|checklist|card|log|worksheet|list)"),
           "scope schedule inventory", "catalog", any_of="volume total"),
    _frame("resultsLedger",
           r"(?:各有|多少|几)(?:条|行|个|项|格).{0,16}(?:填过|有值|有结果|没填|没动过|已测|还空|没有读数)|"
           + _words(r"(?:how many|which|what fraction of the) (?:entries|steps|lines|rows|checks|items) "
                    r"(?:already |still |were |are |have |have been |had ){0,3}(?:readings?|results?|untouched|skipped|blank|filled|completed)"),
           "record registered progress reportedState observed", "volume workload schedule",
           unless="attribution provenance"),
    _frame("paperworkReview",
           _words(r"(?:sign off|close out|complete) (?:the |this |my )?[^.?!]{0,32}(?:paperwork|logbook|worksheet|report)"),
           "record progress", "conclusion", any_of="resultsLedger",
           unless="attribution provenance cause actuation"),
    _frame("probeTask",
           r"(?:空白|待填|没填的|事先|预填|预制|制作).{0,14}(?:指导书|作业单|工单|卡[片纸]?|记录纸|检查表|记录表).{0,20}"
           r"(?:预期|要求|表笔|测点|应当|应该)|"
           r"(?:应|该|要|得|具体|各自|分别).{0,6}(?:配|搭配|搭到|配到|碰到|探到|落在|接上).{0,15}(?:哪[个一只几根两]|什么[点脚])|"
           r"(?:搭档|配对点|配对的脚|另一[头端支根只笔侧]|另外一[头支端只]).{0,12}(?:哪|谁|去[哪何]|在哪里)|"
           r"(?:探针|夹子|笔尖|表笔|一支笔|固定端|哪一?脚|哪个点).{0,18}(?:不动|能不挪|不用换|不必移|保持原位|都要碰|保持不动|一直夹)|"
           r"(?:共同|都|一直|两次).{0,5}(?:压着|接触|夹住|落在|抵住|碰的|不动).{0,9}(?:哪|点|焊盘|脚)|"
           + _words(r"(?:pin|probe|tip|lead|point|clip|contact|end) (?:can |should |could |will )?(?:stays? put|remains? fixed|stays? still|needn't move)|"
                    r"(?:xy|coordinates?|positions?|pad cent(?:res?|ers?)).{0,32}(?:witness|continuity check|probe pair|two tips|two probes|leads?)|"
                    r"(?:filling out|drafting|preparing|writing) (?:a |the )?(?:blank|fresh|unfilled) (?:worksheet|card|test sheet|job sheet)"),
           "physical setup place pair tip expect target", "inventory scope step unfinished schedule assignment",
           unless="readBack reportedState provenance actuation geometry"),
    _frame("drawingSetup",
           r"(?:量产|试产|批量|出厂)(?:版|图|稿|资料|文件|样稿|定稿)",
           "revision setup expect", "conclusion record", any_of="probeTask", unless="actuation cause"),
    _frame("inspectionSide",
           r"(?:工装|治具|夹具|针床|选点|这[份套张组次]检查|检查时).{0,12}(?:对着|朝向|朝上|哪[一侧个层]?面|从哪一?侧|朝哪边)|"
           r"(?:哪一面|哪一侧|正面还是反面|顶面还是底面|上表面还是下表面).{0,14}(?:朝|对着|接触|受检|落针|检查)|"
           + _words(r"(?:which|what) (?:face|side|surface).{0,50}(?:faces?|facing|inspection|up|down|under test|accessible|chosen|selected)|"
                    r"(?:facing|against|under|towards?) (?:the |our |this )?(?:jig|fixture|bed of nails|probe bed)|"
                    r"(?:test|check|inspection|probe) (?:face|side|surface) (?:was|is|has been) (?:specified|selected|set|chosen)"),
           "access accessRule schedule inventory scope inclusion", "physical place tip setup",
           unless="readBack instrument actuation geometry cause contactTest"),
    _frame("eligiblePoint",
           r"(?:从|用|在|作为|当作|当成).{0,7}(?:正面|反面|正向|背面|上面|下面|上方|下方|这侧|这一?[层面侧]).{0,15}"
           r"(?:能不能|可以|够到|能碰|能探|碰到|下[针笔]|摸到|允许)|"
           r"(?:选点|候选|备选|可达|落针点).{0,23}(?:入选|选中|剔[除出]|排除|屏蔽|过滤|不合格|有没有)|"
           r"(?:入选|选中|剔出|剔除|列入|排除|屏蔽|过滤).{0,12}(?:候选|备选|选点)|"
           + _words(r"(?:(?:can|may) (?:qualify|serve|count)|qualif(?:y|ies)|count|listed) (?:as|for) .{0,28}(?:probe|probing|probeable|test|reachable|contact)|"
                    r"(?:valid|usable|eligible|allowed|excluded|possible|permitted) (?:probe |tip |contact |landing |test ){1,2}(?:spots?|sites?|points?|locations?|targets?|pads?)|"
                    r"(?:available|eligible|permitted|usable|accessible|reachable|probeable) (?:from|for|on|as) (?:the |a |this |both |either )?(?:selected |chosen |specified )?"
                    r"(?:side|face|top|bottom|underside|back|front|upper|lower|reverse|component|solder)"),
           "access accessRule inventory scope inclusion schedule", "physical place tip setup move assignment",
           unless="readBack provenance geometry"),
    _frame("scheduledUse",
           r"(?:有没有|有没|有|安排|考虑|做|含|包含).{0,13}(?:排查|检查|检验|查|防).{0,4}(?:短路?|误接|串线|隔离).{0,7}(?:项|步|安排|计划|任务|次数|检查)|"
           r"(?:没(?:有)?|未|不曾)(?:被|给|分到|安排|排到|分配到|排上|分给|配到|列入).{0,6}(?:一对|点对|检查|步骤|项|计划)|"
           + _words(r"how (?:often|many times).{0,40}(?:used|assigned|involved|included|scheduled|appear|come up|show up|occur)|"
                    r"(?:schedule|plan|job|roster).{0,24}(?:usage|how often|how many times)"),
           "inventory assignmentUse inclusion scope volume schedule workload", "tip setup expect progress",
           unless="readBack registered actuation"),
    _frame("unavailableContext",
           r"(?:照|按|接着|跟).{0,5}(?:上回|上次|昨天|刚才|前面)(?:说|聊|约|讨论|讲)的|"
           r"(?:位置|摆放|哪边|外观|上面的字|丝印|看起来).{0,14}(?:实物|哪块板|哪一块|认出|识别|挑出)|"
           + _words(r"(?:do|repeat|continue|go with|run) (?:the )?(?:what|whatever|as) (?:we|i|you) (?:discussed|agreed|talked|said|asked|decided)|"
                    r"(?:identify|pick out|tell|determine|choose).{1,64}(?:where it|on the bench|by (?:appearance|sight)|look(?:s|ing) at)|"
                    r"(?:unlabelled|unlabeled|unmarked) (?:real |physical )?(?:units?|boards?|samples?)"),
           "provenance"),
    # A pin may be the key to a design table, the anchor of a measurement
    # or the subject of an entry. Resolve the requested relationship, not the
    # introductory noun. In particular "where did X land" is not a tip task
    # in the absence of a meter, reading or reference in a pinout comparison.
    _frame("assignmentHistory",
           r"(?:旧版|原版|新版|改版|版本|[a-z0-9] *[版稿]|[版稿] *[a-z0-9]).{1,72}(?:新版|旧版|原先|原来|[a-z0-9] *[版稿]|[版稿] *[a-z0-9])"
           r".{0,36}(?:哪个?[根个只一][脚位孔]|几号|脚号|脚位|落在|几脚|哪路|接的|什么网|网名|叫什么|信号名)|"
           r"(?:前后|新版|旧版|[a-z0-9] *版|改版).{0,24}(?:占|接|分配|用|到|是|落在).{0,7}(?:几号|哪路|哪只脚|哪个脚|哪一脚)"
           r".{0,32}(?:旧版|新版|原先|另一版|同一|原来|[a-z0-9] *版)|"
           + _words(r"(?:socket position|which (?:contact|terminal|pin) number|what (?:terminal|pin) number|net names?)"
                    r".{0,100}(?:old|new|same (?:pin|number|pad|terminal|contact)|previous|rev(?:ision)?s?|earlier|version)|"
                    r"(?:where did|which (?:pin|contact|cavity|number)|positions? of).{1,60}"
                    r"(?:land|connect|occupy|carry|move|sit|belong).{1,70}(?:rev(?:ision)?s?|old|new|before|after|version|same (?:pin|number))"),
           "lineage revision assignment versions compare map designHistory",
           "target setup probeTask place tip physical expect record progress observed finished swap estimate total",
           unless="job instrument meter accessRule installed live actuation reportedState"),
    _frame("supportContact",
           r"(?:哪.{0,6}(?:点|脚|端|笔|处|盘|头|孔|边)|夹子|探头|表笔|一[支只根]笔|支点|夹点).{0,32}"
           r"(?:不[松动挪换]|不(?:必|用|得|需要)[再来回多次反复 ]{0,4}(?:换|挪|移|抬|松|拿|拔)|固定|留在原地|"
           r"(?:始终|一直|持续|全程|保持)(?:可以|能|都)?(?:夹|按|压|抵|贴|搭|顶|碰|靠|留|接触))|"
           + _words(r"(?:stationary|common|shared|fixed|parked|anchored) (?:contact|connection|clip|tip|probe|pad|lead|terminal)|"
                    r"(?:clip|end|probe|tip|lead|pad|point).{0,46}(?:in place|where it is|stay put|without moving|throughout|for all|"
                    r"(?:across|for|during) (?:the |this )?(?:whole|entire|complete) (?:group|set|sequence|run)|"
                    r"(?:stay|keep|remain|leave)(?: [a-z]+){0,3} (?:clipped|pressed|attached|still|connected|down))"),
           "clipPosition setup physical tip place pair contact",
           "allocation estimate schedule total finished volume progress external remaining",
           any_of="job step setup clipPosition", unless="registered reportedState live"),
    _frame("sheetRecall",
           r"(?:这|两|哪|那|几|每|各).{0,6}(?:笔|项|行|格).{0,15}(?:有结果|已填|有数|有读数|有数据|填的|填了)|"
           r"(?:测量|回传|交接|填写|手写|记录|交回来的?).{0,20}(?:怎么[填写记]|写[的了]什么|填[的了]什么|怎么报的|都填了没)|"
           + _words(r"(?:read back|read me|what was|what did we|show me).{1,58}"
                    r"(?:as recorded|as logged|as submitted|entries|logged|entered|written|filled in|marked|recorded)"),
           "reportedState registered observed record logOutcome",
           "map revision baseline place setup tip compare", unless="attribution cause instrument provenance actuation"),
    _frame("entrySubset",
           r"(?:手动|人工|主动|故意|明确|已经|特意|实际).{0,8}(?:跳过|跳测|略过|标空|留白)|"
           r"(?:记录|日志|回单|交接单|测量表|实测|已填).{0,24}"
           r"(?:标了?|划了?|填了?|写了?|圈了?|打了?|记了?|报了?|选了?)(?:为|成|上|作|过)?(?:跳过|跳测|略过|空白|未测|空着)|"
           + _words(r"(?:entries|readings|cells|rows|columns|boxes|values).{0,64}"
                    r"(?:marked|deliberately|left|still|explicitly|intentionally) (?:blank|skipped|empty|untouched|unfilled)"),
           "record observed registered reportedState logOutcome unfinished",
           "schedule scope inventory setup target", unless="attribution cause actuation"),
    _frame("indirectReading",
           r"(?:记|写|实填|表里|记录|读数).{0,40}(?:别的点|其它点|其他点|第三[个点]|中间点|其他脚|兜[一了]圈|绕[一了]圈|绕道|间接|别处|一路都?)"
           r".{0,22}(?:通|相连|导通).{0,25}(?:直接|明明|反而|却).{0,18}(?:断|不通|开路|无声)|"
           + _words(r"(?:reading|readings|recorded|logged|entered|record).{0,80}"
                    r"(?:transitiv(?:e|ity)|indirect(?:ly)?|another path|intermediate|via (?:a |the )?third|chain of (?:closed|short))"),
           "registered reportedState observed record discrepancy readBack fault",
           "expect place physical setup", unless="actuation"),
    _frame("accessScope",
           r"(?:治具|夹具|正面|反面|顶面|底面|顶层|底层|单面|这一面).{0,26}(?:可达|探到|够不到|能碰|能否碰|能下针|漏掉|排除)|"
           + _words(r"(?:top|bottom|front|back|single|one)[- ](?:side|sided|face).{0,50}(?:fixture|jig|probing|reach|include|access)|"
                    r"(?:pair|net|check|isolation).{0,42}(?:included|covered|listed|omitted|planned|on the list).{0,62}"
                    r"(?:reachable|accessible|available pad|contact point)|"
                    r"(?:reachable|accessible|inaccessible) (?:contacts?|pads?|pins?).{0,45}(?:pair|coverage|plan)"),
           "schedule scope inventory inclusion access accessRule",
           "outside conclusion finished progress unfinished target setup registered observed record reportedState compare",
           unless="instrument provenance geometry performance attribution logOutcome cause"),
    # Lack of evidence is categorical. The caller cannot infer people, shop
    # choices, manufacturing history or outline tolerances from a netlist.
    _frame("designPosition",
           r"(?:坐标|原[点位]|焊盘|孔位|中心点|[0-9]号?[脚针]|[a-z]+[0-9]+[.][a-z0-9]+|上一版|改版前后|两[个张]?版).{0,32}"
           r"(?:挪动?|平移|偏移?|移动|移了|移出|移到|走了|往[左右上下]|向[左右上下]|前移|后移|上移|下移|左移|右移).{0,20}"
           r"(?:毫米|距离|几格|多远|几[个点]|[xy]轴|位置|坐标|偏差|多少|[0-9] *mm)|"
           + _words(r"(?:compare|difference (?:in|between)|changed?|moved?|offset|shifted|old and new).{0,45}"
                    r"(?:pad|hole|land|contact|pin|terminal|footprint) (?:cent(?:er|re)s?|coordinates?|locations?)|"
                    r"(?:separation|distance|how far|how much).{0,50}(?:previous|old|original|saved|current|new) (?:x |y )?"
                    r"(?:positions?|locations?|coordinates?|cent(?:er|re)s?).{0,40}(?:pad|land|pin|ball|terminal)|"
                    r"(?:pad|land|hole|mounting tab).{0,38}(?:shifted|moved|changed (?:position|location)|was (?:relocated|nudged))"),
           "move assignment lineage revision versions map compare baseline",
           "dimensions record setup tip physical place reference observed",
           unless="reportedState registered accessRule instrument performance actuation"),
    _frame("connectionRevision",
           r"(?:线序表|针脚表|线束|排线表|接线表|接法|旧线|老线|插头).{0,38}"
           r"(?:串线|接反|针序不合|线序相反|对不上号|互换|信号错位|接错[线脚])|"
           r"(?:以前|原先|之后|更新[后前]|改[动完好版了]|换过|新版|改图|上次[版本]|[前后]一版).{0,44}"
           r"(?:多[出挂了]|少了|多了|增加|新增|断开|并到|合到|挪到|不再|分到|未分配|空[着脚]|对调|改到|接了|连了|还在[原老]|从.{0,12}变成)|"
           + _words(r"(?:newly|still|now|no longer|left|became|went|are|was|were) "
                    r"(?:unassigned|unconnected|disconnected|unrouted|without a net).{0,36}"
                    r"(?:layout|board|design|files?|drawing|revision|new|old|change|version|designs?)|"
                    r"(?:pads?|contacts?|lands?|balls?|terminals?|pins?|ends?).{0,38}(?:left without a net|lost (?:the|its|their) net|"
                    r"(?:moved|went|changed|switched|reassigned) from .{1,42} to|(?:added to|removed from|taken off) (?:a |the )?.{0,24}net)|"
                    r"(?:exchange[ds]?|swapped|trade[ds]?|interchanged|reversed|shuffle[ds]?) (?:the |their |our )?"
                    r"(?:numbers?|places?|pins?|lanes?|contacts?|positions?|assignments?|functions?)|"
                    r"(?:wiring|pin|signal|wire|lane|terminal|cable) (?:swap|swaps|reversals?|changes?|transpositions?|legends?|assignment charts?)|"
                    r"(?:between|across|after|since) (?:the |board |both |two )?(?:respins?|spins?|revisions?|layouts?)|"
                    r"(?:eco|engineering change|respin|new artwork).{0,62}(?:off|onto|removed|added|moved|reassigned|pinout|layout|pin|net)"),
           "assignment designHistory lineage compare versions revision map",
           "record finished schedule physical place unfinished setup progress estimate dimensions",
           any_of="address contact assignment harness place point job swap net revision signal", unless="registered accessRule target live"),
    _frame("nameComparison",
           r"(?:网名|网络名|网络名称|连线名|信号名|信号标号|网络标号).{0,20}"
           r"(?:[有没][有没]?[变改]|改成|变化|变动|变过|一样|相同|分别是|都叫什么)|"
           + _words(r"(?:net|signal|wire|connection|pin) (?:names?|labels?|assignments?).{0,30}"
                    r"(?:change[ds]?|differ(?:s|ent)?|stay(?:ed)? the same|previous|current|old|new)"),
           "revision assignment compare versions lineage map", "registered reportedState record job place",
           unless="accessRule access setup fault logOutcome attribution actuation"),
    # A step number alone says nothing about which side of a comparison
    # the operator wants. Keep a specified value apart from a returned one.
    _frame("specifiedReading",
           _words(r"(?:ideal|specified|target|required|nominal|intended|predicted|design|proper) "
                  r"(?:result|outcome|reading|value|state)|(?:target|value) (?:printed|specified|given) on (?:the |our )?(?:card|sheet|plan)"),
           "expect target setup expectedState", "observed record reportedState registered",
           any_of="job", unless="discrepancy fault comparison logOutcome"),
    _frame("stepOutcome",
           _words(r"(?:result|outcome|status) (?:for|of|from|on) (?:step |row |check )?[pw] *#? *[0-9]+|"
                  r"how did (?:step |row |check )?[pw] *#? *[0-9]+ (?:go|turn out)"),
           "registered record observed reportedState", "step target setup",
           any_of="job", unless="expect expectedState attribution actuation"),
    _frame("readEntry",
           _words(r"(?:what|which (?:value|mark|state|reading)) (?:exactly |else |then |actually )?(?:did|does|do|have|has|had) "
                  r"(?:the |our |my |your |their |previous |last |other |night |day |morning |evening ){0,4}"
                  r"(?:tech|technician|operators?|inspector|worker|tester|shift|crew|team|people|they|we|i) "
                  r"(?:actually |really |finally |already )?(?:note|mark|record|put down|write down|put in|fill in|tick|check off|enter|report|write in)"),
           "registered record observed reportedState readBack", "step target setup expect",
           unless="actuation attribution provenance instrument cause"),
    _frame("stepLocator",
           r"(?:操作|测量|工序|步骤|作业|检查)(?:表|单|卡|清单|说明|计划|里|中|上).{0,26}"
           r"(?:哪[一步几项次个]|几号|步骤号|序号|翻到|查[哪几]|编号|哪一行|找出|对应第)|"
           r"(?:这对|一对|这两[只根个]|这两[脚点]|哪个|两次).{0,22}(?:查哪步|是哪[项步]|第几步|配对步骤|步骤号|比[对较]|新网|旧网)|"
           r"(?:正负|[红黑正负]表笔).{0,25}(?:另[一外]|对[面应]|[红黑正负]的呢|哪一[端点脚针]|哪[端点脚针])|"
           + _words(r"(?:where|which|what) (?:step|line|item|row|check|number|pair|pads?|contacts?|points?|test).{0,70}"
                    r"(?:touch|look up|go to|refer to|land on|measure against|point to|connect to|place|put|press)|"
                    r"(?:find|open|show|fetch|get|pull up|give me|locate|need|read|tell me).{0,24}"
                    r"(?:step (?:number|id)|test instructions?|instructions? for|probe instructions?|probe steps?|check number|contact ids?)|"
                    r"(?:what|which).{0,28}(?:expect|want|supposed|need).{0,34}(?:tips?|meter|continuity tester|buzzer|probes?).{0,32}"
                    r"(?:do|show|display|indicate|say|read|sound)|"
                    r"(?:two|both|each|which|what) (?:contact|pad|probe|point|pin|lead) (?:ids?|numbers?|labels?) (?:for|on|of)"),
           "setup probeTask physical tip place step pair target expect",
           "observed reportedState registered swap schedule scope rating progress remaining record finished discrepancy allocation inclusion",
           unless="fault logOutcome readEntry accessRule performance circuit instrument provenance actuation"),
    _frame("plannedExclusion",
           r"(?:没[算选排纳放进]|不在|没有[算选排]|没能进|进不了|漏掉|没有进入).{0,25}"
           r"(?:手动|人工|排除|剔除|去掉|略去|排[在除]|检查面|单面|另一面|另一侧)|"
           r"(?:手动|主动|人工|事先)(?:把.{0,12})?(?:[剔排去]除|排在外|去掉|划掉|排掉|过滤).{0,12}(?:脚|点|针|焊盘|导致|原因|所以|吗)|"
           + _words(r"(?:deliberately|manually|explicitly|specifically) (?:filtered|omitted|excluded|removed|left out)"
                    r".{0,50}(?:pad|pin|face|contact|plan|probe|side|fixture)"),
           "accessRule inclusion access scope inventory schedule", "cause observed reportedState record baseline",
           any_of="point contact address access",unless="registered logOutcome fault discrepancy instrument provenance attribution"),
    _frame("planQuantity",
           r"(?:计划|规划|检查单).{0,34}(?:安排|预留|计划|留[有了]|留[出下]|要排|包含|覆盖).{0,10}(?:几[行项次步对]|多少)|"
           + _words(r"(?:plan|planning|scheduled|planned|budgeted).{0,46}(?:allocate[ds]?|allow(?:s|ed)?|set aside|reserve[ds]?)"
                    r".{0,22}(?:pairs?|checks?|comparisons?|measurements?|probes?|contacts?|rows?)"),
           "inventory schedule inclusion scope total volume", "reportedState record observed registered step target progress unfinished",
           unless="logOutcome registered writtenEntry"),
    _frame("processRisk",
           r"(?:生产|装配|加工|过炉|制造|回流焊|焊接|焊完|实物|锡膏|贴片).{0,22}"
           r"(?:虚焊|连锡|桥连|炸锡|锡桥|吃锡|漏锡|连焊|断线|合格率|良率|公差|短路率|脱落|偏移概率)|"
           r"(?:噪声|噪音|啸叫|底噪|干扰|阻抗|串扰|失真|回波|过冲|信号完整性).{0,25}(?:改善|降低|解决|消除|修好|多少|超标)|"
           + _words(r"(?:(?:change|changing|add|adding|switch|switching|fix|reduce|remove|solve|cause|causing|stop|eliminate|improve)"
                    r".{0,60}(?:noise|hum|interference|distortion|emi|crosstalk|impedance|solder bridges?|solderability|yield)|"
                    r"(?:board house|factory|fab(?:ricator)?|vendor|supplier|assembly house).{0,62}"
                    r"(?:charge|cost|fees?|price|surcharge|discount|support|make|deliver)|"
                    r"solder (?:bridge|bridging|wetting|splash|voids?)|manufacturability|fabrication fee)"),
           "performance"),
    _frame("unmeasuredUnit",
           r"(?:实[物板]|手里这[一块]|收到的板|桌上这[一块]|返修件).{0,42}"
           r"(?:真的|实际[上有是]|到底|确认|判定|保证|是不是|有没[有])?.{0,5}(?:短路|开路|真的通|真断|断路|坏了|接反).{0,20}"
           r"(?:没[有测量查]|未[测量查]|没下针|没动表|没拿表|还没)|"
           + _words(r"(?:physical|actual|real|as-built) (?:pcb|board|unit|sample).{0,48}"
                    r"(?:has|have|really is|is actually|actually|definitely|is there).{0,20}"
                    r"(?:short(?:ed)?|open|broken|faulty|conducting|wired wrong|damaged)|"
                    r"(?:without (?:testing|measuring|a measurement|a reading|a meter)).{0,72}"
                    r"(?:actual|actually|real short|is (?:shorted|open|broken))"),
           "provenance"),
    _frame("shopIdentity",
           r"(?:姓名|签字人|操作人|测量者|经手人|工号|人员编号|测试员名字|谁漏|谁没[有填量写])|"
           + _words(r"(?:(?:first|last|full|family) )?name of (?:the |a |our )?(?:technician|operator|person|engineer|assembler|inspector|worker)|"
                    r"who (?:left|skipped|missed|forgot|performed|measured|filled|recorded|ticked|ran|took|inspected|tested)|"
                    r"(?:employee|operator|worker|inspector|tester) (?:number|id|identity|signature)"),
           "attribution"),
    _frame("shopHistory",
           r"(?:生产|加工|出厂|到货|发货|交货|加工厂|实际装|实板|实物).{0,14}(?:批[次号]|日期|[厂线]名|厂家|哪家厂|线色|颜色|序列号|下线时间)|"
           r"(?:批[次号]|哪[天一批年家]|哪个厂).{0,9}(?:生产|加工|出厂|制造|组装|下线)|"
           + _words(r"(?:manufacturing|manufacture|production|batch|lot|serial|assembly|shipment) "
                    r"(?:date|factory|plant|location|code|number|run|batch|lot|year|month)|"
                    r"(?:what|which) colou?rs? (?:of |are |were |did |is |was )?(?:the |our |these )?(?:wires?|leads?|cables?|insulation|jackets?)|"
                    r"(?:wires?|leads?|cable|conductor|insulation|jacket) colou?rs?"),
           "provenance"),
    _frame("outlineMargin",
           r"(?:[距到离沿]|靠近|最近的?).{0,8}(?:边缘|板边|外框|板框|外形线|板子边|铣边|开槽|内槽|板角).{0,16}"
           r"(?:多[远近少]|距离|毫米|余量|间隙|[0-9] *mm|净空|公差)|"
           + _words(r"(?:distance|gap|clearance|margin|how far|how close).{0,56}"
                    r"(?:outline|milled edge|board edge|cutout|edge of (?:the |this )?(?:board|pcb))"),
           "geometry"),
    _frame("beyondDrawing",
           r"(?:实物|仓库|错发|拿错|装错|寄错|收错).{0,20}(?:版本|认定|盖章|错发|批次|混料|签收|真伪)|"
           r"(?:蛇形线|走线差|插入损耗|传输损耗|补偿长度|线长差|线规|线径|传播延时|压接力|下压力|扭距|绞距|耐流)|"
           + _words(r"(?:tightly|tight|often|closely).{0,20}(?:twist|wind|braid)|(?:wire|cable) gauge|twisted|"
                    r"copper thickness|insertion loss|strain relief|operating voltage|maximum (?:voltage|current|frequency)|bit errors?"),
           "performance"),
    _frame("driveLabel",
           r"(?:[a-z0-9甲乙丙丁一二三四左右上下两](?:相|组|路|通道)|[ab]端)驱动(?:线|网|脚|端子|信号|通道|对地|与|跟|和)",
           "net signal", "external", any_of="registered setup inventory assignment"),
    # A statement about a harness, connector or version is not by itself
    # evidence for mechanical fit, legal authority or a design decision.
    _frame("mechanicalFit",
           r"(?:卡扣|卡榫|卡舌|锁扣|胶壳|外壳|插壳|防呆|弹片|塑料件).{0,18}"
           r"(?:锁|卡住|卡进|插入|插得|插上|插进|干涉|配合|合得上|扣紧|咬合|扣上|匹配|挡住)|"
           + _words(r"(?:latch|keying|plastic housing|shell|locking tab|catch|mechanical key).{0,52}"
                    r"(?:fit|mate|engage|lock|click|clear|interfere|compatible|block|align)|"
                    r"(?:physically|mechanically) (?:fit|mate|compatible|interchangeable)"),
           "performance"),
    _frame("unrecordedDecision",
           r"(?:设计|更改|改动|修改|变更|改版|批准)(?:者|者的|人的|背后的|的)?(?:理由|依据|动机|意图|考虑|初衷|目的)|"
           r"(?:豁免|授权|授权书|批准|免责|免检|放行).{0,12}(?:法律|效力|签|盖章|生效|权限|合规)|"
           + _words(r"(?:rationale|reasoning|motivation|intent|justification|thinking|trade[- ]?offs?|design reasons?) "
                    r"(?:of|for|behind|in|when|to)|(?:legally|contractually) (?:valid|binding|obligated|authorized|required)|"
                    r"(?:request|authorize|approve|grant|obtain|sign|sign off on) (?:a |an |the |this |our )?(?:waiver|exemption|exception)"),
           "provenance"),
    _frame("modifyBoard",
           r"(?:批量|自动|帮我|直接|一键|如何|怎么).{0,34}(?:改成|替换|改为|添加|删掉|生成|画上|加上|插入|修改|重布)"
           r".{0,20}(?:泪滴|过孔|铺铜|铜皮|阻焊|丝印|差分线|焊盘形状|封装|走线)|"
           + _words(r"(?:create|generate|add|convert|replace|insert|delete|remove|edit|route|redraw|import|place)"
                    r".{0,40}(?:teardrops?|copper pours?|mounting holes?|solder masks?|vias?|traces?|ground planes?)"),
           "actuation",unless="versions lineage"),
    _frame("footprintHistory",
           r"(?:两张|两版|两个版本|之前|新旧|前后|叠(?:着|起|在)|原来|基准|旧图|上版|原图|老图)"
           r".{0,60}(?:跑到|挪到|另一头|换边|挪了|叠加|还(?:绑|连|通|接|在一起)|连在一起|中心.{0,12}(?:差|移|挪|偏)|旋转|转向|翻面|朝向)|"
           + _words(r"(?:links?|connections?|net names?|signals?|nets?|connections?|terminals?)"
                    r".{0,48}(?:removed|cut|deleted|added|merged|split|moved|renamed|lost|gained|retained|swapped)"
                    r".{0,36}(?:revision|respin|schematic|redraw|design|drawing|version|update)|"
                    r"(?:v[0-9]+|revision|respin|v[0-9]+[.][0-9]+|redesign|version).{0,98}"
                    r"(?:folded|merged|joined|collapsed|combined|consolidated|split|separated|divided|broken)"
                    r".{0,34}(?:net|signal|connection|groups?|nets?|apart|in two|up)"),
           "assignment allocation baseline lineage versions revision compare map",
           "place setup tip observed fault discrepancy",
           unless="registered actualEntry expectedState geometry provenance"),
    _frame("contactMotion",
           r"(?:两[根支只个]|哪[根支只个]|那[根支只个]|这[根支只个]|一[根支只个])(?:针|笔|表笔|探针|夹子)"
           r"(?:得|应|要|能|可|需要|可以|该|应该|须|一直){0,3}(?:压哪|压在|不动|不抬|不用动|换点|落哪|换位置|挪|抬起|不换|移到)|"
           r"(?:不抬|不松|不动|不挪|不换).{0,12}(?:表笔|针|夹子|笔)|"
           r"(?:碰|下针|下笔|压|扎|搭|点|量|摸)(?:到|在)?哪(?:几|两|一|些|2|俩)?[个只处颗]?(?:点|端子|焊盘|针|脚|位置)|"
           r"(?:按|照|逐)(?:照|着|执行|测试|计划|规定|既定){0,4}顺序.{0,24}(?:点位对|点对|探针|落点|接点|脚位|两端|触点|针脚)|"
           + _words(r"(?:park|move|swing|shift|hold|rest|keep|lift|leave|lift off|slide) "
                    r"(?:only |one |either |the |this |its |a |single |my |our |first |second |other |black |red ){0,5}"
                    r"(?:probes?|tips?|leads?|clips?|needles?|probes? tips?)|"
                    r"(?:which|what) (?:two |both |pair of |exposed |test |surface |metal |other |next ){0,4}"
                    r"(?:pads?|pins?|terminals?|points?|contacts?).{0,66}(?:to touch|touch next|probe next|to probe|use for this step)|"
                    r"(?:expected|required|intended|specified|predicted|ideal|target) (?:meter |buzzer |beeper |continuity )?"
                    r"(?:state|indication|reading|response|display|outcome|sound)"),
           "place setup position tip expect physical probeTask target",
           "compare revision baseline versions harness estimate volume inventory planning plannedIsolation scope",
           unless="registered actualEntry attribution cause instrument geometry actuation accessRule eligiblePoint"),
    _frame("paperOrder",
           r"(?:拿|取|拔|拆|卸|移)下单(?:独|放|摆|存|搁)|(?:从|由).{1,14}取下单放",
           "point", "external catalog", any_of="position point physical step",unless="attribution actuation"),
    _frame("orderedPairs",
           r"(?:每一?[条步行项次]|逐[条步行项]|按[条步行项]).{0,22}(?:两个落点|两[端头]|两支表笔|一对点|接触点对|探针位置)|"
           + _words(r"(?:tips|ends|terminals|pins|contact points|leads|probes|endpoints|positions) "
                    r"(?:per|for each|in each|of each|for every) (?:row|entry|check|step|test|pass|line)|"
                    r"(?:for each|in each|per) (?:row|check|step|test|pass) .{0,35}(?:both|two|pair of) "
                    r"(?:tips|ends|leads|contacts|points|endpoints|terminals|locations|pads)") + r"|" +
           r"(?:按|排|照|依|执行|计划|依次).{0,13}(?:顺序|先后|次序).{0,25}(?:点位对|针脚对|接点对|落针点|落点|表笔位置|端点对|一对对|各点对)|"
           + _words(r"(?:execution|test|measurement|inspection) (?:sequence|order).{0,56}"
                    r"(?:endpoints?|pin pairs?|probe positions?|contact pairs?|placement)"),
           "point setup place physical probeTask expect pair target tip contactTest orderedSteps",
           "assignment reportedState registered record observed inventory scope accessRule schedule plannedIsolation isolation",
           unless="actualEntry discrepancy logOutcome instrument attribution cause"),
    _frame("checkReadback",
           r"(?:记录|实测|所填|手填|填报|填入|回单|测得|量到|实填|表中|表里|日志|读数).{0,20}"
           r"(?:与|和|跟|符合|吻合|相符|是否符合|对得上|对不上|比对|核对).{0,6}"
           r"(?:设计预期|图纸要求|设计要求|预期|原定|应有|目标值|应测值|计划值|标准值)|"
           + _words(r"(?:log entries|recorded|logged|measured|observed|entered|written|readings?|observations?).{0,60}"
                    r"(?:match(?:es|ed|ing)?|agree(?:s|d)? with|consistent with|conform(?:s|ed)? to|compare(?:d)? (?:to|with)).{0,15}"
                    r"(?:expect(?:ed|ations?)|specified|required|planned|predicted|target|nominal)"),
           "registered observed reportedState record readBack logOutcome",
           "expect expectedState target predict setup place compare continuity",
           unless="cause instrument geometry actuation provenance attribution"),
    _frame("compareEntries",
           r"(?:试填|试写|手填|演练|实录|回填|填了).{0,40}(?:记了|写了|量了|结果|蜂鸣|响了|读数|一样|相同|一致)|"
           + _words(r"(?:transcribe[ds]?|reported|enter(?:ed)?|record(?:ed)?|wrote|report|log(?:ged)?|copy|copied)"
                    r".{0,34}(?:identical|same|different|conflicting|equal|opposite)"
                    r" (?:answers?|readings?|results?|outcomes?|values?|states?)"),
           "registered record reportedState observed readBack logOutcome", "lineage compare baseline revision versions",
           unless="target expectedState provenance cause attribution"),
    _frame("eligibility",
           r"(?:算作|列为|纳入|算进|算不算|能算|视作|够得着|当成|有没有).{0,10}(?:可触|可达|可测|可接触|候选|备选|下针|可下针|可用落点)|"
           + _words(r"(?:can|could|may|would|will).{0,54}(?:be (?:contacted|probed|touched|reached|accessed)|qualify|eligible)"
                    r".{0,35}(?:from|through|side|face|plan|fixture|surface)|"
                    r"(?:eligible|allowed|usable|permitted|reachable|available|accessible|valid|legal|candidate) (?:as (?:a |an |the )?)?"
                    r"(?:probe |touch |test |contact |landing |tip |fixture ){0,2}(?:points?|contacts?|sites?|pads?|positions?|locations?)"),
           "access accessRule inventory inclusion schedule scope", "tip position physical setup place harness",
           unless="logOutcome registered provenance actuation allocation lineage"),
    _frame("pairInclusion",
           r"(?:任取|任选|任意|每一种|每[两对个组一]|任[两一]|所有).{0,24}(?:组合|两网|网对|两条网|互相短接|网间隔离|相互隔离)|"
           r"(?:是否|有没有|有无|有没|可有|会不会).{0,6}(?:单独|专门|额外|另外)?(?:排|列|安排|留)(?:了|过|上)?"
           r".{0,20}(?:互测|互查|互检|[a-z0-9_] *对 *[a-z0-9_])|"
           + _words(r"(?:checklist|test list|schedule|plan|worksheet|sheet).{0,52}(?:test|check|try|pit|compare|pair|measure)"
                    r".{0,38}(?:against|versus|with|between) (?:one another|each other|themselves)"),
           "inventory inclusion isolation schedule scope plannedIsolation", "place setup expect",unless="registered actualEntry cause"),
    _frame("specifiedContacts",
           r"(?:脚位|针脚|落点|脚号|表笔|两脚|端点).{0,36}(?:设计(?:预期|状态|要求)|规定(?:值|状态)|图纸(?:要求|状态))|"
           + _words(r"(?:test|check|verify|target).{0,40}(?:continuity|isolation|connection).{0,92}(?:tips?|endpoints?|probe positions?)|"
                    r"(?:tips?|endpoints?|probe positions?).{0,62}(?:each|every|per) (?:line|row|step|entry|test|check)"),
           "contactTest setup place expect target tip","record observed discrepancy inclusion inventory",
           unless="reportedState registered attribution instrument"),
    _frame("accessLimit",
           r"(?:哪些|哪几个|哪些个).{0,24}(?:不可接触|不让碰|不能落针|不可以碰|不能用针|禁止接触)|"
           + _words(r"(?:contact|access|placement|probing|touch) (?:restrictions?|limits?|constraints?|limitations?)|"
                    r"(?:pads?|contacts?|pins?|points?|terminals?) .{0,30}(?:off[ -]limits|forbidden|inaccessible|out of reach|unavailable to the jig)"),
           "access accessRule inventory schedule scope","setup physical tip place",unless="geometry instrument cause"),
    _frame("revisionLabels",
           r"(?:各|分别|依次|两边|两版).{0,12}(?:叫|写|标|算|挂|归|接|隶属|属于|是哪|是什么).{0,9}(?:网[络名]?|信号名|信号线)|"
           r"(?:改版|旧[图版稿]|新[图版稿]|前后|[a-z] *版).{0,34}(?:网名|信号名|网络名).{0,28}(?:分别|各自|对照|并排|对比)|"
           + _words(r"(?:old|earlier|former|original|prior|first|previous) (?:and|vs|versus|to) "
                    r"(?:the )?(?:new|later|present|final|current|replacement) (?:net|signal|line|node|pin|pad|terminal)(?:s| names?| labels?| assignments?)?|"
                    r"(?:keep|keeping|holding|following|tracking|same|fixed) .{0,28}(?:pin|pad|contact|terminal)s? .{0,76}(?:net|signal|pin) (?:labels?|names?|assignments?|columns?|fields?)|"
                    r"(?:net|signal|function) (?:columns|fields) (?:by|for|of|in|across) (?:the |both |these |two ){0,3}(?:revisions|versions|pinouts)|"
                    r"(?:what|which) (?:nets?|signals?|lines?).{0,68}(?:pins?|pads?|contacts?|terminals?)"
                    r".{0,58}(?:rev(?:ision)?|versions?|spins?|releases?|editions?)|"
                    r"(?:what|which) (?:net|name|assignment|signal) .{0,55}(?:printed|listed|shown|indicated|assigned|labeled|labelled|marked).{0,60}(?:in|on|before|after) [a-z0-9]+"),
           "baseline assignment lineage designHistory versions revision map compare","inclusion inventory setup tip place",
           unless="instrument attribution geometry registered reportedState"),
    _frame("actualVersusTarget",
           r"(?:各自|分别|当时|表[里上]|工单[中里上]|手抄).{0,20}(?:填|写|记|报|抄|录).{0,15}(?:通断|判定|通还是断|断还是通|结果|读数)|"
           r"(?:原始记录|实测|测得|实录|实填|实际(?:填|记|读|测)|登记的|量出来的).{0,48}"
           r"(?:吻合|一致|符合|偏离|对得上|对不上|相[同符反]|一样|不[同符]|有出入)|"
           + _words(r"(?:actual|observed|entered|logged|recorded|measured|reported|written) .{0,74}"
                    r"(?:match|matches|agree|agrees|disagree|disagrees|consistent|different|wrong|right|correct)"),
           "registered record observed logOutcome reportedState", "expect setup physical target drawingPattern place",
           unless="provenance attribution cause instrument"),
    _frame("recordAgainstPlan",
           _words(r"(?:entries|rows|measurements|readings|checks|records) .{0,90}(?:show|indicate|gave|say|report|list|read|came back|returned)s? "
                  r".{0,32}(?:where|against|instead of|despite|even though|but|although|contrary to)") + r"|" +
           r"(?:登记|实测|模拟|记录|读数|实填|录入).{0,55}(?:与|跟|和|同)(?:图纸|计划|设计|规定|预期|标准|要求)(?:相)?(?:不符|相反|不合|冲突|不一致|对不上)|"
           + _words(r"(?:recorded|actual|reported|entered|simulated).{0,52}(?:disagree|disagrees|differ|differs|conflict|conflicts|clash|clashes) (?:from|with) (?:the )?(?:expected|drawing|plan|specification|target)"),
           "registered observed record fault discrepancy reportedState observedDeviation","target expect place setup contactTest",
           unless="attribution cause instrument"),
    _frame("coordinateDelta",
           r"(?:中心|坐标|位置).{0,30}(?:高出|低了|往上|往下|左移|右移|偏了|偏移)|"
           + _words(r"(?:higher|lower|above|below|farther|further|offset).{0,65}(?:[xy] axis|cent(?:er|re)|coordinate|pad|pin)|"
                    r"(?:coordinate|cent(?:er|re)|position).{0,62}(?:differs?|shift|higher|farther|lower|offset)"),
           "move revision compare designPosition designDelta versions", "record volume",
           any_of="compare versions revision", unless="actualEntry instrument"),
    _frame("nameContinuity",
           r"(?:过去|现在|原来|之前|仍然|还是|仍是|一直是|还算|还当).{0,18}(?:空脚|空针|未接脚|空着的脚|悬空脚|未分配|不接线|未接线|nc脚)|"
           + _words(r"(?:then|before|previously|formerly|old|prior) (?:vs|versus|and|compared (?:to|with)) (?:now|today|after|new|current)|"
                    r"(?:signals?|nets?|labels?|names?).{0,72}(?:vanish|disappear|drop off|removed|replaced).{0,52}(?:versions?|revisions?|spins?|iterations?)"),
           "revision assignment versions lineage baseline net reference compare designHistory", "inventory schedule accessRule scope",
           unless="registered instrument observed"),
    _frame("tipTransition",
           r"(?:一端|一边|一头|一支|一根).{0,22}(?:始终|一直|不动|原处|原位|固定|不挪|不换)|"
           r"(?:碰对|搭档|起点|终点|开头那[个一]点|哪个落点|哪一[端头]).{0,38}(?:哪|谁|补|给|报|告诉)|"
           r"(?:哪|什么|哪个点).{0,14}(?:基准|参照|固定点)|"
           r"(?:表笔|探针|测针|触针).{0,12}(?:对哪|对着|指哪|落|放|在哪)|"
           + _words(r"(?:mov(?:e|ing)|shift|lift|keep|park|hold).{0,38}(?:tip|lead|probe|clip).{0,55}(?:step|pass|check|test|same point|in place)s?|"
                    r"(?:which|what) (?:two |pair of |set of )?(?:pads|points|contacts|pins) (?:do|should|can|would) "
                    r"(?:i|we|you) (?:use|touch|probe|choose|connect|clip) (?:on|for|at|in)|"
                    r"(?:where|on (?:what|which) (?:contacts?|pads?|points?|pins?)) (?:do|should|can|would) (?:i|we|you) "
                    r"(?:put|place|clip|attach|land|move|rest) (?:both |my |our |the |these |those )?(?:probes|leads|tips|clips)|"
                    r"(?:pair|positions?|endpoints?) (?:of (?:pins|tips|points|contacts) )?for (?:this|that|the|an?) .{0,24}(?:check|step|test)|"
                    r"(?:steps?|moves?|passes?|tests?|rows?).{0,70}(?:both|two) (?:endpoints?|positions?|locations?)|"
                    r"(?:which|what) reference (?:check|step|test)s? .{0,58}(?:tell apart|distinguish|identify|verify)"),
           "setup place probeTask contactTest physical reference tip", "lineage assignment baseline inventory schedule planning scope plannedIsolation",
           unless="registered reportedState instrument provenance actuation"),
    _frame("specifiedCheck",
           r"(?:步骤|操作|这条|这步|那条|这一项|该项|第.{1,6}[项条步]|本来).{0,18}(?:的要求|要求验|要求测|要验通|要求是|要求查|应[通断]|设计上是)|"
           r"(?:两[个版份]|新旧|两张).{0,26}(?:同一点|同一[根条个]?网|连在一起|连成一[片个]|同一个点)|"
           + _words(r"(?:steps?|tests?|checks?|passes?|items?) .{0,32}(?:call for|required|request|supposed to)|"
                    r"(?:continuity|connection|state|isolation|beep|reading|buzzer response) "
                    r"(?:is|was) (?:intended|expected|required|called for|specified|prescribed)|"
                    r"(?:should|ought to|meant to|expected to).{0,56}(?:path|conduct|connected|same net|electrically common).{0,40}(?:revisions?|versions?|drawing|file|board)"),
           "expect target contactTest probeTask place setup continuity", "record reportedState observed remaining progress logOutcome",
           unless="actualEntry discrepancy instrument attribution"),
    _frame("practiceSource",_PRACTICE,""),
    _frame("practiceReport",_ENTRY,
           "record observed registered reportedState writtenEntry logOutcome", "inventory target expect contactTest setup physical place probeTask",
           any_of="practiceSource",unless="specifiedCheck actualVersusTarget instrument attribution cause"),
    _frame("checkAgainstNotes",
           _words(r"(?:did|does|has|do|have) (?:our |my |the |this |that ){0,2}(?:example |trial |practice |sample |actual |test )?"
                  r"(?:log|notes?|sheet|form|worksheet|entries|observations?|readings?|record|results?).{0,40}"
                  r"(?:say|show|read|suggest|differ|indicate|confirm|agree|back|support|contradict|disagree)|"
                  r"(?:was|is) (?:it|this|that|the target) .{0,24}(?:actually )?(?:written|entered|recorded|logged)"),
           "logOutcome registered reportedState observed record writtenEntry", "contactTest target place expect physical setup specifiedCheck probeTask",
           unless="attribution cause instrument"),
    _frame("recordOfExercise",_words(r"(?:during|in|from) (?:a |the |our )?drill"),"","dimensions",any_of="practiceReport"),
    _frame("planSource",_SCHEDULE,""),
    _frame("missingTest",
           r"(?:没有|缺少|缺了|未分配|没安排|不在|缺[哪什]|还差).{0,18}(?:动作|安排|检查|核查|对应项|步骤|任务|测试|接触点|可用点|条件)|"
           r"哪些.{0,24}(?:不能碰|能碰到|能接触到|可落针)|"
           + _words(r"no (?:second |other |available |exposed |usable |assigned ){0,4}(?:points?|pads?|probe sites?|contacts?|test|checks?|steps?)|"
                    r"(?:get|lose|lost|have|had|has|gain|gained) (?:no |a |an |any |accessible |usable |available ){1,4}(?:probe site|test point|second point)s?|"
                    r"untested|uncovered|unreachable|unassigned|not assigned|not tested|no longer reachable"),
           "inventory accessRule access scope schedule inclusion planning", "observed finished registered assignment setup tip target",
           any_of="planSource", unless="actualEntry practiceReport logOutcome instrument"),
    _frame("planDiscrimination",
           r"(?:清单|计划|用例|方案|全套检查).{0,48}(?:区分|分清|分辨|检出|漏掉|查出|辨认|识别|查得出|分不出|查不出|没覆盖)|"
           + _words(r"(?:plan|procedure|sweep|schedule|checklist|test list).{0,60}(?:detect|miss|exercise|cover|catch|distinguish|expose|differentiate)|"
                    r"(?:gaps?|mix-ups?|bridges?|faults?|shorts?|branches?).{0,52}(?:miss|catch|detect|cover|expose)"),
           "inventory scope planning schedule verification inclusion access", "observed lineage assignment setup target tip place",
           any_of="planSource", unless="actualEntry practiceReport logOutcome attribution cause tipTransition restingTip"),
    _frame("planComposition",
           r"(?:有没有|是否有|哪些|两项|同一对).{0,24}(?:重复[项行了]|写了两遍|查[了两]遍|正反写|算了两次|列了两次)|"
           r"(?:几[轮回次组项对条步]|多少[轮回次组项对条步]|两种|总共|哪种).{0,16}(?:隔离|导通|通断|工作量|份[额量]|多一些)|"
           r"(?:设计上|设计里|按图|计划中|预计).{0,34}(?:查|量|测|核|步骤|通断).{0,16}(?:几[次组项对条步]|多少[次组项对条步])",
           "inventory scope volume planning schedule total", "target expect setup place record reportedState",
           unless="actualEntry practiceReport logOutcome attribution instrument remaining unfinished observed progress"),
    _frame("plannedVolume",
           _words(r"(?:how many|number of|count of|proportion of) .{0,48}(?:same|different|identical|opposite|differentiate|depend|change|differ)"
                  r".{0,60}(?:revisions?|versions?|drawings?|designs?)")
           + "|" +
           r"(?:按图|设计上|按设计|方案里|计划内|计划上).{0,43}(?:合计|合起来|加起来|(?<!公)共(?![同用享公通地正负接])|总共|几组|几次|多少步)|"
           + _words(r"(?:planned|scheduled|proposed|assigned).{0,32}(?:workload|number of checks)|"
                    r"(?:candidate|exclusion|ignore|omit|skip) list.{0,65}(?:used|included|scheduled|planned|needed)"),
           "inventory scope schedule planning workload volume total", "actualEntry readBack reportedState registered observed record contactTest setup place",
           unless="practiceReport logOutcome attribution cause progress remaining"),
    _frame("repeatedUse",
           r"(?:参与|参加|用[了过]?|落针|出现|测[了过]?|碰[了过]?).{0,10}(?:几|多少)[回轮次].{0,18}(?:隔离|导通|补[测项充]|通断)|" +
           _words(r"(?:how (?:often|many times)|how frequently|frequency of|number of times)"
                  r".{0,84}(?:appear|feature|show up|occur|come up|used|uses|placements?|touched|visits?|hits?|touches?)"
                  r".{0,54}(?:plan|route|schedule|list|itinerary|sequence|sheet|program|checklist|steps?|columns?)"),
           "inventory assignmentUse volume workload schedule scope total", "tip physical place",
           unless="instrument attribution cause observed registered"),
    _frame("unreadChecks",
           r"(?:未测|没量过|没测过|没有测过|尚未测试|还没量|还没测)(?:的)?(?:触点|检查项|步骤|点位|检查点)|"
           + _words(r"(?:untested|not yet tested|unmeasured|not yet measured|still pending) "
                    r"(?:checkpoints?|test points?|points?|contacts?|pairs?|items?|steps?|checks?)"),
           "observed record registered remaining unfinished progress", "tip place setup target predict expect",
           any_of="address job step",unless="planSource accessRule inventory schedule engineeringLimit"),
    _frame("scheduledContacts",
           _words(r"(?:(?:left|kept|keeping|leave|leaving|keep) .{1,56} (?:out of|off)|excluded .{1,42} from) "
                  r"(?:the |a |our |this )?(?:check|test|inspection|contact|probe) (?:list|plan|schedule|sheet|route)") + r"|" +
           r"(?:排进|排上|安排到|入选|落选|没[有]?排|没[有]?选|用上|派上用场|选[中了]|选入|列入|被[选用]|要用到).{0,18}(?:什么|哪|多少|几|清单|计划|名[单额])|"
           r"(?:哪|多少|几).{0,22}(?:排进|排上|入选|落选|没[有]?排|没[有]?选|选入|列入|要用到)|"
           + _words(r"(?:which|how many|what|any|all|every) .{0,42}(?:pads|pins|contacts|terminals|holes|cavities|points) "
                    r".{0,54}(?:included|omitted|left off|left out|scheduled|chosen|selected|appear|listed|covered|used|touched)"),
           "inventory schedule inclusion scope eligiblePoint plannedVolume", "setup expect tip place physical probeTask",
           any_of="planSource inventory scope schedule inclusion accessRule", unless="registered actualEntry logOutcome supportContact"),
    _frame("shopSupplies",
           r"货架|料架|库房|仓库|库位|库存|领料|存货|在库|备品|耗材|标签机|打印机|收纳盒|周转[筐箱]|防潮袋|装箱单|碳带|墨盒|"
           + _words(r"stockroom|warehouse|inventory bin|supply cabinet|storeroom|storage (?:room|box|shelf)|stock count|in stock|"
                    r"supplies|consumables|spare (?:parts?|tips?|needles?)|cartons?|printer|packing (?:lists?|slips?)"),
           "catalog external", "remaining unfinished volume inventory schedule scope",
           unless="registered reportedState accessRule designHistory"),
    # A probe pair can identify a row without requesting probe locations.
    _frame("fieldValue",
           r"(?:工单|记录单|测试单|回执|登记表|表上|单子上|工位|这行|一栏|这一行).{0,64}(?:填的|写的|填了|记下|记了|"
           r"登了|判定栏|已填|回填|实测|读数栏|填写|测值|记录的值|结果栏|录入|留空|空着|有没有填)|"
           r"(?:填的值|实测值|读数|测得|实测|填的|写的|记的|报的|录的).{0,28}(?:判定是什么|怎么判的|判了什么|哪种状态|写没写|填没填|有无记录)|"
           + _words(r"(?:(?:work|service|job|test|inspection) (?:order|sheet|ticket|report|card)|"
                    r"worksheet|logbook|returned sheet|signed sheet|log|record|report)(?:'s)? .{0,55}"
                    r"(?:capture(?:s|d)?|document(?:ed|s)?|record(?:ed|s)?|say(?:s)?|show(?:s)?|contain(?:s)?|"
                    r"reading(?:s| field| column| box)?|measured value|result field|actual value|entries|logged|pass or fail|"
                    r"blank|empty|status field)|"
                    r"(?:what|which) (?:value|reading|status|verdict|measurement|outcome|result).{0,55}"
                    r"(?:put down|go in|entered|enter|saved?|captured?|written|write|record(?:ed)?|log(?:ged)?|"
                    r"transcribed?|report(?:ed)?|filled in|marked|turned out|(?:did|does) the row)|"
                    r"(?:observed|entered|measured|recorded|as[- ]tested|actual) (?:continuity|outcome|value|state|condition)"
                    r".{0,44}(?:field|column|result|verdict|status|outcome|blank|empty|logged|entry|missing)"),
           "record registered observed reportedState logOutcome",
           "setup contactTest endpointIdentity place physical tip position expect assignment schedule target",
           unless="expectedState instrument provenance actuation geometry attribution cause circuit"),
    # Report one property for two sources, even if revision labels are
    # single letters or numbers instead of words like 'new' and 'old'.
    _frame("twoSources",
           _words(r"(?:net(?:work)?|signal|line|function|pin|contact|connection)(?: (?:name|label|id|assignment|number))?"
                  r" (?:on|in|at|for|under|from) (?:rev(?:ision)?[ .-]*|version |sheet |drawing )?[a-z0-9_-]{1,18}"
                  r" (?:and|to|versus|vs|compared (?:to|with)|then|as well as|against) (?:.{0,45} )?"
                  r"(?:on|in|at|for|under|to) (?:rev(?:ision)?[ .-]*|version |sheet |drawing )?[a-z0-9_-]{1,18}") +
           r"|(?:旧|先前|早先|原来|以前|前一|上回|两版|两张|前后).{0,42}(?:网名|网络名|网络归属|接哪|信号名|接的网|用途)"
           r".{0,28}(?:现在|如今|后来|新|这张|这次|各自|分别|各是|各叫|变化|怎么变|一样|对照)|"
           r"从 *[a-z][a-z0-9_-]{0,20} *到 *[a-z][a-z0-9_-]{0,20} *.{0,24}(?:网名|网络|信号名|用途)",
           "assignment net compare versions revision lineage", "unfinished remaining progress",
           any_of="address net", unless="reportedState instrument geometry actuation"),
    _frame("currentScope",
           r"(?:只|仅|就|光)(?:想|要|需)?(?:问|看|查|按|核对|说|管|关心)(?:眼下|当前|现有|这张|新图|这一版|本次|本版|现在|这次|目前)"
           r".{0,40}(?:可达|触达|面|排除|选中|覆盖|没选|列入|纳入|够得着|可测|能测|入选)|" +
           _words(r"(?:only|just|solely|strictly) (?:the |on |in |at |about |for |looking at ){0,3}"
                  r"(?:latest|new|current|present|revised|updated) .{0,65}(?:access|reachable|excluded|"
                  r"included|face|side|accessible|eligible|covered|omitted)"),
           "scope inclusion access accessRule inventory", "versions compare lineage map baseline footprintHistory revision retain",
           any_of="reach accessRule", unless="twoSources reportedState actuation instrument"),
    # Use the requested property to disambiguate a comparison. A change
    # of a pair's expected continuity is a test target, even across two
    # drawings. A pin's printed designation is a wiring question.
    _frame("drawnConnection",
           r"(?:板图|图纸|[新旧原初]稿|版本|设计|[新旧两每各]版|图上|图里|版图|改图).{0,58}"
           r"(?:是否|是不是|应不应|有没有|有无|预期|该|应当|按说|理应|要不要|判断|规定|要求|按理说).{0,17}"
           r"(?:相通|电气连接|连起来|通还是断|断还是通|开路|闭合|通路|断路|互通|导通|不通|蜂鸣|响声|鸣叫)|"
           + _words(r"(?:either|old|new|each|first|second|both|respective|previous|next) (?:prints?|drawings?|layouts?|"
                    r"designs?|editions?|releases?|revisions?|schematics?).{0,70}(?:continuity|electrically linked|"
                    r"joined|connected|open or closed|closed or open|conduct|beep)|"
                    r"(?:open or closed|conduct|electrical connection|expected continuity|connected|beep)"
                    r".{0,50}(?:according to|by design|on paper|in each revision|in both drawings)"),
           "setup place expect continuity expectedState target drawingTarget",
           "lineage map assignmentHistory assignment retain footprintHistory",
           any_of="address continuity pair drawingTarget", unless="cause actuation circuit instrument attribution registered"),
    _frame("soundTarget",
           r"(?:听见|听到|听着|有|不|没|发出|安静|应不应|该不该)?(?:响|蜂鸣|嘀|叫|鸣|出声|不响|静音)"
           r".{0,16}(?:才对|对吗|才好|合[格理]|算[对正常]|算符合|符合|应该|才算|是好|才是|才叫|才行)|"
           + _words(r"(?:silence|beep(?:ing)?|buzz(?:ing)?|a tone|quiet).{0,35}"
                    r"(?:mean a pass|the right|correct|the aim|what i want|what we want|expected|good|match the design)"),
           "setup expect target continuity expectedState", "fault discrepancy record result observed",
           any_of="job address", unless="registered observed actuation instrument attribution provenance live cause"),
    _frame("printedAssignments",
           r"(?:[针引]脚|触点|端子|孔位|两版|旧|原).{0,40}(?:标注|印字|印刷|标签|标记|信号名|网名)"
           r".{0,25}(?:沿用|改名|还对|更改|变化|改字|重印|保留|各是|各叫|照旧)|"
           + _words(r"(?:old|previous|original|existing|earlier|current) .{0,33}"
                    r"(?:markings?|legends?|signal names?|labels?|net names?|pin names?).{0,54}"
                    r"(?:remain|stand|stay|keep|hold|changed|different|carry over|updated|correct|valid|accurate|unchanged)|"
                    r"(?:net names?|net labels?|signal names?|markings?|assignments?|pin functions?) (?:appear |shown |used |given )?"
                    r"(?:in|on|for|between|under|across) (?:rev(?:ision)?[ .-]*)?[a-z0-9_-]{1,14} (?:and|vs|versus|to|or) "
                    r"(?:rev(?:ision)?[ .-]*)?[a-z0-9_-]{1,14}"),
           "net compare assignment versions revision lineage", "inventory place schedule scope allocation",
           any_of="address pairAddress", unless="reportedState actuation geometry instrument"),
    _frame("remainingEntries",
           r"(?:还剩|还余|有没有|还有|是否还有).{0,24}(?:留白|没填|未填|空着|没写|没登|没回填|没记录)|"
           + _words(r"(?:any|many|still|more|remaining|no|have|some|another|other) (?:more |unfilled |remaining )?"
                    r"(?:blank(?:s| fields?| rows?| cells?| spaces?)|unfilled (?:entries|fields)|empty rows)"),
           "record registered unfinished remaining progress", any_of="unfinished remaining", unless="assignmentHistory accessRule actuation"),
    _frame("outcomeList",
           r"(?:哪些|哪个|几项|几步|哪几|多少|哪条).{0,18}(?:没过|过了|通过了|没通过|失败了|测挂了|没达标|没对上)|"
           + _words(r"(?:what|which|how many|list|show|any|all|every|count) (?:of the |the |these |those |me |our |my |test |inspection ){0,4}"
                    r"(?:steps?|items?|checks?|tests?|entries|rows?|pairs?|ones?|lines?) "
                    r"(?:(?:have|has|were|are|that|which|marked|reported|recorded|already|not|actually|did|didn't|had) ){0,4}"
                    r"(?:failed|passed|failures|successful|unsuccessful|wrong|fail(?:ing)?|pass(?:ing)?)"),
           "record registered observed reportedState logOutcome", "setup place tip",
           unless="attribution instrument actuation cause geometry conclusion performance drawingTarget"),
)


def read(name):
    return files("pinwitness").joinpath(name).read_bytes()


def table(name):
    for line in read(name).decode("utf-8").splitlines():
        if line and not line.startswith("#"):
            yield line.split("\t")


def samples():
    return [(text, label, lang) for label, zh, en in table("phrases.tsv")
            for text, lang in ((zh, "zh"), (en, "en"))]


def source_hashes():
    # A dictionary can stay unchanged while features, kernel or safety guards
    # change. Detect a mixed installation before using the fitted coefficients.
    return {f: hashlib.sha256(read(f)).hexdigest()
            for f in ("terms.tsv", "phrases.tsv", "intent.py", "bench.py")}


def validate(question):
    if (not question or not question.strip() or not question.isprintable()
            or len(question.encode("utf-8")) > 512):
        raise BoardError("请使用一行非空的简短问题，上限 512 字节")
    return question.strip()


def normalize(question):
    return unicodedata.normalize("NFKC", question).lower().replace("’", "'")


def focus(question):
    text = normalize(question)
    parts = re.split(RESTART, text)
    if len(parts) > 1:
        # If several corrections follow each other, recover the predicate
        # of the last complete request, including its subsequent amendments.
        for i in range(len(parts)-1, 0, -1):
            if not re.search(AMENDMENT,parts[i]) and re.search(NEW_REQUEST, parts[i].rstrip(" ?？")):
                text = " ".join(parts[i:]).strip()
                break
    if re.search(bench.CONDITION_NOTE,text):
        parts = re.split(r"[。;；,，]|[.](?=\s)",text)
        context, last = " ".join(parts[:-1]), parts[-1]
        has_task = re.search(CODE,last) or (re.search(bench.NOTE_REQUEST,last) and re.search(ROLES["contactTest"],last))
        if (context and has_task and not re.search(CODE,context)
                and not re.search(ADDRESS,context) and not re.search(bench.NOTE_REQUEST,context)):
            text = last
    # Negated physical conditions add noise to the topic but are still checked
    # independently by resolve() on the complete unabridged question.
    plain = re.sub(bench.NOT_MOUNTED, " ", text)
    text = re.sub(bench.OFF, " ", re.sub(bench.NO_PARTS, " ", plain)).strip() or text
    text = re.split("|".join(FOCUS), text)[-1].strip() or text
    clauses = re.split(r"[，。;；,?!？！]+|[.](?=\s)", text)
    keep = [c for c in clauses if c.strip() and not c.strip().startswith(IGNORE)
            and not re.search(DEFERRED,c.strip())]
    return " ".join(keep).strip() or text


@lru_cache(maxsize=1)
def glossary():
    compiled = []
    for key, aliases in table("terms.tsv"):
        # English abbreviations require word boundaries. Han terms can be adjacent.
        words = [re.escape(w) if w[0] > "z" else "(?<![a-z])" + re.escape(w) + "(?![a-z])"
                 for w in aliases.split("|")]
        compiled.append((key, re.compile("|".join(words))))
    return compiled


def powered(text):
    text = re.sub(bench.CLEARED," ",text)
    neutral = re.sub(bench.OFF, " ", text)
    return bool(re.search(bench.ENERGY, text) or dict(glossary())["live"].search(neutral))


def concepts(text):
    found = [k for k, pattern in glossary() if k != "live" and pattern.search(text)]
    # Apply the very same absence clauses as the independent condition check.
    # Resolve still examines the entire request, even when a clause was deferred.
    if powered(re.sub(bench.UNLINKED, " ", re.sub(bench.CLEARED, " ", text))):
        found.append("live")
    # An identifier is not an observation. Compare "actual result" with "expected result".
    if re.search(CODE, text) and re.search(OUTCOME, text) and not re.search(EXPECTED, text):
        for key in ("record", "observed"):
            if key not in found:
                found.append(key)
    if (re.search(EXPECTED, text) and not re.search(OBSERVATION, text)
            and (re.search(FUTURE, text) or not {"observed", "fault", "remaining", "progress"} & set(found))):
        found = [key for key in found if key not in ("record", "observed", "discrepancy")]
        if "expect" not in found:
            found.append("expect")
    if "remaining" in found and not {"physical", "tip", "point", "contact", "reference", "continuity"} & set(found):
        found = [key for key in found if key not in ("place", "position", "verification")]
    if "units" not in found and re.search(UNIT, text):
        found.append("units")
    for name, pattern in ROLES.items():
        if name not in found and re.search(pattern, text):
            found.append(name)
    context = set(found)
    def include(*features):
        for feature in features:
            if feature not in found:
                found.append(feature)
    def discard(*features):
        found[:] = [k for k in found if k not in features]
    # Interpret the role of a term before combining it with the lexical evidence.
    if "lineage" in context:
        include("versions")
        if not {"registered","reportedState","fault","physical","setup"} & context:
            discard("observed","record","progress")
    if "accessRule" in context or "assignmentUse" in context:
        if not {"reportedState","registered","instrument","provenance","setup","contactTest"} & context:
            include("inventory","scope","schedule")
            if "accessRule" in context and "job" not in context:
                include("access")
                # Scope questions can ask why a pad is missing from the
                # plan. Do not infer the reason for a missing reading.
                if "address" in context and not {"record","instrument","fault"} & context:
                    discard("cause")
    if "contactTest" in context and not {"reportedState","registered"} & context:
        include("setup","place","expect")
    if "reportedState" in context:
        include("registered","record","observed")
    if {"versions","harness"} <= context and "retain" in context and "registered" not in context:
        include("compare","baseline","assignment")
    context = set(found)
    # Reviewing the recorded readings before handover is answerable. The tool
    # cannot authorize release, and cannot infer a defect from a handover note.
    if ({"precheck","registered","retest"} <= context and "conclusion" in context
            and not re.search(dict(glossary())["conclusion"], re.sub(ROLES["precheck"], "", text))):
        found.remove("conclusion")
    if ("versions" in context and not context.intersection(("registered", "setup", "target", "physical"))
            and ("continuity" not in context or "swap" in context)):
        for key in ("revision","compare"):
            if key not in found:
                found.append(key)
    if "setup" in context and "registered" not in context and "place" not in found:
        found.append("place")
    if ("access" in context or "inventory" in context or
            ("inclusion" in context and "volume" in context)) and "registered" not in context:
        found = [k for k in found if k not in ("remaining","unfinished","finished","progress")]
        if "scope" not in found:
            found.append("scope")
    if "registered" in context and "record" not in found:
        found.append("record")
    if "target" in found and "registered" not in found:
        found = [k for k in found if k not in ("fault","discrepancy","observed","record","remaining","unfinished","progress")]
        if "expect" not in found:
            found.append("expect")
    for rule in FRAMES:
        if (rule["any"] and not any(k in found for k in rule["any"])) or any(k in found for k in rule["unless"]):
            continue
        if re.search(rule["expr"],text):
            discard(*rule["drop"])
            include(rule["name"],*rule["add"])
    if OUTSIDE.intersection(found):
        found.append("outside")
    return found


def lexical(text):
    """Word and character features retain evidence outside the term list."""
    values = {}
    for word in re.findall("[a-z]{2,}|[\u3400-\u9fff]+", text):
        if word[0] > "z":
            for n, weight in HAN_WEIGHTS:
                for i in range(len(word) - n + 1):
                    values[word[i:i+n]] = weight
        elif word not in STOP:
            root = word[:-1] if word.endswith("s") and len(word) > 4 else word
            values[":" + root] = 1.5
            framed = "^" + root + "$"
            for i in range(len(framed) - 2):
                values[framed[i:i+3]] = .58
    norm = math.sqrt(sum(x*x for x in values.values())) or 1.
    return {k: x / norm for k, x in values.items()}


def features(question, keys=None):
    text = focus(question)
    return frozenset(concepts(text) if keys is None else keys), lexical(text)


def similarities(first, second):
    """Return the fitted classifier kernel and the reusable word similarity."""
    a, u = first
    b, v = second
    intent = len(a & b) / math.sqrt(len(a) * len(b)) if a and b else 0.
    word = sum(w * v.get(t, 0.) for t, w in u.items())
    linear, quadratic, lexical_weight, interaction = KERNEL_WEIGHTS
    return linear * intent + quadratic * intent**2 + lexical_weight * word + interaction * intent * word, word


def kernel(first, second):
    """Concept and lexical kernels plus their interaction, all positive semidefinite."""
    return similarities(first, second)[0]


def example_profile(left, right):
    """Represent two training paraphrases by their summed concept vectors."""
    overlap = left & right
    mass = {key:MATCH_WEIGHT.get(key, MATCH_DEFAULT) * (2 if key in overlap else 1)
            for key in left | right}
    norm = sum(mass.values()) + sum(mass[key] for key in overlap)
    return mass, norm


def retrieval(keys, norm, profile, word):
    """Squared weighted cosine against the bilingual pair plus same-language lexical similarity."""
    weights, length = profile
    shared = sum(weights.get(k, 0) for k in keys)
    concept = shared**2 / (norm * length) if shared else 0.
    return (MATCH_PERCENT * concept + (100 - MATCH_PERCENT) * word) / 100


def example_conditions(rows):
    return [bench.attributes(normalize(text), powered) for text, _, _ in rows]


def focused_examples(rows):
    """Cache the few training strings that change after clause selection."""
    return {str(i):focus_text for i,(text,_,_) in enumerate(rows)
            if (focus_text:=focus(text))!=normalize(text)}


@lru_cache(maxsize=1)
def model():
    doc = json.loads(read("intent.json"))
    rows = samples()
    if (doc.get("inputs") != source_hashes() or doc.get("labels") != list(LABELS)
            or doc.get("scale") != SCALE or len(rows) != len(doc["weights"])
            or len(rows) != len(doc["features"]) or len(rows) != len(doc.get("conditions", ()))):
        raise BoardError("选题模型与例句不匹配。请重新解压完整版本或使用 --topic")
    keys = [set(v).union(c) for v,c in zip(doc["features"], doc["conditions"])]
    profiles = [example_profile(a,b) for a,b in zip(keys[::2],keys[1::2])]
    active = doc["focused"]
    return tuple((text, label, lang,
                  (frozenset(doc["features"][i]),lexical(active.get(str(i),normalize(text)))),
                  doc["weights"][i], profiles[i//2])
                 for i, (text, label, lang) in enumerate(rows))


@dataclass(frozen=True)
class Choice:
    topic: str
    scores: tuple
    language: str
    reason: str
    neighbors: tuple

    def explanation(self):
        return dict(method="kernel-ridge", choice=self.topic, reason=self.reason,
                    scores={t: round(s, 6) for s, t in self.scores},
                    nearest=[dict(question=x, topic=y) for _, x, y in self.neighbors[:3]])


def decide(scores):
    ranked = tuple(sorted(((round(s, 8), t) for s, t in zip(scores, LABELS)), reverse=True))
    score, topic = ranked[0]
    reason = "classified"
    if score < MIN_SCORE:
        topic, reason = "other", "insufficient"
    elif score - ranked[1][0] < MIN_GAP:
        topic, reason = "other", "ambiguous"
    elif topic == "other":
        reason = "out-of-scope"
    return topic, reason, ranked


def resolve(question, keys, scores, *, attributes=None):
    topic, reason, ranked = decide(scores)
    if keys and keys <= CONTEXT:
        topic, reason = "other", "insufficient"
    if UNAVAILABLE.intersection(keys):
        topic, reason = "other", "out-of-scope"
    # A request involving a live board is never evidence for a bare-board probe test.
    condition = bench.state(normalize(question),powered) if attributes is None else bench.restriction(attributes)
    if condition:
        return "other", condition, ranked
    return topic, reason, ranked


def classify(question):
    q = validate(question)
    language = "zh" if HAN.search(q) else "en"
    vector = features(q)
    conditions = bench.attributes(normalize(q),powered)
    keys = vector[0].union(conditions)
    norm = sum(MATCH_WEIGHT.get(k,MATCH_DEFAULT) for k in keys)
    scores = [0.] * len(LABELS)
    near = []
    for text, label, lang, v, weights, profile in model():
        similarity, word = similarities(vector, v)
        for i, w in enumerate(weights):
            scores[i] += similarity * w
        if lang == language and text != q:
            near.append((round(retrieval(keys, norm, profile, word), 6), text, label))
    topic, reason, ranked = resolve(q, vector[0], [s / SCALE for s in scores], attributes=conditions)
    return Choice(topic, ranked, language, reason, tuple(sorted(near, reverse=True)))
