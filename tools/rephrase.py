"""Verify terse questions, changed requests and combined conditions on six EDA fixtures. Inference is opt-in."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import onsite as prior, practical
from tools.practical import (BOARDS, DIGEST, FILES, LABELS, MODELS, MODES, PAPERS, STAGES,
                             base, capture, complete, contrast, cross_verify, fixtures, grade,
                             known, load, names, paths, prepare, select, stage_data, trial)

DATA = ROOT / "docs/evidence/rephrase"
SEED = "PinWitness-1.10-rephrase"
LANES = ("brief","pivot","conditions")
RECORDS = None


def sample_ids(cases,lanes):
    return practical.sample_ids(cases,lanes,seed=SEED,styles=LANES)


def development():
    """The 200 open diagnostics were used during development, never part of this score."""
    rows = load(DATA/"development.json")
    expected = Counter({(topic,lang):20 for topic in LABELS for lang in ("zh","en")})
    if (Counter((topic,lang) for topic,lang,q in rows)!=expected or
            len({base.shape(q) for _,_,q in rows})!=200 or
            any(bool(base.intent.HAN.search(q))!=(lang=="zh") or base.intent.validate(q)!=q
                for _,lang,q in rows)):
        raise ValueError("Incomplete development set")
    return rows


def validate(cases,goals,lanes,sample):
    # The program and fixtures are frozen first. Also exclude the datasets
    # opened since cross_run was written, not just the current training data.
    papers = (prior,practical,practical.prior,contrast,base)
    seen = [q for study in papers for _,_,q,_ in study.manifest()[1]]
    for rows in (load(contrast.DATA/"control.json"),load(practical.DATA/"development.json"),prior.development(),development()):
        seen.extend(q for _,_,q in rows)
    counts=base.validate(cases,goals,each=3,excluded=seen,boards=BOARDS)
    if len(sample)!=60 or sample!=sample_ids(cases,lanes) or any(type(i)!=int for i in sample):
        raise ValueError("Panel must be selected on board, language, topic and group alone")
    for (_,lang,q,_),lane in zip(cases,lanes):
        if lane=="brief" and (len(q)>38 if lang=="zh" else len(q.split())>18):
            raise ValueError("Terse request exceeds the agreed length")
    required=dict(changes=34,probes=34,log=26,coverage=23,marked=124,access=10,
                  joint=10,facts=42,powered=12,assembled=12,design=14,visits=9)
    if any(counts[k]<n for k,n in required.items()):
        raise ValueError(f"Insufficient annotation coverage {counts}")
    return counts


def manifest():
    spec=load(DATA/"manifest.json")
    if (spec["previous"]!=prior.manifest()[0]["current"] or spec["shuffle"]!=SEED or
            spec["previous"]["commit"]==spec["current"]["commit"] or
            not re.fullmatch("[0-9a-f]{40}",spec["current"]["commit"]) or
            spec["fixtures"]!={f:DIGEST(ROOT/f) for f in FILES} or
            spec["models"]!=DIGEST(ROOT/"tools/models.json") or spec["additional"]!=DIGEST(base.EXTRA) or
            any(spec[k]!=DIGEST(DATA/(k+".json")) for k in (*PAPERS,"development")) or
            set(spec["authors"])!=set(LANES) or len(set(spec["authors"].values()))!=len(LANES) or
            any(not re.fullmatch("[0-9a-f]{64}",v) for v in spec["authors"].values()) or
            load(DATA/"known.json")!=known()):
        raise ValueError("Changed program, question group, model, or native inputs")
    cases,goals,lanes,sample=[load(DATA/(k+".json")) for k in ("questions","targets","lanes","sample")]
    validate(cases,goals,lanes,sample)
    return spec,cases,goals


def replay(folder=DATA):
    return practical.replay_records(folder,DATA,RECORDS,manifest)


if __name__=="__main__":
    practical.study_cli(__doc__,DATA,manifest,replay)
