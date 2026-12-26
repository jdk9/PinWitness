"""Tiny native record streams and isolated workspaces. No EDA process or network."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from pinwitness.native import Board, Pad

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
A = ROOT / "examples" / "LineCheck-A"
B = ROOT / "examples" / "LineCheck-B"


def pcb(folder):
    return folder / "pcb" / "PCB1.epcb2"


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def row(kind, ident, body):
    """Generate one native record. None is an editor deletion, not JSON null."""
    header = {"type": kind, "ticket": 1}
    if ident is not None:
        header["id"] = ident
    return packed(header) + "||" + ("" if body is None else packed(body)) + "|"


def header(kind="PCB", uid="p1"):
    return row("DOCHEAD", None, {"docType": kind, "uuid": uid})


def pad(number="1", ident="land", **changes):
    data = dict(num=number, layerId=1, centerX=30, centerY=40, hole=None,
                plated=False, defaultPad=dict(padType="RECT", width=60, height=48))
    data.update(changes)
    return row("PAD", ident, data)


def component(ident="c1", **changes):
    data = dict(layerId=1, angle=0, x=100, y=200)
    data.update(changes)
    return row("COMPONENT", ident, data)


def attr(key, value, parent="c1", ident=None):
    return row("ATTR", ident or parent + key, dict(parentId=parent, key=key, value=value))


def mapping(net="GND", number="1", component="c1", pin="land"):
    return row("PAD_NET", packed(["PAD_NET", component, number, pin]), {"padNet": net})


def footprint(*pads):
    return [header("FOOTPRINT", "fp"), *(pads or (pad(),))]


def section(uid="p1", name="Main", net="GND", ref="J1", **transform):
    # Intentionally put mapping and designator before the component.
    return [header("PCB", uid), row("META", "META", {"title": name}),
            mapping(net), attr("Designator", ref), component(**transform),
            attr("Footprint", "fp")]


def records(**kwargs):
    return footprint() + section(**kwargs)


def stream(rows):
    return "\n".join(rows).encode("utf-8")


def point(key, net="N", xy=(0, 0), face="both"):
    ref, num = key.rsplit(".", 1)
    return Pad(key, ref, num, net, *xy, face, 1.6, 1.0 if face == "both" else 0.0,
               dict(component=1, designator=2, footprint=3, pad=4, mapping=5))


def artificial(*pins):
    return Board("Synthetic", "unit.epcb2", "a" * 64,
                 {p.key: p for p in pins}, [], [], [], [])


class Workspace(unittest.TestCase):
    """Always clean up. Even child-process reports stay inside tests/."""

    def setUp(self):
        folder = TemporaryDirectory(prefix=".pw-", dir=HERE)
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def write(self, filename, content):
        path = self.work / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path

    def board_file(self, rows, filename="test.epcb2"):
        return self.write(filename, stream(rows))

    def index(self, specs, filename="demo.eprj3"):
        return self.write(filename, packed({"profile": {"pcbs": specs}}))

    def archive(self, members, filename="native.epro2", compression=zipfile.ZIP_DEFLATED):
        path = self.work / filename
        with zipfile.ZipFile(path, "w", compression=compression) as archive:
            for name, content in members:
                archive.writestr(name, content)
        return path

    def symlink(self, link, target):
        try:
            link.symlink_to(target, target_is_directory=target.is_dir())
        except (NotImplementedError, OSError) as exc:
            self.skipTest("Symbolic links unavailable: " + str(exc))
