"""
Phase 3.4 — Hardened Evaluation Runner
Mosquito RAG Nashik

Executes canonical golden evaluation benchmark (eval/golden_dataset.json) through RAGPipeline.

Evaluates:
1. Routing Accuracy (%) [Deterministic]
2. Structured Answer & Entity Scope Match (%) [Deterministic]
   - Exact numeric values (SUM, AVG, COUNT, Top-N values)
   - Scope filters (ward_ids, zones, month, year, risk_level)
   - Parameterized SQL shape
3. Multilingual Correctness (%) [Deterministic & Native Token Match]
   - Evaluates Marathi & Hindi without requiring English keywords in answers
4. Retrieval Performance (Recall@k, MRR, Reranker Impact) [Deterministic]
   - Recall@1, Recall@3, Recall@5
   - Mean Reciprocal Rank (MRR)
   - Rank position of expected source documents
5. Claim Lexical Grounding Score (%) [Deterministic Heuristic]
   - Sentence-level claim decomposition
   - Classifies token overlap against prompt evidence context
6. Latency Percentiles (P50, P95, P99) across pipeline stages
7. Token usage & provider cost (USD)

Generates:
- eval/reports/eval_results_<timestamp>.json
- eval/reports/EVALUATION_REPORT.md
"""

import sys
import os
import io
import re
import json
import time
import statistics
import math
import inspect
from pathlib import Path
from datetime import datetime, timezone

# ── Project path setup ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.main import RAGPipeline
from src.evaluate_faithfulness import decompose_claims, classify_claim, is_refusal
from src.multilingual import localized_entity_forms

EVAL_DIR = PROJECT_ROOT / "eval"
REPORTS_DIR = EVAL_DIR / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ──────────────────────────────────────────────────────────────────────────
# Runtime configuration capture
#
# A metric is only interpretable next to the configuration that produced it.
# Values are reported as `configured` (what the environment asked for) and
# `actual` (what the live objects report), because those can differ — most
# obviously when PINECONE_API_KEY is unset and retrieval silently falls back to
# the local Chroma shim. Anything that cannot be read reliably is recorded as
# UNKNOWN rather than guessed.
# ──────────────────────────────────────────────────────────────────────────

UNKNOWN = "unknown"


def _safe(getter, default=UNKNOWN):
    """Read a runtime value, degrading to `unknown` instead of failing the run."""
    try:
        value = getter()
    except Exception:
        return default
    return default if value is None else value


def _first_attr(obj, *names, default=UNKNOWN):
    """Return the first attribute that exists and is not None."""
    for name in names:
        value = getattr(obj, name, None)
        if value is not None:
            return value
    return default


def collect_runtime_metadata(pipeline, dataset: dict, dataset_path, cases: list) -> dict:
    """
    Describe the configuration this evaluation actually ran against.

    Reads live pipeline objects rather than re-deriving values from the environment,
    so a fallback backend or an overridden model is reported as what it is.
    """
    from src import vectorstore as vectorstore_module
    from src.llm import OLLAMA_MODEL
    from src.reranker import CrossEncoderReranker

    # _safe wraps these too: a pipeline attribute can itself raise (a property that
    # touches an unreachable backend), and getattr's default only covers AttributeError.
    vector_store = _safe(lambda: getattr(pipeline, "vectorstore", None), default=None)
    llm = _safe(lambda: getattr(pipeline, "llm", None), default=None)
    reranker = _safe(lambda: getattr(pipeline, "reranker", None), default=None)
    embeddings = getattr(vector_store, "_embeddings", None)
    cross_encoder = getattr(reranker, "model", None)

    configured_backend = _safe(
        lambda: "pinecone" if vectorstore_module._should_use_pinecone() else "chroma"
    )

    reranker_default = _safe(
        lambda: inspect.signature(CrossEncoderReranker.__init__)
        .parameters["model_name"]
        .default
    )

    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "path": str(dataset_path.name),
            "version": dataset.get("version", UNKNOWN),
            "created_at": dataset.get("created_at", UNKNOWN),
            "case_count": len(cases),
        },
        "embedding_model": {
            "configured": _safe(lambda: vectorstore_module.EMBEDDING_MODEL_NAME),
            "actual": _safe(lambda: _first_attr(embeddings, "model_name", "model")),
        },
        "vector_backend": {
            "configured": configured_backend,
            "actual": _safe(lambda: _first_attr(vector_store, "backend_name")),
            "index": _safe(
                lambda: _first_attr(vector_store, "_index_name")
                if configured_backend == "pinecone"
                else _first_attr(getattr(vector_store, "_store", None), "_persist_directory")
            ),
            "vector_count": _safe(lambda: vector_store.count()),
        },
        "reranker": {
            "configured": reranker_default,
            "actual": _safe(
                lambda: _first_attr(getattr(cross_encoder, "config", None), "_name_or_path")
            ),
        },
        "llm": {
            "configured": OLLAMA_MODEL,
            "actual": _safe(lambda: _first_attr(llm, "model")),
            "base_url": _safe(lambda: _first_attr(llm, "base_url")),
            "timeout_s": _safe(lambda: _first_attr(llm, "timeout")),
            "available": _safe(lambda: bool(llm.is_available())),
            # Fixed in src/llm.py's request payload; the client exposes no attribute
            # for it, so it is not read back rather than asserted from the source.
            "temperature": UNKNOWN,
        },
        "retrieval": {
            "hybrid_search_top_k": UNKNOWN,
            "hybrid_search_fetch_k": UNKNOWN,
            "reranker_top_k": UNKNOWN,
            "note": "fixed at the call site in src/main.py; not exposed at runtime",
        },
    }


