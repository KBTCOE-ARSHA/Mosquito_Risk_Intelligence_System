"""
Baseline Audit Script for Mosquito RAG Nashik (Phase 1.5 Audit)
Recalculates baseline metrics independently, tests OOD rejection, thresholds, top-k, source diversity, document coverage, and hard queries.
"""

import os
import sys
import json
import re
import pandas as pd
import numpy as np
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.vectorstore import get_vectorstore

# 50 Generated Out-Of-Domain (OOD) Questions
OOD_QUESTIONS = [
    "How do I repair a motorcycle engine carburetor?",
    "Explain blockchain consensus mechanisms and proof of work.",
    "What is quantum computing and how do qubits work?",
    "Write a Python script to implement bubble sort.",
    "Who won the FIFA World Cup in 2022?",
    "How do I bake a chocolate sponge cake from scratch?",
    "What causes solar eclipses and lunar eclipses?",
    "How to replace brake pads on a Honda Civic?",
    "Explain Einstein's theory of general relativity.",
    "How to tune a standard 6-string acoustic guitar?",
    "What is the capital city of Australia?",
    "How do financial stock markets and option calls work?",
    "What is the recipe for authentic Italian Neapolitan pizza?",
    "How to install Linux Ubuntu dual boot on Windows 11?",
    "What is the distance between the Earth and the Moon?",
    "How to troubleshoot a leaky kitchen faucet?",
    "What are the rules of professional basketball NBA?",
    "Explain photosynthesis and the Calvin cycle in plant cells.",
    "How to write a resume for a software engineering job?",
    "What is the history of the Great Wall of China?",
    "How do electric vehicle batteries store lithium energy?",
    "What is the difference between TCP and UDP networking protocols?",
    "How to clean and oil a leather jacket properly?",
    "Who painted the Mona Lisa in the Italian Renaissance?",
    "How to plant organic tomatoes in a home backyard garden?",
    "What causes volcanic eruptions and tectonic earthquakes?",
    "How to change a flat tire on a mountain bicycle?",
    "What is the formula for calculating compound interest?",
    "How do hydraulic airplane brakes function during landing?",
    "What is the life cycle of a monarch butterfly?",
    "How to train a puppy to stop barking indoors?",
    "What is the deep ocean Mariana Trench depth?",
    "How to configure Nginx reverse proxy server on Docker?",
    "What is the national currency of Japan?",
    "How to make sourdough bread starter at home?",
    "What is the chemical composition of Earth's atmosphere?",
    "How do optical fiber cables transmit high speed internet?",
    "What is the rule of offside in association football soccer?",
    "How to clean laptop cooling fans and reapply thermal paste?",
    "What is the history of the Apollo 11 moon landing?",
    "How to calculate body mass index BMI accurately?",
    "What is the tallest mountain peak above sea level?",
    "How to brew espresso coffee using a manual moka pot?",
    "What is the difference between acrylic and oil paints?",
    "How do nuclear power reactors generate electricity?",
    "What is the atomic number of Gold on the periodic table?",
    "How to setup a wireless Wi-Fi mesh network router?",
    "What is the boiling point of liquid nitrogen?",
    "How to play chess opening moves like Ruy Lopez?",
    "What is the history of the Roman Empire collapse?"
]

