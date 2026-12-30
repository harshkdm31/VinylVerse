from vinylverse.discover.hooks import find_hook, normalise
from vinylverse.lyrics.lines import LyricLine


def song(*texts, gap=3.0):
    return [LyricLine(i * gap, (i + 1) * gap, t) for i, t in enumerate(texts)]


VERSE = ["walking down the empty road", "streetlights hum a quiet tune", "nobody knows where I go"]
CHORUS = ["and the snow keeps falling", "falling over me", "oh the snow keeps falling!", "till I'm free"]


def test_normalise():
    assert normalise("Oh, the SNOW keeps fallin'!") == normalise("the snow keeps fallin") == "the snow keeps fallin"
    assert normalise("go go go go now") == "go now"


def test_hook_is_the_most_repeated_line_and_starts_at_its_chorus():
    lines = song(*VERSE, *CHORUS, *VERSE[::-1][:2], "a new verse line here", *CHORUS, "bridge part one", *CHORUS)
    hook = find_hook(lines)
    assert hook.count == 6  # both wordings of the snow line
    assert "snow keeps falling" in hook.line
    chorus_starts = [i * 3.0 for i, l in enumerate(lines) if l.text == CHORUS[0]]
    assert hook.starts == chorus_starts


def test_close_wordings_count_as_the_same_line():
    lines = song("I can't stop thinking about you tonight", "verse one", "verse two",
                 "I cant stop thinkin about you tonight", "verse three", "verse four",
                 "i can't stop thinking 'bout you tonight")
    hook = find_hook(lines)
    assert hook.count == 3 and hook.starts == [0.0, 9.0, 18.0]


def test_nothing_repeats():
    assert find_hook(song("one line here", "another line there", "oh", "oh", "yeah")) is None
    assert find_hook([]) is None
