"""Post-fix end-to-end smoke tests for the Mosquito RAG Nashik UI."""
import sys
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

mock_main = MagicMock()
mock_pipeline = MagicMock()
mock_pipeline.answer.return_value = {
    "answer": "Test answer",
    "sources": [],
    "metadata": {"route": "rag", "model": "test"},
}
mock_main.RAGPipeline.return_value = mock_pipeline
sys.modules["src.main"] = mock_main

for mod in [
    "src.llm", "src.vectorstore",
    "langchain", "langchain_community", "chromadb", "pinecone",
    "sentence_transformers", "rank_bm25",
]:
    sys.modules.setdefault(mod, MagicMock())

# Stub only a mock this module installed itself. Another test module may already
# have imported the real src.vectorstore, and mutating that module would leak a
# fake Pinecone key into every later test in the session.
_vectorstore = sys.modules["src.vectorstore"]
if isinstance(_vectorstore, MagicMock):
    _vectorstore.PINECONE_API_KEY = "fake"
    _vectorstore.PINECONE_INDEX_NAME = "fake-index"
    _vectorstore.get_vectorstore = MagicMock()

from fastapi.testclient import TestClient
from src.api import app  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)
passed = 0
failed = 0


def check(label, condition, detail=""):
    global passed, failed
    if condition:
        print(f"PASS: {label}")
        passed += 1
    else:
        print(f"FAIL: {label}" + (f" [{detail}]" if detail else ""))
        failed += 1


# ── /ui HTML structure ──
r = client.get("/ui")
check("/ui responds 200", r.status_code == 200, str(r.status_code))
check("/ui content-type is text/html", "text/html" in r.headers.get("content-type", ""))
body = r.text
check("chatStream present", "chatStream" in body)
check("askForm present", "askForm" in body)
check("questionInput present", "questionInput" in body)
check("statusIndicator present", "statusIndicator" in body)
check("welcomeBanner present", "welcomeBanner" in body)
check("infoModal present", "infoModal" in body)
check("chip-btn sample queries present", "chip-btn" in body)
check("langSelect present in UI HTML", "langSelect" in body)
check("voiceBtn present in UI HTML", "voiceBtn" in body)
check("photoBtn present in UI HTML", "photoBtn" in body)
check("gpsBtn present in UI HTML", "gpsBtn" in body)
check("public UI omits admin controls", "adminModal" not in body and "adminBtn" not in body)
check("meta description present", 'name="description"' in body)
check("CSS link present", "/static/style.css" in body)
check("JS script present", "/static/app.js" in body)

# ── static files ──
for path in ["/static/style.css", "/static/app.js"]:
    r2 = client.get(path)
    check(f"{path} responds 200", r2.status_code == 200, str(r2.status_code))

# ── protected staff dashboard shell ──
r = client.get("/dashboard")
check("/dashboard responds 200", r.status_code == 200, str(r.status_code))
check("dashboard retains advisory AI review boundary", "AI Assessment — Advisory" in r.text)
check("dashboard has reports tab button", "tabReportsBtn" in r.text)
check("dashboard has candidates tab button", "tabCandidatesBtn" in r.text)
check("dashboard has GIS tab button", "tabGisBtn" in r.text)
check("dashboard has reports section", "reportsSection" in r.text)
check("dashboard has candidates section", "candidatesSection" in r.text)
check("dashboard has GIS section", "gisSection" in r.text)
check("dashboard has operational map SVG", "operationalMapSvg" in r.text)
check("dashboard has operational GIS disclaimer", "INTERNAL OPERATIONAL DATA — NOT OFFICIAL NMC SURVEILLANCE" in r.text)
check("dashboard has candidate operational disclaimer", "Hotspot candidates are internal operational triage objects" in r.text)
check("dashboard has candidate filter buttons", 'data-candidate-status="pending_operational_review"' in r.text)
check("dashboard has candidate proposal box template", "candidate-proposal-box" in r.text)
check("dashboard JS includes proposeCandidate", "proposeCandidate(" in r.text)
check("dashboard JS includes decideCandidate", "decideCandidate(" in r.text)
check("dashboard JS includes toggleCandidateEvents", "toggleCandidateEvents(" in r.text)
check("dashboard JS includes renderCandidateCard", "renderCandidateCard(" in r.text)
check("dashboard JS includes loadGisData", "loadGisData(" in r.text)
check("dashboard JS includes renderOperationalMap", "renderOperationalMap(" in r.text)
check("dashboard JS includes renderCandidateInspector", "renderCandidateInspector(" in r.text)
check("dashboard JS includes renderUnmappedItem", "renderUnmappedItem(" in r.text)

