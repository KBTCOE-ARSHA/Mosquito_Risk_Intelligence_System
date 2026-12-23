"""
Main Pipeline Orchestrator for Grounded RAG & Structured Query Engine (Phase 2.5)
Mosquito RAG Nashik

Wires all components into an integrated pipeline:
    Question → QueryRouter → (RAG Engine | Structured Engine | Hybrid) → PromptBuilder → Ollama → Formatter

Provides:
    - CLI entry point (single query or interactive mode)
    - JSONL structured logging of every pipeline invocation
    - Routing decision & latency breakdown per stage

Phase 2.4.1: All routes return UnifiedResponse.to_dict() for schema consistency.
"""

import logging
import os
import sys
import json
import time
import re
import uuid
from dataclasses import dataclass
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
from datetime import datetime, timezone

from dotenv import load_dotenv

# ── Project path setup ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

# ── Import pipeline components ──
from src.query_normalizer import NormalizedQuery, normalize_query
from src.system_intent import SystemIntentClassifier
from src.system_responses import SystemResponseGenerator
from src.hybrid_retriever import HybridRetriever, RetrievalUnavailableError
from src.auth import ANONYMOUS_USER
from src.retrieval_diagnostics import append_structured_source, document_identity, stage_entry
from src.reranker import CrossEncoderReranker
from src.parent_child_retriever import ParentChildRetriever
from src.vectorstore import get_vectorstore
from src.query_router import KNOWLEDGE_SIGNALS, route_query
from src.db import StructuredDataEngine
from src.prompt_builder import PromptBuilder
from src.llm import OllamaLLM, create_text_generator
from src import request_timing
from src.cost_tracker import CostTracker
from src.answer_formatter import AnswerFormatter
from src.response_schema import UnifiedResponse, SourceEntry, ResponseMetadata
from src.response_formatter import ResponseFormatter
from src.provenance import (
    SYNTHETIC_DEMO_ANSWER_NOTICE,
    is_synthetic_structured_provenance,
)
from src.multilingual import (
    detect_language,
    translate_query_to_english,
    get_refusal_answer,
    get_error_answer,
    convert_devanagari_digits,
    localized_entity_forms,
)

logger = logging.getLogger(__name__)


def _resolve_log_dir() -> Path:
    raw = os.getenv("ARSHA_LOG_DIR")
    if raw and raw.strip():
        candidate = Path(raw.strip())
        return candidate if candidate.is_absolute() else (PROJECT_ROOT / candidate)
    return PROJECT_ROOT / "logs"


# ── Logging ──
LOG_DIR = _resolve_log_dir()
LOG_FILE = LOG_DIR / "llm_pipeline.jsonl"


def write_log(entry: dict):
    """Persist operational metrics, never query/prompt/evidence/answer content."""
    allowed = {"timestamp", "route", "intent", "handler", "answer_mode",
               "grounded", "retrieval_performed", "retrieval_unavailable", "latency_ms",
               "tokens", "cost_usd", "retrieval_scores"}
    request_id = request_timing.safe_request_id(entry.get("request_id"))
    entry = {key: value for key, value in entry.items() if key in allowed}
    entry["request_id"] = request_id
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except OSError as exc:
        logger.warning("Skipping pipeline log write (%s)", type(exc).__name__)


DISEASE_CASE_COLUMNS = {
    "dengue": "dengue_cases",
    "malaria": "malaria_cases",
    "chikungunya": "chikungunya_cases",
}

# This mapping is part of the existing Phase 2.3.x contract: the dataset has
# no separate larval-density field, so larval density/index terminology maps to
# Breteau Index. The named entomological metrics retain their own columns.
LARVAL_INDEX_COLUMNS = {
    "house index": "house_index",
    "breteau index": "breteau_index",
    "container index": "container_index",
    "pupal index": "pupal_index",
    "larval density": "breteau_index",
    "larval index": "breteau_index",
}

ENTOMOLOGICAL_COLUMNS = (
    "house_index",
    "breteau_index",
    "container_index",
    "pupal_index",
)
CASE_COLUMNS = tuple(DISEASE_CASE_COLUMNS.values())

ZONE_NAMES = (
    ("nashik east", "Nashik East"),
    ("nashik west", "Nashik West"),
    ("nashik road", "Nashik Road"),
    ("panchavati", "Panchavati"),
    ("panchwati", "Panchavati"),
    ("cidco", "Cidco"),
    ("satpur", "Satpur"),
)
MONTH_NAMES = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


class StructuredIntentError(ValueError):
    """Raised when deterministic intent extraction cannot preserve user semantics."""


class StructuredScopeError(StructuredIntentError):
    """The question names a place the structured dataset does not cover.

    A subclass, so every existing ``except StructuredIntentError`` still applies;
    callers that care can tell "outside our data" from "malformed request".
    """


@dataclass(frozen=True)
class StructuredIntent:
    """Minimal internal representation for deterministic structured-query intent."""

    normalized_query: str
    metric_columns: tuple[str, ...]
    disease_columns: tuple[str, ...]
    entomological_columns: tuple[str, ...]
    operation: str
    ward_ids: tuple[int, ...]
    zones: tuple[str, ...]
    month: str | None
    year: int | None
    risk_level: str | None
    ranking_direction: str | None
    ranking_entity: str
    limit: int | None
    all_zones: bool


def _unique_in_order(values: list[object]) -> tuple:
    """Return a tuple with duplicates removed while retaining text order."""
    seen = set()
    ordered = []
    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return tuple(ordered)


def _extract_disease_columns(question_lower: str) -> tuple[str, ...]:
    """Return every explicitly requested disease column in question order."""
    matches = []
    for disease, column in DISEASE_CASE_COLUMNS.items():
        for match in re.finditer(rf"\b{re.escape(disease)}\b", question_lower):
            matches.append((match.start(), column))
    return _unique_in_order([column for _, column in sorted(matches)])


def _extract_entomological_columns(question_lower: str) -> tuple[str, ...]:
    """Return every explicitly requested entomological column in question order."""
    matches = []
    for phrase, column in LARVAL_INDEX_COLUMNS.items():
        # Citizens write both "house index" and "house indices" for the same metric.
        pattern = re.escape(phrase).replace("index", "ind(?:ex|ices)")
        for match in re.finditer(rf"\b{pattern}\b", question_lower):
            matches.append((match.start(), column))
    return _unique_in_order([column for _, column in sorted(matches)])


def _larval_index_column(question_lower: str) -> str | None:
    """Return the first requested entomological metric for compatibility callers."""
    columns = _extract_entomological_columns(question_lower)
    return columns[0] if columns else None


def _extract_ward_ids(question_lower: str) -> tuple[int, ...]:
    """Extract all explicit ward identifiers in order of appearance."""
    matches = []
    for list_match in re.finditer(
        r"\bwards?\s*(?:no\.?|number|#)?\s*(\d+(?:\s*(?:,|;|and|&|\s)\s*\d+)*)",
        question_lower,
    ):
        num_seq = re.match(r"^(\d+(?:\s*(?:,|;|and|&|\s)\s*\d+)*)", list_match.group(1))
        if num_seq:
            for num in re.finditer(r"\d+", num_seq.group(1)):
                matches.append((list_match.start(1) + num.start(), int(num.group(0))))
    return _unique_in_order([ward_id for _, ward_id in sorted(matches)])


def _extract_zones(question_lower: str) -> tuple[str, ...]:
    """Extract all named municipal zones without treating citywide Nashik as a zone."""
    matches = []
    for zone_phrase, canonical_zone in ZONE_NAMES:
        for match in re.finditer(rf"\b{re.escape(zone_phrase)}\b", question_lower):
            matches.append((match.start(), canonical_zone))
    return _unique_in_order([zone for _, zone in sorted(matches)])


