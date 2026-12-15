"""THREAD.md's `## Repo state`: one line per worktree of the thread, kept while the worktree
is not on this machine, written by `ctx save --checkpoint` and `ctx close`, read back by
`ctx brief` (has the code moved since?) and by `ctx worktree add` (which branch to return to).

A line is `- <repo> | <branch> | <head, 12 chars> | <n> uncommitted | <m> unpushed | on remote`:
the branch is `(detached)` for none, the fifth field `no remote` when the repo has none, and
the last `on remote` or `local only`. A branch name has no spaces, so ` | ` always separates.
"""

import re
from pathlib import Path
from typing import NamedTuple, Optional

from ctxlib import frontmatter
from ctxlib.errors import CtxError

HEADING = "## Repo state"
DETACHED = "(detached)"     # the branch of a worktree whose HEAD is on none
HEAD_CHARS = 12
# Markdown: a heading of any level, and the line that opens or closes a code fence (both may be
# indented up to three spaces). The section runs from its heading to the next heading outside
# a fence, or the end of the file.
ANY_HEADING_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
FENCE_RE = re.compile(r" {0,3}(`{3,}|~{3,})")
LINE_RE = re.compile(r"- (?P<repo>\S+) \| (?P<branch>\S+) \| (?P<head>[0-9a-f]{7,40}) \| "
                     r"(?P<uncommitted>[0-9]+) uncommitted \| (?:(?P<unpushed>[0-9]+) unpushed|no remote) \| "
                     r"(?P<where>on remote|local only)")


class Recorded(NamedTuple):
    branch: str                 # "" when detached
    head: str                   # as recorded: the first HEAD_CHARS characters of the sha
    uncommitted: int
    unpushed: Optional[int]     # None when the repo had no remote
    on_remote: bool


def line(state) -> str:
    """The section's line for a worktree.State."""
    pushed = "no remote" if state.unpushed is None else f"{state.unpushed} unpushed"
    return (f"- {state.repo} | {state.branch or DETACHED} | {state.head[:HEAD_CHARS]} | "
            f"{state.uncommitted} uncommitted | {pushed} | "
            f"{'on remote' if state.on_remote else 'local only'}")


def read(body: str) -> dict:
    """`{repo: Recorded}` from the section's lines in THREAD.md's `body`; a line that does not
    parse is skipped, and for a repo given twice the first line counts. `{}` when the
    heading is absent."""
    lines = body.split("\n")
    fenced = _fenced(lines)
    start = _heading(lines, fenced)
    if start is None:
        return {}
    found = {}
    for text in lines[start + 1:_end(lines, start, fenced)]:
        m = LINE_RE.fullmatch(text.rstrip())
        if m and m.group("repo") not in found:
            unpushed = m.group("unpushed")
            found[m.group("repo")] = Recorded(
                "" if m.group("branch") == DETACHED else m.group("branch"), m.group("head"),
                int(m.group("uncommitted")), None if unpushed is None else int(unpushed),
                m.group("where") == "on remote")
    return found


def write(thread_dir: Path, states: list) -> bool:
    """Make the section of the thread's THREAD.md hold `line(s)` for each of `states`, then,
    unchanged, the recorded line of each other repo (it has no worktree here), then one blank
    line before the next heading. A missing heading is added at the end of the file. Every
    other byte stays as it was. False, and no write, when nothing would change; a CtxError when
    THREAD.md cannot be read or written."""
    path = Path(thread_dir) / "THREAD.md"
    try:
        text = path.read_bytes().decode("utf-8")    # bytes: no line ending is translated
    except (OSError, UnicodeDecodeError) as e:
        raise CtxError(f"cannot read {path}: {getattr(e, 'strerror', None) or e}") from None
    try:
        meta, body = frontmatter.parse(text)
    except frontmatter.FrontmatterError as e:
        raise CtxError(f"{path}: {e}") from None
    if not meta:
        raise CtxError(f"{path} has no frontmatter")
    lines = body.split("\n")
    fenced = _fenced(lines)
    start = _heading(lines, fenced)
    section = "".join(line(s) + "\n" for s in states)
    seen = {s.repo for s in states}
    for old in [] if start is None else lines[start + 1:_end(lines, start, fenced)]:
        m = LINE_RE.fullmatch(old.rstrip())
        if m and m.group("repo") not in seen:
            seen.add(m.group("repo"))
            section += old + "\n"
    if start is None:
        new = text if text.endswith("\n") else text + "\n"
        if body and not new.endswith("\n\n"):
            new += "\n"                             # a blank line before the heading
        new += HEADING + "\n" + section
    else:
        end = _end(lines, start, fenced)
        top = text[:len(text) - len(body)] + "\n".join(lines[:start + 1])    # to the heading's end
        if end < len(lines):
            new = top + "\n" + section + "\n" + "\n".join(lines[end:])
        elif section or end > start + 1:            # the section ends the file
            new = top + "\n" + section
        else:                                       # the heading ends the file, with no line break
            new = top
    if new == text:
        return False
    try:
        path.write_bytes(new.encode("utf-8"))
    except OSError as e:
        raise CtxError(f"cannot write {path}: {e.strerror or e}") from None
    return True


def _heading(lines: list, fenced: set) -> Optional[int]:
    """The index of the first line outside a code fence that is the heading, trailing
    whitespace aside."""
    return next((i for i, text in enumerate(lines)
                 if i not in fenced and text.rstrip() == HEADING), None)


def _end(lines: list, start: int, fenced: set) -> int:
    """The index of the first heading of any level after `start` and outside a code fence,
    else len(lines)."""
    return next((i for i in range(start + 1, len(lines))
                 if i not in fenced and ANY_HEADING_RE.match(lines[i].rstrip())), len(lines))


def _fenced(lines: list) -> set:
    """The indices of the lines of each code fence, its opening and closing lines included. A
    fence is closed by a line of at least as many of its own character and nothing else; one
    never closed is taken as text, so it cannot hide the rest of the file from `_end`."""
    fenced, i = set(), 0
    while i < len(lines):
        m = FENCE_RE.match(lines[i])
        if m:
            mark = m.group(1)
            close = next((j for j in range(i + 1, len(lines)) if _closes(lines[j], mark)), None)
            if close is not None:
                fenced.update(range(i, close + 1))
                i = close + 1
                continue
        i += 1
    return fenced


def _closes(text: str, mark: str) -> bool:
    """Whether `text` closes a fence opened by `mark`."""
    m = FENCE_RE.fullmatch(text.rstrip())
    return bool(m) and m.group(1)[0] == mark[0] and len(m.group(1)) >= len(mark)
