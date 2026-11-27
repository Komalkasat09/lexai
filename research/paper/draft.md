# Rewrite, Don't Flag: Deterministic Translation of Repealed Criminal-Code Citations in LLM Answers

*Superseded: the INDIACom submission is `indiacom/main.tex`; this draft predates mock reviews 1–2 and has known errors.*

*Draft 1, 27 Nov 2026. Target: ICAIL 2027 (ACM; long ≤10 pp or short ≤5 pp including references; deadline 28 Jan 2027). Results marked [PENDING] are still running (E7). Every number here is from `research/final_translator_results.md` and the results files it points to; check before submission.*

---

## Abstract

On 1 July 2024 India replaced its three principal criminal statutes, the Indian Penal Code (IPC), the Code of Criminal Procedure (CrPC) and the Indian Evidence Act (IEA), with the Bharatiya Nyaya Sanhita (BNS), the Bharatiya Nagarik Suraksha Sanhita (BNSS) and the Bharatiya Sakshya Adhiniyam (BSA), renumbering nearly every provision. Large language models trained mostly on pre-2024 text keep answering in the repealed numbering: on two recent benchmarks, almost no model answer names the provision in force.

Concurrent tools detect such citations and flag them, append a suggested successor, or drop the statement. We instead rewrite each old-code citation in place, deterministically, using the official correspondence table published by the National Crime Records Bureau (NCRB). The resolver handles one-to-one, merged, split and omitted provisions, keeps the old code for offences committed before commencement, and reads English and Hindi citations. It needs no training and no model calls.

We evaluate it on three benchmarks, each graded with its own code:
- **LexEval-India,** our 378-question benchmark with an advocate-reviewed key. With gpt-oss-120b, translation alone outperforms our hybrid retrieval pipeline on questions whose answer is not written in the question (74.9% vs 63.2%, p < 0.001).
- **Statute Drift,** 4,884 questions answered by 15 open-weight models. All 15 improve; pooled English current-law accuracy rises from 1.1% to 20.2%, Hindi from 0.2% to 10.2%. On top of Statute Drift's own retrieval repair, translation reaches 92.6% (Qwen2.5-7B) and 88.5% (Mistral-7B), above or near every published repair, without fine-tuning.
- **sanhita,** six published models plus gpt-oss-120b. gpt-oss-120b rises from 5.2% to 40.9%.

Rewriting in place beats appending the same correction whenever the grader reads the answer's first citation. The two tie when any citation counts. Dropping stale statements never helps.

Translation is additive to retrieval: with our hybrid retrieval pipeline, gpt-oss-120b reaches 86.6% on Statute Drift (from 28.5%) and 76.6% on sanhita (from 36.4%), and loses no answer to translation.

Built into the pipeline, translation raises strict accuracy on transition and punishment questions from 45.3% to 66.3% against a same-day control.

[PENDING: lawyer evaluation with inter-annotator agreement.]

---

## 1 Introduction

**The change.** India's new criminal codes came into force on 1 July 2024. The renumbering is extensive:
- murder moved from IPC s.302 to BNS s.103;
- cheating from IPC s.420 to BNS s.318;
- cruelty by a husband or relatives (IPC s.498A) split into BNS ss.85 and 86;
- some provisions, such as IPC s.377 and the sedition provision IPC s.124A, have no direct successor.

**Why the date matters.** Offences committed before commencement are still tried under the old codes (BNSS s.531; Art. 20(1) of the Constitution). So the correct citation depends on when the offence happened as well as on what it was.

**How models fail.** LLMs answer from training data dominated by the old numbering:
- Statute Drift [Sahay et al. 2026] reports a median current-law accuracy of 0% across 15 open-weight models, with the IPC named in a median 82.5% of answers.
- sanhita [rishikeshn-eng 2026] finds that none of 1,500 answers named the law in force.

