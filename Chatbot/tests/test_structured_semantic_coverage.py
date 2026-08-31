"""End-to-end semantic regressions for the deterministic structured SQL path.

Each data assertion follows the production-shaped path:
normalization -> routing -> intent mapping -> semantic validation -> SQLite.
Reference SQL is deliberately separate from the generated statement so this
suite checks results and scope instead of SQL keyword presence.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db import StructuredDataEngine, query_db
from src.multilingual import detect_language, translate_query_to_english
from src.main import (
    LARVAL_INDEX_COLUMNS,
    MAX_LISTED_RECORDS,
    StructuredIntentError,
    _ensure_structured_facts,
    _format_structured_answer,
    _prepare_structured_data_context,
    extract_structured_intent,
    map_sql_intent,
    validate_sql_intent,
)
from src.response_schema import (
    PROVENANCE_SYNTHETIC_DEMO,
    ResponseMetadata,
    UnifiedResponse,
)
from src.query_normalizer import normalize_query
from src.query_router import route_query


def run_structured_question(question: str) -> tuple[str, tuple, pd.DataFrame]:
    """Exercise the same NL-to-SQL safety boundary used by the pipeline."""
    normalized = normalize_query(question)
    assert route_query(normalized) == "structured"

    sql, params = map_sql_intent(normalized)
    is_valid, validation_error = validate_sql_intent(normalized, sql, params)
    assert is_valid, validation_error

    payload = StructuredDataEngine().execute_structured_query(sql, params)
    assert payload["status"] == "success"
    return sql, params, pd.DataFrame(payload["data"])


def assert_same_records(actual: pd.DataFrame, expected: pd.DataFrame) -> None:
    """Compare output values and column order while tolerating SQLite numeric dtypes."""
    pd.testing.assert_frame_equal(
        actual.reset_index(drop=True),
        expected.reset_index(drop=True),
        check_dtype=False,
    )


def test_single_ward_dengue_scope_returns_only_ward_12_observations():
    _, _, actual = run_structured_question("What are the dengue cases in Ward 12?")
    expected = query_db(
        "SELECT ward_id, ward_name, zone, survey_date, month, year, dengue_cases "
        "FROM hotspots WHERE ward_id = ? ORDER BY survey_date ASC, ward_id ASC",
        (12,),
    )

    assert set(actual["ward_id"]) == {12}
    assert_same_records(actual, expected)


def test_named_zone_dengue_scope_returns_all_panchavati_observations():
    _, _, actual = run_structured_question("Dengue cases in Panchavati zone")
    expected = query_db(
        "SELECT ward_id, ward_name, zone, survey_date, month, year, dengue_cases "
        "FROM hotspots WHERE zone = ? ORDER BY survey_date ASC, ward_id ASC",
        ("Panchavati",),
    )

    assert set(actual["zone"]) == {"Panchavati"}
    assert_same_records(actual, expected)


def test_multi_ward_comparison_keeps_every_requested_ward():
    _, _, actual = run_structured_question("Compare dengue cases between Ward 3 and Ward 5")
    expected = query_db(
        "SELECT ward_id, ward_name, zone, "
        "SUM(dengue_cases) AS total_dengue "
        "FROM hotspots WHERE ward_id IN (?, ?) "
        "GROUP BY ward_id, ward_name, zone ORDER BY ward_id ASC",
        (3, 5),
    )

    assert set(actual["ward_id"]) == {3, 5}
    assert_same_records(actual, expected)


def test_plural_multi_ward_comparison_keeps_every_requested_ward():
    _, _, actual = run_structured_question("Compare dengue cases in wards 3 and 5")
    assert set(actual["ward_id"]) == {3, 5}


def test_multi_zone_comparison_keeps_every_requested_zone():
    _, _, actual = run_structured_question("Compare dengue cases between Panchavati and Cidco")
    expected = query_db(
        "SELECT zone, "
        "SUM(dengue_cases) AS total_dengue "
        "FROM hotspots WHERE zone IN (?, ?) GROUP BY zone ORDER BY zone ASC",
        ("Panchavati", "Cidco"),
    )

    assert set(actual["zone"]) == {"Panchavati", "Cidco"}
    assert_same_records(actual, expected)


def test_metricless_comparison_fails_closed():
    with pytest.raises(StructuredIntentError, match="must specify a supported"):
        map_sql_intent("Compare Ward 3 and Ward 5")


@pytest.mark.parametrize(
    ("question", "expected_ward_ids"),
    [
        ("Compare dengue cases in Ward 3, 5", (3, 5)),
        ("Compare dengue cases in Ward 3; 5", (3, 5)),
        ("Compare dengue cases in Ward 3, 5, 7", (3, 5, 7)),
        ("What are dengue cases in Ward no. 12?", (12,)),
    ],
)
def test_ward_id_extraction_extended_formats(question: str, expected_ward_ids: tuple[int, ...]):
    sql, params, actual = run_structured_question(question)
    assert set(actual["ward_id"]) == set(expected_ward_ids)


def test_moderate_risk_level_mapping():
    _, _, actual = run_structured_question("moderate risk wards in Panchavati")
    assert set(actual["risk_level"]) == {"Medium"}


def test_total_dengue_is_a_citywide_sum_not_raw_rows():
    _, _, actual = run_structured_question("What is the total dengue cases in Nashik?")
    expected = query_db("SELECT SUM(dengue_cases) AS total_dengue FROM hotspots")

    assert len(actual) == 1
    assert_same_records(actual, expected)


@pytest.mark.parametrize(
    ("question", "reference_sql", "reference_params"),
    [
        (
            "average Breteau Index in Nashik East",
            "SELECT AVG(breteau_index) AS average_breteau_index FROM hotspots WHERE zone = ?",
            ("Nashik East",),
        ),
        (
            "average House Index in Panchavati",
            "SELECT AVG(house_index) AS average_house_index FROM hotspots WHERE zone = ?",
            ("Panchavati",),
        ),
        (
            "average Pupal Index across all zones",
            "SELECT AVG(pupal_index) AS average_pupal_index FROM hotspots",
            (),
        ),
    ],
)
def test_average_requests_use_the_requested_entomological_metric(
    question: str,
    reference_sql: str,
    reference_params: tuple,
):
    _, _, actual = run_structured_question(question)
    expected = query_db(reference_sql, reference_params)

    assert len(actual) == 1
    assert_same_records(actual, expected)


def test_high_risk_ward_count_has_count_precedence_over_risk_ranking():
    _, _, actual = run_structured_question("how many high risk wards are in Panchavati?")
    expected = query_db(
        "SELECT COUNT(DISTINCT ward_id) AS ward_count FROM hotspots "
        "WHERE zone = ? AND risk_level = ?",
        ("Panchavati", "High"),
    )

    assert list(actual.columns) == ["ward_count"]
    assert int(actual.iloc[0]["ward_count"]) == 1
    assert_same_records(actual, expected)


@pytest.mark.parametrize(
    ("question", "case_column", "alias"),
    [
        ("highest malaria cases ward", "malaria_cases", "total_malaria"),
        ("highest chikungunya cases ward", "chikungunya_cases", "total_chikungunya"),
        ("Which ward has the most dengue cases?", "dengue_cases", "total_dengue"),
    ],
)
def test_disease_ward_rankings_aggregate_monthly_records_before_sorting(
    question: str,
    case_column: str,
    alias: str,
):
    _, _, actual = run_structured_question(question)
    expected = query_db(
        f"SELECT ward_id, ward_name, zone, SUM({case_column}) AS {alias} "
        f"FROM hotspots GROUP BY ward_id, ward_name, zone "
        f"ORDER BY {alias} DESC, ward_id ASC LIMIT 1"
    )

    assert len(actual) == 1
    assert_same_records(actual, expected)


@pytest.mark.parametrize(
    ("plural_question", "singular_question", "metric_column"),
    [
        (
            "What are the larval indices in Nashik East in July?",
            "What is the larval index in Nashik East in July?",
            "breteau_index",
        ),
        (
            "What is the house indices in Ward 12?",
            "What is the house index in Ward 12?",
            "house_index",
        ),
        (
            "What are the breteau indices in Ward 12?",
            "What is the breteau index in Ward 12?",
            "breteau_index",
        ),
    ],
)
def test_plural_index_phrasing_resolves_to_the_same_metric_as_singular(
    plural_question: str,
    singular_question: str,
    metric_column: str,
):
    """Citizens write "indices"; it must select the same metric as "index"."""
    plural_sql, plural_params, plural_rows = run_structured_question(plural_question)
    singular_sql, singular_params, singular_rows = run_structured_question(singular_question)

    assert metric_column in plural_sql
    assert (plural_sql, plural_params) == (singular_sql, singular_params)
    assert_same_records(plural_rows, singular_rows)


@pytest.mark.parametrize(
    ("question", "reference_sql", "reference_params", "scope_column", "scope_value"),
    [
        (
            "What is the House Index in Ward 4?",
            "SELECT ward_id, ward_name, zone, survey_date, month, year, house_index "
            "FROM hotspots WHERE ward_id = ? ORDER BY survey_date ASC, ward_id ASC",
            (4,),
            "ward_id",
            4,
        ),
        (
            "what is the Container Index in Cidco?",
            "SELECT ward_id, ward_name, zone, survey_date, month, year, container_index "
            "FROM hotspots WHERE zone = ? ORDER BY survey_date ASC, ward_id ASC",
            ("Cidco",),
            "zone",
            "Cidco",
        ),
        (
            "larval index in Satpur",
            "SELECT ward_id, ward_name, zone, survey_date, month, year, breteau_index "
            "FROM hotspots WHERE zone = ? ORDER BY survey_date ASC, ward_id ASC",
            ("Satpur",),
            "zone",
            "Satpur",
        ),
    ],
)
def test_entomological_observation_requests_preserve_exact_metric_and_scope(
    question: str,
    reference_sql: str,
    reference_params: tuple,
    scope_column: str,
    scope_value: object,
):
    _, _, actual = run_structured_question(question)
    expected = query_db(reference_sql, reference_params)

    assert set(actual[scope_column]) == {scope_value}
    assert_same_records(actual, expected)


@pytest.mark.parametrize(
    ("question", "risk_level", "zone", "limit"),
    [
        ("high larval density wards", "High", None, None),
        ("high risk wards", "High", None, None),
        ("low risk hotspots", "Low", None, None),
        ("high risk wards in Panchavati", "High", "Panchavati", None),
        ("Show the worst hotspots", "High", None, None),
        ("top 3 wards with highest Breteau Index", None, None, 3),
    ],
)
def test_risk_and_hotspot_queries_keep_risk_filter_and_breteau_ranking(
    question: str,
    risk_level: str | None,
    zone: str | None,
    limit: int | None,
):
    _, _, actual = run_structured_question(question)
    conditions = []
    params: list[object] = []
    if zone:
        conditions.append("zone = ?")
        params.append(zone)
    if risk_level:
        conditions.append("risk_level = ?")
        params.append(risk_level)
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    direction = "ASC" if risk_level == "Low" else "DESC"
    limit_clause = f" LIMIT {limit}" if limit is not None else ""
    group_columns = "ward_id, ward_name, zone, risk_level" if risk_level else "ward_id, ward_name, zone"
    expected = query_db(
        f"SELECT {group_columns}, AVG(breteau_index) AS average_breteau_index "
        f"FROM hotspots{where} GROUP BY {group_columns} "
        f"ORDER BY average_breteau_index {direction}, ward_id ASC{limit_clause}",
        tuple(params),
    )

    if risk_level:
        assert set(actual["risk_level"]) == {risk_level}
    assert_same_records(actual, expected)


def test_time_scopes_and_aggregates_match_independent_references():
    _, _, ward_month_actual = run_structured_question("Dengue cases in Ward 12 in July 2025")
    ward_month_expected = query_db(
        "SELECT ward_id, ward_name, zone, survey_date, month, year, dengue_cases "
        "FROM hotspots WHERE ward_id = ? AND month = ? AND year = ? "
        "ORDER BY survey_date ASC, ward_id ASC",
        (12, "July", 2025),
    )
    assert int(ward_month_actual.iloc[0]["dengue_cases"]) == 8
    assert_same_records(ward_month_actual, ward_month_expected)

    _, _, yearly_actual = run_structured_question("total dengue cases in 2025")
    yearly_expected = query_db(
        "SELECT SUM(dengue_cases) AS total_dengue FROM hotspots WHERE year = ?",
        (2025,),
    )
    assert int(yearly_actual.iloc[0]["total_dengue"]) == 4186
    assert_same_records(yearly_actual, yearly_expected)

    _, _, cidco_actual = run_structured_question(
        "How many dengue cases were reported in Cidco during August 2025?"
    )
    cidco_expected = query_db(
        "SELECT SUM(dengue_cases) AS total_dengue FROM hotspots "
        "WHERE zone = ? AND month = ? AND year = ?",
        ("Cidco", "August", 2025),
    )
    assert int(cidco_actual.iloc[0]["total_dengue"]) == 97
    assert_same_records(cidco_actual, cidco_expected)


def test_monthly_trend_is_chronological_and_matches_reference_totals():
    _, _, actual = run_structured_question("monthly trend of dengue cases in 2025")
    expected = query_db(
        "SELECT year, month, MIN(survey_date) AS period_start, "
        "SUM(dengue_cases) AS total_dengue FROM hotspots WHERE year = ? "
        "GROUP BY year, month ORDER BY MIN(survey_date) ASC",
        (2025,),
    )

    assert list(actual["period_start"]) == sorted(actual["period_start"])
    assert_same_records(actual, expected)


def test_explicit_zone_ranking_aggregates_by_zone_not_by_ward():
    _, _, actual = run_structured_question("highest dengue cases zone")
    expected = query_db(
        "SELECT zone, SUM(dengue_cases) AS total_dengue FROM hotspots "
        "GROUP BY zone ORDER BY total_dengue DESC, zone ASC LIMIT 1"
    )

    assert_same_records(actual, expected)


def test_top_lowest_ranking_uses_ascending_direction_even_with_top_n():
    _, _, actual = run_structured_question("top 3 wards with lowest Breteau Index")
    expected = query_db(
        "SELECT ward_id, ward_name, zone, AVG(breteau_index) AS average_breteau_index "
        "FROM hotspots GROUP BY ward_id, ward_name, zone "
        "ORDER BY average_breteau_index ASC, ward_id ASC LIMIT 3"
    )

    assert_same_records(actual, expected)


@pytest.mark.parametrize(
    "question",
    [
        "What is the Breteau Index?",
        "What's the House Index?",
        "What does Breteau Index mean?",
    ],
)
def test_definition_questions_remain_on_the_rag_route(question: str):
    assert route_query(normalize_query(question)) == "rag"


def test_scoped_average_definition_form_routes_to_structured_data():
    assert route_query(normalize_query("What is the average Breteau Index in Panchavati?")) == "structured"


def test_generic_knowledge_average_stays_on_rag_route_and_unnamed_average_fails_closed():
    assert route_query(normalize_query("What is the average lifespan of Aedes mosquitoes?")) == "rag"
    with pytest.raises(StructuredIntentError, match="Average requests must name"):
        map_sql_intent("average measurement in Ward 4")


@pytest.mark.parametrize(
    "question",
    [
        "Dengue cases in Mumbai",
        "Dengue cases across Mumbai",
        "Dengue cases for Mumbai",
    ],
)
def test_unknown_geographic_scope_fails_closed_instead_of_broadening_to_nashik(question: str):
    with pytest.raises(StructuredIntentError, match="Cannot safely resolve requested geographic scope"):
        map_sql_intent(question)


@pytest.mark.parametrize(
    "question",
    [
        "Mosquito density in Ward 4",
        "positive containers in Ward 4",
    ],
)
def test_unsupported_scoped_metric_fails_closed_instead_of_returning_unrelated_columns(question: str):
    with pytest.raises(StructuredIntentError, match="without a supported metric"):
        map_sql_intent(question)


@pytest.mark.parametrize(
    "question",
    [
        "How many dengue cases were reported this week?",
        "Which wards have House Index above 5%?",
    ],
)
def test_unsupported_temporal_or_threshold_filter_fails_closed(question: str):
    with pytest.raises(StructuredIntentError, match="filters|time"):
        map_sql_intent(question)


@pytest.mark.parametrize(
    ("question", "sql", "params"),
    [
        (
            "highest malaria cases ward",
            "SELECT ward_id, ward_name, zone, SUM(dengue_cases) AS total_dengue "
            "FROM hotspots GROUP BY ward_id, ward_name, zone "
            "ORDER BY total_dengue DESC LIMIT 1",
            (),
        ),
        (
            "average House Index in Panchavati",
            "SELECT AVG(breteau_index) AS average_breteau_index "
            "FROM hotspots WHERE zone = ?",
            ("Panchavati",),
        ),
        (
            "What is the total dengue cases in Nashik?",
            "SELECT ward_id, dengue_cases FROM hotspots",
            (),
        ),
        (
            "how many high risk wards are in Panchavati?",
            "SELECT SUM(dengue_cases) AS total_dengue FROM hotspots "
            "WHERE zone = ? AND risk_level = ?",
            ("Panchavati", "High"),
        ),
        (
            "Compare dengue cases between Ward 3 and Ward 5",
            "SELECT ward_id, ward_name, zone, SUM(dengue_cases) AS total_dengue "
            "FROM hotspots WHERE ward_id = ? GROUP BY ward_id, ward_name, zone",
            (3,),
        ),
        (
            "high risk wards in Panchavati",
            "SELECT ward_id, ward_name, zone, AVG(breteau_index) AS average_breteau_index "
            "FROM hotspots WHERE zone = ? GROUP BY ward_id, ward_name, zone "
            "ORDER BY average_breteau_index DESC",
            ("Panchavati",),
        ),
        (
            "Which ward has the most dengue cases?",
            "SELECT ward_id, ward_name, zone, dengue_cases FROM hotspots "
            "ORDER BY dengue_cases DESC LIMIT 1",
            (),
        ),
        (
            "monthly trend of dengue cases in 2025",
            "SELECT year, month, SUM(dengue_cases) AS total_dengue FROM hotspots "
            "WHERE year = ? GROUP BY year, month ORDER BY year, month",
            (2025,),
        ),
    ],
)
def test_semantic_validator_rejects_sql_that_changes_requested_meaning(
    question: str,
    sql: str,
    params: tuple,
):
    is_valid, validation_error = validate_sql_intent(question, sql, params)
    assert not is_valid
    assert validation_error


@pytest.mark.parametrize(
    ("question", "sql", "params"),
    [
        (
            "Which ward has the most dengue cases?",
            "SELECT ward_id, ward_name, zone, SUM(dengue_cases) AS total_dengue "
            "FROM hotspots GROUP BY ward_id, ward_name, zone, month "
            "ORDER BY total_dengue DESC LIMIT 1",
            (),
        ),
        (
            "Compare dengue cases between Ward 3 and Ward 5",
            "SELECT ward_id, ward_name, zone, SUM(dengue_cases) AS total_dengue "
            "FROM hotspots WHERE ward_id IN (?, ?) "
            "GROUP BY ward_id, ward_name, zone, month ORDER BY ward_id ASC",
            (3, 5),
        ),
        (
            "monthly trend of dengue cases in 2025",
            "SELECT year, month, SUM(dengue_cases) AS total_dengue FROM hotspots "
            "WHERE year = ? GROUP BY year, month, ward_id ORDER BY MIN(survey_date) ASC",
            (2025,),
        ),
        (
            "What are the malaria cases in Ward 12?",
            "SELECT ward_id, ward_name, zone, survey_date, month, year, "
            "dengue_cases AS malaria_cases FROM hotspots WHERE ward_id = ? "
            "ORDER BY survey_date ASC, ward_id ASC",
            (12,),
        ),
        (
            "Which ward has the most dengue cases?",
            "SELECT SUM(dengue_cases) AS total_dengue FROM hotspots "
            "GROUP BY ward_id, ward_name, zone ORDER BY total_dengue DESC LIMIT 1",
            (),
        ),
        (
            "monthly trend of dengue cases in 2025",
            "SELECT year, month, MIN(survey_date) AS period_start, "
            "SUM(dengue_cases) AS total_dengue FROM hotspots WHERE year = ? "
            "GROUP BY year, month ORDER BY MIN(survey_date) ASC LIMIT 1",
            (2025,),
        ),
        (
            "Which ward has the most dengue cases?",
            "SELECT ward_id, ward_name, zone, SUM(dengue_cases) AS total_dengue "
            "FROM hotspots GROUP BY ward_id, ward_name, zone "
            "ORDER BY total_dengue DESC, ward_id ASC LIMIT 1 OFFSET 3",
            (),
        ),
    ],
)
def test_semantic_validator_rejects_fragmented_or_unidentifiable_results(
    question: str,
    sql: str,
    params: tuple,
):
    is_valid, validation_error = validate_sql_intent(question, sql, params)
    assert not is_valid
    assert validation_error


# ═══════════════════════════════════════════════════════════════════════
# Deterministic multi-row hybrid sections (Phase 5.2 Task 3)
# ═══════════════════════════════════════════════════════════════════════

RAW_LISTING_QUESTION = "Show dengue cases in Panchavati and explain WHO control measures."
TREND_QUESTION = "What is the dengue case trend in Panchavati and what does WHO recommend?"


def run_hybrid_structured_section(question: str):
    """Hybrid path up to the deterministic structured section — no retrieval, no LLM."""
    normalized = normalize_query(question)
    assert route_query(normalized) == "hybrid"

    sql, params = map_sql_intent(normalized)
    is_valid, validation_error = validate_sql_intent(normalized, sql, params)
    assert is_valid, validation_error

    payload = StructuredDataEngine().execute_structured_query(sql, params)
    assert payload["status"] == "success"
    records = _prepare_structured_data_context(payload["data"], normalized)
    return records, _format_structured_answer(records, normalized, question), normalized


def test_multi_row_hybrid_raw_listing_produces_a_bounded_deterministic_section():
    """A 160-row zone listing must yield a deterministic section, not a None fallback."""
    records, section, _ = run_hybrid_structured_section(RAW_LISTING_QUESTION)

    assert len(records) > MAX_LISTED_RECORDS, "this query must exercise the multi-row path"
    assert section is not None, "multi-row hybrid results must not fall back to raw JSON"

    lines = section.splitlines()
    assert lines[0] == f"Panchavati: {len(records)} matching survey records."
    # header + at most MAX_LISTED_RECORDS records + one elision line
    assert len(lines) <= MAX_LISTED_RECORDS + 2
    assert f"{len(records) - MAX_LISTED_RECORDS} further records not listed" in section


def test_multi_row_hybrid_section_values_match_the_database_exactly():
    """Every listed figure is a verbatim DB value — nothing averaged, summed, or rounded."""
    records, section, _ = run_hybrid_structured_section(RAW_LISTING_QUESTION)
    reference = query_db(
        "SELECT ward_name, survey_date, dengue_cases FROM hotspots "
        "WHERE zone = ? ORDER BY survey_date ASC, ward_id ASC",
        ("Panchavati",),
    )
    assert len(records) == len(reference)

    head = MAX_LISTED_RECORDS // 2
    listed = list(reference.head(head).itertuples()) + list(reference.tail(head).itertuples())
    for row in listed:
        expected = f"{row.ward_name}, {row.survey_date}: dengue cases = {row.dengue_cases:,}"
        assert expected in section, f"missing verbatim record: {expected}"

    # No aggregate wording may appear for a listing the user never asked to aggregate.
    for invented in ("total", "average", "mean", "sum"):
        assert invented not in section.lower(), f"listing must not invent {invented!r}"


def test_multi_row_hybrid_trend_section_stays_chronological_and_exact():
    """Trend rows keep the SQL's chronological order and their exact per-period values."""
    records, section, _ = run_hybrid_structured_section(TREND_QUESTION)

    assert len(records) > MAX_LISTED_RECORDS
    assert section is not None
    lines = section.splitlines()
    assert lines[0] == f"Panchavati by period ({len(records)} periods recorded):"

    first, last = records[0], records[-1]
    assert lines[1] == f"- {first['month']} {first['year']}: dengue cases = {int(first['total_dengue']):,}"
    assert lines[-1] == f"- {last['month']} {last['year']}: dengue cases = {int(last['total_dengue']):,}"