def _validate_known_zone_scope(question_lower: str, zones: tuple[str, ...]) -> None:
    """Reject unresolved geographic scope instead of widening to the whole city."""
    numeric_zone = re.search(r"\bzone\s+(\d+)\b", question_lower)
    if numeric_zone:
        raise StructuredScopeError(
            f"Zone {numeric_zone.group(1)} is not a named zone in the structured dataset."
        )

    known_zone_phrases = {phrase for phrase, _ in ZONE_NAMES}
    for match in re.finditer(
        r"\b(?:in|from|within|across|for)\s+(?:the\s+)?([a-z]+(?:\s+[a-z]+){0,2})\s+zone\b",
        question_lower,
    ):
        requested_zone = match.group(1).strip()
        if requested_zone not in known_zone_phrases:
            raise StructuredScopeError(
                f"Cannot safely resolve requested zone '{requested_zone}'."
            )

    if " zone" in question_lower and not zones and re.search(
        r"\b(?:in|from|within|across|for)\s+.+?\s+zone\b", question_lower
    ):
        raise StructuredScopeError("Cannot safely resolve the requested zone scope.")

    # The structured database has ward IDs, six named zones, and citywide
    # Nashik coverage. A location such as "in Mumbai" must never degrade to
    # an unfiltered Nashik query merely because it is not a zone phrase.
    allowed_scope_starters = {
        "all", "high", "low", "medium", "top", "bottom", "highest", "lowest", "most", "least",
        "nashik", "panchavati", "panchwati", "cidco", "satpur",
        "ward", "wards", "zone", "zones", "municipality", "municipal", "city", "year", "month",
        "dengue", "malaria", "chikungunya", "case", "cases", "hotspot", "hotspots", "index", "indices",
        "container", "biological", "emergency", "residential", "outbreak", "vector", "larval",
        "mosquito", "mosquitoes", "disease", "diseases", "fogging", "control", "treatment",
        "prevention", "guidelines", "manual", "sop", "sops", "protocol", "response", "which",
        "what", "how", "aedes", "anopheles", "culex", "temephos", "larvicide", "insecticide",
        *MONTH_NAMES,
    }
    for match in re.finditer(r"\b(?:in|from|within|across|for)\s+(?:the\s+)?([a-z]+)\b", question_lower):
        scope_starter = match.group(1)
        if scope_starter not in allowed_scope_starters:
            raise StructuredScopeError(
                f"Cannot safely resolve requested geographic scope '{scope_starter}'."
            )


def _extract_month(question_lower: str) -> str | None:
    """Return the one explicit month filter, rejecting ambiguous multi-month scopes."""
    requested_months = [month for month in MONTH_NAMES if re.search(rf"\b{month}\b", question_lower)]
    if len(requested_months) > 1:
        raise StructuredIntentError("Multiple months require an explicit supported comparison query.")
    return requested_months[0].capitalize() if requested_months else None


def _extract_year(question_lower: str) -> int | None:
    """Return the one explicit year filter, rejecting ambiguous multi-year scopes."""
    requested_years = _unique_in_order([int(value) for value in re.findall(r"\b(20\d{2})\b", question_lower)])
    if len(requested_years) > 1:
        raise StructuredIntentError("Multiple years require an explicit supported comparison query.")
    return requested_years[0] if requested_years else None


def _validate_supported_filters(question_lower: str) -> None:
    """Fail closed for temporal or numeric filters the deterministic mapper cannot model."""
    if re.search(r"\b(?:this|last)\s+(?:week|month|year)\b|\b(?:weekly|weeks?)\b", question_lower):
        raise StructuredIntentError(
            "Relative or weekly time filters are not supported by the monthly structured dataset."
        )
    if re.search(
        r"\b(?:above|below|over|under|greater than|less than)\b|\bthreshold\b",
        question_lower,
    ):
        raise StructuredIntentError(
            "Numeric threshold filters require an explicit supported filter and cannot be inferred."
        )


def _requested_risk_level(question_lower: str, is_entomological_query: bool) -> str | None:
    """Map explicit risk wording to the documented hotspot classifications."""
    if re.search(r"\bhigh\s+(?:risk|risk level)\b|\brisk level\s+high\b", question_lower):
        return "High"
    if re.search(r"\b(?:medium|moderate)\s+(?:risk|risk level)\b|\brisk level\s+(?:medium|moderate)\b", question_lower):
        return "Medium"
    if re.search(r"\blow\s+(?:risk|risk level)\b|\brisk level\s+low\b", question_lower):
        return "Low"
    if "worst" in question_lower and ("hotspot" in question_lower or "risk" in question_lower):
        # In this dataset, a "worst hotspot" is unambiguously the High-risk class.
        return "High"
    # If the query is ranking (e.g. "highest breteau index"), do not treat "highest" as a risk_level filter
    if _ranking_direction(question_lower) is not None:
        return None
    if is_entomological_query and re.search(r"\bhigh\b", question_lower):
        return "High"
    if is_entomological_query and re.search(r"\b(?:medium|moderate)\b", question_lower):
        return "Medium"
    if is_entomological_query and re.search(r"\blow\b", question_lower):
        return "Low"
    return None


def _ranking_direction(question_lower: str) -> str | None:
    """Return the requested unambiguous ranking direction."""
    ascending = bool(re.search(r"\b(?:lowest|least|minimum|bottom)\b", question_lower))
    descending = bool(re.search(r"\b(?:highest|most|maximum|worst)\b", question_lower))
    has_top = bool(re.search(r"\btop\b", question_lower))
    if ascending and descending:
        raise StructuredIntentError("The query requests conflicting ranking directions.")
    if ascending:
        return "ASC"
    if descending:
        return "DESC"
    if has_top:
        return "DESC"
    return None


def _requested_limit(question_lower: str, ranking_direction: str | None) -> int | None:
    """Respect explicit Top-N requests and singular ranking wording without hidden limits."""
    top_match = re.search(r"\btop\s+(\d+|" + "|".join(NUMBER_WORDS) + r")\b", question_lower)
    if top_match:
        raw_limit = top_match.group(1)
        limit = int(raw_limit) if raw_limit.isdigit() else NUMBER_WORDS[raw_limit]
        if limit < 1:
            raise StructuredIntentError("Top-N ranking must request at least one result.")
        return limit

    singular_target = re.search(r"\bwhich\s+(?:ward|zone)\b", question_lower)
    singular_entity_phrase = (
        (re.search(r"\bward\b", question_lower) and "wards" not in question_lower)
        or (re.search(r"\bzone\b", question_lower) and "zones" not in question_lower)
    )
    if singular_target:
        return 1
    if ranking_direction and singular_entity_phrase:
        return 1
    return None


def _is_count_of_wards(question_lower: str) -> bool:
    """Distinguish ward counts from a request to total disease case values."""
    return bool(
        re.search(
            r"\b(?:how many|count(?:\s+of)?|number of)\s+(?:(?:high|medium|low)\s+)?(?:risk\s+)?wards\b",
            question_lower,
        )
        or re.search(r"\b(?:count\s+of|number\s+of)\s+wards?\b", question_lower)
    )


def _is_sum_request(question_lower: str) -> bool:
    """Recognize total/sum semantics, including 'how many ... cases' or 'cases ... how many'."""
    if re.search(r"\b(?:total|sum)\b", question_lower):
        return True
    if re.search(r"\b(?:how many|number of|count(?:\s+of)?)\b", question_lower) and re.search(r"\bcases?\b", question_lower):
        return True
    return bool(
        re.search(
            r"\b(?:how many|number of|count(?:\s+of)?)\s+(?:[a-z]+\s+){0,5}cases?\b",
            question_lower,
        )
    )


def _is_average_request(question_lower: str) -> bool:
    return bool(re.search(r"\b(?:average|avg|mean)\b", question_lower))


def _aggregation_alias(column: str, function: str) -> str:
    """Create a stable, explicit output alias for a whitelisted aggregate."""
    disease_aliases = {
        "dengue_cases": "dengue",
        "malaria_cases": "malaria",
        "chikungunya_cases": "chikungunya",
    }
    if function == "SUM" and column in disease_aliases:
        return f"total_{disease_aliases[column]}"
    prefix = "total" if function == "SUM" else "average"
    return f"{prefix}_{column}"


def _aggregate_function_for_metric(column: str) -> str:
    """Case values add over survey records; entomological indices average over them."""
    return "SUM" if column in CASE_COLUMNS else "AVG"


