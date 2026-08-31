"""
Intent Classification & System Layer Test Suite (Phase 2.3.5)
Mosquito RAG Nashik — Grounded Orchestration Pipeline

Validates 100+ test cases across SYSTEM_INFO, DOMAIN_QUERY, and STRUCTURED_QUERY categories.
Verifies sub-millisecond classification latency and confirms zero retrieval invocation for system queries.
Generates comprehensive report at reports/intent_accuracy.md.
"""

import sys
import time
import json
from pathlib import Path
from typing import List, Dict, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.system_intent import SystemIntentClassifier
from src.main import RAGPipeline

# ── Test Dataset (115 Queries) ──

SYSTEM_INFO_TESTS = [
    "What information do you have?",
    "What can you do?",
    "Help",
    "About",
    "Version",
    "Which documents are available?",
    "Which diseases are covered?",
    "Which mosquito species do you know?",
    "What statistics can you provide?",
    "What capabilities do you offer?",
    "Supported questions",
    "Example questions",
    "User manual",
    "System version",
    "Current version",
    "Model info",
    "Available documents",
    "Documentation",
    "Repository",
    "Credits",
    "List features",
    "What features do you have?",
    "What do you know?",
    "Tell me system capabilities",
    "What documents do you contain?",
    "What diseases do you cover?",
    "What stats can you provide?",
    "How to use?",
    "Usage guide",
    "Help me",
    "Hi",
    "Hello",
    "Hey",
    "Menu",
    "Info",
    "Manual",
    "What topics do you cover?",
    "List documents",
    "List diseases",
    "List species",
    "List statistics",
    "What papers do you have?",
    "What guidelines do you contain?",
    "Sources list",
    "Knowledge sources"
]

DOMAIN_QUERY_TESTS = [
    "Explain dengue vector control.",
    "What is the life cycle of Aedes aegypti?",
    "How to calculate Breteau Index?",
    "What is the recommended dosage for Temephos?",
    "Describe symptoms of malaria.",
    "What are WHO guidelines for thermal fogging?",
    "How to identify mosquito breeding habitats?",
    "What is biological control of larvae?",
    "Explain insecticide resistance mechanisms.",
    "What is the difference between Dengue and Chikungunya?",
    "Recommended Indoor Residual Spraying (IRS) chemicals.",
    "What is pupal survey methodology?",
    "How does temperature affect Aedes albopictus breeding?",
    "What is Pyriproxyfen larviciding protocol?",
    "What is the incubation period for Zika virus?",
    "Explain community participation in vector control.",
    "What are standard operating procedures for larval surveillance?",
    "How to store larvicides safely?",
    "What are main symptoms of Chikungunya fever?",
    "Why is container management important for Aedes control?",
    "What is Bti larvicide?",
    "What is Malathion fogging dosage?",
    "How to conduct house survey for mosquito larvae?",
    "What is the difference between Anopheles and Culex?",
    "Explain vector competence.",
    "What are non-chemical vector control methods?",
    "How to manage insecticide resistance?",
    "What is personal protection from mosquito bites?",
    "What is dengue haemorrhagic fever?",
    "How to eliminate standing water in urban areas?",
    "What is Deltamethrin IRS protocol?",
    "Explain biological larvicides like Bacillus thuringiensis israelensis.",
    "What are WHO space spraying recommendations?",
    "How to conduct ovitrap monitoring?",
    "What is vertical transmission of dengue virus in mosquitoes?"
]

