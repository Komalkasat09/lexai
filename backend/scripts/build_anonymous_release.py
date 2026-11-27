"""Build the anonymous code-and-data release that goes with the paper under double-blind review.

Copies the citation translator, the correspondence table, the copied benchmark graders, the
offline experiment scripts and our stored model answers into a new folder, renames our pipeline
to the name the paper uses, strips local paths, and refuses to finish if anything identifying is left.

    python scripts/build_anonymous_release.py --out <new empty folder>
"""
import argparse
import ast
import shutil
import sys
from pathlib import Path
from typing import Iterable, List

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent

CODE_FILES = [
    "llm/citation_translator.py",
    "transition/ncrb_correspondence.json",
    "evaluation/answer_key.py",
    "evaluation/citation_validity.py",
    "evaluation/metrics_engine.py",
    "evaluation/external/__init__.py",
    "evaluation/external/sanhita_cite.py",
    "evaluation/external/sanhita_score.py",
    "evaluation/external/statute_drift_parser.py",
    "scripts/e1_translation_offline.py",
    "scripts/e2b_statute_drift_translation.py",
    "scripts/e2c_repairs_plus_translation.py",
    "scripts/e3_grade.py",
    "scripts/e5_compare.py",
    "scripts/e6_rewrite_vs_flag.py",
    "scripts/e7_analyse.py",
    "scripts/build_lawyer_review.py",
    "scripts/sensitivity_report.py",
    "scripts/score_rerun.py",
    "scripts/score_pk_with_draft_key.py",
    "scripts/recompute_pk_from_pipeline.py",
    "tests/test_citation_translator.py",
    "tests/test_e7_analyse.py",
    "evaluation/ground_truth_lexeval_key_393.xlsx",
]
ANSWER_DIRS = ["results_rerun_full", "results_e3_statute_drift", "results_e3_sanhita",
               "results_e5_v3", "results_e5_control", "results_e5_table"]
# Our committed reports, shipped so a reviewer can diff a re-run against them.
EXPECTED = {
    "e1_translation_report.json": "research/results/e1_translation_report_v3.json",
    "e2b_report.json": "research/results/e2b_v4/e2b_report.json",
    "e2c_report.json": "research/results/e2c_v3/e2c_report.json",
    "e2d_report.json": "research/results/e2d_v3/e2d_report.json",
    "e3_statute_drift_report.json": "research/results/e3_statute_drift_report.json",
    "e3_sanhita_report.json": "research/results/e3_sanhita_report.json",
    "e5_report.json": "research/results/e5_report.json",
    "e6_report.json": "research/results/e6_v4/e6_report.json",
}
EMPTY_PACKAGES = ["llm/__init__.py", "evaluation/__init__.py", "retrieval/__init__.py"]
MAPS = ("IPC_BNS_MAP", "CRPC_BNSS_MAP")
RENAMES = [("LexAI", "HybridRAG"), ("LEXAI", "HYBRIDRAG"), ("lexai", "hybridrag")]
TEXT_SUFFIXES = {".py", ".json", ".jsonl", ".csv", ".md", ".txt"}
REQUIREMENTS = "numpy==2.4.2\npandas==3.0.1\npyarrow==23.0.1\nscipy==1.17.0\nopenpyxl==3.1.5\npytest==9.0.2\n"


class ReleaseError(RuntimeError):
    """The release could not be built cleanly (target not empty, or identifying text left)."""


def extract_maps(retriever: Path) -> str:
    """Copy the two hand-written section maps out of the retriever, word for word.

    @param retriever: path to the pipeline's smart_retriever.py.
    @returns: the source of a module holding only those two assignments.
    @throws ReleaseError: if either map is not found.
    """
    source = retriever.read_text(encoding="utf-8")
    found = [ast.get_source_segment(source, node) for node in ast.parse(source).body
             if isinstance(node, ast.Assign) and any(getattr(t, "id", "") in MAPS for t in node.targets)]
    if len(found) != len(MAPS):
        raise ReleaseError(f"expected {len(MAPS)} maps in {retriever}, found {len(found)}")
    header = ('"""The two hand-written section maps from the pipeline\'s retriever, copied word for word.\n\n'
              "The full retriever needs the vector database; the scorer only reads these maps (to label\n"
              'transition questions as in or out of the old map), so the release ships just them.\n"""\n\n')
    return header + "\n\n".join(found) + "\n"


