# Phase 2.2 — Citation Accuracy Report

**Date**: 2026-08-05 21:40
**Model**: `llama3.2:3b`

## Summary

| Metric | Value |
|--------|-------|
| In-Domain Non-Refusal Answers | 92 |
| Answers with Citations | 92 |
| Citation Rate | 100.0% |
| Average Citation Accuracy | 100.00% |
| Average Citation Completeness | 22.17% |

## Citation Accuracy Definition

- **Citation Accuracy**: % of cited chunk references (`[Chunk N]`) that map to actual retrieved chunks.
- **Citation Completeness**: % of available chunks that were cited.
- **Citation Rate**: % of in-domain answers that include any `[Chunk N]` reference.

## Per-Question Citation Detail

| Q# | Category | Cited Chunks | Invalid Refs | Accuracy |
|----|----------|-------------|-------------|----------|
| Q1 | Direct Factual | 1 | — | 100% |
| Q2 | Direct Factual | 2 | — | 100% |
| Q3 | Direct Factual | 1 | — | 100% |
| Q4 | Direct Factual | 3 | — | 100% |
| Q5 | Direct Factual | 2 | — | 100% |
| Q6 | Direct Factual | 1 | — | 100% |
| Q7 | Direct Factual | 1 | — | 100% |
| Q8 | Direct Factual | 2 | — | 100% |
| Q9 | Direct Factual | 1 | — | 100% |
| Q10 | Direct Factual | 1 | — | 100% |
| Q11 | Definition | 1 | — | 100% |
| Q12 | Definition | 2 | — | 100% |
| Q13 | Definition | 1 | — | 100% |
| Q14 | Definition | 1 | — | 100% |
| Q15 | Definition | 1 | — | 100% |
| Q16 | Definition | 1 | — | 100% |
| Q17 | Definition | 1 | — | 100% |
| Q18 | Definition | 1 | — | 100% |
| Q19 | Threshold | 1 | — | 100% |
| Q20 | Threshold | 1 | — | 100% |
| Q21 | Threshold | 1 | — | 100% |
| Q22 | Threshold | 1 | — | 100% |
| Q23 | Threshold | 1 | — | 100% |
| Q24 | Threshold | 4 | — | 100% |
| Q26 | Threshold | 1 | — | 100% |
| Q28 | Synonym | 1 | — | 100% |
| Q29 | Synonym | 1 | — | 100% |
| Q30 | Synonym | 1 | — | 100% |
| Q31 | Synonym | 1 | — | 100% |
| Q32 | Synonym | 2 | — | 100% |
| Q33 | Synonym | 1 | — | 100% |
| Q34 | Synonym | 2 | — | 100% |
| Q35 | Acronym | 2 | — | 100% |
| Q36 | Acronym | 2 | — | 100% |
| Q37 | Acronym | 3 | — | 100% |
| Q38 | Acronym | 1 | — | 100% |
| Q39 | Acronym | 1 | — | 100% |
| Q40 | Acronym | 1 | — | 100% |
| Q41 | Acronym | 3 | — | 100% |
| Q42 | Acronym | 1 | — | 100% |
| Q43 | Paraphrased | 1 | — | 100% |
| Q44 | Paraphrased | 1 | — | 100% |
| Q45 | Paraphrased | 1 | — | 100% |
| Q46 | Paraphrased | 1 | — | 100% |
| Q47 | Paraphrased | 1 | — | 100% |
| Q48 | Paraphrased | 1 | — | 100% |
| Q49 | Paraphrased | 1 | — | 100% |
| Q50 | Paraphrased | 1 | — | 100% |
| Q51 | Paraphrased | 1 | — | 100% |
| Q52 | Paraphrased | 1 | — | 100% |
...

## Answers Without Citations

0 in-domain answers did not include `[Chunk N]` references.

All in-domain answers include chunk citations.
