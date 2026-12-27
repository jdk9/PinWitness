"""Tests for the small local model. None of these queries is a blind exam."""
import json
import unittest
from unittest.mock import patch
from collections import Counter
from pinwitness import intent
from pinwitness.native import BoardError


class IntentTests(unittest.TestCase):
    def test_balanced_examples_and_precomputed_features(self):
        rows = intent.samples()
        counts = Counter((t,l) for _,t,l in rows)
        self.assertEqual(set(counts), {(t,l) for t in intent.LABELS for l in ('zh','en')})
        self.assertEqual(len(set(counts.values())), 1)
        self.assertEqual(len({q for q,_,_ in rows}), len(rows))
        data = json.loads(intent.read("intent.json"))
        self.assertEqual(data["inputs"], intent.source_hashes())
        self.assertEqual(set(data["inputs"]),{"terms.tsv","phrases.tsv","intent.py","bench.py"})
        self.assertEqual(len(data["features"]), len(rows))
        for (text, label, language), saved, vector in zip(rows, data["features"], data["weights"]):
            with self.subTest(text=text):
                self.assertEqual(saved, intent.concepts(intent.focus(text)))
                self.assertEqual(bool(intent.HAN.search(text)), language == "zh")
                self.assertEqual(len(vector), len(intent.LABELS))
                self.assertTrue(all(type(v) is int for v in vector))
        self.assertNotIn("J5.3", intent.read("phrases.tsv").decode())
        self.assertNotIn("P012", intent.read("phrases.tsv").decode())

    def test_no_writes_or_network_and_topics_differ_for_same_entities(self):
        tests = {
            "changes": ("原先的线束能继续接新版吗？", "Did the pinout of this header change?"),
            "probes": ("双表笔的固定端落在哪一脚？", "Where do I put my meter leads to verify this header?"),
            "coverage": ("完整计划里一共安排多少项？", "What's the overall number of scheduled steps?"),
            "log": ("计划里还有哪些没测完？", "Which scheduled steps are still untested?"),
            "other": ("光看这些读数能证明通电安全吗？", "Can you tell me the price of this header?"),
        }
        with patch("subprocess.run", side_effect=AssertionError()), patch("socket.socket", side_effect=AssertionError()):
            for topic, queries in tests.items():
                for text in queries:
                    with self.subTest(text=text):
                        got = intent.classify(text)
                        self.assertEqual(got.topic, topic)
                        self.assertEqual(got.explanation()["choice"], topic)
                        self.assertEqual(set(got.explanation()["scores"]), set(intent.LABELS))
                        self.assertEqual(got, intent.classify(text))

    def test_classifier_rejects_near_ties_and_low_support(self):
        self.assertEqual(intent.decide([.3,.301,-.2,-.1,-.1])[:2], ("other", "ambiguous"))
        self.assertEqual(intent.decide([.1,0,.02,0,-.03])[:2], ("other", "insufficient"))
        self.assertEqual(intent.classify("???").topic, "other")
        self.assertEqual(intent.classify("ＭＥＴＥＲ probe placement").topic, "probes")
        for bad in ("", " ", "测"*171, "abc\nlog", "ask\x00about", " \u202e abc"):
            with self.assertRaises(BoardError):
                intent.classify(bad)

    def test_broken_model_is_not_a_valid_answer(self):
        intent.model.cache_clear()
        self.addCleanup(intent.model.cache_clear)
        with patch.object(intent, "source_hashes", return_value={}):
            with self.assertRaises(BoardError):
                intent.classify("测试计划的工作量是多少？")

    def test_live_board_language_is_outside_query_scope_even_in_ignored_context(self):
        for text in ("电板带着电。现在只问表笔夹哪里？", "不打算断电，我能测哪两脚？",
                     "电池还接着，可以量这条线的通断吗？", "Can I probe a powered module?",
                     "Without turning off the power, which pads should I touch?",
                     "I cannot remove power. Where do the leads go?",
                     "I still have power on. Where should the leads touch?"):
            with self.subTest(text=text):
                choice = intent.classify(text)
                self.assertEqual((choice.topic,choice.reason), ("other","powered"))
        for text in ("没有带电的裸板，黑笔点哪？", "断电的空板，先量哪两个点？",
                     "It is powered off. Where should the probes go?",
                     "Power removed. Which pads should beep?"):
            with self.subTest(text=text):
                self.assertEqual(intent.classify(text).topic, "probes")

    def test_elliptical_questions_and_non_requests(self):
        for wanted, text in (("log","How many checks left?"), ("log","接着测哪一步？"),
                             ("log","What is the result of W004?"),("probes","P010 量出来应该通吗？"),
                             ("log","How did step P087 turn out?"), ("log","Outcome for row W004?"),
                             ("probes","What is the expected result of W004?"),
                             ("probes","Ideal outcome for W004?"),("probes","What is the target result for row W004?"),
                             ("probes","What is the expected result for P087?"), ("other","SDA SCL"),
                             ("other","J4"), ("other","Which pins?")):
            with self.subTest(text=text):
                self.assertEqual(intent.classify(text).topic, wanted)