def _aggregate_expression(column: str, function: str) -> str:
    return f"{function}({column}) AS {_aggregation_alias(column, function)}"


def _build_filter_components(intent: StructuredIntent) -> tuple[list[str], tuple]:
    """Build only parameter-bound literal filters; identifiers remain whitelisted constants."""
    conditions: list[str] = []
    params: list[object] = []

    if intent.ward_ids:
        if len(intent.ward_ids) == 1:
            conditions.append("ward_id = ?")
        else:
            placeholders = ", ".join("?" for _ in intent.ward_ids)
            conditions.append(f"ward_id IN ({placeholders})")
        params.extend(intent.ward_ids)

    if intent.zones:
        if len(intent.zones) == 1:
            conditions.append("zone = ?")
        else:
            placeholders = ", ".join("?" for _ in intent.zones)
            conditions.append(f"zone IN ({placeholders})")
        params.extend(intent.zones)

    if intent.month:
        conditions.append("month = ?")
        params.append(intent.month)

    if intent.year:
        conditions.append("year = ?")
        params.append(intent.year)

    if intent.risk_level:
        conditions.append("risk_level = ?")
        params.append(intent.risk_level)

    return conditions, tuple(params)


def _where_clause(intent: StructuredIntent) -> tuple[str, tuple]:
    conditions, params = _build_filter_components(intent)
    return (f" WHERE {' AND '.join(conditions)}" if conditions else ""), params


def _columns_for_sum(intent: StructuredIntent) -> tuple[str, ...]:
    if intent.metric_columns:
        return intent.metric_columns
    if re.search(r"\bcases?\b", intent.normalized_query):
        return CASE_COLUMNS
    raise StructuredIntentError("Total requests must name a supported metric or disease case count.")


def _columns_for_average(intent: StructuredIntent) -> tuple[str, ...]:
    if intent.metric_columns:
        return intent.metric_columns
    raise StructuredIntentError("Average requests must name a supported entomological or disease metric.")


def _is_generic_observation_listing(intent: StructuredIntent) -> bool:
    """Allow broad raw output only when the user explicitly asks for generic dataset records."""
    return bool(
        re.search(
            r"\b(?:hotspots?|statistics|stats|figures|data|surveys?)\b",
            intent.normalized_query,
        )
    )


def _single_ranking_metric(intent: StructuredIntent) -> str:
    """Ranking needs one measure; never discard another explicit measure."""
    if len(intent.metric_columns) == 1:
        return intent.metric_columns[0]
    if len(intent.metric_columns) > 1:
        raise StructuredIntentError("A ranking request must name one metric.")
    if intent.risk_level or "hotspot" in intent.normalized_query or "density" in intent.normalized_query:
        return "breteau_index"
    raise StructuredIntentError("Cannot rank wards without an explicit metric.")


def _ranking_group_columns(intent: StructuredIntent) -> list[str]:
    if intent.ranking_entity == "zone":
        group_columns = ["zone"]
    else:
        group_columns = ["ward_id", "ward_name", "zone"]

    # With a bound risk filter, this remains one row per target and preserves
    # the explicit class in the result for existing risk-list consumers.
    if intent.risk_level:
        group_columns.append("risk_level")
    return group_columns


def _effective_ranking_direction(intent: StructuredIntent) -> str:
    """Explicit ranking word wins; otherwise Low-risk lists ascend and all others descend."""
    return intent.ranking_direction or ("ASC" if intent.risk_level == "Low" else "DESC")


def _build_ranking_query(intent: StructuredIntent) -> tuple[str, tuple]:
    metric_column = _single_ranking_metric(intent)
    function = _aggregate_function_for_metric(metric_column)
    aggregate_alias = _aggregation_alias(metric_column, function)
    direction = _effective_ranking_direction(intent)
    group_columns = _ranking_group_columns(intent)
    where, params = _where_clause(intent)
    limit_clause = f" LIMIT {intent.limit}" if intent.limit is not None else ""
    return (
        f"SELECT {', '.join(group_columns)}, {_aggregate_expression(metric_column, function)} "
        f"FROM hotspots{where} GROUP BY {', '.join(group_columns)} "
        f"ORDER BY {aggregate_alias} {direction}, {group_columns[0]} ASC{limit_clause}",
        params,
    )


def _build_comparison_query(intent: StructuredIntent) -> tuple[str, tuple]:
    """Compare every explicit entity for requested metrics."""
    if intent.ward_ids:
        group_columns = ["ward_id", "ward_name", "zone"]
    elif intent.zones or intent.all_zones:
        group_columns = ["zone"]
    else:
        raise StructuredIntentError("Comparison queries must identify wards or zones.")

    if not intent.metric_columns:
        raise StructuredIntentError(
            "Comparison queries must specify a supported disease case or entomological metric."
        )

    expressions = [
        _aggregate_expression(column, _aggregate_function_for_metric(column))
        for column in intent.metric_columns
    ]

    where, params = _where_clause(intent)
    return (
        f"SELECT {', '.join(group_columns + expressions)} FROM hotspots{where} "
        f"GROUP BY {', '.join(group_columns)} ORDER BY {group_columns[0]} ASC",
        params,
    )


def _build_trend_query(intent: StructuredIntent) -> tuple[str, tuple]:
    if not intent.metric_columns:
        raise StructuredIntentError("Trend queries must name a disease or entomological metric.")
    expressions = [
        _aggregate_expression(column, _aggregate_function_for_metric(column))
        for column in intent.metric_columns
    ]
    where, params = _where_clause(intent)
    return (
        f"SELECT year, month, MIN(survey_date) AS period_start, {', '.join(expressions)} "
        f"FROM hotspots{where} GROUP BY year, month ORDER BY MIN(survey_date) ASC",
        params,
    )


def _raw_listing_columns(intent: StructuredIntent) -> tuple[str, ...]:
    """Metrics a raw observation listing carries — shared so SQL and formatting agree."""
    return intent.metric_columns or ("risk_level", *ENTOMOLOGICAL_COLUMNS, *CASE_COLUMNS)


def _build_raw_query(intent: StructuredIntent) -> tuple[str, tuple]:
    """Return every matching observation when no aggregation was requested."""
    if not intent.metric_columns and not _is_generic_observation_listing(intent):
        raise StructuredIntentError(
            "Cannot safely answer a structured request without a supported metric."
        )
    selected_metrics = _raw_listing_columns(intent)
    columns = ["ward_id", "ward_name", "zone", "survey_date", "month", "year"]
    columns.extend(column for column in selected_metrics if column not in columns)
    where, params = _where_clause(intent)
    return (
        f"SELECT {', '.join(columns)} FROM hotspots{where} "
        "ORDER BY survey_date ASC, ward_id ASC",
        params,
    )


def extract_structured_intent(question: str | NormalizedQuery) -> StructuredIntent:
    """Normalize once and extract a minimal, deterministic structured-query intent."""
    question_lower = normalize_query(question).normalized
    disease_columns = _extract_disease_columns(question_lower)
    entomological_columns = _extract_entomological_columns(question_lower)
    metric_columns = _unique_in_order(list(disease_columns) + list(entomological_columns))
    ward_ids = _extract_ward_ids(question_lower)
    zones = _extract_zones(question_lower)
    _validate_known_zone_scope(question_lower, zones)
    _validate_supported_filters(question_lower)

    risk_level = _requested_risk_level(question_lower, bool(entomological_columns))
    ranking_direction = _ranking_direction(question_lower)
    has_comparison = bool(re.search(r"\b(?:compare|comparison)\b", question_lower))
    has_trend = "trend" in question_lower

    if question_lower.strip() in ("density", "larval density"):
        metric_columns = ("breteau_index",)
        entomological_columns = ("breteau_index",)
        ranking_direction = "DESC"
        operation = "ranking"
    elif _is_count_of_wards(question_lower):
        operation = "count_wards"
    elif has_trend:
        operation = "trend"
    elif has_comparison:
        operation = "comparison"
    elif ranking_direction:
        operation = "ranking"
    elif _is_average_request(question_lower):
        operation = "average"
    elif _is_sum_request(question_lower):
        operation = "sum"
    elif risk_level:
        operation = "risk_list"
    else:
        operation = "raw"

    explicit_ward_target = bool(re.search(r"\bwards?\b", question_lower))
    explicit_zone_target = bool(re.search(r"\bzones?\b", question_lower))
    ranking_entity = "ward"
    if operation in {"ranking", "risk_list"} and explicit_zone_target and not explicit_ward_target and not zones:
        ranking_entity = "zone"
    return StructuredIntent(
        normalized_query=question_lower,
        metric_columns=metric_columns,
        disease_columns=disease_columns,
        entomological_columns=entomological_columns,
        operation=operation,
        ward_ids=ward_ids,
        zones=zones,
        month=_extract_month(question_lower),
        year=_extract_year(question_lower),
        risk_level=risk_level,
        ranking_direction=ranking_direction,
        ranking_entity=ranking_entity,
        limit=_requested_limit(question_lower, ranking_direction),
        all_zones=bool(re.search(r"\ball\s+(?:the\s+)?zones\b", question_lower)),
    )


