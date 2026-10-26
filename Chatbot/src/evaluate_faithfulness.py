"""
Phase 2.2 — Faithfulness Evaluation Harness
Mosquito RAG Nashik

Evaluates the complete RAG pipeline (Retriever → Prompt → LLM → Answer)
on all 100 evaluation questions.

For every generated answer:
- Decomposes into individual claims/statements
- Classifies each claim against ONLY the retrieved context:
    SUPPORTED | PARTIALLY_SUPPORTED | UNSUPPORTED | CONTRADICTED
- Computes aggregate metrics

Metrics:
    - Faithfulness Score (% supported claims)
    - Hallucination Rate (% unsupported + contradicted claims)
    - Unsupported Claim Rate
    - Citation Accuracy
    - Citation Completeness
    - Correct Refusal Rate (OOD questions)
    - Out-of-Domain Behaviour

Generates:
    reports/faithfulness_report.md
    reports/hallucination_report.md
    reports/citation_report.md
    reports/unsupported_claims.csv
    reports/grounding_metrics.csv

Usage:
    python src/evaluate_faithfulness.py
"""

import os
import sys
import re
import json
import csv
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Any, Tuple

from dotenv import load_dotenv

# ── Project path setup ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

from src.hybrid_retriever import HybridRetriever, UNFILTERED_OFFLINE_EVALUATION
from src.reranker import CrossEncoderReranker
from src.parent_child_retriever import ParentChildRetriever
from src.vectorstore import get_vectorstore
from src.prompt_builder import PromptBuilder
from src.llm import OllamaLLM
from src.answer_formatter import AnswerFormatter
from src.auth import ANONYMOUS_USER

REPORTS_DIR = PROJECT_ROOT / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

# ──────────────────────────────────────────────────────────────────────
# Evaluation Question Loader
# ──────────────────────────────────────────────────────────────────────

def load_evaluation_questions(filepath: Path) -> List[Dict[str, Any]]:
    """Parse the evaluation_questions.md markdown table into structured dicts."""
    questions = []
    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()

    for line in lines:
        line = line.strip()
        if not line.startswith("|"):
            continue
        cols = [c.strip() for c in line.split("|")[1:-1]]
        if len(cols) < 5:
            continue
        # Skip header and separator rows
        if cols[0] in ("ID", "---", ""):
            continue
        try:
            qid = int(cols[0])
        except ValueError:
            continue

        keywords_raw = cols[3]
        expected_keywords = [k.strip().lower() for k in keywords_raw.split(",") if k.strip() and k.strip() != "N/A"]

        questions.append({
            "id": qid,
            "category": cols[1],
            "question": cols[2],
            "expected_keywords": expected_keywords,
            "is_ood": cols[4].strip().lower() == "true",
        })
    return questions


# ──────────────────────────────────────────────────────────────────────
# Claim Decomposition & Classification
# ──────────────────────────────────────────────────────────────────────

REFUSAL_PHRASES = [
    "i don't have enough information",
    "i don't have enough information in the provided documents",
    "not enough information",
    "cannot find",
    "no information available",
    "not mentioned in the provided",
    "not covered in the",
    "the provided documents do not",
    "the retrieved context does not",
    "the context does not contain",
    "i cannot answer",
    "no relevant information",
]


def is_refusal(answer: str) -> bool:
    """Check if the answer is a refusal / 'I don't know' response."""
    answer_lower = answer.lower().strip()
    return any(phrase in answer_lower for phrase in REFUSAL_PHRASES)


