import pytest

from fake_server import FakeServer
from vinylverse.director import http
from vinylverse.director.anthropic import Anthropic
from vinylverse.director.llm import LLMError, Message, connect

OK = {"content": [{"type": "text", "text": "template(\"bloom\")"}], "usage": {"input_tokens": 120, "output_tokens": 9}}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    waits = []
    monkeypatch.setattr(http, "sleep", waits.append)
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.delenv("http_proxy", raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    return waits


def test_sends_a_messages_request(monkeypatch):
    server = FakeServer([(200, OK, None)])
    try:
        llm = Anthropic("test-model", api_key="k-123", base_url=server.url)
        reply = llm.complete("be a director", [Message("user", "song brief")], max_tokens=500, temperature=0.5)
    finally:
        server.close()
    req = server.requests[0]
    assert req["path"] == "/v1/messages"
    assert req["headers"]["x-api-key"] == "k-123" and req["headers"]["anthropic-version"] == "2023-06-01"
    assert req["body"] == {"model": "test-model", "max_tokens": 500, "temperature": 0.5, "system": "be a director",
                           "messages": [{"role": "user", "content": "song brief"}]}
    assert reply.text == 'template("bloom")' and (reply.input_tokens, reply.output_tokens) == (120, 9)
    assert reply.model == "anthropic:test-model"


def test_retries_rate_limits_and_server_errors(no_waiting):
    server = FakeServer([(429, {"error": {"message": "slow down"}}, {"retry-after": "3"}),
                         (529, {"error": {"message": "overloaded"}}, None), (200, OK, None)])
    try:
        reply = Anthropic("m", api_key="k", base_url=server.url).complete("s", [Message("user", "u")])
    finally:
        server.close()
    assert reply.text and len(server.requests) == 3
    assert no_waiting == [3.0, 2.0]  # Retry-After first, then backoff


def test_bad_key_fails_at_once():
    server = FakeServer([(401, {"error": {"message": "invalid x-api-key"}}, None)])
    try:
        with pytest.raises(LLMError, match="check the API key.*invalid x-api-key"):
            Anthropic("m", api_key="bad", base_url=server.url).complete("s", [Message("user", "u")])
    finally:
        server.close()
    assert len(server.requests) == 1


def test_gives_up_after_retries():
    server = FakeServer([(500, {"error": {"message": "boom"}}, None)] * 5)
    try:
        with pytest.raises(LLMError, match="after 5 tries"):
            Anthropic("m", api_key="k", base_url=server.url).complete("s", [Message("user", "u")])
    finally:
        server.close()


def test_needs_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        connect("anthropic:some-model")


def test_registered_by_name(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    assert connect("anthropic:some-model").name == "anthropic:some-model"
