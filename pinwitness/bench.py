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
    + _COMPONENT + r"(?:都|还|仍|已经|已|都还|全部|都已)? *(?:焊上|焊好|焊在|焊着|"
    r"装好|装上|安装好|接好|接在|贴在|在板|在位|没拆|未拆|连接着)|"
    + _COMPONENT + r"(?:还|仍|都|都还|仍然|全都)在(?!袋|料盘|盒|仓|包|托盘|抽屉)|"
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
            r"usb(?:[- ]?[ca])?(?: *[线缆]+)?|type[- ]?c(?:线)?|fpc(?:排线)?|调试器|下载器|编程器|烧录器)")
_CN_HOST = (r"(?:电脑|笔记本(?:电脑)?|主机|控制器|控制板|主控(?:板)?|单片机|上位机|电源模块|"
            r"另一块板|外设|主板|母板|开发板|驱动板|底板|板卡|板子?|工装|测试板|示波器|仪器|设备|pcb|充电口|电池座)")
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
    r"(?!harness (?:is |are )?connected(?! to))" + _EN_LEAD + r" " + _EN_ATTACH +
    r"(?: in| on| up| at (?:both|one) ends?)?|"
    + _EN_LEAD + r" (?:still |currently )?(?:connects|joins|links|goes from|runs from|bridges)|"
    r"(?:plugged in|wired up|connected|clipped on|attached|hooked up) at (?:one|both|either) ends?|"
    r"(?:tethered|attached|connected|plugged|clipped|wired) (?:together|to it (?:by|through|with|via))|"
    r"(?:drawing|getting|taking|receiving) (?:its |some |all )?(?:power|current) from|"
    r"(?:still |residual |leftover )(?:voltage|charge) (?:on|across|in) (?:a |the |my )?"
    r"(?:storage |filter |reservoir |large )?(?:capacitors?|caps?|board|supply|rails?)|"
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
    r"(?:不再|未曾|从未|并未|并没有|早已不|没有|未|没)(?:跟|与|和|同)?(?:任何|一根|一个|这条|这块)?"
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
           r"(?:没拆的)?(?:陶瓷|贴片|直插|滤波|小|轻触|零欧|电解|排阻|表贴|功率)?")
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
    r"(?:残[压余]|余电|电荷|电压|放电|供电|电容|储能)(?:我|还|仍|都|也|都还|尚)?"
    r"(?:没|未|没有|不|未能)(?:有|能)?(?:完全|全部|彻底|充分|来得及)?"
    r"(?:放|结束|完成|消|断|停|降|卸|去|清|泄|归零|到零|散)|"
    r"(?<![a-z])(?:no|not a single|neither) (?:plug|cable|battery|supply|lead|wire) "
    r"(?:(?:has|is|was|been|yet) ){0,4}(?:unplugged|removed|disconnected|detached)|"
    r"(?<![a-z])(?:not|hasn't|isn't|haven't|without|never|before|didn't|can't|still|not yet) "
    r"(?:(?:been|finished|done|fully|completely|yet|even|properly|safely) ){0,4}"
    r"(?:discharg(?:ed|ing)|powered down|powered off|de-energi[sz]ed|drained|isolated from power)(?![a-z])"
)
# Ordered states. These are bounded noun/action relations, independent of a
# particular signal, board, step or declared intention to ignore the hazard.
_EN_CORD = r"(?:cables?|ribbon|wires?|leads?|loom|jumper|cord|wiring|tether|harness|usb(?:-c)?|plug)"
_CN_CORD = r"(?:线缆|外接线|排线|地线|飞线|跳线|导线|线束|连线|电缆|插头|排插|夹子|接线|数据线|插接线)"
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
    r"rectifiers?|transistors?|modules?|processors?|microcontrollers?|diodes?|resistors?|capacitors?)"
)
_CHIP_CLASS = (
    r"(?:继电器|稳压器|晶体管|晶振|整流桥|收发器|收发芯片|模块|电阻阵列|排阻|运放|芯片|"
    r"元器件|指示灯|发光管|电感|光耦|热敏电阻|保险丝|排针|插座|跳线帽|座子|器件|插头|"
    r"插件|开关|二极管|按键|喇叭|蜂鸣器|接收器|编码器|传感器|散热片|电容|电阻|三极管|"
    r"单片机|桥堆|变压器|保护管|晶体|接插件|排母|连接器|电位器|led|mcu|ic)"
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
    _CHIP_CLASS+r"(?:我|都|也|已|已经|先|早|还|仍然|仍|全部|全|刚刚|才|只){0,3}"
    r"(?:装上|装好|焊完|装完|贴好|在板上|焊上|装到|插装|已焊|贴上|在位|焊好|"
    r"(?:没|未|没有)(?:卸下|拆|取下|拔|移除|去掉))|"
    r"(?:焊完|焊好|装好|贴好|焊了|装了|安装了|装上|焊上|焊着|贴着|贴装了?|插装了?|安装好|贴上|装有)"
    r"的?(?:那|这|一)?(?:[几一两三四五六七八九十0-9]+)?(?:个|只|枚|颗|组|排|片)?"
    r"(?:上拉|下拉|贴片|防护|保护|滤波|限流|直插|表贴|零欧|电解|外接)?" + _CHIP_CLASS + r"|"
    r"(?<![a-z])(?:" + _PART_CLASS + r" (?:(?:has|are|is|have|was|were|been|remains|still|already|now|in fact|currently) ){0,5}"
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
    r"disconnected|de-energized|de-energised|isolated|unplugged|discharged|no (?:residual )?(?:power|voltage|charge)|"
    r"without (?:any )?components|before (?:assembly|population|soldering))(?![a-z])"
)
NOTE_REQUEST = (
    r"哪|多少|怎么|几次|什么|(?:应|该|能)否|请|查一下|告诉我|"
    r"(?<![a-z])(?:why|where|what|how|when|which|should|can i|give me|tell me|list|show me)(?![a-z])"
)


