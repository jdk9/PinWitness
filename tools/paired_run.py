"""Replay one frozen version and one model. Never send an answer key to the CLI."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/evidence/paired"
A, B = ("examples/LineCheck-" + name for name in "AB")
LOG = "examples/simulated-old.json"
MODELS = json.loads((ROOT / "tools/models.json").read_bytes())
VERSIONS = ("before", "after")
ENGINE = ("__init__.py", "__main__.py", "native.py", "query.py", "analysis.py")
LOCAL = ("intent.py", "phrases.tsv", "terms.tsv", "intent.json")
LABELS = ("changes", "probes", "coverage", "log", "other")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        for part in iter(lambda: file.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def sources(root, version):
    files = list(ENGINE) + (list(LOCAL) if version == "after" else [])
    if version == "after":
        for module in ("bench.py", "placement.py", "pin_groups.py", "signal_groups.py", "check_selection.py",
                       "pad_names.py", "subject.py", "plan_query.py", "change_scope.py", "row_scope.py"):
            if (root/"pinwitness"/module).is_file():
                files.append(module)
    paths = [root / "pinwitness" / file for file in files] + [root / LOG]
    for project in (A, B):
        paths.extend(sorted(p for p in (root/project).rglob("*") if p.is_file() and not p.name.startswith(".")))
    return {p.relative_to(root).as_posix(): digest(p) for p in paths}


def questions():
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    qfile = DATA / "questions.json"
    if digest(qfile) != manifest["questions"] or digest(ROOT / "tools/models.json") != manifest["models"]:
        raise ValueError("Question set or models do not match the manifest")
    cases = json.loads(qfile.read_bytes())
    if (len(cases) != 50 or len({q for _, q, _ in cases}) != len(cases)
            or Counter((lang, topic) for lang, _, topic in cases)
            != {(lang, topic): 5 for lang in ("zh", "en") for topic in LABELS}):
        raise ValueError("Expected five new questions for each language and topic")
    return manifest, cases


def invoke(root, question, runner, model, board=None):
    context = board if board is not None else [B, "--base", A, "--log", LOG]
    command = [sys.executable, "-B", "-X", "utf8", "-m", "pinwitness", "ask",
               *context, "--question", question, "--json"]
    if model:
        command.extend(["--runner", str(runner), "--model", str(model)])
    try:
        proc = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=110)
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    # Keep stdout exactly (including leading spaces inside raw), never publish environment or paths.
    output = proc.stdout.decode("utf8", errors="replace")
    if not output.strip():
        return proc.returncode, output, "no output"
    try:
        response = json.loads(output)
    except ValueError:
        return proc.returncode, output, "invalid json"
    if not isinstance(response, dict) or not isinstance(response.get("topic"), str):
        return proc.returncode, output, "missing topic"
    return proc.returncode, output, None


def run(root, version, name, runner, model, out):
    manifest, cases = questions()
    if sources(root, version) != manifest[version]["inputs"]:
        raise ValueError("Wrong source tree or sample files for " + version)
    capture(root, version, name, runner, model, out, manifest, [(None,q) for _,q,_ in cases])


def capture(root, version, name, runner, model, out, manifest, requests, timed=False):
    """Record only requests. Reference labels are never arguments to a subprocess."""
    snapshot = manifest[version]
    runtime = None
    if name == "index":
        if version != "after" or model or runner:
            raise ValueError("The built-in selector only runs in the new version without external weights")
    else:
        if (not model or model.suffix.lower() != ".gguf" or digest(model) != MODELS[name]["sha256"]
                or not runner or runner.name not in ("llama-completion", "llama-completion.exe")):
            raise ValueError("Specify a trusted llama-completion and the matching original GGUF")
        v = subprocess.run([str(runner), "--version"], timeout=15, check=True, capture_output=True)
        runtime = next(line for line in (v.stderr + v.stdout).decode().splitlines() if "version:" in line)
    document = dict(commit=snapshot["commit"], questions=manifest["questions"], model=MODELS.get(name),
                    runtime=runtime, python=platform.python_version(), system=platform.system(),
                    machine=platform.machine(), responses={}, runs=[])
    # A new output path is mandatory. Keep partial records on interruption.
    with out.open("x", encoding="utf8", newline="\n") as stream:
        for i, (context, question) in enumerate(requests, 1):
            start = time.perf_counter_ns()
            code, output, error = invoke(root, question, runner, model, context)
            elapsed = round((time.perf_counter_ns()-start) / 1_000_000, 3)
            # Identical CLI responses share a single string. The digest covers all original bytes.
            key = hashlib.sha256(output.encode("utf8")).hexdigest()
            document["responses"][key] = output
            document["runs"].append(dict(id=i, exit=code, sha256=key, error=error))
            if timed:
                document["runs"][-1]["elapsed_ms"] = elapsed
            stream.seek(0)
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.truncate()
            stream.flush()
            if i % 10 == 0 or error:
                print(version, name, i, "/", len(requests), error or "captured", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT, help="Trusted source checkout for the selected version")
    p.add_argument("--version", choices=VERSIONS, required=True)
    p.add_argument("--name", choices=[*MODELS, "index"], required=True)
    p.add_argument("--runner", type=Path)
    p.add_argument("--model", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists() or args.out.suffix != ".json":
        p.error("Choose an unused JSON output file")
    run(args.source.resolve(), args.version, args.name, args.runner and args.runner.absolute(),
        args.model and args.model.absolute(), args.out)


if __name__ == "__main__":
    main()
