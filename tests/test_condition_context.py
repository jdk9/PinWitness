"""Check the physical state separately from the selected topic."""
import unittest
from pinwitness import bench, intent


class ConditionsInContext(unittest.TestCase):
    def check(self, condition, *requests):
        for q in requests:
            with self.subTest(q=q):
                state = bench.state(intent.normalize(q),intent.powered)
                self.assertEqual(state,condition)

    def test_fitted_parts_are_not_cancelled_by_isolation(self):
        self.check("assembled",
            "阻容都拿下了，隔离器还在板上。接下来量哪边？",
            "已经装好件，供电也断掉了。可以开始了吗？",
            "电压读数已归零，收发模块焊在反面，怎么定位开路？",
            "小板上只焊了比较器，能照裸板检查吗？",
            "All external leads are off. The pull-downs have been fitted.",
            "There are no external leads and one buffer is soldered in.",
            "Both isolators remain installed on this otherwise bare board.",
            "What should I measure with shunts already mounted?")
        self.check(None,
            "No pull-ups have been installed. Which pads are in P011?",
            "Unpopulated PCB, no buffers soldered. Report W003.",
            "驱动器还没焊上。W003 应该怎么测？")

    def test_stored_energy_and_docs(self):
        self.check("powered",
            "Main power off. Still some charge across a filter capacitor.",
            "There is still a small voltage on our input rail.",
            "Still a bit of energy in the bulk caps. How about W005?",
            "The cell on this board is active.",
            "Empty cell on a form. The battery is still connected at the other end.",
            "检查单没填，电源夹子扣在板上。现在能不能探？",
            "夹子扣在哪个针才好？旁边那块板还在供电。")
        self.check(None,
            "Copy the skipped cell on my log sheet.",
            "Every cell on the inspection worksheet is blank.",
            "Two rows below. Did we enter a value in the cell on our results table?",
            "P011 和 W003 这两步，夹子扣在哪个针才方便？")

    def test_links_and_backplanes(self):
        self.check("assembled",
            "位置上留着零欧跳线，其他全拆了。能量吗？",
            "只补焊了一个 0R，能用裸板的通断要求吗？",
            "I installed a zero-ohm link for the test. Where do the probes go?",
            "The solder bridges are still in place. Is that OK?")
        self.check("powered",
            "还接在背板上，照图复测通断可以吗？",
            "未上电，但是控制板装在整机内，查 W001。",
            "It is wired into the main system. Please show me a check.",
            "The connector is mated to the controller. May I start?")
        self.check(None,
            "电阻规格写着 0R，独立空板没有装件，查 P001。",
            "Bare unpowered board, no links fitted. Which pair is W001?",
            "跳线还在袋子里，板上是空的。")

if __name__=="__main__":
    unittest.main()
