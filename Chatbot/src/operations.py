"""Separate, non-authoritative operational hotspot-candidate workflow.

Candidates are references to human-verified citizen reports.  They never copy a
report image, coordinates, or AI snapshot, and never write synthetic surveillance
data in ``hotspots.db``.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.auth import DataClassification
from src.provenance import SourceType, VerificationStatus
from src import reports


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OPERATIONS_DB_PATH = PROJECT_ROOT / "data" / "structured" / "operations.db"

PENDING_OPERATIONAL_REVIEW = "pending_operational_review"
ACCEPTED = "accepted"
REJECTED = "rejected"
CLOSED = "closed"

ALLOWED_CANDIDATE_STATUSES = {
    PENDING_OPERATIONAL_REVIEW,
    ACCEPTED,
    REJECTED,
    CLOSED,
}
VALID_CANDIDATE_TRANSITIONS = {
    PENDING_OPERATIONAL_REVIEW: {ACCEPTED, REJECTED},
    ACCEPTED: {CLOSED},
    REJECTED: {PENDING_OPERATIONAL_REVIEW},
    CLOSED: {PENDING_OPERATIONAL_REVIEW},
}
# Decisions that move a candidate toward operational action. They require the
# source report to be human-verified *now*. Rejecting or closing a candidate is
# de-escalation and stays possible when the source has lost verification, so a
# candidate whose report was later rejected can be closed out instead of being
# stuck in review forever.
PROGRESSION_STATUSES = {ACCEPTED, PENDING_OPERATIONAL_REVIEW}

EVENT_BY_TARGET_STATUS = {
    PENDING_OPERATIONAL_REVIEW: "candidate_reopened",
    ACCEPTED: "candidate_accepted",
    REJECTED: "candidate_rejected",
    CLOSED: "candidate_closed",
}


class CandidateError(ValueError):
    """Base exception for candidate workflow validation errors."""


class CandidateNotFoundError(CandidateError):
    """Raised when an opaque candidate ID does not exist."""


class CandidateConflictError(CandidateError):
    """Raised when one source report already has a candidate."""


class CandidateSourceIneligibleError(CandidateError):
    """Raised when a source report is not currently human-verified."""


class CandidateAuthorityError(CandidateError):
    """Raised when a candidate decision is attempted without a human staff actor.

    This is a fail-closed guard local to the domain helper. ``PolicyEngine`` remains
    the authorization authority; this only ensures a direct in-process call cannot
    write an audit row that falsely asserts a human decision.
    """


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_operations_db() -> None:
    """Create the isolated operational store without touching report/hotspot stores."""
    OPERATIONS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS hotspot_candidates (
                candidate_id TEXT PRIMARY KEY,
                source_report_id TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL CHECK(status IN (
                    'pending_operational_review', 'accepted', 'rejected', 'closed'
                )),
                created_at TEXT NOT NULL,
                created_by TEXT NOT NULL,
                creation_reason TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_verification_status TEXT NOT NULL,
                data_classification TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                reviewed_at TEXT,
                reviewed_by TEXT,
                review_reason TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS candidate_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                previous_status TEXT,
                new_status TEXT NOT NULL,
                actor_type TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                reason TEXT,
                timestamp TEXT NOT NULL,
                FOREIGN KEY(candidate_id) REFERENCES hotspot_candidates(candidate_id)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_candidate_events_candidate_id "
            "ON candidate_events(candidate_id, event_id)"
        )


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    """Candidate record with its source verification resolved against the report *now*.

    ``source_verification_status`` is stored as ``human_verified`` at creation and
    never rewritten (that stored value is kept as ``..._at_creation`` provenance).
    Returning it verbatim made a candidate whose report was later rejected still
    read as human-verified, so the returned value reflects the current source.
    """
    candidate = dict(row)
    current = source_report_status(candidate["source_report_id"])
    candidate["source_verification_status_at_creation"] = candidate["source_verification_status"]
    candidate["source_verification_status"] = reports.REPORT_STATUS_TO_VERIFICATION.get(
        current, VerificationStatus.UNVERIFIED
    ).value
    candidate["current_source_report_status"] = current
    candidate["operational_progression_blocked"] = current != "verified"
    return candidate


def candidates_by_source_report(report_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Map source report_id -> its candidate link, for already-authorized callers."""
    if not report_ids:
        return {}
    init_operations_db()
    placeholders = ",".join("?" for _ in report_ids)
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT candidate_id, source_report_id, status, created_at, created_by "
            f"FROM hotspot_candidates WHERE source_report_id IN ({placeholders})",
            tuple(report_ids),
        ).fetchall()
    return {row["source_report_id"]: dict(row) for row in rows}


