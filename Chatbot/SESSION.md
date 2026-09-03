# Current Session

Goal:
Closed Phase 5.2 (Provenance & Answer Integrity). Backend declares `data_provenance` for every
route, the UI consumes it instead of inferring from `metadata.route`, and multi-row hybrid
results receive deterministic bounded structured sections.

Constraints:
- Never modify retrieval/embedding logic without flagging it first.
- Keep documentation token-compact.
- Ward figures stay synthetic/demo data; nothing may be presented as NMC surveillance.

Success Criteria:
- 297 passed, 1 skipped, 0 failed, 0 errors (`--basetemp=.pytest_temp/p52_task3`).
- Structured/hybrid responses cannot omit provenance; route alone cannot label an answer demo.
- Multi-row hybrid answers keep exact DB values with `_ensure_structured_facts()` protection.

Next:
- Deferred items in `TASKS.md`. Phase 5.5 (authoritative NMC GIS) stays blocked externally —
  no NMC data acquired, no authorization received.
