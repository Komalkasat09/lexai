"""SUPERSEDED by research/revision/audit.py. Kept for the record; do not cite its counts.

This check also accepts section numbers quoted inside headings, so it overstates agreement
(for example it accepts CrPC 132 -> BNSS 150, which appears only in the title of BNSS 151).
The audit that replaces it finds 1,261 matches, 8 differences and 5 unlisted sections.

E10a (post hoc, camera-ready): check every row of our correspondence table against NCRB's own pages.

Independent of Dhara's parser: reads the raw NCRB Sankalan SectionTable pages (each prints the table
new->old and old->new) and asks, for each of our old sections,
  supported: every successor we list shares an official row with that old section;
  missing:   official rows pair the old section with a successor we do not list;
  omitted:   the official page marks the section Deleted (or blank) and gives no successor.
Rows that do not pass automatically are listed for a human to read. Nothing is corrected here.

    python scripts/e10_verify_table.py --ncrb <folder with SectionTable*.html> --out <report.json>
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

TABLE = Path(__file__).resolve().parent.parent / "transition" / "ncrb_correspondence.json"
NEW_TO_OLD = {"BNS": "IPC", "BNSS": "CRPC", "BSA": "IEA"}
NUMBER = r"\d{1,3}(?:-?[A-Z]{1,2})?(?![A-Za-z\d])"
# A section reference: a number opening the cell, a number followed by a full stop and a capital
# (a heading), or a number followed by a sub-section bracket.
STRICT = re.compile(rf"(?:^\s*({NUMBER}))|(?:(?<![\w(])({NUMBER})\s*\.\s*[A-Z“‘―—\"'(])|(?:(?<![\w(])({NUMBER})\s*\(\s*\w)")
LOOSE = re.compile(rf"(?<![\w(])({NUMBER})")
STATUS = re.compile(r"^\s*(deleted|new\b|repealed)", re.I)


def norm(number):
    """'105-I' -> '105I'."""
    return number.replace("-", "")


def refs(cell, pattern):
    """Section numbers in one table cell."""
    return {norm(next(g for g in m.groups() if g)) for m in pattern.finditer(cell)}


def official_rows(path):
    """(new cell, old cell, new cell above, old cell above) for every row of both printed directions."""
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    for index, table in enumerate(soup.find_all("table")[:2]):
        above = ["", ""]
        for tr in table.find_all("tr"):
            cells = [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in tr.find_all(["td", "th"])]
            if len(cells) != 2 or re.match(r"(CHAPTER|PART)\b", cells[0] or cells[1], re.I):
                continue
            new, old = cells if index == 0 else cells[::-1]
            yield new, old, above[0], above[1]
            above = [new or above[0], old or above[1]]


def main():
    """Compare and write the report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ncrb", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    mapping = json.loads(TABLE.read_text(encoding="utf-8"))["mapping"]

    strict, loose, evidence, seen_old = defaultdict(set), defaultdict(set), defaultdict(list), set()
    for new_act, old_act in NEW_TO_OLD.items():
        for new, old, new_above, old_above in official_rows(args.ncrb / f"SectionTable{new_act}.html"):
            for o in refs(old or old_above, LOOSE):
                key = f"{old_act}:{o}"
                loose[key] |= {f"{new_act}:{n}" for n in refs(new or new_above, LOOSE)}
                evidence[key].append([new, old])
            for o in refs(old, STRICT):
                seen_old.add(f"{old_act}:{o}")
                if not STATUS.match(new):
                    strict[f"{old_act}:{o}"] |= {f"{new_act}:{n}" for n in refs(new, STRICT)}

    verdicts, review = Counter(), []
    for key, entry in mapping.items():
        ours = set(entry["new"])
        unsupported, missing = sorted(ours - loose[key]), sorted(strict[key] - ours)
        if key not in seen_old and not evidence[key]:
            verdict = "not on page"
        elif unsupported:
            verdict = "successor not supported"
        elif missing:
            verdict = "official row lists more"
        else:
            verdict = "agrees"
        verdicts[(entry["relation"], verdict)] += 1
        if verdict != "agrees":
            review.append({"old": key, "relation": entry["relation"], "ours": sorted(ours), "verdict": verdict,
                           "unsupported": unsupported, "missing": missing, "official": evidence[key][:8]})
    report = {"post_hoc": True, "old_sections": len(mapping),
              "agree": sum(v for (_, verdict), v in verdicts.items() if verdict == "agrees"),
              "by_relation": {f"{r} | {v}": n for (r, v), n in sorted(verdicts.items())},
              "official_not_in_table": sorted(seen_old - set(mapping)), "for_review": review}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "for_review"}, indent=1, ensure_ascii=False))
    for r in review:
        print(r["verdict"], r["old"], r["relation"], r["ours"], "unsup", r["unsupported"], "miss", r["missing"],
              [[c[:70] for c in e] for e in r["official"][:3]])


if __name__ == "__main__":
    main()
