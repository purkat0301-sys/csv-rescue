from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .clean import rescue, write_csv
from .xlsx import build_xlsx

DELIM_NAMES = {",": "comma", ";": "semicolon", "\t": "tab", "|": "pipe"}


def describe(rep, out_name: str, xlsx_stats: dict | None = None) -> str:
    lines = [f"✓ encoding    {rep.encoding} ({rep.encoding_reason})"]
    if rep.mojibake_fixed:
        lines.append("✓ mojibake    repaired double-encoded UTF-8 text")
    lines.append(f"✓ delimiter   {DELIM_NAMES.get(rep.delimiter, repr(rep.delimiter))}")
    if rep.skipped_preamble:
        lines.append(f"✓ preamble    skipped {len(rep.skipped_preamble)} title line(s) above the header")
    if rep.dropped_empty_rows or rep.dropped_empty_columns:
        lines.append(f"✓ blank       dropped {rep.dropped_empty_rows} row(s), {rep.dropped_empty_columns} column(s)")
    for name, dec in rep.number_columns.items():
        lines.append(f"✓ number      {name}  (decimal '{dec}' -> '.')")
    for name, st in rep.date_columns.items():
        lines.append(f"✓ date        {name}  ({st.upper()} -> YYYY-MM-DD)")
    for name in rep.ambiguous_dates:
        lines.append(f"! date        {name}  ambiguous day/month; left as is (use --date-order dmy|mdy)")
    if rep.formula_cells_escaped:
        lines.append(f"✓ safety      escaped {rep.formula_cells_escaped} formula-like cell(s)")
    if xlsx_stats is not None:
        lines.append(f"✓ xlsx        {xlsx_stats['number_cells']} number cell(s), {xlsx_stats['date_cells']} date cell(s), "
                     f"{xlsx_stats['text_cells']} text cell(s)")
        if xlsx_stats["kept_as_text"]:
            lines.append(f"✓ xlsx        kept {xlsx_stats['kept_as_text']} value(s) as text "
                         "(leading zeros, over 15 digits, or not a clean number/date)")
    lines.append(f"→ {out_name}: {rep.rows} rows × {rep.columns} columns")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="csv-rescue", description="Repair messy CSV exports.")
    p.add_argument("input", help="CSV file, or - for stdin")
    p.add_argument("-o", "--output", help="output file (default: stdout)")
    p.add_argument("--excel", action="store_true", help="write UTF-8 with BOM and CRLF so Excel opens it correctly")
    p.add_argument("--xlsx", action="store_true",
                   help="write an .xlsx workbook with real number and date cells (implied by -o *.xlsx)")
    p.add_argument("--encoding", help="force input encoding, e.g. gb18030, cp1251")
    p.add_argument("--delimiter", help="force input delimiter, e.g. ';' or 'tab'")
    p.add_argument("--date-order", choices=["dmy", "mdy", "ymd"], help="force date order for every date column")
    p.add_argument("--keep-numbers", action="store_true", help="do not normalize numbers")
    p.add_argument("--keep-dates", action="store_true", help="do not convert dates to ISO")
    p.add_argument("--no-safe", action="store_true", help="do not escape formula-like cells")
    p.add_argument("--keep-preamble", action="store_true", help="do not skip title lines above the header")
    p.add_argument("--report", choices=["text", "json", "none"], default="text", help="report on stderr")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)
    xlsx = a.xlsx or bool(a.output and a.output.lower().endswith(".xlsx"))
    if xlsx and not a.output:
        p.error("--xlsx needs -o FILE.xlsx")
    if xlsx and a.excel:
        p.error("--excel is for CSV output; drop it with --xlsx")

    data = sys.stdin.buffer.read() if a.input == "-" else Path(a.input).read_bytes()
    delim = {"tab": "\t", "\\t": "\t"}.get(a.delimiter, a.delimiter) if a.delimiter else None
    rows, rep = rescue(data, a.encoding, delim, numbers=not a.keep_numbers, dates=not a.keep_dates,
                       safe=not a.no_safe and not xlsx, skip_preamble=not a.keep_preamble, date_order=a.date_order)
    if not rows:
        print("no data rows found", file=sys.stderr)
        return 1
    stats = None
    if xlsx:
        name = Path(a.input).stem if a.input != "-" else "data"
        out, stats = build_xlsx(rows, rep.number_columns, rep.date_columns, name=name)
    else:
        out = write_csv(rows, excel=a.excel)
    if a.output:
        Path(a.output).write_bytes(out)
    else:
        sys.stdout.buffer.write(out)
    if a.report == "text":
        print(describe(rep, a.output or "stdout", stats), file=sys.stderr)
    elif a.report == "json":
        data = asdict(rep)
        if stats is not None:
            data["xlsx"] = stats
        print(json.dumps(data, ensure_ascii=False, indent=2), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
