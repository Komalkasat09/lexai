# ICICC 2027 · Paper 1997 · Additional analyses

These post hoc studies accompany the manuscript in [research/paper/icicc](../paper/icicc/main.tex). They extend the [LexAI base revision](https://github.com/Komalkasat09/lexai/tree/ec3dfabca4baaec1d1f677bc1a5c6d9961d7e313). The original translator, table and benchmark runs remain unchanged. The alternative lookup is for sensitivity analysis. No results here establish that the system is safe for legal advice.

## Evidence guide

| Question | Evidence | Interpretation |
|---|---|---|
| Which correspondences can be traced to NCRB? | [Individual rows](results/mapping_audit.csv), [counts and source hashes](results/mapping_summary.json) | Printed target sets match 1,261 of 1,274 records. Eight differ and five are unlisted. The relation labels come from Dhara. |
| Do those decisions change scores? | [Alternative table](results/heading_lookup.json), [changed texts by ID](results/lookup_changes.csv), [paired counts](results/replication.json) | On the 15 baseline models, 127 texts change and 18 previously credited answers lose credit. Filter by source to keep the separate retrieval runs out of this total. |
| Does citation detection depend on script? | [Counts and metrics](results/replication.json) | The reference is the independent Statute Drift parser. TP, FP and FN count distinct IPC numbers per answer. English means no Devanagari, Hindi means Devanagari without a two-letter Latin run, mixed means both. |
| Does the date identify the right code? | [Scenarios](data/savings.csv), [outcomes and actual rewrites](results/dates.json) | The current reader supersedes the earlier date results in E8. It extracts 2,442 dates exactly, gets 36/38 development timeline tests right and selects the leading act in 8/12 constructed cases. Four pending matters fail. |
| Are penalties consistent? | [Branch-specific maxima](data/caps.csv), [answer excerpts](results/penalties.csv), [counts](results/penalties.json) | The purposive check finds 27 discrepancies in 64 claims across 49 answers. All 26 answers with a mismatch passed citation grading. |
| How much does the index matter? | [Configuration summary](results/retrieval.json), [retrieved IDs and grades](results/retrieval_rows.jsonl), [model replies](results/gemma.jsonl) | Two rankers, three index choices and 285 dated pairs. Only 40 pairs per configuration go through generation. Repeated prompts use the same reply. |

## Sources and scope

The [NCRB source tables](https://www.ncrb.mha.gov.in/uploads/SankalanPortal/Index.html) and [BNS clauses](https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNS.html) were checked on 27 December 2026. Each ledger locator gives the HTML table and one-based row including headers. T1 and T2 refer to the two printed directions. We retain multiple old headings within one cell, the explicit explanations of IEA 90 and 90A, and section-level targets even when a subclause was deleted. We ignore numbers inside titles and repeated new headings in the reverse CrPC table. A blank next to repealed IEA 2 counts as no successor. We do not infer a target from the preceding row. The alternative lookup withholds five unlisted rows entirely. Its relation names describe graph cardinality only. Original labels remain in the ledger.

The source mapping is Arav Arun's [Dhara dataset](https://huggingface.co/datasets/AravArun/dhara-indian-criminal-law), revision b72c54f2d24981777fd15b97c371e90d98a8139f, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The alternative lookup changes the printed target sets and relation labels as described above.

Sahay, Dwivedi, Sharma and Gupta's [Statute Drift v1.0.0](https://doi.org/10.5281/zenodo.23333395) supplies benchmark questions, labels, and stored baseline and BM25 answers under CC BY 4.0. The original parser attribution is in the backend. Regrading uses each supplied date, including a missing date if the benchmark did not provide one. The counts labelled same_855 cover now_para_en, now_plain_en and post_edge_en. They are a subset of the baseline data, not additional independent observations. The gpt-oss-120b conditions read existing LexAI and NoRAG files.

For the savings cases consult [BNS 358](https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNS.html), [BNSS 531](https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNSS.html), [BSA 170](https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBSA.html) and the [commencement exceptions](https://www.mha.gov.in/MHA1/Par2017/pdfs/par2024-pdfs/LS10122024/2401.pdf). These are developer tests with stipulated facts. They do not resolve disputed procedural histories.

The penalty screen covers 42 selected IPC provisions, 126 of the 855 English LexAI answers. Selection was exploratory after inspecting outputs. We identify a single matching rewritten reference in a segment delimited by a line break or sentence punctuation and whitespace, then read explicit maxima following it. We exclude selected historical and medical phrases and normalize monetary amounts and durations. The same value and unit count once per answer. An empty reference field means the field was outside this check. The script verifies each reference value occurs in the specified statutory clause. The 49 retained answers concern 33 distinct IPC provisions. A numerical match cannot establish that any elements, exceptions or sentence alternatives were stated correctly. The discrepancies describe the revised text without attributing causation. Excerpts are model outputs with normalized whitespace, not verified legal advice.

For the index comparison, we take the first numbered title from each eligible first-column cell in each direction of the BNS table. This yields a heading collection, not a full-text statute corpus. The query is the quoted description only. BM25 uses k1 1.5 and b 0.75. The other ranker uses cosine similarity over TF–IDF character sequences of length 3–5 within word boundaries. Scores tie-break by act and number as strings. The date filter uses benchmark dates. A hit requires the act and section, including the old offence family when appropriate. Generation uses the full prompt, English pre_edge_en and post_edge_en, and up to three retrieved headings. The 40 IPC identifiers with the lowest SHA-256 values for the prefix 1997/ followed by the identifier form the paired sample. The 480 condition observations share 310 unique prompts. They must not be treated as independent answers. Gemma 3 4B ran through Ollama 0.34.3 with Q4_K_M weights, temperature 0, seed 1997, context 2048 and maximum 40 generated tokens. The model layer digest was aeda25e63ebd698fab8638ffb778e68bed908b960d39d0becc650fa981609d25. The cache permits offline regrading. Fresh generation can vary with runtime and hardware.

## Replication

Run from research/revision using Python 3.12. The supplementary archive includes the backend files used to regrade. For a full checkout use the base revision with the revision patch applied. The two independent review sheets and key are intentionally outside the public replication archive.

~~~sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q test_revision.py -k 'not review_packet'
python workbook.py Evidence.xlsx
~~~

For a complete replay, download the two Zenodo archives from the linked record. The publisher's MD5 values are 8fa69808bea972f46992532d2f9a5100 for statute_drift_benchmark.zip and 887bc4bd9d09923175d6a1fd39130757 for statute_drift_model_outputs.zip. The source hashes for the NCRB pages are in the reports. Compare with the saved report before rerunning on changed pages. Use an expendable copy because the following commands regenerate reports.

~~~sh
mkdir -p inputs/sd/unz inputs/sd/outputs inputs/ncrb
unzip statute_drift_benchmark.zip -d inputs/sd/unz
unzip statute_drift_model_outputs.zip -d inputs/sd/outputs
for name in SectionTableBNS SectionTableBNSS SectionTableBSA ChaptersBNS
do
  curl -fsSL "https://www.ncrb.mha.gov.in/uploads/SankalanPortal/$name.html" -o "inputs/ncrb/$name.html"
done
python audit.py inputs/ncrb
python replicate.py inputs/sd
python penalties.py inputs/sd inputs/ncrb
python retrieval.py inputs/sd inputs/ncrb
~~~

The last command replays saved responses. For a fresh Gemma run in a separate copy, move results/gemma.jsonl out of that copy, start Ollama on 127.0.0.1 port 14574 with gemma3:4b installed and add --generate. No external chat service or API key is required.

## Independent review remains outstanding

Use only the full repository for this step. The original E7 sample and randomized A/B/C order remain unchanged. The new workbook separates answer reading from ratings and preserves all three questions per version. The key already exists in the public upstream repository. Share only one blank workbook with each independent advocate. Ask reviewers to avoid the key and study results. Document qualifications, conflicts, independent completion and any prior exposure. A, B and C can still reveal editing style. Keep returned sheets and notes private.

~~~sh
python review.py /path/to/new-private-folder
python review.py /private/path/agreement.json --returns /private/path/first.xlsx /private/path/second.xlsx
python -m pytest -q test_revision.py ../../backend/tests/test_e7_analyse.py
~~~

Each advocate rates 60 items with three versions per item. Use raw agreement and unweighted Cohen's kappa per question by version and overall. Keep Not applicable as a category. A null kappa indicates chance agreement of one. Report the two ratings before adjudication, identify introduced-error flags and reconcile disagreements separately. The scorer verifies completeness and distinct reviewer names. It cannot establish identity or independence. No human ratings are included.
