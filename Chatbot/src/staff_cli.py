"""Offline CLI for individual staff identity provisioning (Phase 7G).

This tool manages the ``staff_users`` table in ``reports.db``.  It is the only
path for creating, revoking, and rotating staff bearer tokens.  Tokens are
never stored — only their SHA-256 hashes are persisted.

Usage (from ``mosquito-rag-nashik/``)::

    python -m src.staff_cli bootstrap --name "Dr. Priya Deshmukh"
    python -m src.staff_cli create --name "Ramesh Patil" --role field_worker \
        --scope-zones "West,Central" --admin-token <token>
    python -m src.staff_cli revoke --staff-id staff_abc123 --admin-token <token>
    python -m src.staff_cli rotate --staff-id staff_abc123 --admin-token <token>
    python -m src.staff_cli list --admin-token <token>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.reports import REPORTS_DB_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_token(token: str) -> str:
    """Return the SHA-256 hex digest of a bearer token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _generate_staff_id() -> str:
    return f"staff_{uuid.uuid4().hex[:12]}"


def _generate_token() -> str:
    return secrets.token_urlsafe(32)


def _get_db_connection() -> sqlite3.Connection:
    """Open a connection to reports.db where staff_users lives."""
    conn = sqlite3.connect(REPORTS_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_staff_table(conn: sqlite3.Connection) -> None:
    """Create staff_users table if it does not exist (idempotent)."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS staff_users (
            staff_id       TEXT PRIMARY KEY,
            name           TEXT NOT NULL,
            role           TEXT NOT NULL CHECK(role IN ('field_worker', 'admin')),
            token_hash     TEXT NOT NULL UNIQUE,
            scope_zones    TEXT,
            is_active      INTEGER NOT NULL DEFAULT 1,
            created_at     TEXT NOT NULL,
            created_by     TEXT NOT NULL,
            revoked_at     TEXT,
            revoked_by     TEXT
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_staff_users_token_hash "
        "ON staff_users(token_hash)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_staff_users_active "
        "ON staff_users(is_active, role)"
    )


def _resolve_admin_from_token(conn: sqlite3.Connection, admin_token: str) -> dict:
    """Resolve an admin staff user from a bearer token. Raises SystemExit on failure."""
    token_hash = _hash_token(admin_token)
    row = conn.execute(
        "SELECT * FROM staff_users WHERE token_hash = ? AND is_active = 1",
        (token_hash,),
    ).fetchone()
    if not row:
        print("Error: Invalid or revoked admin token.", file=sys.stderr)
        sys.exit(1)
    if row["role"] != "admin":
        print("Error: Only admin users can perform this operation.", file=sys.stderr)
        sys.exit(1)
    return dict(row)


def cmd_bootstrap(args: argparse.Namespace) -> None:
    """Create the first admin user from the ADMIN_TOKEN environment variable."""
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")

    seed_token = os.getenv("ADMIN_TOKEN", "").strip() or os.getenv("REPORTS_ADMIN_TOKEN", "").strip()
    if not seed_token:
        print("Error: ADMIN_TOKEN (or REPORTS_ADMIN_TOKEN) environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    REPORTS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _get_db_connection() as conn:
        _ensure_staff_table(conn)

        # Check if any admin already exists
        existing = conn.execute(
            "SELECT staff_id FROM staff_users WHERE role = 'admin' AND is_active = 1"
        ).fetchone()
        if existing:
            print(f"Error: An active admin already exists ({existing['staff_id']}). "
                  f"Use 'create' to add more admins.", file=sys.stderr)
            sys.exit(1)

        staff_id = _generate_staff_id()
        token = _generate_token()
        token_hash = _hash_token(token)
        now = _utc_now()

        conn.execute(
            """
            INSERT INTO staff_users (
                staff_id, name, role, token_hash, scope_zones,
                is_active, created_at, created_by
            ) VALUES (?, ?, 'admin', ?, NULL, 1, ?, 'bootstrap')
            """,
            (staff_id, args.name, token_hash, now),
        )

    print(f"Bootstrap admin created successfully.")
    print(f"  staff_id:  {staff_id}")
    print(f"  name:      {args.name}")
    print(f"  role:      admin")
    print(f"  scope:     unrestricted")
    print(f"  token:     {token}")
    print()
    print("IMPORTANT: Save this token now. It will not be shown again.")
    print("Use this token in the Authorization: Bearer <token> header.")


def cmd_create(args: argparse.Namespace) -> None:
    """Create a new staff user."""
    if args.role not in ("field_worker", "admin"):
        print(f"Error: Invalid role '{args.role}'. Must be 'field_worker' or 'admin'.", file=sys.stderr)
        sys.exit(1)

    scope_zones_json = None
    if args.scope_zones:
        zones = [z.strip() for z in args.scope_zones.split(",") if z.strip()]
        if zones:
            scope_zones_json = json.dumps(sorted(zones))

    with _get_db_connection() as conn:
        _ensure_staff_table(conn)
        admin = _resolve_admin_from_token(conn, args.admin_token)

        staff_id = _generate_staff_id()
        token = _generate_token()
        token_hash = _hash_token(token)
        now = _utc_now()

        conn.execute(
            """
            INSERT INTO staff_users (
                staff_id, name, role, token_hash, scope_zones,
                is_active, created_at, created_by
            ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (staff_id, args.name, args.role, token_hash, scope_zones_json, now, admin["staff_id"]),
        )

    print(f"Staff user created successfully.")
    print(f"  staff_id:  {staff_id}")
    print(f"  name:      {args.name}")
    print(f"  role:      {args.role}")
    print(f"  scope:     {args.scope_zones or 'unrestricted'}")
    print(f"  token:     {token}")
    print()
    print("IMPORTANT: Save this token now. It will not be shown again.")


def cmd_revoke(args: argparse.Namespace) -> None:
    """Revoke a staff user's token (immediate effect)."""
    with _get_db_connection() as conn:
        _ensure_staff_table(conn)
        admin = _resolve_admin_from_token(conn, args.admin_token)

        if args.staff_id == admin["staff_id"]:
            print("Error: Cannot revoke your own token.", file=sys.stderr)
            sys.exit(1)

        target = conn.execute(
            "SELECT * FROM staff_users WHERE staff_id = ?", (args.staff_id,)
        ).fetchone()
        if not target:
            print(f"Error: Staff user '{args.staff_id}' not found.", file=sys.stderr)
            sys.exit(1)
        if not target["is_active"]:
            print(f"Staff user '{args.staff_id}' is already revoked.", file=sys.stderr)
            sys.exit(0)

        now = _utc_now()
        conn.execute(
            "UPDATE staff_users SET is_active = 0, revoked_at = ?, revoked_by = ? WHERE staff_id = ?",
            (now, admin["staff_id"], args.staff_id),
        )

    print(f"Staff user '{args.staff_id}' ({target['name']}) revoked successfully.")
    print(f"  revoked_by: {admin['staff_id']} ({admin['name']})")
    print(f"  revoked_at: {now}")


def cmd_rotate(args: argparse.Namespace) -> None:
    """Rotate a staff user's token (revoke old + issue new)."""
    with _get_db_connection() as conn:
        _ensure_staff_table(conn)
        admin = _resolve_admin_from_token(conn, args.admin_token)

        target = conn.execute(
            "SELECT * FROM staff_users WHERE staff_id = ?", (args.staff_id,)
        ).fetchone()
        if not target:
            print(f"Error: Staff user '{args.staff_id}' not found.", file=sys.stderr)
            sys.exit(1)
        if not target["is_active"]:
            print(f"Error: Staff user '{args.staff_id}' is revoked. Use 'create' to re-provision.", file=sys.stderr)
            sys.exit(1)

        new_token = _generate_token()
        new_hash = _hash_token(new_token)
        now = _utc_now()

        conn.execute(
            "UPDATE staff_users SET token_hash = ?, revoked_at = NULL, revoked_by = NULL WHERE staff_id = ?",
            (new_hash, args.staff_id),
        )

    print(f"Token rotated for '{args.staff_id}' ({target['name']}).")
    print(f"  new token: {new_token}")
    print()
    print("IMPORTANT: Save this token now. The old token is immediately invalid.")


def cmd_list(args: argparse.Namespace) -> None:
    """List all staff users (active and revoked)."""
    with _get_db_connection() as conn:
        _ensure_staff_table(conn)
        _resolve_admin_from_token(conn, args.admin_token)

        rows = conn.execute(
            "SELECT staff_id, name, role, scope_zones, is_active, created_at, "
            "created_by, revoked_at, revoked_by FROM staff_users ORDER BY created_at"
        ).fetchall()

    if not rows:
        print("No staff users found.")
        return

    print(f"{'staff_id':<22} {'name':<25} {'role':<14} {'scope':<20} {'status':<10}")
    print("-" * 91)
    for row in rows:
        scope = row["scope_zones"] or "unrestricted"
        status = "active" if row["is_active"] else "revoked"
        print(f"{row['staff_id']:<22} {row['name']:<25} {row['role']:<14} {scope:<20} {status:<10}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="staff_cli",
        description="Manage individual staff identities for Mosquito RAG Nashik.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # bootstrap
    bp = subparsers.add_parser("bootstrap", help="Create the first admin from ADMIN_TOKEN env var.")
    bp.add_argument("--name", required=True, help="Display name for the admin.")
    bp.set_defaults(func=cmd_bootstrap)

    # create
    cp = subparsers.add_parser("create", help="Create a new staff user.")
    cp.add_argument("--name", required=True, help="Display name.")
    cp.add_argument("--role", required=True, choices=["field_worker", "admin"], help="Staff role.")
    cp.add_argument("--scope-zones", default=None, help="Comma-separated zone names (e.g. 'West,Central'). Omit for unrestricted.")
    cp.add_argument("--admin-token", required=True, help="Admin bearer token for authorization.")
    cp.set_defaults(func=cmd_create)

    # revoke
    rp = subparsers.add_parser("revoke", help="Revoke a staff user's token.")
    rp.add_argument("--staff-id", required=True, help="Staff ID to revoke.")
    rp.add_argument("--admin-token", required=True, help="Admin bearer token.")
    rp.set_defaults(func=cmd_revoke)

    # rotate
    tp = subparsers.add_parser("rotate", help="Rotate a staff user's token.")
    tp.add_argument("--staff-id", required=True, help="Staff ID to rotate.")
    tp.add_argument("--admin-token", required=True, help="Admin bearer token.")
    tp.set_defaults(func=cmd_rotate)

    # list
    lp = subparsers.add_parser("list", help="List all staff users.")
    lp.add_argument("--admin-token", required=True, help="Admin bearer token.")
    lp.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