# Topic features may focus on only part of a sentence. These rules always
# inspect the full original input, including an ignored or corrected clause.
# Equipment mentioned without a connection does not imply a live circuit.
# Require an attachment, a live state or an unfinished disconnection.
_FIXTURE = (
    r"(?:电池(?:线|扣|卡扣|排扣|排线|夹|座)?|供电线|外接板|外设|转接板|小板|电机|机箱|上位机|主机|"
    r"地夹|夹钳|夹子|鳄鱼夹|仪器|表线|主控板|母板|控制板|调试器|编程器|下载器|适配器|传感器|"
    r"电源夹|电源线|插头|接口线|线束|接插件|飞线|排线|电缆|线缆|软排|端子线|导线|线|usb|fpc)"
)
_EQUIPMENT = (
    r"(?:daughter ?board|breakout(?: board)?|shield|ribbon(?: cable)?|adapter|adaptor|"
    r"test(?:er|ing)? (?:fixture|stand|jig)|flex|external (?:unit|device|module)|"
    r"motor|debugger|programmer|emulator|ground(?:ing)? (?:clips?|straps?)|"
    r"(?:battery|power|supply|usb|ground|grounding|data|test|serial|signal|bus) "
    r"(?:flex|ribbon|plugs?|leads?|straps?|clips?|clamps?|harness|cables?|wires?)|loom|cables?|wires?|charger)"
)
ATTACHED_EQUIPMENT = (
    _FIXTURE + r"(?:的另一端|那边|这端|这一头|上面|那端|两头|接头)? *(?:我|只|还|也|正|尚|仍|都|一直|目前|依旧|仍然|依然|只是|并){0,3}"
    r"(?:咬|夹|拴|搭|插|接|连|扣|锁|绑|挂|卡|粘|固定)(?:在|着|了?一半|上了|住了|住|接着|在一起)|"
    r"(?:仍然|依然|一直|还|继续)(?:挂|夹|接|插|连|搭)(?:在|着|到)(?:一块|一个|一只|一台)?" + _FIXTURE + r"|"
    r"(?<![a-z])(?:" + _EQUIPMENT + r"(?:'s| is| are| remains?| stays?)? (?:still |already |currently )?"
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
    + _CHIP_CLASS + r"(?:仍|还|都)在(?!袋|料盘|盒|仓|包|托盘|抽屉|桌)|"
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
_LEAD_NAME = (r"(?:(?:(?:usb|data|power|ground|ribbon|external|test|bench|supply) ){0,2}(?:" + _EN_CORD +
              r"|power|supply|psu|adapter|charger|mains|cells?|batter(?:y|ies)))")
_NEG_AUX = r"(?:(?:have|has|did|do|is|are|was|were|can|could|will) not|haven't|hasn't|didn't|don't|isn't|aren't|can't|never|not yet|without)"
_CN_UNDONE = r"(?:还|尚|仍|依旧|并|一直|都|全部|也|我){0,3}(?:没(?:有)?|未|不曾|无法|忘了?|不能)(?:完全|全部|彻底|来得及)?"
_CN_HINT = r"[^,;.!?。！？、]{0,10}"


def _pending(noun, action):
    """Negative quantifiers, passive state and agent-first negation share the same bound noun."""
    verb = "(?:" + action + ")"
    det = r"(?:all |any |both |either |the |a |an |our |my |this |that ){0,2}"
    return (r"(?<![a-z0-9_])(?:(?:none of|neither of|not all(?: of)?|no|not a single) " + det + noun +
            r" (?:(?:has|have|is|are|been|was|were|already|fully|yet|completely) ){0,5}" + verb + r"|" +
            noun + r" (?:(?:(?:(?:still|is|has|have|are) )?yet to (?:be )?)|(?:" + _NEG_AUX +
            r" (?:been |fully |completely |yet ){0,3}))" + verb + r"|" +
            _NEG_AUX + r" (?:yet |fully |completely |even ){0,2}" + verb + " " + det + noun + r"|" +
            noun + r" (?:that |which )?(?:i|we|you|they) " + _NEG_AUX + " " + verb + r")(?![a-z])")


_CN_DEVICE = r"(?:" + _CHIP_CLASS + r"|" + _PART_ID + r"|" + _COMPONENT + r")"
_CN_POWER = r"(?:" + _CN_CORD + r"|" + _CN_LEAD + r"|电源|供电|电池|线)"
_DISCONNECT = r"(?:断开|断掉|拔|关掉|关闭|关|切断|取走|拿掉|断电|摘下|移除|拆掉)"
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
    r"(?:supply|battery|source|charger|adapter) (?:is |was )?(?:still |currently )?"
    r"(?:delivering|supplying|providing|pushing|feeding) (?:current|power|voltage)|"
    r"(?:there's |there is )?still power (?:on|at|in|to|from)|not (?:an? )?(?:unpowered|de-energi[sz]ed))(?![a-z])"
)
LEFT_INSTALLED = (
    r"(?:并非|不是|并不是)(?:没(?:有)?|未|不)(?:装|贴|焊|安装|组装|贴装|装配)|"
    + _CN_DEVICE + r" *" + _CN_UNDONE + _REMOVE + r"|"
    + _CN_UNDONE + r"(?:把|将)" + _CN_HINT + _CN_DEVICE + r" *" + _REMOVE + r"|"
    + _CN_UNDONE + _REMOVE + r"(?:来|去|掉|下)? *" + _DETAIL + _CN_DEVICE + r"|"
    + _CN_DEVICE + r" *(?:仍然|依旧|还|仍|都)在(?:原位|板上|位子上|座上)|"
    + _pending(_PART_NAME, r"remov(?:e|ed|ing)|desolder(?:ed|ing)?|detach(?:ed|ing)?|taken (?:out|off)|unmount(?:ed|ing)?")
    + r"|(?<![a-z])(?:not (?:an? )?(?:bare|unpopulated|unassembled|unstuffed) (?:board|pcb)|"
    + _PART_NAME + r" (?:is |are )?(?:still |already )?(?:in place|in its socket|soldered down))(?![a-z])"
)


