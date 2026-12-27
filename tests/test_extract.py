import pytest

from vinylverse.director.extract import ExtractError, extract

SCRIPT = '"""Title."""\n\ntemplate("bloom")\nspin()\n'


def test_plan_and_python_block():
    d = extract(f"<plan>\nA rose.\nIt opens on the drop.\n</plan>\n\n```python\n{SCRIPT}```\n")
    assert d.plan == "A rose.\nIt opens on the drop."
    assert d.script == SCRIPT


def test_prefers_the_python_block_over_others():
    d = extract(f"```text\nnot this\n```\n```py\n{SCRIPT}```")
    assert d.script == SCRIPT


def test_any_fence_will_do():
    assert extract(f"Here you go:\n```\n{SCRIPT}```").script == SCRIPT


def test_bare_script_without_fences():
    d = extract(f"<plan>p</plan>\nSure! Here it is.\n\n{SCRIPT}")
    assert d.script == SCRIPT and d.plan == "p"


def test_missing_plan_is_fine():
    assert extract(f"```python\n{SCRIPT}```").plan == ""


@pytest.mark.parametrize("reply", ["I can't help with that.", "```python\nspin()\n```", ""])
def test_no_script(reply):
    with pytest.raises(ExtractError, match="python block"):
        extract(reply)
