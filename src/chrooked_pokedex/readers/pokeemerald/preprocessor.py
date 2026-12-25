"""Judge pokeemerald `#if` branches and config ternaries against the base config.

Upstream gates generation-dependent data two ways:

    #if P_UPDATED_TYPES >= GEN_6
        .types = MON_TYPES(TYPE_WATER, TYPE_FAIRY),
    #else
        .types = MON_TYPES(TYPE_WATER),
    #endif

    .type = B_UPDATED_MOVE_TYPES >= GEN_6 ? TYPE_FAIRY : TYPE_NORMAL,

A reader that ignores the directives sees both assignments and keeps the last,
which is the old-gen branch. This module reads the `#define`s under
`include/config/` and keeps only the branch the configured build compiles.

A condition that names a macro the config does not define is undecided: every
branch of that block is kept, which is what the readers did before. With no
config at all (a bare test fixture), text passes through untouched.
"""

from __future__ import annotations

import re
from pathlib import Path

_DEFINE = re.compile(r"^\s*#\s*define\s+([A-Za-z_]\w*)(?![\w(])\s*(.*?)\s*$")
_DIRECTIVE = re.compile(r"^\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)$")
_TOKEN = re.compile(r"\s*(\d+|[A-Za-z_]\w*|&&|\|\||==|!=|>=|<=|[()!<>?:])")
# `defined(X)` and `TRUE`/`FALSE` come from gba/defines.h, outside config/.
_BUILTINS: dict[str, int] = {"TRUE": 1, "FALSE": 0}


class _Undecided(Exception):
    """A condition names a macro the config does not define."""


def load_config_defines(repo_path: Path) -> dict[str, int]:
    """Every `#define` under `include/config/`, resolved to an int where possible.

    Values may be ints (`GEN_9 8`), aliases (`GEN_LATEST GEN_9`), or
    expressions (`P_FAMILY_X P_GEN_2_POKEMON`). A body-less define (an include
    guard) reads as 1 so `#ifdef` sees it. A body that does not resolve to an
    int is left out.
    """
    config_dir = repo_path / "include" / "config"
    if not config_dir.is_dir():
        return {}
    raw: dict[str, str] = {}
    for path in sorted(config_dir.glob("*.h")):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = _DEFINE.match(line)
            if match is not None:
                raw[match.group(1)] = _strip_line_comment(match.group(2))

    resolved: dict[str, int] = dict(_BUILTINS)

    def lookup(name: str, seen: frozenset[str]) -> int:
        if name in resolved:
            return resolved[name]
        body = raw.get(name)
        if body is None or name in seen:
            raise _Undecided(name)
        value = 1 if body == "" else _Parser(body, lambda n: lookup(n, seen | {name})).parse()
        resolved[name] = value
        return value

    for name in raw:
        try:
            lookup(name, frozenset())
        except (_Undecided, ValueError):
            continue
    return resolved


def evaluate_condition(expression: str, defines: dict[str, int]) -> bool | None:
    """Evaluate a `#if` expression; None when it names an undefined macro."""
    def lookup(name: str) -> int:
        if name in defines:
            return defines[name]
        if name in _BUILTINS:
            return _BUILTINS[name]
        raise _Undecided(name)

    try:
        return _Parser(_strip_line_comment(expression), lookup, defines).parse() != 0
    except (_Undecided, ValueError):
        return None


def resolve_ternary(expression: str, defines: dict[str, int]) -> str | None:
    """Pick the configured branch of `COND ? a : b`; None if not a decidable ternary."""
    text = _strip_parens(expression.strip())
    split = _split_ternary(text)
    if split is None:
        return None
    condition, when_true, when_false = split
    verdict = evaluate_condition(condition, defines)
    if verdict is None:
        return None
    chosen = _strip_parens(when_true if verdict else when_false)
    nested = resolve_ternary(chosen, defines)
    return nested if nested is not None else chosen


def resolve_conditionals(text: str, defines: dict[str, int]) -> str:
    """Blank every line the configured build does not compile.

    Line count is preserved so positions stay stable. Without a config the
    text is returned unchanged.
    """
    if not defines:
        return text
    # Each frame: [parent_active, branch_taken, active, undecided]
    stack: list[list[bool]] = []
    out: list[str] = []
    for line in text.split("\n"):
        directive = _DIRECTIVE.match(line)
        active = stack[-1][2] if stack else True
        if directive is None:
            out.append(line if active else "")
            continue
        kind, rest = directive.group(1), directive.group(2).strip()
        if kind in ("if", "ifdef", "ifndef"):
            verdict = _directive_verdict(kind, rest, defines)
            if verdict is None:
                stack.append([active, False, active, True])
            else:
                stack.append([active, verdict, active and verdict, False])
        elif not stack:
            pass  # stray #elif/#else/#endif: leave the text alone
        elif kind == "endif":
            stack.pop()
        else:
            frame = stack[-1]
            parent, taken, _, undecided = frame
            if undecided:
                frame[2] = parent
            elif kind == "else":
                frame[2] = parent and not taken
                frame[1] = True
            elif taken:
                frame[2] = False
            else:
                verdict = evaluate_condition(rest, defines)
                if verdict is None:
                    frame[2], frame[3] = parent, True
                else:
                    frame[1], frame[2] = verdict, parent and verdict
        out.append("")
    return "\n".join(out)


