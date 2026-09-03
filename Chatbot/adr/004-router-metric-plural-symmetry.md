# ADR 004: Router Metric Plural/Singular Symmetry (Phase 5.3.3)

## Status
Accepted

## Context

`src/query_router.py` and the structured intent extractor in `src/main.py` maintain
separate vocabularies for entomological metrics.

Phase 5.3 (task C1) taught the **extractor** to read singular and plural spellings of the
same metric. `_extract_entomological_columns()` builds its pattern from
`LARVAL_INDEX_COLUMNS` with `re.escape(phrase).replace("index", "ind(?:ex|ices)")`, so
`house index` and `house indices` resolve to the same column.

The **router** was never updated. `STRUCTURED_SIGNALS` listed only the singular phrases
(`"larval index"`, `"house index"`, `"breteau index"`, `"container index"`,
`"pupal index"`) plus a bare `"index"`. Because `_contains_any()` matches multi-word
signals as substrings and single words on word boundaries, `"indices"` matched nothing.

The two layers therefore disagreed, and the same question answered differently depending
on grammatical number:

| Query | Before |
|---|---|
| `container index in Cidco` | `structured` |
| `container indices in Cidco` | `rag` |
| `index in Panchavati` | `structured` |
| `indices in Panchavati` | `rag` |

The plural form left the structured path entirely and was answered from the guideline
corpus — or refused — instead of from the ward database. The extractor's plural support
was unreachable for any query whose only structured signal was the metric itself.

This was found by the post-Phase-5.2 strategic audit (finding A4). It never surfaced in
the golden benchmark because `eval/golden_dataset.json` contains no plural-metric case.

## Decision

Recognise the plural spelling of every supported metric phrase in the router, and derive
the plural list from the singular one so the two spellings cannot drift apart:

```python
METRIC_INDEX_PHRASES = (
    "larval index", "house index", "breteau index", "container index", "pupal index",
)

METRIC_SIGNALS = [
    *METRIC_INDEX_PHRASES,
    *(phrase.replace("index", "indices") for phrase in METRIC_INDEX_PHRASES),
    "index",
    "indices",
]
```

`METRIC_SIGNALS` is spliced into `STRUCTURED_SIGNALS` in place of the previous literal
entries. Nothing else changes.

### Why routing architecture is unchanged

This is a vocabulary correction, not a strategy change. Routing stays deterministic and
rule-based with no LLM involvement, and the documented priority order is untouched:

    type guard -> definition override -> hybrid -> structured -> rag

No new signal *class* is introduced, no priority is reordered, no fallback is altered, and
no threshold or scoring is added. A plural spelling now produces exactly the signal its
singular already produced, so every downstream decision behaves as it always has.

### Why bare `"indices"` is included

`"index"` has been a standalone structured signal since the router was written. Adding
`"indices"` does not widen matching beyond that existing level — it removes an asymmetry
inside it. Omitting it would leave `indices in Panchavati` routing differently from
`index in Panchavati`, which is the defect this ADR exists to close.

### Why unsupported metrics remain fail-closed

Routing decides *which path answers*, never *what the data means*. A query that reaches
the structured path still passes through `extract_structured_intent()`, which raises
`StructuredIntentError` for any request it cannot map to a whitelisted column, and through
`validate_sql_intent()`, which re-parses the generated SQL against the extracted intent
before execution. A plural spelling of an unsupported metric therefore fails closed at the
same boundary as its singular form — it simply now fails there instead of silently
becoming a RAG answer.

## Consequences

- Singular and plural metric queries route identically; regression tests assert the pairs.
- The router's metric vocabulary is generated from one tuple, so a future metric added to
  `METRIC_INDEX_PHRASES` gains its plural automatically.
- `tests/test_query_router_comprehensive.py` moves from 180/182 to 179/182. The newly
  failing case, `"Explain the concept of vector indices." -> expected rag`, is a stale
  expectation, not a regression: the singular `"Explain the concept of vector index."`
  already routed `hybrid` before this change, because `"explain"` is a knowledge signal and
  bare `"index"` was already a structured signal. The expectation only passed while the
  plural was broken. It is left untouched here, alongside the two pre-existing stale
  fogging expectations, for a separate authorised task.
- One divergence remains and was deliberately **not** fixed in this task, which was scoped
  to singular/plural symmetry: `LARVAL_INDEX_COLUMNS` maps `"larval density"` to
  `breteau_index`, but the router only treats `density` / `larval density` as structured
  when the query is exactly that phrase, so `larval density in Cidco` still routes to
  `rag`. See "Revisit".

## Alternatives considered

- **Import the extractor's `LARVAL_INDEX_COLUMNS` into the router.** Rejected: `src/main.py`
  imports `src/query_router.py`, so this creates a circular import. Sharing the vocabulary
  properly would need a third module — a refactor beyond the scope of a defect fix. The
  test suite asserts the two layers agree instead.
- **List plural phrases literally.** Rejected: reintroduces exactly the drift that caused
  this defect.
- **Regex-based signal matching (`ind(?:ex|ices)`) in the router.** Rejected: `_contains_any()`
  operates on literal keywords; introducing per-signal regexes would change the matching
  mechanism for every signal, which is an architecture change this ADR explicitly avoids.

## Revisit

- If `"larval density"` (or any other extractor phrase without an `index`/`indices` pair)
  should route structurally under a geographic or temporal scope.
- If the golden dataset is extended with plural and multilingual metric cases, which would
  let the benchmark catch this class of divergence directly.
- If the router and extractor vocabularies are ever unified into a shared module.
