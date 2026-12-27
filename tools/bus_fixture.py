"""Small multi-face parser fixtures. No traces or fabrication data."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tests import support as stream

HOME = ROOT / "examples/bus-test"
NAMES = ("GND", "BUS_H", "BUS_L", "ENABLE", "AUX", "WAKE", "GND")


def sample(revision):
    if revision not in ("D", "E"):
        raise ValueError("Unknown test revision")
    pads = []
    for i in range(1, 8):
        # Footprint-local side. All components use the normal top transform.
        side = (12, 2, 2, 2, 2, 1, 2)[i-1]
        drilled = dict(hole={"width":35}, plated=True) if side == 12 else {}
        pads.append(stream.pad(str(i), f"s{i}", centerX=90*i, centerY=0,
                               layerId=side, **drilled))
    rows = [*stream.footprint(*pads), stream.header(uid="bus-"+revision),
            stream.row("META", "META", {"title":"Synthetic-Bus-"+revision})]
    for j in range(1, 5):
        owner = "x"+str(j)
        rows.extend([stream.component(owner, x=j*830, y=1200),
                     stream.attr("Footprint", "fp", owner),
                     stream.attr("Designator", owner.upper(), owner)])
        nets = list(NAMES)
        if j == 4 and revision == "E":
            nets[1], nets[2] = nets[2], nets[1]
        if j == 1:
            nets[4] = ""
        rows.extend(stream.mapping(net, str(i), owner, "s"+str(i))
                    for i, net in enumerate(nets, 1))
    return stream.stream(rows) + b"\n"


def verify():
    for revision in ("D", "E"):
        if (HOME / (revision+".epcb2")).read_bytes() != sample(revision):
            raise ValueError("Changed bus fixture "+revision)
    print("Both synthetic bus inputs reproduced byte for byte.")


if __name__ == "__main__":
    verify()