def map_sql_intent(question: str | NormalizedQuery) -> tuple[str, tuple]:
    """Map deterministic structured intent to parameter-bound SQLite SQL."""
    intent = extract_structured_intent(question)
    where, params = _where_clause(intent)

    if intent.operation == "count_wards":
        return f"SELECT COUNT(DISTINCT ward_id) AS ward_count FROM hotspots{where}", params

    if intent.operation == "sum":
        expressions = [_aggregate_expression(column, "SUM") for column in _columns_for_sum(intent)]
        return f"SELECT {', '.join(expressions)} FROM hotspots{where}", params

    if intent.operation == "average":
        expressions = [_aggregate_expression(column, "AVG") for column in _columns_for_average(intent)]
        return f"SELECT {', '.join(expressions)} FROM hotspots{where}", params

    if intent.operation == "comparison":
        return _build_comparison_query(intent)

    if intent.operation == "trend":
        return _build_trend_query(intent)

    if intent.operation in {"ranking", "risk_list"}:
        return _build_ranking_query(intent)

    return _build_raw_query(intent)


def _compact_sql(fragment: str) -> str:
    """Normalize insignificant whitespace before deterministic SQL shape comparison."""
    compact = re.sub(r"\s+", " ", fragment.lower()).strip()
    return re.sub(r"\s*([(),=])\s*", r"\1", compact)


def _select_segment(sql_lower: str) -> str | None:
    select_match = re.match(r"^select\s+(.+?)\s+from\s+hotspots\b", sql_lower, flags=re.DOTALL)
    return select_match.group(1) if select_match else None


def _where_segment(sql_lower: str) -> str | None:
    where_match = re.search(
        r"\bwhere\b\s+(.+?)(?=\bgroup by\b|\border by\b|\blimit\b|$)",
        sql_lower,
        flags=re.DOTALL,
    )
    return where_match.group(1).strip() if where_match else None


def _group_by_columns(sql_lower: str) -> str | None:
    group_match = re.search(
        r"\bgroup by\b\s+(.+?)(?=\border by\b|\blimit\b|$)",
        sql_lower,
        flags=re.DOTALL,
    )
    return group_match.group(1).strip() if group_match else None


def _has_aggregate(select_segment: str, column: str, function: str) -> bool:
    pattern = rf"\b{function.lower()}\s*\(\s*{re.escape(column.lower())}\s*\)"
    return bool(re.search(pattern, select_segment))


def _projects_plain_columns(select_segment: str, expected_columns: list[str]) -> bool:
    """Require direct projected identifiers, not aliases that merely reuse their names."""
    projected_expressions = {
        expression.strip().lower() for expression in select_segment.split(",")
    }
    return all(column.lower() in projected_expressions for column in expected_columns)


def _validate_expected_filters(intent: StructuredIntent, sql_lower: str, params: tuple) -> str | None:
    """Ensure every requested scope/filter is present exactly once and properly bound."""
    expected_conditions, expected_params = _build_filter_components(intent)
    actual_where = _where_segment(sql_lower)
    expected_where = " AND ".join(expected_conditions)

    if intent.risk_level and "risk_level=?" not in _compact_sql(actual_where or ""):
        return "Query requests risk_level, but SQL does not filter risk_level."
    if _compact_sql(actual_where or "") != _compact_sql(expected_where):
        return "SQL filters do not exactly match the requested entity, time, and risk scope."
    if tuple(params) != expected_params:
        return "Bound SQL parameters do not exactly match the requested scope."
    if expected_conditions and re.search(r"\bor\b", actual_where or ""):
        return "Scoped SQL must not broaden filters with OR conditions."
    return None


def _validate_grouping(sql_lower: str, expected_columns: list[str]) -> str | None:
    group_columns = _group_by_columns(sql_lower)
    if not group_columns:
        return "SQL must group records before returning entity-level aggregates."
    compact_group_columns = _compact_sql(group_columns)
    expected_group_columns = _compact_sql(", ".join(expected_columns))
    if compact_group_columns != expected_group_columns:
        return (
            "SQL grouping must exactly match the requested entity granularity "
            f"({', '.join(expected_columns)})."
        )
    return None


def _validate_ranking(intent: StructuredIntent, sql_lower: str, select_segment: str) -> str | None:
    metric_column = _single_ranking_metric(intent)
    function = _aggregate_function_for_metric(metric_column)
    aggregate_alias = _aggregation_alias(metric_column, function)
    if not _has_aggregate(select_segment, metric_column, function):
        return f"Ranking must aggregate {metric_column} with {function}."

    grouping_error = _validate_grouping(sql_lower, _ranking_group_columns(intent))
    if grouping_error:
        return grouping_error
    if not _projects_plain_columns(select_segment, _ranking_group_columns(intent)):
        return "Ranking SQL must project the ranked entity identifiers."

    expected_direction = _effective_ranking_direction(intent)
    expected_order = rf"\border by\s+{re.escape(aggregate_alias.lower())}\s+{expected_direction.lower()}\b"
    if not re.search(expected_order, sql_lower):
        return "SQL ranking does not order by the requested aggregate and direction."

    if re.search(r"\boffset\b", sql_lower):
        return "SQL ranking must not skip higher-ranked results with OFFSET."
    if intent.limit is not None:
        if not re.search(rf"\blimit\s+{intent.limit}\s*$", sql_lower):
            return "SQL ranking does not honor the requested result count."
    elif re.search(r"\blimit\b", sql_lower):
        return "SQL applies an unrequested result limit."
    return None


