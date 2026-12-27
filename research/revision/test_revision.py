"""Check the shipped reports and inputs. No model endpoint or downloads needed."""
from collections import Counter
import csv
import json

from openpyxl import load_workbook
import pytest

from common import HERE, OUT, ct
from penalties import limits
from review import START, BLOCK, build, read_scores, score, e7, source
from audit import old_numbers


def report(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def test_duplicate_headings_and_references():
    assert list(old_numbers("CRPC", "132. Protection under sections 148, 149 and 150.")) == ["132"]
    assert list(old_numbers("IPC", "126. Something mentioned in sections 125 and 126.")) == ["126"]
    assert list(old_numbers("IPC", "231. First. 255. Second. 489A. Third.")) == ["231", "255", "489A"]
    assert list(old_numbers("IEA", "81A. Other. Explanation of S. 90A")) == ["81A", "90A"]


def test_mapping_ledger():
    with (OUT / "mapping_audit.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({r["old"] for r in rows}) == 1274
    assert Counter(r["status"] for r in rows) == {"match": 1261, "different": 8, "absent": 5}
    resolver = ct.CitationTranslator(OUT / "heading_lookup.json")
    assert resolver.resolve("IEA", "2") == ("omitted", [])
    assert resolver.resolve("IPC", "55A") == ("unknown", [])
    assert resolver.resolve("CRPC", "132")[1] == ["BNSS:151"]
    assert resolver.resolve("IPC", "498A")[1] == ["BNS:85", "BNS:86"]
    assert ct.CitationTranslator().resolve("CRPC", "132")[1] == ["BNSS:151", "BNSS:150"]
    for r in rows:
        assert bool(r["table_row_target"]) == (r["status"] != "absent")
        assert set(resolver.resolve(*r["old"].split(":"))[1]) == set(r["heading_targets"].split())


def test_replicated_results():
    data = report("replication.json")
    reference = json.loads((HERE.parent / "results/e10/detection_agreement.json").read_text())
    for group, counts in data["detection"].items():
        assert counts == reference["scores"][group]
    p = data["published_15"]["all"]
    assert (p["n"], p["gained"], p["lost"], p["changed_text"], p["changed_correct"]) == (42750,4930,16,127,18)
    assert p["after"] - p["checked"] == 18
    assert (p["stale"], p["recovered"]) == (5092, 4904)
    assert data["same_855"]["gpt-oss-120b/lexai"]["checked"] == 739
    d = report("dates.json")
    assert d["exact"]["all"] == {"exact": 2442, "n": 2442}
    assert d["side"]["all"] == {"correct": 36, "n": 38}
    assert d["lead_act"]["all"] == {"correct": 8, "n": 12}


def test_penalty_units_and_results():
    assert list(limits("up to two years and fine up to ₹5,000")) == [("months", 24), ("inr", 5000)]
    assert list(limits("extend to three months or fine which may extend to two hundred rupees")) == [
        ("months", 3), ("inr", 200)]
    assert list(limits("at least two years, or a fine")) == []
    with (OUT / "penalties.csv").open() as f:
        ledger = list(csv.DictReader(f))
    assert len(ledger) == len({(r["qid"],r["unit"],r["stated"]) for r in ledger}) == 64
    bad = [r for r in ledger if r["stated"] != r["reference"]]
    assert Counter(r["unit"] for r in bad) == {"months": 9, "inr": 18}
    assert len({r["qid"] for r in bad}) == 26
    assert all(r["first_citation_grade"] == "CORRECT" for r in bad)


def test_retrieval_cache():
    rows = list(map(json.loads, (OUT / "retrieval_rows.jsonl").read_text().splitlines()))
    assert len(rows) == 285 * 2 * 2 * 3
    ids = {x["prompt_sha256"] for x in map(json.loads,(OUT/"gemma.jsonl").read_text().splitlines())}
    assert len(ids) == 310
    assert sum(r.get("prompt_sha256") in ids for r in rows) == 480
    for k, counts in report("retrieval.json")["groups"].items():
        method, index, period = k.split("/")
        subset = [r for r in rows if r["method"] == method and r["index"] == index
                  and ("|pre_edge_en" in r["qid"]) == (period == "old")]
        assert len(subset) == counts["n"] == 285
        for field in ("before", "after", "hit3"):
            assert sum(bool(r.get(field)) for r in subset) == counts[field]


@pytest.mark.skipif(not (HERE.parent / "lawyer_review/citation_review_sheet.xlsx").exists(),
                    reason="Requires the original coordinator materials in the full repository")
def test_review_packet(tmp_path):
    # Test fixtures in pytest's temporary directory are never used as evidence.
    blank = tmp_path / "blank.xlsx"
    build(blank)
    with pytest.raises(e7.SheetError):
        read_scores(blank)
    w = load_workbook(blank)
    assert [len(v.cells.ranges) for v in w["Ratings"].data_validations.dataValidation] == [180,180,180,60]
    assert max(d.height for d in w["Answers"].row_dimensions.values()) < 409
    expected = [line for r in source() for v in r[1:5] for line in v.splitlines() if line.strip()]
    shown = [r[0] for r in w["Answers"].values if r[0] and not r[0].startswith(("Select the item", "Item ", "Version "))]
    assert shown == expected
    w["Start"]["B13"], w["Start"]["B14"], w["Start"]["B15"] = "TEST-1", 2000, "test"
    a, b = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    for item in range(60):
        i = START + item * BLOCK
        for j in [1,2,3]:
            for col,val in enumerate(["Correct", "Yes", "No"], 2):
                w["Ratings"].cell(i+j,col,val)
        w["Ratings"].cell(i+4,2,"No preference")
    w.save(a)
    with pytest.raises(e7.SheetError):
        score(a, a)
    w["Start"]["B13"] = "TEST-2"
    w["Ratings"]["B5"] = "Incorrect"
    w.save(b)
    data = score(a, b)
    assert data["items"] == 60
    assert data["agreement"]["correct/all"]["observed_agreement"] == round(179/180, 4)
    assert data["agreement"]["content/all"]["kappa"] is None
