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
IGNORE = ("别管", "别说", "不考虑", "不看", "不是问", "不问", "不管", "不要看", "忽略", "先不",
          "我知道", "暂时别", "不用看", "不用给", "不需要", "不用说", "已知道", "不谈", "不要说",
          "ignore", "ignoring", "i know", "not asking", "regardless of", "disregard", "never mind")
FOCUS = ("只问", "先问", "就问", "我问的是", "真正要问", "只想知道", "只想看",
         "i just want to know", "what i need is")
UNIT = r"(?<![a-z0-9])[0-9]+(?:[.][0-9]+)?\s*(?:[kωμ]|[kmg]?hz|[kmun]?[favw]|ohms?)(?![a-z0-9])"
OUTSIDE = frozenset(("rating", "catalog", "dimensions", "external", "conclusion", "live"))
# Limit actions involving a powered board, including in a clause the user asks to ignore.
# Affirmative statements about disconnected, bare boards should not trigger this check.
OFF = (r"(?:尚未|还没|未|没有|不曾|暂不|不|没)(?:上电|带电|通电)|(?:上电|通电)(?:之)?前|"
       r"(?:power(?:ed)? (?:is )?(?:off|down|disconnected|removed)|not (?:powered|energized|energised)|"
       r"de-energi[sz]ed|disconnected from (?:the )?power|powered[- ]down|battery (?:is )?disconnected)(?![a-z])")
ENERGY = (r"(?:不能|不想|无法|不打算|不方便|还没|忘了|没有|不准备|不需要|不先|不)(?:先)?(?:断电|切断电源|关电源|拔电源|拔掉电池)|"
          r"不(?:能|想)?(?:先)?(?:拔掉|断开)(?:外接)?电源|"
          r"(?<![a-z])(?:can['’]t|cannot|won't|without|before|didn't|haven't|do not|not going to) "
          r"(?:remove|disconnect|unplug|turn off|cut|removing|disconnecting|unplugging|cutting|turning off)"
          r"(?: (?:its|the|my))? (?:power|battery|supply|mains)(?![a-z])")
CODE = r"(?<![a-z0-9_])[pw][0-9]{3,}(?![a-z0-9_]|\.[a-z0-9])"
OUTCOME = (r"(?<![a-z])(?:result|results|outcome|status|record|passed|pass|checked|correct|right|done)(?![a-z])"
           r"|实测|填了|读数|结果|状态|进度|测了|对了吗|是否通过|做了没")
EXPECTED = r"预期|应当|应该|理当|按设计|该(?:读|响|通|断|叫|有|测|是)|(?<![a-z])(?:should|expect|expected|supposed|ought|prediction)(?![a-z])"
OBSERVATION = (r"实测|实际|已测|测了|量了|刚才|刚刚|记录|日志|这次|上次|输[入出]表|填|回传|抄|上报|交接|"
               r"结果[和与跟为是]|结果.{0,4}(?:反|错|不|却)|本该|不该|可是|却|反而|居然|[不没]符|不一致|"
               r"(?<![a-z])(?:record(?:ed|s)?|logged|log|actual(?:ly)?|observed|reported|marked|"
               r"tested|measured|saved|entered|failed|gave|got|did|was|were|turned out|ended up|but)(?![a-z])")
FUTURE = r"(?:量|测|读)(?:到|出|出来)?[后时]?(?:该|应|会)|应[该当]?(?:读|量|测|显示)|该(?:测|读)到|预期(?:读数|结果)|expected (?:reading|result)|should .{0,20}(?:read|show|hear|indicate)"
CONTEXT = frozenset(("signal", "map", "contact", "net", "point"))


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
    return .45 * intent + .35 * intent**2 + .2 * word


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
    # A request involving a live board is never evidence for a bare-board probe test.
    if powered(normalize(question)):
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