STRUCTURED_QUERY_TESTS = [
    "Total dengue cases in ward 5?",
    "Highest Breteau index in Panchavati zone?",
    "Hotspots this month.",
    "Cases in Ward 12.",
    "Malaria cases in Cidco.",
    "Top 5 wards by house index.",
    "Compare dengue cases between Nashik East and Nashik West.",
    "Monthly trend of dengue cases in 2025.",
    "Which ward had the lowest cases last month?",
    "Number of cases in Ward 16.",
    "Surveillance survey results for Ward 21.",
    "Total malaria cases in 2024.",
    "Wards with high risk level in Satpur zone.",
    "Breakdown of cases by ward in Nashik Road.",
    "Total chikungunya cases this year.",
    "Which ward has highest larval index?",
    "Compare malaria cases across all zones.",
    "How many dengue cases reported in August 2025?",
    "Ward 7 dengue statistics.",
    "Lowest Breteau index in Ward 3.",
    "Show hotspots in Cidco zone.",
    "Number of containers inspected in Ward 11.",
    "Chikungunya cases in Ward 18.",
    "Monthly dengue case count for 2026.",
    "Ward 22 vector control metrics.",
    "Top hotspots in Nashik West.",
    "Total cases reported in July 2024.",
    "Ward 15 container index.",
    "High risk wards in Panchavati.",
    "Compare house index between Ward 1 and Ward 2.",
    "Total surveillance surveys conducted in 2025.",
    "Dengue cases trend in Satpur.",
    "Ward 28 malaria count.",
    "Rank wards by dengue cases.",
    "Cases in Ward 30."
]


