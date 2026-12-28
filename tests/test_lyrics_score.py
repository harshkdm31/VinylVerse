import pytest

from vinylverse.bakeoff.lyrics_score import score, word_error_rate, words
from vinylverse.lyrics.lines import LyricLine
from vinylverse.lyrics.lrclib import Lyrics


def test_words_normalise_case_and_punctuation():
    assert words("Don't stop, BELIEVIN’!") == ["don't", "stop", "believin"]


@pytest.mark.parametrize("ref, hyp, wer", [
    ("a b c d", "a b c d", 0.0),
    ("a b c d", "a x c d", 0.25),
    ("a b c d", "a c d", 0.25),
    ("a b c d", "a b b c d", 0.25),
    ("a b c d", "", 1.0),
    ("", "", 0.0),
])
def test_word_error_rate(ref, hyp, wer):
    assert word_error_rate(ref.split(), hyp.split()) == pytest.approx(wer)


def lines(*items):
    return Lyrics("x", [LyricLine(t, t + 2, text) for t, text in items])


def test_synced_score_matches_lines_and_measures_offsets():
    ref = lines((10.0, "cold light on the window"), (14.0, "and nothing moves"), (18.0, "until the morning"))
    found = lines((10.3, "cold light on a window"), (15.2, "and nothing moves"))
    s = score(ref, found)
    assert s.reference_words == 11
    assert s.lines_matched == pytest.approx(2 / 3)
    assert s.median_offset == pytest.approx(0.75)
    assert s.within_half_second == pytest.approx(1 / 3)
    assert 0 < s.wer < 0.5


def test_plain_source_gets_only_a_word_score():
    s = score(lines((1, "one two three")), Lyrics("lrclib", plain="one two three"))
    assert s.wer == 0 and s.lines_matched is None


def test_nothing_found_scores_worst():
    s = score(lines((1, "one two")), None)
    assert s.wer == 1.0 and s.lines_matched == 0.0
    assert s.as_dict()["wer"] == 1.0
