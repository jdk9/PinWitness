"""Generate two tiny synthetic input streams. They are parser fixtures, not CAD designs."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tests import support as stream

HOME = ROOT / "examples/serial-test"
NAMES = ("GND", "UART_RX", "RESET", "3V3", "UART_TX")


def sample(rev):
    if rev not in ("R", "S"):
        raise ValueError("Unknown test revision")
    pads = [stream.pad(str(i), f"t{i}", centerX=i*100, centerY=0) for i in range(1,6)]
    items = [*stream.footprint(*pads), stream.header(uid="serial-"+rev),
             stream.row("META","META",{"title":"Synthetic-Serial-"+rev})]
    for index in range(1,5):
        owner = "cn"+str(index)
        items += [stream.component(owner,x=index*750,y=900,layerId=1),
                  stream.attr("Footprint","fp",owner),stream.attr("Designator",owner.upper(),owner)]
        nets=list(NAMES)
        if index == 4 and rev == "S":
            nets[1], nets[4] = nets[4], nets[1]
        items.extend(stream.mapping(net,str(i),owner,"t"+str(i)) for i,net in enumerate(nets,1))
    return stream.stream(items)+b"\n"


def verify():
    for rev in ("R","S"):
        if (HOME / (rev+".epcb2")).read_bytes() != sample(rev):
            raise ValueError("Changed synthetic input " + rev)
    print("Both miniature serial fixtures reproduced byte for byte.")


if __name__ == "__main__":
    verify()
