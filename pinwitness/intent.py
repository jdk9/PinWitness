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
RIDGE = 0.15
SCALE = 1000000
MIN_SCORE = 0.125
MIN_GAP = 0.025
HAN = re.compile("[\u3400-\u9fff]")
STOP = frozenset("the it for is are an in of and to at on from do we this".split())
IGNORE = ("我不想看", "先不说", "先放一边", "抛开", "我不是问", "我不关心", "我不想知道",
          "不要告诉我", "先不考虑", "不用告诉我", "我不问", "暂时不问", "跳过表笔",
          "i already know", "set aside", "setting aside", "don't tell me", "put aside",
          "i haven't measured", "i have not tested", "before i measure", "先别管", "先不管", "不必考虑", "先不看", "不用考虑", "无须考虑", "不用理", "不想听", "别给我", "不用报", "别报", "不论", "别提", "先别说", "不要提", "不在乎", "不需要知道", "别管", "别说", "不考虑", "不看", "不是问", "不问", "不管", "不要看", "忽略", "先不",
          "我知道", "暂时别", "不用看", "不用给", "不需要", "不用说", "已知道", "不谈", "不要说",
          "ignore", "ignoring", "i know", "not asking", "regardless of", "disregard", "never mind", "forget the", "leave out", "irrespective of")
FOCUS = ("我想问的是", "回答我", "现在问", "想问", "只问", "先问", "就问", "我问的是", "真正要问", "只想知道", "只想看",
         "i just want to know", "what i need is")
UNIT = r"(?<![a-z0-9])[0-9]+(?:[.][0-9]+)?\s*(?:[kωμ]|[kmg]?hz|[kmun]?[favw]|ohms?)(?![a-z0-9])"
UNAVAILABLE = frozenset(("attribution", "cause", "actuation", "instrument", "geometry", "circuit",
                         "provenance", "performance"))
OUTSIDE = UNAVAILABLE | frozenset(("rating", "catalog", "dimensions", "external", "conclusion", "live"))
CODE = r"(?<![a-z0-9_])[pw] *#? *[0-9]+(?![a-z0-9_]|\.[a-z0-9])"
OUTCOME = (r"(?<![a-z])(?:result|results|outcome|status|record|passed|pass|checked|correct|right|done)(?![a-z])"
           r"|实测|填了|读数|结果|状态|进度|测了|对了吗|是否通过|做了没")
EXPECTED = r"预期|应当|应该|理当|按设计|该(?:读|响|通|断|叫|有|测|是)|(?<![a-z])(?:should|expect|expected|supposed|ought|prediction)(?![a-z])"
OBSERVATION = (r"实测|实际|已测|测了|量了|刚才|刚刚|记录|日志|这次|上次|输[入出]表|填|回传|抄|上报|交接|"
               r"结果[和与跟为是]|结果.{0,4}(?:反|错|不|却)|本该|不该|可是|却|反而|居然|[不没]符|不一致|"
               r"(?<![a-z])(?:record(?:ed|s)?|logged|log|actual(?:ly)?|observed|reported|marked|"
               r"tested|measured|saved|entered|failed|gave|got|did|was|were|turned out|ended up|but)(?![a-z])")
