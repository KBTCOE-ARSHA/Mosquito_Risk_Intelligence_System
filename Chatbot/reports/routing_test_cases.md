# Routing Test Cases — Query Router (Phase 2.3)

Catalogue of 24 test cases exercised by `tests/test_query_router.py`.
Each case lists the query, the expected route, the category, and the
rationale for the expected decision.

## Reference legend

| Route        | Meaning                                                       |
|--------------|---------------------------------------------------------------|
| `rag`        | Unstructured path — ChromaDB hybrid retrieval (biology/guidelines) |
| `structured` | SQLite path — ward hotspot statistics / cases / indices        |
| `hybrid`     | Both paths merged — statistics + knowledge needed together    |

---

## 1. Task reference examples (Phase 2.3 spec)

| # | Query                                              | Expected    | Category          | Rationale                                                |
|---|----------------------------------------------------|-------------|-------------------|----------------------------------------------------------|
| 1 | What is BI?                                        | `rag`       | spec-definition   | Definition of an index, not a stats lookup.              |
| 2 | How many dengue cases were reported in Ward 12?    | `structured`| spec-structured   | Explicit case count + ward scoping.                      |
| 3 | What is the dosage of Temephos?                    | `rag`       | spec-rag          | Dosage/larvicide guidance from knowledge base.          |
| 4 | Show mosquito hotspots for July.                   | `structured`| spec-temporal     | Hotspot listing scoped to a month.                       |

---

## 2. Definition overrides (statistics terms used definitionally)

These mention statistic names but ask for meaning, so the definition
override forces RAG.

| #  | Query                                                          | Expected | Category              | Rationale                          |
|----|----------------------------------------------------------------|----------|-----------------------|------------------------------------|
| 5  | What is the Breteau Index?                                     | `rag`    | definition-override   | Asks for meaning of BI.            |
| 6  | What does HI mean?                                             | `rag`    | definition-override   | Definition question.               |
| 7  | Define container index.                                        | `rag`    | definition-override   | `define` prefix.                   |
| 8  | What's the difference between House Index and Breteau Index?  | `rag`    | definition-override   | Definitional comparison.           |

---

## 3. Pure RAG (biology / guidelines / control)

| #  | Query                                                                      | Expected | Category        | Rationale                       |
|----|----------------------------------------------------------------------------|----------|-----------------|---------------------------------|
| 9  | What are the breeding habitats for Aedes aegypti mosquitoes?             | `rag`    | rag-biology     | Species + habitat knowledge.    |
| 10 | What chemical vector control measures are recommended for urban areas?   | `rag`    | rag-guidelines  | Control measure guidance.      |
| 11 | Explain the life cycle of Anopheles mosquitoes.                          | `rag`    | rag-biology     | Biology explanation.           |
| 12 | What are the symptoms of dengue fever?                                   | `rag`    | rag-disease     | Symptom knowledge.             |
| 13 | Which species transmits malaria?                                        | `rag`    | rag-biology     | Vector identification.         |

---

## 4. Pure structured (statistics / hotspots / temporal)

| #  | Query                                                                  | Expected    | Category               | Rationale                          |
|----|------------------------------------------------------------------------|-------------|------------------------|------------------------------------|
| 14 | Which ward in Nashik recorded the highest dengue cases last month?   | `structured`| structured-comparison | Highest + cases + ward + month.   |
| 15 | List all high-priority mosquito breeding hotspots identified in Ward 4. | `structured`| structured-hotspot    | Hotspot listing by ward.           |
| 16 | How many dengue cases were reported in Ward 7 this year?             | `structured`| structured-temporal   | Case count + ward + year.         |
| 17 | Show the larval index trend across all wards for 2025.               | `structured`| structured-trend     | Index trend over time.            |
| 18 | Compare dengue cases between Ward 3 and Ward 11.                     | `structured`| structured-comparison | Comparative counts.              |

---

## 5. Hybrid (knowledge + statistics together)

| #  | Query                                                                                  | Expected | Category                  | Rationale                              |
|----|----------------------------------------------------------------------------------------|----------|---------------------------|----------------------------------------|
| 19 | What control measures should be deployed in the top 3 dengue hotspot wards in Nashik? | `hybrid` | hybrid-control-stats      | Needs hotspot stats AND control guidance. |
| 20 | Which wards have the highest BI and what prevention is recommended there?            | `hybrid` | hybrid-index-prevention   | Index ranking + prevention guidance.   |
| 21 | Explain why Ward 12 has the most dengue cases and what vector control is advised.   | `hybrid` | hybrid-explain-advise     | Causal explanation needs stats + biology. |

---

## 6. Edge / regression cases

| #  | Query                     | Expected | Category     | Rationale                              |
|----|---------------------------|----------|--------------|----------------------------------------|
| 22 | *(empty string)*          | `rag`    | edge-empty   | Empty input defaults to RAG fallback.  |
| 23 | hello                     | `rag`    | edge-greeting| No signals -> RAG fallback.           |
| 24 | Tell me about mosquitoes. | `rag`    | edge-vague   | Vague biology query -> RAG.           |

---

## Run

```bash
python tests/test_query_router.py
```

Expected output:

```
Results: 24/24 passed.
All Query Router tests PASSED successfully!
```
