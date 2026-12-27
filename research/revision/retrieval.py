"""Controlled heading retrieval on dated Statute Drift pairs. Optionally generate locally."""
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
import math
import re
from urllib.request import Request, urlopen
from pathlib import Path

from bs4 import BeautifulSoup
from sklearn.feature_extraction.text import TfidfVectorizer
from common import OUT, load_questions, ct, classify, save

MODEL = "gemma3:4b"
OPTIONS = {"temperature": 0, "seed": 1997, "num_predict": 40, "num_ctx": 2048}
TEMPLATES = ("pre_edge_en", "post_edge_en")
METHODS = ("BM25", "char")
CONFIGS = ("BNS", "both", "by_date")


def headings(path):
    """Index only the leading numbered heading of each first-column cell in each direction.
    Exclude subclause-only rows. Keep the first occurrence of each unique act and number.
    """
    soup = BeautifulSoup(path.read_bytes(), "html.parser", from_encoding="utf-8")
    corpus = {}
    for act, table in zip(("BNS", "IPC"), soup.find_all("table")[:2], strict=True):
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) != 2:
                continue
            s = " ".join(cells[0].get_text(" ").split())
            match = re.match(r"^(\d+(?:-?[A-Z]{1,2})?)\s*[.-]\s*(.+)", s)
            if match:
                title = re.split(r"\s+\d+[A-Z]*\s*(?:\.\s*[A-Z]|\()", match[2])[0]
                title = re.sub(r"\s*\(Change\)", "", title).strip()
                corpus.setdefault(act + ":" + match[1].replace("-", ""), title)
    return corpus


def words(s):
    return re.findall(r"[a-z]+", s.lower())


def scores(corpus, queries, method):
    if method == "char":
        v = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        docs = v.fit_transform(corpus)
        return (v.transform(queries) @ docs.T).toarray()
    docs = [Counter(words(d)) for d in corpus]
    length = [sum(d.values()) for d in docs]
    avg = sum(length) / len(length)
    df = Counter(w for doc in docs for w in doc)
    idf = {w: math.log(1 + (len(docs) - n + .5) / (n + .5)) for w, n in df.items()}
    def row(q):
        terms = sorted(set(words(q)) & idf.keys())
        return [sum(idf[t] * doc[t] * 2.5 / (doc[t] + 1.5 * (.25 + .75 * dl / avg))
                    for t in terms) for doc, dl in zip(docs, length)]
    return [row(q) for q in queries]


def prompt(q, hits, docs):
    context = "\n".join(k.replace(":", " Section ") + " - " + docs[k] for k in hits)
    return ("Answer the question using the following statute headings if relevant. "
            "Give just one act and section.\n" + context + "\n" + q["text"])


def generate(text):
    data = {"model": MODEL, "stream": False, "options": OPTIONS,
            "messages": [{"role": "user", "content": text}]}
    req = Request("http://127.0.0.1:14574/api/chat", json.dumps(data).encode(),
                  {"Content-Type": "application/json"})
    with urlopen(req, timeout=120) as response:
        reply = json.load(response)
    assert reply["done"] and reply["model"] == MODEL
    return reply["message"]["content"]


def run(sd, ncrb, live):
    table = ncrb / "SectionTableBNS.html"
    docs = headings(table)
    cases = {k: v for k, v in load_questions(sd).items()
             if v["split"] == "test" and v["template"] in TEMPLATES}
    assert len(cases) == 570
    ipcs = sorted(set(q["ipc"] for q in cases.values()))
    assert len(ipcs) == 285
    sample = sorted(ipcs, key=lambda s: hashlib.sha256(("1997/" + s).encode()).digest())[:40]
    queries = [re.search('"(.+?)"', q["text"])[1] for q in cases.values()]
    reader = ct.CitationTranslator()
    raw = OUT / "gemma.jsonl"
    cache = {r["prompt_sha256"]: r["answer"] for r in map(json.loads, raw.read_text().splitlines())} if raw.exists() else {}
    if not live and not cache:
        raise FileNotFoundError("Restore results/gemma.jsonl or run with --generate")
    rows, summary = [], {}
    for method in METHODS:
        ranks = {}
        for index in ("BNS", "IPC", "both"):
            keys = sorted(k for k in docs if index == "both" or k.startswith(index + ":"))
            matrix = scores([docs[k] for k in keys], queries, method)
            ranks[index] = [[keys[j] for j in sorted(range(len(keys)), key=lambda j: (-s[j], keys[j]))[:3]
                             if s[j] > 0] for s in matrix]
        for index in CONFIGS:
            for i, (qid, q) in enumerate(cases.items()):
                d = date.fromisoformat(q["date"])
                act = "IPC" if d < ct.COMMENCEMENT else "BNS"
                hits = ranks[act if index == "by_date" else index][i]
                gold = ({"IPC:" + n for n in q["ipc_family"]} if q["expect"] == "old"
                        else {"BNS:" + str(q["bns"])})
                group = f"{method}/{index}/{q['expect']}"
                counts = summary.setdefault(group, Counter())
                counts.update(n=1, hit1=int(bool(gold.intersection(hits[:1]))),
                              hit3=int(bool(gold.intersection(hits))))
                row = {"method": method, "index": index, "qid": qid, "top3": hits,
                       "hit3": bool(gold.intersection(hits))}
                if q["ipc"] in sample:
                    text = prompt(q, hits, docs)
                    key = hashlib.sha256(text.encode()).hexdigest()
                    if live and key not in cache:
                        cache[key] = generate(text)
                        with raw.open("a", encoding="utf8") as f:
                            f.write(json.dumps({"prompt_sha256": key, "answer": cache[key]}, ensure_ascii=False) + "\n")
                    if key in cache:
                        a = cache[key]
                        t = reader.translate(a, d).text
                        before, after = [classify(x, q)["outcome"] == "CORRECT" for x in (a, t)]
                        row.update(prompt_sha256=key, before=before, after=after)
                        counts.update(generated=1, before=int(before), after=int(after),
                                      gains=int(after and not before), losses=int(before and not after))
                rows.append(row)
            print(method, index, len(cache), flush=True)
    assert all(r["n"] == 285 for r in summary.values())
    if cache:
        assert all(r["generated"] == 40 for r in summary.values())
        assert set(cache) == {r["prompt_sha256"] for r in rows if "prompt_sha256" in r}
    save("retrieval.json", {"source_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
          "corpus": Counter(k.split(":")[0] for k in docs), "sample_ipc": sample,
          "model": MODEL if cache else None, "options": OPTIONS, "groups": summary})
    with (OUT / "retrieval_rows.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sd", type=Path)
    parser.add_argument("ncrb", type=Path)
    parser.add_argument("--generate", action="store_true", help="fill missing prompts with local Ollama")
    args = parser.parse_args()
    run(args.sd, args.ncrb, args.generate)
