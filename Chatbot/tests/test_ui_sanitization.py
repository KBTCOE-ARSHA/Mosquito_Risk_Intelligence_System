"""
Regression tests for Citizen UI Sanitization and Presentation Layer.
Mosquito RAG Nashik

Verifies:
  - sanitizeCitizenText() strips leaked internal retrieval metadata:
      * Chunk IDs & headers ([Chunk N], [Chunk N] | Source: ...)
      * Local Windows & POSIX filesystem paths (D:\\..., /path/to/...)
      * Document filenames (e.g. who_guidelines.pdf)
      * Raw JSON data dumps & SQL accordions
      * Debug & metadata markers (DEBUG, INTERNAL, METADATA)
      * Source attribution footnote blocks (Sources:\n[1] ...)
  - Normal citizen answer text, numbers, markdown, and multilingual content (Marathi, Hindi) are preserved.
  - static/app.js buildAssistantMessage() does NOT expose internal route pills, model names, timing chips, or source cards.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = PROJECT_ROOT / "static"
APP_JS_PATH = STATIC_DIR / "app.js"


def run_js_sanitize(input_text: str) -> str:
    """Execute the exact sanitizeCitizenText function from static/app.js via Node.js."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    
    # Extract the sanitizeCitizenText function definition from app.js
    func_match = re.search(
        r"function sanitizeCitizenText\(text\)\s*\{[\s\S]*?\n  \}", js_code
    )
    assert func_match is not None, "sanitizeCitizenText function not found in static/app.js"
    
    script = f"""
{func_match.group(0)}
const input = {json.dumps(input_text)};
process.stdout.write(sanitizeCitizenText(input));
"""
    result = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout


def run_js_ask_headers(role: str, token: str = "") -> dict:
    """Execute the exact staff-token/header helpers from static/app.js via Node.js."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    token_const = re.search(r'const STAFF_TOKEN_KEY = "[^"]+";', js_code)
    get_token_fn = re.search(r"function getStaffToken\(\)\s*\{[\s\S]*?\n  \}", js_code)
    headers_fn = re.search(r"function buildAskHeaders\(\)\s*\{[\s\S]*?\n  \}", js_code)
    assert token_const is not None, "STAFF_TOKEN_KEY constant not found in static/app.js"
    assert get_token_fn is not None, "getStaffToken function not found in static/app.js"
    assert headers_fn is not None, "buildAskHeaders function not found in static/app.js"

    script = f"""
const values = new Map();
const sessionStorage = {{
  getItem: (key) => values.has(key) ? values.get(key) : null,
  setItem: (key, value) => values.set(key, value),
  removeItem: (key) => values.delete(key),
}};
{token_const.group(0)}
let currentRole = {json.dumps(role)};
{get_token_fn.group(0)}
{headers_fn.group(0)}
const token = {json.dumps(token)};
if (token) sessionStorage.setItem(STAFF_TOKEN_KEY, token);
try {{
  process.stdout.write(JSON.stringify({{ headers: buildAskHeaders() }}));
}} catch (error) {{
  process.stdout.write(JSON.stringify({{ error: error.message }}));
}}
"""
    result = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(result.stdout)


def run_js_conversation_storage(role: str, stored: list, in_memory: list | None = None,
                                action: str = "load") -> dict:
    """Execute the real conversation storage boundary without booting the whole UI."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    start = js_code.index("  function publicSourceLabels")
    end = js_code.index("  function renderConversationList", start)
    storage_functions = js_code[start:end]
    script = f"""
const STORAGE_KEY = "mosquito_rag_conversations_v1";
const values = new Map([[STORAGE_KEY, JSON.stringify({json.dumps(stored)})]]);
const localStorage = {{
  getItem: (key) => values.has(key) ? values.get(key) : null,
  setItem: (key, value) => values.set(key, value),
  removeItem: (key) => values.delete(key),
}};
const window = {{ addEventListener() {{}} }};
const document = {{ getElementById: () => ({{ checked: true, addEventListener() {{}} }}) }};
function tryStorage(operation) {{ operation(); }}
let currentRole = {json.dumps(role)};
let conversations = {json.dumps(in_memory or [])};
{storage_functions}
if ({json.dumps(action)} === "load") loadConversationsFromStorage();
if ({json.dumps(action)} === "save") saveConversationsToStorage();
process.stdout.write(JSON.stringify({{
  conversations,
  stored: JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"),
}}));
"""
    result = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(result.stdout)


