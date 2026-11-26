# E1 results: translation on stored answers

Run 26 Nov 2026 at about 10:15, after the plan (`85f775a`), the table, the translator and the analysis script (`c018ffc`) were committed. No model calls: the answers are the stored gpt-oss-120b answers of the 393-query rerun. Full output: `results/e1_translation_report.json`; per query: `results/e1_translation_per_query.csv`.

## Pre-specified comparisons

Paired results on the same queries. "a/b" = a right and b wrong / the reverse; exact McNemar p.

| Comparison | Non-echo overall, rule A (n=231) | Statute non-echo, rule A (n=163) | Statute non-echo, rule B | Transition non-echo, rule A (n=46) | Transition, rule B | Case law non-echo (n=68) | Full benchmark, rule A (n=378) |
|---|---|---|---|---|---|---|---|
| NoRAG+T vs NoRAG | 74.9 vs 57.6 (40/0, p<0.0001) | 82.8 vs 58.3 (40/0) | 58.3 vs 37.4 (35/1) | 93.5 vs 47.8 (21/0) | 69.6 vs 28.3 (19/0) | 55.9 vs 55.9 | 85.7 vs 83.1 (10/0, p=0.002) |
| NoRAG+T vs LexAI | 74.9 vs 63.2 (45/18, p=0.0009) | 82.8 vs 74.8 (29/16, p=0.07) | 58.3 vs 41.1 (53/25, p=0.002) | 93.5 vs 76.1 (10/2, p=0.04) | 69.6 vs 56.5 (15/9, p=0.31) | 55.9 vs 35.3 (16/2, p=0.001) | 85.7 vs 82.5 (30/18, p=0.11) |
| LexAI+T vs LexAI | 69.3 vs 63.2 (14/0, p=0.0001) | 83.4 vs 74.8 (14/0) | 54.6 vs 41.1 (24/2) | 95.7 vs 76.1 (9/0) | 78.3 vs 56.5 (10/0) | 35.3 vs 35.3 | 83.1 vs 82.5 (2/0, p=0.5) |
| SimpleRAG+T vs SimpleRAG | 59.3 vs 44.2 (35/0) | 72.4 vs 50.9 (35/0) | 53.4 vs 34.4 (32/1) | 91.3 vs 45.7 (21/0) | 76.1 vs 32.6 (20/0) | 27.9 vs 27.9 | 76.7 vs 75.7 (4/0) |

Transition rows by whether the queried section is in LexAI's hand-written map (rule A): in map (n=16) every translated system reaches 100%; not in map (n=6) 100%; no section named (n=24) translation changes nothing (87.5 to 91.7% for all systems).

## Reading

1. **Translation vs retrieval.** A zero-shot model with deterministic translation (NoRAG+T) beats the full RAG pipeline (LexAI) on non-echo questions by 11.7 points, and on statute questions under the strict first-citation rule. On the full benchmark NoRAG+T is the best system (85.7%), though the lead over LexAI there is not significant.
2. **Translation never hurts.** In every pairing the translated system loses no query its original got right.
3. **No effect on case law,** as expected; NoRAG still leads there. This motivates the router (E4).
4. **No effect on invented sections** (citation validity: NoRAG 7 to 6, LexAI 21 to 20, SimpleRAG 12 to 12). These are mostly BNSS numbers labelled as BNS and need a separate correction step.

## Validity checks

- **Rewrites:** 2,256 (excluding Q099). A random sample of 20 was read in context: all were correct detections and correct mappings.
- **Unknown old sections:** NoRAG 725, LexAI 4, SimpleRAG 4. 693 of NoRAG's come from one degenerate answer (Q099) that lists "IPC 302, 376, 376A ... 376ZZ"; excluding it, 32 remain, of which 30 are sections that do not exist (model errors such as "IPC 113B", which is the Evidence Act) and 2 are real sections missing from the table.
- **Answers left alone because they already gave the current section:** NoRAG 1, SimpleRAG 11, LexAI 229.

## Caveats for the paper

- **Agreement with the table:** the answer key's new-code targets probably agree with NCRB's table, so on transition questions translation partly amounts to a table lookup. The gain is bounded by whether the model cites the right old section.
- **Echo analysis:** non-echo scoring excludes targets written in the question, but translation may convert an old section the question names into its new number. That is the intended use (the user asked about IPC 147; the answer gives BNS 191), but it should be stated.
- **One model only** (gpt-oss-120b), one benchmark. E2 and E3 test the external benchmarks.

# E4a results: router on stored answers

Run 26 Nov 2026 after the plan and script were committed (`8a1fae8`). LexAI's unchanged classifier sent 49 questions to NoRAG+T and 344 to LexAI+T.

**Routing vs target type:** of the 78 case questions, 45 went to the plain model and 33 went to LexAI. The classifier checks for a section number first, so "Landmark cases on Section 138" counts as a section lookup. Of the 300 statute questions, 1 went to the plain model.

| Comparison | Full benchmark, rule A | Non-echo overall, rule A | Statute non-echo A / B | Case law non-echo | Transition A / B |
|---|---|---|---|---|---|
| Router vs NoRAG+T | 85.7 vs 85.7 (17/17) | 74.0 vs 74.9 (17/19, p=0.87) | 83.4 vs 82.8 / 54.6 vs 58.3 | 51.5 vs 55.9 (1/4) | 95.7 vs 93.5 / 78.3 vs 69.6 |
| Router vs LexAI+T | 85.7 vs 83.1 (11/1, p=0.006) | 74.0 vs 69.3 (12/1, p=0.003) | equal | 51.5 vs 35.3 (12/1, p=0.003) | equal |
| Router vs LexAI | 85.7 vs 82.5 (13/1, p=0.002) | 74.0 vs 63.2 (26/1, p<0.0001) | 83.4 vs 74.8 / 54.6 vs 41.1 | 51.5 vs 35.3 | 95.7 vs 76.1 / 78.3 vs 56.5 |

**Reading:**
- **The router fixes most of LexAI's case-law loss** (35.3 to 51.5%) and makes the combined system significantly better than LexAI with or without translation.
- **It only ties NoRAG+T.** It misroutes 33 of 78 case questions because LexAI's keyword classifier checks for section numbers first, and on statute questions LexAI+T and NoRAG+T are about equal.
- **The router is an application, not a contribution.** Its benefit here is bounded by an untuned classifier; a better classifier is future work and must be tested on external data, not tuned on this benchmark.
