"""
Phase 3.4 — Evaluation Runner Unit & Regression Tests
Mosquito RAG Nashik

Validates:
- Deterministic structured answer evaluation (exact numeric values, floats, entity scope)
- Multilingual answer evaluation (Marathi/Hindi native token & value checking)
- Deterministic retrieval metrics (Recall@1, Recall@3, Recall@5, MRR)
- Evaluator claim faithfulness context grounding
"""

import json
import sys
import math
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from eval.run_eval import (
    UNKNOWN,
    collect_runtime_metadata,
    zone_named_in_answer,
    extract_numbers_from_text,
    evaluate_structured_answer,
    evaluate_multilingual_answer,
    evaluate_retrieval_performance,
    is_structured_source,
)
from src.evaluate_faithfulness import classify_claim, decompose_claims


class TestStructuredAnswerEvaluator:
    """Test deterministic evaluation of structured query responses."""

    def test_extract_numbers_from_text(self):
        text = "In Ward 12, there were 289 dengue cases and the Breteau index was 45.77."
        nums = extract_numbers_from_text(text)
        assert 12 in nums
        assert 289 in nums
        assert 45.77 in nums

    def test_evaluate_structured_answer_exact_match(self):
        case = {
            "expected_ward_ids": [12],
            "expected_numeric_values": [289],
            "expected_sql_keywords": ["WHERE", "ward_id = ?"],
        }
        answer = "In Ward 12, the total dengue cases were 289."
        meta = {"sql_query": "SELECT SUM(dengue_cases) FROM hotspots WHERE ward_id = ?"}

        res = evaluate_structured_answer(case, answer, meta)
        assert res["passed"] is True
        assert res["sql_matched"] is True
        assert res["values_matched"] is True
        assert res["entities_matched"] is True

    def test_evaluate_structured_answer_float_tolerance(self):
        case = {
            "expected_numeric_values": [45.77],
            "expected_sql_keywords": ["ORDER BY", "DESC"],
        }
        answer = "The top ward has a Breteau Index of 45.8."
        meta = {"sql_query": "SELECT ward_id, AVG(breteau_index) FROM hotspots ORDER BY AVG(breteau_index) DESC"}

        res = evaluate_structured_answer(case, answer, meta)
        assert res["passed"] is True
        assert res["values_matched"] is True

    def test_evaluate_structured_answer_missing_number_fails(self):
        case = {
            "expected_numeric_values": [1651],
            "expected_zones": ["Panchavati"],
        }
        answer = "Panchavati zone has dengue cases reported."
        meta = {"sql_query": "SELECT SUM(dengue_cases) FROM hotspots WHERE zone = ?"}

        res = evaluate_structured_answer(case, answer, meta)
        assert res["passed"] is False
        assert res["values_matched"] is False


class TestMultilingualEvaluator:
    """Test multilingual evaluation for Marathi and Hindi."""

    def test_marathi_structured_numeric_match(self):
        case = {
            "expected_language": "marathi",
            "expected_numeric_values": [1651],
            "expected_keywords_native": ["पंचवटी", "डेंग्यू"],
        }
        marathi_answer = "पंचवटी विभागात डेंग्यूचे एकूण १६५१ (1651) रुग्ण नोंदवले गेले आहेत."
        meta = {"language": "marathi"}

        res = evaluate_multilingual_answer(case, marathi_answer, meta)
        assert res["passed"] is True

    def test_hindi_rag_native_keyword_match(self):
        case = {
            "expected_language": "hindi",
            "expected_keywords_native": ["मच्छर", "रोकथाम"],
        }
        hindi_answer = "मच्छर की रोकथाम के लिए पानी जमा न होने दें।"
        meta = {"language": "hindi"}

        res = evaluate_multilingual_answer(case, hindi_answer, meta)
        assert res["passed"] is True


