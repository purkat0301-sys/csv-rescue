"""Encoding, mojibake, delimiter and header-row detection (standard library only)."""
from __future__ import annotations

import csv
import io
import re
from collections import Counter

CANDIDATES = ["utf-8", "gb18030", "cp1251", "cp1252", "shift_jis", "euc-kr", "cp1250", "koi8-r"]
COMMON_ZH = set("\u7684\u4e00\u662f\u4e0d\u4e86\u4eba\u6211\u5728\u6709\u4ed6\u8fd9\u4e2d\u5927\u6765\u4e0a\u56fd\u4e2a\u5230\u8bf4\u4eec\u4e3a\u5b50\u548c\u4f60\u5730\u51fa\u9053\u4e5f\u65f6\u5e74\u5f97\u5c31\u90a3\u8981\u4e0b\u4ee5\u751f\u4f1a\u81ea\u7740\u53bb\u4e4b\u8fc7\u5bb6\u5b66\u5bf9\u53ef\u5979\u91cc\u540e\u5c0f\u4e48\u5fc3\u591a\u5929\u800c\u80fd\u597d\u90fd\u7136\u6ca1\u65e5\u4e8e\u8d77\u8fd8\u53d1\u6210\u4e8b\u53ea\u4f5c\u5f53\u60f3\u770b\u6587\u65e0\u5f00\u624b\u5341\u7528\u4e3b\u884c\u65b9\u53c8\u5982\u524d\u6240\u672c\u89c1\u7ecf\u5934\u9762\u516c\u540c\u4e09\u5df2\u8001\u4ece\u52a8\u4e24\u957f\u77e5\u6c11\u6837\u73b0\u5206\u5c06\u5916\u4f46\u8eab\u4e9b\u4e0e\u9ad8\u610f\u8fdb\u628a\u6cd5\u6b64\u5b9e\u56de\u4e8c\u7406\u7f8e\u70b9\u6708\u660e\u5176\u79cd\u58f0\u5168\u5de5\u5df1\u8bdd\u513f\u8005\u5411\u60c5\u90e8\u6b63\u540d\u5b9a\u5973\u95ee\u529b\u673a\u7ed9\u7b49\u51e0\u5f88\u4e1a\u6700\u95f4\u65b0\u4ec0\u6253\u4fbf\u4f4d\u56e0\u91cd\u88ab\u8d70\u7535\u56db\u7b2c\u95e8\u76f8\u6b21\u4e1c\u653f\u6d77\u53e3\u4f7f\u6559\u897f\u518d\u5e73\u771f\u542c\u4e16\u6c14\u4fe1\u5317\u5c11\u5173\u5e76\u5185\u52a0\u5316\u7531\u5374\u4ee3\u519b\u4ea7\u5165\u5148\u5c71\u4e94\u592a\u6c34\u4e07\u5e02\u773c\u4f53\u522b\u5904\u603b\u624d\u573a\u5e08\u4e66\u6bd4\u4f4f\u5458\u4e5d\u7b11\u6027\u901a\u76ee\u534e\u62a5\u7acb\u9a6c\u547d\u5f20\u6d3b\u96be\u795e\u6570\u4ef6\u5b89\u8868\u539f\u8f66\u767d\u5e94\u8def\u671f\u53eb\u6b7b\u5e38\u63d0\u611f\u91d1\u4f55\u66f4\u53cd\u5408\u653e\u505a\u7cfb\u8ba1\u6216\u53f8\u5229\u53d7\u5149\u738b\u679c\u4eb2\u754c\u53ca\u4eca\u4eac\u52a1\u5236\u89e3\u5404\u4efb\u81f3\u6e05\u7269\u53f0\u8c61\u8bb0\u8fb9\u5171\u98ce\u6218\u5e72\u63a5\u5b83\u8bb8\u516b\u7279\u89c9\u671b\u76f4\u670d\u6bdb\u6797\u9898\u5efa\u5357\u5ea6\u7edf\u8272\u5b57\u8bf7\u4ea4\u7231\u8ba9\u8ba4\u7b97\u8bba\u767e\u5403\u4e49\u79d1\u600e\u5143\u793e\u672f\u7ed3\u516d\u529f\u6307\u601d\u975e\u6d41\u6bcf\u9752\u7ba1\u592b\u8fde\u8fdc\u8d44\u961f\u8ddf\u5e26\u82b1\u5feb\u6761\u9662\u53d8\u8054\u8a00\u6743\u5f80\u5c55\u8be5\u9886\u4f20\u8fd1\u7559\u7ea2\u6cbb\u51b3\u5468\u4fdd\u8fbe\u529e\u8fd0\u6b66\u534a\u5019\u4e03\u5fc5\u57ce\u7236\u5f3a\u6b65\u5b8c\u9769\u6df1\u533a\u5373\u6c42\u54c1\u58eb\u8f6c\u91cf\u7a7a\u751a\u4f17\u6280\u8f7b\u7a0b\u544a\u6c5f\u8bed\u82f1\u57fa\u6d3e\u6ee1\u5f0f\u674e\u606f\u5199\u5462\u8bc6\u6781\u4ee4\u9ec4\u5fb7\u6536\u8138\u94b1\u515a\u5012\u672a\u6301\u53d6\u8bbe\u59cb\u7248\u53cc\u5386\u8d8a\u53f2\u5546\u5343\u7247\u5bb9\u7814\u50cf\u627e\u53cb\u5b69\u7ad9\u5e7f\u6539\u8bae\u5f62\u59d4\u65e9\u623f\u97f3\u706b\u9645\u5219\u9996\u5355\u636e\u5bfc\u5f71\u5931\u62ff\u7f51\u9999\u4f3c\u65af\u4e13\u77f3\u82e5\u5175\u5f1f\u8c01\u6821\u8bfb\u5fd7\u98de\u89c2\u4e89\u7a76\u5305\u7ec4\u9020\u843d\u89c6\u6d4e\u559c\u79bb\u867d\u574f\u5174\u5207\u56e2\u9152\u4ef7\u8d27\u6b3e\u989d\u5355\u53f7\u8ba2\u5ba2\u6237\u7a0e\u7968\u8d39\u671f\u652f\u4ed8\u94f6\u884c\u8d26\u91d1\u989d\u5907\u6ce8\u65e5\u671f")
COMMON_KO = set("\uc774\uc758\uac00\uc5d0\ub294\uc744\ub97c\ud558\uace0\ub2e4\ud55c\ub85c\uc11c\uc9c0\uae30\ub3c4\uc0ac\ub9ac\uc790\uc5b4\ub098\uc778\uc77c\uc815\ub300\uc218\uc2dc\uc544\uc804\uad6d\ubcf4\ub97c\ud55c\uac83\uacfc\uc694\ud574\uc81c\ubd80\uc0c1\uc8fc\uc6b0\ube44\uc138\uc5ec\uc18c\ub4e4\uc7a5\uc131\uac70\ub9cc\uba74\uac8c\uacbd\uacc4\ub0b4\ub77c\uc7ac\uc788\ud68c\uc6d0\uc911\ub3d9\uad6c\ubb34\ub9c8\ubaa8\ubbf8\ubc14\ubc1c\ubc29\ubc95\ubd84\uc120\uc2e0\uc2e4\uc548\uc57d\uc5f0\uc601\uc624\uc6a9\uc704\uc720\uc785\uc791\uc870\uc9c4\ucc28\uccb4\ucd5c\ud0c0\ud1b5\ud30c\ud3c9\ud45c\ud53c\ud559\ud569\ud604\ud654\ud6c4\ub418\uc5c8\ub2c8\uc2b5")
BOMS = [(b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")]


def _score(text: str, enc: str) -> float:
    """Higher is more plausible. Rewards letters forming words, penalizes odd symbols."""
    if not text:
        return 0.0
    n = len(text)
    bad = sum(1 for c in text if (ord(c) < 32 and c not in "\r\n\t") or 0x80 <= ord(c) < 0xA0 or c == "\ufffd")
    # characters that are rare in real data but common in wrong decodings
    odd = len(re.findall(r"[ÃÐÑÂ¤¦§¨©ª«¬®¯°±²³´µ¶·¸¹º»¼½¾¿×÷þÞ]", text))
    cyr = len(re.findall(r"[\u0400-\u04ff]", text))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    kana = len(re.findall(r"[\u3040-\u30ff]", text))
    hangul = len(re.findall(r"[\uac00-\ud7af]", text))
    rare_cjk = len(re.findall(r"[\u3400-\u4dbf\ue000-\uf8ff]", text))
    mixed = len(re.findall(r"[A-Za-z][\u0400-\u04ff]|[\u0400-\u04ff][A-Za-z]", text))
    latin_acc = len(re.findall(r"(?<=[A-Za-z])[\u00c0-\u017f]|[\u00c0-\u017f](?=[A-Za-z])", text))
    acc_runs = len(re.findall(r"[\u00c0-\u00ff]{3,}", text))
    s = -10.0 * bad - 2.0 * odd - 3.0 * rare_cjk - 4.0 * mixed - 3.0 * acc_runs + 1.0 * latin_acc
    case_flip = len(re.findall(r"[\u0430-\u044f][\u0410-\u042f]", text))
    s -= 3.0 * case_flip
    zh_common = sum(1 for c in text if c in COMMON_ZH)
    ko_common = sum(1 for c in text if c in COMMON_KO)
    halfkana = len(re.findall(r"[\uff61-\uff9f]", text))
    s -= 3.0 * halfkana
    s += 1.0 * cyr + 0.3 * cjk + 2.5 * zh_common + 2.5 * kana + 0.3 * hangul + 2.5 * ko_common
    # Cyrillic decoded from GBK etc. tends to mix scripts heavily; penalize mixtures
    scripts = sum(1 for x in (cyr, cjk, kana, hangul) if x > n * 0.01)
    if scripts > 1:
        s -= 0.5 * n
    return s / n


def detect_encoding(data: bytes) -> tuple[str, str]:
    """Return (encoding, reason)."""
    for bom, enc in BOMS:
        if data.startswith(bom):
            return enc, "byte order mark"
    try:
        data.decode("utf-8")
        return "utf-8", "valid UTF-8"
    except UnicodeDecodeError:
        pass
    sample = data[:200_000]
    best, best_s = "cp1252", float("-inf")
    for enc in CANDIDATES[1:]:
        try:
            text = sample.decode(enc)
        except UnicodeDecodeError:
            # allow a cut multi-byte char at the end of the sample
            try:
                text = sample[:-4].decode(enc) if len(sample) == 200_000 else None
            except UnicodeDecodeError:
                text = None
        if text is None:
            continue
        s = _score(text, enc)
        if s > best_s:
            best, best_s = enc, s
    return best, "best scoring legacy encoding"


_C2 = (r"[\x80-\xbf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013\u2014"
       r"\u2018-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122]")
MOJIBAKE = re.compile(r"(?:[\u00c2-\u00c3\u00d0\u00d1]" + _C2 + r"|[\u00e2-\u00e9]" + _C2 + "{2})")


def fix_mojibake(text: str) -> tuple[str, bool]:
    """Repair UTF-8 text that was decoded as cp1252/latin-1 and saved again ('ÐŸÑ€Ð¸' -> 'При')."""
    if len(MOJIBAKE.findall(text)) < 2:
        return text, False
    for enc in ("cp1252", "latin-1"):
        try:
            fixed = text.encode(enc).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if _score(fixed, "utf-8") > _score(text, "utf-8"):
            return fixed, True
    # line-by-line fallback for files where only some lines are broken
    out, changed = [], False
    for line in text.split("\n"):
        fixed_line = line
        if MOJIBAKE.search(line):
            for enc in ("cp1252", "latin-1"):
                try:
                    fixed_line = line.encode(enc).decode("utf-8")
                    changed = True
                    break
                except (UnicodeEncodeError, UnicodeDecodeError):
                    continue
        out.append(fixed_line)
    return "\n".join(out), changed


DELIMS = [",", ";", "\t", "|"]


def detect_delimiter(text: str) -> str:
    lines = [l for l in text.splitlines()[:200] if l.strip()]
    best, best_score = ",", -1.0
    for d in DELIMS:
        try:
            rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=d))
        except csv.Error:
            continue
        counts = [len(r) for r in rows if r]
        if not counts:
            continue
        mode, freq = Counter(counts).most_common(1)[0]
        if mode < 2:
            continue
        score = freq / len(counts) * min(mode, 50) ** 0.5
        if score > best_score:
            best, best_score = d, score
    return best


def _is_numberish(s: str) -> bool:
    return bool(re.fullmatch(r"[\s\d.,()+\-%$€£¥₸₽]*\d[\s\d.,()+\-%$€£¥₸₽]*", s.strip()))


def find_header_row(rows: list[list[str]]) -> int:
    """Index of the header row, skipping title / preamble lines above the table."""
    if not rows:
        return 0
    counts = [len([c for c in r if c.strip()]) for r in rows[:100]]
    widths = [len(r) for r in rows[:100]]
    mode = Counter(w for w in widths if w > 1).most_common(1)
    if not mode:
        return 0
    width = mode[0][0]
    for i, r in enumerate(rows[:50]):
        filled = [c for c in r if c.strip()]
        if len(r) >= width and len(filled) >= max(2, int(width * 0.6)):
            if sum(_is_numberish(c) for c in filled) <= len(filled) // 3:
                return i
    return 0
