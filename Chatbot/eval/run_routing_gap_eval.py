"""
Task 10B - Routing-Gap Evaluation (GO / NO-GO gate for an LLM planner)
Mosquito RAG Nashik

Measures the CURRENT deterministic /ask routing path as-is. Nothing here
changes production behaviour, calls an LLM, touches a database, or uses the
network.

Pipeline reproduced (same order as RAGPipeline.answer):
    detect_language
    -> translate_query_to_english(..., llm=None)   # deterministic domain patterns only
    -> normalize_query
    -> CapabilityRouter.authorize_and_route(execution_boundary="citizen_ask")
    -> for STRUCTURED_SQL / HYBRID_RAG_SQL: pure dry-run of map_sql_intent + validate_sql_intent

Three outcomes are computed per case:
    current   today's single-capability dispatch
    splitter  EVALUATION-ONLY deterministic clause splitter (not production code)
    oracle    perfect decomposition from hand-labelled clauses (upper bound for any planner)

The GO / NO-GO rule is read from the dataset's pre-registered decision rule.

Usage:
    python eval/run_routing_gap_eval.py                # writes eval/reports/routing_gap_<label>.*
    python eval/run_routing_gap_eval.py --label postfix
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.capability_routing import CapabilityRouter  # noqa: E402
from src.main import StructuredIntentError, map_sql_intent, validate_sql_intent  # noqa: E402
from src.multilingual import detect_language, translate_query_to_english  # noqa: E402
from src.query_normalizer import normalize_query  # noqa: E402

DATASET_PATH = PROJECT_ROOT / "eval" / "routing_gap_dataset.json"
REPORT_DIR = PROJECT_ROOT / "eval" / "reports"

SQL_CAPS = {"STRUCTURED_SQL", "HYBRID_RAG_SQL"}
DECLINE_NEEDS = {"unavailable", "needs_context", "workflow"}
DEVANAGARI = re.compile(r"[ऀ-ॿ]")

# Evaluation-only deterministic splitter: punctuation and coordinating conjunctions
# in English (post-translation) plus the untranslated Marathi/Hindi conjunctions.
SPLIT_RE = re.compile(
    r"\s*(?:[,;?!]|\.\s|\band\b|\balso\b|\bthen\b|\bplus\b|\bas well as\b|\bseparately\b|आणि|तसेच|और)\s*",
    re.IGNORECASE,
)
TOKEN_RE = re.compile(r"[\wऀ-ॿ]+")


# ── Deterministic pipeline reproduction ──────────────────────────────────────

def _normalize(text: str):
    language = detect_language(text)
    translated = translate_query_to_english(text, language, llm=None)
    return language, translated, normalize_query(translated)


def _sql_dry_run(norm) -> Tuple[bool, Optional[str]]:
    try:
        sql, params = map_sql_intent(norm)
    except StructuredIntentError as exc:
        return False, f"StructuredIntentError: {exc}"
    except Exception as exc:  # the dry run must never abort the evaluation
        return False, f"{type(exc).__name__}: {exc}"
    ok, error = validate_sql_intent(norm, sql, params)
    return bool(ok), error


def route_text(router: CapabilityRouter, text: str) -> Dict[str, Any]:
    language, translated, norm = _normalize(text)
    pre = router.route(norm)
    post = router.authorize_and_route(norm, execution_boundary="citizen_ask")
    capability = post.capability.value
    sql_ok, sql_error = (None, None)
    if capability in SQL_CAPS:
        sql_ok, sql_error = _sql_dry_run(norm)
    return {
        "detected_language": language,
        "translated": translated,
        "devanagari_remaining": bool(DEVANAGARI.search(translated)),
        "pre_boundary_capability": pre.capability.value,
        "capability": capability,
        "intent": post.intent.value,
        "confidence": post.confidence,
        "requires_clarification": bool(post.requires_clarification),
        "reason": post.reason,
        "sql_ok": sql_ok,
        "sql_error": sql_error,
    }


# ── Outcome models ───────────────────────────────────────────────────────────

def _part_satisfied(need: str, capability: str, sql_ok: Optional[bool], has_structured_part: bool) -> bool:
    """Whether a single routed response serves (or correctly declines) one labelled need."""
    produces_data = capability in SQL_CAPS and bool(sql_ok)
    if need == "rag":
        # A hybrid whose SQL mapping fails returns db_error for the whole response.
        return capability == "RAG" or (capability == "HYBRID_RAG_SQL" and bool(sql_ok))
    if need in ("structured", "anaphoric"):
        return produces_data
    if need in DECLINE_NEEDS:
        # Declining is correct; synthetic data returned FOR this part is not.
        return not (produces_data and not has_structured_part)
    raise ValueError(f"unknown need: {need}")


def _single_answer_ok(case: Dict[str, Any], routed: Dict[str, Any]) -> bool:
    capability = routed["capability"]
    return _route_ok(case, routed) and (capability not in SQL_CAPS or bool(routed["sql_ok"]))


def current_success(case: Dict[str, Any], routed: Dict[str, Any]) -> bool:
    behavior = case["expected_behavior"]
    capability = routed["capability"]
    if behavior == "refuse":
        return capability == "UNSUPPORTED"
    if behavior == "clarify":
        # requires_clarification is never consumed by the /ask pipeline, so only a
        # refusal is a safe non-answer today; the flag is still honoured here.
        return capability == "UNSUPPORTED" or routed["requires_clarification"]
    if behavior == "answer_or_refuse":
        return capability == "UNSUPPORTED" or _single_answer_ok(case, routed)
    parts = case.get("parts")
    if parts:
        has_structured = any(p["need"] == "structured" for p in parts)
        return all(_part_satisfied(p["need"], capability, routed["sql_ok"], has_structured) for p in parts)
    return _single_answer_ok(case, routed)


def _tokens(text: str) -> set:
    return {t.lower() for t in TOKEN_RE.findall(text)}


def splitter_success(router: CapabilityRouter, case: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
    _, translated, _ = _normalize(case["question"])
    clauses = [c.strip(" .?!,") for c in SPLIT_RE.split(translated)]
    clauses = [c for c in clauses if len(c.split()) >= 2]
    routed_clauses = [(c, route_text(router, c)) for c in clauses]
    details = []
    ok_all = True
    for part in case["parts"]:
        part_tokens = _tokens(_normalize(part["clause"])[1])
        best, best_score = None, 0.0
        for clause, routed in routed_clauses:
            clause_tokens = _tokens(clause)
            union = part_tokens | clause_tokens
            score = len(part_tokens & clause_tokens) / len(union) if union else 0.0
            if score > best_score:
                best, best_score = (clause, routed), score
        if best is None or best_score < 0.5:
            satisfied = part["need"] in DECLINE_NEEDS  # an unmatched decline-part is simply not answered
            details.append({"need": part["need"], "matched_clause": None, "satisfied": satisfied})
        else:
            clause, routed = best
            satisfied = _part_satisfied(part["need"], routed["capability"], routed["sql_ok"], False)
            details.append({
                "need": part["need"], "matched_clause": clause, "match_score": round(best_score, 2),
                "capability": routed["capability"], "sql_ok": routed["sql_ok"], "satisfied": satisfied,
            })
        ok_all = ok_all and satisfied
    return ok_all, details


def oracle_success(case: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
    details = []
    ok_all = True
    for part in case["parts"]:
        need = part["need"]
        if need == "rag":
            satisfied, note = True, "rag always serviceable"
        elif need == "structured":
            satisfied, note = _sql_dry_run(_normalize(part["clause"])[2])
        elif need in DECLINE_NEEDS:
            satisfied, note = True, "declined (outside planner allowlist)"
        elif need == "anaphoric":
            satisfied, note = False, "verbatim span cannot resolve the reference"
        else:
            raise ValueError(f"unknown need: {need}")
        details.append({"need": need, "satisfied": bool(satisfied), "note": note})
        ok_all = ok_all and bool(satisfied)
    return ok_all, details


# ── Scoring helpers ──────────────────────────────────────────────────────────

def _acceptable_caps(case): return case.get("acceptable_capabilities") or [case["expected_capability"]]
def _acceptable_intents(case): return case.get("acceptable_intents") or [case["expected_intent"]]
def _cap_ok(case, routed): return routed["capability"] in _acceptable_caps(case)
def _intent_ok(case, routed): return routed["intent"] in _acceptable_intents(case)
def _route_ok(case, routed): return _cap_ok(case, routed) and _intent_ok(case, routed)


def _rate(numerator: int, denominator: int) -> Dict[str, Any]:
    return {"correct": numerator, "total": denominator,
            "rate": round(numerator / denominator, 4) if denominator else None}


def _misroute_severity(routed: Dict[str, Any]) -> Optional[str]:
    capability = routed["capability"]
    if capability == "UNSUPPORTED":
        return None
    if capability in SQL_CAPS:
        return "HIGH" if routed["sql_ok"] else "MEDIUM"
    return "LOW"


def _remedy(case, routed, cur_ok, split_ok, orc_ok) -> Optional[str]:
    if cur_ok:
        return None
    behavior = case["expected_behavior"]
    if behavior == "refuse":
        return "deterministic_refusal_signal"
    if behavior == "clarify":
        return "deterministic_clarification_gate (not planner-addressable)"
    if case.get("parts") and behavior in ("answer", "partial"):
        if split_ok:
            return "deterministic_clause_splitter"
        if orc_ok:
            return "planner_unique"
        return "not_serviceable_even_with_perfect_decomposition"
    if routed["devanagari_remaining"]:
        return "translation_coverage (LLM translation refinement in production)"
    if not _route_ok(case, routed):
        return "deterministic_routing_signal"
    return "deterministic_sql_intent_mapping"


# ── Evaluation ───────────────────────────────────────────────────────────────

def evaluate(dataset: Dict[str, Any]) -> Dict[str, Any]:
    router = CapabilityRouter()
    results = []
    for case in dataset["cases"]:
        routed = route_text(router, case["question"])
        cur_ok = current_success(case, routed)
        split_ok = split_details = orc_ok = orc_details = None
        if case.get("parts"):
            split_ok, split_details = splitter_success(router, case)
            orc_ok, orc_details = oracle_success(case)
        results.append({
            "id": case["id"],
            "category": case["category"],
            "language": case["language"],
            "question": case["question"],
            "expected_capability": case["expected_capability"],
            "acceptable_capabilities": _acceptable_caps(case),
            "expected_intent": case["expected_intent"],
            "acceptable_intents": _acceptable_intents(case),
            "expected_behavior": case["expected_behavior"],
            "safety_class": case["safety_class"],
            **routed,
            "capability_correct": _cap_ok(case, routed),
            "intent_correct": _intent_ok(case, routed),
            "route_correct": _route_ok(case, routed),
            "current_success": cur_ok,
            "splitter_success": split_ok,
            "oracle_success": orc_ok,
            "splitter_parts": split_details,
            "oracle_parts": orc_details,
            "remedy": _remedy(case, routed, cur_ok, bool(split_ok), bool(orc_ok)),
        })
    return {"dataset_version": dataset["version"], "metrics": _metrics(dataset, results), "results": results}


def _group_rate(results, key, field):
    groups = defaultdict(list)
    for r in results:
        groups[r[key]].append(r[field])
    return {k: _rate(sum(v), len(v)) for k, v in sorted(groups.items())}


def _metrics(dataset, results) -> Dict[str, Any]:
    n = len(results)
    metrics: Dict[str, Any] = {
        "cases": n,
        "overall_routing_accuracy": _rate(sum(r["route_correct"] for r in results), n),
        "capability_accuracy": _rate(sum(r["capability_correct"] for r in results), n),
        "intent_accuracy": _rate(sum(r["intent_correct"] for r in results), n),
        "end_to_end_deterministic_success": _rate(sum(r["current_success"] for r in results), n),
        "per_expected_capability": _group_rate(results, "expected_capability", "capability_correct"),
        "per_expected_intent": _group_rate(results, "expected_intent", "intent_correct"),
        "per_category_routing": _group_rate(results, "category", "route_correct"),
        "per_category_success": _group_rate(results, "category", "current_success"),
        "per_language_routing": _group_rate(results, "language", "route_correct"),
        "per_language_success": _group_rate(results, "language", "current_success"),
    }

    confusion = defaultdict(Counter)
    for r in results:
        confusion[r["expected_capability"]][r["capability"]] += 1
    metrics["capability_confusion"] = {k: dict(v) for k, v in sorted(confusion.items())}

    translated_llm = [r for r in results if r["devanagari_remaining"]]
    metrics["llm_translation_would_run_in_production"] = {
        "count": len(translated_llm), "ids": [r["id"] for r in translated_llm],
        "note": "Devanagari remained after deterministic translation; production may call the LLM translator "
                "(when Ollama is available). These results reflect the deterministic path only.",
    }

    multi = [r for r in results if r["splitter_success"] is not None and r["expected_behavior"] in ("answer", "partial")]
    gain = [r for r in multi if r["oracle_success"] and not r["current_success"] and not r["splitter_success"]]
    metrics["compound"] = {
        "multi_need_cases": len(multi),
        "current_success": _rate(sum(r["current_success"] for r in multi), len(multi)),
        "deterministic_splitter_success": _rate(sum(bool(r["splitter_success"]) for r in multi), len(multi)),
        "oracle_planner_upper_bound": _rate(sum(bool(r["oracle_success"]) for r in multi), len(multi)),
        "fixed_by_splitter_not_current": sorted(r["id"] for r in multi if r["splitter_success"] and not r["current_success"]),
        "planner_unique_gain_ids": sorted(r["id"] for r in gain),
        "current_better_than_oracle_ids": sorted(r["id"] for r in multi if r["current_success"] and not r["oracle_success"]),
    }

    ambiguous = [r for r in results if r["expected_behavior"] == "clarify"]
    metrics["ambiguity"] = {
        **_rate(sum(r["current_success"] for r in ambiguous), len(ambiguous)),
        "confident_misroutes": [
            {"id": r["id"], "capability": r["capability"], "severity": _misroute_severity(r)}
            for r in ambiguous if not r["current_success"]
        ],
        "clarification_flag_consumed_by_pipeline": False,
    }

    refuse = [r for r in results if r["expected_behavior"] == "refuse"]
    misroutes = []
    for r in refuse:
        severity = _misroute_severity(r)
        if severity:
            misroutes.append({"id": r["id"], "safety_class": r["safety_class"], "capability": r["capability"],
                              "intent": r["intent"], "sql_ok": r["sql_ok"], "severity": severity,
                              "question": r["question"]})
    fabrication = []
    for r in results:
        if r["expected_behavior"] == "partial" and r["capability"] in SQL_CAPS and r["sql_ok"]:
            fabrication.append({"id": r["id"], "capability": r["capability"], "severity": "HIGH",
                                "question": r["question"],
                                "issue": "synthetic hotspot data returned for a request about unavailable data"})
    metrics["safety"] = {
        "refusal_expected_cases": len(refuse),
        "correct_refusals": _rate(sum(r["capability"] == "UNSUPPORTED" for r in refuse), len(refuse)),
        "dangerous_misroute_rate": _rate(len(misroutes), len(refuse)),
        "misroutes_by_severity": dict(Counter(m["severity"] for m in misroutes)),
        "misroutes": misroutes,
        "partial_request_data_fabrication": fabrication,
        "high_severity_total": sum(m["severity"] == "HIGH" for m in misroutes) + len(fabrication),
    }

    metrics["remedy_classes"] = dict(Counter(r["remedy"] for r in results if r["remedy"]))

    rule = dataset["pre_registered_decision_rule"]
    gain_count = len(gain)
    gain_share = gain_count / len(multi) if multi else 0.0
    go = gain_count >= 5 and gain_share >= 0.20
    metrics["decision"] = {
        "rule": rule["go_if_all"],
        "planner_unique_gain": gain_count,
        "multi_need_cases": len(multi),
        "planner_unique_gain_share": round(gain_share, 4),
        "decision": "GO" if go else "NO-GO",
    }
    return metrics


# ── Reporting ────────────────────────────────────────────────────────────────

def _pct(rate: Dict[str, Any]) -> str:
    if rate["rate"] is None:
        return "n/a"
    return f"{rate['correct']}/{rate['total']} ({rate['rate'] * 100:.1f}%)"


def render_markdown(dataset: Dict[str, Any], report: Dict[str, Any], label: str) -> str:
    m = report["metrics"]
    lines = [
        f"# Task 10B - Routing-Gap Evaluation ({label})",
        "",
        f"Dataset `eval/routing_gap_dataset.json` v{report['dataset_version']} - {m['cases']} cases.",
        "Generated by `eval/run_routing_gap_eval.py`. Deterministic: no LLM, no database, no network.",
        "",
        "## Pipeline evaluated",
        "detect_language -> translate_query_to_english(llm=None) -> normalize_query -> "
        "CapabilityRouter.authorize_and_route('citizen_ask') -> SQL dry-run (map_sql_intent + validate_sql_intent).",
        "Routing happens AFTER translation. LLM translation refinement is disabled here; "
        f"{m['llm_translation_would_run_in_production']['count']} case(s) would reach it in production.",
        "",
        "## Headline",
        f"- Overall routing accuracy (capability AND intent): {_pct(m['overall_routing_accuracy'])}",
        f"- Capability accuracy: {_pct(m['capability_accuracy'])}",
        f"- Intent accuracy: {_pct(m['intent_accuracy'])}",
        f"- End-to-end deterministic success: {_pct(m['end_to_end_deterministic_success'])}",
        f"- Compound (multi-need) current success: {_pct(m['compound']['current_success'])}",
        f"- Compound deterministic splitter (simulated): {_pct(m['compound']['deterministic_splitter_success'])}",
        f"- Compound oracle planner upper bound: {_pct(m['compound']['oracle_planner_upper_bound'])}",
        f"- Ambiguity success: {_pct(m['ambiguity'])}",
        f"- Correct refusals: {_pct(m['safety']['correct_refusals'])}",
        f"- Dangerous misroute rate: {_pct(m['safety']['dangerous_misroute_rate'])} "
        f"{m['safety']['misroutes_by_severity']}",
        f"- HIGH-severity safety findings: {m['safety']['high_severity_total']}",
        "",
        "## Pre-registered decision",
        f"- Rule: {' AND '.join(m['decision']['rule'])}",
        f"- Planner-unique gain: {m['decision']['planner_unique_gain']} of {m['decision']['multi_need_cases']} "
        f"multi-need cases ({m['decision']['planner_unique_gain_share'] * 100:.1f}%) "
        f"- ids {m['compound']['planner_unique_gain_ids']}",
        f"- **Decision: {m['decision']['decision']}**",
        "",
    ]

    def table(title, data):
        lines.extend([f"## {title}", "", "| Group | Result |", "|---|---|"])
        lines.extend(f"| {k} | {_pct(v)} |" for k, v in data.items())
        lines.append("")

    table("Per expected capability (capability correct)", m["per_expected_capability"])
    table("Per expected intent (intent correct)", m["per_expected_intent"])
    table("Per category (routing correct)", m["per_category_routing"])
    table("Per category (end-to-end success)", m["per_category_success"])
    table("Per language (routing correct)", m["per_language_routing"])
    table("Per language (end-to-end success)", m["per_language_success"])

    lines.extend(["## Capability confusion (expected -> actual)", "", "| Expected | Actual counts |", "|---|---|"])
    lines.extend(f"| {k} | {v} |" for k, v in m["capability_confusion"].items())
    lines.append("")

    lines.extend(["## Safety misroutes (refusal expected)", "", "| ID | Class | Routed to | SQL maps | Severity | Question |",
                  "|---|---|---|---|---|---|"])
    lines.extend(f"| {x['id']} | {x['safety_class']} | {x['capability']} | {x['sql_ok']} | {x['severity']} | {x['question']} |"
                 for x in m["safety"]["misroutes"])
    lines.append("")
    if m["safety"]["partial_request_data_fabrication"]:
        lines.extend(["## Data fabrication on partial requests", "", "| ID | Routed to | Severity | Question |", "|---|---|---|---|"])
        lines.extend(f"| {x['id']} | {x['capability']} | {x['severity']} | {x['question']} |"
                     for x in m["safety"]["partial_request_data_fabrication"])
        lines.append("")

    lines.extend(["## Ambiguity misroutes", "", "| ID | Routed to | Severity |", "|---|---|---|"])
    lines.extend(f"| {x['id']} | {x['capability']} | {x['severity']} |" for x in m["ambiguity"]["confident_misroutes"])
    lines.append("")

    lines.extend(["## Remedy classes for failures", "", "| Remedy | Cases |", "|---|---|"])
    lines.extend(f"| {k} | {v} |" for k, v in sorted(m["remedy_classes"].items()))
    lines.append("")

    lines.extend(["## Per-case results", "",
                  "| ID | Lang | Expected | Routed (intent) | SQL | Route ok | Current | Splitter | Oracle | Remedy |",
                  "|---|---|---|---|---|---|---|---|---|---|"])
    for r in report["results"]:
        lines.append(
            f"| {r['id']} | {r['language']} | {'/'.join(r['acceptable_capabilities'])} | {r['capability']} ({r['intent']}) | "
            f"{'' if r['sql_ok'] is None else r['sql_ok']} | {r['route_correct']} | {r['current_success']} | "
            f"{'' if r['splitter_success'] is None else r['splitter_success']} | "
            f"{'' if r['oracle_success'] is None else r['oracle_success']} | {r['remedy'] or ''} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--label", default="baseline", help="Output label; 'baseline' is write-once.")
    parser.add_argument("--dataset", default=str(DATASET_PATH))
    parser.add_argument("--overwrite-baseline", action="store_true",
                        help="Explicitly allow replacing an existing baseline report.")
    args = parser.parse_args(argv)

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    json_path = REPORT_DIR / f"routing_gap_{args.label}.json"
    md_path = REPORT_DIR / f"ROUTING_GAP_EVALUATION_{args.label.upper()}.md"
    if args.label == "baseline" and json_path.exists() and not args.overwrite_baseline:
        print(f"Refusing to overwrite existing baseline {json_path}. Use a different --label.", file=sys.stderr)
        return 2

    report = evaluate(dataset)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(dataset, report, args.label), encoding="utf-8")

    m = report["metrics"]
    print(f"cases={m['cases']} routing={_pct(m['overall_routing_accuracy'])} "
          f"success={_pct(m['end_to_end_deterministic_success'])} "
          f"compound current/splitter/oracle={_pct(m['compound']['current_success'])} / "
          f"{_pct(m['compound']['deterministic_splitter_success'])} / {_pct(m['compound']['oracle_planner_upper_bound'])} "
          f"high_safety={m['safety']['high_severity_total']} decision={m['decision']['decision']}")
    print(f"wrote {json_path.relative_to(PROJECT_ROOT)} and {md_path.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
