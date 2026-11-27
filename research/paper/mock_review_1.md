# Mock review 1 (28 Nov 2026): findings, checks, actions

A separate agent reviewed the compiled 5-page PDF as an ICAIL 2027 programme-committee member. It was given only the PDF and public ICAIL calls for papers, not the repository. Verdict: **weak reject as a long paper (45/100)**; "a reasonable ICAIL short paper" once errors are fixed and claims scaled back.

Each point was checked against the data before acting. "Confirmed" means the data agrees with the reviewer.

## Confirmed and decisive

| Finding | Check | Result |
|---|---|---|
| LexEval transition questions are answerable from the table alone (circularity, as with sanhita's excluded convert task) | `scripts/e1b_table_answerable.py` (post hoc): drop statute questions whose non-echo target is the table successor of a section the question names | 34 questions dropped (22 transition, 9 punishment, 3 other). Without them, NoRAG+T vs LexAI on statute non-echo is **79.1 vs 77.5 (17/15, tie)**; transition **87.5 vs 87.5**. The headline LexEval gain was mostly the table answering its own questions. |
| E5's live gain inherits the same questions | same script, E5 section | Without the 31 table-answerable questions: **v3 50.9 vs Control 50.9 (8/8)**. The 45.3 → 66.3 gain came entirely from them. |
| External benchmarks | count of questions naming an old-code section | Statute Drift 0 of 855; sanhita 1 of 440. **Statute Drift and sanhita results are unaffected.** They become the headline. |
| Abstract "2 lost out of 42,750" | `e2b_v3` report | 2 lost on current-law + 7 on pre-commencement = **9 of 42,750**. |
| Pooled denominators look inconsistent with n=855 | `e2b_v3` | 15 models answered 5 English current-law templates (21,375 = 15 × 1,425). Our gpt-oss runs use Statute Drift's 3 held-out English templates (their "bns_en_heldout", n=855), chosen to match their repair table. Paper must say so. |
| "517 wrong" vs 39.2% | E3 report | 335 CORRECT, 517 WRONG, 3 COLLISION = 520 not correct. Reword. |
| Rewrite beats append only because of where the first-citation grader looks; ties under any-citation | design | True by construction. Rest the preference claim on the lawyer study, or retitle. |
| "Drop" is cruder than Dhara's verifier, and cannot raise citation accuracy by construction | design | True. Rename "naive drop" or implement Dhara's criterion. |
| Rewrites are section-level (BNS 103, not 103(1)) | table | No sub-section targets in the table. Disclose. |
| IPC 124A "no direct successor" | table | NCRB table marks it omitted. Add that BNS s.152 covers related conduct. |
| Date rule applies to CrPC/IEA citations too | `citation_translator.py` | Applied to every old code. Legally right only for substantive (IPC) liability; procedure follows BNSS s.531(2) (pending proceedings saved). In our benchmarks the date rule fires only on IPC questions. Fix wording; consider limiting the rule to IPC. |
| Savings authority mis-cited (BNSS s.531, Art. 20(1)) | law | Substantive liability: BNS s.358 and General Clauses Act s.6; pending proceedings: BNSS s.531(2)(a). Fix. |
| Content mismatch: rewriting attaches the new code's authority to old punishment text (e.g. 304A → BNS 106, maximum raised to 5 years) | law | Real risk, unmeasured. Add to the lawyer study and measure how often a punishment statement shares a sentence with a rewritten citation. |

## Confirmed, smaller
- "Within 8 points" is 8.2; p = 0.09 must be called not significant; "every model improves" should read "all 15 improve, 13 significantly".
- Terms used before definition: current-law accuracy, transition/punishment categories, temporal-2022/2025, forced answer, model names, "reproduction gates"; internal label "E7" in text.
- No figure, no worked example, no error table, no per-relation breakdown, no reproducibility statement, no generative-AI disclosure; 5 of 10 pages used.
- The untrained classifier and the router add nothing to the paper; cut.
- Missing AI-and-law literature: legislative versioning and point-in-time law (Akoma Ntoso, Palmirani, Governatori and Rotolo), citation extraction (eyecite), legal hallucination (Dahl et al. 2024; Magesh et al.). To verify before citing.

## Not yet checked or needing new work
- Detection precision and recall (English and Hindi) on hand-annotated answers.
- Cell-level check of the Dhara transcription against NCRB's own tables.
- A published retrieval baseline (Dhara, MIT-licensed) on the same questions.
- Generation variance: one run per condition; a same-day rerun flips 16 of 86 answers. Translation comparisons are paired on the same answers and unaffected; NoRAG vs HybridRAG comparisons are.
- Confidence intervals and multiplicity correction.
- LexEval key provenance: 225 rows from the answer key, 143 from the original ground truth, 22 advocate corrections, 3 pending confirmation; whether BNS targets were written from the table is not recorded.
