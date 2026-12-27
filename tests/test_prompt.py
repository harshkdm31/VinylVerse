from vinylverse.director.prompt import first_request, fix_request, system_prompt
from vinylverse.lang.catalog import BLOCKS


def test_system_prompt_teaches_the_whole_language():
    text = system_prompt()
    for name in BLOCKS:
        assert f"### `{name}(" in text
    assert "<plan>" in text and "```python" in text
    assert "drop" in text and "never quote lyrics" in text
    assert 'template("snow_diorama")' in text  # a worked example


def test_system_prompt_is_a_reasonable_size():
    assert len(system_prompt()) < 25_000  # roughly 6k tokens


def test_requests():
    assert "song brief" in first_request("BRIEF") and first_request("BRIEF").endswith("BRIEF")
    fix = fix_request(["line 3: unknown block 'sparkle'", "nothing happens at the drop"])
    assert "- line 3: unknown block 'sparkle'" in fix and "whole corrected script" in fix
