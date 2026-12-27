"""Emit two synthetic folder projects for an unpowered drawer keypad.

The files exercise a subset of EasyEDA Pro records. They have no tracks, no
measurements and no manufacturing use. Only the Python standard library is used.
"""
import argparse
import json
from pathlib import Path

HOME = Path(__file__).resolve().parents[1] / "examples" / "sortie-test"
REVISIONS = ("A", "B")
OPTIONS = dict(face="top", skip=["HR7.3", "HC8.2"], isolation=4)

# (layer, copper width, copper height, hole width, local centres) in mil.
# The rear bank has bottom copper in a top-referenced coordinate frame.
FOOTPRINTS = {
    "socket4": (12, 62, 62, 36, [(-150, 0), (-50, 0), (50, 0), (150, 0)]),
    "column3": (1, 58, 74, 0, [(-100, 0), (0, 0), (100, 0)]),
    "tap5": (1, 50, 50, 0, [(-170, 42), (-80, 42), (4, 0), (90, 0), (170, 0)]),
    "bank6": (2, 44, 52, 0, [(-250, 0), (-150, 0), (-50, 0), (50, 0), (150, 0), (250, 0)]),
}


def _packed(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def _row(kind, ident, **body):
    head = dict(type=kind, ticket=1)
    if ident is not None:
        head["id"] = ident
    return _packed(head) + "||" + _packed(body) + "|"


def stream(revision):
    if revision not in REVISIONS:
        raise ValueError("Unknown Sortie revision")
    rows = []
    for name, (layer, width, height, bore, centres) in FOOTPRINTS.items():
        rows.append(_row("DOCHEAD", None, docType="FOOTPRINT", uuid=name))
        for i, (x, y) in enumerate(centres, 1):
            rows.append(_row("PAD", f"land{i}", num=str(i), layerId=layer, centerX=x, centerY=y,
                             hole={"width": bore} if bore else None, plated=bool(bore),
                             defaultPad=dict(padType="RECT", width=width, height=height)))

    rows.extend((
        _row("DOCHEAD", None, docType="PCB", uuid="sortie-demo-" + revision.lower()),
        _row("META", "META", title="Tray-" + revision),
        _row("POLY", "perimeter", layerId=11, path=[
            0, 0, "L", 820, 0, "L", 820, 70, "L", 1020, 70, "L", 1020, 0,
            "L", 1840, 0, "L", 1840, 1240, "L", 0, 1240, "L", 0, 0]),
    ))
    back = "ROW_BACK" if revision == "A" else "ROW_C"
    columns = ("COL_1", "COL_2", "COL_3")
    middle = columns if revision == "A" else ("COL_2", "COL_3", "COL_1")
    row_angle = 90 if revision == "A" else 0
    sockets = [
        ("PJ11", "socket4", 280, 1000, 0, ("ROW_A", *columns)),
        ("PJ12", "socket4", 900, 1000, 0, ("ROW_B", *middle)),
        ("PJ13", "socket4", 1520, 1000, 0, (back, *columns)),
        ("HR7", "socket4", 380, 315, row_angle, ("ROW_A", "ROW_B", back, "")),
        ("HC8", "column3", 1400, 220, 0, columns),
        ("TS3", "tap5", 930, 875, 0, ("ROW_A", *columns, "ROW_B")),
        ("TB4", "bank6", 920, 580, 180, ("ROW_A", "ROW_B", back, *columns)),
    ]
    for ref, name, x, y, angle, nets in sockets:
        if len(nets) != len(FOOTPRINTS[name][-1]):
            raise ValueError(f"Wrong number of contacts for {ref}")
        owner = ref.lower()
        rows.append(_row("COMPONENT", owner, layerId=1, angle=angle, x=x, y=y))
        for field, value in (("Designator", ref), ("Footprint", name)):
            rows.append(_row("ATTR", owner + field, parentId=owner, key=field, value=value))
        for i, net in enumerate(nets, 1):
            key = _packed(["PAD_NET", owner, str(i), f"land{i}"])
            rows.append(_row("PAD_NET", key, padNet=net))
    return ("\n".join(rows) + "\n").encode("utf-8")


def projects():
    for rev in REVISIONS:
        folder = Path("Sortie-" + rev)
        uid = "sortie-demo-" + rev.lower()
        title = "Tray-" + rev
        index = dict(profile=dict(pcbs={uid: dict(uuid=uid, title=title)}))
        yield folder / (folder.name + ".eprj3"), (json.dumps(index, indent=2) + "\n").encode("utf-8")
        yield folder / "pcb" / (title + ".epcb2"), stream(rev)


def verify():
    for relative, data in projects():
        if (HOME / relative).read_bytes() != data:
            raise ValueError(f"Synthetic project differs from generator at {relative}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Create both projects under a new directory")
    args = parser.parse_args()
    if args.export is None:
        verify()
        print("Reproduced both Sortie projects byte for byte.")
        return
    args.export.mkdir()
    for relative, data in projects():
        path = args.export / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


if __name__ == "__main__":
    main()
