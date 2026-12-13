"""
Database module for managing structured vector control and hotspot data in SQLite.
Mosquito RAG Nashik — Phase 2.4 Structured Data Engine
"""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from time import monotonic
from typing import Any, Dict, List, Optional, Tuple, Union
import pandas as pd
from dotenv import load_dotenv

from src.provenance import (
    SYNTHETIC_DEMO_SURVEILLANCE_DATABASE,
    SourceType,
    VerificationStatus,
    structured_query_provenance,
)

# Load environment variables
load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "structured" / "hotspots.db"

_env_db_path = os.getenv("SQLITE_DB_PATH")
if _env_db_path:
    _p = Path(_env_db_path)
    SQLITE_DB_PATH = (_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve()
else:
    SQLITE_DB_PATH = DEFAULT_DB_PATH.resolve()


def get_db_path() -> Path:
    """Return absolute path to SQLite database."""
    return SQLITE_DB_PATH


def _resolve_db_path(db_path: Optional[Union[str, Path]] = None) -> Path:
    """Resolve an optional db path the same way for read-write and read-only connections."""
    if db_path:
        _p = Path(db_path)
        return (_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve()
    return SQLITE_DB_PATH


def init_db(db_path: Optional[Union[str, Path]] = None) -> sqlite3.Connection:
    """
    Ensure directory exists and initialize a READ-WRITE SQLite DB connection.
    Enforces foreign keys. Used only by seeding/import (``seed_db``,
    ``import_hotspot_csv``, ``execute_non_query``); structured reads use
    :func:`query_db`, which opens the database read-only.
    """
    target_path = _resolve_db_path(db_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


class UnsafeSQLError(ValueError):
    """Raised when SQL handed to the read-only query path is not a single read-only SELECT."""


# Statement keywords that can change data, schema, attached databases, or
# transaction state. Matched as whole words AFTER string literals and comments
# are stripped, so a value such as 'DROP TABLE' inside a quoted literal is
# harmless data, while `WITH x AS (SELECT 1) DELETE FROM hotspots` is caught.
# ``END`` is deliberately absent: it also closes a read-only ``CASE ... END``.
# ``pragma_table_info(...)`` is not matched because ``PRAGMA`` must be a whole word.
_MUTATING_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|VACUUM|PRAGMA|"
    r"REINDEX|ANALYZE|BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE|UPSERT|LOAD_EXTENSION)\b"
    r"|\bREPLACE\s+INTO\b",
    re.IGNORECASE,
)
_UNSAFE_SQL_MESSAGE = "Only a single read-only SELECT statement is permitted."


def _sql_skeleton(sql: str) -> str:
    """Return *sql* with string/identifier literals and comments blanked out.

    A small deterministic scanner, not a SQL parser: it only needs to find
    statement separators and keywords outside of quoted text. Unterminated
    literals or block comments are rejected rather than guessed at.
    """
    out: List[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch in ("'", '"', "`", "["):
            close = "]" if ch == "[" else ch
            j = i + 1
            while True:
                if j >= n:
                    raise UnsafeSQLError(_UNSAFE_SQL_MESSAGE)
                if sql[j] == close:
                    # A doubled quote is an escaped quote inside the literal.
                    if close != "]" and j + 1 < n and sql[j + 1] == close:
                        j += 2
                        continue
                    break
                j += 1
            out.append(" '' ")
            i = j + 1
        elif sql.startswith("--", i):
            newline = sql.find("\n", i)
            i = n if newline == -1 else newline
            out.append(" ")
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            if end == -1:
                raise UnsafeSQLError(_UNSAFE_SQL_MESSAGE)
            i = end + 2
            out.append(" ")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _validate_read_only_select(sql: Any) -> None:
    """Reject anything other than exactly one read-only SELECT (optionally a WITH ... SELECT).

    Defense in depth only: ``map_sql_intent`` / ``validate_sql_intent`` remain the
    primary control over what structured SQL is generated, and the read-only
    connection is the final guarantee. A single trailing semicolon is allowed
    because existing callers use it; anything after it is rejected.
    """
    if not isinstance(sql, str):
        raise UnsafeSQLError(_UNSAFE_SQL_MESSAGE)
    skeleton = _sql_skeleton(sql).strip()
    if skeleton.endswith(";"):
        skeleton = skeleton[:-1].rstrip()
    if not skeleton or ";" in skeleton:
        raise UnsafeSQLError(_UNSAFE_SQL_MESSAGE)
    first_word = re.match(r"[A-Za-z_]+", skeleton)
    if not first_word or first_word.group(0).upper() not in ("SELECT", "WITH"):
        raise UnsafeSQLError(_UNSAFE_SQL_MESSAGE)
    if _MUTATING_SQL.search(skeleton):
        raise UnsafeSQLError(_UNSAFE_SQL_MESSAGE)


def _connect_read_only(
    db_path: Optional[Union[str, Path]] = None, *, timeout: float = 30.0
) -> sqlite3.Connection:
    """Open the structured database with SQLite's own read-only mode.

    ``mode=ro`` makes SQLite itself refuse writes and refuse to create a missing
    file, independent of any string inspection. ``Path.as_uri()`` produces a
    correctly escaped absolute ``file:`` URI on both Windows and POSIX.
    """
    target_path = _resolve_db_path(db_path)
    return sqlite3.connect(f"{target_path.as_uri()}?mode=ro", uri=True, timeout=timeout)


def structured_data_ready(db_path: Optional[Union[str, Path]] = None) -> bool:
    """Check that the serving hotspot table exposes the required columns and a row."""
    try:
        target_path = _resolve_db_path(db_path)
        if not target_path.is_file():
            return False
        conn = _connect_read_only(target_path, timeout=0.25)
        try:
            deadline = monotonic() + 0.25
            conn.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            row = conn.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'hotspots' COLLATE NOCASE
                ) AND EXISTS (
                    SELECT id, ward_id, ward_name, zone, locality, risk_level,
                           house_index, breteau_index, container_index, pupal_index,
                           primary_species, dengue_cases, malaria_cases, chikungunya_cases,
                           survey_date, month, year
                    FROM hotspots LIMIT 1
                )
                """
            ).fetchone()
            return row == (1,)
        finally:
            conn.close()
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        return False


def import_hotspot_csv(
    csv_path: Union[str, Path],
    table_name: str = "hotspots",
    db_path: Optional[Union[str, Path]] = None,
    if_exists: str = "replace",
) -> int:
    """
    Ingest structured CSV into SQLite table cleanly.
    Returns row count imported.
    """
    csv_file = Path(csv_path).resolve()
    if not csv_file.exists():
        raise FileNotFoundError(f"Source CSV file not found: {csv_file}")

    df = pd.read_csv(csv_file)
    conn = init_db(db_path)
    try:
        df.to_sql(table_name, conn, if_exists=if_exists, index=False)
        row_count = len(df)
        print(f"Imported {row_count} rows from {csv_file.name} into table '{table_name}'.")
        return row_count
    finally:
        conn.close()


def query_db(
    query: str,
    params: Union[Tuple[Any, ...], Dict[str, Any]] = (),
    db_path: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """
    Execute a parameter-bound, read-only SELECT and return a pandas DataFrame.

    Defense in depth (Task 10A): the SQL must be exactly one read-only SELECT
    (``UnsafeSQLError`` otherwise, raised before any connection is opened), and
    the database is opened with SQLite ``mode=ro``. Parameters stay bound by the
    driver; nothing is interpolated here.
    """
    _validate_read_only_select(query)
    conn = _connect_read_only(db_path)
    try:
        df = pd.read_sql_query(query, conn, params=params)
        return df
    except sqlite3.Error as e:
        print(f"Database Query Error: {e}")
        raise
    except Exception as e:
        print(f"SQL Execution Error: {e}")
        raise
    finally:
        conn.close()


def execute_non_query(
    sql: str,
    params: Union[Tuple[Any, ...], Dict[str, Any]] = (),
    db_path: Optional[Union[str, Path]] = None,
) -> int:
    """
    Execute INSERT / UPDATE / DELETE / CREATE statements safely.
    Returns rows affected.
    """
    conn = init_db(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        return cursor.rowcount
    except sqlite3.Error as e:
        conn.rollback()
        print(f"Database Non-Query Error: {e}")
        raise
    except Exception as e:
        conn.rollback()
        print(f"SQL Non-Query Error: {e}")
        raise
    finally:
        conn.close()


class StructuredDataEngine:
    """
    Structured Data Engine for Nashik Vector Control Data.
    Translates structured intent requests into parameter-bound SQL queries
    and formats raw query outputs into deterministic JSON structures.
    """

    def __init__(
        self,
        db_path: Optional[Union[str, Path]] = None,
        *,
        source_type: SourceType = SourceType.SYNTHETIC_DEMO,
        verification_status: VerificationStatus = VerificationStatus.SYNTHETIC,
        origin: Optional[str] = None,
    ):
        if db_path:
            _p = Path(db_path)
            self.db_path = (_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve()
        else:
            self.db_path = SQLITE_DB_PATH
        self.provenance = structured_query_provenance(
            source_type=source_type,
            verification_status=verification_status,
            origin=origin,
        )

    def get_table_schema(self, table_name: str = "hotspots") -> List[Dict[str, str]]:
        """Return table column metadata."""
        # Table-valued pragma: a read-only SELECT with the table name bound as a
        # parameter, instead of interpolating it into a PRAGMA statement.
        sql = "SELECT cid, name, type, \"notnull\", dflt_value, pk FROM pragma_table_info(?)"
        df = query_db(sql, params=(table_name,), db_path=self.db_path)
        if df.empty:
            return []
        return df[["cid", "name", "type", "notnull", "dflt_value", "pk"]].to_dict(orient="records")

    def execute_structured_query(
        self,
        sql: str,
        params: Union[Tuple[Any, ...], Dict[str, Any]] = (),
    ) -> Dict[str, Any]:
        """
        Executes SQL query and returns deterministic JSON payload with metadata.
        """
        df = query_db(sql, params=params, db_path=self.db_path)
        records = df.to_dict(orient="records")
        return {
            "status": "success",
            "row_count": len(records),
            "columns": list(df.columns),
            "data": records,
            "provenance": dict(self.provenance),
        }


def get_official_hotspots_data(
    zone: Optional[str] = None,
    risk_level: Optional[str] = None,
    ward_id: Optional[int] = None,
    latest_only: bool = True,
    limit: int = 100,
    db_path: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """
    Retrieve vector surveillance hotspot records from hotspots.db.

    Provenance:
        - hotspots.db is SYNTHETIC/DEMO data generated by src/seed_db.py with
          random.seed(42). It is NOT authoritative NMC surveillance data. The returned
          "source" field is "synthetic_demo_surveillance_database" and must never be
          relabelled as official unless the underlying database is actually replaced
          with acquired NMC data.

    Strict Data Boundary:
        - Reads exclusively from the structured records in hotspots.db.
        - Never accesses reports.db or unverified citizen inputs.
        - Returns validated, read-only surveillance metrics.
    """
    conditions = []
    params: List[Any] = []

    if zone:
        conditions.append("zone = ?")
        params.append(zone.strip())
    risk_clause = ""
    risk_params: List[Any] = []
    if risk_level:
        risk_clause = "LOWER(risk_level) = LOWER(?)"
        risk_params.append(risk_level.strip())
    if ward_id is not None:
        conditions.append("ward_id = ?")
        params.append(int(ward_id))

    if risk_clause and not latest_only:
        conditions.append(risk_clause)
        params.extend(risk_params)
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    if latest_only:
        sql = f"""
        WITH Ranked AS (
            SELECT
                id, ward_id, ward_name, zone, locality, risk_level,
                house_index, breteau_index, container_index, pupal_index,
                primary_species, dengue_cases, malaria_cases, chikungunya_cases,
                survey_date, month, year,
                ROW_NUMBER() OVER (PARTITION BY ward_id ORDER BY survey_date DESC, id DESC) as rn
            FROM hotspots
            {where_clause}
        )
        SELECT
            id, ward_id, ward_name, zone, locality, risk_level,
            house_index, breteau_index, container_index, pupal_index,
            primary_species, dengue_cases, malaria_cases, chikungunya_cases,
            survey_date, month, year
        FROM Ranked
        WHERE rn = 1{' AND ' + risk_clause if risk_clause else ''}
        ORDER BY ward_id ASC
        LIMIT ?;
        """
        # Risk is a property of the latest survey, so it filters after ROW_NUMBER().
        params.extend(risk_params)
        params.append(limit)
    else:
        sql = f"""
        SELECT
            id, ward_id, ward_name, zone, locality, risk_level,
            house_index, breteau_index, container_index, pupal_index,
            primary_species, dengue_cases, malaria_cases, chikungunya_cases,
            survey_date, month, year
        FROM hotspots
        {where_clause}
        ORDER BY survey_date DESC, ward_id ASC, id DESC
        LIMIT ?;
        """
        params.append(limit)

    df = query_db(sql, params=tuple(params), db_path=db_path)

    records = []
    distinct_wards = set()
    for _, row in df.iterrows():
        distinct_wards.add(int(row["ward_id"]))
        lat = row.get("latitude") if "latitude" in row else None
        lon = row.get("longitude") if "longitude" in row else None
        has_coords = False
        if lat is not None and lon is not None and not pd.isna(lat) and not pd.isna(lon):
            try:
                lat_f = float(lat)
                lon_f = float(lon)
                if -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0:
                    lat = round(lat_f, 4)
                    lon = round(lon_f, 4)
                    has_coords = True
                else:
                    lat, lon = None, None
            except (ValueError, TypeError):
                lat, lon = None, None
        else:
            lat, lon = None, None

        records.append({
            "id": int(row["id"]),
            "ward_id": int(row["ward_id"]),
            "ward_name": str(row["ward_name"]),
            "zone": str(row["zone"]),
            "locality": str(row["locality"]),
            "risk_level": str(row["risk_level"]),
            "house_index": round(float(row["house_index"]), 2),
            "breteau_index": round(float(row["breteau_index"]), 2),
            "container_index": round(float(row["container_index"]), 2),
            "pupal_index": round(float(row["pupal_index"]), 2),
            "primary_species": str(row["primary_species"]),
            "dengue_cases": int(row["dengue_cases"]),
            "malaria_cases": int(row["malaria_cases"]),
            "chikungunya_cases": int(row["chikungunya_cases"]),
            "survey_date": str(row["survey_date"]),
            "month": str(row["month"]),
            "year": int(row["year"]),
            "latitude": lat,
            "longitude": lon,
            "has_coordinates": has_coords,
        })

    return {
        "status": "success",
        "source": SYNTHETIC_DEMO_SURVEILLANCE_DATABASE,
        "count": len(records),
        "total_wards": len(distinct_wards),
        "data": records,
        "has_geographic_coordinates": any(r["has_coordinates"] for r in records),
    }