def test_deterministic_section_is_never_raw_json():
    """Raw JSON must not be the user-facing structured presentation."""
    for question in (RAW_LISTING_QUESTION, TREND_QUESTION):
        _, section, _ = run_hybrid_structured_section(question)
        assert not section.lstrip().startswith(("[", "{"))
        for json_marker in ('"ward_id"', '"dengue_cases"', '"survey_date"', '":'):
            assert json_marker not in section, f"{question!r} leaked JSON marker {json_marker!r}"


def test_fact_reinjection_now_protects_multi_row_hybrid_answers():
    """The existing guard was skipped when the section was None; it must engage now."""
    records, section, normalized = run_hybrid_structured_section(RAW_LISTING_QUESTION)

    drops_the_scope = "WHO recommends source reduction and weekly container inspection."
    assert _ensure_structured_facts(drops_the_scope, section, records, normalized) == section

    keeps_the_scope = "In Panchavati, cases were recorded. WHO recommends source reduction."
    assert _ensure_structured_facts(keeps_the_scope, section, records, normalized) == keeps_the_scope


def test_single_row_aggregate_structured_answers_are_unchanged():
    """The pre-existing SUM phrasing must survive the new branches byte for byte."""
    _, _, actual = run_structured_question("Total dengue cases in Nashik")
    normalized = normalize_query("Total dengue cases in Nashik")
    records = _prepare_structured_data_context(actual.to_dict("records"), normalized)
    section = _format_structured_answer(records, normalized, "Total dengue cases in Nashik")

    expected_total = int(query_db("SELECT SUM(dengue_cases) AS total FROM hotspots")["total"].iloc[0])
    assert section == f"In Nashik, the total dengue cases is **{expected_total:,}**."


