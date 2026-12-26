"""Project selection, archive handling and native record replay."""
import codecs
import hashlib
from io import BytesIO
import zipfile
from unittest.mock import patch

from pinwitness import native
from pinwitness.native import BoardError, documents, load
from tests.support import Workspace, footprint, header, records, row, section, stream


class NativeStream(Workspace):
    def test_utf8_bom_crlf_empty_lines_and_quoted_delimiters(self):
        lines = records(ref="排针", net='SDA||数据|"')
        lines.insert(1, row("META", "quoted||id", {"title": "X||Y"}))
        data = codecs.BOM_UTF8 + b"\r\n" + "\r\n".join(lines).rstrip("|").encode()
        b = load(self.write("mixed.epcb2", data))
        p = b.pads["排针.1"]
        self.assertEqual(p.net, 'SDA||数据|"')
        self.assertEqual((p.evidence["pad"], p.evidence["footprint"]), (4, 10))
        self.assertEqual(b.digest, hashlib.sha256(data + b"\0p1").hexdigest())

    def test_each_document_and_atom_kind_has_its_own_namespace(self):
        rows = [header("SYMBOL", "fp"), row("PAD", "a", {"irrelevant": True}),
                header("FOOTPRINT", "fp"), row("PAD", "a", {"num": "1"}),
                header("PCB", "fp"), row("META", "a", {"title": "Original"}),
                row("LINE", "a", {}), row("META", "a", {"title": "Edited"}),
                row("LINE", "a", None), row("LINE", "a", None)]
        result = documents(stream(rows), "s.epcb2")
        self.assertEqual(result["SYMBOL", "fp"], {})
        self.assertEqual(result["FOOTPRINT", "fp"]["PAD", "a"].data["num"], "1")
        self.assertEqual(result["PCB", "fp"], {("META", "a"): (8, "a", {"title": "Edited"})})

    def test_rejects_duplicate_relevant_document_uuids(self):
        for kind in ("PCB", "FOOTPRINT"):
            with self.subTest(kind=kind), self.assertRaises(BoardError):
                documents(stream([header(kind), header(kind)]), "x")

    def test_corrupt_stream_has_file_and_line_context(self):
        bad = ["{", "[]||{}", '{"type":"PAD"}|{}', '{"type":"PAD","type":"META","id":"a"}||{}',
               '{"type":"PAD","id":"a"}||{"x":1,"x":2}|',
               '{"type":"PAD","id":"a"}||{"s":{"x":1,"x":2}}|',
               '{"type":"META","id":"x"}||null|', '{"type":"META","id":"x"}||{"a":NaN}|',
               '{"type":"META","id":"x"}||{"a":Infinity}|', '{"type":"PAD","id":"x"}||{}{}|',
               row("PAD", None, {}), row("PAD", "", {}), row("PAD", False, {}),
               row("PAD", "x", ["bad"]), row("DOCHEAD", None, None),
               header(uid=""), header(kind=1), header(uid="a\nb")]
        for invalid in bad:
            with self.subTest(record=invalid), self.assertRaisesRegex(BoardError, r"demo.epcb2:2"):
                documents(stream([header(), invalid]), "demo.epcb2")
        with self.assertRaisesRegex(BoardError, r"demo.epcb2:1"):
            documents(stream([row("COMPONENT", "c", {})]), "demo.epcb2")
        with self.assertRaisesRegex(BoardError, "demo.epcb2"):
            documents(b"\xff\xfe", "demo.epcb2")

    def test_empty_or_non_board_stream_never_passes(self):
        for rows in ([], [header("SYMBOL")], [header("PCB")], footprint()):
            with self.subTest(rows=rows), self.assertRaises(BoardError):
                load(self.board_file(rows))


