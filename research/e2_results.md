# E2, E2b and E2c results: external benchmarks, no model calls

Run 26 Nov 2026, 10:20 to 10:45. Each experiment was added to the plan and its script committed before it ran.

## E2: echo rate on external benchmarks

| Benchmark | Questions | Gold answer already in the question |
|---|---|---|
| sanhita (740: 300 convert, 300 current, 80 scenario, 60 temporal) | 740 | 2 (both convert) |
| Statute Drift (12 templates x 407 offences) | 4,884 | 0 |

Both were designed so the question names the offence, not the answer section. The echo problem (147 of 378 scored LexEval-India questions) is specific to our benchmark, so echo-aware scoring is a correction to LexEval-India, not a general finding.

## E2b: translation on the stored answers of Statute Drift's 15 models

Graded with Statute Drift's own parser, copied verbatim (`backend/evaluation/external/statute_drift_parser.py`). **Gate:** on untranslated answers it reproduces their published grades for 100% of answers of every model.

### Pooled test split (285 held-out offences, 15 models; v2 translator)

| Group | Before | After | Gained / lost |
|---|---|---|---|
| Current law, English | 1.1 | 17.7 | 3,541 / 2 |
| Current law, Hindi | 0.2 | 0.8 | 49 / 0 |
| Mapping, English | 0.1 | 5.1 | 212 / 0 |
| Mapping, Hindi | 0.1 | 0.1 | 0 / 0 |
| Pre-July-2024, English | 20.2 | 20.2 | 0 / 3 |
| Pre-July-2024, Hindi | 11.5 | 11.5 | 0 / 0 |

**Ceiling:** 19.8% of English current-law answers cite the right IPC section, which is the most translation can fix; it reaches 17.7%. Hindi answers in Devanagari are not translated (Latin-only patterns).

### Per model (current law, English, test split)

| Model | Before | After | Gained / lost | p |
|---|---|---|---|---|
| phi-4 | 0.0 | 38.5 | 549/0 | <1e-100 |
| qwen2.5-14b | 0.0 | 28.7 | 409/0 | <1e-100 |
| sarvam-m | 0.1 | 28.1 | 401/2 | <1e-100 |
| qwen3-14b | 0.0 | 26.5 | 377/0 | <1e-100 |
| olmo2-7b | 0.0 | 21.2 | 302/0 | 2.5e-91 |
| qwen2.5-7b | 0.0 | 20.4 | 291/0 | 5e-88 |
| qwen2-7b | 0.1 | 20.3 | 288/0 | 4e-87 |
| mistral-7b | 0.0 | 18.0 | 256/0 | 1.7e-77 |
| granite-3.3-8b | 0.0 | 16.4 | 233/0 | 1.4e-70 |
| legal-qwen2.5-3b | 15.7 | 15.7 | 0/0 | 1 |
| phi-3.5-mini | 0.0 | 14.9 | 212/0 | 3e-64 |
| qwen2.5-3b | 0.1 | 7.6 | 107/0 | 1.2e-32 |
| qwen3-8b | 0.0 | 4.7 | 67/0 | 1.4e-20 |
| qwen2.5-1.5b | 0.0 | 3.2 | 45/0 | 5.7e-14 |
| maitreyi-1.5b | 0.6 | 0.8 | 4/0 | 0.12 |

legal-qwen2.5-3b already answers with BNS numbers, so there is nothing to translate.

### Translator bug found and fixed (v1 to v2)

Hyphenated suffixes ("Section 120-B") were read as section 120 and mistranslated (commit `65e778d`). v1 results are kept in `results/e2b_v1/`. The fix changes no E1 result. In E2b it removes 7 spurious gains and 10 losses on pre-July-2024 questions.

**The 3 remaining losses:** on dated pre-2024 questions, the note "now BNS Section N" placed next to an IPC citation that is not labelled "Indian Penal Code" makes Statute Drift's proximity rule read the citation as BNS. This is reported, not tuned away.

## E2c: translation on top of Statute Drift's repairs

Their Table 2 metric (bns_en_heldout: now_para_en, now_plain_en, post_edge_en, test split, n=855 per run). **Gate:** recomputed untranslated accuracy matches their published table within 0.5 points for all 14 runs. The first version of the script used the wrong templates; the gate caught it before any translated result was read.

| Repair | Qwen2.5-7B before -> after (gained/lost) | Mistral-7B before -> after (gained/lost) |
|---|---|---|
| Date line | 0.0 -> 20.2 (173/0) | 0.0 -> 18.4 (157/0) |
| Law notice | 0.1 -> 0.2 (1/0) | 0.0 -> 23.2 (198/0) |
| Era steering | 0.0 -> 20.5 (175/0) | 0.0 -> 12.9 (110/0) |
| BM25 RAG | 77.4 -> **92.6** (130/0) | 71.9 -> **75.4** (30/0) |
| LoRA naive | 54.6 -> 54.6 | 86.7 -> 86.7 |
| LoRA temporal | 79.8 -> 79.8 | 96.7 -> 96.7 |
| LoRA transfer | 15.3 -> 15.3 | 16.1 -> 16.1 |

