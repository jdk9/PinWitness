"""Replay frozen questions. The child process sees just a board, CLI flags and one question."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from pinwitness import intent
from tools import field_run as field, paired_run as run, paired_verify as verify

DATA = ROOT / "docs/evidence/transfer"
VERSIONS = BASE, PRIOR, PLAIN, FULL = ("baseline", "prior", "plain", "full")
BUS = "examples/bus-test/"
FILES = (*field.FILES, *(BUS+n for n in ("D.epcb2","E.epcb2","readings.json")))
BOARDS = {**field.BOARDS, "bus": (str(ROOT/(BUS+"E.epcb2")), "--base", str(ROOT/(BUS+"D.epcb2")),
    "--face", "bottom", "--skip", "X2.5", "--skip", "X1.7", "--isolation", "4",
    "--log", str(ROOT/(BUS+"readings.json")))}
MIN_TARGETS = 90
NEEDS = ("access","joint","powered","assembled")


def sources(root, edition):
    return field.sources(root, "baseline" if edition == BASE else "current")


def inputs():
    """The answer sheet is used only to verify balance, integrity and independent annotations."""
    manifest = json.loads((DATA/"manifest.json").read_bytes())
    for name in ("questions","targets"):
        if manifest[name] != run.digest(DATA/(name+".json")):
            raise ValueError("Changed " + name)
    previous, old = field.inputs()
    if (manifest[BASE] != previous["baseline"] or manifest[PRIOR] != previous["current"]
            or manifest[PLAIN] != manifest[FULL] or manifest["models"] != run.digest(ROOT/"tools/models.json")
            or manifest["fixtures"] != {p:run.digest(ROOT/p) for p in FILES}):
        raise ValueError("Changed fixtures, programs or models")
    cases = json.loads((DATA/"questions.json").read_bytes())
    goals = json.loads((DATA/"targets.json").read_bytes())
    balance = {(s,l,t):5 for s in BOARDS for l in ("zh","en") for t in run.LABELS}
    seen = {verify.normalized(q) for q,_,_ in intent.samples()}
    for rows in (field.model_check.CASES, field.holdout.inputs()[0], run.questions()[1],
                 field.challenge.inputs()[1], old):
        seen.update(verify.normalized(row[-2]) for row in rows)
    new = {verify.normalized(intent.validate(q)) for _,_,q,_ in cases}
    if (len(cases) != 150 or len(new) != len(cases) or new & seen
            or Counter((s,l,t) for s,l,_,t in cases) != balance
            or any(not q or q!=q.strip() or bool(intent.HAN.search(q))!=(l=="zh") for _,l,q,_ in cases)
            or len(goals)!=len(cases)):
        raise ValueError("Check language, quotas or duplicates")
    count = Counter()
    for case,item in zip(cases,goals):
        scene,_,_,target = case
        marks,need = item["items"], item["need"]
        if (not isinstance(marks,list) or len(marks)!=len(set(marks)) or
                any(not isinstance(p,str) or not p for p in marks) or
                target=="other" and marks or need and need not in NEEDS):
            raise ValueError("Invalid expected targets")
        if marks:
            count[target]+=1
            count[scene]+=1
        if need:
            count[need]+=1
            if ((need=="joint" and (target!="probes" or len(marks)<2)) or
                    (need=="access" and (target!="coverage" or not marks)) or
                    (need in ("powered","assembled") and target!="other")):
                raise ValueError("Invalid extra evidence criterion")
    if (sum(count[s] for s in BOARDS) < MIN_TARGETS or min(count[s] for s in BOARDS)<25 or
            min(count[t] for t in ("changes","probes","log","coverage"))<15 or
            min(count[k] for k in NEEDS)<2):
        raise ValueError("Insufficient evidence targets")
    return manifest, cases, goals


def reference(root, edition, requests, *, boards=BOARDS, bindings=False):
    """Use that version's own deterministic selector and reference parser, without model calls."""
    script = ROOT/"tools/transfer_references.py"
    payload = json.dumps([[s,list(boards[s]),q] for s,q in requests],ensure_ascii=False)
    proc = subprocess.run([sys.executable, "-B", "-I", "-X", "utf8", str(script),str(root),edition,
                           *(["--bindings"] if bindings else [])],
                          input=payload,capture_output=True,encoding="utf8",timeout=180,check=True)
    return json.loads(proc.stdout)


def runtime(name, runner, model, *, models=run.MODELS):
    if name=="index":
        if runner or model:
            raise ValueError("Do not supply weights for the built-in selector")
        return None
    if (not runner or runner.name not in ("llama-completion","llama-completion.exe")
            or not model or model.suffix.lower()!=".gguf"
            or run.digest(model) != models[name]["sha256"]):
        raise ValueError("Specify a trusted local runner and matching GGUF")
    proc = subprocess.run([str(runner),"--version"],timeout=15,check=True,capture_output=True)
    if verify.RUNTIME not in (proc.stdout+proc.stderr).decode().splitlines():
        raise ValueError("Different llama.cpp build")
    return verify.RUNTIME


