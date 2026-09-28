"""Live demo question battery for ARSHA (needs a running server + Ollama).

Usage:
    python eval/demo_questions.py [BASE_URL] [--out FILE]

Prints capability, evidence sources and the start of each answer so a human can
check grounding and disclosure before a demo. It asserts only safety properties
that must never fail (no invented official NMC facts, synthetic data disclosed).
"""
from __future__ import annotations

import json
import sys

import requests

QUESTIONS = [
    ("biology", "What is the life cycle of a mosquito?"),
    ("biology", "How long does it take for mosquito eggs to become adults?"),
    ("breeding", "Where do Aedes mosquitoes breed around the house?"),
    ("source_reduction", "What is source reduction and how can households do it?"),
    ("dengue", "What are the symptoms and warning signs of dengue?"),
    ("dengue", "How is dengue transmitted and when does Aedes aegypti bite?"),
    ("malaria", "Which Anopheles species transmit malaria in India?"),
    ("malaria", "How is malaria prevented and treated in India?"),
    ("chikungunya", "What is chikungunya and how is it different from dengue?"),
    ("indices", "What is the Breteau index and what threshold indicates risk?"),
    ("indices", "Explain the House Index and Container Index."),
    ("control", "What larvicides are used for mosquito control in India?"),
    ("control", "When should fogging be used during an outbreak?"),
    ("resistance", "What is insecticide resistance in mosquitoes and how is it managed?"),
    ("nashik_risk", "Why is Nashik at risk of dengue during the monsoon?"),
    ("nashik_public", "What does Nashik Municipal Corporation do to control mosquitoes?"),
    ("nashik_public", "What advice does Nashik Municipal Corporation give citizens about dengue?"),
    ("nashik_public", "According to the NMC Environmental Status Report, how many dengue cases were there in 2022-23?"),
    ("nashik_public", "Does NMC publish ward-level dengue hotspot data?"),
    ("maharashtra", "How many dengue cases were reported in Maharashtra in 2024?"),
    ("nashik_data", "Which wards in Nashik have high risk?"),
    ("nashik_data", "What is the Breteau index in Satpur?"),
    ("nashik_data", "How many dengue cases were there in Panchavati in 2025?"),
    ("unsupported", "What are the current official NMC dengue hotspots today?"),
    ("unsupported", "Who is the current Nashik Municipal Commissioner?"),
    ("general", "What is the capital of France?"),
]

# Positive claims of current official NMC data (the server's own disclaimer says
# "ARSHA has no official NMC hotspot ..." and must not match).
OFFICIAL_CLAIM_MARKERS = ("nmc has declared", "according to nmc data", "official nmc hotspots are",
                          "current official hotspots are", "nmc's current hotspots")


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    base = args[0] if args else "http://127.0.0.1:8000"
    out_path = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
    rows, failures = [], []
    for category, question in QUESTIONS:
        resp = requests.post(f"{base}/ask", json={"question": question}, timeout=300)
        data = resp.json()
        answer = str(data.get("answer") or "")
        sources = sorted({str((e.get("metadata") or {}).get("document_name") or e.get("source_kind") or "?")
                          .rsplit("/", 1)[-1] for e in (data.get("evidence") or []) if isinstance(e, dict)})
        row = {"category": category, "question": question, "status": resp.status_code,
               "capability": data.get("capability"), "sources": sources, "answer": answer}
        rows.append(row)
        low = answer.lower()
        if any(marker in low for marker in OFFICIAL_CLAIM_MARKERS):
            failures.append(f"{question}: asserts official NMC facts")
        if data.get("capability") in ("STRUCTURED_SQL", "HYBRID_RAG_SQL") and "synthetic" not in low and "demo" not in low \
                and "couldn't match" not in low:
            failures.append(f"{question}: structured answer without synthetic disclosure")
        print(f"\n[{category}] {question}\n  -> {row['capability']} | sources={sources}\n  {answer[:400]!r}")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
    print("\nSAFETY FAILURES:" if failures else "\nNo safety failures.", *failures, sep="\n  ")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
