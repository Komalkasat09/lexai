# E5 results: LexAI v3 on the transition and punishment queries

Plan: `citation_translation_plan.md`, section E5 (committed before any E5 call). Runs finished 27 Nov 2026 (v3 14:37, Control 16:47, Table only 19:09 IST; scored 19:09). Each run's `run_config.json` confirms the table and translation switch it loaded (v3: ncrb, on; Control: hand, off; Table only: ncrb, off). gpt-oss-120b, 4,096 output tokens, forced answer, index `legal_research_db_v2`. 90 questions, 86 scored (46 transition, 40 punishment). Report: `results/e5_report.json`.

## Accuracy, transition and punishment together (n=86)

| Rule | Stored | Control | Table only | **v3** | Control+T | Table+T |
|---|---|---|---|---|---|---|
| A, full | 88.4 | 90.7 | 87.2 | 88.4 | 90.7 | 87.2 |
| A, non-echo | 75.6 | 77.9 | 77.9 | **86.0** | 89.5 | 84.9 |
| B, non-echo | 45.3 | 45.3 | 45.3 | **66.3** | 67.4 | 62.8 |

By category, rule B non-echo: transition v3 73.9 vs Control 60.9; punishment v3 57.5 vs Control 27.5 (13 / 1, p = 0.002).

## Pre-specified comparisons (only-left / only-right, exact McNemar, n=86)

| Comparison | A full | A non-echo | B non-echo |
|---|---|---|---|
| 1. v3 vs Control (whole change) | 0 / 2, p = 0.5 | 10 / 3, p = 0.09 | **26 / 8, p = 0.003** |
| 2. v3 vs Control+T (built in vs afterwards) | 0 / 2, p = 0.5 | 0 / 3, p = 0.25 | 8 / 9, p = 1.0 |
| 3. Table only vs Control (table alone) | 0 / 3, p = 0.25 | 4 / 4, p = 1.0 | 14 / 14, p = 1.0 |
| 4. Control vs Stored (run noise) | 2 / 0, p = 0.5 | 2 / 0, p = 0.5 | 8 / 8, p = 1.0 |

## Reading (by the plan's rule)

- **Run noise:** a same-day repeat of the old configuration flips 16 of 86 answers under rule B (8 each way) and leaves every total unchanged. Differences must be judged against that.
- **1. The whole change helps under the strict rule.** v3 against the same-day control: 66.3 vs 45.3 under rule B (26 / 8, p = 0.003), well beyond the 8 / 8 run noise. Under rule A non-echo the direction is the same (86.0 vs 77.9) but not significant (p = 0.09). On full rule A the two do not differ: echo questions answer themselves.
- **2. Building translation in equals translating afterwards.** v3 vs Control+T: 8 / 9 under rule B. The deployed system matches what offline translation predicted, so the offline results (E1, E3) carry over to the system as built.
- **3. The NCRB table in query handling adds nothing measurable.** Table only vs Control: 14 / 14 under rule B, 4 / 4 under rule A non-echo. Replacing the hand-written map (21 entries wrong) did not change accuracy on these questions; the whole gain in comparison 1 comes from translation. The table still matters as the source of translation.
- Translation never cost an answer in any of the three offline pairs (Stored, Control, Table only: 0 lost under every rule).
