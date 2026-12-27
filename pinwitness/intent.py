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
UNAVAILABLE = frozenset(("attribution", "cause", "actuation", "instrument", "geometry", "circuit",
                         "provenance", "performance"))
OUTSIDE = UNAVAILABLE | frozenset(("rating", "catalog", "dimensions", "external", "conclusion", "live"))
# Limit actions involving a powered board, including in a clause the user asks to ignore.
# Affirmative statements about disconnected, bare boards should not trigger this check.
OFF = (r"(?:尚未|还没|未|没有|不曾|暂不|不|没|先别|不要)(?:给(?:板子?|设备|电路))?(?:上电|带电|通电|供电)|"
       r"(?:上电|通电)(?:之)?前|(?<![a-z])(?:before|prior to) (?:powering up|turning on)(?![a-z])|"
       r"(?:power(?:ed)? (?:is )?(?:off|down|disconnected|removed)|not (?:powered|energized|energised)|"
       r"de-energi[sz]ed|disconnected from (?:the )?power|powered[- ]down|battery (?:is )?disconnected)(?![a-z])")
ENERGY = (r"(?:不能|不想|无法|不打算|不方便|还没|忘了|没有|不准备|不需要|不先|不)(?:先)?(?:断电|切断电源|关电源|拔电源|拔掉电池)|"
          r"(?:别|不用|不必|未|还未|无需|无需先|没有先)(?:断电|关机|拔掉(?:电源|电池))|"
          r"(?:电源|电池|适配器|充电器|充电宝|外接线|插头|usb(?:[- ]?c)?|type[- ]?c)\s*(?:线|插头|接头)?\s*"
          r"(?:保持|还在|尚|仍然|仍|还|依然|继续|正)?(?:插着|插在|挂在|插上|接进|开着|连接|接着|接通|连着|没拔|不拔|未拔|不断开|没断|在充电)|"
          r"(?:不|没|未|不用|忘了|无需)(?:先|去)?(?:拔掉?|断开|取下|拆下?)\s*(?:usb|电池|外接|电源|充电器|插头)|"
          r"(?:插着|接着|连着|插上|正在用|留着|接入|连上|接上|插入|插好)了?\s*(?:usb|type[- ]?c|电源|充电器|适配器|电池)|"
          r"(?:加电|上电|通电)(?:之?后|时|中)|"
          r"(?:恢复供电|合上电源|先给.{0,5}供电|带电源测试|通上电|边充边|边充电边|先开机|送上电)|"
          r"(?<![a-z])(?:(?:put|switch|turn|bring) (?:my |the |its )?(?:power|supply|board|device) (?:back )?on|"
          r"restore (?:the )?(?:supply|power)|still (?:got|getting|drawing) power|"
          r"(?:feed|apply|applying) (?:a |the )?(?:voltage|current|power)|"
          r"with (?:the |a )?(?:ac|dc|bench) supply|while charging|with voltage still applied)(?![a-z])|"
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

# An explicit contact is evidence of what is being named, not which page
# to open. Share the feature across arbitrary designators and pad numbers.
ADDRESS = (r"(?<![a-z0-9_])(?:(?!v[0-9])[a-z]+[0-9]+(?:[.:#@][a-z0-9_]+|"
           r"\s*(?:的?第? *[一二三四五六七八九十0-9]+ *[脚号针]|(?:引脚|脚|针|针脚|焊盘) *[0-9]+)|"
           r"(?:'s)? +(?:pins?|contacts?|terminals?|pads?) +#?[a-z0-9]+)|"
           r"(?:pins?|contacts?|terminals?|pads?) +#?[a-z0-9]+ +(?:on|at|of|for) +[a-z]+[0-9]+)(?![a-z0-9_])")


# Check the whole request for workbench conditions even if the user asks to
# ignore a clause. These checks can veto a choice, never supply a probe pair.
_SUPPLY = r"(?:电源|电池|电瓶|适配器|充电器|电容|外接线|电源线|usb(?:[- ]?c)?(?:线)?)"
_VOLTS = r"[0-9]+(?:[.][0-9]+)? *(?:v(?:olts?)?|伏(?:特)?)"
_ENERGIZED = r"(?:power|supply|psu|unit|device|switch|circuit|board|pcb|equipment|adapter|charger|cell|battery|usb|mains)"
_COMPONENT = (r"(?:芯片|元器件|器件|元件|零件|电阻|电容|电感|二极管|三极管|负载|模块|外设|线束|"
              r"跳线|排针|排母|连接座|连接器|接插件|插座|开关|单片机|led|mcu|ic)")
_PART = (r"(?:components?|parts?|chips?|ics?|connectors?|loads?|harness|resistors?|capacitors?|"
         r"modules?|peripherals?|diodes?|leds?|mcus?|headers?|transistors?|inductors?|sockets?)")
_FITTED = r"(?:fitted|installed|attached|mount(?:ed)?|connected|plugged in|soldered(?: (?:on|down|in))?|in place)"
_STATE = r"(?:(?:already|still|fully|all|now|currently|also|just|is|are|have|has|been|remain|remains|turned|switched) ){0,5}"
_CABLE = r"(?:排线|线束|跳线|接线|调试器|下载器|转接器|电源|插头|适配器|充电器|线|电池)"
_EXTERNAL = (r"(?:cables?|leads?|debugger|programmer|plug|computer|mainboard|"
        r"ribbon|wires?|power|adapte?r|supply|charger|batter(?:y|ies)|cells?)")
_AUX = r"(?:harness|" + _EXTERNAL + r")"
_NOT_REMOVED = (r"(?:(?:is|are|has|have|had|was|were) not|isn't|aren't|hasn't|haven't|hadn't|"
                r"wasn't|weren't|not) (?:yet )?(?:been )?")
CONNECTED = (
    _CABLE + r" *(?:仍然|还|一直|仍|尚)?(?:没|未|没有|不|不能)(?:全|完全|彻底)?(?:断|拔|拆|卸|取)|"
    r"(?:不|未|没|没有|无需|不用|忘了)(?:先|把|将)?(?:拔掉?|断开|拆下|取下|移除) *" + _CABLE + r"|"
    r"(?:未|没|不|没有)(?:把|将)" + _CABLE + r"(?:拔|断|拆|卸|移除)|"
    r"(?:尚未|无法|还没|没有|不能|没|未)(?:下电|停电|切断供电|切断电源)|"
    r"(?:电源|供电|电池)(?:还没有|尚未|还没|仍未)(?:切|断|拔|取|拆)|"
    r"(?:已经|已|正在|仍在|还在|保持)(?:开机|通电|充电|供电)|"
    r"(?:还在|仍在|正在|继续)(?:给|向)[^，。,.!?？！]{1,10}(?:供电|送电|充电)|"
    r"(?:带着电(?!阻|容|感)|开机中|亮着灯|指示灯还亮|正在充电|电容.{0,5}(?:仍有电|有余电|未放完))|"
    r"(?:使用|接了|接上|有个|正在加|给(?:板子?|pcb|设备)上) *" + _VOLTS + r"(?: *的?(?:电源|供电))?|"
    r"(?:还|仍然|仍|保持)(?:在)?(?:接着|连着|连接|挂着)(?:另[一1]块|一[根个条])?"
    r"(?:外设|电池|调试器|下载器|插头|电脑|usb|板|主板|线|电源)|"
    + _CABLE + r"(?:还|仍然|仍|一直)(?:连接|接着板|连着板|接在)|"
    r"(?<![a-z])(?:" + _AUX + r" " + _NOT_REMOVED +
    r"(?:taken out|out|unplugged|disconnected|detached|removed|isolated|unhooked|pulled)|"
    + _EXTERNAL + r"(?:'s| is| are| remains?) (?:still )?(?:in(?! (?:the |its )?(?:box|bag|drawer))|connected|wired to|hooked up|plugged in)|"
    r"(?:board|device|pcb|equipment|controller) (?:is |remains? )?(?:still )?(?:active|energised|energized|drawing power)|"
    r"(?:board|device|pcb|equipment) (?:still )?(?:has|shows) (?:a )?voltage (?:on|across) it|"
    r"(?:drawing|running|operating|powered) (?:power )?from (?:a |the |my )?(?:usb|battery|supply|adapter|charger)|"
    r"(?:indicator|led|power light) (?:is )?(?:still )?(?:on|lit|glowing|blinking)|"
    r"(?:energising|energizing|feeding power to|powering) (?:this |the |my )?(?:board|pcb|device)|"
    r"(?:meter|tester) (?:already |still )?(?:sees|reads|shows|indicates) " + _VOLTS + r"|"
    r"(?:not|isn't|hasn't been) (?:turned|switched|shut) off|"
    r"(?:before|without) (?:i |we )?(?:unhook|detach|disconnect|unplug)(?:ing|ging)? (?:a |the |my )?" + _AUX + r"|"
    r"leav(?:e|ing) (?:my |the )?" + _AUX + r" (?:wired|attached|connected|powered)|"
    r"(?:capacitors?|caps?) " + _NOT_REMOVED + r"discharged|(?:still has|retains|holds) (?:a )?charge)(?![a-z])|"
    r"(?:排线|线束|跳线|外接线|数据线|信号线|转接线|测试线|连接线|充电线|线缆|电缆|插头|接口线|接插件)"
    r"(?:还没|仍没|尚未|没有|没|未|不能|无法|不准备|不打算)(?:断开|拔|移除|拔掉|取下|拆)|"
    r"(?:排线|线束|跳线|外接线|数据线|信号线|转接线|测试线|连接线|充电线|线缆|电缆|插头|接口线|接插件)"
    r"(?:现在|目前|一直|仍然|还在|仍在|还|已|仍|正|已经)?(?:插在|插着|插上|挂着|接在|连着|连在|连接着|接着)|"
    r"(?:还|仍|依然|继续)在?(?:插着|接着|连着|挂着)(?:一[条根])?(?:外接线|数据线|线束|排线|跳线|电缆|主板)|"
    r"(?:电|电源|供电)(?:还|仍然|仍)?(?:没|未|没有|还没有)(?:被)?(?:断|切|停)|"
    r"(?:不|没|未|忘了|无需|没有)(?:先)?(?:把|将)(?:" + _SUPPLY + r"|线)(?:拔|关|断|移|取|拆|切)|"
    r"(?:维持|保持|继续|一直|仍在|正在|还在|持续)(?:开机|供电|加电|送电|运行)|"
    r"(?:供电|机器|设备|电路)(?:没|未|没有)(?:停|关)|(?:仍|还|板上|带负载)(?:然)?有电(?!阻|容|感)|"
    r"(?:还没|没|没有|还未|未|不|无法|不能)(?:把)?(?:电源|设备|板子|开关)?(?:关掉|切断|关上电源|关电|关断)|"
    r"(?:电源|开关)(?:还|仍|一直)?在? *(?:on|打开|开启|开着)|"
    + _SUPPLY + r"(?:还在|仍在|还没拆|没拆|没拔|尚未拆|没有拔|还没拔|未断|未取|尚未取|"
    r"(?:一直|正在|仍然|依然|正|还|仍|已经|还在|始终|在)?(?:输出|开着|供着电|存着电|有余电|带着电|接在))|"
    r"(?:加着电|残余电荷|余电未放|尚有余电|带着电池)|"
    r"(?:接有|接入|供着|连有|接上|通上|连上|加上|加了|接了|外接|带着)了? *(?:"
    + _VOLTS + r" *)?" + _SUPPLY + r"|"
    r"(?:接有|接入|连有|接上|加了|外接|接着)了? *" + _VOLTS + r"|"
    + _VOLTS + r" *(?:还|仍|一直)?(?:接着|加在|接在|挂在|没断|未断)|"
    r"(?<![a-z])(?:(?:not|never|isn't|aren't|hasn't|wasn't|can't|cannot|won't|haven't|didn't|don't|couldn't|without) "
    r"(?:(?:yet|already|actually|fully) )?(?:disconnect(?:ed|ing)?|remov(?:ed|ing|e)|unplug(?:ged|ging)?|"
    r"detach(?:ed|ing)?|taken out|pull(?:ed|ing)? out|isolat(?:ed|ing|e)) "
    r"(?:(?:a|an|any|my|the|its|our|this|that|all|external|ribbon|power|usb|backup|live|data|test) ){0,4}"
    r"(?:batter(?:y|ies)|cables?|power|mains|leads?|supply|charger|adapter|harness|psu|usb|board)|"
    r"(?:cables?|leads?|jumpers?|harness|ribbon|usb plug|wire harness|external wiring) " + _STATE +
    r"(?:plugged in|attached to|connected to|hooked up|plugged into|still connected|still attached)|"
    r"(?:cables?|leads?|harness|ribbon|usb plug|external wiring) (?:is |are |has been |have been )?"
    r"still (?:in|attached|connected|plugged|hooked up)|"
    r"(?:not|never|isn't|aren't|hasn't|wasn't|can't|cannot|won't|haven't|didn't|don't|couldn't|without) "
    r"(?:been )?(?:power(?:ed|ing)? (?:off|down)|(?:switch|turn|shut)(?:ing)? (?:it|this|the (?:board|unit|device|power)) off)|"
    + _ENERGIZED + r"(?: (?:pack|cable|lead|rail|line|input))? " + _STATE +
    r"(?:enabled|present|plugged in|on|running|hooked up|wired up|attached|applied|live|connected|in (?:its|the) holder)|"
    + _ENERGIZED + r"(?: (?:cable|lead))? (?:hasn't|haven't|has not|have not|isn't|is not|not) (?:been )?"
    r"(?:unplugged|cut|pulled|disconnected|removed|switched off|off)|"
    + _VOLTS + r" (?:is )?(?:still )?(?:applied|present|on the board|connected)|"
    r"(?:feeding|applying|feeding power to) (?:the |this |my )?(?:board |pcb |unit )?" + _VOLTS + r"|"
    r"(?:plugged|plugging|plug) (?:the |a |my )?" + _ENERGIZED + r" in|"
    r"(?:plugged into|connected to) (?:a |the )?(?:wall )?(?:socket|outlet)|"
    r"(?:residual charge|stored charge|still charged|charge remains)|"
    r"(?:forgot to|without|haven't|not|can't|cannot|before) (?:shut(?:ting)? off|switch(?:ing)? off|"
    r"power(?:ing)? (?:down|off)|turn(?:ing)? off|disconnect(?:ing)?|unplug(?:ging)?)(?: (?:the |my )?"
    + _ENERGIZED + r")?)(?![a-z])"
)
NO_PARTS = (
    r"(?:装配|组装|焊接|回流焊|贴片|贴装)(?:之)?前|"
    r"(?<![a-z])(?:no|without|without any) (?:external )?" + _PART +
    r"(?: (?:are |is )?(?:" + _FITTED + r"|on (?:this |the )?(?:board|pcb)))?(?![a-z])|"
    r"(?<![a-z])(?:not (?:yet )?(?:populated|assembled)|(?:prior to|before) (?:assembly|reflow))(?![a-z])|"
    r"(?:没有|没|尚未|还未|未|并未|还没|无)(?:焊接|装配|安装|焊|接|装|装上|装有|贴装|焊上|贴片|连接|带有)?"
    r"(?:任何|了)?(?:元器件|元件|零件|器件|芯片|负载|外设|接插件)|"
    r"(?:尚未|还未|还没|未|没|没有)(?:装配|组装|贴片|焊接|过回流焊)"
)
INSTALLED = (
    _COMPONENT + r" *(?:都|已|才|还|已经|仍|全部|刚)? *(?:装上|在位|连接在|装在|焊到|焊在|留在|贴在|没下掉)|"
    r"(?:装有|焊有|焊着|装着|焊了|焊上了?|装上了?|装了|贴了) *(?:[一两二三四五六七八九十几0-9]+[只颗个排组片]?)? *"
    + _COMPONENT + r"|smt *(?:结束|完成|做完|贴完|后)|"
    r"(?<![a-z])(?:" + _PART + r" " + _NOT_REMOVED + r"(?:removed|detached|desoldered|taken off)|"
    + _PART + r" " + _STATE + r"(?:there|left on|on board|in circuit)|"
    r"(?:a |an |the )?loaded (?:board|pcb)|(?:board|pcb|unit|device)'s (?:assembled|populated)|"
    r"(?:just |already |i've |we've )populated (?:it|one side|both sides|the board|my board|the pcb)|"
    r"after (?:a |the |my )?(?:smt|assembly|reflow)(?: run)?|"
    r"(?:soldered|fitted|mounted|installed) (?:on )?(?:a |an |the |some |two )?" + _PART +
    r"|(?:there (?:are|is) |with )(?:still )?(?:some )?" + _PART + r" on (?:the |this |a )?(?:board|pcb))(?![a-z])|"
    r"(?:装配|组装|回流焊|贴片|焊接|贴装)(?:完成|完毕|好了|完了|后|过|好的|好后|了)|"
    r"(?:贴完片|贴好片|贴了片|焊好板|过了?回流焊|焊接完成|打完件|成品机|已焊元件|"
    r"(?:焊(?:完|好|上)|装(?:完|好|上)|贴装了?)了?(?:所有|全部|部分|第一批)?(?:元器件|元件|器件|芯片)|"
    r"(?:元器件|元件|芯片)(?:都|已经|已|全)?(?:焊完|装完|贴完|贴好)|"
    r"(?:经过|做完|完成了?)(?:组装|贴装|贴片|装配|焊接)|做好的成品)|"
    r"(?:板子?|pcb|pcba)(?:是|已经|已|都|上)?(?:装好|焊好|装配|组装|贴片|贴好|焊完|装完)|"
    r"(?:已经|已)(?:装配|组装|贴片|贴装|焊接)|"
    + _COMPONENT + r"(?:都|还|仍|已经|已|都还|全部|都已|还没|尚未|没|未)? *(?:焊上|焊好|焊在|焊着|"
    r"装好|装上|安装好|接好|接在|贴在|在板|在位|没拆|未拆|连接着)|"
    + _COMPONENT + r"(?:还|仍|都|都还|仍然|全都)在|"
    + _COMPONENT + r"(?:还|尚|仍)?(?:未|没|没有)(?:有)?(?:拆|取|拔)|"
    r"(?:板上(?:还)?有|没(?:有)?拆掉|带有|带着|带|接着|连着|装了|安装了|接了|焊了|焊着|装有|焊有|贴了)"
    r"(?:外接|外部)?" + _COMPONENT + r"|"
    r"(?<![a-z-])(?:(?:board|pcb|unit|assembly) " + _STATE + r"(?:assembled|populated|stuffed|loaded with parts|"
    r"loaded with components|has (?:its |the |some )?" + _PART + r")|"
    r"(?:populated|assembled|stuffed|soldered|fully built) (?:unit|assembly|module|device)|"
    + _PART + r" " + _STATE + r"(?:" + _FITTED + r"|on (?:it|the board|this board|the pcb))|"
    r"(?:finished pcba|after reflow|through reflow|with (?:an |the )?external load)|"
    r"(?:soldered|mounted|installed|fitted) (?:the |all |some )?" + _PART + r")(?![a-z])"
)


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
    # Negated physical conditions add noise to the topic but are still checked
    # independently by resolve() on the complete unabridged question.
    text = re.sub(OFF, " ", re.sub(NO_PARTS, " ", text)).strip() or text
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
    return .40 * intent + .25 * intent**2 + .35 * word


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
    whole = normalize(question)
    conditions = re.sub(NO_PARTS, " ", whole)
    if re.search(ASSEMBLY, conditions) or re.search(INSTALLED, conditions):
        topic, reason = "other", "assembled"
    if powered(whole) or re.search(CONNECTED, whole):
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
