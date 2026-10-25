"""
Parent-Child Context Windowing Module (Priority 2)
For Mosquito RAG Nashik (Phase 1.5 Audit)

Enhances retrieved chunks by fetching adjacent sibling chunks or full parent section context,
preventing isolated text snippet loss.
"""

import sys
from typing import Iterable, List
from pathlib import Path
from langchain_core.documents import Document

from src.access_policy import CorpusAccessDecision, evaluate_access
from src.application_help import document_domain
from src.auth import UserContext

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class ParentChildRetriever:
    def __init__(self, vectorstore, documents: Iterable[Document] | None = None):
        self.vectorstore = vectorstore
        self._all_docs_by_id = {}
        self._load_all_chunks(documents)

    def _load_all_chunks(self, documents: Iterable[Document] | None = None):
        """Index chunks by ID, reusing an existing retrieval corpus when supplied."""
        all_docs = documents if documents is not None else self.vectorstore.list_all_documents()

        for doc in all_docs:
            meta = doc.metadata
            if meta and "chunk_id" in meta:
                cid = meta["chunk_id"]
                self._all_docs_by_id[cid] = doc

    def expand_context(
        self,
        retrieved_docs: List[Document],
        window_size: int = 1,
        *,
        user_context: UserContext,
        corpus_domain: str | None = None,
    ) -> List[Document]:
        """
        Attach adjacent sibling chunks only after authorizing every seed and sibling.

        Authorization before merging is essential: merged text inherits the seed
        metadata, so post-merge filtering alone cannot detect a restricted sibling.
        """
        expanded = []
        seen_chunk_ids = set()

        for doc in retrieved_docs:
            decision, _ = evaluate_access(user_context, doc.metadata or {})
            if (decision is not CorpusAccessDecision.ALLOW or
                    (corpus_domain is not None and
                     document_domain(doc.metadata) != corpus_domain)):
                continue

            cid = doc.metadata.get("chunk_id")
            doc_name = doc.metadata.get("doc_name")
            source = doc.metadata.get("source")

            if cid is None:
                if doc.page_content not in [d.page_content for d in expanded]:
                    expanded.append(doc)
                continue
            # Neighbouring seeds share windows; a chunk already merged into the
            # context must not be sent to the model a second time.
            if (source, cid) in seen_chunk_ids:
                continue

            # Fetch surrounding window
            window_chunks = []
            for delta in range(-window_size, window_size + 1):
                target_cid = cid + delta
                if (source, target_cid) in seen_chunk_ids:
                    continue
                if target_cid in self._all_docs_by_id:
                    cand = self._all_docs_by_id[target_cid]
                    sibling_decision, _ = evaluate_access(user_context, cand.metadata or {})
                    if (
                        cand.metadata.get("doc_name") == doc_name
                        and cand.metadata.get("source") == source
                        and (corpus_domain is None or
                             document_domain(cand.metadata) == corpus_domain)
                        and sibling_decision is CorpusAccessDecision.ALLOW
                    ):
                        window_chunks.append(cand)

            if not window_chunks:
                continue

            # Sort window chunks by chunk_id
            window_chunks.sort(key=lambda x: x.metadata.get("chunk_id", 0))

            # Merge text content for RAG context window
            merged_content = "\n---\n".join([c.page_content for c in window_chunks])
            merged_meta = doc.metadata.copy()
            merged_meta["is_expanded"] = True
            merged_meta["window_chunk_ids"] = [c.metadata.get("chunk_id") for c in window_chunks]

            expanded_doc = Document(page_content=merged_content, metadata=merged_meta)
            expanded.append(expanded_doc)
            for c in window_chunks:
                seen_chunk_ids.add((source, c.metadata.get("chunk_id")))

        return expanded
