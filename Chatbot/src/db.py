"""
Database module for managing structured vector control and hotspot data in SQLite.
Mosquito RAG Nashik — Phase 2.4 Structured Data Engine
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import pandas as pd
from dotenv import load_dotenv

from src.provenance import SYNTHETIC_DEMO_SURVEILLANCE_DATABASE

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


def init_db(db_path: Optional[Union[str, Path]] = None) -> sqlite3.Connection:
    """
    Ensure directory exists and initialize SQLite DB connection.
    Enforces foreign keys and row factory.
    """
    if db_path:
        _p = Path(db_path)
        target_path = (_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve()
    else:
        target_path = SQLITE_DB_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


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
    Execute parameter-bound SQL query safely and return pandas DataFrame.
    """
    conn = init_db(db_path)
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

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        if db_path:
            _p = Path(db_path)
            self.db_path = (_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve()
        else:
            self.db_path = SQLITE_DB_PATH

    def get_table_schema(self, table_name: str = "hotspots") -> List[Dict[str, str]]:
        """Return table column metadata."""
        sql = f"PRAGMA table_info('{table_name}');"
        df = query_db(sql, db_path=self.db_path)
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
    if risk_level:
        conditions.append("LOWER(risk_level) = LOWER(?)")
        params.append(risk_level.strip())
    if ward_id is not None:
        conditions.append("ward_id = ?")
        params.append(int(ward_id))

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    if latest_only:
        sql = f"""
        WITH Ranked AS (
            SELECT
                id, ward_id, ward_name, zone, locality, risk_level,
                house_index, breteau_index, container_index, pupal_index,
                primary_species, dengue_cases, malaria_cases, chikungunya_cases,
                survey_date, month, year,
                ROW_NUMBER() OVER (PARTITION BY ward_id ORDER BY survey_date DESC) as rn
            FROM hotspots
            {where_clause}
        )
        SELECT
            id, ward_id, ward_name, zone, locality, risk_level,
            house_index, breteau_index, container_index, pupal_index,
            primary_species, dengue_cases, malaria_cases, chikungunya_cases,
            survey_date, month, year
        FROM Ranked
        WHERE rn = 1
        ORDER BY ward_id ASC
        LIMIT ?;
        """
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
        ORDER BY survey_date DESC, ward_id ASC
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
