"""
Response Formatter (Phase 2.4.1)
Mosquito RAG Nashik

The SOLE presentation layer for all pipeline outputs.
Converts UnifiedResponse objects into polished, user-facing text.

Responsibilities:
    - Strip raw JSON, chunk metadata, and internal debug info from answers.
    - Render citations as numbered footnotes from the sources list.
    - Apply reusable templates for error and refusal responses.
    - Format structured data results into readable prose.
    - Produce consistent CLI display output.

Design:
    - _role attribute defaults to "government" — placeholder for future
      Government/Citizen response styles. No role switching is implemented.
    - Works with both UnifiedResponse objects and legacy dicts (backward compat).
"""

from __future__ import annotations

import re
from typing import Any, Dict, Union

from src.response_schema import UnifiedResponse, REFUSAL_ANSWER


# ── Answer Sanitization (Task 8 Integration Surface) ──────────────────

def strip_model_preamble(text: str) -> str:
    # Remove common model preambles while preserving any factual sentence that
    # follows them. These phrases describe prompt mechanics, not the answer.
    return re.sub(
        r'(?im)^\s*(?:based on|according to)\s+(?:the\s+)?(?:provided|retrieved|available)\s+'
        r'(?:context|data|documents?|information)\s*[,;:]?\s*',
        '',
        text,
    )


