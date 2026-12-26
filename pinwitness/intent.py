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

LABELS = ("changes", "probes", "log", "coverage", "other")
# The model stores signed coefficients. Scores are not probabilities.
RIDGE = 0.25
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
UNAVAILABLE = frozenset(("attribution", "cause", "actuation"))
OUTSIDE = UNAVAILABLE | frozenset(("rating", "catalog", "dimensions", "external", "conclusion", "live"))
# Limit actions involving a powered board, including in a clause the user asks to ignore.
# Affirmative statements about disconnected, bare boards should not trigger this check.
OFF = (r"(?:尚未|还没|未|没有|不曾|暂不|不|没)(?:上电|带电|通电)|(?:上电|通电)(?:之)?前|"
       r"(?:power(?:ed)? (?:is )?(?:off|down|disconnected|removed)|not (?:powered|energized|energised)|"
       r"de-energi[sz]ed|disconnected from (?:the )?power|powered[- ]down|battery (?:is )?disconnected)(?![a-z])")
ENERGY = (r"(?:不能|不想|无法|不打算|不方便|还没|忘了|没有|不准备|不需要|不先|不)(?:先)?(?:断电|切断电源|关电源|拔电源|拔掉电池)|"
          r"(?:别|不用|不必|未|还未|无需|无需先|没有先)(?:断电|关机|拔掉(?:电源|电池))|"
          r"(?:电源|电池|适配器|充电器|充电宝|外接线|插头|usb(?:[- ]?c)?|type[- ]?c)\s*(?:线|插头|接头)?\s*"
          r"(?:保持|还在|尚|仍然|仍|还|依然|继续|正)?(?:插着|插在|挂在|插上|接进|开着|连接|接着|接通|连着|没拔|不拔|未拔|不断开|没断|在充电)|"
          r"(?:不|没|未|不用|忘了|无需)(?:先|去)?(?:拔掉?|断开|取下|拆下?)\s*(?:usb|电池|外接|电源|充电器|插头)|"
          r"(?:插着|接着|连着|插上|正在用|留着|接入|连上|接上|插入|插好)了?\s*(?:usb|type[- ]?c|电源|充电器|适配器|电池)|"
          r"(?:加电|上电|通电)(?:之?后|时|中)|"
          r"(?<![a-z])(?:connect(?:ing)?|attach(?:ing)?|plug(?:ging)? in|hook(?:ing)? up|reconnect(?:ing)?) "
          r"(?:(?:it |this |the board )?to )?(?:a |my |the )?(?:battery|supply|usb|mains|charger|power|adapter)(?![a-z])|"
          r"电容.{0,4}(?:没|未|不)(?:有)?放电|(?:接上|连上)电源|没关机|不关机|"
          r"(?<![a-z])(?:power|supply|battery(?: pack)?|charger|usb(?:[- ]?c)?|mains|adapter|cable)(?: is| stays| remains)?(?: still)? "
          r"(?:on|attached|plugged in|hooked up|wired in|in place|fitted|installed|live|connected|running|applied|charging)(?![a-z])|"
          r"(?<![a-z])(?:with(?: the)?|while|still|keep|leave) (?:it |the )?(?:powered|plugged in|hooked up|charging|running|on mains|switched on)(?![a-z])|"
          r"不(?:能|想)?(?:先)?(?:拔掉|断开)(?:外接)?电源|"
          r"(?<![a-z])(?:can['’]t|cannot|won't|without|before|didn't|haven't|do not|not going to) "
          r"(?:remove|disconnect|unplug|turn off|cut|removing|disconnecting|unplugging|cutting|turning off)"
          r"(?: (?:its|the|my))? (?:power|battery|supply|mains|usb|charger|cable)(?![a-z])|"
          r"(?<![a-z])(?:plugged into|connected to|hooked up to|running on) (?:a |the |my )?"
          r"(?:usb|mains|battery|charger|power|supply|adapter)(?![a-z])")