class ProjectSelection(Workspace):
    def test_selects_independent_files_by_exact_name_or_id(self):
        index = self.index({"u1": {"title": "主板", "uuid": "u1"}, "u2": {"title": "Hub"}})
        self.board_file(records(uid="u1", net="1V8"), "pcb/主板.epcb2")
        self.board_file(records(uid="u2", net="3V3"), "pcb/Hub.epcb2")
        for s in (None, "missing", "hub"):
            with self.subTest(selector=s), self.assertRaises(BoardError):
                load(index, s)
        for choice, net in (("主板", "1V8"), ("u1", "1V8"), ("Hub", "3V3"), ("u2", "3V3")):
            with self.subTest(selector=choice):
                self.assertEqual(load(self.work, choice).pads["J1.1"].net, net)

    def test_two_pcbs_in_one_stream_have_distinct_plan_inputs(self):
        blob = stream(records() + section(uid="p2", name="Second", net="VCC", ref="J2"))
        for path in (self.write("two.epcb2", blob), self.archive([("board.epru", blob)])):
            with self.subTest(path=path.name):
                for choice in (None, "unknown"):
                    with self.assertRaises(BoardError):
                        load(path, choice)
                first, second = load(path, "Main"), load(path, "p2")
                self.assertEqual(first.pads["J1.1"].net, "GND")
                self.assertEqual(second.pads["J2.1"].net, "VCC")
                self.assertNotEqual(first.digest, second.digest)
                self.assertEqual(second.digest, load(path, "Second").digest)

    def test_duplicate_board_titles_require_uuid(self):
        rows = records() + section(uid="other", net="3V3")
        path = self.board_file(rows)
        with self.assertRaises(BoardError):
            load(path, "Main")
        self.assertEqual(load(path, "other").pads["J1.1"].net, "3V3")

    def test_index_uid_cannot_match_another_boards_display_name(self):
        idx = self.index({"p1": {"title": "Main"}})
        for title in ("Main", "p1"):
            self.board_file(records(uid="different", name=title), "pcb/Main.epcb2")
            with self.subTest(title=title), self.assertRaises(BoardError):
                load(idx)

    def test_invalid_or_ambiguous_indices_and_missing_child(self):
        with self.assertRaises(BoardError):
            load(self.work)
        for raw in (b"\xfe", "{", "[]", "null", "{}", '{"profile":false}', '{"profile":{"pcbs":[]}}',
                    '{"profile":{"pcbs":{}}}', '{"profile":{"pcbs":{"a":[]}}}',
                    '{"profile":{"pcbs":{"p1":{"title":"Main","title":"Alias"}}}}'):
            with self.subTest(raw=raw), self.assertRaises(BoardError):
                load(self.write("a.eprj3", raw))
        idx = self.index({"p1": {"title": "Main"}})
        with self.assertRaises(BoardError):
            load(idx)
        self.board_file(records(), "pcb/Main.epcb2")
        with self.assertRaises(BoardError):
            load(self.work)
        with self.assertRaises(BoardError):
            load(self.index({"p1": {"title": "Main", "uuid": "other"}}))
        with self.assertRaises(BoardError):
            load(self.write("demo.json", "{}"))

    def test_directory_containment_and_symbolic_links(self):
        for name in (".", "..", "../x", "a/b", "a\\b", "D:abc", "x\0y", "", None):
            with self.subTest(title=name), self.assertRaises(BoardError):
                load(self.index({"p1": {"title": name}}))
        idx = self.index({"p1": {"title": "Main"}})
        elsewhere = self.board_file(records(), "other/Main.epcb2")
        self.symlink(self.work / "pcb", elsewhere.parent)
        with self.assertRaises(BoardError):
            load(idx)

    def test_file_link_cannot_escape_the_board_folder(self):
        idx = self.index({"p1": {"title": "Main"}})
        elsewhere = self.board_file(records(), "other/Main.epcb2")
        folder = self.work / "pcb"
        folder.mkdir()
        self.symlink(folder / "Main.epcb2", elsewhere)
        with self.assertRaises(BoardError):
            load(idx)


class NativeArchive(Workspace):
    def test_only_the_single_record_member_is_read_never_extracted(self):
        data = stream(records())
        path = self.archive([("assets/ignore.bin", b"ignore"), ("../unused.txt", b"unused"),
                             ("nested/主板.EPRU", data)])
        with patch.object(zipfile.ZipFile, "extract", side_effect=AssertionError), \
             patch.object(zipfile.ZipFile, "extractall", side_effect=AssertionError):
            result = load(path)
        self.assertEqual(result.source, "主板.EPRU")
        self.assertEqual(result.pads["J1.1"].net, "GND")
        self.assertEqual(list(self.work.iterdir()), [path])

    def test_bad_archive_missing_or_ambiguous_record_member(self):
        for members in ([], [("only.epcb2", stream(records()))],
                        [("board.epru", stream(records())), ("other.EPRU", stream(records()))]):
            with self.subTest(members=len(members)), self.assertRaises(BoardError):
                load(self.archive(members))
        with self.assertRaises(BoardError):
            load(self.write("broken.epro2", b"truncated input"))

    def test_rejects_bad_record_member_crc(self):
        path = self.archive([("board.epru", stream(records()))], compression=zipfile.ZIP_STORED)
        data = path.read_bytes()
        self.assertIn(b"GND", data)
        path.write_bytes(data.replace(b"GND", b"VCC", 1))
        with self.assertRaises(BoardError):
            load(path)

    def test_corrupt_deflate_data_is_a_board_error_even_with_a_readable_zip_index(self):
        path = self.archive([("board.epru", stream(records()))])
        with zipfile.ZipFile(path) as archive:
            member, = archive.infolist()
            self.assertEqual(member.compress_type, zipfile.ZIP_DEFLATED)
        data = bytearray(path.read_bytes())
        # The local file header is 30 bytes, followed by our ASCII filename, then the data.
        start = member.header_offset + 30 + len(member.filename) + len(member.extra)
        data[start] = 0xff
        path.write_bytes(data)
        with self.assertRaises(BoardError):
            load(path)

    def test_runtime_byte_count_guard_is_independent_of_zip_member_metadata(self):
        data = stream(records())
        archive = self.archive([("project.epru", data)])
        # Model a reader whose actual output exceeds the member's declared size.
        # A single trailing newline would otherwise still parse as a valid board.
        with patch.object(native, "MAX_BYTES", len(data)), \
             patch.object(zipfile.ZipFile, "open", return_value=BytesIO(data + b"\n")), \
             self.assertRaises(BoardError):
            load(archive)

    def test_size_limit_is_on_uncompressed_bytes_and_exact_limit_is_accepted(self):
        data = stream(records()) + b"\n" * 2048
        archive = self.archive([("project.epru", data)])
        self.assertLess(archive.stat().st_size, len(data))
        direct = self.write("raw.epcb2", data)
        for path in (archive, direct):
            with self.subTest(suffix=path.suffix):
                with patch.object(native, "MAX_BYTES", len(data)):
                    self.assertEqual(load(path).pads["J1.1"].net, "GND")
                with patch.object(native, "MAX_BYTES", len(data) - 1), self.assertRaises(BoardError):
                    load(path)