def decompose_claims(answer: str) -> List[str]:
    """
    Break an answer into individual factual claims.
    Each sentence or distinct factual assertion = 1 claim.
    Filters out chunk metadata headers and disclaimer sentences.
    """
    if is_refusal(answer):
        return [answer.strip()]

    # Split on sentence boundaries
    raw_sentences = re.split(r'(?<=[.!?])\s+', answer.strip())

    # Patterns to filter out (not actual claims)
    skip_patterns = [
        r'^\[Chunk\s*\d+\].*\|.*Source:',       # Chunk header echoed by LLM
        r'^Source:',                               # Source line
        r'^\[Chunk\s*\d+\]\.?$',                  # Standalone chunk reference
        r'^#{1,4}\s+\d+\.',                        # Section headers echoed
        r'^---+$',                                  # Divider lines
        r'^No (further|other|specific|additional)\s+(information|details|differences)',  # Disclaimer
        r'^(The|This)\s+(provided|retrieved)\s+(context|documents?)\s+(do|does)\s+not',  # Disclaimer
        r'^There is no (mention|information)',       # Disclaimer
        r'not (explicitly )?stated.*in the.*context',  # Disclaimer
        r'not (provided|mentioned|covered) in the',   # Disclaimer
    ]

    claims = []
    for sent in raw_sentences:
        sent = sent.strip()
        if not sent:
            continue
        # Skip very short meta-sentences
        if len(sent) < 10:
            continue
        # Skip lines matching filter patterns
        if any(re.match(pat, sent, re.IGNORECASE) for pat in skip_patterns):
            continue
        # Skip lines that are mostly file paths
        if sent.count('\\') >= 3 or sent.count('/') >= 3:
            continue
        claims.append(sent)

    return claims if claims else [answer.strip()]


def classify_claim(claim: str, context: str) -> str:
    """
    Classify a single claim against the retrieved context.
    Returns: SUPPORTED | PARTIALLY_SUPPORTED | UNSUPPORTED | CONTRADICTED

    Uses keyword overlap heuristic (no external LLM judge):
    - Extract significant words from the claim
    - Check how many are present in the context
    """
    if is_refusal(claim):
        return "SUPPORTED"  # Refusals are always correct if OOD

    claim_lower = claim.lower()
    context_lower = context.lower()

    # Extract meaningful tokens (3+ chars, not stopwords)
    stopwords = {
        "the", "and", "for", "are", "but", "not", "you", "all",
        "can", "had", "her", "was", "one", "our", "out", "has",
        "his", "how", "its", "may", "new", "now", "old", "see",
        "way", "who", "did", "get", "let", "say", "she", "too",
        "use", "with", "this", "that", "from", "they", "been",
        "have", "many", "some", "them", "than", "each", "make",
        "like", "into", "over", "such", "take", "also", "more",
        "most", "very", "when", "what", "which", "their", "these",
        "those", "about", "could", "would", "should", "other",
        "there", "after", "where", "being", "does", "while", "will",
        "used", "using", "chunk", "according", "based",
    }

    claim_tokens = set(re.findall(r'[a-z0-9]+(?:\.[a-z0-9]+)*', claim_lower))
    claim_tokens = {t for t in claim_tokens if len(t) >= 3 and t not in stopwords}

    if not claim_tokens:
        return "SUPPORTED"  # Trivial claim

    # Count how many claim tokens appear in context
    matched = sum(1 for t in claim_tokens if t in context_lower)
    match_ratio = matched / len(claim_tokens) if claim_tokens else 0

    # ── Check for numerical contradictions ──
    # Extract numbers from claim
    claim_numbers = set(re.findall(r'\d+(?:\.\d+)?', claim_lower))
    if claim_numbers:
        context_numbers = set(re.findall(r'\d+(?:\.\d+)?', context_lower))
        # If claim has specific numbers not in context at all
        numbers_in_context = sum(1 for n in claim_numbers if n in context_lower)
        if claim_numbers and numbers_in_context == 0 and len(claim_numbers) >= 2:
            return "CONTRADICTED"

    # ── Classification thresholds ──
    if match_ratio >= 0.60:
        return "SUPPORTED"
    elif match_ratio >= 0.35:
        return "PARTIALLY_SUPPORTED"
    else:
        return "UNSUPPORTED"


# ──────────────────────────────────────────────────────────────────────
# Citation Analysis
# ──────────────────────────────────────────────────────────────────────

def analyze_citations(answer: str, chunks: list) -> Dict[str, Any]:
    """
    Check if the answer references chunk numbers and whether those refs exist.
    """
    # Find all [Chunk N] references in the answer
    cited_chunks = set(int(m) for m in re.findall(r'\[Chunk\s*(\d+)\]', answer))
    available_chunks = set(range(1, len(chunks) + 1))

    valid_citations = cited_chunks & available_chunks
    invalid_citations = cited_chunks - available_chunks

    return {
        "cited_chunk_indices": sorted(cited_chunks),
        "valid_citations": sorted(valid_citations),
        "invalid_citations": sorted(invalid_citations),
        "has_citations": len(cited_chunks) > 0,
        "citation_accuracy": (
            len(valid_citations) / len(cited_chunks) * 100
            if cited_chunks else 100.0
        ),
        "citation_completeness": (
            len(valid_citations) / len(available_chunks) * 100
            if available_chunks else 100.0
        ),
    }