def sanitize_answer_text(text: str) -> str:
    """
    Clean backend answer text before it crosses the integration boundary.

    Strips:
        - Chunk metadata headers ([Chunk N] | Source: ...)
        - Offline fallback technical guidance banners
        - Inline chunk citation markers ([Chunk N])
        - Standalone JSON arrays/objects from raw data dumps
        - Internal debug markers (DEBUG:, INTERNAL:, METADATA:)
    Preserves:
        - Legitimate answer prose, numbers, ward names, and markdown formatting.
    """
    if not text:
        return ""

    sanitized = strip_model_preamble(text)

    # Remove chunk metadata headers that leaked into the answer
    # e.g., "[Chunk 1] | Source: who_guidelines.pdf | Chunk ID: 5"
    sanitized = re.sub(
        r'^\s*\[Chunk\s+\d+\]\s*(?:\||Source:).*$',
        '',
        sanitized,
        flags=re.MULTILINE | re.IGNORECASE,
    )


    # Remove inline chunk-header fragments a model copied mid-sentence, e.g.
    # "... at dawn/dusk. | Source: raw/docs/x.txt | Chunk ID: 50 | Page: 1"
    sanitized = re.sub(
        r'\s*\|?\s*Source:\s*[^|\n]*\|\s*Chunk ID:\s*\d+(?:\s*\|\s*Page:\s*\w+)?',
        '',
        sanitized,
        flags=re.IGNORECASE,
    )

    # Remove standalone or inline chunk markers e.g. "[Chunk 1]"
    sanitized = re.sub(
        r'\[\s*Chunk\s*\d+(?:\s*,\s*Chunk\s*\d+)*\s*\]',
        '',
        sanitized,
        flags=re.IGNORECASE,
    )

    # Remove standalone JSON arrays that look like raw data dumps
    sanitized = re.sub(
        r'^\s*\[[\s\S]*?\{[\s\S]*?\}[\s\S]*?\]\s*$',
        '',
        sanitized,
        flags=re.MULTILINE,
    )

    # Remove DEBUG/INTERNAL markers
    sanitized = re.sub(
        r'^\s*(?:DEBUG|INTERNAL|METADATA)\s*:.*$',
        '',
        sanitized,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    # Strip prompt/fallback headings and internal result labels if a model echoes
    # them. Provenance remains in response metadata, not in user-facing prose.
    sanitized = re.sub(
        r'^\s*(?:GENERAL ANSWER|ANSWER|RETRIEVED TECHNICAL GUIDANCE|'
        r'DATABASE RESULT(?:\s*\(VERIFIED\))?|DATABASE FACTS|DATABASE METRICS|'
        r'RELEVANT GUIDANCE CHUNKS|GUIDANCE CONTEXT)\s*:?\s*$',
        '',
        sanitized,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    sanitized = re.sub(
        r'^\s*(?:CAPABILITY|ANSWER_MODE|DATA_OUTCOME|ROUTE|INTERNAL STATUS)\s*:.*$',
        '',
        sanitized,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    # Clean up empty chunk divider artifacts ("---") left by fallback blocks
    sanitized = re.sub(r'^\s*---\s*$', '', sanitized, flags=re.MULTILINE)

    # A small model sometimes answers from the evidence and then appends the
    # canonical refusal line. Keep the refusal only when it is the whole answer.
    refusal = re.compile(r"^\s*I don't have enough information in the provided documents\.?\s*$", re.MULTILINE)
    if refusal.sub('', sanitized).strip() and refusal.search(sanitized):
        sanitized = refusal.sub('', sanitized)

    # Remove exact repeated lines/sentences without paraphrasing or changing any
    # grounded facts. This catches small-model repetition deterministically.
    seen_lines = set()
    cleaned_lines = []
    for line in sanitized.splitlines():
        stripped = line.strip()
        if not stripped:
            cleaned_lines.append("")
            continue
        line_key = re.sub(r'\s+', ' ', stripped).casefold()
        if line_key in seen_lines:
            continue
        seen_lines.add(line_key)
        if not re.match(r'^(?:[-*]|\d+[.)])\s+', stripped):
            seen_sentences = set()
            sentences = []
            for sentence in re.split(r'(?<=[.!?।])\s+', stripped):
                sentence_key = re.sub(r'\s+', ' ', sentence).casefold()
                if sentence_key and sentence_key not in seen_sentences:
                    seen_sentences.add(sentence_key)
                    sentences.append(sentence)
            stripped = " ".join(sentences)
        cleaned_lines.append(stripped)
    sanitized = "\n".join(cleaned_lines)

    # Repair spaces left after inline citation removal.
    sanitized = re.sub(r'\s+([,.;:!?।])', r'\1', sanitized)

    # Collapse multiple blank lines into at most two
    sanitized = re.sub(r'\n{3,}', '\n\n', sanitized)

    return sanitized.strip()


class ResponseFormatter:
    """
    Formats internal pipeline responses into polished user-facing output.

    This is the ONLY module that should produce text shown to end users.
    """

    def __init__(self, role: str = "government"):
        """
        Args:
            role: Response style role. Currently only "government" is
                  supported. Designed for future "citizen" style without
                  implementing role switching now.
        """
        self._role = role

    # ── Public API ──────────────────────────────────────────────────

    def format_cli(self, response: Union[UnifiedResponse, Dict[str, Any]]) -> str:
        """
        Format a response for CLI terminal display.

        Accepts either a UnifiedResponse or a legacy dict with
        {answer, sources, metadata} keys.

        Returns:
            Human-readable string for terminal output.
        """
        if isinstance(response, dict):
            return self._format_dict_cli(response)

        answer_text = self._sanitize_answer(response.answer)

        lines = []

        # ── Answer ──
        lines.append("")
        lines.append("=" * 70)
        lines.append("  ANSWER")
        lines.append("=" * 70)
        lines.append("")
        lines.append(answer_text)

        # ── Sources ──
        lines.append("")
        lines.append("-" * 70)
        lines.append("  SOURCES")
        lines.append("-" * 70)

        if response.sources:
            for i, src in enumerate(response.sources, 1):
                parts = [f"  [{i}] {src.document}"]
                if src.chunk_id is not None:
                    parts.append(f"Chunk ID: {src.chunk_id}")
                if src.page is not None:
                    parts.append(f"Page: {src.page}")
                lines.append(" | ".join(parts))
        else:
            lines.append("  No source documents available.")

        # ── Metadata ──
        meta = response.metadata
        lines.append("")
        lines.append("-" * 70)
        lines.append(
            f"  Model: {meta.model} | "
            f"Chunks: {meta.num_chunks_used} | "
            f"LLM Latency: {meta.llm_ms:.0f} ms"
        )
        lines.append("=" * 70)
        lines.append("")

        return "\n".join(lines)

    def format_conversational(self, response: UnifiedResponse) -> str:
        """
        Format a response as conversational text (for future API/UI use).

        Returns a clean answer string with inline citation footnotes,
        suitable for chat interfaces.
        """
        answer_text = self._sanitize_answer(response.answer)

        # Append citation footnotes if sources exist
        if response.sources:
            footnotes = []
            for i, src in enumerate(response.sources, 1):
                footnote = f"[{i}] {src.document}"
                if src.page is not None:
                    footnote += f", p. {src.page}"
                footnotes.append(footnote)
            answer_text += "\n\nSources:\n" + "\n".join(footnotes)

        return answer_text

    # ── Answer Sanitization ─────────────────────────────────────────

    def _sanitize_answer(self, text: str) -> str:
        """Clean answer text for user presentation using shared sanitize_answer_text."""
        return sanitize_answer_text(text)

    # ── Legacy Dict Support ─────────────────────────────────────────

    def _format_dict_cli(self, result: Dict[str, Any]) -> str:
        """
        Format a legacy dict {answer, sources, metadata} for CLI display.

        This preserves exact backward compatibility with the original
        AnswerFormatter.format_display() output.
        """
        lines = []

        # ── Answer ──
        lines.append("")
        lines.append("=" * 70)
        lines.append("  ANSWER")
        lines.append("=" * 70)
        lines.append("")
        lines.append(self._sanitize_answer(result.get("answer", "")))

        # ── Sources ──
        lines.append("")
        lines.append("-" * 70)
        lines.append("  SOURCES")
        lines.append("-" * 70)

        sources = result.get("sources", [])
        if sources:
            for i, src in enumerate(sources, 1):
                parts = [f"  [{i}] {src['document']}"]
                if src.get("chunk_id") is not None:
                    parts.append(f"Chunk ID: {src['chunk_id']}")
                if src.get("page") is not None:
                    parts.append(f"Page: {src['page']}")
                lines.append(" | ".join(parts))
        else:
            lines.append("  No source documents available.")

        # ── Metadata ──
        meta = result.get("metadata", {})
        lines.append("")
        lines.append("-" * 70)
        lines.append(
            f"  Model: {meta.get('model', 'N/A')} | "
            f"Chunks: {meta.get('num_chunks_used', 0)} | "
            f"LLM Latency: {meta.get('latency_ms', meta.get('llm_ms', 0)):.0f} ms"
        )
        lines.append("=" * 70)
        lines.append("")

        return "\n".join(lines)