class TestRetrievalMetricsEvaluator:
    """Test Recall@k and MRR calculation."""

    def test_retrieval_metrics_rank_1(self):
        case = {"expected_source_documents": ["NCVBDC_Mosquito_Control_Guidelines.txt"]}
        sources = [
            {"document": "NCVBDC_Mosquito_Control_Guidelines.txt"},
            {"document": "WHO_Integrated_Vector_Management.txt"},
        ]

        res = evaluate_retrieval_performance(case, sources)
        assert res["hit"] is True
        assert res["first_rank"] == 1
        assert res["mrr"] == 1.0
        assert res["recall_at_1"] == 1.0
        assert res["recall_at_3"] == 1.0

    def test_retrieval_metrics_rank_3(self):
        case = {"expected_source_documents": ["NCVBDC_Surveillance_and_Outbreak_SOP.txt"]}
        sources = [
            {"document": "NCVBDC_Mosquito_Control_Guidelines.txt"},
            {"document": "WHO_Integrated_Vector_Management.txt"},
            {"document": "NCVBDC_Surveillance_and_Outbreak_SOP.txt"},
        ]

        res = evaluate_retrieval_performance(case, sources)
        assert res["hit"] is True
        assert res["first_rank"] == 3
        assert math.isclose(res["mrr"], 0.3333, abs_tol=0.001)
        assert res["recall_at_1"] == 0.0
        assert res["recall_at_3"] == 1.0

    def test_retrieval_metrics_no_hit(self):
        case = {"expected_source_documents": ["TargetDoc.txt"]}
        sources = [{"document": "OtherDoc.txt"}]
        res = evaluate_retrieval_performance(case, sources)
        assert res["hit"] is False
        assert res["first_rank"] == 0
        assert res["mrr"] == 0.0
        assert res["recall_at_1"] == 0.0


class TestEvaluatorFaithfulnessContext:
    """Test claim classification with actual context vs self-referential text."""

    def test_unsupported_claim_fails_against_true_context(self):
        real_context = "TECHNICAL GUIDANCE: Aedes mosquitoes breed in clean, stagnant water containers."
        hallucinated_claim = "Aedes mosquitoes lay 10000 eggs daily in high-altitude freezing snow drifts."
        
        classification = classify_claim(hallucinated_claim, real_context)
        assert classification in ("UNSUPPORTED", "CONTRADICTED")

    def test_evaluator_does_not_self_ground(self):
        evidence_context = "NCVBDC Guidelines: Temephos 50% EC is applied at 1 ppm."
        hallucinated_answer = "Temephos should be applied at 500 ppm and mixed with bleach solution."
        claims = decompose_claims(hallucinated_answer)
        
        buggy_context = evidence_context + " " + hallucinated_answer
        buggy_classification = classify_claim(claims[0], buggy_context)
        assert buggy_classification == "SUPPORTED"
        
        fixed_classification = classify_claim(claims[0], evidence_context)
        assert fixed_classification != "SUPPORTED"


# ═══════════════════════════════════════════════════════════════════════
# Runtime configuration capture (Phase 5.3.5)
#
# Metrics are only interpretable beside the configuration that produced them.
# These use duck-typed stand-ins so no model, index, or LLM has to be loaded.
# ═══════════════════════════════════════════════════════════════════════

DATASET = {"version": "2.0", "created_at": "2026-08-11", "cases": [{"id": "GOLD-1"}]}
DATASET_PATH = Path("eval/golden_dataset.json")


class FakeEmbeddings:
    model_name = "sentence-transformers/all-MiniLM-L6-v2"


class FakeChromaStore:
    _persist_directory = "/data/processed/chroma_enhanced"


class FakeChromaBackend:
    backend_name = "ChromaDB compatibility shim"

    def __init__(self):
        self._embeddings = FakeEmbeddings()
        self._store = FakeChromaStore()

    def count(self):
        return 1652


class FakePineconeBackend:
    backend_name = "Pinecone"

    def __init__(self):
        self._embeddings = FakeEmbeddings()
        self._index_name = "mosquito-rag"

    def count(self):
        return 4096


class FakeCrossEncoderConfig:
    _name_or_path = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class FakeCrossEncoder:
    config = FakeCrossEncoderConfig()