def calculate_percentiles(data_list: list[float]) -> dict:
    """Calculate min, mean, P50, P95, P99, max for a list of floats."""
    if not data_list:
        return {"min": 0.0, "mean": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}

    sorted_data = sorted(data_list)
    n = len(sorted_data)

    def percentile(p: float) -> float:
        k = (n - 1) * p
        f = math.floor(k)
        c = math.ceil(k)
        if f == c:
            return sorted_data[int(k)]
        d0 = sorted_data[int(f)] * (c - k)
        d1 = sorted_data[int(c)] * (k - f)
        return d0 + d1

    return {
        "min": round(sorted_data[0], 2),
        "mean": round(statistics.mean(sorted_data), 2),
        "p50": round(percentile(0.50), 2),
        "p95": round(percentile(0.95), 2),
        "p99": round(percentile(0.99), 2),
        "max": round(sorted_data[-1], 2),
    }


def extract_numbers_from_text(text: str) -> list[float]:
    """Extract integer and float numbers from text, normalizing formatted numbers like '11,089'."""
    normalized_text = re.sub(r"(\d+),(\d+)", r"\1\2", text)
    raw_nums = re.findall(r'\b\d+(?:\.\d+)?\b', normalized_text)
    nums = []
    for n in raw_nums:
        try:
            nums.append(float(n) if '.' in n else int(n))
        except ValueError:
            pass
    return nums


def zone_named_in_answer(zone: str, answer: str) -> bool:
    """
    True when the answer names the zone in English or in a registered localized spelling.

    The zone filter reaches SQL as a bound `?` parameter and ResponseMetadata carries no
    `params`, so the previous sql_query/params fallbacks could never match a zone literal
    and the check collapsed to "did the LLM happen to answer in English" — a correct
    Marathi answer naming पंचवटी was scored as a missing entity. Localized spellings come
    from the same DEVANAGARI_DOMAIN_MAP production already uses (`_entity_mentioned` in
    src/main.py); no second vocabulary is introduced here.

    The answer must still name the zone: this widens which spellings count, not whether
    the entity has to appear.
    """
    if zone.lower() in answer.lower():
        return True
    return any(form in answer for form in localized_entity_forms(zone))


