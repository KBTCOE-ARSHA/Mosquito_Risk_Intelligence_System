"""Deterministic synthetic demo seeder for Mosquito RAG Nashik (Phase 7G-7I).

Sets up reproducible demo state:
1. Staff identities in reports.db (Admin + Scoped Field Worker)
2. Synthetic verified citizen reports with GPS and demo zones in reports.db
3. Hotspot candidate lifecycle (Proposed candidate + Accepted candidate) in operations.db
4. Audit trails across report_events and candidate_events

Usage:
    python scripts/seed_demo.py

Tokens are generated deterministically or via environment variables and printed to stdout.
Never commit live credentials to the repository.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.auth import DataClassification, Role, create_staff_user, hash_token, init_staff_db
from src.operations import (
    PENDING_OPERATIONAL_REVIEW,
    create_candidate,
    decide_candidate,
    init_operations_db,
    OPERATIONS_DB_PATH,
)
from src.reports import REPORTS_DB_PATH, init_reports_db


DEMO_REPORT_IDS = (
    "rep_demo_west_001",
    "rep_demo_west_002",
    "rep_demo_pending_003",
)
DEMO_PENDING_CANDIDATE_ID = "cand_demo_west_001"
DEMO_ACCEPTED_CANDIDATE_ID = "cand_demo_west_002"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def seed_demo_environment():
    print("=" * 60)
    print("Mosquito RAG Nashik — Deterministic Demo Seeder")
    print("=" * 60)

    # 1. Initialize databases
    init_reports_db()
    init_operations_db()
    init_staff_db()

    # 2. Seed Staff Users
    # Deterministic demo tokens (or from environment if provided)
    admin_token = os.getenv("DEMO_ADMIN_TOKEN", secrets.token_urlsafe(24))
    fw_token = os.getenv("DEMO_FIELD_WORKER_TOKEN", secrets.token_urlsafe(24))

    admin_user = create_staff_user(
        staff_id="staff_demo_admin",
        name="Dr. Priya Deshmukh (Admin)",
        role=Role.ADMIN,
        token=admin_token,
        scope_zones=None,  # Unrestricted
        created_by="seed_demo",
    )

    fw_user = create_staff_user(
        staff_id="staff_demo_fw_west",
        name="Ramesh Patil (Field Worker - West)",
        role=Role.FIELD_WORKER,
        token=fw_token,
        scope_zones={"West", "Central"},
        created_by="staff_demo_admin",
    )

    print("\n[1/3] Staff identities provisioned in reports.db:")
    print(f"  • Admin:        {admin_user['name']} (ID: {admin_user['staff_id']})")
    print(f"    Scope:        Unrestricted (All Zones)")
    print(f"    Bearer Token: {admin_token}")
    print(f"  • Field Worker: {fw_user['name']} (ID: {fw_user['staff_id']})")
    print(f"    Scope:        West, Central")
    print(f"    Bearer Token: {fw_token}")

    # 3. Seed Synthetic Citizen Reports in reports.db
    now = _utc_now()
    demo_reports = [
        {
            "report_id": "rep_demo_west_001",
            "created_at": now,
            "updated_at": now,
            "user_query": "Stagnant water accumulation in open drain behind main market",
            "image_filename": None,
            "latitude": 19.9975,
            "longitude": 73.7898,
            "location_accuracy": 8.5,
            "detected_zone": "West",
            "ai_visual_assessment": "Stagnant drainage pool with floating debris; high probability of Culex/Aedes breeding.",
            "ai_risk_score": "High",
            "ai_assessment_snapshot": json.dumps({
                "risk_score": "High",
                "confidence": 0.92,
                "findings": ["Stagnant grey water", "Drainage blockage", "High mosquito density reported"],
                "recommendation": "Field inspection and targeted larvicide treatment.",
            }),
            "status": "verified",
            "language": "en",
            "admin_notes": "Inspected on-site by field officer. High larval density confirmed.",
            "verified_at": now,
            "verified_by": fw_user["staff_id"],
        },
        {
            "report_id": "rep_demo_west_002",
            "created_at": now,
            "updated_at": now,
            "user_query": "Uncovered domestic water storage barrel with visible mosquito larvae",
            "image_filename": None,
            "latitude": 20.0050,
            "longitude": 73.7750,
            "location_accuracy": 12.0,
            "detected_zone": "West",
            "ai_visual_assessment": "Domestic open storage container with visible larvae and pupae.",
            "ai_risk_score": "High",
            "ai_assessment_snapshot": json.dumps({
                "risk_score": "High",
                "confidence": 0.88,
                "findings": ["Open water container", "Aedes larval movement detected"],
                "recommendation": "Source reduction (empty container) and abate larvicide.",
            }),
            "status": "verified",
            "language": "en",
            "admin_notes": "Verified on-site. Owner notified for source reduction.",
            "verified_at": now,
            "verified_by": admin_user["staff_id"],
        },
        {
            "report_id": "rep_demo_pending_003",
            "created_at": now,
            "updated_at": now,
            "user_query": "Waterlogging near construction basement and clogged gutter",
            "image_filename": None,
            "latitude": 19.9910,
            "longitude": 73.7920,
            "location_accuracy": 15.0,
            "detected_zone": "Central",
            "ai_visual_assessment": "Construction pit with water accumulation.",
            "ai_risk_score": "Medium",
            "ai_assessment_snapshot": json.dumps({
                "risk_score": "Medium",
                "confidence": 0.75,
                "findings": ["Construction runoff pool"],
                "recommendation": "Routine field survey.",
            }),
            "status": "pending_verification",
            "language": "en",
            "admin_notes": None,
            "verified_at": None,
            "verified_by": None,
        },
    ]

    with sqlite3.connect(REPORTS_DB_PATH) as conn:
        # Demo reports are reset as a unit.  Their audit events are derived demo
        # state, so remove the prior seed events before rebuilding the fixed rows.
        placeholders = ",".join("?" for _ in DEMO_REPORT_IDS)
        conn.execute(
            f"DELETE FROM report_events WHERE report_id IN ({placeholders})",
            DEMO_REPORT_IDS,
        )
        for r in demo_reports:
            conn.execute(
                """
                INSERT OR REPLACE INTO citizen_reports (
                    report_id, created_at, updated_at, user_query, image_filename,
                    latitude, longitude, location_accuracy, detected_zone,
                    ai_visual_assessment, ai_risk_score, ai_assessment_snapshot,
                    status, language, admin_notes, verified_at, verified_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["report_id"], r["created_at"], r["updated_at"], r["user_query"],
                    r["image_filename"], r["latitude"], r["longitude"], r["location_accuracy"],
                    r["detected_zone"], r["ai_visual_assessment"], r["ai_risk_score"],
                    r["ai_assessment_snapshot"], r["status"], r["language"], r["admin_notes"],
                    r["verified_at"], r["verified_by"],
                ),
            )
            # Add audit event
            conn.execute(
                """
                INSERT INTO report_events (
                    report_id, event_type, previous_status, new_status,
                    actor_type, actor_id, reason, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["report_id"],
                    "verification_status_changed" if r["status"] == "verified" else "report_created",
                    "pending_verification" if r["status"] == "verified" else None,
                    r["status"],
                    "field_worker" if r["verified_by"] == fw_user["staff_id"] else "admin" if r["verified_by"] else "citizen",
                    r["verified_by"] or "citizen_anonymous",
                    r["admin_notes"] or "Citizen report received via web intake",
                    r["created_at"],
                ),
            )

    print("\n[2/3] Synthetic citizen reports seeded in reports.db:")
    print("  • rep_demo_west_001: Verified (Zone: West, GPS: 19.9975, 73.7898)")
    print("  • rep_demo_west_002: Verified (Zone: West, GPS: 20.0050, 73.7750)")
    print("  • rep_demo_pending_003: Pending Verification (Zone: Central)")

    # 4. Seed Operational Hotspot Candidates in operations.db
    # Clear existing demo candidates to keep it idempotent
    demo_source_ids = ["rep_demo_west_001", "rep_demo_west_002"]
    with sqlite3.connect(OPERATIONS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        existing = conn.execute(
            f"SELECT candidate_id FROM hotspot_candidates WHERE source_report_id IN ({','.join('?' for _ in demo_source_ids)})",
            demo_source_ids,
        ).fetchall()
        for row in existing:
            cand_id = row["candidate_id"]
            conn.execute("DELETE FROM candidate_events WHERE candidate_id = ?", (cand_id,))
            conn.execute("DELETE FROM hotspot_candidates WHERE candidate_id = ?", (cand_id,))

    # Candidate 1: Proposed by field worker (pending_operational_review)
    cand_1 = create_candidate(
        source_report_id="rep_demo_west_001",
        creation_reason="Severe larval density observed during West zone inspection; proposed for municipal chemical larvicide spray schedule.",
        created_by=fw_user["staff_id"],
        candidate_id=DEMO_PENDING_CANDIDATE_ID,
    )

    # Candidate 2: Proposed by field worker and Accepted by admin
    cand_2 = create_candidate(
        source_report_id="rep_demo_west_002",
        creation_reason="Persistent breeding site in high-density residential area; candidate proposed for operational GIS tracking.",
        created_by=fw_user["staff_id"],
        candidate_id=DEMO_ACCEPTED_CANDIDATE_ID,
    )
    cand_2_accepted = decide_candidate(
        candidate_id=cand_2["candidate_id"],
        new_status="accepted",
        review_reason="Approved for targeted vector control intervention and operational spatial monitoring.",
        reviewed_by=admin_user["staff_id"],
        actor_type="human",
        expected_status=PENDING_OPERATIONAL_REVIEW,
    )

    print("\n[3/3] Operational Hotspot Candidates seeded in operations.db:")
    print(f"  • {cand_1['candidate_id']}: STATUS = pending_operational_review (Proposed by Field Worker)")
    print(f"    Source Report: {cand_1['source_report_id']} (Coordinates dynamically resolved from reports.db)")
    print(f"  • {cand_2['candidate_id']}: STATUS = accepted (Decided by Admin)")
    print(f"    Source Report: {cand_2['source_report_id']} (Coordinates dynamically resolved from reports.db)")

    print("\n" + "=" * 60)
    print("Demo Environment Ready!")
    print("=" * 60)
    print("To test the staff dashboard:")
    print("1. Start server: python -m uvicorn src.api:app --host 0.0.0.0 --port 8000")
    print("2. Open: http://localhost:8000/dashboard")
    print(f"3. Login with Field Worker Token: {fw_token}")
    print(f"   Or Admin Token: {admin_token}")
    print("=" * 60)

    return {
        "admin_token": admin_token,
        "fw_token": fw_token,
        "cand_1": cand_1["candidate_id"],
        "cand_2": cand_2["candidate_id"],
    }


if __name__ == "__main__":
    seed_demo_environment()
