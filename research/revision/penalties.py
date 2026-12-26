"""Post hoc screen of quantitative maximum claims in actual E3 LexAI rewrites."""
from collections import Counter
from datetime import date
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

from bs4 import BeautifulSoup
from common import BACKEND, DATA, OUT, save, ct, classify, load_questions

NUMS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), range(1, 13)))
NUMS["a"] = 1
N = r"(?:[\d,]+|" + "|".join(NUMS) + ")"
CAP = re.compile(rf"\b(?:extend(?:ing)? to|up to|not exceeding|maximum(?: imprisonment| term)? of) "
                 rf"({N})(?: (hundred|thousand))? (years?|months?|rupees)\b", re.I)


def limits(text):
    text = re.sub(r"(?:₹|Rs\.?|INR)\s*([\d,]*\d)\b", r"\1 rupees", text)
    for m in CAP.finditer(text.lower()):
        n, factor, unit = m.groups()
        v = int(n.replace(",", "")) if n[0].isdigit() else NUMS[n]
        v *= {None: 1, "hundred": 100, "thousand": 1000}[factor]
        yield ("inr" if unit == "rupees" else "months"), (v * 12 if unit.startswith("year") else v)


def statute(path):
    soup = BeautifulSoup(path.read_bytes(), "html.parser", from_encoding="utf-8")
    sections = {}
    for p in soup.find_all("p"):
        first = " ".join(p.get_text(" ").split())
        m = re.match(r"^(\d+)\.", first)
        if m:
            sections[m[1]] = first + " " + " ".join(" ".join(x.get_text(" ").split())
                                                     for x in p.find_next_siblings("p"))
    return sections


def references(source):
    sections = statute(source)
    with (DATA / "caps.csv").open(encoding="utf8") as f:
        refs = {r["ipc"]: r for r in csv.DictReader(f)}
    for r in refs.values():
        num, _, sub = r["bns"].partition("(")
        text = sections[num]
        if sub:
            clause = int(sub[:-1])
            text = text.split(f"({clause})", 1)[1].split(f"({clause+1})", 1)[0]
        if num == "106":
            text = text.split("registered medical practitioner")[0]
        amounts = set(limits(text))
        for unit in ("months", "inr"):
            if r[unit] and (unit, int(r[unit])) not in amounts:
                raise ValueError((r, amounts, text[:250]))
    return refs


def screen(sd, source):
    refs = references(source)
    questions = load_questions(sd)
    reader = ct.CitationTranslator()
    ledger = []
    path = BACKEND / "evaluation/results_e3_statute_drift/lexai_responses.jsonl"
    pool = Counter()
    for r in map(json.loads, path.read_text().splitlines()):
        qid = r["query_id"]
        q = questions[qid]
        pool["all"] += 1
        if q["ipc"] not in refs:
            continue
        ref = refs[q["ipc"]]
        pool["in_panel"] += 1
        when = date.fromisoformat(q["date"]) if isinstance(q["date"], str) and q["date"] else None
        answer = reader.translate(r["answer"], when).text
        grade = classify(answer, q)["outcome"]
        seen = set()
        for lineno, line in enumerate(answer.splitlines(), 1):
            for sentence in re.split(r"(?<=[.!?])\s+", line):
                clean = " ".join(sentence.replace("*", "").split())
                replacements = re.findall(r"BNS Sections? ([\d and]+) \(formerly ([^)]*)\)", clean)
                if len(replacements) != 1:
                    continue
                ids, original = replacements[0]
                if ref["bns"].split("(")[0] not in ids.split() or not re.search(
                        rf"(?<!\w){ref['ipc']}(?!\w)", original, re.I):
                    continue
                # Exclude sentences framed as historical comparisons or exceptions.
                if re.search(r"\b(earlier|previously|repealed|erstwhile|formerly (?:under|punishable)|originally|original provision|old|medical practitioner)\b",
                             clean, re.I):
                    continue
                # Measure only following text to avoid attributing a historical quote
                # to a later citation in a reference list.
                following = clean.split("(formerly ", 1)[1].split(")", 1)[-1]
                for unit, value in limits(following):
                    if not ref[unit] or (unit, value) in seen:
                        continue
                    seen.add((unit, value))
                    ledger.append(dict(qid=qid, ipc=q["ipc"], bns=ref["bns"], line=lineno, unit=unit, stated=value,
                                       reference=int(ref[unit]), match=value == int(ref[unit]),
                                       first_citation_grade=grade, sentence=clean))
    groups = {}
    for unit in ("months", "inr", "all"):
        rows = [r for r in ledger if unit == "all" or r["unit"] == unit]
        groups[unit] = dict(claims=len(rows), matches=sum(r["match"] for r in rows),
                            answers=len({r["qid"] for r in rows}), distinct_ipc=len({r["ipc"] for r in rows}),
                            answers_with_mismatch=len({r["qid"] for r in rows if not r["match"]}),
                            discrepancies_passing_grader=sum(not r["match"] and r["first_citation_grade"]=="CORRECT"
                                                             for r in rows))
    save("penalties.json", dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
         source_url="https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNS.html",
         panel=len(refs), pool=pool, counts=groups))
    with (OUT / "penalties.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=ledger[0], lineterminator="\n")
        w.writeheader()
        w.writerows(ledger)
    print(groups)


if __name__ == "__main__":
    screen(Path(sys.argv[1]), Path(sys.argv[2]) / "ChaptersBNS.html")
