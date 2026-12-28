import pytest

from test_clock import SHEET
from vinylverse.director.brief import SongInfo
from vinylverse.director.direct import DirectorError, direct
from vinylverse.director.llm import FakeLLM, LLMError
from vinylverse.scenes import example


def answer(script, plan="An image.\nIt changes on the drop."):
    return f"<plan>\n{plan}\n</plan>\n\n```python\n{script}```\n"


GOOD = answer(example("last_snow"))
NO_DROP = answer('template("bloom")\nspin()\nripples()\nrose(bud=0, bloom=end)\n')
BAD_LANGUAGE = answer('template("bloom")\nspin()\nsparkle(at=drop)\n')


def test_accepts_a_good_first_answer():
    llm = FakeLLM([GOOD])
    result = direct(SHEET, SongInfo(title="Test"), llm, sandbox=False)
    assert result.script.startswith('"""Last snow') and result.plan.startswith("An image.")
    assert result.spec.template == "snow_diorama" and len(result.attempts) == 1
    system, messages = llm.calls[0]
    assert "### `snow_cover(" in system and 'Song: "Test"' in messages[0].content


def test_fixes_its_own_mistakes_with_feedback():
    llm = FakeLLM([BAD_LANGUAGE, NO_DROP, GOOD])
    result = direct(SHEET, SongInfo(), llm, sandbox=False)
    assert [a.stage for a in result.attempts] == ["language", "review", ""]
    feedback_1 = llm.calls[1][1][-1].content
    assert "unknown block 'sparkle'" in feedback_1 and "whole corrected script" in feedback_1
    assert "nothing happens at the drop" in llm.calls[2][1][-1].content
    # The conversation keeps every draft so the model fixes rather than restarts.
    assert [m.role for m in llm.calls[2][1]] == ["user", "assistant", "user", "assistant", "user"]


def test_answer_without_a_script_is_retried():
    result = direct(SHEET, SongInfo(), FakeLLM(["Sorry, here is my idea in words.", GOOD]), sandbox=False)
    assert result.attempts[0].stage == "answer"


def test_lyric_quotes_are_sent_back():
    lyrics = "snow on the record and the light keeps burning on"
    quoting = GOOD.replace('"""Last snow on the record."""', '"""snow on the record and the light keeps."""')
    result = direct(SHEET, SongInfo(lyrics=lyrics), FakeLLM([quoting, GOOD]), sandbox=False)
    assert result.attempts[0].stage == "review" and "quotes the lyrics" in result.attempts[0].problems[0]


def test_gives_up_after_the_last_attempt():
    with pytest.raises(DirectorError, match="after 4 attempts") as exc:
        direct(SHEET, SongInfo(), FakeLLM([BAD_LANGUAGE] * 4), sandbox=False)
    assert len(exc.value.attempts) == 4 and exc.value.model == "fake:model"


def test_model_failure_is_reported_with_attempts_so_far():
    def broken(system, messages):
        raise LLMError("401 from the provider (check the API key)")

    with pytest.raises(DirectorError, match="check the API key"):
        direct(SHEET, SongInfo(), FakeLLM([broken]), sandbox=False)


def test_sandbox_render_is_part_of_the_gates():
    result = direct(SHEET, SongInfo(), FakeLLM([GOOD]), sandbox=True)
    assert result.attempts[0].frames and result.attempts[0].render_seconds > 0


def test_progress_log():
    lines = []
    direct(SHEET, SongInfo(), FakeLLM([BAD_LANGUAGE, GOOD]), sandbox=False, log=lines.append)
    assert lines[0] == "attempt 1: asking fake:model" and "language problems" in lines[1] and "accepted" in lines[-1]
