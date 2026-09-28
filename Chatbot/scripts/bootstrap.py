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


def prepare_retrieval(check_only: bool) -> None:
    from src.vectorstore import BASE_CHROMA_DIR, ENHANCED_CHROMA_DIR, PINECONE_API_KEY

    if PINECONE_API_KEY.strip():
        report("OK", "retrieval index", "Pinecone configured (not probed; see /health/ready)")
        return
    count = max(chroma_count(ENHANCED_CHROMA_DIR), chroma_count(BASE_CHROMA_DIR))
    if count <= 0 and not check_only:
        print("Building local Chroma index from raw/docs (first run downloads the embedding model)...")
        from src.enhanced_ingest import main as ingest

        ingest()
        count = chroma_count(ENHANCED_CHROMA_DIR)
    report("OK" if count > 0 else "FAIL", "retrieval index",
           f"local Chroma, {count} chunks" if count > 0 else "empty; run without --check")


def check_optional() -> None:
    import requests
    from src.llm import OLLAMA_BASE_URL, OLLAMA_MODEL
    from src.vision import OLLAMA_VISION_MODEL

    try:
        tags = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5).json().get("models", [])
        names = {m.get("name", "") for m in tags}
    except Exception:
        names = None
    if names is None:
        report("WARN", "ollama", f"unreachable at {OLLAMA_BASE_URL}; chat answers degrade to "
               "deterministic/limited responses. Install Ollama and start it.")
    else:
        for purpose, model in (("chat model", OLLAMA_MODEL), ("vision model", OLLAMA_VISION_MODEL)):
            present = model in names or f"{model}:latest" in names
            report("OK" if present else "WARN", f"ollama {purpose}",
                   model if present else f"{model} not pulled; run: ollama pull {model}")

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
    args = parser.parse_args()

    print(f"ARSHA bootstrap ({'preflight only' if args.check else 'prepare + preflight'}) in {PROJECT_ROOT}")
    check_python()
    if check_modules():
        prepare_structured(args.check)
        prepare_retrieval(args.check)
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
