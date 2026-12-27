"""Test the seventh protocol without loading any answers or mimicking a recorded run."""
from collections import Counter
from contextlib import ExitStack
from itertools import combinations
import unittest
from unittest.mock import patch

from tools import bilingual as b


class PairTest(unittest.TestCase):
    def setUp(self):
        self.cases=[]
        self.goals=[]
        self.pairs=[]
        for scene in b.BOARDS:
            for a,c in combinations(b.LABELS,2):
                self.add(scene,"en",a,"en",c)
            for goal in b.LABELS:
                for _ in range(2):
                    self.add(scene,"zh",goal,"en",goal)

    def add(self,scene,lang,a,other,c):
        n=len(self.cases)
        self.pairs.append([n+1,n+2])
        for t,l in ((a,lang),(c,other)):
            self.cases.append([scene,l,"Artificial structural check "+str(len(self.cases)),t])
            self.goals.append(dict(items=[],need="",fact=""))

    def validate(self):
        # Isolate the additional pairing rules from the common per-question
        # quotas, fixture checks and language detector.
        count=Counter(marked=128,changes=32,probes=32,log=32,coverage=32,
                      facts=40,joint=10,access=10,assembled=10,powered=10)
        with ExitStack() as stack:
            stack.enter_context(patch.object(b.prior,"manifest",return_value=({},[],[])))
            stack.enter_context(patch.object(b.base,"manifest",return_value=({},[],[])))
            stack.enter_context(patch.object(b.base,"validate",return_value=count))
            stack.enter_context(patch.object(b,"load",return_value=[]))
            b.validate(self.cases,self.goals,self.pairs)

    def test_pair_score_is_an_intersection(self):
        self.validate()
        same,changed=b.pairs_by_objective(self.cases,self.pairs)
        self.assertEqual((len(same),len(changed)),(50,50))
        result=([None]*200,[True]*200,[None]*200)
        result[2][same[0][0]-1]=False
        result[1][changed[0][1]-1]=False
        self.assertEqual(sum(b.complete(result)),198)
        self.assertEqual(sum(b.paired(result,self.pairs)),98)

    def test_no_reusing_a_question_or_substituting_an_answer(self):
        self.pairs[1][0]=1
        with self.assertRaises(ValueError):
            self.validate()
        self.pairs[1][0]=3
        self.goals[-1]["need"]="powered"
        with self.assertRaises(ValueError):
            self.validate()

    def test_background_and_goals_cannot_be_removed(self):
        self.cases[0][2]="No overlap."
        with self.assertRaises(ValueError):
            self.validate()
        self.cases[0][2]=self.cases[1][2]
        self.cases[1][3]=self.cases[0][3]
        with self.assertRaises(ValueError):
            self.validate()

    def test_each_scene_has_its_own_bilingual_pairs(self):
        self.cases[-1][0]=self.cases[0][0]
        with self.assertRaises(ValueError):
            self.validate()

    def test_encoder_oracle_and_board_hash(self):
        views,doc,pins,cards,_,totals=b.motion_check.context()
        self.assertEqual(len(pins),36)
        self.assertEqual((len(cards),totals["matched"]),(27,19))
        self.assertEqual(doc["plan"]["id"],b.motion_check.PLAN)
        self.assertEqual((cards["P007"]["recorded"],cards["W001"]["recorded"]),("open","closed"))
        self.assertEqual(len(views["changes"][1]["evidence"]),11)
