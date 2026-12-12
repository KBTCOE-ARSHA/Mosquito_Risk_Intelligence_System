"""Separate, non-authoritative operational hotspot-candidate workflow.

Candidates are references to human-verified citizen reports.  They never copy a
report image, coordinates, or AI snapshot, and never write synthetic surveillance
data in ``hotspots.db``.
"""

from __future__ import annotations

import math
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
_SQLITE_TIMEOUT = 30.0


def _connect(db_path: Path | str) -> sqlite3.Connection:
    return sqlite3.connect(db_path, timeout=_SQLITE_TIMEOUT)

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
    """Raised when candidate creation or mutation conflicts with stored state."""


class CandidateSourceIneligibleError(CandidateError):
    """Raised when a source report is not currently human-verified."""


class CandidateAuthorityError(CandidateError):
    """Raised when a candidate decision is attempted without a human staff actor.

    This is a fail-closed guard local to the domain helper. ``PolicyEngine`` remains
    the authorization authority; this only ensures a direct in-process call cannot
    write an audit row that falsely asserts a human decision.
    """


class CandidatePromotionConflictError(CandidateConflictError):
    """Raised when promotion is duplicate, stale, or not currently eligible."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _operations_schema_ready(conn: sqlite3.Connection) -> bool:
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    required_tables = {"hotspot_candidates", "candidate_events", "operational_hotspots"}
    if not required_tables.issubset(tables):
        return False
    columns = {row[1] for row in conn.execute("PRAGMA table_info(operational_hotspots)")}
    required_columns = {
        "detected_zone", "zone_source", "assigned_at", "assigned_by", "boundary_version"
    }
    return required_columns.issubset(columns)


def init_operations_db() -> None:
    """Create the isolated operational store without touching report/hotspot stores."""
    OPERATIONS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OPERATIONS_DB_PATH.is_file():
        with _connect(OPERATIONS_DB_PATH) as conn:
            if _operations_schema_ready(conn):
                return
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("BEGIN IMMEDIATE")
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS operational_hotspots (
                hotspot_id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL UNIQUE,
                source_report_id TEXT NOT NULL,
                decision TEXT NOT NULL CHECK(decision = 'promoted'),
                promotion_reason TEXT NOT NULL,
                candidate_decision_reason TEXT,
                promoted_by TEXT NOT NULL,
                promoted_at TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                location_accuracy REAL,
                detected_zone TEXT,
                zone_source TEXT,
                assigned_at TEXT,
                assigned_by TEXT,
                boundary_version TEXT,
                data_classification TEXT NOT NULL CHECK(data_classification = 'authoritative'),
                FOREIGN KEY(candidate_id) REFERENCES hotspot_candidates(candidate_id)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_operational_hotspots_source_report "
            "ON operational_hotspots(source_report_id)"
        )
        # Additive migration: old rows have no promotion-time jurisdiction evidence.
        # Today's mutable report state and free-text assignment event reasons cannot
        # establish that snapshot. Keep unknowns NULL; never backfill on later reads.
        # Preserve any snapshot columns already present in a partially migrated DB.
        columns = {row[1] for row in conn.execute("PRAGMA table_info(operational_hotspots)")}
        for column in ("detected_zone", "zone_source", "assigned_at", "assigned_by", "boundary_version"):
            if column not in columns:
                conn.execute(f"ALTER TABLE operational_hotspots ADD COLUMN {column} TEXT")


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
    """Map source report_id -> its protected workflow link for authorized staff.

    The optional operational-hotspot columns are joined from the persisted
    authoritative record.  This lets the report review surface trace the full
    workflow without deriving promotion state from an accepted candidate.
    """
    if not report_ids:
        return {}
    init_operations_db()
    placeholders = ",".join("?" for _ in report_ids)
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT c.candidate_id, c.source_report_id, c.status, c.created_at, "
            "c.created_by, c.reviewed_at, c.reviewed_by, c.review_reason, "
            "o.hotspot_id AS operational_hotspot_id, "
            "o.decision AS promotion_status, o.promotion_reason, "
            "o.promoted_by, o.promoted_at, o.detected_zone AS operational_hotspot_zone "
            "FROM hotspot_candidates AS c "
            "LEFT JOIN operational_hotspots AS o ON o.candidate_id = c.candidate_id "
            f"WHERE c.source_report_id IN ({placeholders})",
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
        with _connect(reports.REPORTS_DB_PATH) as conn:
            row = conn.execute(
                "SELECT status FROM citizen_reports WHERE report_id = ?", (source_report_id,)
            ).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def source_report_zone(source_report_id: str) -> Optional[str]:
    """Read the canonical source report detected_zone without initializing or changing reports.db."""
    try:
        with _connect(reports.REPORTS_DB_PATH) as conn:
            row = conn.execute(
                "SELECT detected_zone FROM citizen_reports WHERE report_id = ?", (source_report_id,)
            ).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def get_source_report_gis_data(source_report_id: str) -> Optional[Dict[str, Any]]:
    """Read canonical source report GIS and status metadata without mutating reports.db."""
    try:
        with _connect(reports.REPORTS_DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT status, detected_zone, zone_source, assigned_at, assigned_by, "
                "latitude, longitude, location_accuracy "
                "FROM citizen_reports WHERE report_id = ?",
                (source_report_id,),
            ).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        return None
    return dict(row)


def _validated_source_coordinates(source: Dict[str, Any]) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """Return only a complete, finite WGS84 pair already present on the source report."""
    latitude = source.get("latitude")
    longitude = source.get("longitude")
    if (
        isinstance(latitude, bool)
        or isinstance(longitude, bool)
        or not isinstance(latitude, (int, float))
        or not isinstance(longitude, (int, float))
        or not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        return None, None, None

    accuracy = source.get("location_accuracy")
    if (
        isinstance(accuracy, bool)
        or not isinstance(accuracy, (int, float))
        or not math.isfinite(accuracy)
        or not 0 <= accuracy <= 100000
    ):
        accuracy = None
    return float(latitude), float(longitude), float(accuracy) if accuracy is not None else None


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
    with _connect(OPERATIONS_DB_PATH) as conn:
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
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT c.*, o.hotspot_id AS operational_hotspot_id, "
            "o.decision AS promotion_status, o.promotion_reason, "
            "o.promoted_by, o.promoted_at, o.detected_zone AS operational_hotspot_zone "
            "FROM hotspot_candidates AS c "
            "LEFT JOIN operational_hotspots AS o ON o.candidate_id = c.candidate_id "
            "WHERE c.candidate_id = ?",
            (candidate_id,),
        ).fetchone()
    if not row:
        raise CandidateNotFoundError("Hotspot candidate not found.")
    return _row_to_dict(row)


def list_candidates(limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
    """List candidate metadata for an already-authorized operational caller."""
    init_operations_db()
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT c.*, o.hotspot_id AS operational_hotspot_id, "
            "o.decision AS promotion_status, o.promotion_reason, "
            "o.promoted_by, o.promoted_at, o.detected_zone AS operational_hotspot_zone "
            "FROM hotspot_candidates AS c "
            "LEFT JOIN operational_hotspots AS o ON o.candidate_id = c.candidate_id "
            "ORDER BY c.created_at DESC, c.candidate_id ASC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [_row_to_dict(row) for row in rows]


def list_candidate_events(candidate_id: str) -> List[Dict[str, Any]]:
    """Return one candidate's append-only audit trail, oldest first."""
    init_operations_db()
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM candidate_events WHERE candidate_id = ? ORDER BY event_id ASC",
            (candidate_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_operational_hotspot_for_candidate(candidate_id: str) -> Optional[Dict[str, Any]]:
    """Return the persisted authoritative record for a candidate, if promoted."""
    init_operations_db()
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM operational_hotspots WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
    if row is None:
        return None
    hotspot = dict(row)
    hotspot["reason"] = hotspot["promotion_reason"]
    return hotspot


def list_operational_hotspots(
    limit: int = 100, offset: int = 0, zone: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Return the current authoritative operational-hotspot records for GIS.

    The map source is the persisted ``operational_hotspots`` table itself. Candidate
    and report state are not used to manufacture hotspot rows after the fact. The
    hotspot's own promotion-time jurisdiction is used for server-side scope checks.
    Reading GIS never consults the mutable source report.

    Stored coordinates are revalidated on every read so malformed or legacy values
    remain queryable as unmapped records but can never become plotted points.
    """
    init_operations_db()
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM operational_hotspots "
            "WHERE (? IS NULL OR detected_zone = ?) "
            "ORDER BY promoted_at DESC, hotspot_id ASC LIMIT ? OFFSET ?",
            (zone, zone, limit, offset),
        ).fetchall()

    hotspots: List[Dict[str, Any]] = []
    for row in rows:
        stored = dict(row)
        latitude, longitude, location_accuracy = _validated_source_coordinates(stored)
        hotspots.append({
            "operational_hotspot_id": stored["hotspot_id"],
            "candidate_id": stored["candidate_id"],
            "source_report_id": stored["source_report_id"],
            "status": stored["decision"],
            "promotion_reason": stored["promotion_reason"],
            "candidate_decision_reason": stored.get("candidate_decision_reason"),
            "promoted_by": stored["promoted_by"],
            "promoted_at": stored["promoted_at"],
            "latitude": latitude,
            "longitude": longitude,
            "location_accuracy": location_accuracy,
            "has_coordinates": latitude is not None and longitude is not None,
            "detected_zone": stored["detected_zone"],
            "zone_source": stored["zone_source"],
            "assigned_at": stored["assigned_at"],
            "assigned_by": stored["assigned_by"],
            "boundary_version": stored["boundary_version"],
            "source": "operational_hotspots",
            "source_type": SourceType.AUTHORITATIVE_NMC.value,
            "verification_status": VerificationStatus.AUTHORITATIVE.value,
            "data_classification": stored["data_classification"],
        })
    return hotspots


def promote_candidate(
    candidate_id: str,
    promotion_reason: str,
    *,
    promoted_by: str,
    actor_type: str,
    expected_status: str = ACCEPTED,
    hotspot_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Explicitly promote one accepted candidate into a separate authoritative record.

    The candidate remains ``accepted``; promotion is a distinct, append-only human
    action. Candidate state, source-report eligibility, and duplicate protection are
    all rechecked immediately before the insert. The public/demo hotspot database is
    never opened by this workflow.
    """
    if not isinstance(actor_type, str) or actor_type != "human":
        raise CandidateAuthorityError("Hotspot promotion requires a human staff actor.")
    if not isinstance(promoted_by, str) or not promoted_by.strip():
        raise CandidateAuthorityError("Hotspot promotion requires an attributable actor identity.")

    reason = promotion_reason.strip()
    if not reason:
        raise CandidateError("Hotspot promotion reason is required.")
    if len(reason) > 2000:
        raise CandidateError("Hotspot promotion reason must be 2000 characters or fewer.")
    if expected_status not in ALLOWED_CANDIDATE_STATUSES:
        raise CandidateError("Invalid expected hotspot candidate status.")

    init_operations_db()
    promoted_at = _utc_now()
    hotspot_id = hotspot_id or f"ophs_{uuid.uuid4().hex}"
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN IMMEDIATE")
        candidate = conn.execute(
            "SELECT * FROM hotspot_candidates WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
        if candidate is None:
            raise CandidateNotFoundError("Hotspot candidate not found.")

        current_status = candidate["status"]
        if current_status != expected_status:
            raise CandidatePromotionConflictError(
                f"Candidate is now '{current_status}', not '{expected_status}'; reload before promoting."
            )
        if current_status != ACCEPTED:
            raise CandidatePromotionConflictError(
                "Only an accepted hotspot candidate can be promoted."
            )

        if conn.execute(
            "SELECT 1 FROM operational_hotspots WHERE candidate_id = ?", (candidate_id,)
        ).fetchone():
            raise CandidatePromotionConflictError(
                "This hotspot candidate has already been promoted."
            )

        # Re-read the canonical report at promotion time. A candidate's historical
        # acceptance is insufficient if its source was later rejected or removed.
        source = get_source_report_gis_data(candidate["source_report_id"])
        if source is None or source.get("status") != "verified":
            raise CandidatePromotionConflictError(
                "Candidate source report must currently be human-verified."
            )
        latitude, longitude, location_accuracy = _validated_source_coordinates(source)
        # Jurisdiction and assignment provenance come from this same source read.
        # Reports do not carry a real boundary version; leave that column NULL.

        try:
            conn.execute(
                """
                INSERT INTO operational_hotspots (
                    hotspot_id, candidate_id, source_report_id, decision,
                    promotion_reason, candidate_decision_reason, promoted_by,
                    promoted_at, latitude, longitude, location_accuracy,
                    detected_zone, zone_source, assigned_at, assigned_by,
                    data_classification
                ) VALUES (?, ?, ?, 'promoted', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    hotspot_id,
                    candidate_id,
                    candidate["source_report_id"],
                    reason,
                    candidate["review_reason"],
                    promoted_by,
                    promoted_at,
                    latitude,
                    longitude,
                    location_accuracy,
                    source["detected_zone"],
                    source["zone_source"],
                    source["assigned_at"],
                    source["assigned_by"],
                    DataClassification.AUTHORITATIVE.value,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise CandidatePromotionConflictError(
                "This hotspot candidate has already been promoted."
            ) from exc

        _record_event(
            conn,
            candidate_id=candidate_id,
            event_type="candidate_promoted",
            previous_status=ACCEPTED,
            new_status=ACCEPTED,
            actor_id=promoted_by,
            reason=reason,
            timestamp=promoted_at,
        )
        row = conn.execute(
            "SELECT * FROM operational_hotspots WHERE hotspot_id = ?", (hotspot_id,)
        ).fetchone()

    hotspot = dict(row)
    hotspot["reason"] = hotspot["promotion_reason"]
    return hotspot


def decide_candidate(
    candidate_id: str,
    new_status: str,
    review_reason: str,
    *,
    reviewed_by: str,
    actor_type: str,
    expected_status: str,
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
    if expected_status not in ALLOWED_CANDIDATE_STATUSES:
        raise CandidateError("Invalid expected hotspot candidate status.")

    init_operations_db()
    updated_at = _utc_now()
    with _connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        current = conn.execute(
            "SELECT * FROM hotspot_candidates WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
        if not current:
            raise CandidateNotFoundError("Hotspot candidate not found.")
        previous_status = current["status"]
        if previous_status != expected_status:
            raise CandidateConflictError(
                "Candidate status changed since it was reviewed; reload and retry."
            )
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
            raise CandidateConflictError(
                "Candidate status changed concurrently; reload and retry."
            )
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
