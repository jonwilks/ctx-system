"""The hook log, `.git/ctx-hook.log`: one line, `<timestamp> <hook> <dated>: <message>`, for each
hook failure no one saw (a session-end hook's output goes nowhere). A session-end failure is
shown by `ctx status`, the brief and `ctx doctor` while the thread has uncommitted changes and
until it is committed again: once nothing is left uncommitted, nothing was lost.
"""

import re
from datetime import datetime
from typing import NamedTuple, Optional

from ctxlib import clock, gitio

LOG = "ctx-hook.log"
LINE_RE = re.compile(r"(\S+) (\S+) (\S+): (.*)")
SESSION_END = "session-end"


class Failure(NamedTuple):
    when: datetime      # local and naive, as `clock.now()` gives it
    message: str


def record(home, hook: str, dated: str, message: str) -> None:
    """Append `<timestamp> <hook> <dated>: <message>`, one line, to the log."""
    when = clock.now().isoformat(timespec="seconds")
    with open(home.root / ".git" / LOG, "a", encoding="utf-8") as f:
        f.write(f"{when} {hook} {dated}: {' '.join(message.splitlines())}\n")


def failed_session_ends(home) -> dict:
    """`{dated: Failure}` for each thread whose newest session-end line in the log is newer than
    the thread's latest commit (in threads/ or closed/), or that has no commit at all, and whose
    directory in threads/ has something uncommitted."""
    return {dated: failure for dated, failure in _newest(home).items()
            if _shown(home, dated, failure)}


def failed_session_end(home, dated: str) -> Optional[Failure]:
    """The thread's newest session-end failure if no commit of the thread has come since and
    the thread has something uncommitted, else None."""
    failure = _newest(home).get(dated)
    return failure if failure is not None and _shown(home, dated, failure) else None


def _shown(home, dated: str, failure: Failure) -> bool:
    return not _superseded(home, dated, failure) and _uncommitted(home, dated)


def _newest(home) -> dict:
    """`{dated: Failure}`: the last session-end line in the log for each thread. A log that is
    missing or cannot be read has none; a line that is not the log's shape is skipped."""
    newest = {}
    try:
        with open(home.root / ".git" / LOG, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = LINE_RE.fullmatch(line.rstrip("\n"))
                if not m or m.group(2) != SESSION_END:
                    continue
                try:
                    when = datetime.fromisoformat(m.group(1))
                except ValueError:
                    continue
                newest[m.group(3)] = Failure(when, m.group(4))     # later lines win
    except OSError:
        return {}
    return newest


def _superseded(home, dated: str, failure: Failure) -> bool:
    """Whether the thread's latest commit is at least as new as `failure`."""
    last = _last_commit(home, dated)
    return last is not None and last >= failure.when


def _uncommitted(home, dated: str) -> bool:
    """Whether `git status` shows anything in threads/<dated>: changed, staged or untracked,
    whatever the user's status.showUntrackedFiles says. Takes no lock; a git that fails shows
    nothing."""
    return bool(gitio.git(home.root, "--no-optional-locks", "status", "--porcelain",
                          "--untracked-files=normal", "--", f"threads/{dated}", check=False).strip())


def _last_commit(home, dated: str) -> Optional[datetime]:
    """When the newest commit touching the thread's directory was made, local and naive."""
    out = gitio.git(home.root, "log", "-1", "--format=%ct", "--",
                    f"threads/{dated}", f"closed/{dated}", check=False).strip()
    return datetime.fromtimestamp(int(out)) if out.isdigit() else None
