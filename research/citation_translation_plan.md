# Citation translation: plan and todo

Written 26 Nov 2026, before any translation result exists. Results are reported against this plan; any change to it is a new commit with a reason.

## The idea

Models trained before 2024 know the IPC/CrPC/Evidence Act numbering well and the 2023 codes badly. In the rerun, gpt-oss-120b answered 0 of 16 mapped transition questions with the right BNS section, but it routinely cites the right IPC section. So instead of fighting stale knowledge, use it:

1. The model answers as it normally would, citing whatever it knows (usually IPC/CrPC/IEA sections).
2. A deterministic resolver maps every old-code citation to the provision in force, using an official correspondence table. It handles splits (one old section to several new ones), repeals with no successor, and the date of the offence (before 1 July 2024 the old code still governs, via BNS s.358 and BNSS s.531).
3. The answer is rewritten in place ("Section 103 BNS (formerly Section 302 IPC)"), and every citation is checked to exist in the act it is attributed to. Impossible citations are flagged, e.g. "BNS 480", which is BNSS numbering.

## What already exists (see related work below)

- **sanhita** flags stale citations and lists the new sections; it does not rewrite answers or measure the effect on accuracy.
- **Statute Drift** tested prompting, retrieval, steering and LoRA on 7B models, but not translation.
- **Hu et al., COLING 2025** revise answers against the most similar real statute, but to build training data, for Chinese law, by semantic similarity.
- **RARR and CiteFix** do generic post-hoc revision.

Claimable contribution, provisional: deterministic inference-time translation of the model's own old-code citations via an official table, compared head to head with retrieval on the same model and benchmarks. Before claiming novelty, re-check the Statute Drift paper once it is public, and search again for citation rewriting in other legal systems.

## Experiments

### E1. Offline translation on stored answers (no API calls)

- **Table:** the Dhara IPC/CrPC/IEA to BNS/BNSS/BSA correspondence (CC-BY-4.0, built from NCRB tables). Validate it against the section texts in our index and against our hand-written map; report the agreement rate.
- **Input:** the stored answers of the 393-query rerun (`backend/evaluation/results_rerun_full/`, gpt-oss-120b), for NoRAG, SimpleRAG and LexAI.
- **Systems scored:** each original system, and the same system with translation (X+T).
- **Date rule:** our benchmark questions give no offence date, so every question is resolved to the code in force today (BNS/BNSS/BSA). Date handling is tested only on external benchmarks with dated questions (E3).
- **Scoring:** the fixed rules of `backend/scripts/sensitivity_report.py`. Rule A is any acceptable citation; rule B is the first new citation correct. Both on non-echo rows, plus rule A on the full benchmark. Paired exact McNemar tests, with discordant counts reported.
- **Pre-specified comparisons:**
  1. NoRAG+T vs NoRAG.
  2. NoRAG+T vs LexAI: translation vs retrieval.
  3. LexAI+T vs LexAI.
  4. Each on overall, statute, case-law and transition rows, and on the transition split by map coverage.
- **Validity checks:**
  - Invented sections before and after translation, using `evaluation/citation_validity.py`.
  - How many citations translation changed.
  - A guard against inflation: translation only appends or replaces citations, so also report rule B, which cannot be gamed by appending.

### E2. Echo analysis on external benchmarks (no API calls)

- Download the sanhita benchmark (740 questions; MIT code, CC-BY data) and the Statute Drift test split (CC BY 4.0).
- Measure the share of questions whose gold answer is already written in the question, and the share of conversion versus scenario questions.

### E2b. Translation on Statute Drift's stored answers of 15 models (no API calls)

Added 26 Nov 2026 before running, after seeing that Statute Drift publishes every answer of its 15 open-weight models (`results/baseline/<model>/gen.parquet`).

