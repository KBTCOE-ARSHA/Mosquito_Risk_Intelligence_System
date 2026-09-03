# Phase 2.3 Code Review — Query Router

> Static code review conducted 2026-08-05. Reviewer: automated verification suite.

## Files Reviewed

| File | Lines | Purpose |
|------|------:|---------|
| `src/query_router.py` | ~195 | Rule-based query router |
| `tests/test_query_router.py` | ~114 | 24-case regression suite |
| `tests/test_query_router_comprehensive.py` | ~724 | Full verification suite (182 functional + 67 edge + integration + robustness + performance) |
| `reports/routing_report.md` | ~168 | Architecture & design rationale |
| `reports/routing_test_cases.md` | ~97 | Test case catalogue |

## Code Quality Assessment

### query_router.py — SCORE: 91/100

**Strengths:**

- **Single Responsibility.** The module does one thing — classifies user intent into three routes. No database access, no retrieval calls, no LLM calls.
- **Clean separation.** Three signal buckets (STRUCTURED_SIGNALS, KNOWLEDGE_SIGNALS, NEUTRAL_VOCAB) with a clear taxonomy documented in the module docstring and routing_report.md.
- **Type guard.** `route_query` accepts `Any` and returns `"rag"` for non-string inputs. No crash on `None`/`int`/`list`/`bool`.
- **Deterministic.** Same input always produces same output — no randomness, no LLM dependency, no network calls.
- **Well-documented.** Module docstring explains the three-bucket signal taxonomy, decision priority, and each helper's contract.
- **Low coupling.** Imports only `from __future__ import annotations` and `from typing import Any`. No dependency on any other project module.
- **Conservative default.** Unknown/ambiguous queries default to RAG, which is safe for a public-health system (LLM will refuse if context doesn't cover the query).

**Minor issues (non-blocking):**

- Substring matching (not regex) means `"ward"` matches `"reward"` and `"index"` matches `"indexing"`. In practice, domain queries don't trigger these collisions. Marked as a known limitation in routing_report.md.
- Bare 2-letter indices (`BI`, `HI`, `CI`) are excluded from signals to avoid substring collisions with `"biology"`, `"this"`, `"highest"`. Full forms (`"breteau index"`) are used instead. This is a documented trade-off.
- `NEUTRAL_VOCAB` is a documentation list only — it isn't referenced by any function. No dead code, but could be removed if docs are preferred in routing_report.md. Kept because it documents the explicit decision to exclude domains nouns from routing.

### test_query_router.py — SCORE: 85/100

**Strengths:**

- Covers spec examples, definition overrides, pure RAG, pure structured, hybrid, and edge cases.
- Self-contained — no external test runner needed.
- Clear per-case rationale in test data.

**Minor issues:**

- Uses manual print-based assertions rather than `pytest`/`unittest`. Acceptable for a project without a test framework requirement.
- 24 cases only — the comprehensive suite extends coverage significantly.

### test_query_router_comprehensive.py — SCORE: 90/100

**Strengths:**

- 182 functional cases across 9 categories.
- 67 edge case tests (empty, whitespace, Hinglish, acronyms, typos, multi-question, SQL injection, special characters).
- Integration tests (determinism, zero-dependency checks, route validity).
- Performance benchmarks (avg latency, throughput, memory delta).
- Robustness tests (non-string types, Unicode, large inputs, control characters, 10K stress test).
- Branch coverage self-analysis.
- Self-modifying (tests expect graceful behavior, not crashes).

**Minor issues:**

- Unicode printing workaround for Windows cp1252 console. Not a code defect — a platform workaround.
- Suite takes ~0.08s to run — trivial.

## Separation of Concerns

| Concern | Location | Status |
|---------|----------|--------|
| Intent classification | `query_router.py` | Correct — single module |
| Signal definitions | Module-level constants | Clean, extensible |
| Routing logic | `route_query()`, `_is_pure_definition()`, `_is_hybrid_query()` | Well-factored |
| Database access | `db.py` (separate module) | No leakage |
| Retrieval | `hybrid_retriever.py`, `reranker.py` (separate) | No leakage |
| LLM calls | `llm.py` (separate, not imported) | No leakage |
| Pipeline orchestration | `main.py` (router called but not yet wired) | Correct boundary |

## SOLID Principles

- **S** (Single Responsibility): Router only classifies. No data access, no prompting, no generation.
- **O** (Open/Closed): Signal lists can be extended without modifying the decision algorithm.
- **L** (Liskov): N/A — no inheritance used.
- **I** (Interface Segregation): Single public function `route_query()` with one parameter.
- **D** (Dependency Inversion): No dependencies to invert — router depends on nothing.

## Error Handling

- Type guard on `route_query` input: non-strings return `"rag"` gracefully.
- Empty string: default to `"rag"`.
- No try/except needed within router logic — keyword matching cannot throw.
- Non-ASCII input (Devanagari, CJK): handled correctly by `str.lower()` and `str.startswith()`.
- No logging (by design — zero-setup module; logging belongs at the pipeline level).

## Security

- No eval, exec, pickle, or dynamic code execution.
- No file I/O.
- No network calls.
- No secrets/credentials.
- SQL injection strings in input: harmless — they are matched as keywords and route harmlessly. The router never executes SQL.
- XSS strings in input: harmless — router is a pure string classifier.

## Dead / Duplicate Code

- `NEUTRAL_VOCAB` is unreferenced by functions but serves as documentation for the explicit decision to exclude domain nouns. Not dead in the sense of "accidentally unused" — it documents a design choice.
- No duplicate logic. `_contains_any()` is reused by both `_is_pure_definition()` and `_is_hybrid_query()`.
- `DATA_MARKERS` and `STRUCTURED_SIGNALS` overlap — deliberate: DATA_MARKERS is the subset used to reject "What is <data term>?" as definitions.

## Performance

- O(n*k) where n = query length, k = total keyword count (~150 keywords).
- No allocations beyond the lowercased copy of the input string.
- Measured throughput: ~197K queries/sec on a single core. Negligible overhead.

## Verdict

**The router is clean, well-structured, and fit for purpose as a governed prototype component.** No critical bugs. No architectural violations. The design prioritizes clarity over cleverness — a rule engine with a transparent, auditable decision tree.
