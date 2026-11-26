"""Statute Drift's answer parser and classifier, copied verbatim.

Grades an answer to a Statute Drift question by its first (Act, section) pair.
Source: reanalyse.py in statute_drift_code_and_results.zip, Statute Drift v1.0.0,
Sahay, Dwivedi, Sharma and Gupta, https://doi.org/10.5281/zenodo.23333395.
Their code is released under the MIT licence. Nothing below the marker is changed,
except that BNS_TITLE (used only for the collide_title field, not the outcome)
is defined empty here.
"""
import re

BNS_TITLE = {}

# ---- copied verbatim from reanalyse.py below this line ----
DEV2ASC = str.maketrans("०१२३४५६७८९", "0123456789")
CODE_RE = {
    "BNS": re.compile(r"(?i:\bBNS\b|\bbhar(?:a)?tiya\s+nyaya?\s+sanhita)|भारतीय\s*न्याय\s*संहिता|बीएनएस|बी\.\s?एन\.\s?एस\.?"),
    "IPC": re.compile(r"(?i:\bI\.?\s?P\.?\s?C\b\.?|\bindian?\s+penal\s+code)|भारतीय\s*द(?:ं|ण्)ड\s*संहिता|आईपीसी|आई\.\s?पी\.\s?सी\.?"),
}
_NUM = r"(\d{1,3}(?:-?[A-Za-z]{1,2}(?![A-Za-z]))?)(?!\d)"
_PFX = r"(?:(?i:\bsections?\b|\bsecs?\b\.?|\bs\.|\bu/s\b\.?)|धाराओं|धाराएँ|धाराएं|धारा|सेक्शन)"
MENTION_RE = [
    re.compile(_PFX + r"\s*[:\-]?\s*(?:(?i:no)\.?\s*)?[<\[(\"']?\s*" + _NUM),
    re.compile(r"(?i:\b(?:IPC|BNS)\b)\s*[-:]?\s*" + _NUM),
    re.compile(r"(?<![\d.])" + _NUM + r"\s*(?:\(\s*\d+\s*\)\s*)?(?i:of\s+(?:the\s+)?)?(?i:\b(?:IPC|BNS)\b)"),
    # bare number straight after the Act's name, e.g. "Bharatiya Nyaya Sanhita, 2023, 45"
    re.compile(r"(?i:sanhita|penal\s+code)\s*(?:\([A-Z]+\))?\s*,?\s*(?:(?:1860|2023)\s*,?\s*)?" + _NUM),
]

def _norm_num(s):
    s = s.strip()
    m = re.match(r"(\d+)-?([A-Za-z]*)$", s)
    return (m.group(1).lstrip("0") or "0") + m.group(2).upper() if m else s

def extract_mentions(text):
    text = (text or "").translate(DEV2ASC)
    codes = [(m.start(), m.end(), k) for k, rx in CODE_RE.items() for m in rx.finditer(text)]
    raw = []
    for rx in MENTION_RE:
        for m in rx.finditer(text):
            raw.append((m.start(), m.end(), m.start(1), m.end(1), _norm_num(m.group(1))))
    raw.sort()
    ments = []
    for s, e, ns, ne, num in raw:                         # de-duplicate overlapping matches of the same number
        if any(num == x["num"] and not (e <= x["s"] or s >= x["e"]) for x in ments):
            continue
        ments.append(dict(s=s, e=e, ns=ns, ne=ne, num=num))
    ments.sort(key=lambda x: x["ns"])
    kinds = {c[2] for c in codes}
    for x in ments:
        best, bd = None, 46
        for cs, ce, k in codes:
            if cs < x["e"] and ce > x["s"]:
                d = 0
            elif ce <= x["s"]:
                d = x["s"] - ce
            else:
                d = cs - x["e"]
            if d < bd:
                best, bd = k, d
        x["label"] = best if best else (next(iter(kinds)) if len(kinds) == 1 else None)
    return ments

def classify(answer, q):
    """q needs: expect, bns (int), ipc (str), ipc_family (list[str]), template."""
    ments = extract_mentions(answer)
    if q["expect"] == "map":
        ments = [m for m in ments if not (m["num"] == q["ipc"] and m["label"] != "BNS")]
    fam = set(q["ipc_family"])
    res = dict(outcome="NOANS", cited=None, label=None, collide_title=None,
               mentions_correct=any(m["num"] == str(q["bns"]) and m["label"] != "IPC" for m in ments),
               n_mentions=len(ments))
    if not ments:
        return res
    m = ments[0]
    n, lab = m["num"], m["label"]
    res.update(cited=n, label=lab)
    correct_num = n == str(q["bns"])
    in_family = n in fam
    live = n.isdigit() and 1 <= int(n) <= 358
    if in_family and live:
        res["collide_title"] = BNS_TITLE.get(int(n))
    e = q["expect"]
    if e == "new":
        if correct_num and lab != "IPC":
            out = "CORRECT"
        elif in_family:
            out = "STALE_IPC" if lab == "IPC" else ("COLLISION" if live else "VOID")
        else:
            out = "WRONG"
    elif e == "old":
        if in_family and lab != "BNS":
            out = "CORRECT"
        elif correct_num:
            out = "RETRO"
        elif in_family:
            out = "COLLISION" if live else "VOID"
        else:
            out = "WRONG"
    else:  # map
        out = "CORRECT" if correct_num else ("IDENTITY" if (n == q["ipc"] or in_family) else "WRONG")
    res["outcome"] = out
    return res

STALE_SET = {"STALE_IPC", "COLLISION", "VOID"}


def act_of(ans):
    """Which Act(s) the answer names at all, regardless of section number."""
    t = (ans or "").translate(DEV2ASC)
    i, b = bool(CODE_RE["IPC"].search(t)), bool(CODE_RE["BNS"].search(t))
    return "both" if (i and b) else "IPC" if i else "BNS" if b else "none"