# ── 1. Structural Checks on static/app.js ──

def test_staff_token_is_tab_only_and_never_placed_in_a_url():
    """Staff credentials must not be persisted in localStorage or embedded in links."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    assert "localStorage.getItem(STAFF_TOKEN_KEY)" not in js_code
    assert "localStorage.setItem(STAFF_TOKEN_KEY" not in js_code
    assert "?token=" not in js_code


def test_persisted_history_is_explicitly_public_and_strips_photo_gps_and_internal_payloads():
    stored = [
        {"id": "legacy", "messages": [{"role": "assistant", "data": {"answer": "legacy secret"}}]},
        {"id": "staff", "access_mode": "staff", "messages": [
            {"role": "assistant", "data": {"answer": "staff-only answer"}}
        ]},
        {"id": "citizen", "access_mode": "citizen", "title": "Public chat", "messages": [
            {"role": "user", "text": "My report", "media": {
                "photoDataUrl": "data:image/jpeg;base64,PRIVATEPHOTO",
                "photoName": "site.jpg", "hasGps": True,
                "gpsCoords": {"latitude": 19.9975, "longitude": 73.7898, "accuracy": 4.0},
            }},
            {"role": "assistant", "data": {
                "answer": "Public prevention guidance",
                "sources": [
                    {"title": "Public health guidance", "document_id": "doc_internal_123"},
                    {"document": "raw/docs/Guide.pdf", "chunk_id": 42},
                    {"document": "private/notes.pdf"},
                    {"title": "C:\\private\\corpus.txt"},
                ],
                "metadata": {"route": "rag", "data_provenance": "reference_guideline_corpus",
                             "sql": "SELECT protected", "internal_trace": "secret"},
            }},
            {"role": "report", "report": {
                "report_id": "rpt_receipt", "status": "pending_verification",
                "reviewed_by": "staff_secret", "admin_notes": "protected note",
                "latitude": 19.9975, "image_url": "/reports/rpt_receipt/image",
            }},
        ]},
    ]

    result = run_js_conversation_storage("citizen", stored)
    assert [conversation["id"] for conversation in result["conversations"]] == ["citizen"]
    serialized = json.dumps(result["stored"])
    for secret in (
        "legacy secret", "staff-only answer", "PRIVATEPHOTO", "19.9975", "73.7898",
        "doc_internal_123", "SELECT protected", "staff_secret", "protected note", "image_url",
    ):
        assert secret not in serialized
    assert "Public prevention guidance" in serialized
    assert "Public health guidance" in serialized
    assert result["stored"][0]["messages"][1]["data"]["sources"] == [
        "Public health guidance", "Guide.pdf",
    ]
    assert result["stored"][0]["access_mode"] == "citizen"


def test_staff_conversations_are_memory_only_and_role_or_auth_changes_reset_context():
    public_history = [{"id": "public", "access_mode": "citizen", "messages": []}]
    staff_memory = [{"id": "staff", "access_mode": "staff", "messages": [
        {"role": "assistant", "data": {"answer": "protected staff corpus answer"}}
    ]}]
    result = run_js_conversation_storage("administrator", public_history, staff_memory, action="save")
    assert result["stored"] == public_history
    assert "protected staff corpus answer" not in json.dumps(result["stored"])

    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    role_handler = js_code[js_code.index('saveRoleBtn.addEventListener("click"'):
                           js_code.index("updateRoleUI();", js_code.index('saveRoleBtn.addEventListener("click"')) + 300]
    assert "resetConversationContextForRole();" in role_handler
    ask_failure = js_code[js_code.index("if (!response.ok)", js_code.index('fetch("/ask"')):
                          js_code.index("} else {", js_code.index("if (!response.ok)", js_code.index('fetch("/ask"')))]
    assert "invalidateChatStaffSession();" in ask_failure

    reset_start = js_code.index("function resetConversationContextForRole()")
    reset_end = js_code.index("function invalidateChatStaffSession()", reset_start)
    reset_body = js_code[reset_start:reset_end]
    assert "activeRequestId++;" in reset_body
    assert "finishRequest();" in reset_body


def test_ask_headers_authenticate_staff_but_leave_public_requests_anonymous():
    """Only a selected staff role with a tab-scoped token sends bearer auth to /ask."""
    public_headers = run_js_ask_headers("citizen", "must-not-leak")
    staff_headers = run_js_ask_headers("field_worker", "field-token")
    admin_headers = run_js_ask_headers("administrator", "admin-token")
    staff_without_token = run_js_ask_headers("field_worker")

    assert public_headers["headers"] == {"Content-Type": "application/json"}
    assert staff_headers["headers"]["Authorization"] == "Bearer field-token"
    assert admin_headers["headers"]["Authorization"] == "Bearer admin-token"
    assert staff_without_token == {"error": "Staff token is required for staff chat requests."}


def test_app_js_omits_internal_metadata_in_assistant_message():
    """Verify buildAssistantMessage in app.js does NOT render internal diagnostic HTML."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    
    # Extract buildAssistantMessage function body
    match = re.search(r"function buildAssistantMessage\(data\)\s*\{([\s\S]*?)\n  \}", js_code)
    assert match is not None, "buildAssistantMessage function not found in app.js"
    fn_body = match.group(1)
    
    # Internal retrieval & diagnostic variables should NOT be rendered in assistant message
    assert "sourcesHTML" not in fn_body, "sourcesHTML should not be present in buildAssistantMessage"
    assert "sqlHTML" not in fn_body, "sqlHTML should not be present in buildAssistantMessage"
    assert "timingHTML" not in fn_body, "timingHTML should not be present in buildAssistantMessage"
    assert "Verified Sources & Attributions" not in fn_body, "Sources title should not be present"
    assert "route-badge-row" not in fn_body, "Route badge row should not be in normal assistant message"
    assert "model-name" not in fn_body, "Model name should not be rendered in normal assistant message"
    
    # sanitizeCitizenText must be called on answer
    assert "sanitizeCitizenText(answer)" in fn_body, "sanitizeCitizenText must be invoked on answer"


