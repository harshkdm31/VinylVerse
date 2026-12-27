from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.director.review import errors, review
from vinylverse.director.sandbox import RenderCheck
from vinylverse.scenes import example, load_scene


def issues_for(src, lyrics="", check=None):
    clock = Clock.from_dict(SHEET)
    return review(load_scene(src, clock), clock, check, lyrics)


def messages(issues, level):
    return [i.message for i in issues if i.level == level]


def test_examples_have_no_errors():
    for name in ("classic", "last_snow", "let_it_ripple", "bloom"):
        assert errors(issues_for(example(name))) == [], name


def test_missing_spin_ripples_and_drop_are_errors():
    found = errors(issues_for('template("bloom")\nrose(bloom=end)'))
    assert any("never turns" in m for m in found)
    assert any("beat isn't visible" in m for m in found)
    assert any("nothing happens at the drop" in m for m in found)


def test_frozen_test_render_is_an_error():
    still = RenderCheck(True, frames=[{"t": 0, "brightness": 0.3, "motion": 0},
                                      {"t": 1, "brightness": 0.3, "motion": 0.0001}])
    assert any("frozen" in m for m in errors(issues_for(example("classic"), check=still)))


def test_quoting_lyrics_is_an_error():
    lyrics = "Under the silver lights we dance until the morning comes again"
    src = example("classic").replace('"""The classic', '"""we dance until the morning comes again. The classic')
    assert any("quotes the lyrics" in m for m in errors(issues_for(src, lyrics)))
    assert not errors(issues_for(example("classic"), lyrics))


def test_warnings():
    src = '''template("snow_diorama")
spin()
ripples()
flash(at=drop)
flash(at=drop)
flash(at=drop)
flash(at=drop)
flash(at=end)
"""This note is far too long to read as a caption under the scene while the record turns."""
'''
    found = messages(issues_for(src), "warning")
    assert any("uses none of its own pieces" in m for m in found)
    assert any("moments within one beat" in m for m in found)
    assert any("last half second" in m for m in found)
    assert any("one short line" in m for m in found)
