# E6 results: rewrite in place vs append a note vs drop

Run 26 Nov 2026, between 23:55 and 23:56 IST (commit times). Plan: `citation_translation_plan.md`, section E6 (`a3cf22d`), script `backend/scripts/e6_rewrite_vs_flag.py` (`7fe655b`), both committed before the run. No model calls. Full numbers: `results/e6/e6_report.json`.

**Gate passed:** Original and Rewrite reproduce the committed E1 (rule B), E2b and E2d results exactly. The Statute Drift and sanhita stored answers were re-downloaded (Zenodo 23333395; sanhita commit a1439e8) and reproduce E2b and E2d byte for byte.

## What the variants are

All four come from one translator pass, so they carry the same information:
- **Original:** the answer as given.
- **Rewrite (ours):** each old citation replaced in place ("BNS Section 103 (formerly Section 302 IPC)").
- **Append:** the original answer plus a closing note with exactly the same replacement texts (what sanhita suggests integrators do).
- **Drop:** sentences holding a stale citation deleted (as Dhara's verifier does with statements presenting a repealed section as current).

## Results (accuracy %, pooled)

Strict = the grader reads the first citation (Statute Drift's own rule; our rule B). Lenient = any correct citation counts (sanhita's own classifier; our rule A).

| Answer set | n | Reading | Original | **Rewrite** | Append | Drop |
|---|---|---|---|---|---|---|
| Statute Drift, 15 published models | 42,750 | strict | 5.78 | **14.16** | 5.77 | 5.78 |
| | | lenient | 5.83 | **14.29** | 14.30 | 5.82 |
| Statute Drift, gpt-oss-120b NoRAG | 855 | strict | 0.0 | **39.18** | 0.0 | 0.0 |
| | | lenient | 0.0 | **39.18** | 39.18 | 0.0 |
| sanhita, 6 published models | 2,640 | strict | 0.72 | **3.94** | 0.72 | 0.72 |
| | | lenient | 0.95 | **5.04** | 5.04 | 0.95 |
| sanhita, gpt-oss-120b NoRAG | 440 | strict | 3.64 | **29.55** | 4.77 | 3.64 |
| | | lenient | 5.23 | **39.77** | 39.77 | 5.23 |
| LexEval, NoRAG, statute (non-echo) | 163 | strict (B) | 37.4 | **58.3** | 42.9 | 22.1 |
| | | lenient (A) | 58.3 | **82.8** | 82.2 | 43.6 |
| LexEval, LexAI, statute (non-echo) | 163 | strict (B) | 41.1 | **54.6** | 41.7 | 33.1 |
| | | lenient (A) | 74.8 | **83.4** | 83.4 | 71.8 |
| LexEval, NoRAG, transition (non-echo) | 46 | strict (B) | 28.3 | **69.6** | 45.7 | 17.4 |
| LexEval, LexAI, transition (non-echo) | 46 | strict (B) | 56.5 | **78.3** | 58.7 | 43.5 |

Rewrite vs Append, strict reading (answers right only under Rewrite / only under Append, exact McNemar):
- Statute Drift published: 3,590 / 2 (p < 0.001); gpt-oss: 335 / 0 (p < 0.001).
- sanhita published: 85 / 0 (p < 0.001); gpt-oss: 109 / 0 (p < 0.001).
- LexEval statute rows: NoRAG 26 / 1, SimpleRAG 25 / 1, LexAI 23 / 2 (all p < 0.001).
- LexEval transition rows: NoRAG 11 / 0 (p = 0.001), SimpleRAG 15 / 0, LexAI 9 / 0 (p = 0.004).

Under the lenient reading Rewrite and Append tie everywhere (at most 2 discordant answers per set, all p ≥ 0.5).

Drop never helps and often hurts: it scores at or below Original on every set, and it left 13,292 of 42,750 Statute Drift published answers (and 765 of 855 gpt-oss answers) with nothing at all.

## Reading

- **As expected beforehand:** when a grader accepts the right section anywhere in the answer, appending the correction does as well as rewriting it, because the information is the same. When the grader reads the answer's first citation, as Statute Drift's authors chose to (independently of us) and as our rule B does, only the rewrite makes the answer's main claim the current law. Appending leaves the answer stating the repealed section first.
- **What this means for the claim:** the gain from rewriting over appending is in where the correct law appears, not in whether it appears. The paper should say exactly that, and argue why the first-citation reading matters: a reader, a downstream parser or a filing takes the answer's main citation, not a footnote; an answer that cites IPC 302 and then notes BNS 103 at the end contradicts itself.
- **Dropping stale statements** (verifier-style) protects against stating repealed law but loses the answer: it never adds the right section and deletes useful text.
- **Limit:** both readings are automatic. Whether a lawyer prefers the rewritten answer to the appended one is untested; the planned blind lawyer review covers that.
