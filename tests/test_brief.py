from test_clock import SHEET
from vinylverse.director.brief import LYRICS_LIMIT, SongInfo, make_brief


def test_brief_describes_the_clip():
    text = make_brief(SHEET, SongInfo(title="Test Song", artist="Someone", hint="cozy winter"))
    assert 'Song: "Test Song" by Someone' in text
    assert "4.0 s" in text and "120 BPM" in text and "upbeat" in text
    assert "Drop: at 2.00 s (bar 2)" in text
    assert "A    0.00–  2.00 s  bars 1–1  energy medium (0.40)" in text
    assert "B    2.00–  4.00 s  bars 2–2  energy high (0.90)" in text
    assert "Loudness per bar" in text and "builds up" in text
    assert "Style the user asked for: cozy winter" in text
    assert "No lyrics given" in text


def test_lyrics_are_trimmed_and_flagged():
    text = make_brief(SHEET, SongInfo(lyrics="la " * 2000))
    assert "never quote them" in text
    assert text.count("la ") <= LYRICS_LIMIT // 3 + 1 and "[...]" in text


def test_no_drop():
    sheet = dict(SHEET, drop=None)
    assert "Drop: none detected" in make_brief(sheet, SongInfo())
