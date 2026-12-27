"""Check both NCRB table directions by section headings. Keep original experimental data frozen."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from bs4 import BeautifulSoup
from common import OUT, ct, save

SITE = "https://www.ncrb.mha.gov.in/uploads/SankalanPortal/"
# A number in a cross-reference inside a title does not introduce a heading.
START = re.compile(r"^(\d{1,3}(?:-?[A-Z]{1,2})?)\b")
ADDITIONAL = re.compile(r" (?P<num>\d{1,3}(?:-?[A-Z]{1,2})?)\.\s*(?=[A-Z―])")


def old_numbers(act, text):
    first = START.match(text)
    if first:
        yield first[1].replace("-", "")
    if act == "IPC" or (act == "IEA" and text.startswith("3.")):
        # Multiple printed headings in one cell. Some reverse CrPC rows repeat
        # the *new* heading after the old one, so don't apply this rule there.
        for m in ADDITIONAL.finditer(text):
            yield m["num"].replace("-", "")
    if act == "CRPC" and text.startswith("B.") and "37. Public when to assist" in text:
        yield "37"
    if act == "IEA":
        # The explanations on proper custody moved to BSA 80 and 81.
        for n in re.findall(r"Explanation of S\. (90A?)\b", text):
            yield n


def extract(path, old, new):
    soup = BeautifulSoup(path.read_bytes(), "html.parser", from_encoding="utf-8")
    tables = soup.find_all("table")
    if len(tables) < 2:
        raise ValueError(f"{path}: expected both table directions")
    for direction, table in enumerate(tables[:2], 1):
        for row, tr in enumerate(table.find_all("tr"), 1):
            cells = [" ".join(td.get_text(" ").split()) for td in tr.find_all(["td", "th"])]
            if len(cells) != 2:
                continue
            n, o = cells if direction == 1 else cells[::-1]
            num = START.match(n)
            if new == "BNS" and n.startswith("Cheating by personation 319(1)"):
                num = START.match("319")
            for key in old_numbers(old, o):
                if num:
                    target = new + ":" + num[1]
                elif n.lower() == "deleted" or (not n and "Repealed" in o):
                    target = ""
                else:
                    raise ValueError(f"Inspect {path} t{direction} r{row}: {n} / {o}")
                yield old + ":" + key, target, f"T{direction}R{row}"


def audit(folder):
    table = json.loads(ct.DEFAULT_TABLE.read_text())
    m = table["mapping"]
    evidence = defaultdict(list)
    urls, digests = {}, {}
    for old, new in table["old_to_new_act"].items():
        path = folder / f"SectionTable{new}.html"
        urls[old] = SITE + path.name
        digests[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        for key, target, row in extract(path, old, new):
            evidence[key].append((target, row))
    if len(m) != 1274 or len(evidence) != 1269 or evidence.keys() - m.keys():
        raise ValueError(f"Table coverage changed. Inspect {evidence.keys() - m.keys()} and {m.keys() - evidence.keys()}")
    checked, ledger, groups = {}, [], defaultdict(Counter)
    for key, entry in m.items():
        refs = evidence.get(key, [])
        ids = sorted({num for num, _ in refs if num})
        rel = entry["relation"]
        status = ("absent" if not refs else "match" if set(ids) == set(entry["new"]) else "different")
        groups[rel][status] += 1
        note = {"absent": "No explicit old heading. Withhold from verified lookup.",
                "different": "Cross-reference inside title is not a successor.",
                "match": ""}[status]
        if key == "IEA:2":
            note = "Repealed. The new cell is blank, not a continuation of section 1."
        if key in {"IEA:90", "IEA:90A"}:
            note = "The first listed target takes the explanation on proper custody only."
        if refs and ids and any(not n for n, _ in refs):
            note = "Some clauses deleted. Only section-level targets compared."
        if refs:
            checked[key] = {"relation": rel, "new": [x for x in entry["new"] if x in ids] +
                            [x for x in ids if x not in entry["new"]]}
            if not ids:
                checked[key]["relation"] = "omitted"
        ledger.append([key, rel, " ".join(entry["new"]), " ".join(ids), status, note,
                       " ".join(f"{row}={num or '-'}" for num, row in refs), urls[key.split(":")[0]]])
    # Cardinality describes the crosswalk only. It says nothing about substantive equivalence.
    frequency = Counter(n for v in checked.values() for n in v["new"])
    for v in checked.values():
        ns = v["new"]
        v["relation"] = ("omitted" if not ns else "split" if len(ns) > 1
                         else "merged" if frequency[ns[0]] > 1 else "equivalent")
    with (OUT / "mapping_audit.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["old", "original_relation", "original_targets", "heading_targets", "status",
                    "note", "table_row_target", "source"])
        w.writerows(ledger)
    report = {"sources_sha256": digests, "original_relations": groups,
              "status": Counter(r[4] for r in ledger), "exceptions": [r[0] for r in ledger if r[4] != "match"]}
    save("mapping_summary.json", report)
    table.update(mapping=checked, audit="Heading-based sensitivity analysis. Five unlisted sections withheld. "
                 "Relation names describe cardinality only. See mapping_audit.csv.")
    save("heading_lookup.json", table)
    print(report)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