- **Input:** each model's raw answers to the 4,884 questions.
- **Translation:** `llm/citation_translator.py` with the question's own date as the offence date (pre-July-2024 questions keep the IPC and add the current section; undated questions resolve to today's law).
- **Scoring:** Statute Drift's own parser and classifier (`extract_mentions`, `classify`, copied verbatim from their `reanalyse.py`, MIT), which grade the first (Act, section) pair of each answer.
- **Validity gate:** the copied parser must reproduce their published `parsed.parquet` outcomes on the untranslated answers (at least 99% agreement) before any translated result is read.
- **Pre-specified comparison:** per model, accuracy (outcome CORRECT) before vs after translation on the **test split** (285 offences), by question group: current law ("now"/"post", expect new), pre-July-2024 ("pre", expect old) and mapping ("map"). Exact McNemar per model; pooled over models as well. Dev split reported separately.
- **Expected limitation:** the translator reads Latin-script citations only, so Hindi answers in Devanagari are left untranslated; report English and Hindi separately.

### E2c. Translation on top of Statute Drift's repairs (no API calls)

Added 26 Nov 2026 before running, after E2b showed that on Qwen2.5-7B and Mistral-7B translation alone (20.4% and 28.0%) is well below their BM25 RAG (77.4%, 71.9%) and temporal LoRA (79.8%, 96.7%), and that their repair-run answers are published (`results/repairs/<model>/<method>/gen.parquet`).

- **Question:** does translation add to each repair?
- **Input:** the stored answers of every repair run of both models: prompt_date, prompt_notice, steer, rag, lora_naive, lora_temporal, lora_transfer.
- **Metric:** their Table 2 "bns_en_heldout", outcome CORRECT on templates now_para_en, now_plain_en and post_edge_en of the test split (n=855 per run), and their "pre_change" (pre_edge_en, pre_hi) to check for harm. Corrected before any translated result was read: the first version assumed now_en, now_para_en, now_plain_en, and the gate caught the mismatch with their published table (4 of 14 runs off by more than 0.5 points).
- **Gate:** my recomputed untranslated accuracy for every run must match their published `bns_en_heldout` within 0.5 points, or the script stops.
- **Pre-specified comparison:** each repair before vs after translation; exact McNemar.

### E2d. Translation on sanhita's six published models (no API calls)

Added 26 Nov 2026 before running.

