import pytest

from vinylverse.director.llm import FakeLLM, LLMError, Message, connect


def test_fake_replays_in_order_and_records_calls():
    llm = FakeLLM(["one", lambda system, msgs: f"echo {msgs[-1].content}"])
    assert llm.complete("sys", [Message("user", "hi")]).text == "one"
    assert llm.complete("sys", [Message("user", "again")]).text == "echo again"
    assert len(llm.calls) == 2 and llm.calls[1][1][-1].content == "again"
    with pytest.raises(LLMError):
        llm.complete("sys", [])


def test_connect_parses_provider_and_model():
    llm = connect("fake:test-model", replies=["x"])
    assert llm.name == "fake:test-model"


@pytest.mark.parametrize("spec, words", [
    ("nocolon", "provider:model"),
    ("mystery:model", "unknown provider"),
    ("fake:", "model name is missing"),
])
def test_connect_errors(spec, words):
    with pytest.raises(LLMError, match=words):
        connect(spec)
