"""Regrade the original outputs and compare with the conservative second lookup."""
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import csv
import json
import sys

import pandas as pd
from common import BACKEND, OUT, DATA, classify, ct, load_questions, save

sys.path.insert(0, str(BACKEND / "scripts"))
from e10_detection_agreement import script_of, parser_sd


def when(q):
    return date.fromisoformat(q["date"]) if pd.notna(q["date"]) else None


def temporal(qs, reader):
    exact = defaultdict(Counter)
    for q in qs.values():
        d = when(q)
        if d:
            for k in [q["template"], "all"]:
                exact[k].update(n=1, exact=int(ct.offence_date_from_text(q["text"]) == d))
    cases = json.loads((BACKEND / "evaluation/date_cases/ambiguous_dates.json").read_text())
    side = defaultdict(Counter)
    for cat, expected, text in cases["cases"]:
        d = ct.offence_date_from_text(text)
        actual = "undated" if d is None else "pre" if d < ct.COMMENCEMENT else "post"
        for k in [cat, "all"]:
            side[k].update(n=1, correct=int(actual == expected))
    with (DATA / "savings.csv").open(encoding="utf8") as f:
        examples = list(csv.DictReader(f))
    savings = defaultdict(Counter)
    for r in examples:
        d = ct.offence_date_from_text(r["question"])
        text = reader.translate(r["original"], d).text
        lead = text.split()[0].upper()
        r.update(parsed_date=str(d), output=text, lead=lead, correct=lead == r["expected_lead"])
        for k in [r["rule"], "all"]:
            savings[k].update(n=1, correct=int(r["correct"]))
    save("dates.json", {"exact": exact, "side": side, "lead_act": savings, "examples": examples})


def run(sd):
    qs = load_questions(sd)
    old = ct.CitationTranslator()
    alt = ct.CitationTranslator(OUT / "heading_lookup.json")
    temporal(qs, old)
    models, detection, paired = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    changes = []
    held = {"now_para_en", "now_plain_en", "post_edge_en"}
    def record(source, qid, a):
        q = qs[qid]
        d = when(q)
        t, u = old.translate(a, d).text, alt.translate(a, d).text
        b, x, y = [classify(s, q)["outcome"] for s in [a, t, u]]
        before, after, checked = (v == "CORRECT" for v in (b, x, y))
        if t != u:
            changes.append([source, qid, x, y])
        def count(c):
            c.update(n=1, before=int(before), after=int(after), checked=int(checked),
                     gained=int(after and not before), lost=int(before and not after),
                     changed_text=int(t != u), changed_correct=int(after != checked),
                     stale=int(b == "STALE_IPC"), recovered=int(b == "STALE_IPC" and after))
        if source.startswith("baseline/"):
            count(models[q["expect"] + "/" + q["lang"]])
            count(models["all"])
            ours = {n for _, _, act, ns in ct.find_citations(a, ct.OLD_PATTERNS) if act == "IPC" for n in ns}
            theirs = {m["num"] for m in parser_sd.extract_mentions(a) if m["label"] == "IPC"}
            for k in ("all", "script:" + script_of(a)):
                detection[k].update(tp=len(ours & theirs), fp=len(ours - theirs),
                                    fn=len(theirs - ours), answers=1)
        if q["template"] in held:
            count(paired[source])
    root = sd / "outputs/results"
    for file in sorted((root / "baseline").glob("*/gen.parquet")) + sorted((root / "repairs").glob("*/rag/gen.parquet")):
        source = str(file.parent.relative_to(root))
        gen = pd.read_parquet(file)
        assert gen.qid.is_unique
        for qid, a in zip(gen.qid, gen.answer):
            q = qs[qid]
            if q["split"] == "test" and q["expect"] in {"old", "new"}:
                record(source, qid, a or "")
    for mode in ("lexai", "norag"):
        for line in (BACKEND / f"evaluation/results_e3_statute_drift/{mode}_responses.jsonl").read_text().splitlines():
            row = json.loads(line)
            record("gpt-oss-120b/" + mode, row["query_id"], row["answer"])
    assert len(paired) == 19 and all(c["n"] == 855 for c in paired.values())
    assert models["all"]["n"] == 42750
    for c in detection.values():
        tp, fp, fn = [c[k] for k in ("tp", "fp", "fn")]
        c.update(precision=round(100*tp/(tp+fp), 1), recall=round(100*tp/(tp+fn), 1),
                 f1=round(200*tp/(2*tp+fp+fn), 1))
    save("replication.json", {"detection": detection, "published_15": models, "same_855": paired})
    with (OUT / "lookup_changes.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["source", "qid", "original_grade", "heading_grade"])
        w.writerows(changes)
    print(models, detection)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
