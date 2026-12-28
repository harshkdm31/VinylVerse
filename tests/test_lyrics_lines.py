import pytest

from vinylverse.lyrics.lines import LyricLine, for_segment, looks_like_lrc, parse_lrc, plain_text

LRC = """[ar:Someone]
[ti:A Song]
[00:12.50] first line
[00:15.00]second line
[00:20.25][01:05.00] the chorus comes back
[00:24.00]
[00:30.7] after a gap
"""


def test_parses_times_and_repeats():
    lines = parse_lrc(LRC, song_end=90)
    assert [(l.start, l.text) for l in lines] == [
        (12.5, "first line"), (15.0, "second line"), (20.25, "the chorus comes back"),
        (30.7, "after a gap"), (65.0, "the chorus comes back")]
    assert lines[0].end == 15.0
    assert lines[2].end == 24.0  # an empty tagged line ends the one before it
    assert lines[-1].end == 90


def test_offset_tag_shifts_everything():
    lines = parse_lrc("[offset:+500]\n[00:10.00] a\n[00:12.00] b")
    assert lines[0].start == pytest.approx(9.5)


def test_ignores_junk_lines():
    assert parse_lrc("no tags here\n[length: 3:20]\nwords [00:01.00] in the middle") == []


def test_detects_lrc():
    assert looks_like_lrc(LRC) and not looks_like_lrc("just\nplain\nwords")


def test_lines_for_a_segment_are_in_clip_time():
    lines = [LyricLine(10, 14, "a"), LyricLine(14, 22, "b"), LyricLine(22, 30, "c"), LyricLine(40, 44, "d")]
    seg = for_segment(lines, 12.0, 25.0)
    assert [(l.start, l.end, l.text) for l in seg] == [(0.0, 2.0, "a"), (2.0, 10.0, "b"), (10.0, 13.0, "c")]
    assert plain_text(seg) == "a\nb\nc"
    assert seg[0].as_dict() == {"start": 0.0, "end": 2.0, "text": "a"}
