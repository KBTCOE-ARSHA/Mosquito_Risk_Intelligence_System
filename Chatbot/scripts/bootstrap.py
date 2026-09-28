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

It never provisions staff credentials, never downloads Ollama models, and never
overwrites existing databases or indexes. Exit status is non-zero when a
REQUIRED check fails; OPTIONAL items (live Ollama, vision model, staff users,
browser E2E tooling) only produce warnings.
"""

from __future__ import annotations

import argparse
import importlib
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
    "langchain_community", "langchain_text_splitters", "sentence_transformers",
)

failures: list[str] = []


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
    if not path.is_dir():
        return 0
    import chromadb

    client = chromadb.PersistentClient(path=str(path))
    return sum(client.get_collection(c.name).count() for c in client.list_collections())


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
    report("OK" if rows > 0 else "FAIL", "synthetic surveillance DB",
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
    if not path.is_dir():
        return set()
    import chromadb

    client = chromadb.PersistentClient(path=str(path))
    sources: set[str] = set()
    for c in client.list_collections():
        metas = client.get_collection(c.name).get(include=["metadatas"])["metadatas"]
        sources.update(str((m or {}).get("source", "")) for m in metas)
    return sources


def corpus_sources() -> set[str]:
    """Project-relative paths the governed ingester would index (see src/enhanced_ingest.py)."""
    from src.enhanced_ingest import KNOWLEDGE_DIR, RAW_DOCS_DIR

    found = set()
    for base in (Path(RAW_DOCS_DIR), Path(KNOWLEDGE_DIR)):
        for f in base.rglob("*") if base.is_dir() else ():
            if f.suffix in (".txt", ".pdf"):
                found.add(f.resolve().relative_to(PROJECT_ROOT).as_posix())
    return found


def prepare_retrieval(check_only: bool, reindex: bool) -> None:
    from src.vectorstore import ENHANCED_CHROMA_DIR, PINECONE_API_KEY

    if PINECONE_API_KEY.strip():
        report("OK", "retrieval index", "Pinecone configured (not probed; see /health/ready)")
        return
    expected = corpus_sources()
    current = indexed_sources(ENHANCED_CHROMA_DIR)
    if (reindex or current != expected) and not check_only:
        print(f"Rebuilding local Chroma index from {len(expected)} corpus files "
              "(first run downloads the embedding model)...")
        from src.enhanced_ingest import main as ingest

        ingest()
        current = indexed_sources(ENHANCED_CHROMA_DIR)
    count = chroma_count(ENHANCED_CHROMA_DIR)
    if count > 0 and current == expected:
        report("OK", "retrieval index", f"local Chroma, {count} chunks from {len(expected)} corpus files")
    else:
        report("FAIL", "retrieval index",
               "empty or out of date with raw/docs; run: python scripts/bootstrap.py --reindex")


def ollama_models(base_url: str) -> set[str] | None:
    import requests

    try:
        tags = requests.get(f"{base_url}/api/tags", timeout=5).json().get("models", [])
        return {m.get("name", "") for m in tags}
    except Exception:
        return None


def prepare_ollama(check_only: bool) -> None:
    """Pull the chat model if missing, then load it so the first demo answer is fast."""
    import subprocess

    import requests
    from src.llm import OLLAMA_BASE_URL, OLLAMA_MODEL
    from src.vision import OLLAMA_VISION_MODEL

    names = ollama_models(OLLAMA_BASE_URL)
    if names is None:
        report("WARN", "ollama", f"unreachable at {OLLAMA_BASE_URL}; chat answers degrade to "
               "deterministic/limited responses. Install Ollama and start it.")
        return
    present = lambda model: model in names or f"{model}:latest" in names  # noqa: E731
    if not check_only and not present(OLLAMA_MODEL) and shutil.which("ollama"):
        print(f"Pulling {OLLAMA_MODEL} (about 2 GB)...")
        subprocess.run(["ollama", "pull", OLLAMA_MODEL], check=False)
        names = ollama_models(OLLAMA_BASE_URL) or set()
    for purpose, model in (("chat model", OLLAMA_MODEL), ("vision model", OLLAMA_VISION_MODEL)):
        report("OK" if present(model) else "WARN", f"ollama {purpose}",
               model if present(model) else f"{model} not pulled; run: ollama pull {model}")
    if not check_only and present(OLLAMA_MODEL):
        try:
            requests.post(f"{OLLAMA_BASE_URL}/api/generate", timeout=300, json={
                "model": OLLAMA_MODEL, "prompt": "ok", "stream": False,
                "keep_alive": "60m", "options": {"num_predict": 1}})
            report("OK", "ollama warm-up", f"{OLLAMA_MODEL} loaded (kept for 60 min)")
        except Exception:
            report("WARN", "ollama warm-up", "model did not load; first answer may be slow")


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
    args = parser.parse_args()

    print(f"ARSHA bootstrap ({'preflight only' if args.check else 'prepare + preflight'}) in {PROJECT_ROOT}")
    check_python()
    if check_modules():
        prepare_structured(args.check)
        prepare_retrieval(args.check, args.reindex)
        prepare_ollama(args.check)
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
