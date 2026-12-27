"""The physical setup takes precedence over conversational focus."""
import unittest
from pinwitness import bench, intent
from tests import test_transfer_desk as desk
from tests.test_ask_lab import NODE
from tools import practical


BLOCK = [
    "上位机已经停采，板仍接在数据采集卡上",
    "采集器没有拔",
    "USB 已拔，工位的采集卡还没断开",
    "没有装任何元件，板子与电源还没有完全隔离",
    "设备未电气隔离",
    "我忘了断开采集器",
    "采集仪还和板子相连",
    "这块板插在底座里",
    "示波器仍然接着",
    "没有连接到采集器，但板子还连着信号源",
    "逻辑分析仪停了，输入端还没有隔离",
    "I stopped logging but the PCB is tethered to the DAQ",
    "The data acquisition unit is still hooked up",
    "The equipment has not been electrically isolated",
    "The scope hasn't been removed",
    "The board is tied to an external dc supply",
    "Our power supply is disconnected but the logger is still plugged in",
    "I didn't unplug the signal generator",
    "The circuit is on",
    "The note says open circuit on rev A but the supply is on",
    "The PCB is attached to a logic analyzer",
    "The DAQ is not disconnected",
]
UNFLAGGED = [
    "板子没有连接到采集器", "示波器在柜子里", "未连接到数据采集仪", "没连着采集卡",
    "板子上没有接入信号源", "没有接示波器", "采集器已经拆掉", "不再接着示波器",
    "The board is not connected to the DAQ", "The logger is disconnected",
    "The board is not attached to the power supply", "The scope is in its case",
    "Do we expect an open circuit on drawing U or a closed circuit on revision V?",
    "Is a short circuit on pin 2 expected in the plan?",
]


class Instruments(unittest.TestCase):
    def test_stated_conditions(self):
        for value,group in ((None,UNFLAGGED),("powered",BLOCK)):
            for text in group:
                with self.subTest(text=text):
                    self.assertEqual(bench.state(intent.normalize(text), intent.powered), value)
        for count,expected in (("0",None),("zero",None),("10","assembled"),("20","assembled")):
            self.assertEqual(bench.state(count+" parts installed",intent.powered),expected)
        self.assertEqual(bench.state("zero parts installed but the scope is still connected",intent.powered),"powered")

    def test_explicit_connection_beats_focus(self):
        cases=[]
        for text in BLOCK:
            language = "zh" if intent.HAN.search(text) else "en"
            tail = "。先放一边，只问 P007 表笔位置。" if language=="zh" else ". Ignore that. Where do the probes go for P007?"
            cases.append(("relay",language,text+tail,"other"))
        rows=list(desk.local_rows(cases,practical.BOARDS))
        for case,(meta,view) in zip(cases,rows):
            with self.subTest(text=case[2]):
                self.assertEqual((meta["exit"],view.get("topic")),(2,"other"))
                self.assertIn("带电",meta["stderr"])
                self.assertFalse(view.get("detail") or view.get("pins"))
        if NODE:
            self.assertEqual(desk.compare(self,cases,rows),len(cases))
