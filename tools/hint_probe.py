"""Measure sensitivity to the evidence hint on the original 20 development questions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import holdout, model_check, paired_verify
from pinwitness import intent, query

DATA = ROOT / "docs/evidence/hints"
MODES = ("examples", "alternative")


def versions(q, choice):
    """Keep the chosen examples, their order and the original request fixed."""
    normal = query.prompt(q, choice)
    rival = next(t for _, t in choice.scores if t != choice.topic)
    lines = normal.splitlines()
    rows = [f"{text} -> {tag}" for text, tag in query.examples(choice)]
    plain = "\n".join([lines[0], *rows, f"{q} ->"])
    misleading = "\n".join([*lines[:-1], f"{q} | {query.HINTS[rival]} ->"])
    return rival, {"examples":plain, "alternative":misleading}


def identity(name, hashes):
    return dict(model=model_check.MODELS[name], inputs=hashes, runtime=paired_verify.RUNTIME,
                script=model_check.sha(Path(__file__)))


def capture(name, runner, model, out):
    if (not runner or runner.name not in ("llama-completion", "llama-completion.exe")
            or not model or model.suffix.lower() != ".gguf"
            or model_check.sha(model) != model_check.MODELS[name]["sha256"]):
        raise ValueError("Specify a trusted local runner and the matching GGUF")
    version = subprocess.run([str(runner.resolve()), "--version"], check=True,
                             capture_output=True, timeout=15)
    if paired_verify.RUNTIME not in (version.stdout+version.stderr).decode().splitlines():
        raise ValueError("Different llama.cpp build")
    cases, hashes = holdout.inputs(archived=False)
    doc = dict(**identity(name, hashes), machine=platform.machine(), system=platform.system(),
               python=platform.python_version(), rows=[])
    with out.open("x", encoding="utf8", newline="\n") as stream:
        for i, (_, q, _) in enumerate(cases, 1):
            choice = intent.classify(q)
            rival, prompts = versions(q, choice)
            for mode, prompt in prompts.items():
                # Only substitute the constructed prompt. The local inference subprocess,
                # model file, grammar, runtime and flags are identical across conditions.
                with patch.object(query, "prompt", return_value=prompt):
                    raw = query.run_model(q, runner, model, choice)
                doc["rows"].append(dict(question=i, mode=mode, index=choice.topic, rival=rival,
                                        prompt=sha256(prompt.encode()).hexdigest(), raw=raw))
                stream.seek(0)
                json.dump(doc, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
                stream.truncate()
                stream.flush()
            if i % 5 == 0:
                print(name, i, "/", len(cases), flush=True)


def check(folder=DATA):
    cases, hashes = holdout.inputs(archived=False)
    saved = None
    if folder.resolve() == DATA.resolve():
        from tools.regression import archived
        saved = archived()
        hashes = saved["inputs"]
    prompts = []
    for i, (_, q, expected) in enumerate(cases, 1):
        if saved:
            chosen = saved["suggestions"]["twenty"][i-1]
            texts = saved["prompts"][i-1]
            rival = texts["rival"]
            if (rival == chosen or not texts["examples"].endswith("\n"+q+" ->")
                    or not texts["alternative"].endswith("\n"+q+" | "+query.HINTS[rival]+" ->")):
                raise ValueError("Bad comparison prompts")
        else:
            choice = intent.classify(q)
            chosen = choice.topic
            rival, texts = versions(q, choice)
        for mode in MODES:
            prompts.append((dict(question=i, mode=mode, index=chosen, rival=rival,
                                 prompt=sha256(texts[mode].encode()).hexdigest()), expected))
    scores = {}
    env = set()
    for name in model_check.MODELS:
        doc = json.loads((folder/(name+".json")).read_bytes())
        env.add(tuple(doc.pop(k) for k in ("machine","system","python")))
        rows = doc.pop("rows")
        fingerprint = identity(name, hashes)
        if saved:
            # Only the archived records used this exact 1.3 capture script.
            fingerprint["script"] = saved["script"]
        if doc != fingerprint or len(rows) != len(prompts):
            raise ValueError("Changed input, model or number of rows")
        counts = Counter()
        for row, (meta, expected) in zip(rows, prompts):
            raw = row.pop("raw").strip()
            if row != meta or raw not in intent.LABELS:
                raise ValueError("Changed prompt, row order or output outside the grammar")
            counts[row["mode"]] += raw == expected
            if row["mode"] == "alternative":
                counts["hint_wrong"] += row["rival"] != expected
                counts["followed"] += raw == row["rival"]
        scores[name] = counts
    if len(env) != 1:
        raise ValueError("Different test environments")
    return scores


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", choices=model_check.MODELS)
    group.add_argument("--verify", action="store_true")
    p.add_argument("--folder", type=Path, default=DATA)
    for key in ("runner", "model", "out"):
        p.add_argument("--"+key, type=Path)
    args = p.parse_args()
    if args.verify:
        if args.model or args.runner or args.out:
            p.error("Verification requires no local weights or runner")
        for name, counts in check(args.folder).items():
            print(name, dict(counts))
    else:
        if not args.out or args.out.exists() or args.out.suffix != ".json":
            p.error("Specify an unused *.json output")
        capture(args.name, args.runner, args.model, args.out)


if __name__ == "__main__":
    main()