def _record_event(
    conn: sqlite3.Connection,
    *,
    candidate_id: str,
    event_type: str,
    previous_status: Optional[str],
    new_status: str,
    actor_id: str,
    reason: Optional[str],
    timestamp: str,
) -> None:
    conn.execute(
        """
        INSERT INTO candidate_events (
            candidate_id, event_type, previous_status, new_status,
            actor_type, actor_id, reason, timestamp
        ) VALUES (?, ?, ?, ?, 'staff', ?, ?, ?)
        """,
        (candidate_id, event_type, previous_status, new_status, actor_id, reason, timestamp),
    )


def source_report_status(source_report_id: str) -> Optional[str]:
    """Read the canonical source state without initializing or changing reports.db."""
    try:
        with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
            row = conn.execute(
                "SELECT status FROM citizen_reports WHERE report_id = ?", (source_report_id,)
            ).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def source_report_zone(source_report_id: str) -> Optional[str]:
    """Read the canonical source report detected_zone without initializing or changing reports.db."""
    try:
        with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
            row = conn.execute(
                "SELECT detected_zone FROM citizen_reports WHERE report_id = ?", (source_report_id,)
            ).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def get_source_report_gis_data(source_report_id: str) -> Optional[Dict[str, Any]]:
    """Read canonical source report GIS and status metadata without mutating reports.db."""
    try:
        with sqlite3.connect(reports.REPORTS_DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT status, detected_zone, latitude, longitude, location_accuracy "
                "FROM citizen_reports WHERE report_id = ?",
                (source_report_id,),
            ).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        return None
    return dict(row)


def _require_eligible_source(source_report_id: str) -> None:
    if source_report_status(source_report_id) != "verified":
        raise CandidateSourceIneligibleError(
            "Candidate source report must currently be human-verified."
        )


def create_candidate(
    source_report_id: str,
    creation_reason: str,
    *,
    created_by: str,
    candidate_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create exactly one manually proposed operational candidate for a verified report."""
    reason = creation_reason.strip()
    if not reason:
        raise CandidateError("Candidate creation reason is required.")
    if len(reason) > 2000:
        raise CandidateError("Candidate creation reason must be 2000 characters or fewer.")
    _require_eligible_source(source_report_id)
    init_operations_db()

    candidate_id = candidate_id or f"cand_{uuid.uuid4().hex}"
    created_at = _utc_now()
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        existing = conn.execute(
            "SELECT candidate_id FROM hotspot_candidates WHERE source_report_id = ?",
            (source_report_id,),
        ).fetchone()
        if existing:
            raise CandidateConflictError("A hotspot candidate already exists for this source report.")
        conn.execute(
            """
            INSERT INTO hotspot_candidates (
                candidate_id, source_report_id, status, created_at, created_by,
                creation_reason, source_type, source_verification_status,
                data_classification, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                candidate_id,
                source_report_id,
                PENDING_OPERATIONAL_REVIEW,
                created_at,
                created_by,
                reason,
                SourceType.CITIZEN_REPORT.value,
                VerificationStatus.HUMAN_VERIFIED.value,
                DataClassification.OPERATIONAL.value,
                created_at,
            ),
        )
        _record_event(
            conn,
            candidate_id=candidate_id,
            event_type="candidate_created",
            previous_status=None,
            new_status=PENDING_OPERATIONAL_REVIEW,
            actor_id=created_by,
            reason=reason,
            timestamp=created_at,
        )
        row = conn.execute(
            "SELECT * FROM hotspot_candidates WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
    return _row_to_dict(row)


def get_candidate(candidate_id: str) -> Dict[str, Any]:
    """Return candidate metadata; caller must enforce authorization first."""
    init_operations_db()
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM hotspot_candidates WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
    if not row:
        raise CandidateNotFoundError("Hotspot candidate not found.")
    return _row_to_dict(row)


def list_candidates(limit: int = 50) -> List[Dict[str, Any]]:
    """List candidate metadata for an already-authorized operational caller."""
    init_operations_db()
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM hotspot_candidates ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_dict(row) for row in rows]