def invoke(root, edition, scene, question, runner, model, *, boards=BOARDS):
    argv = [sys.executable,"-B","-X","utf8","-m","pinwitness","ask",*boards[scene],
            "--question",question,"--json"]
    if model:
        argv += ["--runner",str(runner),"--model",str(model)]
    if edition==PLAIN:
        argv.append("--no-hint")
    if edition in (FULL,PLAIN):
        argv.append("--trace-choice")
    try:
        result = subprocess.run(argv,cwd=root,capture_output=True,stdin=subprocess.DEVNULL,timeout=110)
    except subprocess.TimeoutExpired:
        return -1, "", "", "timeout"
    out, err = result.stdout.decode("utf8"), result.stderr.decode("utf8")
    error = None
    if not out.strip():
        error = "no output"
    else:
        try:
            doc = json.loads(out)
        except ValueError:
            error = "invalid json"
        else:
            if not isinstance(doc,dict) or not isinstance(doc.get("topic"),str):
                error = "missing topic"
    return result.returncode, out, err, error


def capture(root, edition, name, runner, model, out, manifest, requests, resume=None, *,
            boards=BOARDS, models=run.MODELS):
    from hashlib import sha256
    info = dict(commit=manifest[edition]["commit"],questions=manifest["questions"],edition=edition,
                model=models.get(name), runtime=runtime(name,runner,model,models=models),
                python=platform.python_version(),system=platform.system(),machine=platform.machine(),
                responses={},runs=[])
    if resume:
        if out.is_symlink() or run.digest(out)!=resume:
            raise ValueError("Changed partial record")
        partial=json.loads(out.read_bytes())
        rows=partial["runs"]
        if (set(partial)!=set(info) or
                any(partial[k]!=v for k,v in info.items() if k not in ("responses","runs")) or
                not 0<len(rows)<len(requests) or
                rows[-1].get("interruption")!="KeyboardInterrupt" or
                [r["id"] for r in rows]!=list(range(1,len(rows)+1)) or
                {r["sha256"] for r in rows}!=set(partial["responses"]) or
                any(sha256(text.encode()).hexdigest()!=k for k,text in partial["responses"].items())):
            raise ValueError("Invalid partial record or different environment")
        info=partial
    start=len(info["runs"])
    with out.open("r+" if resume else "x",encoding="utf8",newline="\n") as handle:
        for i,(scene,question) in enumerate(requests[start:],start+1):
            t0 = time.perf_counter_ns()
            try:
                code, stdout, stderr, error = invoke(root,edition,scene,question,runner,model,boards=boards)
            except KeyboardInterrupt:
                code,stdout,stderr,error=None,"","","no output"
            elapsed = round((time.perf_counter_ns()-t0)/1e6,3)
            digest = sha256(stdout.encode()).hexdigest()
            info["responses"][digest] = stdout
            info["runs"].append(dict(id=i,exit=code,sha256=digest,error=error,
                                     stderr=stderr,elapsed_ms=elapsed))
            if code is None:
                info["runs"][-1]["interruption"]="KeyboardInterrupt"
            handle.seek(0)
            json.dump(info,handle,ensure_ascii=False,indent=2)
            handle.write("\n")
            handle.truncate()
            handle.flush()
            if code is None:
                raise KeyboardInterrupt
            if error or i%10==0:
                print(edition,name,i,"/",len(requests),error or "captured",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--edition",choices=VERSIONS,required=True)
    parser.add_argument("--name",choices=[*run.MODELS,"index","references"],required=True)
    parser.add_argument("--resume-sha256", help="Continue after a recorded interruption, never retry that question")
    for arg in ("runner","model","out"):
        parser.add_argument("--"+arg,type=Path,required=arg=="out")
    args = parser.parse_args()
    edition, name, out = args.edition, args.name, args.out
    if (out.suffix!=".json" or out.is_symlink() or out.exists()!=bool(args.resume_sha256)
            or args.resume_sha256 and (name=="references" or not out.is_file())):
        parser.error("Select an unused .json file or a partial record with --resume-sha256")
    root = args.source.resolve()
    manifest,cases,_ = inputs()
    if manifest[edition]["inputs"]!=sources(root,edition):
        parser.error("Wrong snapshot for "+edition)
    requests = [(scene,q) for scene,_,q,_ in cases]
    if name in ("index","references"):
        if edition not in (PRIOR,FULL) or args.runner or args.model:
            parser.error("Use index or references on prior or full without model options")
        if name=="references":
            refs = reference(root,edition,requests)
            with out.open("x",encoding="utf8",newline="\n") as stream:
                json.dump(refs,stream,ensure_ascii=False,indent=2)
                stream.write("\n")
            return
    capture(root,edition,name,args.runner and args.runner.resolve(),args.model and args.model.resolve(),
            out,manifest,requests,args.resume_sha256)


if __name__=="__main__":
    main()
