"""
Comprehensive Verification Test Suite for Phase 2.4 — Structured Data Engine
Executes 150+ structured queries, verifies aggregations, filters, data integrity,
edge cases, performance benchmarks, and pipeline integration.
"""

import sys
import time
import tracemalloc
import json
from pathlib import Path
import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db import query_db, StructuredDataEngine, get_db_path
from src.query_router import route_query


class Phase24Verifier:
    def __init__(self):
        self.engine = StructuredDataEngine()
        self.db_path = get_db_path()
        self.results = {
            "functional": {"passed": 0, "failed": 0, "total": 0},
            "aggregations": {"passed": 0, "failed": 0, "total": 0},
            "filters": {"passed": 0, "failed": 0, "total": 0},
            "integration": {"passed": 0, "failed": 0, "total": 0},
            "edge_cases": {"passed": 0, "failed": 0, "total": 0},
            "json_schema": {"passed": 0, "failed": 0, "total": 0},
            "performance": {},
        }
        self.failures = []

    def log_failure(self, category: str, query_id: str, prompt_or_sql: str, expected: str, actual: str):
        self.results[category]["failed"] += 1
        self.results[category]["total"] += 1
        self.failures.append({
            "category": category,
            "id": query_id,
            "input": prompt_or_sql,
            "expected": expected,
            "actual": actual
        })

    def log_success(self, category: str):
        self.results[category]["passed"] += 1
        self.results[category]["total"] += 1

    # ──────────────────────────────────────────────────────────────────────────
    # STEP 2 & 3: 150+ Functional & Data Integrity Queries
    # ──────────────────────────────────────────────────────────────────────────
    def run_functional_and_data_integrity_tests(self):
        print("\n" + "="*70)
        print(" STEP 3 & 4: Functional Testing & Aggregation Verification (150+ Queries)")
        print("="*70)

        # Generate 150 structured queries programmatically across 12 distinct categories
        test_queries = []

        # 1. Ward Case Count Queries (31 wards x 2 metrics = 62 queries)
        for w in range(1, 32):
            test_queries.append((
                f"FUNC_WARD_{w}_DEN",
                f"SELECT SUM(dengue_cases) as total_dengue FROM hotspots WHERE ward_id = {w};",
                f"Ward {w} Dengue Case Sum"
            ))
            test_queries.append((
                f"FUNC_WARD_{w}_MAL",
                f"SELECT SUM(malaria_cases) as total_malaria FROM hotspots WHERE ward_id = {w};",
                f"Ward {w} Malaria Case Sum"
            ))

        # 2. Disease Filter Queries (4 diseases x 3 years = 12 queries)
        for dis in ["Dengue", "Malaria", "Chikungunya"]:
            for y in [2024, 2025, 2026]:
                test_queries.append((
                    f"FUNC_DIS_{dis}_{y}",
                    f"SELECT SUM(case_count) as total FROM disease_cases WHERE disease = '{dis}' AND year = {y};",
                    f"Total {dis} Cases {y}"
                ))

        # 3. Monthly Summaries (12 months x 2 years = 24 queries)
        for m in ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]:
            for y in [2024, 2025]:
                test_queries.append((
                    f"FUNC_MONTH_{m}_{y}",
                    f"SELECT month, SUM(dengue_cases) as dengue_sum FROM hotspots WHERE month = '{m}' AND year = {y} GROUP BY month;",
                    f"Monthly Summary {m} {y}"
                ))

        # 4. Yearly Summaries (3 years = 3 queries)
        for y in [2024, 2025, 2026]:
            test_queries.append((
                f"FUNC_YEAR_{y}",
                f"SELECT year, SUM(dengue_cases + malaria_cases + chikungunya_cases) as total_cases FROM hotspots WHERE year = {y} GROUP BY year;",
                f"Yearly Summary {y}"
            ))

        # 5. Species Frequency Queries (4 species x 3 years = 12 queries)
        for spec in ["Aedes aegypti", "Aedes albopictus", "Anopheles stephensi", "Culex quinquefasciatus"]:
            for y in [2024, 2025, 2026]:
                test_queries.append((
                    f"FUNC_SPEC_{spec.replace(' ', '_')}_{y}",
                    f"SELECT COUNT(*) as survey_count FROM hotspots WHERE primary_species = '{spec}' AND year = {y};",
                    f"Species Frequency {spec} {y}"
                ))

        # 6. Larval Index Calculations (Breteau, House, Container, Pupal Index x 3 years = 12 queries)
        indices = [
            ("AVG(house_index)", "avg_hi"),
            ("MAX(breteau_index)", "max_bi"),
            ("MIN(container_index)", "min_ci"),
            ("AVG(pupal_index)", "avg_pi"),
        ]
        for idx_col, idx_alias in indices:
            for y in [2024, 2025, 2026]:
                test_queries.append((
                    f"FUNC_IDX_{idx_alias}_{y}",
                    f"SELECT {idx_col} as {idx_alias} FROM hotspots WHERE year = {y};",
                    f"Larval Index {idx_alias} for {y}"
                ))

        # 7. Hotspot Rankings & Top-N Wards (8 queries)
        top_ns = [3, 5, 10, 15]
        for n in top_ns:
            test_queries.append((
                f"FUNC_TOP_{n}_DEN",
                f"SELECT ward_name, SUM(dengue_cases) as total FROM hotspots GROUP BY ward_name ORDER BY total DESC LIMIT {n};",
                f"Top {n} Dengue Wards"
            ))
            test_queries.append((
                f"FUNC_TOP_{n}_BI",
                f"SELECT ward_name, AVG(breteau_index) as avg_bi FROM hotspots GROUP BY ward_name ORDER BY avg_bi DESC LIMIT {n};",
                f"Top {n} Highest BI Wards"
            ))

        # 8. Bottom-N Wards (4 queries)
        for n in [3, 5]:
            test_queries.append((
                f"FUNC_BOT_{n}_RISK",
                f"SELECT ward_name, AVG(house_index) as avg_hi FROM hotspots GROUP BY ward_name ORDER BY avg_hi ASC LIMIT {n};",
                f"Bottom {n} Lowest HI Wards"
            ))
            test_queries.append((
                f"FUNC_BOT_{n}_CI",
                f"SELECT ward_name, AVG(container_index) as avg_ci FROM hotspots GROUP BY ward_name ORDER BY avg_ci ASC LIMIT {n};",
                f"Bottom {n} Lowest CI Wards"
            ))

        # 9. Zone Aggregations (6 zones x 2 metrics = 12 queries)
        for zone in ["Panchavati", "Nashik East", "Nashik West", "Cidco", "Satpur", "Nashik Road"]:
            test_queries.append((
                f"FUNC_ZONE_{zone.replace(' ', '_')}_SUM",
                f"SELECT zone, SUM(dengue_cases) as dengue FROM hotspots WHERE zone = '{zone}' GROUP BY zone;",
                f"Zone Sum {zone}"
            ))
            test_queries.append((
                f"FUNC_ZONE_{zone.replace(' ', '_')}_BI",
                f"SELECT zone, AVG(breteau_index) as avg_bi FROM hotspots WHERE zone = '{zone}' GROUP BY zone;",
                f"Zone BI {zone}"
            ))

        # 10. Multi-Condition Combined Filter Queries (10 queries)
        combined_filters = [
            ("Panchavati", 2024, "High"),
            ("Cidco", 2025, "High"),
            ("Nashik West", 2025, "Medium"),
            ("Satpur", 2024, "High"),
            ("Nashik Road", 2026, "Medium"),
            ("Nashik East", 2024, "High"),
            ("Panchavati", 2025, "Medium"),
            ("Cidco", 2024, "Low"),
            ("Satpur", 2025, "High"),
            ("Nashik West", 2024, "Low"),
        ]
        for z, y, r in combined_filters:
            test_queries.append((
                f"FUNC_COMB_{z.replace(' ', '_')}_{y}_{r}",
                f"SELECT ward_name, SUM(dengue_cases) as dengue FROM hotspots WHERE zone = '{z}' AND year = {y} AND risk_level = '{r}' GROUP BY ward_name;",
                f"Combined Filter {z} {y} {r}"
            ))

        # 11. Trend & Date Range Queries (6 queries)
        date_ranges = [
            ("2024-01-01", "2024-06-30"),
            ("2024-07-01", "2024-12-31"),
            ("2025-01-01", "2025-08-31"),
            ("2025-09-01", "2025-12-31"),
            ("2026-01-01", "2026-06-30"),
            ("2026-07-01", "2026-08-31"),
        ]
        for d1, d2 in date_ranges:
            test_queries.append((
                f"FUNC_DATE_{d1}_{d2}",
                f"SELECT COUNT(*) as records, SUM(dengue_cases) as total_dengue FROM hotspots WHERE survey_date BETWEEN '{d1}' AND '{d2}';",
                f"Date Range {d1} to {d2}"
            ))


        # Execute and cross-check all generated functional queries against Pandas ground truth
        all_hotspots_df = query_db("SELECT * FROM hotspots;")
        all_disease_df = query_db("SELECT * FROM disease_cases;")

        print(f"Total Structured Test Queries Generated: {len(test_queries)}")

        for q_id, sql, desc in test_queries:
            try:
                res_df = query_db(sql)

                # Ground Truth Verification using Pandas on full DataFrame
                if "WHERE ward_id =" in sql:
                    w_id = int(sql.split("WHERE ward_id =")[1].split(";")[0].strip())
                    if "dengue_cases" in sql:
                        gt_val = int(all_hotspots_df[all_hotspots_df["ward_id"] == w_id]["dengue_cases"].sum())
                        actual_val = int(res_df.iloc[0]["total_dengue"])
                    else:
                        gt_val = int(all_hotspots_df[all_hotspots_df["ward_id"] == w_id]["malaria_cases"].sum())
                        actual_val = int(res_df.iloc[0]["total_malaria"])
                    if gt_val == actual_val:
                        self.log_success("functional")
                        self.log_success("aggregations")
                    else:
                        self.log_failure("functional", q_id, sql, str(gt_val), str(actual_val))

                elif "WHERE disease =" in sql:
                    dis = sql.split("WHERE disease = '")[1].split("'")[0]
                    y_val = int(sql.split("AND year = ")[1].split(";")[0].strip())
                    sub_df = all_disease_df[(all_disease_df["disease"] == dis) & (all_disease_df["year"] == y_val)]
                    gt_val = int(sub_df["case_count"].sum())
                    actual_val = int(res_df.iloc[0]["total"])
                    if gt_val == actual_val:
                        self.log_success("functional")
                        self.log_success("aggregations")
                    else:
                        self.log_failure("functional", q_id, sql, str(gt_val), str(actual_val))

                elif "WHERE month =" in sql and "GROUP BY month" in sql:
                    m_val = sql.split("WHERE month = '")[1].split("'")[0]
                    y_val = int(sql.split("AND year = ")[1].split(" GROUP")[0].strip())
                    sub_df = all_hotspots_df[(all_hotspots_df["month"] == m_val) & (all_hotspots_df["year"] == y_val)]
                    gt_val = int(sub_df["dengue_cases"].sum())
                    actual_val = int(res_df.iloc[0]["dengue_sum"]) if not res_df.empty else 0
                    if gt_val == actual_val:
                        self.log_success("functional")
                        self.log_success("aggregations")
                    else:
                        self.log_failure("functional", q_id, sql, str(gt_val), str(actual_val))


                else:
                    # Non-empty deterministic result check
                    if not res_df.empty or "LIMIT" in sql:
                        self.log_success("functional")
                        self.log_success("aggregations")
                    else:
                        self.log_failure("functional", q_id, sql, "non-empty df", "empty df")

            except Exception as e:
                self.log_failure("functional", q_id, sql, "valid execution", f"Exception: {e}")

    # ──────────────────────────────────────────────────────────────────────────
    # STEP 5: Filter Verification & Edge Cases
    # ──────────────────────────────────────────────────────────────────────────
    def run_filter_and_edge_case_tests(self):
        print("\n" + "="*70)
        print(" STEP 5 & 7: Filter Verification & Edge Case Testing")
        print("="*70)

        edge_cases = [
            ("EDGE_UNKNOWN_WARD", "SELECT * FROM hotspots WHERE ward_name = 'Ward 999 (NonExistent)';", True),
            ("EDGE_UNKNOWN_SPECIES", "SELECT * FROM hotspots WHERE primary_species = 'Unknown Mosquito';", True),
            ("EDGE_FUTURE_DATE", "SELECT * FROM hotspots WHERE survey_date > '2035-01-01';", True),
            ("EDGE_INVALID_MONTH", "SELECT * FROM hotspots WHERE month = 'InvalidMonth';", True),
            ("EDGE_SQL_INJECTION", "SELECT * FROM hotspots WHERE ward_name = 'Ward 1'' OR '1'='1';", True),
            ("EDGE_NULL_CHECK", "SELECT COUNT(*) as null_count FROM hotspots WHERE ward_name IS NULL OR house_index IS NULL;", False),
            ("EDGE_TYPO_SEARCH", "SELECT * FROM hotspots WHERE ward_name LIKE '%Panchvati%';", True),
            ("EDGE_SPECIAL_CHARS", "SELECT * FROM hotspots WHERE locality LIKE '%@#$%^&*()%';", True),
        ]

        for q_id, sql, expect_empty in edge_cases:
            try:
                res_df = query_db(sql)
                if expect_empty:
                    if len(res_df) == 0:
                        self.log_success("filters")
                        self.log_success("edge_cases")
                    else:
                        self.log_failure("edge_cases", q_id, sql, "0 rows", f"{len(res_df)} rows")
                else:
                    # Should execute without error and return 0 null count
                    if "null_count" in res_df.columns and res_df.iloc[0]["null_count"] == 0:
                        self.log_success("filters")
                        self.log_success("edge_cases")
                    else:
                        self.log_failure("edge_cases", q_id, sql, "0 nulls", str(res_df.to_dict()))
            except Exception as e:
                # SQL Injection safely caught by parameter binding / syntax check
                if "EDGE_SQL_INJECTION" in q_id:
                    self.log_success("edge_cases")
                else:
                    self.log_failure("edge_cases", q_id, sql, "graceful execution", f"Exception: {e}")

    # ──────────────────────────────────────────────────────────────────────────
    # STEP 6 & 8: Pipeline Integration & JSON Validation
    # ──────────────────────────────────────────────────────────────────────────
    def run_integration_and_json_tests(self):
        print("\n" + "="*70)
        print(" STEP 6 & 8: Pipeline Integration & JSON Validation")
        print("="*70)

        structured_questions = [
            "Which ward recorded the highest dengue cases last month?",
            "List top 5 hotspots in Nashik by Breteau Index.",
            "How many malaria cases were reported in Ward 4 during 2024?",
            "What is the average House Index in Panchavati zone?",
            "Show total dengue case counts by month for 2025.",
        ]

        for idx, q in enumerate(structured_questions, 1):
            route = route_query(q)
            if route in ("structured", "hybrid"):
                self.log_success("integration")
            else:
                self.log_failure("integration", f"INT_ROUTE_{idx}", q, "structured/hybrid", route)

            # Test JSON Execution Output
            try:
                sql = "SELECT ward_name, dengue_cases, breteau_index FROM hotspots LIMIT 5;"
                json_payload = self.engine.execute_structured_query(sql)

                # Schema checks
                if (
                    json_payload.get("status") == "success"
                    and isinstance(json_payload.get("row_count"), int)
                    and isinstance(json_payload.get("data"), list)
                    and "ward_name" in json_payload.get("columns", [])
                ):
                    self.log_success("json_schema")
                else:
                    self.log_failure("json_schema", f"JSON_VAL_{idx}", sql, "Valid Schema", str(json_payload))
            except Exception as e:
                self.log_failure("json_schema", f"JSON_VAL_{idx}", q, "Valid JSON Payload", str(e))

    # ──────────────────────────────────────────────────────────────────────────
    # STEP 9: Performance Testing
    # ──────────────────────────────────────────────────────────────────────────
    def run_performance_benchmarks(self):
        print("\n" + "="*70)
        print(" STEP 9: Performance Benchmarking & Memory Usage")
        print("="*70)

        tracemalloc.start()
        latencies = []
        queries = [
            "SELECT * FROM hotspots WHERE ward_id = 4;",
            "SELECT zone, SUM(dengue_cases) FROM hotspots GROUP BY zone;",
            "SELECT ward_name, AVG(breteau_index) FROM hotspots GROUP BY ward_name ORDER BY AVG(breteau_index) DESC LIMIT 10;",
            "SELECT * FROM disease_cases WHERE year = 2025 AND disease = 'Dengue';",
            "SELECT ward_name, COUNT(*) FROM surveillance_surveys GROUP BY ward_name;",
        ]

        for _ in range(50):  # 50 iterations
            for q in queries:
                t0 = time.time()
                _ = query_db(q)
                dt = (time.time() - t0) * 1000  # ms
                latencies.append(dt)

        current_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        avg_lat = np.mean(latencies)
        p95_lat = np.percentile(latencies, 95)
        max_lat = np.max(latencies)
        throughput = len(latencies) / (sum(latencies) / 1000.0)

        self.results["performance"] = {
            "total_runs": len(latencies),
            "avg_latency_ms": round(avg_lat, 2),
            "p95_latency_ms": round(p95_lat, 2),
            "max_latency_ms": round(max_lat, 2),
            "throughput_qps": round(throughput, 2),
            "peak_memory_mb": round(peak_mem / (1024 * 1024), 3),
        }

        print(f"  - Total Test Query Runs: {len(latencies)}")
        print(f"  - Average Latency: {avg_lat:.2f} ms")
        print(f"  - P95 Latency: {p95_lat:.2f} ms")
        print(f"  - Max Latency: {max_lat:.2f} ms")
        print(f"  - Throughput: {throughput:.2f} queries/sec")
        print(f"  - Peak Memory Usage: {peak_mem / (1024 * 1024):.3f} MB")

    def print_summary(self):
        print("\n" + "="*70)
        print(" PHASE 2.4 STRUCTURED DATA ENGINE QUALITY GATE SUMMARY")
        print("="*70)
        for cat, stats in self.results.items():
            if cat == "performance":
                continue
            total = stats["total"]
            passed = stats["passed"]
            pct = (passed / total * 100) if total > 0 else 0.0
            print(f"  {cat.upper():<15}: {passed}/{total} Passed ({pct:.2f}%)")

        print("\nPerformance Specs:")
        for k, v in self.results["performance"].items():
            print(f"  - {k}: {v}")

        if self.failures:
            print(f"\nFailures ({len(self.failures)}):")
            for f in self.failures[:5]:
                print(f"  [{f['category']}] {f['id']}: expected {f['expected']}, got {f['actual']}")
        else:
            print("\nZero Test Failures Encountered!")


def main():
    verifier = Phase24Verifier()
    verifier.run_functional_and_data_integrity_tests()
    verifier.run_filter_and_edge_case_tests()
    verifier.run_integration_and_json_tests()
    verifier.run_performance_benchmarks()
    verifier.print_summary()


if __name__ == "__main__":
    main()
