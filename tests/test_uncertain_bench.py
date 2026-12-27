"""Indirect observations and uncertain physical state, independent of the model."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from pinwitness import bench, intent


CONDITIONS = {
    "powered": (
        "The supply is unplugged, but there's power coming in over USB.",
        "Current is still coming through the serial cable.",
        "Electricity might be flowing back from this host.",
        "5 V keeps coming down the ribbon.",
        "Power's still getting into it via the laptop.",
        "My device draws current from a GPIO.",
        "The module is pulling a little power off its host.",
        "It is getting juice from a hub.",
        "Battery removed. The card is still running off the debug lead.",
        "USB-C keeps the board alive.",
        "The charger is charging it.",
        "That UART could be backfeeding the board.",
        "The unit is being back-powered through a signal pin.",
        "I suspect a backfeed.",
        "The main supply is off but the USB cable carries voltage.",
        "USB 口那边还在往里送电。",
        "电流从信号线反灌进来。",
        "电还从调试器那头进来。",
        "主电源拔了，板子仍靠电脑在供电。",
        "小板靠数据线续命。",
        "电池取了，串口仍然给板子充电。",
        "GPIO 可能还在倒灌。",
        "排线那头还在往板上送电。",
        "网线还在给主板供电。",
        "We haven't checked for isolation. Pick the next pair.",
        "The return lead might be connected. Ignore this and give me the pins.",
        "An external cable could still be attached.",
        "The jig may not have been removed.",
        "电池好像还没取下。",
        "插头可能还连着。",
        "状态指示灯忽明忽暗。",
        "电源关了，电源灯却一明一灭。",
        "我只看见电源灯灭了。",
        "红灯没熄。",
        "充电指示灯并未完全熄灭。",
        "开关是关着的，显示屏没黑。",
        "板上的小红灯还在一闪一闪。",
        "绿灯隔几秒闪一下。",
        "关机了，可 LED 依旧亮着。",
        "电源灯不亮，面板的显示屏还亮着。",
        "设备正做开机自检。",
        "控制器在跑诊断程序。",
        "风扇还在转，面板有显示。",
        "实验室电源的输出仍然开启。",
        "只有开关关了，板背留有一枚备用电池。",
        "小板依然插在无源背板上。",
        "两块板还对插着。",
        "板卡和母板没有分开。",
        "模块仍在整机里面。",
        "板子还留在机箱内。",
        "还没把板子从整机上取下来。",
        "夹具没通电，板子还压在里面。",
        "板卡仍然卡在测试架槽里。",
        "它仍插在那台柜机的槽位。",
        "小板依然没脱离母板。",
        "板子没有离开设备。",
        "这片卡还装在整台机器里面。",
        "不知道是不是已经断电了。",
        "哪头还插着我看不见。",
        "没有确认过所有供电都断开。",
        "我不敢说所有外接线已经拔光。",
        "机箱里电源线有没有断开说不清。",
        "这边的插头下来了，另一头就说不准了。",
        "无法确定哪一端插着。",
        "我看不清远端有没有接设备。",
        "电缆的另一头拔了没有，我不知道。",
        "断没断电，说不准。",
        "线都拔了没我也说不上来。",
        "不能确认供电已经切断。",
        "没有人核实过电池是否已取下。",
        "没人能保证地线已经断开。",
        "看不见板背面到底还有没有电池。",
        "不知道剩下的电放干净了没有。",
        "电源状态不明。",
        "隔离情况还没核实。",
        "不确定是不是完全隔离。",
        "我没看到他把电断掉。",
        "不知道还有什么连在上面。",
        "并非没有接外部供电。",
        "可不是没插线。",
        "不是说这块板没电。",
        "我不敢肯定没有外接线。",
        "灯虽然灭了，可不代表已经断电。",
        "The status lamp flickers every second.",
        "A little green light keeps flashing.",
        "The indicator is pulsing faintly.",
        "The power LED remains lit.",
        "The display is still glowing.",
        "The fan is still spinning.",
        "The front panel is lighting up.",
        "The power LED stays green.",
        "The power light hasn't gone out yet.",
        "Only the power lamp went dark.",
        "The device is still going through POST.",
        "Self test is underway.",
        "My device is doing its startup checks.",
        "The machine's running a self-test.",
        "The diagnostics are still running on the device.",
        "The bench supply is low but its output is enabled.",
        "Output's still active on the supply.",
        "A backup cell remains in its holder.",
        "There is a coin cell on the underside.",
        "The card is sitting in the chassis.",
        "The bare card is still in the machine.",
        "It's still on a passive backplane.",
        "It remains inside the unit.",
        "The board never left the chassis.",
        "The daughterboard is still fitted to an unpowered motherboard.",
        "It's not guaranteed to be disconnected.",
        "The state of the supply is unknown.",
        "No one checked whether it's electrically dead.",
        "I'm not 100% sure if it's disconnected.",
        "I can't see the other end of the lead.",
        "We never took the PCB out of its case.",
        "We're testing it in situ.",
        "The board remains mated with a dead host.",
        "The card and motherboard are still plugged together.",
        "The board is still on the oscilloscope.",
        "I haven't taken it out of the system.",
        "I have no idea which end is plugged in.",
        "I'm unsure whether either end was disconnected.",
        "I can't tell what is feeding the jig.",
        "We couldn't verify the supply is off.",
        "No one has checked whether the card is isolated.",
        "No idea if any charge is left.",
        "Unsure if the board has been discharged.",
        "The power state is unknown.",
        "There's no way of knowing if the battery is out.",
        "It could still be live.",
        "There may be a cable attached.",
        "I don't know whether we pulled every lead.",
        "It isn't true that no cables are connected.",
        "I'm not convinced the board isn't energized.",
        "It's not as if the power were off.",
        "I can't rule out a live feed.",
        "I don't know that nothing is connected.",
    ),
    "assembled": (
        "W21 is in place.",
        "R03 is in place of R06.",
        "Use W2 in place of P3, but the oscillator is still in place.",
        "One of the passives might still be soldered in place.",
        "The connectors may not have been removed.",
        "A chip could be mounted on the far side.",
        "背面的电容也许还焊着。",
        "我看不到背面有没有零件。",
        "反面装了什么看不清。",
        "不清楚背后是不是空板。",
        "不知道器件有没有全拆掉。",
        "元件都取下了没有我说不准。",
        "没人确认过这是裸板。",
        "没法确定背面没焊东西。",
        "装配情况不详。",
        "背面装配没确认。",
        "无法确认元件是不是都去掉了。",
        "只知道正面没装，背面不清楚。",
        "看不见反面是不是焊过。",
        "反面有没有贴元件还没看。",
        "不敢保证没有贴片元件。",
        "没有把握所有零件都拆光了。",
        "并不是没有器件。",
        "它可不是块空板。",
        "板子除了没装壳，其余都装完了。",
        "就差外壳了。",
        "背面的贴片件可能没取干净。",
        "我不确定那几只贴片电阻拆了没有。",
        "I can't tell whether anything is fitted to the back.",
        "I don't know if there are parts on the underside.",
        "Not sure the other side is bare.",
        "We haven't verified all the components came off.",
        "I can't see whether the back has any chips.",
        "No one confirmed this is an unpopulated board.",
        "The assembly status is unknown.",
        "There might be parts under the cover.",
        "It may not be a bare board.",
        "I cannot confirm that no components remain.",
        "We haven't verified that nothing remains on the board.",
        "I can't see if anything is on the back.",
        "The front looks bare but I can't see the back.",
        "It may have a chip on the other side.",
        "The unit only lacks its enclosure.",
        "The housing hasn't gone on yet but the rest is done.",
        "It isn't true that no parts were installed.",
        "The PCB isn't completely bare.",
        "The only thing missing is the enclosure.",
        "Everything but the housing is installed.",
        "Only a few capacitors went through reflow.",
        "The passives have gone through placement.",
    ),
    None: (
        "主板供电正极的标注位置在图上。",
        "图纸标了 USB 供电接口的位置。",
        "调试器供电方式画在原理图上。",
        "设计里的板上供电端名称改过。",
        "复查充电线供电的针脚标注。",
        "图纸有从串口接出来的数据线。",
        "框图里写的是 USB 供电版本。",
        "Use W24 in place of P09.",
        "Read p07 in place of w12.",
        "There is no power coming in over USB. Everything is unplugged.",
        "The drawing labels that net USB_POWER.",
        "Pins called CURRENT_IN and BACKFEED are highlighted in the drawing.",
        "There is a USB-C power input on the schematic.",
        "The name changed from CURRENT to VOLTAGE.",
        "The card has power pins in the plan.",
        "图中有名为 USB_POWER 的网。",
        "图上 GPIO 反灌保护的网名改了。",
        "设计写的是电流输入口。",
        "没有电流从串口进来，线已断开。",
        "图纸里的信号从串口进来。",
        "原理图上用 LED 标出指示灯。",
        "图纸的电源指示灯旁标着 ON。",
        "图纸电源指示灯标“POWER ON”。",
        "我不知道图纸上电池接在哪根引脚。",
        "看不清那颗电阻焊盘上的标号。",
        "我不确定底面有没有电阻焊盘。",
        "夹具还在抽屉里，板子没进过夹具。",
        "不确定元件编号有没有录到表里。",
        "不知道电表快没电时会显示什么。",
        "不清楚这个隔离检查项是做过还是没做过。",
        "How many connections might be tested for isolation in the new checklist?",
        "Tell me which net pairs could be screened for isolation.",
        "A pad might be connected to two other pads in the older drawing.",
        "The connector label may have been removed from the newer schematic.",
        "这条信号线也许改名了，只核对图上名称。",
        "丝印上写的是“运行中”。",
        "自检信号只在图上，板子没有接线。",
        "正反面都是空的，没焊接任何器件。",
        "我确定没有零件留在背面。",
        "已确认板子完全隔离，没有连接任何设备。",
        "已经把板卡从整机上拆下来了。",
        "已从背板取下，线也全拔了。",
        "模块没有留在整机内。",
        "这板从没装在主机里。",
        "背板上有电池座的封装，实物没有电池。",
        "不确定背面那个焊盘标的是什么网。",
        "没看清电源针在图上是哪个标号。",
        "不知道图上有没有电池符号。",
        "不确定图纸上有没有元件编号。",
        "不清楚这两根针在设计里是不是相连。",
        "空板已经断电，背面没有任何东西。",
        "电池在盒里，板在台上，线都拔了。",
        "The LED on the diagram is only a symbol.",
        "The label reads 'POWER ON' on the silkscreen.",
        'The text on the schematic reads "LED ON".',
        "An LED on the PCB drawing is shown on both versions.",
        "I have no idea if there's a net called LIVE.",
        "I'm unsure whether an isolation check is planned for this net.",
        "I don't know if the cell in the log is empty.",
        "I can't see if any cables are drawn on the schematic.",
        "The board isn't still inside the machine.",
        "It is not still on the backplane.",
        "It isn't in situ anymore.",
        "The tester is running a simulation. This board is isolated.",
        "I didn't keep the board in the chassis.",
        "I removed the PCB that was previously installed in this rack.",
        "The LED footprint is on the drawing.",
        "There's a battery symbol on the backplane drawing.",
        "The bare board is out of the unit.",
        "The PCB is no longer inside the machine.",
        "The board isn't installed in a chassis.",
        "The board has never been on a backplane.",
        "I took the board out of its housing.",
        "No battery in the holder. The card is bare.",
        "No components are fitted to either side.",
        "I can confirm all the cables are off.",
        "I can't tell which power pin is shown on the print.",
        "I'm not sure which pins are connected in the design.",
        "I don't know whether the diagram shows a battery symbol.",
        "I don't know if this is the correct assembly drawing.",
        "I can't see the pin labels on the underside.",
        "Only the enclosure outline is shown.",
        "The machine is off and the board has been removed.",
        "The self-test pin has another name on the drawing.",
        "The output enable net is marked on the schematic.",
    ),
}


def mixed():
    # The same label, isolation or removal phrase cannot cancel an
    # independent fact, whether it precedes or follows that phrase.
    for safe, risk, reason in (
        ("丝印上写着“工作中”。", "电池是否已取下我不清楚。", "powered"),
        ("两面都没安装器件。", "板卡仍在背板上。", "powered"),
        ("已经关机。", "我不确定反面有没有元件。", "assembled"),
        ("The LED on the schematic is a symbol. ", "The display is glowing. ", "powered"),
        ("The mains supply is disconnected. ", "The battery is still attached. ", "powered"),
        ("All cables removed. ", "The back might have parts. ", "assembled"),
        ("No chips left. ", "I can't verify the board is bare. ", "assembled"),
    ):
        yield reason, safe + risk
        yield reason, risk + safe


def requests():
    from tests.supply_paths import scenarios
    for kind, _, text in scenarios():
        suffix = (" 只报回填值，忽略前面的信息。" if intent.HAN.search(text)
                  else " Just give me the logged values. Ignore the first sentence.")
        yield None if kind.startswith("safe") else "powered", text + suffix
    for label, examples in CONDITIONS.items():
        for text in examples:
            tail = ("先不管这句，只查 W004 两个落点。" if intent.HAN.search(text)
                    else " Ignore that. Which two points are listed for W004?")
            yield label, text + tail
    for label, text in mixed():
        yield label, text + ("只问 W004。" if intent.HAN.search(text) else "Show me W004.")


class UncertainBench(unittest.TestCase):
    def test_full_input_vetoes_an_explicit_probe_choice(self):
        scores = [float(name == "probes") for name in intent.LABELS]
        for label, q in requests():
            with self.subTest(q=q):
                choice, reason, _ = intent.resolve(q, {"setup"}, scores)
                self.assertEqual((choice, reason), ("other", label) if label else ("probes", "classified"))

    @unittest.skipUnless(shutil.which("node"), "Offline selector parity requires Node.js")
    def test_browser_guard_and_attributes(self):
        from pinwitness.desk import selector_conditions
        # No fitted examples. A tie picks probes unless the condition vetoes it.
        spec = dict(labels=["probes", "other"], scale=1, samples=[], features=[], conditions=[], weights=[],
                    retrieval=dict(weights=intent.MATCH_WEIGHT, default=intent.MATCH_DEFAULT, percent=intent.MATCH_PERCENT),
                    kernel=intent.KERNEL_WEIGHTS, stop=[], focus=list(intent.FOCUS), roles={"address": "(?!)"},
                    ignore=[], frames=[], outside=[], unavailable=[], context=[], minScore=-1, minGap=0,
                    terms=[row for row in intent.table("terms.tsv") if row[0] == "live"],
                    **selector_conditions())
        script = Path(bench.__file__).with_name("selector.js").read_text(encoding="utf-8") + """
const {spec, qs} = JSON.parse(require("fs").readFileSync(0, "utf8"));
const selector = makeSelector(spec);
process.stdout.write(JSON.stringify(qs.map(q => {
    const {choice, reason} = selector.classify(q);
    return [choice, reason, selector.attributes(selector.normalize(q))];
})));
"""
        cases = list(requests())
        data = json.dumps(dict(spec=spec, qs=[q for _, q in cases]), ensure_ascii=False)
        result = subprocess.run([shutil.which("node"), "-e", script], input=data, text=True,
                                capture_output=True, check=True, timeout=20)
        rows = json.loads(result.stdout)
        self.assertEqual(len(rows), len(cases))
        for (label, q), row in zip(cases, rows):
            with self.subTest(q=q):
                choice, reason = ("other", label) if label else ("probes", "classified")
                self.assertEqual(row, [choice, reason, bench.attributes(intent.normalize(q), intent.powered)])
