# E9 results: Dhara as a second retrieval baseline (28 Nov 2026)

Plan: `research/citation_translation_plan.md`, section E9 (committed before any Dhara call; gate result and
deviations recorded there before grading). Report: `research/results/e9/e9_report.json`.
Script: `backend/scripts/e9_dhara_grade.py`. Run scripts: `backend/scripts/dhara_baseline/`.

## Setup as run

- Dhara at commit c99ba43, rebuilt from public sources; counts matched the published ones exactly
  (2,353 provisions, 1,310 mapping rows, 9,686 judgments; 242,580 index units). Index build took ~8 h on the laptop.
- Model `openai/gpt-oss-120b` on Groq, temperature 0, output cap 4,096, 28 keys (about 14 organisations) rotated.
- Statute Drift test split, template `now_plain_en`, n = 285, `as_of` 2026-10-03, scope gate on.
- Four rounds (`--retry-failed`): 256, 279, 280, 281 of 285 answered. The 4 left (438, 472, 473, 491) were refused
  by Groq as too large for the free tier's 8,000-token per-request limit; counted wrong as planned.
- Output-budget cuts (deviation 2) never shortened a completed answer: answer calls used median 680 and at most 1,958
  output tokens; a truncated answer comes back cut off and is retried or recorded as failed, never graded.

## Accuracy (n = 285, Statute Drift parser)

| System | Accuracy | 95% CI |
|---|---|---|
| NoRAG | 0.0 | |
| NoRAG+T | 40.0 | |
| HybridRAG | 9.5 | 6.6–13.4 |
| HybridRAG+T | 88.8 | 84.6–91.9 |
| Dhara (as shipped, with verifier) | **95.4** | 92.4–97.3 |
| Dhara+T | 95.8 | 92.8–97.6 |
| Dhara without verifier | 96.1 | 93.2–97.8 |
| Dhara without verifier +T | 96.5 | |

On the 281 answered questions only, Dhara scores 96.8%.

## Planned comparisons (exact McNemar)

| Comparison | only first | only second | p |
|---|---|---|---|
| Dhara vs HybridRAG | 246 | 1 | <0.001 |
| Dhara vs HybridRAG+T | 30 | 11 | 0.004 |
| Dhara+T vs Dhara | 1 | 0 | 1.0 |
| Dhara vs Dhara without verifier | 0 | 2 | 0.5 |

## Dhara's 13 misses (with verifier)

- 4 provider refusals (request too large), counted wrong.
- 4 abstentions; in 2 (143, 427) the verifier dropped every point of an answer that was right before it.
- 4 wrong new section, mostly one off: 351 (131 for 130), 435 and 436 (327 for 326), 455 (332 for 331).
- 1 stale IPC citation (366A); translation fixes it, hence Dhara+T's single gain.

## Reading

A system built around the new codes beats our general pipeline even after translation. Translation adds one answer
to Dhara and loses none, so it is harmless on a new-code system; its value is for models and systems that answer in
the old numbering. The verifier cost two correct answers and gained none here (not significant).
