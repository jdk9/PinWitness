"""Reproducible parser sample for a twelve-way ribbon cable. No tracks, no fabrication files."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))
from tests import support

HOME = ROOT / "examples/ribbon-test"
SIGNALS = ("GND","VREF","ARM","TRIG","FAULT","SHIELD","CLOCK","DATA","RETURN","SYNC_P","SYNC_N","GND")
EXCLUDE = ("K11.6","K33.3","K44.7")
OPTIONS = dict(skip=list(EXCLUDE),isolation=5)


def stream(revision):
    if revision not in ("F","G"):
        raise ValueError("Unknown fixture revision")
    pins=[]
    for number in range(1,13):
        side=12 if number in (1,2,12) else 2 if number==6 else 1
        drilling=dict(hole={"width":32},plated=True) if side==12 else {}
        pins.append(support.pad(str(number),"r"+str(number),centerX=100*((number-1)%6),
                                centerY=120*((number-1)//6),layerId=side,**drilling))
    rows=[*support.footprint(*pins),support.header(uid="ribbon-"+revision),
          support.row("META","META",{"title":"Synthetic-Ribbon-"+revision})]
    # Two rows of six contacts. Swap only the far connector's synchronisation pair.
    for i in range(1,5):
        owner="k"+str(11*i)
        rows.extend((support.component(owner,x=i*825,y=1200),
                     support.attr("Footprint","fp",owner),
                     support.attr("Designator",owner.upper(),owner)))
        names=list(SIGNALS)
        if i==4 and revision=="G":
            names[9],names[10]=names[10],names[9]
        if i==2:
            names[7]=""
        rows.extend(support.mapping(net,str(n),owner,"r"+str(n)) for n,net in enumerate(names,1))
    return support.stream(rows)+b"\n"


def verify():
    for revision in ("F","G"):
        if stream(revision)!=(HOME/(revision+".epcb2")).read_bytes():
            raise ValueError("Ribbon test fixture changed "+revision)
    print("Both twelve-way ribbon fixtures reproduced byte for byte.")


if __name__=="__main__":
    verify()
