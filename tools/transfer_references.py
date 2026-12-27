"""Called in an isolated interpreter on a verified checkout. Input contains no answers."""
from __future__ import annotations

import json
from pathlib import Path
import sys


def main():
    root, edition = Path(sys.argv[1]), sys.argv[2]
    sys.path.insert(0,str(root))
    from pinwitness import intent, query, lookup, native, analysis
    if edition not in ("prior","full"):
        raise ValueError("Only 1.3 and the new candidate have these reference views")
    new = edition == "full"
    cache = {}
    output = []
    for scene,args,q in json.load(sys.stdin):
        if scene not in cache:
            def option(name,default):
                return args[args.index(name)+1] if name in args else default
            skip = [args[i+1] for i,word in enumerate(args) if word=="--skip"]
            board = native.load(root/args[0])
            lock = analysis.freeze(native.load(root/args[2]))
            doc = analysis.report(board,lock,diagnose=True,skip=skip,face=option("--face","top"),
                                  isolation=int(option("--isolation",12)))
            if doc["plan"]["id"] != json.loads((root/args[-1]).read_bytes())["plan"]:
                raise ValueError("Unexpected reference plan")
            cache[scene] = (doc,lock,set(doc["pads"])|set(lock["pins"]))
        doc, lock, pool = cache[scene]
        def resolve(fn, *args, **kwargs):
            try:
                return fn(*args,**kwargs)
            except native.BoardError:
                return None
        choice = intent.classify(q)
        # Earlier checkouts only supported aliases against the current design.
        historical = hasattr(lookup,"scope_for")
        bindings = dict(networks=True) if new else {}
        if historical:
            bindings.update(prior=lock,current=doc["name"])
        reference = dict(index=choice.topic, reason=choice.reason, plan=doc["plan"]["id"],
                         steps=resolve(lookup.requested,q,doc,**({"prior":lock} if historical else {})),
                         changePins=(resolve(lookup.mentioned,q,doc["pads"],include_removed=True,**bindings)
                                     if historical else resolve(lookup.mentioned,q,pool)),
                         coverPins=resolve(lookup.mentioned,q,doc["pads"],**bindings),
                         prompt=query.prompt(q,choice))
        if new:
            reference["plain"] = query.prompt(q,choice,no_hint=True)
        if "--bindings" in sys.argv[3:]:
            # Freeze which names this version resolved. Rebuild the physical
            # facts in the verifier without passing an answer key to the CLI.
            data = lookup.workload(doc,None)
            pair = lookup.named_pair(q,data)
            reference["drawing"] = resolve(lookup.unplanned_design,q,doc,lock) or []
            reference["isolation"] = pair["nets"] if pair else []
            reference["warning"] = None if pair else lookup.pair_issue(q,data)
        output.append(reference)
    print(json.dumps(output))


if __name__ == "__main__":
    main()