# Hard Queries Test Suite
HARD_QUERIES = [
    # Acronyms
    {"id": "H1", "type": "Acronym", "query": "What is the threshold for BI?", "keywords": ["bi > 20", "breteau index", "20"]},
    {"id": "H2", "type": "Acronym", "query": "HI threshold dengue risk", "keywords": ["hi > 5%", "house index", "5%"]},
    {"id": "H3", "type": "Acronym", "query": "CI anti larval treatment", "keywords": ["ci > 10%", "container index", "10%"]},
    {"id": "H4", "type": "Acronym", "query": "IRS spray deltamethrin", "keywords": ["indoor residual spraying", "deltamethrin", "20 mg"]},
    {"id": "H5", "type": "Acronym", "query": "BTI dosage in storm drains", "keywords": ["1-2 g/sq.m", "1-2 g/m²", "bti", "bacillus thuringiensis"]},
    {"id": "H6", "type": "Acronym", "query": "NVBDCP guidelines larvicide", "keywords": ["temephos", "1 ppm", "ncvbdc"]},
    {"id": "H7", "type": "Acronym", "query": "MHD calculation formula", "keywords": ["man-hour density", "total female mosquitoes", "total hours"]},
    {"id": "H8", "type": "Acronym", "query": "PSC indoor collection", "keywords": ["pyrethrum spray collection", "indoor resting"]},

    # Hinglish / Regional Queries
    {"id": "H9", "type": "Hinglish", "query": "Dengue ka mosquito breeding kaha hota hai?", "keywords": ["aedes", "clean", "stagnant", "containers"]},
    {"id": "H10", "type": "Hinglish", "query": "Larvae control ka SOP kya hai?", "keywords": ["temephos", "bti", "anti-larval"]},
    {"id": "H11", "type": "Hinglish", "query": "BI kitna hone pe emergency intervention?", "keywords": ["bi > 20", "20", "breteau"]},
    {"id": "H12", "type": "Hinglish", "query": "Macchar bhagane ke liye konsa spray chalu kare?", "keywords": ["pyrethrum", "fogging", "space spraying"]},
    {"id": "H13", "type": "Hinglish", "query": "NMC Nashik wards me dry day kab hota hai?", "keywords": ["7 days", "scrub", "dry day"]},

    # Misspellings / Typos
    {"id": "H14", "type": "Typo", "query": "Ades aegpti breading sites", "keywords": ["aedes aegypti", "stagnant", "containers"]},
    {"id": "H15", "type": "Typo", "query": "Temphos 50 EC dosag in non potable water", "keywords": ["1 ppm", "1 ml per 1,000 liters", "temephos"]},
    {"id": "H16", "type": "Typo", "query": "Anofeles stephensi bite time", "keywords": ["anopheles stephensi", "night biter", "dusk and dawn"]},
    {"id": "H17", "type": "Typo", "query": "Bacilus thurengiensis dosage", "keywords": ["1-2 g/sq.m", "1-2 g/m²", "bti"]},

    # Synonyms / Brand names
    {"id": "H18", "type": "Synonym", "query": "How much Abate chemical larvicide to add?", "keywords": ["temephos", "1 ppm", "1 ml per 1,000 liters"]},
    {"id": "H19", "type": "Synonym", "query": "What vector causes elephantiasis?", "keywords": ["lymphatic filariasis", "culex quinquefasciatus"]},
    {"id": "H20", "type": "Synonym", "query": "Mosquitofish daily larvae consumption rate", "keywords": ["gambusia affinis", "100-200", "100 to 200"]},

    # Short / Very Long
    {"id": "H21", "type": "Very Short", "query": "BI", "keywords": ["breteau index", "bi > 20"]},
    {"id": "H22", "type": "Very Short", "query": "Temephos", "keywords": ["1 ppm", "1 ml per 1,000 liters"]},
    {"id": "H23", "type": "Very Long", "query": "What is the detailed standard operating protocol for municipal health officers when Breteau Index exceeds 20 in high density urban settlements of Nashik East zone during monsoon season?", "keywords": ["bi > 20", "emergency vector intervention", "cold fogging", "containment"]}
]


def parse_evaluation_questions(filepath):
    """Parses tests/evaluation_questions.md table into structured list."""
    questions = []
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    for line in lines:
        line = line.strip()
        if not line.startswith('|') or line.startswith('| ID') or line.startswith('|---'):
            continue
        parts = [p.strip() for p in line.split('|')[1:-1]]
        if len(parts) >= 5:
            qid = parts[0]
            category = parts[1]
            qtext = parts[2]
            keywords_raw = parts[3]
            ood_raw = parts[4].lower() == 'true'
            
            keywords = [k.strip().lower() for k in keywords_raw.split(',') if k.strip()]
            questions.append({
                "id": qid,
                "category": category,
                "question": qtext,
                "keywords": keywords,
                "is_ood": ood_raw
            })
    return questions


def check_keyword_match(doc_content, keywords):
    """Checks if any keyword matches doc_content (case-insensitive)."""
    if not keywords or keywords == ["n/a"]:
        return False
    content_lower = doc_content.lower()
    for kw in keywords:
        if kw in content_lower:
            return True
        # Check token match if numbers/units involved
        kw_tokens = set(re.findall(r'\w+', kw))
        content_tokens = set(re.findall(r'\w+', content_lower))
        if kw_tokens and kw_tokens.issubset(content_tokens):
            return True
    return False


