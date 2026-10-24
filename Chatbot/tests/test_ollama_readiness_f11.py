"""F11: readiness must match the exact configured Ollama model tag."""
from unittest.mock import MagicMock, patch

import pytest

from src.llm import OllamaLLM


def _available(configured, installed):
    resp = MagicMock(status_code=200)
    resp.json.return_value = {"models": [{"name": n} for n in installed]}
    with patch("src.llm.requests.get", return_value=resp):
        return OllamaLLM(model=configured, base_url="http://localhost:11434").is_available()


@pytest.mark.parametrize("configured,installed,expected", [
    ("llama3.2:3b", ["llama3.2:1b"], False),
    ("llama3.2:3b", ["llama3.2:3b-instruct-q4_0"], False),
    ("llama3.2:3b", ["llama3.2:1b", "llama3.2:3b"], True),
    ("llama3.2:3b", ["xllama3.2:3b"], False),
    ("llama3.2", ["llama3.2:latest"], True),
    ("llama3.2", ["llama3.2:1b"], False),
    ("llama3.2:latest", ["llama3.2"], True),
    ("llama3.2:3b", [], False),
])
def test_exact_tag(configured, installed, expected):
    assert _available(configured, installed) is expected
