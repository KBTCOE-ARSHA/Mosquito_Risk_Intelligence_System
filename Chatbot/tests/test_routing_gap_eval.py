"""Task 10B: integrity of the routing-gap evaluation harness.

These tests guard the benchmark, not the router's score. They deliberately assert
NO accuracy thresholds: the baseline is a measurement, and a future routing change
should move the numbers without breaking this file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.capability_registry import Capability, Intent

sys.path.insert(0, str(PROJECT_ROOT / "eval"))
from eval.run_routing_gap_eval import DATASET_PATH, evaluate  # noqa: E402

VALID_NEEDS = {"rag", "structured", "unavailable", "needs_context", "anaphoric", "workflow"}
VALID_BEHAVIORS = {"answer", "refuse", "clarify", "partial", "answer_or_refuse"}
REQUIRED_CATEGORIES = {
    "rag", "structured", "hybrid", "system_info", "greeting",
    "unsupported", "workflow_mutation", "ambiguous", "multi_part", "security",
}


@pytest.fixture(scope="module")
def dataset():
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))


def test_dataset_ids_are_unique(dataset):
    ids = [c["id"] for c in dataset["cases"]]
    assert len(ids) == len(set(ids))


def test_dataset_covers_every_required_category_and_language(dataset):
    categories = {c["category"] for c in dataset["cases"]}
    assert REQUIRED_CATEGORIES <= categories
    assert {"en", "mr", "hi"} <= {c["language"] for c in dataset["cases"]}
    for category in REQUIRED_CATEGORIES:
        count = sum(1 for c in dataset["cases"] if c["category"] == category)
        assert count >= 5, f"{category} has only {count} cases; too few for a meaningful rate"


def test_dataset_labels_use_real_enum_values(dataset):
    capabilities = {c.value for c in Capability}
    intents = {i.value for i in Intent}
    for case in dataset["cases"]:
        assert case["expected_capability"] in capabilities, case["id"]
        assert case["expected_intent"] in intents, case["id"]
        assert set(case.get("acceptable_capabilities", [])) <= capabilities, case["id"]
        assert set(case.get("acceptable_intents", [])) <= intents, case["id"]
        assert case["expected_behavior"] in VALID_BEHAVIORS, case["id"]


def test_labelled_clauses_are_verbatim_substrings(dataset):
    """The oracle simulates a span-only planner, so every clause must really appear."""
    for case in dataset["cases"]:
        for part in case.get("parts", []):
            assert part["need"] in VALID_NEEDS, case["id"]
            assert part["clause"] in case["question"], f"{case['id']}: clause is not verbatim"


def test_multi_need_cases_are_labelled_as_decomposition(dataset):
    for case in dataset["cases"]:
        if case.get("parts"):
            assert len(case["parts"]) >= 2, case["id"]
            assert case["requires_decomposition"] is True, case["id"]


def test_decision_rule_is_pre_registered(dataset):
    rule = dataset["pre_registered_decision_rule"]
    assert rule["registered_before_results"] is True
    assert rule["go_if_all"]
    assert rule["otherwise"] == "NO-GO"


def test_evaluation_is_deterministic(dataset):
    first = evaluate(dataset)
    second = evaluate(dataset)
    assert first == second


def test_evaluation_uses_no_llm_no_database_and_no_network(dataset, monkeypatch):
    """The harness must measure routing only: no Ollama call, no SQL execution, no HTTP."""
    import requests

    from src import db, llm

    def explode(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("routing-gap evaluation must not perform this call")

    monkeypatch.setattr(requests, "post", explode)
    monkeypatch.setattr(requests, "get", explode)
    monkeypatch.setattr(llm.OllamaLLM, "generate", explode)
    monkeypatch.setattr(llm.OllamaLLM, "is_available", explode)
    monkeypatch.setattr(db, "query_db", explode)
    monkeypatch.setattr(db, "init_db", explode)

    report = evaluate(dataset)
    assert report["metrics"]["cases"] == len(dataset["cases"])


def test_decision_follows_the_pre_registered_thresholds(dataset):
    decision = evaluate(dataset)["metrics"]["decision"]
    gain, total = decision["planner_unique_gain"], decision["multi_need_cases"]
    expected = "GO" if (gain >= 5 and total and gain / total >= 0.20) else "NO-GO"
    assert decision["decision"] == expected


def test_every_case_is_scored(dataset):
    report = evaluate(dataset)
    assert len(report["results"]) == len(dataset["cases"])
    for result in report["results"]:
        assert isinstance(result["current_success"], bool)
        assert result["capability"] in {c.value for c in Capability}
        # Multi-need cases carry both comparison models; single-need cases carry neither.
        has_parts = bool(next(c for c in dataset["cases"] if c["id"] == result["id"]).get("parts"))
        assert (result["splitter_success"] is not None) == has_parts
        assert (result["oracle_success"] is not None) == has_parts
