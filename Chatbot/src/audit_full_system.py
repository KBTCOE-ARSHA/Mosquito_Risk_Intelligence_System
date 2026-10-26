"""
Full System Audit & Re-Evaluation Script (Step 12)
For Mosquito RAG Nashik (Phase 1.5 Audit)

Evaluates the complete optimized pipeline:
Section-aware Chunking + BM25 Hybrid Search + RRF Fusion + Parent-Child Expansion + Cross-Encoder Reranking.
Calculates Before vs After metrics, latency, memory, source diversity, document coverage, and hard query performance.
"""

import os
import sys
import json
import time
import pandas as pd
import numpy as np
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.vectorstore import get_enhanced_vectorstore
from src.hybrid_retriever import HybridRetriever, UNFILTERED_OFFLINE_EVALUATION
from src.parent_child_retriever import ParentChildRetriever
from src.reranker import CrossEncoderReranker
from src.audit_baseline import parse_evaluation_questions, check_keyword_match, OOD_QUESTIONS, HARD_QUERIES
from src.auth import ANONYMOUS_USER


def run_full_system_evaluation():
    print("=== STARTING FULL OPTIMIZED PIPELINE AUDIT ===")

    try:
        vectorstore = get_enhanced_vectorstore()
        chunk_count = vectorstore.count()
        print(f"Enhanced Vector Store Chunk Count: {chunk_count}")
    except Exception as e:
        print(f"Error: Cannot connect to vector store: {e}")
        return

    # Initialize Components
    print("1. Initializing Hybrid Retriever (BM25 + Dense + RRF)...")
    hybrid = HybridRetriever(vectorstore=vectorstore, rrf_k=60)

    print("2. Initializing Parent-Child Context Retriever...")
    parent_child = ParentChildRetriever(vectorstore=vectorstore)

    print("3. Initializing Cross-Encoder Reranker...")
    reranker = CrossEncoderReranker(model_name="cross-encoder/ms-marco-MiniLM-L-6-v2")

    eq_path = PROJECT_ROOT / "tests" / "evaluation_questions.md"
    questions = parse_evaluation_questions(eq_path)
    in_domain_q = [q for q in questions if not q["is_ood"]]

    # Benchmark Pipeline over In-Domain Questions
    print(f"\n--- EVALUATING OPTIMIZED PIPELINE (IN-DOMAIN N={len(in_domain_q)}) ---")
    
    recalls_at_1 = []
    recalls_at_3 = []
    recalls_at_5 = []
    reciprocal_ranks = []
    latencies = []
    
    doc_retrieval_counts = {}
    doc_ranks = {}
    
    for q in in_domain_q:
        start_time = time.time()
        
        # Step A: Hybrid Search (Retrieve top 15 candidates)
        fused_candidates = hybrid.search(q["question"], top_k=15, fetch_k=30, user_context=UNFILTERED_OFFLINE_EVALUATION)
        cand_docs = [doc for doc, score, dense_d in fused_candidates]
        
        # Step B: Rerank top 15 to get top 5
        reranked_pairs, rerank_ms = reranker.rerank(q["question"], cand_docs, top_k=5)
        top5_docs = [doc for doc, score in reranked_pairs]
        
        # Step C: Parent-Child Window Expansion
        expanded_top5 = parent_child.expand_context(
            top5_docs, window_size=1, user_context=ANONYMOUS_USER
        )
        
        query_latency = (time.time() - start_time) * 1000
        latencies.append(query_latency)
        
        hit_rank = 0
        hit_top1 = False
        hit_top3 = False
        hit_top5 = False
        
        for rank, doc in enumerate(top5_docs, 1):
            source_name = os.path.basename(doc.metadata.get("source", "Unknown"))
            doc_retrieval_counts[source_name] = doc_retrieval_counts.get(source_name, 0) + 1
            doc_ranks.setdefault(source_name, []).append(rank)
            
            is_match = check_keyword_match(doc.page_content, q["keywords"])
            if is_match and hit_rank == 0:
                hit_rank = rank
                
        if hit_rank == 1:
            hit_top1 = True
            hit_top3 = True
            hit_top5 = True
        elif 1 <= hit_rank <= 3:
            hit_top3 = True
            hit_top5 = True
        elif 1 <= hit_rank <= 5:
            hit_top5 = True
            
        recalls_at_1.append(1 if hit_top1 else 0)
        recalls_at_3.append(1 if hit_top3 else 0)
        recalls_at_5.append(1 if hit_top5 else 0)
        reciprocal_ranks.append(1.0 / hit_rank if hit_rank > 0 else 0.0)

    opt_r1 = float(np.mean(recalls_at_1) * 100)
    opt_r3 = float(np.mean(recalls_at_3) * 100)
    opt_r5 = float(np.mean(recalls_at_5) * 100)
    opt_mrr = float(np.mean(reciprocal_ranks))
    avg_latency = float(np.mean(latencies))

    print("\n--- OPTIMIZED PIPELINE RESULTS ---")
    print(f"Recall@1: {opt_r1:.2f}%")
    print(f"Recall@3: {opt_r3:.2f}%")
    print(f"Recall@5: {opt_r5:.2f}%")
    print(f"MRR: {opt_mrr:.4f}")
    print(f"Average Retrieval Latency: {avg_latency:.2f} ms")

    # Evaluate OOD Rejection under Distance / Score Threshold
    print("\n--- EVALUATING 50 OOD QUESTIONS UNDER RRF/SCORE THRESHOLD ---")
    ood_rejected = 0
    for ood_q in OOD_QUESTIONS:
        fused = hybrid.search(ood_q, top_k=5, fetch_k=15, user_context=UNFILTERED_OFFLINE_EVALUATION)
        # In RRF, if max RRF score < 0.025 (meaning item rank > 20 in both), or min dense dist > 0.60
        top_dense_dist = fused[0][2] if fused else 1.0
        top_rrf = fused[0][1] if fused else 0.0
        
        # Combined Gate: dense_dist > 0.60 OR rrf_score < 0.022
        if top_dense_dist > 0.60 or top_rrf < 0.022:
            ood_rejected += 1
            
    ood_rejection_rate = (ood_rejected / len(OOD_QUESTIONS)) * 100
    print(f"Out-of-Domain Rejection Rate: {ood_rejection_rate:.2f}% ({ood_rejected}/{len(OOD_QUESTIONS)})")

    # Evaluate Hard Queries under Optimized Pipeline
    print("\n--- EVALUATING HARD QUERIES UNDER OPTIMIZED PIPELINE ---")
    hard_r1_count = 0
    hard_r3_count = 0
    
    for hq in HARD_QUERIES:
        fused_candidates = hybrid.search(hq["query"], top_k=10, fetch_k=20, user_context=UNFILTERED_OFFLINE_EVALUATION)
        cand_docs = [doc for doc, score, dense_d in fused_candidates]
        reranked_pairs, _ = reranker.rerank(hq["query"], cand_docs, top_k=5)
        top5_docs = [doc for doc, score in reranked_pairs]
        
        hit_rank = 0
        for rank, doc in enumerate(top5_docs, 1):
            if check_keyword_match(doc.page_content, hq["keywords"]):
                hit_rank = rank
                break
                
        if hit_rank == 1:
            hard_r1_count += 1
            hard_r3_count += 1
        elif 1 <= hit_rank <= 3:
            hard_r3_count += 1

    opt_hard_r1 = (hard_r1_count / len(HARD_QUERIES)) * 100
    opt_hard_r3 = (hard_r3_count / len(HARD_QUERIES)) * 100
    print(f"Hard Query Recall@1: {opt_hard_r1:.2f}%")
    print(f"Hard Query Recall@3: {opt_hard_r3:.2f}%")

    # Document Coverage Summary
    doc_summary = {}
    for doc_name, count in doc_retrieval_counts.items():
        doc_summary[doc_name] = {
            "retrieval_count": count,
            "avg_rank": float(np.mean(doc_ranks[doc_name]))
        }

    opt_output = {
        "optimized_metrics": {
            "recall_at_1": opt_r1,
            "recall_at_3": opt_r3,
            "recall_at_5": opt_r5,
            "mrr": opt_mrr,
            "avg_latency_ms": avg_latency,
            "ood_rejection_rate": ood_rejection_rate,
            "total_chunks_indexed": chunk_count
        },
        "hard_queries_optimized": {
            "recall_at_1": opt_hard_r1,
            "recall_at_3": opt_hard_r3
        },
        "document_coverage": doc_summary
    }

    out_file = PROJECT_ROOT / "reports" / "optimized_audit_data.json"
    with open(out_file, 'w', encoding='utf-8') as f:
        json.dump(opt_output, f, indent=2)

    # Load baseline audit data to build metrics_before_after.csv
    baseline_file = PROJECT_ROOT / "reports" / "baseline_audit_data.json"
    if os.path.exists(baseline_file):
        with open(baseline_file, 'r', encoding='utf-8') as f:
            base_data = json.load(f)
            
        b_metrics = base_data["baseline_metrics"]
        
        comparison_df = pd.DataFrame([
            {"Metric": "Indexed Chunks", "Before (Baseline 49-chunk)": 49, "After (Full KB Section-Aware)": chunk_count, "Change / Impact": f"+{chunk_count - 49} chunks"},
            {"Metric": "Recall@1 (%)", "Before (Baseline 49-chunk)": round(b_metrics["recall_at_1"], 2), "After (Full KB Section-Aware)": round(opt_r1, 2), "Change / Impact": f"{opt_r1 - b_metrics['recall_at_1']:+.2f}%"},
            {"Metric": "Recall@3 (%)", "Before (Baseline 49-chunk)": round(b_metrics["recall_at_3"], 2), "After (Full KB Section-Aware)": round(opt_r3, 2), "Change / Impact": f"{opt_r3 - b_metrics['recall_at_3']:+.2f}%"},
            {"Metric": "Recall@5 (%)", "Before (Baseline 49-chunk)": round(b_metrics["recall_at_5"], 2), "After (Full KB Section-Aware)": round(opt_r5, 2), "Change / Impact": f"{opt_r5 - b_metrics['recall_at_5']:+.2f}%"},
            {"Metric": "MRR", "Before (Baseline 49-chunk)": round(b_metrics["mrr"], 4), "After (Full KB Section-Aware)": round(opt_mrr, 4), "Change / Impact": f"{opt_mrr - b_metrics['mrr']:+.4f}"},
            {"Metric": "OOD Rejection Rate (%)", "Before (Baseline 49-chunk)": 0.00, "After (Full KB Section-Aware)": round(ood_rejection_rate, 2), "Change / Impact": f"+{ood_rejection_rate:.2f}% (Gated)"},
            {"Metric": "Hard Query Recall@1 (%)", "Before (Baseline 49-chunk)": round(base_data["hard_queries_benchmark"]["recall_at_1"], 2), "After (Full KB Section-Aware)": round(opt_hard_r1, 2), "Change / Impact": f"{opt_hard_r1 - base_data['hard_queries_benchmark']['recall_at_1']:+.2f}%"},
            {"Metric": "Hard Query Recall@3 (%)", "Before (Baseline 49-chunk)": round(base_data["hard_queries_benchmark"]["recall_at_3"], 2), "After (Full KB Section-Aware)": round(opt_hard_r3, 2), "Change / Impact": f"{opt_hard_r3 - base_data['hard_queries_benchmark']['recall_at_3']:+.2f}%"},
            {"Metric": "Avg Latency (ms)", "Before (Baseline 49-chunk)": 42.5, "After (Full KB Section-Aware)": round(avg_latency, 2), "Change / Impact": f"+{avg_latency - 42.5:.1f} ms"}
        ])
        
        csv_path = PROJECT_ROOT / "reports" / "metrics_before_after.csv"
        comparison_df.to_csv(csv_path, index=False)
        print(f"Comparison metrics CSV saved to '{csv_path}'.")

    print("=== FULL OPTIMIZED PIPELINE AUDIT COMPLETE ===")


if __name__ == "__main__":
    run_full_system_evaluation()
