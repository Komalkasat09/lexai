"""Build the old-to-new criminal code correspondence table the citation translator uses.

Reads NCRB's official IPC/CrPC/Evidence Act -> BNS/BNSS/BSA correspondence and
the list of real section numbers in each code, from the Dhara dataset
(https://huggingface.co/datasets/AravArun/dhara-indian-criminal-law, CC-BY-4.0),
and writes one small JSON file with its source, revision and licence.

    python scripts/build_correspondence_table.py --dhara <folder with mapping.parquet,
        provisions.parquet, REVISION> --out transition/ncrb_correspondence.json
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

OLD_TO_NEW_ACT = {"IPC": "BNS", "CRPC": "BNSS", "IEA": "BSA"}


def section_sort_key(number):
    """Sort '2', '10', '120A', '120B' in statute order."""
    digits = "".join(ch for ch in number if ch.isdigit())
    return (int(digits) if digits else 0, number)


def build(dhara_dir):
    """The correspondence and section lists as a JSON-serialisable dict.

    Args:
        dhara_dir: Folder holding Dhara's mapping.parquet, provisions.parquet and a
            REVISION file with the dataset revision they came from.

    Returns:
        {"source": ..., "mapping": {"IPC:302": {"relation": ..., "new": ["BNS:103"]}},
         "sections": {"BNS": ["1", "2", ...], ...}}

    Raises:
        FileNotFoundError: if a required file is missing.
    """
    mapping = pd.read_parquet(dhara_dir / "mapping.parquet")
    provisions = pd.read_parquet(dhara_dir / "provisions.parquet")
    revision = (dhara_dir / "REVISION").read_text(encoding="utf-8").strip()

    table = defaultdict(lambda: {"relation": None, "new": []})
    for row in mapping.itertuples(index=False):
        if not isinstance(row.old_id, str):
            continue  # a provision new in the 2023 codes, with no old counterpart
        entry = table[row.old_id]
        if entry["relation"] not in (None, row.relation):
            # One old section can map to several new ones with different labels
            # (e.g. split and partial); keep the most informative one.
            order = ["omitted", "split", "partial", "merged", "equivalent"]
            entry["relation"] = min(entry["relation"], row.relation, key=order.index)
        else:
            entry["relation"] = row.relation
        if isinstance(row.new_id, str) and row.new_id not in entry["new"]:
            entry["new"].append(row.new_id)

    sections = {}
    for act, group in provisions.groupby("act"):
        sections[act] = sorted({str(n) for n in group["number"]}, key=section_sort_key)

    return {
        "source": "Dhara (AravArun/dhara-indian-criminal-law), built from NCRB's official correspondence tables",
        "source_url": "https://huggingface.co/datasets/AravArun/dhara-indian-criminal-law",
        "revision": revision,
        "license": "CC-BY-4.0",
        "old_to_new_act": OLD_TO_NEW_ACT,
        "mapping": dict(sorted(table.items())),
        "sections": sections,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dhara", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    data = build(args.dhara)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    relations = defaultdict(int)
    for entry in data["mapping"].values():
        relations[entry["relation"]] += 1
    print(f"wrote {args.out}: {len(data['mapping'])} old sections, relations {dict(relations)}, "
          f"sections per act { {a: len(s) for a, s in data['sections'].items()} }")


if __name__ == "__main__":
    main()