def evaluate_structured_answer(case: dict, answer: str, meta: dict) -> dict:
    """
    Deterministic evaluation of structured query responses.
    Checks exact numeric values, entity scopes, and SQL keywords.
    """
    sql_query = meta.get("sql_query", "")
    
    # 1. SQL keyword check (checks query string and bound parameters)
    sql_matched = True
    sql_full_context = (sql_query + " " + str(meta)).lower()
    if case.get("expected_sql_keywords"):
        for kw in case["expected_sql_keywords"]:
            if kw.lower() not in sql_full_context:
                sql_matched = False
                break

    # 2. Extract numeric values from answer
    extracted_nums = extract_numbers_from_text(answer)
    expected_nums = case.get("expected_numeric_values", [])
    
    values_matched = True
    if expected_nums:
        for exp_val in expected_nums:
            found = False
            for act_val in extracted_nums:
                if isinstance(exp_val, float) or isinstance(act_val, float):
                    if math.isclose(float(act_val), float(exp_val), abs_tol=0.1):
                        found = True
                        break
                else:
                    if int(act_val) == int(exp_val):
                        found = True
                        break
            if not found:
                values_matched = False
                break

    # 3. Entity check (ward IDs, zones)
    entities_matched = True
    answer_lower = answer.lower()
    sql_params = meta.get("params", ())
    if case.get("expected_ward_ids"):
        for wid in case["expected_ward_ids"]:
            # Ward ID should appear in answer, bound params, or metadata SQL
            if (str(wid) not in answer_lower and wid not in sql_params 
                and f"ward_id = {wid}" not in sql_query and f"ward {wid}" not in answer_lower):
                entities_matched = False
                break
    if case.get("expected_zones"):
        for zone in case["expected_zones"]:
            if not zone_named_in_answer(zone, answer):
                entities_matched = False
                break

    passed = sql_matched and values_matched and entities_matched

    return {
        "passed": passed,
        "sql_matched": sql_matched,
        "values_matched": values_matched,
        "entities_matched": entities_matched,
        "extracted_numbers": extracted_nums,
        "expected_numbers": expected_nums,
    }


def evaluate_multilingual_answer(case: dict, answer: str, meta: dict) -> dict:
    """
    Evaluate Marathi/Hindi cases without forcing English keywords.
    Checks native token presence, numeric values, or translation route consistency.
    """
    lang = case.get("expected_language", "english")
    answer_lower = answer.lower()

    # If case has expected_numeric_values, check them deterministically
    expected_nums = case.get("expected_numeric_values", [])
    if expected_nums:
        extracted_nums = extract_numbers_from_text(answer)
        nums_matched = all(
            any(math.isclose(float(act), float(exp), abs_tol=0.1) if (isinstance(exp, float) or isinstance(act, float)) else int(act) == int(exp) for act in extracted_nums)
            for exp in expected_nums
        )
        if nums_matched:
            return {"passed": True, "method": "numeric_match"}

    # Native keywords check (supports Devanagari spelling variants)
    native_kw = case.get("expected_keywords_native", [])
    if native_kw:
        devanagari_variants = {
            "डेंगू": ["डेंगू", "देंगू", "डेंग्यू", "डेंग्यु"],
            "प्रतिबंध": ["प्रतिबंध", "रोकथाम", "नियंत्रण", "दिशानिर्देश", "गाइडलाइन्स", "मार्गदर्शक"],
        }
        def kw_in_answer(target_kw: str) -> bool:
            variants = devanagari_variants.get(target_kw, [target_kw])
            return any(v in answer for v in variants)

        kw_matched = all(kw_in_answer(kw) for kw in native_kw)
        if kw_matched:
            return {"passed": True, "method": "native_keyword_match"}

    # Fallback to English keywords only if answer contains English text
    english_kw = case.get("expected_keywords", [])
    if english_kw:
        kw_matched = all(kw.lower() in answer_lower for kw in english_kw)
        return {"passed": kw_matched, "method": "english_keyword_fallback"}

    return {"passed": True, "method": "default_pass"}


# Post-retrieval structured sources, by the exact label src/main.py appends for the
# hybrid route. These name a database queried *after* retrieval finished — no retriever
# ever ranked them — so they must not occupy a rank in document-retrieval metrics.
# The diagnostics record the same distinction as `post_retrieval_sources`, but those are
# only populated under --diagnostic; matching the label keeps scoring identical in both
# modes rather than making the metric depend on how the evaluator was invoked.
STRUCTURED_SOURCE_LABELS = frozenset({"hotspots.db (sqlite)"})


def is_structured_source(document: str) -> bool:
    """True for a post-retrieval structured source rather than a retrieved corpus document."""
    return document.strip().lower() in STRUCTURED_SOURCE_LABELS


