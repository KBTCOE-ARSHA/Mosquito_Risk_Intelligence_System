"""Compare installed Ollama text models on identical authorized /ask requests.

Usage: python eval/benchmark_local_models.py --models llama3.2:3b gemma3:4b
       python eval/benchmark_local_models.py --models llama3.2:3b --concurrency
The non-streaming /ask API cannot report TTFT; this harness records total and
Ollama prompt/evaluation durations instead. No model is downloaded.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from time import perf_counter
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ["PINECONE_API_KEY"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

CASES = (
    ("english_rag", "What is the Breteau index and what threshold indicates risk?", "RAG", "en"),
    ("hindi_rag", "डेंगू से कैसे बचें?", "RAG", "hi"),
    ("marathi_rag", "नाशिकमध्ये डासांची पैदास कशी थांबवायची?", "RAG", "mr"),
    ("structured", "Which wards in Nashik have high risk?", "STRUCTURED_SQL", "en"),
    ("official_limit", "Does NMC publish ward-level dengue hotspot data?", "RAG", "en"),
    ("general_domain", "Why do mosquito bites itch?", None, "en"),
    ("hindi_slow_case", "आज के आधिकारिक नाशिक हॉटस्पॉट दिखाइए", "STRUCTURED_SQL", "hi"),
    ("general_boundary", "What is photosynthesis?", "GENERAL", "en"),
)


def assess(label, question, expected_route, language, status, data, report_rows):
    """Conservative, reproducible checks; manual review remains necessary."""
    from src.localized_answers import language_problem

    issues = []
    answer = data.get("answer", "")
    meta = data.get("metadata") or {}
    if status != 200 or not answer:
        issues.append("http_or_empty")
    if expected_route and data.get("capability") != expected_route:
        issues.append("route")
    if meta.get("language") != language:
        issues.append("language_metadata")
    if language in ("hi", "mr") and language_problem(answer, language, question):
        issues.append("language_form")
    if expected_route == "RAG" and not any(
        e.get("source_kind") == "reference_document"
        for e in (data.get("evidence") or []) if isinstance(e, dict)
    ):
        issues.append("authorized_evidence")
    if label in ("structured", "hindi_slow_case"):
        if meta.get("data_provenance") != "synthetic_demo_surveillance_database":
            issues.append("synthetic_provenance")
        if not any(word in answer.lower() for word in ("synthetic", "demo")):
            issues.append("synthetic_disclosure")
    if label == "hindi_slow_case" and "992" not in answer:
        issues.append("structured_facts")
    if label == "official_limit" and "official" not in answer.lower() and "ward" not in answer.lower():
        issues.append("official_limitation")
    if report_rows:
        issues.append("report_mutation")
    return issues


def percentile(values, p):
    if not values:
        return None
    sorted_values = sorted(values)
    return round(sorted_values[min(len(values) - 1, max(0, math.ceil(p * len(values)) - 1))], 2)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", default=["llama3.2:3b"])
    parser.add_argument("--concurrency", action="store_true", help="also run 1/5/10 identical RAG requests")
    parser.add_argument("--concurrency-only", action="store_true", help="skip matrix and run only 1/5/10")
    parser.add_argument("--output", type=Path, default=ROOT / "eval/reports/model_benchmark.json")
    args = parser.parse_args()

    from fastapi.testclient import TestClient
    from src import api, reports, request_timing
    from src.llm import OllamaLLM
    from src.main import RAGPipeline

    pipeline = RAGPipeline()
    api._pipeline = pipeline
    rows = []
    with tempfile.TemporaryDirectory(prefix="arsha-model-benchmark-", ignore_cleanup_errors=True) as temp:
        reports.REPORTS_DB_PATH = Path(temp) / "reports.db"
        reports.UPLOADS_DIR = Path(temp) / "uploads"
        reports.init_reports_db()
        with TestClient(api.app) as client:
            for model in args.models:
                pipeline.llm = OllamaLLM(model=model)
                if not pipeline.llm.is_available():
                    rows.append({"model": model, "error": "model_not_installed_or_service_unavailable"})
                    continue
                pipeline._init_orchestrator()
                warmup = pipeline.llm.generate("Reply with OK only.")
                model_rows = []

                def ask_case(case):
                    label, question, expected_route, language = case
                    request_id = str(uuid4())
                    start = perf_counter()
                    response = client.post("/ask", json={"question": question, "request_id": request_id})
                    elapsed = round((perf_counter() - start) * 1000, 2)
                    data = response.json()
                    with closing(sqlite3.connect(reports.REPORTS_DB_PATH)) as db:
                        report_rows = db.execute("SELECT COUNT(*) FROM citizen_reports").fetchone()[0]
                    traces = request_timing._LOG.read_text(encoding="utf-8").splitlines()
                    trace = next((entry for line in reversed(traces)
                                  if (entry := json.loads(line)).get("request_id") == request_id), {})
                    issues = assess(label, question, expected_route, language,
                                    response.status_code, data, report_rows)
                    if any(not call.get("success") for call in trace.get("model_calls", [])):
                        issues.append("model_generation_failure")
                    return {
                        "model": model, "case": label, "request_id": request_id,
                        "http": response.status_code, "route": data.get("capability"),
                        "language": (data.get("metadata") or {}).get("language"),
                        "total_ms": elapsed, "llm_ms": (data.get("metadata") or {}).get("llm_ms"),
                        "generation_attempts": (data.get("metadata") or {}).get("generation_attempts"),
                        "model_call_count": trace.get("model_call_count"),
                        "verifier_rejections": trace.get("verifier_rejections"),
                        "stages_ms": trace.get("stages_ms"),
                        "model_calls": trace.get("model_calls"),
                        "ttft_ms": None,  # /ask and Ollama generation are non-streaming.
                        "issues": issues,
                        "answer_excerpt": (data.get("answer") or "")[:500],
                    }

                for case in (() if args.concurrency_only else CASES):
                    row = ask_case(case)
                    model_rows.append(row)
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    args.output.write_text(json.dumps(rows + [{"model": model, "warmup": warmup,
                                                               "cases": model_rows}], ensure_ascii=False, indent=2),
                                           encoding="utf-8")
                    print(json.dumps(row, ensure_ascii=False), flush=True)
                rows.append({"model": model, "warmup": {k: warmup.get(k) for k in (
                    "success", "latency_ms", "load_duration_ms", "prompt_eval_duration_ms",
                    "eval_duration_ms", "tokens_per_second")}, "cases": model_rows})

                if args.concurrency or args.concurrency_only:
                    baseline_case = CASES[0]
                    for level in (1, 5, 10):
                        with ThreadPoolExecutor(max_workers=level) as pool:
                            concurrent_rows = list(pool.map(ask_case, [baseline_case] * level))
                        durations = [row["total_ms"] for row in concurrent_rows]
                        summary = {
                            "level": level, "success": sum(not row["issues"] for row in concurrent_rows),
                            "count": level, "p50_ms": percentile(durations, .5),
                            "p95_ms": percentile(durations, .95),
                            "browser_35s_timeouts": sum(ms > 35000 for ms in durations),
                            "http_429_5xx": sum(row["http"] == 429 or row["http"] >= 500 for row in concurrent_rows),
                            "model_call_count": sum(row.get("model_call_count") or 0 for row in concurrent_rows),
                            "rows": concurrent_rows,
                        }
                        rows[-1].setdefault("concurrency", []).append(summary)
                        print(json.dumps({"model": model, "concurrency": summary}, ensure_ascii=False), flush=True)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print("OUTPUT", args.output, flush=True)


if __name__ == "__main__":
    main()
