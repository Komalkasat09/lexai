# Mock review 2 (28 Nov 2026): INDIACom version

A new agent, given only the compiled INDIACom PDF (5 pages) and INDIACom's public call for papers, reviewed it as an INDIACom reviewer. It did not see review 1. Verdict: **weak accept, 65/100** (review 1, on the earlier ICAIL draft: weak reject, 45/100). It checked about 25 numbers across abstract, tables and text; all reconciled except one undeclared denominator.

## Fixed in the paper
- Abstract overclaims ("none gets worse", "whenever", unclear "gains vanish") reworded; current-law glossed.
- **The index holds both codes** (570 IPC, 444 CrPC, 175 IEA sections), so "retrieval over the new codes alone" was wrong. Checked: for the 16 lost 2022 questions, 68 of 69 retrieved statute passages are new-code. Text now states that; the "index both codes" recommendation is softened to an untested suggestion.
- Partial relation defined; date reader described (English exact on all dated templates; Hindi year-only, 25 early-2024 Hindi questions undated, now a limitation); mapping templates' exclusion stated.
- HybridRAG specified (models, fusion, both codes in the index); reasoning effort; abstention switch; LexEval-India categories and strict/lenient rules defined; Holm scope stated.
- Recovery by relation and language (translation is uniform: 98.8 / 98.7 / 100%; English 95.9, Hindi 98.1), explaining the merged and Hindi gaps; the 188 unconverted answers split into 107 detector misses, 74 table–gold disagreements, 7 other.
- sanhita current task added; scenario test (23 / 10, p = 0.04); "under 1%" given its denominator (7 of 855); n = 42,750 stated in the rewrite/append section; the live E5 run described as unpaired; punishment co-occurrence called an upper bound.

## Still open
- Dhara baseline (running, plan E9).
- Substantive-correctness check: the advocates' sheet (E7, amended) is ready; even a small pilot before 7 Dec would answer the reviewer's top request for this track.
- Detection precision/recall on a hand-annotated sample.
