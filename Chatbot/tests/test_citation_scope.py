from types import SimpleNamespace

import pytest

from src.answer_verification import verify_grounded_answer


DOCS = [SimpleNamespace(page_content=text) for text in (
    "Aedes breeds in standing water.", "Culex bites at night in Pune.")]


@pytest.mark.parametrize("answer", [
    "Aedes breeds in standing water [Chunk 0].",
    "Aedes breeds in standing water [Chunk 999].",
    "Aedes breeds in standing water [Chunk 1, Chunk 3].",
    "Aedes breeds in standing water [Chunk -1].",
    "Aedes breeds in Pune [Chunk 1].",
    "Aedes bites exclusively at night [Chunk 1].",
    "Aedes mosquitoes have purple wings [Chunk 1].",
    "Aedes breeds in standing water [Chunk 1]. Vaccines cure malaria.",
])
def test_reject_unsupported_claim(answer):
    assert not verify_grounded_answer(answer, DOCS)


def test_supported_combined_citation():
    assert verify_grounded_answer("Aedes breeds in standing water [Chunk 1, Chunk 2].", DOCS)
