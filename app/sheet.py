"""Limited parser for one-column synthetic .xlsx samples, no formulas or links."""

import zipfile
from io import BytesIO
from xml.etree import ElementTree as ET

from .domain import fail

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def read_sheet(data: bytes):
    if len(data) > 262144:
        fail(422, "演示文件限制为 256 KiB")

    def xml(src, name):
        with src.open(name) as stream:
            raw = stream.read(524289)
        if len(raw) > 524288 or b"<!" in raw or b"\x00" in raw:
            raise ValueError()
        return ET.fromstring(raw.decode("utf-8-sig"))

    try:
        with zipfile.ZipFile(BytesIO(data)) as src:
            names = src.namelist()
            if (
                len(names) > 64
                or len(set(names)) != len(names)
                or sum(x.file_size for x in src.infolist()) > 2097152
                or [
                    x
                    for x in names
                    if x.startswith("xl/worksheets/") and x.endswith(".xml")
                ]
                != ["xl/worksheets/sheet1.xml"]
                or any(
                    "vba" in x.lower() or "externallinks" in x.lower() for x in names
                )
            ):
                raise ValueError()
            sheet = xml(src, "xl/worksheets/sheet1.xml")
            if sheet.tag != NS + "worksheet" or any(
                el.tag in (NS + "f", NS + "hyperlink") for el in sheet.iter()
            ):
                raise ValueError()
            shared = []
            if "xl/sharedStrings.xml" in names:
                shared = [
                    "".join(t.text or "" for t in node.iter(NS + "t"))
                    for node in xml(src, "xl/sharedStrings.xml").findall(NS + "si")
                ]
            rows = sheet.findall(NS + "sheetData/" + NS + "row")
            if not 2 <= len(rows) <= 501:
                raise ValueError()
            seq = []
            for index, row in enumerate(rows, 1):
                cells = row.findall(NS + "c")
                if len(cells) != 1 or cells[0].get("r") != "A" + str(index):
                    raise ValueError()
                cell = cells[0]
                kind = cell.get("t", "n")
                val = cell.findtext(NS + "v") or ""
                if kind == "s":
                    if not val.isdecimal():
                        raise ValueError()
                    val = shared[int(val)]
                elif kind == "inlineStr":
                    val = "".join(t.text or "" for t in cell.iter(NS + "t"))
                elif kind not in ("n", "str"):
                    raise ValueError()
                if index == 1:
                    if val != "demo_serial":
                        raise ValueError()
                else:
                    if (
                        not val.isascii()
                        or not val.isdecimal()
                        or not 1 <= len(val) <= 4
                    ):
                        raise ValueError()
                    seq.append(int(val))
            return seq
    except (
        ET.ParseError,
        KeyError,
        ValueError,
        IndexError,
        zipfile.BadZipFile,
        RuntimeError,
        NotImplementedError,
        OSError,
        EOFError,
        OverflowError,
    ):
        fail(422, "需要单表 XLSX，仅含 demo_serial 一列演示编号")
