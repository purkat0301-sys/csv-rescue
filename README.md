> **Got a CSV export that opens as gibberish, puts everything in one column, or turns `1 234,56` into text? This is for you.**
> csv-rescue repairs messy bank, shop and ERP exports in one command and writes a clean, Excel-safe CSV.

<div align="center">

# csv-rescue

**Fix encoding, delimiters, title rows, decimal commas and dates in any CSV export.**

[![CI](https://github.com/purkat0301-sys/csv-rescue/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/csv-rescue/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

<img src="docs/demo.png" alt="csv-rescue cleaning a Windows-1251 bank export" width="900">

<sub>Real output on <a href="examples/bank_export_cp1251.csv">examples/bank_export_cp1251.csv</a>, a synthetic bank export in Windows-1251 with title lines, semicolons and decimal commas.</sub>

</div>

---

## Why

CSV is the format every bank, marketplace and accounting tool exports, and almost none of them agree on it:

- Russian / Kazakh exports in **Windows-1251**, Chinese ones in **GB18030**, Japanese in **Shift_JIS**: they open as `Ð”Ð°Ñ‚Ð°` or `����`
- European exports use **`;`** and **decimal commas**, so `1 234,56` is text, not a number
- banks put **title lines** ("Statement for account ...") above the real header
- dates come as `03.11.2026`, `11/03/2026` or `2026/11/03`
- a cell starting with `=` can run as a formula when the file is opened in a spreadsheet

csv-rescue detects all of this, fixes what is safe to fix, and tells you exactly what it changed.

## Features

- 🔤 **Encoding detection** without dependencies: UTF-8, UTF-8/16 BOM, GB18030, Windows-1251, KOI8-R, Windows-1252/1250, Shift_JIS, EUC-KR
- 🩹 **Mojibake repair**: fixes UTF-8 text that was decoded and saved in the wrong encoding (`ÐŸÑ€Ð¸Ð²ÐµÑ‚` back to readable text)
- 🧭 **Delimiter detection** for `,` `;` tab and `|`, quote-aware
- 🪜 **Title-row skipping**: finds the real header below bank and report preambles
- 🔢 **Numbers per column**: decimal comma or point, thousands spaces, `(123.45)` negatives, currency symbols, percentages
- 📅 **Dates per column to ISO** `YYYY-MM-DD`: DMY, MDY or YMD decided from the whole column; truly ambiguous columns are left untouched and reported
- 🛡️ **Spreadsheet-safe**: escapes formula-like text cells (`=`, `+`, `-`, `@`)
- 🧾 **Clean headers**: trims, fills blank names, de-duplicates (`Amount`, `Amount_2`); drops empty rows and columns
- 📗 **`--excel`** writes UTF-8 with BOM so Excel opens Cyrillic and CJK correctly
- 📊 **`-o clean.xlsx`** writes a real workbook, no extra packages: amounts become number cells, dates become date cells, IDs with leading zeros (`00123`) and numbers over 15 digits stay text, header row frozen with a filter
- 📋 Text or JSON **report of every change**; reads **stdin** with `-`; every step can be switched off

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/csv-rescue
csv-rescue export.csv -o clean.csv            # clean UTF-8 CSV
csv-rescue export.csv -o clean.csv --excel    # ...that Excel opens correctly
csv-rescue export.csv -o clean.xlsx           # typed workbook: numbers and dates, not text
```

## How it works

```mermaid
flowchart LR
    A[raw bytes] --> B[encoding: BOM / UTF-8 / scored legacy codecs]
    B --> C[mojibake repair]
    C --> D[delimiter + header row]
    D --> E[per-column type vote:<br/>number / date / text]
    E --> F[normalize + escape formulas]
    F --> G[clean CSV + change report]
```

The detectors vote on the **whole column** (or a 200 KB sample for encoding), so one odd value does not flip the result.

| Option | Effect |
|---|---|
| `--encoding gb18030` / `--delimiter ';'` | Skip detection |
| `--date-order dmy\|mdy\|ymd` | Resolve ambiguous dates such as `01/02/2026` |
| `--keep-numbers`, `--keep-dates`, `--keep-preamble`, `--no-safe` | Turn a step off |
| `--xlsx` (or `-o *.xlsx`) | Write an `.xlsx` workbook with number and date cells |
| `--report json` | Machine-readable report on stderr |

## Compared with similar tools

Inspired by [CleverCSV](https://github.com/alan-turing-institute/CleverCSV) (MIT), an excellent dialect detector, and by requests in its tracker such as preamble text above the table ([#29](https://github.com/alan-turing-institute/CleverCSV/issues/29)) and stdin support ([#117](https://github.com/alan-turing-institute/CleverCSV/issues/117)); also by small encoding fixers such as [china-ecom-csv-encoding-fixer](https://github.com/zhailong8845-art/china-ecom-csv-encoding-fixer). The code here is written from scratch.

| | csv-rescue | CleverCSV |
|---|---|---|
| Dialect (delimiter / quote) detection | ✅ simple, fast | ✅ research-grade, more robust |
| Encoding detection | ✅ built in, CIS / CJK / EU codecs | via `chardet` / user |
| Mojibake repair | ✅ | ❌ |
| Skip title rows above header | ✅ | requested in #29 |
| Decimal comma and date normalization | ✅ | ❌ (not its goal) |
| Formula-injection escaping | ✅ | ❌ |
| stdin | ✅ | requested in #117 |
| Python library API for reading | basic (`rescue()`) | ✅ rich, pandas integration |

Status of the CleverCSV feature requests is as of 2026-11-29. If you need the most accurate dialect detection inside a Python data pipeline, use CleverCSV; if you need a business export cleaned for a spreadsheet or an import, use csv-rescue.

## FAQ

**Is my data uploaded anywhere?** No. Everything runs locally.

**What if it guesses the wrong encoding?** Pass `--encoding`. Short files with few non-ASCII letters are the hardest case; please open an issue with an anonymized sample.

**Why are some dates not converted?** If every value fits both day-first and month-first (like `01/02/2026`), guessing would silently corrupt data. Use `--date-order`.

**Why does a cell start with `'`?** It began with `=`, `+`, `-` or `@` and was not a number; the quote stops spreadsheets from running it as a formula. Use `--no-safe` to disable. XLSX output does not add the quote: such cells are stored as plain text cells, not formulas.

**Which programs open the `.xlsx`?** It is checked in the test suite with openpyxl and by converting it back to CSV with LibreOffice. It has not been opened in Microsoft Excel or Google Sheets by us yet.

## Limitations

- Encoding detection is heuristic; very short files may need `--encoding`.
- Japanese files written only in kanji (no kana) can be detected as GB18030.
- XLSX output is a single sheet with no formulas or styling beyond a bold header and date format.

## Roadmap

See [ROADMAP.md](ROADMAP.md): batch folders, bank-format presets, column type report.

## Related tools

By the same author:
[recon-kit](https://github.com/purkat0301-sys/recon-kit) matches the cleaned bank lines to invoices ·
[invoice-pdf-extractor](https://github.com/purkat0301-sys/invoice-pdf-extractor) turns PDF statements into CSV.
Prefer spreadsheets? The paid *Invoice & Payment Reconciliation Workbook* is on [Gumroad](https://purkat.gumroad.com/l/bxrtlz). Built and tested in LibreOffice; not yet opened in real Excel or Google Sheets. It uses `MAXIFS` (Excel 2019/365). This tool is free and complete without it.

## Contributing

Issues and pull requests are welcome, especially anonymized samples of exports that fail. `pip install -e '.[dev]' && pytest`.

## License

[MIT](LICENSE)
