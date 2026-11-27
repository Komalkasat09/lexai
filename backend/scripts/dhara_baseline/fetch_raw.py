"""Downloads the public source files Dhara's build steps expect to find in data/raw.

The repo has no downloader for the statutes, the mapping tables or the court metadata; this fills
that gap. Judgment PDFs are limited to the 9,686 listed in the published Hugging Face dataset, so
the rebuilt corpus matches the author's instead of whatever the court bucket holds today.

Run from the repo root inside Dhara's environment:
    uv run python _arbiter_baseline/fetch_raw.py sources     # statutes, tables, metadata (~60 MB)
    uv run python _arbiter_baseline/fetch_raw.py pdfs        # judgment PDFs (~4.4 GB, resumable)
"""

import asyncio
import re
import sys
from pathlib import Path

import duckdb
import httpx

from dhara.config import INDIA_CODE_PDF, sc_pdf_url, settings
from dhara.judgments import download, sc_criminal

NCRB = "https://www.ncrb.mha.gov.in/uploads/SankalanPortal/"
NCRB_FILES = [f"{kind}{act}.html" for kind in ("Chapters", "Index", "SectionTable") for act in ("BNS", "BNSS", "BSA")]
NCRB_FILES.append("ScheduleBNSS.html")
BUCKET = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/"
HF_DATASET_SHA = "b72c54f2d24981777fd15b97c371e90d98a8139f"
HF_JUDGMENTS = (
    f"https://huggingface.co/datasets/AravArun/dhara-indian-criminal-law/resolve/{HF_DATASET_SHA}/judgments.parquet"
)
HEADERS = {"User-Agent": "dhara-baseline-reproduction"}


def fetch(url: str, dest: Path) -> None:
    """Download one file unless it is already on disk.

    @param url: where to download from.
    @param dest: where to save it.
    @returns: None.
    @throws httpx.HTTPStatusError: when the server answers with an error status.
    """
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120, follow_redirects=True, headers=HEADERS) as client:
        response = client.get(url)
        response.raise_for_status()
        dest.write_bytes(response.content)
    print(f"saved {dest} ({dest.stat().st_size:,} bytes)")


def metadata_keys() -> list[str]:
    """List the per-year metadata parquet files in the public court bucket.

    @returns: bucket keys such as metadata/parquet/year=2020/metadata.parquet.
    @throws httpx.HTTPStatusError: when the bucket listing fails.
    """
    response = httpx.get(BUCKET, params={"list-type": "2", "prefix": "metadata/parquet/"}, timeout=60)
    response.raise_for_status()
    return re.findall(r"<Key>(metadata/parquet/year=\d{4}/metadata\.parquet)</Key>", response.text)


def sources() -> None:
    """Fetch the NCRB statute pages and tables, the India Code PDFs and the court metadata.

    @returns: None.
    @throws httpx.HTTPStatusError: when any download fails.
    """
    raw = settings.raw_dir
    for name in NCRB_FILES:
        fetch(NCRB + name, raw / "ncrb_sankalan" / name)
    for code, url in INDIA_CODE_PDF.items():
        fetch(url, raw / "indiacode" / f"{code}.pdf")
    for key in metadata_keys():
        year = re.search(r"year=(\d{4})", key).group(1)  # type: ignore[union-attr]
        # judgments.sc_criminal globs metadata/*.parquet, so the year folders are flattened
        fetch(BUCKET + key, raw / "aws_sc" / "metadata" / f"{year}.parquet")


def pdfs() -> None:
    """Fetch only the judgment PDFs named in the published dataset's judgments table.

    @returns: None.
    @throws httpx.HTTPStatusError: when the published judgments table cannot be downloaded.
    """
    pinned_file = settings.raw_dir / "hf" / "judgments.parquet"
    fetch(HF_JUDGMENTS, pinned_file)
    pinned = {row[0] for row in duckdb.sql(f"SELECT source_file FROM '{pinned_file}'").fetchall()}
    out = settings.raw_dir / "aws_sc" / "pdf"
    out.mkdir(parents=True, exist_ok=True)
    rows = sc_criminal()
    items = [(sc_pdf_url(year, path), out / f"{path}_EN.pdf") for _, year, path, *_ in rows if f"{path}_EN.pdf" in pinned]
    print(f"selected by the repo's filter: {len(rows)}; in the published set: {len(items)} of {len(pinned)}")
    ok, missing = asyncio.run(download(items))
    print(f"downloaded or already present: {ok}; missing: {missing}")


if __name__ == "__main__":
    {"sources": sources, "pdfs": pdfs}[sys.argv[1]]()