def test_existing_comparison_hybrid_section_is_unchanged():
    """'Compare ...' still groups to one row per entity and keeps its original phrasing."""
    records, section, _ = run_hybrid_structured_section(
        "Compare dengue cases in Panchavati with WHO vector control guidelines."
    )
    expected_total = int(
        query_db(
            "SELECT SUM(dengue_cases) AS total FROM hotspots WHERE zone = ?", ("Panchavati",)
        )["total"].iloc[0]
    )
    assert len(records) == 1
    assert section == f"Comparison:\n- Panchavati: dengue cases = {expected_total:,}"


def test_rag_only_answers_receive_no_structured_section():
    """The RAG branch passes no deterministic answer, so reinjection stays a no-op."""
    question = "What are the breeding sites of Aedes aegypti?"
    normalized = normalize_query(question)
    assert route_query(normalized) == "rag"

    llm_answer = "Aedes aegypti breeds in clean stagnant water in and around homes."
    assert _ensure_structured_facts(llm_answer, None, [], normalized) == llm_answer
    assert _format_structured_answer([], normalized, question) is None


def test_hybrid_responses_keep_synthetic_demo_provenance():
    """Improving the section must not change what the data is declared to be."""
    response = UnifiedResponse.create_hybrid(
        answer="Panchavati: 160 matching survey records.",
        sources=[],
        metadata=ResponseMetadata(route="hybrid"),
    )
    assert response.to_dict()["metadata"]["data_provenance"] == PROVENANCE_SYNTHETIC_DEMO


