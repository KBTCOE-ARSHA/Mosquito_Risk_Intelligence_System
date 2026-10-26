"""Isolated offline application server for the Playwright critical-path suite.

This harness changes process-local dependency paths and inference functions only.
It mounts the unchanged production FastAPI app and adds no test-only routes or
authorization shortcuts.
"""

from __future__ import annotations

import atexit
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
from typing import Any, Dict, Optional

import uvicorn


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMP_ROOT = Path(tempfile.mkdtemp(prefix="arsha-playwright-"))
ADMIN_TOKEN = "arsha-e2e-admin-token"


def _cleanup() -> None:
    shutil.rmtree(TEMP_ROOT, ignore_errors=True)


atexit.register(_cleanup)

# Imports deliberately happen after the isolated paths are prepared. Functions in
# these modules resolve their database globals at call time, as the existing pytest
# fixtures do.
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))
# Chat answers are replaced below, so the real models must never load here.
os.environ["ARSHA_PRELOAD_PIPELINE"] = "0"
from src import operations, reports  # noqa: E402

reports.REPORTS_DB_PATH = TEMP_ROOT / "reports.db"
reports.UPLOADS_DIR = TEMP_ROOT / "uploads"
operations.OPERATIONS_DB_PATH = TEMP_ROOT / "operations.db"


def _deterministic_visual_assessment(
    has_image: bool,
    user_query: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
) -> tuple[str, str, Dict[str, Any]]:
    """Return stable advisory screening without contacting a vision model."""
    del user_query, image_bytes
    return (
        "Deterministic offline screening logged the submitted photo for human inspection.",
        "Medium",
        {
            "ai_ran": bool(has_image),
            "model": "playwright-offline-fixture",
            "generated_at": "2026-01-01T00:00:00+00:00",
            "assessment": "possible_stagnant_water",
            "risk": "Medium",
            "evidence": ["Submitted image fixture received"],
            "confidence": "low",
            "limitations": ["Deterministic E2E screening; human inspection required"],
            "success": True,
            "error": None,
        },
    )


reports.assess_visual_evidence = _deterministic_visual_assessment
reports.init_reports_db()
operations.init_operations_db()

from src.auth import Role, create_staff_user  # noqa: E402

create_staff_user(
    staff_id="e2e_admin",
    name="Playwright Administrator",
    role=Role.ADMIN,
    token=ADMIN_TOKEN,
    scope_zones={"West"},
    db_path=reports.REPORTS_DB_PATH,
)

from src import api  # noqa: E402


def _deterministic_answer(
    question: str,
    language: str = "auto",
    request_id: Optional[str] = None,
    user_context: Any = None,
) -> Dict[str, Any]:
    """Return a canonical public answer without loading Ollama or retrieval."""
    from tests.test_chat_report_separation import CASES, offline_chat_pipeline
    if question in {case[0] for case in CASES}:
        return offline_chat_pipeline(question).answer(
            question, language, request_id=request_id, user_context=user_context
        )
    del language, user_context
    if question == "E2E delayed staff response":
        # Exercise the real browser's role-change cancellation path while the
        # server-side worker continues to completion, as a real slow response can.
        time.sleep(0.75)
        return {
            "answer": "PROTECTED_DELAYED_STAFF_ANSWER",
            "sources": [{"title": "Protected staff evidence"}],
            "metadata": {"route": "rag", "request_id": request_id},
            "capability": "RAG",
            "evidence": [],
        }
    return {
        "answer": "ARSHA deterministic offline guidance is ready for browser verification.",
        "sources": [{"title": "Deterministic E2E guidance fixture"}],
        "metadata": {"route": "rag", "request_id": request_id},
        "capability": "RAG",
        "evidence": [],
    }


api._answer_with_pipeline = _deterministic_answer


if __name__ == "__main__":
    server = uvicorn.Server(
        uvicorn.Config(
            api.app,
            host="127.0.0.1",
            port=int(os.environ.get("ARSHA_E2E_PORT", "8765")),
            log_level="warning",
            access_log=False,
        )
    )

    def _watch_for_stop_file() -> None:
        stop_file = os.environ.get("ARSHA_E2E_STOP_FILE")
        if not stop_file:
            return
        stop_path = Path(stop_file)
        while not stop_path.exists() and not server.should_exit:
            time.sleep(0.1)
        if stop_path.exists():
            server.should_exit = True

    threading.Thread(target=_watch_for_stop_file, daemon=True).start()
    server.run()
