# All offline results with the final translator (v3)

The translator changed during E2e (Hindi, literal template placeholders, bracketed glosses; frozen in `1ecb328`). So that the paper reports every offline result from one translator, E1, E2c, E4a and E6 were re-run with v3 on 27 Nov 2026; E2b and E2d were run with v3 in E2e. E3 grading and E5's built-in translation use v3 too. Earlier-version results stay in `results/` (`*_v2`, `e2b_v1`, `e6`) for the record.

Every v3 run passed its gate: copied graders reproduce the published grades (E2b, E2d), untranslated accuracy matches Statute Drift's published repair table within 0.5 points (E2c), and E6's Original/Rewrite reproduce E1, E2b and E2d with v3.

## What v3 changed relative to v2

| Result | v2 | v3 |
|---|---|---|
| E1, statute non-echo, rule B: NoRAG+T | 58.3 | 58.9 (one more gained) |
| E1, statute non-echo, rule B: LexAI+T | 54.6 | 55.2 (one more gained) |
| E1, all other cells | | unchanged |
| E2b, current law, English (15 models) | 17.66 | 20.15 |
| E2b, current law, Hindi | 0.76 | 10.21 |
| E2c, Mistral-7B, BM25 RAG + translation | 75.4 | **88.5** (142 gained, 0 lost) |
| E2c, Mistral-7B, date line / steering + translation | 18.4 / 12.9 | 31.0 / 28.2 |
| E2c, Qwen2.5-7B (all runs) | | unchanged (RAG + T 92.6) |
| E2d, sanhita temporal 2025 | 10.0 | 13.33 |
| E4a router, statute non-echo, rule B | 54.6 | 55.2 (all other cells unchanged) |

Mistral-7B often answers in the literal form "<Indian Penal Code>, Section <N>", which v2 did not read.

## E6 with v3 (rewrite vs append vs drop)

Same conclusion as with v2: rewrite beats append whenever the grader reads the first citation; they tie when any citation counts; drop never helps.

Rewrite vs append, first-citation reading (right only under rewrite / only under append):
- Statute Drift, 15 models: 4,925 / 3; gpt-oss NoRAG: 335 / 0.
- sanhita, 6 models: 91 / 0; gpt-oss NoRAG: 112 / 0.
- LexEval statute rows (rule B): NoRAG 27 / 1, SimpleRAG 25 / 1, LexAI 24 / 2; transition rows: 11 / 0, 15 / 0, 9 / 0.

Any-citation reading: ties everywhere except Statute Drift's 15 models, where **append wins 18 to 2** (p = 0.0004). 13 of the 18 come from legal-qwen2.5-3b. That model often writes the correct BNS number but labels it "Indian Penal Code" ("Indian Penal Code, Section 158" for what is BNS 158). The translator takes the label at face value and rewrites it as IPC 158's successor (BNS 189). The appended version gets credit only because Statute Drift's proximity rule labels the "Section 158" inside our note as BNS. Neither version is right in substance. **Limitation for the paper:** a table-based rewrite trusts the act label; a model that writes new-code numbers under the old code's name is mistranslated.

Accuracy (v3, %), first-citation / any-citation reading:

| Set | Original | Rewrite | Append | Drop |
|---|---|---|---|---|
| Statute Drift, 15 models (n=42,750) | 5.78 / 5.83 | **17.29** / 17.39 | 5.77 / 17.43 | 5.78 / 5.83 |
| Statute Drift, gpt-oss NoRAG (n=855) | 0.0 / 0.0 | **39.18** / 39.18 | 0.0 / 39.18 | 0.0 / 0.0 |
| sanhita, 6 models (n=2,640) | 0.72 / 0.95 | **4.17** / 5.27 | 0.72 / 5.27 | 0.72 / 0.95 |
| sanhita, gpt-oss NoRAG (n=440) | 3.64 / 5.23 | **30.23** / 40.91 | 4.77 / 40.91 | 3.64 / 5.23 |
| LexEval NoRAG, statute non-echo (n=163; B / A) | 37.4 / 58.3 | **58.9** / 82.8 | 42.9 / 82.2 | 20.9 / 42.9 |
| LexEval LexAI, statute non-echo (n=163; B / A) | 41.1 / 74.8 | **55.2** / 83.4 | 41.7 / 83.4 | 33.1 / 71.8 |

## E3 (gpt-oss-120b, graded with v3)

Full tables and reading in `e2_results.md`, section E3.

| Benchmark | NoRAG | NoRAG+T | LexAI | LexAI+T | LexAI+T vs LexAI |
|---|---|---|---|---|---|
| Statute Drift, English current law (n=855) | 0.0 | 39.2 | 28.5 | **86.6** | 496 / 0 |
| sanhita, all tasks (n=440) | 5.2 | 40.9 | 36.4 | **76.6** | 177 / 0 |

NoRAG+T vs LexAI: 233 / 142 on Statute Drift (p < 0.001); 111 / 91 on sanhita (p = 0.18). On sanhita's 2022 offences (IPC expected) LexAI scores 26.7 against 76.7 for NoRAG: retrieval over the new codes pulls the answer to BNS.

## E5 (LexAI v3, built-in v3 translation)

Full tables in `e5_results.md`. n=86 transition and punishment questions, rule B non-echo: v3 66.3 vs same-day Control 45.3 (26 / 8, p = 0.003); v3 vs Control+T 8 / 9; Table only vs Control 14 / 14; run noise (Control vs Stored) 8 / 8.