# ═══════════════════════════════════════════════════════════════════════
# Script-aware structured fact protection (Phase 5.3.2)
#
# The guard replaces the LLM answer with the deterministic section when a
# required entity or value is missing. A correct Marathi answer writes
# "पंचवटी", never "Panchavati", so a Latin-only substring test discarded it.
# ═══════════════════════════════════════════════════════════════════════

ZONE_SUM_QUESTION = "Total dengue cases in Panchavati"
WARD_QUESTION = "What are the dengue cases in Ward 12?"


def structured_section_for(question: str):
    """Records, deterministic section, and normalized query for a structured question."""
    normalized = normalize_query(question)
    _, _, frame = run_structured_question(question)
    records = _prepare_structured_data_context(frame.to_dict("records"), normalized)
    return records, _format_structured_answer(records, normalized, question), normalized


def assert_guard(answer: str, question: str = ZONE_SUM_QUESTION):
    """Return True when the LLM answer survives the guard untouched."""
    records, section, normalized = structured_section_for(question)
    assert section, "this question must produce a deterministic section"
    return _ensure_structured_facts(answer, section, records, normalized) == answer


def test_marathi_answer_with_localized_zone_is_not_replaced_by_english():
    """Original A1 bug: canonical zone Panchavati, answer says पंचवटी."""
    assert assert_guard("पंचवटी मध्ये एकूण 1651 डेंग्यू रुग्ण आहेत.")


