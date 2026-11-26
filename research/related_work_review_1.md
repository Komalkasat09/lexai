# Related-work review 1: Indian legal NLP, temporal legal QA, RAG routing

Read 26 Nov 2026 by a research agent (full PDFs where available). Notes for writing the paper. Numbers should be checked against the sources before they are cited.

## Bottom line for novelty

- **LexAI's design is not new.** Dhara (Arav-Arun, GitHub, Oct–Nov 2026) is hybrid RAG with BM25, dense retrieval, a cross-encoder and an NCRB-based IPC<->BNS map, plus a citation graph. Do not claim "first transition-aware hybrid RAG for Indian criminal law". Legal Assist AI (arXiv 2505.22003) already ran RAG over BNS/BNSS.
- **Checking citations against NCRB's table after generation is not new:**
  - sanhita (GitHub, Nov 2026) flags stale, omitted, nonexistent and carry-over citations, and suggests appending the new equivalents.
  - Dhara's verifier drops statements that present a repealed section as current law.
  - Do not claim "first inference-time NCRB-table correction".
- **What remains defensible:** automatic in-place rewriting (not flagging or dropping), and measuring its effect on accuracy. The evidence:
  - it beat our RAG with gpt-oss-120b;
  - 14 of 15 Statute Drift models improved, graded with their own code;
  - RAG plus translation exceeded every published repair on Qwen2.5-7B;
  - external sanhita results.
  RARR is the general precedent for revising outputs after generation.
- **The IPC/BNS number collision is not ours.** Statute Drift calls it "collision", sanhita "carryover", FiscalQA Pro "article-number aliasing".
- **The echo finding** is a finding about LexEval-India, not a new kind of flaw. FiscalQA Pro (Cymbler et al., arXiv 2608.09393) reports that the question text gives away the article in 175 of 209 questions (83.7%). The QA artifact literature: Kaushik & Lipton 2018; Sugawara et al. 2018; Balepur et al. ACL 2024; "Fantastic Bugs" arXiv 2511.16842.
- **The router:** Adaptive-RAG (NAACL 2024), Self-RAG (ICLR 2024) and SR-RAG (arXiv 2504.01018) establish deciding whether to retrieve, and when to rely on the model itself. Only the case-law routing rule and its evidence are ours.
- **Timing:** Statute Drift (deposit 13 Oct 2026, paper not public), Dhara (from 29 Oct) and sanhita (from 7 Nov) are recent and not peer-reviewed; cite them as concurrent work.

## Key sources

### India, transition-specific

- **Statute Drift.** Sahay, Dwivedi, Sharma, Gupta (VIT). Zenodo DOI 10.5281/zenodo.23333395; paper "Section 302 No Longer Means Murder", submitted to ICCIDSDT-2027 (not public).
  - 407 offences (two HF sources agree; not NCRB directly), 4,884 English and Hindi questions, 15 models.
  - Current-law accuracy has a median of 0%; models name the IPC in a median 82.5% of answers.
  - Repairs on Qwen2.5-7B / Mistral-7B: RAG (table) 77.4 / 71.9; LoRA temporal 79.8 / 96.7; LoRA costs MMLU (Mistral down 28.6).
  - Their table puts the mapping into the prompt; they do not rewrite answers.
- **sanhita** (rishikeshn-eng, GitHub, MIT, 7–9 Nov 2026).
  - A deterministic checker (stale, omitted, nonexistent, carryover, temporal) using NCRB via Dhara.
  - A 740-question benchmark: 0 of 1,500 answers named the law in force.
  - An audit of training data.
  - It flags and annotates; it does not measure accuracy after correction.
- **Dhara** (Arav-Arun, GitHub, MIT; HF dataset CC-BY-4.0).
  - Hybrid retrieval with BM25, an NCRB citation graph, bge-m3 dense+sparse and a distilled cross-encoder.
  - A verifier that drops repealed or nonexistent citations.
  - DharaBench of 1,148 questions; Recall@10 0.28 (BM25) to 0.44 (live system).
  - **Note:** "Dhārā Bench" (arXiv 2611.03196) is a different project, on Indian knowledge systems texts. Do not cite it.

### Temporal legal QA elsewhere

- **Prior, Schultz, Grabmair**, "Asking For An Old Friend", ICAIL 2026 (arXiv 2605.23497). German statutes, 312 questions. Vanilla post-cutoff 24–40%; date-filtered RAG 83–87%.
- **Huang et al.**, "When Do LLMs Apply the Wrong Law?" (arXiv 2608.14610). Chinese Civil Code TALD-Bench, 51,956 judgments. Models exceed 0.70 on new law and fall below 0.25 on old law, yet probes show they know the versions. Temporal hints help (e.g. 0.092 to 0.436).
- **NitiBench+** (arXiv 2611.03576). Thai, 1,670 items. None of 53 legal benchmarks grades the version of the law; citation F1 misses the loss from reading the wrong version.
- **LexKairos** (arXiv 2608.09106). Chinese temporal legal benchmark, 9 sub-tasks.
- **Temporal Misgrounding / FiscalQA Pro**, Cymbler, Guez, Fabre, ICML 2026 AI4Law workshop (arXiv 2608.09393). French tax.
  - Parametric 3.0%; current-version RAG 2.7%; multi-version retriever 98.3%.
  - Question text gives away the article in 83.7% of questions.

### Indian legal NLP and QA benchmarks

- IL-TUR (ACL 2024, arXiv 2407.05399).
- IL-PCSR (EMNLP 2025; pre-transition data).
- ILSIC (EACL 2026 Findings, arXiv 2602.00881).
- PROSLEX (arXiv 2608.08830).
- "Are LLMs Court-Ready?" (arXiv 2510.17900).
- AILQA (arXiv 2607.18825).
- Legal Assist AI (arXiv 2505.22003; RAG over BNS/BNSS).
- Domain-partitioned hybrid RAG with a knowledge graph (Goel et al., arXiv 2602.23371).
- Falkor-IRAC (arXiv 2605.14665).

### Revision after generation and routing

- **RARR** (Gao et al., ACL 2023, DOI 10.18653/v1/2023.acl-long.910).
- **Adaptive-RAG** (Jeong et al., NAACL 2024, DOI 10.18653/v1/2024.naacl-long.389).
- **Self-RAG** (Asai et al., ICLR 2024, arXiv 2310.11511).
- **SR-RAG** (Wu et al., arXiv 2504.01018).

## Related-work outline (4 themes)

1. **Indian legal benchmarks and benchmark validity:** IL-TUR, IL-PCSR, ILSIC, PROSLEX, Court-Ready, AILQA, NitiBench+'s finding on version grading, question-leakage literature and FiscalQA's 83.7%, then our 147 of 378 echo finding.
2. **Stale law and temporal validity:** Statute Drift, sanhita, Dhara; Prior et al., Huang et al., LexKairos, NitiBench+, FiscalQA Pro. Shared finding: models know the new law but do not apply it.
3. **Legal RAG and correspondence-aware retrieval:** Legal Assist AI, domain-partitioned RAG, Dhara, Falkor-IRAC; date-aware retrieval (Prior et al., Cymbler et al.); Statute Drift's RAG table. LexAI is one more instance.
4. **Fixing the output, and routing:** RARR; sanhita (flags), Dhara verifier (drops); training and prompt fixes for contrast (Statute Drift LoRA and steering; sanhita LoRA). Our translator rewrites deterministically, with measured gains. Routing: Adaptive-RAG, Self-RAG, SR-RAG.