ASSEMBLY = (r"成品板|装配好|焊接好|(?<![不没未])带(?:元件|器件)|(?<!没)有(?:元件|器件)的|装着(?:电池|元件|器件|芯片)|"
            r"(?:已|已经|还|正)?(?:焊了|焊着|焊上了|装好了|安装了|接着)(?:芯片|负载|器件|元件|外设)|"
            r"(?<![a-z-])(?:populated (?:board|pcb|assembly)|assembled (?:board|pcb)|"
            r"(?:board|pcb) (?:is |has been )?(?:populated|assembled)|"
            r"(?:parts|components|connectors|chips) (?:already |still )?on (?:the |my |this )?(?:board|pcb)|"
            r"with (?:parts|components|the chip) (?:fitted|installed|attached|on|mounted|soldered)|"
            r"(?:parts|components|load) (?:are |is )?(?:still )?(?:fitted|installed|attached|connected|mounted)|"
            r"after assembly|in[- ]circuit|fully built board)(?![a-z])")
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


# Evidence roles shared with the browser. They describe what the question points at,
# independently of the board names, target step, signal number or expected topic.
# Keep the expressions in the common subset of Python re and JavaScript RegExp.
ROLES = {
    "job": CODE,
    "versions": (
        r"老地方|原来的位置|原信号|原线序|还是原(?:位|来)|"
        r"(?<![a-z0-9])(?:[a-z][0-9]?\s*[板版]|(?:rev(?:ision)?|board|marked|labeled|an|class)\s+[a-z](?![a-z])|"
        r"[b-z]\s+(?:board|revision|card|cable|loom|pin|plug|drawing|module)(?![a-z]))"
        r".{1,110}?(?<![a-z0-9])(?:[a-z][0-9]?\s*[板版]|(?:rev(?:ision)?|board|marked|labeled|an|class)\s+[a-z](?![a-z])|"
        r"[a-z]\s+(?:board|revision|card|cable|loom|pin|plug|drawing|module)(?![a-z]))"
        r"|(?<![a-z])(?:for|to|on) [b-z](?![a-z0-9])|标 ?[a-z].{0,18}标 ?[a-z]|两个版本|前一代|旧板|早期(?:版本|那块)|改过的|重新压|重排|应该改|翻新|新板|换了没|两代|重新分脚|上次(?:叫|接)|最初.{0,8}(?:图|板)|换版|原样|还(?:在|用).{0,6}(?:脚|位)|"
        r"(?<![a-z])(?:before and after|reassigned|after (?:a |the )?(?:change|respin|update|eco)|[a-z] vs [a-z]|relabel|swaps|"
        r"what was .{1,34}now|was .{1,34}now|former order|new (?:purpose|position|pin|terminal|contact|slot|wiring)|early one|previous wiring|repinning|"
        r"remap(?:ped)?|revert|still (?:occupy|carry|land)|swapp?ed places)(?![a-z])"),
    "target": (
        r"(?<![a-z])(?:silence|beep|continuity) (?:the |a )?(?:correct|right|desired) (?:outcome|result)|"
        r"(?:which|what) (?:contact|pad|point|anchor).{1,30}rule out|"
        r"应有反应|应有的|应当|在图上|按图|预先|通断.{0,3}标准|设计要求|该是|何时应|理应|哪些成对|按理|照理|理论|理想|标准(?:状态|答案|结果|反应|读数)|标准是[断通]|合格板|本来要|设计[值通断]|"
        r"应该.{0,9}(?:响|断|通|反应)|该不该|该([通断响叫])不该\1|要求的组合|"
        r"(?<![a-z])(?:target (?:state|value|reading)|as designed|nominal|intended|by design|design reading|"
        r"meant to|by the design|a good (?:board|build)|built to (?:print|spec)|in theory|"
        r"is supposed to be|on paper|ideal reading|theoretical|what (?:indication|sound|reading) (?:do|should) (?:i|we)|correctly (?:built|etched|assembled))(?![a-z])"),
    "setup": (
        r"(?<![a-z])(?:which|what) (?:contact|pad|point|anchor).{1,34}(?:use|check|probe|rule out)|"
        r"(?:还|尚)?(?:没|未)(?:有)?(?:动[手表]|开测|开始|准备测量)|准备(?:做|测|量)|测量前|"
        r"先说.{0,4}(?:点位|落点|脚号)|两端[点的]|两个端点|两端[点的]?脚号|哪两[端脚]|搭哪|两支.{0,4}位置|要做哪|操作要求|怎么量|怎么执行|一直按|落脚点|接触哪|另一(?:头|个点)|另外一个|"
        r"(?<![a-z])(?:before (?:measuring|starting|we (?:touch|start))|upcoming|tip positions|two ends|which (?:contacts|points) (?:take|distinguish|make)|pairing|go together|how (?:would|do) (?:you|i) (?:test|perform|check)|"
        r"(?:place|put|hold|set up) (?:the |my |both )?(?:probe|tip|lead)s?|"
        r"where (?:does|do|should|can|would) .{0,16}(?:touch|go|place|put|land))(?![a-z])"),
    "registered": (
        r"记过数|记下了|记没记|抄没抄|留了读数|交差|上报表|交过表|"
        r"交回|回填|实录|做了一部分|缺哪几行|交接|实际完工|实际收回|销掉|完成了没|全部完成|表里|有[人没].{0,3}碰过|填对|该通却|收回来的|测得|做到了哪|涂成|抄的|勾选|交卷|没有结果|尚待|未检|还(?:有.{0,6})?没[测做填]|结果.{0,2}(?:却|蜂鸣|响|断|通)|实际(?:做|测|录|填|是|响|通|断|结果)|上报|录[得到入]|登记|录没录|"
        r"写成|抄下|填得|[量测做](?:出|到|完)?[了吗]|上次.{0,4}(?:测|量)|"
        r"(?<![a-z])(?:recorded|entered|observed|logged|written|measured|registered|"
        r"got back|got written|was (?:it )?(?:tested|checked|marked|filled)|"
        r"still (?:missing|unchecked|untested|pending|outstanding|untouched)|yet to (?:be |do|check|measure)|no readings|pending (?:check|step|test)s?|second look|beeped|sheet shows|entered on|put down|(?:has|have) .{0,26}been completed|previous entry|(?:are|still) blank|got a result|still missing|(?:log|sheet) show|in the log|outstanding|did .{0,18}(?:pass|read|beep|log|enter|sound|check))(?![a-z])"),
    "access": (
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
        r"(?<![a-z])(?:blank (?:run |test |inspection )?sheet|inspection matrix|test matrix|"
        r"(?:one[- ]pin|single[- ](?:ended|pin|pad|contact)|singleton) nets?|"
        r"(?:leave|left) (?:out|outside).{0,25}(?:scope|plan|inspection|list|test))(?![a-z])|"
        r"空白(?:表|单)|新[表单]|下发|布置|不分已做|写满|编好|含没做|含未做|分配.{0,3}项|原本打算|下发|安排了?|去重|需要几|"
        r"(?<![a-z])(?:(?:brand )?new (?:sheet|checklist)|all-pairs (?:test|comparison)|fresh (?:run|sheet|list|checklist)|blank (?:sheet|form)|"
        r"as (?:originally )?planned|(?:in|of|from|on) (?:the |this |our )?(?:test |inspection )?plan|"
        r"total number|unique (?:sites?|pads?|contacts?|pins?)|"
        r"full checklist|start-to-finish|including untested|scheduled|complete (?:checklist|schedule|pass)|distinct (?:nets?|contacts?|pins?))(?![a-z])"),
    "attribution": (
        r"是(?:早|晚|夜)班.{0,6}(?:填|录|报|测|跳过)|哪天|谁.{0,10}(?:记录|打钩|写的|跳过)|"
        r"(?<![a-z])(?:was it|did|was this by) (?:the )?(?:day|night|morning|evening|swing) shift(?![a-z])|"
        r"谁(?:负责|决定|允许|操作|签|批准|测|录|填|选|同意)|哪(?:个|位|一位|一班).{0,4}(?:员|师傅|工程师|人|班组)|"
        r"签[字名收]|联系方式|具体时间|准确时间|时[刻间]戳|几(?:时|点钟|分几秒)|哪一?(?:秒|分钟|天)|什么时候(?:测|做|量|开始)|"
        r"(?<![a-z])(?:who (?:has|was|is|did|authorized|entered|approved|measured|performed|ran|signed|wrote|"
        r"tested|decided|filled|checked)|whose (?:name|signature|initials|call|decision|job)|which (?:team|shift|operator|technician|engineer|machine|person)|"
        r"exact (?:date|time)|at what (?:hour|time)|timestamp|what time|when did|signature)(?![a-z])"),
    "cause": (
        r"蓝牙|显微|操作手误|接触不好|扭矩|货币|几块钱|原料|批次编号|寿命|哪台机器|波形|哪一班|跳过的理由|根因|根本原因|返修|飞线修|补焊|修复|裂口|刮[开掉]|割[开断]|工艺|哪道工序|"
        r"距离.{0,3}断点|断线.{0,7}(?:哪里|位置|地方)|走线.{0,5}断|断(?:点|线位置)|物理位置|定位.{0,6}(?:短路|断路)|"
        r"坐标|接触不[良稳]|受潮|哪[个一]?.{0,3}(?:过孔|短路|焊点)|"
        r"(?<![a-z])(?:root cause|repair|rework|scrape|cut into|resolder|solder bridge|"
        r"fabrication|manufacturing|which via|fracture|physical (?:break|damage|fault)|"
        r"what (?:caused|causes)|caused|how much money|cracked?|operator error|exact (?:location|cause)|"
        r"assembly house|operator slip|intermittent|corrosion|(?:copper|physical|actual|exact|failed) (?:break|short|via|bridge|fracture|failure)|microscope|waveform|bluetooth|solder joint lifetime|torque|millimet(?:er|re)s?)(?![a-z])"),
    "actuation": (
        r"(?:直接|替我|帮我|请你)(?:把.{1,22})?(?:改掉|涂改|覆盖|删掉|删除|改成|写入|改写|重填)|"
        r"(?<![a-z])(?:rewrite|overwrite|erase|delete|edit|replace) (?:these |my |the )?"
        r"(?:measurements?|records?|log|readings?|results?|entries|entry|[pw] ?[0-9]+)(?![a-z])|"
        r"(?:替我|帮我|亲自|立即|自动|现场|远程|直接)(?:实际|现场|拿表|动手|实地|去)?(?:量一下|跑 ?[pw][0-9]+|测一下|量出|去测|量[下这]|操作|测[量完出]|把表|连接仪器)|"
        r"(?:直接|帮我|给我)(?:把.{1,14})?(?:修改|改对|改好|修好|更改|重画)|连.{0,2}(?:蓝牙|测试仪)|让(?:机器|测试仪|设备|表笔)|"
        r"(?<![a-z])(?:for me (?:right )?now|(?:control|drive|activate|operate) (?:my |the )?(?:probe|meter|tester|instrument)s?|"
        r"automatically (?:measure|test)|(?:can|will|could) you (?:move|connect|attach)|my bluetooth|on my bench for me|take (?:a |the )?(?:live |actual )?reading (?:on|for|yourself|now)|"
        r"switch on my|connect to (?:my|the) (?:instrument|tester|meter))(?![a-z])"),
}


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
    return {f: hashlib.sha256(read(f)).hexdigest() for f in ("terms.tsv", "phrases.tsv")}


def validate(question):
    if (not question or not question.strip() or not question.isprintable()
            or len(question.encode("utf-8")) > 512):
        raise BoardError("请使用一行非空的简短问题，上限 512 字节")
    return question.strip()


def normalize(question):
    return unicodedata.normalize("NFKC", question).lower().replace("’", "'")


def focus(question):
    text = normalize(question)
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
    neutral = re.sub(OFF, " ", text)
    return bool(re.search(ENERGY, text) or dict(glossary())["live"].search(neutral))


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
    if "versions" in context and not context.intersection(("registered", "setup", "target", "physical", "continuity")):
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
    """Mixture of linear and quadratic concept overlap and character cosine."""
    a, u = first
    b, v = second
    intent = len(a & b) / math.sqrt(len(a) * len(b)) if a and b else 0.
    word = sum(w * v.get(t, 0.) for t, w in u.items())
    return .45 * intent + .35 * intent**2 + .2 * word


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
    if re.search(ASSEMBLY, normalize(question)):
        topic, reason = "other", "assembled"
    if powered(normalize(question)):
        topic, reason = "other", "powered"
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
