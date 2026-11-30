# Changelog

## 0.2.0 - 2026-11-30

### Added
- XLSX output: `--xlsx` or any `-o` path ending in `.xlsx`. Written with the standard library only (no new runtime dependency). Normalized number columns become number cells, ISO date columns become date cells (`yyyy-mm-dd` format); values with leading zeros, more than 15 significant digits, or that are not clean numbers/dates stay text. Bold frozen header row with an auto-filter. Formula-like text is stored as text cells instead of being prefixed with `'`.
- The text and JSON reports count number, date and text cells in the workbook.
- 8 tests, including a read-back with openpyxl and a LibreOffice round trip (skipped when LibreOffice is not installed). `openpyxl` is a dev/test dependency only.

### Changed
- CI: GitHub Actions are pinned to commit SHAs, and third-party Python packages are installed with `constraints-ci.txt` (exact versions, regenerated with `uv pip compile`). No code change.

## 0.1.0 - 2026-11-29

### Added
- Encoding detection (BOM, UTF-8, GB18030, Windows-1251, KOI8-R, Windows-1252/1250, Shift_JIS, EUC-KR) and mojibake repair.
- Delimiter detection, title-row skipping, header clean-up, empty row/column removal.
- Per-column number and date normalization with ambiguity reporting.
- Formula-injection escaping, `--excel` output, text/JSON report, stdin input.
- Synthetic Windows-1251 bank export example and 14 tests.
