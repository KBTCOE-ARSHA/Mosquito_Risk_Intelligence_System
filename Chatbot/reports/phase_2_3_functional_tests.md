# Phase 2.3 Functional Tests — Query Router

> 182 test cases across 10 categories. Route distribution: RAG=97, Structured=67, Hybrid=18.

## Summary

| Metric | Value |
|--------|-------|
| Total cases | 182 |
| Passed | 182 |
| Failed | 0 |
| **Accuracy** | **100.00%** |

## Category breakdown

### 1. Definitions (RAG) — 15/15

"What is BI?", "Define House Index.", "Meaning of larval index.", "What does pupal index mean?", "What's the difference between BI and HI?", "What is Integrated Vector Management?", etc. All correctly routed to RAG via definition override.

### 2. Species & Biology (RAG) — 15/15

"Describe the life cycle of Anopheles mosquitoes.", "Which mosquito species breeds in clean water?", "What is the flight range of Aedes albopictus?", "How do you identify Culex vs Aedes larvae?", etc. No structured signals present — default to RAG.

### 3. Diseases & Transmission (RAG) — 10/10

"What are the symptoms of dengue fever?", "How is chikungunya transmitted?", "Can dengue be transmitted from person to person?", "What is severe dengue and how is it diagnosed?". All pure knowledge queries → RAG.

### 4. Control & Guidelines (RAG) — 15/15

"What is the recommended dosage of Temephos?", "How should fogging be conducted in urban areas?", "What are WHO guidelines for larvicide application?", "What chemical vector control measures are recommended for urban areas?". All guidance-seeking → RAG.

### 5. Prevention (RAG) — 10/10

"How can dengue be prevented in residential areas?", "What personal protection measures are effective?", "What preventive measures are recommended during monsoon season?". All prevention → RAG.

### 6. Statistics & Cases (Structured) — 15/15

"How many dengue cases were reported in Ward 12?", "What was the total case count for Ward 3?", "Number of confirmed dengue cases in Zone 2.", "Total cases reported across all wards.". "how many" + "cases" + "ward" triggers structured path.

### 7. Hotspots & Wards (Structured) — 15/15

"Show mosquito hotspots for July.", "Which ward has the highest mosquito density?", "List all wards with Breteau Index above threshold.", "Municipal hotspot data for August.". Ward/zone + hotspot signals → structured.

### 8. Indices & Surveys (Structured) — 15/15

"What is the larval index in Ward 10?", "Show the House Index for all wards.", "Container index comparison across wards.", "Breteau Index breakdown for all zones.". Index + ward → structured.

N.B.: "What is the Breteau Index?" (without geographic/temporal scoping) correctly routes to RAG via definition override. "What is the Breteau Index this month?" correctly routes to structured because temporal scoping signals a data query.

### 9. Temporal / Trend / Comparisons (Structured) — 20/20

"Show the larval index trend across all wards for 2025.", "What is the trend of dengue cases in 2026?", "Compare dengue cases between Ward 3 and Ward 11.", "Rank wards by number of positive containers.".

### 10. Hybrid — 15/15

"What control measures should be deployed in the top 3 dengue hotspot wards?", "Which wards have the highest BI and what prevention is recommended there?", "Explain why Ward 12 has the most dengue cases and what vector control is advised.", "What is the recommended treatment for the ward with the highest cases?". All carry both structured AND knowledge signals.

### 11. Thresholds / Surveillance / OOD / Greetings — 37/37

Threshold questions without data scoping → RAG. Threshold questions with data scoping → Hybrid. OOD queries with ward/temporal tokens → Structured (acceptable routing; the downstream engine will find no matching data and the LLM will refuse). Greetings/empty → RAG.

## Key design decisions validated by tests

1. **"What is BI?"** → `rag` (definition override: short concept, no data/geo/temporal markers)
2. **"What is the Breteau Index this month?"** → `structured` (definition prefix but temporal scoping makes it a data query)
3. **"What is the total number of malaria cases?"** → `structured` (definition prefix but data markers in remainder)
4. **"What are the stats for dengue in Nashik this year?"** → `structured` ("stats" + "this year")
5. **Non-string inputs** → `rag` (type guard)

## Run

```bash
python tests/test_query_router_comprehensive.py
```