def validate_sql_intent(
    question: str | NormalizedQuery, sql: str, params: tuple
) -> tuple[bool, str | None]:
    """Fail closed unless emitted SQL preserves metric, operation, scope, and ordering intent."""
    try:
        intent = extract_structured_intent(question)
    except StructuredIntentError as error:
        return False, str(error)

    sql_lower = sql.strip().lower()
    if not sql_lower.startswith("select ") or " from hotspots" not in sql_lower:
        return False, "Structured SQL must be a SELECT from the hotspots table."
    if ";" in sql_lower or "--" in sql_lower:
        return False, "Structured SQL must contain one parameter-bound SELECT statement."
    if re.search(r"\boffset\b", sql_lower):
        return False, "Structured SQL does not support result offsets."

    select_segment = _select_segment(sql_lower)
    if not select_segment:
        return False, "Structured SQL has an unsupported SELECT shape."

    filter_error = _validate_expected_filters(intent, sql_lower, params)
    if filter_error:
        return False, filter_error

    if intent.operation == "count_wards":
        if not re.search(r"\bcount\s*\(\s*distinct\s+ward_id\s*\)", select_segment):
            return False, "A ward-count request must use COUNT(DISTINCT ward_id)."
        if re.search(r"\bgroup by\b|\border by\b|\blimit\b", sql_lower):
            return False, "A ward-count request must return one numeric aggregate, not a list."
        return True, None

    if intent.operation == "sum":
        try:
            expected_columns = _columns_for_sum(intent)
        except StructuredIntentError as error:
            return False, str(error)
        for metric_column in expected_columns:
            if not _has_aggregate(select_segment, metric_column, "SUM"):
                return False, f"Total request must use SUM({metric_column})."
        if re.search(r"\bgroup by\b|\blimit\b", sql_lower):
            return False, "A total request must return one aggregate, not grouped or limited rows."
        return True, None

    if intent.operation == "average":
        try:
            expected_columns = _columns_for_average(intent)
        except StructuredIntentError as error:
            return False, str(error)
        for metric_column in expected_columns:
            if not _has_aggregate(select_segment, metric_column, "AVG"):
                return False, f"Average request must use AVG({metric_column})."
        if re.search(r"\bgroup by\b|\blimit\b", sql_lower):
            return False, "An average request must return one aggregate, not grouped or limited rows."
        return True, None

    if intent.operation == "comparison":
        if not intent.metric_columns:
            return False, "Comparison queries must specify a supported metric."
        expected_metrics = intent.metric_columns
        for metric_column in expected_metrics:
            function = _aggregate_function_for_metric(metric_column)
            if not _has_aggregate(select_segment, metric_column, function):
                return False, f"Comparison does not aggregate requested metric {metric_column}."
        expected_grouping = (
            ["ward_id", "ward_name", "zone"] if intent.ward_ids else ["zone"]
        )
        grouping_error = _validate_grouping(sql_lower, expected_grouping)
        if grouping_error:
            return False, grouping_error
        if not _projects_plain_columns(select_segment, expected_grouping):
            return False, "Comparison SQL must project every requested entity identifier."
        if re.search(r"\blimit\b", sql_lower):
            return False, "Comparison SQL must not silently limit requested entities."
        return True, None

    if intent.operation == "trend":
        for metric_column in intent.metric_columns:
            function = _aggregate_function_for_metric(metric_column)
            if not _has_aggregate(select_segment, metric_column, function):
                return False, f"Trend must aggregate {metric_column} with {function}."
        grouping_error = _validate_grouping(sql_lower, ["year", "month"])
        if grouping_error:
            return False, grouping_error
        if not _projects_plain_columns(select_segment, ["year", "month"]):
            return False, "Trend SQL must project the year and month labels."
        if not re.search(r"\border by\s+min\s*\(\s*survey_date\s*\)\s+asc\b", sql_lower):
            return False, "Monthly trends must order chronologically by survey_date."
        if re.search(r"\blimit\b", sql_lower):
            return False, "Monthly trends must not silently limit chronological periods."
        return True, None

    if intent.operation in {"ranking", "risk_list"}:
        try:
            ranking_error = _validate_ranking(intent, sql_lower, select_segment)
        except StructuredIntentError as error:
            return False, str(error)
        return (False, ranking_error) if ranking_error else (True, None)

    # No aggregation was requested. Require observations, not a hidden summary
    # or a truncating LIMIT, while preserving all explicitly named metrics.
    if not intent.metric_columns and not _is_generic_observation_listing(intent):
        return False, "Raw structured SQL requires a supported metric or explicit generic data listing."
    if not _projects_plain_columns(select_segment, list(intent.metric_columns)):
        return False, "Raw observation SQL does not project the requested metric directly."
    if re.search(r"\b(?:sum|avg|count|min|max)\s*\(", select_segment):
        return False, "Raw observation request must not be converted into an aggregate."
    if re.search(r"\bgroup by\b|\blimit\b", sql_lower):
        return False, "Raw observation request must not be grouped or silently limited."
    return True, None


def _prepare_structured_data_context(records: list[dict], norm_obj: Any) -> list[dict]:
    """Ensure intent scope metadata is explicitly represented in data records for LLM context grounding."""
    if not records:
        return records
    try:
        intent = extract_structured_intent(norm_obj)
    except Exception:
        return records

    enriched = []
    for rec in records:
        r = dict(rec)
        if intent.ward_ids and "ward_id" not in r:
            r["ward_id"] = intent.ward_ids[0] if len(intent.ward_ids) == 1 else list(intent.ward_ids)
        if intent.zones and "zone" not in r:
            r["zone"] = intent.zones[0] if len(intent.zones) == 1 else list(intent.zones)
        if intent.month and "month" not in r:
            r["month"] = intent.month
        if intent.year and "year" not in r:
            r["year"] = intent.year
        enriched.append(r)
    return enriched


def _format_scope_label(intent: StructuredIntent) -> str:
    """Build a human-readable scope label from the structured intent."""
    parts = []
    if intent.ward_ids:
        if len(intent.ward_ids) == 1:
            parts.append(f"Ward {intent.ward_ids[0]}")
        else:
            parts.append("Wards " + ", ".join(str(w) for w in intent.ward_ids))
    if intent.zones:
        parts.append(", ".join(intent.zones))
    if intent.month:
        parts.append(intent.month)
    if intent.year:
        parts.append(str(intent.year))
    if intent.risk_level:
        parts.append(f"{intent.risk_level} risk")
    return " in ".join(parts[:1] + [", ".join(parts[1:])]) if len(parts) > 1 else (parts[0] if parts else "Nashik")


def _metric_display_name(column: str) -> str:
    """Convert a DB column name to a human-readable metric label."""
    display_names = {
        "dengue_cases": "dengue cases",
        "malaria_cases": "malaria cases",
        "chikungunya_cases": "chikungunya cases",
        "breteau_index": "Breteau Index",
        "house_index": "House Index",
        "container_index": "Container Index",
        "pupal_index": "Pupal Index",
    }
    return display_names.get(column, column.replace("_", " "))


# A hybrid prompt has to leave room for the guidance chunks, so the deterministic
# section lists at most this many records and states how many it elided.
MAX_LISTED_RECORDS = 8


def _format_metric_value(value: object) -> str:
    """Render one DB value exactly — no rounding, no unit conversion, no derivation."""
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.2f}"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{int(value):,}"
    return str(value)


def _row_metric_pairs(row: dict, columns: tuple[str, ...]) -> str:
    """Read requested metrics straight off one row: aggregate alias first, then plain column."""
    pairs = []
    for column in columns:
        alias = _aggregation_alias(column, _aggregate_function_for_metric(column))
        value = row[alias] if alias in row else row.get(column)
        if value is None:
            continue
        pairs.append(f"{_metric_display_name(column)} = {_format_metric_value(value)}")
    return ", ".join(pairs)


def _bounded_record_lines(lines: list[str]) -> str:
    """Keep the first and last records verbatim and say plainly how many were dropped."""
    if len(lines) <= MAX_LISTED_RECORDS:
        kept = lines
    else:
        head = MAX_LISTED_RECORDS // 2
        kept = (
            lines[:head]
            + [f"... {len(lines) - MAX_LISTED_RECORDS} further records not listed ..."]
            + lines[len(lines) - (MAX_LISTED_RECORDS - head):]
        )
    return "\n".join(f"- {line}" for line in kept)


def _row_entity_label(row: dict) -> str:
    """Name the row's entity from whatever identifiers the projection actually carries."""
    # ward_name already reads "Ward 3 (Nimani)", so prefixing the id would double it.
    ward_name = row.get("ward_name")
    if ward_name and not isinstance(ward_name, list):
        return str(ward_name)
    ward_id = row.get("ward_id")
    if ward_id is not None and not isinstance(ward_id, list):
        return f"Ward {ward_id}"
    zone = row.get("zone")
    if zone and not isinstance(zone, list):
        return str(zone)
    return "Record"


def _label_structured_answer(answer: str | None, provenance: Optional[dict]) -> str | None:
    """Attach immutable server-authored provenance to deterministic SQL prose."""
    if answer and provenance is not None and is_synthetic_structured_provenance(provenance):
        return f"{SYNTHETIC_DEMO_ANSWER_NOTICE}\n\n{answer}"
    return answer


