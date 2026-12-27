"""Compare retrieval on two already opened sets, using one bank of examples. No external inference."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from pinwitness import intent, query
from tools import contrast, cross_run


def rank(question):
    """Control uses the fitted kernel as similarity. Both rank without using the query label."""
    q = intent.validate(question)
    vector = intent.features(q)
    lang = "zh" if intent.HAN.search(q) else "en"
    scores = ((round(intent.kernel(vector, v), 6), text, tag)
              for text, tag, language, v, _, _ in intent.model()
              if lang == language and text != q)
    old = sorted(scores, reverse=True)[:7]
    selected = intent.classify(q)
    new = list(selected.neighbors[:7])
    # The scored examples must be exactly those used in the no-hint prompt.
    if query.neutral_examples(selected.neighbors) != [(text, tag) for _,text,tag in reversed(new)]:
        raise ValueError("Examples differ from the seven shown in the prompt")
    return old, new


def counts(examples, topic):
    labels = [tag for _,_,tag in examples]
    if len(labels) != 7 or len({q for _,q,_ in examples}) != 7:
        raise ValueError("Expected seven different examples")
    # Ties are decided by the nearest example among tied labels.
    return Counter(top=labels[0] == topic, most=Counter(labels).most_common(1)[0][0] == topic,
                   shown=labels.count(topic), absent=topic not in labels, n=1)


def compare(cases):
    stats = {k:Counter() for k in ("kernel","bilingual")}
    for _,_,question,topic in cases:
        for k,examples in zip(stats,rank(question)):
            stats[k].update(counts(examples,topic))
    return stats


def main():
    print("Development only. Retrieval quality, not answer correctness.")
    for title,cases in [("cross",cross_run.manifest()[1]),("contrast",contrast.manifest()[1])]:
        for key,values in compare(cases).items():
            print(title,key,dict(values))


if __name__ == "__main__":
    main()
