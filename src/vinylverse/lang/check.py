"""Static checks: is this script inside the scene language at all?

The script is parsed with Python's own parser (``ast.parse``, which never
runs code) and every node is checked against a whitelist. Anything not on
the list is refused with its line number, so the director can fix it:
imports, function definitions, loops, attribute access, subscripts,
lambdas, comprehensions, ``**``, and any name outside the catalog.
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass

from .catalog import BLOCKS, TIME_FUNCS, TIME_NAMES

MAX_CHARS = 6000
MAX_LINES = 120
MAX_STATEMENTS = 60
MAX_STRING = 40
MAX_NUMBER = 10_000
MAX_DEPTH = 12  # nesting of expressions
RESERVED = set(BLOCKS) | set(TIME_NAMES) | set(TIME_FUNCS)


@dataclass
class Problem:
    line: int
    message: str

    def __str__(self) -> str:
        return f"line {self.line}: {self.message}"


class ScriptError(ValueError):
    def __init__(self, problems: list[Problem]):
        self.problems = problems
        super().__init__("\n".join(str(p) for p in problems))


def check(source: str) -> ast.Module:
    """Parse and check a script. Returns its syntax tree or raises ScriptError."""
    if len(source) > MAX_CHARS:
        raise ScriptError([Problem(1, f"script is {len(source)} characters; the limit is {MAX_CHARS}")])
    if source.count("\n") + 1 > MAX_LINES:
        raise ScriptError([Problem(MAX_LINES, f"script is longer than {MAX_LINES} lines")])
    try:
        tree = ast.parse(source, mode="exec")
    except SyntaxError as exc:
        raise ScriptError([Problem(exc.lineno or 1, f"syntax error: {exc.msg}")]) from None
    except (RecursionError, MemoryError):
        raise ScriptError([Problem(1, "expression is nested too deeply")]) from None

    checker = _Checker()
    checker.module(tree)
    if checker.problems:
        raise ScriptError(sorted(checker.problems, key=lambda p: p.line))
    return tree


class _Checker:
    def __init__(self) -> None:
        self.problems: list[Problem] = []
        self.assigned: set[str] = set()

    def fail(self, node: ast.AST, message: str) -> None:
        self.problems.append(Problem(getattr(node, "lineno", 1), message))

    def module(self, tree: ast.Module) -> None:
        body = list(tree.body)
        if body and _is_docstring(body[0]):
            body = body[1:]
        if len(body) > MAX_STATEMENTS:
            self.fail(body[MAX_STATEMENTS], f"more than {MAX_STATEMENTS} statements")
        for stmt in body:
            self.statement(stmt)

    def statement(self, node: ast.stmt) -> None:
        if isinstance(node, ast.Expr):
            if _is_docstring(node):
                return  # a comment-like string between calls
            if not isinstance(node.value, ast.Call):
                self.fail(node, "each line must be a call, such as flash(at=drop), or a name = time")
                return
            self.call(node.value, top=True)
        elif isinstance(node, ast.Assign):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                self.fail(node, "assign to one plain name, such as chorus = bar(5)")
                return
            name = node.targets[0].id
            if name in RESERVED or name.startswith("_") or not name.isidentifier():
                self.fail(node, f"'{name}' can't be used as a name")
            self.expr(node.value, depth=0)
            self.assigned.add(name)
        else:
            self.fail(node, f"{type(node).__name__} is not allowed; use calls and name = time only")

    def call(self, node: ast.Call, top: bool = False, depth: int = 0) -> None:
        if not isinstance(node.func, ast.Name):
            self.fail(node, "only plain calls are allowed, such as ripples(on=\"beats\")")
            return
        name = node.func.id
        if top and name not in BLOCKS:
            hint = " (time functions go inside other calls)" if name in TIME_FUNCS else ""
            self.fail(node, f"unknown block '{name}'{hint}")
        if not top and name not in TIME_FUNCS:
            self.fail(node, f"'{name}' can't be used inside another call; only {', '.join(TIME_FUNCS)} can")
        for arg in node.args:
            if isinstance(arg, ast.Starred):
                self.fail(arg, "*args are not allowed")
            else:
                self.expr(arg, depth + 1)
        for kw in node.keywords:
            if kw.arg is None:
                self.fail(node, "**kwargs are not allowed")
            else:
                self.expr(kw.value, depth + 1)

    def expr(self, node: ast.expr, depth: int) -> None:
        if depth > MAX_DEPTH:
            self.fail(node, "expression is nested too deeply")
            return
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool) or v is None:
                return
            if isinstance(v, (int, float)):
                if not math.isfinite(v) or abs(v) > MAX_NUMBER:
                    self.fail(node, f"number {v!r} is out of range")
            elif isinstance(v, str):
                if len(v) > MAX_STRING:
                    self.fail(node, f"text is longer than {MAX_STRING} characters")
            else:
                self.fail(node, f"{type(v).__name__} values are not allowed")
        elif isinstance(node, ast.Name):
            if node.id not in TIME_NAMES and node.id not in self.assigned:
                self.fail(node, f"unknown name '{node.id}'")
        elif isinstance(node, ast.BinOp):
            if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                self.fail(node, "only + - * / are allowed")
            self.expr(node.left, depth + 1)
            self.expr(node.right, depth + 1)
        elif isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, (ast.USub, ast.UAdd)):
                self.fail(node, "only a leading minus is allowed")
            self.expr(node.operand, depth + 1)
        elif isinstance(node, ast.Call):
            self.call(node, depth=depth)
        elif isinstance(node, ast.Attribute):
            ok = (node.attr in ("start", "end") and isinstance(node.value, ast.Call)
                  and isinstance(node.value.func, ast.Name) and node.value.func.id == "section")
            if not ok:
                self.fail(node, "the only attributes allowed are section(...).start and .end")
            else:
                self.call(node.value, depth=depth + 1)
        else:
            self.fail(node, f"{type(node).__name__} is not allowed here")


def _is_docstring(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
