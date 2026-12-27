from pathlib import Path

from vinylverse.lang.catalog import BLOCKS
from vinylverse.lang.reference import reference

DOC = Path(__file__).resolve().parent.parent / "docs" / "scene-language.md"


def test_docs_match_the_catalog():
    assert DOC.read_text().rstrip("\n") == reference().rstrip("\n"), (
        "docs/scene-language.md is out of date: run `python -m vinylverse.lang.reference > docs/scene-language.md`")


def test_every_block_is_documented():
    text = reference()
    for name in BLOCKS:
        assert f"### `{name}(" in text
