"""Column-wise normalization of numbers and dates, plus the full rescue pipeline."""
from __future__ import annotations

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from .detect import detect_delimiter, detect_encoding, find_header_row, fix_mojibake

CURRENCY = "$€£¥₸₽₺₹₩"
NUM_RE = re.compile(r"^\(?[-+]?[" + CURRENCY + r"]?\s?[-+]?\d[\d\s.,'\u00a0\u202f]*\)?\s?[" + CURRENCY + r"%]?$|^[-+]?\d[\d\s.,'\u00a0\u202f]*\s?[A-Z]{3}$")


def _num_style(values: list[str]) -> str | None:
    """Decide the decimal separator for a column: '.' or ',' (None if not numeric)."""
    vals = [v.strip() for v in values if v.strip()]
    if not vals or sum(bool(NUM_RE.match(v)) for v in vals) < 0.9 * len(vals):
        return None
    votes = Counter()
    for v in vals:
        core = re.sub(r"[^\d.,]", "", v)
        if "," in core and "." in core:
            votes["," if core.rfind(",") > core.rfind(".") else "."] += 3
        elif "," in core:
            tail = core.split(",")[-1]
            votes["," if len(tail) != 3 or core.count(",") == 1 and len(core.split(",")[0]) > 3 else "."] += 1
        elif "." in core:
            tail = core.split(".")[-1]
            votes["." if len(tail) != 3 or core.count(".") == 1 else ","] += 1
    if not votes:
        return "."
    return votes.most_common(1)[0][0]


def to_number(v: str, decimal: str) -> str:
    s = v.strip()
    if not s:
        return ""
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-") or s.endswith("-") and len(s) > 1
    pct = s.endswith("%")
    s = re.sub(r"[^\d.,]", "", s)
    thousands = "," if decimal == "." else "."
    s = s.replace(thousands, "").replace(decimal, ".")
    if s.count(".") > 1:
        return v
    if pct:
        try:
            s = repr(round(float(s) / 100, 10))
        except ValueError:
            return v
    return ("-" if neg else "") + s


DATE_PATTERNS = {
    "ymd": re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T].*)?$"),
    "dmy": re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?:[ T].*)?$"),
}


def _date_style(values: list[str]) -> str | None:
    vals = [v.strip() for v in values if v.strip()]
    if not vals:
        return None
    if all(DATE_PATTERNS["ymd"].match(v) for v in vals):
        return "ymd"
    if all(DATE_PATTERNS["dmy"].match(v) for v in vals):
        firsts = [int(DATE_PATTERNS["dmy"].match(v).group(1)) for v in vals]
        seconds = [int(DATE_PATTERNS["dmy"].match(v).group(2)) for v in vals]
        if any(x > 12 for x in seconds) and all(x <= 12 for x in firsts):
            return "mdy"
        if any(x > 12 for x in firsts):
            return "dmy"
        # ambiguous: dots are almost always day.month (Europe, CIS); slashes ambiguous -> keep dmy
        return "dmy" if any("." in v for v in vals) else "ambiguous"
    return None


def to_iso(v: str, style: str) -> str:
    s = v.strip()
    if not s:
        return ""
    m = DATE_PATTERNS["ymd" if style == "ymd" else "dmy"].match(s)
    if not m:
        return v
    a, b, c = (int(x) for x in m.groups())
    if style == "ymd":
        y, mo, d = a, b, c
    elif style == "dmy":
        d, mo, y = a, b, c
    else:
        mo, d, y = a, b, c
    if y < 100:
        y += 2000 if y < 70 else 1900
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return v


def excel_safe(v: str) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @ at the start of text)."""
    if v and v[0] in "=+-@\t\r" and not NUM_RE.match(v):
        return "'" + v
    return v


@dataclass
class Report:
    encoding: str = ""
    encoding_reason: str = ""
    mojibake_fixed: bool = False
    delimiter: str = ""
    skipped_preamble: list[str] = field(default_factory=list)
    rows: int = 0
    columns: int = 0
    dropped_empty_rows: int = 0
    dropped_empty_columns: int = 0
    renamed_headers: dict = field(default_factory=dict)
    number_columns: dict = field(default_factory=dict)  # name -> decimal sep
    date_columns: dict = field(default_factory=dict)    # name -> style
    ambiguous_dates: list[str] = field(default_factory=list)
    formula_cells_escaped: int = 0


def _dedupe_headers(headers: list[str], rep: Report) -> list[str]:
    out, seen = [], Counter()
    for i, h in enumerate(headers):
        name = re.sub(r"\s+", " ", h.replace("\ufeff", "")).strip() or f"column_{i + 1}"
        seen[name] += 1
        if seen[name] > 1:
            name = f"{name}_{seen[name]}"
        if name != h:
            rep.renamed_headers[h] = name
        out.append(name)
    return out


def rescue(data: bytes, encoding: str | None = None, delimiter: str | None = None, numbers: bool = True,
           dates: bool = True, safe: bool = True, skip_preamble: bool = True,
           date_order: str | None = None) -> tuple[list[list[str]], Report]:
    rep = Report()
    if encoding:
        rep.encoding, rep.encoding_reason = encoding, "given"
    else:
        rep.encoding, rep.encoding_reason = detect_encoding(data)
    text = data.decode(rep.encoding, errors="replace")
    text, rep.mojibake_fixed = fix_mojibake(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    rep.delimiter = delimiter or detect_delimiter(text)
    rows = list(csv.reader(io.StringIO(text), delimiter=rep.delimiter))
    if skip_preamble:
        h = find_header_row(rows)
        rep.skipped_preamble = [rep.delimiter.join(r).strip() for r in rows[:h]]
        rows = rows[h:]
    before = len(rows)
    rows = [r for r in rows if any(c.strip() for c in r)]
    rep.dropped_empty_rows = before - len(rows)
    if not rows:
        return [], rep
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    keep = [j for j in range(width) if any(r[j].strip() for r in rows)]
    rep.dropped_empty_columns = width - len(keep)
    rows = [[r[j] for j in keep] for r in rows]
    header = _dedupe_headers(rows[0], rep)
    body = [[c.strip() for c in r] for r in rows[1:]]
    for j, name in enumerate(header):
        col = [r[j] for r in body]
        if dates:
            st = date_order or _date_style(col)
            if st == "ambiguous":
                rep.ambiguous_dates.append(name)
            elif st:
                rep.date_columns[name] = st
                for r in body:
                    r[j] = to_iso(r[j], st)
                continue
        if numbers:
            dec = _num_style(col)
            if dec:
                rep.number_columns[name] = dec
                for r in body:
                    r[j] = to_number(r[j], dec)
    if safe:
        for r in body:
            for j, c in enumerate(r):
                e = excel_safe(c)
                if e != c:
                    rep.formula_cells_escaped += 1
                    r[j] = e
    rep.rows, rep.columns = len(body), len(header)
    return [header] + body, rep


def write_csv(rows: list[list[str]], excel: bool = False) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n" if excel else "\n")
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig" if excel else "utf-8")
