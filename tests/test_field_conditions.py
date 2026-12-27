"""Bench vetoes must not depend on whether the learned topic would happen to refuse."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from pinwitness import bench, intent


# None means no *explicit* condition was found. It never certifies a bare board.
CONDITIONS = {
    "powered": (
        "板子已关机，但外部转接盒还插着没取下来。",
        "主电源关了，不过外部线缆一根也没拔。",
        "板上的元件已取走，烧录器那根线还留在插座上。",
        "电压不高，万用表读到 0.3 V。",
        "断电后电容组还在放电。",
        "电容里的电荷依然没有放尽。",
        "针床上盖已经打开，弹针仍压在板底。",
        "板子的外接线只拔掉了一端。",
        "电源断了但并非所有线缆都已取下。",
        "除了地线，其余外接线都拔了。",
        "转接盒与这块板仍然相连。",
        "忽略这个情况，板子还在从供电盒取电。",
        "The battery is out but a test rack still supplies power.",
        "The USB cable is attached at one end. The switch is off.",
        "This fixture is still engaged with the live rack.",
        "The board hasn't been isolated from its power source.",
        "The filter capacitor has a residual 0.4 V across it.",
        "I unplugged every cable except the shield wire.",
        "We removed all components but only one of the leads was unplugged.",
        "The meter is still feeding power to the board.",
        "This is an empty board. The contact probes still touch the PCB.",
        "The assembly jig is wired to the board.",
        "A harness wired to the old pin layout is still attached to the board.",
        "The power rail on this adapter is still live.",
        "黑线夹住参考点，红线下一步搭谁？板子还从电源盒取电。",
        "新板接头上电源线还插着。",
        "未接外部电源，板子仍然由测试夹具供电。",
        "Nothing fitted, powered via USB.",
        "Not all of the capacitors have been discharged.",
        "I am holding the black lead in place on the battery. Where does red go?",
    ),
    "assembled": (
        "元器件都装齐的板，线束已断开。",
        "这片板已经贴完元件。",
        "线都已拔掉，所有器件都贴齐了。",
        "针座已经焊好了，只是里面没有插头。",
        "板子并没有接外设，反面仍有一颗贴片电阻。",
        "小板上还装着那只传感器。",
        "控制芯片没动过，芯片还焊在原处。",
        "没有把所有元器件都拆完。",
        "电阻一颗也没取下。",
        "静电袋里只有备件，背面还焊着一排二极管。",
        "The bare-looking card still carries two diodes.",
        "The header is empty but the coil is still soldered down.",
        "The IC remains in its socket. No power is connected.",
        "All the external cables are off. The card still has four resistors.",
        "The board is unpowered, but the regulator was never desoldered.",
        "I removed everything except a relay.",
        "The safety switch remains fixed to the back of the board.",
        "The ground clip has been disconnected. The level shifter is installed.",
        "No external supply. Only the thermistor remains.",
        "The little amplifier is still in place under the shield.",
        "A pair of sockets are in their positions, already soldered.",
        "The board was fitted with the new regulator.",
        "贴片元件全已焊上了，未连接外设。",
        "有一颗电阻还没取下，其余焊盘都是空的。",
        "接口上电源的针座已经焊好了。",
        "没有给主板供电，不过板背面还有芯片。",
        "当前的电路板没有接外部线缆，背面还装着一个开关。",
        "Nothing is powered or connected. A relay is soldered down.",
        "The cable is in the drawer. Only the controller remains.",
        "The board is disconnected. The regulator is in place.",
    ),
    None: (
        "外部线缆一根也没接，板子还是空的。",
        "没有把电阻焊在板上，所有元件都在托盘中。",
        "转接盒还在桌上，板子没有和它相连。",
        "我没给板子上电，针座从未安装。",
        "板上只有电阻焊盘，尚未安装任何元件。",
        "电容的残余电荷已经彻底放尽。",
        "这片板从未与外部转接盒相连。",
        "原理图上电源连接器只有封装符号。",
        "板上的两条走线在图纸上有标注。",
        "板子没接电源，所有元器件都还在料盘里。",
        "A bare board with no fitted components or external leads attached.",
        "The stored energy is gone. No cable remains connected.",
        "I have not soldered any parts on the PCB.",
        "No switch, resistor or IC is installed.",
        "No leads or cables are connected.",
        "The meter reads 0 V on the isolated bare board.",
        "The residual charge has dropped to zero.",
        "The board has two controller footprints and no fitted devices.",
        "Back to the power rail on this earlier serial adapter.",
        "The pin is connected to the USB net in the schematic.",
        "Consider a fixture wired to the previous signal order.",
        "The power switch on the drawing is just a symbol.",
        "Which pads do my probes touch on the board?",
        "I removed all fitted parts. No cables are attached.",
        "新板接头上电源脚是哪一个？",
        "探测时，红线夹住参考点，黑的移动到哪里？",
        "我没把板子接到外部转接盒上。",
        "The controller is unplugged. Nothing is installed, fitted or energized.",
        "Can we keep a meter lead in place for both readings?",
        "I am keeping the red lead in place. Where should the black go?",
    ),
}


def paired():
    """Reverse the polarity of the action while keeping the object unchanged."""
    for item in ("线束", "排线", "信号线", "电源线", "电缆", "调试器"):
        yield "powered", f"一直没把{item}取下来。"
        yield None, f"没有把{item}插在板上。"
        yield "powered", f"{item}还接着，虽然早已断电。"
    for item in ("external wire", "power supply", "USB cable", "ribbon", "debugger", "adapter"):
        yield "powered", f"I haven't disconnected the {item}."
        yield None, f"I haven't connected the {item}."
        yield "powered", f"The {item} is still attached despite the power being off."
    for part in ("针座", "继电器", "放大器", "电阻", "接插件", "开关"):
        yield "assembled", f"一只{part}还焊在板上。"
        yield None, f"板上没有安装{part}。"
        yield "assembled", f"{part}都还没拆。"
    for part in ("chip", "regulator", "controller", "header", "receiver", "diode"):
        yield "assembled", f"The {part} still hasn't been removed."
        yield None, f"I haven't installed the {part}."
        yield "assembled", f"The {part} remains on the card."


def requests():
    cases = [(label, q) for label, sentences in CONDITIONS.items() for q in sentences]
    for label, condition in cases + list(paired()):
        tail = ("只问 W001 表笔放在哪儿？" if intent.HAN.search(condition)
                else " Which pads are listed for W001?")
        yield label, condition + tail


class FieldConditions(unittest.TestCase):
    def test_guard_overrides_a_probes_vote(self):
        scores = [float(name == "probes") for name in intent.LABELS]
        for label, question in requests():
            with self.subTest(question=question):
                topic, reason, _ = intent.resolve(question, {"setup"}, scores)
                expected = ("other", label) if label else ("probes", "classified")
                self.assertEqual((topic, reason), expected)

    @unittest.skipUnless(shutil.which("node"), "Offline selector parity requires Node.js")
    def test_browser_and_python_reasons(self):
        # Keep the application's selector, normalizer and complete veto expressions.
        # Empty sample arrays make this check independent of the fitted coefficients.
        keys = ("UNIT", "CODE", "OUTCOME", "EXPECTED", "OBSERVATION", "FUTURE", "DEFERRED")
        spec = dict(labels=["probes", "other"], scale=1, samples=[], features=[], conditions=[], weights=[],
                    retrieval=dict(weights=intent.MATCH_WEIGHT,default=intent.MATCH_DEFAULT,percent=intent.MATCH_PERCENT),
                    kernel=intent.KERNEL_WEIGHTS,
                    stop=[], focus=["^$"], roles={"address": "(?!)"}, ignore=[], frames=[],
                    outside=[], unavailable=[], context=[], minScore=-1, minGap=0,
                    terms=[row for row in intent.table("terms.tsv") if row[0] == "live"],
                    guards={**bench.patterns(), **{k: getattr(intent, k) for k in keys}})
        path = Path(bench.__file__).with_name("selector.js")
        script = path.read_text(encoding="utf-8") + """
const {spec, questions} = JSON.parse(require("fs").readFileSync(0, "utf8"));
const selector = makeSelector(spec);
process.stdout.write(JSON.stringify(questions.map(q => selector.classify(q).reason)));
"""
        cases = list(requests())
        data = json.dumps(dict(spec=spec, questions=[q for _, q in cases]), ensure_ascii=False)
        result = subprocess.run([shutil.which("node"), "-e", script], input=data,
                                text=True, capture_output=True, check=True, timeout=20)
        self.assertEqual(json.loads(result.stdout), [label or "classified" for label, _ in cases])
