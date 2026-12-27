"""A synthetic encoder fan-out, in native record syntax. Not a fabrication design."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))
from tests import support

HOME = ROOT/"examples/motion-test"
SIGNALS = ("GND", "VCC", "ENC_A", "ENC_B", "INDEX", "LIMIT", "SHIELD", "HOME", "ENABLE")
EXCLUDE = ("EX7.6", "EX10.7", "EX13.8")
OPTIONS = dict(face="bottom", skip=list(EXCLUDE), isolation=4)


def stream(revision):
    if revision not in ("M", "N"):
        raise ValueError("Expected revision M or N")
    pins = []
    for i in range(1, 10):
        layer = 12 if i in (1, 2, 9) else 1 if i == 7 else 2
        hole = dict(hole={"width":24}, plated=True) if layer == 12 else {}
        pins.append(support.pad(str(i),"t"+str(i),centerX=110*((i-1)%3),
                                centerY=100*((i-1)//3),layerId=layer,**hole))
    rows = [*support.footprint(*pins), support.header(uid="motion-"+revision),
            support.row("META","META",{"title":"Synthetic-Motion-"+revision})]
    # The order of footprint records does not determine electrical pairing.
    for i,ref in enumerate(("EX4","EX7","EX10","EX13")):
        owner = ref.lower()
        x, y = ((210,320), (850,340), (1150,1020), (335,1080))[i]
        if ref=="EX10" and revision=="N":
            x += 25
            y -= 10
        rows.extend((support.component(owner,x=x,y=y,angle=90*i),
                     support.attr("Footprint","fp",owner),
                     support.attr("Designator",ref,owner)))
        nets = list(SIGNALS)
        if ref=="EX7":
            nets[7] = ""
        if ref=="EX13" and revision=="N":
            nets[2],nets[3] = nets[3],nets[2]
        rows.extend(support.mapping(net,str(n),owner,"t"+str(n)) for n,net in enumerate(nets,1))
    return support.stream(rows)+b"\n"


def verify():
    for rev in ("M","N"):
        if stream(rev)!=(HOME/(rev+".epcb2")).read_bytes():
            raise ValueError("Motion test fixture changed "+rev)
    print("Both encoder fixtures reproduced byte for byte.")


if __name__=="__main__":
    verify()
