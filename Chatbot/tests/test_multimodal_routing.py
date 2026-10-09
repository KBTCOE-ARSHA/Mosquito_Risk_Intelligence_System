"""Frontend workflow contracts; runtime behavior is tested with Playwright.

Do not duplicate JavaScript keyword classifiers in Python: such a replica passed
while the actual browser silently submitted Marathi questions as reports.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "static/app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "static/index.html").read_text(encoding="utf-8")


def test_chat_and_report_have_distinct_explicit_event_sources():
    assert 'askForm.addEventListener("submit", (e) => submitMessage(e, false))' in APP
    assert 'reportSubmitBtn.addEventListener("click", (e) => submitMessage(e, true))' in APP
    assert 'const shouldRouteToReports = explicitReport === true' in APP
    assert 'isReportIntent' not in APP
    assert 'reportKeywordRegex' not in APP
    assert 'reportRegionalRegex' not in APP
    assert 'type="button" id="reportSubmitBtn"' in INDEX


def test_report_navigation_only_opens_explicit_feature():
    body = APP.split('function focusReportInput()')[1].split('function closeReportWorkflow()')[0]
    assert 'classList.remove("hidden")' in body
    assert 'fetch(' not in body
    assert 'questionInput.value' not in body
    assert 'data-action="report"' in INDEX
    assert 'Send still asks a chat question' in INDEX