Pre-July-2024 accuracy (their pre_change): no change for any run except Qwen2.5-7B date line (12.6 to 12.3, 2 lost) and steering (10.9 to 10.7, 1 lost).

## Reading

1. **Retrieval plus translation is additive, and needs no training.** On Qwen2.5-7B, BM25 RAG plus translation (92.6%) beats every repair Statute Drift published, including temporal LoRA (79.8%). On Mistral-7B, temporal LoRA (96.7%) remains best, but translation still adds 3.5 points to RAG.
2. **Translation alone is limited by what the model knows.** On these 1.5B to 14B models it reaches 0 to 38%, bounded by how often the model knows the right IPC section. With gpt-oss-120b on LexEval-India (E1), where the model knows the IPC well, translation alone beats retrieval.
3. **LoRA runs are unaffected:** they already answer in BNS numbering.
4. **Hindi is a gap:** the translator reads Latin-script citations only.

## E2d: translation on sanhita's six published models

Graded with sanhita's own classifier and citation parser, copied verbatim (`backend/evaluation/external/sanhita_score.py`, `sanhita_cite.py`). **Gate:** on untranslated answers they reproduce sanhita's published `llm_report.json` exactly, for every model and task. The year stated in a temporal question is passed to the translator as the offence date.

### Pooled over six models

| Task | n | Before | After | Gained / lost |
|---|---|---|---|---|
| convert | 1800 | 1.89 | 4.56 | 48/0 |
| current | 1800 | 0.06 | 1.67 | 29/0 |
| scenario | 480 | 0.0 | 12.71 | 61/0 |
| temporal_2022 | 180 | 13.33 | 13.33 | 0/0 |
| temporal_2025 | 180 | 0.0 | 10.0 | 18/0 |

### Per model (scenario, temporal 2025)

| Model | Scenario before -> after | Temporal 2025 before -> after |
|---|---|---|
| gemma-3-1b-it | 0.0 -> 1.25 | 0.0 -> 0.0 |
| llama-3.2-3b-instruct | 0.0 -> 17.5 | 0.0 -> 16.67 |
| phi-4-mini-instruct | 0.0 -> 12.5 | 0.0 -> 10.0 |
| qwen3-1.7b | 0.0 -> 2.5 | 0.0 -> 0.0 |
| qwen3-1.7b+lora-adapters-qwen3-1.7b | 0.0 -> 0.0 | 0.0 -> 0.0 |
| qwen3-8b | 0.0 -> 42.5 | 0.0 -> 33.33 |

**Reading:**
- **No losses anywhere.** The date rule behaves as intended: 2022 offences keep the IPC answer (unchanged), and 2025 offences are translated.
- **Small gains in absolute terms.** These 1B to 8B models rarely cite even the right old section, which bounds what translation can fix.

## E3: gpt-oss-120b on the external benchmarks (partial: NoRAG only)

Recorded 26 Nov 2026, 16:40 IST. LexAI is still answering (85 of 855 Statute Drift questions; sanhita not started). The final grading by `run_e3_chain.sh` replaces these numbers with all four systems.

### Statute Drift (test split, English, n=855; their parser)

| Template | NoRAG | NoRAG+T | n |
|---|---|---|---|
| now_para_en | 0.0 | 37.9 | 285 |
| now_plain_en | 0.0 | 40.0 | 285 |
| post_edge_en | 0.0 | 39.6 | 285 |
| **All** | **0.0** | **39.2** | 855 |

McNemar: 335 questions gained, 0 lost (p < 0.001). Translation puts gpt-oss-120b just above the best of the 15 Statute Drift models in E2b (phi-4, 38.5).

Why 520 translated answers are still not CORRECT (outcomes: 517 WRONG, 3 COLLISION, 335 CORRECT; reasons classified for the 517 WRONG):
- 419 cite the wrong IPC section for the offence, so the translation is faithful to a wrong source.
- 94 cite no section at all.
- 4 cite a section in the right IPC family and are still graded wrong (translator or grader edge cases).

So translation is the limiting step in under 1% of answers; the model's recall of the old section is the limit. This is what retrieval should fix, and the LexAI arm tests that.

### sanhita (n=440; their classifier)

| Task | NoRAG | NoRAG+T | n | gained / lost |
|---|---|---|---|---|
| current | 0.0 | 24.33 | 300 | 73 / 0 |
| scenario | 0.0 | 73.75 | 80 | 59 / 0 |
| temporal 2022 (IPC expected) | 76.67 | 76.67 | 30 | 0 / 0 |
| temporal 2025 (BNS expected) | 0.0 | 66.67 | 30 | 20 / 0 |
| **All** | **5.23** | **39.77** | 440 | 152 / 0 |

The date rule holds: the 2022 offences keep their IPC answer and lose nothing.
