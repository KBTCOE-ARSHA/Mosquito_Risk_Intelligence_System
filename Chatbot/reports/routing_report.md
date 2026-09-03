# Routing Report — Query Router (Phase 2.3)

> Rule-based, no-LLM intent classifier that decides whether a question is
> answered from the **RAG** path (ChromaDB), the **Structured DB** path
> (SQLite hotspots), or **both** (hybrid).

## 1. Objective

Given a user question, return one of three routes:

| Route        | Source                                            | When                                       |
|--------------|---------------------------------------------------|--------------------------------------------|
| `rag`        | ChromaDB hybrid retrieval (BM25 + dense + rerank) | Definitions, biology, guidelines, control |
| `structured` | SQLite (`data/structured/hotspots.db`)            | Ward-level cases, indices, trends, months  |
| `hybrid`     | Both, merged before generation                    | Statistics + knowledge intertwined        |

Constraint: **no LLM is used for routing.** The decision is keyword/signal
based so it is deterministic, auditable, and zero-latency.

## 2. Signal taxonomy

The first iteration put domain nouns ("dengue", "mosquito", "breeding") in
the RAG keyword list. That misrouted almost every data query to `hybrid`,
because a phrase like "dengue cases in Ward 12" matched both the "dengue"
RAG signal and the "cases"/"ward" structured signals.

The fix splits terms into three buckets. Domain nouns that legitimately
appear in **both** paths are treated as **neutral** and do not bias the
route.

### 2.1 Structured signals (request DATA)

- **Counts:** `how many`, `number of`, `count`, `cases`, `reported`,
  `statistics`, `stats`, `numbers`, `figure`, `figures`
- **Geographic scoping:** `ward`, `wards`, `zone`, `zones`, `hotspot`,
  `hotspots`, `district`, `municipal`, `municipality`
- **Indices & surveys:** `larval index`, `house index`, `breteau index`,
  `container index`, `pupal index`, `survey`, `surveys`, `index`
- **Temporal scoping:** month names (except `may` — modal verb collision),
  `this/last month`, `this/last year`, `2024`-`2026`, `week`, `weeks`,
  `monthly`, `annual`
- **Comparisons / aggregations:** `highest`, `lowest`, `most`, `least`,
  `top`, `compared`, `comparison`, `compare`, `rank`, `ranking`, `total`,
  `trend`, `trends`, `increase`, `decreased`, `distribution`, `breakdown`

### 2.2 RAG strong signals (request KNOWLEDGE)

Explanatory or guidance-seeking phrases only — **not** domain nouns:

- **Definitional/explanatory:** `what is`, `what are`, `what's`, `define`,
  `definition`, `meaning`, `explain`, `describe`, `difference between`,
  `what does`, `which is`, `how does`, `how do`, `why`
- **Guidance-seeking:** `recommend`, `recommended`, `recommendation`,
  `advised`, `should be`, `prevention`, `treatment`, `dosage`, `dose`,
  `symptom`, `symptoms`, `guideline`, `protocol`, `policy`, `manual`,
  `indicated`, `contraindicated`

### 2.3 Neutral vocabulary (does NOT bias)

`dengue`, `malaria`, `mosquito`, `species`, `aedes`, `anopheles`, `culex`,
`larvae`, `breeding`, `habitat`, `biology`, `vector`, `transmission`,
`disease`, `control`, `measure`, `chemical`, `temephos`, `larvicide`,
`insecticide`, `fogging`, `spray`, `who`, `nvbdcp`, `government`, … listed
in `NEUTRAL_VOCAB` for documentation only.

## 3. Decision algorithm

Priority order (first match wins):

```
1. DEFINITION override  -> rag     # "What is BI?", "Define X", "What does X mean?"
2. HYBRID               -> hybrid  # strong-structured AND strong-RAG, not a definition
3. STRUCTURED           -> structured # strong-structured signal present
4. default              -> rag
```

### 3.1 Definition override

Pure definitional prefixes force RAG even when the question mentions a
statistic name, so "What is BI?" does not get pulled to the structured path
by the `breteau index` token:

- Prefixes: `what is `, `what are `, `what's `, `whats `, `define `,
  `meaning of `
- Patterns: `what does … mean`, `difference between …`

`explain` and `describe` are deliberately **not** override prefixes — they
stay as RAG-strong signals so a question like *"Explain why Ward 12 has the
most cases…"* can still route to `hybrid` (it needs both the data and the
explanation).

### 3.2 Hybrid detection

A query is hybrid when it carries **both** a strong structured signal and a
strong RAG signal and is **not** a pure definition. Example: *"What control
measures should be deployed in the top 3 dengue hotspot wards?"* —
`should be` (RAG) + `top`/`hotspot`/`wards` (structured).

## 4. Evaluation

`tests/test_query_router.py` runs 24 cases across 8 categories.

```
Results: 24/24 passed.
```

| Category              | Cases | Pass |
|-----------------------|------:|-----:|
| spec-definition       | 1     | 1/1  |
| spec-structured       | 1     | 1/1  |
| spec-rag              | 1     | 1/1  |
| spec-temporal         | 1     | 1/1  |
| definition-override   | 4     | 4/4  |
| rag-biology/guidelines| 5     | 5/5  |
| structured-*          | 5     | 5/5  |
| hybrid-*              | 3     | 3/3  |
| edge-*                | 3     | 3/3  |

Run:

```bash
python tests/test_query_router.py
```

## 5. Known limitations

- **Substring matching** keeps the router dependency-free and fast, but it
  means a token like `index` will also match `indexing`. In this domain the
  collision is benign; if false positives appear, switch to regex
  word-boundary matching.
- **Bare 2-letter indices** (`BI`, `HI`, `CI`) are not in the structured
  signal list because they collide with `biology`, `this`, `highest`, etc.
  Full forms (`breteau index`, `house index`, …) are used instead. The
  definition override still routes "What is BI?" to RAG.
- **`may`** is excluded from month tokens to avoid the modal-verb collision
  ("What may cause dengue?").
- **No LLM fallback.** A genuinely ambiguous query defaults to `rag`, which
  is the safe failure mode for a grounded public-health assistant (it will
  refuse rather than fabricate ward data).

## 6. Integration notes

`route_query` returns a string the orchestrator can switch on:

```python
from src.query_router import route_query

route = route_query(question)
if route == "structured":
    df = query_db(SQL_FOR_HOTSPOTS)
elif route == "rag":
    result = rag_pipeline.answer(question)
else:  # hybrid
    df = query_db(SQL_FOR_HOTSPOTS)
    result = rag_pipeline.answer(question, extra_context=df)
```

The router is the entry point called by `src/main.py` before dispatching to
either path (see `TASKS.md` — pending wiring).

## 7. Files

| File                          | Purpose                                  |
|-------------------------------|------------------------------------------|
| `src/query_router.py`         | Router implementation (this report's subject) |
| `tests/test_query_router.py`  | 24-case validation suite                 |
| `reports/routing_test_cases.md` | Catalogue of test cases and expected routes |
| `reports/routing_report.md`   | This document                            |