class FakeReranker:
    model = FakeCrossEncoder()


class FakeLLM:
    model = "llama3.2:3b"
    base_url = "http://localhost:11434"
    timeout = 120

    def is_available(self):
        return True


class FakePipeline:
    def __init__(self, vector_backend):
        self.vectorstore = vector_backend
        self.reranker = FakeReranker()
        self.llm = FakeLLM()


class HostilePipeline:
    """Every accessor raises — the collector must degrade, not abort the run."""

    @property
    def vectorstore(self):
        raise RuntimeError("vector backend unreachable")

    @property
    def reranker(self):
        raise RuntimeError("reranker not loaded")

    @property
    def llm(self):
        raise RuntimeError("llm unavailable")


class TestRuntimeMetadataCapture:
    def test_metadata_is_emitted_with_the_expected_sections(self):
        meta = collect_runtime_metadata(
            FakePipeline(FakeChromaBackend()), DATASET, DATASET_PATH, DATASET["cases"]
        )
        assert set(meta) >= {
            "captured_at", "dataset", "embedding_model",
            "vector_backend", "reranker", "llm", "retrieval",
        }
        assert meta["dataset"] == {
            "path": "golden_dataset.json",
            "version": "2.0",
            "created_at": "2026-08-11",
            "case_count": 1,
        }
        assert meta["embedding_model"]["actual"] == FakeEmbeddings.model_name
        assert meta["reranker"]["actual"] == "cross-encoder/ms-marco-MiniLM-L-6-v2"
        assert meta["llm"]["actual"] == "llama3.2:3b"
        assert meta["llm"]["available"] is True

    def test_actual_backend_reflects_the_live_object_not_the_environment(self):
        """The Chroma fallback must never be reported as Pinecone, or vice versa."""
        chroma = collect_runtime_metadata(
            FakePipeline(FakeChromaBackend()), DATASET, DATASET_PATH, DATASET["cases"]
        )["vector_backend"]
        assert chroma["actual"] == "ChromaDB compatibility shim"
        assert chroma["vector_count"] == 1652
        assert "chroma" in str(chroma["index"]).lower()

        pinecone = collect_runtime_metadata(
            FakePipeline(FakePineconeBackend()), DATASET, DATASET_PATH, DATASET["cases"]
        )["vector_backend"]
        assert pinecone["actual"] == "Pinecone"
        assert pinecone["vector_count"] == 4096

    def test_configured_and_actual_are_reported_separately(self):
        meta = collect_runtime_metadata(
            FakePipeline(FakeChromaBackend()), DATASET, DATASET_PATH, DATASET["cases"]
        )
        for section in ("embedding_model", "vector_backend", "reranker", "llm"):
            assert "configured" in meta[section], section
            assert "actual" in meta[section], section

    def test_unreadable_configuration_degrades_to_unknown(self):
        """Nothing here may raise, and nothing may be invented."""
        meta = collect_runtime_metadata(HostilePipeline(), {}, DATASET_PATH, [])
        assert meta["vector_backend"]["actual"] == UNKNOWN
        assert meta["vector_backend"]["vector_count"] == UNKNOWN
        assert meta["reranker"]["actual"] == UNKNOWN
        assert meta["llm"]["actual"] == UNKNOWN
        assert meta["llm"]["available"] == UNKNOWN
        assert meta["dataset"]["version"] == UNKNOWN
        assert meta["dataset"]["case_count"] == 0

    def test_unconfigurable_values_are_unknown_rather_than_asserted(self):
        """Temperature and retrieval top-k are not exposed at runtime."""
        meta = collect_runtime_metadata(
            FakePipeline(FakeChromaBackend()), DATASET, DATASET_PATH, DATASET["cases"]
        )
        assert meta["llm"]["temperature"] == UNKNOWN
        assert meta["retrieval"]["reranker_top_k"] == UNKNOWN
        assert "src/main.py" in meta["retrieval"]["note"]

    def test_metadata_is_json_serializable(self):
        meta = collect_runtime_metadata(
            FakePipeline(FakeChromaBackend()), DATASET, DATASET_PATH, DATASET["cases"]
        )
        assert json.loads(json.dumps(meta, default=str))


