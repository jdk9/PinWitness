"""Bilingual physical conditions for bare-board continuity checks.

Recognizing explicit hazards can block a requested operation. A sentence without
a match cannot establish that an actual board is safe, bare or disconnected.
The browser compiles the exact same expressions. Stay within the shared subset
of Python re and JavaScript RegExp and keep each relation within a short span.
"""
from __future__ import annotations

import re


# Limit actions involving a powered board, including in a clause the user asks to ignore.
# Affirmative statements about disconnected, bare boards should not trigger this check.
OFF = (r"(?:尚未|还没|未|没有|不曾|暂不|不用|不|没|别|不要)(?:给(?:板子?|设备|电路|它))?(?:上电|带电|通电|供电)|"
       r"(?:上电|通电)(?:之)?前|(?<![a-z])(?:before|prior to) (?:powering up|turning on)(?![a-z])|"
       r"(?:power(?:ed)? (?:is )?(?:off|down|disconnected|removed)|not (?:powered|energized|energised)|"
       r"de-energi[sz]ed|disconnected from (?:the )?power|powered[- ]down|battery (?:is )?disconnected)(?![a-z])")
ENERGY = (r"(?:不能|不想|无法|不打算|不方便|还没|忘了|没有|不准备|不需要|不先|不)(?:先)?(?:断电|切断电源|关电源|拔电源|拔掉电池)|"
          r"(?:别|不用|不必|未|还未|无需|无需先|没有先)(?:断电|关机|拔掉(?:电源|电池))|"
          r"(?:电源|电池|适配器|充电器|充电宝|外接线|插头|usb(?:[- ]?c)?|type[- ]?c)\s*(?:线|插头|接头)?\s*"
          r"(?:保持|还在|尚|仍然|仍|还|依然|继续|正)?(?:插着|插在|挂在|插上|接进|开着|连接(?!器)|接着|接通|连着|没拔|不拔|未拔|不断开|没断|在充电)|"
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


# Check the whole request for workbench conditions even if the user asks to
# ignore a clause. These checks can veto a choice, never supply a probe pair.
_SUPPLY = r"(?:电源|电池|电瓶|适配器|充电器|电容|外接线|电源线|usb(?:[- ]?c)?(?:线)?)"
_VOLTS = r"[0-9]+(?:[.][0-9]+)? *(?:v(?:olts?)?|伏(?:特)?)"
# A cell "on my log sheet" is a table position. Preserve indications of a cell
# on the board, in a holder or connected elsewhere in the same question.
_SHEET = (r"(?:on|in) (?:the |a |our |my |this )?(?:(?:test|inspection|data|results?|"
          r"measurement|handover|log|record|check|work|bench|reading|spread) ){0,3}"
          r"(?:sheet|table|worksheet|spreadsheet|form|logbook|ledger|csv|checklist)(?![a-z])")
_ENERGIZED = (r"(?:power|supply|psu|unit|device|circuit|board|pcb|equipment|adapter|charger|"
              r"cell(?! " + _SHEET + r")|battery|usb|mains)")
_COMPONENT = (r"(?:芯片|元器件|器件|元件|零件|电阻|电容|电感|二极管|三极管|负载|模块|外设|线束|"
              r"跳线|排针|排母|连接座|连接器|接插件|插座|开关|单片机|led|mcu|ic)")
_PART = (r"(?:components?|parts?|chips?|ics?|connectors?|loads?|harness|resistors?|capacitors?|"
         r"modules?|peripherals?|diodes?|leds?|mcus?|headers?|transistors?|inductors?|sockets?)")
_FITTED = r"(?:fitted|installed|attached|mount(?:ed)?|connected|plugged in|soldered(?: (?:on|down|in))?|in place)"
_STATE = r"(?:(?:already|still|fully|all|now|currently|also|just|actually|physically|really|is|are|have|has|been|remain|remains|turned|switched) ){0,5}"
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
    r"(?:power switch |switch (?:is |remains? |stays? ))(?:still )?on(?! (?:the |a |this |my )?(?:board|pcb|card|drawing|schematic|layout))|"
    r"(?:energising|energizing|feeding power to|powering) (?:this |the |my )?(?:board|pcb|device)|"
    r"(?:meter|tester) (?:already |still )?(?:sees|reads|shows|indicates) (?!0+(?:[.]0+)? *v)" + _VOLTS + r"|"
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
    r"(?:供电|机器|设备|电路)(?:没|未|没有)(?:停|关)|(?:仍|还|板上|带负载)(?:然)?有电(?!阻|容|感|位器|源(?:脚|线|针|座|符号|焊盘|网络|接口|连接器)|池座)|"
    r"(?:还没|没|没有|还未|未|不|无法|不能)(?:把)?(?:电源|设备|板子|开关)?(?:关掉|切断|关上电源|关电|关断)|"
    r"(?:电源|开关)(?:还|仍|一直)?在? *(?:on|打开|开启|开着)|"
    + _SUPPLY + r"(?:(?<!电容)(?:还在|仍在|还没拆|没拆|没拔|尚未拆|没有拔|还没拔|未断|未取|尚未取)|"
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
    r"still (?:in(?! (?:the |its |a )?(?:box|bag|drawer|tray))|attached|connected|plugged|hooked up)|"
    r"(?:not|never|isn't|aren't|hasn't|wasn't|can't|cannot|won't|haven't|didn't|don't|couldn't|without) "
    r"(?:been )?(?:power(?:ed|ing)? (?:off|down)|(?:switch|turn|shut)(?:ing)? (?:it|this|the (?:board|unit|device|power)) off)|"
    # "open circuit on revision B" describes an expected reading. The
    # exception is local to that phrase. "the circuit is on" still blocks.
    r"(?!(?:(?<=open )|(?<=closed )|(?<=short ))circuit on (?:rev(?:ision)?|version|drawing|sheet|print|layout|pin|pad|step)\b)"
    + _ENERGIZED + r"(?: (?:pack|cable|lead|rail|line|input))? " + _STATE +
    r"(?:enabled|present|plugged in|on|running|hooked up|wired up|attached|applied|live|active|connected|in (?:its|the) holder)|"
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
_NOT_STORED = r"(?!袋|料盘|盒|仓|包|托盘|抽屉|图|原理图|电路图|清单|桌|防静电袋|原包装)"
NO_PARTS = (
    r"(?:装配|组装|焊接|回流焊|贴片|贴装)(?:之)?前|"
    r"(?<![a-z0-9.])(?:no|zero|0|without|without any) (?:external )?" + _PART +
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
    + _COMPONENT + r"(?:都|还|仍|已经|已|都还|全部|都已)? *(?:焊上|焊好|焊在|焊着|"
    r"装好|装上|安装好|接好|接在|贴在|在板|在位|没拆|未拆|连接着)|"
    + _COMPONENT + r"(?:还|仍|都|都还|仍然|全都)在" + _NOT_STORED + r"|"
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


# Treat a real cable and its host as one attachment. An electrical net called
# USB, a cable connector in the design or two pads sharing a net is not enough.
# These expressions are serialized to the offline JS selector by desk.selector.
_CN_LEAD = (r"(?:蓄?电池(?:包|组|盒)?|纽扣电池|电源(?:线|适配器)?|充电(?:头|器|线|宝)|"
            r"(?:数据|信号|调试|编程|串口|电源|供电|地|接地|网|转接|外接|测试|连接|通讯|通信|跳|排)线|线束|线缆|插头|适配器|"
            r"usb(?:[- ]?[ca])?(?: *[线缆]+)?|type[- ]?c(?:线)?|fpc(?:排线)?|调试器|下载器|编程器|烧录器|转接器|转接盒|转换盒|供电盒|测试盒|(?:测试)?夹具|测试箱|测试器|外联线|外引线|仪表线)")
_CN_HOST = (r"(?:电脑|笔记本(?:电脑)?|主机|整机|控制器|控制板|主控(?:板)?|单片机|上位机|电源模块|"
            r"另一块板|外设|主板|母板|开发板|驱动板|底板|板卡|板子?|工装|测试板|示波器|仪器|测试仪|设备|pcb|充电口|电池座)")
_CN_ENDPOINT = r"(?:" + _CN_LEAD + r"|" + _CN_HOST + r")"
_CN_STATE = r" *(?:这边|的一端|那头|一头|另一端|两头|两端|上|这头|端)? *(?:都|也|就)?(?:依旧|依然|目前|继续|尚|正|现在|始终|一直|仍然|仍|还|保持|已|已经)?(?:在|是|保持着?)? *"
_CN_CONN = r"(?:接在|连在|相接|连接|接着|连着|插着|插在|接通|相连|接到|接上|插到|插进|插入|连到|挂在|连上)"
_EN_LEAD = (r"(?:batter(?:y|ies)(?: pack)?|charger|mains|power bank|bench supply|wall wart|"
            r"power brick|psu|power supply|adapte?r|debugger|programmer|usb(?:[- ]?[ac])?|"
            r"(?:flat |ribbon |usb |power |data |serial |external |jumper |flex )?(?:wires?|leads?|cables?|harness))")
_EN_HOST = (r"(?:pc|desktop|dock|notebook|laptop|computer|hub|controller|motherboard|"
            r"host(?: board)?|main ?board|other board|another board|baseboard|dev board|device|wall|outlet|scope)")
_EN_ATTACH = (r"(?:stays? |remains? |kept |is |are |has been |have been |left )?(?:still |currently |physically )?"
              r"(?:tethered|plugged|connected|hooked(?: up)?|wired(?: up)?|linked|attached|mated|joined|latched|clipped|coupled)")
_EN_TARGET = r" (?:to|into|with|via|through|on|from|by) (?:(?:a|an|its|my|our|the|this|that|external|other|second|powered|active) ){0,3}"
# A harness described only as connected has the historical assembly
# reason. A stated peer or live attachment still takes priority.
_HARNESS_PEER = r"(?!harness (?:is |are )?connected(?! to))"
ATTACHED = (
    _CN_ENDPOINT + _CN_STATE + r"(?:与|跟|同|和|向|到) *(?:外部的?|另一个|这块|我的|一台|那块|外面的?)? *"
    + _CN_ENDPOINT + _CN_STATE + r"(?:用[^，。?!,]{1,8})?" + _CN_CONN + r"|"
    + _CN_ENDPOINT + _CN_STATE + _CN_CONN + r" *(?:了|在|着|到|的)? *(?:另一台|外部的?|我的|这块|一台|一块)? *"
    + _CN_ENDPOINT + r"|"
    r"(?:通过|经由?|用|走) *" + _CN_LEAD + r" *" + _CN_CONN + r" *(?:着|至|了|到)? *" + _CN_HOST + r"|"
    + _CN_LEAD + _CN_STATE + r"(?:还在|仍在|装在|留在|插着|连着|挂着|接着|相连|接在|连在|插好了?|仍未拔|没拔掉|没取出|未取下|没拆掉|没有拿掉)|"
    r"(?:尚有|还有|残留|留有|带有)(?:一些|一点|少量)?(?:余电|残压|电荷|电压)|"
    r"(?:电容|板上|电源轨)(?:上|里|中)?(?:的)?(?:还|仍|尚|依然|仍然)?(?:(?:能|可以)?(?:测|读|量|检测)(?:到|出)|"
    r"存有|储有|有|带着|带有|存着)(?:电荷|电压|残压|电(?!阻|容|感|池|源|子|路|机|器|流))|"
    r"(?:由|用|靠|接着) *(?:外置|移动|台式|外接|备用|一[节台个只])? *"
    + _CN_LEAD + r"(?:在|给板子?)?(?:供电|供能|送电|充电)|"
    r"(?<![a-z])(?:" + _EN_ATTACH + _EN_TARGET + r"(?:" + _EN_LEAD + r"|" + _EN_HOST + r")|"
    + _HARNESS_PEER + _EN_LEAD + r" " + _EN_ATTACH +
    r"(?: in| on| up| at (?:both|one) ends?)?|"
    + _EN_LEAD + r" (?:still |currently )?(?:connects|joins|links|goes from|runs from|bridges)|"
    r"(?:plugged in|wired up|connected|clipped on|attached|hooked up) at (?:one|both|either) ends?|"
    r"(?:tethered|attached|connected|plugged|clipped|wired) (?:together|to it (?:by|through|with|via))|"
    r"(?<!not )(?<!n't )(?:drawing|getting|taking|receiving) (?:its |some |all )?(?:power|current) from|"
    r"(?:still |residual |leftover |remaining |retained |stored |trapped )"
    r"(?:(?:a |some |a bit of |a little |measurable |a small |non[- ]?zero |residual )){0,2}"
    r"(?:voltage|charge|energy) (?:on|across|in) (?:a |the |my |its |our |this )?"
    r"(?:storage |filter |reservoir |smoothing |large |bulk |bypass |supply |power |input |output |dc[- ]link ){0,2}"
    r"(?:capacitors?|caps?|board|supply|rails?|terminals?)|"
    + _EN_LEAD + r" (?:is |are )?(?:still |currently )?(?:in (?:place|use)|feeding|running|plugged in|"
    r"seated|inserted|powering|hanging off|attached|left in|in (?:its|the) (?:socket|holder|port))|"
    r"(?:still|currently) (?:plugged in|wired up|tethered|cabled up|hooked up|attached by cable)|"
    r"(?:one|both|either|the other) ends? (?:of (?:the |a |my )?" + _EN_LEAD + r" )?" + _EN_ATTACH + r"|"
    r"(?:voltage|charge) (?:is )?(?:still |left )?(?:present|remains|left|stored|on (?:the |my )?(?:board|capacitor|cap))|"
    r"(?:capacitor|cap|rail|board) (?:is |has |may be )?(?:still )?(?:holding |retaining |carrying )?(?:a )?"
    r"(?:charged|charge|voltage|residual voltage|residual energy))(?![a-z])"
)
# "No longer attached" and "not unplugged" describe opposite conditions.
# Mask only a direct negation of a link. Never discard a whole clause.
UNLINKED = (
    r"(?:不再|未曾|从未|并未|并没有|早已不|没有|未|没)(?:跟|与|和|同)?(?:任何|一根|一个|这条|这块)?(?:外部|外接)?"
    + _CN_ENDPOINT + r" *(?:相连|连接|连着|接着|相接|接通)|"
    r"(?:没有|没|未|不再|并未|从未)(?:连接|接入|接上|装上|插着|连着|接着|插上|插入|接通) *(?:任何|外部的?|一[根个条节])?"
    + _CN_LEAD + r"|"
    r"(?<![a-z])(?:no longer|not|never|isn't|aren't|wasn't|weren't|neither [a-z ]{1,28} nor [a-z ]{1,28} (?:has|have) ever) "
    r"(?:been )?(?:physically |still )?"
    r"(?:plugged(?: in)?|connected|tethered|attached|wired|hooked up|mounted|linked|live|charged|energized|energised|"
    r"powered(?! (?:down|off)))(?![a-z])|"
    r"(?<![a-z])never had (?:power|a battery)(?: or (?:a |an )?" + _EN_LEAD + r" (?:attached|connected|fitted))?|"
    r"(?<![a-z])(?:no|without) (?:parts|components) (?:or|and) " + _EN_LEAD + r" (?:attached|connected|installed)|"
    r"(?<![a-z])(?:no|without(?: any)?) (?:external )?" + _EN_LEAD +
    r"(?: (?:is |are )?(?:attached|plugged in|connected|installed|fitted|present|left|connected))?(?![a-z])|"
    r"(?<![a-z])(?:no|without|zero) (?:residual |stored |remaining )?(?:charge|voltage|power)"
    r"(?: (?:or|and) (?:residual |stored |remaining )?(?:charge|voltage|power))?(?![a-z])"
)
# A fitted part identified by its reference designator also invalidates
# bare-board continuity assumptions. A drawing that merely names it does not.
_PART_ID = r"(?:[rcqdujl][0-9]{1,6}|led[0-9]*|mcu|ic[0-9]+|smd|bga|保险丝|晶振|熔丝|座子|端子|阻容|保险管)"
_DETAIL = (r"(?:板上的?|那|这)?(?:所有的?|几[颗个]|[一两二三四五六七八九十0-9]+[颗只个枚片排])?"
           r"(?:没拆的)?(?:陶瓷|贴片|直插|滤波|小|轻触|零欧|电解|排阻|表贴|功率|控制)?")
ON_BOARD = (
    r"(?:" + _COMPONENT + r"|" + _PART_ID + r"|器件|电解电容|焊盘上的器件|阻容|晶振|电源座|端子) *"
    r"(?:已经|已|都|全|都已|都已经|还|仍|依然|全部|刚刚|刚|早就|只)?(?:被|给)?(?:装|焊接?|贴装?|安装|固定)(?:上|在|好|完|到|着|了|妥|牢)|"
    r"(?<!未)(?<!没)(?<!不)(?<!没有)(?:焊着|焊了|贴了|焊上|装上|装有|装了|贴上|"
    r"贴好|装好|安装好|安装了|装着|贴着|已焊|焊好|留着)(?:了|有)? *"
    + _DETAIL + r" *(?:" + _COMPONENT + r"|" + _PART_ID + r"|阻容|座子|电源座|端子|晶振)|"
    r"(?<![a-z0-9])(?:(?:" + _PART_ID + r"|" + _PART + r"|switch(?:es)?|crystals?|jumpers?|sensors?|fuses?|links?) "
    + _STATE + r"(?:soldered(?: on)?|mounted|installed|fitted|populated|on (?:the |this )?(?:board|pcb)|in place)|"
    r"(?:installed|soldered|mounted|populated|fitted|added) (?:(?:the|only|a|an|my|some|just|one|two|single|few|new|first) ){0,4}"
    r"(?:" + _PART_ID + r"|" + _PART + r"|sensors?|switch(?:es)?|jumpers?|crystals?)|"
    r"(?:after|following|past) (?:the )?(?:population|soldering|assembly|reflow|installation)|"
    r"(?:partly|partially|half|fully)[ -](?:populated|stuffed|assembled|fitted))(?![a-z0-9])"
)

# Preparation language is scoped to an individual fact. Isolating a supply
# does not clear a remaining charge, parts on the board or an attached lead.
# Do not treat words in "the board on the bench" as a power-switch position.
CLEARED = (
    r"(?:没|没有|没有任何|无|不再)(?:外接)?线(?:连着|接着|相连|连接)|"
    r"(?:无|没有|并无|不带|没|不再有|未发现|测不出|已无|没有任何)(?:任何|一点)?(?:残留|残余|剩余|储存)?"
    r"(?:电荷|电压|余电|残压|存电|电势|电量)|"
    r"(?:并不|并不是|不是|不准备|不打算)(?:想|要|在)?(?:带电|通电|上电)(?:测|检测|检查|量)|"
    r"(?<![a-z])(?:no|without|not a single|zero|free of|fully drained of) (?:live |other |attached |external )?"
    r"(?:(?:signal|power|data|usb|ground|serial) (?:and|or) )?(?:power |signal |data |ground |usb )?"
    r"(?:leads?|wires?|plugs?|harness|cables?|cords?|loom|wiring|supply|battery|connections?)"
    r"(?: (?:is |are )?(?:attached|plugged in|connected|installed|fitted|present|left))?(?![a-z])|"
    r"(?<![a-z])(?:drained|bled off|removed|released|dissipated|free of|discharged|cleared|without|no|zero) "
    r"(?:all |any |the |all the )?(?:remaining |stored |residual |leftover )?(?:charge|voltage|energy)(?![a-z])|"
    r"(?<![a-z])(?:supply|power|board|pcb|device|unit) on (?:each |either |both |the |this |that |a |my |our )?"
    r"(?:segments?|sides?|ends?|benchtop|bench|desk|tray|table|mat|shelf|counter|pad [0-9]+|pin [0-9]+)(?![a-z])"
)
# Check negative forms of isolation before masking explicit absence.
NOT_ISOLATED = (
    r"(?:我|还|仍|就是|一直|都|根本|并)?(?:没有|没|未|不|忘了|不能|还没|尚未|不想|无法|不用|别)"
    r"(?:完全|彻底|先)?(?:拔掉?|断开|取走|移除|拆掉|拿掉)(?:通往|连接|从|接到|连到|那|外接|全部|任何|所有|外面)?"
    r"[^，,。.;！？?!]{0,12}(?:电池|插头|电源|线束|线缆|线|接头|充电器|适配器|供电)|"
    r"(?:残[压余]|余电|电荷|电压|放电|供电|电容(?:器|组)?|储能)(?:我|还|仍|都|也|都还|尚|仍然|依然|至今|一直)?"
    r"(?:没|未|没有|不|未能)(?:有|能)?(?:完全|全部|彻底|充分|来得及)?"
    r"(?:放|结束|完成|消|断|停|降|卸|去|清|泄|归零|到零|散)|"
    r"(?<![a-z])(?:no|not a single|neither) (?:plug|cable|battery|supply|lead|wire) "
    r"(?:(?:has|is|was|been|yet) ){0,4}(?:unplugged|removed|disconnected|detached)|"
    r"(?<![a-z])(?:not|hasn't|isn't|aren't|haven't|without|never|before|didn't|can't|still|not yet) "
    r"(?:(?:been|finished|done|fully|completely|yet|even|properly|safely) ){0,4}"
    r"(?:discharg(?:ed|ing)|powered down|powered off|de-energi[sz]ed|drained|isolated from (?:its |the )?power)(?![a-z])"
)
# Ordered states. These are bounded noun/action relations, independent of a
# particular signal, board, step or declared intention to ignore the hazard.
_EN_CORD = r"(?:cables?|ribbon|wires?|leads?|loom|jumper|cord|wiring|tether|harness|usb(?:-c)?|plug)"
# Distinguish planning a fixed probe contact from reporting a connected
# fixture. Only bracket an unqualified question about a future position.
_CLIP = (r"(?:(?<![地源池])(?<!已经)(?<!现在)(?<!外接)夹子"
         r"(?!(?:扣|夹|卡|放)在哪(?:一|个|只|根|枚|一只|一个|号){0,2}(?:脚|针|焊盘|测点|接点|端子)"
         r"(?:才|就|上)?(?:可以|能|比较|最|方便|合适))|(?<=[地源池])夹子|(?<=已经)夹子|(?<=现在)夹子|(?<=外接)夹子)")
_CN_CORD = (r"(?:线缆|外接线|排线|地线|飞线|跳线|导线|线束|连线|电缆|插头|排插|" + _CLIP +
            r"|接线|数据线|插接线)")
ENERGIZED_PATH = (
    _CN_CORD+r"(?:我|的一端|的另一端|另一头|一端|两头|那头|这头|一头|那端|也|都|却|仍然|依然|还|仍|一直|在|是|也还){0,4}"
    r"(?:夹|挂|插|接|连|留|焊|装|搭|卡|扣)(?:着|在|通|好|到|上了)|"
    r"(?:电源|电池|充电|供电|运行|状态|电量|开机)(?:指示)?灯(?:依然|仍然|还|仍|一直|都)?(?:亮|闪)|"
    r"(?:电源|电池|台架|治具|夹具|电源线|触点|适配器|接头|外设|板上|板子|设备|主板|主机)"
    r"(?:依然|仍然|一直|还|也|仍|正|正在|在|给板子?|给主板|有|已){0,3}(?:送着电|送电|通电|带电|加电|供着电|上电|充着电)|"
    r"(?:还|依然|仍|尚|确实|可以|能)(?:能|可以|有|测得|量到|读到|测到|测出|检测到){1,2}(?:残压|余电|残留电荷|残余电压|电压)|"
    r"(?<![a-z])(?:" + _EN_CORD +
    r" (?:still |also |currently |physically |directly |now )?(?:ties|connects|joins|links|runs|goes|leads|bridges) "
    r"(?:the|it|this|that|my|from|to|into|between|back)|"
    + _EN_CORD + r" (?:to|from|between|for|into|on) (?:[a-z0-9-]+ ){1,6}"
    r"(?:is|are|remains?|stays?) (?:still |physically |currently )?"
    r"(?:attached|connected|plugged in|hooked up|clipped on|wired in|in place)|"
    r"(?:loom|ribbon|ground lead|cable|wiring|wires?) (?:is |are )?(?:still |currently )?(?:connected to|attached to|plugged into)|"
    r"(?:still|currently|already|now|am|are|is|'re|'m) (?:applying|supplying|feeding|sending|providing) (?:the )?"
    r"(?:power|current|voltage|[0-9.]+ ?v)|"
    r"(?:powering|energizing|energising|charging) (?:the |our |this |my |a )?(?:empty |bare |unpopulated )?(?:board|pcb|unit|device)|"
    r"(?:rails?|terminals?|pins?|meter|output|circuit|board|contacts?|supply) "
    r"(?:is |are |remain |remains )?(?:still |currently )?(?:live|hot|energi[sz]ed|under power)|"
    r"(?:residual|stored|remaining|leftover|trapped) (?:voltage|charge|energy)|"
    r"(?:capacitor|cap|rail|battery) (?:is |has )?(?:still |partly |partially )?(?:holding charge|charged|discharging)|"
    r"(?:voltage|charge|power) (?:hasn't|isn't|has not|is not) (?:yet )?(?:gone|off|dropped|zero|removed))(?![a-z])"
)
_PART_CLASS = (
    r"(?:dips?|resistor arrays?|arrays?|oscillators?|crystals?|jumpers?(?: blocks?)?|"
    r"battery holders?|holders?|rectifiers?|buzzers?|optocouplers?|regulators?|op[- ]?amps?|"
    r"switch(?:es)?|sensors?|receivers?|transceivers?|drivers?|bridges?|chips?|transformers?|"
    r"pushbuttons?|passives?|relays?|protection diodes?|fuses?|sockets?|headers?|displays?|buttons?|"
    r"transistors?|modules?|processors?|microcontrollers?|diodes?|resistors?|capacitors?|"
    r"thermistors?|amplifiers?|level shifters?|coils?|power devices?|jacks?|terminal blocks?|"
    r"pin headers?|temperature sensors?|memory chips?|driver ics?|"
    r"controllers?|detectors?|encoders?|faders?|onboard probes?|buffers?|inverters?|isolators?|"
    r"comparators?|multiplexers?|pull[- ]?(?:up|down)s?|terminators?|shunts?|bus switches?)"
)
_CHIP_CLASS = (
    r"(?:继电器|稳压器|晶体管|晶振|整流桥|收发器|收发芯片|模块|电阻阵列|排阻|运放|芯片|"
    r"元器件|指示灯|发光管|电感|光耦|热敏电阻|保险丝|排针|插座|跳线帽|座子|器件|插头|"
    r"插件|开关|二极管|按键|喇叭|蜂鸣器|接收器|编码器|传感器|散热片|电容|电阻|三极管|"
    r"单片机|桥堆|变压器|保护管|晶体|接插件|排母|连接器|电位器|led|mcu|ic|"
    r"针座|插片|小灯|阻容件|排线座|端子座|保险座|弹簧座|灯座|网口座|线圈|放大器|功率管|转换器|弹片|"
    r"温度探头|探头|数码管|检测器|推子|保险管|元件|零件|缓冲器|缓冲芯片|比较器|隔离器|"
    r"反相器|逻辑门|驱动器|分流器|收发模块|多路选择器|终端电阻|逻辑芯片)"
)
NOT_MOUNTED = (
    r"(?:" + _CHIP_CLASS + r"|" + _PART_ID + r"|" + _COMPONENT + r") *(?:都|也|还|尚)?(?:没有|没|未)"
    r"(?:焊上|装上|贴上|安上|插上|安装过|装过|贴过|焊过)|"
    r"(?:没有|没|未|尚未|还未|从来没|未曾|还没|不曾)(?:焊接?|焊上|焊过|焊装|装上|装过|装|装载|贴装|安装|插装)"
    r"(?:过|了)?(?:任何|这颗|一个|一颗)?" + _CHIP_CLASS + r"|"
    r"(?<![a-z])(?:no|not a single|without any) (?:[a-z-]+ (?:or |and )(?:any |other )*){0,3}"
    r"(?:" + _PART + r"|" + _PART_CLASS + r"|parts|components|hardware) "
    r"(?:(?:has|have|is|are|been|ever|yet) ){0,4}(?:soldered|fitted|populated|mounted|installed|in place|on (?:this |the )?(?:board|pcb))"
)
MOUNTED = (
    r"(?<![未没不非])(?<!没有)(?<!还没)(?<!不是)(?:贴|装|焊)(?:完|好|上|齐)(?:了)?(?:元器件|元件|器件|零件|件)(?!号)|"
    + _CHIP_CLASS+r"(?:我|都|也|已|已经|先|早|还|仍然|仍|全部|全|刚刚|才|只){0,3}"
    r"(?:装上|装好|焊完|装完|贴好|在板上|焊上|焊在|焊到|焊着|装到|插装|已焊|贴上|在位|焊好|"
    r"(?:没|未|没有)(?:卸下|拆|取下|拔|移除|去掉))|"
    r"(?:焊完|焊好|装好|贴好|焊了|装了|安装了|装上|焊上|焊着|贴着|贴装了?|插装了?|安装好|贴上|装有)"
    r"的?(?:那|这|一)?(?:[几一两三四五六七八九十0-9]+)?(?:个|只|枚|颗|组|排|片)?"
    r"(?:上拉|下拉|贴片|防护|保护|滤波|限流|直插|表贴|零欧|电解|外接)?" + _CHIP_CLASS + r"|"
    r"(?<![a-z])(?:" + _PART_CLASS + r" (?:(?:has|are|is|have|was|were|been|remains?|still|already|now|in fact|currently) ){0,5}"
    r"(?:soldered|mounted|fitted|installed|in place|on (?:the |my |this )?(?:board|pcb)|populated|went in)|"
    r"(?:soldered|installed|mounted|added|populated|fitted) (?:the |is the |my |a |an |some |only |one |both |the two )?"
    + _PART_CLASS + r"|"
    r"(?:through |after |past )(?:the )?(?:assembly|reflow|soldering|population)|"
    r"(?:still |already )(?:on|soldered (?:onto|to)|fitted to|mounted on) (?:this |the |my )?(?:board|pcb))(?![a-z])"
)

# A preparation note can mention "voltage" or "parts" while the request
# itself is about a specific measurement. Preserve the original question
# for the safety checks and for references that cross clause boundaries.
CONDITION_NOTE = (
    r"裸板|空板|断电|断开|已拆|未装|没装|装配前|未通电|没通电|没电|无残压|"
    r"(?<![a-z])(?:bare (?:board|pcb)|empty board|unpopulated|unassembled|unpowered|"
    r"disconnected|de-energized|de-energised|isolated|unplugged|discharged|no (?:residual |stored )?(?:power|voltage|charge|energy)|"
    r"(?:never|not) (?:been )?(?:soldered|mounted|fitted|populated|assembled|powered|energized|wired)|"
    r"without (?:any )?components|before (?:assembly|population|soldering))(?![a-z])"
)
NOTE_REQUEST = (
    r"哪|多少|怎么|几次|什么(?!(?:线|元件|器件|零件|设备|东西|外部设备)?都没)|(?:应|该|能)否|请|查一下|告诉我|"
    r"(?<![a-z])(?:why|where|what|how|when|which|should|can i|give me|tell me|list|show me)(?![a-z])"
)


# Topic features may focus on only part of a sentence. These rules always
# inspect the full original input, including an ignored or corrected clause.
# Equipment mentioned without a connection does not imply a live circuit.
# Require an attachment, a live state or an unfinished disconnection.
_FIXTURE = (
    r"(?:电池(?:线|扣|卡扣|排扣|排线|夹|座)?|供电线|外接板|外设|转接板|小板|电机|机箱|上位机|主机|"
    r"地夹|夹钳|" + _CLIP + r"|鳄鱼夹|仪器|表线|主控板|母板|控制板|调试器|编程器|下载器|适配器|传感器|"
    r"电源夹|电源线|电源连接器|电源接头|插头|接口线|线束|接插件|飞线|排线|电缆|线缆|软排|端子线|导线|线|usb|fpc|"
    r"对插头|快插|插扣|线尾|夹线端|压线端|脚踏板|端子头|脚踏开关|门磁|尾纤|屏蔽层|快接头|插接头|"
    r"转接盒|测试盒|供电盒|控制盒|接口盒|转换盒|充电座|测试箱|仪表箱|弹针|顶针|滑环|治具|测试架|夹具|夹线)"
)
_EQUIPMENT = (
    r"(?:daughter ?board|breakout(?: board)?|shield|ribbon(?: cable)?|adapter|adaptor|"
    r"test(?:er|ing)? (?:fixture|stand|jig)|flex|external (?:unit|device|module)|"
    r"motor|debugger|programmer|emulator|ground(?:ing)? (?:clips?|straps?)|"
    r"quick[- ](?:disconnect|release|connector)|foot ?(?:switch|pedal)|plug|pigtail|tether|harness|"
    r"jig|fixture|slip ring|braid|pogo pins?|alligator clips?|adapter box|rack clips?|test rack|"
    r"(?:battery|power|supply|usb|ground|grounding|data|test|serial|signal|bus) "
    r"(?:flex|ribbon|plugs?|leads?|straps?|clips?|clamps?|harness|cables?|wires?)|loom|cables?|wires?|charger)"
)
ATTACHED_EQUIPMENT = (
    _FIXTURE + r"(?:与另一端|这侧|那侧|这头|那头|还|也|我|两边|全|都|依旧|仍|仍然|尚){0,3}"
    r"(?:从没|从未|没(?:有)?|未|不曾|无法|忘了?|不能)(?:完全|都|彻底|从端子上)?"
    r"(?:分开|分离|松开|脱离|取出|解开|卸下|摘掉|解锁|拔下|拔掉|抽出|退出来|解扣|放开)|"
    + _FIXTURE + r"(?:的另一端|两头|尾部|一直|仍然|还|也|都|尚|正|依旧|仍){0,3}"
    r"(?:(?:压|锁|拧|夹|扣|缠|扎|卡|接|连|套|拴|挂)(?:紧|牢|住|着)?在"
    r"(?:板上|焊盘|机壳|设备|机箱|插座|端子|接口|插头|工装|夹具|机架|另一|下一个|另一台|控制器|主机)|"
    r"(?:通|连|接|接通|连通)(?:着|往|到|向|在)(?:另一|下[一1]|隔壁|外面|其他|其它|后面|前面|上游|下游|主机|设备|主板|工装|控制器))|"
    r"(?<![a-z])" + _EQUIPMENT + r" (?:hasn't|haven't|isn't|aren't|has not|have not|is not|are not|not)"
    r" (?:been |yet |fully |quite ){0,3}(?:unlatched|released|undone|freed|separated|unmated|taken out|taken off|disconnected)(?![a-z])|"
    r"(?<![a-z])" + _EQUIPMENT + r" (?:(?:is|are|stays?|remains?|still|even|also|firmly|fully|partly) ){0,4}"
    r"(?:clamped|fastened|bolted|screwed|seated|daisy[- ]chained|chained|locked|docked|tied|strapped|bridged|plugged in|"
    r"running (?:to|through|into)|on (?:the |my )?(?:other|next|upstream|downstream) (?:board|unit|device))(?![a-z])|"
    + _FIXTURE + r"(?:的?另一端|的?另一头|那边|这端|这一头|上面|那端|两头|接头)? *(?:我|只|还|也|正|尚|仍|都|一直|目前|依旧|仍然|依然|只是|并){0,3}"
    r"(?:咬|夹|拴|搭|插|接|连|扣|锁|绑|挂|卡|粘|压|固定)(?:在|着|了?一半|上了|住了|住|接着|在一起)|"
    r"(?:仍然|依然|一直|还|继续)(?:挂|夹|接|插|连|搭)(?:在|着|到)(?:一块|一个|一只|一台)?" + _FIXTURE + r"|"
    r"(?<![a-z])(?:" + _HARNESS_PEER + _EQUIPMENT + r"(?:'s| is| are| remains?| stays?)? (?:still |already |currently )?"
    r"(?:biting|clipped|hooked|latched|plugged|wired|joined|connected|tethered|attached|strapped|coupled|mated|seated|halfway in|"
    r"partly in|half in|on (?:the |our |my |this )?(?:board|header|target|pads?|pcb|port|connector|pins?|rx|tx|[a-z]+[0-9]+))|"
    r"(?:power|supply|adapter|charger|battery) (?:is |still |currently )?(?:keeping|holding|driving|feeding) "
    r"(?:the |a |its )?[a-z0-9_+.-]+ (?:live|hot|high|on)|"
    r"(?:grounded|tied|strapped|clipped|bonded) to (?:the |my |a )?(?:chassis|case|rack|supply|power lead|power source))"
    r"(?![a-z])"
)
FIXED_PARTS = (
    _CHIP_CLASS + r"(?:我|还|已经|都|仍然|仍|尚|已|现在|也|刚){0,3}"
    r"(?:焊死|已贴|没摘|不拆|在座里|留在板上|装进|插好|贴好了?|上板了)|"
    + _CHIP_CLASS + r"(?:已经|已)(?:焊|贴|装|安装|打件|贴装)(?!前)|"
    + _CHIP_CLASS + r"(?:仍|还|都)在" + _NOT_STORED + r"|"
    r"(?:装好|焊死|焊牢|贴好|已经贴|装上|已有)(?:一[只个颗]|全套)?" + _CHIP_CLASS + r"|"
    r"(?:已经|刚|已|才)?(?:过完炉|过炉了|已过炉|刚过炉|已经过炉|回流过了|打完件|装完件)|"
    r"(?<![a-z])(?:(?:" + _PART_CLASS + r"|" + _PART + r"|passives?|caps?)"
    r"(?:'s| is| are| remains?| stays?)? (?:already |still )?(?:seated|fitted|in place|mounted|attached|installed|soldered|"
    r"on [a-z]+[0-9]+)|"
    r"(?:left|kept|leaving|keeping) (?:a |an |the |that )?(?:" + _PART_CLASS + r"|" + _PART + r"|cap) "
    r"(?:[a-z0-9@_.-]+ ){0,5}(?:in place|installed|on board|mounted|soldered))(?![a-z])"
)


# A negative has opposite effects on "installed" and "removed". Match
# uncompleted removal in either word order before removing absence clauses.
_PART_NAME = r"(?:" + _PART_CLASS + r"|" + _PART + r"|[a-z]{1,3}[0-9]{1,6})"
_LEAD_NAME = (r"(?:(?:(?:usb|data|power|ground|ribbon|external|test|bench|supply|meter|signal|serial|control|jumper|shield) ){0,2}(?:" + _EN_CORD +
              r"|power|supply|psu|adapte?r|charger|mains|cells?|batter(?:y|ies)|debugger|programmer|"
              r"fixture|jig|rack|ground clip|flex|battery pack|power supply|adapter box|probes?))")
_NEG_AUX = r"(?:nobody(?: has)?|no one(?: has)?|(?:have|has|had|did|do|is|are|was|were|can|could|will) (?:not|never)|haven't|hasn't|didn't|don't|isn't|aren't|can't|never|not yet|without)"
_CN_UNDONE = (r"(?:还|尚|仍|依旧|并|一直|都|全部|也|我|可|却|到现在|剩){0,3}(?:连?一[根条端头只支个颗枚片点](?:都|也)?)?"
              r"(?:从没|从未|没(?:有)?|未|不曾|无法|忘了?|不能|并非都|不是都)(?:完全|全部|全都|都|彻底|来得及)?")
_CN_HINT = r"[^,;.!?。！？、]{0,10}"


def _pending(noun, action):
    """Negative quantifiers, passive state and agent-first negation share the same bound noun."""
    verb = "(?:" + action + ")"
    det = r"(?:all |any |both |either |the |a |an |our |my |this |that |new |old |last ){0,3}"
    return (r"(?<![a-z0-9_])(?:(?:none of|neither of|not all(?: of)?|all but (?:one|two) of|only one of|no|not a single) " + det + noun +
            r" (?:(?:has|have|is|are|been|was|were|already|fully|yet|completely) ){0,5}" + verb + r"|" +
            noun + r" (?:still )?(?:(?:(?:(?:is|has|have|are) )?yet to (?:be )?)|(?:" + _NEG_AUX +
            r" (?:been |fully |completely |yet ){0,3}))" + verb + r"|" +
            _NEG_AUX + r" (?:yet |fully |completely |even ){0,2}" + verb + " " + det + noun + r"|" +
            noun + r" (?:that |which )?(?:i|we|you|they) " + _NEG_AUX + " " + verb + r")(?![a-z])")


_CN_DEVICE = r"(?:" + _CHIP_CLASS + r"|" + _PART_ID + r"|" + _COMPONENT + r")"
_CN_POWER = (r"(?:" + _CN_CORD + r"|" + _CN_LEAD + r"|供电|电池扣|线|线尾|地夹|线夹|"
             r"充电座|电源插头|测试架|外接盒|后备盒|治具|外接设备)")
_DISCONNECT = r"(?:断开|断掉|断|拔|关掉|关闭|关|切断|取走|取下|取出|拿掉|断电|摘下|移除|拆掉|拆下|拆|松开|解开|卸下|分离)"
_REMOVE = r"(?:拆(?:除|掉|焊|下)?|取下|取出|卸下|卸掉|去掉|移除|焊下|拔下)"
NOT_ISOLATED += (
    r"|(?:并非|不是|并不是)(?:没(?:有)?|未|不)(?:上电|供电|通电|带电|接电)|"
    + _CN_POWER + r" *" + _CN_UNDONE + _DISCONNECT + r"|"
    + _CN_UNDONE + r"(?:把|将)" + _CN_HINT + _CN_POWER + r" *" + _DISCONNECT + r"|"
    r"(?:电源|充电器|适配器|电池|供电端|电源模块)(?:也|依旧|还是|仍然|仍|还|一直|正在|持续){0,3}"
    r"(?:有输出|输出着|在输出|输出电流|输出电压|送电)|"
    + _pending(_LEAD_NAME, r"unplug(?:ged|ging)?|disconnect(?:ed|ing)?|detach(?:ed|ing)?|remove[d]?|taken (?:out|off)|switched off|turned off|shut off")
    + r"|(?<![a-z])(?:" + _NEG_AUX + r" (?:fully |yet )?(?:unplugged|disconnected|detached|unplug|disconnect) "
    r"(?:it|this|them|the (?:board|unit|device|pcb)) from (?:the |my |a |our )?" + _LEAD_NAME + r"|"
    + _NEG_AUX + r" (?:yet |fully )?(?:turn(?:ed|ing)?|switch(?:ed|ing)?|shut(?:ting)?) "
    r"(?:(?:the|our|my|a|that|this) )?" + _LEAD_NAME + r" off|"
    r"(?:there's |there is )?still power (?:on|at|in|to|from)|not (?:an? )?(?:unpowered|de-energi[sz]ed))(?![a-z])"
)
LEFT_INSTALLED = (
    r"(?:并非|不是|并不是)(?:没(?:有)?|未|不)(?:装|贴|焊|安装|组装|贴装|装配)|"
    + _CN_DEVICE + r" *" + _CN_UNDONE + _REMOVE + r"|"
    + _CN_UNDONE + r"(?:把|将)" + _CN_HINT + _CN_DEVICE + r" *(?:都|全部)?" + _REMOVE + r"|"
    + _CN_UNDONE + _REMOVE + r"(?:来|去|掉|下)? *" + _DETAIL + _CN_DEVICE + r"|"
    + _pending(_PART_NAME, r"remov(?:e|ed|ing)|desolder(?:ed|ing)?|detach(?:ed|ing)?|taken (?:out|off)|come off|unmount(?:ed|ing)?")
    + r"|(?<![a-z])not (?:an? )?(?:bare|unpopulated|unassembled|unstuffed) (?:board|pcb)(?![a-z])"
)


# Exclude only the local assertion of absence. A disconnected lead says
# nothing about the next lead, a populated board or a residual charge.
_CN_BOARD = r"(?:(?:主|控制|驱动|测试|接口|编码|目标|转接|电路|开发|通道|显示|样|触控)?板子?|设备|主机|负载|模块|pcb)"
_NOT_FITTED = r"(?:mounted|soldered|installed|attached|fitted|populated|placed|seated)"
_NEGATED = r"(?:(?:not|never|haven't|hasn't|didn't|isn't|aren't|wasn't|weren't|without) (?:yet |ever |been |even ){0,3})"


def _absent(noun, predicate):
    """Scope no/neither to a short list of subjects and its affirmative predicate."""
    item = r"(?:(?:live|external|attached|active|other|the) ){0,2}" + noun
    return (r"(?<![a-z0-9.])(?:zero|0|no|neither|without(?: any)?) " + item +
            r"(?:(?:, |,? (?:or|nor) )" + item + r"){0,3} "
            r"(?:(?:has|have|is|are|been|ever|yet|still|currently) ){0,4}(?:" + predicate + r")(?![a-z])")


# Lists must be checked before a shorter mask consumes just the first noun.
_OTHER = r"(?:boards?|pcbs?|circuits?|devices?|equipment|peripherals?)"
NOT_MOUNTED = (_absent(r"(?:" + _PART_NAME + "|" + _OTHER + ")",
                       _NOT_FITTED + r"|connected|in place|present|left|remain(?:s|ed)?") + "|" + NOT_MOUNTED)
NOT_MOUNTED += (
    r"|(?<![a-z])(?:no|without(?: any)?) " + _LEAD_NAME + r" or " + _NOT_FITTED + r" " + _PART_NAME + r"(?![a-z])|"
    r"(?<![a-z])(?:(?:i|we)(?:'ve| have)? (?:removed|desoldered) (?:all |every |the )?|"
    r"(?:no|without(?: any)?|free of|not a single) (?:already |partly )?)" + _NOT_FITTED +
    r" (?:[a-z-]+ )?(?:devices?|hardware|" + _PART_NAME + r")(?![a-z])|"
    r"(?<![a-z])" + _NEGATED + _NOT_FITTED +
    r" (?:(?:a|an|the|any|either|even|one|both|single|new|first|of|these|my) ){0,4}" + _PART_NAME + r"(?![a-z])|"
    r"(?:没有|没|未|不曾|从未)(?:焊接?|贴装?|安装|装配?|组装)(?:好|上|过|了)?"
    r"的?(?:任何|一个|一颗|这颗|那颗)?" + _CN_DEVICE + r"|"
    + _CHIP_CLASS + r"(?=焊盘|封装|符号|轮廓|定位线|编号)|"
    r"(?:图中|图纸上|图上|图里|原理图中|布局图中)(?:的)?" + _CN_DEVICE + r"(?=还在|仍在)|"
    r"(?<![a-z])on (?:the |this |my )?(?:pcb|board) (?:outline|drawing|layout|diagram)(?![a-z])|"
    r"(?<![a-z])(?:footprints?|symbols?|pads?|traces?) (?:are |is )?(?:still |already )?on (?:the |this |my )?(?:board|pcb)(?![a-z])|"
    r"(?:焊好|贴好|装好|贴上|装上|焊上)的" + _CHIP_CLASS +
    r"(?:已经|都已|已|全部|都|均|已全部){0,2}(?:拆除|拆下|取下|移除|去除|卸下)了?(?=$|[。.,;!?])|"
    r"(?:没有|没|未|不曾|从未)(?:把|将)" + _DETAIL + _CN_DEVICE + r"(?:安装|贴装?|装配?|焊接?)(?:好|到|上|在|过)|"
    r"(?<![a-z])(?:no|no other|not a single|isn't a single|none of (?:the|my)|without any) "
    r"(?:live |external )?" + _PART_NAME + r"(?![a-z0-9])"
)

# "On" can locate a net on a drawing or name the state of a real supply.
# The same ambiguity arises with the locative 上 before an electrical noun.
# A coordinated predicate shares its negation only across explicit or/nor.
# Remove a residual-charge term only with a positive discharge predicate.
_SUPPLIED = r"(?:powered(?! (?:off|down))|live|energi[sz]ed)"
_PREDICATE = r"(?:connected|plugged in|" + _NOT_FITTED + r")"
_NOT_SUPPLIED = r"(?:(?:" + _PREDICATE + r", ){0,2}" + _PREDICATE + r",? (?:or|nor) )?" + _SUPPLIED
CLEARED = (_absent(r"(?:" + _LEAD_NAME + "|" + _OTHER + "|" + _PART + ")",
                   r"attached|connected|plugged in|supplying|energi[sz]ing|feeding|powering|" + _NOT_SUPPLIED)
           + "|" + CLEARED)
CLEARED += (
    r"|(?<![a-z])(?:nothing (?:is |was |has been )?|neither |not |isn't |aren't )"
    + _NOT_SUPPLIED + r"(?![a-z])|"
    r"(?<![a-z])(?:no|without(?: any)?) " + _SUPPLIED + r" (?:external )?" + _OTHER + r"(?![a-z])|"
    r"(?:接头|接口|端子|端口|连接器|接插件|插座|排针|排母|针座|丝印|焊盘|板子?)上"
    r"(?=电源|电池|电平|电压|电流|电阻|电容|电感|电路)|"
    r"(?<![a-z])(?:power|supply|battery|voltage) (?:rail|line|net|pin|trace|label|input) on"
    r"(?= (?:the|a|an|our|my|that|this|each|both|either|[a-z]+[0-9]+)(?![a-z]))|"
    r"(?<![a-z])(?:board|pcb|device|unit|supply|power) on (?:the |this |that |my |a )?"
    r"(?:drawing|schematic|diagram|layout|print|sheet|silkscreen|netlist)(?![a-z])|"
    r"(?:板上|装上|贴上|焊上|带着|带|还有|仍有)(?=电阻|电容|电感|电位器|电平转换器)|"
    r"(?:图纸|原理图|电路图|图)(?:上|里|中)(?:电池|电源|充电器|usb)(?:接在|连在|接到)(?=哪|什么|第|那个)|"
    r"(?:图纸|草图|图中|原理图|电路图|图|表格|清单|表)上(?=电源|电池|电压|电阻|电容|电路)|"
    r"(?:图纸|草图|原理图|电路图|图上)(?:上|中|显示|标注|画着)?(?:的)?(?:电源|电池|usb)连接(?:到|至)|"
    r"(?<![a-z])(?:pin|pad|trace|net|symbol) (?:is )?(?:connected|wired|linked) to (?:the |a )?"
    r"(?:usb|battery|supply|power) (?=net|rail|node|trace|label|symbol)|"
    r"(?:残余|剩余|残留|残存|储存)?(?:电压|残压|电荷|余电|储能)(?:均|也|都|早|现)?(?:已经|已|全|完全|彻底){0,2}"
    r"(?:放尽|放光|放空|放完|泄完|泄放完|耗尽|清零|归零|消散|消失|释放完|为零)|"
    r"(?<![a-z])(?:stored |remaining |residual |leftover |trapped )?(?:voltage|charge|energy) "
    r"(?:(?:is|was|has|been|now|all|already|fully|entirely|completely) ){0,5}"
    r"(?:gone|zero|absent|discharged|dissipated|bled off|released|removed|drained|cleared|dropped to zero|fallen to zero)(?![a-z])|"
    r"(?<![a-z])" + _NEGATED + r"(?:turned|switched) (?:the |its )?(?:power|supply|board) on(?![a-z])|"
    r"(?:电池|电源线|外接线|跳线|线束|插头|转接盒|调试器|下载器|测试盒|充电器|夹具|治具)(?:还|仍|都|依然)?在"
    r"(?:原)?(?:包装|防静电袋|袋子?|料盘|收纳盒|抽屉|仓库|工作台|工位|桌)(?:里|上|内|中)?(?=$|[。,.?!;])|"
    r"(?:外接|外部|备用|外置)?(?:电源线?|电池|充电器|插头)(?:都|也|均)?(?:已|已经|早已)(?:彻底|完全|全部)?"
    r"(?:移除|拆下|断开|拔掉|取下|关掉|拔出|切断)|"
    r"(?:并非|不是|不再是)(?:带电|通电)的|"
    r"(?:未|没|没有|不曾|从未|别|不要|不再|不)(?:在|继续|正在|一直|再|用" + _CN_LEAD + r")?"
    r"(?:给|向)(?:这块|那块|这台)?(?:" + _CN_BOARD + r"|电路)(?:上电|供电|通电|送电)|"
    r"(?:未|没|没有|不曾|从未|别|不要|不再|不)(?:由|靠|用|通过)(?:外置|外接|备用|外部)?"
    + _CN_LEAD + r"(?:在|给板子?)?(?:供电|供能|送电|充电)"
)
UNLINKED += (
    r"|(?:没有|并未|没|未|从未|不再)(?:把|将)(?:这块|那块|这台|我的)?" + _CN_BOARD +
    r"(?:接到|接上|连到|接入|插入|连接到|连在|接在|插在)(?:一台|这个|外部|外接)?" + _CN_POWER + r"|"
    r"(?:无|没有|没|未|从未)(?:把|将|任何|一[根条个])?(?:外部|外接|板上的?)?" + _CN_POWER +
    r"(?:插|接|连|挂|连接|夹)(?:在|入|过|上|着|到)|"
    r"(?:没|没有|未|从没|从未|尚未)(?:连接|接|插|挂|夹)(?:入|上|过|到|在|着)?(?:外部|外接|任何)? *" + _CN_POWER + r"|"
    r"(?<![a-z])" + _NEGATED + r"(?:connect(?:ed)?|attach(?:ed)?|plug(?:ged)?(?: in)?|hook(?:ed)?(?: up)?) "
    r"(?:the |this |an? |any |my )?" + _LEAD_NAME + r"(?![a-z])|"
    r"(?<![a-z])(?:no|without(?: any)?|zero|not a single) (?:active |live |attached )?" + _LEAD_NAME + r"(?![a-z])|"
    r"(?<![a-z])(?:no|without(?: any)?) (?:fitted |installed |mounted )?(?:components?|devices?|parts?) (?:fitted |installed |mounted )?"
    r"or (?:external )?(?:leads?|wires?|cables?|connections?) (?:attached|connected|installed|plugged in)(?![a-z])"
)

# A wiring specification is not an attachment to the target. Remove only
# the wiring modifier, preserving "jig ... is still attached" as one phrase.
UNLINKED = (
    r" wired (?:to(?: match| follow| conform to)?|for|per|according to|using|following) "
    r"(?:(?:the|an?|my|our|old|older|earlier|previous|prior|original|new|newer|latest|current|revised|rev[.]?|revision|version|[a-z][0-9]*) ){0,5}"
    r"(?:signal order|wire order|pin[ -]?out|pin (?:map|assignment|order|sequence|layout)|"
    r"wiring (?:diagram|chart|plan)|signal mapping|schematic|interface definition)(?: +|(?=$|[.,;?!]))|"
    + UNLINKED
)

# A planned meter-lead placement can look like an attached external lead.
# Require a measurement action or the paired colour in the next question.
# Leave the rest of the question, particularly power and cabling, untouched.
def _meter_pair(colour, other, cn_colour, cn_other):
    return (
        r"(?<![a-z])(?:hold|holding|keeping|keep|leave|leaving) (?:the |my )?" + colour +
        r" (?:meter |test )?lead in place(?=[.,;] (?:where|which|how|what) [a-z ]{0,28}" + other + r"(?![a-z]))|"
        r"(?<![一-鿿])(?:我|用|把|将|先|万用表的?){0,2}" + cn_colour +
        r"色?线(?:先)?夹(?:着|在|住)(?:参考点|基准点|公共点|地焊盘)"
        r"(?=(?:之?后)?[,;。]? *" + cn_other + r"色?(?:的|线|笔|表笔)?(?:接下来|下一步|再|要|该|应|往)?"
        r"(?:放|搭|移|接哪|落|碰|点哪|量|夹哪))"
    )


UNLINKED += (
    r"|(?<![a-z])(?:can|should|may|could|do) (?:i|we) (?:hold|keep|leave) "
    r"(?:one|the|a|my) (?:test|meter|multimeter|dmm) lead in place"
    r"(?=$|[?.]| for (?:these|those|both|the|two|this) )|"
    + _meter_pair("red", "black", "红", "黑") + "|" + _meter_pair("black", "red", "黑", "红")
)

# A local placement relationship is enough, even if a different part is
# missing, a socket is empty or a cable has already been taken off.
_CN_LOCATION = r"(?:卡上|板子?(?:上|面|背面?|边|端|底|角)|正面|反面|背面|座里|座上|罩下)"
_CN_UNIT = r"(?:[一二三四五六七八九十两几数0-9]+[排个只颗组枚片套对块]?)?"
_CN_TYPE = (r"(?:小|总线|数字|模拟|贴片|直插|芯片|功率|驱动|时钟|基准|温度|霍尔|射频|控制|防护|"
            r"保护|电平|采样|电机|指示|上拉|下拉|限流|电解|陶瓷|滤波|整流|光电|零欧|表贴)")
_LINK_PART = r"(?:(?:0|零) *(?:欧姆?|ω|ohms?|r)(?: *的? *(?:跳线|电阻|跨接件|短接片))?|短接帽|焊桥|跨接片|焊锡桥|跳线电阻)"
_CN_MATERIAL = (_CN_UNIT + r" *" + _CN_TYPE + r"{0,2}(?:" + _CHIP_CLASS + r"|" +
                _PART_ID + r"|" + _LINK_PART + r"|控制器)")
_EN_ITEM = r"(?:" + _PART_CLASS + r"|" + _PART + r")"
_EN_STOCK = r" (?:in|on|at) (?:the |a |my |this )?(?:drawing|schematic|design|diagram|layout|tray|bag|reel|bin|desk|table|box|packaging)"
FIXED_PARTS += (
    r"|" + _CN_DEVICE + r" *(?:仍然|依旧|还|仍|都)在(?:原位|板上|位子上|座上)|"
    + _CN_DEVICE + r"(?:本体|本身|这边|那边|的?脚|的?引脚)? *(?:其实|却|都|全|均|刚|全部|已|已经|还|仍|依旧|仍然|也){0,3}"
    r"(?:整齐地|牢牢地|好好地)?(?:焊接?|贴装?|插装|装配?|安装|固定|留)(?:完|齐|妥|好|上|住|到位|着|在|到|入|进|牢)|"
    + _CN_LOCATION + r"(?:还|仍|也|却|已|仍然|依然|现在){0,2}(?:有|留有|留着|装着|插着|贴着|装有|焊有|焊着|装了|焊了)(?:那只|这颗|那颗|那个)?"
    + _CN_MATERIAL + r"|"
    r"(?:板子?|卡)(?:上|面)?(?:还|仍|已|刚|仍然|已经)(?:留着|留有|装有|焊有|装着|装了)(?:那只|这颗|那颗|那个|这只)?" + _CN_MATERIAL + r"|"
    r"(?:留在|装在|焊在|贴在)" + _CN_LOCATION + r"的(?:是|还有)" + _CN_MATERIAL + r"|"
    r"(?<!没)(?<!未)(?<!没有)(?<!不)(?:贴装?|安装|装配?|焊接?)(?:齐|好|完|妥|上|牢)(?:了|的)?(?:全套|所有|全部|部分)?"
    + _CN_MATERIAL + r"|"
    + _CN_LOCATION + r"(?:的|那|这)?(?:[一二两三几]?[排个只颗组枚片])?" + _CN_MATERIAL +
    r"(?:还|仍|依旧|仍然|一直)?(?:没动过|未动过|没拆|是原装的|在原位)|"
    r"除了?" + _CN_MATERIAL + r"(?:以|之)?外(?:没(?:有)?|无)(?:别的|其他|其它)(?:器件|元件|零件|元器件)|"
    # Substituting two step IDs does not establish a physical installation.
    r"(?<![a-z])(?:(?![pw][0-9]+ in place of [pw] *[0-9]+(?![a-z0-9]|[.][0-9]))"
    + _PART_NAME + r" (?:is |are )?(?:still |already )?(?:in place|in its socket|soldered down)|"
    r"(?:not all|not every) (?:of )?(?:the )?" + _EN_ITEM + r" (?:have |has )?come off)(?![a-z])|"
    r"(?<![a-z])" + _EN_ITEM + r" (?:bod(?:y|ies) |themselves |itself |(?:beside|near|next to) it |"
    r"(?:is |are )?(?:in|on) (?:their |its |the )?(?:proper |original |final )?(?:sockets?|positions?|pads?|board), |"
    r"with (?:built-in |integrated )?[a-z-]+ )?(?:"
    + _STATE + r"(?:fitted|soldered|installed|mounted|placed and reflowed|seated in|fixed (?:to|in place)|present|on the underside)|"
    r"(?:remain(?:s|ed)?|stay(?:s|ed)?)(?=$|[.,;:?!]| (?:underneath|under|below|above|beside|behind|next to|in (?:a |one |each |the |its )?(?:corner|socket)|"
    r"on (?:the |its |this )?(?:back|front|reverse|top|bottom|card|board|pcb|underside|edge)|"
    r"fixed|fitted|mounted|seated|installed|soldered)))(?![a-z])(?!" + _EN_STOCK + r")|"
    r"(?<![a-z])(?:card|board|pcb|it) (?:still |already |now )?(?:has|carries|(?:is|was|has been) (?:fitted|populated) with) "
    r"(?:(?:a|an|one|two|three|four|several|some|all|its|the|our|[0-9]+|small|new|original|soldered|fitted) ){0,3}" + _EN_ITEM +
    r"(?![a-z]| (?:footprints?|pads?|symbols?|outlines?|labels?|positions?|locations?|holes?|shapes?|pins?|nets?))"
)

# Require a physical end, fixture or a supply verb. A signal called POWER,
# an adapter in a drawing or a low nominal voltage alone is not a condition.
_CONTACT = r"(?:弹针|顶针|测试针|探针|触点|地夹|鳄鱼夹|夹具|治具|测试架)"
_FEED = r"(?:供着?电|输电|送电|充电|加电|提供电源)"
_EN_POWERED = r"(?:boards?|pcbs?|targets?|circuits?|devices?|modules?|cards?|units?|loads?|harness|power|voltage|current)"
_EN_SUPPLIER = r"(?:rack|meter|tester|supply|power bank|supply box|battery|adapter|charger|cable|switch|controller|hub)"
_EN_DELIVER = r"(?:feed|deliver|provide|supply|power|energi[sz]e|run)"
_EN_FLOW = r"(?:feeds?|delivers?|provides?|supplies|powers?|energi[sz]es?)"
_EN_OBJECT = r" (?:(?:the|this|that|our|my|it|a|an|external|connected|other|target|main|test|dc) ){0,3}" + _EN_POWERED
_POS_VOLTS = r"[+−负-]?(?:[1-9][0-9]*(?:[.][0-9]+)?|0*[.]0*[1-9][0-9]*) *(?:mv|v(?:olts?)?|毫伏|伏特?)(?![a-z])"
NOT_ISOLATED += (
    r"|(?<![a-z])(?:(?:none of|neither(?: of)?|not all(?: of)?|not a single|no) "
    r"(?:the |these |our |my )?(?:" + _EN_POWERED + r"|chips?|capacitors?|caps?|batter(?:y|ies)|cells?)|nothing(?: here)?) "
    r"(?:(?:has|have|been|is|are|still|fully|entirely|completely|yet) ){0,5}"
    r"(?:powered (?:down|off)|de-energi[sz]ed|switched off|turned off|shut down|discharged|drained)(?![a-z])|"
    + _CN_CORD + r"(?:只|仅)(?:(?:有|把|将)?(?:一|主机|电脑|仪器|设备|板)(?:端|头)(?:已|被)?(?:拔|拆|取|脱开|断开)|"
    r"(?:拔|拆|取|脱开|断开)(?:掉|下|开)?了?一(?:端|头))|"
    + _CN_UNDONE + r"(?:拆下|取下|拔下|移除|拿掉|断开)(?:全部|任何|一根|那根|所有)?"
    r"(?:外部|外接|板上的?)?" + _CN_POWER + r"|"
    r"(?:并非|不是|没有说|没说)(?:已经|已|完全|确实)?(?:断电|断开电源|拔掉电源|放完电)|"
    r"(?<![a-z])(?:not true|not the case) that (?:the |my |this )?(?:board|battery|supply|cable) "
    r"(?:is|was|has been) (?:disconnected|removed|unplugged|off)(?![a-z])|"
    r"(?:还|尚|也)?(?:没有|没|未|无法|不能)确认(?:过)?(?:电容(?:组)?|余电|电源|板子?)?(?:是否|有没有|已)?"
    r"(?:放完电|放尽|断电|断开|拔掉|放空)|"
    r"(?<![a-z])(?:not sure|cannot confirm|don't know|do not know|haven't checked) (?:if|whether) "
    r"(?:the |this |my )?(?:battery|cables?|board|capacitors?|pcb) (?:is |are |has |have )?"
    r"(?:been |fully |all ){0,3}(?:discharged|unplugged|removed|disconnected|off)(?![a-z])|"
    r"(?<![a-z])" + _EN_CORD + r" (?:aren't|are not|are never|were not|weren't) "
    r"(?:all|both|fully|completely) (?:off|out|free|unplugged|detached|disconnected|removed)(?![a-z])"
)
ENERGIZED_PATH += (
    r"|(?:电容(?:器|组)?|电池|板子?|储能模块)(?:上|中|里|两端)?(?:还|仍|依然|只)?"
    r"(?:有|剩下|带有|存有)(?:少量|一点|一些|微弱|残存|残余|剩余|残留)(?:电压|电荷|余电|电量|电能|残压)|"
    r"(?:电容(?:器|组)?|电池|储能模块)(?:目前|还|仍|正|一直)?(?:在|正在|仍在)放电|"
    r"(?<![a-z])(?:supply|battery|source|charger|adapter) (?:is |was )?(?:still |currently )?"
    r"(?:delivering|supplying|providing|pushing|feeding) (?:current|power|voltage)(?![a-z])|"
    r"(?:给|向) *(?:这块|那块|目标|这台)?" + _CN_BOARD + r" *(?:继续|仍在|在|不断|持续)?" + _FEED + r"|"
    + _CN_BOARD + r"(?:依旧|依然|仍然|还在|仍在|还|仍|正|正在|一直|也)?(?:从|经|通过|靠|借)"
    r"[^,.?!;。！？、没未不]{1,14}(?:取电|得电|的电(?![一-鿿]))|"
    + _CN_BOARD + r"(?:仍然|依旧|依然|还在|仍在|正在|正|继续)由(?:外部|外接|另一台)?"
    r"(?:" + _CN_LEAD + r"|" + _CN_HOST + r")" + _FEED + r"|"
    r"(?:开机|通着电|有电|接通)(?:供电|送电)|"
    r"(?:线束|触点|电缆|引线|外接线|接头|端子|插头|排线)(?:上|两端|一头|那头)?(?:还|仍|依然)?"
    r"(?:有电(?:压|流)?(?![一-鿿])|带着电)|"
    r"(?:板子?上|万用表|电压表|电容(?:器|组)?(?:上|两端)?|供电端|电源轨|端子上)(?:还|仍然|仍|竟然|依旧|尚)?"
    r"(?:有|能测到|测得|读到|显示|残留|带着|量到|保持) *" + _POS_VOLTS + r"|"
    r"(?<![a-z])(?:" + _EN_SUPPLIER + r" (?:also |still |currently )?" + _EN_FLOW + _EN_OBJECT + r"|"
    r"(?:still|currently|actively) (?:" + _EN_FLOW + r"|powering|energi[sz]ing|feeding)" + _EN_OBJECT + r"|"
    r"(?:continues? to|is continuing to) " + _EN_DELIVER + _EN_OBJECT + r"|"
    r"(?:still|currently|actively|and|is|are) (?:supplying|feeding|delivering|providing) (?:power|voltage|current)|"
    r"(?:board|unit|device|pcb|card) (?:still |currently )?(?:has|receives|gets|draws) power"
    r"(?! (?:pads?|rails?|inputs?|lines?|nets?|pins?|labels?|connectors?|headers?|traces?))|"
    r"(?:residual|remaining|leftover|stored) (?:voltage of )?" + _POS_VOLTS + r"|"
    r"(?:multimeter|meter|dmm|tester) (?:is |still )?(?:reading|showing|indicating|displaying) " + _POS_VOLTS + r"|"
    r"(?<![0-9.])" + _POS_VOLTS + r" (?:still )?(?:remain(?:s|ing)?|left (?:across|in|on))|"
    r"(?:board|rail|terminal|pad|capacitor|cap|output) (?:still |currently )?(?:has|shows|reads|is at) " + _POS_VOLTS +
    r")(?![a-z])"
)
ATTACHED_EQUIPMENT += (
    r"|(?:板子?|板卡)(?:但|却)?(?:还|仍|已经|压紧)?(?:压|夹|锁|扣)在(?:针床|床针|测试架|工装|夹具|治具)|"
    + _CONTACT + r"(?:还在|仍在|一直|正在|还|仍)(?:接触着?|碰着|抵着|顶着|压着|贴着)(?:板|焊盘|端子|样品)|"
    + _CN_LOCATION + r"(?:仍|还|一直|正)?(?:压着|顶着|夹着|接着|连着)(?:测试|外部|外接|一排|一只)?"
    + _CONTACT + r"|"
    + _CN_POWER + r"(?:的?(?:其中)?一头|的一端|另一端|两头|两端)?(?:已经|已|仍|还|都|也|依然|正){0,3}"
    r"(?:连接在|连接着|插上了|接上了|连上了|插好了|装在|扣在|接入的是|(?:还|仍|依旧)留?在(?:板上|板子上|接头上|插座上|端子上|夹具上))|"
    + _CN_BOARD + r"(?:至今|还|依旧|仍然|仍)?(?:跟|与|同|和)(?:外接|外部)?" + _CN_POWER +
    r"(?:仍然|仍|还|直接|紧密)?(?:相连|连接着|相接)|"
    + _CN_CORD + r"(?:在|从)(?:板边|板上|端子|仪器|接口|插头|插座|另一端)上?(?:仍|还|一直)?(?:连接着|插着|挂着|接着)|"
    r"(?:仍|还|却|正|仍然|继续)(?:在|保持)?(?:连着|接着|连通|连接着?|相连|接通|插着|挂着)"
    r"(?:开机的|供电的|通电的|外部|另[一台个]|外接)(?:[一-鿿]{0,4}(?:盒|仪|箱|板|器|机|线)|" + _FIXTURE + r")|"
    r"(?:带子|排线|线缆|线束|电缆|[一两三几]条线|[一两三几]根线)(?:另一头|那头|另一端|那端)?"
    r"(?:还|仍|依然|继续|依旧)?(?:接到|连到|连接着?|接入|接上|插在|插进)(?:工控机|终端|机架|" + _CN_HOST + r")|"
    r"(?<![a-z])(?:(?:clamped|seated|locked|docked|latched) (?:in|into|onto) (?:the |a |this )?(?:fixture|jig|tester|test rack)|"
    + _EN_CORD + r" (?:has been |was |is |still )?left (?:connected|attached|plugged in|on the board|in place)|"
    r"(?:is |remains? )?(?:still |currently )?attached via (?:a |the |an )?(?:short |external |long )?" + _EN_CORD + r"|"
    r"(?:board|pcb|card) (?:is |remains? )?(?:still )?(?:inside|in) (?:a |the )?(?:live|connected|active) (?:socket|fixture|jig)|"
    r"(?:one|wire|cable|lead) (?:is |remains? )?still attached to (?:a |the |my )?(?:meter|scope|device|unit|jig|board)|"
    r"(?:live|active|energi[sz]ed) (?:external |rack |power |supply |network )?"
    r"(?:loom|harness|wires?|clips?|rack|cables?|leads?|connectors?|terminals?|fixture|tester)|"
    r"(?:still|currently|actively) (?:connect|join|link|bond|bridge|tether|tie|couple|ground)s? "
    r"(?:to |with )?(?:(?:the|this|our|my|nearby|other|external|target|test|touch|main|readout) ){0,3}"
    r"(?:it|board|pcb|card|panel|terminal|box|rack|tester|computer|unit|controller|device|module)|"
    r"(?:connector|contact|fixture|jig|plug|clip|harness|cable|flex|probe)s? "
    r"(?:is |are |remain |remains |still )(?:still |physically )?(?:engaged with|docked|making contact|seated in|"
    r"touch(?:es|ing)? (?:the |this |my )?(?:board|pcb|pad|terminal|contacts?)))(?![a-z])"
)

# Removal with an explicit exception leaves a device or cable in place.
# Scope the noun and the action, never erase the rest of a sentence.
def _exception(cn, action, en):
    return (
        r"(?:不是|并非|并不是)(?:都|所有|全部|每一[根条件颗]?)(?:的)?(?:外部|外接)?" + cn +
        r"(?:都|均|也|已经|已){0,2}" + action + r"|"
        + cn + r"除了?(?:剩下的|最后的?)?一[根条个颗片只件枚](?:外|以外)?(?:都|全|均|已){1,2}" + action + r"|"
        r"除了?(?:留着的|留下的|最后)?(?:一[根条个颗片只件枚])?(?:外部|外接|板上的?)?" + cn +
        r"(?:之外|以外|外)?[, ]?(?:其余|其他|剩下的)?(?:外接线|线缆|元件|零件)?(?:都|均|全|已|已经){1,3}" + action + r"|"
        + cn + r"(?:都|均|全|已经)?(?:拆掉?|拆下|拔掉?|移除|取下)了?[, ]?除了?(?:剩下|留下|留着|还在)的?"
        r"(?:最后)?一[根条个颗片只件枚](?:线|元件|零件|芯片)?|"
        r"(?<![a-z])(?:removed|detached|disconnected|taken off|unplugged|desoldered) "
        r"(?:everything |(?:all|every|the) (?:external |other |fitted |mounted |installed )?(?:leads?|cables?|parts?|components?|wires?) )?"
        r"(?:except|apart from) (?:an? |the |one |that |this )?" + en + r"(?![a-z])"
    )


NOT_ISOLATED += "|" + _exception(_CN_POWER, _DISCONNECT, _LEAD_NAME)
LEFT_INSTALLED += "|" + _exception(_CN_DEVICE, _REMOVE, _PART_NAME)
NOT_MOUNTED += (
    r"|(?<![a-z])(?:no|without any) (?:(?:0|zero)[ -]?(?:r|ω|ohm) )?(?:links?|jumpers?|solder bridges?) "
    r"(?:(?:have|has|are|is|been|ever) ){0,4}(?:fitted|installed|soldered|added|mounted)"
    r"(?=$|[.,;!?])(?!(?:[.,;!?] *)?(?:except|apart from|other than)\b)")
_HOST_CONNECTION = (r"(?:整机|整套设备|宿主机|工控机|上位机|主机|主控制板|主控|开发板|主控板|"
                    r"电源模块|背板|扩展坞|底板|底座|主板|机架|仪器|另一块板|外部电路|有源负载|"
                    r"(?:数据|信号|电压|电流)?采集(?:器|卡|板|仪|设备|系统)|记录仪|逻辑分析仪|示波器|信号源|负载仪|daq)")
_EN_INSTRUMENT = (r"(?:daq|(?:data |signal )?(?:logger|acquisition (?:unit|system|card|board|device))|"
                  r"scope|oscilloscope|logic analy[sz]er|signal generator|power (?:supply|source)|supply|"
                  r"charger|battery|psu|external load|powered hub|host|tester|controller|backplane)")
NOT_ISOLATED += (
    # A controller that has not been removed can be a fitted component. A
    # stated connection to a controller is a separate equipment condition.
    r"|" + _pending(_EN_INSTRUMENT, r"unplug(?:ged|ging)?|disconnect(?:ed|ing)?|detach(?:ed|ing)?|isolat(?:e|ed|ing)") +
    r"|" + _pending(r"(?!controller\b)" + _EN_INSTRUMENT, r"remov(?:e|ed|ing)") +
    r"|" + _HOST_CONNECTION + r" *" + _CN_UNDONE + _DISCONNECT +
    r"|" + _CN_UNDONE + r"(?:(?:先|完全|彻底)?(?:把|将)?" + _HOST_CONNECTION + _DISCONNECT +
    r"|(?:先|完全|彻底)?" + _DISCONNECT + r"(?:掉|下|开)?(?:外部|外接|所有|全部)?" + _HOST_CONNECTION + r")|"
    r"(?:板子?|整机|整套(?:设备|系统)?|电源|电路|设备|仪器|供电端|输入端|外部设备|测试系统)"
    r"(?:还|尚|仍然|仍|并)?(?:未|没|没有|未能|无法|不能)(?:做到|做过|完全|全都|彻底|电气|物理|可靠|安全){0,3}隔离|"
    r"(?<![a-z])(?:pcb|board|circuit|fixture|setup|supply|assembly|equipment|system) "
    r"(?:(?:is|has|was|still) ){0,3}(?:not|isn't|hasn't|wasn't|never) "
    r"(?:(?:been|yet|fully|completely|electrically|physically|safely) ){0,4}isolated(?![a-z])")
ATTACHED_EQUIPMENT += (
    r"|(?<![a-z])(?<!not )(?<!n't )(?<!never )(?<!no )"
    r"(?:tied|wired|connected|coupled|hooked up|attached|tethered|plugged|linked|patched|clipped) "
    r"(?:directly |back )?(?:in|into|to|onto|through|via) "
    r"(?:(?:the|a|an|our|my|its|this|that|powered|live|energized|energised|active|external|test|lab|bench|usb|dc|ac) ){0,5}"
    + _EN_INSTRUMENT + r"(?![a-z])|"
    r"(?<![a-z])" + _EN_INSTRUMENT + r" (?:is |remains? |stays? )?(?:still )?(?:connected|attached|plugged in|hooked up|wired up|tethered)(?![a-z])|"
    + _HOST_CONNECTION + r"(?:依然|还|仍然|仍|一直)(?:在|与|和|同)?(?:这块|那块|目标)?(?:板子?|pcb|设备)?(?:连着|连在|连接着|连接到|相连|挂着|插着|接着)")
ATTACHED_EQUIPMENT += (
    r"|(?<![没未不插连搭安])(?<!没有)(?<!不再)(?<!未曾)(?<!从未)(?:挂|接|插|卡|连|安装|固定|插接|连接|搭接|装|插装)"
    r"(?:在|到|着|好|入|回|上了?) *(?:我[的们]?|那台|这台|那个|这个|原来[的]?|现有[的]?|配套[的]?)? *"
    + _HOST_CONNECTION + r"(?:上|里|内|中|的接口|那一端|时|后|测|跑|查|测试|再|了|(?=$|[\s,.!?;，。！？、；]))|"
    r"(?<![a-z])(?:in[- ]circuit (?:checks?|readings?|tests?|probing|measurements?)|"
    r"(?:(?:plugged|slotted|wired|mated|mounted|seated|installed|connected) (?:back )?(?:on|to|in|into) "
    r"(?:our |the |this |a |its |my )?(?:live |actual |main |powered |test |original ){0,2}"
    r"(?:host|backplane|system|baseboard|motherboard|chassis|controller|machine|appliance|assembly)))"
    r"(?![a-z])")
FIXED_PARTS += (
    r"|(?<![未没不])(?<!没有)(?:装|贴|焊|焊接|焊上|装上|安上|贴上|留|接入|加|补焊)"
    r"(?:好|完|着|上|入|了|有|过){0,2} *" + _CN_UNIT + r" *(?:小|一颗|贴片|直插|表贴)?" + _LINK_PART +
    r"|" + _LINK_PART + r"(?:都|也|还|仍|已经|已|刚){0,3}(?:装好|焊好|焊上|焊着|插上|焊在|在板上|安装到位)|"
    r"(?<![a-z])(?:(?:soldered|fitted|populated|installed|mounted|attached|bridged) (?:only |just )?"
    r"(?:the |one |an? |some )?(?:(?:zero|0)[ -]?(?:ohm|Ω|ω|r)(?: links?| resistors?| jumpers?)?|solder bridges?)|"
    r"(?:(?:zero|0)[ -]?(?:ohm|ω|r) )?(?:links?|jumpers?|shunts?|solder bridges?) "
    r"(?:are |is |were |was |already |still |now ){0,3}(?:fitted|bridged|mounted|soldered|installed|populated|in place))(?![a-z])")
LEFT_INSTALLED += r"|(?<![a-z])(?:pcb|board) (?:is )?(?:not (?:entirely |fully )?|no longer )bare(?![a-z])"

# Only for matching descriptions. Never remove these words from the question
# or suppress a risk because someone also reports operating a switch.
POWER_OFF_NOTE = (r"(?<![不未没别])(?:已(?:经)?|刚|都|确认)(?:彻底)?(?:断电|关闭(?:了)?电源|关机|切断(?:了)?电源)|"
                  r"(?:主电源|供电|电源|电源开关)(?:我|都)?(?:已经|已|刚)?(?:关了|关掉了?|关闭|切断了?|断开了?)|"
                  r"(?<![a-z])(?:switched (?:the )?(?:mains |main )?power off|(?:supply|mains|power) (?:is |was )?switched off)(?![a-z])")


# Interpret an abbreviated copula or auxiliary in the physical condition
# channel only. Never rewrite a quoted identifier, net, or training question.
# 's can mean "has" before a perfect participle. Keep "isn't" and "hasn't"
# in the original pass too, so expanding contractions cannot erase a warning.
AUXILIARIES = (
    (r"(?<=[a-z0-9])'s +(?=(?:(?:not|yet|already|still|just) +){0,2}(?:been|got|come|had)(?![a-z]))", " has "),
    (r"(?<=[a-z0-9])'s +", " is "),
    (r"(?<=[a-z])'re +", " are "),
    (r"(?<=[a-z])'ve +", " have "),
    (r"(?<![a-z])isn't(?![a-z])", "is not"),
    (r"(?<![a-z])aren't(?![a-z])", "are not"),
    (r"(?<![a-z])hasn't(?![a-z])", "has not"),
    (r"(?<![a-z])haven't(?![a-z])", "have not"),
)
_STATE_WORDS = r"(?:(?:is|are|still|currently|back|already|now|again|also|just|being) +){0,4}"
_FEED_POINT = r"(?:rails?|bus|terminals?|supply|input|output|pins?|pads?|vcc|vdd|vbus|dc|[a-z]+[0-9]+\.[0-9]+)"
ENERGIZED_PATH += (
    r"|(?<![a-z])(?:(?:targets?|systems?|circuits?|lines?|contacts?|panels?|units?|boards?|pcbs?|loads?|"
    + _FEED_POINT + r") +" + _STATE_WORDS + r"(?:live|under power|energi[sz]ed|receiving power|hot from (?:the )?supply)|"
    r"(?:dc|ac|mains|power|(?:power )?supply|psu) +" + _STATE_WORDS + r"(?:switched |turned )?on(?! +(?:the |a )?(?:drawing|list|label|schematic|sheet))|"
    + _FEED_POINT + r" +(?:is |are |still |currently |sitting |held |running |reading ){1,5}(?:at |near |about |above )?"
    + _POS_VOLTS + r"|"
    r"(?<!no )(?<!without )(?:charge|current|voltage|power) +" + _STATE_WORDS + r"(?:flowing|present|applied)|"
    r"(?:supply|battery|adapter|regulator|converter|charger|source|generator|controller|host|"
    r"backplane|motherboard|baseboard|debugger|programmer|computer|laptop|tester) +"
    + _STATE_WORDS + r"(?:powering|driving|feeding|supplying|drives?|powers?|feeds?|supplies)" + _EN_OBJECT + r"|"
    r"(?:pcb|panel|board|unit|terminal|target) +(?:has |have )?(?:still )?got +(?:a |some )?(?:voltage|power|charge))"
    r"(?![a-z])|"
    r"(?:主机|上位机|主板|母板|底板|调试器|烧录器|电脑|控制器|控制板)(?:仍然?|仍旧|还|一直|继续|正在|在){0,3}"
    r"(?:(?:通过|经由|从|经)(?:那根|这根|那条|这条|外接|信号|数据|调试|扁平|连接|usb|排|带状){0,3}线)?"
    r"(?:驱动|供电给|回灌|反灌|馈电)(?:着|到|给|这块|那块|此|这片|被测|测试|的){0,3}"
    r"(?:板子?|电路板|裸板|目标板|模块|pcb|信号线|端口)|"
    r"(?:电源轨|供电轨|电压轨|电源端|供电端|端子上|接线端|总线|引脚上|焊盘上|vcc|vdd|vbus)"
    r"(?:目前|此时|依然|还是|仍然|还|仍|现在)?(?:保持在|测得|有|是|为|带着|在|读到|测到) *" + _POS_VOLTS
)
NOT_ISOLATED += (
    r"|(?<![a-z])(?:(?:board|unit|device|target|pcb|battery|supply|we|i|it|they) "
    r"(?:am |are |is |still |yet ){1,3}not (?:fully |yet |completely )?(?:isolated|unpowered|disconnected|de-energi[sz]ed)|"
    + _EN_CORD + r" (?:has|have) (?:still )?not (?:yet )?(?:come off|come out|been taken out|been removed))(?![a-z])"
)
FIXED_PARTS += (
    r"|(?<![a-z])(?:cpu|fpga|soc|bga|dsp|asic|adc|dac|eeprom|mosfet|sensor|oscillator|crystal|regulator|fuse)s? "
    + _STATE + _FITTED + r"(?![a-z])"
)
LEFT_INSTALLED += (
    r"|(?<![a-z])" + _PART_NAME + r" (?:is |are |still |yet ){1,3}"
    r"(?:not (?:yet )?off (?:this |the )?(?:pcb|board)|(?:the )?only (?:parts?|components?) left)(?![a-z])"
)


# "on" used as a preposition is not a switch state in a location on paper.
# Match only a written location at a clause end. Retain subsequent conditions.
CLEARED += (
    r"|(?<![a-z])(?:power|battery|charger|adapter|supply|cable) (?:is |was )?on (?:the |a |my |this )?"
    r"(?:printed |parts |inventory |packing |wiring |check )?(?:list|label|drawing|schematic|sheet|diagram|form)"
    r"(?= *[,.!?;]| *$)"
)


# A report that a condition could not be checked is evidence of uncertainty,
# including when the condition itself is a negative ("no cables attached").
# Test these facts on the original input before masking local absence phrases.
# A question about labels, pads or an expected open is not such a fact.
_DOUBT_CN = (
    r"(?:不(?:知道|清楚|明白|确定|肯定|保证|代表|说明|证明|等于|意味着)|未知|不明|不详|存疑|没把握|没有把握|"
    r"(?:看|瞧|摸|听|说|分|搞|弄|辨|记)不(?:见|到|清楚?|准|出|定|上来|明白|得)|"
    r"(?:没有人|没人|没法|不能|无法|难以|不敢|没(?:有)?|未)(?:能|敢|法子?)?"
    r"(?:确认|核实|检查|验证|确定|保证|肯定|断定|排除|证实|证明|查过|看见|看到|看清|看过?|说清|说|信|注意|问过)|"
    r"可能|好像|也许|或许|说不定|未必|(?:并非|不是|不算)(?:说|指)?(?=[^,.!?;。！？]{0,6}(?:没|无|未|已|断电|断开|拔|裸板|空板)))"
)
_DOUBT_EN = (
    r"(?:unsure|unclear|uncertain|unknown|unverified|not (?:entirely |really |quite |100% )?(?:sure|certain|convinced|clear|as if|guaranteed)|"
    r"(?:not|isn't) (?:true|the case) that|no (?:idea|clue|proof|guarantee|confirmation|way (?:of|to) (?:know|tell|see|check|verify)(?:ing)?)|"
    r"(?:" + _NEG_AUX + r"|cannot|couldn't|wouldn't|could not|unable to|hard to|impossible to) "
    r"(?:actually |really |even )?(?:know|tell|see|saw|seen|confirm(?:ed)?|check(?:ed)?|ensur(?:e|ed)|verif(?:y|ied)|rule out|guarantee|say|remember)|"
    r"(?:might|may|could)(?! be (?:checked|tested|screened|scheduled) for isolation\b)"
    r"(?= (?:still |not |well |possibly )?(?:be|have) )|perhaps|possibly)"
)


def _uncertain(cn, en):
    """Bind uncertainty to a short physical predicate in the same clause."""
    # Postposed uncertainty also occurs after a pause. Require it to end the
    # clause so "it's bare, not sure which pin" doesn't reverse the first fact.
    gap = r"[^,.!?;。！？图纸]{0,13}"
    words = r"(?:(?!(?:diagram|drawing|schematic|print|symbol|label|netlist|called|named|log|record|cell) )[a-z0-9'-]+ ){0,7}"
    return (
        r"|" + _DOUBT_CN + gap + cn + r"|"
        + cn + r"(?:着|过|了|下|光|没有|没|呢|的|吗|情况|状态){0,2},? *(?:我|我们|谁)?(?:也|都|还|仍|尚|就)?"
        + _DOUBT_CN + r"了?(?=$|[,。;.!?])|"
        r"(?<![a-z])" + _DOUBT_EN + r" " + words + en + r"(?![a-z])|"
        r"(?<![a-z])" + en + r" (?:is |are |remains? |still ){0,3}"
        r"(?:unknown|unclear|uncertain|unverified|not (?:known|verified|confirmed|certain|clear))(?![a-z])"
    )


# Require a supply condition or a physical object and an attachment/removal
# verb. "Which pins are connected?" and "which end of this net?" are design
# questions even if the asker doesn't know the answer.
_LINK_CN = r"(?:线缆|排线|线束|电缆|外接线|插头|充电器|电池|适配器|夹具|外设|外部设备|接头|usb|线|哪一?[端头]|[两远近那这]端|[那这]头|另一[头端])"
_CONTACT_CN = r"(?:插|接|连|挂|拔|断开|拆|摘|取|分离|拔掉|断掉|拉掉|松开|脱开|脱离)"
_PHYSICAL_CN = (
    r"(?:断了?电|关机|停电|通电|带电|上电|供电(?!针|脚|网|线|焊盘|符号)|有电(?!池|源|阻|容|感|路)|(?<!表)(?<!表快)(?<!表快要)没电(?!池|源|阻|容|感|路)|"
    r"余电|残压|放电|放完电|放干净|电(?:源|池)?(?:都|已|已经|是否|有没有|还|全|仍|被){0,3}(?:断|切|关|拔|拆|拿|取|摘|放|开着)|"
    r"(?:电源|供电|隔离|连线|接线|连接|另一端|另一头)(?:来路|是什么状态|状态|情况)|(?:电气|完全|彻底|已经|是否|有没有|已)隔离|"
    r"(?:没(?:有)?|有没(?:有)?|还(?:有)?|并无|无)(?:任何|外部|外接|备用|一[条根枚只])?" + _LINK_CN +
    r"(?!符号|脚|针|座|焊盘|标签|标记|编号|名|路|网)|"
    + _LINK_CN + r"(?:还|是否|是不是|都|全|已|已经|没|有|仍|在|被|到底){0,4}(?:(?:和|与|跟)(?:机器|设备|主机|背板|母板))?" + _CONTACT_CN + r"|"
    + _CONTACT_CN + r"(?:上|着|在|着的|了|掉|下|出|到|好|去|的|所有|外部|外接|任何){0,3}"
    r"(?:" + _LINK_CN + r"|设备|什么|东西|电源|供电|主机|背板|上面|仪器)|"
    r"(?:连|插|接|挂)(?:着|在)(?:没|的|了|哪|吗|$|[,。;!?])|(?:外接|还接|还连)(?:着的|的)?东西)"
)
_LINK_EN = r"(?:wires?|cables?|leads?|harness|clips?|plugs?|usb|ribbon|jig|fixture|batter(?:y|ies)|charger|adapter|ends?)"
_PHYSICAL_EN = (
    r"(?:power(?:ed|ing| state| status| supply| source)|unpowered|de-energi[sz]ed|energi[sz]ed|discharged|unplugged|"
    r"(?:residual |remaining )?(?:voltage|charge)|(?:be |been )(?:disconnected|isolated)|live(?: feed)?|under power|feeding|isolation(?: status)?(?! (?:test|check|plan|reading|step))|"
    r"(?:supply|power|output|battery|mains|unit|device|card|board|pcb|it|system|equipment|circuit|setup|anything|nothing|what|"
    + _LINK_EN + r") (?:is |was |were |has |have |are |been |all |actually |still |really |fully |already |completely |electrically |physically ){0,5}"
    r"(?:off|out|detached|removed|disconnected|isolated|dead|cut|on(?! (?:the |my |this |a ))|attached|connected|plugged|hooked|tethered|pulled|free|clear)|"
    r"(?:no|without|any|other|external) " + _LINK_EN + r"(?! (?:are |is )?(?:symbol|label|pad|pin|net|footprint|drawn|shown|listed|marked|depicted))|"
    r"(?:pull(?:ed)?|disconnect(?:ed)?|remov(?:e|ed)|unplug(?:ged)?|detach(?:ed)?) "
    r"(?:every |any |all |the |its |both |external ){0,3}" + _LINK_EN + r")"
)
NOT_ISOLATED += _uncertain(_PHYSICAL_CN, _PHYSICAL_EN)
# A modal can separate a physical object from its state. A possible removal
# leaves that state unknown. Pad and net names in drawings do not qualify.
_MODAL_STATE = (r" (?:may|might|could) (?:not |still |already |possibly |well ){0,2}"
                r"(?:be|have been) (?:still |already |fully |partly |physically ){0,2}")
_MAYBE_CN = r"(?:也许|好像|可能|有可能|看起来|说不定|或许|未必)(?:都|全|还|已经|没|没有|已|被|尚未|仍|在|不|是|就){0,4}"
NOT_ISOLATED += (
    r"|(?<![a-z])(?:" + _LINK_EN + r"|mains|supply|psu|power cord|test rig|bench equipment)" +
    _MODAL_STATE + r"(?:off|on|live|powered|dead|connected|attached|isolated|disconnected|unplugged|"
    r"removed|plugged|detached|hooked|pulled|tethered|wired|feeding)(?![a-z])|"
    r"(?:导线|地线|电源|外接设备|" + _LINK_CN + r")" + _MAYBE_CN +
    r"(?:带电|有电|没电|断电|接着|连着|插着|挂着|没拔|外接|接在|断开|分离|隔离|拔|松开|摘掉|拆掉|取下|拉掉)"
)
NOT_ISOLATED += (
    r"|(?:断|通)没(?:有)?(?:断|通)电|(?:线|电缆|插头|电池|接头|[头端])(?:还|都)?(?:插没插|接没接|连没连|拔没拔|取没取|断没断)|"
    r"(?:插没插|连没连|接没接|拔没拔)(?:设备|线|电源|插头|电池|仪器|外设)|"
    r"(?:另一端|另一头|那一头)(?:我|就|还|也){0,2}(?:说不准|不确定|看不见|不知道|不清楚)|"
    r"(?:供电|电源|隔离|连线|接线)(?:状态|情况)?(?:尚|还|仍)?(?:未|没|没有)(?:确认|核实|查明|检查)|"
    r"(?<![a-z])(?:(?:power|supply|connection|isolation|wiring|battery) (?:condition|state|status|source)|"
    r"(?:state|status) of (?:the |its )?(?:supply|wiring|battery|power|connection)|power off|disconnection) "
    r"(?:is |still |remains? ){0,2}(?:unknown|unclear|unverified|uncertain|(?:not|isn't) (?:checked|verified|confirmed))(?![a-z])"
)

# An occluded face, a tentative "bare", or an unconfirmed removal are
# assembly conditions. Physical state is distinct from a component legend.
_PART_CN = r"(?:元器件|零件|元件|器件|贴片件|芯片|电阻|电容|阻容|排针|插件|东西|料)"
_FITTING_CN = (
    r"(?:裸板|空板|光板|上件|拆干净|只剩板子|(?:背面|反面|底面|板背)(?:是不是|是否)?(?:也|还)?(?:光着|空的|装配)|"
    r"(?:有|没|无|装|贴|焊|焊接|装上|安装|焊上|拆掉|留着)(?:过|任何|着|了|贴片|别的|其他|一[颗个只]){0,2}"
    + _PART_CN + r"(?!符号|焊盘|编号|标号|号|封装|轮廓|清单|图)|"
    + _PART_CN + r"(?:是|不|否|都|还|有|没|全|已|被|可能|仍){0,5}(?:装|贴|焊(?!盘)|拆|卸|拿|取|移除|去掉)(?:掉|干净|光|下|了|完|过|好)?|"
    r"(?:装|贴|焊|贴装|装配|焊接)(?:了|着|过|上)?(?:什么|没|东西|了没有|了没|过|状态|情况))"
)
_FITTING_EN = (
    r"(?:(?:is |be |was |are |still |really |completely |truly |entirely |actually |a |an ){1,4}"
    r"(?:bare|unpopulated|unstuffed|stuffed|populated|assembled|empty|unassembled)(?! (?:outline|symbol|footprint|label))|"
    r"(?:parts?|components?|chips?|passives?|resistors?|connectors?|anything|something|nothing|what) "
    r"(?:are |is |were |was |have |has |been |still |all |actually |already |ever ){0,4}"
    r"(?:fitted|installed|soldered|mounted|left|remains?|removed|present|off|on the (?:back|underside)|come off|came off|taken off|desoldered)|"
    r"(?:no|any|some|without|has|have|be|with|got|contains|carries|there are|there is|for) (?:any |a |still |some |other ){0,2}"
    r"(?:parts?|chips?|components?|passives?|resistors?|diodes?|ics?)(?! (?:symbols?|labels?|footprints?|list|numbers?|pins?))|"
    r"(?:assembly|population)(?: (?:state|status)|(?= (?:is |still )?(?:unknown|unclear|unverified))))"
)
LEFT_INSTALLED += _uncertain(_FITTING_CN, _FITTING_EN)
LEFT_INSTALLED += (
    r"|(?<![a-z])(?:parts?|components?|chips?|passives?|resistors?|capacitors?|diodes?|leds?|connectors?|ics?)"
    + _MODAL_STATE +
    r"(?:present|mounted|populated|installed|fitted|attached|soldered|removed|left|desoldered|taken off)(?![a-z])|"
    + _PART_CN + _MAYBE_CN + r"(?:装|贴|焊(?!盘)|拆|取下|移除|留着|在板[子上]|没取)"
)
LEFT_INSTALLED += (
    r"|(?:仅有|只有)(?:正面|上面|一面)(?:看起来|看着|似乎|确认)?(?:是)?(?:空的|裸的|没装件|无件)|"
    r"(?:正面|上面)(?:看起来|看着|似乎|确认)?(?:是)?"
    r"(?:空的|裸的|没装|无件|没贴|没焊|没有东西)[, ]?(?:可|但|而)?(?:背面|反面|另一面|底面)(?:我|还)?(?:不清楚|不确定|看不(?:清|见|到)|不知道|挡住了)|"
    r"(?<![a-z])(?:front|top|one side) (?:looks?|seems?|is) (?:empty|bare|clear|unpopulated)[, ]+(?:(?:but|and) )?(?:i |we )?"
    r"(?:cannot|can't|couldn't|can not) (?:see|check|inspect) (?:the )?(?:underneath|underside|back|bottom|other side)(?![a-z])|"
    r"(?:并非|不是|算不上|不算)(?:一?块|完全的|真正的|一张)?(?:空板|裸板|光板|空的)|"
    + _PART_CN + r"(?:可能|也许|或许|还|仍|全|都){0,2}(?:没|未|没有)(?:取|拆|拿|卸)(?:干净|完|光|掉|下)|"
    r"(?<![a-z])(?:card|pcb|board|it) (?:isn't|is not|is no longer) (?:completely |entirely |really |truly )?"
    r"(?:bare|unpopulated|unassembled)(?![a-z])"
)


# Indicators, startup activity and an enabled output are evidence even
# without a stated voltage or a named power source. Require an observable
# predicate: a net named LED, SELF_TEST or OUTPUT_ENABLE alone says nothing.
_ACTIVITY_CN = r"(?:却|也|还是|依旧|依然|目前|仍然|仍|一直|还|正在|正|持续|不停|在|时不时|偶尔){0,3}"
ENERGIZED_PATH += (
    r"|(?:灯|led|屏幕?|显示器|数码管) *" + _ACTIVITY_CN +
    r"(?:(?:并|尚)?(?:没|未|没有)(?:完全|彻底)?(?:熄|灭|暗|黑)|跳动?|一明一灭|一闪一闪|忽明忽暗|发光|发亮|常亮|亮着|亮起|亮了|亮的|亮[红绿黄蓝]|闪烁|闪动|闪着|"
    r"(?:隔|每隔?)?[几一二三四五两0-9]+秒(?:钟)?闪|亮|闪)(?!度|灯位)|"
    r"(?:只|仅)(?:看见|看到|知道|确认了?)(?:电源|充电|运行|状态)?(?:指示)?灯(?:已经|已)?(?:灭|暗|熄)|"
    r"(?:设备|仪器|系统|机器|机子|整机|板子?|控制器|主机|终端|它)" + _ACTIVITY_CN +
    r"(?:做|跑|运行|执行|进行|启动|通过)?(?:开机|启动)?(?:自检|自测|诊断程序|启动检查)(?!信号|线|脚|针|点|口|键|引脚|接口|电路)|"
    r"(?:正在|还在|仍在|正在跑|在做|在跑)(?:开机|启动)?(?:自检|启动中|自测|重启|启动)|"
    r"(?:风扇|电机|马达)" + _ACTIVITY_CN + r"(?:转动|转着|转了|旋转|运转|转(?!速))|"
    r"(?:输出端?|电源开关|供电开关)" + _ACTIVITY_CN + r"(?:开启|开着|使能了?|打开|接通)(?!信号|脚|针|端|网|线|标记)|"
    r"(?:板上|板背面?|背面|反面|板底|底面|电池仓|板子上)(?:上|里)?(?:还|仍|依然|只)?"
    r"(?:留有|有|藏有|留着|装着|固定着|带着)(?:[一两二三几0-9]?[节颗枚只个块])?(?:后备|备用|纽扣|小|锂|干|钮扣){0,2}"
    r"电池(?!座|盒|仓|符号|标记|图|标号|编号|轮廓|封装|焊盘|正|负|接口|针|脚|扣)|"
    r"(?<![a-z])(?:(?:leds?|lamps?|lights?|indicators?|display|screen|front panel) "
    r"(?:(?:is|are|still|currently|keeps?|remains?|stays?|faintly|also|just|even|now|visibly|slowly|rapidly) ){0,4}"
    r"(?:puls(?:es?|ing)|blink(?:s|ing)?|flash(?:es|ing)?|lit(?: up)?|flicker(?:s|ing)?|glow(?:s|ing)?|"
    r"shining|illuminated|lights? up|lighting up|breathing|(?:stays?|remains?|showing|turned) (?:red|green|blue|amber)|"
    r"(?:hasn't|has not|never) (?:yet )?(?:gone out|gone dark|turned off))|"
    r"only (?:the )?(?:power |status )?(?:lamp|led|light|indicator) (?:went dark|went out|is off|has gone out)|"
    r"(?:machine|device|controller|card|system|unit|equipment|board|it|computer) " + _STATE_WORDS +
    r"(?:(?:runs?|running|doing|performing|executing|going through|in|perform(?:s|ing)?) (?:an? |its |the )?"
    r"(?:startup |start-up |boot |power-on )?(?:self[ -]?tests?|checks?|diagnostics?|boot sequence|post)|"
    r"booting|restarting|starting up)|"
    r"(?:self[ -]?test|diagnostics?|boot sequence) " + _STATE_WORDS + r"(?:underway|in progress|running)|"
    r"(?:fan|motor) " + _STATE_WORDS + r"(?:turning|spins?|spinning|whirring)|"
    r"(?:output|supply rail) " + _STATE_WORDS + r"(?:enabled|turned on|active|switched on)|"
    r"(?:coin cell|battery|backup cell) (?:is |still |remains? )?(?:in (?:the |its )?holder|"
    r"on (?:the |its )?(?:back|underside|reverse|bottom|board|pcb)))(?![a-z])"
)

# An installed board can still be part of a system even when the host is
# described as passive, switched off or disconnected from the wall.
_CONTAINER_CN = r"(?:背板|底板|母板|主板|主机|机箱|机架|宿主机|整机|机器|柜机|测试机|设备|系统|夹具|治具|工装|测试架|插槽)"
_CONTAINER_EN = (r"(?:(?:the|its|my|our|this|a|an|original|passive|unpowered|dead|idle|inactive|powered|main|test) ){0,4}"
                 r"(?:backplane|motherboard|host|machine|appliance|system|unit|device|chassis|case|housing|rack|jig|fixture|equipment|enclosure|"
                 r"scope|oscilloscope|tester|test stand|dock)")
ATTACHED_EQUIPMENT += (
    r"|(?:板卡?|卡|板子|模块|设备|它|pcb)(?:目前|一直|现在|仍然|依旧|依然|还|仍|就|已|已经){0,3}"
    r"(?:留|卡|套|压|扣|插|夹|挂|装|锁|固定|安装|放|接|连|插接)?在(?:原来的?|那台|这台|整台|无源的?)?"
    + _CONTAINER_CN + r"(?:[的槽座内里中上]|里面|内部|$|[,。;?!])(?!(?:图|的图|标|画|写|丝印|有|封装))|"
    r"(?:依然|仍然|还|仍|一直)(?:留|卡|压|扣|插|夹|挂|装|锁|固定|安装|放|接|连|插接)?在"
    + _CONTAINER_CN + r"(?:里|内|中|上)(?!图|标|画|写|丝印|封装|有)|"
    r"(?:板|板子|板卡)(?:依然|仍然|还|仍|一直)?(?:插|对插|接|连|扣|卡|装)(?:着|在?一起)|"
    r"(?<![非未不没])原位(?:测试|检查|量|测量)|"
    r"(?:板卡?|板子|模块|设备|它)(?:还|仍|依然|仍然|一直)?(?:没|未|没有|不能|无法)(?:脱离|离开|拔出|分离于)" + _CONTAINER_CN + r"|"
    r"(?:板卡?|板子|模块|设备|它)(?:还|仍|依然|仍然|一直)(?:插|接|连|卡|扣|装)在原位|"
    r"(?:还没|尚未|没有|没|未|不能|无法)(?:把|将)?(?:这块|这张|那块|小)?(?:板子?|板卡|卡|它)?从"
    + _CONTAINER_CN + r"(?:里|内|上|中)?(?:拔|拿|取|抽|拆|分离|断开|移出)|"
    + _CONTAINER_CN + r"[^,.!?;。！？]{0,6},?板子?(?:依然|还|仍)(?:压|夹|插|锁|卡|装)在里面|"
    r"(?<![a-z])(?:(?:board|card|pcb|module|target|it) (?:is |still |currently |remains? |sits? |sitting |stays? |mounted |installed ){0,4}"
    r"(?:inside|in) " + _CONTAINER_EN + r"(?! (?:drawing|diagram|layout|schematic|picture|photo|manual))|"
    r"(?:still|remains?|sitting|sits?|docked|seated|plugged|tethered|mounted|mated|installed|slotted|attached|latched|clipped|connected|fitted) "
    r"(?:on|in|into|inside|with|to|onto) " + _CONTAINER_EN +
    r"(?! (?:drawing|diagram|layout|schematic|picture|photo|manual))|"
    + _NEG_AUX + r" (?:yet |been )?(?:taken?|took|removed?|pulled|unplugged|disconnected|extracted|separated) "
    r"(?:(?:it|the board|the card|the pcb) )?(?:out of|off|from) " + _CONTAINER_EN + r"|"
    r"(?:board|card|pcb|it) (?:never left|has(?:n't| not) left|remains? in) " + _CONTAINER_EN + r"|"
    r"(?<!not )(?<!n't )(?<!no longer )in[- ]situ)(?![a-z])"
)

# A completed placement step or only the enclosure left to fit implies that
# components have gone on the board. An enclosure drawing does not.
FIXED_PARTS += (
    r"|(?:只差|就差|仅剩|就剩|还差|只剩|除了?)(?:没|尚未|没有|未)?(?:装|扣|安|安装|盖|合)?"
    r"(?:外壳|机壳|壳子?|外盖|上盖)(?:还没装|没装|没盖|了|[,。;!?]|$)|"
    r"(?<![a-z])(?:(?:parts|passives|caps|capacitors|components|chips|diodes|headers|resistors) "
    r"(?:have |already |just |only ){0,3}(?:made it|gone|went|passed) through (?:placement|assembly|reflow|soldering)|"
    r"(?:housing|enclosure|case|cover) (?:hasn't|has not|isn't|is not) (?:gone |been put )?on (?:yet )?(?:but |and )?(?:everything else|the rest) is (?:done|fitted|installed)|"
    r"(?:only lacks|everything (?:except|but)|(?:the )?only (?:part |thing )?(?:missing|left to (?:fit|install)) is) "
    r"(?:the |its |a |an )?(?:housing|enclosure|case|shell|cover)(?! (?:outline|symbol|drawing)))(?![a-z])"
)

# Mask only the literal label, never a statement after it. Preserve a
# subsequent "but the real light is flashing" even in the same clause.
CLEARED += (
    r"|(?:图纸|原理图|丝印|标记|标签|印字|文字)(?:上|中|里)?(?:(?:电源|状态|运行)?指示灯)?(?:的|写着|写的|印着|标的|标着|标注|标|显示)?(?:是|为)? *"
    r"[“‘\"']?(?:运行中|工作中|通电|上电|带电|送电|power on|led on)(?=[”’\"',。;!?]|$)|"
    r"(?<![a-z])(?:legend|label|silkscreen|text|marking|net|symbol) (?:on the (?:schematic|drawing|diagram) )?"
    r"(?:reads?|says?|is (?:marked|called|named)) "
    r"[“‘\"']?(?:power on|led on|supply on|live board|powered|mains)(?=[”’\"',.;!?]|$)|"
    r"(?<![a-z])(?:tester|computer|pc|software) is running (?:an? |the )?(?:simulation|simulator)(?![a-z])|"
    r"(?<![a-z])(?:(?:power |status )?(?:led|lamp|indicator|light)|(?:board|pcb) is) on (?:this |the |a |my )?(?:board |pcb )?"
    r"(?:diagram|drawing|schematic|layout|silkscreen|sheet|label)(?![a-z])"
)
UNLINKED += (
    r"|(?<![a-z])(?:didn't|never|do not|did not) (?:leave|keep|put) (?:it|the (?:card|pcb|board)) (?:in|inside|on) " + _CONTAINER_EN + r"(?![a-z])|"
    r"(?<![a-z])(?:removed|extracted|pulled out) (?:the |my |this )?(?:card|board|pcb) (?:that |which )?was (?:previously |once )?"
    r"(?:installed|mounted|seated|plugged|docked) (?:in|inside|on|into) " + _CONTAINER_EN + r"(?![a-z])|"
    r"(?<![a-z])(?:not|never|no longer|isn't|wasn't|hasn't) still (?:on|in|inside) " + _CONTAINER_EN + r"(?![a-z])|"
    r"(?<![a-z])(?:not|never|no longer|isn't|wasn't|hasn't) (?:been |still |ever )?"
    r"(?:installed|mounted|mated|seated|latched|plugged|slotted|docked) (?:in|inside|on|into|with|to) "
    + _CONTAINER_EN + r"(?![a-z])"
)


def attributes(whole, powered):
    """Physical details of the whole request, before topic selection or clause filtering.

    Presence and absence can coexist, for example when the supply was removed
    but an adapter remains attached. An absence is never a safety certificate.
    """
    found = _attributes(whole, powered)
    if "'" in whole:
        expanded = whole
        for pattern, value in AUXILIARIES:
            expanded = re.sub(pattern, value, expanded)
        if expanded != whole:
            for name in _attributes(expanded, powered):
                if name not in found:
                    found.append(name)
    return found


# A data lead can also be a source. Require a flow or state predicate.
# A pin called USB_POWER or a nominal voltage in the design is not one.
_INLET = (r"(?:usb(?:[- ]?[ac]|[- ]?pd)?|type[- ]?c|uart|jtag|swd|serial|debug|ethernet|poe|gpio|"
          r"vbus|vcc|vdd|dc|mains|bus|jack|port|host|computer|laptop|dock|adapter|supply|charger|"
          r"hub|cable|wire|lead|probe|battery|cell|bench|programmer|debugger|header|fixture|rail|"
          r"controller|pin|socket|backplane|connector|power bank|[a-z]+[0-9]+(?:[.][0-9]+)?)")
_ROUTE = (r"(?:in|into|out of|through|via|off|from|over|along|down|across|on|to|by) "
          r"(?:(?:the|my|a|an|its|that|our|this|your|one|other|second|remaining|backup|external|auxiliary|"
          r"spare|side|debug|data|signal|power|board's|host's) ){0,4}" + _INLET)
_FLOW = r"(?:power|juice|electricity|current|voltage|" + _POS_VOLTS + r")"
_RECEIVER = r"(?:board|card|device|pcb|unit|module|it|thing|controller|system|circuit|rail|input|pin)"
_BACKFLOW = r"(?:back[- ]?feed(?:s|ing)?|back[- ]?fed|back[- ]?power(?:s|ed|ing)?|reverse[- ]?feed(?:s|ing)?)"
_EN_GETS = (r"(?:'s| is| was| may be| might be| could be| has been| appears to be| seems to be)? "
            r"(?:still |just |currently |already |also |now |being |possibly |apparently ){0,3}")
ENERGIZED_PATH += (
    r"|(?<![a-z0-9_])(?<!no )(?<!without )(?<!isn't )(?<!not )(?<!never )(?:"
    + _FLOW + _EN_GETS + r"(?:keeps? )?(?:com(?:es?|ing)|flow(?:s|ing)?|get(?:s|ting)?|sneak(?:s|ing)?|trickl(?:es?|ing)|"
    r"leak(?:s|ing)?|fed|feeding|enter(?:s|ing)?|supplied|delivered|arriv(?:es?|ing)|" + _BACKFLOW +
    r") (?:in(?:to)?|through|back|out|onto|to|over|from|via|across|down|along|on|off|up|at)|"
    + _RECEIVER + _EN_GETS + r"(?:(?:get(?:s|ting)?|tak(?:es?|ing)|pull(?:s|ing)?|draw(?:s|ing)?|receiv(?:es?|ing)|"
    r"pick(?:s|ing)? up) (?:a (?:little|bit of|trickle of) |some |its )?" + _FLOW +
    r"(?! (?:pins?|lines?|pads?|nets?|labels?|connectors?))|"
    r"(?:run(?:s|ning)?|operat(?:es?|ing)|alive|lit|charging|wakes? up|working|works) " + _ROUTE + r")|"
    + _INLET + _EN_GETS + r"(?:(?:sending|sends|carries|carrying|passing|provides|providing|delivering|delivers|"
    r"feeding|supplying|supplies|pushing) (?:it |in |some |a little |out )?" + _FLOW +
    r"|(?:charg(?:es?|ing)|power(?:s|ing)?|feeds?|feeding|supplying|" + _BACKFLOW +
    r") (?:the |that |my |this |our )?" + _RECEIVER +
    r"|keep(?:s|ing)? (?:the |that |my |this |our )?" + _RECEIVER + r" (?:alive|lit|on|running|awake|charged|up|going))|"
    + _BACKFLOW + r" (?:" + _ROUTE + r"|(?:the |this |our )?" + _RECEIVER + r")|"
    r"(?:is|still|might be|could be|may be|getting|being|keeps|suspect|suspected|possible|potential) "
    r"(?:also |still |a |some |being |getting )?" + _BACKFLOW + r")(?![a-z0-9_])"
)
_MEASURE_POINT = (r"(?:on|at|across|through|from|over|via|in|along|between|coming (?:through|from|in over)) "
                  r"(?:(?:the|a|our|that|my|this|its|an|one|second|spare|other|two|test|debug|data|signal|auxiliary|"
                  r"power|main|output|input|backup|ground|remaining|external) ){0,4}(?:" + _INLET + r"|" +
                  _RECEIVER + r"|" + _FEED_POINT + r"|capacitor|cap|pads?|terminals?|contacts?)")
ENERGIZED_PATH += (
    r"|(?<![a-z0-9_])(?<!not )(?<!n't )(?<!no )(?<!without )(?<!never )(?:"
    r"(?:get(?:ting)?|draw(?:ing)?|take|taking|pull(?:ing)?|pick(?:ing)? up|receiv(?:e|ing)|seeing|"
    r"measur(?:e|ed|ing)|read(?:ing)?|detect(?:ed|ing)?|see|saw|got|there is|there's|there was|"
    r"there seems to be|there might be|have|show(?:ing|s)?|shows?) "
    r"(?:some |still |just |a little |a bit of |roughly |about |a faint |around |residual |a small |"
    r"positive |non[- ]?zero |a trickle of |measurable ){0,3}" + _FLOW + r" " + _MEASURE_POINT + r"|"
    + _FLOW + r" (?:still )?(?:remains?|lingers?|persists?|is present|is showing) " + _MEASURE_POINT + r"|"
    + _FLOW + r" " + _MEASURE_POINT + r"(?: [a-z][a-z0-9-]*){0,2} " + _STATE_WORDS +
    r"(?:reach(?:es|ing)|feeds?|feeding|powers?|powering|going (?:in)?to|runs? (?:in)?to|flows? (?:in)?to) "
    r"(?:the |our |a |this |my )?" + _RECEIVER + r")(?![a-z0-9_])"
)
_SIDE_PORT = (r"(?:usb(?:[- ]?[ac])?|type[- ]?c|vbus|uart|gpio|swd|jtag|poe|串口线?|调试[器口线]?|烧录[器口线]?|"
              r"编程[器口线]?|下载[器口线]?|信号[脚线]|通讯?线|数据线|排线|网线|上位机|电脑|主机|备用电池|(?<!备用)电池|"
              r"充电[宝器线头]|接口|引脚|线束|辅助电源)")
_ONGOING = r"(?:它|那边|口|这边|板上|上|端|线|的线|里|那里|那路|另一路|那头|也|会|正|在|有|还|仍|一直|继续|可能|仍然|依然|居然|不断|偷偷|似乎|反向|往回|给板子?){0,6}"
_REVERSE = r"(?:倒灌|反灌|反送|回灌|反供|反向供|倒送|往回灌|往里灌|往里送电|往板上送电)"
_INFLOW = r"(?:" + _REVERSE + r"|回送|灌进来|灌入|流入|进来|送进来|输进来|窜进来)"
ENERGIZED_PATH += (
    r"|(?<!没)(?<!没有)(?<!未)(?<!不)(?<!无)(?<!断)(?<!充)"
    r"(?:电(?:流|压|源|力|能)?|" + _POS_VOLTS + r") *" + _ONGOING +
    r"(?:(?:是|还在|仍在)?(?:从|通过|经过|经由|经|沿着?|由|借着?) *" + _SIDE_PORT + r" *" + _ONGOING + r")? *(?:送到板|送到设备|" + _INFLOW + r")" +
    r"|" + _SIDE_PORT + r" *" + _ONGOING + r" *(?:" + _REVERSE +
    r"(?:着|了|进|回|给|到|一点|一些|电|电流|电压|过来|进入|过|中|(?=$|[，。,.!！？?;； ]))|来电|"
    r"(?:给|向|往) *(?:这块|那块|裸|主|小)?(?:板子?|pcb|设备|模块)(?:上|里)?(?:在供|继续供|提供|送|送着|输|供着?|充着?|反送|反灌|送入)电)|"
    + _CN_BOARD + r" *" + _ONGOING + r"(?:靠|吃|从|接收|通过|经由) *" + _SIDE_PORT +
    r" *(?:口|线|那头|这边|那边|上|的|偷|在|给|来|继续|反向){0,4}(?:取电|拿电|得电|抽电|供电|送电|充电|吃电|有电|亮着|工作|运行|开着|续命|带电)"
)
_AT_PIN = r"(?:" + _SIDE_PORT + r"|" + _CN_BOARD + r"|表笔|触点|两脚之间|端子|针脚|焊盘|电容|电源轨|输出端|测点|[a-z]+[0-9]+[.][0-9]+)"
ENERGIZED_PATH += (
    r"|(?<!没)(?<!没有)(?<!不)(?<!未)(?<!无)(?<!去掉)(?<!断开了)(?<!断开)"
    r"(?:(?:从|在|通过|经由|沿着|经) *|(?<!从)(?<!在)(?<!通过)(?<!经由)(?<!沿着)(?<!经)(?<!从 )(?<!在 ))"
    + _AT_PIN + r" *" + _ONGOING + r" *"
    r"(?:(?:能|可以)?(?:测出|测到|量到|量出|看到|读出|读到|测得|显示|测量到|检测到) *"
    r"(?:约|大概|差不多|有|仍有|还有|一点|微弱的|残留的|非零的)? *(?:" + _POS_VOLTS + r"|电(?:压|流)|余电|残压)|"
    r"(?:有(?:点|一些|微弱的|残余的|一点|着)?|带着?|通着|通了|送着?|供着?|充着?|输着?|接通了|往板[里上]灌)电"
    r"(?!源|池|线|阻|路|容|网|器|感|站|点|芯|端|口|轨|正极|负极|极性|方式|类型|位置|版本|方案|那一路|接口|回路|支路|通道|"
    r"方向|路径|标记|功能|引脚|管脚|针脚|标注|标签|符号|模块|系统|电压|电流|设计|的(?:脚|线|网|电路|针|回路|端|引脚|焊盘|标签|符号))"
    r"(?:压|流|荷)?|"
    r"(?:在)?(?:往|向) *(?:板子?|设备|模块)(?:里|上)?(?:送|输|灌|供|充)着?电|"
    r"(?:使得?|让|把|给)(?:这个|小|主|这块)?(?:板子?|设备|模块)" + _ONGOING + r"(?:工作|启动|运行|亮着|转动))|"
    r"(?:不确定|不清楚|还没确认|怀疑|担心|不排除|说不准|不知道|没法排除) *" + _SIDE_PORT +
    r" *(?:会不会|有没有|是不是|可能|还|仍然|有|已经|在|发生|正在|会|反向){0,4}(?:" + _REVERSE + r"|供电|送电|有电|带电|输电)|"
    r"(?<!没)(?<!没有)(?<!未)(?<!无)(?<!没法)(?:电(?:流|压|源)?(?:还|是|可能|仍|一直|也|依然){0,3}(?:来自|源自) *"
    + _SIDE_PORT + r"|(?:还有|仍有|有|尚有)(?:一路|一点|一些)?从 *" + _SIDE_PORT +
    r" *(?:那边|口|线|里|上)?(?:过来|送来|流过来|进来|灌进来)?的电(?!路|感|阻|池|容))"
)


def _attributes(whole, powered):
    found = []
    if re.search(NO_PARTS,whole) or re.search(NOT_MOUNTED,whole):
        found.append("partsRemoved")
    if any(re.search(rule,whole) for rule in (UNLINKED,CLEARED,OFF,POWER_OFF_NOTE)):
        found.append("powerOffNote")
    conditions = re.sub(NO_PARTS, " ", re.sub(NOT_MOUNTED," ",whole))
    if re.search(LEFT_INSTALLED,whole):
        found.append("stillFitted")
    if (re.search(ASSEMBLY, conditions) or re.search(INSTALLED, conditions)
            or re.search(ON_BOARD, conditions) or re.search(MOUNTED, conditions)
            or re.search(FIXED_PARTS, conditions)):
        found.append("partsFitted")
    supplied = re.sub(UNLINKED, " ", re.sub(CLEARED," ",whole))
    if re.search(NOT_ISOLATED,whole) or powered(supplied) or re.search(ENERGIZED_PATH,supplied):
        found.append("notIsolated")
    if re.search(CONNECTED,supplied) or re.search(ATTACHED,supplied) or re.search(ATTACHED_EQUIPMENT,supplied):
        found.append("equipmentAttached")
    return found


def restriction(attributes):
    if "notIsolated" in attributes or "equipmentAttached" in attributes:
        return "powered"
    return "assembled" if "partsFitted" in attributes or "stillFitted" in attributes else None


def state(whole, powered):
    return restriction(attributes(whole, powered))


def patterns():
    """Serialize the explicit public expressions. Private fragments are expanded above."""
    names = ("ASSEMBLY", "OFF", "ENERGY", "CONNECTED", "NO_PARTS", "INSTALLED",
             "ATTACHED", "UNLINKED", "ON_BOARD", "CONDITION_NOTE", "NOTE_REQUEST",
             "CLEARED", "NOT_MOUNTED", "MOUNTED", "NOT_ISOLATED", "ENERGIZED_PATH",
             "FIXED_PARTS", "ATTACHED_EQUIPMENT", "LEFT_INSTALLED", "POWER_OFF_NOTE")
    return {k:globals()[k] for k in names}
