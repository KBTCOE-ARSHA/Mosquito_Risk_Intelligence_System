"""
Test suite for Query Router (src/query_router.py) â€” Phase 2.3.

Covers:
  - Task reference examples (RAG / Database / Hybrid)
  - Definition overrides ("What is BI?")
  - Temporal / comparative structured queries
  - Edge cases (empty, ambiguous, OOD)
  - Regression cases from Phase 3
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.query_router import route_query


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Test cases: (query, expected_route, category, rationale)
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
TEST_CASES = [
    # â”€â”€ Task reference examples (Phase 2.3 spec) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    ("What is BI?", "rag", "spec-definition",
     "Definition of an index â†’ RAG, not a stats lookup."),
    ("How many dengue cases were reported in Ward 12?", "structured", "spec-structured",
     "Explicit case count + ward scoping â†’ SQLite path."),
    ("What is the dosage of Temephos?", "rag", "spec-rag",
     "Dosage/larvicide guidance â†’ RAG knowledge base."),
    ("Show mosquito hotspots for July.", "structured", "spec-temporal",
     "Hotspot listing scoped to a month â†’ structured query."),

    # â”€â”€ Definition overrides (statistics terms used definitionally) â”€â”€â”€â”€â”€
    ("What is the Breteau Index?", "rag", "definition-override", "Asks for meaning of BI â†’ RAG."),
    ("What does HI mean?", "rag", "definition-override", "Definition question â†’ RAG."),
    ("Define container index.", "rag", "definition-override", "Define prefix â†’ RAG."),
    ("What's the difference between House Index and Breteau Index?", "rag", "definition-override",
     "Definitional comparison â†’ RAG."),

    # â”€â”€ Pure RAG (biology / guidelines / control) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    ("What are the breeding habitats for Aedes aegypti mosquitoes?", "rag", "rag-biology", "Species + habitat â†’ RAG."),
    ("What chemical vector control measures are recommended for urban areas?", "rag", "rag-guidelines",
     "Control measure guidance â†’ RAG."),
    ("Explain the life cycle of Anopheles mosquitoes.", "rag", "rag-biology", "Biology explanation â†’ RAG."),
    ("What are the symptoms of dengue fever?", "rag", "rag-disease", "Symptom knowledge â†’ RAG."),
    ("Which species transmits malaria?", "rag", "rag-biology", "Vector identification â†’ RAG."),

    # â”€â”€ Pure structured (statistics / hotspots / temporal) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    ("Which ward in Nashik recorded the highest dengue cases last month?", "structured", "structured-comparison",
     "Highest + cases + ward + month â†’ SQLite."),
    ("List all high-priority mosquito breeding hotspots identified in Ward 4.", "structured", "structured-hotspot",
     "Hotspot listing by ward â†’ SQLite."),
    ("How many dengue cases were reported in Ward 7 this year?", "structured", "structured-temporal",
     "Case count + ward + year â†’ SQLite."),
    ("Show the larval index trend across all wards for 2025.", "structured", "structured-trend",
     "Index trend over time â†’ SQLite."),
    ("Compare dengue cases between Ward 3 and Ward 11.", "structured", "structured-comparison",
     "Comparative counts â†’ SQLite."),

    # â”€â”€ Hybrid (knowledge + statistics needed together) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    ("What control measures should be deployed in the top 3 dengue hotspot wards in Nashik?", "hybrid", "hybrid-control-stats",
     "Needs hotspot stats AND control guidance â†’ both paths."),
    ("Which wards have the highest BI and what prevention is recommended there?", "hybrid", "hybrid-index-prevention",
     "Index ranking + prevention guidance â†’ both paths."),
    ("Explain why Ward 12 has the most dengue cases and what vector control is advised.", "hybrid", "hybrid-explain-advise",
     "Causal explanation needs stats + biology â†’ both paths."),

    # â”€â”€ Edge / regression cases â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    ("", "rag", "edge-empty", "Empty input defaults to RAG (safe fallback)."),
    ("hello", "rag", "edge-greeting", "No signals â†’ RAG fallback."),
    ("Tell me about mosquitoes.", "rag", "edge-vague", "Vague biology query â†’ RAG."),
]


def test_query_router():
    """Run all routing test cases and report pass/fail per case."""
    print("Running Query Router Validation Tests (Phase 2.3)...\n" + "=" * 60)
    all_passed = True
    failures = []

    for query, expected, category, rationale in TEST_CASES:
        actual = route_query(query) if query else route_query(query)
        status = "PASSED" if actual == expected else "FAILED"
        if actual != expected:
            all_passed = False
            failures.append((query, expected, actual, category))
        display_query = query if query else "(empty)"
        print(f"[{status}] [{category}] Query: '{display_query}'")
        print(f"         Expected: {expected} | Actual: {actual}")
        print(f"         {rationale}\n")

    print("=" * 60)
    total = len(TEST_CASES)
    passed = total - len(failures)
    print(f"Results: {passed}/{total} passed.")

    if all_passed:
        print("All Query Router tests PASSED successfully!")
    else:
        print("Some Query Router tests FAILED. Review routing rules.")
        print("\nFailures:")
        for query, expected, actual, category in failures:
            print(f"  - [{category}] '{query}' -> expected {expected}, got {actual}")

    assert all_passed


# ──────────────────────────────────────────────────────────────────────────
# Metric plural/singular symmetry (Phase 5.3.3 — ADR 004)
#
# The structured extractor reads "house index" and "house indices" as the same
# metric. The router listed only singular phrases, so the plural form silently
# left the structured path. Routing must agree with the extractor.
# ──────────────────────────────────────────────────────────────────────────

METRIC_NUMBER_PAIRS = [
    ("container index in Cidco", "container indices in Cidco"),
    ("house index in Cidco", "house indices in Cidco"),
    ("larval index in Cidco", "larval indices in Cidco"),
    ("breteau index in Cidco", "breteau indices in Cidco"),
    ("pupal index in Cidco", "pupal indices in Cidco"),
    ("index in Panchavati", "indices in Panchavati"),
    ("Show the house index trend for 2025.", "Show the house indices trend for 2025."),
]


def test_singular_and_plural_metric_queries_route_identically():
    """Grammatical number must not change which path answers the question."""
    mismatches = [
        (singular, route_query(singular), plural, route_query(plural))
        for singular, plural in METRIC_NUMBER_PAIRS
        if route_query(singular) != route_query(plural)
    ]
    assert not mismatches, f"singular/plural routing diverged: {mismatches}"


def test_plural_metric_queries_reach_the_structured_path():
    """Symmetry alone is not enough — the scoped metric queries must be structured."""
    for _, plural in METRIC_NUMBER_PAIRS[:6]:
        assert route_query(plural) == "structured", f"{plural!r} left the structured path"


def test_definition_questions_stay_on_rag_in_both_numbers():
    """The definition override still outranks the metric signal, singular or plural."""
    assert route_query("What is the house index?") == "rag"
    assert route_query("What are the house indices?") == "rag"
    assert route_query("Define container index.") == "rag"
    assert route_query("Define container indices.") == "rag"


def test_plural_support_does_not_pull_unrelated_queries_into_structured():
    """No accidental structured routing for questions with no metric or data signal."""
    for query in (
        "What are the breeding sites of Aedes aegypti?",
        "How does WHO define vector control?",
        "Explain the life cycle of Anopheles mosquitoes.",
        "What is the dosage of Temephos?",
        "hello",
        "",
    ):
        assert route_query(query) == "rag", f"{query!r} should stay on the RAG path"


if __name__ == "__main__":
    success = test_query_router()
    sys.exit(0 if success else 1)
