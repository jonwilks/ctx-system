"""LOG.md, a thread's append-only timeline: adding an entry and reading the newest one."""

import os
import re
from pathlib import Path
from typing import Optional

from ctxlib import clock
from ctxlib.errors import CtxError

EVENTS = ("created", "checkpoint", "capture", "close", "reopened")
AGENT_EVENTS = ("checkpoint", "capture", "close")    # what `ctx log` writes; ctx writes the rest
# A whole header line: `## <YYYY-MM-DD> <HH:MM> <event>`; groups date, time, event.
HEADER_RE = re.compile(r"## ([0-9]{4}-[0-9]{2}-[0-9]{2}) ([0-9]{2}:[0-9]{2}) (" + "|".join(EVENTS) + r")\Z")


def append(thread_dir: Path, event: str, text: str = "") -> None:
    """Append one entry to the thread's LOG.md: the header, timed by the clock, then any text.

    The text loses surrounding blank lines and trailing spaces, and each line break becomes
    `\\n`. Refuses, before writing, an unknown event, text with a line starting `## `, and a
    missing LOG.md (appending never starts a new file). A file not ending in a line break
    (after a hand edit) gets one first, so the header starts its own line.
    """
    if event not in EVENTS:
        raise CtxError(f"unknown log event: {event}")
    if any(line.startswith("## ") for line in text.splitlines()):
        raise CtxError("log text may not contain a '## ' line")
    path = Path(thread_dir) / "LOG.md"
    if not path.is_file():
        raise CtxError(f"{path} is missing")
    header = clock.now().strftime("## %Y-%m-%d %H:%M ") + event
    entry = "".join(line + "\n" for line in [header, *_tidy(text)])
    try:
        with open(path, "a+b") as f:
            if f.seek(0, os.SEEK_END) > 0:
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    entry = "\n" + entry
            f.write(entry.encode("utf-8"))      # append mode: always at the end
    except OSError as e:
        raise CtxError(f"cannot write {path}: {e.strerror or e}") from None


def last_entry(thread_dir: Path) -> Optional[tuple]:
    """`(header, text)` of the newest entry in the thread's LOG.md, else None.

    `header` is the line as written (`## 2026-12-11 17:05 checkpoint`); `text` is every line
    after it joined by `\\n`, "" when there are none. A line that does not match HEADER_RE is
    text. None when LOG.md is absent or holds no header.
    """
    path = Path(thread_dir) / "LOG.md"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as e:
        raise CtxError(f"cannot read {path}: {getattr(e, 'strerror', None) or e}") from None
    for i in range(len(lines) - 1, -1, -1):
        if HEADER_RE.match(lines[i]):
            return lines[i], "\n".join(lines[i + 1:]).strip("\n")
    return None


def _tidy(text: str) -> list:
    """The lines of `text` without trailing spaces or blank lines at either end."""
    lines = [line.rstrip() for line in text.splitlines()]
    while lines and not lines[0]:
        del lines[0]
    while lines and not lines[-1]:
        lines.pop()
    return lines
