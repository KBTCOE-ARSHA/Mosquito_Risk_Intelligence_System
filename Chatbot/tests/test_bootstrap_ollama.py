"""Offline bootstrap checks. No real model pulls, generation or database writes."""
import sys
from unittest.mock import Mock

import pytest
import requests

from scripts import bootstrap
from src import llm


def reply(status, data):
    return Mock(status_code=status, json=Mock(return_value=data))


@pytest.fixture
def generate(monkeypatch):
    monkeypatch.setattr(bootstrap, "failures", [])
    for name in ("check_python", "check_modules", "prepare_structured", "prepare_retrieval", "check_optional"):
        monkeypatch.setattr(bootstrap, name, Mock(return_value=True))
    monkeypatch.setattr(bootstrap.shutil, "which", lambda _: None)
    monkeypatch.setattr(sys, "argv", ["bootstrap.py", "--require-ollama"])
    monkeypatch.setattr(requests, "get", Mock(return_value=reply(200, {"models": [{"name": llm.OLLAMA_MODEL}]})))
    post = Mock(return_value=reply(200, {"done": True, "response": "OK"}))
    monkeypatch.setattr(requests, "post", post)
    return post


@pytest.mark.parametrize("result", [
    reply(503, {"done": True, "response": "OK"}),
    reply(200, {"error": "private detail", "done": True, "response": "OK"}),
    reply(200, []), reply(200, {}), reply(200, {"response": "partial"}),
    reply(200, {"done": False, "response": "partial"}),
    reply(200, {"done": 1, "response": "OK"}),
    reply(200, {"done": True, "response": "  "}),
    reply(200, {"done": True, "response": 42}),
    Mock(status_code=200, json=Mock(side_effect=ValueError("private detail"))),
    requests.Timeout(), requests.ConnectionError("private detail"),
])
def test_failed_generation_blocks_release(generate, result, capsys):
    generate.side_effect = [result, result]
    runtime = llm.OllamaLLM().generate("probe")
    assert not runtime["success"] and not runtime["response"]
    assert "private detail" not in runtime["error"]
    assert bootstrap.main() == 1
    assert bootstrap.failures == ["ollama warm-up"]
    output = capsys.readouterr().out
    assert "private detail" not in output
    assert "[OK  ] ollama warm-up" not in output


def test_completed_generation_passes_without_vision(generate, capsys):
    assert bootstrap.main() == 0
    assert "[OK  ] ollama warm-up" in capsys.readouterr().out
    payload = generate.call_args.kwargs["json"]
    assert payload["model"] == llm.OLLAMA_MODEL
    assert payload["stream"] is False
    assert payload["options"]["num_ctx"] == llm.TextModelProfile.from_env().context_tokens


@pytest.mark.parametrize("tags", [reply(503, {}), reply(200, {"models": []}), requests.Timeout()])
def test_missing_model_blocks_release(generate, tags):
    requests.get.side_effect = [tags]
    assert bootstrap.main() == 1
    generate.assert_not_called()


def test_demo_warns_and_read_only_skips_generation(generate, capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["bootstrap.py", "--check"])
    assert bootstrap.main() == 0
    generate.assert_not_called()
    sys.argv.pop()
    generate.return_value = reply(503, {})
    assert bootstrap.main() == 0
    assert "[WARN] ollama warm-up: generation returned HTTP 503" in capsys.readouterr().out


def test_strict_read_only_combination_rejected(generate):
    sys.argv.append("--check")
    with pytest.raises(SystemExit) as exc:
        bootstrap.main()
    assert exc.value.code == 2
    generate.assert_not_called()