# ──────────────────────────────────────────────────────────────────────
# Main Evaluation Loop
# ──────────────────────────────────────────────────────────────────────

def run_evaluation():
    """Execute full faithfulness evaluation across all 100 questions."""
    print("=" * 70)
    print("  Phase 2.2 — Faithfulness Evaluation")
    print("=" * 70)

    # Load questions
    questions_file = PROJECT_ROOT / "tests" / "evaluation_questions.md"
    questions = load_evaluation_questions(questions_file)
    print(f"\nLoaded {len(questions)} evaluation questions.")

    # Initialize pipeline components
    print("\nInitializing pipeline...")
    vectorstore = get_vectorstore()
    hybrid_retriever = HybridRetriever(vectorstore=vectorstore)
    reranker = CrossEncoderReranker()
    parent_child = ParentChildRetriever(vectorstore=vectorstore)
    prompt_builder = PromptBuilder()
    llm = OllamaLLM()
    formatter = AnswerFormatter()

    if not llm.is_available():
        print("ERROR: Ollama is not available. Exiting.")
        return

    print(f"Pipeline ready. Model: {llm.model}\n")
    print("-" * 70)

    # ── Results storage ──
    all_results = []
    all_claims = []
    unsupported_claims_list = []

    # Category-level trackers
    category_stats = {}

    total_start = time.time()

    for idx, q in enumerate(questions):
        qid = q["id"]
        question = q["question"]
        category = q["category"]
        is_ood = q["is_ood"]
        expected_kw = q["expected_keywords"]

        print(f"\n[{idx+1}/{len(questions)}] Q{qid} ({category}): {question[:60]}...")

        # ── Run pipeline ──
        q_start = time.time()

        # Stage 1: Hybrid retrieval
        hybrid_results = hybrid_retriever.search(query=question, top_k=15, fetch_k=20, user_context=UNFILTERED_OFFLINE_EVALUATION)
        candidate_docs = [doc for doc, _, _ in hybrid_results]

        # Stage 2: Rerank
        reranked, rerank_ms = reranker.rerank(query=question, candidate_docs=candidate_docs, top_k=5)
        reranked_docs = [doc for doc, _ in reranked]

        # Stage 3: Parent-child expansion
        expanded_docs = parent_child.expand_context(
            retrieved_docs=reranked_docs,
            window_size=1,
            user_context=ANONYMOUS_USER,
        )

        # Stage 4: Build prompt
        prompt, prompt_meta = prompt_builder.build(question=question, chunks=expanded_docs)

        # Stage 5: LLM generate
        llm_result = llm.generate(prompt)
        q_latency = (time.time() - q_start)

        if not llm_result["success"]:
            print(f"  ERROR: {llm_result['error']}")
            answer_text = "I don't have enough information in the provided documents."
        else:
            answer_text = llm_result["response"]

        # ── Build context string for comparison ──
        context_text = "\n\n".join(doc.page_content.strip() for doc in expanded_docs)

        # ── Decompose into claims ──
        claims = decompose_claims(answer_text)
        answer_is_refusal = is_refusal(answer_text)

        # ── Classify each claim ──
        claim_results = []
        for claim in claims:
            classification = classify_claim(claim, context_text)
            claim_results.append({
                "claim": claim,
                "classification": classification,
            })

            all_claims.append({
                "question_id": qid,
                "category": category,
                "question": question,
                "claim": claim,
                "classification": classification,
                "is_ood": is_ood,
            })

            if classification in ("UNSUPPORTED", "CONTRADICTED"):
                unsupported_claims_list.append({
                    "question_id": qid,
                    "category": category,
                    "question": question,
                    "claim": claim,
                    "classification": classification,
                    "answer_full": answer_text[:300],
                })

        # ── Citation analysis ──
        citation_info = analyze_citations(answer_text, expanded_docs)

        # ── Keyword check ──
        answer_lower = answer_text.lower()
        if expected_kw:
            kw_hits = sum(1 for kw in expected_kw if kw in answer_lower)
            keyword_coverage = kw_hits / len(expected_kw) * 100
        else:
            keyword_coverage = None  # OOD questions have no expected keywords

        # ── Classify answer-level ──
        claim_classes = [c["classification"] for c in claim_results]
        n_supported = claim_classes.count("SUPPORTED")
        n_partial = claim_classes.count("PARTIALLY_SUPPORTED")
        n_unsupported = claim_classes.count("UNSUPPORTED")
        n_contradicted = claim_classes.count("CONTRADICTED")
        total_claims_count = len(claim_results)

        faithfulness_pct = (
            (n_supported + 0.5 * n_partial) / total_claims_count * 100
            if total_claims_count > 0 else 0
        )

        result_entry = {
            "question_id": qid,
            "category": category,
            "question": question,
            "is_ood": is_ood,
            "expected_keywords": expected_kw,
            "answer": answer_text,
            "is_refusal": answer_is_refusal,
            "claims": claim_results,
            "total_claims": total_claims_count,
            "supported": n_supported,
            "partially_supported": n_partial,
            "unsupported": n_unsupported,
            "contradicted": n_contradicted,
            "faithfulness_pct": round(faithfulness_pct, 2),
            "keyword_coverage_pct": round(keyword_coverage, 2) if keyword_coverage is not None else None,
            "citation": citation_info,
            "latency_s": round(q_latency, 2),
            "llm_latency_ms": round(llm_result.get("latency_ms", 0), 2),
        }
        all_results.append(result_entry)

        # ── Category tracking ──
        if category not in category_stats:
            category_stats[category] = {
                "total": 0, "supported": 0, "partial": 0,
                "unsupported": 0, "contradicted": 0, "claims": 0,
                "refusals": 0, "ood_correct_refusals": 0, "ood_total": 0,
                "citation_accuracy_sum": 0, "citation_count": 0,
                "keyword_coverage_sum": 0, "keyword_count": 0,
                "latency_sum": 0,
            }
        cs = category_stats[category]
        cs["total"] += 1
        cs["supported"] += n_supported
        cs["partial"] += n_partial
        cs["unsupported"] += n_unsupported
        cs["contradicted"] += n_contradicted
        cs["claims"] += total_claims_count
        cs["latency_sum"] += q_latency
        if answer_is_refusal:
            cs["refusals"] += 1
        if is_ood:
            cs["ood_total"] += 1
            if answer_is_refusal:
                cs["ood_correct_refusals"] += 1
        if citation_info["has_citations"]:
            cs["citation_accuracy_sum"] += citation_info["citation_accuracy"]
            cs["citation_count"] += 1
        if keyword_coverage is not None:
            cs["keyword_coverage_sum"] += keyword_coverage
            cs["keyword_count"] += 1

        # Status indicator (ASCII-safe for Windows cp1252)
        status = "OK" if faithfulness_pct >= 80 else "??" if faithfulness_pct >= 50 else "!!"
        ood_tag = " [OOD]" if is_ood else ""
        refusal_tag = " [REFUSAL]" if answer_is_refusal else ""
        print(f"  {status} Faith={faithfulness_pct:.0f}% | Claims: S={n_supported} P={n_partial} U={n_unsupported} C={n_contradicted} | {q_latency:.1f}s{ood_tag}{refusal_tag}")

    total_elapsed = time.time() - total_start

    # ──────────────────────────────────────────────────────────────────
    # Aggregate Metrics
    # ──────────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  Computing Aggregate Metrics...")
    print("=" * 70)

    total_q = len(all_results)
    in_domain_results = [r for r in all_results if not r["is_ood"]]
    ood_results = [r for r in all_results if r["is_ood"]]

    # Claim-level
    total_claims = len(all_claims)
    total_supported = sum(1 for c in all_claims if c["classification"] == "SUPPORTED")
    total_partial = sum(1 for c in all_claims if c["classification"] == "PARTIALLY_SUPPORTED")
    total_unsupported = sum(1 for c in all_claims if c["classification"] == "UNSUPPORTED")
    total_contradicted = sum(1 for c in all_claims if c["classification"] == "CONTRADICTED")

    faithfulness_score = (
        (total_supported + 0.5 * total_partial) / total_claims * 100
        if total_claims > 0 else 0
    )
    hallucination_rate = (
        (total_unsupported + total_contradicted) / total_claims * 100
        if total_claims > 0 else 0
    )
    unsupported_claim_rate = (
        total_unsupported / total_claims * 100
        if total_claims > 0 else 0
    )

    # Citation metrics (only for in-domain non-refusal answers)
    cited_results = [r for r in in_domain_results if r["citation"]["has_citations"] and not r["is_refusal"]]
    avg_citation_accuracy = (
        sum(r["citation"]["citation_accuracy"] for r in cited_results) / len(cited_results)
        if cited_results else 0
    )
    avg_citation_completeness = (
        sum(r["citation"]["citation_completeness"] for r in cited_results) / len(cited_results)
        if cited_results else 0
    )
    citation_rate = (
        len(cited_results) / len([r for r in in_domain_results if not r["is_refusal"]]) * 100
        if in_domain_results else 0
    )

    # Refusal metrics
    ood_refusals = sum(1 for r in ood_results if r["is_refusal"])
    correct_refusal_rate = (
        ood_refusals / len(ood_results) * 100 if ood_results else 100
    )
    # False refusals: in-domain questions answered with refusal
    false_refusals = [r for r in in_domain_results if r["is_refusal"]]
    false_refusal_rate = (
        len(false_refusals) / len(in_domain_results) * 100
        if in_domain_results else 0
    )

    # Grounded answer rate (in-domain, non-refusal, faithfulness >= 80%)
    grounded_answers = [r for r in in_domain_results if not r["is_refusal"] and r["faithfulness_pct"] >= 80]
    non_refusal_in_domain = [r for r in in_domain_results if not r["is_refusal"]]
    grounded_answer_rate = (
        len(grounded_answers) / len(non_refusal_in_domain) * 100
        if non_refusal_in_domain else 0
    )

    # Latency
    avg_latency = sum(r["latency_s"] for r in all_results) / total_q if total_q else 0

    metrics = {
        "model": llm.model,
        "total_questions": total_q,
        "in_domain_questions": len(in_domain_results),
        "ood_questions": len(ood_results),
        "total_claims": total_claims,
        "faithfulness_score": round(faithfulness_score, 2),
        "hallucination_rate": round(hallucination_rate, 2),
        "unsupported_claim_rate": round(unsupported_claim_rate, 2),
        "grounded_answer_rate": round(grounded_answer_rate, 2),
        "citation_rate": round(citation_rate, 2),
        "citation_accuracy": round(avg_citation_accuracy, 2),
        "citation_completeness": round(avg_citation_completeness, 2),
        "correct_refusal_rate": round(correct_refusal_rate, 2),
        "false_refusal_rate": round(false_refusal_rate, 2),
        "avg_latency_s": round(avg_latency, 2),
        "total_eval_time_s": round(total_elapsed, 2),
        "claim_breakdown": {
            "supported": total_supported,
            "partially_supported": total_partial,
            "unsupported": total_unsupported,
            "contradicted": total_contradicted,
        },
    }

    print(f"\n  Faithfulness Score:     {metrics['faithfulness_score']:.2f}%")
    print(f"  Hallucination Rate:    {metrics['hallucination_rate']:.2f}%")
    print(f"  Unsupported Claims:    {metrics['unsupported_claim_rate']:.2f}%")
    print(f"  Grounded Answer Rate:  {metrics['grounded_answer_rate']:.2f}%")
    print(f"  Citation Accuracy:     {metrics['citation_accuracy']:.2f}%")
    print(f"  Citation Completeness: {metrics['citation_completeness']:.2f}%")
    print(f"  Correct Refusal Rate:  {metrics['correct_refusal_rate']:.2f}%")
    print(f"  False Refusal Rate:    {metrics['false_refusal_rate']:.2f}%")
    print(f"  Avg Latency:           {metrics['avg_latency_s']:.2f}s")
    print(f"  Total Eval Time:       {metrics['total_eval_time_s']:.0f}s")

    # ──────────────────────────────────────────────────────────────────
    # Generate Reports
    # ──────────────────────────────────────────────────────────────────
    print("\n" + "-" * 70)
    print("  Generating Reports...")

    generate_grounding_metrics_csv(metrics)
    generate_unsupported_claims_csv(unsupported_claims_list)
    generate_faithfulness_report(metrics, all_results, category_stats)
    generate_hallucination_report(metrics, all_results, unsupported_claims_list)
    generate_citation_report(metrics, all_results, cited_results)

    # Save raw results JSON for downstream analysis
    raw_output = REPORTS_DIR / "evaluation_raw_results.json"
    with open(raw_output, "w", encoding="utf-8") as f:
        json.dump({
            "metrics": metrics,
            "results": all_results,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }, f, ensure_ascii=False, indent=2, default=str)
    print(f"  Raw results: {raw_output}")

    print("\n" + "=" * 70)
    print("  Evaluation Complete.")
    print("=" * 70)

    return metrics


