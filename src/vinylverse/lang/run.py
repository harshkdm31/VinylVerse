"""Interpreter: turn a checked script into a SceneSpec.

This walks the syntax tree itself, node by node. It never calls ``exec``
or ``eval``, so a script can only do what the catalog describes. Times are
resolved against the song's Clock, so ``drop - beats(2)`` becomes seconds.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

import numpy as np

from ..clock import Clock
from .catalog import BLOCKS
from .check import Problem, ScriptError, check
from .spec import Effect, SceneSpec


@dataclass(frozen=True)
class _Section:
    start: float
    end: float


class _Fail(Exception):
    def __init__(self, node: ast.AST, message: str):
        self.problem = Problem(getattr(node, "lineno", 1), message)


def build_spec(source: str, clock: Clock) -> SceneSpec:
    """Check a script and resolve it into a SceneSpec for this song's timing."""
    tree = check(source)
    return _Interpreter(clock).run(tree, source)


def drop_time(clock: Clock) -> float:
    """The drop, or if there is none, the bar line with the biggest jump in loudness."""
    if clock.drop is not None:
        return float(clock.drop)
    if not len(clock.downbeats):
        return clock.duration / 2
    span = 2 * clock.period
    rise = [clock.energy_at(b + span / 2) - clock.energy_at(max(0.0, b - span / 2)) for b in clock.downbeats]
    return float(clock.downbeats[int(np.argmax(rise))])


class _Interpreter:
    def __init__(self, clock: Clock):
        self.clock = clock
        self.names: dict[str, float] = {}
        self.problems: list[Problem] = []

    def run(self, tree: ast.Module, source: str) -> SceneSpec:
        body = list(tree.body)
        title = ""
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            title = body[0].value.value.strip().splitlines()[0] if body[0].value.value.strip() else ""
            body = body[1:]

        effects: list[Effect] = []
        template = None
        for stmt in body:
            try:
                if isinstance(stmt, ast.Assign):
                    value = self.value(stmt.value)
                    if not isinstance(value, float):
                        raise _Fail(stmt, "a name can only hold a time or a number")
                    self.names[stmt.targets[0].id] = value
                elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                    effect = self.block(stmt.value)
                    if effect.name == "template":
                        if template is not None:
                            raise _Fail(stmt, "template(...) can only be called once")
                        if effects:
                            raise _Fail(stmt, "template(...) must be the first call")
                        template = effect
                    elif template is None:
                        raise _Fail(stmt, "start the script with template(...)")
                    elif effect.block.once and any(e.name == effect.name for e in effects):
                        raise _Fail(stmt, f"{effect.name}(...) can only be called once")
                    else:
                        effects.append(effect)
            except _Fail as f:
                self.problems.append(f.problem)
        if template is None and not self.problems:
            self.problems.append(Problem(1, "the script needs template(...) as its first call"))
        if self.problems:
            raise ScriptError(self.problems)

        name = template.params["name"]
        palette = SceneSpec.resolve_palette(name, template.params["palette"])
        return SceneSpec(name, palette, effects, title=title, source=source)

    # --- blocks -------------------------------------------------------------

    def block(self, node: ast.Call) -> Effect:
        block = BLOCKS[node.func.id]
        if len(node.args) > len(block.params):
            raise _Fail(node, f"{block.name}() takes at most {len(block.params)} values")
        given: dict[str, ast.expr] = {}
        for param, arg in zip(block.params, node.args):
            given[param.name] = arg
        for kw in node.keywords:
            if block.param(kw.arg) is None:
                names = ", ".join(p.name for p in block.params) or "nothing"
                raise _Fail(node, f"{block.name}() has no '{kw.arg}'; it takes {names}")
            if kw.arg in given:
                raise _Fail(node, f"{kw.arg} is given twice")
            given[kw.arg] = kw.value

        params: dict[str, object] = {}
        for p in block.params:
            if p.name not in given:
                if p.required:
                    raise _Fail(node, f"{block.name}() needs {p.name}=")
                params[p.name] = self.default(p)
                continue
            raw = self.value(given[p.name])
            params[p.name] = self.coerce(block.name, p, raw, given[p.name])
        return Effect(block.name, params, node.lineno)

    def default(self, p):
        if p.kind == "time":
            return self.clock.duration if p.default == "end" else float(p.default)
        return p.default

    def coerce(self, block: str, p, raw, node):
        where = f"{block}({p.name}=...)"
        if p.kind == "choice":
            if not isinstance(raw, str) or raw not in p.choices:
                raise _Fail(node, f"{where} must be one of {', '.join(repr(c) for c in p.choices)}")
            return raw
        if not isinstance(raw, float):
            raise _Fail(node, f"{where} must be a number")
        if p.kind == "time":
            # Times a little outside the clip are clamped: "end + beats(1)" just means the end.
            return float(min(max(raw, 0.0), self.clock.duration))
        if p.kind == "int":
            if raw != int(raw):
                raise _Fail(node, f"{where} must be a whole number")
            raw = float(int(raw))
        if not (p.lo <= raw <= p.hi):
            raise _Fail(node, f"{where} must be between {p.lo:g} and {p.hi:g}")
        return int(raw) if p.kind == "int" else raw

    # --- values -------------------------------------------------------------

    def value(self, node: ast.expr):
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool) or v is None:
                raise _Fail(node, "true/false/None values are not used by any block")
            return float(v) if isinstance(v, (int, float)) else v
        if isinstance(node, ast.Name):
            if node.id == "start":
                return 0.0
            if node.id == "end":
                return float(self.clock.duration)
            if node.id == "drop":
                return drop_time(self.clock)
            return self.names[node.id]
        if isinstance(node, ast.UnaryOp):
            v = self.number(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.BinOp):
            a, b = self.number(node.left), self.number(node.right)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if b == 0:
                raise _Fail(node, "division by zero")
            return a / b
        if isinstance(node, ast.Attribute):
            section = self.value(node.value)
            return float(getattr(section, node.attr))
        if isinstance(node, ast.Call):
            return self.time_call(node)
        raise _Fail(node, "unsupported value")

    def number(self, node: ast.expr) -> float:
        v = self.value(node)
        if not isinstance(v, float):
            raise _Fail(node, "expected a number or a time")
        return v

    def time_call(self, node: ast.Call):
        name = node.func.id
        if node.keywords or len(node.args) != 1:
            raise _Fail(node, f"{name}() takes exactly one value, such as {name}(2)")
        c = self.clock
        if name == "section":
            label = self.value(node.args[0])
            if not isinstance(label, str):
                raise _Fail(node, 'section() takes a label, such as section("B")')
            match = [s for s in c.sections if s["label"] == label]
            if not match:
                labels = sorted({s["label"] for s in c.sections}) or ["none"]
                raise _Fail(node, f"no section '{label}' in this clip; it has {', '.join(labels)}")
            return _Section(float(match[0]["start"]), float(match[0]["end"]))
        n = self.number(node.args[0])
        if name == "beats":
            return n * c.period
        if name == "bars":
            return n * 4 * c.period
        if n != int(n) or n < 1:
            raise _Fail(node, f"{name}() counts from 1 in whole numbers")
        arr = c.beats if name == "beat" else c.downbeats
        if not len(arr):
            raise _Fail(node, f"this clip has no {name}s")
        # Past the last one means the end of the clip.
        return float(arr[int(n) - 1]) if int(n) <= len(arr) else float(c.duration)
