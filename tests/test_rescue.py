import io
import json
import sys
from pathlib import Path

from csv_rescue.clean import _date_style, _num_style, excel_safe, rescue, to_iso, to_number, write_csv
from csv_rescue.cli import main
from csv_rescue.detect import detect_delimiter, detect_encoding, find_header_row, fix_mojibake

EX = Path(__file__).resolve().parents[1] / "examples"


def test_detect_encodings():
    assert detect_encoding("Дата;Сумма\n01.02.2026;5\n".encode("cp1251"))[0] == "cp1251"
    assert detect_encoding("\u65e5\u671f,\u91d1\u989d,\u5907\u6ce8\n2026-01-02,5,\u8d27\u6b3e\u5df2\u6536\u5230\n".encode("gb18030"))[0] == "gb18030"
    assert detect_encoding("Café,Größe\nnaïve,1\n".encode("cp1252"))[0] in ("cp1252", "cp1250")
    assert detect_encoding("a,b\n".encode("utf-8-sig"))[0] == "utf-8-sig"
    assert detect_encoding("a,b\n".encode("utf-16"))[0] == "utf-16"
    assert detect_encoding("plain,ascii\n".encode())[0] == "utf-8"


def test_fix_mojibake():
    broken = "Товар,Цена\nКофе,5\n".encode("utf-8").decode("cp1252", errors="replace")
    broken = "Товар,Цена\nКофе,5\n".encode("utf-8").decode("latin-1")
    fixed, changed = fix_mojibake(broken)
    assert changed and fixed == "Товар,Цена\nКофе,5\n"
    assert fix_mojibake("normal text, café")[1] is False


def test_delimiter():
    assert detect_delimiter("a;b;c\n1;2,5;3\n4;5;6\n") == ";"
    assert detect_delimiter("a\tb\n1\t2\n") == "\t"
    assert detect_delimiter('a,b\n"x;y",2\n') == ","


def test_header_after_preamble():
    rows = [["Bank statement"], ["Account 123"], [], ["Date", "Amount", "Note"], ["01.01.2026", "5", "x"]]
    assert find_header_row(rows) == 3
    assert find_header_row([["a", "b"], ["1", "2"]]) == 0


def test_numbers():
    assert _num_style(["1 234,56", "-7,5", "0,00"]) == ","
    assert _num_style(["$1,234.56", "(12.00)", "3"]) == "."
    assert _num_style(["1.234.567,8", "2,5"]) == ","
    assert _num_style(["abc", "1"]) is None
    assert to_number("1 234,56", ",") == "1234.56"
    assert to_number("(1,234.50)", ".") == "-1234.50"
    assert to_number("$5.00", ".") == "5.00"
    assert to_number("12,5%", ",") == "0.125"


def test_dates():
    assert _date_style(["03.11.2026", "15.11.2026"]) == "dmy"
    assert _date_style(["11/03/2026", "11/25/2026"]) == "mdy"
    assert _date_style(["01/02/2026", "03/04/2026"]) == "ambiguous"
    assert _date_style(["2026-11-03", "2026/1/5"]) == "ymd"
    assert _date_style(["hello"]) is None
    assert to_iso("3.1.26", "dmy") == "2026-01-03"
    assert to_iso("12/31/2026", "mdy") == "2026-12-31"
    assert to_iso("31.02.2026", "dmy") == "31.02.2026"


def test_excel_safe():
    assert excel_safe("=SUM(A1)") == "'=SUM(A1)"
    assert excel_safe("@cmd") == "'@cmd"
    assert excel_safe("-125.5") == "-125.5"
    assert excel_safe("hello") == "hello"


def test_full_pipeline_bank_export():
    rows, rep = rescue((EX / "bank_export_cp1251.csv").read_bytes())
    assert rep.encoding == "cp1251" and rep.delimiter == ";" and len(rep.skipped_preamble) == 3
    assert rows[0] == ["Дата", "Описание", "Сумма", "Остаток"]
    assert rows[1] == ["2026-11-03", "Оплата поставщику ТОО Альфа", "-125400.50", "1874599.50"]
    assert rows[3][1].startswith("'=")
    assert rep.rows == 3 and rep.dropped_empty_rows == 1


def test_us_export_and_headers():
    data = b"Date,Amount,,Amount\n11/25/2026,\"$1,200.00\",,x\n11/26/2026,(5.25),,y\n"
    rows, rep = rescue(data)
    assert rows[0] == ["Date", "Amount", "Amount_2"]
    assert rows[1][:2] == ["2026-11-25", "1200.00"] and rows[2][1] == "-5.25"
    assert rep.dropped_empty_columns == 1


def test_chinese_gb18030_export():
    text = "\u8ba2\u5355\u53f7,\u65e5\u671f,\u91d1\u989d\nA1,2026/11/03,\"1,299.00\"\nA2,2026/11/04,15.5\n"
    rows, rep = rescue(text.encode("gb18030"))
    assert rep.encoding == "gb18030"
    assert rows[1] == ["A1", "2026-11-03", "1299.00"]


def test_ambiguous_dates_left_alone_and_forced():
    data = b"d,v\n01/02/2026,1\n03/04/2026,2\n"
    rows, rep = rescue(data)
    assert rows[1][0] == "01/02/2026" and rep.ambiguous_dates == ["d"]
    rows, _ = rescue(data, date_order="mdy")
    assert rows[1][0] == "2026-01-02"


def test_write_csv_excel_bom():
    out = write_csv([["a", "б"], ["1", "2"]], excel=True)
    assert out.startswith(b"\xef\xbb\xbf") and b"\r\n" in out


def test_cli(tmp_path, capsys):
    out = tmp_path / "c.csv"
    assert main([str(EX / "bank_export_cp1251.csv"), "-o", str(out), "--report", "json"]) == 0
    rep = json.loads(capsys.readouterr().err)
    assert rep["encoding"] == "cp1251"
    assert out.read_text(encoding="utf-8").startswith("Дата,Описание")
    assert main([str(EX / "bank_export_cp1251.csv"), "--keep-dates", "--keep-numbers", "--report", "none"]) == 0
    assert "03.11.2026" in capsys.readouterr().out


def test_cli_stdin(monkeypatch, capsys):
    class S:
        buffer = io.BytesIO(b"a;b\n1,5;2\n")
    monkeypatch.setattr(sys, "stdin", S)
    assert main(["-", "--report", "none"]) == 0
    assert capsys.readouterr().out == "a,b\n1.5,2\n"