def test_marathi_inflected_zone_form_is_recognised():
    """पंचवटीतील ('in Panchavati') maps to the same canonical zone."""
    assert assert_guard("पंचवटीतील एकूण 1651 रुग्ण आहेत.")


def test_hindi_answer_with_localized_zone_is_not_replaced():
    assert assert_guard("पंचवटी में कुल 1651 डेंगू मामले हैं।")


def test_english_answer_with_entity_and_value_is_still_preserved():
    assert assert_guard("In Panchavati, the total dengue cases is 1651.")


def test_marathi_answer_missing_the_zone_is_still_corrected():
    """The guard must not degrade into accepting any non-empty answer."""
    assert not assert_guard("एकूण 1651 रुग्ण आहेत.")


def test_marathi_answer_naming_the_wrong_zone_is_still_corrected():
    """सिडको is a different zone — a localized spelling is not a free pass."""
    assert not assert_guard("सिडको मध्ये एकूण 1651 रुग्ण आहेत.")


def test_english_answer_missing_the_zone_is_still_corrected():
    assert not assert_guard("The total dengue cases is 1651.")


def test_value_protection_is_unchanged_by_script_awareness():
    """Entity present in either script, value absent -> still reinjected."""
    assert not assert_guard("In Panchavati, dengue cases were recorded.")
    assert not assert_guard("पंचवटी मध्ये डेंग्यू रुग्ण नोंदवले गेले.")