# ── JS correctness checks ──
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
with open(STATIC_DIR / "app.js", encoding="utf-8") as fh:
    js = fh.read()
check("inList uses string sentinel 'ul'", "inList = 'ul'" in js)
check("inList uses string sentinel 'ol'", "inList = 'ol'" in js)
check("inList never set to boolean true", "inList = true" not in js)
check("retry uses dataset not innerHTML attr", "retryBtn.dataset.query = originalQuery" in js)
check("chip listener guards isRequestPending", "if (isRequestPending) return;" in js)
check("network error uses concatenation not template literal XSS", 'appendAssistantError("Network connection error: "' in js)
check("language parameter passed in fetch payload", "language:" in js)
check("isReportIntent does NOT unconditionally route photos to reports", "if (hasPhoto) return true" not in js)
check("no native alert() dialogs remain", "alert(" not in js)
check("voice/photo/GPS warnings render in-chat", js.count("appendAssistantWarning(") >= 5)

# ── CSS correctness checks ──
with open(STATIC_DIR / "style.css", encoding="utf-8") as fh:
    css = fh.read()
check("typing-dots 3rd span has animation-delay", "nth-child(3)" in css)
check("modal-body has max-height", "max-height: 70vh" in css)
check("modal-body has overflow-y", "overflow-y: auto" in css)
check("dashboard-tabs defined in CSS", ".dashboard-tabs" in css)
check("dashboard-tab-btn defined in CSS", ".dashboard-tab-btn" in css)
check("candidate-operational-disclaimer defined in CSS", ".candidate-operational-disclaimer" in css)
check("candidate-nonauth-warning defined in CSS", ".candidate-nonauth-warning" in css)
check("candidate-proposal-box defined in CSS", ".candidate-proposal-box" in css)
check("operational-gis-layout defined in CSS", ".operational-gis-layout" in css)
check("gis-pin defined in CSS", ".gis-pin" in css)
check("gis-filter-btn defined in CSS", ".gis-filter-btn" in css)

# ── Demo GIS map: in-SVG provenance disclaimers (static/map.html) ──
map_html = (STATIC_DIR / "map.html").read_text(encoding="utf-8")
check("map SVG keeps NOT OFFICIAL NMC SURVEILLANCE", "NOT OFFICIAL NMC SURVEILLANCE" in map_html)
check("map SVG keeps NOT NMC ward boundaries", "NOT NMC ward boundaries" in map_html)
check("map SVG keeps 'Contains no citizen reports.'", "Contains no citizen reports." in map_html)

# Width budget: every static <text> must declare a textLength that fits the 100-unit viewBox,
# so a future edit cannot silently reintroduce clipped disclaimer text.
map_text_tags = [seg.split(">")[0] for seg in map_html.split("<text ")[1:]]
text_lengths = [
    float(tag.split('textLength="')[1].split('"')[0])
    for tag in map_text_tags
    if 'textLength="' in tag
]
check("every map SVG disclaimer declares textLength", len(text_lengths) == len(map_text_tags) > 0,
      f"{len(text_lengths)}/{len(map_text_tags)} tags")
check("map SVG disclaimers fit the 100-unit viewBox", bool(text_lengths) and max(text_lengths) <= 96,
      str(max(text_lengths)) if text_lengths else "no textLength found")

# ── API contract ──
r = client.get("/")
check("root advertises /ui", r.json().get("ui") == "/ui")

r = client.get("/health/live")
check("/health/live status=alive", r.json().get("status") == "alive")

r = client.post("/ask", json={"question": "   "})
check("/ask rejects blank question (400)", r.status_code == 400, str(r.status_code))

r = client.post("/ask", json={})
check("/ask rejects missing field (422)", r.status_code == 422, str(r.status_code))

# ── Summary ──
print()
print(f"{'=' * 50}")
print(f"Results: {passed} PASSED, {failed} FAILED")
if failed > 0:
    sys.exit(1)