def state(whole, powered):
    mounted = False
    conditions = re.sub(NO_PARTS, " ", re.sub(NOT_MOUNTED," ",whole))
    if (re.search(LEFT_INSTALLED,whole) or re.search(ASSEMBLY, conditions) or re.search(INSTALLED, conditions)
            or re.search(ON_BOARD, conditions) or re.search(MOUNTED, conditions)
            or re.search(FIXED_PARTS, conditions)):
        mounted = True
    supplied = re.sub(UNLINKED, " ", re.sub(CLEARED," ",whole))
    if (re.search(NOT_ISOLATED,whole) or powered(supplied) or re.search(CONNECTED, supplied)
            or re.search(ATTACHED, supplied) or re.search(ENERGIZED_PATH, supplied)
            or re.search(ATTACHED_EQUIPMENT, supplied)):
        return "powered"
    return "assembled" if mounted else None


def patterns():
    """Serialize the explicit public expressions. Private fragments are expanded above."""
    names = ("ASSEMBLY", "OFF", "ENERGY", "CONNECTED", "NO_PARTS", "INSTALLED",
             "ATTACHED", "UNLINKED", "ON_BOARD", "CONDITION_NOTE", "NOTE_REQUEST",
             "CLEARED", "NOT_MOUNTED", "MOUNTED", "NOT_ISOLATED", "ENERGIZED_PATH",
             "FIXED_PARTS", "ATTACHED_EQUIPMENT", "LEFT_INSTALLED")
    return {k:globals()[k] for k in names}