def test_devanagari_ward_digits_are_matched_after_folding():
    """वॉर्ड १२ names the same ward as 'Ward 12'."""
    assert assert_guard("वॉर्ड १२ मध्ये डेंग्यू रुग्ण आहेत.", WARD_QUESTION)
    assert not assert_guard("वॉर्ड ९ मध्ये डेंग्यू रुग्ण आहेत.", WARD_QUESTION)


def test_hybrid_multi_row_protection_still_works_in_both_scripts():
    """Task 3 hybrid behaviour must survive the entity-check change."""
    records, section, normalized = run_hybrid_structured_section(RAW_LISTING_QUESTION)

    drops_the_zone = "WHO recommends source reduction and weekly container inspection."
    assert _ensure_structured_facts(drops_the_zone, section, records, normalized) == section

    marathi_keeps_the_zone = "पंचवटी मधील नोंदी. WHO स्रोत निर्मूलनाची शिफारस करते."
    assert _ensure_structured_facts(
        marathi_keeps_the_zone, section, records, normalized
    ) == marathi_keeps_the_zone


# ═══════════════════════════════════════════════════════════════════════
# Router / extractor metric vocabulary agreement (Phase 5.3.3 — ADR 004)
# ═══════════════════════════════════════════════════════════════════════

def test_router_recognises_every_index_phrase_the_extractor_supports():
    """
    A metric the extractor can map must be able to reach the extractor.

    `larval density` is deliberately excluded: it is a supported extractor phrase with
    no index/indices pair, and the router still only treats it as structured when the
    query is exactly that phrase. That divergence is recorded in ADR 004 and was out of
    scope for the plural/singular fix.
    """
    index_phrases = [phrase for phrase in LARVAL_INDEX_COLUMNS if "index" in phrase]
    assert index_phrases, "expected the extractor to expose index-bearing metric phrases"

    unreachable = []
    for phrase in index_phrases:
        for spelling in (phrase, phrase.replace("index", "indices")):
            question = f"{spelling} in Cidco"
            if route_query(normalize_query(question)) != "structured":
                unreachable.append(question)
    assert not unreachable, f"extractor metrics the router cannot reach: {unreachable}"