SYNTHETIC_DEMO_PROVENANCE = "synthetic_demo_surveillance_database"


def run_js_demo_notes(metadata_list: list) -> list:
    """Run the exact demoDataNote function from static/app.js over metadata objects."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    const_match = re.search(r'const SYNTHETIC_DEMO_PROVENANCE = "[^"]+";', js_code)
    assert const_match is not None, "SYNTHETIC_DEMO_PROVENANCE constant not found in app.js"
    func_match = re.search(r"function demoDataNote\(metadata\)\s*\{[\s\S]*?\n  \}", js_code)
    assert func_match is not None, "demoDataNote(metadata) function not found in app.js"

    script = (
        const_match.group(0) + "\n" + func_match.group(0)
        + f"\nconst cases = {json.dumps(metadata_list)};"
        + "\nprocess.stdout.write(JSON.stringify(cases.map(function (m) { return demoDataNote(m); })));"
    )
    result = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(result.stdout)


def test_app_js_labels_demo_data_from_backend_provenance():
    """Structured/hybrid answers must carry a demo-data label; RAG and system must not."""
    structured, hybrid, rag, system = run_js_demo_notes([
        {"route": "structured", "data_provenance": SYNTHETIC_DEMO_PROVENANCE},
        {"route": "hybrid", "data_provenance": SYNTHETIC_DEMO_PROVENANCE},
        {"route": "rag", "data_provenance": "reference_guideline_corpus"},
        {"route": "system", "data_provenance": "system_capabilities_metadata"},
    ])

    assert "demo" in structured.lower()
    assert "demo" in hybrid.lower()
    assert "guidance" in hybrid.lower(), "hybrid note must separate real guidance from demo figures"
    assert rag == "", "RAG-only answers must not be labelled demo data"
    assert system == "", "system answers must not be labelled demo data"

    # The label is rendered inside the assistant bubble, so it survives the welcome banner.
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    fn_body = re.search(
        r"function buildAssistantMessage\(data\)\s*\{([\s\S]*?)\n  \}", js_code
    ).group(1)
    assert "demoDataNote(" in fn_body and "demo-note" in fn_body


def test_demo_note_wording_is_unchanged():
    """The citizen-facing wording is the contract; provenance rewiring must not alter it."""
    structured, hybrid = run_js_demo_notes([
        {"route": "structured", "data_provenance": SYNTHETIC_DEMO_PROVENANCE},
        {"route": "hybrid", "data_provenance": SYNTHETIC_DEMO_PROVENANCE},
    ])
    assert structured == (
        "Ward figures shown here are demo values, "
        "not official Nashik surveillance records."
    )
    assert hybrid == (
        "Health guidance comes from reference material; the ward figures shown here "
        "are demo values, not official Nashik surveillance records."
    )


def test_missing_provenance_never_produces_a_demo_notice():
    """
    The backend is the only source of provenance.

    A response without data_provenance gets no notice, whatever its route says —
    the regression guard against the old route-based inference returning.
    """
    notes = run_js_demo_notes([
        {"route": "structured"},                          # legacy response, field absent
        {"route": "hybrid"},                              # legacy response, field absent
        {"route": "structured", "data_provenance": None},
        {"route": "hybrid", "data_provenance": None},
        {"route": "error"},
        {"route": "refusal"},
        {},
    ])
    assert notes == [""] * 7, f"provenance-free responses must not be labelled: {notes}"


def test_route_alone_cannot_trigger_a_demo_notice():
    """Changing ONLY metadata.route must never flip the notice on."""
    routes = ["structured", "hybrid", "rag", "system", "error", "refusal", "unknown", ""]
    without = run_js_demo_notes([{"route": r} for r in routes])
    assert set(without) == {""}, f"route alone produced a notice: {without}"

    # Same routes, now carrying the backend label — only then does the notice appear.
    with_label = run_js_demo_notes(
        [{"route": r, "data_provenance": SYNTHETIC_DEMO_PROVENANCE} for r in routes]
    )
    assert all(note for note in with_label), "backend label must drive the notice"


def test_app_js_does_not_infer_provenance_from_route():
    """The old `route === "structured"` inference must be gone from the source."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    func_body = re.search(
        r"function demoDataNote\(metadata\)\s*\{([\s\S]*?)\n  \}", js_code
    ).group(1)
    assert "data_provenance" in func_body, "provenance must come from metadata.data_provenance"
    assert 'route === "structured"' not in func_body, "route must not decide provenance"


