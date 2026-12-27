"""Independent expected results of the encoder example, including the inspection face."""
from itertools import combinations
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import field_verify as field, motion_fixture
from pinwitness import analysis, native, placement

FILES = ["examples/motion-test/"+fn for fn in ("M.epcb2","N.epcb2","readings.json")]
ARGS = (str(ROOT/FILES[1]),"--base",str(ROOT/FILES[0]),"--face","bottom",
        "--skip","EX7.6","--skip","EX10.7","--skip","EX13.8","--isolation","4",
        "--log",str(ROOT/FILES[2]))
PLAN = "d26902011662bbdb6c22929a7e40cdd1a30291e869f55f4e14358510d6b4b276"


def context():
    """Rebuild expected changes and named checks independently of any model output."""
    motion_fixture.verify()
    networks=["ENABLE","ENC_A","ENC_B","GND","HOME","INDEX","LIMIT","SHIELD","VCC"]
    coverage=dict(total=36,unassigned=1,accessible=29,
                  hidden=["EX13.8","EX7.6","EX4.7","EX7.7","EX10.7","EX13.7"],
                  singles=["SHIELD"],selected=networks,joins=21,naive=40,isolate=4,
                  possible=36,totalNets=9,extra=2)
    distinct={("HOME","INDEX"),("ENABLE","LIMIT"),("ENC_B","LIMIT"),("ENC_A","GND"),("ENC_A","ENC_B")}
    scope=dict(excluded=[],unreachable=["SHIELD"],regular=4,additional=[["ENC_A","ENC_B"]],
               planned=5,reachable=28,possible=36,missing=31,
               preview=[list(p) for p in combinations(networks,2) if p not in distinct][:12])
    progress=dict(total=27,tested=21,matched=19,skipped=["P003","P023"],
                  blank=["P002","P009","P021","P025"])
    probes={
        "EX13.3":dict(current="P007",previous="W001",anchors=["EX4.4","EX4.3"],nets=["ENC_B","ENC_A"]),
        "EX13.4":dict(current="P006",previous="W002",anchors=["EX10.3","EX4.4"],nets=["ENC_A","ENC_B"])}
    log=dict(status="failed",tested=21,failed=["P007","W001"],
             pending=sorted(progress["blank"]+progress["skipped"]),mismatches=[
                 dict(id="P007",a="EX4.4",b="EX13.3",expected="closed",recorded="open"),
                 dict(id="W001",a="EX4.3",b="EX13.3",expected="open",recorded="closed")])
    moved=["EX10."+str(i) for i in range(1,10)]
    changes=[(key,"moved",net,net,40+i,40+i,.68392)
             for i,(key,net) in enumerate(zip(moved,motion_fixture.SIGNALS))]
    changes.extend([("EX13.3","swap","ENC_A","ENC_B",54,54,None),
                    ("EX13.4","swap","ENC_B","ENC_A",55,55,None)])

    def valid(topic,code,reply):
        if topic=="other":
            return field.model_check.valid(topic,code,reply)
        if (code or reply["topic"]!=topic or reply["raw"].strip()!=topic or
                reply["plan"]!=PLAN or reply["status"]!="blocked"):
            return False
        e=reply["evidence"]
        if topic=="changes":
            return [(x["key"],x["kind"],x["old"]["net"],x["new"]["net"],
                     x["old"]["evidence"]["mapping"],x["new"]["evidence"]["mapping"],x.get("mm"))
                    for x in e]==changes
        return e==dict(probes=probes,log=log,coverage=coverage)[topic]

    out=field.context("motion",argv=ARGS,expected=(valid,progress),options=motion_fixture.OPTIONS,
                      scope=scope,moved=moved)
    positions=placement.positions(out[1],analysis.freeze(native.load(ARGS[2])))
    for row in positions:
        expected=(.635,-.254) if row["key"] in moved else (0,0)
        if (row["delta"]["dx"], row["delta"]["dy"])!=expected:
            raise ValueError("Unexpected pad displacement: "+row["key"])
    return out


if __name__=="__main__":
    context()
    print("Verified all encoder pad movements, net pairs, steps, targets and simulated readings.")