def test_plural_metric_queries_produce_the_same_sql_as_singular():
    """Routing symmetry is only useful if the structured path then behaves identically."""
    for phrase in (p for p in LARVAL_INDEX_COLUMNS if "index" in p):
        singular = normalize_query(f"{phrase} in Cidco")
        plural = normalize_query(f"{phrase.replace('index', 'indices')} in Cidco")
        assert map_sql_intent(singular) == map_sql_intent(plural), f"{phrase} SQL diverged"


# ═══════════════════════════════════════════════════════════════════════
# Shipped Marathi demo chip, end to end (Phase 5.3.4)
#
# The chip's data-query is read out of static/index.html so the test tracks
# whatever the UI actually sends, not a copy that can drift from it.
# ═══════════════════════════════════════════════════════════════════════

INDEX_HTML = PROJECT_ROOT / "static" / "index.html"
ENGLISH_DEMO_QUERY = "What are the larval indices in Nashik East in July?"


def shipped_chip_queries() -> list:
    """Every data-query the demo chips submit, in document order."""
    import re as _re

    html = INDEX_HTML.read_text(encoding="utf-8")
    return _re.findall(r'class="chip-btn" data-query="([^"]+)"', html)


def marathi_demo_query() -> str:
    """The Marathi structured demo chip, identified by its Devanagari data-query."""
    devanagari = [q for q in shipped_chip_queries() if any("\u0900" <= ch <= "\u097f" for ch in q)]
    marathi = [q for q in devanagari if "निर्देशांक" in q]
    assert len(marathi) == 1, f"expected exactly one Marathi metric chip, got {marathi}"
    return marathi[0]


