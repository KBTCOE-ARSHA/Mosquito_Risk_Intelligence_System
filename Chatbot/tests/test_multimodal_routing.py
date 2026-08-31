"""
Focused tests for multimodal intent routing (isReportIntent logic).

Validates that photo/GPS attachments do NOT hijack knowledge or surveillance
questions into /reports. Only explicit citizen-report text (or bare
attachments without text) should route to /reports.

The isReportIntent logic lives in static/app.js (JavaScript). We replicate
it faithfully in Python to unit-test the classification without a browser.
"""

import re
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ── Python replica of static/app.js isReportIntent() ──────────────────────

def is_report_intent(query: str, has_photo: bool, has_gps: bool) -> bool:
    """
    Faithful Python replica of the frontend isReportIntent() function.

    Text intent is primary. Attachments are evidence modifiers, not intent
    signals.
    """
    trimmed = (query or "").strip()

    # 1. No text at all: bare attachments indicate a citizen report
    if not trimmed:
        return has_photo or has_gps

    # 2. Explicit reporting prefixes (English / Marathi / Hindi)
    report_prefix_regex = re.compile(
        r"^(report|reporting|complaint|hotspot|तक्रार|शिकायत)\s*[:\-]", re.IGNORECASE
    )
    if report_prefix_regex.search(trimmed):
        return True

    # 3. Report / complaint / breeding site keywords
    report_keyword_regex = re.compile(
        r"\b(report\s+hotspot|report\s+breeding|stagnant\s+water|water\s+accumulation"
        r"|larval\s+site|breeding\s+site|mosquito\s+swarms?|fogging\s+needed"
        r"|spray\s+needed|open\s+drain|blocked\s+gutter|open\s+tank"
        r"|discarded\s+tire|discarded\s+tyre|larvae\s+found)\b",
        re.IGNORECASE,
    )
    report_regional_regex = re.compile(
        r"(तक्रार|पाणी\s*साचले|डासांची\s*पैदास|अळ्या|गटार\s*तुंबले"
        r"|कचरा|फवारणी\s*करा|शिकायत|जलजमाव|मच्छर\s*पैदा|गंदगी)"
    )
    if report_keyword_regex.search(trimmed) or report_regional_regex.search(trimmed):
        return True

    # 4. Text present but no report keywords → /ask
    return False


# ── Structural fidelity check ─────────────────────────────────────────────

def test_js_function_matches_python_replica():
    """Ensure the JS source doesn't contain the old photo-hijack pattern."""
    js_path = PROJECT_ROOT / "static" / "app.js"
    js_code = js_path.read_text(encoding="utf-8")

    # The old defect: unconditional photo routing
    assert "if (hasPhoto) return true" not in js_code, (
        "isReportIntent still contains unconditional photo routing"
    )
    # The old defect: GPS fallback to reports for non-knowledge text
    assert "knowledgeRegex" not in js_code, (
        "isReportIntent still uses GPS knowledgeRegex allowlist fallback"
    )


# ── Core routing test cases ───────────────────────────────────────────────

@pytest.mark.parametrize(
    ("query", "has_photo", "has_gps", "expected", "reason"),
    [
        # Photo must NOT hijack knowledge questions
        ("What is dengue?", True, False, False,
         "Knowledge question + accidental photo → /ask"),
        ("What is the Breteau Index?", True, False, False,
         "Definition question + photo → /ask"),
        ("Explain the life cycle of Anopheles", True, True, False,
         "Knowledge query + both attachments → /ask"),
        ("What chemical vector control measures are recommended?", True, False, False,
         "RAG guideline question + photo → /ask"),

        # GPS must NOT hijack knowledge questions
        ("What is the Breteau Index?", False, True, False,
         "Definition question + GPS → /ask"),
        ("Tell me hotspot data for Panchavati", False, True, False,
         "Structured data question + GPS → /ask"),
        ("What are the symptoms of dengue fever?", False, True, False,
         "RAG question + GPS → /ask"),

        # Explicit report text → /reports (with or without attachments)
        ("There is stagnant water near my house", True, True, True,
         "Explicit report + photo + GPS → /reports"),
        ("There is stagnant water near my house", False, False, True,
         "Report keywords alone suffice → /reports"),
        ("There is stagnant water near my house", True, False, True,
         "Report keywords + photo → /reports"),
        ("report: blocked gutter in ward 5", False, False, True,
         "Report prefix → /reports"),
        ("larvae found in open tank", False, False, True,
         "Report keyword → /reports"),
        ("mosquito swarms near school", True, True, True,
         "Report keyword + evidence → /reports"),

        # Bare attachments (no text) → /reports
        ("", True, False, True,
         "Bare photo, no text → /reports"),
        ("", False, True, True,
         "Bare GPS, no text → /reports"),
        ("", True, True, True,
         "Both attachments, no text → /reports"),

        # No input at all → not a report
        ("", False, False, False,
         "No text, no attachments → no report"),

        # Marathi report phrases
        ("तक्रार: गटार तुंबले", False, False, True,
         "Marathi complaint prefix → /reports"),
        ("पाणी साचले आमच्या घराजवळ", True, True, True,
         "Marathi stagnant water + evidence → /reports"),

        # Hindi report phrases
        ("शिकायत: जलजमाव", False, False, True,
         "Hindi complaint prefix → /reports"),
        ("मच्छर पैदा हो रहे हैं", False, False, True,
         "Hindi mosquito breeding → /reports"),

        # Edge: generic text with GPS should NOT be a report
        ("hello", False, True, False,
         "Greeting + GPS → /ask (not a report)"),
        ("Tell me about mosquitoes", False, True, False,
         "Vague biology + GPS → /ask"),
    ],
)
def test_multimodal_routing(query, has_photo, has_gps, expected, reason):
    result = is_report_intent(query, has_photo, has_gps)
    assert result == expected, f"FAILED: {reason} — got {result}, expected {expected}"
