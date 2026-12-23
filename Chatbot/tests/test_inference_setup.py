from unittest.mock import Mock

import pytest

from src.llm import TextModelProfile, parse_generation


def test_missing_integration_is_actionable_and_safe(capsys):
    from scripts.check_retrieval_imports import check

    assert check(Mock(side_effect=ImportError("private path"))) == 1
    output = capsys.readouterr().out
    assert "langchain_chroma" in output and "langchain_huggingface" in output
    assert "private path" not in output


def test_provider_never_silently_falls_back(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "unknown")
    with pytest.raises(ValueError):
        TextModelProfile.from_env()


def test_incomplete_generation_is_never_an_answer():
    response = Mock(status_code=200)
    response.json.return_value = {"response": "partial", "done": False}
    data, error = parse_generation(response)
    assert not data and error


@pytest.mark.parametrize("name,value", [
    ("OLLAMA_TIMEOUT", "nan"), ("OLLAMA_NUM_CTX", "0"),
    ("OLLAMA_MAX_OUTPUT_TOKENS", "-1"), ("OLLAMA_TEMPERATURE", "inf"),
    ("ASK_INFERENCE_BUDGET_SECONDS", "0"), ("OLLAMA_BASE_URL", "http://user:secret@host"),
])
def test_invalid_profile_is_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        TextModelProfile.from_env()


def test_factory_preserves_snapshot(monkeypatch):
    from src.llm import create_text_generator

    profile = TextModelProfile.from_env()
    monkeypatch.setenv("OLLAMA_MODEL", "changed")
    assert create_text_generator(profile).model == profile.model
