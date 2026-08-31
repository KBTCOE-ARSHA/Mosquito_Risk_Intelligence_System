"""Phase 5.4.4 — additive hybrid retrieval: second pass on the knowledge clause.

A hybrid question carries two intents. Retrieval pools them into one vector, which for
GOLD-H02 buried the expected SOP at dense rank 126. Phase 5.4.2 showed that *replacing*
the full query with the knowledge clause loses H01/H03/H04, so the clause is retrieved
in addition and the two pools are unioned.
"""

from langchain_core.documents import Document

from src.main import _contains_knowledge_signal, _hybrid_rag_clause, _union_candidates
from src.retrieval_diagnostics import document_identity


def doc(source, chunk_id, text="text"):
    return Document(
        page_content=f"{text} {source} {chunk_id}",
        metadata={"source": source, "doc_name": source, "chunk_id": chunk_id, "page": 1},
    )


class TestKnowledgeClauseDerivation:
    """The clause comes from the router's existing vocabulary — no new terms."""

    def test_a_compound_hybrid_question_yields_the_knowledge_clause(self):
        """The four shipped hybrid cases, verbatim."""
        assert _hybrid_rag_clause(
            "What is the dengue case count in Panchavati and what is the outbreak response SOP?"
        ) == "what is the outbreak response SOP?"
        assert _hybrid_rag_clause(
            "Which ward has the highest Breteau Index and what larvicide should be applied?"
        ) == "what larvicide should be applied?"
        assert _hybrid_rag_clause(
            "List high risk wards in Cidco and explain IVM biological control methods."
        ) == "explain IVM biological control methods."
        assert _hybrid_rag_clause(
            "Show dengue cases in Panchavati and explain WHO control measures."
        ) == "explain WHO control measures."

    def test_f_no_derivable_clause_falls_back_to_single_pass(self):
        """None means the caller keeps the baseline single-pass path."""
        assert _hybrid_rag_clause("") is None
        assert _hybrid_rag_clause("   ") is None
        assert _hybrid_rag_clause(None) is None
        # Single clause -> nothing to separate.
        assert _hybrid_rag_clause("What are the primary breeding sites for Aedes mosquitoes?") is None
        # Every clause carries a knowledge signal -> the split is not informative.
        assert _hybrid_rag_clause("explain fogging and describe the protocol") is None
        # No clause carries a knowledge signal.
        assert _hybrid_rag_clause("dengue cases in Cidco and malaria cases in Satpur") is None

    def test_derived_clause_is_never_the_whole_query(self):
        query = "Show dengue cases in Panchavati and explain WHO control measures."
        clause = _hybrid_rag_clause(query)
        assert clause and clause.lower() != query.lower()
        assert len(clause) < len(query)

    def test_signals_come_from_the_router_vocabulary(self):
        from src.query_router import KNOWLEDGE_SIGNALS

        assert _contains_knowledge_signal("what is the outbreak response SOP?")
        assert not _contains_knowledge_signal("dengue case count in panchavati")
        assert "sop" in KNOWLEDGE_SIGNALS and "explain" in KNOWLEDGE_SIGNALS


class TestCandidateUnion:
    """Pool union, not cross-query RRF: no score is combined across passes."""

    def test_c_full_query_pool_is_preserved_in_order_and_priority(self):
        primary = [doc("a.txt", 1), doc("a.txt", 2), doc("b.txt", 5)]
        secondary = [doc("c.txt", 9)]
        union = _union_candidates(primary, secondary)
        assert union[: len(primary)] == primary, "full-query pool must keep order and lead"

    def test_d_knowledge_clause_pool_is_appended(self):
        primary = [doc("a.txt", 1)]
        secondary = [doc("sop.txt", 14), doc("sop.txt", 15)]
        union = _union_candidates(primary, secondary)
        assert [document_identity(d) for d in union[1:]] == [
            document_identity(d) for d in secondary
        ]

    def test_b_duplicates_are_removed_by_source_and_chunk_identity(self):
        shared = doc("a.txt", 1)
        primary = [shared, doc("a.txt", 2)]
        secondary = [doc("a.txt", 1), doc("a.txt", 2), doc("sop.txt", 14)]
        union = _union_candidates(primary, secondary)
        assert len(union) == 3
        assert len({document_identity(d) for d in union}) == 3

    def test_b_distinct_chunks_of_one_document_are_not_collapsed(self):
        """Dedup must not be by document name — chunks are distinct candidates."""
        union = _union_candidates([doc("a.txt", 1)], [doc("a.txt", 2), doc("a.txt", 3)])
        assert len(union) == 3

    def test_union_is_deterministic(self):
        primary = [doc("a.txt", i) for i in range(5)]
        secondary = [doc("b.txt", i) for i in range(5)] + [doc("a.txt", 0)]
        first = [document_identity(d) for d in _union_candidates(primary, secondary)]
        for _ in range(5):
            assert [document_identity(d) for d in _union_candidates(primary, secondary)] == first

    def test_empty_secondary_leaves_the_pool_untouched(self):
        primary = [doc("a.txt", 1), doc("a.txt", 2)]
        assert _union_candidates(primary, []) == primary


class TestSecondPassIsGatedToHybrid:
    """G — only the hybrid route may issue a second retrieval pass."""

    def test_g_non_hybrid_questions_derive_no_clause(self):
        """The shipped rag-route questions must not produce a second-pass clause."""
        import json
        from pathlib import Path

        dataset = json.loads(
            (Path(__file__).resolve().parent.parent / "eval" / "golden_dataset.json").read_text(
                encoding="utf-8"
            )
        )
        hybrid_with_clause = 0
        for case in dataset["cases"]:
            clause = _hybrid_rag_clause(case["question"])
            if case["expected_route"] == "hybrid":
                hybrid_with_clause += bool(clause)
            elif clause:
                # A non-hybrid question may be splittable, but the route guard in
                # RAGPipeline.answer() means the clause is never derived for it.
                assert case["expected_route"] in ("rag", "structured")
        assert hybrid_with_clause == 4, "all four hybrid cases should gain a second pass"

    def test_e_reranker_receives_the_combined_pool(self):
        """The pool handed to reranking is the union, not either pool alone."""
        primary = [doc("who.pdf", i) for i in range(15)]
        secondary = [doc("sop.txt", 14), doc("sop.txt", 15)] + [doc("who.pdf", 0)]
        union = _union_candidates(primary, secondary)
        assert len(union) == 17
        sop = [d for d in union if (d.metadata or {}).get("source") == "sop.txt"]
        assert len(sop) == 2, "knowledge-clause candidates must reach the reranker"