def run_localized_query(question: str):
    """Language detection -> translation -> normalization -> intent -> SQL -> records."""
    lang = detect_language(question)
    english = translate_query_to_english(question, lang, llm=None)
    normalized = normalize_query(english)
    route = route_query(normalized)
    intent = extract_structured_intent(normalized)
    sql, params = map_sql_intent(normalized)
    is_valid, validation_error = validate_sql_intent(normalized, sql, params)
    assert is_valid, validation_error
    payload = StructuredDataEngine().execute_structured_query(sql, params)
    assert payload["status"] == "success"
    records = _prepare_structured_data_context(payload["data"], normalized)
    return {
        "lang": lang, "route": route, "intent": intent, "sql": sql,
        "params": params, "records": records, "normalized": normalized,
    }


def test_marathi_demo_chip_keeps_its_devanagari_through_normalization():
    question = marathi_demo_query()
    result = run_localized_query(question)
    assert result["lang"] == "mr"
    # Untranslated Marathi grammar words must survive intact (Phase 5.3.1).
    assert "मधील" in result["normalized"].normalized


def test_marathi_demo_chip_reaches_the_structured_path_with_the_intended_metric():
    result = run_localized_query(marathi_demo_query())
    assert result["route"] == "structured"
    assert result["intent"].metric_columns == ("breteau_index",)
    assert result["intent"].zones == ("Nashik East",)
    assert result["intent"].month == "July"


def test_marathi_demo_chip_matches_its_english_equivalent_exactly():
    """Same SQL, same bound parameters, same rows — not merely 'both succeeded'."""
    marathi = run_localized_query(marathi_demo_query())
    english = run_localized_query(ENGLISH_DEMO_QUERY)

    assert marathi["route"] == english["route"]
    assert marathi["intent"].metric_columns == english["intent"].metric_columns
    assert marathi["intent"].zones == english["intent"].zones
    assert marathi["intent"].month == english["intent"].month
    assert marathi["sql"] == english["sql"]
    assert marathi["params"] == english["params"]
    assert marathi["records"] == english["records"]
    assert marathi["records"], "the demo query must return rows"


def test_marathi_demo_answer_is_not_falsely_overwritten_by_fact_protection():
    """A correct Marathi answer naming नाशिक ईस्ट must survive the guard (Phase 5.3.2)."""
    result = run_localized_query(marathi_demo_query())
    section = _format_structured_answer(result["records"], result["normalized"], marathi_demo_query())
    assert section, "the demo query must produce a deterministic section"

    marathi_answer = "नाशिक ईस्ट मध्ये जुलै महिन्यात अळ्यांचे निर्देशांक नोंदवले आहेत."
    assert _ensure_structured_facts(
        marathi_answer, section, result["records"], result["normalized"]
    ) == marathi_answer

    missing_the_zone = "काही माहिती उपलब्ध नाही."
    assert _ensure_structured_facts(
        missing_the_zone, section, result["records"], result["normalized"]
    ) == section


def test_marathi_demo_section_is_prose_available_to_the_offline_fallback():
    """
    With Ollama unavailable the structured route answers from this section, so it
    must exist and must not be raw JSON.
    """
    result = run_localized_query(marathi_demo_query())
    section = _format_structured_answer(result["records"], result["normalized"], marathi_demo_query())
    assert section and not section.lstrip().startswith(("[", "{"))
    assert '"ward_id"' not in section
    assert section.splitlines()[0].endswith("matching survey records.")


def test_marathi_demo_response_keeps_synthetic_demo_provenance():
    response = UnifiedResponse.create_structured(
        answer="Nashik East in July: 15 matching survey records.",
        metadata=ResponseMetadata(route="structured", language="mr"),
    )
    assert response.to_dict()["metadata"]["data_provenance"] == PROVENANCE_SYNTHETIC_DEMO


def test_unrelated_devanagari_knowledge_chip_still_routes_to_rag():
    """The shipped Hindi biology chip must not be pulled onto the structured path."""
    knowledge_chips = [
        q for q in shipped_chip_queries()
        if any("\u0900" <= ch <= "\u097f" for ch in q) and "निर्देशांक" not in q
    ]
    assert knowledge_chips, "expected a Devanagari knowledge chip in the UI"
    for question in knowledge_chips:
        lang = detect_language(question)
        english = translate_query_to_english(question, lang, llm=None)
        assert route_query(normalize_query(english)) == "rag", question
