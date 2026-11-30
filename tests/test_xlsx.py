import json
import shutil
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from csv_rescue.clean import rescue
from csv_rescue.cli import main
from csv_rescue.xlsx import build_xlsx, col_letter, date_serial, number_value, sheet_name

EX = Path(__file__).resolve().parents[1] / "examples"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def cells(xlsx: bytes) -> dict:
    """Parse sheet1 with the standard library: ref -> (type, style, value)."""
    with zipfile.ZipFile(__import__("io").BytesIO(xlsx)) as z:
        assert z.testzip() is None
        for part in z.namelist():
            ET.fromstring(z.read(part))  # every part is well-formed XML
        root = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    out = {}
    for c in root.iter(f"{{{NS['m']}}}c"):
        t = c.get("t", "n")
        if t == "inlineStr":
            val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
        else:
            val = c.find("m:v", NS).text
        out[c.get("r")] = (t, c.get("s", "0"), val)
    return out


def test_helpers():
    assert [col_letter(i) for i in (0, 25, 26, 51, 52, 701, 702)] == ["A", "Z", "AA", "AZ", "BA", "ZZ", "AAA"]
    assert date_serial("2026-11-30") == 46356
    assert date_serial("1900-03-01") == 61
    assert date_serial("1900-01-15") is None and date_serial("2026-02-30") is None
    assert number_value("-1234.50") == "-1234.50"
    assert number_value("0.125") == "0.125"
    assert number_value("00123") is None          # account number: keep leading zero
    assert number_value("1234567890123456") is None  # 16 digits would be rounded
    assert number_value("1e-05") is None
    assert sheet_name("bank [Nov]: a/b?") == "bank _Nov__ a_b_"
    assert len(sheet_name("x" * 40)) == 31


def test_typed_cells_from_bank_export():
    rows, rep = rescue((EX / "bank_export_cp1251.csv").read_bytes(), safe=False)
    data, stats = build_xlsx(rows, rep.number_columns, rep.date_columns, name="bank")
    c = cells(data)
    assert c["A1"] == ("inlineStr", "1", "Дата")
    assert c["A2"] == ("n", "2", "46329")            # 2026-11-03 as a date serial with the date style
    assert c["C2"] == ("n", "0", "-125400.50")
    assert c["B2"][0] == "inlineStr" and c["B2"][2].startswith("Оплата")
    assert c["B4"][2].startswith("=") and c["B4"][0] == "inlineStr"   # stored as text, never a formula
    assert stats["date_cells"] == 3 and stats["number_cells"] == 6


def test_leading_zero_ids_and_control_chars_stay_text():
    rows = [["id", "amt", "note"], ["00123", "5", "a\x01b"], ["4567", "6.5", "  pad  "]]
    data, stats = build_xlsx(rows, number_columns=["id", "amt"])
    c = cells(data)
    assert c["A2"] == ("inlineStr", "0", "00123")
    assert c["A3"] == ("n", "0", "4567")
    assert c["C2"][2] == "ab" and c["C3"][2] == "  pad  "
    assert stats["kept_as_text"] == 1


def test_header_only_and_empty_cells():
    data, _ = build_xlsx([["a", "b"]])
    assert cells(data) == {"A1": ("inlineStr", "1", "a"), "B1": ("inlineStr", "1", "b")}
    data, _ = build_xlsx([["a", "b"], ["", "x"]])
    assert "A2" not in cells(data)


def test_output_is_deterministic():
    rows = [["a"], ["1"]]
    assert build_xlsx(rows, ["a"])[0] == build_xlsx(rows, ["a"])[0]


def test_openpyxl_reads_real_types():
    openpyxl = pytest.importorskip("openpyxl")
    rows, rep = rescue(b"Date;Amount;Account\n03.11.2026;1 234,56;007\n04.11.2026;-5,00;008\n", safe=False)
    data, _ = build_xlsx(rows, rep.number_columns, rep.date_columns)
    ws = openpyxl.load_workbook(__import__("io").BytesIO(data)).active
    assert ws["A2"].value == datetime(2026, 11, 3) and ws["A2"].number_format == "yyyy\\-mm\\-dd"
    assert ws["B2"].value == 1234.56 and ws["B3"].value == -5
    assert ws["C2"].value == "007"
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:C3"


def test_cli_xlsx(tmp_path, capsys):
    out = tmp_path / "clean.xlsx"
    assert main([str(EX / "bank_export_cp1251.csv"), "-o", str(out), "--report", "json"]) == 0
    rep = json.loads(capsys.readouterr().err)
    assert rep["xlsx"]["date_cells"] == 3 and rep["formula_cells_escaped"] == 0
    assert zipfile.is_zipfile(out)
    out2 = tmp_path / "clean.bin"
    assert main([str(EX / "bank_export_cp1251.csv"), "-o", str(out2), "--xlsx"]) == 0
    assert out2.read_bytes() == out.read_bytes()
    assert "xlsx" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main([str(EX / "bank_export_cp1251.csv"), "--xlsx"])
    with pytest.raises(SystemExit):
        main([str(EX / "bank_export_cp1251.csv"), "-o", str(out), "--excel"])


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice not installed")
def test_libreoffice_round_trip(tmp_path):
    """LibreOffice (independent reader) converts our file back to CSV with the same values."""
    rows, rep = rescue(b"Date;Amount;Name\n03.11.2026;1 234,56;\xd0\x90\xd0\xb1\n04.11.2026;-5,00;=1+1\n", safe=False)
    data, _ = build_xlsx(rows, rep.number_columns, rep.date_columns)
    src = tmp_path / "t.xlsx"
    src.write_bytes(data)
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{tmp_path}/lo",
                    "--convert-to", "csv", "--outdir", str(tmp_path), str(src)],
                   check=True, capture_output=True, timeout=120)
    lines = (tmp_path / "t.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "Date,Amount,Name"
    assert lines[1] == "2026-11-03,1234.56,Аб"
    assert lines[2] == "2026-11-04,-5,=1+1"