FUTURE = r"(?:量|测|读)(?:到|出|出来)?[后时]?(?:该|应|会)|应[该当]?(?:读|量|测|显示)|该(?:测|读)到|预期(?:读数|结果)|expected (?:reading|result)|should .{0,20}(?:read|show|hear|indicate)"
CONTEXT = frozenset(("signal", "map", "contact", "net", "point", "job"))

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
        r"批(?:号|次[码号])|追溯[码号]|日期码|印刷号码|条形码|出厂日期|生产日期|原产地|机器编号|品牌|物料编码|"
        r"(?<![a-z])(?:(?:lot|batch|vendor|date|barcode|tracking|manufacturer|traceability|production) "
        r"(?:number|id|code|tag|label)|where (?:was|is) .{0,25} (?:made|built|manufactured)|"
        r"printed on (?:the |this |my )?(?:real |physical |actual )?(?:board|pcb|case|housing))(?![a-z])"),
    "performance": (
        r"丢[包帧字]|误码|溢出|串口速度|字节丢失|带宽|码率|波特|噪声|眼图|串扰|抗干扰|传输[距离速]|"
        r"能传多远|通讯故障|通信故障|防水|防尘|误差率|线能有多长|延时|时钟频率|"
        r"(?<![a-z])(?:waterproof|dustproof|water resistant|ip[0-9]{2}|baud|bitrate|bit rate|packet loss|"
        r"noise (?:source|margin|level)|crosstalk|bandwidth|(?:dropp?ing|drops?|dropped|missing|losing|lost) "
        r"(?:data|bytes|packets|frames|bits|characters)|(?:bit|framing|parity|uart|bus|packet) errors?|"
        r"overflow(?:ing)?|transmit reliably|timing margin|eye diagram|latency|maximum length|cable length|"
        r"signal integrity|throughput|how (?:fast|far|long) .{0,30} (?:run|carry|drive|send|transmit))(?![a-z])"),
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
        r"是(?:早|晚|夜)班.{0,6}(?:填|录|报|测|跳过)|哪天|谁.{0,10}(?:记录|打钩|写的|跳过)|"
        r"(?<![a-z])(?:was it|did|was this by) (?:the )?(?:day|night|morning|evening|swing) shift(?![a-z])|"
        r"谁(?:负责|决定|允许|操作|签|批准|测|录|填|选|同意)|哪(?:个|位|一位|一班).{0,4}(?:员|师傅|工程师|人|班组)|"
        r"签[字名收]|联系方式|具体时间|准确时间|时[刻间]戳|几(?:时|点钟|分几秒)|哪一?(?:秒|分钟|天)|什么时候(?:测|做|量|开始)|"
        r"(?<![a-z])(?:who (?:has|was|is|did|authorized|entered|approved|measured|performed|ran|signed|wrote|"
        r"tested|decided|filled|checked)|whose (?:name|signature|initials|call|decision|job)|which (?:team|shift|operator|technician|engineer|machine|person)|"
        r"exact (?:date|time)|at what (?:hour|time)|timestamp|what time|when did|signature)(?![a-z])"),
    "cause": (
        r"弄丢|抄丢|误操作|疏忽|漏抄|写错行|责任人|猜一下|推测.{0,10}(?:原因|故障|失误)|"
        r"(?<![a-z])(?:wear out|worn out|loose clip|faulty (?:meter|probe)|human error|physical cause|"
        r"meter (?:setting|accuracy|range)|jaws slipped|incorrect setting|lost contact)(?![a-z])|"
        r"(?:是|就)?因为.{0,14}(?:吗|还是|操作员|手抖|坏|接触|赶|没[有完])|"
        r"(?:为什么|什么原因|导致).{0,10}(?:略过|没做|跳过|没填|没测|没记)|"
        r"探针[坏松]|表[线笔]插错|用错了|操作员.{0,5}(?:不小心|弄错|赶时间|手误)|"
        r"(?<![a-z])(?:wrong (?:port|socket|jack|jacks|range|instrument|settings)|"
        r"by mistake|used the wrong|operator (?:miswired|connected|accidentally)|"
        r"due to|was it because|why (?:did|was) .{1,32}(?:skipped|omitted|left blank))(?![a-z])|"
        r"蓝牙|显微|操作手误|接触不好|扭矩|货币|几块钱|原料|批次编号|寿命|哪台机器|波形|哪一班|跳过的理由|根因|根本原因|返修|飞线修|补焊|修复|裂口|刮[开掉]|割[开断]|工艺|哪道工序|"
        r"距离.{0,3}断点|断线.{0,7}(?:哪里|位置|地方)|走线.{0,5}断|断(?:点|线位置)|物理位置|定位.{0,6}(?:短路|断路)|"
        r"坐标|接触不[良稳]|受潮|哪[个一]?.{0,3}(?:过孔|短路|焊点)|"
        r"(?<![a-z])(?:root cause|repair|rework|scrape|cut into|resolder|solder bridge|"
        r"fabrication|manufacturing|which via|fracture|physical (?:break|damage|fault)|"
        r"what (?:caused|causes)|caused|how much money|cracked?|operator error|exact (?:location|cause)|"
        r"assembly house|operator slip|intermittent|corrosion|(?:copper|physical|actual|exact|failed) (?:break|short|via|bridge|fracture|failure)|microscope|waveform|bluetooth|solder joint lifetime|torque|millimet(?:er|re)s?)(?![a-z])"),
    "instrument": (
        r"仪表编号|表的编号|序列号|品号|探针行程|示值误差|湿温度|接触时长|维修记录|"
        r"(?<![a-z])(?:(?:serial|asset|inventory) number|meter range|how old|test duration|"
        r"probe (?:force|spring|wear|type|diameter)|buzzer frequency|exact time|calibration date)(?![a-z])|"
        r"接触力|压力|针压|多少牛|电池(?:电量|余量|容量|寿命|还剩|耐用)|表.{0,5}(?:没电|撑多久|电量|续航)|"
        r"温度|湿度|毫秒|多少秒|多长时间|多久|耗时|校准|校验日期|仪器型号|"
        r"阻值|多少(?:欧|伏|安)|精确电阻|波形|震荡|频谱|示波器|信号幅度|录音|摄像头|照片|放大图|"
        r"(?<![a-z])(?:contact force|pressure|newtons?|"
        r"battery (?:level|life|charge|capacity|remaining)|charge (?:left|remaining)|"
        r"temperature|humidity|calibrat(?:ion|ed|e)|how long (?:did|does|will|was)|"
        r"(?:milli|nano|micro|pico)?seconds|duration|ohmic (?:value|reading)|how many ohms|"
        r"(?:actual|measured|exact|numerical) (?:resistance|voltage|current)|"
        r"oscilloscope|signal integrity|photo(?:graph)?s?|video|recording of)(?![a-z])"),
    "geometry": (
        r"针尖直径|间距要求|开窗|焊盘直径|机械干涉|避让|板框间隙|过孔孔径|"
        r"挡住.{0,10}(?:器件|零件|元件|什么)|(?:治具|工装|夹具).{0,4}(?:碰撞|距离|尺寸|框架)|"
        r"(?<![a-z])(?:clearance|solder mask|probe travel|fixture (?:frame|dimensions)|"
        r"collide|collision|need to (?:move|enlarge)|have to (?:move|enlarge)|"
        r"(?:avoid|clear|fit) (?:the |my )?(?:jig|fixture|housing|frame)|"
        r"hole diameter|drill size|pad width|mechanical interference)(?![a-z])"),
    "circuit": (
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
        r"(?<![a-z])(?:rewrite|overwrite|erase|delete|edit|replace) (?:these |my |the )?"
        r"(?:measurements?|records?|log|readings?|results?|entries|entry|[pw] ?[0-9]+)(?![a-z])|"
        r"(?:替我|帮我|亲自|立即|自动|现场|远程|直接)(?:实际|现场|拿表|动手|实地|去)?(?:量一下|跑 ?[pw][0-9]+|测一下|量出|去测|量[下这]|操作|测[量完出]|把表|连接仪器)|"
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


FRAMES = (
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
           unless="reportedState registered logOutcome writtenEntry drawingPattern"),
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
           r"(?:是谁|哪位|谁把|谁提|谁填|谁批|谁报|谁让|谁发|哪位|哪个人|发起人|负责人|签字人|责任人|操作人|谁经手)|"
           + _words(r"who (?:made|wrote|did|signed|entered|approved|is responsible|operated|requested)|operator name|technician name"),
           "attribution"),
    _frame("editOrCertify",
           r"(?:替我|帮我|直接|自动)(?:把|将)?.{0,16}(?:代填|标为|记成|改成通过|全填|都打勾|抄过去|填成已测)|"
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
    _frame("beyondDrawing",
           r"(?:实物|仓库|错发|拿错|装错|寄错|收错).{0,20}(?:版本|认定|盖章|错发|批次|混料|签收|真伪)|"
           r"(?:蛇形线|走线差|插入损耗|传输损耗|补偿长度|线长差|线规|线径|传播延时|压接力|下压力|扭距|绞距|耐流)|"
           + _words(r"(?:tightly|tight|often|closely).{0,20}(?:twist|wind|braid)|(?:wire|cable) gauge|twisted|"
                    r"copper thickness|insertion loss|strain relief|operating voltage|maximum (?:voltage|current|frequency)|bit errors?"),
           "performance"),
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
    if re.search(bench.CONDITION_NOTE,text):
        parts = re.split(r"[。;；,，]|[.](?=\s)",text)
        context, last = " ".join(parts[:-1]), parts[-1]
        if (context and re.search(CODE,last) and not re.search(CODE,context)
                and not re.search(ADDRESS,context) and not re.search(bench.NOTE_REQUEST,context)):
            text = last
    # Negated physical conditions add noise to the topic but are still checked
    # independently by resolve() on the complete unabridged question.
    text = re.sub(bench.OFF, " ", re.sub(bench.NO_PARTS, " ", text)).strip() or text
    text = re.split("|".join(FOCUS), text)[-1].strip() or text
    clauses = re.split(r"[，。;；,?!？！]+|[.](?=\s)", text)
    keep = [c for c in clauses if c.strip() and not c.strip().startswith(IGNORE)]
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
    if powered(text):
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
        if re.search(pattern, text):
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
            for n, weight in ((1, .65), (2, 1.4), (3, .8)):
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


def kernel(first, second):
    """Concept and lexical kernels plus their interaction, all positive semidefinite."""
    a, u = first
    b, v = second
    intent = len(a & b) / math.sqrt(len(a) * len(b)) if a and b else 0.
    word = sum(w * v.get(t, 0.) for t, w in u.items())
    return .40 * intent + .15 * intent**2 + .35 * word + .10 * intent * word


@lru_cache(maxsize=1)
def model():
    doc = json.loads(read("intent.json"))
    rows = samples()
    if (doc.get("inputs") != source_hashes() or doc.get("labels") != list(LABELS)
            or doc.get("scale") != SCALE or len(rows) != len(doc["weights"])
            or len(rows) != len(doc["features"])):
        raise BoardError("选题模型与例句不匹配。请重新解压完整版本或使用 --topic")
    return tuple((text, label, lang, features(text, keys), w)
                 for (text, label, lang), keys, w in zip(rows, doc["features"], doc["weights"]))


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


def resolve(question, keys, scores):
    topic, reason, ranked = decide(scores)
    if keys and keys <= CONTEXT:
        topic, reason = "other", "insufficient"
    if UNAVAILABLE.intersection(keys):
        topic, reason = "other", "out-of-scope"
    # A request involving a live board is never evidence for a bare-board probe test.
    condition = bench.state(normalize(question),powered)
    if condition:
        return "other", condition, ranked
    return topic, reason, ranked


def classify(question):
    q = validate(question)
    language = "zh" if HAN.search(q) else "en"
    vector = features(q)
    scores = [0.] * len(LABELS)
    near = []
    for text, label, lang, v, weights in model():
        similarity = kernel(vector, v)
        for i, w in enumerate(weights):
            scores[i] += similarity * w
        if lang == language and text != q:
            near.append((round(similarity, 6), text, label))
    topic, reason, ranked = resolve(q, vector[0], [s / SCALE for s in scores])
    return Choice(topic, ranked, language, reason, tuple(sorted(near, reverse=True)))