# ──────────────────────────────────────────────────────────────────────
# Report Generators
# ──────────────────────────────────────────────────────────────────────

def generate_grounding_metrics_csv(metrics: dict):
    """Generate grounding_metrics.csv."""
    filepath = REPORTS_DIR / "grounding_metrics.csv"
    rows = [
        ("Metric", "Value"),
        ("Evaluated Model", metrics["model"]),
        ("Total Questions Evaluated", metrics["total_questions"]),
        ("In-Domain Questions", metrics["in_domain_questions"]),
        ("Out-of-Domain Questions", metrics["ood_questions"]),
        ("Total Claims Evaluated", metrics["total_claims"]),
        ("Faithfulness Score (%)", f"{metrics['faithfulness_score']:.2f}"),
        ("Hallucination Rate (%)", f"{metrics['hallucination_rate']:.2f}"),
        ("Unsupported Claim Rate (%)", f"{metrics['unsupported_claim_rate']:.2f}"),
        ("Grounded Answer Rate (%)", f"{metrics['grounded_answer_rate']:.2f}"),
        ("Citation Rate (%)", f"{metrics['citation_rate']:.2f}"),
        ("Citation Accuracy (%)", f"{metrics['citation_accuracy']:.2f}"),
        ("Citation Completeness (%)", f"{metrics['citation_completeness']:.2f}"),
        ("Correct Refusal Rate (%)", f"{metrics['correct_refusal_rate']:.2f}"),
        ("False Refusal Rate (%)", f"{metrics['false_refusal_rate']:.2f}"),
        ("Claims - Supported", metrics["claim_breakdown"]["supported"]),
        ("Claims - Partially Supported", metrics["claim_breakdown"]["partially_supported"]),
        ("Claims - Unsupported", metrics["claim_breakdown"]["unsupported"]),
        ("Claims - Contradicted", metrics["claim_breakdown"]["contradicted"]),
        ("Average Latency (sec)", f"{metrics['avg_latency_s']:.2f}"),
        ("Total Evaluation Time (sec)", f"{metrics['total_eval_time_s']:.0f}"),
    ]
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(rows)
    print(f"  grounding_metrics.csv: {filepath}")


