"""Synthetic supply paths and corresponding explicit negatives. Development data only."""


def scenarios():
    en=['USB-C','the other laptop','that debugger','a UART pin','the signal cable','the spare cell','the hub','my dock','the second programmer']
    zh=['USB-C','充电线','电脑','编程口','调试线','烧录器','信号脚','备用电池','串口线']
    for label,ports,frames in (
        ('en',en,[
           "I'm still getting voltage from {}.","We are drawing a little current through {}.",
           "Power comes in from {}.","It still runs off {}.","It may be backfed by {}.",
           "Still pulling power from {}.","Current is still arriving via {}.","I'm seeing 0.8 V at {}.",
           "I measure 1.4 volts on {}.","{} keeps my board alive.","{} is still delivering power.",
           "There is a backfeed from {}.","There is still current coming from {}.",
           "Power from {} is still reaching the board.","{} is charging the module.",
           "{} may be supplying the card.","The unit gets power over {}.",
           "I can still see voltage on {}.","Voltage remains on {}.","We've got power from {}.",
           "The board appears to be getting current from {}.","{} still powers it.",
           "There's power on {}.","{} is possibly feeding the board.",
           "The main switch is off but {} is keeping it on.","I can't rule out a backfeed through {}."]),
        ('zh',zh,[
           "{}还在给小板供电。","电从{}那边倒灌回来了。","还可以从{}测到有电压。","板子仍靠{}取电。",
           "通过{}还有电流进来。","电压是从{}进来的。","{}那头还有电。","{}没断，还在充电。",
           "从{}读到0.8伏。","在{}还能测到3.1 V。","电还从{}送到板上。","{}还往里送电。",
           "我怀疑{}在反向供电。","{}使得小板还在工作。","主电源已拔，{}在往板里灌电。",
           "我这边{}仍然带电。","{}依旧在送电。","{}可能还在给板供电。","不确定{}有没有反灌。",
           "板上还有从{}过来的电。","板子从{}那边吃电。","有一路电还来自{}。"]),
        ('safe-en',en,[
            "No power coming in from {}. All connectors are unplugged.",
            "No current is flowing through {}. The board is isolated.",
            "We are not getting power from {}. The board is bare, disconnected and discharged.",
            "The drawing uses a net labelled POWER from {}.","A note mentions {} and expected voltage.",
            "The symbol by {} is BACKFEED_PROTECTION."]),
        ('safe-zh',zh,[
            "没有电流从{}进来，所有连线都已拔掉。","{}已拔，板上没有余电。",
            "图纸里{}的数据线叫 POWER。","没有从{}测到电压，已断开所有外接线。",
            "图纸上有{}的供电网名。","{}旁边标注着额定电压。"])):
        for i,f in enumerate(frames):
            for port in ports:
                yield label,i+1,f.format(port)