def _format_structured_answer(
    records: list[dict],
    norm_obj: Any,
    question: str,
    structured_provenance: Optional[dict] = None,
) -> str | None:
    """
    Construct a deterministic, fact-complete answer string from DB records.

    Returns a natural-language answer that includes all critical facts (numeric values,
    ward/zone entities, metric names) from the validated DB result. Returns None if
    the records are too complex for deterministic formatting (e.g., raw observation lists).

    The LLM is NOT used for calculation or fact generation — this function uses only
    the validated DB results and the extracted structured intent.
    """
    if not records:
        return None

    try:
        intent = extract_structured_intent(norm_obj)
    except Exception:
        return None

    scope_label = _format_scope_label(intent)

    # ── SUM / Average aggregation with single result row ──
    if intent.operation in ("sum", "average") and len(records) == 1:
        row = records[0]
        op_word = "total" if intent.operation == "sum" else "average"
        parts = []
        for col in intent.metric_columns:
            alias = _aggregation_alias(col, "SUM" if intent.operation == "sum" else "AVG")
            value = row.get(alias)
            if value is None:
                continue
            formatted_val = f"{value:,.2f}" if isinstance(value, float) and not value.is_integer() else f"{int(value):,}"
            parts.append(f"the {op_word} {_metric_display_name(col)} is **{formatted_val}**")
        if parts:
            return _label_structured_answer(
                f"In {scope_label}, {'; '.join(parts)}.", structured_provenance
            )

    # ── COUNT(DISTINCT ward_id) ──
    if intent.operation == "count_wards" and len(records) == 1:
        row = records[0]
        count_val = row.get("ward_count")
        if count_val is not None:
            return _label_structured_answer(
                f"There are {int(count_val)} wards in {scope_label}.",
                structured_provenance,
            )

    # ── Ranking / Risk list ──
    if intent.operation in ("ranking", "risk_list") and records:
        metric_col = _single_ranking_metric(intent)
        function = _aggregate_function_for_metric(metric_col)
        alias = _aggregation_alias(metric_col, function)
        lines = []
        for i, row in enumerate(records, 1):
            ward_id = row.get("ward_id", "")
            ward_name = row.get("ward_name", "")
            zone = row.get("zone", "")
            value = row.get(alias, "")
            risk = row.get("risk_level", "")
            if ward_id:
                entity = f"Ward {ward_id} ({ward_name}, {zone})"
            elif zone:
                entity = zone
            else:
                entity = f"Row {i}"
            formatted_val = f"{value:,.2f}" if isinstance(value, float) and not float(value).is_integer() else f"{int(value):,}" if isinstance(value, (int, float)) else str(value)
            risk_label = f" [{risk} risk]" if risk else ""
            lines.append(f"{i}. {entity}{risk_label}: {_metric_display_name(metric_col)} = {formatted_val}")
        header = f"{'Top' if _effective_ranking_direction(intent) == 'DESC' else 'Bottom'} {_metric_display_name(metric_col)} in {scope_label}:"
        return _label_structured_answer(
            f"{header}\n" + "\n".join(lines), structured_provenance
        )

    # ── Comparison ──
    if intent.operation == "comparison" and records:
        parts = []
        for row in records:
            if "ward_id" in row:
                entity = f"Ward {row['ward_id']} ({row.get('ward_name', '')})"
            elif "zone" in row:
                entity = row["zone"]
            else:
                continue
            metrics_parts = []
            for col in intent.metric_columns:
                alias = _aggregation_alias(col, _aggregate_function_for_metric(col))
                value = row.get(alias, "N/A")
                formatted_val = f"{value:,.2f}" if isinstance(value, float) and not float(value).is_integer() else f"{int(value):,}" if isinstance(value, (int, float)) else str(value)
                metrics_parts.append(f"{_metric_display_name(col)} = {formatted_val}")
            parts.append(f"{entity}: {', '.join(metrics_parts)}")
        return _label_structured_answer(
            "Comparison:\n" + "\n".join(f"- {p}" for p in parts),
            structured_provenance,
        )

    # ── Trend: one row per period, already ordered chronologically by the SQL ──
    if intent.operation == "trend" and records:
        lines = []
        for row in records:
            period = " ".join(
                str(row[key]) for key in ("month", "year") if row.get(key) is not None
            ).strip() or str(row.get("period_start", ""))
            pairs = _row_metric_pairs(row, intent.metric_columns)
            if period and pairs:
                lines.append(f"{period}: {pairs}")
        if lines:
            header = f"{scope_label} by period ({len(lines)} periods recorded):"
            return _label_structured_answer(
                f"{header}\n{_bounded_record_lines(lines)}", structured_provenance
            )

    # ── Raw observation listing: no aggregation was requested, so none is applied ──
    if intent.operation == "raw" and records:
        columns = _raw_listing_columns(intent)
        lines = []
        for row in records:
            pairs = _row_metric_pairs(row, columns)
            if not pairs:
                continue
            survey_date = row.get("survey_date")
            date_part = f", {survey_date}" if survey_date else ""
            lines.append(f"{_row_entity_label(row)}{date_part}: {pairs}")
        if lines:
            record_word = "record" if len(lines) == 1 else "records"
            header = f"{scope_label}: {len(lines)} matching survey {record_word}."
            return _label_structured_answer(
                f"{header}\n{_bounded_record_lines(lines)}", structured_provenance
            )

    return None


def _contains_knowledge_signal(text: str) -> bool:
    """True when the text carries one of the router's existing knowledge signals."""
    lowered = text.lower()
    return any(signal in lowered for signal in KNOWLEDGE_SIGNALS)


def _hybrid_rag_clause(query: str) -> str | None:
    """Phase 5.4.4: the knowledge-serving clause of a compound hybrid question.

    A hybrid question carries two intents ("dengue case count in Panchavati" AND
    "outbreak response SOP") but retrieval pools them into one vector. For GOLD-H02 the
    structured clause dominates and the expected SOP falls to dense rank 126, while the
    knowledge clause alone puts it at rank 1.

    Splits on coordinating conjunctions and keeps the clauses carrying a KNOWLEDGE_SIGNAL
    — the router's existing vocabulary, no new terms. Returns None whenever the split is
    not clearly informative (single clause, no knowledge clause, every clause qualifies,
    or the result reproduces the input) so the caller keeps single-pass retrieval.

    This clause supplements the full query; Phase 5.4.2 measured that *replacing* the
    full query with it loses H01/H03/H04 entirely.
    """
    if not query or not query.strip():
        return None
    parts = [part.strip() for part in re.split(r"\s+and\s+|\s*;\s*", query) if part.strip()]
    if len(parts) < 2:
        return None
    knowledge_parts = [part for part in parts if _contains_knowledge_signal(part)]
    if not knowledge_parts or len(knowledge_parts) == len(parts):
        return None
    clause = " and ".join(knowledge_parts).strip()
    if not clause or clause.lower() == query.strip().lower():
        return None
    return clause


def _union_candidates(primary: list, secondary: list) -> list:
    """Full-query candidates first, then knowledge-clause candidates not already present.

    Ordering is deterministic: each pool keeps its own RRF order, and the full query
    retains priority. Identity is `document_identity` — the same source+chunk identity
    the retrieval stages already use, so distinct chunks of one document stay distinct.

    This is a pool union, NOT cross-query RRF: each pass computes its own RRF internally
    and no score is combined across passes.
    """
    combined = []
    seen = set()
    for doc in list(primary) + list(secondary):
        identity = document_identity(doc)
        if identity not in seen:
            seen.add(identity)
            combined.append(doc)
    return combined


def _entity_mentioned(answer_lower: str, entity: str) -> bool:
    """
    True when the answer names the entity in English or in a localized spelling.

    A correct Marathi answer says "पंचवटी", never "Panchavati", so a Latin-only
    substring test read it as a missing entity and replaced the whole answer with
    the English deterministic section. Localized spellings come from the existing
    Devanagari domain map — no new vocabulary is introduced here.
    """
    if entity.lower() in answer_lower:
        return True
    return any(form in answer_lower for form in localized_entity_forms(entity))