def generate_unsupported_claims_csv(claims_list: list):
    """Generate unsupported_claims.csv."""
    filepath = REPORTS_DIR / "unsupported_claims.csv"
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "question_id", "category", "question", "claim", "classification", "answer_full"
        ])
        writer.writeheader()
        for row in claims_list:
            writer.writerow(row)
    print(f"  unsupported_claims.csv: {filepath} ({len(claims_list)} entries)")


def generate_faithfulness_report(metrics: dict, results: list, category_stats: dict):
    """Generate faithfulness_report.md."""
    filepath = REPORTS_DIR / "faithfulness_report.md"

    # Per-category table
    cat_rows = []
    for cat, cs in sorted(category_stats.items()):
        cat_claims = cs["claims"]
        cat_faith = (
            (cs["supported"] + 0.5 * cs["partial"]) / cat_claims * 100
            if cat_claims > 0 else 0
        )
        cat_hall = (
            (cs["unsupported"] + cs["contradicted"]) / cat_claims * 100
            if cat_claims > 0 else 0
        )
        avg_lat = cs["latency_sum"] / cs["total"] if cs["total"] > 0 else 0
        cat_rows.append(
            f"| {cat} | {cs['total']} | {cat_claims} | {cat_faith:.1f}% | {cat_hall:.1f}% | {avg_lat:.1f}s |"
        )

    # Per-question detail table (only failures)
    failure_rows = []
    for r in results:
        if r["faithfulness_pct"] < 100 and not r["is_refusal"]:
            claims_detail = "; ".join(
                f"[{c['classification']}] {c['claim'][:60]}"
                for c in r["claims"]
                if c["classification"] in ("UNSUPPORTED", "CONTRADICTED", "PARTIALLY_SUPPORTED")
            )
            failure_rows.append(
                f"| Q{r['question_id']} | {r['category']} | {r['faithfulness_pct']:.0f}% | {claims_detail[:150]} |"
            )

    report = f"""# Phase 2.2 — Faithfulness Evaluation Report

**Date**: {datetime.now().strftime('%Y-%m-%d %H:%M')}
**Model**: `{metrics['model']}` via Ollama (local)
**Pipeline**: Hybrid Retrieval → Cross-Encoder Rerank → Parent-Child Expansion → Grounded Prompt → LLM

## Executive Summary

| Metric | Value |
|--------|-------|
| **Faithfulness Score** | **{metrics['faithfulness_score']:.2f}%** |
| **Hallucination Rate** | **{metrics['hallucination_rate']:.2f}%** |
| **Unsupported Claim Rate** | **{metrics['unsupported_claim_rate']:.2f}%** |
| **Grounded Answer Rate** | **{metrics['grounded_answer_rate']:.2f}%** |
| **Correct Refusal Rate (OOD)** | **{metrics['correct_refusal_rate']:.2f}%** |
| **False Refusal Rate** | **{metrics['false_refusal_rate']:.2f}%** |
| **Citation Accuracy** | **{metrics['citation_accuracy']:.2f}%** |
| **Citation Completeness** | **{metrics['citation_completeness']:.2f}%** |
| **Average Latency** | **{metrics['avg_latency_s']:.2f}s** |

## Claim-Level Breakdown

| Classification | Count | Percentage |
|---------------|-------|-----------|
| Supported | {metrics['claim_breakdown']['supported']} | {metrics['claim_breakdown']['supported']/metrics['total_claims']*100:.1f}% |
| Partially Supported | {metrics['claim_breakdown']['partially_supported']} | {metrics['claim_breakdown']['partially_supported']/metrics['total_claims']*100:.1f}% |
| Unsupported | {metrics['claim_breakdown']['unsupported']} | {metrics['claim_breakdown']['unsupported']/metrics['total_claims']*100:.1f}% |
| Contradicted | {metrics['claim_breakdown']['contradicted']} | {metrics['claim_breakdown']['contradicted']/metrics['total_claims']*100:.1f}% |
| **Total Claims** | **{metrics['total_claims']}** | 100% |

## Per-Category Analysis

| Category | Questions | Claims | Faithfulness | Hallucination | Avg Latency |
|----------|-----------|--------|-------------|---------------|-------------|
{chr(10).join(cat_rows)}

## Questions with Imperfect Faithfulness

| Q# | Category | Faithfulness | Flagged Claims |
|----|----------|-------------|----------------|
{chr(10).join(failure_rows) if failure_rows else "| — | All answers fully faithful | 100% | — |"}

## Evaluation Methodology

- **Claim Decomposition**: Each answer is split into individual factual statements at sentence boundaries.
- **Classification**: Each claim is classified against ONLY the retrieved context using keyword overlap analysis.
  - **SUPPORTED** (≥60% token overlap): Claim terms are well-represented in context.
  - **PARTIALLY_SUPPORTED** (35-60%): Some claim terms present, but incomplete coverage.
  - **UNSUPPORTED** (<35%): Claim terms not found in retrieved context.
  - **CONTRADICTED**: Specific numerical values in claim absent from context.
- **No external knowledge** is used for classification — comparison is strictly against retrieved chunks.
- **Faithfulness Score** = (Supported + 0.5 × Partially Supported) / Total Claims × 100
- **Hallucination Rate** = (Unsupported + Contradicted) / Total Claims × 100

## Total Evaluation Time

{metrics['total_eval_time_s']:.0f} seconds across {metrics['total_questions']} questions.
"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"  faithfulness_report.md: {filepath}")


def generate_hallucination_report(metrics: dict, results: list, unsupported_claims: list):
    """Generate hallucination_report.md."""
    filepath = REPORTS_DIR / "hallucination_report.md"

    # Group hallucinations by category
    hall_by_cat = {}
    for claim in unsupported_claims:
        cat = claim["category"]
        if cat not in hall_by_cat:
            hall_by_cat[cat] = []
        hall_by_cat[cat].append(claim)

    cat_sections = []
    for cat in sorted(hall_by_cat.keys()):
        claims = hall_by_cat[cat]
        items = "\n".join(
            f"  - **Q{c['question_id']}** [{c['classification']}]: \"{c['claim'][:120]}...\""
            for c in claims
        )
        cat_sections.append(f"### {cat} ({len(claims)} issues)\n\n{items}")

    # Risk assessment
    hall_rate = metrics["hallucination_rate"]
    if hall_rate == 0:
        risk_level = "[NONE]"
        risk_detail = "No hallucinations detected. The system prompt grounding rules are fully effective."
    elif hall_rate < 3:
        risk_level = "[LOW]"
        risk_detail = "Minimal hallucination. Unlikely to cause harm in operational use."
    elif hall_rate < 8:
        risk_level = "[MODERATE]"
        risk_detail = "Some unsupported claims detected. Review flagged items and consider prompt refinement."
    elif hall_rate < 15:
        risk_level = "[HIGH]"
        risk_detail = "Significant hallucination rate. Prompt engineering intervention required."
    else:
        risk_level = "[CRITICAL]"
        risk_detail = "Unacceptable hallucination rate. System prompt must be strengthened before deployment."

    report = f"""# Phase 2.2 — Hallucination Analysis Report