class TestReportBackwardCompatibility:
    @staticmethod
    def assert_consumer_contract(report: dict) -> None:
        """The report keys downstream consumers read, in every schema generation."""
        assert {"timestamp", "total_cases", "metrics", "cases"} <= set(report)

        metrics = report["metrics"]
        assert {
            "routing_accuracy_pct",
            "ground_truth_answer_match_pct",
            "structured_value_and_entity_match_pct",
            "retrieval",
        } <= set(metrics)
        assert {"hit_rate_pct", "mrr", "recall_at_1_pct", "recall_at_3_pct", "recall_at_5_pct"} <= set(
            metrics["retrieval"]
        )

    def test_runtime_key_is_additive_for_existing_report_consumers(self, tmp_path, monkeypatch):
        """Exercise the real writer against the legacy contract even on a clean checkout."""
        from eval import run_eval

        class OfflinePipeline:
            def answer(self, question, language):
                return {"answer": "Reference answer", "metadata": {"route": "rag"}}

        case = {"id": "schema-check", "category": "rag", "question": "Example",
                "expected_route": "rag", "expected_keywords": ["reference"]}
        (tmp_path / "golden_dataset.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
        monkeypatch.setattr(run_eval, "PROJECT_ROOT", tmp_path)
        monkeypatch.setattr(run_eval, "EVAL_DIR", tmp_path)
        monkeypatch.setattr(run_eval, "REPORTS_DIR", tmp_path)
        monkeypatch.setattr(run_eval, "RAGPipeline", OfflinePipeline)
        run_eval.run_evaluation()
        output, = tmp_path.glob("eval_results_*.json")
        current = json.loads(output.read_text(encoding="utf-8"))
        self.assert_consumer_contract(current)
        assert current["runtime"]["dataset"]["case_count"] == current["total_cases"] == 1
        assert [row["id"] for row in current["cases"]] == [case["id"]]

        # Retain checks against real archives, when present. Early versions
        # predate nested retrieval metrics, so use the newest legacy example.
        archives = sorted((PROJECT_ROOT / "eval" / "reports").glob("eval_results_*.json"))
        legacy = None
        for path in archives:
            report = json.loads(path.read_text(encoding="utf-8"))
            if "runtime" in report:
                self.assert_consumer_contract(report)
            else:
                legacy = report
        if legacy is not None:
            self.assert_consumer_contract(legacy)
            assert legacy.keys() <= current.keys()
            assert legacy["metrics"].keys() <= current["metrics"].keys()
            assert legacy["metrics"]["retrieval"].keys() <= current["metrics"]["retrieval"].keys()


class TestEvalImportPurity:
    def test_importing_run_eval_does_not_rebind_stdout_or_stderr(self):
        """Regression guard for blocker C2 — import must not touch host streams."""
        import importlib

        import eval.run_eval as run_eval_module

        before_out, before_err = sys.stdout, sys.stderr
        importlib.reload(run_eval_module)
        assert sys.stdout is before_out
        assert sys.stderr is before_err


class TestZoneEntityIsLanguageIndependent:
    """The expected_zones check accepts canonical English or registered localized spellings.

    Approved scoring-contract change: the zone reaches SQL as a bound `?` parameter and
    ResponseMetadata carries no params, so the old check collapsed to "did the LLM answer
    in English" — GOLD-M02 failed deterministically on a correct Marathi answer and
    GOLD-M08 flipped between runs on identical SQL.
    """

    STRUCTURED_META = {"sql_query": "SELECT SUM(dengue_cases) FROM hotspots WHERE zone = ?"}

    def case(self, zones, values=None):
        c = {"expected_zones": zones}
        if values is not None:
            c["expected_numeric_values"] = values
        return c

    def test_english_canonical_entity_passes(self):
        res = evaluate_structured_answer(
            self.case(["Panchavati"], [1651]),
            "In Panchavati, the total dengue cases is 1651.",
            self.STRUCTURED_META,
        )
        assert res["entities_matched"] is True
        assert res["passed"] is True

    def test_marathi_localized_entity_passes(self):
        """Protects GOLD-M02: '1651 रुग्ण पंचवटी वॉर्डात आहेत.' is a correct answer."""
        res = evaluate_structured_answer(
            self.case(["Panchavati"], [1651]),
            "1651 रुग्ण पंचवटी वॉर्डात आहेत.",
            self.STRUCTURED_META,
        )
        assert res["entities_matched"] is True
        assert res["passed"] is True

    def test_hindi_localized_entity_passes(self):
        """Protects the GOLD-M08 failure mode: the zone named as नाशिक पश्चिम."""
        res = evaluate_structured_answer(
            self.case(["Nashik West"]),
            "नाशिक पश्चिम के मलेरिया मामलों की संख्या 160 है।",
            self.STRUCTURED_META,
        )
        assert res["entities_matched"] is True

    def test_wrong_entity_still_fails(self):
        """Not permissive: some other zone, in either script, does not satisfy the check."""
        for answer in (
            "In Satpur, the total dengue cases is 1651.",
            "1651 रुग्ण सातपूर वॉर्डात आहेत.",
        ):
            res = evaluate_structured_answer(self.case(["Panchavati"], [1651]), answer, self.STRUCTURED_META)
            assert res["entities_matched"] is False, answer
            assert res["passed"] is False

    def test_omitted_entity_still_fails_even_when_the_number_is_right(self):
        """The answer must still communicate the entity, not just the value."""
        res = evaluate_structured_answer(
            self.case(["Panchavati"], [1651]),
            "The total dengue cases is 1651.",
            self.STRUCTURED_META,
        )
        assert res["values_matched"] is True
        assert res["entities_matched"] is False
        assert res["passed"] is False

    def test_every_expected_zone_must_be_named(self):
        """Multiple expected zones keep AND semantics — one localized hit is not enough."""
        both = self.case(["Panchavati", "Satpur"])
        assert evaluate_structured_answer(
            both, "पंचवटी आणि सातपूर मधील रुग्ण.", self.STRUCTURED_META
        )["entities_matched"] is True
        assert evaluate_structured_answer(
            both, "पंचवटी मधील रुग्ण.", self.STRUCTURED_META
        )["entities_matched"] is False

    def test_numeric_value_is_still_required(self):
        """Widening entity spellings must not weaken value checking."""
        res = evaluate_structured_answer(
            self.case(["Panchavati"], [1651]),
            "पंचवटी वॉर्डात 999 रुग्ण आहेत.",
            self.STRUCTURED_META,
        )
        assert res["entities_matched"] is True
        assert res["values_matched"] is False
        assert res["passed"] is False

    def test_helper_uses_the_shared_domain_map_not_a_local_copy(self):
        """Localized forms come from src.multilingual, the single source of truth."""
        from src.multilingual import localized_entity_forms

        for zone in ("Panchavati", "Cidco", "Satpur", "Nashik East", "Nashik West", "Nashik Road"):
            for form in localized_entity_forms(zone):
                assert zone_named_in_answer(zone, f"prefix {form} suffix"), (zone, form)
        # An unregistered entity has no localized forms and cannot match by accident.
        assert zone_named_in_answer("Atlantis", "कुठेही") is False


class TestStructuredSourceDoesNotCountAsRetrieval:
    """RAG retrieval metrics score corpus documents only (Phase 5.4.0).

    `hotspots.db (SQLite)` is appended to the response source list for hybrid routes
    after retrieval has finished. Scoring it as a retrieved document made GOLD-H02
    report hit=True / MRR=0.1667 while its expected SOP never entered the candidate
    pool, and gave GOLD-H01/H03/H04 an unconditional hit floor.
    """

    SOP = "NCVBDC_Surveillance_and_Outbreak_SOP.txt"
    WHO = "WHO_Dengue_Guidelines_Diagnosis_Treatment_Prevention_Control_2009.pdf"
    DB = "hotspots.db (SQLite)"

    def hybrid_case(self):
        """GOLD-H02's real shape: one corpus document plus the structured source."""
        return {"expected_source_documents": [self.SOP, self.DB]}

    def sources(self, *documents):
        return [{"document": d} for d in documents]

    def test_structured_label_is_recognised(self):
        assert is_structured_source("hotspots.db (SQLite)") is True
        assert is_structured_source("  HOTSPOTS.DB (SQLITE)  ") is True
        assert is_structured_source("/corpus/NCVBDC_Mosquito_Control_Guidelines.txt") is False

    def test_a_expected_rag_document_present_is_a_hit(self):
        res = evaluate_retrieval_performance(
            self.hybrid_case(),
            self.sources(self.SOP, self.WHO, self.DB),
        )
        assert res["hit"] is True
        assert res["first_rank"] == 1
        assert res["mrr"] == 1.0

    def test_b_gold_h02_regression_structured_source_is_not_a_retrieval_hit(self):
        """The exact GOLD-H02 failure mode: 5 WHO chunks, SOP absent, DB appended 6th."""
        res = evaluate_retrieval_performance(
            self.hybrid_case(),
            self.sources(self.WHO, self.WHO, self.WHO, self.WHO, self.WHO, self.DB),
        )
        assert res["hit"] is False
        assert res["first_rank"] == 0
        assert res["mrr"] == 0.0
        assert res["recall_at_1"] == 0.0
        assert res["recall_at_3"] == 0.0
        assert res["recall_at_5"] == 0.0

    def test_c_structured_source_presence_is_reported_separately(self):
        res = evaluate_retrieval_performance(
            self.hybrid_case(),
            self.sources(self.WHO, self.DB),
        )
        assert res["structured_source_expected"] is True
        assert res["structured_source_present"] is True
        # Reported, but it did not make the case a retrieval hit.
        assert res["hit"] is False

        absent = evaluate_retrieval_performance(
            {"expected_source_documents": [self.SOP]},
            self.sources(self.WHO),
        )
        assert absent["structured_source_expected"] is False
        assert absent["structured_source_present"] is False

    def test_d_structured_source_does_not_shift_mrr(self):
        """The DB entry must not occupy a rank, wherever it sits in the list."""
        without = evaluate_retrieval_performance(
            self.hybrid_case(), self.sources(self.WHO, self.SOP)
        )
        after = evaluate_retrieval_performance(
            self.hybrid_case(), self.sources(self.WHO, self.SOP, self.DB)
        )
        before = evaluate_retrieval_performance(
            self.hybrid_case(), self.sources(self.DB, self.WHO, self.SOP)
        )
        assert without["first_rank"] == after["first_rank"] == before["first_rank"] == 2
        assert without["mrr"] == after["mrr"] == before["mrr"] == 0.5

    def test_e_structured_source_does_not_shift_recall_at_k(self):
        """A leading DB entry must not push the expected document out of Recall@3."""
        res = evaluate_retrieval_performance(
            self.hybrid_case(),
            self.sources(self.DB, self.WHO, self.WHO, self.SOP),
        )
        assert res["first_rank"] == 3
        assert res["recall_at_1"] == 0.0
        assert res["recall_at_3"] == 1.0
        assert res["recall_at_5"] == 1.0

    def test_structured_only_target_is_not_scored_as_document_retrieval(self):
        """No corpus document expected -> no document-retrieval claim to score."""
        assert evaluate_retrieval_performance(
            {"expected_source_documents": [self.DB]}, self.sources(self.DB)
        ) is None

    def test_expected_docs_reported_are_the_corpus_documents_only(self):
        res = evaluate_retrieval_performance(self.hybrid_case(), self.sources(self.WHO, self.DB))
        assert res["expected_docs"] == [self.SOP]
        assert all(self.DB.lower() not in d for d in res["retrieved_docs"])
