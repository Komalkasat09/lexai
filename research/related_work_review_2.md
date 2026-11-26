# Related-work review 2: citation correction and successor mapping

Read 26 Nov 2026 by a research agent (methods and results of each item). Notes for the paper; check numbers against the sources before citing.

## Ranked: closest to our idea (deterministic in-place translation of old-code citations)

1. **sanhita** (rishikeshn-eng, GitHub, 7–9 Nov 2026, MIT; unpublished).
   - Uses the NCRB table (via Dhara) to detect old-code citations in LLM answers.
   - Flags stale, omitted, nonexistent, carryover and temporal citations; lists every counterpart of a split or merge; a heuristic takes the date from years in the text.
   - Suggests new sections, or that integrators append them; **does not rewrite in place.**
   - 740-question benchmark (0 of 1,500 answers named the law in force); no RAG comparison; does not measure accuracy after correction.
2. **IPC2BNS-Verify** (MS-406, GitHub, Sep–Oct 2026; IEEE-format manuscript in the repo; unpublished).
   - A generate-then-verify RAG pipeline with a deterministic concordance (splits, consolidations, repeal tags), from "official gazetted publications", not named as NCRB.
   - Vetoes or abstains on repealed or nonexistent citations. v2 adds offence-date logic (Art. 20(1), BNSS s.531).
   - **Does not rewrite a closed-book answer.**
   - Evaluation is tiny (sets of 50–60 questions), self-reported and internally inconsistent; the generator models are not named.
   - https://github.com/MS-406/IPC2BNS-Verify
3. **indian-criminal-law-rag-agent** (Pratik2207, GitHub).
   - RAG with an official table (1,074 pairs) used at query time; a verifier flags old/new contradictions.
   - **Automatic repair of flagged citations and offence-date routing are listed as unchecked roadmap items.**
   - https://github.com/Pratik2207/indian-criminal-law-rag-agent
4. **Hu et al. 2025** (arXiv 2501.06521). Extracts statutes from LLM answers and replaces them with the most similar database statute. Similarity search, not succession; LLM-mediated; no time dimension; **offline training-data construction only** (the deployed model is fine-tuned).
5. **Vaquill citation-resolution API** (product blog, 2026). Marks renumbered or transferred sections with a pointer to the successor; US-only; does not rewrite LLM output; no evaluation.

## Other items read

| Work | What it does | Our idea? |
|---|---|---|
| Ovcharov, Citation Grounding (arXiv 2606.00898) | Ukrainian citation existence against a court-decision graph; temporal check defined but not implemented; DPO training | No |
| Shah et al., document currency (arXiv 2611.01311) | LLM judges vs a deterministic record lookup for replaced RFCs; flags only | Partly (lookup, date control) |
| LegalCiteBench (arXiv 2605.10186) | US case-citation recall; "correction" is done by the model under test | No |
| Alrajeh, GDPR/PDPL fabrication (arXiv 2607.11127) | Fabrication benchmark; recommends resolving articles before display but does not build it | No |
| Sycophants in the Courtroom (ACL 2026) | EU repeal relations; deference to perturbed context | No (motivation) |
| de Martim, Beyond Probabilistic Similarity (arXiv 2606.09724) | Position paper arguing for deterministic, bitemporal legal operations | No (motivation) |
| Cho et al., Swiss dependencies (SwissText 2026) | Static cross-reference graph of Swiss law | No |
| CiteFix (arXiv 2504.15629) | Re-points citation markers among retrieved chunks after generation | Partly (paradigm) |
| Mubeen et al. 2025 (HISI, DOI 10.1007/s42454-025-00086-8) | Plain RAG over IPC+BNS, prioritising BNS | No (baseline) |
| Prior et al. ICAIL 2026; FiscalQA Pro (2608.09393); TALD (2608.14610) | Date-filtered or version-aware retrieval, or hints | Partly (date axis; retrieval as remedy) |
| CLaw (arXiv 2509.21208), LawShift (NeurIPS 2025 D&B), LexKairos, NitiBench+, LegalSearch-R1 (arXiv 2605.25920), LawInForce-eCFR / AuthorityFirst-RAG (AACL 2026), LeKUBE | Diagnosis, version-aware retrieval or training remedies | No |

## What remains novel (agent's conclusion, agreed after reading both reviews)

No peer-reviewed or arXiv paper resolves LLM-cited IPC/CrPC/IEA provisions to BNS/BNSS/BSA at all. Two unpublished 2026 GitHub projects (sanhita, IPC2BNS-Verify) already implement detection against a correspondence table, with split, repeal, offence-date and nonexistent-section handling.

**Claim only:** an evaluated, deterministic, inference-time resolver that **rewrites** each old-code citation **in place** in a free-text answer, measured head to head against RAG on the same model and on external benchmarks with their own graders.

**Do not claim:** the table lookup, the flag categories, the date rule, or the IPC/BNS collision. Cite sanhita, IPC2BNS-Verify and the Pratik2207 repo (whose roadmap lists automatic repair as future work) as concurrent work.