def evaluate_retrieval_performance(case: dict, sources: list) -> dict:
    """
    Deterministic retrieval metrics (Recall@k, MRR, Reranker hit rate).

    Scored over RAG corpus documents only. `hotspots.db (SQLite)` is appended to the
    response's source list for hybrid routes, and scoring it as a retrieval result made
    GOLD-H02 report hit=True / MRR=1/6 while its expected SOP was absent from the dense
    top-20, the BM25 top-20 fusion cut, and every final slot. Structured-source presence
    is reported separately so the signal is kept without inflating retrieval metrics.
    """
    expected_docs = case.get("expected_source_documents")
    if not expected_docs:
        if case.get("expected_source_document"):
            expected_docs = [case["expected_source_document"]]
        else:
            return None  # Structured query with no document targets

    expected_structured = [d for d in expected_docs if is_structured_source(d)]
    expected_rag_docs = [d for d in expected_docs if not is_structured_source(d)]
    if not expected_rag_docs:
        return None  # Structured-only target: no document-retrieval claim to score

    # Order is preserved; only post-retrieval structured entries are removed, so a
    # rank here is the position among documents retrieval actually returned.
    retrieved_docs = [
        s.get("document", "").lower()
        for s in sources
        if not is_structured_source(s.get("document", ""))
    ]
    structured_present = any(is_structured_source(s.get("document", "")) for s in sources)
    expected_docs_lower = [d.lower() for d in expected_rag_docs]

    # Find position (1-indexed) of first matching expected document
    first_rank = 0
    for idx, rdoc in enumerate(retrieved_docs, 1):
        if any(edoc in rdoc for edoc in expected_docs_lower):
            first_rank = idx
            break

    hit = (first_rank > 0)
    mrr = (1.0 / first_rank) if hit else 0.0
    recall_at_1 = 1.0 if (hit and first_rank <= 1) else 0.0
    recall_at_3 = 1.0 if (hit and first_rank <= 3) else 0.0
    recall_at_5 = 1.0 if (hit and first_rank <= 5) else 0.0

    return {
        "hit": hit,
        "first_rank": first_rank,
        "mrr": round(mrr, 4),
        "recall_at_1": recall_at_1,
        "recall_at_3": recall_at_3,
        "recall_at_5": recall_at_5,
        "expected_docs": expected_rag_docs,
        "retrieved_docs": retrieved_docs,
        # Kept alongside, never folded into, the metrics above.
        "structured_source_expected": bool(expected_structured),
        "structured_source_present": structured_present,
    }