def _directive_verdict(kind: str, rest: str, defines: dict[str, int]) -> bool | None:
    if kind == "if":
        return evaluate_condition(rest, defines)
    name = _strip_line_comment(rest).split()[0] if rest.split() else ""
    is_defined = name in defines
    return is_defined if kind == "ifdef" else not is_defined


def _strip_line_comment(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text.split("//")[0]).strip()


def _strip_parens(text: str) -> str:
    while text.startswith("(") and text.endswith(")") and _matching_close(text, 0) == len(text) - 1:
        text = text[1:-1].strip()
    return text


def _matching_close(text: str, open_index: int) -> int | None:
    depth = 0
    for index in range(open_index, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return None


def _split_ternary(text: str) -> tuple[str, str, str] | None:
    depth = 0
    question = None
    nested = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and char == "?":
            if question is None:
                question = index
            else:
                nested += 1
        elif depth == 0 and char == ":" and question is not None:
            if nested:
                nested -= 1
                continue
            return text[:question].strip(), text[question + 1 : index].strip(), text[index + 1 :].strip()
    return None


class _Parser:
    """Recursive-descent evaluator for the C preprocessor subset upstream uses."""

    def __init__(self, text: str, lookup, defines: dict[str, int] | None = None) -> None:
        self._tokens = self._tokenize(text)
        self._pos = 0
        self._lookup = lookup
        self._defines = defines

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        tokens: list[str] = []
        pos = 0
        text = text.strip()
        while pos < len(text):
            match = _TOKEN.match(text, pos)
            if match is None:
                raise ValueError(f"unsupported token in {text!r}")
            tokens.append(match.group(1))
            pos = match.end()
            while pos < len(text) and text[pos].isspace():
                pos += 1
        return tokens

    def parse(self) -> int:
        if not self._tokens:
            raise ValueError("empty expression")
        value = self._ternary()
        if self._pos != len(self._tokens):
            raise ValueError(f"trailing tokens: {self._tokens[self._pos:]}")
        return value

    def _peek(self) -> str | None:
        return self._tokens[self._pos] if self._pos < len(self._tokens) else None

    def _take(self, expected: str | None = None) -> str:
        token = self._peek()
        if token is None or (expected is not None and token != expected):
            raise ValueError(f"expected {expected!r}, got {token!r}")
        self._pos += 1
        return token

    def _ternary(self) -> int:
        condition = self._or()
        if self._peek() != "?":
            return condition
        self._take("?")
        when_true = self._ternary()
        self._take(":")
        when_false = self._ternary()
        return when_true if condition else when_false

    def _or(self) -> int:
        value = self._and()
        while self._peek() == "||":
            self._take()
            right = self._and()
            value = int(bool(value) or bool(right))
        return value

    def _and(self) -> int:
        value = self._equality()
        while self._peek() == "&&":
            self._take()
            right = self._equality()
            value = int(bool(value) and bool(right))
        return value

    def _equality(self) -> int:
        value = self._relational()
        while self._peek() in ("==", "!="):
            op = self._take()
            right = self._relational()
            value = int(value == right) if op == "==" else int(value != right)
        return value

    def _relational(self) -> int:
        value = self._unary()
        while self._peek() in (">=", "<=", ">", "<"):
            op = self._take()
            right = self._unary()
            value = int({">=": value >= right, "<=": value <= right,
                         ">": value > right, "<": value < right}[op])
        return value

    def _unary(self) -> int:
        if self._peek() == "!":
            self._take()
            return int(not self._unary())
        return self._primary()

    def _primary(self) -> int:
        token = self._take()
        if token == "(":
            value = self._ternary()
            self._take(")")
            return value
        if token.isdigit():
            return int(token)
        if token == "defined":
            wrapped = self._peek() == "("
            if wrapped:
                self._take("(")
            name = self._take()
            if wrapped:
                self._take(")")
            if self._defines is None:
                raise _Undecided(name)
            return int(name in self._defines)
        if re.fullmatch(r"[A-Za-z_]\w*", token):
            return self._lookup(token)
        raise ValueError(f"unexpected token {token!r}")
