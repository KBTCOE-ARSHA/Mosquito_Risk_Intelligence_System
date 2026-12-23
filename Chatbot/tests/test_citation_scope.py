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


def test_unsupported_attribute_cannot_hide_inside_supported_claim():
    doc = SimpleNamespace(page_content="Aedes aegypti breeds in stagnant water containers.")
    assert not verify_grounded_answer(
        "Aedes aegypti has purple wings and breeds in stagnant water containers [Chunk 1].", [doc])
    doc.page_content = "Aedes aegypti has purple wings and breeds in stagnant water containers."
    assert verify_grounded_answer("Aedes aegypti has purple wings [Chunk 1].", [doc])


@pytest.mark.parametrize("reply", [
    "Aedes aegypti has purple wings and breeds in stagnant water containers [Chunk 1].",
    "Aedes aegypti breeds in stagnant water containers [Chunk 9].",
])
def test_unsupported_output_cannot_survive_pipeline_verification(reply):
    from tests.test_pipeline_routes import build_fake_pipeline
    pipeline = build_fake_pipeline()
    pipeline.llm.generate.return_value.update(response=reply, success=True)
    result = pipeline.answer("Where does Aedes aegypti breed?")
    assert result["metadata"]["answer_mode"] == "grounded_insufficient"
    assert "purple" not in result["answer"]
    assert pipeline.llm.generate.call_count == 1