def anonymise(text: str, local_prefixes: Iterable[str]) -> str:
    """Rename the pipeline and drop local folder prefixes from one text file's contents.

    @param text: the file's contents.
    @param local_prefixes: absolute folder prefixes to remove (with trailing slash).
    @returns: the rewritten contents.
    """
    for prefix in local_prefixes:
        text = text.replace(prefix, "")
    for old, new in RENAMES:
        text = text.replace(old, new)
    return text


def leftovers(root: Path, forbidden: List[str]) -> List[str]:
    """List files under root whose text still contains a forbidden string (case-insensitive).

    @param root: the built release folder.
    @param forbidden: strings that must not appear anywhere.
    @returns: "path: string" for each hit.
    """
    hits = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8").lower()
            hits += [f"{path.relative_to(root)}: {word}" for word in forbidden if word.lower() in text]
        if any(word.lower() in str(path.relative_to(root)).lower() for word in forbidden):
            hits.append(f"{path.relative_to(root)}: (in file name)")
    return hits


def build(out: Path) -> List[Path]:
    """Build the release into `out`.

    @param out: a folder that does not exist yet or is empty.
    @returns: the files written.
    @throws ReleaseError: if `out` holds files, or identifying text survives anonymisation.
    """
    if out.exists() and any(out.iterdir()):
        raise ReleaseError(f"{out} is not empty; give a new folder")
    dest = out / "backend"
    sources = [(BACKEND / f, dest / f) for f in CODE_FILES]
    for name in ANSWER_DIRS:
        folder = BACKEND / "evaluation" / name
        sources += [(p, dest / "evaluation" / name / p.name) for p in sorted(folder.glob("*.jsonl"))]
        sources.append((folder / "run_config.json", dest / "evaluation" / name / "run_config.json"))

    sources += [(REPO / src, out / "expected" / name) for name, src in EXPECTED.items()]

    prefixes = [str(REPO) + "/", str(BACKEND) + "/", str(Path.home()) + "/"]
    written = []
    for src, target in sources:
        target = target.with_name(anonymise(target.name, []))
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in TEXT_SUFFIXES:
            target.write_text(anonymise(src.read_text(encoding="utf-8"), prefixes), encoding="utf-8")
        else:
            shutil.copyfile(src, target)
        written.append(target)
    for name in EMPTY_PACKAGES:
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        (dest / name).write_text("", encoding="utf-8")
    maps = dest / "retrieval" / "smart_retriever.py"
    maps.write_text(anonymise(extract_maps(BACKEND / "retrieval" / "smart_retriever.py"), prefixes), encoding="utf-8")
    (out / "requirements.txt").write_text(REQUIREMENTS, encoding="utf-8")
    shutil.copyfile(BACKEND / "scripts" / "release_readme.md", out / "README.md")
    written += [maps, out / "requirements.txt", out / "README.md"]

    hits = leftovers(out, ["lexai", Path.home().name, str(Path.home()), "/Users/"])
    if hits:
        raise ReleaseError("identifying text left:\n" + "\n".join(hits[:20]))
    return written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True, help="a new, empty folder")
    args = ap.parse_args()
    try:
        files = build(args.out)
    except ReleaseError as err:
        sys.exit(f"release not built: {err}")
    size = sum(f.stat().st_size for f in files) / 1e6
    print(f"wrote {len(files)} files ({size:.1f} MB) to {args.out}")


if __name__ == "__main__":
    main()
