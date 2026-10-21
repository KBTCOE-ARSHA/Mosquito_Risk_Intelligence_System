"""Reproducible EN/HI/MR routing evaluation using the actual pipeline entry point.

Offline mode observes the request immediately before handler execution. It does
not claim to evaluate retrieval or model wording and never calls a model/network.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CASES = Path(__file__).with_name("multilingual_contract_cases.json")


def cases():
    data = json.loads(CASES.read_text(encoding="utf-8"))
    return [dict(group, id=f"{group['id']}_{language}", language=language, question=question)
            for group in data["groups"] for language, question in group["questions"].items()]


def evaluate_routing(case):
    from src.application_help import classify_application_help
    from src.capability_routing import CapabilityRouter
    from src.main import RAGPipeline, map_sql_intent, validate_sql_intent, StructuredIntentError
    from src.multilingual import detect_language

    captured = []

    def observe(request):
        captured.append(request)
        return SimpleNamespace(capability=request.capability, evidence=(), response_payload={})

    pipeline = RAGPipeline.__new__(RAGPipeline)
    pipeline.llm = SimpleNamespace(is_available=lambda: False)
    pipeline.capability_router = CapabilityRouter()
    pipeline.orchestrator = SimpleNamespace(execute=observe)
    pipeline.answer(case["question"], language="auto")
    request = captured[0]
    actual = request.capability.value
    domain = ("application_help" if classify_application_help(request.raw_query) else "public_health")
    issues = []
    if actual != case["capability"]:
        issues.append("capability")
    if request.language != case["language"]:
        issues.append("language")
    if case.get("domain") and domain != case["domain"]:
        issues.append("corpus_domain")
    sql, params = None, None
    if actual == "STRUCTURED_SQL":
        try:
            sql, params = map_sql_intent(request.normalized_query)
            if not validate_sql_intent(request.normalized_query, sql, params)[0]:
                issues.append("sql_validation")
        except StructuredIntentError:
            issues.append("sql_mapping")
    return {"id": case["id"], "question": case["question"], "language": detect_language(case["question"]),
            "capability": actual, "expected_capability": case["capability"], "domain": domain,
            "search_query": request.search_query, "sql": sql, "params": params, "issues": issues}


def validate_live_contract(case, status, data, retrieved_evidence):
    """Check observable contracts; not a claim of complete linguistic/medical QA."""
    from src.application_help import document_domain
    from src.localized_answers import language_problem
    issues = []
    answer = str(data.get("answer") or "")
    metadata = data.get("metadata") or {}
    if status != 200 or not answer.strip():
        issues.append("HTTP/empty answer")
    if data.get("capability") != case["capability"]:
        issues.append("route mismatch")
    if metadata.get("language") != case["language"]:
        issues.append("language detection mismatch")
    if case["language"] != "en" and not re.search(r"[\u0900-\u097F]", answer):
        issues.append("English final prose")
    if case["capability"] == "STRUCTURED_SQL" and not re.search(r"synthetic|demo", answer, re.I):
        issues.append("synthetic disclosure missing")
    if case.get("domain"):
        if not any(item.get("source_kind") == "reference_document" for item in data.get("evidence", [])):
            issues.append("no authorized RAG document evidence")
        if any(document_domain(item.get("metadata")) != case["domain"] for item in retrieved_evidence):
            issues.append("cross-domain retrieval")
        if language_problem(answer, case["language"], case["question"]):
            issues.append("RAG final language contamination")
    if case["id"].startswith(("prevention_", "mixed_prevention_")) and metadata.get("answer_mode") == "grounded_insufficient":
        issues.append("unhelpful prevention refusal")
    if case['id'].startswith('report_help_') and 'submit citizen report' not in answer.casefold():
        issues.append('submission action missing or mistranslated')
    if case['id'].startswith('privacy_help_') and not (
            re.search(r'chat|चैट|चॅट|बातचीत|संभाषण', answer, re.I)
            and re.search(r'report|रिपोर्ट|अहवाल', answer, re.I)):
        issues.append('chat/report privacy distinction missing')
    if case['id'].startswith('review_help_') and not re.search(r'authori[sz]ed staff|अधिकृत कर्मचारी|अधिकृत कर्मचाऱ', answer, re.I):
        issues.append('authorized human review missing')
    if case['id'].startswith('general_') and (re.search(r'mosquito|मच्छर|डास', answer, re.I)
            or not re.search(r'plant|वनस्पती|वनस्पत|पौध|पेड़', answer, re.I)):
        issues.append('photosynthesis answer off topic')
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    rows = [evaluate_routing(case) for case in cases()]
    result = {"mode": "offline_routing_only", "cases": len(rows),
              "passed": sum(not row["issues"] for row in rows), "results": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Offline routing: {result['passed']}/{result['cases']}; output={args.output}")
    return int(result["passed"] != result["cases"])


if __name__ == "__main__":
    raise SystemExit(main())