- **Input:** `bench/out/raw/*.jsonl`, the answers of sanhita's six local models (Gemma 3 1B, Llama 3.2 3B, Phi-4 mini, Qwen3 1.7B, Qwen3 1.7B + LoRA, Qwen3 8B) to all 740 questions.
- **Grading:** sanhita's own classifier and citation parser, copied verbatim (`evaluation/external/sanhita_score.py`, `sanhita_cite.py`, MIT).
- **Gate:** on untranslated answers the copied classifier must reproduce their published `llm_report.json` (every task's outcome rates, to 4 decimals) for every model, or nothing translated is read.
- **Offence date:** sanhita's temporal questions state the year in the text (2022 or 2025), and that year is passed to the translator; other questions are undated.
- **Pre-specified comparison:** per model and task, correct rate before vs after translation; exact McNemar. Convert questions are reported, but they are a table lookup for the translator.

### E3. gpt-oss-120b on the external benchmarks (API calls, Groq keys from the Desktop `.env` only)

Plan fixed 26 Nov 2026 before running.

- **Questions:**
  - Statute Drift: test split, English templates now_para_en, now_plain_en and post_edge_en (n=855; their Table 2 "bns_en_heldout").
  - sanhita: the current (300), scenario (80) and temporal (60) tasks (n=440). Convert questions are excluded because they are a table lookup for the translator.
- **Systems:** NoRAG and LexAI, with the same settings as the 393-query rerun (gpt-oss-120b, 4,096 output tokens, forced-answer, index v2). Translation is applied offline to both answer sets (NoRAG+T, LexAI+T), with the question's date as in E2b and E2d.
- **Order, for quota:** NoRAG on both benchmarks, then LexAI on Statute Drift, then LexAI on sanhita. If the daily token quota runs out, the run resumes when it frees.
- **Grading:** Statute Drift's parser (CORRECT on the 855) and sanhita's classifier (correct rate per task, temporal split by year).
- **Pre-specified comparisons:**
  1. NoRAG+T vs NoRAG.
  2. NoRAG+T vs LexAI.
  3. LexAI+T vs LexAI.
  4. Per benchmark and sanhita task; exact McNemar. Comparison with Statute Drift's published repairs (Qwen2.5-7B, Mistral-7B) is descriptive only (different models).

- NoRAG, NoRAG+T, LexAI and LexAI+T on the Statute Drift test questions and the sanhita questions.
- **Caveat:** sanhita's gold answers come from the same NCRB table as Dhara, so translation on its conversion questions is close to a table lookup. Report it, but weight the scenario and free-text questions. Statute Drift's offence table comes from two independent sources' agreement, so it is the fairer external test.
- Dated questions (sanhita "2022 offence -> IPC", "2025 offence -> BNS") test the date rule.

### E4a. Router on stored answers (no API calls)

Added 26 Nov 2026 before running.

- **Router:** for each question, LexAI's own `classify_query` (`retrieval/smart_retriever.py`, unchanged) decides:
  - CASE_SEARCH or CITATION_LOOKUP: use NoRAG+T's answer.
  - Anything else: use LexAI+T's answer.
- **Classifier unchanged:** it is keyword-based and checks for a section number first, so "Landmark cases on cheque bounce Section 138" is routed as a section lookup. It is not tuned, because tuning it to this benchmark would overfit.
- **Input:** the stored answers of the 393-query rerun, with E1's translation.
- **Scoring:** the fixed rules (A full, A non-echo, B non-echo) on overall, statute, case-law and transition rows.
- **Pre-specified comparisons:** Router vs NoRAG+T, Router vs LexAI+T, Router vs LexAI; exact McNemar.
- **Also reported:** how the classifier's routes line up with the benchmark's target types (statute vs case), as a confusion table.

### E4. Structured citation slot and router (API calls, one run each)

- **Structured slot:** prompt the model to emit its citations in a fixed slot so translation does not depend on parsing prose.
- **Router:** send case-law questions to the no-retrieval path using LexAI's existing query classifier, not the benchmark's category labels. Deciding when to retrieve is well studied (Self-Routing RAG, Adaptive-RAG), so this is an application, not a contribution.

### E6. Rewrite in place vs flag-and-append vs drop (no API calls)

Committed in `a3cf22d` (26 Nov 2026, 23:54 IST), before the script was written or run. It tests the one claim the related-work reviews leave us: that rewriting each old citation in place matters, compared with what concurrent tools do with the same table (sanhita suggests appending the new section; Dhara's verifier drops statements that present a repealed section as current; IPC2BNS-Verify vetoes).

- **Variants**, all from the same translator output (same table, same date rule, same citations found), applied to the same stored answers:
  1. **Original:** the answer as given.
  2. **Rewrite (ours):** `CitationTranslator.translate` text.
  3. **Append:** the original answer unchanged, plus one closing note listing, for each citation the translator would rewrite, exactly the text it would have put in place ("Note on current law: BNS Section 103 (formerly Section 302 IPC)."). Same information as Rewrite; only where it goes differs.
  4. **Drop:** every sentence containing a citation the translator would rewrite for the law in force is deleted (pre-1 July 2024 offences keep their sentences, as the date rule keeps their citations). Models a verifier that removes statements presenting a repealed section as current.
- **Answer sets:** Statute Drift's 15 models (test split, current and pre groups, English and Hindi), sanhita's six models (current, scenario and temporal tasks; convert excluded as in E3), our gpt-oss-120b NoRAG answers on both (E3), and the 393-query rerun's NoRAG, SimpleRAG and LexAI answers (non-echo statute and transition rows).
- **Two readings of every grader**, because the graders disagree on which citation counts:
  - **Strict (first citation):** Statute Drift's own outcome (it grades the first Act-section pair); sanhita graded on the first citation its own `find_citations` returns (gold new-act section, or the old section for 2022 offences); our rule B.
  - **Lenient (any citation):** Statute Drift: any mention of the correct BNS number not labelled IPC (its own `mentions_correct`; for pre-commencement questions, any mention in the IPC family not labelled BNS); sanhita's own classifier; our rule A.
- **Pre-specified comparisons:** Rewrite vs Append, Rewrite vs Drop, and each variant vs Original, per answer set and reading; exact McNemar, pooled over models within a benchmark.
- **Expected beforehand:** under the lenient reading Append ties Rewrite (same information is present); under the strict reading Rewrite beats Append; Drop scores lowest under both, since it removes the citation. If Append ties Rewrite under both readings on a benchmark, that is reported as it is, and the claim narrows to properties graders do not score (one consistent answer, no statement of repealed law as current).

### E2e. Hindi (Devanagari) citations (no API calls)

Committed in `05a66d8` (26 Nov 2026, 23:57 IST), before any Hindi pattern was written. In E2b, translation lifted Statute Drift's Hindi current-law accuracy only from 0.19% to 0.76% (English: 1.1% to 17.7%), because the translator reads only English citations.

- **Development on the dev split only:** Hindi citation forms (e.g. "भारतीय दंड संहिता की धारा 302", "आईपीसी की धारा 302", "धारा 302 आईपीसी", Devanagari digits) are taken from the 15 models' answers to Statute Drift **dev**-split Hindi questions. sanhita's Hindi prompts and the test split are not looked at while writing patterns.
- **Rewrite in Hindi:** a Devanagari citation is rewritten in Hindi ("भारतीय न्याय संहिता की धारा 103 (पूर्व में भारतीय दंड संहिता की धारा 302)"); CrPC/BNSS and IEA/BSA likewise. English behaviour must not change: all existing unit tests pass and E2b English results are unchanged.
- **Frozen, then evaluated once** on the test split: E2b re-run (Hindi current and pre groups, Statute Drift's parser, which reads Devanagari) and E2d (sanhita, whose classifier reads Devanagari). Report Hindi before/after and the change from the English-only translator; exact McNemar.
- **Any regression** in English or in pre-commencement (IPC-expected) questions is reported, not tuned away on the test split.
- **Amendment (`7efa176`, 26 Nov 2026, 23:59 IST), before any test-split run:** dev-split misses showed forms that are not Hindi-specific (an abbreviation in brackets after the Act's name, "Indian Penal Code (IPC), धारा 302"; a colon after the section word). Fixing them also changes English answers, so "English results unchanged" is replaced by: the English change on the test split is reported separately (gained and lost answers), and the unit tests must still pass.

### E5. LexAI v3 on the transition and punishment queries (API calls)

Committed before any E5 call. Runs after E3 finishes, because both use the same Groq keys (`~/Desktop/legal-website/backend/.env`).

- **Questions:** the 90 queries in the categories "IPC to BNS Transition" (50) and "Punishment Queries" (40) of the 393-query key.
- **Settings, as in the 393-query rerun:** gpt-oss-120b, 4,096 output tokens, forced-answer, index `legal_research_db_v2`, LexAI variant "full". `run_config.json` records the transition table and translation switch each run loaded.
- **Three runs, in this order** (each resumes until all 90 are answered):
  1. **v3:** NCRB table in the middleware and built-in translation (`LEXAI_TRANSITION_TABLE=ncrb`, `LEXAI_CITATION_TRANSLATION=1`).
  2. **Control:** the stored rerun's configuration (`hand`, `0`), the same day, to measure run-to-run variation.
  3. **Table only:** `ncrb`, `0`, to separate the table's effect on retrieval and the middleware from translation.
- **Scoring:** the fixed rules (A full, A non-echo, B non-echo), on transition rows, punishment rows and both together. Offline translation (E1's) is applied to the control and table-only answers to give Control+T and Table+T.
- **Pre-specified comparisons** (exact McNemar):
  1. v3 vs Control: the whole system change.
  2. v3 vs Control+T: building translation into the system (with the NCRB table) vs translating its output afterwards.
  3. Table only vs Control: the NCRB table alone.
  4. Control vs stored LexAI: run-to-run variation; the size of differences to expect by chance.
- **Reading:** a difference in comparisons 1–3 smaller than the variation seen in 4 is reported as not distinguishable from run noise.

### E7. Lawyer review: rewrite in place vs appended note (blind, two raters)

Committed before the sample was drawn. ICAIL 2027 asks for evaluation by legal professionals with inter-annotator agreement, and E6 left one question that automatic graders cannot answer: does a lawyer prefer the rewritten answer, and does rewriting introduce legal errors?

- **Items:** 60 answers whose citations the translator changed (law in force; no offence date), drawn with a fixed seed (`scripts/build_lawyer_review.py`):
  - 30 from the 393-query rerun (NoRAG and LexAI, statute and transition rows);
  - 15 from our gpt-oss-120b answers on sanhita (current and scenario tasks);
  - 15 from our gpt-oss-120b answers on Statute Drift.
  - Stratified so every relation type the translator handles (equivalent, merged, split, omitted) appears at least 5 times if the pool has that many; answers over 350 words are excluded so a rater can read both versions (the exclusion is reported).
- **Each item shows the question and two versions of one answer:** the in-place rewrite and the appended note (E6's variants), in an order randomised per item, labelled A and B. The table, our method and which version is ours are not shown. The key is kept in a separate file the raters do not receive.
- **Questions per item**, for each of A and B:
  1. Is the law it presents as in force correct? (Correct / Partly correct / Incorrect)
  2. Does it contain a legal error introduced by the citation update (wrong successor section, wrong act, misleading note)? (Yes / No, with a note)
  - Then: which version would you rather give a client or court? (A / B / No preference)
- **Raters:** two practising advocates, independently; names and dates recorded with the ratings, not published without consent.
- **Analysis:** Cohen's kappa per question; preference for rewrite vs append (exact sign test, ties excluded and counted); share of items where each version was rated Correct; every item flagged as having an introduced error is listed and examined.

## Todo

- [ ] E7: lawyer review: sheet drawn (`research/lawyer_review/`, seed 20261127, 60 items); needs two advocates to fill it independently
- [x] E2e: Hindi citations (`e2_results.md`: Statute Drift Hindi current law 0.76% -> 10.21%, 857 gained / 0 lost)
- [x] E6: rewrite vs append vs drop (`e6_results.md`: rewrite beats append under first-citation grading, ties under any-citation)
- [x] E5: LexAI v3 on the 90 transition and punishment queries: rule B 66.3 vs 45.3 same-day control (26/8, p=0.003); built-in = offline translation (8/9); table alone no effect (14/14) (`e5_results.md`)
- [ ] Lawyer review: blind sample of rewritten vs appended answers for legal correctness and clarity
- [ ] Paper draft and venue (Scopus-indexed)
- [x] Verify related work and licences (sanhita, Statute Drift, Dhara, IEEE DataPort, Hu et al. 2025, RARR, CiteFix, Prior et al. 2026, Huang et al. 2026, Self-Routing RAG)
- [x] Write this plan
- [x] E1: download Dhara (pinned revision); build the table (`backend/transition/ncrb_correspondence.json`)
- [x] E1: validate against the hand-written map (21 disagreements, all errors in our map)
- [x] E1: in-place translation and existence check (`backend/llm/citation_translator.py`); 21 unit tests
- [x] E1: analysis script committed before running; run; results in `e1_results.md`
- [ ] Correct the 21 hand-map errors, or switch LexAI to the NCRB table (system change; needs a rerun)
- [x] E2: download the sanhita and Statute Drift benchmarks; echo analysis (sanhita 2/740, Statute Drift 0/4,884: the echo problem is specific to our benchmark)
- [x] E2b: translation on Statute Drift's stored answers of 15 models, scored with their parser (results in `e2_results.md`)
- [x] E2c: translation on top of Statute Drift's repairs (RAG+T 92.6% on Qwen2.5-7B, above their best LoRA)
- [x] E2d: translation on sanhita's six published models (no losses; scenario 0 -> 12.7%)
- [x] E3: gpt-oss-120b on Statute Drift (855) and sanhita (440): LexAI+T best on both (86.5 / 76.6), 496/0 and 177/0 over LexAI; retrieval hurts sanhita's 2022 offences (`e2_results.md`)
- [x] Translator: Devanagari (Hindi) citations (E2e)
- [x] E3: run external benchmarks (needs API quota)
- [ ] E4: structured-slot and router runs (needs API quota)
- [ ] Related-work section citing everything above
- [ ] Re-check novelty once the Statute Drift paper is public

## Related work (verified 26 Nov 2026)

- sanhita, https://github.com/rishikeshn-eng/sanhita (MIT; data credited to Dhara, CC-BY-4.0)
- Statute Drift / "Section 302 No Longer Means Murder" (Sahay et al., submitted to ICCIDSDT-2027), https://zenodo.org/records/23333395 (CC BY 4.0, code MIT)
- Dhara, https://github.com/Arav-Arun/Dhara ; data: https://huggingface.co/datasets/AravArun/dhara-indian-criminal-law
- Indian criminal law transition mapping dataset, IEEE DataPort, https://ieee-dataport.org/documents/indian-criminal-law-transition-mapping-dataset-ipc-bns-crpc-bnss-and-iea-bsa
- Hu et al., "Fine-tuning LLMs for Improving Factuality in Legal QA", COLING 2025, https://aclanthology.org/2025.coling-main.298/
- Gao et al., "RARR", ACL 2023, https://arxiv.org/abs/2210.08726
- CiteFix, https://arxiv.org/abs/2504.15629
- Prior, Schultz, Grabmair, "Asking For An Old Friend", ICAIL 2026, https://arxiv.org/abs/2605.23497
- Huang et al., "When Do LLMs Apply the Wrong Law?", arXiv 2608.14610
- Wu et al., "Self-Routing RAG", arXiv 2504.01018; Jeong et al., "Adaptive-RAG", 2024
- Temporal legal benchmarks: NitiBench+ (arXiv 2611.03576), LexKairos (arXiv 2608.09106), French tax versioned RAG (arXiv 2608.09393)

## Status, 26 Nov 2026 afternoon

- **E4a (router):** done (`e1_results.md`).
- **LexAI v3:** NCRB table in the middleware (`e54970f`) and built-in translation (`1fd0810`), both switchable. Its evaluation is planned as E5, after E3, because both draw on the same Groq quota:
  - Questions: the 90 transition and punishment queries.
  - Compared with: stored LexAI and offline LexAI+T.
  - Scoring: the fixed rules.
- **Case-law corpus (deferred):** Dhara's `judgments.parquet` holds metadata only (title, date, law-report citation, source PDF name) and no judgment text. Building a text corpus means fetching and extracting the source PDFs from the AWS Indian Supreme Court Judgments dataset. Even then:
  - It would not cover the benchmark's constitutional key cases (Dhara is criminal-only).
  - It gives no signal for which judgments are "landmark".
  Deferred beyond the 7 December deadline; the router covers the case-law gap for now.

### Post-hoc analysis after mock review 1 (28 Nov 2026)

Not pre-registered; reported as post hoc. `scripts/e1b_table_answerable.py` re-scores E1 and E5 without statute questions whose non-echo target is the table successor of an old section the question names (the same reason sanhita's convert task was excluded). Result: the LexEval and E5 gains are almost entirely on those questions (statute non-echo NoRAG+T vs LexAI 79.1 vs 77.5; E5 v3 vs Control 50.9 vs 50.9). Statute Drift (0 of 855 questions name an old section) and sanhita (1 of 440) are unaffected. Findings and actions: `paper/mock_review_1.md`.

### E7 amendment before any rating (28 Nov 2026)

Made after mock review 1 and before the sheet was sent to any rater; no ratings exist. Same seed and the same 60 items.
- **A third version, flag only:** the original answer with each stale old-code citation marked "[repealed with effect from 1 July 2024]" and no successor given (what a detector that only flags would produce). Each item now shows rewrite, append and flag as A, B and C in an order randomised per item.
- **A content question per version:** "Is every statement the answer makes about the provision now in force (its punishment, elements or scope) correct under the BNS/BNSS/BSA?" (Yes / No / Not applicable). This measures the risk that rewriting attaches the new code's authority to old-law content (e.g. IPC 304A → BNS 106, whose maximum rose from two to five years).
- **Preference:** which version the rater would give a client or court (A / B / C / No preference).
- **Analysis:** Cohen's kappa per question plus raw agreement; preference counts per version, with exact sign tests for rewrite vs append and rewrite vs flag on items where the rater chose one of the pair; share rated Correct and share with a content error per version; every flagged error listed.

### E9. Dhara as a second retrieval baseline (API calls; committed before any Dhara call, 28 Nov 2026)

Mock review 1 asked for a published retrieval system next to our own pipeline. Dhara (github.com/Arav-Arun/Dhara, MIT, commit c99ba43; dataset revision b72c54f) combines BM25, bge-m3 dense and sparse retrieval and a cross-encoder over the six criminal codes and Supreme Court judgments, and a verifier that drops statements presenting a repealed section as current.
- **Questions:** Statute Drift test split, template `now_plain_en` (n=285; current law, no date in the question). Subset chosen for quota; the same 285 questions have NoRAG and HybridRAG answers from E3.
- **Setup:** Dhara rebuilt from its public sources at the pinned commit (no prebuilt index is published). Model gpt-oss-120b on Groq, temperature 0 (Dhara sets none; we use our runs' setting), output capped at 4,096 tokens (one-line patch to Dhara's retry budget), Groq keys rotated on rate limits. `as_of` = 2026-10-03, the date Statute Drift's questions treat as today. Scope gate on (Dhara's default); abstentions count as wrong and are reported.
- **Answers scored:** Dhara with its verifier (as shipped), Dhara without it (the model's answer before the verifier, same run), and both after our translation (+T). Graded with Statute Drift's parser.
- **Comparisons** (exact McNemar, same 285 questions): Dhara vs HybridRAG; Dhara vs HybridRAG+T; Dhara+T vs Dhara; Dhara with vs without verifier. Descriptive only beyond that.
- **Gate:** before the full run, check the rebuild against the published counts (2,353 provisions, 1,310 mapping rows, 9,686 judgments) and run 3 questions.
- **Gate result and deviations (recorded 28 Nov 2026, before any answer was graded):** counts matched exactly (2,353 provisions, 1,310 mapping rows, 9,686 judgments; 242,580 index units). The first trial failed all 3 questions with no answer produced: Dhara's default model name (`gpt-6-luna`) and unbounded token cap had not been overridden, so Groq refused every call. Both were then set as planned (`openai/gpt-oss-120b`, 4,096) and one question answered cleanly before the full run. During the run, Groq's free tier refused (413) requests whose prompt plus output budget passed 8,000 tokens, identically on every key; for those calls only, the output budget is cut just enough to fit (prompt unchanged, never below 1,024 tokens), and each cut is logged. Questions that still fail count as wrong and are reported.
