"""The Claude Code hooks, `ctx hook <name>`, which the scripts in `.ctx/hooks/` run.

Claude Code gives a hook JSON on stdin whose `cwd` is the session's directory, and takes what
the hook prints as plain text: at session start it is added to the session's context, before a
compact it becomes the compaction's instructions (fact F4). A session in a thread's worktree
belongs to that thread (Home.thread_for). For a session in none of this home's threads every
hook does nothing.
"""

import json
import os
import select
import time
from pathlib import Path
from typing import Optional

from ctxlib import brief, gitio, hooklog, save
from ctxlib.errors import describe

NAMES = ("session-start", "pre-compact", "session-end")
INPUT_WAIT = 2.0            # seconds a hook waits for the end of its JSON
# Seconds session-end waits for the home's lock. Claude Code stops the hook at 15 (fact F5,
# Task 11's "timeout": 15); giving up first means it is never killed mid-commit, which could
# leave .git/index.lock behind.
LOCK_WAIT = 8


def read_input(fd: int = 0, wait: float = INPUT_WAIT) -> str:
    """The hook's JSON from `fd`, as text: read until a whole JSON object or the end of input
    arrives. A hook never waits on input: from a terminal (someone running it by hand) nothing
    is read, and from a pipe left open, what arrived within `wait` seconds is all there is."""
    chunks = []
    try:
        if os.isatty(fd):
            return ""
        deadline = time.monotonic() + wait
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                break
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
            if _is_object(b"".join(chunks)):
                break
    except OSError:                         # no stdin at all
        pass
    return b"".join(chunks).decode("utf-8", "replace")


def _is_object(data: bytes) -> bool:
    """Whether `data` is one whole JSON object."""
    try:
        return isinstance(json.loads(data), dict)
    except ValueError:                      # not JSON yet, or cut inside a UTF-8 character
        return False


def session_dir(payload: str) -> Optional[Path]:
    """The session's directory: the `cwd` the hook's JSON names; the process's own directory when
    the payload is empty, not JSON or names none; None when that directory is gone."""
    try:
        data = json.loads(payload)
    except ValueError:
        data = None
    cwd = data.get("cwd") if isinstance(data, dict) else None
    if isinstance(cwd, str) and cwd:
        return Path(cwd)
    try:
        return Path.cwd()
    except OSError:
        return None


def run(home, name: str, cwd: Optional[Path]) -> str:
    """What hook `name` prints for a session in `cwd`: the brief at session start, the summary's
    instructions before a compact. At session end it prints nothing and commits the thread."""
    thread = home.thread_for(cwd) if cwd is not None else None
    if thread is None:
        return ""
    if name == "session-start":
        return brief.render(home, cwd)
    if name == "pre-compact":
        return (home.templates / "pre-compact.txt").read_text(encoding="utf-8")
    if name == "session-end":
        session_end(home, thread)
    return ""


def session_end(home, thread: Path) -> None:
    """Commit the thread's own directory locally (save.save_thread: no library, no index
    rebuild, no push), waiting LOCK_WAIT seconds at most for the home's lock. Nobody sees a
    session-end hook's output, so a failure (a commit the pre-commit check refuses, say, or a
    busy home) goes to the hook log, which `ctx status`, the brief and `ctx doctor` read."""
    try:
        save.save_thread(home, thread, lock_timeout=LOCK_WAIT)
    except gitio.HomeBusy:
        hooklog.record(home, "session-end", thread.name, "home busy; nothing committed")
    except Exception as e:
        hooklog.record(home, "session-end", thread.name, describe(e))