def list_candidates_gis(limit: int = 100, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """List operational hotspot candidates dynamically joined with source report GIS data.

    Coordinates are dynamically resolved from reports.db and are never duplicated
    into operations.db.
    """
    init_operations_db()
    query = "SELECT * FROM hotspot_candidates"
    params: list[Any] = []
    if status_filter:
        query += " WHERE status = ?"
        params.append(status_filter)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, tuple(params)).fetchall()

    results: List[Dict[str, Any]] = []
    for row in rows:
        c = _row_to_dict(row)
        source_gis = get_source_report_gis_data(c["source_report_id"])
        if source_gis is None:
            # Skip orphaned candidates whose source report is missing
            continue

        lat = source_gis.get("latitude")
        lon = source_gis.get("longitude")
        accuracy = source_gis.get("location_accuracy")
        has_coords = lat is not None and lon is not None

        c_gis = {
            "candidate_id": c["candidate_id"],
            "source_report_id": c["source_report_id"],
            "status": c["status"],
            "current_source_report_status": source_gis["status"],
            "detected_zone": source_gis.get("detected_zone"),
            "latitude": lat,
            "longitude": lon,
            "location_accuracy": accuracy,
            "has_coordinates": has_coords,
            "creation_reason": c["creation_reason"],
            "created_at": c["created_at"],
            "created_by": c["created_by"],
            "reviewed_at": c.get("reviewed_at"),
            "reviewed_by": c.get("reviewed_by"),
            "review_reason": c.get("review_reason"),
            "source_type": c["source_type"],
            "source_verification_status": c["source_verification_status"],
            "source_verification_status_at_creation": c["source_verification_status_at_creation"],
            "operational_progression_blocked": c["operational_progression_blocked"],
            "data_classification": c["data_classification"],
        }
        results.append(c_gis)
    return results


def list_candidate_events(candidate_id: str) -> List[Dict[str, Any]]:
    """Return one candidate's append-only audit trail, oldest first."""
    init_operations_db()
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM candidate_events WHERE candidate_id = ? ORDER BY event_id ASC",
            (candidate_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def decide_candidate(
    candidate_id: str,
    new_status: str,
    review_reason: str,
    *,
    reviewed_by: str,
    actor_type: str,
) -> Dict[str, Any]:
    """Apply an authorized, audited candidate decision after source revalidation.

    ``actor_type`` is required and must be ``"human"``. A candidate decision is a
    human-authority action, so this helper refuses before opening a transaction
    rather than trusting that an endpoint-level policy check ran.
    """
    # Fail closed before any DB work: no actor context, no decision.
    if not isinstance(actor_type, str) or actor_type != "human":
        raise CandidateAuthorityError(
            "Candidate decisions require a human staff actor."
        )
    if not isinstance(reviewed_by, str) or not reviewed_by.strip():
        raise CandidateAuthorityError(
            "Candidate decisions require an attributable actor identity."
        )

    reason = review_reason.strip()
    if not reason:
        raise CandidateError("Candidate review reason is required.")
    if len(reason) > 2000:
        raise CandidateError("Candidate review reason must be 2000 characters or fewer.")
    if new_status not in ALLOWED_CANDIDATE_STATUSES:
        raise CandidateError("Invalid hotspot candidate status.")

    init_operations_db()
    updated_at = _utc_now()
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        current = conn.execute(
            "SELECT * FROM hotspot_candidates WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
        if not current:
            raise CandidateNotFoundError("Hotspot candidate not found.")
        previous_status = current["status"]
        if new_status not in VALID_CANDIDATE_TRANSITIONS.get(previous_status, set()):
            raise CandidateError(
                f"Invalid candidate transition from '{previous_status}' to '{new_status}'."
            )
        if new_status in PROGRESSION_STATUSES:
            _require_eligible_source(current["source_report_id"])

        cursor = conn.execute(
            """
            UPDATE hotspot_candidates
            SET status = ?, updated_at = ?, reviewed_at = ?, reviewed_by = ?, review_reason = ?
            WHERE candidate_id = ? AND status = ?
            """,
            (new_status, updated_at, updated_at, reviewed_by, reason, candidate_id, previous_status),
        )
        if cursor.rowcount == 0:
            raise CandidateError("Candidate status changed concurrently; reload and retry.")
        _record_event(
            conn,
            candidate_id=candidate_id,
            event_type=EVENT_BY_TARGET_STATUS[new_status],
            previous_status=previous_status,
            new_status=new_status,
            actor_id=reviewed_by,
            reason=reason,
            timestamp=updated_at,
        )
        row = conn.execute(
            "SELECT * FROM hotspot_candidates WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
    return _row_to_dict(row)
