# Routing Validation Report

**Date**: 2026-08-06 04:47:42 UTC

## Summary

- **Accuracy**: 92.1%
- **Correct**: 488/530
- **Misrouted**: 42

## Separation Verification

- Structured questions leaking to RAG: 0
- RAG questions leaking to Structured: 21

## Confusion Matrix

| Expected \ Actual | RAG | Structured | Hybrid |
|---|---|---|---|
| **rag** | 351 | 21 | 4 |
| **structured** | 0 | 126 | 0 |
| **hybrid** | 1 | 16 | 11 |

## Misrouted Questions (42 total)

- [rag→structured] How does altitude affect Aedes aegypti distribution?
- [rag→structured] What is the size comparison between Aedes and Culex?
- [rag→structured] What is the NCVBDC standard for high-risk wards?
- [rag→structured] How does NCVBDC direct house-to-house surveys?
- [rag→structured] How does NCVBDC coordinate with municipal bodies?
- [rag→structured] How does NCVBDC define a hotspot?
- [rag→structured] How is Breteau Index calculated?
- [rag→hybrid] Explain methodology for Container Index.
- [rag→structured] How to conduct a larval survey in urban areas?
- [rag→structured] What is the standard sample size for house index?
- [rag→structured] How to survey overhead tanks?
- [rag→structured] How to engage households during surveys?
- [rag→structured] How to survey scrap yards for larvae?
- [rag→structured] How to survey construction sites?
- [rag→structured] How to compare trap types for Aedes?
- [rag→structured] How to map adult mosquito distribution?
- [rag→structured] What House Index value triggers an epidemic alert?
- [rag→structured] At what Breteau Index should emergency response begin?
- [rag→structured] What pupal index indicates high transmission risk?
- [hybrid→structured] If case count in Ward 10 hits 50, what threshold is breached?
- [hybrid→structured] If adult density in Ward 15 > 5 MHD, what to do?
- [hybrid→structured] If Ward 20 shows HI > 5%, is it a hotspot?
- [hybrid→structured] If BI in Ward 25 > 50, what fogging is needed?
- [hybrid→structured] If Ward 30 has 3 consecutive months of high CI, what next?
- [rag→structured] What is the threshold for declaring a containment zone?
- [hybrid→structured] If Ward 12 has CI > 20%, what source reduction is mandated?
- [hybrid→structured] If Ward 22 has positive cases, what radius to spray?
- [hybrid→structured] If Ward 28 hits epidemic thresholds, who is notified?
- [hybrid→rag] If Ward 14 has BI > 10 in winter, what does it mean?
- [rag→structured] How to establish a micro-containment zone?
