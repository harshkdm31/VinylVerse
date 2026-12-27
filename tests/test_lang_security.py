"""Scripts will come from an LLM, so treat every one as hostile."""

import builtins
import random

import pytest

from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.lang.check import ScriptError
from vinylverse.lang.run import build_spec

ESCAPES = [
    "__import__('os').system('echo hi')",
    "template.__globals__",
    "().__class__.__bases__[0].__subclasses__()",
    "getattr(template, '__globals__')",
    "eval('1')",
    "exec('import os')",
    "compile('1', 'x', 'eval')",
    "globals()",
    "open('/etc/passwd').read()",
    "breakpoint()",
    "flash(at=().__class__)",
    "flash(at=section('A').__init__)",
    "flash(at=[x for x in range(10**9)])",
    "flash(at={}.get)",
    "flash(at=f'{1}')",
    "flash(at='a' * 10)",
    "flash(at='a' + 'b')",
    "with open('x') as f: pass",
    "try:\n    pass\nexcept Exception:\n    pass",
    "class X: pass",
    "async def f(): pass",
    "x = yield 1",
    "global drop",
    "del template",
    "assert False",
    "raise SystemExit",
    "while True: pass",
    "flash(at=(drop := 3))",
    "flash(at=1 if True else 2)",
    "flash(at=drop @ drop)",
    "flash(at=drop << 40)",
]


@pytest.fixture
def clock():
    return Clock.from_dict(SHEET)


@pytest.mark.parametrize("line", ESCAPES)
def test_escape_attempts_are_refused(clock, line):
    with pytest.raises(ScriptError):
        build_spec('template("bloom")\n' + line, clock)


def test_no_code_is_ever_executed(clock, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("exec/eval was called")

    monkeypatch.setattr(builtins, "exec", boom)
    monkeypatch.setattr(builtins, "eval", boom)
    build_spec('template("snow_diorama")\nflash(at=drop - beats(2))\nmelt(start=bar(2))', clock)


def test_random_token_soup_only_raises_script_errors(clock):
    rng = random.Random(1234)
    tokens = ["template", "flash", "(", ")", "at", "=", "drop", "beats", "bar", "section", '"B"', ".", "start",
              "+", "-", "*", "/", "1", "2.5", ",", "\n", "x", "import", "os", "__class__", "[", "]", "**", ":",
              "lambda", "def", "'bloom'", "spin", "ripples", "on", '"beats"', "    "]
    for _ in range(3000):
        src = 'template("bloom")\n' + " ".join(rng.choice(tokens) for _ in range(rng.randint(1, 25)))
        try:
            build_spec(src, clock)
        except ScriptError:
            pass
