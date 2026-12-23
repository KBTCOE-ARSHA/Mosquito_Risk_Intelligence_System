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


@pytest.mark.parametrize("exc,category", [
    (requests.ConnectTimeout, "connect_timeout"),
    (requests.ReadTimeout, "read_timeout"),
    (requests.ConnectionError, "connection"),
])
def test_transport_categories(config, monkeypatch, exc, category):
    monkeypatch.setattr(requests.Session, "post", Mock(side_effect=exc("private")))
    result = create_text_generator().generate("question", public=True)
    assert result["error_type"] == category
    assert "private" not in str(result)


def test_rate_limit_blocks_repeated_transport_until_cooldown(config, monkeypatch):
    from src import llm
    now = Mock(return_value=10)
    monkeypatch.setattr(llm, "monotonic", now, raising=False)
    reply = Mock(status_code=429, headers={"Retry-After": "12"})
    reply.json.return_value = {}
    post = Mock(return_value=reply)
    monkeypatch.setattr(requests.Session, "post", post)
    client = create_text_generator()
    assert client.generate("one", public=True)["retry_after"] == 12
    now.return_value = 15
    assert client.generate("two", public=True)["retry_after"] == 7
    post.assert_called_once()
    now.return_value = 23
    client.generate("three", public=True)
    assert post.call_count == 2
