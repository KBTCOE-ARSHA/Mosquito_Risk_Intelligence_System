"""Safe persistence for citizen hotspot reports.

Citizen reports are deliberately isolated from ``data/structured/hotspots.db``.
They are evidence awaiting staff review, not official surveillance records.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import re
import sqlite3
import uuid
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Set

from PIL import Image, ImageOps, UnidentifiedImageError

from src.provenance import SourceType, VerificationStatus
from src.vision import VisionAssessmentClient, VisionAssessmentResult

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DB_PATH = PROJECT_ROOT / "data" / "structured" / "reports.db"
UPLOADS_DIR = PROJECT_ROOT / "data" / "uploads"
_SQLITE_TIMEOUT = 30.0
_ADDITIVE_REPORT_COLUMNS = (
    "updated_at", "verified_at", "verified_by", "ai_assessment_snapshot",
    "reviewed_at", "reviewed_by", "zone_source", "assigned_at", "assigned_by",
)


def _connect(db_path: Path | str) -> sqlite3.Connection:
    return sqlite3.connect(db_path, timeout=_SQLITE_TIMEOUT)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_LOCATION_ACCURACY_METERS = 100_000.0
ALLOWED_IMAGE_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
ALLOWED_IMAGE_MIME_TYPES = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}
# Human review decisions. ``dismissed`` is the legacy disposition and stays valid
# so existing rows, clients and audit history keep their meaning; new reviews
# record the specific decision instead.
HUMAN_REVIEW_DECISIONS = {"verified", "rejected", "needs_inspection", "duplicate"}
ALLOWED_REPORT_STATUSES = {"pending_verification", "dismissed"} | HUMAN_REVIEW_DECISIONS

# Phase 7D — verification state model.
#
# The externally visible status strings are the API/database contract and are NOT
# renamed. They are mapped onto the shared VerificationStatus vocabulary so the
# provenance model has one source of truth without changing what consumers see.
REPORT_STATUS_TO_VERIFICATION = {
    "pending_verification": VerificationStatus.PENDING_VERIFICATION,
    "verified": VerificationStatus.HUMAN_VERIFIED,
    "dismissed": VerificationStatus.UNVERIFIED,
    "rejected": VerificationStatus.UNVERIFIED,
    "duplicate": VerificationStatus.UNVERIFIED,
    # A field inspection was requested: no final human determination exists yet.
    "needs_inspection": VerificationStatus.PENDING_VERIFICATION,
}

# Valid status transitions. `dismissed` is a terminal disposition (not a
# verification state); re-opening a dismissed report is a deliberate, audited
# transition that routes through `pending_verification`.
VALID_TRANSITIONS = {
    "pending_verification": {"verified", "rejected", "needs_inspection", "duplicate", "dismissed"},
    # Inspection is an intermediate human decision; the inspector then decides.
    "needs_inspection": {"verified", "rejected", "duplicate", "dismissed", "pending_verification"},
    "verified": {"rejected", "dismissed", "pending_verification"},
    # Terminal dispositions re-open only through pending_verification.
    "rejected": {"pending_verification"},
    "duplicate": {"pending_verification"},
    "dismissed": {"pending_verification"},
}

# Audit event types. Kept distinct from verification status so an event records
# *what happened* even when the status string did not change.
EVENT_SUBMITTED = "submitted"
EVENT_VERIFIED = "verified"
EVENT_DISMISSED = "dismissed"
EVENT_REOPENED = "reopened"
EVENT_REJECTED = "rejected"
EVENT_NEEDS_INSPECTION = "needs_inspection"
EVENT_DUPLICATE = "duplicate"
EVENT_JURISDICTION_ASSIGNED = "jurisdiction_assigned"
EVENT_JURISDICTION_REASSIGNED = "jurisdiction_reassigned"

_STORED_IMAGE_NAME = re.compile(r"^rpt_[0-9a-f]{12}\.(?:jpg|png|webp)$")


class ReportValidationError(ValueError):
    """Raised when a citizen report does not meet the public input contract."""


class ReportConflictError(ReportValidationError):
    """Raised when a reviewer acted on a report state that is no longer current."""


class ReportAuthorityError(ReportValidationError):
    """Raised when a report state change is attempted without a human staff actor.

    This is a fail-closed guard local to the domain helper. ``PolicyEngine`` remains
    the authorization authority; this only ensures a direct in-process call cannot
    write an audit row that falsely asserts a human verification.
    """


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _citizen_reports_ddl(table: str) -> str:
    statuses = ", ".join(f"'{status}'" for status in sorted(ALLOWED_REPORT_STATUSES))
    return f"""
        CREATE TABLE IF NOT EXISTS {table} (
            report_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            updated_at TEXT,
            user_query TEXT,
            image_filename TEXT,
            latitude REAL,
            longitude REAL,
            location_accuracy REAL,
            detected_zone TEXT,
            zone_source TEXT,
            assigned_at TEXT,
            assigned_by TEXT,
            ai_visual_assessment TEXT,
            ai_risk_score TEXT CHECK(ai_risk_score IN ('High', 'Medium', 'Low', 'Indeterminate')),
            ai_assessment_snapshot TEXT,
            status TEXT NOT NULL DEFAULT 'pending_verification'
                CHECK(status IN ({statuses})),
            language TEXT NOT NULL DEFAULT 'en',
            admin_notes TEXT,
            verified_at TEXT,
            verified_by TEXT,
            reviewed_at TEXT,
            reviewed_by TEXT
        );
    """


def _migrate_status_check_constraint(conn: sqlite3.Connection) -> None:
    """Widen the status CHECK on an existing store without losing a row.

    SQLite cannot alter a CHECK constraint, so a store created before the human
    review decisions existed is rebuilt: every row is copied into a table with
    the current constraint, then the tables are swapped. It runs in one
    transaction, so a failure leaves the original table untouched. A store
    already on the current vocabulary is left alone.
    """
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'citizen_reports'"
    ).fetchone()
    if row is None or all(f"'{status}'" in row[0] for status in ALLOWED_REPORT_STATUSES):
        return

    columns = ", ".join(r[1] for r in conn.execute("PRAGMA table_info(citizen_reports)"))
    # The caller owns the transaction including all additive changes.
    conn.execute(_citizen_reports_ddl("citizen_reports_migrating").replace("IF NOT EXISTS ", ""))
    conn.execute(
        f"INSERT INTO citizen_reports_migrating ({columns}) SELECT {columns} FROM citizen_reports"
    )
    conn.execute("DROP TABLE citizen_reports")
    conn.execute("ALTER TABLE citizen_reports_migrating RENAME TO citizen_reports")


def _reports_schema_ready(conn: sqlite3.Connection) -> bool:
    tables = {
        row[0]: row[1]
        for row in conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'")
    }
    citizen_ddl = tables.get("citizen_reports")
    if not citizen_ddl or "report_events" not in tables or "staff_users" not in tables:
        return False
    if not all(f"'{status}'" in citizen_ddl for status in ALLOWED_REPORT_STATUSES):
        return False
    existing_columns = {row[1] for row in conn.execute("PRAGMA table_info(citizen_reports)")}
    if not set(_ADDITIVE_REPORT_COLUMNS).issubset(existing_columns):
        return False
    has_null_updated = conn.execute(
        "SELECT 1 FROM citizen_reports WHERE updated_at IS NULL LIMIT 1"
    ).fetchone()
    return has_null_updated is None


def init_reports_db() -> None:
    """Create the separate citizen-report store and apply additive migrations."""
    REPORTS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

    if REPORTS_DB_PATH.is_file():
        with _connect(REPORTS_DB_PATH) as conn:
            if _reports_schema_ready(conn):
                return

    with _connect(REPORTS_DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        # Serialize inspection and DDL across processes, then refresh the snapshot.
        conn.execute("BEGIN IMMEDIATE")
        if _reports_schema_ready(conn):
            return
        cursor = conn.cursor()
        cursor.execute(_citizen_reports_ddl("citizen_reports"))
        existing_columns = {row[1] for row in cursor.execute("PRAGMA table_info(citizen_reports)")}
        for column in _ADDITIVE_REPORT_COLUMNS:
            if column not in existing_columns:
                cursor.execute(f"ALTER TABLE citizen_reports ADD COLUMN {column} TEXT")
        _migrate_status_check_constraint(conn)
        cursor.execute("UPDATE citizen_reports SET updated_at = created_at WHERE updated_at IS NULL")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_citizen_reports_status_created "
            "ON citizen_reports(status, created_at DESC)"
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS report_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                previous_status TEXT,
                new_status TEXT NOT NULL,
                actor_type TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                reason TEXT,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (report_id) REFERENCES citizen_reports(report_id)
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_report_events_report_id "
            "ON report_events(report_id, event_id)"
        )

    # Ensure staff_users table is also present in reports.db (Phase 7G)
    from src.auth import init_staff_db
    init_staff_db(REPORTS_DB_PATH)


def _safe_upload_path(report_id: str, extension: str) -> Path:
    if extension not in ALLOWED_IMAGE_FORMATS.values():
        raise ReportValidationError("Unsupported image format.")
    upload_root = UPLOADS_DIR.resolve()
    image_path = (upload_root / f"{report_id}{extension}").resolve()
    if image_path.parent != upload_root:
        raise ReportValidationError("Invalid upload destination.")
    return image_path


def validate_uploaded_filename(filename: Optional[str]) -> str:
    """Accept only a plain JPEG/PNG/WebP filename; never use it for storage."""
    if not filename or Path(filename).name != filename or ".." in filename:
        raise ReportValidationError("Invalid image filename.")
    extension = Path(filename).suffix.lower()
    if extension == ".jpeg":
        extension = ".jpg"
    if extension not in ALLOWED_IMAGE_FORMATS.values():
        raise ReportValidationError("Only JPEG, PNG, and WebP images are supported.")
    return extension


def validate_image_bytes(image_bytes: bytes, extension: str) -> str:
    """Decode an image and return its server-approved extension."""
    if not image_bytes or len(image_bytes) > MAX_IMAGE_BYTES:
        raise ReportValidationError("Photo file size exceeds 5MB limit.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(image_bytes)) as image:
                image.verify()
            with Image.open(io.BytesIO(image_bytes)) as image:
                detected_format = image.format
                image.load()
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        SyntaxError,
        UnidentifiedImageError,
        ValueError,
    ) as exc:
        raise ReportValidationError("Photo is not a valid supported image.") from exc

    expected_extension = ALLOWED_IMAGE_FORMATS.get(detected_format or "")
    if not expected_extension or extension != expected_extension:
        raise ReportValidationError("Image filename does not match its actual format.")
    return expected_extension


def validate_coordinates(
    latitude: Optional[float], longitude: Optional[float], location_accuracy: Optional[float]
) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """Validate optional one-time GPS data before the privacy-preserving rounding."""
    if (latitude is None) != (longitude is None):
        raise ReportValidationError("Latitude and longitude must be provided together.")
    if latitude is None:
        if location_accuracy is not None:
            raise ReportValidationError("Location accuracy requires coordinates.")
        return None, None, None

    values = (latitude, longitude, location_accuracy)
    if any(value is not None and not math.isfinite(value) for value in values):
        raise ReportValidationError("Location values must be finite numbers.")
    if not -90 <= latitude <= 90:
        raise ReportValidationError("Latitude must be between -90 and 90.")
    if not -180 <= longitude <= 180:
        raise ReportValidationError("Longitude must be between -180 and 180.")
    if location_accuracy is not None and not 0 <= location_accuracy <= MAX_LOCATION_ACCURACY_METERS:
        raise ReportValidationError("Location accuracy must be between 0 and 100000 metres.")
    return round(latitude, 4), round(longitude, 4), round(location_accuracy, 1) if location_accuracy is not None else None


def _ai_snapshot(
    result: VisionAssessmentResult,
    model: Optional[str],
    ai_ran: bool,
) -> Dict[str, Any]:
    """Serialize the structured AI assessment into an immutable, JSON-safe snapshot.

    This is the source-type ``derived_ai_assessment`` evidence, kept distinct from any
    later human verification decision. It is stored verbatim and never overwritten.
    """
    return {
        "ai_ran": ai_ran,
        "admitted": result.attempted or ai_ran,
        "attempted": result.attempted or ai_ran,
        "model": model,
        "generated_at": _utc_now(),
        "assessment": result.assessment,
        "risk": result.risk,
        "evidence": list(result.evidence),
        "confidence": result.confidence,
        "limitations": list(result.limitations),
        "success": result.success,
        "error": result.error,
    }


def assess_visual_evidence(
    has_image: bool,
    user_query: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
) -> tuple[str, str, Optional[Dict[str, Any]]]:
    """Inspect visual evidence with local vision AI; never confirms an official hotspot.

    Returns ``(narrative, risk_score, snapshot)``. The snapshot preserves the full
    structured AI assessment (assessment, evidence, confidence, limitations) as an
    immutable record so a later human verification can never silently overwrite it.
    """
    if not has_image:
        result = VisionAssessmentResult(
            assessment="indeterminate",
            risk="Indeterminate",
            evidence=[],
            confidence="low",
            limitations=["No photo attached"],
            narrative_summary=(
                "No photo attached. Location report logged based on user narrative. "
                "Field inspection recommended to inspect potential breeding containers or stagnant water."
            ),
            success=True,
        )
        return result.narrative_summary, result.risk, _ai_snapshot(result, model=None, ai_ran=False)

    if image_bytes:
        try:
            client = VisionAssessmentClient()
            result = client.assess_image(image_bytes=image_bytes, user_notes=user_query)
            return result.narrative_summary, result.risk, _ai_snapshot(result, model=client.model, ai_ran=result.success)
        except Exception as exc:
            logger.warning("Vision client execution failed (type=%s)", type(exc).__name__)
            result = VisionAssessmentResult(
                assessment="indeterminate",
                risk="Indeterminate",
                evidence=[],
                confidence="low",
                limitations=["Vision model offline or inconclusive image evidence"],
                narrative_summary=(
                    "Photo logged for surveillance inspection. AI visual assessment unavailable or inconclusive; "
                    "awaiting manual inspection by a Nashik vector control officer."
                ),
                success=False,
                error="Vision client execution failed",
            )
            return result.narrative_summary, result.risk, _ai_snapshot(result, model=None, ai_ran=False)

    result = VisionAssessmentResult(
        assessment="indeterminate",
        risk="Low",
        evidence=[],
        confidence="low",
        limitations=["No assessable image bytes"],
        narrative_summary=(
            "Photo logged for surveillance inspection. Awaiting manual inspection by a Nashik vector control officer."
        ),
        success=True,
    )
    return result.narrative_summary, result.risk, _ai_snapshot(result, model=None, ai_ran=False)


class ReportKeyConflict(ValueError):
    pass


def _replay(conn, key, fingerprint):
    row = conn.execute("""
        SELECT k.fingerprint, r.report_id, r.created_at, r.ai_visual_assessment,
               r.ai_risk_score, r.language, r.ai_assessment_snapshot
        FROM report_keys k JOIN citizen_reports r ON r.report_id=k.report_id
        WHERE k.key_hash=?
    """, (key,)).fetchone()
    if not row:
        return None
    if row[0] != fingerprint:
        raise ReportKeyConflict()
    snapshot = json.loads(row[6] or "{}")
    return dict(report_id=row[1], created_at=row[2], ai_visual_assessment=row[3],
                ai_risk_score=row[4], language=row[5], status="pending_verification",
                vision_generated=bool(snapshot.get("ai_ran")))


def save_report(
    user_query: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    image_extension: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    location_accuracy: Optional[float] = None,
    language: str = "en",
    detected_zone: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist a validated citizen report without touching official surveillance data."""
    init_reports_db()
    normalized_query = user_query.strip() if user_query else None
    if normalized_query and len(normalized_query) > 2000:
        raise ReportValidationError("Report notes must be 2000 characters or fewer.")
    if language not in {"en", "mr", "hi", "auto"}:
        raise ReportValidationError("Unsupported report language.")
    lat, lon, accuracy = validate_coordinates(latitude, longitude, location_accuracy)
    if not normalized_query and not image_bytes and lat is None:
        raise ReportValidationError("A report needs notes, a photo, or a location.")

    key = None
    if idempotency_key is not None:
        if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", idempotency_key):
            raise ReportValidationError("Idempotency-Key must be a random UUID v4.")
        key = hashlib.sha256(idempotency_key.encode()).hexdigest()
        fields = [normalized_query, lat, lon, accuracy, language, detected_zone, image_extension]
        fingerprint = hashlib.sha256(json.dumps(fields).encode() + (image_bytes or b"")).hexdigest()
        with _connect(REPORTS_DB_PATH) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS report_keys (
                key_hash TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, report_id TEXT NOT NULL UNIQUE,
                expires_at INTEGER
            )""")
            if "expires_at" not in {row[1] for row in conn.execute("PRAGMA table_info(report_keys)")}:
                conn.execute("ALTER TABLE report_keys ADD COLUMN expires_at INTEGER")
                conn.execute("""UPDATE report_keys SET expires_at=(
                    SELECT unixepoch(created_at) + 86400 FROM citizen_reports
                    WHERE citizen_reports.report_id=report_keys.report_id
                )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_report_key_expiry ON report_keys(expires_at)")
            conn.execute("DELETE FROM report_keys WHERE expires_at IS NULL OR expires_at <= unixepoch()")
            existing = _replay(conn, key, fingerprint)
            if existing:
                return existing

    report_id = f"rpt_{uuid.uuid4().hex[:12]}"
    created_at = _utc_now()
    image_filename = None
    image_path: Optional[Path] = None
    if image_bytes:
        extension = image_extension or ""
        approved_extension = validate_image_bytes(image_bytes, extension)
        # Validation does not remove metadata. Re-encode only decoded pixels,
        # applying orientation first so browser-visible rotation is preserved.
        with Image.open(io.BytesIO(image_bytes)) as original:
            oriented = ImageOps.exif_transpose(original)
            mode = "RGBA" if "A" in oriented.getbands() or "transparency" in oriented.info else "RGB"
            pixels = oriented.convert(mode)
            clean = Image.new(mode, pixels.size)
            clean.paste(pixels)
            output = io.BytesIO()
            clean.save(output, format={".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[approved_extension])
            image_bytes = output.getvalue()
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise ReportValidationError("Processed photo file size exceeds 5MB limit.")
        image_path = _safe_upload_path(report_id, approved_extension)
        image_filename = image_path.name

    assessment_text, risk_score, snapshot = assess_visual_evidence(
        bool(image_bytes), normalized_query, image_bytes=image_bytes
    )
    try:
        with _connect(REPORTS_DB_PATH) as conn:
            if key:
                conn.execute("BEGIN IMMEDIATE")
                existing = _replay(conn, key, fingerprint)
                if existing:
                    return existing
                conn.execute("""INSERT INTO report_keys (key_hash, fingerprint, report_id, expires_at)
                                VALUES (?, ?, ?, unixepoch(?) + 86400)""",
                             (key, fingerprint, report_id, created_at))
            if image_path is not None:
                image_path.write_bytes(image_bytes)
            conn.execute(
                """
                INSERT INTO citizen_reports (
                    report_id, created_at, updated_at, user_query, image_filename,
                    latitude, longitude, location_accuracy, detected_zone, ai_visual_assessment,
                    ai_risk_score, ai_assessment_snapshot, status, language
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_verification', ?)
                """,
                (
                    report_id, created_at, created_at, normalized_query, image_filename,
                    lat, lon, accuracy, detected_zone, assessment_text, risk_score,
                    json.dumps(snapshot, ensure_ascii=False), language,
                ),
            )
            _record_event(
                conn,
                report_id=report_id,
                event_type=EVENT_SUBMITTED,
                previous_status=None,
                new_status="pending_verification",
                actor_type="citizen",
                actor_id="anonymous",
                reason=None,
                timestamp=created_at,
            )
    except Exception:
        if image_path is not None:
            image_path.unlink(missing_ok=True)
        raise

    return {
        "report_id": report_id,
        "created_at": created_at,
        "user_query": normalized_query,
        "image_filename": image_filename,
        "vision_generated": bool(snapshot and snapshot.get("ai_ran")),
        "latitude": lat,
        "longitude": lon,
        "location_accuracy": accuracy,
        "detected_zone": detected_zone,
        "ai_visual_assessment": assessment_text,
        "ai_risk_score": risk_score,
        "status": "pending_verification",
        "language": language,
    }


def public_report_view(report: Dict[str, Any]) -> Dict[str, Any]:
    """Return only the submission receipt intended for the reporting citizen."""
    return {
        key: report[key]
        for key in ("report_id", "created_at", "ai_visual_assessment", "ai_risk_score", "status", "language")
    }


def _report_row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    """Return the protected staff representation of a citizen report.

    The stored snapshot remains the canonical AI assessment.  Provenance is
    presentation metadata derived from the established report state rather
    than a second persisted provenance model.  Citizen reports do not yet
    have an assigned data classification in this prototype.
    """
    report = dict(row)
    report["image_url"] = (
        f"/reports/{report['report_id']}/image" if report.get("image_filename") else None
    )
    report["source_type"] = SourceType.CITIZEN_REPORT.value
    verification = REPORT_STATUS_TO_VERIFICATION.get(report.get("status"))
    report["verification_status"] = (
        verification.value if verification else VerificationStatus.UNVERIFIED.value
    )
    report["data_classification"] = None
    return report


def get_report_scope_data(report_id: str) -> Optional[Dict[str, Any]]:
    """Return minimal report metadata (report_id, detected_zone, status) for authorization checks."""
    init_reports_db()
    with _connect(REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT report_id, detected_zone, status FROM citizen_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    if not row:
        return None
    return dict(row)


def list_reports(
    status_filter: Optional[str] = None,
    scope_zones: Optional[FrozenSet[str] | Set[str]] = None,
    include_unassigned: bool = False,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """List reports for an already-authorized staff caller, filtered by scope if restricted."""
    init_reports_db()
    query = "SELECT * FROM citizen_reports"
    clauses: list[str] = []
    params: list[Any] = []

    if status_filter:
        clauses.append("status = ?")
        params.append(status_filter)

    if scope_zones is not None:
        if not scope_zones:
            clauses.append("detected_zone IS NULL" if include_unassigned else "1 = 0")
        else:
            placeholders = ",".join("?" for _ in scope_zones)
            zone_clause = f"detected_zone IN ({placeholders})"
            if include_unassigned:
                zone_clause = f"({zone_clause} OR detected_zone IS NULL)"
            clauses.append(zone_clause)
            params.extend(list(scope_zones))

    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with _connect(REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, tuple(params)).fetchall()
    return [_report_row_to_dict(row) for row in rows]


def list_assignable_jurisdictions() -> List[str]:
    """Return configured staff jurisdiction names without inferring geographic boundaries."""
    init_reports_db()
    zones: set[str] = set()
    with _connect(REPORTS_DB_PATH) as conn:
        rows = conn.execute(
            "SELECT scope_zones FROM staff_users WHERE is_active = 1 AND scope_zones IS NOT NULL"
        ).fetchall()
    for (raw_scope,) in rows:
        try:
            parsed = json.loads(raw_scope)
        except (TypeError, ValueError):
            continue
        if not isinstance(parsed, list):
            continue
        for zone in parsed:
            if isinstance(zone, str) and zone.strip():
                zones.add(zone.strip())
    return sorted(zones)


def assign_report_jurisdiction(
    report_id: str,
    zone: str,
    *,
    assigned_by: str,
    actor_type: str,
    expected_zone: Optional[str],
) -> Optional[Dict[str, Any]]:
    """Apply an explicit human jurisdiction assignment with provenance and audit."""
    if not isinstance(actor_type, str) or actor_type != "human":
        raise ReportAuthorityError("Jurisdiction assignment requires a human staff actor.")
    if not isinstance(assigned_by, str) or not assigned_by.strip():
        raise ReportAuthorityError("Jurisdiction assignment requires an attributable actor identity.")
    if not isinstance(zone, str) or not zone.strip() or len(zone.strip()) > 100:
        raise ReportValidationError("A valid jurisdiction zone is required.")
    normalized_zone = zone.strip()
    if expected_zone is not None:
        if not isinstance(expected_zone, str) or not expected_zone.strip() or len(expected_zone.strip()) > 100:
            raise ReportValidationError("Invalid expected jurisdiction zone.")
        expected_zone = expected_zone.strip()

    valid_zones = set(list_assignable_jurisdictions())
    if normalized_zone not in valid_zones:
        raise ReportValidationError("Jurisdiction zone is not configured for an active staff scope.")

    assigned_at = _utc_now()
    with _connect(REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        current = conn.execute(
            "SELECT detected_zone, status FROM citizen_reports WHERE report_id = ?", (report_id,)
        ).fetchone()
        if current is None:
            return None
        previous_zone = current["detected_zone"]
        if previous_zone != expected_zone:
            raise ReportConflictError(
                "Report jurisdiction changed since it was reviewed; reload before assigning."
            )
        if previous_zone == normalized_zone:
            raise ReportValidationError("Report is already assigned to that jurisdiction.")

        if expected_zone is None:
            cursor = conn.execute(
                """
                UPDATE citizen_reports
                SET detected_zone = ?, zone_source = 'human_assigned', assigned_at = ?,
                    assigned_by = ?, updated_at = ?
                WHERE report_id = ? AND detected_zone IS NULL
                """,
                (normalized_zone, assigned_at, assigned_by, assigned_at, report_id),
            )
        else:
            cursor = conn.execute(
                """
                UPDATE citizen_reports
                SET detected_zone = ?, zone_source = 'human_assigned', assigned_at = ?,
                    assigned_by = ?, updated_at = ?
                WHERE report_id = ? AND detected_zone = ?
                """,
                (normalized_zone, assigned_at, assigned_by, assigned_at, report_id, expected_zone),
            )
        if cursor.rowcount == 0:
            raise ReportConflictError(
                "Report jurisdiction changed concurrently; reload before assigning."
            )

        _record_event(
            conn,
            report_id=report_id,
            event_type=(
                EVENT_JURISDICTION_REASSIGNED if previous_zone is not None
                else EVENT_JURISDICTION_ASSIGNED
            ),
            previous_status=current["status"],
            new_status=current["status"],
            actor_type="staff",
            actor_id=assigned_by,
            reason=f"Jurisdiction assigned to {normalized_zone}",
            timestamp=assigned_at,
        )
        row = conn.execute(
            "SELECT * FROM citizen_reports WHERE report_id = ?", (report_id,)
        ).fetchone()
    return _report_row_to_dict(row)


def get_report_image_path(report_id: str) -> Optional[Path]:
    """Return a contained, server-generated image path for an authorized request."""
    init_reports_db()
    with _connect(REPORTS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT image_filename FROM citizen_reports WHERE report_id = ?", (report_id,)
        ).fetchone()
    if not row or not row[0] or not _STORED_IMAGE_NAME.fullmatch(row[0]):
        return None
    image_path = _safe_upload_path(report_id, Path(row[0]).suffix)
    return image_path if image_path.is_file() else None


def _record_event(
    conn: sqlite3.Connection,
    *,
    report_id: str,
    event_type: str,
    previous_status: Optional[str],
    new_status: str,
    actor_type: str,
    actor_id: str,
    reason: Optional[str],
    timestamp: str,
) -> None:
    """Append one audit event. Runs inside the caller's transaction.

    ``actor_type``/``actor_id`` record *who* acted without ever storing a credential:
    the actor_id is the role token identifier, not the secret itself.
    """
    conn.execute(
        """
        INSERT INTO report_events (
            report_id, event_type, previous_status, new_status,
            actor_type, actor_id, reason, timestamp
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (report_id, event_type, previous_status, new_status, actor_type, actor_id, reason, timestamp),
    )


def list_report_events(report_id: str) -> List[Dict[str, Any]]:
    """Return the append-only audit trail for one report, oldest first."""
    init_reports_db()
    with _connect(REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM report_events WHERE report_id = ? ORDER BY event_id ASC",
            (report_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def update_report_status(
    report_id: str,
    new_status: str,
    admin_notes: Optional[str] = None,
    verified_by: Optional[str] = None,
    *,
    actor_type: str,
    expected_status: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Apply an authorized staff review state; never write to ``hotspots.db``.

    A state change is rejected unless it is an allowed transition from the report's
    current status, and every accepted change is recorded as an audit event in the same
    transaction. The original AI assessment snapshot is never overwritten by this path.

    ``actor_type`` is required and must be ``"human"``. Report verification is a
    human-authority action, so this helper refuses before opening a transaction
    rather than trusting that an endpoint-level policy check ran. ``verified_by``
    must carry a real identity — a missing actor refuses the write instead of
    fabricating attribution.

    ``expected_status`` is the status the reviewer was looking at. When given and
    no longer current, the decision is refused with ``ReportConflictError`` so a
    stale screen cannot overwrite another reviewer's decision. Every decision
    records the reviewer and time in ``reviewed_by``/``reviewed_at``.
    """
    # Fail closed before any DB work: no actor context, no state change.
    if not isinstance(actor_type, str) or actor_type != "human":
        raise ReportAuthorityError(
            "Report verification requires a human staff actor."
        )
    if not isinstance(verified_by, str) or not verified_by.strip():
        raise ReportAuthorityError(
            "Report verification requires an attributable actor identity."
        )

    init_reports_db()
    if new_status not in ALLOWED_REPORT_STATUSES:
        raise ReportValidationError("Invalid report status.")
    if admin_notes is not None and len(admin_notes) > 2000:
        raise ReportValidationError("Admin notes must be 2000 characters or fewer.")

    # The audit column vocabulary is {citizen, staff} — a different axis from the
    # {human, ai_agent} guard above, which proves a human authored this transition.
    audit_actor_type = "staff"
    actor_id = verified_by

    updated_at = _utc_now()
    verified_at = updated_at if new_status == "verified" else None
    with _connect(REPORTS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        current = conn.execute(
            "SELECT status FROM citizen_reports WHERE report_id = ?", (report_id,)
        ).fetchone()
        if current is None:
            return None

        previous_status = current["status"]
        if expected_status is not None and expected_status != previous_status:
            raise ReportConflictError(
                f"Report is now '{previous_status}', not '{expected_status}'; reload before deciding."
            )
        if previous_status == new_status:
            raise ReportValidationError(
                f"Report is already '{new_status}'; no transition to record."
            )
        allowed_next = VALID_TRANSITIONS.get(previous_status, set())
        if new_status not in allowed_next:
            raise ReportValidationError(
                f"Invalid transition from '{previous_status}' to '{new_status}'."
            )

        event_type = {
            "verified": EVENT_VERIFIED,
            "rejected": EVENT_REJECTED,
            "needs_inspection": EVENT_NEEDS_INSPECTION,
            "duplicate": EVENT_DUPLICATE,
            "dismissed": EVENT_DISMISSED,
            "pending_verification": EVENT_REOPENED,
        }[new_status]

        # Optimistic concurrency guard: the WHERE clause re-checks the status so a
        # concurrent transition that already moved the report fails to match.
        cursor = conn.execute(
            """
            UPDATE citizen_reports
            SET status = ?, admin_notes = ?, updated_at = ?, verified_at = ?, verified_by = ?,
                reviewed_at = ?, reviewed_by = ?
            WHERE report_id = ? AND status = ?
            """,
            (
                new_status, admin_notes, updated_at, verified_at,
                verified_by if verified_at else None,
                updated_at, verified_by, report_id, previous_status,
            ),
        )
        if cursor.rowcount == 0:
            raise ReportValidationError(
                "Report status changed concurrently; reload and retry."
            )

        _record_event(
            conn,
            report_id=report_id,
            event_type=event_type,
            previous_status=previous_status,
            new_status=new_status,
            actor_type=audit_actor_type,
            actor_id=actor_id,
            reason=admin_notes,
            timestamp=updated_at,
        )
        row = conn.execute(
            "SELECT * FROM citizen_reports WHERE report_id = ?", (report_id,)
        ).fetchone()
    return _report_row_to_dict(row)