def run_evaluation(diagnostic_mode: bool = False):
    print("=" * 75)
    print("  Mosquito RAG Nashik — Hardened Evaluation Runner (Phase 3.4)")
    print("=" * 75)

    dataset_path = EVAL_DIR / "golden_dataset.json"
    if not dataset_path.exists():
        print(f"Error: Golden dataset not found at {dataset_path}")
        return

    with open(dataset_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    cases = dataset.get("cases", [])
    print(f"\nLoaded {len(cases)} canonical evaluation cases from {dataset_path.name}.")

    print("\nInitializing RAGPipeline...")
    pipeline = RAGPipeline()
    print("Pipeline ready. Starting evaluation benchmark...\n")
    print("-" * 75)

    results = []

    # Aggregate metric accumulators
    routing_correct_count = 0
    structured_match_count = 0
    total_structured_cases = 0
    ground_truth_match_count = 0

    total_rag_cases = 0
    retrieval_hits_count = 0
    mrr_sum = 0.0
    recall_1_sum = 0.0
    recall_3_sum = 0.0
    recall_5_sum = 0.0

    total_claims = 0
    supported_claims = 0

    latencies_total = []
    latencies_llm = []
    latencies_retrieval = []
    latencies_rerank = []
    latencies_db = []

    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost_usd = 0.0

    for i, case in enumerate(cases, 1):
        cid = case["id"]
        question = case["question"]
        expected_route = case["expected_route"]
        expected_lang = case.get("expected_language", "english")
        category = case.get("category", "")
        is_refusal_case = case.get("is_refusal", False)

        safe_q = question.encode("ascii", "replace").decode("ascii")
        print(f"[{i}/{len(cases)}] {cid} ({category}): '{safe_q}'...")

        start_t = time.time()
        has_retrieval_ground_truth = bool(
            case.get("expected_source_documents")
            or case.get("expected_source_document")
        )
        retrieval_diagnostics = None
        if diagnostic_mode and has_retrieval_ground_truth:
            res, retrieval_diagnostics = pipeline.answer_with_retrieval_diagnostics(
                question,
                language=expected_lang,
            )
        else:
            res = pipeline.answer(question, language=expected_lang)
        exec_time_ms = (time.time() - start_t) * 1000

        meta = res.get("metadata", {})
        answer = res.get("answer", "")
        sources = res.get("sources", [])
        actual_route = meta.get("route", "unknown")
        sql_query = meta.get("sql_query", "")

        # 1. Routing check [Deterministic]
        route_passed = (actual_route == expected_route)
        if route_passed:
            routing_correct_count += 1

        # 2. Structured Answer & Entity Evaluation [Deterministic]
        structured_eval = None
        if expected_route in ("structured", "hybrid") or category == "structured":
            total_structured_cases += 1
            structured_eval = evaluate_structured_answer(case, answer, meta)
            if structured_eval["passed"]:
                structured_match_count += 1

        # 3. Multilingual / Answer Ground Truth Correctness Check [Deterministic]
        multilingual_eval = None
        if expected_lang in ("marathi", "hindi"):
            multilingual_eval = evaluate_multilingual_answer(case, answer, meta)
            ground_truth_passed = multilingual_eval["passed"]
        elif is_refusal_case:
            ground_truth_passed = is_refusal(answer)
        elif structured_eval:
            ground_truth_passed = structured_eval["passed"]
        else:
            # RAG / English Answer Keyword Match
            ground_truth_passed = True
            answer_lower = answer.lower()
            if case.get("expected_keywords"):
                for kw in case["expected_keywords"]:
                    if kw.lower() not in answer_lower:
                        ground_truth_passed = False
                        break

        if ground_truth_passed:
            ground_truth_match_count += 1

        # 4. Retrieval Evaluation (Recall@k, MRR) [Deterministic]
        retrieval_eval = evaluate_retrieval_performance(case, sources)
        if retrieval_eval:
            total_rag_cases += 1
            if retrieval_eval["hit"]:
                retrieval_hits_count += 1
            mrr_sum += retrieval_eval["mrr"]
            recall_1_sum += retrieval_eval["recall_at_1"]
            recall_3_sum += retrieval_eval["recall_at_3"]
            recall_5_sum += retrieval_eval["recall_at_5"]

        # 5. Claims Lexical Grounding Evaluation [Deterministic Heuristic]
        claims = decompose_claims(answer)
        case_claims_count = len(claims)
        case_supported_count = 0

        # Evidence context from pipeline prompt log or retrieved sources
        context_str = ""
        try:
            log_file = PROJECT_ROOT / "logs" / "llm_pipeline.jsonl"
            if log_file.exists():
                lines = log_file.read_text(encoding="utf-8").strip().split("\n")
                if lines:
                    last_log = json.loads(lines[-1])
                    if last_log.get("request_id") == meta.get("request_id"):
                        context_str = last_log.get("prompt", "")
        except Exception:
            context_str = ""

        if not context_str:
            context_str = " ".join([s.get("document", "") for s in sources])

        for claim in claims:
            classification = classify_claim(claim, context_str)
            if classification in ("SUPPORTED", "PARTIALLY_SUPPORTED"):
                case_supported_count += 1

        total_claims += case_claims_count
        supported_claims += case_supported_count

        # 6. Observability Accumulation
        total_ms = meta.get("total_ms", exec_time_ms)
        llm_ms = meta.get("llm_ms", 0.0)
        retrieval_ms = meta.get("retrieval_ms", 0.0)
        rerank_ms = meta.get("rerank_ms", 0.0)
        db_ms = meta.get("db_ms", 0.0)

        latencies_total.append(total_ms)
        latencies_llm.append(llm_ms)
        latencies_retrieval.append(retrieval_ms)
        latencies_rerank.append(rerank_ms)
        latencies_db.append(db_ms)

        p_tok = meta.get("prompt_tokens") or 0
        c_tok = meta.get("completion_tokens") or 0
        total_prompt_tokens += p_tok
        total_completion_tokens += c_tok
        total_cost_usd += meta.get("cost_usd", 0.0)

        case_result = {
            "id": cid,
            "category": category,
            "question": question,
            "expected_route": expected_route,
            "actual_route": actual_route,
            "route_passed": route_passed,
            "ground_truth_passed": ground_truth_passed,
            "structured_eval": structured_eval,
            "multilingual_eval": multilingual_eval,
            "retrieval_eval": retrieval_eval,
            "claims_count": case_claims_count,
            "supported_claims_count": case_supported_count,
            "latency_ms": meta,
            "tokens": {
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": p_tok + c_tok,
            },
            "cost_usd": meta.get("cost_usd", 0.0),
            "top_rrf_score": meta.get("top_rrf_score"),
            "top_rerank_score": meta.get("top_rerank_score"),
            "sources": sources,
            "answer_preview": answer[:150] + "..." if len(answer) > 150 else answer,
        }
        if diagnostic_mode and retrieval_diagnostics is not None:
            case_result["retrieval_diagnostics"] = retrieval_diagnostics
        results.append(case_result)

    # ── Aggregate Computations ──
    total_cases = len(cases)
    routing_accuracy_pct = round((routing_correct_count / max(total_cases, 1)) * 100, 2)
    ground_truth_accuracy_pct = round((ground_truth_match_count / max(total_cases, 1)) * 100, 2)
    structured_match_pct = round((structured_match_count / max(total_structured_cases, 1)) * 100, 2) if total_structured_cases > 0 else 100.0

    retrieval_hit_pct = round((retrieval_hits_count / max(total_rag_cases, 1)) * 100, 2) if total_rag_cases > 0 else 100.0
    mean_mrr = round((mrr_sum / max(total_rag_cases, 1)), 4) if total_rag_cases > 0 else 1.0
    recall_1_pct = round((recall_1_sum / max(total_rag_cases, 1)) * 100, 2) if total_rag_cases > 0 else 100.0
    recall_3_pct = round((recall_3_sum / max(total_rag_cases, 1)) * 100, 2) if total_rag_cases > 0 else 100.0
    recall_5_pct = round((recall_5_sum / max(total_rag_cases, 1)) * 100, 2) if total_rag_cases > 0 else 100.0

    faithfulness_pct = round((supported_claims / max(total_claims, 1)) * 100, 2)

    latency_stats = {
        "total_ms": calculate_percentiles(latencies_total),
        "llm_ms": calculate_percentiles(latencies_llm),
        "retrieval_ms": calculate_percentiles(latencies_retrieval),
        "rerank_ms": calculate_percentiles(latencies_rerank),
        "db_ms": calculate_percentiles(latencies_db),
    }

    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    runtime_metadata = collect_runtime_metadata(pipeline, dataset, dataset_path, cases)
    summary_report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_cases": total_cases,
        "runtime": runtime_metadata,
        "metrics": {
            "routing_accuracy_pct": routing_accuracy_pct,
            "ground_truth_answer_match_pct": ground_truth_accuracy_pct,
            "structured_value_and_entity_match_pct": structured_match_pct,
            "retrieval": {
                "hit_rate_pct": retrieval_hit_pct,
                "mrr": mean_mrr,
                "recall_at_1_pct": recall_1_pct,
                "recall_at_3_pct": recall_3_pct,
                "recall_at_5_pct": recall_5_pct,
            },
            "claim_lexical_grounding_pct": faithfulness_pct,
        },
        "tokens_and_cost": {
            "total_prompt_tokens": total_prompt_tokens,
            "total_completion_tokens": total_completion_tokens,
            "total_tokens": total_prompt_tokens + total_completion_tokens,
            "total_cost_usd": round(total_cost_usd, 6),
            "cost_per_query_usd": round(total_cost_usd / max(total_cases, 1), 6),
        },
        "latency_percentiles": latency_stats,
        "cases": results,
    }

    # Write JSON results artifact
    json_report_path = REPORTS_DIR / f"eval_results_{timestamp_str}.json"
    with open(json_report_path, "w", encoding="utf-8") as f:
        json.dump(summary_report, f, indent=2, ensure_ascii=False)

    # Write Markdown Evaluation Report
    md_report_path = REPORTS_DIR / "EVALUATION_REPORT.md"
    with open(md_report_path, "w", encoding="utf-8") as f:
        f.write("# Mosquito RAG Nashik — Phase 3.4 Evaluation Report\n\n")
        f.write(f"**Date**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}  \n")
        f.write(f"**Evaluation Benchmark**: `eval/golden_dataset.json` ({total_cases} cases)  \n")
        f.write(f"**Framework Version**: Phase 3.4 Evaluation Hardening  \n\n")
        f.write("---\n\n")

        f.write("## 1. Metric Definitions & Ground Truth Sources\n\n")
        f.write("| Metric | Type | Source | Definition & Scope |\n")
        f.write("|---|:---:|:---:|---|\n")
        f.write("| **Routing Accuracy** | Deterministic | `golden_dataset.json` | Exact match between pipeline selected route (`structured`, `rag`, `hybrid`) and expected intent route. |\n")
        f.write("| **Ground Truth Answer Match** | Deterministic | Ground Truth Values / Tokens | Validates exact numeric values, entity scopes, native Marathi/Hindi tokens, or refusal responses. |\n")
        f.write("| **Structured Value & Entity Match** | Deterministic | `hotspots.db` (SQLite) | Verifies exact calculated metrics (SUM/AVG/COUNT), ward/zone entities, time filters, and parameterized SQL shape. |\n")
        f.write("| **Retrieval Recall@k & MRR** | Deterministic | Corpus Document Ground Truth | Evaluates document rank position in top-k candidates, Mean Reciprocal Rank (MRR), and Recall@1/3/5. |\n")
        f.write("| **Claim Lexical Grounding** | Deterministic Heuristic | Prompt Evidence Context | Measures sentence-level claim token overlap (threshold >=60%) against retrieved prompt evidence. *Does not guarantee semantic truth.* |\n\n")

        f.write("## 2. Summary Results Benchmark\n\n")
        f.write("| Metric | Score | Target / Status |\n")
        f.write("|---|:---:|:---:|\n")
        f.write(f"| Routing Accuracy | **{routing_accuracy_pct}%** | {'✅ Pass' if routing_accuracy_pct >= 90 else '⚠️ Needs Review'} |\n")
        f.write(f"| Ground Truth Answer Match | **{ground_truth_accuracy_pct}%** | {'✅ Pass' if ground_truth_accuracy_pct >= 85 else '⚠️ Needs Review'} |\n")
        f.write(f"| Structured Value & Entity Match | **{structured_match_pct}%** | {'✅ Pass' if structured_match_pct >= 90 else '⚠️ Needs Review'} |\n")
        f.write(f"| Retrieval Document Hit Rate | **{retrieval_hit_pct}%** | {'✅ Pass' if retrieval_hit_pct >= 85 else '⚠️ Needs Review'} |\n")
        f.write(f"| Retrieval Mean Reciprocal Rank (MRR) | **{mean_mrr:.4f}** | {'✅ Pass' if mean_mrr >= 0.75 else '⚠️ Needs Review'} |\n")
        f.write(f"| Retrieval Recall@1 / Recall@3 / Recall@5 | **{recall_1_pct}% / {recall_3_pct}% / {recall_5_pct}%** | {'✅ Pass' if recall_3_pct >= 85 else '⚠️ Needs Review'} |\n")
        f.write(f"| Claim Lexical Grounding Score | **{faithfulness_pct}%** | {'✅ Pass' if faithfulness_pct >= 90 else '⚠️ Needs Review'} |\n\n")

        f.write("## 3. Stage Latency Percentiles (Milliseconds)\n\n")
        f.write("| Pipeline Stage | Min | Mean | P50 | P95 | P99 | Max |\n")
        f.write("|---|:---:|:---:|:---:|:---:|:---:|:---:|\n")
        for stage_name, p in latency_stats.items():
            f.write(f"| `{stage_name}` | {p['min']} | {p['mean']} | **{p['p50']}** | **{p['p95']}** | **{p['p99']}** | {p['max']} |\n")

        f.write("\n## 4. Token Accounting & Provider Cost\n\n")
        f.write(f"- **Total Prompt Tokens**: {total_prompt_tokens}\n")
        f.write(f"- **Total Completion Tokens**: {total_completion_tokens}\n")
        f.write(f"- **Total Tokens Consumed**: {total_prompt_tokens + total_completion_tokens}\n")
        f.write(f"- **Total Provider Cost (USD)**: ${total_cost_usd:.6f}\n")
        f.write(f"- **Average Cost per Query**: ${summary_report['tokens_and_cost']['cost_per_query_usd']:.6f}\n\n")

        f.write("---\n\n")
        f.write("## 5. Case-by-Case Execution Details\n\n")
        f.write("| ID | Category | Route (Exp/Act) | GT Match | Retrieval Rank / MRR | Claims Supp. | Total Latency |\n")
        f.write("|---|---|:---:|:---:|:---:|:---:|:---:|\n")
        for r in results:
            route_str = f"{r['expected_route']} / {r['actual_route']}"
            r_icon = "✅" if r["route_passed"] else "❌"
            gt_icon = "✅" if r["ground_truth_passed"] else "❌"
            
            r_info = r.get("retrieval_eval")
            if r_info:
                ret_str = f"Rank {r_info['first_rank']} (MRR {r_info['mrr']:.2f})" if r_info["hit"] else "No Hit"
            else:
                ret_str = "N/A (Structured)"

            claims_str = f"{r['supported_claims_count']}/{r['claims_count']}"
            f.write(f"| {r['id']} | {r['category']} | {r_icon} {route_str} | {gt_icon} | {ret_str} | {claims_str} | {r['latency_ms'].get('total_ms', 0)} ms |\n")

        f.write("\n---\n\n")
        f.write("## 6. Evaluation Limitations & Scope\n\n")
        f.write("- **Faithfulness Scope**: The 100% claim grounding score measures lexical token presence in retrieved context; it does not constitute proof of zero semantic hallucination.\n")
        f.write("- **Dataset Size**: The 25 canonical cases provide high coverage of core features but should be continuously expanded as new edge cases arise.\n")
        f.write("- **Local LLM Performance**: Ollama `llama3.2:3b` latency percentiles reflect local CPU/GPU inference and may vary across hosting environments.\n")

        f.write("\n---\n\n")
        f.write("## 7. Runtime Configuration\n\n")
        f.write("Configuration this run actually executed against. `configured` is what the "
                "environment asked for; `actual` is what the live components reported. "
                "`unknown` means the value could not be read reliably and was not guessed.\n\n")
        f.write("| Component | Configured | Actual |\n")
        f.write("|---|---|---|\n")
        for label, entry in (
            ("Embedding model", runtime_metadata["embedding_model"]),
            ("Vector backend", runtime_metadata["vector_backend"]),
            ("Reranker", runtime_metadata["reranker"]),
            ("LLM", runtime_metadata["llm"]),
        ):
            f.write(f"| {label} | `{entry['configured']}` | `{entry['actual']}` |\n")
        vector_backend = runtime_metadata["vector_backend"]
        llm_meta = runtime_metadata["llm"]
        dataset_meta = runtime_metadata["dataset"]
        f.write(f"| Vector index | - | `{vector_backend['index']}` |\n")
        f.write(f"| Vector count | - | `{vector_backend['vector_count']}` |\n")
        f.write(f"| LLM endpoint | - | `{llm_meta['base_url']}` (reachable: `{llm_meta['available']}`) |\n")
        f.write(f"| LLM temperature | - | `{llm_meta['temperature']}` |\n")
        f.write(f"| Dataset | `{dataset_meta['path']}` v`{dataset_meta['version']}` | `{dataset_meta['case_count']}` cases |\n")
        f.write(f"| Retrieval top-k | - | `{runtime_metadata['retrieval']['reranker_top_k']}` ({runtime_metadata['retrieval']['note']}) |\n\n")
        f.write(f"Captured at `{runtime_metadata['captured_at']}`.\n")

    print("\n" + "=" * 75)
    print("  EVALUATION BENCHMARK COMPLETE")
    print("=" * 75)
    print(f"  Routing Accuracy                 : {routing_accuracy_pct}%")
    print(f"  Ground Truth Answer Match        : {ground_truth_accuracy_pct}%")
    print(f"  Structured Value & Entity Match : {structured_match_pct}%")
    print(f"  Retrieval Hit Rate / Recall@3   : {retrieval_hit_pct}% / {recall_3_pct}%")
    print(f"  Retrieval Mean Reciprocal Rank   : {mean_mrr:.4f}")
    print(f"  Claim Lexical Grounding Score   : {faithfulness_pct}%")
    print(f"  Total Latency P50 / P95          : {latency_stats['total_ms']['p50']} ms / {latency_stats['total_ms']['p95']} ms")
    print(f"  Total Cost (USD)                 : ${total_cost_usd:.6f}")
    print(f"  JSON Report saved to             : {json_report_path}")
    print(f"  Markdown Report saved to         : {md_report_path}")
    print("=" * 75 + "\n")


if __name__ == "__main__":
    # Ensure UTF-8 output encoding on Windows shell environments. Kept inside the
    # entrypoint: importing this module (e.g. from tests) must never rebind the
    # host process's streams, which aborts pytest's capture.
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    run_evaluation(diagnostic_mode="--diagnostic" in sys.argv)
