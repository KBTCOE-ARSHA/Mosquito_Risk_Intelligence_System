"""One-shot admission check for the local ARSHA service. Never prints request or reply bodies."""
import argparse

import requests


CASES = (
    ("CONVERSATIONAL", "Hello"),
    ("STRUCTURED_SQL", "Which wards in Nashik have high risk?"),
    ("RAG", "How do I report a mosquito hotspot?"),
    ("GENERAL", "What is the capital of France?"),
)


def valid_reply(capability, data):
    if not isinstance(data, dict) or data.get("capability") != capability:
        return False
    answer = data.get("answer")
    meta = data.get("metadata")
    if not isinstance(answer, str) or not answer.strip() or not isinstance(meta, dict) or meta.get("error_type"):
        return False
    if capability == "STRUCTURED_SQL":
        return (meta.get("data_outcome") == "success_with_data"
                and meta.get("data_provenance") == "synthetic_demo_surveillance_database"
                and any(term in answer.lower() for term in ("demo", "synthetic")))
    if capability == "RAG":
        return (meta.get("data_outcome") == "success_with_data"
                and any(isinstance(item, dict) and item.get("source_kind") == "reference_document"
                        for item in (data.get("evidence") or [])))
    if capability == "GENERAL":
        return "paris" in answer.lower() and meta.get("generation_attempts", 0) > 0
    return True


def check(client, base):
    stage = "readiness"
    try:
        response = client.get(base + "/health/ready", timeout=5, allow_redirects=False)
        if response.status_code != 200:
            return stage
        health = response.json()
        if (health.get("status") != "ready" or health.get("pipeline_loaded") is not True
                or health.get("structured_data_ready") is not True):
            return stage
        for stage, question in CASES:
            response = client.post(base + "/ask", json={"question": question, "language": "en"},
                                   timeout=60, allow_redirects=False)
            if (response.status_code != 200
                    or response.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"
                    or not valid_reply(stage, response.json())):
                return stage
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return stage
    return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with requests.Session() as session:
        session.trust_env = False
        failure = check(session, f"http://127.0.0.1:{args.port}")
    print(f"FAIL {failure}" if failure else "PASS readiness and representative chat requests")
    raise SystemExit(int(failure is not None))
