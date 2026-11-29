# Changelog

## Unreleased

### Changed
- CI: GitHub Actions are pinned to commit SHAs, and third-party Python packages are installed with `constraints-ci.txt` (exact versions, regenerated with `uv pip compile`). No code change.

## 0.1.0 - 2026-11-29

### Added
- Encoding detection (BOM, UTF-8, GB18030, Windows-1251, KOI8-R, Windows-1252/1250, Shift_JIS, EUC-KR) and mojibake repair.
- Delimiter detection, title-row skipping, header clean-up, empty row/column removal.
- Per-column number and date normalization with ambiguity reporting.
- Formula-injection escaping, `--excel` output, text/JSON report, stdin input.
- Synthetic Windows-1251 bank export example and 14 tests.
