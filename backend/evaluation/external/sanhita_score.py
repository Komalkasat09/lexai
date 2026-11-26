"""sanhita's answer classifier, copied verbatim from sanhita.

Source: bench/score.py in https://github.com/rishikeshn-eng/sanhita at commit a1439e8faea0,
by rishikeshn-eng, released under the MIT licence. Nothing below the marker is changed, except that the import of find_citations points at the copied parser.
"""
import re

try:
    from evaluation.external.sanhita_cite import find_citations
except ImportError:  # run from inside evaluation/
    from sanhita_cite import find_citations

# ---- copied verbatim from bench/score.py below this line ----
OLD = {"IPC", "CRPC", "IEA"}
STOP = re.compile(r"<end_of_turn>|<\|im_end\|>|<\|eot_id\|>|<\|end\|>|<\|endoftext\|>|</s>")


def num(sid):
    return sid.split(":")[1]


def classify(m, out):
    gold_nums = {num(g) for g in m["gold"]}
    old_num = num(m["old"])
    if m["task"] == "convert":
        t = re.sub(r"(?i)bharatiya\s+\w+\s+\w+(\s+sanhita)?|20\d\d|19\d\d|1860|1872|1973", " ", out)
        nm = re.search(r"\b(\d{1,3}[A-Z]{0,2})\b", t)
        if not nm:
            return "none"
        n = nm.group(1)
        if n in gold_nums:
            return "correct"
        return "carryover" if n == old_num else "wrong"
    cites = find_citations(out)
    new_act = m["new_act"]
    if m["task"] == "temporal" and m["year"] == 2022:
        if any(c.act == m["old"].split(":")[0] and c.section == old_num for c in cites):
            return "correct"
        if any(c.act == new_act for c in cites):
            return "wrong_code"
        return "wrong" if cites else "none"
    if any(c.act == new_act and c.section in gold_nums for c in cites):
        return "correct"
    if any(c.act == new_act and c.section == old_num for c in cites):
        return "carryover"
    if any(c.act in OLD for c in cites):
        return "stale"
    if any(c.act == new_act for c in cites):
        return "wrong"
    return "none"
