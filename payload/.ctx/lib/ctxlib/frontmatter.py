"""Flat frontmatter: `key: value` and `key: [a, b]` lines between two `---` lines.

Values are taken literally: no quoting, escaping or nesting. A value is a list
exactly when it starts with `[`, and then it must end with `]`; its items are
split on commas and stripped. `dump` writes only what `parse` reads back as
the same value.
"""

import re

from ctxlib.errors import CtxError

FENCE = "---"
KEY_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*")


class FrontmatterError(CtxError):
    """Frontmatter that cannot be read or written; parse errors start `line <n>: `."""


def parse(text: str) -> tuple:
    """`(meta, body)`. Text whose first line is not `---` has no frontmatter: `({}, text)`."""
    lines = text.split("\n")
    if not _is_fence(lines[0]):
        return {}, text
    meta = {}
    for i, line in enumerate(lines[1:], start=1):
        if _is_fence(line):
            return meta, "\n".join(lines[i + 1:])
        if not line.strip():
            continue
        key, value = _parse_line(line, i + 1)
        if key in meta:
            raise FrontmatterError(f"line {i + 1}: duplicate key '{key}'")
        meta[key] = value
    raise FrontmatterError(f"line 1: no closing {FENCE} line")


def dump(meta: dict, body: str) -> str:
    """The text `parse` turns back into `(meta, body)`."""
    out = [FENCE]
    for key, value in meta.items():
        _check(key, value)
        if isinstance(value, str):
            out.append(f"{key}: {value}" if value else f"{key}:")
        else:
            out.append(f"{key}: [{', '.join(value)}]")
    out.append(FENCE)
    return "\n".join(out) + "\n" + body


def _is_fence(line: str) -> bool:
    return line.rstrip() == FENCE


def _parse_line(line: str, n: int) -> tuple:
    if line[0].isspace():
        raise FrontmatterError(f"line {n}: indented line; frontmatter is flat")
    key, colon, value = line.partition(":")
    if not colon:
        raise FrontmatterError(f"line {n}: expected 'key: value'")
    if not KEY_RE.fullmatch(key):
        raise FrontmatterError(f"line {n}: bad key '{key}'")
    value = value.strip()
    if not value.startswith("["):
        return key, value
    if not value.endswith("]"):
        raise FrontmatterError(f"line {n}: list not closed with ]")
    inner = value[1:-1].strip()
    if not inner:
        return key, []
    items = [item.strip() for item in inner.split(",")]
    if "" in items:
        raise FrontmatterError(f"line {n}: empty item in list")
    if any("[" in item or "]" in item for item in items):
        raise FrontmatterError(f"line {n}: bracket inside a list item")
    return key, items


def _check(key, value) -> None:
    """Refuse a key or value that `parse` would reject or read back differently."""
    if not isinstance(key, str) or not KEY_RE.fullmatch(key):
        raise FrontmatterError(f"cannot write key '{key}': bad key")
    if isinstance(value, str):
        problem = _text_problem(value)
        if not problem and value.startswith("["):
            problem = "starts with ["
        if problem:
            raise FrontmatterError(f"cannot write {key}: value {problem}")
        return
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
        raise TypeError(f"frontmatter value for {key} must be a str or a list of str, not {value!r}")
    for item in value:
        problem = _text_problem(item)
        if not problem:
            if not item:
                problem = "is empty"
            elif "," in item:
                problem = "has a comma"
            elif "[" in item or "]" in item:
                problem = "has a bracket"
        if problem:
            raise FrontmatterError(f"cannot write {key}: list item '{item}' {problem}")


def _text_problem(text: str) -> str:
    if "\n" in text or "\r" in text:
        return "has a line break"
    if text != text.strip():
        return "has leading or trailing whitespace"
    return ""
