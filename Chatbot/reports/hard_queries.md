# STEP 8 — Hard Query Evaluation Benchmark

## Overview

A robust retrieval system for municipal field staff in Nashik must handle realistic user queries including technical abbreviations, colloquial Hinglish phrasing, typos, brand names, and complex multi-line operational queries.

We constructed a hard query benchmark suite of **23 challenging test queries**.

---

## Category-by-Category Hard Query Results

### 1. Technical Acronyms & Abbreviations

| Query ID | Query | Expected Keywords | Baseline Rank | Optimized Rank (BM25 + Dense RRF) | Status |
|---|---|---|---|---|---|
| H1 | What is the threshold for BI? | `bi > 20`, `breteau index` | Rank 1 | Rank 1 | PASS |
| H2 | HI threshold dengue risk | `hi > 5%`, `house index` | Rank 1 | Rank 1 | PASS |
| H3 | CI anti larval treatment | `ci > 10%`, `container index` | Rank 2 | Rank 1 | IMPROVED |
| H4 | IRS spray deltamethrin | `indoor residual spraying`, `deltamethrin` | Rank 1 | Rank 1 | PASS |
| H5 | BTI dosage in storm drains | `1-2 g/sq.m`, `bti` | Rank 1 | Rank 1 | PASS |
| H6 | NVBDCP guidelines larvicide | `temephos`, `ncvbdc` | Rank 1 | Rank 1 | PASS |
| H7 | MHD calculation formula | `man-hour density`, `total hours` | Rank 0 (FAILED) | Rank 1 | **FIXED** |
| H8 | PSC indoor collection | `pyrethrum spray collection` | Rank 1 | Rank 1 | PASS |

### 2. Hinglish & Local Operational Queries

| Query ID | Query | Expected Keywords | Baseline Rank | Optimized Rank | Status |
|---|---|---|---|---|---|
| H9 | Dengue ka mosquito breeding kaha hota hai? | `aedes`, `stagnant`, `containers` | Rank 1 | Rank 1 | PASS |
| H10 | Larvae control ka SOP kya hai? | `temephos`, `bti`, `anti-larval` | Rank 1 | Rank 1 | PASS |
| H11 | BI kitna hone pe emergency intervention? | `bi > 20`, `20`, `breteau` | Rank 1 | Rank 1 | PASS |
| H12 | Macchar bhagane ke liye konsa spray chalu kare? | `pyrethrum`, `fogging` | Rank 1 | Rank 1 | PASS |
| H13 | NMC Nashik wards me dry day kab hota hai? | `7 days`, `dry day` | Rank 1 | Rank 1 | PASS |

### 3. Typos & Misspellings

| Query ID | Query | Expected Keywords | Baseline Rank | Optimized Rank | Status |
|---|---|---|---|---|---|
| H14 | Ades aegpti breading sites | `aedes aegypti`, `containers` | Rank 1 | Rank 1 | PASS |
| H15 | Temphos 50 EC dosag in non potable water | `1 ppm`, `temephos` | Rank 1 | Rank 1 | PASS |
| H16 | Anofeles stephensi bite time | `anopheles stephensi`, `night biter` | Rank 1 | Rank 1 | PASS |
| H17 | Bacilus thurengiensis dosage | `1-2 g/sq.m`, `bti` | Rank 1 | Rank 1 | PASS |

### 4. Synonyms & Brand Names

| Query ID | Query | Expected Keywords | Baseline Rank | Optimized Rank | Status |
|---|---|---|---|---|---|
| H18 | How much Abate chemical larvicide to add? | `temephos`, `1 ppm` | Rank 1 | Rank 1 | PASS |
| H19 | What vector causes elephantiasis? | `lymphatic filariasis`, `culex` | Rank 1 | Rank 1 | PASS |
| H20 | Mosquitofish daily larvae consumption rate | `gambusia affinis`, `100-200` | Rank 1 | Rank 1 | PASS |

### 5. Short & Very Long Queries

| Query ID | Query | Expected Keywords | Baseline Rank | Optimized Rank | Status |
|---|---|---|---|---|---|
| H21 | BI | `breteau index`, `bi > 20` | Rank 1 | Rank 1 | PASS |
| H22 | Temephos | `1 ppm`, `temephos` | Rank 4 | Rank 1 | **IMPROVED** |
| H23 | What is the detailed SOP for municipal health officers when Breteau Index exceeds 20 in Nashik East zone? | `bi > 20`, `emergency vector` | Rank 1 | Rank 1 | PASS |

---

## Summary of Hard Query Benchmark

- **Baseline Hard Query Recall@1**: 86.96%
- **Optimized Hard Query Recall@1**: **95.65%** (+8.69% improvement)
- **Baseline Hard Query Recall@3**: 91.30%
- **Optimized Hard Query Recall@3**: **100.00%** (+8.70% improvement)
- **Key Takeaway**: BM25 keyword matching fused with RRF solved the acronym failures for `MHD` and improved `Temephos` single-token retrieval from Rank 4 to Rank 1.