# ── 2. Leakage Sanitization Tests ──

def test_sanitize_removes_chunk_headers():
    """Chunk header lines like '[Chunk 1] | Source: ...' must be stripped."""
    raw = (
        "[Chunk 1] | Source: D:\\CLAUDE-WORKSPACE\\ARSHA\\who.pdf | Chunk ID: 5\n"
        "Aedes aegypti mosquitoes breed in clean, stagnant water."
    )
    sanitized = run_js_sanitize(raw)
    assert "[Chunk 1]" not in sanitized
    assert "Chunk ID" not in sanitized
    assert "CLAUDE-WORKSPACE" not in sanitized
    assert "Aedes aegypti mosquitoes breed in clean, stagnant water." in sanitized


def test_sanitize_removes_inline_chunk_citations():
    """Inline chunk tags like '[Chunk 1]' and '[Chunk 1, Chunk 2]' must be stripped."""
    raw = "Temephos is recommended at 1 ppm dosage [Chunk 41]. Apply weekly [Chunk 1, Chunk 2]."
    sanitized = run_js_sanitize(raw)
    assert "[Chunk" not in sanitized
    assert "Chunk 41" not in sanitized
    assert "Temephos is recommended at 1 ppm dosage." in sanitized
    assert "Apply weekly." in sanitized


def test_sanitize_removes_windows_and_posix_filesystem_paths():
    """Local filesystem paths must never leak into citizen output."""
    raw = (
        "Refer to D:\\CLAUDE-WORKSPACE\\ARSHA\\mosquito-rag-nashik\\raw\\docs\\NCVBDC_Mosquito_Control_Guidelines.txt "
        "and /var/data/models/guidelines.pdf for standard operating procedures."
    )
    sanitized = run_js_sanitize(raw)
    assert "CLAUDE-WORKSPACE" not in sanitized
    assert "NCVBDC" not in sanitized
    assert "/var/data" not in sanitized
    assert "standard operating procedures." in sanitized


