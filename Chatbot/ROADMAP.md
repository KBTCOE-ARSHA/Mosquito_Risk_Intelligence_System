# Roadmap

- Phase 1: Modular Retrieval Pipeline [COMPLETED]
- Phase 2: Local LLM Grounding & Audit [COMPLETED]
- Phase 3: Rule-based Query Routing & Structured SQL Path [COMPLETED]
- Phase 3.4: Evaluation & Observability Framework [COMPLETED]
- Phase 4: Field UI & FastAPI Wrapper [COMPLETED]
- Phase 5: On-Device Model Fine-Tuning [FUTURE REVISIT]
- Phase 5.1: Demo GIS View — synthetic schematic geometry [COMPLETED]
- Phase 5.2: Provenance & Answer Integrity [COMPLETED]
- Phase 5.5: Authoritative NMC GIS Proof of Concept [BLOCKED — external]
- Phase 7: Citizen reports, human review, hotspot candidates, operational hotspots and GIS [COMPLETED]
- Prototype stabilization and governed retrieval [see the historical phase ledger in TASKS.md]
- Deployment reliability [local fixes tested 13 December 2026]
- Browser health and session deadlines [verified locally]
- Localized error handling and target-host deployment [open]

See [current deployment tasks](TASKS.md#remaining-work) and [verification results](TEST_RESULTS.md).

`TASKS.md` is the authoritative task ledger; this file is a phase summary only.

Phase 5.1 ships schematic demo tiles only. It is **not** NMC ward geometry and does not
advance Phase 5.5 (see `dataset/gis/README.md`).

Phase 5.5 is defined in `dataset/knowledge/Government/README.md` §7 and is unchanged here.
It stays blocked until NMC confirms the delimitation, supplies ward geometry, answers
licensing in writing, a GIS toolchain is installed, and authoritative surveillance data is
obtained. **None of that has happened**: no NMC data has been acquired, no authorization
has been received, and the request letter is still an unsent draft.