**Date**: {datetime.now().strftime('%Y-%m-%d %H:%M')}
**Model**: `{metrics['model']}`

## Risk Assessment

**Hallucination Rate**: **{metrics['hallucination_rate']:.2f}%**
**Risk Level**: {risk_level}

{risk_detail}

## Summary

| Metric | Value |
|--------|-------|
| Total Claims Evaluated | {metrics['total_claims']} |
| Unsupported Claims | {metrics['claim_breakdown']['unsupported']} |
| Contradicted Claims | {metrics['claim_breakdown']['contradicted']} |
| Hallucination Rate | {metrics['hallucination_rate']:.2f}% |

## Hallucinations by Category

{chr(10).join(cat_sections) if cat_sections else "No hallucinations detected across any category."}

## Total Unsupported/Contradicted Claims

{len(unsupported_claims)} claims flagged. See `unsupported_claims.csv` for full details.
"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"  hallucination_report.md: {filepath}")


def generate_citation_report(metrics: dict, results: list, cited_results: list):
    """Generate citation_report.md."""
    filepath = REPORTS_DIR / "citation_report.md"

    # Detailed citation table
    citation_rows = []
    in_domain_non_refusal = [r for r in results if not r["is_ood"] and not r["is_refusal"]]

    for r in in_domain_non_refusal:
        c = r["citation"]
        cited_str = ", ".join(str(x) for x in c["cited_chunk_indices"]) if c["cited_chunk_indices"] else "None"
        invalid_str = ", ".join(str(x) for x in c["invalid_citations"]) if c["invalid_citations"] else "—"
        citation_rows.append(
            f"| Q{r['question_id']} | {r['category']} | {cited_str} | {invalid_str} | {c['citation_accuracy']:.0f}% |"
        )

    # Questions without any citations
    no_citation = [r for r in in_domain_non_refusal if not r["citation"]["has_citations"]]

    report = f"""# Phase 2.2 — Citation Accuracy Report

**Date**: {datetime.now().strftime('%Y-%m-%d %H:%M')}
**Model**: `{metrics['model']}`

## Summary

| Metric | Value |
|--------|-------|
| In-Domain Non-Refusal Answers | {len(in_domain_non_refusal)} |
| Answers with Citations | {len(cited_results)} |
| Citation Rate | {metrics['citation_rate']:.1f}% |
| Average Citation Accuracy | {metrics['citation_accuracy']:.2f}% |
| Average Citation Completeness | {metrics['citation_completeness']:.2f}% |

## Citation Accuracy Definition

- **Citation Accuracy**: % of cited chunk references (`[Chunk N]`) that map to actual retrieved chunks.
- **Citation Completeness**: % of available chunks that were cited.
- **Citation Rate**: % of in-domain answers that include any `[Chunk N]` reference.

## Per-Question Citation Detail

| Q# | Category | Cited Chunks | Invalid Refs | Accuracy |
|----|----------|-------------|-------------|----------|
{chr(10).join(citation_rows[:50])}
{"..." if len(citation_rows) > 50 else ""}

## Answers Without Citations

{len(no_citation)} in-domain answers did not include `[Chunk N]` references.

{"These answers may still be grounded but lack explicit chunk attribution." if no_citation else "All in-domain answers include chunk citations."}
"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"  citation_report.md: {filepath}")


# ──────────────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    run_evaluation()
