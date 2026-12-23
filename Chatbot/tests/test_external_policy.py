from types import SimpleNamespace
from unittest.mock import Mock

from src.auth import Role, UserContext
from src import llm


def test_remote_requires_opt_in_and_classified_public_request(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://remote.example")
    monkeypatch.delenv("ALLOW_EXTERNAL_TEXT", raising=False)
    post = Mock(return_value=Mock(status_code=503))
    monkeypatch.setattr(llm.requests, "post", post)
    user = UserContext(Role.COMMUNITY, "anonymous")
    request = SimpleNamespace(user_context=user)
    client = llm.OllamaLLM()
    llm.generate_public(client, "prompt", request)
    post.assert_not_called()
    monkeypatch.setenv("ALLOW_EXTERNAL_TEXT", "true")
    client = llm.OllamaLLM()
    client.generate("unclassified")
    for metadata in ({}, {"classification": "restricted"}):
        llm.generate_public(client, "prompt", request, [SimpleNamespace(metadata=metadata)])
    staff = SimpleNamespace(user_context=UserContext(Role.COMMUNITY, "staff", authenticated=True))
    llm.generate_public(client, "prompt", staff)
    post.assert_not_called()
    llm.generate_public(client, "prompt", request, [SimpleNamespace(metadata={"classification": "public"})])
    post.assert_called_once()
    assert post.call_args.kwargs["allow_redirects"] is False