def test_sanitize_removes_document_filenames():
    """Document filenames (.pdf, .txt) must not be exposed to citizens."""
    raw = "Based on who_guidelines.pdf and NCVBDC_manual.pdf, fogging is advised."
    sanitized = run_js_sanitize(raw)
    assert "who_guidelines.pdf" not in sanitized
    assert "NCVBDC_manual.pdf" not in sanitized
    assert "fogging is advised." in sanitized


def test_sanitize_removes_raw_json_and_debug_markers():
    """Raw JSON dumps and debug markers must be stripped."""
    raw = (
        "DEBUG: retrieval score 0.892\n"
        '[{"ward_name": "Ward 5", "breteau_index": 45.2}]\n'
        "INTERNAL: cache hit\n"
        "Ward 5 recorded a Breteau Index of 45.2 in July."
    )
    sanitized = run_js_sanitize(raw)
    assert "DEBUG:" not in sanitized
    assert "INTERNAL:" not in sanitized
    assert '{"ward_name"' not in sanitized
    assert "Ward 5 recorded a Breteau Index of 45.2 in July." in sanitized


def test_sanitize_removes_leaked_sources_blocks():
    """Trailing sources bibliography blocks must be stripped."""
    raw = (
        "Clean stagnant water containers weekly.\n\n"
        "Sources:\n"
        "[1] who_guidelines.pdf, p. 45\n"
        "[2] nvbdcp_manual.pdf"
    )
    sanitized = run_js_sanitize(raw)
    assert "who_guidelines.pdf" not in sanitized
    assert "Clean stagnant water containers weekly." in sanitized


def test_sanitize_removes_fallback_technical_guidance_header():
    """Fallback banner 'Retrieved Technical Guidance:' must be removed."""
    raw = (
        "Retrieved Technical Guidance:\n\n"
        "[Chunk 1] Cover all overhead water storage tanks.\n\n"
        "---\n\n"
        "[Chunk 2] Introduce Gambusia affinis fish in fountains."
    )
    sanitized = run_js_sanitize(raw)
    assert "Retrieved Technical Guidance:" not in sanitized
    assert "[Chunk" not in sanitized
    assert "Cover all overhead water storage tanks." in sanitized
    assert "Introduce Gambusia affinis fish in fountains." in sanitized


# ── 3. Citizen Answer Preservation Tests ──

def test_preserves_clean_english_answer():
    """Standard English answers with markdown must remain intact."""
    raw = (
        "**Simple Mosquito Prevention Tips:**\n"
        "1. Empty and scrub water coolers once a week.\n"
        "2. Dispose of old tyres and unused coconut shells.\n"
        "3. Keep water tanks tightly closed."
    )
    sanitized = run_js_sanitize(raw)
    assert sanitized == raw


def test_preserves_marathi_answer():
    """Marathi answers must be preserved with full Devanagari script integrity."""
    raw = "नाशिक ईस्ट मध्ये जुलै महिन्यात अळ्यांचे निर्देशांक (Breteau Index) ४५.२ होते."
    sanitized = run_js_sanitize(raw)
    assert sanitized == raw


def test_preserves_hindi_answer():
    """Hindi answers must be preserved with full Devanagari script integrity."""
    raw = "नासिक ईस्ट में जुलाई के लार्वा सूचकांक ४५.२ दर्ज किए गए।"
    sanitized = run_js_sanitize(raw)
    assert sanitized == raw


def test_preserves_structured_facts_and_numbers():
    """Structured data numbers, percentages, dosages, and ward entities must be preserved."""
    raw = "In Ward 12, the total dengue cases is **289**. Temephos dosage is 1 ppm."
    sanitized = run_js_sanitize(raw)
    assert "Ward 12" in sanitized
    assert "289" in sanitized
    assert "1 ppm" in sanitized


def test_sanitize_empty_and_null_inputs():
    """Empty or whitespace strings must return empty string safely."""
    assert run_js_sanitize("") == ""
    assert run_js_sanitize("   ") == ""
