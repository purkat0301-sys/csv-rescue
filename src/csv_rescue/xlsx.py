"""Minimal, dependency-free XLSX writer with typed number and date cells.

Only what csv-rescue needs: one worksheet, inline strings, numbers, ISO dates
stored as real date serials, a bold frozen header row with an auto-filter.
Written from the ECMA-376 (Office Open XML) SpreadsheetML part layout.
"""
from __future__ import annotations

import re
import zipfile
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

EPOCH = date(1899, 12, 30)  # serial 0 in the 1900 date system (accounts for the 1900 leap-year quirk)
ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
PLAIN_NUMBER = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?$")
# XML 1.0 forbids most C0 control characters, even escaped.
BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

STYLE_TEXT, STYLE_HEADER, STYLE_DATE = 0, 1, 2

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

WORKBOOK_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy\\-mm\\-dd"/></numFmts>
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def col_letter(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    out = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def sheet_name(raw: str) -> str:
    name = re.sub(r"[\[\]:*?/\\]", "_", raw).strip("'") or "data"
    return name[:31]


def date_serial(iso: str) -> int | None:
    m = ISO_DATE.match(iso)
    if not m:
        return None
    try:
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    if d < date(1900, 3, 1):  # serials before March 1900 are off by one in Excel; keep as text
        return None
    return (d - EPOCH).days


def number_value(s: str) -> str | None:
    """Return the canonical number text for a numeric cell, or None to keep it as text.

    Kept as text: anything that is not a plain normalized number, values with a
    leading zero such as account numbers (`00123`), and values with more than
    15 significant digits, which a spreadsheet would silently round.
    """
    if not PLAIN_NUMBER.match(s):
        return None
    digits = s.lstrip("-").replace(".", "").lstrip("0")
    if len(digits) > 15:
        return None
    return s


def _text_cell(ref: str, value: str, style: int = STYLE_TEXT) -> str:
    value = BAD_XML.sub("", value)
    s = f' s="{style}"' if style else ""
    space = ' xml:space="preserve"' if value != value.strip() else ""
    return f'<c r="{ref}"{s} t="inlineStr"><is><t{space}>{escape(value)}</t></is></c>'


def build_xlsx(rows: list[list[str]], number_columns=(), date_columns=(), name: str = "data") -> tuple[bytes, dict]:
    """Build an .xlsx file. The first row is the header.

    `number_columns` / `date_columns` are header names whose values were
    normalized by `rescue()`; their cells become numbers / dates when the value
    allows it, every other cell is text. Returns (bytes, stats).
    """
    header = rows[0] if rows else []
    num_idx = {j for j, h in enumerate(header) if h in set(number_columns)}
    date_idx = {j for j, h in enumerate(header) if h in set(date_columns)}
    stats = {"number_cells": 0, "date_cells": 0, "text_cells": 0, "kept_as_text": 0}
    widths = [0] * len(header)
    out_rows = []
    for i, row in enumerate(rows, start=1):
        cells = []
        for j, value in enumerate(row):
            if j < len(widths):
                widths[j] = max(widths[j], len(value))
            if value == "":
                continue
            ref = f"{col_letter(j)}{i}"
            if i == 1:
                cells.append(_text_cell(ref, value, STYLE_HEADER))
                continue
            if j in date_idx:
                serial = date_serial(value)
                if serial is not None:
                    cells.append(f'<c r="{ref}" s="{STYLE_DATE}"><v>{serial}</v></c>')
                    stats["date_cells"] += 1
                    continue
                stats["kept_as_text"] += 1
            elif j in num_idx:
                num = number_value(value)
                if num is not None:
                    cells.append(f'<c r="{ref}"><v>{num}</v></c>')
                    stats["number_cells"] += 1
                    continue
                stats["kept_as_text"] += 1
            cells.append(_text_cell(ref, value))
            stats["text_cells"] += 1
        out_rows.append(f'<row r="{i}">{"".join(cells)}</row>')

    ncols = max((len(r) for r in rows), default=0)
    last = f"{col_letter(max(ncols - 1, 0))}{max(len(rows), 1)}"
    cols = "".join(
        f'<col min="{j + 1}" max="{j + 1}" width="{min(max(w, 8), 60) + 2}" customWidth="1"/>'
        for j, w in enumerate(widths)
    )
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:{last}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        + ('<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>' if len(rows) > 1 else "")
        + '</sheetView></sheetViews>'
        + (f"<cols>{cols}</cols>" if cols else "")
        + f'<sheetData>{"".join(out_rows)}</sheetData>'
        + (f'<autoFilter ref="A1:{last}"/>' if len(rows) > 1 and ncols else "")
        + "</worksheet>"
    )
    sname = escape(sheet_name(name), {'"': "&quot;"})
    defined = (
        f'<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
        f"'{sname.replace(chr(39), chr(39) * 2)}'!$A$1:${col_letter(max(ncols - 1, 0))}${max(len(rows), 1)}"
        "</definedName></definedNames>"
        if len(rows) > 1 and ncols else ""
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{sname}" sheetId="1" r:id="rId1"/></sheets>{defined}</workbook>'
    )
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for part, body in [
            ("[Content_Types].xml", CONTENT_TYPES),
            ("_rels/.rels", ROOT_RELS),
            ("xl/workbook.xml", workbook),
            ("xl/_rels/workbook.xml.rels", WORKBOOK_RELS),
            ("xl/styles.xml", STYLES),
            ("xl/worksheets/sheet1.xml", sheet),
        ]:
            info = zipfile.ZipInfo(part, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, body.encode("utf-8"))
    return buf.getvalue(), stats