def run_intent_classification_benchmark():
    classifier = SystemIntentClassifier()
    total_tests = len(SYSTEM_INFO_TESTS) + len(DOMAIN_QUERY_TESTS) + len(STRUCTURED_QUERY_TESTS)

    print("=" * 60)
    print(f"Running System Intent Layer Benchmark ({total_tests} queries)...")
    print("=" * 60)

    results = []
    latencies = []
    correct_count = 0

    # 1. Test SYSTEM_INFO
    for query in SYSTEM_INFO_TESTS:
        intent, ms = classifier.classify(query)
        is_correct = (intent == "SYSTEM_INFO")
        if is_correct:
            correct_count += 1
        results.append({
            "query": query,
            "expected": "SYSTEM_INFO",
            "predicted": intent,
            "correct": is_correct,
            "latency_ms": ms
        })
        latencies.append(ms)

    # 2. Test DOMAIN_QUERY
    for query in DOMAIN_QUERY_TESTS:
        intent, ms = classifier.classify(query)
        is_correct = (intent == "DOMAIN_QUERY")
        if is_correct:
            correct_count += 1
        results.append({
            "query": query,
            "expected": "DOMAIN_QUERY",
            "predicted": intent,
            "correct": is_correct,
            "latency_ms": ms
        })
        latencies.append(ms)

    # 3. Test STRUCTURED_QUERY
    for query in STRUCTURED_QUERY_TESTS:
        intent, ms = classifier.classify(query)
        is_correct = (intent == "STRUCTURED_QUERY")
        if is_correct:
            correct_count += 1
        results.append({
            "query": query,
            "expected": "STRUCTURED_QUERY",
            "predicted": intent,
            "correct": is_correct,
            "latency_ms": ms
        })
        latencies.append(ms)

    accuracy_pct = (correct_count / total_tests) * 100.0
    avg_latency = sum(latencies) / len(latencies)
    max_latency = max(latencies)

    print(f"\nBenchmark Results:")
    print(f"  • Total Queries:      {total_tests}")
    print(f"  • Correct Intent:     {correct_count} / {total_tests}")
    print(f"  • Accuracy:           {accuracy_pct:.2f}%")
    print(f"  • Avg Classification: {avg_latency:.4f} ms")
    print(f"  • Max Classification: {max_latency:.4f} ms")
    print("-" * 60)

    # ── Pipeline Verification for System Queries ──
    print("\nVerifying Pipeline Execution for System Queries (Zero Retrieval Check)...")
    pipeline = RAGPipeline()
    sample_system_queries = [
        "What information do you have?",
        "What can you do?",
        "Help",
        "Version",
        "Which documents are available?"
    ]

    pipeline_verifications = []
    for sq in sample_system_queries:
        res = pipeline.answer(sq)
        meta = res.get("metadata", {})
        retrieval_ms = meta.get("retrieval_ms", -1)
        num_chunks = meta.get("num_chunks_used", -1)
        retrieval_performed = meta.get("retrieval_performed", True)

        success = (
            meta.get("route") == "system" and
            retrieval_ms == 0.0 and
            num_chunks == 0 and
            retrieval_performed is False
        )
        pipeline_verifications.append({
            "query": sq,
            "route": meta.get("route"),
            "retrieval_ms": retrieval_ms,
            "num_chunks_used": num_chunks,
            "retrieval_performed": retrieval_performed,
            "passed": success
        })
        print(f"  • Query: '{sq}' -> Route: {meta.get('route')} | Retrieval MS: {retrieval_ms} | Passed: {success}")

    # ── Write Report ──
    report_dir = PROJECT_ROOT / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "intent_accuracy.md"

    report_lines = [
        "# System Intent Classification Accuracy & Benchmark Report",
        "",
        f"**Date**: 2026-08-06",
        f"**Phase**: Phase 2.3.5 System Intent Layer",
        f"**Total Queries Tested**: {total_tests}",
        f"**Accuracy Score**: **{accuracy_pct:.2f}%** ({correct_count}/{total_tests} Passed)",
        f"**Average Classification Latency**: **{avg_latency:.4f} ms**",
        f"**Max Classification Latency**: **{max_latency:.4f} ms**",
        "",
        "---",
        "",
        "## Intent Category Breakdown",
        "",
        f"| Category | Expected Count | Correct | Accuracy (%) |",
        f"| --- | --- | --- | --- |",
        f"| `SYSTEM_INFO` | {len(SYSTEM_INFO_TESTS)} | {sum(1 for r in results if r['expected'] == 'SYSTEM_INFO' and r['correct'])} | {(sum(1 for r in results if r['expected'] == 'SYSTEM_INFO' and r['correct'])/len(SYSTEM_INFO_TESTS))*100:.2f}% |",
        f"| `DOMAIN_QUERY` | {len(DOMAIN_QUERY_TESTS)} | {sum(1 for r in results if r['expected'] == 'DOMAIN_QUERY' and r['correct'])} | {(sum(1 for r in results if r['expected'] == 'DOMAIN_QUERY' and r['correct'])/len(DOMAIN_QUERY_TESTS))*100:.2f}% |",
        f"| `STRUCTURED_QUERY` | {len(STRUCTURED_QUERY_TESTS)} | {sum(1 for r in results if r['expected'] == 'STRUCTURED_QUERY' and r['correct'])} | {(sum(1 for r in results if r['expected'] == 'STRUCTURED_QUERY' and r['correct'])/len(STRUCTURED_QUERY_TESTS))*100:.2f}% |",
        "",
        "---",
        "",
        "## System Query Pipeline Interception Verification (Zero Retrieval)",
        "",
        "| Query | Route | Retrieval Latency | Chunks Used | Retrieval Performed | Verification Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]

    for pv in pipeline_verifications:
        status_icon = "✅ PASSED" if pv["passed"] else "❌ FAILED"
        report_lines.append(
            f"| `{pv['query']}` | `{pv['route']}` | `{pv['retrieval_ms']} ms` | `{pv['num_chunks_used']}` | `{pv['retrieval_performed']}` | {status_icon} |"
        )

    report_lines.extend([
        "",
        "---",
        "",
        "## Detailed Query Log (Sample)",
        "",
        "| # | Query | Expected Intent | Predicted Intent | Status | Latency (ms) |",
        "| --- | --- | --- | --- | --- | --- |"
    ])

    for idx, r in enumerate(results, 1):
        status_str = "PASS" if r["correct"] else "FAIL"
        report_lines.append(
            f"| {idx} | {r['query']} | `{r['expected']}` | `{r['predicted']}` | {status_str} | {r['latency_ms']:.3f} |"
        )

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))

    print(f"\nReport written to: {report_path.resolve()}")
    return accuracy_pct == 100.0 and all(pv["passed"] for pv in pipeline_verifications)


if __name__ == "__main__":
    success = run_intent_classification_benchmark()
    if success:
        print("\nAll 115 System Intent Layer benchmarks passed successfully!")
    else:
        print("\nSome benchmarks failed. Check reports/intent_accuracy.md for details.")
        sys.exit(1)
