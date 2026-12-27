import pytest

from vinylverse.lang.check import ScriptError, check

GOOD = '''"""Last snow on the record."""

template("snow_diorama")
spin()
ripples(on="beats", strength=0.6)
chorus = section("B").start
snow_cover(start=0, full=drop - beats(2))
"""The lamp post lights just before the drop."""
lamp_post(on=drop - bars(1))
figure(appear=chorus + 0.5, pose="lying")
flash(at=drop)
melt(start=end - bars(2))
'''


def problems(src):
    with pytest.raises(ScriptError) as exc:
        check(src)
    return [str(p) for p in exc.value.problems]


def test_good_script_passes():
    check(GOOD)


@pytest.mark.parametrize("src, words", [
    ("import os", "Import is not allowed"),
    ("def f():\n    pass", "FunctionDef is not allowed"),
    ("for i in range(3):\n    flash(at=i)", "For is not allowed"),
    ("open('x')", "unknown block 'open'"),
    ("flash(at=drop ** 2)", "only + - * /"),
    ("flash(at=(1).real)", "attributes"),
    ("flash(at=[1][0])", "Subscript is not allowed"),
    ("flash(at=(lambda: 1)())", "only plain calls"),
    ("flash(at=x)", "unknown name 'x'"),
    ("flash(*[drop])", "*args"),
    ("flash(**{'at': drop})", "**kwargs"),
    ("flash(at=ripples())", "can't be used inside another call"),
    ("beat(3)", "time functions go inside other calls"),
    ("drop = 4", "'drop' can't be used as a name"),
    ("_x = 4", "'_x' can't be used as a name"),
    ("a, b = 1, 2", "assign to one plain name"),
    ("flash(at=1e9)", "out of range"),
    ("template('" + "x" * 50 + "')", "longer than 40"),
    ("x = 1\nx", "each line must be a call"),
    ("flash(at=section('A').__class__)", "attributes"),
    ("flash(at=", "syntax error"),
])
def test_refused(src, words):
    found = problems(src)
    assert any(words in p for p in found), found


def test_problems_carry_line_numbers():
    found = problems('template("bloom")\nspin()\nimport os\nflash(at=nowhere)')
    assert found[0].startswith("line 3:") and found[1].startswith("line 4:")


def test_size_limits():
    assert "characters" in problems("#" * 7000)[0]
    assert "lines" in problems("\n" * 200)[0]
    assert any("statements" in p for p in problems("\n".join("spin()" for _ in range(70))))


def test_pathological_nesting_is_refused_not_crashed():
    for src in ("flash(at=" + "-" * 5000 + "1)", "flash(at=" + "(" * 3000 + "1" + ")" * 3000 + ")"):
        with pytest.raises(ScriptError):
            check(src)
