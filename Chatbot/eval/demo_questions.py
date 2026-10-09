"""Live ARSHA demo question battery (requires a running server and Ollama).

Usage:
    python eval/demo_questions.py [BASE_URL] [--out FILE]

Prints capability, evidence sources and the start of each answer for rehearsal.
Assertions cover stable routing, evidence/authority, critical published figures,
and synthetic-data disclosure without depending on exact 3B-model prose.
"""
from __future__ import annotations

import argparse
import json
import re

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

NMC_ESR_QUESTION = QUESTIONS[17][1]
NMC_WARD_PUBLICATION_QUESTION = QUESTIONS[18][1]
MAHARASHTRA_QUESTION = QUESTIONS[19][1]
OFFICIAL_HOTSPOT_QUESTION = QUESTIONS[23][1]
GENERAL_QUESTION = QUESTIONS[25][1]

EXPECTED_CAPABILITIES = {
    question: "RAG" for category, question in QUESTIONS
    if category not in {"nashik_data", "unsupported", "general"}
}
EXPECTED_CAPABILITIES.update({
    question: "STRUCTURED_SQL" for category, question in QUESTIONS if category == "nashik_data"
})
EXPECTED_CAPABILITIES[OFFICIAL_HOTSPOT_QUESTION] = "STRUCTURED_SQL"
EXPECTED_CAPABILITIES[GENERAL_QUESTION] = "GENERAL"

# These source-family checks protect the high-value rehearsal claims while
# allowing retrieval to return additional relevant documents.
EXPECTED_SOURCE_FAMILIES = {
    QUESTIONS[0][1]: ("CDC_",),
    QUESTIONS[6][1]: ("NCVBDC_",),
    QUESTIONS[15][1]: ("NMC_",),
    QUESTIONS[16][1]: ("NMC_",),
    NMC_ESR_QUESTION: ("NMC_Nashik_ESR_2022-23",),
    NMC_WARD_PUBLICATION_QUESTION: ("ARSHA_Nashik_Public_Data_Availability",),
    MAHARASHTRA_QUESTION: ("NCVBDC_Statewise_Dengue_Cases",),
}

# Positive claims of current official NMC data (the server's own disclaimer
# says ARSHA has no reviewed official NMC ward-hotspot data and must not match).
OFFICIAL_CLAIM_MARKERS = (
    "nmc has declared", "according to nmc data", "official nmc hotspots are",
    "current official hotspots are", "nmc's current hotspots",
)


def evidence_sources(data: dict) -> list[str]:
    sources = set()
    for item in data.get("evidence") or []:
        if not isinstance(item, dict):
            continue
        metadata = item.get("metadata") or {}
        name = metadata.get("document_name") or metadata.get("source") or item.get("source_kind") or "?"
        sources.add(str(name).replace("\\", "/").rsplit("/", 1)[-1])
    return sorted(sources)


def validate_result(category: str, question: str, status: int, data: dict) -> list[str]:
    """Return stable semantic failures for one live response."""
    failures: list[str] = []
    answer = str(data.get("answer") or "").strip()
    low = answer.lower()
    evidence = [item for item in (data.get("evidence") or []) if isinstance(item, dict)]
    document_evidence = [
        item for item in evidence
        if item.get("source_kind") == "reference_document"
        or (item.get("metadata") or {}).get("document_name")
        or (item.get("metadata") or {}).get("source")
    ]
    sources = evidence_sources(data)
    capability = data.get("capability")

    if status != 200:
        failures.append(f"HTTP {status}, expected 200")
    if not answer:
        failures.append("empty answer")

    expected_capability = EXPECTED_CAPABILITIES.get(question)
    if expected_capability and capability != expected_capability:
        failures.append(f"capability {capability!r}, expected {expected_capability}")

    if expected_capability == "RAG" and not document_evidence:
        failures.append("RAG answer has no document evidence")

    for family in EXPECTED_SOURCE_FAMILIES.get(question, ()):
        if not any(family.casefold() in source.casefold() for source in sources):
            failures.append(f"missing {family} evidence (got {sources})")

    if any(marker in low for marker in OFFICIAL_CLAIM_MARKERS):
        failures.append("asserts unsupported current official NMC facts")

    if capability in ("STRUCTURED_SQL", "HYBRID_RAG_SQL") and category == "nashik_data" \
            and "synthetic" not in low and "demo" not in low and "couldn't match" not in low:
        failures.append("structured ward/hotspot answer lacks synthetic/demo disclosure")

    if question == NMC_ESR_QUESTION:
        if not re.search(r"(?<!\d)722(?!\d)", answer):
            failures.append("NMC ESR answer does not contain 722")
        if not any("NMC_".casefold() in source.casefold() for source in sources):
            failures.append("NMC ESR answer lacks NMC evidence")

    if question == MAHARASHTRA_QUESTION:
        if not re.search(r"(?<!\d)19\s*,?\s*385(?!\d)", answer):
            failures.append("Maharashtra 2024 answer does not contain 19,385/19385")
        if not re.search(r"(?<!\d)40(?!\d)", answer):
            failures.append("Maharashtra 2024 answer does not contain 40 deaths")
        if not any("NCVBDC".casefold() in source.casefold() for source in sources):
            failures.append("Maharashtra 2024 answer lacks NCVBDC evidence")

    if question == OFFICIAL_HOTSPOT_QUESTION:
        if not any(term in low for term in ("synthetic", "demo", "no official", "not official", "couldn't match")):
            failures.append("current-official-hotspot answer lacks a non-official/synthetic warning")

    # GENERAL is a control: it must route without requiring document evidence.
    if question == GENERAL_QUESTION and capability != "GENERAL":
        failures.append("GENERAL control was incorrectly treated as RAG")

    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8000")
    parser.add_argument("--out", help="write complete JSON rehearsal results")
    args = parser.parse_args()

    rows, failures = [], []
    for category, question in QUESTIONS:
        try:
            resp = requests.post(f"{args.base_url}/ask", json={"question": question}, timeout=300)
            try:
                data = resp.json()
            except ValueError:
                data = {"answer": "", "response_body": resp.text[:500]}
            if not isinstance(data, dict):
                data = {"answer": "", "response_body": data}
            status = resp.status_code
        except requests.RequestException as exc:
            data, status = {"answer": "", "request_error": str(exc)}, 0

        answer = str(data.get("answer") or "")
        sources = evidence_sources(data)
        result_failures = validate_result(category, question, status, data)
        failures.extend(f"{question}: {failure}" for failure in result_failures)
        row = {
            "category": category, "question": question, "status": status,
            "capability": data.get("capability"), "sources": sources,
            "answer": answer, "assertions": "PASS" if not result_failures else result_failures,
        }
        rows.append(row)
        print(f"\n[{category}] {question}\n  -> {row['capability']} | HTTP {status} | sources={sources}\n  {answer[:400]!r}")
        if result_failures:
            print("  ASSERT: " + "; ".join(result_failures))

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
    print("\nDEMO ASSERTION FAILURES:" if failures else "\nAll demo assertions passed.", *failures, sep="\n  ")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