def _ensure_structured_facts(
    llm_answer: str,
    deterministic_answer: str | None,
    records: list[dict],
    norm_obj: Any,
    *,
    strict_numeric_fidelity: bool = False,
    structured_provenance: Optional[dict] = None,
) -> str:
    """
    Validate the LLM-generated answer contains all critical structured facts.

    If the LLM output omits critical numeric values or entity names that exist
    in the DB records, fall back to the deterministic answer. This ensures
    field workers always see correct ward/zone/metric data regardless of
    LLM generation quality.

    All numeric values originate from the validated DB result — never from
    the LLM or any calculation in this function.
    """
    if not deterministic_answer:
        return llm_answer

    if structured_provenance is not None and is_synthetic_structured_provenance(structured_provenance):
        # The exact server-authored notice is part of the structured fact contract.
        # Missing, moved, or rewritten provenance falls back to deterministic prose.
        if not (llm_answer or "").startswith(SYNTHETIC_DEMO_ANSWER_NOTICE):
            return deterministic_answer
        remainder = (llm_answer or "")[len(SYNTHETIC_DEMO_ANSWER_NOTICE):]
        contradictory_authority = re.search(
            r"\b(?:current|official)\b.{0,32}\bNMC\b|"
            r"\bNMC\b.{0,32}\b(?:current|official|reports?|confirms?)\b",
            remainder,
            re.IGNORECASE,
        )
        if contradictory_authority:
            return deterministic_answer

    try:
        intent = extract_structured_intent(norm_obj)
    except Exception:
        return llm_answer

    # Devanagari digits are folded so ward numbers match however they were written.
    answer_lower = convert_devanagari_digits(llm_answer).lower()

    # Every deterministic number must survive byte-for-value (commas are only
    # display separators). Structured-only answers may not introduce any other
    # number; hybrid guidance may contain additional numbers grounded in chunks.
    def numeric_tokens(value: str) -> set[str]:
        converted = convert_devanagari_digits(value or "")
        converted = re.sub(r"(?m)^\s*\d+[.)]\s+", "", converted)
        return {
            token.replace(",", "")
            for token in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", converted)
        }

    if strict_numeric_fidelity:
        required_numbers = numeric_tokens(deterministic_answer)
        answer_numbers = numeric_tokens(llm_answer)
        if required_numbers != answer_numbers:
            return deterministic_answer

        deterministic_lower = deterministic_answer.casefold()
        allowed_zones = {
            str(row.get("zone")).casefold()
            for row in records
            if isinstance(row.get("zone"), str) and row.get("zone")
        }
        for zone_phrase, canonical_zone in ZONE_NAMES:
            canonical = canonical_zone.casefold()
            mentioned = zone_phrase.casefold() in answer_lower or any(
                form in answer_lower for form in localized_entity_forms(canonical_zone)
            )
            if mentioned and canonical not in allowed_zones:
                return deterministic_answer

        for row in records:
            ward_name = row.get("ward_name")
            if (
                isinstance(ward_name, str)
                and ward_name.casefold() in deterministic_lower
                and ward_name.casefold() not in answer_lower
            ):
                return deterministic_answer
            zone = row.get("zone")
            if (
                isinstance(zone, str)
                and zone.casefold() in deterministic_lower
                and not _entity_mentioned(answer_lower, zone)
            ):
                return deterministic_answer
            for key, value in row.items():
                if key in {"zone", "ward_name"} or not isinstance(value, str):
                    continue
                normalized_value = value.strip().casefold()
                if (
                    len(normalized_value) >= 2
                    and normalized_value in deterministic_lower
                    and normalized_value not in answer_lower
                ):
                    return deterministic_answer

        status_fields = ("risk_level", "status", "candidate_status", "verification_status")
        allowed_statuses = {
            str(row.get(key)).replace("_", " ").casefold()
            for row in records
            for key in status_fields
            if isinstance(row.get(key), str) and row.get(key)
        }
        known_statuses = {
            "high", "medium", "low", "pending verification", "verified", "rejected",
            "needs inspection", "duplicate", "dismissed", "accepted",
        }
        mentioned_statuses = {
            status
            for status in known_statuses
            if re.search(rf"\b{re.escape(status)}\b", answer_lower)
        }
        if mentioned_statuses - allowed_statuses:
            return deterministic_answer

    # Check: do critical entity identifiers appear in the LLM answer?
    entities_present = True
    if intent.ward_ids:
        for wid in intent.ward_ids:
            if str(wid) not in answer_lower and f"ward {wid}" not in answer_lower:
                entities_present = False
                break
    if entities_present and intent.zones:
        for zone in intent.zones:
            if not _entity_mentioned(answer_lower, zone):
                entities_present = False
                break

    # Check: do critical numeric values appear in the LLM answer?
    values_present = True
    if records and intent.operation in ("sum", "average", "count_wards") and len(records) == 1:
        row = records[0]
        for col in intent.metric_columns:
            alias = _aggregation_alias(col, "SUM" if intent.operation == "sum" else "AVG" if intent.operation == "average" else "COUNT")
            value = row.get(alias)
            if value is not None:
                # Check if the numeric value appears in the answer
                str_val = str(int(value)) if isinstance(value, (int, float)) and (isinstance(value, int) or value.is_integer()) else str(value)
                if str_val not in answer_lower:
                    values_present = False
                    break

    if not entities_present or not values_present:
        return deterministic_answer

    return llm_answer


