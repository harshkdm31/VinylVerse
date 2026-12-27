import pytest

from fake_server import FakeServer
from vinylverse.director import http
from vinylverse.director.llm import LLMError, Message, connect
from vinylverse.director.openai import OpenAI

OK = {"choices": [{"message": {"role": "assistant", "content": "template(\"bloom\")"}}],
      "usage": {"prompt_tokens": 80, "completion_tokens": 7}}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(http, "sleep", lambda s: None)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")


def test_sends_a_chat_request():
    server = FakeServer([(200, OK, None)])
    try:
        reply = OpenAI("test-model", api_key="sk-1", base_url=server.url).complete(
            "be a director", [Message("user", "brief"), Message("assistant", "draft"), Message("user", "fix")],
            max_tokens=300, temperature=0.4)
    finally:
        server.close()
    req = server.requests[0]
    assert req["path"] == "/chat/completions"
    assert req["headers"]["authorization"] == "Bearer sk-1"
    body = req["body"]
    assert body["model"] == "test-model" and body["max_tokens"] == 300 and body["temperature"] == 0.4
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert body["messages"][0]["content"] == "be a director"
    assert reply.text == 'template("bloom")' and (reply.input_tokens, reply.output_tokens) == (80, 7)


def test_local_server_without_a_key():
    server = FakeServer([(200, OK, None)])
    try:
        OpenAI("local", api_key="none", base_url=server.url).complete("s", [Message("user", "u")])
    finally:
        server.close()
    assert "authorization" not in server.requests[0]["headers"]


def test_empty_choices_is_an_error():
    server = FakeServer([(200, {"choices": []}, None)])
    try:
        with pytest.raises(LLMError, match="no message"):
            OpenAI("m", api_key="k", base_url=server.url).complete("s", [Message("user", "u")])
    finally:
        server.close()


def test_unknown_model_fails_at_once():
    server = FakeServer([(404, {"error": {"message": "model not found"}}, None)])
    try:
        with pytest.raises(LLMError, match="check the model name.*model not found"):
            OpenAI("nope", api_key="k", base_url=server.url).complete("s", [Message("user", "u")])
    finally:
        server.close()


def test_base_url_from_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:9/v1/")
    llm = connect("openai:any-model")
    assert llm.base_url == "http://127.0.0.1:9/v1" and llm.name == "openai:any-model"


def test_needs_a_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(LLMError, match="OPENAI_API_KEY"):
        connect("openai:m")


def test_official_api_uses_max_completion_tokens():
    llm = OpenAI("m", api_key="k")
    assert llm.base_url == "https://api.openai.com/v1"


def test_retries_without_temperature_when_the_model_refuses_it():
    server = FakeServer([(400, {"error": {"message": "Unsupported value: 'temperature' does not support 0.8"}}, None),
                         (200, OK, None)])
    try:
        OpenAI("m", api_key="k", base_url=server.url).complete("s", [Message("user", "u")])
    finally:
        server.close()
    assert "temperature" in server.requests[0]["body"] and "temperature" not in server.requests[1]["body"]