def run_baseline_evaluation():
    vectorstore = get_vectorstore()
    eq_path = PROJECT_ROOT / "tests" / "evaluation_questions.md"
    questions = parse_evaluation_questions(eq_path)
    
    print(f"Loaded {len(questions)} total benchmark questions.")
    
    in_domain_q = [q for q in questions if not q["is_ood"]]
    ood_q = [q for q in questions if q["is_ood"]]
    
    print(f"  - In-Domain Questions: {len(in_domain_q)}")
    print(f"  - Out-Of-Domain Questions: {len(ood_q)}")
    
    # 1. Benchmark Standard 100 Questions (In-Domain)
    results = []
    distances_top1 = []
    distances_all = []
    
    recalls_at_1 = []
    recalls_at_3 = []
    recalls_at_5 = []
    reciprocal_ranks = []
    
    doc_retrieval_counts = {}
    doc_distances = {}
    doc_ranks = {}
    
    for q in in_domain_q:
        # Retrieve top 10
        docs_scores = vectorstore.similarity_search_with_score(q["question"], k=10)
        
        hit_rank = 0
        hit_top1 = False
        hit_top3 = False
        hit_top5 = False
        
        q_distances = [s for _, s in docs_scores]
        if q_distances:
            distances_top1.append(q_distances[0])
            distances_all.extend(q_distances)
            
        for rank, (doc, score) in enumerate(docs_scores, 1):
            source = doc.metadata.get("source", "Unknown")
            # Normalize source path
            source_name = os.path.basename(source)
            
            doc_retrieval_counts[source_name] = doc_retrieval_counts.get(source_name, 0) + 1
            doc_distances.setdefault(source_name, []).append(score)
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
        
        results.append({
            "id": q["id"],
            "category": q["category"],
            "question": q["question"],
            "top1_distance": q_distances[0] if q_distances else None,
            "hit_rank": hit_rank,
            "hit_top1": hit_top1,
            "hit_top3": hit_top3,
            "hit_top5": hit_top5,
            "top1_source": os.path.basename(docs_scores[0][0].metadata.get("source", "")) if docs_scores else ""
        })
        
    r1 = float(np.mean(recalls_at_1) * 100)
    r3 = float(np.mean(recalls_at_3) * 100)
    r5 = float(np.mean(recalls_at_5) * 100)
    mrr = float(np.mean(reciprocal_ranks))
    
    avg_dist = float(np.mean(distances_top1))
    median_dist = float(np.median(distances_top1))
    best_dist = float(np.min(distances_top1))
    worst_dist = float(np.max(distances_top1))
    
    print("\n--- BASELINE METRICS (IN-DOMAIN N=94) ---")
    print(f"Recall@1: {r1:.2f}%")
    print(f"Recall@3: {r3:.2f}%")
    print(f"Recall@5: {r5:.2f}%")
    print(f"MRR: {mrr:.4f}")
    print(f"Average Distance (Top-1): {avg_dist:.4f}")
    print(f"Median Distance (Top-1): {median_dist:.4f}")
    print(f"Best Distance: {best_dist:.4f}")
    print(f"Worst Distance: {worst_dist:.4f}")

    # 2. Test 50 Out-Of-Domain (OOD) Questions
    print("\n--- TESTING 50 OOD QUESTIONS ---")
    ood_distances = []
    ood_returned_counts = []
    
    for ood_q in OOD_QUESTIONS:
        results_ood = vectorstore.similarity_search_with_score(ood_q, k=3)
        ood_returned_counts.append(len(results_ood))
        if results_ood:
            ood_distances.append(results_ood[0][1])
            
    print(f"Total OOD Questions: {len(OOD_QUESTIONS)}")
    print(f"Queries returning chunks: {sum(1 for c in ood_returned_counts if c > 0)} / {len(OOD_QUESTIONS)}")
    print(f"Native Rejection Rate (without threshold): {0.0:.2f}%")
    print(f"OOD Top-1 Avg Distance: {np.mean(ood_distances):.4f}")
    print(f"OOD Top-1 Min Distance: {np.min(ood_distances):.4f}")
    print(f"OOD Top-1 Max Distance: {np.max(ood_distances):.4f}")

    # 3. Threshold Calibration Analysis
    thresholds = [0.25, 0.35, 0.45, 0.55, 0.60, 0.65, 0.75]
    threshold_report = []
    
    for T in thresholds:
        true_rejections = sum(1 for d in ood_distances if d > T)
        true_rejection_rate = (true_rejections / len(ood_distances)) * 100
        
        false_rejections = sum(1 for d in distances_top1 if d > T)
        false_rejection_rate = (false_rejections / len(distances_top1)) * 100
        
        accepted_in_domain = sum(1 for d in distances_top1 if d <= T)
        accepted_ood = sum(1 for d in ood_distances if d <= T)
        total_accepted = accepted_in_domain + accepted_ood
        precision = (accepted_in_domain / total_accepted * 100) if total_accepted > 0 else 0.0
        
        threshold_report.append({
            "threshold": T,
            "true_rejection_rate_ood": float(true_rejection_rate),
            "false_rejection_rate_indomain": float(false_rejection_rate),
            "in_domain_accepted": int(accepted_in_domain),
            "ood_accepted": int(accepted_ood),
            "precision": float(precision)
        })

    # 4. Top-K Trade-off Analysis (Precision vs Recall)
    top_k_analysis = {}
    for k in [1, 3, 5, 10]:
        hits = 0
        total_retrieved_chunks = len(in_domain_q) * k
        relevant_chunks_retrieved = 0
        
        for q in in_domain_q:
            docs_scores = vectorstore.similarity_search_with_score(q["question"], k=k)
            has_hit = False
            for doc, score in docs_scores:
                if check_keyword_match(doc.page_content, q["keywords"]):
                    relevant_chunks_retrieved += 1
                    has_hit = True
            if has_hit:
                hits += 1
        
        recall_k = (hits / len(in_domain_q)) * 100
        precision_k = (relevant_chunks_retrieved / total_retrieved_chunks) * 100
        top_k_analysis[k] = {
            "recall": float(recall_k),
            "precision": float(precision_k),
            "total_chunks": total_retrieved_chunks,
            "relevant_chunks": relevant_chunks_retrieved
        }

    # 5. Source Diversity & Coverage
    doc_summary = {}
    for doc_name, count in doc_retrieval_counts.items():
        doc_summary[doc_name] = {
            "retrieval_count": count,
            "avg_distance": float(np.mean(doc_distances[doc_name])),
            "avg_rank": float(np.mean(doc_ranks[doc_name]))
        }

    # 6. Hard Queries Benchmark
    hard_results = []
    hard_hits_r1 = 0
    hard_hits_r3 = 0
    
    for hq in HARD_QUERIES:
        docs_scores = vectorstore.similarity_search_with_score(hq["query"], k=5)
        hit_rank = 0
        for rank, (doc, score) in enumerate(docs_scores, 1):
            if check_keyword_match(doc.page_content, hq["keywords"]):
                hit_rank = rank
                break
        if hit_rank == 1:
            hard_hits_r1 += 1
            hard_hits_r3 += 1
        elif 1 <= hit_rank <= 3:
            hard_hits_r3 += 1
            
        hard_results.append({
            "id": hq["id"],
            "type": hq["type"],
            "query": hq["query"],
            "hit_rank": hit_rank,
            "top1_distance": float(docs_scores[0][1]) if docs_scores else None
        })

    hard_r1 = (hard_hits_r1 / len(HARD_QUERIES)) * 100
    hard_r3 = (hard_hits_r3 / len(HARD_QUERIES)) * 100

    audit_output = {
        "baseline_metrics": {
            "recall_at_1": r1,
            "recall_at_3": r3,
            "recall_at_5": r5,
            "mrr": mrr,
            "avg_distance": avg_dist,
            "median_distance": median_dist,
            "best_distance": best_dist,
            "worst_distance": worst_dist,
            "total_in_domain": len(in_domain_q)
        },
        "ood_rejection": {
            "total_ood_questions": len(OOD_QUESTIONS),
            "native_rejection_rate": 0.0,
            "avg_ood_distance": float(np.mean(ood_distances)),
            "min_ood_distance": float(np.min(ood_distances)),
            "max_ood_distance": float(np.max(ood_distances))
        },
        "threshold_calibration": threshold_report,
        "top_k_tradeoff": top_k_analysis,
        "document_coverage": doc_summary,
        "hard_queries_benchmark": {
            "recall_at_1": hard_r1,
            "recall_at_3": hard_r3,
            "total_hard_queries": len(HARD_QUERIES),
            "details": hard_results
        },
        "in_domain_results": results
    }

    out_file = PROJECT_ROOT / "reports" / "baseline_audit_data.json"
    with open(out_file, 'w', encoding='utf-8') as f:
        json.dump(audit_output, f, indent=2)
        
    print(f"\nBaseline audit completed successfully. Data saved to '{out_file}'.")


if __name__ == "__main__":
    run_baseline_evaluation()