class RAGPipeline:
    """
    Integrated End-to-End Mosquito Surveillance & Vector Control Pipeline.
    Supports Conversational, General, RAG, Structured DB, and Hybrid queries.
    """

    def __init__(self, *, hotspot_provider=None, text_generator=None, vectorstore=None):
        self.hotspot_provider = hotspot_provider
        print("=" * 60)
        print("  Mosquito RAG Nashik — Grounded Orchestration Pipeline")
        print("=" * 60)
        print("\nInitializing pipeline components...")

        t0 = time.time()
        self.system_intent_classifier = SystemIntentClassifier()
        self.system_response_generator = SystemResponseGenerator()
        print("  [0/6] System Intent Layer loaded.")

        self.router = route_query
        print("  [1/6] Query Router loaded.")

        self.structured_engine = StructuredDataEngine()
        print("  [2/6] Structured Data Engine loaded (SQLite hotspots.db).")

        self.vectorstore = vectorstore if vectorstore is not None else get_vectorstore()
        backend_name = getattr(self.vectorstore, "backend_name", type(self.vectorstore).__name__)
        print(f"  [3/6] Vector store loaded ({backend_name}).")

        self.hybrid_retriever = HybridRetriever(vectorstore=self.vectorstore)
        self.reranker = CrossEncoderReranker()
        # HybridRetriever already materializes the corpus for BM25. Reuse those
        # Document instances here so parent-child indexing does not fetch and
        # retain a second full corpus in memory.
        self.parent_child = ParentChildRetriever(
            vectorstore=self.vectorstore,
            documents=self.hybrid_retriever.documents,
        )
        print("  [4/6] Hybrid Retriever + Reranker + Context Expander loaded.")

        self.prompt_builder = PromptBuilder()
        self.llm = text_generator if text_generator is not None else create_text_generator()
        self.formatter = AnswerFormatter()
        self.cost_tracker = CostTracker()
        print("  [5/6] Prompt Builder + Answer Formatter + Cost Tracker loaded.")

        if self.llm.is_available():
            print(f"  [6/6] Text client configured (model: {self.llm.model}).")
        else:
            print("  [6/6] WARNING: Text generation unavailable.")

        # ── Capability Routing & Orchestration Layer (Task 5) ──
        self._init_orchestrator()

        init_time = (time.time() - t0) * 1000
        print(f"\nPipeline initialized in {init_time:.0f} ms.")
        print("-" * 60)

    def _init_orchestrator(self) -> None:
        """Initialize deterministic router, orchestrator, and statically registered capability handlers."""
        from src.capability_routing import CapabilityRouter
        from src.capability_orchestrator import CapabilityOrchestrator
        from src.capability_registry import Capability
        from src.capability_handlers import (
            ConversationalHandler,
            GeneralHandler,
            SystemInfoHandler,
            StructuredSQLHandler,
            RAGHandler,
            HybridHandler,
        )

        cap_router = getattr(self, "capability_router", None)
        if cap_router is None:
            cap_router = CapabilityRouter()
            if hasattr(self, "system_intent_classifier"):
                cap_router.system_intent_classifier = self.system_intent_classifier
            self.capability_router = cap_router

        self.orchestrator = CapabilityOrchestrator()
        self.orchestrator.register_handler(
            Capability.CONVERSATIONAL,
            ConversationalHandler(),
        )
        self.orchestrator.register_handler(
            Capability.GENERAL,
            GeneralHandler(
                prompt_builder=getattr(self, "prompt_builder", None),
                llm=getattr(self, "llm", None),
                cost_tracker=getattr(self, "cost_tracker", None),
            ),
        )
        self.orchestrator.register_handler(
            Capability.SYSTEM_INFO,
            SystemInfoHandler(getattr(self, "system_response_generator", None)),
        )
        self.orchestrator.register_handler(
            Capability.STRUCTURED_SQL,
            StructuredSQLHandler(
                structured_engine=getattr(self, "structured_engine", None),
                hotspot_provider=getattr(self, "hotspot_provider", None),
                prompt_builder=getattr(self, "prompt_builder", None),
                llm=getattr(self, "llm", None),
                cost_tracker=getattr(self, "cost_tracker", None),
            ),
        )
        self.orchestrator.register_handler(
            Capability.RAG,
            RAGHandler(
                hybrid_retriever=getattr(self, "hybrid_retriever", None),
                reranker=getattr(self, "reranker", None),
                parent_child=getattr(self, "parent_child", None),
                prompt_builder=getattr(self, "prompt_builder", None),
                llm=getattr(self, "llm", None),
                cost_tracker=getattr(self, "cost_tracker", None),
            ),
        )
        self.orchestrator.register_handler(
            Capability.HYBRID_RAG_SQL,
            HybridHandler(
                structured_engine=getattr(self, "structured_engine", None),
                hotspot_provider=getattr(self, "hotspot_provider", None),
                hybrid_retriever=getattr(self, "hybrid_retriever", None),
                reranker=getattr(self, "reranker", None),
                parent_child=getattr(self, "parent_child", None),
                prompt_builder=getattr(self, "prompt_builder", None),
                llm=getattr(self, "llm", None),
                cost_tracker=getattr(self, "cost_tracker", None),
            ),
        )

    def answer(
        self,
        question: str,
        language: str = "auto",
        request_id: Optional[str] = None,
        _retrieval_diagnostics: Optional[dict] = None,
        user_context: Optional[object] = None,
    ) -> dict:
        """
        Execute the integrated pipeline according to query router decision.

        Parameters
        ----------
        user_context : UserContext, optional
            Server-derived user identity for authorization-aware retrieval.
            When provided, corpus access policy is enforced: only documents
            the user is authorized to access will be retrieved.  When ``None``,
            ``ANONYMOUS_USER`` (community role) is used as the default,
            preserving existing public behavior.
        """
        total_start = time.time()
        req_id = request_id or str(uuid.uuid4())

        # ── Language Detection & Translation Layer ──
        with request_timing.span("language_normalization"):
            if not language or language == "auto":
                lang = detect_language(question)
            else:
                lang = language.lower()

            from src.application_help import (classify_application_help,
                                              is_application_action_request)
            from src.capability_routing import is_unserved_current_or_local_question
            # The help classifier understands EN/HI/MR directly. Translating a
            # product-help question with Ollama would add latency before routing.
            # Unserved live/local facts are also classified from the original
            # text, so translation cannot turn them into model-only questions.
            search_q = (question if (classify_application_help(question) or
                                     is_application_action_request(question) or
                                     is_unserved_current_or_local_question(question)) else
                        translate_query_to_english(question, lang, llm=self.llm))
            norm_obj = normalize_query(search_q)
            normalized_q = norm_obj.normalized or search_q

        # ── Authorization Context ──
        # Resolve effective user for corpus access policy.  Default to
        # ANONYMOUS_USER (community role) when no context is provided,
        # preserving existing public behavior.
        effective_user = user_context if user_context is not None else ANONYMOUS_USER

        # ── Capability Routing & Orchestration Layer (Task 5) ──
        if getattr(self, "orchestrator", None) is None or getattr(self, "capability_router", None) is None:
            self._init_orchestrator()

        with request_timing.span("routing"):
            routing_decision = self.capability_router.authorize_and_route(
                norm_obj, execution_boundary="citizen_ask"
            )
        trace = request_timing.current()
        if trace is not None:
            trace.route = routing_decision.capability.value

        from src.capability_contracts import CapabilityRequest

        cap_request = CapabilityRequest(
            capability=routing_decision.capability,
            intent=routing_decision.intent,
            user_context=effective_user,
            raw_query=question,
            search_query=search_q,
            language=lang,
            request_id=req_id,
            normalized_query=norm_obj,
            diagnostics=_retrieval_diagnostics,
            metadata={
                "start_time": total_start,
                "routing_decision": routing_decision,
            },
        )

        cap_result = self.orchestrator.execute(cap_request)
        payload = cap_result.response_payload

        # ── Task 8: Integration Boundary & Evidence Surface ──
        # 1. Deterministic canonical capability exposure
        payload["capability"] = cap_result.capability.value
        if not getattr(cap_result, "success", True) and getattr(cap_result, "error_type", None) in ("retrieval_failed", "llm_unavailable"):
            # Machine-readable failure code; the API maps it to an HTTP status.
            payload.setdefault("metadata", {})["error_type"] = cap_result.error_type

        # 2. Server-side authorization-aware evidence filtering before crossing boundary
        from src.auth import DataClassification, Role
        from src.evidence import CapabilityExecutionContext, EvidenceCollection, max_classification_for_role
        from src.response_formatter import sanitize_answer_text

        if cap_result.evidence:
            exec_ctx = cap_request.metadata.get("execution_context")
            if exec_ctx is None:
                exec_ctx = CapabilityExecutionContext(
                    request_id=req_id,
                    capability=cap_result.capability,
                    intent=routing_decision.intent,
                    user_context=effective_user,
                    policy_decision=None,
                )
            raw_collection = EvidenceCollection(
                execution_context=exec_ctx,
                evidence_items=cap_result.evidence,
            )
            # Map caller role to maximum allowed classification level. Shared with the
            # workflow evidence surface so this mapping has a single source of truth.
            role_max = max_classification_for_role(getattr(effective_user, "role", None))

            filtered_collection = raw_collection.filter_by_classification(role_max)
            payload["evidence"] = [e.to_dict() for e in filtered_collection.evidence_items]
        else:
            payload["evidence"] = []

        # 3. Clean backend answer text of internal fallback artifacts
        if "answer" in payload:
            payload["answer"] = sanitize_answer_text(payload["answer"])
            from src.localized_answers import localize_boundary_message
            presentation_meta = dict(payload.get("metadata") or {})
            presentation_meta["language"] = lang
            payload["answer"] = localize_boundary_message(payload["answer"], presentation_meta)

        return payload

    def answer_with_retrieval_diagnostics(
        self,
        question: str,
        language: str = "auto",
        request_id: Optional[str] = None,
        user_context: Optional[object] = None,
    ) -> tuple[dict, Optional[dict]]:
        """Evaluation-only entry point; diagnostics never enter the response schema."""
        diagnostics: dict = {}
        response = self.answer(
            question,
            language=language,
            request_id=request_id,
            _retrieval_diagnostics=diagnostics,
            user_context=user_context,
        )
        return response, diagnostics or None


def main():
    pipeline = RAGPipeline()
    cli_formatter = ResponseFormatter()
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
        result = pipeline.answer(question)
        print(cli_formatter.format_cli(result))
    else:
        print("\nInteractive Mode — type your question or 'q' to quit.\n")
        while True:
            try:
                question = input("Question: ").strip()
                if not question or question.lower() in ("q", "quit", "exit"):
                    print("Exiting.")
                    break
                result = pipeline.answer(question)
                print(cli_formatter.format_cli(result))
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                break


if __name__ == "__main__":
    main()