**Existing remedies:**
- Retrieval over the new codes [Legal Assist AI; Dhara].
- Temporal fine-tuning, which works but costs general ability (on Mistral-7B, Statute Drift's temporal LoRA lowers MMLU by 14.4 points and a plain LoRA by 28.6).
- Prompting with the date or a notice, which barely helps.
- Verifiers that flag stale citations (sanhita), drop them (Dhara), or veto the answer (IPC2BNS-Verify).

**Our approach.** We take a different, simpler route. A model may cite the old code, but if it cites the right old provision, the correct new provision is a table lookup away. So we rewrite each old-code citation in the answer, in place, into its successor under NCRB's official correspondence table, e.g. "BNS Section 103 (formerly Section 302 IPC)". The rewrite is deterministic, auditable and immediate. Its ceiling is set by whether the model recalls the right old provision.

**Contributions:**
1. **A deterministic, inference-time citation resolver** for the IPC/CrPC/IEA to BNS/BNSS/BSA transition. It handles merged, split and omitted provisions and the commencement date, and reads English and Hindi (Devanagari) citations. Code and table are released.
2. **An evaluation across three benchmarks, 21 published answer sets and gpt-oss-120b,** each graded with the benchmark's own code behind reproduction gates. It includes a head-to-head comparison with retrieval-augmented generation (RAG) on the same model.
3. **A controlled comparison of rewriting with appending and with dropping,** the strategies concurrent tools use, built from the same table lookup.
4. **Smaller findings:**
   - our own benchmark leaks its answers (147 of 378 questions contain their own answer);
   - translation is additive to retrieval;
   - an error analysis showing where the remaining failures come from.

All experiments were planned and their scripts committed before they ran.

## 2 Related work

**Stale law in LLMs.** Several benchmarks show that models know new law but do not apply it:
- Statute Drift [Sahay et al. 2026] and sanhita [2026] measure the Indian transition directly.
- TALD [Huang et al. 2026] finds LLMs apply the wrong version of China's Civil Code even when probes show they know both.
- Prior, Schultz and Grabmair [ICAIL 2026] show date-filtered retrieval repairs post-cutoff German statute questions.
- FiscalQA Pro [Cymbler et al. 2026] reports that current-version RAG does not fix temporal misgrounding in French tax law, while a multi-version retriever does.
- NitiBench+ [2026] notes that none of 53 legal benchmarks grades the version of the law.

**Indian legal NLP and RAG.**
- Benchmarks: IL-TUR, IL-PCSR, ILSIC.
- Systems: Legal Assist AI performs RAG over BNS/BNSS. Dhara combines BM25, dense retrieval and a cross-encoder with an NCRB-derived IPC-BNS citation graph.
- Our LexAI pipeline is one more instance of this design, and we claim nothing new for it.

**Checking and correcting citations.**
- *Revising output after generation:* RARR [Gao et al. 2023] and CiteFix [2025].
- *Same table, other actions,* all concurrent and unpublished:
  - sanhita detects stale, omitted, nonexistent and carry-over citations and suggests appending successors;
  - Dhara's verifier drops statements presenting a repealed section as current;
  - IPC2BNS-Verify vetoes or abstains;
  - Pratik2207's agent flags contradictions, and lists automatic repair as future work.
- *Other places the table is used:* Dhara annotates old sections in court judgments with current numbers; Pratik2207's agent maps IPC sections in the user's question.
- *Fine-tuning instead:* Hu et al. [COLING 2025] replace statutes in model answers with the most similar database statute, mainly to build fine-tuning data, and have lawyers check the replacements.
- *What none of these does:* rewrite the citations in a model's answer at inference time and measure benchmark accuracy after the rewrite. We do both, and compare rewriting with appending and dropping directly (§5.4).

**Deciding when to retrieve.** Adaptive-RAG and Self-RAG cover this. We use a simple router only as an application (§5.6).

## 3 Method

### 3.1 Correspondence table
We build the table from NCRB's official IPC/CrPC/IEA to BNS/BNSS/BSA correspondence, as distributed in the Dhara dataset (CC-BY-4.0, pinned revision).
- **Coverage:** 1,274 old-code sections.
- **Relation types:** 953 equivalent, 274 merged into a broader new section, 7 split across several new sections, 5 partial, 35 omitted.
- **Validation:** checking it against the hand-written map LexAI originally used found 21 disagreements, all errors in the hand-written map (e.g. IPC 396 mapped to BNS 311 instead of 310).

### 3.2 Detection
Regular expressions find citations of the old and new codes.
- **English forms:** "Section 302 of the IPC", "IPC 302", "302 IPC", "u/s 498-A", lists ("Sections 85 and 86"), sub-sections ("2(1)(c)"), and lettered and hyphenated suffixes ("120-B").
- **Hindi forms:** act names (भारतीय दंड संहिता, आईपीसी, दंड प्रक्रिया संहिता, ...), धारा/धाराएँ, possessives (की/के/का), conjunctions, and Devanagari digits.
- **Hindi ambiguity:** the IEA and the BSA share the Hindi name भारतीय साक्ष्य अधिनियम, so each is read only with its year.
- **Further forms,** found on held-out development data: a gloss after the act name ("Indian Penal Code (IPC), Section 302") and literal template placeholders ("<Indian Penal Code>, Section <302>").

### 3.3 Resolution and rewriting
Each detected old section is looked up in the table, and the citation is replaced with text naming the successor and keeping the original in brackets:
- **One to one:** "BNS Section 103 (formerly Section 302 IPC)".
- **Split:** "BNS Sections 85 and 86 (formerly Section 498A IPC)".
- **No successor:** an omitted section is kept and annotated.
- **Date rule:** if the question dates the offence before 1 July 2024, the old citation is kept and annotated ("governs offences before 1 July 2024; now BNS Section 103").
- **Hindi citations** are rewritten in Hindi.

Two further checks:
- **Already current:** a citation is left alone if the answer already gives all its successors within 80 characters.
- **Nonexistent sections:** new-code citations to sections that do not exist are flagged.

The procedure is deterministic, needs no model calls, and runs in milliseconds per answer.

## 4 Experimental setup

**Benchmarks.**
- **LexEval-India** (ours): 393 questions in seven categories. 378 are scored: 300 statute, 78 case law. The answer key was reviewed by a practising advocate.
  - We found that 147 of the 378 questions contain their own answer, e.g. "What does IPC 302 become under the BNS?" when the key accepts "IPC 302".
  - We therefore report "non-echo" scores (n=231), counting only targets not written in the question.
  - **Rule A:** any acceptable citation counts. **Rule B:** the first new citation must be correct.
- **Statute Drift** [Zenodo 23333395]: 4,884 English and Hindi questions on 407 offences, split into dev and test. We use the test split and the published answers of 15 open-weight models, graded with the benchmark's own parser, which reads the first act-section pair.
- **sanhita** [commit a1439e8]: 740 questions (convert, current, scenario, temporal). We use the published answers of six models, graded with its own classifier, which accepts any correct citation.

**Systems.** On LexEval-India and in E3 the model is gpt-oss-120b (Groq; 4,096 output tokens; forced answer). Three systems:
- **NoRAG:** the model alone.
- **SimpleRAG:** dense retrieval over the new codes.
- **LexAI:** hybrid BM25, dense and cross-encoder retrieval with transition-aware query handling. The index covers 2,604 sections of 11 acts.

"+T" denotes the same answers after translation.

**Gates and statistics.**
- On untranslated answers, the copied graders reproduce the published grades exactly: Statute Drift 100% of answers, sanhita every model and task, and Statute Drift's repair table within 0.5 points.
- Comparisons are paired, with exact McNemar tests.
- Each experiment's plan and analysis script were committed before it ran.

## 5 Results

### 5.1 Translation vs retrieval on the same model (LexEval-India)

| Comparison (gpt-oss-120b) | Non-echo, rule A (n=231) | Statute non-echo, rule B (n=163) | Transition non-echo, rule A (n=46) |
|---|---|---|---|
| NoRAG+T vs NoRAG | 74.9 vs 57.6 (40/0) | 58.9 vs 37.4 (36/1) | 93.5 vs 47.8 (21/0) |
| NoRAG+T vs LexAI | **74.9 vs 63.2** (45/18, p<0.001) | 58.9 vs 41.1 (54/25, p=0.002) | 93.5 vs 76.1 (10/2, p=0.04) |
| LexAI+T vs LexAI | 69.3 vs 63.2 (14/0) | 55.2 vs 41.1 (25/2) | 95.7 vs 76.1 (9/0) |

- **Translation almost never costs an answer** a system originally got right: no losses under rule A, and at most two under rule B.
- **No effect on case law,** as expected (NoRAG 55.9% vs LexAI 35.3%).
- **On the full benchmark, including echo questions:** NoRAG+T 85.7% vs LexAI 82.5% (p=0.11).

### 5.2 Published answers of 21 model runs (Statute Drift, sanhita)

**Statute Drift, test split.** Current-law accuracy, pooled over 15 models:
- English: 1.1% to 20.2% (4,073 gained, 2 lost).
- Hindi: 0.2% to 10.2% (857/0).
- Pre-commencement questions, where the IPC is expected: 20.2% to 20.2% in English (0/3) and 11.5% to 11.4% in Hindi (0/4). §5.7 explains the losses.

Per model:
- **All 15 improve.** 13 improve significantly; the largest gains are phi-4 (0.0% to 40.1%), sarvam-m (0.1% to 32.3%) and Mistral-7B (0.0% to 30.0%).
- **The other two:** legal-qwen2.5-3b already answers in BNS numbers, and maitreyi-1.5b rarely cites a section at all.
- **The ceiling** is how often a model cites the right IPC section.

**sanhita, six models.** Scenario 0.0% to 12.7%; temporal-2025 0.0% to 13.3%; temporal-2022 (IPC expected) unchanged. No answer is lost.

### 5.3 Translation on top of published repairs (Statute Drift)

| Repair (Statute Drift's runs) | Qwen2.5-7B | Mistral-7B |
|---|---|---|
| Date line in prompt | 0.0 → 20.2 | 0.0 → 31.0 |
| BM25 RAG over the table | 77.4 → **92.6** | 71.9 → **88.5** |
| Temporal LoRA (their best) | 79.8 (unchanged) | 96.7 (unchanged) |

- **RAG plus translation** exceeds every published repair on Qwen2.5-7B, and comes within 8 points of the temporal LoRA on Mistral-7B, without training.
- **Translation leaves the LoRA runs unchanged:** they already answer in BNS numbering.

### 5.4 Rewrite vs append vs drop
All three variants come from the same translator pass, so they carry the same information:
- **Rewrite:** citations replaced in place.
- **Append:** the original answer plus a note with exactly the same replacement texts.
- **Drop:** sentences holding a stale citation deleted.

| Answer set | Reading | Original | **Rewrite** | Append | Drop |
|---|---|---|---|---|---|
| Statute Drift, 15 models (n=42,750) | first citation | 5.8 | **17.3** | 5.8 | 5.8 |
| | any citation | 5.8 | 17.4 | 17.4 | 5.8 |
| sanhita, gpt-oss-120b (n=440) | first citation | 3.6 | **30.2** | 4.8 | 3.6 |
| | any citation | 5.2 | 40.9 | 40.9 | 5.2 |
| LexEval, LexAI, statute non-echo (n=163) | rule B | 41.1 | **55.2** | 41.7 | 33.1 |
| | rule A | 74.8 | 83.4 | 83.4 | 71.8 |

**Rewrite vs append, first-citation reading** (answers right only under rewrite / only under append):
- Statute Drift: 4,925 / 3.
- sanhita: 91 / 0 for the six models; 112 / 0 for gpt-oss-120b.
- LexEval: 24 / 2 to 27 / 1.
- All p < 0.001.

**Any-citation reading:**
- The two tie, except on Statute Drift's 15 models, where append wins 18 to 2. That is a grader artifact of mislabelled codes (§5.7).
- **The difference is where the correct law appears, not whether it appears.** An appended answer still states the repealed provision first, and contradicts its own footnote.
- **Dropping** never adds the right provision. It deletes useful text, and emptied 40% of the 15 models' answers (17,305 of 42,750).

### 5.5 Translation and retrieval on the external benchmarks
We ran gpt-oss-120b with and without LexAI's retrieval on both external benchmarks and graded every answer with the benchmark's own code.

| System (gpt-oss-120b) | Statute Drift, English current law (n=855) | sanhita, all tasks (n=440) |
|---|---|---|
| NoRAG | 0.0 | 5.2 |
| NoRAG+T | 39.2 | 40.9 |
| LexAI | 28.5 | 36.4 |
| **LexAI+T** | **86.6** | **76.6** |

- **Translation is additive to retrieval.** LexAI+T vs LexAI: 496 gained / 0 lost on Statute Drift, 177 / 0 on sanhita (both p < 0.001). On Statute Drift, 86.6% is above both of Statute Drift's BM25 repairs (71.9–77.4) and below only one LoRA run (96.7), with no training.
- **Translation alone vs retrieval alone.** NoRAG+T beats LexAI on Statute Drift (233 / 142, p < 0.001) and ties it on sanhita (111 / 91, p = 0.18).
- **Why translated answers still fail without retrieval.** Of the 517 NoRAG+T answers Statute Drift grades wrong, 419 cite the wrong IPC section and 94 cite none. So the model's recall of the old provision is the limit, not translation, and retrieval supplies the missing recall.
- **Retrieval over the new codes hurts pre-commencement questions.** On sanhita's 2022 offences, where the IPC is correct, LexAI scores 26.7% against 76.7% for the model alone. All 16 questions it loses to the plain model cite the BNS despite the 2022 date. Translation neither causes nor repairs this; we report it as a limitation of the retrieval design (§6).

### 5.6 Building translation into the system
LexAI v3 changes two things: the NCRB table replaces the hand-written map in query handling, and translation is built in. We ran it live on the 86 scored transition and punishment questions, with a same-day run of the old configuration (Control) and a table-only run.
- **Run noise:** a same-day repeat flips 16 answers under rule B (8 each way) without changing the score.
- **Whole change:** rule B non-echo 66.3% vs 45.3% for Control (26/8, p=0.003); rule A non-echo 86.0% vs 77.9% (10/3, p=0.09).
- **Built in vs afterwards:** v3 vs Control+T 8/9. The offline results carry over to the deployed system.
- **Table alone:** 14/14 vs Control. The gain is from translation; the table matters as its source.
- **Router (offline):** sending case-law questions to the plain model and the rest to LexAI+T gives 85.7% on the full benchmark. That beats LexAI+T (83.1%, p=0.006) and ties NoRAG+T.

### 5.7 Error analysis
- **Wrong old provision.** The dominant failure: the model recalls the wrong IPC section, and translation faithfully converts it.
- **Mislabelled codes.** A model fine-tuned on the new law (legal-qwen2.5-3b) sometimes writes a correct BNS number labelled "Indian Penal Code". A table-based rewrite trusts the label and mistranslates it.
- **Grader artifacts:**
  - Statute Drift's proximity rule labels a section by the nearest act name, so a bare "धारा 304" next to our date note can be read as BNS;
  - one transliteration ("ईंडियन पेनल कोड") is not recognised by its parser.
  - Together these cause all 7 pre-commencement losses.
- **Contradictory context.** An answer saying "the database does not contain the BNS provision corresponding to IPC 120B" becomes self-contradictory once 120B is rewritten. [PENDING: how often lawyers flag such cases, E7.]

### 5.8 Lawyer evaluation [PENDING: E7]
Design:
- **Items:** 60 answers, stratified by relation type (16 equivalent, 18 merged, 14 split, 11 omitted, 1 partial) and by source.
- **Format:** each shown blind as a rewritten and an appended version, in random order.
- **Raters:** two practising advocates, independently, rating whether the law presented as in force is correct, whether the update introduced an error, and which version they would give a client.
- **Analysis:** Cohen's kappa and sign test.

## 6 Limitations
- **Recall ceiling.** Translation cannot fix a wrong old citation; its ceiling is the model's recall of the old code.
- **Trusting labels.** It trusts act labels and the official table. Mislabelled codes and errors in the table propagate.
- **Automatic graders.** The graders read citations, not legal reasoning. The lawyer evaluation addresses part of this [PENDING].
- **Scope.** One jurisdiction and one transition, though the method applies to any codified renumbering with an official correspondence table.
- **Benchmarks.** LexEval-India's key was reviewed by one advocate. sanhita's gold answers derive from the same NCRB table, so its convert task is close to a table lookup; we weight Statute Drift, whose offence table comes from two independent sources.
- **Retrieval and the commencement date.** Our retrieval indexes only the new codes, so for offences before 1 July 2024 it pulls answers towards the BNS (sanhita 2022 offences: 26.7% vs 76.7% without retrieval). A date-aware retriever that also indexes the old codes would be needed; translation's date rule cannot undo a BNS answer.
- **Single LLM for the RAG comparison.** Retrieval comparisons use one model (gpt-oss-120b). The 21 published answer sets cover smaller open models without retrieval.

## 7 Ethics
- The resolver is deterministic and leaves the original citation visible, so every change can be audited.
- It is not legal advice. The date rule exists because applying new numbering to old offences would misstate the governing law.
- The answer key reviewer and the lawyer raters are acknowledged with their consent.

## References (to verify and format)
- Sahay, Dwivedi, Sharma, Gupta. Statute Drift / "Section 302 No Longer Means Murder". Zenodo 10.5281/zenodo.23333395, 2026.
- rishikeshn-eng. sanhita. GitHub, 2026 (commit a1439e8).
- Arav-Arun. Dhara. GitHub and Hugging Face dataset, 2026.
- MS-406. IPC2BNS-Verify. GitHub, 2026. Pratik2207. indian-criminal-law-rag-agent. GitHub, 2026.
- Gao et al. RARR. ACL 2023. CiteFix, arXiv 2504.15629.
- Hu et al. Fine-tuning LLMs for improving factuality in legal QA. COLING 2025.
- Prior, Schultz, Grabmair. Asking for an old friend. ICAIL 2026.
- Huang et al. When do LLMs apply the wrong law? arXiv 2608.14610. Cymbler, Guez, Fabre. Temporal misgrounding (FiscalQA Pro), arXiv 2608.09393. NitiBench+, arXiv 2611.03576. LexKairos, arXiv 2608.09106.
- Legal Assist AI, arXiv 2505.22003. IL-TUR, ACL 2024. IL-PCSR, EMNLP 2025. ILSIC, EACL 2026.
- (Full verified list: latex/refs.bib and latex/reference_check.md.) Jeong et al. Adaptive-RAG, NAACL 2024. Asai et al. Self-RAG, ICLR 2024. Wu et al. SR-RAG, arXiv 2504.01018.
