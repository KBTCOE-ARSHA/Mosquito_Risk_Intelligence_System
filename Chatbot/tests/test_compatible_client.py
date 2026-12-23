from unittest.mock import Mock

import pytest
import requests

from src.llm import create_text_generator


@pytest.fixture
def config(monkeypatch):
    for key, value in dict(LLM_PROVIDER="compatible", LLM_BASE_URL="https://example.test/v1",
                           LLM_MODEL="demo", LLM_API_KEY="dummy-private",
                           ALLOW_EXTERNAL_TEXT="true").items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize("key,value", [
    ("LLM_API_KEY", ""), ("LLM_MODEL", ""), ("LLM_BASE_URL", "http://example.test"),
    ("LLM_BASE_URL", "https://a:b@example.test"), ("ALLOW_EXTERNAL_TEXT", "false"),
])
def test_invalid_settings(config, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError):
        create_text_generator()


@pytest.mark.parametrize("status,body,error", [
    (401, {}, "credentials"), (403, {}, "credentials"), (404, {}, "model"),
    (429, {}, "rate_limit"), (429, {"error": {"code": "insufficient_quota"}}, "quota"),
    (500, {}, "upstream"), (200, {}, "malformed"), (302, {}, "upstream"),
    (200, {"choices": [{"finish_reason": "stop", "message": {"content": "answer"}}]}, None),
    (0, {}, "timeout"),
])
def test_single_attempt(config, monkeypatch, status, body, error):
    client = create_text_generator()
    response = Mock(status_code=status)
    response.json.return_value = body
    post = Mock(return_value=response, side_effect=None if status else requests.Timeout("dummy-private"))
    monkeypatch.setattr(requests.Session, "post", post)
    assert client.is_available()
    post.assert_not_called()
    result = client.generate("question", public=True)
    post.assert_called_once()
    assert post.call_args.args[0] == "https://example.test/v1/chat/completions"
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer dummy-private"
    assert not post.call_args.kwargs["allow_redirects"]
    assert result.get("error_type") == error
    assert result["success"] == (error is None)
    assert "dummy-private" not in repr((client.profile, result))
