"""Reproducible local bootstrap and preflight for the ARSHA prototype.

Usage (from the Chatbot directory)::

    python scripts/bootstrap.py           # prepare missing local state, then report
    python scripts/bootstrap.py --check   # read-only preflight, changes nothing

Preparation is idempotent and only creates what is missing:

* ``data/structured`` and ``data/uploads`` directories
* the synthetic demo surveillance database (``src/seed_db.py``)
* the reports/staff and operations SQLite schemas
* the local Chroma index from the tracked ``raw/docs`` corpus
  (``src/enhanced_ingest.py``) when Pinecone is not configured

It never provisions staff credentials or overwrites existing databases. Local
Chroma is rebuilt when its corpus fingerprint is stale (or with ``--reindex``).
When Ollama is reachable, bootstrap can pull a missing ``llama3.2:3b`` chat
model and warms it with a 60-minute keep-alive. It does not pull the optional
vision model. Exit status is non-zero when a REQUIRED check fails; OPTIONAL
items (live Ollama, vision model, staff users, browser E2E tooling) only produce
warnings. Use --require-ollama during preparation to require live chat generation.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import tempfile
import os
import shutil
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

REQUIRED_MODULES = (
    "fastapi", "uvicorn", "multipart", "pydantic", "PIL", "dotenv", "requests",
    "numpy", "pandas", "rank_bm25", "pypdf", "chromadb", "langchain_core",
    "langchain_chroma", "langchain_huggingface", "langchain_text_splitters", "sentence_transformers",
)

failures: list[str] = []
CORPUS_FINGERPRINT_FILE = ".corpus-fingerprint.sha256"
CORPUS_FINGERPRINT_VERSION = b"ARSHA-CORPUS-FINGERPRINT-V1\0"


def report(level: str, name: str, detail: str) -> None:
    print(f"[{level:<4}] {name}: {detail}")
    if level == "FAIL":
        failures.append(name)


def table_rows(db_path: Path, table: str) -> int:
    """Row count of ``table``, or -1 when the database/table does not exist."""
    if not db_path.is_file():
        return -1
    try:
        with sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True) as conn:
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    except sqlite3.Error:
        return -1


def chroma_count(path: Path) -> int:
    if not path.is_dir() or not (path / "chroma.sqlite3").is_file():
        return 0
    import chromadb

    client = chromadb.PersistentClient(path=str(path))
    from src.vectorstore import CHROMA_COLLECTION
    if CHROMA_COLLECTION not in {c.name for c in client.list_collections()}:
        return 0
    return client.get_collection(CHROMA_COLLECTION).count()


def check_python() -> None:
    ok = sys.version_info >= (3, 10)
    report("OK" if ok else "FAIL", "python", sys.version.split()[0] + ("" if ok else " (need >= 3.10)"))


def check_modules() -> bool:
    missing = []
    for name in REQUIRED_MODULES:
        try:
            importlib.import_module(name)
        except Exception:
            missing.append(name)
    if missing:
        report("FAIL", "python packages", f"missing {', '.join(missing)}; run: pip install -r requirements.txt")
        return False
    report("OK", "python packages", "all required imports available")
    return True


def prepare_structured(check_only: bool) -> None:
    from src.db import SQLITE_DB_PATH

    if not check_only:
        for sub in ("structured", "uploads"):
            (PROJECT_ROOT / "data" / sub).mkdir(parents=True, exist_ok=True)

    if table_rows(SQLITE_DB_PATH, "hotspots") <= 0 and not check_only:
        from src.seed_db import seed_database

        seed_database()
    rows = table_rows(SQLITE_DB_PATH, "hotspots")
    from src.db import structured_data_ready
    report("OK" if rows > 0 and structured_data_ready() else "FAIL", "synthetic surveillance DB",
           f"{rows} hotspot rows at {SQLITE_DB_PATH}" if rows > 0 else "missing; run without --check")

    from src import operations, reports

    if not check_only:
        reports.init_reports_db()
        operations.init_operations_db()
    for label, path, table in (
        ("reports DB", reports.REPORTS_DB_PATH, "citizen_reports"),
        ("operations DB", operations.OPERATIONS_DB_PATH, "hotspot_candidates"),
    ):
        rows = table_rows(path, table)
        report("OK" if rows >= 0 else "FAIL", label,
               f"schema ready ({rows} rows)" if rows >= 0 else "missing; run without --check")


def indexed_sources(path: Path) -> set[str]:
    if not path.is_dir() or not (path / "chroma.sqlite3").is_file():
        return set()
    import chromadb

    client = chromadb.PersistentClient(path=str(path))
    from src.vectorstore import CHROMA_COLLECTION
    sources: set[str] = set()
    for c in client.list_collections():
        if c.name != CHROMA_COLLECTION:
            continue
        metas = client.get_collection(c.name).get(include=["metadatas"])["metadatas"]
        sources.update(str((m or {}).get("source", "")) for m in metas)
    return sources


def corpus_document_paths() -> list[Path]:
    """Return the exact TXT/PDF inputs scanned by the governed ingester."""
    from src.enhanced_ingest import KNOWLEDGE_DIR, RAW_DOCS_DIR

    found: set[Path] = set()
    for base in (Path(RAW_DOCS_DIR), Path(KNOWLEDGE_DIR)):
        for f in base.rglob("*") if base.is_dir() else ():
            if f.suffix in (".txt", ".pdf"):
                found.add(f.resolve())
    return sorted(found, key=_project_relative_path)


def corpus_manifest_paths() -> list[Path]:
    """Return provenance manifests whose metadata can change indexed chunks."""
    from src.enhanced_ingest import KNOWLEDGE_DIR, RAW_DOCS_DIR

    found: set[Path] = set()
    for base in (Path(RAW_DOCS_DIR), Path(KNOWLEDGE_DIR)):
        if base.is_dir():
            found.update(f.resolve() for f in base.rglob("SOURCES.json") if f.is_file())
    return sorted(found, key=_project_relative_path)


def _project_relative_path(path: Path) -> str:
    """Canonical name included in the fingerprint and Chroma metadata."""
    return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()


def corpus_sources() -> set[str]:
    """Project-relative document paths expected in Chroma metadata."""
    return {_project_relative_path(path) for path in corpus_document_paths()}


def corpus_fingerprint() -> str:
    """SHA-256 of every ingestion-relevant path and its unmodified bytes."""
    from src.vectorstore import EMBEDDING_MODEL_NAME
    digest = hashlib.sha256(CORPUS_FINGERPRINT_VERSION)
    digest.update(EMBEDDING_MODEL_NAME.encode("utf-8") + b"\0")
    inputs = corpus_document_paths() + corpus_manifest_paths()
    for path in sorted(inputs, key=_project_relative_path):
        relative = _project_relative_path(path).encode("utf-8")
        content = path.read_bytes()
        # Length framing makes path/content boundaries unambiguous.
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def _fingerprint_path(index_dir: Path) -> Path:
    return index_dir / CORPUS_FINGERPRINT_FILE


def _read_fingerprint(index_dir: Path) -> str | None:
    try:
        value = _fingerprint_path(index_dir).read_text(encoding="ascii").strip()
    except (FileNotFoundError, OSError, UnicodeError):
        return None
    return value if len(value) == 64 and all(c in "0123456789abcdef" for c in value) else None


def _write_fingerprint(index_dir: Path, fingerprint: str) -> None:
    """Atomically persist a fingerprint after a verified successful rebuild."""
    index_dir.mkdir(parents=True, exist_ok=True)
    target = _fingerprint_path(index_dir)
    temporary = target.with_name(f"{target.name}.tmp")
    temporary.write_text(f"{fingerprint}\n", encoding="ascii")
    os.replace(temporary, target)


def prepare_retrieval(check_only: bool, reindex: bool) -> None:
    from src.vectorstore import ENHANCED_CHROMA_DIR, PINECONE_API_KEY

    if PINECONE_API_KEY.strip():
        report("OK", "retrieval index", "Pinecone configured (not probed; see /health/ready)")
        return
    from src.vectorstore import serving_chroma_dir
    if os.getenv("CHROMA_PERSIST_DIR") and serving_chroma_dir() != ENHANCED_CHROMA_DIR.resolve():
        report("FAIL", "retrieval index", "custom serving path differs from managed index; check CHROMA_PERSIST_DIR")
        return
    expected = corpus_sources()
    expected_fingerprint = corpus_fingerprint()
    # PersistentClient can migrate a database on open. Inspect an offline snapshot
    # in a child process so Windows releases every file before cleanup.
    if check_only and (ENHANCED_CHROMA_DIR / "chroma.sqlite3").is_file():
        import json
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            snapshot = shutil.copytree(ENHANCED_CHROMA_DIR, Path(tmp) / "index")
            result = subprocess.run(
                [sys.executable, "-c",
                 "from scripts.bootstrap import indexed_sources, chroma_count;"
                 "from pathlib import Path; import sys, json; p=Path(sys.argv[1]);"
                 "print(json.dumps([sorted(indexed_sources(p)), chroma_count(p)]))",
                 str(snapshot)], cwd=PROJECT_ROOT, capture_output=True, text=True,
            )
            if result.returncode:
                report("FAIL", "retrieval index", "could not inspect Chroma snapshot")
                return
            sources, count = json.loads(result.stdout.splitlines()[-1])
            current = set(sources)
    else:
        current = indexed_sources(ENHANCED_CHROMA_DIR)
        count = chroma_count(ENHANCED_CHROMA_DIR)
    stored_fingerprint = _read_fingerprint(ENHANCED_CHROMA_DIR)
    stale_reasons = []
    if reindex:
        stale_reasons.append("--reindex requested")
    if count <= 0:
        stale_reasons.append("index is missing or empty")
    if current != expected:
        stale_reasons.append("indexed document set differs from corpus")
    if stored_fingerprint is None:
        stale_reasons.append("corpus fingerprint is missing or invalid")
    elif stored_fingerprint != expected_fingerprint:
        stale_reasons.append("corpus content or provenance changed")

    if stale_reasons and not check_only:
        print(f"Rebuilding local Chroma index from {len(expected)} corpus files "
              f"({'; '.join(stale_reasons)}; first run downloads the embedding model)...")
        # A failed rebuild must never retain a fingerprint that could make a
        # damaged/partial index appear current on the next run.
        _fingerprint_path(ENHANCED_CHROMA_DIR).unlink(missing_ok=True)
        from src.enhanced_ingest import main as ingest

        ingest()
        current = indexed_sources(ENHANCED_CHROMA_DIR)
        count = chroma_count(ENHANCED_CHROMA_DIR)
        rebuilt_fingerprint = corpus_fingerprint()
        if count > 0 and current == expected and rebuilt_fingerprint == expected_fingerprint:
            _write_fingerprint(ENHANCED_CHROMA_DIR, rebuilt_fingerprint)
            stored_fingerprint = rebuilt_fingerprint
        else:
            stored_fingerprint = None

    if not stale_reasons and count > 0 and current == expected \
            and stored_fingerprint == expected_fingerprint:
        report("OK", "retrieval index", f"local Chroma, {count} chunks from {len(expected)} corpus files; fingerprint current")
    elif not check_only and count > 0 and current == expected \
            and stored_fingerprint == expected_fingerprint:
        report("OK", "retrieval index", f"local Chroma rebuilt, {count} chunks from {len(expected)} corpus files; fingerprint current")
    else:
        detail = "; ".join(stale_reasons) if stale_reasons else "rebuild did not produce a complete current index"
        report("FAIL", "retrieval index",
               f"stale ({detail}); run: python scripts/bootstrap.py --reindex")


def ollama_models(base_url: str) -> set[str] | None:
    import requests

    try:
        response = requests.get(f"{base_url}/api/tags", timeout=5)
        if response.status_code != 200:
            return None
        data = response.json()
        if not isinstance(data, dict) or "error" in data or not isinstance(data.get("models"), list):
            return None
        return {m["name"] for m in data["models"]
                if isinstance(m, dict) and isinstance(m.get("name"), str)}
    except (requests.RequestException, ValueError):
        return None


def prepare_ollama(check_only: bool, required: bool = False) -> None:
    """Inventory installed models and verify generation during preparation."""
    import subprocess

    import requests
    from src.llm import TextModelProfile, parse_generation, is_external
    from src.vision import OLLAMA_VISION_MODEL

    severity = "FAIL" if required else "WARN"
    try:
        profile = TextModelProfile.from_env()
    except ValueError:
        report("FAIL", "text provider", "invalid settings or missing external consent")
        return
    if profile.provider != "ollama":
        report("FAIL" if required else "OK", "text provider",
               "compatible configured, credentials unverified, Ollama not selected")
        return
    OLLAMA_BASE_URL, OLLAMA_MODEL = profile.base_url, profile.model
    if is_external(OLLAMA_BASE_URL):
        allowed = profile.allow_external and OLLAMA_BASE_URL.startswith("https://")
        report("WARN" if allowed and not required else "FAIL", "remote text",
               "remote warm-up disabled, check service separately")
        return
    names = ollama_models(OLLAMA_BASE_URL)
    if names is None:
        report(severity, "ollama", "cannot list models. Check the Ollama service and endpoint.")
        return

    def present(model):
        return model in names or f"{model}:latest" in names

    if not check_only and not present(OLLAMA_MODEL) and shutil.which("ollama"):
        print(f"Pulling {OLLAMA_MODEL} (about 2 GB)...")
        subprocess.run(["ollama", "pull", OLLAMA_MODEL], check=False)
        names = ollama_models(OLLAMA_BASE_URL) or set()
    for purpose, model, missing in (("chat model", OLLAMA_MODEL, severity),
                                    ("vision model", OLLAMA_VISION_MODEL, "WARN")):
        report("OK" if present(model) else missing, f"ollama {purpose}",
               model if present(model) else f"{model} not pulled; run: ollama pull {model}")
    if check_only or not present(OLLAMA_MODEL):
        return

    try:
        # Match the serving context and allow more than a single whitespace token.
        response = requests.post(f"{OLLAMA_BASE_URL}/api/generate", timeout=300, json={
            "model": OLLAMA_MODEL, "prompt": "Reply with OK.", "stream": False,
            "keep_alive": profile.keep_alive,
            "options": {"num_predict": 16, "num_ctx": profile.context_tokens}})
        _, error = parse_generation(response)
    except requests.Timeout:
        error = "generation timed out"
    except requests.RequestException:
        error = "generation request failed"
    if error:
        report(severity, "ollama warm-up", error)
    else:
        report("OK", "ollama warm-up", f"{OLLAMA_MODEL} returned a completed text response")


def check_optional() -> None:
    from src.auth import is_staff_configured

    report("OK" if is_staff_configured() else "WARN", "staff users",
           "active staff provisioned" if is_staff_configured() else
           "none; staff dashboard needs one: python scripts/seed_demo.py (prints demo tokens)")

    node = shutil.which("node")
    playwright = (PROJECT_ROOT / "node_modules" / "@playwright" / "test").is_dir()
    if node and playwright:
        report("OK", "browser E2E tooling", "node + @playwright/test installed (tests use installed Google Chrome)")
    else:
        report("WARN", "browser E2E tooling", "optional; run: npm ci  (requires Node.js and Google Chrome)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="read-only preflight; change nothing")
    parser.add_argument("--reindex", action="store_true", help="rebuild the local Chroma index from raw/docs")
    parser.add_argument("--require-ollama", action="store_true",
                        help="fail preparation unless the chat model generates text")
    args = parser.parse_args()
    if args.check and args.require_ollama:
        parser.error("--require-ollama performs generation and cannot be combined with --check")
    failures.clear()

    print(f"ARSHA bootstrap ({'preflight only' if args.check else 'prepare + preflight'}) in {PROJECT_ROOT}")
    check_python()
    if check_modules():
        prepare_structured(args.check)
        prepare_retrieval(args.check, args.reindex)
        prepare_ollama(args.check, required=args.require_ollama)
        check_optional()

    if failures:
        print(f"\nREQUIRED checks failed: {', '.join(failures)}")
        return 1
    print("\nRequired prototype state is ready. Start with:\n"
          "  python -m uvicorn src.api:app --host 127.0.0.1 --port 8000\n"
          "then open http://127.0.0.1:8000/ui")
    return 0


if __name__ == "__main__":
    sys.exit(main())
